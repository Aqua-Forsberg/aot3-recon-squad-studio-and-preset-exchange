"""Use the creator's neutral eyelid openings, eye and eyebrow meshes.

Bone-driven posing, lighting and highlights are portrait approximations.
"""
import struct
import zlib
import numpy as np
from PIL import Image
from hair import _chunks


def _part(chunks, index):
    vertices, nv = chunks[4]
    layout, nl = chunks[5]
    indices, ni = chunks[7]
    if not 0 <= index < min(nv, nl, ni):
        raise ValueError('Missing eye geometry')
    v = p = t = 0
    for j in range(index + 1):
        _, stride, n, _ = struct.unpack_from('<4I', vertices, v)
        if not (32 <= stride <= 80 and 0 < n <= 65536):
            raise ValueError('Unsupported eye vertices')
        streams, current, fields = struct.unpack_from('<3I', layout, p)
        if streams != 1 or current != j or not 1 <= fields <= 20:
            raise ValueError('Invalid eye attribute table')
        length, width, _ = struct.unpack_from('<3I', indices, t)
        if width != 16 or not 0 < length < 100000 or length % 3:
            raise ValueError('Invalid eye triangles')
        if j != index:
            v += 16 + n * stride
            p += 12 + fields * 8
            t = (t + 12 + 2 * length + 3) & ~3
    xyz = np.ndarray((n, 3), '<f4', buffer=vertices, offset=v + 16,
                     strides=(stride, 4)).copy()
    faces = np.frombuffer(indices, '<u2', length, t+12).reshape(-1, 3)
    if not np.isfinite(xyz).all() or faces.max() >= n or np.abs(xyz).max() > 200:
        raise ValueError('Invalid eye mesh')
    for k in range(fields):
        stream, off, typ, role = struct.unpack_from('<4H', layout, p+12+k*8)
        if (stream, typ, role) == (0, 10, 5) and off <= stride - 4:
            uv = np.ndarray((n, 2), '<f2', buffer=vertices, offset=v+16+off,
                            strides=(stride, 2)).astype(np.float32)
            if np.isfinite(uv).all() and np.abs(uv).max() < 2:
                return xyz, faces, uv
    raise ValueError('Missing eye UVs')


def _mip(fetch, part, length, channel=0):
    data = fetch('R_G1T[MPR_Rumble_Character_CCFACE_'+part+'_kidsalb]')
    if (len(data) < length + 56 or data[:8] != b'GT1G6600'
            or data[37] != 0x59):
        raise ValueError('Unsupported eye texture')
    size, raw = 256, data[-length:][:32768]
    if data[38] == 0x99 and struct.unpack_from('<II', data, 188) == (len(data)-length, length):
        # 512px BC1 base level spans two independently compressed G1T pages.
        base = bytearray()
        for i in (172,180):
            off, n = struct.unpack_from('<II', data, i)
            if (off < 196 or n <= 4 or off + n > len(data)-length
                    or struct.unpack_from('<I', data, off)[0] != n-4):
                raise ValueError('Invalid eye texture page')
            stream = zlib.decompressobj()
            page = stream.decompress(data[off+4:off+n],65537)
            if not stream.eof or stream.unused_data or len(page) != 65536:
                raise ValueError('Invalid eye texture length')
            base.extend(page)
        size, raw = 512, bytes(base)
    return np.asarray(Image.frombytes('RGBA', (size, size), raw, 'bcn', (1, 'BC1')),
                      np.float32)[:, :, channel]


