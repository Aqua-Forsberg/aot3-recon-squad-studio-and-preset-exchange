"""Apply the same per-scout joint transforms to the independent eye and brow parts."""
import struct
import numpy as np
from readrig import check, _streams, _palettes


def part_pose(data,chunks,worlds,part,points):
    start=data.rfind(b'MM1G0200')
    check(start>=0)
    count=struct.unpack_from('<I',data,start+12)[0]
    check(0<count<=1024)
    bind=np.frombuffer(data,'<f4',count*16,start+16).reshape((-1,4,4)).transpose(0,2,1)
    palettes=list(_palettes(chunks[6][::-1]))
    rows=np.frombuffer(chunks[8][0],'<u4').reshape(-1,14)
    stride,n,buf=list(_streams(chunks[4][::-1]))[part]
    check(n==len(points))
    # Eyebrow sets use either six explicit weights plus a remainder, or
    # eight explicit weights. Lash strips use two or four plus a remainder
    # for the 44/52 byte layouts, or four explicit weights at stride 48.
    if stride==36:
        weights=None
    else:
        cnt={44:2,48:4,52:4,56:6,60:8,64:6,68:8,72:8}[stride]
        weights=np.ndarray((n,cnt),'<f2',buffer=buf,offset=12,strides=(stride,2)).astype(float)
        if cnt==6 or stride in (44,52):
            weights=np.column_stack((weights,(1-weights.sum(1)).clip(0,1)))
        check(np.min(weights)>=0 and np.abs(weights.sum(1)-1).max()<.01)
        weights/=weights.sum(1,keepdims=True)
        codes=np.ndarray(weights.shape,'u1',buffer=buf,offset=12+cnt*2,strides=(stride,1))
        check((codes%3==0).all())
    moved=np.empty_like(points)
    seen=np.zeros(n,bool)
    for row in rows[rows[:,1]==part]:
        palette=palettes[row[2]]
        i,j=int(row[10]),int(row[10]+row[11])
        check(i<j<=n and not seen[i:j].any())
        matrices=worlds[palette[:,2]] @ bind[palette[:,0]]
        if weights is None:
            check(len(matrices)==1)
            transforms=matrices[0:1]
        else:
            transforms=np.einsum('vn,vnij->vij',weights[i:j],matrices[codes[i:j]//3])
        moved[i:j]=np.einsum('vij,vj->vi',transforms[:,:3,:3],points[i:j])+transforms[:,:3,3]
        seen[i:j]=True
    check(seen.all() and np.isfinite(moved).all())
    return moved
