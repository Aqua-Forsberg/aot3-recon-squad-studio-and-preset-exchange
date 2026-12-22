/* Recon Squad Looks | AOT3 loader plug-in | Steam build 6B220F44.
   Match the current roster to saved appearances, names and portrait IDs
   when AOT3 constructs a recruit model or displays a squad label. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

typedef unsigned char B;
typedef unsigned short W;
typedef unsigned int U;
typedef uintptr_t Addr;
enum { LOOK=0x970, PLAYER=100 };
static B *base;
static DWORD scopeKey=TLS_OUT_OF_INDEXES;
static WCHAR logFile[MAX_PATH];
static LONG logCount;
static void note(const char *fmt,...) {
    if (!logFile[0] || InterlockedIncrement(&logCount)>512) return;
    char line[384];
    va_list args;
    va_start(args,fmt);
    int n=vsnprintf(line,sizeof line-3,fmt,args);
    va_end(args);
    if(n<=0 || n>=(int)sizeof line-3) return;
    line[n++]='\r'; line[n++]='\n';
    HANDLE f=CreateFileW(logFile,FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,
                          NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f!=INVALID_HANDLE_VALUE){ DWORD done; WriteFile(f,line,n,&done,NULL); CloseHandle(f); }
}
static inline W word(const B *p,int pos) { W x; memcpy(&x,p+pos,2); return x; }
static inline U num(const B *p,int pos) { U x; memcpy(&x,p+pos,4); return x; }
static inline B *ptr(const B *p,int pos) { B *x; memcpy(&x,p+pos,8); return x; }
static inline void setW(B *p,int pos,W x) { memcpy(p+pos,&x,2); }
static inline void setP(B *p,int pos,B *x) { memcpy(p+pos,&x,8); }
static inline B *game(void) { return ptr(base,0x3f67588); }
static inline B *rig(B *obj) { return obj ? ptr(obj,obj[0xf1]&2 ? 0xe8:0xe0) : NULL; }
static B *row(B *g,U key,U stride,U index,U count) {
    U id=num(base,key);
    if(id>=4096) return NULL;
    B *t=ptr(g,0xa40+id*8);
    if(!t || num(t,0x10)!=count || index>=count || !ptr(t,0x20)) return NULL;
    return ptr(t,0x20)+stride*index;
}

typedef struct {
    B *(*look)(void);
    B *(*body)(void);
    B (*editing)(void);
    void (*request)(B *,W,Addr,B);
    B (*ready)(B *,W);
    void (*release)(B *,U);
    void (*addModel)(B *,W,B);
    void (*delModel)(B *,B *,U);
    void (*addLinks)(W,W,W);
    B (*linksReady)(W,W,W);
    void (*delLinks)(W,W,W);
    B (*spawn)(B *,B *);
    void (*bind)(B *,W,B *);
    void (*bindPart)(B,B *,B *);
    B (*valid)(B *,B *);
    B *(*entity)(B *,B *);
    B *(*root)(B *);
    void (*apply)(B *,B *,B);
    B (*recruit)(B *,B *);
    void (*shade)(B *);
    void (*materials)(B *,B *);
    void (*face)(B *);
    void (*requestBody)(B *,W,B);
    B (*bodyReady)(B *,W);
    void (*releaseBody)(B *,W);
    B *(*unit)(W);
    void (*releaseUnit)(B *,W *);
} Native;
static Native api;
/* Outfit Framework forwards the full Windows x64 result on both shared
   calls. Keep the game's own bindings for requests made by the scout pool. */
