/* The game normally shares the player's generated skin across every player
   model. Give each assigned scout a render entry in the current scene. No
   queued references to actors are kept. All entries use the game's own map,
   resource references, render scheduler and graphics fence. */
typedef struct {
    B (*asset)(B,B);
    B *(*find)(B *,U);
    B *(*insert)(B *,B *,const B *);
    U (*hash)(B);
    B *(*load)(B *,B *,U,const U *);
    B (*ready)(B *,B *,B *,B *);
    void (*drop)(B *,B *,B *);
    B *(*pair)(B *,B *);
    void (*input)(B *,B *,B *,B *,B *,U);
    B *(*param)(B *,U);
    void (*submit)(B *,B *,U,B *);
    B (*done)(U);
    void (*detach)(B *,B *,U);
    void (*bind)(B *,U,B *);
} SkinAPI;
static SkinAPI skin;

typedef struct {
    B *manager,*sentinel,*lock,*entry,*graph;
    DWORD started,playerSince,lastCheck;
    const char *phase;
    U polls,updates,playerWait;
    int waiting,failed,retry;
} SkinSlot;
static SkinSlot skins[MAX_SCOUTS];
enum { SKIN_RESERVED=2, SKIN_SENT=3, SKIN_DRAWN=4 };
static void skinWord(B *p,U at,U v){memcpy(p+at,&v,sizeof v);}

static B *skinManager(B *g){
    if(!g)return NULL;
    Addr count=(Addr)ptr(g,0x16628);
    B *frames=ptr(g,0x16638);
    if(!count || count>4096 || !frames)return NULL;
    B *top=frames+16*(count-1);
    B *a=top[9]?ptr(top,0):NULL;
    B *b=a?ptr(a,0x10):NULL;
    B *c=b?ptr(b,0):NULL;
    return c?ptr(c,0xc0):NULL;
}
static B *skinOutput(B *graph){
    B *d=graph?ptr(graph,0x28):NULL;
    if(!d || !d[0x190] || !ptr(d,0x10))return NULL;
    return ptr(ptr(d,0x10),8*d[0x190]);
}
/* The native binder can return without installing a material while the
   rig is loading. Its slot-zero material references live in the draw
   groups of the face model. Check the same handles after the call. */
static int skinAttached(B *rig,B *expected){
    B *model=ptr(rig,0x28);
    if(!model || !expected || !num(model,0x330))return 0;
    B *groups=ptr(model,0x230);
    U count=num(model,0x32c);
    if(!groups || !count || count>4096)return 0;
    int found=0;
    for(U i=0;i<count;i++){
        B *group=groups+0x40*i;
        U n=num(group,0);
        if(!n)continue;
        B *handles=ptr(group,8),*keys=ptr(group,0x10);
        if(n>4096 || !handles || !keys)return 0;
        for(U j=0;j<n;j++){
            if(num(keys,4*j))continue;
            if(ptr(handles,8*j)!=expected)return 0;
            found=1;
        }
    }
    return found;
}
/* The player cache can be flagged before its scene entry and output are
   available. Only a completed material can serve as a fallback. */
static const char *playerSkinPending(B *m,B *cache){
    U id=num(cache,0x58);
    B *head=ptr(m,8);
    if(!head || id==0xffffffff || !cache[0x1e7])return "session";
    B *entry=skin.find(m,id);
    if(!entry || entry==head+0x18)return "entry";
    if(num(entry,0x14)!=SKIN_DRAWN || num(entry,0x10))return "render";
    if(!skin.done(id))return "graphics fence";
    B *output=skinOutput(ptr(entry,0));
    return output && ptr(output,0x28) ? NULL : "output";
}
/* Two distinct materials can point at the same underlying render target.
   The native pass stores the texture for channel j at j * layerCount + i. */
