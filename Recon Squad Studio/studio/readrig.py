"""Read-only CC_FACE rig, pose table and skinning from decoded local game data.

Column-vector convention. Pass resolved world matrices from the game to
Surface.skin, or its already composed final skinning matrices to Surface.pose.
The reader does not guess which facial pose channels the game evaluates.
"""
import struct
from dataclasses import dataclass
import numpy as np


def check(ok):
    if not ok:
        raise ValueError('Unexpected CC_FACE structure')


def world_matrices(bones):
    """Local scale, XYZW rotation and translation to world matrices."""
    w = np.tile(np.eye(4), (len(bones), 1, 1))
    x,y,z,t = bones['quat'].T.astype(float)
    w[:,:3,0] = np.array([1-2*(y*y+z*z), 2*(x*y+t*z), 2*(x*z-t*y)]).T
    w[:,:3,1] = np.array([2*(x*y-t*z), 1-2*(x*x+z*z), 2*(y*z+t*x)]).T
    w[:,:3,2] = np.array([2*(x*z+t*y), 2*(y*z-t*x), 1-2*(x*x+y*y)]).T
    w[:,:3,:3] *= bones['scale'][:,None,:]
    w[:,:3,3] = bones['pos'][:,:3]
    for i, parent in enumerate(bones['parent']):
        check(-1 <= parent < i)
        if parent >= 0:
            w[i] = w[parent] @ w[i]
    return w


def _chunks(data, start):
    check(data[start:start+8] == b'GM1G5400')
    p = start+48
    for i in range(1,10):
        k,n,c = struct.unpack_from('<3I',data,p)
        check(k == 65536+i and 12 <= n <= len(data)-p and c <= 128)
        yield i, (c,memoryview(data)[p+12:p+n])
        p += n


def _streams(section):
    n,data = section
    p = 0
    for _ in range(n):
        _,s,l,_ = struct.unpack_from('<4I',data,p)
        p += 16
        check(0 < s <= 128 and 0 < l <= 65536 and p+s*l <= len(data))
        yield s,l,data[p:p+s*l]
        p += s*l


def _triangles(section):
    count,data = section
    start = 0
    for _ in range(count):
        size,bits,_ = struct.unpack_from('<3I', data, start)
        start += 12
        check(bits == 16 and 0 < size <= 300000 and size % 3 == 0
              and start + size*2 <= len(data))
        yield np.frombuffer(data,'<u2',size,start).reshape(-1,3)
        start = (start + size*2 + 3) & ~3


def _palettes(section):
    n,data = section
    p = 0
    for _ in range(n):
        l, = struct.unpack_from('<I',data,p)
        p += 4
        check(l <= 512)
        yield np.frombuffer(data,'<u4',l*3,p).reshape(l,3)
        p += l*12


def _deltas(data, block, count, normals):
    magic,size,table,layout,n = struct.unpack_from('<8sIHHI',data,block)
    check(magic == b'PH1G0100' and n == 14 and block+size <= len(data))
    result = np.zeros((n,count,3), np.float32)
    directions = np.zeros_like(result)
    for i in range(n):
        model = block + struct.unpack_from('<I',data,block+table+4*i)[0]
        extent, = struct.unpack_from('<I',data,model+8)
        check(data[model:model+8] == b'_M1G9300' and model+extent<=block+size)
        g = data.find(b'GM1G5400',model,model+extent)
        check(g>=model)
        (stride,num,b), = list(_streams(dict(_chunks(data,g))[4]))
        check(stride == 24)
        ids = np.ndarray(num,'<u4',buffer=b,offset=20,strides=(stride,))
        check(ids.max()<count and len(np.unique(ids))==num)
        result[i,ids] = np.ndarray((num,3),'<f4',buffer=b,strides=(stride,4))
        # Positions are relative, but the packed directions are unit
        # normals at the target. Store differences for additive blending.
        target = np.ndarray((num,3),'<f2',buffer=b,offset=12,strides=(stride,2))
        directions[i,ids] = target.astype('f')-normals[ids]
    check(np.isfinite(result).all() and np.isfinite(directions).all())
    return result, directions


