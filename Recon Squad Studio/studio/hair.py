"""Portrait pass for the hair selected in a Studio appearance record.

Each G1M and streamed material is read from the installed character creator.
Full-detail hair cards, strand tangents, and 1024 px albedo, normal and
occlusion maps support a dual-lobe hair shader for the static portrait.
"""
import struct
import zlib

import numpy as np
from raster import CA, SA, VIEW
from PIL import Image, ImageFilter


# A single right-facing frame hides the near eye behind some fringes.
# These portrait-only alignments were measured by testing hair coverage
# over the iris in the standard camera. Values are yaw in degrees and side.
_ANGLE = {
    1: (-6, -1), 4: (-6, -1), 6: (-6, -1), 8: (-6, 1),
    10: (-6, 1), 14: (-6, -1), 18: (-6, 1), 20: (-6, 1),
    48: (-12, -1), 49: (-12, -1), 50: (-12, -1), 52: (-12, -1),
}


def alignment(index, facing):
    # Apply one clearance angle per style in the frame of the camera.
    # Side changes the sign, never the angle or the attachment's scale.
    angle, handedness = _ANGLE.get(index,(0,1))
    return angle*facing, handedness


def _chunks(data):
    p = data.rfind(b'GM1G5400')
    if p < 0 or data[p + 12:p + 16] != b'DX11':
        raise ValueError('Unrecognized hair geometry')
    pieces = {}
    p += 48
    for i in range(1, 10):
        key, size, count = struct.unpack_from('<III', data, p)
        if key != 0x10000 + i or size < 12 or p + size > len(data) or count > 64:
            raise ValueError('Invalid hair data section')
        pieces[i] = memoryview(data)[p + 12:p + size], count
        p += size
    return pieces


def _meshes(data):
    chunks = _chunks(data)
    verts, count = chunks[4]
    layout, nlayout = chunks[5]
    indices, nindices = chunks[7]
    if not count or count != nlayout or count != nindices:
        raise ValueError('Unsupported hair model layout')
    v = p = t = 0
    for j in range(count):
        _, stride, n, _ = struct.unpack_from('<IIII', verts, v)
        v += 16
        if not (32 <= stride <= 80 and 0 < n <= 65536 and v + stride*n <= len(verts)):
            raise ValueError('Invalid hair vertices')
        streams, current, fields = struct.unpack_from('<III', layout, p)
        if streams != 1 or current != j or not 1 <= fields <= 20:
            raise ValueError('Invalid hair attributes')
        p += 12
        offsets = {}
        for _ in range(fields):
            slot, offset, typ, _, usage, index = struct.unpack_from('<HHBBBB', layout, p)
            p += 8
            if slot == 0 and index == 0:
                offsets[usage, typ] = offset

        def attrib(usage, typ, dimensions, dtype):
            start = offsets.get((usage, typ))
            if start is None or start + dimensions*np.dtype(dtype).itemsize > stride:
                raise ValueError('Unsupported hair vertex format')
            raw = np.ndarray((n, dimensions), dtype, buffer=verts, offset=v + start,
                             strides=(stride, np.dtype(dtype).itemsize))
            if not np.isfinite(raw).all():
                raise ValueError('Non-finite hair geometry')
            return np.ascontiguousarray(raw, np.float32)

        xyz = attrib(0, 2, 3, '<f4')
        normal = attrib(3, 11, 3, '<f2')
        uv = attrib(5, 10, 2, '<f2')
        # This vertex frame's usage 6 follows increasing V, along the strands.
        tangent = attrib(6, 11, 3, '<f2')
        v += n * stride
        length, width, _ = struct.unpack_from('<III', indices, t)
        t += 12
        if width != 16 or length % 3 or not 0 < length <= 300000:
            raise ValueError('Invalid hair triangle format')
        faces = np.frombuffer(indices, '<u2', length, t).reshape(-1, 3)
        t = (t + 2 * length + 3) & ~3
        if faces.max() >= n or np.max(np.abs(xyz)) > 250 or np.max(np.abs(uv)) > 16:
            raise ValueError('Unsupported hair data')
        yield xyz, faces, normal, uv, tangent


