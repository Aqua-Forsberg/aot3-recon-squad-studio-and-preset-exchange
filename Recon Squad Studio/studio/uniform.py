"""Render the neutral hero jacket and hood directly in the portrait camera."""
import struct
import zlib
import numpy as np
from raster import CA, SA, VIEW
from PIL import Image
from portrait_model import INDEX
from raster import _sample


# The shapes and texture mip come from the user's installed Steam resources.
INDEX.update({
    'hero1': (4069636556, '0x208e6304.fdata', 4112, 8945108, 16172324),
    'hero0': (1713425606, '0x54b50ffe.fdata', 4560, 9353928, 16926144),
    'jacket1': (2508177116, '0x5252e5af.fdata', 1393104, 971543, 971455),
    'jacket0': (2423821620, '0x867992a9.fdata', 1339104, 1063813, 1063725),
    'trim1': (184149277, '0x5252e5af.fdata', 5894224, 1066994, 1066906),
    'trim0': (99793781, '0x867992a9.fdata', 6260400, 1057472, 1057384),
    'hood': (3151435811, '0x54b50ffe.fdata', 9361632, 318783, 318695),
    'jacket0_n': (3465090790, '0x867992a9.fdata', 3079360, 1388255, 1388167),
    'jacket1_n': (3549446286, '0x5252e5af.fdata', 3009568, 917268, 917180),
    'trim0_n': (1141062951, '0x867992a9.fdata', 7849968, 1667184, 1667096),
    'trim1_n': (1225418447, '0x5252e5af.fdata', 7025072, 1152834, 1152746),
    'hood_n': (1071041713, '0x54b50ffe.fdata', 9745040, 492434, 492346),
    'jacket0_o': (2282433516, '0x867992a9.fdata', 4467616, 1457949, 1457861),
    'jacket1_o': (2366789012, '0x5252e5af.fdata', 3926848, 1172286, 1172198),
    'trim0_o': (4253372973, '0x867992a9.fdata', 9517152, 1170105, 1170017),
    'trim1_o': (42761173, '0x5252e5af.fdata', 8177920, 962020, 961932),
    'hood_o': (3063371883, '0x54b50ffe.fdata', 10237488, 419683, 419595),
})