def _highlight(fetch):
    """The creator's specular highlight occupies one quadrant of a tiled BC7 map."""
    data=fetch('R_G1T[MPR_Rumble_Character_CCFACE_eyetw_l_kidsalb]')
    if len(data)<268 or data[:8]!=b'GT1G6600' or data[37:39]!=b'\x5f\x99':
        raise ValueError('Unsupported eye highlight texture')
    tex=np.empty((512,512),np.float32)
    for page in range(4):
        off,n=struct.unpack_from('<II',data,220+8*page)
        if (off<268 or n<=4 or off+n>len(data)
                or struct.unpack_from('<I',data,off)[0]!=n-4):
            raise ValueError('Invalid highlight texture page')
        stream=zlib.decompressobj()
        raw=stream.decompress(data[off+4:off+n],65537)
        if not stream.eof or stream.unused_data or len(raw)!=65536:
            raise ValueError('Invalid highlight texture length')
        rgba=Image.frombytes('RGBA',(256,256),raw,'bcn',(7,'BC7'))
        y,x=divmod(page,2)
        tex[y*256:y*256+256,x*256:x*256+256]=np.asarray(rgba)[:,:,3]
    return tex


# R_GRP[CC_FACE_0000] and R_GRP[CC_FACE_0003], rows 0..17. The saved
# values identify individual left/right mesh groups, not slider ordinals.
_LASH_GROUPS = (
    0x91542d81, 0xb8768d3b, 0x78f603e0, 0xa018639a,
    0x6097da3f, 0x87ba39f9, 0x4839b09e, 0x6f5c1058,
    0xc8920ecc, 0x1427cfd2, 0x963c708d, 0xe1d23193,
    0x63e6d24e, 0xaf7c9354, 0x3191340f, 0x7d26f515,
    0xff3b95d0, 0x4ad156d6)


def _lashes(c, data, chunks, p, sign, top, bot, ink):
    """Pose the creator's five upper and four lower pairs independently."""
    from bindings import part_pose
    for upper, first, last, parameter, path in (
            (True,8,18,111,top), (False,0,8,156,bot)):
        side=int(sign<0)
        code=p.number(parameter+side)&0xffffffff
        if not code:
            continue
        if code not in _LASH_GROUPS[first+side:last:2]:
            p.warnings.append('Unknown eyelash style. Only the lid edge is shown on this side.')
            continue
        index=_LASH_GROUPS.index(code)
        xyz,tri,_=_part(chunks,index)
        xyz=part_pose(data,chunks,p.worlds,index,xyz)
        # Compensate for the neutral portrait's slightly relaxed eyelids.
        # Move the posed strip as a unit, preserving the original tips.
        row=path[::int(-sign)]
        delta=xyz[:,1]-np.interp(xyz[:,0],row[:,0],row[:,1])
        offset=np.percentile(delta,20 if upper else 80)
        xyz[:,1]+=np.clip((.025 if upper else -.015)-offset,-1.2,1.2)
        c.draw(xyz,tri,ink,bias=.59)


def _brows(c, fetch, p):
    # Creator table 120 has an enabled zero/default entry before the 26
    # material hashes. The blank rows have index 255. Use the first brow
    # mesh for the default so it still receives this scout's pose and tint.
    code = p.number(22) & 0xffffffff
    options = {((base + 0x59db6a41*j) & 0xffffffff): i+j
               for base, i, count in ((0x04af7386, 0, 9), (0x8cb1d2e4, 9, 10),
                                       (0x6e8f9c83, 19, 7)) for j in range(count)}
    if code and code not in options:
        p.warnings.append('Unknown brow style. The default brow is shown.')
    if code and code not in options:
        p.warnings.append('Unknown eyebrow style. Showing the default shape.')
    which = options.get(code, 0)
    from bindings import part_pose
    data=fetch('R_G1M[CC_EYEBROW]')
    ch=_chunks(data)
    xyz, tri, uv = _part(ch, which)
    xyz=part_pose(data,ch,p.worlds,which,xyz)
    xyz[:,1]+=.205
    color = p.color(84 if p.match else 23)
    tex = _mip(fetch, 'eyebrow', 43688)
    c.draw(xyz, tri, color*.8+[5,4,5], uv=uv, bias=.14,
           brightness=(tex/80).clip(.62, 1.3))


