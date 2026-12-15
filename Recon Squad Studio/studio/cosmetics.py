"""Sample the local CharacterCreate cosmetic mask array on posed skin.

Style indices belong to a shared sequence. The creator's real coverage
textures are sampled in coordinates fitted to this scout's face. Studio
estimates the layer transforms, lighting and final pigment strengths.
"""
import struct
import numpy as np
from PIL import Image
from raster import _sample


_RESOURCE = 'R_G1T[CharacterCreate_00_Compact_pb2warray2]'


def _map(data,index,component):
    # Three BC1 surfaces per style, with all top mips preceding lower ones.
    if (len(data)!=1441864 or data[:8]!=b'GT1G1600'
            or struct.unpack_from('<II',data,12)!=(32,1)
            or struct.unpack_from('<I',data,32)[0]!=108
            or data[140:144]!=b'\x73\x59\x88\x10'
            or struct.unpack_from('<I',data,156)[0]!=528
            or not 1<=index<=10 or component not in (0,2)):
        raise ValueError('Unrecognized creator cosmetic texture')
    off=160+(3*index+component)*32768
    raw=Image.frombytes('RGBA',(256,256),data[off:off+32768],'bcn',(1,'BC1'))
    return np.asarray(raw,dtype=np.float32)/255.


def _lookup(mask,x,y):
    inside=(x>=0)&(x<=255)&(y>=0)&(y<=255)
    return inside*_sample(mask,(x+.5)/256.,(y+.5)/256.)


class Cosmetics:
    def __init__(self,fetch,p):
        self.p=p
        self.eye=self.cheek=self.lip=None
        if not any(p.number(i) and p(i+2)>0 for i in (108,114,123)):
            return
        for param,valid,label in ((108,range(1,6),'eye shadow'),(114,(6,7),'blush'),(123,(8,9,10),'lip color')):
            if p.number(param) and p(param+2)>0 and p.number(param) not in valid:
                p.warnings.append('Unsupported '+label+' was omitted.')
        data=fetch(_RESOURCE)
        index=p.number(108)
        if 1<=index<=5 and p(110)>0:
            self.eye=_map(data,index,2)[:,:,1]
            self.eye_tint=p.color(109)
        index=p.number(114)
        # Cheek strength legitimately exceeds the usual normalized range.
        self.strength=float(np.clip(np.nan_to_num(p.params[116][1]),0.,1.2))
        if index in (6,7) and self.strength>0:
            self.cheek=_map(data,index,2)[:,:,1]
            self.cheek_tint=p.color(115)
        index=p.number(123)
        if 8<=index<=10 and p(125)>0:
            pigment=_map(data,index,2)
            normal=_map(data,index,0)
            self.lip=(pigment[:,:,1],normal[:,:,1],pigment[:,:,2])

    def shade(self,rgb,xyz,u,v):
        p=self.p
        x,y,z=xyz.T
        if self.eye is not None:
            for sign,(upper,lower) in p.lids.items():
                # Extreme eye shapes can double back in X at the tear
                # duct. Use the ordered span of each lid, and blend
                # the two halves of the mask through the opening.
                inner,outer = sign*upper[[-1,0],0]
                width=max(.25,outer-inner)
                t=(sign*x-inner)/width
                m=(sign*x>0)&(t>-.53)&(t<1.53)&(z>3.)
                if not m.any():
                    continue
                t=t[m]
                k=t.clip(0,1)
                knots=np.linspace(0,1,len(upper))
                def border(lid):
                    heights=lid[::-1,1]
                    smooth=heights.copy()
                    smooth[1:-1]=.25*heights[:-2]+.5*heights[1:-1]+.25*heights[2:]
                    return np.interp(k,knots,smooth)
                top,bottom=border(upper),border(lower)
                # Reduce the warp at the corners where the two lid
                # contours meet. This also keeps wide shadow continuous.
                arch=4*k*(1.-k)
                center=(top+bottom)*.5
                opening=np.maximum(0.,top-bottom)
                dy=y[m]-center
                sy=139.-22*k+5*arch-23.5*dy
                sy+=np.clip(2*dy/(opening+.55),-1,1)*(11.75*opening-15*arch)
                fade=np.clip(1.-1.9*np.abs(t-k),0,1)
                fade*=np.clip((z[m]-3.)/2.,0,1)*np.clip(sign*x[m]/.8,0,1)
                w=_lookup(self.eye,94-34*t,sy)*fade
                rgb[m]+=(self.eye_tint-rgb[m])*(w*.61*p(110))[:,None]
        if self.cheek is not None:
            # Keep the full footprint of a rotated blush. Ease it out at
            # the rim of the facial UV island, including the ear seam.
            edge=np.clip((.29-np.abs(u-.5))/.065,0,1)
            edge*=np.clip((.604-v)/.065,0,1)*np.clip((v-.12)/.08,0,1)
            m=edge>0
            if m.any():
                # Position is stored in fractions of the face UV map.
                # Reflect each cheek in its own local frame before rotation.
                a=np.abs(u[m]-.5)-.123-p(120)
                b=v[m]-.440+p(121)
                co,si=np.cos(np.pi*p(122)),np.sin(np.pi*p(122))
                size=1.+.69*p(117)
                sx=128+83*(co*a-si*b)/(.077*size*(1.+.70*p(118)))
                sy=155+78*(si*a+co*b)/(.083*size*(1.+.70*p(119)))
                w=_lookup(self.cheek,sx,sy)*self.strength*edge[m]
                rgb[m]+=(self.cheek_tint-rgb[m])*(.78*w)[:,None]

    def lipstick(self,t,dy,width):
        # The native atlas is an open mouth. Join its two inner borders
        # on the deformed contact line. Do not color the space between them.
        u=127.5-64*t
        rim=np.interp(t,[0,.28,.59,.75,.9,1],[97,97,98,101,110,117])
        v=np.where(dy>0,rim,234-rim)-18*dy/width
        pigment,ny,roughness=self.lip
        alpha=_lookup(pigment,u,v)
        light=_lookup(ny,u,v)-.5
        gloss=np.exp(-((dy+.19)/.10)**2-(t/.49)**2)
        gloss*=np.clip(.77-_lookup(roughness,u,v)+light,0.,1.)*alpha
        return alpha,gloss
