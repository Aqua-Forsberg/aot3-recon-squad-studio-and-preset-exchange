/* Optional AOT3 scout labels. Include after identity(), present() and
   checksum() in scouts.c. Installed only after the Steam build and all
   selected direct calls have been verified by steam_build.h.

   Never rewrite a recruit, a shared name table, or the formatter itself.
   The caller still supplies its original, independently owned parameters.
   A display override applies only to a primary roster record whose identity
   matches a single configured scout and whose label is a known name field. */
#ifndef SCOUT_NAMES_H
#define SCOUT_NAMES_H

enum {
    NAME_ROW_BYTES=144, NAME_LIMIT=16+MAX_SCOUTS*NAME_ROW_BYTES,
    NAME_FORMS=6, NAME_CAPACITY=2*63+3+1
};
typedef struct {
    B id[11];
    char text[NAME_FORMS][NAME_CAPACITY];
    char speech[2][63+3+1];
    volatile LONG reported;
} ScoutName;
typedef struct {
    const char *data;
    size_t length;
} ScoutText;
_Static_assert(sizeof(ScoutText)==16, "64-bit AOT3 text view");
static const char *const talkEnding[2]={"\xef\xbc\x9a",": "};
_Static_assert(NAME_FORMS+2==8,"name cache key stride");
static unsigned nameCount;
static ScoutName scoutNames[MAX_SCOUTS];
static const char *const nameSeparators[NAME_FORMS]={
    "", "\n", " ", "\xe3\x83\xbb", "\xc2\xb7", "\xe2\x80\xa7"
};
/* Match Studio's UTF-8 field sizes and reject controls, markup, bidi
   overrides, invalid byte sequences and data after the terminator. */
static int validNameField(const B *src,U n){
    if(n>63)return 0;
    for(U i=n;i<64;i++)if(src[i])return 0;
    if(!n)return 1;
    if(src[0]==' ' || src[n-1]==' ')return 0;
    WCHAR chars[64];
    int units=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(const char*)src,(int)n,chars,64);
    if(!units)return 0;
    int count=0;
    for(int i=0;i<units;i++){
        U ch=chars[i];
        if(ch>=0xd800 && ch<=0xdbff){
            if(++i>=units || chars[i]<0xdc00 || chars[i]>0xdfff)return 0;
            ch=0x10000+((ch-0xd800)<<10)+(chars[i]-0xdc00);
        }
        if(++count>20 || ch<32 || (ch>=127 && ch<=160) ||
           (ch<128 && strchr("<>{}[]%",(int)ch)) || ch==0xad || ch==0x61c ||
           ch==0x1680 || ch==0x180e || (ch>=0x2000 && ch<=0x200f) ||
           (ch>=0x2028 && ch<=0x202f) || (ch>=0x205f && ch<=0x206f) ||
           ch==0x3000 || ch==0xfeff || (ch>=0xfff9 && ch<=0xfffb) ||
           (ch>=0xe0000 && ch<=0xe007f))return 0;
    }
    return 1;
}

/* names.bin = <8sII> followed by ascending <IHHBBBBB3x64s64s> records.
   Rendered strings have module lifetime, including on deferred UI updates. */
static int parseScoutNames(const B *data,U length){
    nameCount=0;
    if(length<16 || length>NAME_LIMIT || memcmp(data,"AOT3NM01",8))return 0;
    U n=num(data,8);
    if(n>MAX_SCOUTS || length!=16+n*NAME_ROW_BYTES ||
       checksum(data+16,length-16)!=num(data,12))return 0;
    U previous=0;
    for(U i=0;i<n;i++){
        const B *id=data+16+i*NAME_ROW_BYTES;
        U serial=num(id,0),first=word(id,4),last=word(id,6);
        U given=id[11],family=id[12];
        if(serial<=previous || serial==0xffffffff || id[8]>60 || id[9]>1 ||
           id[10]>46 || id[13] || id[14] || id[15] ||
           (id[8]==52 ? (first!=640 || last!=309) : (first>=640 || last>=309)) ||
           !given || !validNameField(id+16,given) || !validNameField(id+80,family))return 0;
        ScoutName *s=&scoutNames[i];
        memcpy(s->id,id,sizeof s->id);
        s->reported=0;
        for(unsigned j=0;j<2;j++){
            memcpy(s->speech[j],id+16,given);
            memcpy(s->speech[j]+given,talkEnding[j],strlen(talkEnding[j])+1);
        }
        for(unsigned j=0;j<NAME_FORMS;j++){
            char *text=s->text[j];
            memcpy(text,id+16,given);
            size_t end=given;
            if(j && family){
                const char *sep=nameSeparators[j];
                size_t len=strlen(sep);
                memcpy(text+end,sep,len);
                end+=len;
                memcpy(text+end,id+80,family);
                end+=family;
            }
            text[end]=0;
        }
        previous=serial;
    }
    nameCount=n;
    return 1;
}
static int loadScoutNames(const WCHAR *path){
    static const WCHAR rel[]=L"aot3mods\\ScoutLooks\\names.bin";
    WCHAR src[MAX_PATH];
    const WCHAR *part=wcsrchr(path,L'\\');
    nameCount=0;
    if(!part)return 0;
    size_t root=(size_t)(part-path)+1;
    if(root+sizeof(rel)/sizeof(WCHAR)>MAX_PATH)return 0;
    memcpy(src,path,root*sizeof(WCHAR));
    memcpy(src+root,rel,sizeof rel);
    HANDLE f=CreateFileW(src,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE){
        if(GetLastError()!=ERROR_FILE_NOT_FOUND)note("Scout labels unavailable. Original names retained");
        return 0;
    }
    B data[NAME_LIMIT];
    LARGE_INTEGER size;
    DWORD got=0;
    int ok=GetFileSizeEx(f,&size) && size.QuadPart>=16 && size.QuadPart<=NAME_LIMIT &&
           ReadFile(f,data,(DWORD)size.QuadPart,&got,NULL) && got==size.QuadPart;
    CloseHandle(f);
    if(!ok || !parseScoutNames(data,got)){
        note("Invalid names.bin. Original names retained");
        return 0;
    }
    return 1;
}