typedef Addr (*OutfitAcquire)(B *,Addr,Addr,Addr);
typedef Addr (*OutfitBody)(B *,B *);
static OutfitAcquire outfitAcquire;
static OutfitBody outfitBody;
typedef struct { W model,resource; B variant; } Asset;
/* Each record contains a 16-byte recruit key and a creator snapshot. */
enum { MAX_SCOUTS=99, ROW_BYTES=16+LOOK, LIMIT=16+MAX_SCOUTS*ROW_BYTES };
typedef struct {
    B *id,*look;
    Asset list[11];
    int count,group;
} Preset;
typedef struct {
    B *manager,*models,*companion;
    Asset list[MAX_SCOUTS*11];
    int count,bodies[2];
    unsigned holders[2];
    volatile LONG refs,waiting;
} Group;
static B fileData[LIMIT];
static Preset profiles[MAX_SCOUTS];
static unsigned total;
static Group groups[3];
static SRWLOCK assetLock=SRWLOCK_INIT;
static volatile LONG logged;
static void once(int bit,const char *line) {
    if(!(InterlockedOr(&logged,1L<<bit)&(1L<<bit))) note("%s",line);
}
static U checksum(const B *p,U n){
    U crc=~0u;
    for(U i=0;i<n;i++){
        crc^=p[i];
        for(int b=0;b<8;b++) crc=(crc>>1)^(0xedb88320u & (0u-(crc&1)));
    }
    return ~crc;
}
static int parseProfiles(B *data,U length){
    total=0;
    if(length<16 || length>LIMIT || memcmp(data,"AOT3SC01",8)) return 0;
    U n=num(data,8);
    if(n>MAX_SCOUTS || length!=16+n*ROW_BYTES || num(data,12)!=checksum(data+16,length-16)) return 0;
    U prior=0;
    for(U i=0;i<n;i++){
        B *id=data+16+i*ROW_BYTES,*p=id+16;
        U serial=num(id,0);
        if(serial<=prior || serial==0xffffffff || word(id,4)>640 || word(id,6)>309 || id[8]>60 ||
           id[9]>1 || (id[10]>46 && id[10]!=255) || !id[11] || id[11]>10 || num(id,12)) return 0;
        if(p[0x8f0]>1 || p[0x909]>=20 || p[0x90a]>=5 || p[0x90b]>208 || p[0x90d]>208) return 0;
        for(int j=0;j<10;j++) if(p[0x90b+j]>208 && p[0x90b+j]!=255) return 0;
        /* Never take an external string pointer from an appearance file. */
        memset(p+0x948,0,32);p[0x960]=15;
        profiles[i]=(Preset){.id=id,.look=p,.group=id[8]==52?0:1+id[9]};
        prior=serial;
    }
    total=n;
    return 1;
}
static int loadProfiles(const WCHAR *path){
    WCHAR src[MAX_PATH];
    const WCHAR *part=wcsrchr(path,L'\\');
    if(!part || (part-path)+48>=MAX_PATH)return 0;
    wcscpy(src,path);
    wcscpy(src+(part-path)+1,L"aot3mods\\ScoutLooks\\scouts.bin");
    HANDLE f=CreateFileW(src,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE)return 0;
    LARGE_INTEGER size;
    DWORD got=0;
    int ok=GetFileSizeEx(f,&size) && size.QuadPart>=16 && size.QuadPart<=LIMIT &&
            ReadFile(f,fileData,(DWORD)size.QuadPart,&got,NULL) && got==size.QuadPart;
    CloseHandle(f);
    return ok && parseProfiles(fileData,got);
}
static int identity(Preset *s,B *r) {
    B *k=s->id;
    return num(r,0)==num(k,0) && word(r,0x12)==word(k,4) && word(r,0x14)==word(k,6) &&
           r[0xe]==k[8] && r[0x10]==k[9] && r[0x25]==k[10];
}
static int present(Preset *s,B *g) {
    int count=0;
    for(int i=0;i<100;i++){
        B *r=g+0x90228+i*48;
        if(r[14]<=60 && num(r,0)==num(s->id,0)){
            if(!identity(s,r))return 0;
            count++;
        }
    }
    return count==1;
}
static int sourceGroup(U r){return r==675?0:r==537?1:r==538?2:-1;}
static int actorGroup(W kind){return kind==98?0:kind==106?1:kind==107?2:-1;}
static B *scoutRow(B *g,W unitId) {
    B *unit=g && unitId<700 ? api.unit(unitId):NULL;
    return unit && unit[0x5e]<100 ? g+0x90228+48*unit[0x5e]:NULL;
}
static Preset *findProfile(W kind,W unitId) {
    int k=actorGroup(kind);
    B *g=game();
    if(k<0 || !total || !g || !groups[k].refs || groups[k].manager!=ptr(g,0x908))return NULL;
    B *r=scoutRow(g,unitId);
    if(!r && k!=0)return NULL;
    for(U i=0;i<total;i++) {
        Preset *s=&profiles[i];
        if(s->group==k && s->count && (r ? identity(s,r):present(s,g))) return s;
    }
    return NULL;
}
static int add(Preset *s,B *g,W model,B variant) {
    B *m=row(g,0x3f23230,120,model,2109);
    if(!m || word(m,0x66)>1221 || s->count>=11 || sourceGroup(word(m,0x66))>=0) return 0;
    s->list[s->count++]=(Asset){model,word(m,0x66),variant};
    return 1;
}
static int prepare(Preset *s,B *g){
    s->count=0;
    if(!present(s,g))return 0;
    B *p=s->look;
    if(!add(s,g,82+p[0x8f0],255) || s->list[0].resource!=196+p[0x8f0]) return 0;
    for(int i=0;i<10;i++){
        B key=p[0x90b+i], variant=255;
        if(key==255) continue;
        B *part=row(g,0x3f23910,6,key,209);
        if(!part) return 0;
        if(i>=6 && p[0x8fc+i-6]<40) {
            B *acc=row(g,0x3f239d4,16,p[0x8fc+i-6],40);
            if(!acc) return 0;
            if(acc[8]<100) variant=acc[8];
        }
        if(!add(s,g,word(part,0),variant)) return 0;
    }
    return 1;
}
/* Hub and mission requests may overlap. They share the parts pool but
   each loader can release only its own references. The individual
   appearance is still selected by the full roster identity at spawn. */
