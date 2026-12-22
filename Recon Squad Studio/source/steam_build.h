/* Bindings for the supported Steam build. All offsets are RVAs.
   The model, label and portrait call groups are checked independently. */
static U faceAssetHash(B asset){
    B *record=row(game(),0x3f22ae8,4,asset,28);
    return record?num(record,0):0;
}
static void nativeBindings(void) {
#define AT(field,rva) api.field=(__typeof__(api.field))(base+(rva))
    AT(look,0x33f0200); AT(body,0x3381e00); AT(editing,0x3381d70);
    AT(request,0x34dc230); AT(ready,0x34df560); AT(release,0x5e6960);
    AT(addModel,0x2b05460); AT(delModel,0x2b04cf0);
    AT(addLinks,0x33a8210); AT(linksReady,0x33a7ae0); AT(delLinks,0x33a88c0);
    AT(spawn,0x2a3c8d0); AT(bind,0x31f6ff0); AT(bindPart,0x33fc220);
    AT(valid,0x10e5b0); AT(entity,0x10e690); AT(apply,0x32db2e0);
    AT(requestBody,0x34dc130); AT(bodyReady,0x34dc770); AT(releaseBody,0x34dc710);
    AT(root,0x2a2fd60);
    AT(recruit,0x344a120); AT(shade,0x344b3a0); AT(materials,0x2a39e00);
    AT(face,0x3449f40);
    AT(unit,0x3403610);
    AT(releaseUnit,0x3120120);
#define FACE_AT(field,rva) skin.field=(__typeof__(skin.field))(base+(rva))
    FACE_AT(asset,0x3382b60); FACE_AT(find,0x2a33e0); FACE_AT(insert,0x2a3610);
    skin.hash=faceAssetHash;
    FACE_AT(load,0x163df0); FACE_AT(ready,0x166090); FACE_AT(drop,0x169880);
    FACE_AT(pair,0x34c74e0); FACE_AT(input,0x10215d0); FACE_AT(param,0xf8140);
    FACE_AT(submit,0x3383790); FACE_AT(done,0x3383870);
    FACE_AT(detach,0x3383390); FACE_AT(bind,0x3383970);
#undef FACE_AT
#undef AT
}
typedef struct {U site,original; void *handler;} Link;
#define L(x) {x,0x33f0200,look_gate}
#define R(x) {x,0x3381e00,body_gate}
static const Link modelCalls[]={
    /* Face shading calls three more helpers for skin, details and decals.
       Each fetches its own look or root rig again, even after the caller
       has selected the right rig. Route those nested reads as well. */
    R(0x31fa670),R(0x31fb1a2),L(0x31fb1bb),L(0x31fb78d),R(0x31fb8d5),
    /* Part flags and face animation selectors. */
    L(0x31f1780),L(0x334fa31),L(0x31f63bd),L(0x3376dcf),
    L(0x2a2c2dc),L(0x2a3a3f5),L(0x31fc71c),L(0x31fd71b),L(0x31fe06d),
    L(0x31fe1eb),L(0x31fe2cb),L(0x33fa3fc),L(0x33fa43e),L(0x33fa66c),
    L(0x33fa68a),L(0x33fa6b1),L(0x33fa917),L(0x33fa999),L(0x33fabe3),
    L(0x33fc075),L(0x344a802),
    R(0x31fbfcb),R(0x31fc5e7),R(0x31fc7be),R(0x31fc8c7),R(0x31fc967),
    R(0x31fca07),R(0x31fcab7),R(0x31fcb57),R(0x31fcbf7),R(0x31fcc97),
    R(0x31fe1b5),R(0x31fe295),R(0x31fe377),R(0x31fe69a),R(0x31fe7e2),
    R(0x31fe819),R(0x31fe850),R(0x31fe887),R(0x31fe8ca),R(0x31fe901),
    R(0x31fe9ce),R(0x31feb16),R(0x31feb4d),R(0x31feb84),R(0x31febbb),
    R(0x31febfe),R(0x31fec35),R(0x31fec6c),R(0x344a319),R(0x344a409),
    R(0x344b4c6),R(0x344b570),
    {0x2a2c68c,0x33fc220,bindPart}, {0x2a2a8e2,0x31f6ff0,bindBody},
    {0x344b908,0x344a120,recruit}, {0x344bca4,0x344b3a0,shade},
    {0x344bcb7,0x3449f40,face}, {0x299897b,0x2a39e00,materials},
    {0x33a9e5e,0x34df560,ready}, {0x33aa2e1,0x5e6960,release},
    {0x33b54ac,0x34df560,ready}, {0x33b57d6,0x5e6960,release},
    {0x33aa035,0x34dc230,request}, {0x33b5f50,0x34dc230,request},
    /* Mission unit descriptor, stride 0xc8. The base resource request
       is recorded in its list at +0xa8 and polled and freed by that list. */
    {0x3119f63,0x34dc230,requestUnit}, {0x311a80a,0x34df560,ready},
    {0x311972b,0x3120120,releaseUnit},
    {0x2af22ef,0x2a3c8d0,spawn}
};
#undef L
#undef R
#define CALLS(a) (sizeof(a)/sizeof((a)[0]))
static const Link nameCalls[]={SCOUT_NAME_LINKS};
static const Link portraitCalls[]={HUD_SITES};
static const Link mapCalls[]={
    {0x30256cd,0x30cc780,scoutMapGate}
};
static const Link calloutCalls[]={
    {0x2bf72e4,0x30cc780,scoutLiveGate},
    {0x2bf72f6,0x30cc780,scoutLiveGate},
    {0x2bf7308,0x30cc780,scoutLiveGate},
    {0x2bf6a4f,0x30cc780,scoutHistoryGate}
};
static const Link talkCalls[]={
    {0x3364293,0x2d08480,scoutTalk},
    {0x33a541f,0x2fc0a80,scoutQueuedTalk},
    {0x2f540f7,0x30c9ea0,scoutTalkLabel},
    {0x2f54104,0x30c9ea0,scoutTalkLabel},
    {0x2f54111,0x30c9ea0,scoutTalkLabel}
};
_Static_assert(CALLS(nameCalls)==SCOUT_NAME_COUNT,"scout label sites");
_Static_assert(CALLS(portraitCalls)==HUD_SITE_COUNT,"scout portrait sites");
enum { COUNT=CALLS(modelCalls)+CALLS(nameCalls)+CALLS(portraitCalls)
            +CALLS(mapCalls)+CALLS(calloutCalls)+CALLS(talkCalls) };