/* Some of these UI controls are also called with candidates, old records
   or copies. Ignore all of them. Check address and stride before reading
   any part of the row. Shared IDs and duplicate strings are expected. */
static ScoutName *nameForRow(B *g,B *r){
    if(!nameCount || !g || !r)return NULL;
    Addr pos=(Addr)r-(Addr)(g+0x90228);
    if(pos>=100u*48 || pos%48)return NULL;
    U serial=num(r,0);
    for(unsigned i=0;i<nameCount;i++){
        ScoutName *s=scoutNames+i;
        if(num(s->id,0)!=serial)continue;
        Preset probe={.id=s->id};
        return identity(&probe,r) && present(&probe,g) ? s:NULL;
    }
    return NULL;
}

/* The nine stock language banks use the same name order. Check the
   active SystemText template, including localized one-line separators.
   Let the game handle any translation mod with different layout or tags. */
static int scoutNameForm(B *g,W tid){
    if((tid!=67 && tid!=68 && tid!=82) || num(g,0x182878)<=tid)return -1;
    B *table=ptr(g,0x182870);
    if(!table)return -1;
    B *rel=table+20u*tid+4;
    U off=num(rel,0);
    if(!off || off>65535)return -1;
    const char *fmt=(const char *)(rel+off);
    static const char given[]="{{squad_firstname:0}}";
    if(strncmp(fmt,given,sizeof given-1))return -1;
    fmt+=sizeof given-1;
    if(tid==68)return !*fmt?0:-1;
    for(int i=tid==67?1:2;i<(tid==67?2:NAME_FORMS);i++){
        size_t len=strlen(nameSeparators[i]);
        if(!strncmp(fmt,nameSeparators[i],len) && !strcmp(fmt+len,"{{squad_familyname:0}}"))return i;
    }
    return -1;
}
static int scoutNameParams(B *label,B *r,W tid){
    if(!label || (Addr)ptr(label,0x60)!=(tid==68?1u:2u))return 0;
    B *first=ptr(label,0x10);
    if(!first || first[0]!=14 || num(first,4)!=word(r,0x12))return 0;
    if(tid==68)return 1;
    B *last=ptr(label,0x18);
    return last && last[0]==13 && num(last,4)==word(r,0x14);
}

/* +30C4BB0 is the native string-view setter. It performs the same
   parameter-copy and cache update as +30CA520 before +30B8760, but
   receives text directly. Distinct keys prevent one recycled label
   from showing the previous scout's alias when their name IDs match. */
#ifndef SCOUT_NAMES_TEST
static void originalName(B *label,W tid){
    ((void(*)(B *,W))(base+0x30ca520))(label,tid);
}
static void literalName(B *label,const ScoutText *text,U key){
    ((void(*)(B *,const ScoutText *,U))(base+0x30c4bb0))(label,text,key);
}
#else
static void originalName(B *label,W tid);
static void literalName(B *label,const ScoutText *text,U key);
#endif
static void submitName(B *label,ScoutName *s,const char *text,int form){
    _Alignas(16) ScoutText view={text,strlen(text)};
    U key=0x4e4d0000u+8u*(U)(s-scoutNames)+(U)form;
    literalName(label,&view,key);
}
__attribute__((used,noinline)) static void scoutNameLabel(B *label,W tid,B *r){
    B *g=game();
    ScoutName *s=nameForRow(g,r);
    int form=s && scoutNameParams(label,r,tid) ? scoutNameForm(g,tid):-1;
    if(form<0){originalName(label,tid);return;}
    const char *text=s->text[form];
    submitName(label,s,text,form);
    if(!InterlockedExchange(&s->reported,1))
        note("Scout %u custom name submitted to label %u",num(s->id,0),(unsigned)tid);
}

/* Each exact call already passes label in RCX and template in DX.
   The row is held in one Win64 nonvolatile register. Forward it as the
   third argument without altering the caller's stack or other registers. */
#define NAME_GATE(reg) \
    __attribute__((naked,noinline)) static void scoutName_##reg(void){ \
        __asm__("movq %" #reg ", %r8\n\tjmp scoutNameLabel"); \
    }
NAME_GATE(r15)
NAME_GATE(r14)
NAME_GATE(r12)
NAME_GATE(rbp)
NAME_GATE(rsi)
#undef NAME_GATE
/* The name group is optional. Do not enable a partial or unverified group. */
#define SCOUT_NAME_COUNT 11
#define SCOUT_NAME_LINKS \
    {0x2c18733,0x30ca520,scoutName_r15}, \
    {0x2c1ba4b,0x30ca520,scoutName_rbp}, \
    {0x2c1c046,0x30ca520,scoutName_rbp}, \
    {0x2c37caf,0x30ca520,scoutName_rbp}, \
    {0x2c5b6d0,0x30ca520,scoutName_rsi}, \
    {0x2c5f448,0x30ca520,scoutName_r14}, \
    {0x2ce8b03,0x30ca520,scoutName_r12}, \
    {0x2ce98fe,0x30ca520,scoutName_r15}, \
    {0x2e64f99,0x30ca520,scoutName_r15}, \
    {0x2f7d67c,0x30ca520,scoutName_r14}, \
    {0x2f85849,0x30ca520,scoutName_rbp},
#endif
