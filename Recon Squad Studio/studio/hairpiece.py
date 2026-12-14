"""Fit the creator's ribbon, flower and hairpin to the chosen hairstyle."""
import hashlib
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from decode_aot3_save import dec_archive
from hair import alignment, _meshes
from raster import VIEW, _sample


_TABLES = (
    (139, 0x34A37906C804E3A6, 14000, '4e8801ffb970e7e7f3ca3b4adae0f799fd61f4b1ed6ff9fe65ca4ccd995a041c'),
    (140, 0xFD372401CE4A3D15, 1080, 'b5b00eee96c400119124b2bc4ab94dcddef3cefb95be551251c8326a0da8ac3e'),
)


@lru_cache(maxsize=2)
def _placement_tables(game):
    """Read each style's authored mounting points from the installed game."""
    tables = []
    with (game/'asset/archive/data0.arc').open('rb') as f:
        for index, tag, size, digest in _TABLES:
            f.seek(32+index*32)
            entry = struct.unpack('<QIIQQ', f.read(32))
            if entry[:4] != (tag, 0xffffffff, 0, size) or entry[4] % 32:
                raise ValueError('Unsupported hair accessory tables')
            f.seek(entry[4])
            data = f.read(size)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError('Incompatible hair accessory placements')
            tables.append(dec_archive(data, game))
    return tuple(tables)


def _placement(p, game):
    style = p.data[0x8f9]
    piece = p.data[0x911]-171
    position = p.data[0x920]
    if style > 55 or position > 2 or not 0 <= piece < 3:
        return
    mounts, groups = _placement_tables(game)
    address = 2*(9*style+3*piece+position)
    index, = struct.unpack_from('<H', groups, address)
    if index == 0xffff:
        return
    x,y,z,rx,ry,rz,joint = struct.unpack_from('<6fI', mounts, 28*index)
    if joint != 783:
        return
    # Mounts are local to the head joint, whose X axis points forward.
    # Use the same portrait alignment applied to this hairstyle's mesh.
    ax,ay,az = np.radians([rx,ry,rz])
    u,v,w = np.cos([ax,ay,az])
    l,m,n = np.sin([ax,ay,az])
    rot = (np.array([[w,-n,0],[n,w,0],[0,0,1]])
           @ np.array([[v,0,m],[0,1,0],[-m,0,v]])
           @ np.array([[1,0,0],[0,u,-l],[0,l,u]]))
    angle, side = alignment(style,getattr(p,"side",1))
    co,si = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    align = np.array([[side*co,0,si],[0,1,0],[-side*si,0,co]])
    head = align @ p.worlds[8,:3]
    return head[:,:3] @ rot, head @ np.array([x,y,z,1.])


def _albedo(data):
    if (data[:8] != b'GT1G6600' or data[37:39] != b'\x59\x88'
            or struct.unpack_from('<II',data,204) != (len(data)-43688,43688)):
        raise ValueError('Unsupported hair accessory texture')
    return np.asarray(Image.frombytes('RGBA', (256,256), data[-43688:-10920],
                                      'bcn', (1,'BC1')), dtype='f')[:,:,:3]


def draw_hairpiece(c, p, fetch):
    """Render a saved hair accessory, respecting occlusion by the hairstyle."""
    part = p.data[0x911]
    if p.data[0x8fc] == 255:
        return
    if part not in (171,172,173):
        p.warnings.append('Unsupported hair accessory was omitted.')
        return
    game = Path(p.game) if hasattr(p,'game') else fetch.root.parents[2]
    placement = _placement(p, game)
    if placement is None:
        p.warnings.append('No matching hair accessory placement for this hairstyle.')
        return
    rot, origin = placement
    number = part-170
    suffix = '01' if number == 3 and p.data[0x8fc] == 3 else ''
    model = fetch(f'R_G1M[CC_ACC_{number:04d}]')
    tex = _albedo(fetch(f'R_G1T[MPR_Rumble_Character_CCACC{number:04d}_acc{suffix}_kidsalb]'))
    if number < 3:
        tex = tex*(p.color(179)+6)/125.
    else:
        tex = 2.*tex+8.
    def material(shade,u,v,*args):
        return shade[:,:1]*np.stack([_sample(ch,u,v) for ch in tex.transpose(2,0,1)],1) + shade[:,1:2]
    for xyz,faces,normal,uv,_ in _meshes(model):
        normal = normal @ rot.T
        lit = (normal @ [-.31*c.side,.74,.57]).clip(0,1)
        edge = 1.-np.abs(normal @ c.view).clip(0,1)
        half = (normal @ [-.64*c.side,.42,.644]).clip(0,1)
        spec = (150 if number == 3 else 37)*half**14 + 19*edge**3
        shade = np.column_stack((.61+.62*lit, spec, spec))
        c.draw(xyz @ rot.T + origin, faces, shade, uv=uv, shader=material)
