"""Neutralize the animation mesh at the lips, retaining the posed mouth corners."""
import numpy as np
from creator_pose import _multiply,_rotate
from readrig import check, world_matrices, read_poses


def _ease(x):
    t=np.clip(x,0.,1.)
    return t*t*(3.-2.*t)


def closure_weight(rest):
    """Falloff of the neutral lip pose on skin and facial hair, in bind space."""
    x,y,z=rest.T
    sides=_ease((2.65-abs(x))/1.35)
    vertical=_ease((y-146.30)/1.20)*_ease((150.00-y)/.94)
    return sides*vertical*_ease((z-5.50)/1.60)


def _lip_boundary(surface):
    x,y,z=surface.xyz.T
    # The open head includes a folded strip extending into the mouth.
    # The same 36 edges bound the visible lips on all seven heads.
    from subdivision import _edges
    folded=(abs(x)>1.4)&(abs(x)<2.4)&(y>148.)&(y<148.68)&(z>7.1)
    keep=~folded[surface.triangles].any(1)
    face=surface.triangles[keep].astype(np.int32)
    # Edge keys must hold a pair of indices beyond the 16-bit mesh format.
    src,dst,order,first,count=_edges(face,len(x))
    boundary=order[first[count==1]]
    links=dict(zip(src[boundary],dst[boundary]))
    start=np.argmin(x*x+(y-148.88)**2+(z-9.23)**2)
    ring=[]
    i=start
    while i in links:
        ring.append(i)
        i=links.pop(i)
    check(i==start and len(ring)==36)
    rim=np.array(ring,np.int32)
    upper=rim[np.arange(-4,5)]
    lower=rim[18-np.array([-5,-3,-2,-1,0,1,2,3,5])]
    sides=np.array([-1,1])
    def pair(a,b,c):
        d=(x-sides[:,None]*a)**2+(y-b)**2+(z-c)**2
        idx=d.argmin(axis=1)
        check(folded[idx].all() and (d.min(axis=1)<.001).all())
        return idx
    corners=pair(1.936,148.61,8.05)
    ends=pair(1.86,148.02,7.85)
    return keep,rim,upper,lower,corners,ends