def _texture(raw, kind):
    """Decode only the 1024 px mip, including the wider BC1 and BC4 tiles."""
    fmt, codec, mode = {'alb': (0x5f,7,'RGBA'), 'nmh': (0x59,1,'RGBA'),
                        'occ': (0x5c,4,'L')}[kind]
    cols = 4 if kind == 'alb' else 2
    width = 1024 // cols
    table = (4,85) if cols == 4 else (3,42)
    if (raw[:8] != b'GT1G6600' or raw[36:39] != bytes([0x50,fmt,0xbb]) or
            struct.unpack_from('<II', raw, 72) != table):
        raise ValueError('Unrecognized hair texture size or format')
    mip = np.empty((1024,1024,2) if kind=='alb' else (1024,1024), np.uint8)
    for tile in range(cols*4):
        pos, size = struct.unpack_from('<II', raw, 172 + 8*(16*cols+tile))
        if size < 5 or pos < 172+8*table[1] or pos+size > len(raw):
            raise ValueError('Invalid hair tile')
        packed = struct.unpack_from('<I', raw, pos)[0]
        if packed != size - 4:
            raise ValueError('Invalid compressed hair tile length')
        stream = zlib.decompressobj()
        buf = stream.decompress(raw[pos + 4:pos + size], 65537)
        if not stream.eof or len(buf) != 65536:
            raise ValueError('Invalid hair tile length')
        img = np.asarray(Image.frombytes(mode, (width,256), buf, 'bcn', (codec,f'BC{codec}')))
        x, y = (tile % cols)*width, (tile // cols)*256
        if kind == 'alb':
            img = img[:, :, (3,0)]
        elif kind == 'nmh':
            img = img[:, :, 0]  # tangent-space component across the strand
        mip[y:y+256, x:x+width] = img
    return mip


# Material bindings are independent of the mesh number. Some cuts reuse
# only the normal or occlusion field of another cut.
_SHARED = {
    'alb': {31:1, 53:52},
    'occ': {2:1, 11:8, 17:6, 21:1, 27:1, 31:1, 53:52},
    'nmh': {2:1, 3:1, 8:1, 11:1, 16:1, 17:6, 27:1, 29:15, 31:1, 53:52},
}


def _material(index, kind):
    number = _SHARED[kind].get(index+1, index+1)
    texture = 'dlc_hair0001' if index == 55 else f'hair{number:04d}'
    return f'R_G1T[MPR_Rumble_Character_CCHAIR_{texture}_kids{kind}]'


def _maps(raw, fetch=None, index=None):
    mip = _texture(raw,'alb')
    alpha = mip[:, :, 0].astype(np.float32)/255
    solid = alpha > .56
    def relative(channel, floor):
        mean = float(channel[solid].mean()) if solid.any() else floor
        return channel.astype(np.float32)/max(mean, floor)-1.
    value = 1.+1.06*relative(mip[:, :, 1], 30)
    # A few cuts have no separate normal or occlusion asset.
    if fetch is not None:
        for kind in ('occ','nmh'):
            try:
                data = fetch(_material(index,kind))
            except KeyError:
                continue
            field = _texture(data,kind)
            if kind=='occ':
                value *= 1.+.36*relative(field,75).clip(-1, .5)
            else:
                slope = relative(field, 90)
                value *= 1.+.36*slope-.12*slope*slope
    return alpha, value.clip(.39, 1.67)


def _shade(xyz, normal, color, tangent=None, side=1):
    if side < 0:
        reflect=np.array([-1,1,1],np.float32)
        normal=normal*reflect
        if tangent is not None:tangent=tangent*reflect
    # Key at the upper right, cooler reflected light behind the head.
    nx, ny, nz = normal.T
    key = np.clip(-.25*nx + .61*ny + .75*nz, -.4, 1.)
    view = np.clip(-SA*nx + CA*nz, 0, 1)
    crown = np.clip((xyz[:, 1] - 144) / 20, 0, 1)
    rim = (1-view)**3 * np.maximum(.18,crown)
    direct = .46 + .55*key + .16*crown
    cool = np.array([.71,.85,1.],np.float32)
    if tangent is None:
        return color*direct[:,None] + cool*(12*rim[:,None])
    # Shifted longitudinal highlights in the local strand frame. The broad
    # return picks up the dye, with a tighter white reflection on top.
    h = np.array([-.593,.344,.728], np.float32)
    th = tangent @ h
    nh = (normal @ h).clip(0,1)
    weight = (.28+.72*crown)*(.13+.87*view)*(.25+.75*nh)
    glint = np.exp(-((th-.06*nh)/.133)**2)*weight
    sheen = np.exp(-((th+.15*nh)/.30)**2)*weight
    band = np.exp(-((ny-.42)/.24)**2)*weight
    # Preserve the deep base of very dark dyes under studio lighting.
    density = np.clip((color.max()-42)/68.,0,1)
    dye = color*(.47+.55*density)
    direct += .2*sheen+.09*band
    silver = np.clip((color.max()-128)/66., 0,1)
    back = np.clip(-.49*nx+.28*ny-.82*nz, 0,1)
    back_shine = (back**3)*(.2+.8*crown)
    spec = (1-.41*silver)*(50*glint+17*sheen+16*band+20*rim+36*back_shine)
    direct *= 1.-.21*silver
    chroma = (color.max()-color.min())/max(1.,color.max())
    reflected = cool*(1.-chroma*.59)+color/color.max()*(chroma*.59)
    return (dye*direct[:,None]+reflected*spec[:,None]).clip(0,255)


def _fringe(canvas, depth, behind):
    """Reconstruct thin strand coverage only where foreground and skin meet."""
    mask = canvas.depth > depth
    if not mask.any():
        return
    face = np.isfinite(depth)
    radius = canvas.size / 256
    # Longer along the fall of the fringe to keep narrow locks separate.
    strand_filter = ImageFilter.GaussianBlur((radius*.74, radius*1.72))
    coverage = Image.fromarray(mask.astype(np.uint8)*255)
    soft = np.asarray(coverage.filter(strand_filter))
    # A lone alpha-tested texel outside the silhouette would get its own outline.
    sparse = mask & ~face & (soft < 87)
    canvas.depth[sparse] = depth[sparse]
    canvas.color[sparse] = behind[sparse]
    # Fill pinholes inside the silhouette with a neighboring hair depth.
    fill = ~face & ~mask & (soft > 128)
    y, x = np.where(fill)
    if len(x):
        z = np.pad(canvas.depth, 1, constant_values=-np.inf)
        canvas.depth[y, x] = np.maximum.reduce(
            (z[y, x+1], z[y+2, x+1], z[y+1, x], z[y+1, x+2]))
        fill &= np.isfinite(canvas.depth)
    # Soften the contact shadow under the fringe in the opposite direction
    # from the key light. Leave clear background and solid hair untouched.
    shadow = Image.new('L', coverage.size)
    shadow.paste(coverage, (-round(radius), round(radius*1.7)))
    shadow = np.asarray(shadow.filter(ImageFilter.GaussianBlur(radius*2.7)))
    shadowed = face & (shadow > 0)
    behind[shadowed] = behind[shadowed] * (1.-.31/255*shadow[shadowed, None])
    receiver = shadowed & ~mask
    canvas.color[receiver] = behind[receiver]
    edge = (face & (soft > 0) & (soft < 255)) | fill
    if not edge.any():
        return
    layer = Image.fromarray(np.where(mask[:, :, None], canvas.color, 0))
    premul = np.asarray(layer.filter(strand_filter))[edge]
    cov = soft[edge, None].astype(np.float32)/255
    strand = premul.astype(np.float32)/cov
    a = np.clip((cov-.22)/.57, 0, 1)
    a = a*a*(3-2*a)
    a[fill[edge]] = 1.
    retain = np.clip((cov-.63)*2.8, 0, 1)*mask[edge, None]
    strand = strand*(1-retain) + canvas.color[edge]*retain
    canvas.color[edge] = (behind[edge]*(1-a)+strand*a).clip(0, 255)
    empty = a[:, 0] == 0.
    canvas.depth[edge] = np.where(empty, depth[edge], canvas.depth[edge])


def _color(look, parameter):
    channels = np.frombuffer(look, np.uint8, 3, 16+12*parameter).astype(np.float32)
    return np.maximum(8., (channels/255.)**(1/2.2)*255.)


def hairstyle(fetch, look):
    """Keep the original strand bounds for framing, independent of the side."""
    index = look[0x8f9]
    if index == 54 or look[0x90c] == 255:
        return ()
    if index > 55:
        raise ValueError('Unknown hair style')
    model = 'DLC_HAIR_0001' if index == 55 else f'CC_HAIR_{index+1:04d}'
    return tuple(_meshes(fetch(f'R_G1M[{model}]')))


def _cape_clearance(xyz):
    # Let long locks fall over the cloth below the jaw. Keep roots and
    # the attachment above each shoulder in the original bind pose.
    x,y,z=xyz.T
    drop=np.clip((146.-y)/7.,0.,1.)
    forward=np.clip((z+4.)/5.,0.,1.)
    shift=drop*drop*(3.-2.*drop)
    return xyz+np.column_stack((shift*np.tanh(x/4.)*.55,
                               shift*forward*.65,
                               shift*(forward*5.7-2.0)))


def draw_hair(fetch, look, draw, meshes=None, *, cape=False):
    """Draw into the same depth buffer as the face. The saved ID is zero based."""
    if meshes is None:
        meshes = hairstyle(fetch,look)
    if not meshes:
        return
    index = look[0x8f9]
    alpha, value = _maps(fetch(_material(index,'alb')),fetch,index)
    color = _color(look, 84)
    # Ease contrast on pale dyes so highlights keep individual fibers.
    silver = np.clip((color.max()-128)/66.,0,1)
    value = 1.+(value-1.)*(1-.56*silver)
    canvas = getattr(draw, "__self__", None)
    facing = getattr(canvas, "side", 1)
    angle, side = alignment(index, facing)
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    turn = np.array([[side*c, 0, s], [0, 1, 0], [-side*s, 0, c]], np.float32)
    blend = hasattr(canvas, 'depth') and hasattr(canvas, 'color')
    if blend:
        depth, behind = canvas.depth.copy(), canvas.color.copy()
    for j, (xyz, faces, normal, uv, tangent) in enumerate(meshes):
        if cape and xyz[:,1].min()<146.:
            xyz=_cape_clearance(xyz)
        if angle or side < 0:
            xyz, normal, tangent = xyz @ turn.T, normal @ turn.T, tangent @ turn.T
        # These full-detail models have a visible solid hair tie (material
        # zero) on the first mesh. The other ties on 0051 fall below frame.
        if j == 0 and index in (8, 17, 47, 49, 50):
            shade = _shade(xyz, normal, _color(look, 85) + 24, side=facing)
            draw(xyz, faces, (shade+8).clip(0, 255))
            continue
        shade = _shade(xyz, normal, color, tangent,facing)
        draw(xyz, faces, shade, uv=uv, opacity=alpha, threshold=.24, brightness=value)
    if blend:
        _fringe(canvas, depth, behind)
