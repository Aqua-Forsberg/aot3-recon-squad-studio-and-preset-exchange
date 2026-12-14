/* Optional portrait routing for ScoutLooks on Steam build 6B06AA53.
   The original selector receives a squad record, not a character model.
   At +2948B18 the game gets it from the unit (+5E roster index), then
   stores the resulting portrait enum at unit+4E. At +30AEAC4 the menu
   converts this same enum to a texture index through archive table 290.
   Returning a bound enum keeps the native mask, positioning and badge. */
#ifndef SCOUT_HUD_H
#define SCOUT_HUD_H

enum { HUD_SITE_COUNT = 2, HUD_LIMIT = 16 + MAX_SCOUTS * 16 };
#define HUD_SITES \
    {0x2948b25,0x3408a90,scoutPortrait}, \
    {0x30aeac4,0x3408a90,scoutPortrait},

typedef struct { Preset *profile; W stock, target; } HudRecord;
static HudRecord hudRows[MAX_SCOUTS];
static volatile LONG hudReported[MAX_SCOUTS];
static unsigned hudCount;

/* These are present in the portrait pack but skipped by the entire
   stock face/hair matrix and character roster on this build. */
static int hudSpare(W id) {
    switch(id) {
        case 239: case 308: case 328: case 348: case 368: case 408:
        case 418: case 440: case 462: case 484: case 506: return 1;
        default: return 0;
    }
}

static int parseScoutPortraits(const B *src,U length) {
    hudCount=0;
    if(!total || length<16 || length>HUD_LIMIT || memcmp(src,"AOT3PT01",8)) return 0;
    U count=num(src,8);
    if(count>total || count>MAX_SCOUTS || length!=16+16*count ||
       checksum(src+16,length-16)!=num(src,12)) return 0;
    U profile=0;
    for (U i=0;i<count;i++) {
        const B *record=src+16+16*i;
        W stock=word(record,12),target=word(record,14);
        while(profile<total && num(profiles[profile].id,0)<num(record,0)) profile++;
        if(profile>=total || record[11] || memcmp(record,profiles[profile].id,11)) return 0;
        if(record[8]==52 ? stock!=51 : (stock<202 || stock>543 || hudSpare(stock))) return 0;
        if(target!=stock && !hudSpare(target)) return 0;
        for(U j=0;j<i;j++) if(hudRows[j].target==target) return 0;
        hudRows[i]=(HudRecord){profiles+profile,stock,target};
        profile++;
    }
    hudCount=count;
    return 1;
}

static int loadScoutPortraits(const WCHAR *path) {
    static const WCHAR relative[]=L"aot3mods\\ScoutLooks\\portraits.bin";
    WCHAR name[MAX_PATH];
    hudCount=0;
    if(!total || !path) return 0;
    const WCHAR *part=wcsrchr(path,L'\\');
    if(!part) return 0;
    size_t dir=(size_t)(part-path)+1;
    if(dir+sizeof relative/sizeof relative[0]>MAX_PATH) return 0;
    memcpy(name,path,dir*sizeof *name);
    memcpy(name+dir,relative,sizeof relative);
    HANDLE f=CreateFileW(name,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                         FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0;
    B data[HUD_LIMIT];
    DWORD got=0;
    LARGE_INTEGER size;
    int ok=GetFileSizeEx(f,&size) && size.QuadPart>=16 && size.QuadPart<=HUD_LIMIT &&
           ReadFile(f,data,(DWORD)size.QuadPart,&got,NULL) && got==(DWORD)size.QuadPart;
    CloseHandle(f);
    return ok && parseScoutPortraits(data,got);
}

static W hudChoice(B *record,W stock) {
    if(!record || !hudCount) return stock;
    U serial=num(record,0);
    U lo=0,hi=hudCount;
    while(lo<hi) {
        U mid=lo+(hi-lo)/2;
        const HudRecord *item=hudRows+mid;
        U key=num(item->profile->id,0);
        if(serial<key) hi=mid;
        else if(serial>key) lo=mid+1;
        else {
            if(stock!=item->stock || !identity(item->profile,record)) return stock;
            if(!InterlockedExchange(&hudReported[mid],1))
                note("Scout %u portrait route %u -> %u",serial,(unsigned)stock,(unsigned)item->target);
            return item->target;
        }
    }
    return stock;
}

static W scoutPortrait(B *record) {
    W (*original)(B *)=(W (*)(B *))(base+0x3408a90);
    W stock=original(record);
    return hudChoice(record,stock);
}

#endif
