"""Read character creator geometry from the installed game archives."""
from pathlib import Path
import json
import struct
import zlib
import numpy as np

INDEX = json.loads(Path(__file__).with_name('portrait_models.json').read_bytes())


class Models:
    def __init__(self,game):
        self.root = (Path(game) / 'asset/fdata/release').resolve()

    def __call__(self,name):
        key,path,pos,n,decoded = INDEX[name]
        ref = (self.root / path).resolve()
        if self.root not in ref.parents or ref.suffix != '.fdata' or not (
                0 <= pos and 48 <= n < 24_000_000 and (0 < decoded < 32_000_000 or
                (name=="R_G1T[CharacterCreate_02_Compact_pb2warray2]" and
                 key==4042273554 and decoded==48234568))):
            raise ValueError('Invalid portrait model path or size')
        with ref.open('rb') as f:
            f.seek(pos)
            b = f.read(n)
        if len(b) != n:
            raise ValueError('Incomplete character model')
        mark,size,body,plain,_,rid,_,flags = struct.unpack_from('<8sQQQIIII', b)
        if (mark,size,plain,rid) != (b'IDRK0000',n,decoded,key) or not 1 <= body <= n-48:
            raise ValueError('Character creator files differ from the supported version')
        if not flags & 0x400000:
            if body != plain:
                raise ValueError('Invalid uncompressed character asset')
            return b[-body:]
        raw = bytearray()
        at = n-body
        while len(raw)<plain:
            at+=10
            part = b[at:at+0x4400]
            unpack = zlib.decompressobj()
            out = unpack.decompress(part,0x4001)
            if not unpack.eof or not 0 < len(out) <= 0x4000:
                raise ValueError('Invalid character model chunk')
            raw.extend(out)
            at+=len(part)-len(unpack.unused_data)
        if len(raw)!=plain:
            raise ValueError('Invalid character model size')
        return bytes(raw)


def face_mesh(fetch,look,with_uv=False):
    """Use only the head surface in the neutral model, without the animation rig."""
    kind=look[0x90b]
    if kind>6:
        raise ValueError(f'Unsupported face part {kind}')
    data=fetch(f'R_G1M[CC_FACE_{kind:04d}]')
    pos=data.rfind(b'GM1G5400')
    if pos<0 or data[pos+12:pos+16]!=b'DX11':
        raise ValueError('Unexpected face geometry')
    sections={}
    offset=pos+48
    for _ in range(9):
        key,size,count=struct.unpack_from('<3I',data,offset)
        if size<12 or offset+size>len(data) or count>128:
            raise ValueError('Unexpected face sections')
        sections[key]=(offset+12,count)
        offset+=size
    offset,count=sections[0x10004]
    for j in range(count):
        _,stride,number,_=struct.unpack_from('<4I',data,offset)
        if stride==20 and 1800<=number<=2600:
            xyz=np.ndarray((number,3),'<f4',buffer=data,offset=offset+16,strides=(stride,4)).copy()
            if with_uv:
                from skin import face_uv
                uv=face_uv(data,offset,number)
            break
        offset+=16+number*stride
    else:
        raise ValueError('Missing face surface')
    offset,count=sections[0x10007]
    for k in range(count):
        n,bits,_=struct.unpack_from('<3I',data,offset)
        if bits!=16 or n>100000:
            raise ValueError('Unsupported face index buffer')
        if k==j:
            tri=np.frombuffer(data,'<u2',n,offset+12).reshape(-1,3)
            if np.isfinite(xyz).all() and tri.max()<number and xyz[:,1].min()>120 and xyz[:,1].max()<180:
                return (xyz,tri,uv) if with_uv else (xyz,tri)
            break
        offset=(offset+12+2*n+3)&~3
    raise ValueError('Missing face triangles')
