"""Fit the creator's selected facial hair meshes to the posed portrait."""
import struct
import zlib

import numpy as np
from PIL import Image, ImageFilter

from hair import _chunks, _meshes, _shade
from readrig import check, world_matrices, _streams, _palettes


# Creator part table 150: full beard, moustache, chin. The same 512 px
# strand atlas can supply several styles, each using its own UV islands.
_PARTS = ((0x90e, 157, 2, (1, 0, 3, 4)),
          (0x90f, 151, 0, (1, 2, 3)),
          (0x910, 154, 1, (1, 2, 2)))


def _texture(data):
    check(data[:8] == b'GT1G6600' and data[36:39] == b'\x50\x5f\x99'
          and struct.unpack_from('<2I', data, 72) == (2, 5))
    mip = np.empty((512, 512, 4), np.uint8)
    for tile in range(4):
        pos, size = struct.unpack_from('<2I', data, 172+8*tile)
        check(pos >= 220 and 4 < size <= len(data)-pos
              and struct.unpack_from('<I', data, pos)[0] == size-4)
        stream = zlib.decompressobj()
        buf = stream.decompress(data[pos+4:pos+size], 65537)
        check(stream.eof and len(buf) == 65536)
        x, y = 256*(tile%2), 256*(tile//2)
        mip[y:y+256, x:x+256] = np.asarray(
            Image.frombytes('RGBA', (256, 256), buf, 'bcn', (7, 'BC7')))
    alpha = mip[:, :, 3].astype('f')/255.
    strand = mip[:, :, 0].astype('f')
    check((alpha > .5).any())
    return alpha, (strand/max(float(strand[alpha > .5].mean()), 30.)).clip(.56, 1.49)


def _palettes_for_pose(data, p):
    s = data.index(b'SM1G2300')
    offset, _, nb, _ = struct.unpack_from('<IIHH', data, s+12)
    check(449 <= nb <= 477 and p.worlds.shape == (449, 4, 4))
    bones = np.frombuffer(data, [('scale','<3f4'), ('parent','<i4'),
                                 ('quat','<4f4'), ('pos','<4f4')], nb, s+offset)
    worlds = world_matrices(bones)
    m = data.index(b'MM1G0200', s)
    nm, = struct.unpack_from('<I', data, m+12)
    check(0 < nm <= 256)
    binds = np.frombuffer(data, '<f4', nm*16, m+16).reshape((-1,4,4)).transpose(0,2,1)
    # All ten styles share the first 445 joints with CC_FACE. Further
    # joints hang from those bones and follow their parent at rest.
    parent = np.arange(nb)
    for i in range(445, nb):
        j = bones['parent'][i]
        check(0 <= j < i)
        parent[i] = parent[j]
    correction = np.linalg.inv(worlds[:445])[parent] @ worlds
    return p.worlds[parent] @ correction, p.mouth.worlds[parent] @ correction, binds


def _pose(data, p):
    rest, closed, binds = _palettes_for_pose(data, p)
    chunks = _chunks(data)
    streams = _streams(chunks[4][::-1])
    palettes = _palettes(chunks[6][::-1])
    for mesh, (stride, count, buf), palette in zip(_meshes(data), streams, palettes, strict=True):
        xyz, faces, normal, uv, tangent = mesh
        check(stride in (56, 60, 68) and len(xyz) == count)
        n = 6 if stride == 56 else 8
        weights = np.ndarray((count, n), '<f2', buffer=buf, offset=12,
                             strides=(stride, 2)).astype('f')
        # 68-byte variant with 8-bit joints has two extra color sets.
        width = 2 if stride == 68 and len(palette) > 85 else 1
        ids = np.ndarray((count, n), '<u2' if width == 2 else 'u1', buffer=buf,
                         offset=12+2*n, strides=(stride, width))
        total = weights.sum(1, keepdims=True)
        check((ids % 3 == 0).all() and (ids//3).max() < len(palette)
              and (weights >= 0).all() and (abs(total-1) < .02).all())
        weights /= total
        check(palette[:,2].max() < len(rest) and palette[:,0].max() < len(binds))
        joints, bind = palette[:,2], binds[palette[:,0]]
        def skin(worlds):
            return np.einsum('vn,vnij->vij', weights,
                             (worlds[joints] @ bind).astype('f')[ids//3,:3])
        # Blend the same neutral mouth pose used for the face into the
        # upper lip, leaving the chin and sideburns in the creator pose.
        y, z = xyz[:,1], xyz[:,2]
        oral = (np.clip((151-y)*.9,0,1)*np.clip((z-4)*.5,0,1)
                * np.clip((y-145.8)*.72,0,1))
        transform = skin(rest)
        transform += (skin(closed)-transform)*oral[:,None,None]
        def rotate(v):
            return np.einsum('vij,vj->vi', transform[:,:,:3], v)
        yield rotate(xyz)+transform[:,:,3], faces, rotate(normal), uv, rotate(tangent)


def _stubble(c, depth, behind, color):
    """Keep short hairs legible below a pixel without outlining each one."""
    hit = c.depth > depth
    yy, xx = np.where(hit)
    if not len(xx):
        return
    radius = c.size/c.span*.108
    pad = int(3*radius)+1
    region = np.s_[max(0, yy.min()-pad):yy.max()+pad+1,
                   max(0, xx.min()-pad):xx.max()+pad+1]
    covered = hit[region]
    field = Image.fromarray(covered.astype(np.uint8)*255)
    soft = np.asarray(field.filter(ImageFilter.GaussianBlur(radius)), dtype='f')/255.
    # Only blend against occupied skin. Beyond the jaw the cards provide
    # the silhouette and must retain their own depth and transparency.
    inside = np.isfinite(depth[region])
    rgb = c.color[region]
    tinted = color*.6 + 8
    base = behind[region]
    contact = np.clip(soft*1.35,0,1)[:,:,None]
    lit = base*(1-contact)+tinted*contact
    rgb[inside] = (.56*lit[inside]+.44*rgb[inside]).clip(0,255)


def draw_beard(c, p, fetch):
    maps = {}
    for field, first, group, atlases in _PARTS:
        ix = p.data[field]-first
        if not 0 <= ix < len(atlases):
            if p.data[field]!=255:
                p.warnings.append('Unknown facial hair style was omitted.')
            continue
        model = fetch(f'R_G1M[CC_BEARD_{group:02d}_{ix+1:04d}]')
        atlas = atlases[ix]
        if atlas not in maps:
            maps[atlas] = _texture(fetch(f'R_G1T[MPR_Rumble_Character_CCBEARD_base{atlas:03d}_kidsalb]'))
        alpha, value = maps[atlas]
        color = np.maximum(12., p.color(84 if p.data[0x904] & 2 else 86))
        if atlas == 1:
            depth, behind = c.depth.copy(), c.color.copy()
        for xyz, faces, normal, uv, tangent in _pose(model, p):
            shade = _shade(xyz, normal, color, tangent,c.side)
            c.draw(xyz, faces, shade, uv=uv, opacity=alpha, threshold=.16 if atlas == 1 else .23,
                   brightness=value, bias=.04)
        if atlas == 1:
            _stubble(c, depth, behind, color)
