"""Render the creator's upper outfit directly in the portrait camera."""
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
    # Resolve attributes per stream. Garments can have multiple vertex
    # colors, even on adjacent surfaces with the same stride.
    formats,count=sections[5]
    layouts={}
    p=0
    for _ in range(count):
        streams,stream,fields=struct.unpack_from('<3I',formats,p)
        p+=12
        if streams!=1 or fields>32 or p+8*fields>len(formats):
            raise ValueError('Invalid garment layout')
        layouts[stream]={role:(offset,kind) for _,offset,kind,role in
                         struct.iter_unpack('<4H',formats[p:p+8*fields])}
        p+=8*fields
    for key in ids:
        if key>=npieces:
            raise ValueError('Unknown uniform part')
        part=struct.unpack_from('<14I',parts,56*key)
        start,n,at,length=part[10:]
        vo,stride,vc=verts[part[1]]
        to,width,tc=tris[part[7]]
        if (stride not in (36,40,44,48,52,56,60,64,68) or width!=16 or length%3 or start+n>vc or at+length>tc
                or not 1<=n<20000 or not 3<=length<100000):
            raise ValueError('Invalid uniform surface')
        vo+=start*stride
        xyz=np.ndarray((n,3),'<f4',buffer=vertices,offset=vo,strides=(stride,4))
        layout=layouts.get(part[1],{})
        normal_offset,kind=layout.get(3,(-1,None))
        if (kind!=11 or normal_offset+8>stride or layout.get(5)!=(stride-12,10)
                or (with_tangent and layout.get(6)!=(stride-8,11))):
            raise ValueError('Unsupported garment vertex layout')
        normals=np.ndarray((n,3),'<f2',buffer=vertices,offset=vo+normal_offset,strides=(stride,2))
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
    hood=not mat.startswith(('jacket','trim'))
    if mat=='straps':
        def atlas(kind):
            source='M0100HeroM' if kind=='occ' else 'M0000Eren'
            raw=fetch(f'R_G1T[MPR_Rumble_Character_{source}_backparts1_kids{kind}]')
            code=4 if kind=='occ' else 1
            if (raw[:8]!=b'GT1G6600' or raw[37:39]!=bytes([0x58+code,0x99])
                    or struct.unpack_from('<II',raw,236)!=(len(raw)-43688,43688)):
                raise ValueError('Unsupported strap material')
            return np.asarray(Image.frombytes('L' if code==4 else 'RGBA',(256,256),
                              raw[-43688:-10920],'bcn',(code,f'BC{code}')))
        albedo=atlas('alb')[:,:,:3].mean(axis=2,dtype='f')
        occ=atlas('occ')
        normal=atlas('nmh')
    elif hood and mat!='hood':
        name='M0100HeroM_'+mat
        def texture(kind):
            source=name
            if mat=='shirts1':
                source={'nmh':'EV0012HansRollup_shirts1','occ':'M0008Sasha_shirts1'}.get(kind,name)
            return fetch(f'R_G1T[MPR_Rumble_Character_{source}_kids{kind}]')
        albedo=_mip(texture('alb'))[:,:,:3].mean(axis=2,dtype='f')
        occ=_mip(texture('occ'),True)
        normal=_mip(texture('nmh'))
    else:
        albedo=_mip(fetch(mat))[:,:,:3].mean(axis=2,dtype='f')
        occ=_mip(fetch(mat+'_o'),True)
        normal=_mip(fetch(mat+'_n'))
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


# Each top has a full mesh and a fitted version for use under the jacket.
# Female and male models have different surface orderings.
_TOPS = (
    ('shirts1',     ((24,25),(28,29)), ((18,19),(22,23))),
    ('roundcollar1',((32,),(35,)),     ((26,),(29,))),
    ('hood',        ((38,39,40),(43,44,45)), ((32,33,34),(37,38,39))),
    ('turtleneck1', ((48,),(51,)),     ((42,),(45,))),
    ('hoodie2',     ((53,55,56),(58,60,61)), ((47,49,50),(52,54,55))),
)


def _fit(xyz,p):
    # Frame the face at constant resolution. Vary the shoulders around the
    # collar so head size changes the silhouette without moving the eyes,
    # earrings or the joint between the chin and the neck.
    scale=1./(1.+.18*np.clip(p(2),-.6,.4))
    weight=np.clip((146.-xyz[:,1:2])/7.,0.,1.)
    build=np.clip(p(1),-1.,1.)
    factors=scale*np.array([1.+.085*build,1.,1.+.05*build])
    pivot=np.array([0.,144.,-1.8])
    return xyz+(xyz-pivot)*(factors-1.)*weight


def jacket(c,p,fetch,*,cape=False):
    from neckwear import draw_neckwear
    from accessories import draw_accessories
    draw_neckwear(c,p,fetch)
    female=p.female
    body=fetch('hero'+str(female))
    top=p.data[0x908]
    if top>=len(_TOPS) or p.data[0x969]:
        p.warnings.append('Special outfit uses a standard portrait top.')
        if top>=len(_TOPS):
            top=2
    coat=p.data[0x904]&1
    mat,male,woman=_TOPS[top]
    layers=[((woman if female else male)[coat],mat,p.color(177))]
    straps=((20,24),(27,30),(35,40),(43,46),(51,56)) if female else (
            (22,26),(30,33),(36,41),(46,49),(52,57))
    layers.append(((straps[top][coat],),'straps',p.color(171)))
    if coat:
        layers.extend([
            ((59,) if female else (64,),'trim'+str(female),p.color(170)),
            ((60,) if female else (65,),'jacket'+str(female),p.color(170))])
    if cape:
        layers.append(((72,74) if female else (77,79),'manteau1',p.color(178)))
    for parts,mat,base in layers:
        shader=_fabric(fetch,mat,c.side)
        for xyz,faces,n,uv,t in _surfaces(body,parts,with_tangent=True):
            c.draw(_fit(xyz,p),faces,base+7,uv=uv,shader=shader(n,t))
    if cape:
        for xyz,faces,n,uv in _surfaces(body,(73,) if female else (78,)):
            glint=np.clip(n@c.view,0.,1.)**6
            c.draw(_fit(xyz,p),faces,np.array([102,100,88])+glint[:,None]*130)
    else:
        draw_accessories(c,p,fetch,body)
