"""Model and pose creator earrings in the neutral portrait."""
import struct
import numpy as np
from PIL import Image

from hair import _chunks, _meshes
from readrig import check, _palettes
from raster import VIEW, _sample


# Accessory table 104, ear group. Both models have two albedo choices.
_STYLES = {10:(4,''), 11:(4,'01'), 12:(12,''), 13:(12,'01')}


def _texture(fetch, model, tone):
    key = f'R_G1T[MPR_Rumble_Character_CCACC{model:04d}_acc{tone}_kidsalb]'
    data = fetch(key)
    if (len(data) != 43900 or data[:8] != b'GT1G6600' or
            data[37:39] != b'\x59\x88' or
            struct.unpack_from('<II',data,204) != (212,43688)):
        raise ValueError('Unsupported earring material')
    tex = Image.frombytes('RGBA',(256,256),data[212:212+32768],'bcn',(1,'BC1'))
    return np.asarray(tex,np.float32)[:,:,:3]


def _hinges(raw, worlds):
    # Both sides have independent joints. The post has a 3:1 lobe-to-ear
    # weighting. The pendant's two extra physics joints only exist in the
    # accessory rig, so suspend its drop in the neutral bind pose.
    start = raw.rfind(b'MM1G0200')
    check(start >= 0)
    count, = struct.unpack_from('<I',raw,start+12)
    check(4 <= count <= 6 and start+16+count*64 <= len(raw))
    bind = np.frombuffer(raw,'<f4',count*16,start+16).reshape((-1,4,4)).transpose(0,2,1)
    palettes = list(_palettes(_chunks(raw)[6][::-1]))
    check(len(palettes) == 2)
    for side, palette in enumerate(palettes):
        check(len(palette) in (2,3) and np.array_equal(palette[:2,2],[287+side,291+side]))
        check(palette[:2,0].max() < count)
        rests = bind[palette[:2,0]]
        ear, lobe = worlds[palette[:2,2]] @ rests
        pivot = np.linalg.inv(rests[1])[:3,3]
        pose = .75*lobe + .25*ear
        check(np.isfinite(pose).all() and np.isfinite(pivot).all())
        yield pose, pivot


def _expansion_hinges(raw, worlds, part):
    start=raw.rfind(b'MM1G0200')
    check(start>=0)
    count,=struct.unpack_from('<I',raw,start+12)
    check(count==(8 if part==201 else 4) and start+16+count*64<=len(raw))
    bind=np.frombuffer(raw,'<f4',count*16,start+16).reshape((-1,4,4)).transpose(0,2,1)
    for i in range(2):
        j=i*(count//2)
        if part==201:
            transform=.55*(worlds[287+i]@bind[j+1])+.45*(worlds[291+i]@bind[j+3])
            rest=bind[j+1]
        elif part==203:
            rest=bind[j]
            transform=worlds[287+i]@rest
        else:
            rest=bind[j+1]
            transform=worlds[291+i]@rest
        pivot=np.linalg.inv(rest)[:3,3]
        check(np.isfinite(transform).all() and np.isfinite(pivot).all())
        yield transform,pivot


def draw_earpieces(c,p,fetch):
    style = _STYLES.get(p.data[0x8fe])
    if p.data[0x8fe]==255:
        return
    part=p.data[0x913]
    if part in (201,202,203,206):
        from accessories import expansion
        outfit=expansion(fetch,p,part)
        if outfit is None:
            return
        raw,meshes,maps=outfit
        # The upper cuffs follow the ear joint. Drops pivot at the lobe.
        hinges=_expansion_hinges(raw,p.worlds,part)
    elif style is not None and part==170+style[0]:
        model,tone=style
        raw = fetch(f'R_G1M[CC_ACC_{model:04d}]')
        maps=[_texture(fetch,model,tone)]
        meshes=_meshes(raw)
        hinges=_hinges(raw,p.worlds)
    else:
        p.warnings.append('Unsupported ear accessory was omitted.')
        return
    placement=p.data[0x921]
    for i,(mesh,(pose,pivot)) in enumerate(zip(meshes,hinges,strict=True)):
        if (placement==1 and pivot[0]<0) or (placement==2 and pivot[0]>0):
            continue
        xyz,faces,normal,uv = mesh[:4]
        texture=maps[i%len(maps)]
        # Pose the hinge about the ear post rather than a fixed screen point.
        # The free rotation is a portrait approximation, not a physics replay.
        angle = np.deg2rad(-40.*np.sign(pivot[0])) if part<200 else 0.
        si, co = np.sin(angle), np.cos(angle)
        turn = np.array([[co,0.,si],[0.,1.,0.],[-si,0.,co]], np.float32)
        rot = pose[:3,:3] @ turn
        xyz = (xyz-pivot) @ rot.T + (pose[:3,:3] @ pivot + pose[:3,3])
        normal = normal @ np.linalg.inv(rot)
        normal /= np.linalg.norm(normal,axis=1,keepdims=True).clip(1e-6)
        u,v = uv.T
        albedo = np.stack([_sample(ch,u,1.-v) for ch in texture.transpose(2,0,1)],axis=1)
        light = normal @ np.array([-.53*c.side,.59,.61],np.float32)
        edge = np.abs(normal @ c.view)
        value = .33 + .74*light.clip(0,1) + .36*(1-edge)**2
        shine = np.exp(-((light-.74)/.13)**2)+.55*np.exp(-((light+.43)/.15)**2)
        metal = albedo*value[:,None] + shine[:,None]*(albedo*.42+132.)
        c.draw(xyz,faces,metal)
