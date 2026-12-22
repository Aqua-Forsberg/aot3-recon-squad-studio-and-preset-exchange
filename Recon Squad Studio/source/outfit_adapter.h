/* Outfit Framework installs five sub-outfit callbacks and four menu and
   cutscene jumps before ScoutLooks starts. Only acquire and body are shared. */
enum { OF_CALLBACKS=5,OF_CALLBACK_BYTES=32 };
typedef struct {
    const WCHAR *relative;
    const char *release;
    DWORD size;
    U callbacks[OF_CALLBACKS];
    B digest[32];
} OutfitVersion;
static const OutfitVersion outfitVersions[]={
    /* Acquire, wardrobe preload, body, live appearance and wardrobe close. */
    {L"winmm.dll","standalone 1.5.0",405504,{0x1200,0x1220,0x1240,0x1110,0x11a0},
     {0x29,0xb2,0x8d,0xaa,0xbe,0x3a,0xfd,0x6a,0x7d,0x2b,0x7e,0xe7,0xfb,0xbd,0x16,0x39,
      0x0e,0x16,0x77,0xed,0x6b,0xca,0x66,0xdc,0xee,0x77,0x6a,0x13,0x77,0xac,0x4b,0x29}}
};
typedef struct {
    const OutfitVersion *version;
    HMODULE owner;
    B *page;
} OutfitGroup;
static OutfitGroup outfit;

static int outfitPathMatches(const WCHAR *gamePath,const WCHAR *modulePath,const WCHAR *relative) {
    const WCHAR *part=wcsrchr(gamePath,L'\\');
    if(!part)return 0;
    size_t n=(size_t)(part-gamePath)+1;
    return !_wcsnicmp(gamePath,modulePath,n) && !_wcsicmp(modulePath+n,relative);
}

/* Each callback has a relocation-free prefix in the first page of .text. */
static const OutfitVersion *outfitRelease(const WCHAR *gamePath,const WCHAR *modulePath,
                                         const B *image,const B *disk,DWORD size) {
    B digest[32];
    BCRYPT_ALG_HANDLE alg=NULL;
    BCRYPT_HASH_HANDLE hash=NULL;
    const OutfitVersion *v=NULL;
    for(unsigned i=0;i<CALLS(outfitVersions);i++) {
        const OutfitVersion *candidate=outfitVersions+i;
        if(size==candidate->size && outfitPathMatches(gamePath,modulePath,candidate->relative)){
            v=candidate;
            break;
        }
    }
    if(!v || BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,NULL,0)!=0)return NULL;
    int ok=BCryptCreateHash(alg,&hash,NULL,0,NULL,0,0)==0 &&
           BCryptHashData(hash,(B *)disk,size,0)==0 &&
           BCryptFinishHash(hash,digest,sizeof digest,0)==0 &&
           !memcmp(digest,v->digest,sizeof digest);
    if(hash)BCryptDestroyHash(hash);
    BCryptCloseAlgorithmProvider(alg,0);
    if(!ok)return NULL;
    /* .text starts at RVA 0x1000, file offset 0x400. */
    for(unsigned i=0;i<OF_CALLBACKS;i++){
        U rva=v->callbacks[i];
        if(memcmp(image+rva,disk+(rva-0xc00),OF_CALLBACK_BYTES))return NULL;
    }
    return v;
}

static const OutfitVersion *checkOutfitImage(const WCHAR *gamePath,HMODULE owner) {
    WCHAR path[MAX_PATH];
    DWORD n=GetModuleFileNameW(owner,path,MAX_PATH);
    if(!n || n>=MAX_PATH)return NULL;
    int candidate=0;
    for(unsigned i=0;i<CALLS(outfitVersions);i++)
        if(outfitPathMatches(gamePath,path,outfitVersions[i].relative))candidate=1;
    if(!candidate)return NULL;
    MEMORY_BASIC_INFORMATION info;
    B *start=(B *)owner+0x1000;
    if(!VirtualQuery(start,&info,sizeof info) || info.State!=MEM_COMMIT ||
       info.Type!=MEM_IMAGE || info.AllocationBase!=owner ||
       info.Protect!=PAGE_EXECUTE_READ ||
       (Addr)start+0x1000>(Addr)info.BaseAddress+info.RegionSize)return NULL;
    HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                         FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE)return NULL;
    LARGE_INTEGER size;
    const OutfitVersion *v=NULL;
    if(GetFileSizeEx(f,&size) && size.QuadPart==outfitVersions[0].size) {
        B *disk=malloc((size_t)size.QuadPart);
        DWORD got;
        if(disk && ReadFile(f,disk,(DWORD)size.QuadPart,&got,NULL) && got==size.QuadPart)
            v=outfitRelease(gamePath,path,(const B *)owner,disk,got);
        free(disk);
    }
    CloseHandle(f);
    return v;
}

