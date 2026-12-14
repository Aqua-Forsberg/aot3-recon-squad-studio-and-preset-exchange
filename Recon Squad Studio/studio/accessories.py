"""Fit the locally installed creator accessories into Studio's portrait camera."""
import struct
import numpy as np
from raster import CA, SA, VIEW
from PIL import Image



_GOGGLES = 'R_G1T[MPR_Rumble_Character_M0100HeroM_goggles_kidsalb]'


def _goggles(c, p, fetch, body):
    # The collar variants of the goggles are separate surfaces in the body
    # model. Studio pairs them with the hooded shirt and neck accessory.
    if p.data[0x915] != 2 or p.data[0x914] == 255:
        return
    from uniform import _surfaces
    raw = fetch(_GOGGLES)
    if (raw[:8] != b'GT1G6600' or raw[37:39] != b'\x59\xaa' or
            struct.unpack_from('<II',raw,316) != (len(raw)-43688,43688)):
        raise ValueError('Unsupported goggle material')
    tex = Image.frombytes('RGBA', (256,256), raw[-43688:-10920], 'bcn', (1,'BC1'))
    pigment = np.asarray(tex)[:, :, :3].astype(np.float32)
    frame = 8 if p.female else 13
    for j, (xyz, faces, n, uv) in enumerate(_surfaces(body, (frame,frame+1))):
        light = (n @ np.array([-.31*c.side,.74,.57], np.float32)).clip(0,1)
        view = (n @ c.view).clip(0,1)
        half = (n @ np.array([-.64*c.side,.42,.644], np.float32)).clip(0,1)
        if j == 0:
            u, v = ((uv*256).astype(int) % 256).T
            dye = pigment[v, u]
            brass = ((dye[:,0]-dye[:,2])/10.).clip(0,1)
            shade = (dye*2.15+9) * (.7+.75*light[:,None])
            shine = .65*half**13 + .36*light**8 + .20*(1-view)**3
            shade += np.array([190.,162.,117.])*((.6+brass)*shine+.19*brass)[:,None]
            c.draw(xyz, faces, shade)
        else:
            # Translucent glass over the jacket, with a reflection that
            # follows the curve of each lens.
            previous = c.color.copy()
            old_depth = c.depth.copy()
            sky = np.exp(-((n[:,1]-.12)/.085)**2)
            glass = np.array([46.,55.,68.])+(sky*103 + light*58 + (1.-view)*28)[:,None]
            c.draw(xyz, faces, glass)
            visible = c.depth > old_depth
            c.color[visible] = .72*c.color[visible] + .28*previous[visible]


def draw_accessories(c, p, fetch, body):
    """Draw after the uniform, before hair, under the same depth test."""
    _goggles(c, p, fetch, body)