@dataclass
class Surface:
    layout: int
    xyz: np.ndarray
    joints: np.ndarray
    inverse: np.ndarray
    indices: np.ndarray
    weights: np.ndarray
    deltas: np.ndarray
    triangles: np.ndarray
    uv: np.ndarray

    normals: np.ndarray
    normal_deltas: np.ndarray

    def directions(self, worlds, morph):
        n = self.normals+np.einsum('m,mvj->vj', morph, self.normal_deltas)
        palette = (np.asarray(worlds)[self.joints] @ self.inverse)[:,:3,:3]
        transform = np.einsum('vn,vnij->vij', self.weights, palette[self.indices])
        posed = np.einsum('vij,vj->vi', transform, n)
        return (posed/np.maximum(np.linalg.norm(posed,axis=1,keepdims=True),1e-8)).astype('f')

    def skin(self, worlds, morph=None):
        return self.pose(np.asarray(worlds)[self.joints] @ self.inverse, morph)

    def pose(self, palette, morph=None):
        """Final matrices in local palette order, shape (N,3,4) or (N,4,4)."""
        palette = np.asarray(palette)
        check(palette.shape in ((len(self.joints),3,4),(len(self.joints),4,4)))
        xyz = self.xyz
        if morph is not None:
            check(np.shape(morph) == (len(self.deltas),))
            xyz = xyz + np.einsum('m,mvj->vj', morph, self.deltas)
        blended = np.einsum('vn,vnij->vij', self.weights, palette[self.indices,:,:4])
        return (np.einsum('vij,vj->vi', blended[:,:3,:3],xyz)+blended[:,:3,3]).astype('f')


class Rig:
    def __init__(self,data):
        hdr,main,table,n = struct.unpack_from('<8sIHH',data)
        check(hdr == b'_H1G2200' and n==2 and data[main:main+8]==b'_M1G9300')
        s = data.index(b'SM1G2300',main)
        m = data.index(b'MM1G0200',s)
        g = data.index(b'GM1G5400',m)
        delta,_,nb,nr = struct.unpack_from('<2I2H',data,s+12)
        check(nb==449 and nr==1304)
        self.remap = np.frombuffer(data,'<u2',nr,s+28)
        dtype = [('scale','<3f4'),('parent','<i4'),('quat','<4f4'),('pos','<4f4')]
        self.bones = np.frombuffer(data,dtype,nb,s+delta)
        self.worlds = world_matrices(self.bones)
        nm, = struct.unpack_from('<I',data,m+12)
        binds = np.frombuffer(data,'<f4',nm*16,m+16).reshape((-1,4,4)).transpose(0,2,1)
        chunks = dict(_chunks(data,g))
        streams = list(_streams(chunks[4]))
        palettes = list(_palettes(chunks[6]))
        triangles = list(_triangles(chunks[7]))
        rows = np.frombuffer(chunks[8][1],'<u4').reshape(-1,14)
        self.surfaces = []
        for i in range(n):
            block, = struct.unpack_from('<I',data,table+4*i)
            layout, = struct.unpack_from('<H',data,block+14)
            row, = rows[rows[:,1]==layout]
            palette = palettes[row[2]]
            first = layout+i
            stride,num,a = streams[first]
            stride2,num2,b = streams[first+1]
            check(stride==20 and stride2 in (48,56) and num==num2==row[11])
            xyz = np.ndarray((num,3),'<f4',buffer=a,strides=(20,4))
            weights = np.ndarray((num,8),'<f2',buffer=b,strides=(stride2,2)).astype(float)
            code = '<u2' if stride2==56 else 'u1'
            ix = np.ndarray((num,8),code,buffer=b,offset=16,strides=(stride2,np.dtype(code).itemsize))
            check((ix%3==0).all() and (ix//3).max()<len(palette))
            check(np.min(weights)>=0 and np.abs(weights.sum(1)-1).max()<.002)
            weights /= weights.sum(1,keepdims=True)
            tri = triangles[layout]
            uv = np.ndarray((num,2),'<f2',buffer=b,offset=stride2-12,
                            strides=(stride2,2)).astype(np.float32)
            check(tri.max() < num and np.isfinite(uv).all())
            normals = np.ndarray((num,3),'<f2',buffer=a,offset=12,
                                 strides=(stride,2)).astype('f')
            check(np.isfinite(normals).all())
            morphs,directions = _deltas(data,block,num,normals)
            self.surfaces.append(Surface(layout,xyz,palette[:,2],binds[palette[:,0]],
                                 ix//3,weights,morphs,tri,uv,normals,directions))


def read_poses(data, rig):
    """Sparse channel rows. No assumed Euler order or slider correspondence."""
    magic,size,start,_,stride,n,bones,records,_ = struct.unpack_from('<8sI4H3I',data)
    check(magic==b'1FPO0011' and size==len(data) and start==32 and stride==48)
    tail = start + (n+1)*bones*4
    check(tail+records*stride==size)
    rows = np.frombuffer(data,'<u4',(n+1)*bones,start).reshape(bones,n+1)
    bone,pose = np.nonzero(rows[:,1:])
    offsets = rows[bone,pose+1]+start
    check(np.array_equal(np.sort(offsets),np.arange(tail,size,stride)))
    dtype = [('scale','<3f4'),('channel','<u4'),('euler','<4f4'),('pos','<4f4')]
    values = np.frombuffer(data,dtype,records,tail)[(offsets-tail)//stride]
    check(np.array_equal(values['channel'],pose))
    joints = rig.remap[rows[bone,0]]
    check(joints.max()<len(rig.bones))
    return joints, values
