/* Linux ARM EABI / x86-64, no libc. Capture only IPv4 TCP port 5002 on lo. */
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
#ifdef __arm__
static long sc(long n,long a,long b,long c,long d,long e,long f){register long r7 asm("r7")=n;register long r0 asm("r0")=a;register long r1 asm("r1")=b;register long r2 asm("r2")=c;register long r3 asm("r3")=d;register long r4 asm("r4")=e;register long r5 asm("r5")=f;asm volatile("svc 0":"+r"(r0):"r"(r7),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory");return r0;}
#define SETSOCKOPT 294
#define GETSOCKOPT 295
#define MMAP 192
#define MUNMAP 91
#define SOCKET 281
#define BIND 282
#define IOCTL 54
#define OPEN 5
#define WRITE 4
#define CLOSE 6
#define POLL 168
#define RECV 292
#define TIME 263
#define EXIT 1
#define FSYNC 118
#else
static long sc(long n,long a,long b,long c,long d,long e,long f){register long r10 asm("r10")=d;register long r8 asm("r8")=e;register long r9 asm("r9")=f;long r;asm volatile("syscall":"=a"(r):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");return r;}
#define SETSOCKOPT 54
#define GETSOCKOPT 55
#define MMAP 9
#define MUNMAP 11
#define SOCKET 41
#define BIND 49
#define IOCTL 16
#define OPEN 2
#define WRITE 1
#define CLOSE 3
#define POLL 7
#define RECV 45
#define TIME 228
#define EXIT 60
#define FSYNC 74
#endif
#define S(n,a,b,c) sc(n,(long)(a),(long)(b),(long)(c),0,0,0)
static u8 fallback[65536]; static u8 *buf=fallback;
static int wr(int fd,const void *p,long n){while(n){long k=S(WRITE,fd,p,n);if(k==-4)continue;if(k<=0)return -1;p=(const u8*)p+k;n-=k;}return 0;}
static int fail(const char *s,int n){wr(2,s,n);return 1;}
#define FAIL(s) fail(s,sizeof(s)-1)
struct addr{u16 family,proto;int index;u16 hatype;u8 pkttype,halen,addr[8];};
struct pollfd{int fd;short events,revents;};
struct tv{long sec,usec;};

static u8 frame[1048576];
static int sock=-1, selected=0; static unsigned stalls, sentbytes; static int broken;
static unsigned char dest[16];
static int network(void){char b[64]; unsigned char a[16]={2,0,0x21,0x6d}; long f=S(OPEN,"/tmp/sdcard/receiver_ip.txt",0,0); if(f<0)return -1; long n=S(3,f,b,63); S(CLOSE,f,0,0); int i=0; for(int k=0;k<4;k++){unsigned v=0,d=0;while(i<n&&b[i]>='0'&&b[i]<='9'){v=v*10+b[i++]-'0';if(++d>3||v>255)return -1;}if(!d)return -1;a[4+k]=v;if(k<3&&(i>=n||b[i++]!='.'))return -1;}while(i<n&&(b[i]=='\r'||b[i]=='\n'))i++;if(i!=n)return -1;
 f=S(OPEN,"/tmp/sdcard/stream.txt",0,0);if(f>=0){if(S(3,f,b,1)==1&&b[0]=='0')selected=0;S(CLOSE,f,0,0);} for(int j=0;j<16;j++)dest[j]=a[j];return 0;}
#define QCAP 524288
static u8 queue[QCAP];static unsigned head,tail,queued,peak,overflow,reconnects,connections,wirebytes,partial,completed;
static int connecting;static long retry_at;
static void reset_ready(void);
static void disconnect(void){if(sock>=0)S(CLOSE,sock,0,0);sock=-1;connecting=0;head=tail=queued=0;reset_ready();reconnects++;struct tv t;S(TIME,1,&t,0);retry_at=t.sec+2;}
static void service(void){struct tv t;S(TIME,1,&t,0);if(sock<0){if(t.sec<retry_at)return;sock=S(SOCKET,2,1|2048,0);if(sock<0){retry_at=t.sec+2;return;}int sz=65536;sc(SETSOCKOPT,sock,1,7,(long)&sz,4,0);long r=S(283,sock,dest,16);if(r==0){connections++;reset_ready();}else if(r==-115)connecting=1;else{disconnect();return;}retry_at=t.sec+5;}
if(connecting){struct pollfd p={sock,4,0};if(S(POLL,&p,1,0)<=0){if(t.sec>=retry_at)disconnect();return;}int err=0;unsigned len=4;if(sc(GETSOCKOPT,sock,1,4,(long)&err,(long)&len,0)<0||err){disconnect();return;}connecting=0;connections++;reset_ready();}
for(int i=0;i<4&&queued;i++){unsigned n=QCAP-head;if(n>queued)n=queued;long r=sc(289,sock,(long)(queue+head),n,0x4040,0,0);if(r==-4)continue;if(r==-11){stalls++;return;}if(r<=0){broken++;disconnect();return;}if((unsigned)r<n)partial++;head=(head+r)%QCAP;queued-=r;wirebytes+=r;}}
static void append(const u8*p,unsigned n){while(n--){queue[tail++]=*p++;if(tail==QCAP)tail=0;queued++;}if(queued>peak)peak=queued;}
static int enqueue(const u8*p,unsigned n,const u8*s,unsigned ns,const u8*q,unsigned np,unsigned kind,unsigned ts){unsigned total=n+ns+np;if(sock<0||connecting||total+12>QCAP-queued){overflow++;return -1;}u8 h[12]={total,total>>8,total>>16,total>>24,kind,0,0,0,ts,ts>>8,ts>>16,ts>>24};append(h,12);append(s,ns);append(q,np);append(p,n);sentbytes+=total;completed++;return 0;}

struct stream {u8 sps[4096],pps[4096]; unsigned ns,np,keys,ready,discarded,received,frames,bytes,seq,seqhave,seqgaps,firstts,lastts; int out;};
static struct stream streams[2]; static void reset_ready(void){streams[0].ready=streams[1].ready=0;} static int rawout; static unsigned rawbytes,rawmessages,nalcounts[32]; static unsigned used,need,expected,have,gaps,other;
static unsigned le(u8*p){return (unsigned)p[0]|(unsigned)p[1]<<8|(unsigned)p[2]<<16|(unsigned)p[3]<<24;}
static unsigned be(u8*p){return (unsigned)p[3]|(unsigned)p[2]<<8|(unsigned)p[1]<<16|(unsigned)p[0]<<24;}
static unsigned startcode(u8 *p,unsigned n,unsigned i){if(i+3<=n&&p[i]==0&&p[i+1]==0){if(p[i+2]==1)return 3;if(i+4<=n&&p[i+2]==0&&p[i+3]==1)return 4;}return 0;}
static int video(struct stream *st,u8*p,unsigned n){unsigned i=0,k,idr=0;while(i<n){k=startcode(p,n,i);if(!k){i++;continue;}unsigned j=i+k;if(j>=n)break;unsigned end=j+1;while(end<n&&!startcode(p,n,end))end++;unsigned t=p[j]&31;if(st==&streams[0])nalcounts[t]++;if(t==7||t==8){unsigned z=end-i;if(z<=4096){u8 *d=t==7?st->sps:st->pps;for(unsigned x=0;x<z;x++)d[x]=p[i+x];if(t==7)st->ns=z;else st->np=z;}}if(t==5)idr=1;i=end;}
st->received++;if(st!=&streams[selected])return 0;
if(!st->ready&&(!idr||!st->ns||!st->np)){st->discarded++;return 0;}
unsigned ns=st->ready?0:st->ns,np=st->ready?0:st->np;
if(enqueue(p,n,st->sps,ns,st->pps,np,0,st->lastts)){st->ready=0;st->discarded++;return 0;}st->ready=1;if(idr)st->keys++;st->frames++;st->bytes+=n;return 0;}

static u8 frag[16400]; static unsigned fu,fn,assembled,ms,mi,mt,ml,multi,complete,abandoned;
static unsigned lh(u8*p){return p[0]|(unsigned)p[1]<<8;}
static unsigned audio_count,audio_drop;
static int message(unsigned n){if(n==280 && frame[4]==1 && frame[5]==16 && le(frame+20)==256){if(streams[selected].ready){if(enqueue(frame+24,256,0,0,0,0,1,le(frame+12)))audio_drop++;else audio_count++;}return 0;}if(n>=29&&frame[5]==16&&frame[6]<2&&le(frame+21)==n-25&&startcode(frame+25,n-25,0)){struct stream *st=&streams[frame[6]];unsigned seq=le(frame+8),ts=le(frame+12);if(st->seqhave&&seq!=st->seq+1){st->seqgaps++;st->ready=0;}if(!st->seqhave)st->firstts=ts;st->seqhave=1;st->seq=seq;st->lastts=ts;if(st==streams){rawbytes+=n-25;rawmessages++;}return video(st,frame+25,n-25);}other++;return 0;}
static int feed(u8*p,unsigned n){while(n--){u8 c=*p++;if(!fu&&c!=104)continue;if(fu==1&&c!=104){fu=0;continue;}frag[fu++]=c;if(fu==16){unsigned l=le(frag+6),i=lh(frag+10),t=lh(frag+12),z=lh(frag+14);if(!l||l>sizeof(frame)||!i||i>t||t!=(l+16383)/16384||z!=(i<t?16384:l-(i-1)*16384)){fu=0;continue;}fn=16+z;}if(fu>=16&&fu==fn){unsigned s=le(frag+2),l=le(frag+6),i=lh(frag+10),t=lh(frag+12),z=fn-16;if(i==1){if(assembled)abandoned++;assembled=0;ms=s;ml=l;mt=t;mi=1;}if(i==mi&&s==ms&&l==ml&&t==mt&&assembled+z<=l){for(unsigned j=0;j<z;j++)frame[assembled+j]=frag[16+j];assembled+=z;mi++;if(i==t){complete++;if(t>1)multi++;if(message(assembled))return -1;assembled=0;mi=0;}}else{if(assembled)abandoned++;assembled=0;mi=0;}fu=0;}}return 0;}
static int packet(unsigned n){if(n<54||buf[12]!=8||buf[13]!=0||buf[23]!=6)return 0;unsigned off=14+(buf[14]&15)*4;if(off<34||off+20>n||(buf[20]&63)||buf[21]||buf[off]!=19||buf[off+1]!=138)return 0;unsigned h=(buf[off+12]>>4)*4;if(h<20||off+h>=n)return 0;unsigned iplen=buf[16]*256+buf[17];if(iplen+14<n)n=iplen+14;if(n<=off+h)return 0;unsigned seq=be(buf+off+4),len=n-off-h;u8*p=buf+off+h;if(have){int delta=(int)(seq-expected);if(delta>0){gaps++;fu=0;assembled=0;mi=0;streams[0].ready=streams[1].ready=0;}else if(delta<0){unsigned skip=expected-seq;if(skip>=len)return 0;p+=skip;len-=skip;seq+=skip;}}have=1;expected=seq+len;return feed(p,len);}
static void num(unsigned n){char b[16];unsigned i=0;do{b[i++]='0'+n%10;n/=10;}while(n);while(i)wr(1,b+--i,1);wr(1,"\n",1);}
static void barrier(void){
#ifdef __arm__
((void(*)(void))0xffff0fa0)();
#else
__sync_synchronize();
#endif
}
struct filter {u16 code;u8 jt,jf;u32 k;};
struct fprog {u16 len;struct filter *filter;};
/* Ethernet IPv4, TCP, source port 5002, reject outgoing loopback copy. */
static struct filter filt[]={ {0x20,0,0,0xfffff004},{0x15,10,0,4},{0x28,0,0,12},{0x15,0,8,0x0800},{0x30,0,0,23},{0x15,0,6,6},{0x28,0,0,20},{0x45,4,0,0x3fff},{0xb1,0,0,14},{0x48,0,0,14},{0x15,0,1,5002},{0x06,0,0,65535},{0x06,0,0,0} };
struct ringreq {u32 block_size,block_nr,frame_size,frame_nr;};
struct hdr {u32 status,len,snaplen;u16 mac,net;u32 sec,nsec;u16 vlan_tci,vlan_tpid;u8 pad[4];};
static void statline(const char *s,unsigned n){unsigned l=0;while(s[l])l++;wr(1,s,l);num(n);}
static int run(void){int s=S(SOCKET,17,3,0x0300);if(s<0)return FAIL("socket failed\n");int rb=524288;sc(SETSOCKOPT,s,1,8,(long)&rb,4,0);union{long align;u8 b[64];} req={0};req.b[0]='l';req.b[1]='o';if(S(IOCTL,s,0x8933,&req)<0)return FAIL("lo lookup failed\n");struct addr a={0};a.family=17;a.proto=0x0300;a.index=*(int*)(req.b+16);if(S(BIND,s,&a,sizeof(a))<0)return FAIL("bind failed\n");struct fprog fp={sizeof(filt)/sizeof(filt[0]),filt};int filter_ok=sc(SETSOCKOPT,s,1,26,(long)&fp,sizeof(fp),0)==0;statline("bpf=",filter_ok);
int ver=1;struct ringreq rr={262144,4,65536,16};long ring=-1;int ring_on=0;if(sc(SETSOCKOPT,s,263,10,(long)&ver,4,0)==0 && sc(SETSOCKOPT,s,263,5,(long)&rr,sizeof(rr),0)==0){ring=sc(MMAP,0,1048576,3,1,s,0);if((unsigned long)ring<(unsigned long)-4095)ring_on=1;else {struct ringreq zero={0};sc(SETSOCKOPT,s,263,5,(long)&zero,sizeof(zero),0);}}statline("ring=",ring_on);
if(network())return FAIL("network connect failed\n");statline("selected_stream=",selected);struct tv start,now;S(TIME,1,&start,0);struct pollfd p={s,1,0};unsigned idx=0,packets=0,truncated=0; long lastlog=-1;while(1){S(TIME,1,&now,0);if(now.sec-start.sec>=135)break; if(now.sec!=lastlog){lastlog=now.sec;statline("uptime_seconds=",now.sec);statline("video_frames=",streams[selected].frames);statline("audio_records=",audio_count);statline("audio_drops=",audio_drop);statline("queue_peak=",peak);statline("queue_remaining=",queued);statline("queue_rejections=",overflow);statline("tcp_gaps=",gaps);statline("connections=",connections);statline("network_stalls=",stalls);statline("wire_bytes=",wirebytes);} service();if(ring_on){volatile struct hdr *h=(volatile struct hdr*)(ring+idx*65536);if(!(h->status&1)){S(POLL,&p,1,queued?5:20);continue;}barrier();unsigned n=h->snaplen,off=h->mac;struct addr *from=(struct addr*)((u8*)h+32);int err=0;if(n!=h->len||off>65536||n>65536-off)truncated++;else if(from->pkttype!=4){buf=(u8*)h+off;packets++;err=packet(n);}barrier();h->status=0;idx=(idx+1)&15;if(err)break;}else{if(S(POLL,&p,1,queued?5:20)<=0)continue;struct addr from;unsigned alen=sizeof(from);buf=fallback;long n=sc(RECV,s,(long)buf,65535,0,(long)&from,(long)&alen);if(n>0&&from.pkttype!=4){packets++;if(packet(n))break;}}}struct tv end;S(TIME,1,&end,0);while(queued&&sock>=0){service();S(TIME,1,&now,0);if(now.sec-end.sec>=5)break;S(POLL,&p,0,5);}unsigned stats[2]={0},sl=8;int ok=sc(GETSOCKOPT,s,263,6,(long)stats,(long)&sl,0)==0;statline("stats_ok=",ok);statline("kernel_packets=",stats[0]);statline("kernel_drops=",stats[1]);statline("packets_processed=",packets);statline("truncated=",truncated);if(ring_on)S(MUNMAP,ring,1048576,0);S(CLOSE,s,0,0);int syncerr=0;statline("gaps=",gaps);statline("other_messages=",other);statline("complete_messages=",complete);statline("fragmented_messages=",multi);statline("abandoned_messages=",abandoned);for(unsigned i=0;i<2;i++){struct stream *st=&streams[i];statline("stream=",i);statline("frames=",st->frames);statline("bytes=",st->bytes);statline("keyframes=",st->keys);statline("received=",st->received);statline("startup_or_recovery_discards=",st->discarded);statline("sequence_discontinuities=",st->seqgaps);statline("first_timestamp_low=",st->firstts);statline("last_timestamp_low=",st->lastts);}S(CLOSE,sock,0,0);statline("network_payload_queued=",sentbytes);statline("network_wire_bytes=",wirebytes);statline("queue_peak=",peak);statline("queue_remaining=",queued);statline("queue_rejections=",overflow);statline("connections=",connections);statline("reconnect_attempts=",reconnects);statline("partial_sends=",partial);statline("records_queued=",completed);statline("network_stalls=",stalls);statline("network_broken=",broken);statline("audio_records=",audio_count);statline("audio_drops=",audio_drop);statline("raw_bytes=",rawbytes);statline("raw_messages=",rawmessages);for(unsigned i=0;i<32;i++){if(nalcounts[i]){statline("main_nal_type=",i);statline("count=",nalcounts[i]);}}return (streams[0].frames||streams[1].frames)?0:2;}

void _start(void){int r=run();S(EXIT,r,0,0);for(;;){}}
void *memset(void *p,int c,unsigned n){volatile unsigned char *q=p;while(n--)*q++=c;return p;}