static Link renderCalls[COUNT];
static unsigned activeCount;
static int matches(const Link *calls,unsigned count) {
    for(unsigned i=0;i<count;i++) {
        const Link *l=calls+i;
        B *at=base+l->site;
        if(*at!=0xe8 || num(at,1)+l->site+5!=l->original) {
            note("Incompatible direct call %08X",l->site);
            return 0;
        }
    }
    return 1;
}
/* Validate a whole group before adding any of its handlers. No code pages
   are touched by selection. Absent or incompatible optional groups do not
   prevent the other groups from being used. */
static int selectCalls(const Link *calls,unsigned count){
    if(count>COUNT-activeCount || !matches(calls,count))return 0;
    memcpy(renderCalls+activeCount,calls,sizeof(Link)*count);
    activeCount+=count;
    return 1;
}
#include "outfit_adapter.h"
static int selectFeatures(const WCHAR *path){
    activeCount=0;
    if(!loadProfiles(path))total=0;
    if(total && !selectModels(path)){
        note("Incompatible model calls. Original models and portraits retained");
        total=0;
    }
    if(loadScoutNames(path) && nameCount && !selectCalls(nameCalls,CALLS(nameCalls))){
        note("Incompatible label calls. Original names retained");
        nameCount=0;
    }
    if(nameCount){
        if(!selectCalls(mapCalls,CALLS(mapCalls)))
            note("Deployment map labels unavailable. Original names retained");
        if(!selectCalls(calloutCalls,CALLS(calloutCalls)))
            note("Mission callout labels unavailable. Original names retained");
        talkKey=TlsAlloc();
        if(talkKey==TLS_OUT_OF_INDEXES || !selectCalls(talkCalls,CALLS(talkCalls))){
            if(talkKey!=TLS_OUT_OF_INDEXES)TlsFree(talkKey);
            talkKey=TLS_OUT_OF_INDEXES;
            note("Talk labels unavailable. Original names retained");
        }
    }
    if(loadScoutPortraits(path) && hudCount && !selectCalls(portraitCalls,CALLS(portraitCalls))){
        note("Incompatible portrait calls. Original portrait selectors retained");
        hudCount=0;
    }
    return activeCount!=0;
}
#undef CALLS
static int gameVersion(const WCHAR *path) {
    static const B expected[32]={
        0x38,0x82,0xb9,0x3a,0xd5,0x04,0x7d,0xcb,0x2b,0xf3,0xf2,0xc7,0x49,0x14,0xd3,0x5e,
        0xb7,0x7a,0xb0,0xe5,0x05,0xce,0x73,0x72,0xe7,0xf3,0x8d,0x2c,0x9e,0x2c,0x6b,0xd3};
    IMAGE_NT_HEADERS64 *nt=(void *)(base+((IMAGE_DOS_HEADER *)base)->e_lfanew);
    if(nt->FileHeader.TimeDateStamp!=0x6b220f44 || nt->OptionalHeader.SizeOfImage!=0x4395000) return 0;
    HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_DELETE,NULL,OPEN_EXISTING,0,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0;
    DWORD size=GetFileSize(f,NULL);
    HANDLE map=CreateFileMappingW(f,NULL,PAGE_READONLY,0,0,NULL);
    CloseHandle(f);
    if(!map) return 0;
    B *view=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
    CloseHandle(map);
    if(!view) return 0;
    BCRYPT_ALG_HANDLE alg=NULL;
    B digest[32];
    int ok=0;
    if(BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,NULL,0)==0) {
        BCRYPT_HASH_HANDLE hash=NULL;
        if(BCryptCreateHash(alg,&hash,NULL,0,NULL,0,0)==0) {
            ok=BCryptHashData(hash,view,size,0)==0 &&
               BCryptFinishHash(hash,digest,32,0)==0 && !memcmp(digest,expected,32);
            BCryptDestroyHash(hash);
        }
        BCryptCloseAlgorithmProvider(alg,0);
    }
    UnmapViewOfFile(view);
    return ok;
}
/* Call sites are 32-bit relative. One read/execute page holds the fixed
   destinations for this build. No game function is moved or recompiled. */
