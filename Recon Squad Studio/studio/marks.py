"""Draw saved skin details from the installed creator's packed materials."""
import math
import numpy as np
from PIL import Image
from raster import _sample


_RESOURCE = 'R_G1T[CharacterCreate_01_Compact_pb2warray2]'
# Creator materials 1..6 are relief, 7..28 are paint. The menu exposes
# paint 24..28 as 0..4 and freckles 22..23 as 5..6. Each triplet contains
# a normal map, a base color plane and a mask.
def _tile(data, kind, plane):
    if (len(data)!=15204424 or data[:8]!=b'GT1G1600' or
            data[284:287]!=b'\x83\x59\x99' or data[48]!=58 or
            not 0 <= kind < 29 or plane not in (0,1,2)):
        raise ValueError('Unrecognized creator face material')
    pos = 304+(3*kind+plane)*131072
    return np.asarray(Image.frombytes('RGBA',(512,512),data[pos:pos+131072],
                                      'bcn',(1,'BC1')),np.float32)/255


def _amount(p, row, low, high):
    value = p.params[row][1]
    return min(high,max(low,value)) if math.isfinite(value) else 0.


# Anchor a local material patch in the face UVs. This way it follows the
# deformed skin, including the forehead and the crease near either eye.
# The transform and key light are estimates for this portrait camera.
_LINES = (
    # switch, material, depth limit, face V, patch V, width/height scale
    (158, 1, 1., .298, .515, 2.45, 3.80),
    (90,  2, 1.2,.226, .230, 1.60, 2.65),
    (87,  3, 1.5,.392, .750, 1.43, 2.85),
    (92,  4, 1., .354, .616, 1.94, 2.52),
    (94,  5, 1., .465, .180, 2.30, 2.38),
)


def _relief(data,kind):
    # The green channel points up, while texture V increases down.
    normal = _tile(data,kind,0)[:,:,:2]
    return (normal-normal[:1,:1])*np.array([2.,-2.],'f')


def _decal(p,row,kind,x,y):
    # The shared face UVs put the eyes at V=.36. Estimate the creator's
    # per-style neutral positions in that space, including the offset
    # origins of the two scar tools. Both portrait cameras use this frame.
    scale = _amount(p,row+4,-4.,1.)
    size = 1.+.42*scale if scale>=0 else 2.**(.68*scale)
    fx,fy = p(row+2),p(row+3)
    angle = 2.*np.pi*p(row+7)
    mirror = -1 if p.number(row+8) else 1
    if kind in (20,21):
        # Reflect the neutral slope with the artwork, then apply
        # the saved rotation in turns about the mark's own center.
        if kind==20:
            cx,cy,rise = -5.65,154.10,8.9
            side = 3.05*size
            angle += mirror*(np.pi/2-.08)
        else:
            cx,cy,rise = -3.95,155.,6.
            side = 3.65*size
            angle += mirror*.55
        # The two sides of each travel range have unequal lengths.
        cx -= fx*((9.2+cx) if fx>=0 else (6.6-cx))
        cy += fy*(rise if fy>=0 else (cy-145.8))
    else:
        cx,cy = -6.5*fx,153.7+6.6*fy
        side = (11.8 if kind < 7 else 5.2)*size
    co,si = np.cos(angle),np.sin(angle)
    dx,dy = x-cx,cy-y
    sx,sy = 1.+.56*p(row+5),1.+.56*p(row+6)
    u = .5+mirror*(co*dx+si*dy)/(side*sx)
    v = .5+(co*dy-si*dx)/(side*sy)
    # Transform the slope by the transpose of the decal Jacobian.
    return u,v,co,si,mirror/sx,1./sy


def _paint_layers(fetch,p):
    layers = []
    for row in (126,136,146):
        if p(row+9)<=0:
            continue
        kind = p.number(row)
        if not 0<=kind<22:
            p.warnings.append('Unknown face paint style was omitted.')
            continue
        if not layers:
            data = fetch(_RESOURCE)
        atlas = kind if kind>=7 else (kind+24 if kind<5 else kind+17)
        mask = _tile(data,atlas,2)[:,:,1]
        normal = _relief(data,atlas) if kind in (19,20,21) else None
        # The base color plane is a uniform swatch. All paint slots
        # store their own pigment independently of the coverage mask.
        tint = p.color(row+1)
        if kind in (20,21):
            tint = np.array([59,23,18])+.36*tint
        layers.append((row,kind,mask,normal,tint))
    return layers


