"""Fit the creator's eyewear meshes to a scout's neutral portrait."""
import struct
import numpy as np
from PIL import Image

from hair import _chunks, _meshes
from raster import VIEW


_BASE = 'R_G1T[MPR_Rumble_Character_'
_FRAME = {175:'CCACC0005_acc', 176:'CCACC0006_goggle', 177:'CCACC0007_acc',
          180:'M0012Hans_eyeglass', 181:'M0012Hans_eyeglass'}
SUPPORTED_EYEWEAR = frozenset(_FRAME)
DLC_EYEWEAR = frozenset((205,207))


def _texture(fetch, part):
    """Base color for the patch, goggles, monocle and wire frames."""
    data = fetch(_BASE + _FRAME[part] + '_kidsalb]')
    if part in (180,181):
        size, bc, layout, offset, tail = 128, 7, b'\x5f\xaa', 404, 21840
    else:
        size, bc, layout, offset, tail = 256, 1, b'\x59\x88', 204, 43688
    if (data[:8] != b'GT1G6600' or data[37:39] != layout or
            len(data) < offset+8+tail or
            struct.unpack_from('<II',data,offset) != (len(data)-tail,tail)):
        raise ValueError('Unsupported eyewear texture')
    tex = Image.frombytes('RGBA',(size,size),data[-tail:],'bcn',(bc,f'BC{bc}'))
    return np.asarray(tex,np.float32)[:,:,:3]


def _patch(raw):
    # The first two buffers are cloth simulation guides in local space.
    # Only buffer 2 contains the posed patch and straps.
    chunks = _chunks(raw)
    verts,nv = chunks[4]
    indices,ni = chunks[7]
    if nv != 3 or ni != 3:
        raise ValueError('Unexpected eyepatch geometry')
    v = t = 0
    for expected in (128,128,56):
        _, stride, count, _ = struct.unpack_from('<4I',verts,v)
        length, width, _ = struct.unpack_from('<3I',indices,t)
        if (stride != expected or not 1 <= count <= 65536 or width != 16
                or not 1 <= length <= 300000 or length % 3
                or v+16+stride*count > len(verts) or t+12+length*2 > len(indices)):
            raise ValueError('Invalid eyepatch data')
        v0, t0 = v+16, t+12
        v, t = v0+stride*count, (t0+length*2+3)&~3
    def field(offset, cols, dtype):
        return np.ndarray((count,cols),dtype,buffer=verts,offset=v0+offset,
                          strides=(stride,np.dtype(dtype).itemsize)).astype(np.float32)
    xyz, normal, uv = field(0,3,'<f4'),field(32,3,'<f2'),field(44,2,'<f2')
    faces = np.frombuffer(indices,'<u2',length,t0).reshape(-1,3)
    if (faces.max() >= count or not np.isfinite(xyz).all() or np.abs(xyz).max() > 200
            or not np.isfinite(normal).all() or not np.isfinite(uv).all()):
        raise ValueError('Invalid eyepatch mesh')
    yield xyz,faces,normal,uv,None


def _glass(c, p, fetch, part, xyz, faces, normal):
    # Depth-test both faces of the glass, then blend only the nearest sample.
    # Do not let a transparent lens cast an opaque outline across the eye.
    if part in (180,181,207):
        variant = ('M0012Hans_glass_BLEND' if part == 180 else
                   ('CCACC0011_glass_01_BLEND' if p.data[0x8fd] == 15
                    else 'CCACC0011_glass_BLEND'))
        data = fetch(_BASE + variant + '_kidsalb]')
        if data[:8] not in (b'GT1G6600',b'GT1G0600') or data[37:39] != b'\1\0':
            raise ValueError('Unsupported lens color')
        color = np.frombuffer(data[-4:],np.uint8).astype(np.float32)
        tint, opacity = color[:3], color[3]/255.
        if p.data[0x8fd] == 9:
            tint = tint*p.color(180)/200.
    else:
        tint = np.array([53,70,89] if part == 176 else [116,144,157],np.float32)
        opacity = .46 if part == 176 else .12
    # Keep only the nearest sample, including portions beyond the nose
    # silhouette, and let hair and other opaque surfaces occlude the rest.
    # The pre-resize Canvas buffer is premultiplied RGBA in [0,255] / [0,1].
    depth, previous = c.depth.copy(), c.color.copy()
    c.draw(xyz,faces,127.5*(normal+1.))
    y,x = np.nonzero(c.depth > depth)
    z = c.depth[y,x]
    n = c.color[y,x].astype(np.float32)/127.5-1.
    c.depth[y,x] = depth[y,x]
    c.color[y,x] = previous[y,x]
    # Interpolate the normals before shading so the glint follows the curve
    # of each lens even on the large, sparsely triangulated front surfaces.
    n /= np.maximum(np.linalg.norm(n,axis=1,keepdims=True),.001)
    view = np.abs(n @ c.view).clip(0,1)
    edge = (1.-view)**3
    sky = np.exp(-((n[:,1]+.27*c.side*n[:,0]+.10)/.049)**2)
    reflected = (12.+104.*sky+115.*edge)[:,None]
    rgb = (tint+reflected*np.array([.88,.97,1.],np.float32)).clip(0,255)
    alpha = np.clip(opacity+.20*sky+.23*edge,0,1)
    def composite_lens(final_depth, premult):
        keep = z > final_depth[y,x]
        dst = y[keep],x[keep]
        a = alpha[keep,None]
        layer = premult[dst]*(1.-a)
        layer[:,:3] += a*rgb[keep]
        layer[:,3:] += a
        premult[dst] = layer
    c.composite_lens = composite_lens


def draw_eyewear(c,p,fetch):
    """Draw the selected accessory after the eyes and before the hair."""
    part = p.data[0x912]
    if p.data[0x8fd] == 255:
        return
    if part in DLC_EYEWEAR:
        from accessories import expansion
        outfit = expansion(fetch,p,part)
        if outfit is None:
            return
        _, meshes, maps = outfit
    elif part in SUPPORTED_EYEWEAR:
        raw = fetch(f'R_G1M[CC_ACC_{part-170:04d}]')
        layers = _patch(raw) if part == 175 else _meshes(raw)
        meshes = [mesh[:4] for mesh in layers]
        maps = [_texture(fetch,part)]
    else:
        p.warnings.append('Unrecognized eyewear was omitted.')
        return
    for i,(xyz,faces,n,uv) in enumerate(meshes):
        if i >= len(maps):
            _glass(c,p,fetch,part,xyz,faces,n)
            continue
        texture = maps[i]
        u,v = ((uv*len(texture)).astype(int) % len(texture)).T
        base = texture[v,u]
        if part == 175:
            base = base*p.color(180)/200.
        light = (n @ np.array([-.31*c.side,.74,.57],np.float32)).clip(0,1)
        half = (n @ np.array([-.69*c.side,.43,.58],np.float32)).clip(0,1)
        shine = .7*half**14 + .3*light**10
        if part == 175:
            shine *= .08
        shade = base*(.67+.55*light[:,None]) + 126.*shine[:,None]
        c.draw(xyz,faces,shade)