enum { OF_ACQUIRE=0x33b5f50,OF_WARDROBE=0x3383f94,OF_BODY=0x2af22ef };
static Addr outfitTarget(U site){
    return (Addr)base+site+5+(intptr_t)(int32_t)num(base+site,1);
}

/* All nine sites must point into the same sub-outfit page. */
static int outfitSites(const B *page) {
    static const struct { U site; W offset; B size; } sites[]={
        {OF_ACQUIRE,0,5},{OF_WARDROBE,16,5},{OF_BODY,32,5},
        {0x351e24c,48,5},{0x351f360,64,5},
        {0x2c97722,0x60,8},{0x351e261,0x100,6},
        {0x30c882b,0x180,7},{0x331a9a7,0x240,9}
    };
    for(unsigned i=0;i<CALLS(sites);i++){
        const B *at=base+sites[i].site;
        if(*at!=(i<OF_CALLBACKS?0xe8:0xe9) ||
           outfitTarget(sites[i].site)!=(Addr)page+sites[i].offset)return 0;
        for(unsigned j=5;j<sites[i].size;j++)if(at[j]!=0x90)return 0;
    }
    return 1;
}
static int outfitPage(const B *page) {
    MEMORY_BASIC_INFORMATION info;
    return VirtualQuery(page,&info,sizeof info) && info.AllocationBase==page &&
           info.BaseAddress==page && info.RegionSize>=4096 && info.State==MEM_COMMIT &&
           info.Type==MEM_PRIVATE && info.Protect==PAGE_EXECUTE_READ;
}
static int outfitEntries(const OutfitGroup *group) {
    for(unsigned i=0;i<OF_CALLBACKS;i++){
        const B *entry=group->page+16*i;
        const B *expected=(const B *)group->owner+group->version->callbacks[i];
        if(memcmp(entry,"\xff\x25\0\0\0\0",6) || ptr(entry,6)!=expected)return 0;
    }
    return 1;
}
static int outfitStable(void) {
    return !outfit.owner || (outfitSites(outfit.page) && outfitPage(outfit.page) &&
                             outfitEntries(&outfit));
}

static int selectOutfitCalls(const OutfitGroup *group) {
    Link shared[CALLS(modelCalls)];
    memcpy(shared,modelCalls,sizeof shared);
    unsigned count=0;
    for(unsigned i=0;i<CALLS(shared);i++){
        Link *l=shared+i;
        if(l->site==OF_ACQUIRE){
            l->original=(U)((Addr)group->page-(Addr)base);
            l->handler=requestWithOutfit;
            count++;
        }else if(l->site==OF_BODY){
            l->original=(U)((Addr)group->page+32-(Addr)base);
            count++;
        }
    }
    if(count!=2 || !selectCalls(shared,CALLS(shared)))return 0;
    outfit=*group;
    outfitAcquire=(OutfitAcquire)ptr(group->page,6);
    outfitBody=(OutfitBody)ptr(group->page,38);
    return 1;
}

static int selectModels(const WCHAR *gamePath){
    if(outfitTarget(OF_ACQUIRE)==(Addr)base+0x34dc230 &&
       outfitTarget(OF_BODY)==(Addr)base+0x2a3c8d0)
        return selectCalls(modelCalls,CALLS(modelCalls));
    OutfitGroup group={.page=(B *)outfitTarget(OF_ACQUIRE)};
    if(!outfitSites(group.page) || !outfitPage(group.page) ||
       !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                            (LPCWSTR)ptr(group.page,6),&group.owner))
        return selectCalls(modelCalls,CALLS(modelCalls));
    group.version=checkOutfitImage(gamePath,group.owner);
    if(!group.version || !outfitEntries(&group) || !selectOutfitCalls(&group)){
        FreeLibrary(group.owner);
        return 0;
    }
    /* Keep the module reference for the lifetime of the callbacks. */
    note("Recognized Outfit Framework %s sub-outfit handlers",group.version->release);
    return 1;
}