static U targetCount(B *d){
    return (U)d[0x190]*(d[0x191]>>4);
}
static int readyTargets(B *d){
    B *targets=ptr(d,0x18);
    U n=targetCount(d);
    if(!n || !targets)return 0;
    for(U i=0;i<n;++i){
        B *t=ptr(targets,8*i);
        if(!t || !ptr(t,0x28))return 0;
    }
    return 1;
}
static int sameTargets(B *d,B *other){
    B *a=ptr(d,0x18),*b=ptr(other,0x18);
    if(!b || !targetCount(other))return 1;
    for(U i=0;i<targetCount(d);i++){
        B *x=ptr(a,8*i);
        for(U j=0;j<targetCount(other);j++){
            B *y=ptr(b,8*j);
            if(y && (x==y || ptr(x,0x28)==ptr(y,0x28)))return 1;
        }
    }
    return 0;
}
/* The native parameter copier assumes the matching face descriptors exist. */
static int skinInputs(B *d,B *faceRig){
    B *types=ptr(d,0x80),*inputs=ptr(d,0x10),*params=ptr(faceRig,0x40);
    if(!types || !params || !inputs || !ptr(faceRig,0x28))return 0;
    for(unsigned i=0;i<d[0x190];i++){
        B *mat=ptr(inputs,8*i);
        W type=word(types,2*i);
        if(type>=6 || !mat || !ptr(mat,0x40) || !ptr(mat,0x28))return 0;
        const B *keys=base+0x35776a0;
        for(int j=0;j<9;j++){
            B *source=skin.param(params,num(keys,36*type+4*j));
            if(!source || !ptr(source,0)){
                if(j>=7)continue;
                return 0;
            }
            B *dest=skin.param(ptr(mat,0x40),num(keys,4*j));
            if(!dest || !ptr(dest,0))return 0;
        }
    }
    return 1;
}
/* Request the four stock input pairs without using the player's queue.
   The graph retains its own references until the render fence completes. */
