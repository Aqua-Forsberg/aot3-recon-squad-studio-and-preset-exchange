"""Reconstruct local creator transforms from the installed FaceEdit assets.

Reads only the explicit vector constants and bone tables. No commands from
the game files are executed. This is a geometric reconstruction, with the
engine's Euler order and any additional animation layers unverified.
"""
import re
import struct
import numpy as np
from readrig import Rig, world_matrices, check

_GROUPS = ('Cheek','Chin','Jaw','Forehead','Eyebrow','Eye','Nose','Mouth','Ear','Hairline')
# Parameter ids in data0.arc creator table 115, ordered by snapshot slot.
_PARAMS = dict(zip((
    0xe528372d,0x3ab3c568,0x1ff53429,0x0536a2ea,0xdf0b53d5,0x8d88d14a,
    0x6bab7ed6,0x8732ad97,0xc5605eca,0x282151f9,0x16db0899,0x1664a29a,
    0x15ee3c9b,0xc44b79a8,0x8d4c70e9,0x564d682a,0x544f6ab2,
    0x3c76ede4,0x4e6f2f09,0xd8f508c8,0xc3e9554a,0xa83dbb9c,0x47bdc175,
    0xc7edcc23,0x3c5f39f9,0x8a753705,0x98ba9e79,0x8e58a389,0x96ac19f9,
    0x57599aca,0xc6b80240,0x7e3ee0e7,0xe532c509,0xe9d8e48f,0x3f6fbee8,
    0xb6f85f06,0x3ad8bc51,0x0d0021f2,0x56d9166c,0xc99e64eb,0xa53ae69f,
    0x799a1718,0x6c6826b6,0x28c55341,0x302a8860,
    0x5bad256b,0xd3b79480,0xdf03fe43,0xcf78df4e,0x6ba42944,0x8d817bb8,
    0x4757111f,0x8b85ba5c,0x7d40d9da,0x0d90ee85,0x61227909,0xe5a2ef95,
    0xf3f94976,0xfd21c76b,0x4c79dd64,
    0x3042530e,0xcdee72a9,0xd8506d99,0xca0b0625,0x6bd05d03,0xd7f3804b,
    0x6926c95e,0xc44c8468,0x4663e7ca),
    (*range(5,22), *range(24,32), *range(33,53), *range(66,81), *range(161,170))))

_HEAD = re.compile(rb'\x3e\0\x01\0(..)\x3d\0\x01\0..\x02\0\x03\0\x03\0'
                   rb'\x3e\0\x01\0\x03\0\x3e\0\x01\0\x04\0\x29\0(.{4})\x2a\0\x1b\0',re.S)
_VEC = re.compile(rb'\x29\0\x0f\0\0\0\x2e\0\x04\0(.{16})',re.S)
_IDS = re.compile(rb'\x2c\0(..)\0\0',re.S)
_TYPE = {(142,202,446,506): 'T', (142,202,514,606): 'R',
         (142,202,430,614,674): 'S', (254,314,436,496,898): 'TR',
         (254,314,436,496,814,998): 'TS'}


def _read_rules(data):
    check(data[:8]==b'_DOK0000')
    tables = []
    for m in _IDS.finditer(data):
        n = int.from_bytes(m[1],'little') - 1
        if not (1 <= n <= 64 and m.start()+8+4*n <= len(data)):
            continue
        keys = struct.unpack_from(f'<{n}I',data,m.start()+8)
        if min(keys)>=600 and max(keys)<900:
            tables.append(keys)
    check(len(tables)==1)
    heads = list(_HEAD.finditer(data))
    for i,head in enumerate(heads):
        joint = int.from_bytes(head[1],'little')-5
        param = _PARAMS[int.from_bytes(head[2],'little')]
        check(0 <= joint < len(tables[0]))
        off = head.start()+30
        end = heads[i+1].start() if i+1<len(heads) else len(data)
        v = {m.start()-off:struct.unpack('<4f',m[1]) for m in _VEC.finditer(data,off,end)}
        check(tuple(v) in _TYPE)
        for j,op in enumerate(_TYPE[tuple(v)]):
            pair = np.asarray(list(v.values())[2*j:2*j+2])[:,:3]
            check(np.isfinite(pair).all() and np.abs(pair).max()<10)
            yield param,tables[0][joint],op,pair


def _multiply(a,b):
    x,y,z,w=a
    i,j,k,l=b
    return np.array([w*i+x*l+y*k-z*j,w*j+y*l+z*i-x*k,
                     w*k+z*l+x*j-y*i,w*l-x*i-y*j-z*k])


def _rotate(f):
    x,y,z = np.sin(f*.5)
    a,b,c = np.cos(f*.5)
    return np.array([x*b*c-a*y*z,a*y*c+x*b*z,a*b*z-x*y*c,a*b*c+x*y*z])


def creator_pose(fetch, look, rig=None):
    """Return rig, adjusted structured bones, [449,4,4] worlds, [14] morph weights."""
    check(len(look)==0x970 and look[0x90b]<=6)
    if rig is None:
        rig = Rig(fetch(f'R_G1M[CC_FACE_{look[0x90b]:04d}]'))
    out = rig.bones.copy()
    values = np.ndarray(190,'<f4',buffer=look,offset=12,strides=(12,))
    seen = set()
    for group in _GROUPS:
        data = fetch('RtRigEnt.CharacterCreate.FaceEdit'+group+'.mud')
        for param,logical,op,pair in _read_rules(data):
            value = float(values[param])
            seen.add(param)
            j = rig.remap[logical]
            check(j < len(out) and -4 <= value <= 4)
            if not value:
                continue
            delta = pair[int(value<0)] * value
            if op=='T':
                out['pos'][j,:3] += delta
            elif op=='R':
                q = _multiply(out['quat'][j],_rotate(delta))
                out['quat'][j] = q / np.linalg.norm(q)
            else:
                out['scale'][j] *= 1+delta
    check(seen==set(_PARAMS.values()))
    # One-hot nonzero blend slots from the PRESET_* FaceEditBlendShape records.
    morph = np.zeros(14,np.float32)
    for offset,options,start in ((0x8f3,(4,7,10,12),0),(0x8f7,(2,3,4,5,6),4),
                                  (0x8f6,(7,8,9,10,11),9)):
        if look[offset] in options:
            morph[start+options.index(look[offset])] = 1.
    return rig,out,world_matrices(out),morph
