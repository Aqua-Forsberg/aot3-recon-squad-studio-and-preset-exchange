"""Assemble the creator head, preserving the original skin and feature UVs."""
import numpy as np


def head_surfaces(rig,worlds,morph):
    """Locate the lid, lip and ear islands in bind space on each base head."""
    face,details=rig.surfaces
    x,y,z=details.xyz.T
    u,v=details.uv.T
    lids=(np.abs(x)>1)&(z>5.5)&(y>153)&(y<157.5)
    lips=(np.abs(u-.5)<.087)&(v>.495)&(v<.56)&(z>3.)
    ears=(np.abs(x)>7.)&(y>152.)&(np.abs(z)<2.5)
    mask=lids|lips|ears
    indices=np.cumsum(mask,dtype=np.int32)-1+len(face.xyz)
    triangles=[face.triangles]
    for region,count in ((lids,152),(lips,179),(ears,352)):
        selected=region[details.triangles].all(axis=1)
        if selected.sum()!=count:
            raise ValueError('Unrecognized detail geometry in creator head')
        triangles.append(indices[details.triangles[selected]])
    uv=np.vstack((face.uv,details.uv[mask]))
    if uv.min()<0 or uv.max()>1.01:
        raise ValueError('Invalid head texture coordinates')
    rest=np.vstack((face.xyz,details.xyz[mask]))
    pose=np.vstack((face.skin(worlds,morph),details.skin(worlds,morph)[mask]))
    normals=np.vstack((face.directions(worlds,morph),details.directions(worlds,morph)[mask]))
    return rest,pose,np.vstack(triangles),uv.clip(0,.99999),normals,len(triangles[-1])
