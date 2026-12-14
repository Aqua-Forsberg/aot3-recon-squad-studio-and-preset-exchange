"""Fit the creator's hairline and facial-hair pigments beneath the strand meshes."""
import numpy as np
from PIL import Image
from raster import _sample


_RESOURCE = 'R_G1T[CharacterCreate_02_Compact_pb2warray2]'


def _mask(data, part):
    if (len(data)!=48234568 or data[:8]!=b'GT1G1600' or
            data[788:791]!=b'\x83\x59\x99' or data[48]!=184 or
            not 1<=part<=91):
        raise ValueError('Unrecognized hairline material')
    offset=808+131072*(3*part+2)
    texture=Image.frombytes('RGBA',(512,512),data[offset:offset+131072],
                            'bcn',(1,'BC1'))
    return np.asarray(texture.getchannel('G'),np.float32)/255.


class Pigment:
    def __init__(self,fetch,p):
        from hair import _ANGLE
        self.layers=[]
        style=p.data[0x8f9]
        hair=style!=54 and p.data[0x90c]!=255
        beard=[part-150 for part in p.data[0x90e:0x911] if 151<=part<=160]
        if not (hair or beard):
            return
        atlas=fetch(_RESOURCE)
        if hair and style<=55:
            mask=_mask(atlas,37+min(style,54))
            if _ANGLE.get(style,(0,1))[1]<0:
                mask=mask[:,::-1]
            # Ear cut-outs, temples, and the forehead follow the UVs of
            # the posed skin. The atlas has a different vertical scale.
            self.layers.append((mask, p.color(84), .77, 1., 1.57, -.007))
        color=p.color(84 if p.data[0x904]&2 else 86)
        for part in beard:
            # The beard atlas spans the lower half of the head. All ten
            # materials share the same position of the mouth opening.
            self.layers.append((_mask(atlas,part),color,.55,3.8,5.1,-2.16))

    def shade(self,rgb,u,v):
        for mask,tint,amount,sx,sy,offset in self.layers:
            x=.5+sx*(u-.5)
            y=sy*v+offset
            valid=(x>.002)&(x<.998)&(y>.002)&(y<.998)
            if not valid.any():
                continue
            a=amount*_sample(mask,x[valid],y[valid])[:,None]
            light=np.clip(rgb[valid].mean(1,keepdims=True)/220.,.3,1.)
            rgb[valid]+=(tint*light-rgb[valid])*a
