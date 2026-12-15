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
        self.match=bool(data[0x91c]&1)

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


def _neckline(details, worlds, morph, rest, pose):
    # The open collars expose two neck islands on the second skin.
    # Grow only from the shoulder points so the interior mouth stays out.
    selected=details.xyz[:,1]<138.
    tri=details.triangles
    for _ in range(32):
        touched=selected[tri]
        if not (touched.any(axis=1)&~touched.all(axis=1)).any():
            break
        selected[tri[touched.any(axis=1)]]=True
    if selected.sum()!=228 or details.xyz[selected,1].max()>154.:
        raise ValueError('Unrecognized neck geometry in creator head')
    index=np.cumsum(selected,dtype=np.int32)-1+len(rest)
    neck=index[tri[selected[tri].all(axis=1)]]
    return (np.vstack((rest,details.xyz[selected])),
            np.vstack((pose,details.skin(worlds,morph)[selected])),neck)


def _split_corners(triangles):
    """Match the four runs emitted by subdivision.smooth."""
    a,b,c=triangles.transpose(1,0,2)
    ab,bc,ca=(a+b)/2,(b+c)/2,(c+a)/2
    return np.stack(((a,ab,ca),(b,bc,ab),(c,ca,bc),(ab,bc,ca))).transpose(0,2,1,3)


def skin(surface,fetch,p):
    from subdivision import smooth,smoothed_normals,upper_weight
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
    face_count=len(rig.surfaces[0].triangles)
    original=np.vstack((original[:face_count][p.mouth.keep],original[face_count:]))
    scalp_count=p.mouth.keep.sum()
    base_count=len(original)
    original=np.vstack((original,p.mouth.tri))
    rest,xyz,neck=_neckline(rig.surfaces[1],p.worlds,morph,rest,xyz)
    joined=np.vstack((original[:base_count],neck,p.mouth.tri))
    xyz,faces=smooth(xyz,joined,rest,base_count+len(neck))
    p.mouth.refine(xyz)
    x,y,z=xyz.T.copy()
    front=np.clip((z-2)/4,0,1)
    n=smoothed_normals(xyz,faces)
    base=p.color(81)
    if base.max()<10:
        base=np.array([211.,165.,138.])
    # Blend the second skin swatch into the neck below the jaw.
    neck_color=p.color(82)
    if neck_color.max()>=10 and not np.array_equal(neck_color,base):
        mix=np.clip((145.-y)/3.,0.,1.)*np.clip((5.-z)/2.,0.,1.)
        base=base+(neck_color-base)*mix[:,None]
    # Cool occlusion under the chin, warmer reflected light over the cheeks.
    lum=np.ones((len(n),1),np.float32)
    lum*=1-.27*np.clip((149-y)/4,0,1)[:,None]*np.clip((6.8-z[:,None])/1.8,0.,1.)
    lum-=.11*(np.exp(-((y-155.4)/1.6)**2)*front)[:,None]
    col=(base+np.array([11.,10.,10.]))*lum
    # Keep UV seams separate even though lighting uses the welded surface.
    # Each input triangle splits into four, ordered in four equal runs.
    blocks=faces.reshape(4,-1,3)
    # Keep chest and rear neck on the body material. Only head, ear
    # and lip corners use the face UVs and creator makeup layers.
    blocks=np.concatenate((blocks[:,:base_count],blocks[:,base_count+len(neck):len(joined)],
                           blocks[:,base_count:base_count+len(neck)],blocks[:,len(joined):]),axis=1)
    body_color=col*light(n,surface.side)
    surface.draw(xyz,blocks[:,len(original):].reshape(-1,3),body_color)
    ids=blocks[:,:len(original)].reshape(-1)
    coord=_split_corners(uv[original]).reshape(-1,2).copy()
    # Follow the authored shading on the chin, cheeks, brow and forehead.
    # Retain reconstructed normals at the separate lid and ear joins.
    face=rig.surfaces[0]
    native=face.directions(p.worlds,morph)
    shaded=n[ids].copy()
    skin_faces=original[:scalp_count]
    x,y,z=face.xyz.T
    weight=np.clip((154.-y)/1.9,0,1)*np.clip((y-141.)/2.,0,1)*np.clip((z+2.)/3.,0,1)
    weight=np.maximum(weight,upper_weight(face.xyz))
    groups=shaded.reshape(4,-1,3,3)
    for active,triangles in ((groups[:,:scalp_count],skin_faces),
                             (groups[:,base_count:],p.mouth.tri)):
        w=_split_corners(weight[triangles,None])
        active+=(_split_corners(native[triangles])-active)*w
    from marks import FaceDetails
    # Propagate ear coverage by welded vertex so hairline pigment fades
    # at the join and stays off the helix, even at extreme ear poses.
    ear_weight=np.zeros(len(xyz),dtype=np.float32)
    ear_weight[blocks[:,scalp_count:base_count]]=1.
    scalp=blocks[:,:scalp_count]
    ear_weight[scalp]*=.3
    points=xyz[ids]
    paint_coords=None
    if any(p(i+9)>0 for i in (126,136,146)):
        # Map patches onto the same skin coordinates as the sculpted
        # features, including the curved temples. The mouth has an open
        # UV island, so bridge it with the closed pose at the lip seam.
        paint_coords=(coord-[.5,.36])*[41.5,-40.]+[0.,155.2]
        reference=_split_corners(rest[original]).reshape(-1,3)
        x,y,z=reference.T
        lip=np.clip((4.25-abs(x))/1.85,0,1)*np.clip((3.3-abs(y-148.35))/1.6,0,1)
        lip*=np.clip((z-4.)/2.,0,1)
        lower=np.clip((147.55-y)/1.25,0.,1.)[:,None]
        neutral=points[:,:2]+(reference[:,:2]-points[:,:2])*lower
        paint_coords+=(neutral-paint_coords)*lip[:,None]
    # Match the chest shading at the welded neckline, including the
    # rear neck which is visible under cropped hair.
    seam=np.zeros(len(xyz),dtype=np.float32)
    seam[blocks[:,len(original):len(original)+len(neck)]]=1.
    seam*=np.clip((152.-xyz[:,1])/2.,0.,1.)
    complexion=Complexion(fetch,p,points,coord,shaded,
                          neckline=(seam[ids,None],body_color[ids]))
    shader=FaceDetails(complexion, fetch, p,
                       ear_weight=ear_weight[ids],paint_coords=paint_coords)
    surface.draw(xyz[ids],np.arange(len(ids)).reshape(-1,3),col[ids],uv=coord,shader=shader)


def generate(game,look,fetch=None,*,warnings=None,other_side=False,cape=False):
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
    from uniform import jacket
    jacket(canvas,p,fetch,cape=cape)
    draw_eyes(canvas,fetch,p)
    from beard import draw_beard
    from eyewear import draw_eyewear
    from earpieces import draw_earpieces
    from hairpiece import draw_hairpiece
    draw_beard(canvas,p,fetch)
    draw_earpieces(canvas,p,fetch)
    draw_eyewear(canvas,p,fetch)
    before_hair=canvas.depth.copy()
    draw_hair(fetch,look,canvas.draw,strands,cape=cape)
    draw_hairpiece(canvas,p,fetch)
    canvas.finish(before_hair)
    if warnings is not None:
        warnings.extend(dict.fromkeys(p.warnings))
    return canvas.rgba().tobytes()
