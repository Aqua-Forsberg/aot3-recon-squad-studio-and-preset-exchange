"""Pose the creator's eye shells, lashes and brows using the face skeleton."""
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


def _plane(fetch, part, length, channel=0, kind='alb'):
    data = fetch('R_G1T[MPR_Rumble_Character_CCFACE_'+part+'_kids'+kind+']')
    if (len(data) < length + 56 or data[:8] != b'GT1G6600'
            or data[37] != (0x5c if kind=='etm' else 0x59)):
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
    if kind=='etm':
        return np.asarray(Image.frombytes('L',(size,size),raw,'bcn',(4,'BC4')),np.float32)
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


def _lashes(c, data, chunks, p, sign, ink):
    """Pose the creator's five upper and four lower pairs independently."""
    from bindings import part_pose
    for first, last, parameter in (
            (8,18,111), (0,8,156)):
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
        c.draw(xyz,tri,ink)


def _brows(c, fetch, p):
    # The appearance record stores the selected brow separately from
    # the editor parameter. Table 120 numbers the 26 meshes from one.
    style = p.data[0x8f5]
    if style==0:
        return
    if not 1<=style<=26:
        p.warnings.append('Unknown eyebrow style. Showing the default shape.')
        style=1
    which = style-1
    from bindings import part_pose
    data=fetch('R_G1M[CC_EYEBROW]')
    ch=_chunks(data)
    xyz, tri, uv = _part(ch, which)
    xyz=part_pose(data,ch,p.worlds,which,xyz)
    # Match the handedness of the face materials before the camera
    # turn. Asymmetric cuts then stay on the same side as the skin.
    xyz[:,0]*=-1.
    color = p.color(84 if p.match else 23)
    tex = _plane(fetch, 'eyebrow', 43688)
    c.draw(xyz, tri, color*.8+[5,4,5], uv=uv, bias=.14,
           brightness=(tex/80).clip(.62, 1.3))


def _eye_controls(fetch):
    """Read FaceEditEyeAnim's iris and catchlight coefficients for this build."""
    data=fetch('RtRigEnt.CharacterCreate.FaceEditEyeAnim.mud')
    if len(data)!=32660 or data[:8]!=b'_DOK0000':
        raise ValueError('Unrecognized eye material rules')
    fields=(0xb3e12a6c,0x800ff310,0xbd2fb72f,0x53a729cc,0x5b0c5eeb,
            0x4c46f4c9,0x6b0c141e,0x2df87d7d,0xfa716ec1,0x6eb0a720)
    for i,expected in enumerate(fields):
        if struct.unpack_from('<I',data,2580+36*i)[0]!=expected:
            raise ValueError('Unrecognized creator eye control order')
    values=[]
    for offset in (11136,11440,11480,17740,17780):
        tag,value,op=struct.unpack_from('<HfH',data,offset)
        if tag!=45 or op!=(31 if offset==11136 else 15) or not 0<abs(value)<=1:
            raise ValueError('Invalid eye material coefficient')
        values.append(value)
    return values


def draw_eyes(c, fetch, p):
    """Render the eye shells through the openings in the two head skins."""
    from bindings import part_pose
    data=fetch(f'R_G1M[CC_FACE_{p.data[0x90b]:04d}]')
    chunks=_chunks(data)
    ink=p.color(113)*.21+[5,4,6]

    # Part 22 is the recessed oral surface behind the lip seam.
    oral,tri,oral_uv=_part(chunks,22)
    c.draw(part_pose(data,chunks,p.worlds,22,oral),tri,[1.,.51,.49],
           uv=oral_uv,brightness=p.face_albedo[:,:,0])

    # The sclera, iris, pupil and catchlight have their own geometry.
    def mesh(part):
        points,faces,coord=_part(chunks,part)
        return part_pose(data,chunks,p.worlds,part,points),faces,coord
    sclera,white,white_uv=mesh(21)
    c.draw(sclera,white,[.92,.91,.92],uv=white_uv,brightness=p.face_albedo[:,:,1])
    if p.number(32):
        tex=_plane(fetch,'eye_l_0000',43520)
        mask=_plane(fetch,'eye_l_0000',43520,3)
        emission=_plane(fetch,'eye_l_0000',43520,kind='etm')
        pupil=_plane(fetch,'eyepu_l',43520,3)
        iris,tri,uv=mesh(19)
        pupil_mesh,pupil_tri,pupil_uv=mesh(20)
        if p.number(56):
            bright,bright_tri,bright_uv=mesh(18)
            glints=_highlight(fetch)
        zoom,dx,dy,gain_x,gain_y=_eye_controls(fetch)
        sx,sy=[max(.1,1-zoom*(p(53)+p(i))) for i in (54,55)]
        # Keep each material tied to its bind-space eye through the whole pose.
        sign=np.sign(_part(chunks,19)[0][:,0])
        # FaceEditEyeAnim applies opposite horizontal translations to
        # the two material slots. UV sampling uses the inverse transform.
        def material(coord):
            st=coord.copy()-.5
            st[:,0]+=sign*dx*p(63)
            st[:,1]+=dy*p(62)
            return .5+st/[sx,sy]
        v=(np.arange(len(tex))+.5)/len(tex)
        lum=tex/108.*np.clip(.57+3.3*(v[:,None]-.5),.21,1.12)
        def iris_light(rgb,u,v,*args):
            from raster import _sample
            return rgb+.70*_sample(emission,u,v)[:,None]
        color=np.where(sign[:,None]<0,p.color(64),p.color(65))
        c.draw(iris,tri,color+[7,7,10],uv=material(uv),
               opacity=mask,threshold=127,wrap_opacity=False,
               brightness=lum.clip(.06,1.5),shader=iris_light)
        c.draw(pupil_mesh,pupil_tri,[5,4,10],uv=material(pupil_uv),
               opacity=pupil,threshold=127,wrap_opacity=False)
        if p.number(56):
            st=material(bright_uv)
            if c.side<0:
                st[:,0]=1.-st[:,0]
            hx,hy=[max(.2,1+p(57)+p(i)) for i in (58,59)]
            st[:,0]=.5+(st[:,0]-.5+gain_y*(p(57)+p(60))*c.side)/hx
            st[:,1]=.5+(st[:,1]-.5+gain_x*(p(57)+p(61)))/hy
            c.draw(bright,bright_tri,[255,255,255],uv=st,opacity=glints,threshold=96,
                   wrap_opacity=False)
    for sign in (-1,1):
        _lashes(c,data,chunks,p,sign,ink)
    _brows(c,fetch,p)