static int attachSkinInputs(B *entry,B *d,B *scene){
    if(!num(entry,0x10)){
        for(unsigned i=0;i<4;i++){
            B requestData[16]={0};
            B *pair[2]={NULL,NULL};
            requestData[8]=(B)i;
            skin.pair(requestData,(B *)pair);
            int ok=pair[0] && pair[1];
            if(ok){
                skin.input(d,NULL,scene,pair[0],pair[1],i);
                skinWord(entry,0x10,i+1);
            }
            for(int j=0;j<2;j++) if(pair[j])skin.drop(pair[j],NULL,scene);
            if(!ok)return -1;
        }
    }
    if(num(entry,0x10)!=4)return -1;
    for(int i=0;i<4;i++)for(int j=0;j<2;j++){
        B *input=ptr(d,0x20+8*i+0x30*j);
        if(!input)return -1;
        if(!skin.ready(input,NULL,scene,NULL) || !ptr(input,0x28))return 0;
    }
    return 1;
}
static int skinFallback(SkinSlot *s,Preset *p,const char *reason){
    if(!s->failed){
        note("Scout %u face part %u. Original skin pass (%s, %u updates)",
             num(p->id,0),(unsigned)p->look[0x90b],reason,s->updates);
        s->started=GetTickCount();
    }
    s->failed=1;
    return 0;
}
static int skinWait(SkinSlot *s,Preset *p,const char *reason){
    /* A loading screen can suspend these calls for seconds. A gap between
       two updates gives the native asset loader no chance to advance. */
    if(!s->phase || strcmp(s->phase,reason)){
        s->phase=reason;s->polls=0;s->started=GetTickCount();
    }
    ++s->polls;
    ++s->updates;
    if(s->updates<1800 && (s->polls<360 || (DWORD)(GetTickCount()-s->started)<3500))return 1;
    s->retry=1;
    return skinFallback(s,p,reason);
}
static int skinRender(B *m,B *scene,B *ctrl,Preset *p,B *session){
    U index=(U)(p-profiles);
    if(index>=total)return 0;
    U id=index+1;
    B *head=ptr(m,8),*lock=ptr(m,0x40),*rig=ptr(ctrl,0x38);
    if(!head){
        once(8,"Waiting for the face material list");
        return 1;
    }
    SkinSlot *s=skins+index;
    B *entry=skin.find(m,id);
    if(s->manager!=m || s->sentinel!=head || s->lock!=lock ||
       (s->entry && entry!=s->entry)){
        *s=(SkinSlot){.manager=m,.sentinel=head,.lock=lock};
    }
    /* Scene loading is shared by the entire squad. Keep controllers at
       stage 1 until the player pass can supply a usable material. Start
       the per-scout timeout only when the private pass can progress. */
    B *cache=session+0x1888e8;
    DWORD now=GetTickCount();
    if(s->playerWait>=1800 && (DWORD)(now-s->playerSince)>=15000 &&
       (DWORD)(now-s->lastCheck)<250)return 1;
    const char *pending=playerSkinPending(m,cache);
    if(pending){
        if(!s->playerWait)s->playerSince=now;
        s->lastCheck=now;
        ++s->playerWait;
        if(s->playerWait==360 || s->playerWait==1800)
            note("Scout %u waiting for player face material (%s, %u updates, %lu ms)",
                 num(p->id,0),pending,s->playerWait,(unsigned long)(DWORD)(now-s->playerSince));
        return 1;
    }
    if(s->playerWait){
        if(s->playerWait>=360)
            note("Scout %u player face ready after %u updates",num(p->id,0),s->playerWait);
        s->playerWait=0;
        if(s->waiting && !s->failed)s->started=GetTickCount();
    }
    if(s->failed){
        if((DWORD)(GetTickCount()-s->started)<5000)return 0;
        s->waiting=s->failed=0;
    }
    if(!s->waiting){
        s->waiting=1;s->started=GetTickCount();
        s->phase=NULL;s->polls=0;s->updates=0;s->retry=0;
    }
    if(!rig || !ptr(rig,0x28) || !ptr(rig,0x40))
        return skinWait(s,p,"face rig loading");
    U playerId=num(cache,0x58);
    if(playerId==id)return skinFallback(s,p,"reserved by game");
    B asset=skin.asset(p->look[0x90b],p->look[0x968]);
    if(asset>=28)return skinFallback(s,p,"no face texture");
    if(!s->entry){
        note("Scout %u preset %u, face slot %u, head %u, complexion %u, asset %u, player slot %u",
             num(p->id,0),(unsigned)p->id[11],id,(unsigned)p->look[0x90b],
             (unsigned)p->look[0x968],(unsigned)asset,playerId);
        if(entry!=head+0x18)return skinFallback(s,p,"occupied slot");
        /* Instantiate a new graph, including its material children, even
           when two actors have the same head and source asset hash. */
        U hash=skin.hash(asset);
        if(!hash)return skinFallback(s,p,"missing face asset");
        const U opts[6]={0xffffffff,8,0,0,0,0};
        B *graph=skin.load(scene,NULL,hash,opts);
        if(!graph)return skinFallback(s,p,"face asset unavailable");
        /* Don't let a second actor write to an already owned graph. */
        for(B *n=ptr(head,0);n!=head;n=ptr(n,0)){
            if(ptr(n,0x18)==graph){
                skin.drop(graph,NULL,scene);
                return skinFallback(s,p,"shared face asset");
            }
        }
        B item[32]={0},out[16]={0};
        skinWord(item,0,id);setP(item,8,graph);skinWord(item,28,SKIN_RESERVED);
        skin.insert(m,out,item);
        if(!out[8]){
            skin.drop(graph,NULL,scene);
            return skinFallback(s,p,"duplicate slot");
        }
        /* Successful insertion transferred the owning reference to the
           scene, whose normal teardown drops every graph in the map. */
        entry=skin.find(m,id);
        if(!ptr(out,0) || !entry || entry!=ptr(out,0)+0x18 || entry==head+0x18)
            return skinFallback(s,p,"slot verification");
        s->entry=entry;s->graph=graph;
    }
    if(entry!=s->entry || ptr(entry,0)!=s->graph)
        return skinFallback(s,p,"scene changed");
    U state=num(entry,0x14);
    if(state==SKIN_SENT)return skinWait(s,p,"render pending");
    if(state!=SKIN_RESERVED && state!=SKIN_DRAWN)
        return skinFallback(s,p,"unexpected slot state");
    if(state==SKIN_RESERVED && !skin.ready(s->graph,NULL,scene,NULL))
        return skinWait(s,p,"face asset loading");
    B *d=ptr(s->graph,0x28),*output=skinOutput(s->graph);
    if(!d || !output || !ptr(output,0x28) || !readyTargets(d))
        return skinWait(s,p,"face output unavailable");
    for(B *n=ptr(head,0);n!=head;n=ptr(n,0)){
        if(n+0x18==entry)continue;
        U other=num(n,0x2c);
        /* Serialize submissions. A finished, independent material can
           still bind to its rig while the next face is rendering. */
        if(other==SKIN_SENT && state!=SKIN_DRAWN)return skinWait(s,p,"another skin rendering");
        B *otherGraph=ptr(n,0x18);
        if(other==SKIN_SENT && !otherGraph)return skinWait(s,p,"pending face graph");
        if(!otherGraph || other==1)continue;
        if(otherGraph==s->graph)return skinFallback(s,p,"shared face graph");
        /* A reserved graph owns its input pair slots as soon as the first
           pair is attached. Replacing a pair releases the previous owner's
           references, even if the two outer graph handles are distinct. */
        if(other==SKIN_RESERVED && num(n,0x28) && ptr(otherGraph,0x28)==d){
            if(!s->phase || strcmp(s->phase,"shared loading inputs"))
                note("Scout %u asset %u shares loading inputs with face slot %u",
                     num(p->id,0),(unsigned)asset,num(n,0x10));
            return skinWait(s,p,"shared loading inputs");
        }
        if(other!=SKIN_DRAWN && other!=SKIN_SENT)continue;
        B *otherData=ptr(otherGraph,0x28);
        if(otherData==d)return skinFallback(s,p,"shared face graph");
        B *otherOut=skinOutput(otherGraph);
        if(other==SKIN_SENT && (!otherData || !otherOut || !ptr(otherOut,0x28) ||
                                !readyTargets(otherData)))
            return skinWait(s,p,"pending face targets");
        if(!otherOut || otherOut==output || ptr(otherOut,0x28)==ptr(output,0x28))
            return skinFallback(s,p,"shared face output");
        if(sameTargets(d,otherData))return skinFallback(s,p,"shared render target");
    }
    if(state==SKIN_DRAWN){
        if(!skin.done(id))return skinWait(s,p,"graphics fence pending");
        if(num(entry,0x10))skin.detach(NULL,scene,id);
        skin.bind(scene,id,rig);
        if(!skinAttached(rig,output)){
            if(!s->phase || strcmp(s->phase,"material not attached"))
                note("Scout %u face slot %u asset %u material not attached, retrying",
                     num(p->id,0),id,(unsigned)asset);
            return skinWait(s,p,"material not attached");
        }
        /* 9 is the terminal stage. Do not let the next update rebind
           the session texture. A new controller begins at stage 1. */
        skinWord(ctrl,0x44,9);
        s->waiting=0;
        note("Scout %u private face slot %u bound, asset %u, %u separate targets, %u updates",
             num(p->id,0),id,(unsigned)asset,targetCount(d),s->updates);
        return 1;
    }
    if(!skinInputs(d,rig))return skinWait(s,p,"missing face descriptors");
    int attached=attachSkinInputs(entry,d,scene);
    if(attached<=0){
        if(attached==0 && skinWait(s,p,"face inputs loading"))return 1;
        if(num(entry,0x10))skin.detach(NULL,scene,id);
        return skinFallback(s,p,"incomplete face inputs");
    }
    skin.submit(NULL,scene,id,rig);
    if(num(entry,0x14)!=SKIN_SENT){
        skin.detach(NULL,scene,id);
        return skinFallback(s,p,"render not queued");
    }
    note("Scout %u private face slot %u queued, asset %u, markings %u/%u/%u",
         num(p->id,0),id,(unsigned)asset,(unsigned)p->look[0x916],
         (unsigned)p->look[0x917],(unsigned)p->look[0x918]);
    return 1;
}
static int privateFace(B *ctrl,Preset *p){
    U stage=num(ctrl,0x44);
    if(!skin.find || ctrl[0x40]!=0 || (stage!=1 && stage!=8) || api.editing())return 0;
    B *m=skinManager(game()),*renderer=ptr(base,0x3f66aa8),*session=ptr(base,0x3f67550);
    if(!m || !ptr(m,0x40) || !renderer || !ptr(renderer,8) || !session){
        once(7,"Waiting for the face renderer and session");
        return 1;
    }
    /* The engine's scene render pass and the native handle functions
       serialize on this same recursive critical section. */
    CRITICAL_SECTION *cs=(CRITICAL_SECTION *)(ptr(m,0x40)+0x10);
    EnterCriticalSection(cs);
    if(stage==8){
        /* A delayed graph can finish after the game's cached binding.
           Only resume a timed-out scout, never a permanent collision. */
        U index=(U)(p-profiles);
        if(index>=total || skins[index].manager!=m || !skins[index].retry ||
           !skins[index].failed || (DWORD)(GetTickCount()-skins[index].started)<5000){
            LeaveCriticalSection(cs);
            return 0;
        }
        if(playerSkinPending(m,session+0x1888e8)){
            LeaveCriticalSection(cs);
            return 1;
        }
        skinWord(ctrl,0x44,1);
        note("Scout %u retrying delayed face",num(p->id,0));
    }
    int handled=skinRender(m,ptr(renderer,8),ctrl,p,session);
    if(!handled){
        /* Never create a player texture from a scout on an early failure.
           Use the game's cached binding only once it has been built. */
        if(!playerSkinPending(m,session+0x1888e8))
            skinWord(ctrl,0x44,7);
        else handled=1;
    }
    LeaveCriticalSection(cs);
    return handled;
}