enum { GENERAL, UNIT };
static void retainParts(B *m,W r,int source) {
    int k=sourceGroup(r);
    if(k<0 || !total)return;
    B *g=game();
    if(!g || ptr(g,0x908)!=m || !ptr(g,0x9a0) || !ptr(g,0x900) || !ptr(ptr(g,0x9a0),0x1b0))return;
    AcquireSRWLockExclusive(&assetLock);
    Group *a=groups+k;
    if(a->refs){
        if(a->manager==m && a->models==ptr(g,0x9a0) && a->companion==ptr(g,0x900)){
            ++a->holders[source];
            InterlockedIncrement(&a->refs);
            if(a->holders[source]==1)note("%s loader sharing resource %u",source==UNIT?"Unit":"General",r);
        }
        ReleaseSRWLockExclusive(&assetLock);return;
    }
    memset(a,0,sizeof *a);
    a->manager=m;a->models=ptr(g,0x9a0);a->companion=ptr(g,0x900);
    int n=0;
    for(U i=0;i<total;i++){
        Preset *s=profiles+i;
        if(s->group!=k)continue;
        if(!prepare(s,g)){s->count=0;continue;}
        n++; a->bodies[s->look[0x8f0]]=1;
        for(int j=0;j<s->count;j++){
            Asset item=s->list[j];
            int x=0;
            while(x<a->count && (a->list[x].model!=item.model || a->list[x].variant!=item.variant))x++;
            if(x==a->count)a->list[a->count++]=item;
        }
    }
    if(n){
        for(int b=0;b<2;b++)if(a->bodies[b])api.requestBody(a->companion,196+b,0);
        for(int i=0;i<a->count;i++){
            Asset item=a->list[i];
            api.addModel(a->models,item.model,item.variant);
            api.request(m,item.resource,0,0);
        }
        for(int b=0;b<2;b++)if(a->bodies[b])api.addLinks(82+b,PLAYER,0xffff);
        a->holders[source]=1;
        InterlockedExchange(&a->refs,1);
        note("%s loader resource %u. %d matching scouts, %d distinct parts",source==UNIT?"Unit":"General",r,n,a->count);
    }
    ReleaseSRWLockExclusive(&assetLock);
}
static void request(B *m,W r,Addr unused,B mode) {
    api.request(m,r,unused,mode);
    retainParts(m,r,GENERAL);
}
static Addr requestWithOutfit(B *m,Addr r,Addr extra,Addr mode) {
    Addr result=outfitAcquire(m,r,extra,mode);
    retainParts(m,(W)r,GENERAL);
    return result;
}
static void requestUnit(B *m,W r,Addr unused,B mode) {
    api.request(m,r,unused,mode);
    retainParts(m,r,UNIT);
}
static int resources(Group *a,B *m,Preset *s) {
    if(!a->refs || m!=a->manager)return 0;
    B *g=game();
    if(!g || ptr(g,0x900)!=a->companion || ptr(g,0x9a0)!=a->models)return 0;
    for(int b=0;b<2;b++)if(a->bodies[b] && (!s || s->look[0x8f0]==b)){
        if(!api.bodyReady(a->companion,196+b) || !api.linksReady(82+b,PLAYER,0xffff))return 0;
    }
    Asset *list=s?s->list:a->list;
    int count=s?s->count:a->count;
    for(int i=0;i<count;i++)if(!api.ready(m,list[i].resource))return 0;
    return count>0;
}
static B ready(B *m,W r) {
    B stock=api.ready(m,r);
    int k=sourceGroup(r);
    if(!stock || k<0 || !groups[k].refs || groups[k].manager!=m)return stock;
    Group *a=groups+k;
    if(resources(a,m,NULL)){InterlockedExchange(&a->waiting,0);return stock;}
    LONG now=(LONG)GetTickCount();
    LONG start=InterlockedCompareExchange(&a->waiting,now,0);
    if(start && (DWORD)now-(DWORD)start>1800){
        once(1,"Some parts are unavailable. Using original models where necessary");
        return stock;
    }
    return 0;
}
static void dropParts(B *m,U r,int source) {
    int k=sourceGroup(r);
    if(k>=0 && total){
        AcquireSRWLockExclusive(&assetLock);
        Group *a=groups+k;
        B *g=game();
        if(a->refs && a->holders[source] && a->manager==m && g && m==ptr(g,0x908) &&
           a->models==ptr(g,0x9a0) && a->companion==ptr(g,0x900)){
            --a->holders[source];
            if(InterlockedDecrement(&a->refs)){
                ReleaseSRWLockExclusive(&assetLock);
                return;
            }
            note("Released last custom parts for resource %u",r);
            for(int b=0;b<2;b++) if(a->bodies[b]){
                api.delLinks(82+b,PLAYER,0xffff);
                api.releaseBody(a->companion,196+b);
            }
            for(int i=a->count-1;i>=0;i--){
                Asset item=a->list[i];
                api.delModel(a->models,ptr(a->models,0x1b0),item.model);
                if(item.variant<100)api.delModel(a->models,ptr(a->models,0x1c0),item.model*100u+item.variant);
                api.release(m,item.resource);
            }
        }
        ReleaseSRWLockExclusive(&assetLock);
    }
}
static void release(B *m,U r) {
    dropParts(m,r,GENERAL);
    api.release(m,r);
}
/* The unit loader passes the session and a pointer into its resource
   list. Keep the native release (including its stock body and session
   accounting) intact. Never release the stock resource a second time. */
