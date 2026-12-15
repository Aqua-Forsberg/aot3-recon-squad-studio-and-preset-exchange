"""Fit the locally installed creator accessories into Studio's portrait camera."""
import struct
import numpy as np
from raster import CA, SA, VIEW
from PIL import Image



_GOGGLES = 'R_G1T[MPR_Rumble_Character_M0100HeroM_goggles_kidsalb]'


def _goggles(c, p, fetch, body):
    if not p.data[0x904] & 2:
        return
    from uniform import _surfaces, _fit
    raw = fetch(_GOGGLES)
    if (raw[:8] != b'GT1G6600' or raw[37:39] != b'\x59\xaa' or
            struct.unpack_from('<II',raw,316) != (len(raw)-43688,43688)):
        raise ValueError('Unsupported goggle material')
    tex = Image.frombytes('RGBA', (256,256), raw[-43688:-10920], 'bcn', (1,'BC1'))
    pigment = np.asarray(tex)[:, :, :3].astype(np.float32)
    # Select the strap length and collar clearance for the current top.
    mask = fetch(_GOGGLES.replace('kidsalb','kidsccr'))
    if (mask[:8]!=b'GT1G6600' or mask[37:39]!=b'\x5f\xaa' or
            struct.unpack_from('<II',mask,1028)!=(len(mask)-65520,65520)):
        raise ValueError('Unsupported goggle dye mask')
    red = Image.frombytes('RGBA',(128,128),mask[-21840:-5456],'bcn',(7,'BC7'))
    coverage = np.asarray(red)[:,:,0].astype(np.float32)/255.
    frame = (6 if p.female else 11)
    frame += (2 if p.data[0x904]&1 else 0)
    if p.data[0x908] not in (2,4):
        frame += 4
    for j, (xyz, faces, n, uv) in enumerate(_surfaces(body, (frame,frame+1))):
        light = (n @ np.array([-.31*c.side,.74,.57], np.float32)).clip(0,1)
        view = (n @ c.view).clip(0,1)
        half = (n @ np.array([-.64*c.side,.42,.644], np.float32)).clip(0,1)
        xyz = _fit(xyz,p)
        if j == 0:
            u, v = ((uv*256).astype(int) % 256).T
            dye = pigment[v, u]
            brass = ((dye[:,0]-dye[:,2])/10.).clip(0,1)
            shade = (dye*2.15+9) * (.7+.75*light[:,None])
            # Only the red channel of the creator's material mask takes dye.
            weight = coverage[v//2,u//2,None]
            shade *= 1.+weight*((p.color(175)+8.)/44.-1.)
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


# The expansion models use the same head and neck space as the base rig.
# The first three pieces use different islands of a shared metal atlas.
_DLC = {
    201: ((1,3), ('DLC0001MikasaSchool_ring',)),
    202: ((1,3), ('DLC0001MikasaSchool_ring',)),
    203: ((0,1), ('DLC0001MikasaSchool_ring',)),
    204: ((0,1), ('DLC0001MikasaSchool_choker_acc',)),
    205: ((0,1), ('DLC0002ArminSchool_glasses',)),
    206: ((0,1), ('DLCACC0006_acc_l','DLCACC0006_acc_r')),
    207: ((0,1,2), ('DLCACC0007_glasses','DLCACC0007_wings')),
}


def _dlc_material(fetch, name):
    raw=fetch(f'R_G1T[MPR_Rumble_Character_{name}_kidsalb]')
    table={0x88:204,0x99:236}.get(raw[38]) if len(raw)>=244 else None
    if (not table or raw[:8]!=b'GT1G6600' or raw[37]!=0x59 or
            struct.unpack_from('<II',raw,table)!=(len(raw)-43688,43688)):
        raise ValueError('Unsupported accessory material')
    tex=Image.frombytes('RGBA',(256,256),raw[-43688:-10920],'bcn',(1,'BC1'))
    return np.asarray(tex,dtype=np.float32)[:,:,:3]


def expansion(fetch,p,part):
    from uniform import _surfaces
    pieces,materials=_DLC[part]
    try:
        raw=fetch(f'R_G1M[DLC_ACC_{part-200:04d}]')
        meshes=list(_surfaces(raw,pieces))
        maps=[_dlc_material(fetch,mat) for mat in materials]
        return raw, meshes, maps
    except (OSError, KeyError, ValueError, IndexError, struct.error):
        p.warnings.append(f'DLC accessory {part-200} is unavailable for this portrait.')
        return None


def draw_choker(c,p,fetch):
    outfit=expansion(fetch,p,204)
    if outfit is None:
        return
    _,meshes,maps=outfit
    for xyz,faces,n,uv in meshes:
        u,v=((uv*256).astype(int)%256).T
        base=maps[0][v,u]
        light=(n@np.array([-.38*c.side,.69,.61])).clip(0,1)
        edge=(1.-np.abs(n@c.view).clip(0,1))**3
        shade=base*(.55+.65*light[:,None])+16*edge[:,None]
        c.draw(xyz,faces,shade)