def _upper_lids(fetch, data, chunks, p):
    """Include the upper-lid weights that live outside the base skin."""
    if not (p(39) or p(40)):
        return p.lids
    from bindings import part_pose
    from creator_pose import creator_pose
    from readrig import Rig
    # Position and corner controls already affect the skin. Middle and
    # outside height instead drive the lash-line geometry, even when the
    # creator hides the lashes. Isolate those two joint displacements.
    neutral=bytearray(p.data)
    for dial in (39,40):
        struct.pack_into('<f',neutral,12+12*dial,0.)
    reference=creator_pose(fetch,neutral,Rig(data))[2]
    lids={}
    for sign,(upper,lower) in p.lids.items():
        # The first upper strip runs from inner to outer corner on all
        # seven bases, unlike the shortened ornamental lash variants.
        index=8+int(sign<0)
        vertices=_part(chunks,index)[0]
        base=part_pose(data,chunks,reference,index,vertices)
        delta=part_pose(data,chunks,p.worlds,index,vertices)-base
        top=upper.copy()
        distance=np.abs(top[1:-1,0,None]-base[:,0])
        weights=np.maximum(0.,1.-(distance-distance.min(axis=1,keepdims=True))/.35)
        top[1:-1]+=(weights@delta)/weights.sum(axis=1,keepdims=True)
        # Preserve the shared duct and corner. Combined extreme sliders
        # can close the eye but must never invert the eye surface.
        top[1:-1,1]=np.maximum(top[1:-1,1],lower[1:-1,1])
        lids[sign]=(top,lower)
    return lids