static int connectRenderer(void) {
    _Static_assert(COUNT*16<=4096,"scout call page");
    if(!activeCount || !outfitStable() || !matches(renderCalls,activeCount))return 0;
    B *page=NULL;
    for(Addr gap=0x4400000;gap<0x70000000;gap+=0x10000) {
        page=VirtualAlloc((void *)((Addr)base+gap),4096,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);
        if(page)break;
    }
    if(!page)return 0;
    for(unsigned i=0;i<activeCount;i++){
        B *entry=page+16*i;
        entry[0]=0xff; entry[1]=0x25;
        memcpy(entry+6,&renderCalls[i].handler,8);
    }
    DWORD old;
    if(!VirtualProtect(page,4096,PAGE_EXECUTE_READ,&old) ||
       !FlushInstructionCache(GetCurrentProcess(),page,4096)){
        VirtualFree(page,0,MEM_RELEASE); return 0;
    }
    /* Set permissions for each distinct page first. Abort before any write
       if one fails. The loader calls Init before a save has been selected. */
    B *pages[COUNT*2]; DWORD prot[COUNT*2]; unsigned used=0;
    int success=0;
    for(unsigned i=0;i<activeCount;i++) {
        for(int edge=1;edge<=4;edge+=3){
            B *p=(B *)(((Addr)base+renderCalls[i].site+edge)&~(Addr)4095);
            unsigned k=0;
            while(k<used && pages[k]!=p)k++;
            if(k!=used)continue;
            if(!VirtualProtect(p,4096,PAGE_EXECUTE_READWRITE,prot+used))goto cleanup;
            pages[used++]=p;
        }
    }
    if(!outfitStable() || !matches(renderCalls,activeCount))goto cleanup;
    for(unsigned i=0;i<activeCount;i++) {
        B *at=base+renderCalls[i].site;
        U offset=(U)((Addr)(page+i*16)-(Addr)(at+5));
        memcpy(at+1,&offset,4);
    }
    success=1;
cleanup:
    while(used) {
        --used;
        VirtualProtect(pages[used],4096,prot[used],&old);
        FlushInstructionCache(GetCurrentProcess(),pages[used],4096);
    }
    if(!success)VirtualFree(page,0,MEM_RELEASE);
    return success;
}
__declspec(dllexport) void __cdecl AOT3Plugin_Init(int loaderVersion) {
    static LONG called;
    if(InterlockedExchange(&called,1))return;
    WCHAR path[MAX_PATH];
    DWORD n=GetModuleFileNameW(NULL,path,MAX_PATH);
    if(!n || n>=MAX_PATH)return;
    WCHAR *name=wcsrchr(path,L'\\');
    if(!name || _wcsicmp(name+1,L"AOT3.exe"))return;
    if(n+32>=MAX_PATH)return;
    wcscpy(logFile,path);
    wcscpy(logFile+(name-path)+1,L"ScoutLooks.log");
    HANDLE log=CreateFileW(logFile,GENERIC_WRITE,FILE_SHARE_READ,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(log!=INVALID_HANDLE_VALUE)CloseHandle(log);
    base=(B *)GetModuleHandleW(NULL);
    if(!gameVersion(path)){note("Game build mismatch. No changes made");return;}
    if(!selectFeatures(path)){note("No valid scout features. Original behavior retained");return;}
    if(total){
        scopeKey=TlsAlloc();
        if(scopeKey==TLS_OUT_OF_INDEXES){
            if(talkKey!=TLS_OUT_OF_INDEXES)TlsFree(talkKey);
            return;
        }
        nativeBindings();
    }
    if(!connectRenderer()){
        if(talkKey!=TLS_OUT_OF_INDEXES)TlsFree(talkKey);
        if(scopeKey!=TLS_OUT_OF_INDEXES)TlsFree(scopeKey);
        note("Unable to activate renderer. Original game behavior retained");
        return;
    }
    note("Recon Squad Looks 1.3.5 loaded by AOT3 Mod Loader %d with %u snapshots, %u names, %u portrait routes",
         loaderVersion,total,nameCount,hudCount);
}

