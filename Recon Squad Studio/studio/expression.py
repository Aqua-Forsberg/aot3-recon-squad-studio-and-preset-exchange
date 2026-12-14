"""Neutralize the animation mesh at the lips, retaining the posed mouth corners."""
import numpy as np
from creator_pose import _multiply,_rotate
from readrig import check, world_matrices, read_poses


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
        x,y,z=surface.xyz.T
        amount=np.clip((151-y)*.9,0,1)*np.clip((z-4)*.5,0,1)
        # Preserve the creator's jaw rather than borrowing a dialogue pose.
        amount*=np.clip((y-145.8)*.72,0,1)
        xyz+=(closed-xyz)*amount[:,None]
        # Use the known upper/lower boundaries shared across the seven
        # heads. A short strip joins their inside edges. It follows the
        # actual displaced corners even with extreme height and width.
        def curve(row):
            indices=[]
            for a,b,c in row:
                d=(x-a)**2+(y-b)**2+(z-c)**2
                i=d.argmin()
                check(d[i]<.04)
                indices.append(int(i))
            return indices
        outer=[(.48,148.96,9.17),(.91,148.92,8.94),(1.32,148.8,8.61),
               (1.67,148.7,8.30),(1.81,148.54,8.02)]
        inner=[(.47,147.78,8.68),(.89,147.8,8.5),(1.25,147.86,8.27),
               (1.68,147.6,7.82),(1.86,148.02,7.85)]
        def mirror(row,mid):
            return curve([(-x,y,z) for x,y,z in row[::-1]]+[mid]+row)
        upper=mirror(outer,(0.,148.88,9.23))
        lower=mirror(inner,(0.,147.77,8.75))
        # Start with the actual posed rim, retaining the relative offsets
        # between the vermilion, the corners and the chin.
        self.contact=(xyz[upper]+xyz[lower])*.5
        # Remove the open mesh's resting droop, measured along the five
        # contact pairs on either side. An additive correction preserves
        # changes in corner height, fullness and mouth shape from the rig.
        bias=np.array([0.,-.015,-.01,.012,.22,.09])
        self.contact[:,1]+=bias[np.abs(np.arange(len(upper))-5)]
        # Fit each pair to the same contact line without flattening either lip.
        for arr,sign in ((upper,1),(lower,-1)):
            xyz[arr]=self.contact
            xyz[arr,1]+=.04*sign
            xyz[arr,2]+=.009*sign
        self.tri=np.array([t for a,b,c,d in zip(upper,lower,upper[1:],lower[1:])
                          for t in ((a,b,c),(b,d,c))],dtype=np.int32)
        for sign,i in ((-1,0),(1,-1)):
            def find(x,y,z):
                return curve([(sign*x,y,z)])[0]
            a,b,c=lower[5+3*sign],lower[5+4*sign],lower[i]
            d=find(1.31,147.53,8.02)
            e=find(1.77,148.23,7.94)
            f=find(1.69,148.48,7.96)
            self.tri=np.vstack((self.tri,[[a,d,b],[c,e,upper[i]],[e,f,upper[i]]]))
        from cosmetics import Cosmetics
        self.cosmetics=Cosmetics(fetch,p)
        self.tint=p.color(124)
        self.alpha=np.clip(p(125),0,1) if self.cosmetics.lip is not None else 0.
        self.width=max(.65,abs(self.contact[-1,0]))

    def refine(self,xyz):
        # The joined border has two close rings. Recess just the contact
        # and roll the upper and lower surfaces into it, fading before the
        # corners. Work in object space before recomputing normals.
        x,y,z=xyz.T
        t=np.abs(x)/self.width
        dy=y-np.interp(x,self.contact[:,0],self.contact[:,1])
        dz=z-np.interp(x,self.contact[:,0],self.contact[:,2])
        local=(t<1.25)&(abs(dy)<1.02)&(dz>-.94)
        q=dy[local]
        f=np.maximum(0,1-t[local]**2)*np.clip((dz[local]+.94)*1.8,0,1)
        z[local]+=f*((.034+.024*self.p(80))*np.exp(-((q+.24)/.19)**2)
                     -.047*np.exp(-(q/.14)**2))

    def shade(self,rgb,base,points):
        x,y,z=points.T
        m=(abs(x)<self.width*1.79)&(abs(y-self.contact[5,1])<1.6)&(z>6.)
        if not m.any():return
        t=np.abs(x[m])/self.width
        dy=y[m]-np.interp(x[m],self.contact[:,0],self.contact[:,1])
        dz=z[m]-np.interp(x[m],self.contact[:,0],self.contact[:,2])
        # Blend toward unpainted skin at the border, with a warmer upper
        # plane, soft lower-lip highlight and a tapered contact shadow.
        edge=np.clip((1.60-np.sqrt((t*.92)**2+(dy*1.25)**2))*1.72,0,1)
        edge*=np.clip((dz+1.65)*1.25,0,1)
        edge=edge*edge*(3-2*edge)
        width=(.32+np.where(dy>0,self.p(79),self.p(80))*.135)*(1-.44*t)
        fade=np.clip((1.12-t)*3.2,0,1)
        # Keep the seam narrow at the corners, even on a short mouth.
        dy+=.025*np.sin(5.7*t)*np.clip(1.-t,0,1)
        bow=.036*np.sin(7.*t)*np.clip(1.-t,0,1)
        local=base[m]*[1.015,.989,.98]*np.clip(1.-.017*t**2,.93,1.)[:,None]
        if self.alpha:
            mask,gloss=self.cosmetics.lipstick(t,dy-bow,width)
            tint=mask*fade*np.exp(-((dy-bow)/(1.31*width))**4)
            local+=(self.tint-local)*(.76*self.alpha*tint[:,None])
            local+=(255-local)*(.57*self.alpha*(fade*gloss)[:,None])
        value=1.+fade*(-.145*np.exp(-((dy-.13-bow)/.155)**2)
                         +.077*np.exp(-((dy+.21)/.128)**2)
                         -.09*np.exp(-((dy+.42)/.24)**2))
        seam=np.exp(-(dy/(.068+.014*t))**2)*fade
        local*=value[:,None]*(1-seam[:,None]*[.56,.69,.65])
        local*=1.-.085*np.minimum(1,t[:,None]**2)
        rgb[m]+=(local-rgb[m])*edge[:,None]
