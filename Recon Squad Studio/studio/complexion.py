"""Shade the creator mesh with its local 1K color, normal and surface maps."""
import struct
import zlib
import numpy as np
from raster import CA, SA, VIEW
from PIL import Image
from raster import _sample


def read_map(fetch, part, variant, channel):
    suffix = f'_{variant:02d}' if variant else ''
    key=f'R_G1T[MPR_Rumble_Character_CCFACE_face_{part:04d}{suffix}_kids{channel}]'
    raw=fetch(key)
    if (raw[:8]!=b'GT1G6600' or raw[36:39]!=b'\x90\x59\xaa'
            or struct.unpack_from('<II',raw,72)!=(2,10)):
        raise ValueError('Unsupported face texture')
    out=np.empty((1024,1024,3),np.uint8)
    for i in range(8):
        offset, length = struct.unpack_from('<II',raw,236+i*8)
        if (length<5 or offset<324 or offset+length>len(raw)
            or struct.unpack_from('<I',raw,offset)[0]!=length-4):
            raise ValueError('Corrupt face texture tile')
        z=zlib.decompressobj()
        tile=z.decompress(raw[offset+4:offset+length],65537)
        if not z.eof or len(tile)!=65536:
            raise ValueError('Incomplete face texture tile')
        data=Image.frombytes('RGBA',(512,256),tile,'bcn',(1,'BC1'))
        y,x=divmod(i,2)
        out[256*y:256*y+256,512*x:512*x+512]=np.asarray(data)[:,:,:3]
    return out


def _unit(a):
    return a / np.sqrt(np.maximum((a*a).sum(axis=-1,keepdims=True),1e-12))


def _dot(a,b):
    return (a*b).sum(axis=-1,keepdims=True)


class Complexion:
    def __init__(self,fetch,p,verts,uv,normals,*,neckline=None):
        self.neckline=neckline
        # The creator resolves four complexion rows per face, including its
        # default. The other heads share the base normal and surface maps.
        part=p.data[0x90b]
        variant={95:1,96:2,97:3}.get(p.data[0x968],0)
        self.alb=read_map(fetch,part,variant,'alb')
        self.nmh=read_map(fetch,0,variant,'nmh')
        self.rfr=read_map(fetch,2 if part==2 and variant else 0,min(variant,1),'rfr')
        self.positions=verts
        from cosmetics import Cosmetics
        self.cosmetics=Cosmetics(fetch,p)
        self.ink=p.color(113)*.21+[5,4,6]
        self.n=normals
        # Compute the tangent frame in the posed geometry for each UV island.
        a,b,c=verts.reshape(-1,3,3).transpose(1,0,2)
        ta,tb,tc=uv.reshape(-1,3,2).transpose(1,0,2)
        du,dv=(tb-ta).T
        eu,ev=(tc-ta).T
        sign=np.sign(du*ev-dv*eu)[:,None]
        self.tangent=_unit(((b-a)*ev[:,None]-(c-a)*dv[:,None])*sign)
        self.side=sign
        self.key=_unit(np.array([.085*getattr(p,"side",1),.46,.88],'f'))
        self.eye=VIEW*np.array([getattr(p,"side",1),1,1],np.float32)
        self.half=_unit(self.eye+self.key)

    def __call__(self,rgb,u,v,i,j,k,a,b,c,*,detail=None):
        # The shader receives only the samples that won the depth test.
        n=_unit(self.n[i]*a+self.n[j]*b+self.n[k]*c)
        t=self.tangent[i//3]
        t=_unit(t-_dot(n,t)*n)
        bitan=np.cross(n,t)*self.side[i//3]
        px=_sample(self.nmh[:,:,0],u,v)[:,None]/127.5-1
        py=_sample(self.nmh[:,:,1],u,v)[:,None]/127.5-1
        if detail is not None:
            relief=1.+(1.-_dot(n,self.eye).clip(0,1))
            px+=detail[:,0:1]*relief
            py+=detail[:,1:2]*relief
        # Fine relief shows more strongly when the surface turns away
        # from the camera. Preserve the signed slope across both cheeks.
        n=_unit(n+1.25*(px*t+py*bitan))
        reflected=_sample(self.rfr[:,:,1],u,v)[:,None]/255.
        albedo=np.stack([_sample(self.alb[:,:,ix],u,v) for ix in range(3)],axis=1)
        albedo=(albedo/[206.,160.,132.]).clip(.13,1.26)
        pts=self.positions
        xyz=pts[i]*a+pts[j]*b+pts[k]*c
        incidence=_dot(n,self.key)
        facing=np.clip(_dot(n,self.eye),0.,1.)
        # Warm, soft key and cool diffuse bounce. Preserve chroma in the
        # penumbra, with a tighter edge and a narrow highlight on the cheek.
        key=.5+.5*np.tanh(5.2*(incidence-.13))
        lambert=.50+.395*incidence+.105*key
        shadow=np.array([1.,.945,.937],'f') + key*[0,.055,.063]
        rim=(1-facing)**4 * np.clip(.45+.8*n[:,1:2],0,1)
        spec=np.maximum(0,_dot(n,self.half))**24
        highlight=spec*np.clip(.61-reflected,0,.55)*42.
        color=rgb*albedo**1.36*shadow*lambert
        color+=highlight*[1.,.94,.85]+rim*[21.,21.,23.]+[3.,2.,3.]
        # A soft shoulder preserves detail in the brightest skin swatches.
        highlights=np.maximum(color-152.,0.)
        color-=highlights*highlights/(highlights+164.)
        if self.neckline is not None:
            weight,target=self.neckline
            blend=weight[i]*a+weight[j]*b+weight[k]*c
            near=blend[:,0]>0
            if near.any():
                matched=(target[i[near]]*a[near]+target[j[near]]*b[near]+target[k[near]]*c[near])
                color[near]+=(matched-color[near])*blend[near]
        if detail is not None:
            color*=1.-np.clip(detail[:,2:3],0.,.35)
        self.cosmetics.shade(color,u,v)
        liner=(v>.9)&(u<.21)&(xyz[:,1]>153.)
        color[liner]=self.ink
        return color
