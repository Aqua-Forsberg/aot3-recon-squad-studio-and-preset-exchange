/* Interoperability with the optional sub-outfit feature of Outfit Framework.
   The supported versions install one callback group before ScoutLooks starts.
   Unknown releases and incomplete groups keep the standard call checks. */
typedef struct {
    const WCHAR *relative;
    const char *release;
    DWORD size;
    U acquireRva;
    B digest[32];
} OutfitVersion;
static const OutfitVersion outfitVersions[]={
    {L"winmm.dll","standalone 1.3.0",372736,0x1110,
     {0xc0,0xdd,0x0a,0x79,0x7b,0xb2,0x0f,0xd1,0xd7,0x3f,0xa2,0x71,0x27,0xc2,0x83,0x46,
      0xaa,0x47,0x50,0x3f,0x43,0x65,0x9f,0x47,0xcb,0xd9,0x2d,0x32,0xbb,0x2e,0xe5,0x81}},
    {L"winmm.dll","standalone 1.2.0",356864,0x1110,
     {0x25,0x8a,0x1a,0x32,0x5a,0x23,0x9a,0xed,0x6a,0xee,0xd2,0x48,0x14,0xbe,0xd4,0xa4,
      0xa4,0xaf,0xb6,0x70,0x43,0x13,0xa0,0x76,0xb6,0x39,0xa4,0x26,0xd7,0xd0,0x46,0x47}},
    {L"plugins\\outfit_framework.dll","Mod Loader 0.4.0",192512,0x1000,
     {0x96,0xde,0xf9,0x6d,0x1d,0x3c,0x7f,0xde,0x6e,0xcb,0x83,0x06,0x3d,0xe6,0x97,0xd3,
      0xf4,0x0f,0xcc,0xb7,0xfc,0xee,0xcd,0xa2,0xde,0x2a,0xbe,0xaf,0x96,0xbd,0xc0,0xbc}}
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

/* Check the on-disk release as well as the three loaded callback entries.
   These builds have no relocations in their first 32 bytes per callback. */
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
    /* .text starts at RVA 0x1000, file offset 0x400 in each allowed build. */
    return !memcmp(image+v->acquireRva,disk+v->acquireRva-0xc00,96)?v:NULL;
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
       (Addr)start+0x170>(Addr)info.BaseAddress+info.RegionSize)return NULL;
    HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                         FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE)return NULL;
    LARGE_INTEGER size;
    const OutfitVersion *v=NULL;
    if(GetFileSizeEx(f,&size) && size.QuadPart>0 && size.QuadPart<=372736) {
        B *disk=malloc((size_t)size.QuadPart);
        DWORD got;
        if(disk && ReadFile(f,disk,(DWORD)size.QuadPart,&got,NULL) && got==size.QuadPart)
            v=outfitRelease(gamePath,path,(const B *)owner,disk,got);
        free(disk);
    }
    CloseHandle(f);
    return v;
}

enum { OF_ACQUIRE=0x33b6700,OF_WARDROBE=0x3384744,OF_BODY=0x2af298f };
static Addr outfitTarget(U site){
    return (Addr)base+site+5+(intptr_t)(int32_t)num(base+site,1);
}

/* Matching all seven linked sites also distinguishes a partial installation
   from the supported layout. The wardrobe and menu links stay with OFW. */
static int outfitSites(const B *page) {
    static const struct { U site; W offset; B size; } sites[]={
        {OF_ACQUIRE,0,5},{OF_WARDROBE,16,5},{OF_BODY,32,5},
        {0x2c97dc2,0x40,8},{0x351dff1,0x100,6},
        {0x30c8eab,0x180,7},{0x331b027,0x200,9}
    };
    for(unsigned i=0;i<CALLS(sites);i++){
        const B *at=base+sites[i].site;
        if(*at!=(i<3?0xe8:0xe9) ||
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
    for(unsigned i=0;i<3;i++){
        const B *entry=group->page+16*i;
        const B *expected=(const B *)group->owner+group->version->acquireRva+i*32;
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
    if(outfitTarget(OF_ACQUIRE)==(Addr)base+0x34dbfc0 &&
       outfitTarget(OF_BODY)==(Addr)base+0x2a3cea0)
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
