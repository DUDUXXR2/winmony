// Based on Droidmony b7e88d8 Firmware.library (AGPL-3.0), limited to known handled syscalls.
// AArch64 guest-only diagnostic optimizer. Unrecognized sites and clone keep the existing signal path.
using u8=unsigned char;using u32=unsigned int;using u64=unsigned long long;using i64=long long;
static i64 call(u64 n,u64 a=0,u64 b=0,u64 c=0,u64 d=0,u64 e=0,u64 f=0){register u64 x0 asm("x0")=a;register u64 x1 asm("x1")=b;register u64 x2 asm("x2")=c;register u64 x3 asm("x3")=d;register u64 x4 asm("x4")=e;register u64 x5 asm("x5")=f;register u64 x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5):"memory","cc");return (i64)x0;}
static u32 get32(const u8*p){return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
static u64 get64(const u8*p){return (u64)get32(p)|((u64)get32(p+4)<<32);} static void put32(u8*p,u32 x){for(int i=0;i<4;i++)p[i]=(u8)(x>>(i*8));}static void put64(u8*p,u64 x){put32(p,(u32)x);put32(p+4,(u32)(x>>32));}
static bool bound(u64 at,u64 size,u64 n){return at<=n&&size<=n-at;} static void log(const char*s){u64 n=0;while(s[n])n++;call(64,1,(u64)s,n);} static void num(u64 x){char b[24];int i=0;do{b[i++]=(char)('0'+x%10);x/=10;}while(x);while(i)call(64,1,(u64)&b[--i],1);}
#include "calls.h"
static bool handled(u32 nr){switch(nr){
#define C(N) case N:return true;
CALLS(C)
#undef C
 default:return false;}}
static bool writefile(const char*path,const u8*d,u64 size){i64 fd=call(56,(u64)-100,(u64)path,0xC1,0755);if(fd<0)return false;u64 at=0;while(at<size){i64 n=call(64,fd,(u64)(d+at),size-at);if(n<=0){call(57,fd);return false;}at+=(u64)n;}call(57,fd);return true;}
static bool delta(u64 a,u64 b,i64&d){d=(i64)a-(i64)b;return !(d&3)&&d>=-(1ll<<27)&&d<(1ll<<27);}static u32 jump(u32 op,i64 d){return op|((u32)(d>>2)&0x3ffffff);}
extern "C" int stub_main(u64 argc,const char**argv){if(argc!=4)return 2;const u64 rtentry=0x2000010000ull; i64 fd=call(56,(u64)-100,(u64)argv[1],0,0);if(fd<0)return 3;i64 l=call(62,fd,0,2);if(l<64||l>64*1024*1024)return 4;u64 len=(u64)l;i64 mem=call(222,0,len,3,2,fd,0);call(57,fd);if(mem<0)return 5;u8*d=(u8*)mem;if(get32(d)!=0x464c457f||d[4]!=2||d[5]!=1||d[18]!=183||d[19]!=0)return 6;u64 ph=get64(d+32);u32 count=d[56]|(d[57]<<8);if(!count||count>128||(d[54]|d[55]<<8)!=56||!bound(ph,56ul*count,len))return 7;u64 end=0;for(u32 k=0;k<count;k++){u8*p=d+ph+56ul*k;u64 va=get64(p+16),ms=get64(p+40),o=get64(p+8),fs=get64(p+32);if(get32(p)==1){if(!bound(o,fs,len)||fs>ms||va+ms<va||va+ms>1ull<<32)return 8;if(va+ms>end)end=va+ms;}}end=(end+4095)&~4095ull;
 constexpr u64 cap=8*1024*1024;i64 stmem=call(222,0,cap,3,0x22,(u64)-1,0);if(stmem<0)return 9;u8*stub=(u8*)stmem;put64(stub,rtentry);put32(stub+8,0xa9bf47f0);put32(stub+12,0x58000010|(((-3)&0x7ffff)<<5));put32(stub+16,0xd61f0200);put32(stub+20,0xd503201f);u64 used=24,patched=0;
 for(u32 k=0;k<count;k++){u8*p=d+ph+56ul*k;if(get32(p)!=1||!(get32(p+4)&1))continue;u64 o=get64(p+8),va=get64(p+16),fs=get64(p+32);for(u64 i=0;i<fs/4;i++){u8*q=d+o+4*i;if(get32(q)!=0xd4000001)continue;int nr=-1;for(u32 j=1;j<=23&&j<=i;j++){u32 y=get32(q-4*j),m=y&0xffe0001f;if(m==0xd2800008||m==0x52800008){nr=(int)((y>>5)&0xffff);break;}u32 a=(y>>24)&0x7f;if((y&31)==8&&(a==0x2a||a==0x11||a==0x0b))break;}if(nr<0||!handled((u32)nr)||nr==220)continue;if(used+16>cap)return 10;u64 site=va+4*i,st=end+used;i64 a,b,c;if(!delta(st,site,a)||!delta(8,used+4,b)||!delta(site+4,st+12,c))return 11;put32(stub+used,0xa9bf7bfd);put32(stub+used+4,jump(0x94000000,b));put32(stub+used+8,0xa8c17bfd);put32(stub+used+12,jump(0x14000000,c));put32(q,jump(0x14000000,a));used+=16;patched++;}}
 if(!patched)return 12;if(!writefile(argv[2],d,len)||!writefile(argv[3],stub,used))return 13;log("WINMONY_STUBGEN_PATCHED=");num(patched);log("\n");return 0;}
