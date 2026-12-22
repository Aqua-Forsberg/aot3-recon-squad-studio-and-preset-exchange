/* Scout first names outside the roster. All paths are display-only.
   Never substitute matching words in dialogue or the shared name table. */
#ifndef SCOUT_SPEAKERS_H
#define SCOUT_SPEAKERS_H
static DWORD talkKey=TLS_OUT_OF_INDEXES;
enum { DEPLOY, CALLOUT, HISTORY, TALK, QUEUED_TALK, SPEAKER_ROUTES };
static const char *const routeName[SPEAKER_ROUTES]={
    "deployment", "mission callout", "mission history", "Talk", "queued Talk"
};
static volatile LONG routeReported[SPEAKER_ROUTES][2];

#ifndef SCOUT_NAMES_TEST
static B *speakerUnit(B *event){
    B *actor=((B *(*)(B *))(base+0x33ee030))(event);
    return actor ? ((B *(*)(B *))(base+0x2b2ea70))(actor):NULL;
}
static W speakerPortrait(B *r){
    return ((W(*)(B *))(base+0x3408c20))(r);
}
static void originalGiven(B *label,W given){
    ((void(*)(B *,W))(base+0x30cc780))(label,given);
}
static Addr originalTalk(B *manager,B *event,B mode){
    return ((Addr(*)(B *,B *,B))(base+0x2d08480))(manager,event,mode);
}
static Addr originalQueuedTalk(B *widget,B *text,B *event){
    return ((Addr(*)(B *,B *,B *))(base+0x2fc0a80))(widget,text,event);
}
#else
static B *speakerUnit(B *event);
static W speakerPortrait(B *r);
static void originalGiven(B *label,W given);
static Addr originalTalk(B *manager,B *event,B mode);
static Addr originalQueuedTalk(B *widget,B *text,B *event);
#endif

/* Queued lines can outlive their actor. Some carry the stock portrait,
   others the remapped one. Count unedited scouts as well so that a
   collision with an unedited recruit never selects the edited one. */
static B *rosterSpeaker(B *g,W given,W face){
    if(!g || given>640 || face>555)return NULL;
    B *match=NULL;
    for(U i=0;i<100;i++){
        B *r=g+0x90228+48u*i;
        U serial=num(r,0);
        if(!serial || serial==0xffffffff || r[14]>60 || r[16]>1 ||
           r[0x25]>46 || word(r,0x12)!=given)continue;
        W stock=speakerPortrait(r);
        if(stock!=face && hudChoice(r,stock)!=face)continue;
        if(match)return NULL;
        match=r;
    }
    return match;
}
static B *eventSpeaker(B *g,B *event,W given,int queued){
    if(!g || !event || given>640)return NULL;
    B *unit=num(event,0) ? speakerUnit(event):NULL;
    if(unit){
        /* An identified actor takes precedence, even on a mismatch. */
        if(unit[0x5e]<100)return g+0x90228+48u*unit[0x5e];
#ifndef SCOUT_NAMES_TEST
        if(unit[0x5e]>100)return ((B *(*)(B *))(base+0x3408ba0))(unit);
#endif
        return NULL;
    }
    return queued ? rosterSpeaker(g,given,word(event,0x1c)):NULL;
}
static void reportRoute(int route,int applied,W given){
    if(!applied){
        unsigned i=0;
        while(i<nameCount && word(scoutNames[i].id,4)!=given)i++;
        if(i==nameCount)return;
    }
    if(!InterlockedExchange(&routeReported[route][applied],1))
        note("Scout label %s: %s",routeName[route],applied?"alias submitted":"kept original");
}
static void givenLabel(B *label,W given,B *r,int route){
    ScoutName *s=nameForRow(game(),r);
    if(!s || word(r,0x12)!=given){
        reportRoute(route,0,given);
        originalGiven(label,given);
        return;
    }
    submitName(label,s,s->text[0],0);
    reportRoute(route,1,given);
}
__attribute__((used,noinline)) static void scoutMapLabel(B *label,W given,B *r){
    givenLabel(label,given,r,DEPLOY);
}
__attribute__((used,noinline)) static void scoutLiveLabel(B *label,W given,B *event){
    B *r=event && word(event,0x14)==given ? eventSpeaker(game(),event,given,1):NULL;
    givenLabel(label,given,r,CALLOUT);
}
__attribute__((used,noinline)) static void scoutHistoryLabel(B *label,W given,B *entry){
    B *r=entry && word(entry,0x40a)==given ? rosterSpeaker(game(),given,word(entry,0x40c)):NULL;
    givenLabel(label,given,r,HISTORY);
}
#define SPEAKER_GATE(name,reg) \
    __attribute__((naked,noinline)) static void name##Gate(void){ \
        __asm__("movq %" #reg ", %r8\n\tjmp " #name "Label"); \
    }