static void releaseUnit(B *session,W *id) {
    W r=*id;
    if(sourceGroup(r)>=0){
        B *g=game();
        if(g)dropParts(ptr(g,0x908),r,UNIT);
    }
    api.releaseUnit(session,id);
}
/* Getter redirects are scoped to this thread and this actor's render pass.
   Native lookup sites sometimes keep r9/r10/r11 live across a call. */
typedef struct { B *look,*body,*gfx; } Scope;
static inline Scope *scope(void) { return (Scope *)TlsGetValue(scopeKey); }
static inline int push(Scope *s) { return TlsSetValue(scopeKey,s)!=0; }
B *anzu_look(void) { Scope *s=scope(); return s && s->look ? s->look:api.look(); }
B *anzu_body(void) { Scope *s=scope(); return s && s->body ? s->body:api.body(); }
extern B *look_gate(void);
extern B *body_gate(void);

static Preset *mine(B *gfx) {
    if(!gfx || !total || (word(gfx,0x232)!=196 && word(gfx,0x232)!=197))return NULL;
    B *actor=ptr(gfx,8);
    if(!actor)return NULL;
    Preset *s=findProfile(word(actor,0x36),word(actor,0x3e));
    return s && s->list[0].resource==word(gfx,0x232)?s:NULL;
}
static Addr constructBody(B *gfx,B *d) {
    return outfitBody ? outfitBody(gfx,d) : api.spawn(gfx,d);
}
static Addr spawn(B *gfx,B *d) {
    if(!gfx || !d || !total)return constructBody(gfx,d);
    W kind=word(d,0x34),model=word(d,0x10);
    int k=actorGroup(kind);
    if(k<0)return constructBody(gfx,d);
    W id=word(d,0x3a);
    B *g=game();
    Preset *profile=findProfile(kind,id);
    const char *why=model!=(k==0?222:107+k) ? "different base model" :
                    !groups[k].refs ? "no custom resources requested" :
                    !g || groups[k].manager!=ptr(g,0x908) ? "resource manager changed" :
                    !profile ? "no matching snapshot" :
                    !resources(groups+k,ptr(g,0x908),profile) ? "parts not ready" :
                    api.editing() ? "editor active" : NULL;
    if(why){
        B *r=scoutRow(g,id);
        note("Original unit %u kind %u model %u, roster %d scout %u. %s",id,kind,model,
             r?(int)((r-(g+0x90228))/48):-1,r?num(r,0):0,why);
        return constructBody(gfx,d);
    }
    Preset saved=*profile;
    B local[0x44], look[LOOK];
    memcpy(local,d,sizeof local); memcpy(look,saved.look,LOOK);
    setW(local,0x10,saved.list[0].model);
    setW(local,0x34,PLAYER);
    setW(local,0x36,saved.look[0x8f0]?304:301);
    Scope *old=scope(), current={look,NULL,gfx};
    if(!push(&current)) return constructBody(gfx,d);
    B *session=ptr(base,0x3f67550);
    B *cache=session ? session+0x1888e8+0x1d0:NULL;
    B *priorFace=session ? ptr(session,0x1888e8+0x90):NULL;
    B previous[16];
    int hasExtras=0;
    for(int i=6;i<10;i++) if(look[0x90b+i]!=255)hasExtras=1;
    if(cache && hasExtras) memcpy(previous,cache,16);
    Addr ok=constructBody(gfx,local);
    if(cache && hasExtras) memcpy(cache,previous,16);
    if(session && session==ptr(base,0x3f67550) && priorFace!=ptr(session,0x1888e8+0x90))
        setP(session,0x1888e8+0x90,priorFace);
    push(old);
    note("Scout %u, unit %u, slot %u. Model %u, resource %u, local parts %u/%u/%u",num(saved.id,0),id,saved.id[11],
         word(local,0x10),word(gfx,0x232),!!num(gfx,0xa8c),!!num(gfx,0xa94),!!num(gfx,0xa9c));
    return ok;
}
static void bindPart(B key,B *part,B *handle) {
    Scope *s=scope();
    if(s && s->gfx && handle==s->gfx+0x28) return;
    api.bindPart(key,part,handle);
}
static void morph(B *body,Preset *preset) {
    if(!body || !preset) return;
    /* The native applier normalizes a few parameters in place. */
    B copy[LOOK];
    memcpy(copy,preset->look,sizeof copy);
    api.apply(body,copy,0);
    once(2,"Applied scout face, body and color parameters to local rig");
}
static void bindBody(B *manager,W model,B *handle) {
    B *gfx=handle-0x28;
    Scope *s=scope();
    Preset *preset=mine(gfx);
    if(!preset && !(s && s->gfx==gfx)) {
        api.bind(manager,model,handle);
        return;
    }
    if(!num(handle,0) || num(handle,4)==0xffffffff) return;
    B *scene=ptr(gfx,0x20);
    B *obj=scene && api.valid(scene,handle) ? api.entity(scene,handle):NULL;
    if(obj && word(obj,0x122)==model) {
        if(s && s->gfx==gfx && s->look){
            B copy[LOOK];memcpy(copy,s->look,LOOK);
            B *body=rig(obj); if(body)api.apply(body,copy,0);
        } else morph(rig(obj),preset);
    }
    else once(3,"scout rig deferred to the body controller");
}
static Preset *ownerGfx(B *ctrl) {
    B *actor=ptr(ctrl,0x20);
    if(!total || !actor || actorGroup(word(actor,0x36))<0) return NULL;
    B *gfx=ptr(actor,0x308);
    return mine(gfx);
}
static B recruit(B *ctrl,B *out) {
    Preset *p=ownerGfx(ctrl);
    if(!p) return api.recruit(ctrl,out);
    if(ctrl[0x40]>9) morph(ptr(ctrl,0x38),p);
    return 0;
}
static void actorCopy(B *out,B *actor,size_t len,Preset saved) {
    memcpy(out,actor,len);
    setW(out,0x36,PLAYER);
    setW(out,0x38,saved.look[0x8f0]?304:301);
    out[0x1f4]&=0xfe;
}
/* The face part's own rig isn't the rig holding the creator parameters. */
static B *scoutBody(B *ctrl,const Preset *p) {
    B *root=ctrl[0x40]>9 ? ptr(ctrl,0x10):ptr(ctrl,0x18);
    if(!root || word(root,0x122)!=p->list[0].model) return NULL;
    B *controller=ptr(root,0x1f0);
    return controller ? ptr(controller,0x38):rig(root);
}
static void shade(B *ctrl) {
    Preset *p=ownerGfx(ctrl);
    if(!p) { api.shade(ctrl); return; }
    B *gfx=ptr(ptr(ctrl,0x20),0x308);
    Preset saved=*p;
    if(api.editing()) return;
    B *body=scoutBody(ctrl,&saved);
    if(!body) return;
    B local[0x50],actor[0x310],look[LOOK];
    memcpy(local,ctrl,sizeof local);
    memcpy(look,saved.look,sizeof look);
    actorCopy(actor,ptr(ctrl,0x20),sizeof actor,saved);
    setP(local,0x20,actor);
    local[0x4a]=1;
    Scope *old=scope(), current={look,body,gfx};
    if(!push(&current)) return;
    api.shade(local);
    push(old);
    memcpy(ctrl+0x44,local+0x44,5);
    ctrl[0x4b]=local[0x4b];
    once(4,"scout part controller using a private appearance");
    if(ctrl[0x40]==0) once(6,"Scout face shading ran with the scout's own look and root rig");
}
#include "scout_faces.h"
static void face(B *ctrl) {
    /* Face selection can continue after shade returns, even when the
       editor status flag is clear. Never set that flag for the player. */
    if(num(ctrl,0x44)==9) { api.face(ctrl); return; }
    Preset *p=ownerGfx(ctrl);
    if(!p) { api.face(ctrl); return; }
    B *body=scoutBody(ctrl,p);
    if(!body) return;
    B local[0x50],look[LOOK];
    memcpy(local,ctrl,sizeof local);
    memcpy(look,p->look,sizeof look);
    local[0x4a]=0;
    Scope *old=scope(),current={look,body,ptr(ptr(ctrl,0x20),0x308)};
    if(!push(&current)) return;
    if(!privateFace(local,p)) api.face(local);
    push(old);
    /* A direct 1 -> 7 transition indicates that the engine reused a
       generated material. Record it for comparisons without resetting
       the shared material manager or touching its queue. */
    if(num(ctrl,0x44)==1 && num(local,0x44)!=1)
        note("Scout %u face part %u, material stage 1 -> %u",num(p->id,0),
             (unsigned)p->look[0x90b],num(local,0x44));
    memcpy(ctrl+0x44,local+0x44,5);
}
static void materials(B *gfx,B *ctx) {
    Preset *p=mine(gfx);
    if(!p || !ctx || ptr(ctx,0)!=ptr(gfx,8) || api.editing()){
        api.materials(gfx,ctx); return;
    }
    Preset saved=*p;
    B *body=rig(api.root(gfx));
    if(!body) return;
    B local[16],actor[0x368],look[LOOK];
    memcpy(local,ctx,sizeof local);
    memcpy(look,saved.look,sizeof look);
    actorCopy(actor,ptr(ctx,0),sizeof actor,saved);
    setP(local,0,actor);
    Scope *old=scope(), current={look,body,gfx};
    if(!push(&current)) return;
    api.materials(gfx,local);
    push(old);
    once(5,"scout's separate material pass ran");
}
#ifndef SCOUT_LOOKS_TEST
#include "scout_names.h"
#include "scout_hud.h"
#include "scout_speakers.h"
#include "steam_build.h"
#endif