def draw_eyes(c, fetch, p):
    from bindings import part_pose
    data=fetch(f'R_G1M[CC_FACE_{p.data[0x90b]:04d}]')
    chunks=_chunks(data)
    lids=_upper_lids(fetch,data,chunks,p)
    xyz, tri, uv = _part(chunks, 19)
    xyz=part_pose(data,chunks,p.worlds,19,xyz)
    # Each ring follows the deformed tear duct, eyelids and eye corners.
    # Fit the eye material to its own model UVs, retaining per-eye colors.
    tex=_mip(fetch,'eye_l_0000',43520)
    n=len(tex)
    pos=(np.arange(n,dtype='f')+.5)/n
    u,v=pos[None,:],pos[:,None]
    sx,sy=[max(.1,1+.8*(p(53)+p(i))) for i in (54,55)]
    x=(u-.50+.20*p(63))/(.164*sx)
    y=(v-.5-.1*p(62))/(.164*sy)
    rr=x*x+y*y
    from raster import _sample
    lum=_sample(tex,.5+.164*x,.5+.164*y)/121.
    lum*=np.clip(.76+.4*y,.31,1.08)*np.clip(1.-(rr-.73)*2.8,.34,1.)
    hx,hy=[max(.2,1+p(57)+p(i)) for i in (58,59)]
    if p.number(32):
        pupil=_sample(_mip(fetch,'eyepu_l',43520,3),.5+.164*x,.5+.164*y)>127
        if p.number(56):
            # Scale around the highlight centre, independently of the iris.
            h=.594+.164*(x-.57-p(60))/hx
            v=.574+.164*(y-.45+p(61))/hy
            glints=(_sample(_highlight(fetch),h,v)>96)&(rr<=1)
    for sign,parameter in ((-1,64),(1,65)):
        use=xyz[:,0]*sign>0
        eye=xyz[use]
        material=uv[use].copy()
        if sign>0:
            material[:,0]=1.-material[:,0]
        vtx=np.c_[eye[:,:2],np.ones(len(eye))]
        scale=np.linalg.lstsq(vtx,material,rcond=None)[0]
        upper,lower=lids[sign]
        a=np.linspace(0.,1.,25)
        b=np.linspace(0.,1.,11)
        def curve(row):
            t=np.linspace(0.,1.,len(row))
            # Quadratic interpolation of the native lid edge in three axes.
            q=np.stack([np.interp(a,t,v) for v in row.T],1)
            for _ in range(3):
                q[1:-1]=.25*q[:-2]+.5*q[1:-1]+.25*q[2:]
            return q
        top=curve(upper)
        bot=curve(lower)
        # Relax the fully open bind pose. Preserve the angle from the
        # two deformed corners and the curvature of each control point.
        gap=np.maximum(0,top[:,1]-bot[:,1])
        top[:,1]-=gap*.097
        bot[:,1]+=gap*.078
        ratio=b[None,:,None]
        points=top[:,None]*(1-ratio)+bot[:,None]*ratio
        edge=(4*a*(1-a))**.45
        points[:,:,2]+=.35*edge[:,None]*(4*b*(1-b))[None,:]
        points=points.reshape(-1,3)
        # Keep the iris on a plane facing forward. Draping the UVs over
        # the upper lid makes the pupil slant in a three-quarter view.
        screen=c.project(points)[:,0]
        left,right=screen.min(),screen.max()
        middle=(left+right)*.5
        toward=1 if screen[0]<screen[-1] else -1
        coords=np.c_[points[:,:2],np.ones(len(points))]@scale
        coords[:,0]=.5+.61*toward*(screen-middle)/max(right-left,1)-.079
        coords[:,1]+=.014
        def grid(cols):
            k=np.arange(len(a)*cols).reshape(-1,cols)[:-1,:-1].ravel()
            return np.vstack((np.c_[k,k+1,k+cols],np.c_[k+cols,k+1,k+cols+1]))
        faces=grid(len(b))
        light=(.46+.54*np.minimum(1,1.55*b[None,:]))*(.67+.33*edge[:,None])
        light=light.reshape(-1,1)
        c.draw(points,faces,light*[234,232,224],bias=.48)
        if p.number(32):
            c.draw(points,faces,light*(p.color(parameter)+[7,7,10]),uv=coords,
                   opacity=rr<=1,brightness=lum.clip(.13,1.37),bias=.481)
            c.draw(points,faces,[7,6,14],uv=coords,opacity=pupil&(rr<=1),bias=.482)
            if p.number(56):
                c.draw(points,faces,[255,255,255],uv=coords,opacity=glints,bias=.483)
        ink=p.color(113)*.21+[5,4,6]
        def line(path,radius,color,shift=0):
            q=path.copy()
            q[:,1]+=shift
            r=q.copy()
            r[:,1]+=radius
            c.draw(np.stack((q,r),1).reshape(-1,3),grid(2),color,bias=.56)
        line(top,(.22+.092*bool(p.number(111+int(sign<0))))*(.44+.73*edge)*(1.18-.53*a),ink,-.052)
        line(bot,-.138*edge,p.color(81)*.78+ink*.22,-.048)
        line(bot,-.068*edge,ink*.60+p.color(81)*.40,.016)
        fold=.37+.12*p(51)+.21*np.interp(a,[0,.5,1.],[p(50),p(48),p(49)])
        line(top,.052*edge,p.color(81)*.61+ink*.39,fold*(.55+.45*edge))
        _lashes(c,data,chunks,p,sign,top,bot,ink)
    _brows(c,fetch,p)


def eyelids(rest,posed):
    # The outer and inner points are shared by the upper and lower curves.
    # Use landmarks on the undeformed mesh so all seven heads resolve
    # their own vertex numbers. Only posed coordinates go into the icon.
    lids={}
    for sign in (-1,1):
        def near(x,y,z):
            delta=rest-[sign*x,y,z]
            return posed[np.sum(delta*delta,axis=1).argmin()]
        outer=near(5.5,155.77,6.74)
        inner=near(1.85,155.82,8.2)*.39+near(2.16,155.54,8.02)*.61
        top=np.array([outer,near(4.99,156.22,7.37),near(4.55,156.36,7.73),
                    near(3.97,156.45,8.06),near(3.37,156.48,8.26),
                    near(2.69,156.39,8.37),near(2.13,156.19,8.36),inner])
        bot=np.array([outer,near(5.01,155.06,6.95),near(4.51,154.65,7.05),
                    near(4.02,154.43,7.27),near(3.22,154.42,7.47),
                    near(2.75,154.47,7.51),near(2.12,154.64,7.54),inner])
        lids[sign]=(top,bot)
    return lids
