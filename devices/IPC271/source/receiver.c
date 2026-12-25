typedef unsigned char u8;
static long sc(long n,long a,long b,long c,long d,long e,long f){register long r7 asm("r7")=n;register long r0 asm("r0")=a;register long r1 asm("r1")=b;register long r2 asm("r2")=c;register long r3 asm("r3")=d;register long r4 asm("r4")=e;register long r5 asm("r5")=f;asm volatile("svc 0":"+r"(r0):"r"(r7),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory");return r0;}
#define S(n,a,b,c) sc(n,(long)(a),(long)(b),(long)(c),0,0,0)
#define LOG(s) S(4,1,s,sizeof(s)-1)
static u8 packet[360], data[320], peer[16];
static const u8 local[16]={2,0,0x13,0x8a,127,0,0,1};
static const u8 listenaddr[16]={2,0,0x21,0x6d}; /* 8557 */
static void le(int off,unsigned v){for(int i=0;i<4;i++)packet[off+i]=v>>(8*i);}
static int sleeping(void){long f=S(5,"/tmp/sleep_flag",0,0);if(f<0)return 0;S(6,f,0,0);return 1;}
static int now(void){long t[2];S(263,1,t,0);return t[0];}
static int run(void){long fd=S(281,2,2,0), out=S(281,2,2,0);if(fd<0||out<0)return 1;if(S(282,fd,listenaddr,16)<0)return 2;packet[0]=packet[1]=0x68;le(6,344);packet[10]=packet[12]=1;le(14,344);packet[20]=1;packet[21]=16;le(36,320);LOG("V20 listening UDP 8557\n");unsigned seq=0;int start=now();while(now()-start<135&&!sleeping()){int len=16;long n=sc(292,fd,(long)data,320,0x60,(long)peer,(long)&len);if(n==320&&len==16&&peer[4]==192&&peer[5]==168&&peer[6]==168&&peer[7]==60){le(24,seq++);for(int j=0;j<320;j++)packet[40+j]=data[j];if(sc(290,out,(long)packet,360,0,(long)local,16)!=360)return 3;LOG("forwarded\n");}long ts[2]={0,5000000};S(162,ts,0,0);}S(6,fd,0,0);S(6,out,0,0);LOG("V20 stopped\n");return 0;}
void _start(void){S(1,run(),0,0);for(;;){}}
