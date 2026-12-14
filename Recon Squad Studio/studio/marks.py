"""Draw saved skin details from the installed creator's packed materials."""
import math
import numpy as np
from PIL import Image
from raster import CA, SA, _sample


_RESOURCE = 'R_G1T[CharacterCreate_01_Compact_pb2warray2]'
# Creator materials 1..6 are relief, 7..28 are paint. The menu exposes
# paint 24..28 as 0..4 and freckles 22..23 as 5..6. Each triplet contains normal, color and mask.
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
    (87,  3, 1.5,.399, .750, 1.43, 2.43),
    (92,  4, 1., .354, .616, 1.94, 2.52),
    (94,  5, 1., .465, .180, 2.30, 2.38),
)


class FaceDetails:
    def __init__(self, shader, fetch, p, *, ear_weight=None):
        self.ear_weight = ear_weight
        from roots import Pigment
        self.pigment = Pigment(fetch,p)
        self.base = shader
        self.layers = []
        for switch, kind, limit, center, offset, sx, sy in _LINES:
            if not p.number(switch):
                continue
            strength = _amount(p, switch+1, 0., limit)
            if not strength:
                continue
            if not self.layers:
                atlas = fetch(_RESOURCE)
            if switch==94 and p.number(switch)==6:
                kind=6
            normal = _tile(atlas,kind,0)
            shadow = 1.-_tile(atlas,kind,2)[:,:,0]
            slope = (normal[:,:,:2]-normal[:1,:1,:2]) @ np.array([-.57,.63],'f')
            effect = np.clip(strength*(.245*slope-.21*shadow),-.24,.10)
            self.layers.append((effect,center,offset,sx,sy))

    def __call__(self,rgb,u,v,i,j,k,a,b,c):
        result = self.base(rgb,u,v,i,j,k,a,b,c)
        if self.ear_weight is not None:
            e = self.ear_weight
            weight = e[i]*a[:,0] + e[j]*b[:,0] + e[k]*c[:,0]
            ear = weight>0
            saved = result[ear]
        for effect,center,offset,sx,sy in self.layers:
            tx = .5+(u-.5)*sx
            ty = offset+(v-center)*sy
            use = (tx>0)&(tx<1)&(ty>0)&(ty<1)&(v<.6)
            result[use] *= 1.+_sample(effect,tx[use],ty[use])[:,None]
        self.pigment.shade(result,u,v)
        if self.ear_weight is not None:
            result[ear] += (saved-result[ear])*weight[ear,None]
        return result


def draw_marks(c, fetch, p):
    layers = [i for i in (126, 136, 146) if p(i+9) > .005]
    if not layers:
        return
    data = fetch(_RESOURCE)
    # Undo the portrait camera transform on the visible skin, before clothing,
    # eyes, hair or jewellery. This follows the curved cheek and forehead.
    j, i = np.nonzero(np.isfinite(c.depth))
    scale = c.span / c.size
    screen = c.center[0] + (i+.5-c.size/2)*scale
    y = c.center[1] - (j+.5-c.size/2)*scale
    depth = c.depth[j, i]
    x = c.side*(CA*screen - SA*depth)
    z = SA*screen + CA*depth
    area = (z > 4.7) & (y > 145.4) & (y < 164.5)
    j, i, x, y, screen = j[area], i[area], x[area], y[area], screen[area]
    for row in layers:
        kind = p.number(row)
        if not 0 <= kind < 22:
            p.warnings.append('Unknown face paint style was omitted.')
            continue
        atlas = kind if kind>=7 else (kind+24 if kind<5 else kind+17)
        texture = _tile(data, atlas, 2)
        magnitude = _amount(p,row+4,-4.,1.)
        size = (1.+.42*magnitude) if magnitude>=0 else 2.**(.68*magnitude)
        scar = kind in (20, 21)
        if scar:
            # The slash starts on the cheek, below the outer corner.
            # Anchor to the posed lid so the neutral placement doesn't
            # disappear beneath the eye and lens. Stitches start higher.
            if kind == 20:
                outer = p.lids[-1][1][0]
                cx, cy = outer[0]-.22-10.7*p(row+2), outer[1]-2.25+12.*p(row+3)
            else:
                cx, cy = -4.5-5.8*p(row+2), 155.+5.5*p(row+3)
            side = 3.35*size
        else:
            cx, cy = -6.5*p(row+2), 153.7+6.6*p(row+3)
            side = (11.8 if kind < 7 else 5.2)*size
        angle = np.pi*p(row+7)
        if scar:
            # The creator texture has a diagonal baseline. Steepen it slightly
            # when compressed onto the visible cheek at this camera angle.
            if kind == 20:
                angle = -np.pi/2 - angle - .08
            else:
                angle -= .48 if p.number(row+8) else .08
            if kind==21:side*=1.22
        co, si = np.cos(angle), np.sin(angle)
        # The eye recess can fold one thin slash onto two surfaces. Blend
        # toward its screen projection to keep the stroke visually connected.
        dx = x-cx
        if scar and c.side==1:
            # Forehead and outer cheek have different depths in profile.
            curve = .26*min(3.,max(0.,-cx-3.5))**2 if kind == 20 else 0.
            dx = .22*dx + .78*(screen-9.25*SA-(CA+.34)*cx+curve)
        u = (co*dx-si*(y-cy))/(side*(1.+.56*p(row+5)))
        v = (-si*dx-co*(y-cy))/(side*(1.+.56*p(row+6)))
        if p.number(row+8):
            u = -u
        inside = (np.abs(u)<.5) & (np.abs(v)<.5)
        u, v = u[inside]+.5, v[inside]+.5
        mask = _sample(texture[:, :, 1],u,v)
        rgb = c.color[j[inside],i[inside]].astype(np.float32)
        alpha = (mask * p(row+9))[:, None]
        if scar:
            tint = np.array([59, 23, 18]) + .36*p.color(row+1)
            alpha *= .43 if kind==20 else .66
            # Shade the edges of the cut with its authored tangent relief.
            normal = _tile(data,atlas,0)
            slope = (normal[:,:,:2]-normal[:1,:1,:2]) @ np.array([-.57,.63],'f')
            rgb *= 1. + (.19*p(row+9)*_sample(slope,u,v))[:,None]
        elif kind in (0, 3, 17, 19):
            texture = _tile(data, atlas, 1)
            tint = 255*np.stack([_sample(texture[:, :, a], u, v) for a in range(3)],axis=1)
        else:
            tint = p.color(row+1)
        c.color[j[inside],i[inside]] = np.clip(rgb+alpha*(tint-rgb), 0, 255)
