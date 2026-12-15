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
            self.lip=pigment[:,:,1]

    def shade(self,rgb,u,v):
        p=self.p
        # Blend tinted diffuse layers in linear light. Mixing encoded
        # channel values directly makes faint blush saturate at low weights.
        def mix(where,tint,weight):
            if not where.any():
                return
            lit=rgb[where].clip(0,255)
            shade=(lit/p.color(81).clip(min=1)).clip(0,1.15)
            w=weight[:,None].clip(0,1)
            rgb[where]=((1-w)*lit**2.2+w*(tint*shade)**2.2)**(1/2.2)
        if self.eye is not None:
            w=_lookup(self.eye,127.5+(u-.5)*512.,127.5+(v*1024.-344.)*.75)
            m=w>0
            mix(m,self.eye_tint,w[m]*p(110))
        if self.lip is not None:
            sx=127.5+(u-.5)*1024.
            sy=117.5+(v*1024.-534.)*1.5
            w=_lookup(self.lip,sx,sy)*p(125)
            m=w>0
            mix(m,p.color(124),w[m])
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
                mix(m,self.cheek_tint,w*.63)
