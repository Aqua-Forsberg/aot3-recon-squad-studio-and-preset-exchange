/* Bindings for the supported Steam build. All offsets are RVAs.
   The model, label and portrait call groups are checked independently. */
static U faceAssetHash(B asset){
    B *record=row(game(),0x3f22b48,4,asset,28);
    return record?num(record,0):0;
}
static void nativeBindings(void) {
#define AT(field,rva) api.field=(__typeof__(api.field))(base+(rva))
    AT(look,0x33f09b0); AT(body,0x33825b0); AT(editing,0x3382520);
    AT(request,0x34dbfc0); AT(ready,0x34df2f0); AT(release,0x5e6f00);
    AT(addModel,0x2b05b00); AT(delModel,0x2b05390);
    AT(addLinks,0x33a89c0); AT(linksReady,0x33a8290); AT(delLinks,0x33a9070);
    AT(spawn,0x2a3cea0); AT(bind,0x31f7670); AT(bindPart,0x33fc090);
    AT(valid,0x10e650); AT(entity,0x10e730); AT(apply,0x32db960);
    AT(requestBody,0x34dbec0); AT(bodyReady,0x34dc500); AT(releaseBody,0x34dc4a0);
    AT(root,0x2a30330);
    AT(recruit,0x3449f90); AT(shade,0x344b210); AT(materials,0x2a3a3d0);
    AT(face,0x3449db0);
    AT(unit,0x3403480);
    AT(releaseUnit,0x31207a0);
#define FACE_AT(field,rva) skin.field=(__typeof__(skin.field))(base+(rva))
    FACE_AT(asset,0x3383310); FACE_AT(find,0x2a3980); FACE_AT(insert,0x2a3bb0);
    skin.hash=faceAssetHash;
    FACE_AT(load,0x163e90); FACE_AT(ready,0x166130); FACE_AT(drop,0x169920);
    FACE_AT(pair,0x34c7270); FACE_AT(input,0x1021bc0); FACE_AT(param,0xf8140);
    FACE_AT(submit,0x3383f40); FACE_AT(done,0x3384020);
    FACE_AT(detach,0x3383b40); FACE_AT(bind,0x3384120);
#undef FACE_AT
#undef AT
}
typedef struct {U site,original; void *handler;} Link;
#define L(x) {x,0x33f09b0,look_gate}
#define R(x) {x,0x33825b0,body_gate}
static const Link modelCalls[]={
    /* Face shading calls three more helpers for skin, details and decals.
       Each fetches its own look or root rig again, even after the caller
       has selected the right rig. Route those nested reads as well. */
    R(0x31facf0),R(0x31fb822),L(0x31fb83b),L(0x31fbe0d),R(0x31fbf55),
    /* Part flags and face animation selectors. */
    L(0x31f1e00),L(0x33500b1),L(0x31f6a3d),L(0x337757f),
    L(0x2a2c87c),L(0x2a3a9c5),L(0x31fcd9c),L(0x31fdd9b),L(0x31fe6ed),
    L(0x31fe86b),L(0x31fe94b),L(0x33fa26c),L(0x33fa2ae),L(0x33fa4dc),
    L(0x33fa4fa),L(0x33fa521),L(0x33fa787),L(0x33fa809),L(0x33faa53),
    L(0x33fbee5),L(0x344a672),
    R(0x31fc64b),R(0x31fcc67),R(0x31fce3e),R(0x31fcf47),R(0x31fcfe7),
    R(0x31fd087),R(0x31fd137),R(0x31fd1d7),R(0x31fd277),R(0x31fd317),
    R(0x31fe835),R(0x31fe915),R(0x31fe9f7),R(0x31fed1a),R(0x31fee62),
    R(0x31fee99),R(0x31feed0),R(0x31fef07),R(0x31fef4a),R(0x31fef81),
    R(0x31ff04e),R(0x31ff196),R(0x31ff1cd),R(0x31ff204),R(0x31ff23b),
    R(0x31ff27e),R(0x31ff2b5),R(0x31ff2ec),R(0x344a189),R(0x344a279),
    R(0x344b336),R(0x344b3e0),
    {0x2a2cc2c,0x33fc090,bindPart}, {0x2a2ae82,0x31f7670,bindBody},
    {0x344b778,0x3449f90,recruit}, {0x344bb14,0x344b210,shade},
    {0x344bb27,0x3449db0,face}, {0x2998f2b,0x2a3a3d0,materials},
    {0x33aa60e,0x34df2f0,ready}, {0x33aaa91,0x5e6f00,release},
    {0x33b5c5c,0x34df2f0,ready}, {0x33b5f86,0x5e6f00,release},
    {0x33aa7e5,0x34dbfc0,request}, {0x33b6700,0x34dbfc0,request},
    /* Mission unit descriptor, stride 0xc8. The base resource request
       is recorded in its list at +0xa8 and polled and freed by that list. */
    {0x311a5e3,0x34dbfc0,requestUnit}, {0x311ae8a,0x34df2f0,ready},
    {0x3119dab,0x31207a0,releaseUnit},
    {0x2af298f,0x2a3cea0,spawn}
};
#undef L
#undef R
#define CALLS(a) (sizeof(a)/sizeof((a)[0]))
static const Link nameCalls[]={SCOUT_NAME_LINKS};
static const Link portraitCalls[]={HUD_SITES};
static const Link mapCalls[]={
    {0x3025d4d,0x30cce00,scoutMapGate}
};
static const Link calloutCalls[]={
    {0x2bf7984,0x30cce00,scoutLiveGate},
    {0x2bf7996,0x30cce00,scoutLiveGate},
    {0x2bf79a8,0x30cce00,scoutLiveGate},
    {0x2bf70ef,0x30cce00,scoutHistoryGate}
};
static const Link talkCalls[]={
    {0x3364913,0x2d08b20,scoutTalk},
    {0x33a5bcf,0x2fc1100,scoutQueuedTalk},
    {0x2f54777,0x30ca520,scoutTalkLabel},
    {0x2f54784,0x30ca520,scoutTalkLabel},
    {0x2f54791,0x30ca520,scoutTalkLabel}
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
        0x70,0x25,0xed,0x92,0x3e,0xe5,0x56,0x1d,0x41,0x02,0xf3,0xbc,0xb3,0x37,0x39,0x03,
        0x93,0x47,0x07,0x6d,0x05,0xe8,0xf7,0x62,0x5d,0xa4,0x1d,0x4d,0x37,0x4f,0xee,0x13};
    IMAGE_NT_HEADERS64 *nt=(void *)(base+((IMAGE_DOS_HEADER *)base)->e_lfanew);
    if(nt->FileHeader.TimeDateStamp!=0x6b06aa53 || nt->OptionalHeader.SizeOfImage!=0x435c000) return 0;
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
    note("Recon Squad Looks 1.3.4 loaded by AOT3 Mod Loader %d with %u snapshots, %u names, %u portrait routes",
         loaderVersion,total,nameCount,hudCount);
}