class Mouth:
    def __init__(self,fetch,p,rig,bones,xyz,morph):
        self.p=p
        surface=rig.surfaces[0]
        # At rest the animated lips are over one centimetre apart. Invert
        # only the oral part of an opening movement on the rig. The eye and
        # brow portion of that movement must never reach the creator pose.
        joint,data=read_poses(fetch('R_G1FPOSE[CC_FACE_0000]'),rig)
        use=data['channel']==424
        oral=rig.remap[np.r_[714:745,755:760,773:775,776:778]]
        use&=np.isin(joint,oral)
        b=bones.copy()
        for j,d in zip(joint[use],data[use]):
            b['pos'][j,1]-=d['pos'][1]
            b['scale'][j]*=2-d['scale']
            b['quat'][j]=_multiply(b['quat'][j],_rotate(-d['euler'][:3]))
        # Undoing a speech pose also pushes the lips forward and pinches
        # the corners. Only the vertical motion is needed for closure.
        # Keep the creator's depth, relax the sides and move facial hair
        # with the same transforms as the skin.
        self.worlds=world_matrices(b)
        closed=surface.skin(self.worlds,morph)
        amount=closure_weight(surface.xyz)
        self.keep,rim,upper,lower,corners,ends=_lip_boundary(surface)
        tips=(xyz[corners]+xyz[ends])*.5
        xyz+=(closed-xyz)*amount[:,None]
        # Keep the original mouth height and width controls on the rim.
        # Remove the resting droop of the open mesh before fitting both
        # lips to the same contact line.
        line=(xyz[upper]+xyz[lower])*.5
        self.contact=np.vstack((tips[0],line,tips[1]))
        bias=np.array([0.,-.038,-.014,.06,.27,.03])
        self.contact[:,1]+=bias[np.abs(np.arange(11)-5)]
        h=self.contact[:,1]
        h[1:-1]=.25*(h[:-2]+2*h[1:-1]+h[2:])
        xyz[corners]=self.contact[[0,-1]]
        for arr,sign in ((upper,1),(lower,-1)):
            xyz[arr]=self.contact[1:-1]
            xyz[arr,1]+=.04*sign
            xyz[arr,2]+=.009*sign
        self.tri=np.array([t for a,b,c,d in zip(upper,lower,upper[1:],lower[1:])
                          for t in ((a,b,c),(b,d,c))],dtype=np.int32)
        # Close each corner with a fan. Reverse the winding on the
        # opposite cheek to keep the surface normals facing out.
        for side,tip in zip((-1,1),corners):
            arc=rim[side*np.arange(4,14)]
            patch=[[b,a,tip] for a,b in zip(arc,np.roll(arc,-1))]
            patch.append(rim[side*np.array([15,14,13])])
            patch=np.array(patch,np.int32)
            self.tri=np.vstack((self.tri,patch if side>0 else patch[:,::-1]))
        from cosmetics import Cosmetics
        self.cosmetics=Cosmetics(fetch,p)
        self.tint=p.color(124)
        self.alpha=np.clip(p(125),0,1) if self.cosmetics.lip is not None else 0.
        self.width=max(.65,(self.contact[-1,0]-self.contact[0,0])*.5)
        check((np.diff(self.contact[:,0])>0).all())

    def refine(self,xyz):
        # Round the lower lip and recess the contact before computing normals.
        x,y,z=xyz.T
        t=np.abs(x)/self.width
        dy=y-np.interp(x,self.contact[:,0],self.contact[:,1])
        dz=z-np.interp(x,self.contact[:,0],self.contact[:,2])
        local=(t<1.05)&(abs(dy)<.91)&(dz>-.94)
        q=dy[local]
        f=np.maximum(0,1-t[local]**2)*np.clip((dz[local]+.94)*1.8,0,1)
        z[local]+=f*((.16+.048*self.p(80))*np.exp(-((q+.28)/.24)**2)
                     -.055*np.exp(-(q/.12)**2))

    def material(self,points,n,albedo,atlas):
        """Map the open lip texture to the joined rim before face lighting."""
        from raster import _sample
        x,y,z=points.T
        m=(abs(x)<self.width*1.46)&(abs(y-self.contact[5,1])<1.35)&(z>5.)
        if not m.any():return
        t=np.abs(x[m])/self.width
        dy=y[m]-np.interp(x[m],self.contact[:,0],self.contact[:,1])
        dz=z[m]-np.interp(x[m],self.contact[:,0],self.contact[:,2])
        bow=.042*np.sin(7.*t)*np.clip(1.-t,0,1)
        width=(.42+np.where(dy>0,self.p(79),self.p(80))*.135)*(1-.55*t*t)
        width=np.maximum(width,.12)
        q=(dy-np.maximum(0.,bow)*np.clip(dy/.1,0,1))/width
        fade=np.clip((1.13-t)*3.2,0,1)
        fade*=fade*(3-2*fade)
        # Re-sample the two sides of the open atlas along the closed
        # contact. The unused center of the texture is the oral cavity.
        u=.5+(x[m]/self.width)*(63./1024.)
        v=np.where(dy>0,520.-10.*q,548.-8.*q)/1024.
        lip=np.stack([_sample(atlas[:,:,i],u,v) for i in range(3)],axis=1)
        lip=lip/[206.,160.,132.]
        border=np.sqrt(((t-1.)/.43)**2+(dy/.46)**2)
        corner=np.clip(2.-2.*border,0,1)
        weight=np.maximum(np.clip((1.55-abs(q))*1.65,0,1)*fade,corner)
        weight*=np.clip((dz+1.)*3.,0,1)
        albedo[m]+=(lip-albedo[m])*weight[:,None]
        # The joined border has the skin's authored normals. Add just the
        # change of slope across the closed lip, retaining the cheek light.
        tilt=.29*np.exp(-((q+.43)/.34)**2)-.075*np.exp(-((q-.3)/.45)**2)
        n[m,1]+=tilt*fade
        n[m]/=np.maximum(np.linalg.norm(n[m],axis=1,keepdims=True),1e-8)
        return m,t,dy,bow,width,fade

    def shade(self,rgb,region):
        """Apply the saved cosmetics and the occlusion between the lips."""
        if region is None:return
        m,t,dy,bow,width,fade=region
        local=rgb[m]
        if self.alpha:
            mask,gloss=self.cosmetics.lipstick(t,dy-bow,width)
            tint=mask*fade*np.exp(-((dy-bow)/(1.31*width))**4)
            local+=(self.tint-local)*(.76*self.alpha*tint[:,None])
            local+=(255-local)*(.57*self.alpha*(fade*gloss)[:,None])
        seam=np.exp(-(dy/.05)**2)*fade
        local*=1.-seam[:,None]*[.36,.46,.43]
        rgb[m]=local
