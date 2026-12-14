"""Render a recruit's portrait from its saved appearance.

The installed character creator supplies the meshes and rig. Studio
poses the face in a neutral expression and projects it with a fixed
camera and lighting setup for the roster and minimap.
"""
import math
from struct import unpack_from
import numpy as np
from raster import CA, SA, VIEW
from portrait_model import Models, face_mesh
from raster import Canvas


class Look:
    def __init__(self,data):
        if len(data)!=0x970 or data[0x8f0]>1:
            raise ValueError('Invalid portrait data')
        self.data=data
        self.warnings=[]
        self.female=data[0x8f0]
        self.params=[unpack_from('<ifI',data,8+12*j) for j in range(190)]
        self.match=bool(data[0x904]&1)

    def number(self,i):
        return self.params[i][0]

    def __call__(self,i):
        amount=self.params[i][1]
        return max(-1.,min(1.,amount)) if math.isfinite(amount) else 0.

    def color(self,i):
        packed=self.params[i][2]
        rgb=np.array([(packed >> shift) & 255 for shift in (0,8,16)],'f')
        return 255.*np.where(rgb>0,((rgb+.5).clip(0,255)/255.)**(1/2.2),0.)


def light(n, side=1):
    n=n*np.array([side,1,1],np.float32)
    k=n@np.array([.23,.51,.831])
    rim=1-np.clip(n@VIEW,0,1)
    return (.67+.36*k+.087*np.tanh(6*k)+.091*rim**4)[:,None]


def head_with_ears(rig,worlds,morph,xyz):
    """Join the two separate ear islands by their bind-pose seams.

    The second skin also has internal mouth, neck and eye geometry. Select
    only the two isolated ear regions before applying the creator controls.
    Retain distinct UV vertices at material seams until subdivision.
    """
    face,details=rig.surfaces
    x,y,z=details.xyz.T
    mask=(np.abs(x)>7.) & (y>152.) & (np.abs(z)<2.5)
    inside=mask[details.triangles]
    ear=details.triangles[inside.all(axis=1)]
    if (mask.sum()!=284 or len(ear)!=352 or
            np.any(inside.any(axis=1)!=inside.all(axis=1))):
        raise ValueError('Unrecognized ear geometry in creator head')
    indices=np.cumsum(mask,dtype=np.int32)-1+len(face.xyz)
    rest=np.vstack((face.xyz,details.xyz[mask]))
    posed=np.vstack((xyz,details.skin(worlds,morph)[mask]))
    uv=np.vstack((face.uv,details.uv[mask]))
    if uv.min()<0 or uv.max()>1.01:
        raise ValueError('Invalid head texture coordinates')
    return rest,posed,np.vstack((face.triangles,indices[ear])),uv.clip(0,.99999)


def skin(surface,fetch,p):
    from subdivision import smooth,smoothed_normals
    from complexion import Complexion
    from creator_pose import creator_pose
    from expression import Mouth
    p.side=surface.side
    rig,bones,p.worlds,morph=creator_pose(fetch,p.data)
    xyz=rig.surfaces[0].skin(p.worlds,morph)
    from eyes import eyelids
    p.lids=eyelids(rig.surfaces[0].xyz,xyz)
    p.mouth=Mouth(fetch,p,rig,bones,xyz,morph)
    rest,xyz,original,uv=head_with_ears(rig,p.worlds,morph,xyz)
    base_count=len(original)
    original=np.vstack((original,p.mouth.tri))
    xyz,faces=smooth(xyz,original,rest,base_count)
    p.mouth.refine(xyz)
    x,y,z=xyz.T.copy()
    front=np.clip((z-2)/4,0,1)
    n=smoothed_normals(xyz,faces)
    base=p.color(81)
    if base.max()<10:
        base=np.array([211.,165.,138.])
    # Cool occlusion under the chin, warmer reflected light over the cheeks.
    lum=np.ones((len(n),1),np.float32)
    lum*=1-.27*np.clip((149-y)/4,0,1)[:,None]*np.clip((6.8-z[:,None])/1.8,0.,1.)
    lum-=.11*(np.exp(-((y-155.4)/1.6)**2)*front)[:,None]
    col=(base+np.array([11.,10.,10.]))*lum
    # Keep UV seams separate even though lighting uses the welded surface.
    # Each input triangle splits into four, ordered in four equal runs.
    blocks=faces.reshape(4,-1,3)
    surface.draw(xyz,blocks[:,len(original):].reshape(-1,3),col*light(n,surface.side))
    ids=blocks[:,:len(original)].reshape(-1)
    a,b,c=uv[original].transpose(1,0,2)
    ab,bc,ca=(a+b)/2,(b+c)/2,(c+a)/2
    sample=np.stack(((a,ab,ca),(b,bc,ab),(c,ca,bc),(ab,bc,ca))).transpose(0,2,1,3)
    coord=sample.reshape(-1,2).copy()
    from marks import FaceDetails
    # Propagate ear coverage by welded vertex so hairline pigment fades
    # at the join and stays off the helix, even at extreme ear poses.
    ear_weight=np.zeros(len(xyz),dtype=np.float32)
    ear_weight[blocks[:,len(rig.surfaces[0].triangles):base_count]]=1.
    scalp=blocks[:,:len(rig.surfaces[0].triangles)]
    ear_weight[scalp]*=.3
    shader=FaceDetails(Complexion(fetch,p,xyz[ids],coord,n[ids]), fetch, p,
                       ear_weight=ear_weight[ids])
    surface.draw(xyz[ids],np.arange(len(ids)).reshape(-1,3),col[ids],uv=coord,shader=shader)


def generate(game,look,fetch=None,*,warnings=None,other_side=False):
    """Return one transparent 256x256 RGBA icon from a detached Studio look."""
    from hair import draw_hair, hairstyle
    from eyes import draw_eyes
    fetch=fetch or Models(game)
    p=Look(look)
    p.game=game
    strands=hairstyle(fetch,look)
    # Reserve space above the tallest strand. Compute this in model space
    # before the camera turn. Both sides keep the same framing and scale.
    top=max((float(xyz[:,1].max()) for xyz,*_ in strands),default=0.)
    extra=max(0.,top-171.)
    canvas=Canvas(768,center=(0,153.55+.55*extra),span=36+.9*extra,
                  outline=False,other_side=other_side)
    skin(canvas,fetch,p)
    from marks import draw_marks
    draw_marks(canvas,fetch,p)
    from uniform import jacket
    jacket(canvas,p,fetch)
    draw_eyes(canvas,fetch,p)
    from beard import draw_beard
    from eyewear import draw_eyewear
    from earpieces import draw_earpieces
    from hairpiece import draw_hairpiece
    draw_beard(canvas,p,fetch)
    draw_earpieces(canvas,p,fetch)
    draw_eyewear(canvas,p,fetch)
    before_hair=canvas.depth.copy()
    draw_hair(fetch,look,canvas.draw,strands)
    draw_hairpiece(canvas,p,fetch)
    canvas.finish(before_hair)
    if warnings is not None:
        warnings.extend(dict.fromkeys(p.warnings))
    return canvas.rgba().tobytes()