class FaceDetails:
    def __init__(self,shader,fetch,p,*,ear_weight=None,paint_coords=None):
        from roots import Pigment
        self.ear_weight = ear_weight
        self.pigment = Pigment(fetch,p)
        self.base = shader
        self.paint_coords = paint_coords
        self.paint = _paint_layers(fetch,p) if paint_coords is not None else []
        self.p = p
        self.layers = []
        for switch,kind,limit,center,offset,sx,sy in _LINES:
            strength = _amount(p,switch+1,0.,limit)
            if not p.number(switch) or not strength:
                continue
            if not self.layers:
                atlas = fetch(_RESOURCE)
            if switch==94 and p.number(switch)==6:
                kind=6
            normal = _relief(atlas,kind)
            shadow = 1.-_tile(atlas,kind,2)[:,:,0]
            self.layers.append((normal,shadow,strength,center,offset,sx,sy))

    def __call__(self,rgb,u,v,i,j,k,a,b,c):
        # Accumulate normals before lighting, and pigments in slot order.
        # Pigment coverage stays fixed as the light moves across the face.
        detail = None
        if self.layers or self.paint:
            detail = np.zeros((len(u),3),np.float32)
        for normal,shadow,strength,center,offset,sx,sy in self.layers:
            tx = .5+(u-.5)*sx
            ty = offset+(v-center)*sy
            use = (tx>0)&(tx<1)&(ty>0)&(ty<1)&(v<.6)
            s,t = tx[use],ty[use]
            for axis in (0,1):
                detail[use,axis] += .43*strength*_sample(normal[:,:,axis],s,t)
            detail[use,2] += .21*strength*_sample(shadow,s,t)
        paints = []
        if self.paint:
            pts = self.paint_coords
            x,y = (pts[i]*a+pts[j]*b+pts[k]*c).T
            # Fade at the scalp, neck and ear boundaries of the face UV
            # island. A flat depth test would slice the curved temples.
            edge = np.clip((.285-np.abs(u-.5))/.046,0,1)
            edge *= np.clip((v-.055)/.06,0,1)*np.clip((.64-v)/.06,0,1)
            for row,kind,mask,normal,tint in self.paint:
                s,t,co,si,du,dv = _decal(self.p,row,kind,x,y)
                use = (s>0)&(s<1)&(t>0)&(t<1)&(edge>0)
                if not use.any():
                    continue
                ids, = np.nonzero(use)
                s,t = s[ids],t[ids]
                strength = self.p(row+9)*edge[ids]
                coverage = strength*_sample(mask,s,t)
                if normal is not None:
                    # Keep the authored bevel outside the ink. Taper
                    # the relief at the texture boundary before wrapping.
                    fade = np.clip(128*np.minimum.reduce([s,t,1.-s,1.-t]),0,1)
                    scale = .42*strength*fade
                    nx = du*scale*_sample(normal[:,:,0],s,t)
                    ny = dv*scale*_sample(normal[:,:,1],s,t)
                    detail[ids,0] += co*nx-si*ny
                    detail[ids,1] += si*nx+co*ny
                opacity = {20:.43,21:.66}.get(kind,1.)
                paints.append((ids,(coverage*opacity)[:,None],tint))
        result = self.base(rgb,u,v,i,j,k,a,b,c,detail=detail)
        if self.ear_weight is not None:
            e = self.ear_weight
            weight = e[i]*a[:,0] + e[j]*b[:,0] + e[k]*c[:,0]
            ear = weight>0
            saved = result[ear]
        for ids,alpha,tint in paints:
            result[ids] += alpha*(tint-result[ids])
        self.pigment.shade(result,u,v)
        if self.ear_weight is not None:
            result[ear] += (saved-result[ear])*weight[ear,None]
        return result