SPEAKER_GATE(scoutMap,rbx)
SPEAKER_GATE(scoutLive,r13)
SPEAKER_GATE(scoutHistory,r14)
#undef SPEAKER_GATE

/* TID 361 emits just the name and localized punctuation. Scope the
   speaker to the native presentation call on this thread. Resolve the
   widget after the game's initialization and check the actual control. */
typedef struct { B *owner,*event; int route; } TalkScope;
static Addr scoutTalk(B *manager,B *event,B mode){
    TalkScope scope={manager,mode?NULL:event,TALK};
    void *prior=TlsGetValue(talkKey);
    if(!TlsSetValue(talkKey,&scope))return originalTalk(manager,event,mode);
    Addr result=originalTalk(manager,event,mode);
    TlsSetValue(talkKey,prior);
    return result;
}
static Addr scoutQueuedTalk(B *widget,B *text,B *event){
    TalkScope scope={widget,event,QUEUED_TALK};
    void *prior=TlsGetValue(talkKey);
    if(!TlsSetValue(talkKey,&scope))return originalQueuedTalk(widget,text,event);
    Addr result=originalQueuedTalk(widget,text,event);
    TlsSetValue(talkKey,prior);
    return result;
}
static int talkFormat(B *g){
    if(num(g,0x182878)<=361)return -1;
    B *table=ptr(g,0x182870);
    if(!table)return -1;
    B *rel=table+20u*361+4;
    U off=num(rel,0);
    if(!off || off>65535)return -1;
    const char *fmt=(const char *)(rel+off);
    static const char prefix[]="{{squad_firstname:0}}";
    if(strncmp(fmt,prefix,sizeof prefix-1))return -1;
    for(int i=0;i<2;i++)
        if(!strcmp(fmt+sizeof prefix-1,talkEnding[i]))return i;
    return -1;
}
static void scoutTalkLabel(B *label,W tid){
    TalkScope *ctx=talkKey==TLS_OUT_OF_INDEXES ? NULL:TlsGetValue(talkKey);
    if(tid==361 && ctx && ctx->owner && ctx->event){
        int queued=ctx->route==QUEUED_TALK;
        B *widget=queued ? ctx->owner:ptr(ctx->owner,0x60);
        B *dialog=widget ? ptr(widget,0x60):NULL;
        Addr part=(Addr)label-(Addr)dialog;
        if(dialog && (part==0x568 || part==0x1188 || part==0x1490)){
            B *g=game();
            W given=word(ctx->event,queued?0x14:0xe);
            B *r=eventSpeaker(g,ctx->event,given,queued);
            ScoutName *s=nameForRow(g,r);
            int style=s && word(r,0x12)==given && scoutNameParams(label,r,68) ? talkFormat(g):-1;
            if(style>=0){
                submitName(label,s,s->speech[style],NAME_FORMS+style);
                reportRoute(ctx->route,1,given);
                return;
            }
            reportRoute(ctx->route,0,given);
        }
    }
    originalName(label,tid);
}
#endif
