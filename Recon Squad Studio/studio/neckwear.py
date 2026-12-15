"""Local creator face covering, collar and pendant with neutral cloth poses."""
import struct
import numpy as np
from PIL import Image
from hair import _chunks
from readrig import check, _streams
from raster import VIEW, _sample


_STYLE = {7:(8,''),14:(9,''),16:(9,'01'),17:(9,'02')}


def _texture(fetch, model, tone, channel):
    key = f'R_G1T[MPR_Rumble_Character_CCACC{model:04d}_acc{tone}_kids{channel}]'
    data = fetch(key)
    if (len(data)!=43900 or data[:8]!=b'GT1G6600' or data[37:39]!=b'\x59\x88'
            or struct.unpack_from('<II',data,204)!=(212,43688)):
        raise ValueError('Unsupported neck accessory material')
    tex = Image.frombytes('RGBA',(256,256),data[212:212+32768],'bcn',(1,'BC1'))
    return np.asarray(tex,np.float32)[:,:,:3]


def _cloth(raw,part,field,worlds):
    # A scarf tie or pendant has a neutral cloth grid instead of explicit
    # positions. The two sets of four weights select columns and rows.
    start = raw.rfind(b'ONUN6300')
    check(start>=0 and part in (0,1))
    start += part*4452
    joint, = struct.unpack_from('<I',raw,start+32)
    count, = struct.unpack_from('<I',raw,start+68)
    check((joint,count) in ((6,9),(8,14)) and start+460+44*count<=len(raw))
    grid = np.ndarray((count,6),'<f4',buffer=raw,offset=start+460,strides=(44,4))
    transform = worlds[joint]
    weights = field(0,4)
    columns = field(16,4)
    ids = field(68,16,'u1').reshape(-1,4,4)
    check(ids.max()<count)
    normal = field(84,4)
    ctrl = np.einsum('vijk,vi,vj->vk',grid[ids],columns,weights)
    xyz = ctrl[:,:3]+normal[:,3:4]*ctrl[:,3:]
    # The fixed end of the knot is stored as a local position.
    pinned = weights[:,3]==1
    xyz[pinned] = weights[pinned,:3]
    return xyz@transform[:3,:3].T+transform[:3,3],normal[:,:3],field(116,2,'<f2')


def _parts(raw,worlds):
    ch = _chunks(raw)
    indices,count = ch[7]
    start = 0
    check(count==ch[4][1] and count in (2,3))
    for i,(stride,n,buf) in enumerate(_streams(ch[4][::-1])):
        def field(offset,cols,dtype='<f4'):
            return np.ndarray((n,cols),dtype,buffer=buf,offset=offset,
                              strides=(stride,np.dtype(dtype).itemsize))
        check(1<=n<=65536 and stride in (120,52,60))
        length,width,_ = struct.unpack_from('<3I',indices,start)
        check(width==16 and 0<length<100000 and length%3==0)
        faces = np.frombuffer(indices,'<u2',length,start+12).reshape(-1,3)
        start = (start+12+length*2+3)&~3
        if stride==120:
            xyz,normals,uv = _cloth(raw,i,field,worlds)
        else:
            xyz,normals,uv = field(0,3),field(stride-24,3,'<f2'),field(stride-12,2,'<f2')
        check(faces.max()<n and np.isfinite(xyz).all() and np.abs(xyz).max()<200 and
              np.isfinite(normals).all() and np.isfinite(uv).all())
        yield xyz,faces,normals.astype(np.float32),uv.astype(np.float32)


def draw_neckwear(c,p,fetch):
    style = _STYLE.get(p.data[0x8ff])
    if p.data[0x8ff]==255:
        return
    if p.data[0x914]==204:
        from accessories import draw_choker
        return draw_choker(c,p,fetch)
    if style is None or p.data[0x914]!=170+style[0]:
        p.warnings.append('Unsupported neck accessory was omitted.')
        return
    model,tone=style
    raw = fetch(f'R_G1M[CC_ACC_{model:04d}]')
    albedo = _texture(fetch,model,'' if tone=='02' else tone,'alb')
    normals = _texture(fetch,model,tone,'nmh')
    dye = p.color(181)+7
    before = c.depth.copy()
    for xyz,faces,n,uv in _parts(raw,p.worlds):
        u,v = uv.T
        base = np.stack([_sample(ch,u,v) for ch in albedo.transpose(2,0,1)],axis=1)
        bump = _sample(normals[:,:,1],u,v)/127.5-1
        diffuse = (n @ np.array([-.38*c.side,.69,.61],np.float32)+.33*bump).clip(0,1)
        sheen = (n @ np.array([-.78*c.side,.39,.49],np.float32)).clip(0,1)
        rim = (1.-np.abs(n@ c.view).clip(0,1))**3
        if model==8:
            rgb = dye*(base/108.)*(.46+.63*diffuse[:,None])+10.*rim[:,None]
        else:
            leather = (v>=.35)&(v<=.63)
            rgb = dye*(base/128.)*(.41+.55*diffuse[:,None])
            rgb += (21.*sheen**7+6.*rim)[:,None]
            hardware = np.array([219.,177.,96.] if tone=='01' else
                                [58.,56.,54.] if tone=='02' else [204.,210.,219.])
            rgb[~leather] = hardware*(.19+.45*diffuse[~leather,None])
            rgb[~leather] += (155.*sheen**12+39.*rim)[~leather,None]
        c.draw(xyz,faces,rgb)
    # A short contact shadow directly below exposed seams. Keep it on
    # previously drawn skin, including when part of the collar is hidden.
    visible = c.depth>before
    length = max(1,round(.23*c.size/c.span))
    for step in range(1,length+1):
        shadow = (visible[:-step]&~visible[step:]&np.isfinite(before[step:])&
                  (c.depth[:-step]>before[step:])&
                  (c.depth[:-step]<before[step:]+1.25))
        c.color[step:][shadow] = c.color[step:][shadow]*(1.-.52/length)