def _surfaces(data, ids, with_tangent=False):
    pos=data.rfind(b'GM1G5400')
    if pos<0 or data[pos+12:pos+16]!=b'DX11':
        raise ValueError('Unknown uniform format')
    pos+=48
    sections={}
    for i in range(1,10):
        key,n,k=struct.unpack_from('<III',data,pos)
        if key!=0x10000+i or n<12 or pos+n>len(data) or k>128:
            raise ValueError('Invalid uniform geometry')
        sections[i]=memoryview(data)[pos+12:pos+n],k
        pos+=n
    vertices,nv=sections[4]
    indices,ni=sections[7]
    parts,npieces=sections[8]
    verts=[]
    tris=[]
    p=0
    for _ in range(nv):
        _,s,n,_=struct.unpack_from('<4I',vertices,p)
        verts.append((p+16,s,n))
        p+=16+s*n
    p=0
    for _ in range(ni):
        n,bits,_=struct.unpack_from('<3I',indices,p)
        tris.append((p+12,bits,n))
        p=(p+12+n*(bits//8)+3)&~3
    for key in ids:
        if key>=npieces:
            raise ValueError('Unknown uniform part')
        part=struct.unpack_from('<14I',parts,56*key)
        start,n,at,length=part[10:]
        vo,stride,vc=verts[part[1]]
        to,width,tc=tris[part[7]]
        if (stride not in (44,60) or width!=16 or length%3 or start+n>vc or at+length>tc
                or not 1<=n<20000 or not 3<=length<100000):
            raise ValueError('Invalid uniform surface')
        vo+=start*stride
        xyz=np.ndarray((n,3),'<f4',buffer=vertices,offset=vo,strides=(stride,4))
        normals=np.ndarray((n,3),'<f2',buffer=vertices,offset=vo+stride-24,strides=(stride,2))
        uv=np.ndarray((n,2),'<f2',buffer=vertices,offset=vo+stride-12,strides=(stride,2))
        faces=np.frombuffer(indices,'<u2',length,to+2*at).reshape(-1,3).astype('i')-start
        if (faces.max()>=n or faces.min()<0 or not np.isfinite(xyz).all() or
                not np.isfinite(normals).all() or not np.isfinite(uv).all()):
            raise ValueError('Bad uniform vertex')
        faces=faces[xyz[faces,1].max(axis=1)>134]
        result=xyz,faces,normals.astype('f'),uv.astype('f')
        if with_tangent:
            t=np.ndarray((n,4),'<f2',buffer=vertices,offset=vo+stride-8,strides=(stride,2))
            if not np.isfinite(t).all():
                raise ValueError('Bad uniform tangents')
            result+=t.astype('f'),
        yield result


def _mip(raw,occ=False):
    """Unpack the 1024 px BC1 normal/albedo or BC4 occlusion level."""
    if (raw[:8]!=b'GT1G6600' or raw[37]!=(0x5c if occ else 0x59) or
            raw[38] not in (0xaa,0xbb)):
        raise ValueError('Unsupported uniform texture')
    start,table=(508,(3,42)) if raw[38]==0xbb else (236,(2,10))
    if struct.unpack_from('<II',raw,72)!=table:
        raise ValueError('Unknown uniform texture dimensions')
    tex=np.empty((1024,1024) if occ else (1024,1024,4),np.uint8)
    mode,codec=('L',4) if occ else ('RGBA',1)
    for tile in range(8):
        pos,size=struct.unpack_from('<II',raw,start+tile*8)
        if (pos<start+88 or size<5 or pos+size>len(raw)
                or struct.unpack_from('<I',raw,pos)[0]!=size-4):
            raise ValueError('Invalid uniform tile')
        stream=zlib.decompressobj()
        data=stream.decompress(raw[pos+4:pos+size],65537)
        if not stream.eof or len(data)!=65536:
            raise ValueError('Bad uniform tile length')
        x,y=(tile%2)*512,(tile//2)*256
        tex[y:y+256,x:x+512]=np.asarray(Image.frombytes(mode,(512,256),data,'bcn',(codec,f'BC{codec}')))
    return tex


def _fabric(fetch,mat,side=1):
    albedo=_mip(fetch(mat))[:,:,:3].mean(axis=2,dtype='f')
    occ=_mip(fetch(mat+'_o'),True)
    normal=_mip(fetch(mat+'_n'))
    hood=mat=='hood'
    if hood:
        tone=(albedo/106).clip(.19,1.55)*(.46+.54*(occ/255.))
    else:
        tone=(albedo/78).clip(.48,1.37)*(.68+.32*(occ/255.))
        # Leather has a fine irregular grain even on regions of uniform dye.
        grain=np.random.default_rng(42).standard_normal(albedo.shape,dtype=np.float32)
        tone*=np.clip(1+.078*grain,.75,1.25)
        if mat.startswith('jacket'):
            tone,normal=tone[::-1],normal[::-1]
    def frame(n,t):
        b=np.cross(n,t[:,:3])*t[:,3:]
        def shade(rgb,u,v,i,j,k,a,d,e):
            def interp(value):
                return value[i]*a+value[j]*d+value[k]*e
            nx=(_sample(normal[:,:,0],u,v)-127.5)[:,None]/127.5
            ny=(_sample(normal[:,:,1],u,v)-127.5)[:,None]/127.5
            nrm=interp(n)+(interp(t[:,:3])*nx+interp(b)*ny)*(1.05 if hood else 2.95)
            nrm/=np.maximum(np.linalg.norm(nrm,axis=1,keepdims=True),.01)
            x,y,z=nrm.T
            x=x*side
            light=np.clip(-.43*x+.78*y+.45*z,-.7,1.)
            gloss=np.clip(-.77*x+.48*y+.42*z,0,1)**18
            edge=(1-np.clip(-SA*x+CA*z,0,1))**4
            if hood:
                color=rgb*(.66+.48*light[:,None])+(10*gloss+12*edge)[:,None]
            else:
                color=rgb*(.75+.62*light[:,None])+(43*gloss+30*edge)[:,None]*[1.,.90,.73]
            return color*_sample(tone,u,v)[:,None]
        return shade
    return frame


def jacket(c,p,fetch):
    from neckwear import draw_neckwear
    draw_neckwear(c,p,fetch)
    female=p.female
    body=fetch('hero'+str(female))
    for parts,mat,base in [
            ((37,38,39) if female else (43,44,45),'hood',p.color(177)),
            ((59,) if female else (64,),'trim'+str(female),p.color(170)),
            ((60,) if female else (65,),'jacket'+str(female),p.color(170))]:
        shader=_fabric(fetch,mat,c.side)
        for xyz,faces,n,uv,t in _surfaces(body,parts,with_tangent=True):
            c.draw(xyz,faces,base+7,uv=uv,shader=shader(n,t))
    from accessories import draw_accessories
    draw_accessories(c,p,fetch,body)
