/* ARM Linux EABI, read-only 32-byte process memory probe. */
static int sc(int n,int a,int b,int c){register int r7 asm("r7")=n;register int r0 asm("r0")=a;register int r1 asm("r1")=b;register int r2 asm("r2")=c;asm volatile("svc 0":"+r"(r0):"r"(r7),"r"(r1),"r"(r2):"memory");return r0;}
void run(int *sp){int rc=1;unsigned char b[32];if(sp[0]==2){int fd=sc(5,sp[2],0,0);if(fd>=0){if(sc(19,fd,0x2bdc08,0)==0x2bdc08 && sc(3,fd,(int)b,32)==32 && sc(4,1,(int)b,32)==32)rc=0;sc(6,fd,0,0);}}sc(1,rc,0,0);for(;;);}
__attribute__((naked)) void _start(void){asm volatile("mov r0, sp\nb run");}
