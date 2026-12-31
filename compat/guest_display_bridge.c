/* Isolated guest software framebuffer bridge, prototype for Droidmony DMsg ABI.
 * Protocol layouts correspond to NarYuki/Droidmony b7e88d8 protocol/disp.h (AGPL-3.0).
 * Supports actual allocated buffers, full-screen opaque RGBA/RGBX frames and vsync; rejects unsupported operations.
 * Does not emulate a physical Adreno/Mali device or claim HarmonyOS rendering.
 */
#define _GNU_SOURCE
#include <stdint.h>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <errno.h>
#include <stddef.h>
#include <time.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <signal.h>
#include <linux/fb.h>
#include <sys/syscall.h>
#define LIMIT (64u*1024*1024)
#define MAX_TOTAL (128u*1024*1024)
#define MAX_BUF 32
#define MAX_CLIENT 8
#define D_HEAD 56
#define MAX_LAYER 12
enum {D_ALLOC=1,D_FREE,D_DISPLAY,D_SHOW,D_HELLO,D_VSYNC,D_DONE,D_AUDIO,D_VIDEO,D_POWER,D_CAMERA,D_MIC,D_PLAIN,D_VIBRATOR,D_LIGHT,D_SENSOR,D_WIFI};
struct Layer { uint64_t ino; int32_t dst[4],crop[4];float alpha;uint32_t fmt,flags,color;int32_t fence;float over; };
struct Message {uint32_t type,n;uint64_t seq;int32_t w,h,hz,dpi;uint32_t fmt,stride;uint64_t usage,size;struct Layer l[MAX_LAYER];};
_Static_assert(offsetof(struct Message,l)==D_HEAD && sizeof(struct Layer)==64,"DMsg ABI");
struct Buffer {int fd;uint64_t ino,size;uint32_t w,h,stride,fmt;};
struct Sink {int fd;uint8_t*map;uint64_t length;struct fb_var_screeninfo v;struct fb_fix_screeninfo f;};
static uint64_t total;static struct Buffer bufs[MAX_BUF];static unsigned light=255,log_alloc,log_submit,log_present;static uint64_t metric_start,metric_ns;static unsigned metric_frames;
static uint64_t now_ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000ull+(uint64_t)t.tv_nsec;}
static socklen_t addr(struct sockaddr_un*a,uint64_t magic){memset(a,0,sizeof(*a));a->sun_family=AF_UNIX;char t[sizeof a->sun_path];int written=snprintf(t,sizeof t,"m%08x/dev/unix/socket/mshdisp",(unsigned)(magic>>32));if(written<0||(size_t)written>=sizeof t||(size_t)written>=sizeof a->sun_path)return 0;size_t n=(size_t)written;memcpy(a->sun_path+1,t,n);return (socklen_t)(offsetof(struct sockaddr_un,sun_path)+1+n);}
static int send_msg(int s,struct Message*m,size_t n,int fd){struct iovec io={m,n};char ctrl[CMSG_SPACE(sizeof(int))];struct msghdr h={0};h.msg_iov=&io;h.msg_iovlen=1;if(fd>=0){memset(ctrl,0,sizeof ctrl);h.msg_control=ctrl;h.msg_controllen=sizeof ctrl;struct cmsghdr*c=CMSG_FIRSTHDR(&h);c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(sizeof fd);memcpy(CMSG_DATA(c),&fd,sizeof fd);}return sendmsg(s,&h,MSG_NOSIGNAL)==(ssize_t)n?0:-1;}
static int recv_msg(int s,struct Message*m,int*fds,int*nf){struct iovec io={m,sizeof(*m)};char ctrl[CMSG_SPACE(sizeof(int)*13)];struct msghdr h={0};h.msg_iov=&io;h.msg_iovlen=1;h.msg_control=ctrl;h.msg_controllen=sizeof ctrl;memset(m,0,sizeof *m);*nf=0;ssize_t n=recvmsg(s,&h,MSG_CMSG_CLOEXEC);if(n<=0)return -1;for(struct cmsghdr*c=CMSG_FIRSTHDR(&h);c;c=CMSG_NXTHDR(&h,c))if(c->cmsg_level==SOL_SOCKET&&c->cmsg_type==SCM_RIGHTS&&c->cmsg_len>=CMSG_LEN(0)){size_t z=(c->cmsg_len-CMSG_LEN(0))/sizeof(int);if(z>13u-(unsigned)*nf)z=13u-(unsigned)*nf;memcpy(fds+*nf,CMSG_DATA(c),z*sizeof(int));*nf+=(int)z;}if((h.msg_flags&(MSG_TRUNC|MSG_CTRUNC))||n<D_HEAD)return -1;return (int)n;}
static void drop(struct Buffer*b){if(b->fd>=0){close(b->fd);total-=b->size;b->fd=-1;}}
static struct Buffer*find(uint64_t i){for(int n=0;n<MAX_BUF;n++)if(bufs[n].fd>=0&&bufs[n].ino==i)return &bufs[n];return NULL;}
static int alloc_buf(struct Message*m,int persistent){uint64_t n=m->size;if(!n||n>LIMIT)return -1;if(persistent){if(m->w<=0||m->h<=0||m->w>4096||m->h>4096||(m->fmt!=11&&m->fmt!=12)||m->stride<(uint32_t)m->w*4||n<(uint64_t)m->stride*(uint32_t)m->h)return -1;n=((n+4095)&~4095ull)+8192;if(n>LIMIT||total+n>MAX_TOTAL)return -1;}int fd=(int)syscall(SYS_memfd_create,"winmony-frame",1);if(fd<0||ftruncate(fd,(off_t)n)){if(fd>=0)close(fd);return -1;}if(!persistent)return fd;struct stat st;if(fstat(fd,&st)){close(fd);return -1;}for(int i=0;i<MAX_BUF;i++)if(bufs[i].fd<0){bufs[i]=(struct Buffer){fd,st.st_ino,n,(uint32_t)m->w,(uint32_t)m->h,m->stride,m->fmt};total+=n;m->seq=st.st_ino;return fd;}close(fd);return -1;}
static int sink_open(struct Sink*s,const char*file){memset(s,0,sizeof *s);s->fd=open(file,O_RDWR|O_CLOEXEC);if(s->fd<0||ioctl(s->fd,FBIOGET_VSCREENINFO,&s->v)||ioctl(s->fd,FBIOGET_FSCREENINFO,&s->f))return -1;if(s->v.bits_per_pixel!=32||s->v.xres==0||s->v.yres==0||s->v.xres>4096||s->v.yres>4096||(uint64_t)s->v.xoffset+s->v.xres>s->v.xres_virtual||(uint64_t)s->v.yoffset+s->v.yres>s->v.yres_virtual||s->f.line_length<((uint64_t)s->v.xoffset+s->v.xres)*4||s->v.red.length!=8||s->v.green.length!=8||s->v.blue.length!=8||s->v.red.offset>24||s->v.green.offset>24||s->v.blue.offset>24)return -1;s->length=(uint64_t)s->f.line_length*s->v.yres_virtual;if(!s->length||s->length>LIMIT||s->length>s->f.smem_len)return -1;s->map=mmap(NULL,(size_t)s->length,PROT_READ|PROT_WRITE,MAP_SHARED,s->fd,0);return s->map==MAP_FAILED?-1:0;}
static int present(struct Sink*s,struct Message*m,int*fds,int nf){if(m->n!=1)return -2;struct Layer*l=&m->l[0];struct Buffer*b=find(l->ino);if(!b)return -3;if(l->fmt!=b->fmt||!(l->alpha>=0.99f&&l->alpha<=1.0f)||(l->flags&13)!=0)return -4;/* Plain colors or rotation are not implemented. */
 int dx=l->dst[0],dy=l->dst[1],dw=l->dst[2],dh=l->dst[3],sx=l->crop[0],sy=l->crop[1],sw=l->crop[2],sh=l->crop[3];if(dx!=0||dy!=0||dw!=(int)s->v.xres||dh!=(int)s->v.yres||sx<0||sy<0||sw<=0||sh<=0||(uint64_t)sx+sw>b->w||(uint64_t)sy+sh>b->h)return -5;if(l->fence>=nf||l->fence<-1)return -6;for(int i=0;i<nf;i++){struct pollfd p={fds[i],POLLIN,0};if(poll(&p,1,1000)!=1||!(p.revents&POLLIN)||(p.revents&(POLLERR|POLLNVAL)))return -6;}
 uint8_t*src=mmap(NULL,b->size,PROT_READ,MAP_SHARED,b->fd,0);if(src==MAP_FAILED)return -7;if(log_present<8){fprintf(stdout,"WINMONY_DISPLAY_BUFFER_IMPORTED %ux%u fmt=%u stride=%u fences=%d\n",b->w,b->h,b->fmt,b->stride,nf);fflush(stdout);}for(int y=0;y<dh;y++){uint32_t*out=(uint32_t*)(s->map+(uint64_t)(y+s->v.yoffset)*s->f.line_length+s->v.xoffset*4);const uint8_t*row=src+(uint64_t)(sy+(uint64_t)y*sh/dh)*b->stride;if(light==255&&sw==dw&&sh==dh&&sx==0&&sy==0&&s->v.green.offset==8){if(s->v.red.offset==0&&s->v.blue.offset==16){memcpy(out,row,(size_t)dw*4);continue;}if(s->v.red.offset==16&&s->v.blue.offset==0){int x=0;
#if defined(__aarch64__)
 uint8x16_t zero=vdupq_n_u8(0);for(;x+16<=dw;x+=16){uint8x16x4_t rgba=vld4q_u8(row+4*x);uint8x16x4_t bgra={{rgba.val[2],rgba.val[1],rgba.val[0],zero}};vst4q_u8((uint8_t*)out+4*x,bgra);}
#endif
 for(;x<dw;x++){uint32_t pixel;memcpy(&pixel,row+4*x,4);out[x]=__builtin_bswap32(pixel)>>8;}continue;}}
 for(int x=0;x<dw;x++){const uint8_t*q=row+4*(sx+(uint64_t)x*sw/dw);out[x]=((uint32_t)(q[0]*light/255)<<s->v.red.offset)|((uint32_t)(q[1]*light/255)<<s->v.green.offset)|((uint32_t)(q[2]*light/255)<<s->v.blue.offset);}}
 __sync_synchronize();munmap(src,b->size);return 0;}
// VSYNC is a time sample. A slow consumer must not stall allocation or DONE.
static int send_tick(int fd, uint64_t timestamp) {
    struct Message tick = { .type = D_VSYNC, .seq = timestamp };
    ssize_t n = send(fd, &tick, D_HEAD, MSG_NOSIGNAL | MSG_DONTWAIT);
    if (n == D_HEAD) return 0;
    if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return 1;
    return -1;
}

static int test_tick_pressure(void) {
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return 1;
    int result = 1;
    for (unsigned i = 0; i < 65536; ++i) {
        int sent = send_tick(pair[0], i);
        if (sent < 0) break;
        if (!sent) continue;
        struct Message m;
        while (recv(pair[1], &m, D_HEAD, MSG_DONTWAIT) == D_HEAD) {}
        if (!send_tick(pair[0], 777) &&
            recv(pair[1], &m, D_HEAD, MSG_DONTWAIT) == D_HEAD &&
            m.type == D_VSYNC && m.seq == 777) result = 0;
        break;
    }
    close(pair[0]);
    close(pair[1]);
    if (!result) puts("WINMONY_VSYNC_BACKPRESSURE_PASS");
    return result;
}

static int server(uint64_t magic,const char*device){for(int i=0;i<MAX_BUF;i++)bufs[i].fd=-1;struct Sink fb;if(sink_open(&fb,device)){perror("framebuffer");return 2;}int listener=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0);struct sockaddr_un a;socklen_t n=addr(&a,magic);if(listener<0||bind(listener,(struct sockaddr*)&a,n)||listen(listener,MAX_CLIENT)){perror("display socket");return 2;}struct pollfd p[MAX_CLIENT+1];p[0]=(struct pollfd){listener,POLLIN,0};for(int i=1;i<=MAX_CLIENT;i++)p[i]=(struct pollfd){-1,POLLIN,0};int comp=-1,off=0;const uint64_t period=16666667ull;uint64_t tick=now_ns()+period;fprintf(stdout,"WINMONY_DISPLAY_BRIDGE_LISTEN %ux%u\n",fb.v.xres,fb.v.yres);fflush(stdout);
 for(;;){
 uint64_t before=now_ns();
 int wait_ms=comp<0||off ? -1 : before>=tick ? 0 : (int)((tick-before+999999)/1000000);
 if(poll(p,MAX_CLIENT+1,wait_ms)<0){if(errno==EINTR)continue;break;}
 if(p[0].revents&POLLIN){int s=accept4(listener,NULL,NULL,SOCK_CLOEXEC);if(s>=0){int i;for(i=1;i<=MAX_CLIENT&&p[i].fd>=0;i++){}if(i<=MAX_CLIENT)p[i]=(struct pollfd){s,POLLIN,0};else close(s);}}
 for(int i=1;i<=MAX_CLIENT;i++){int s=p[i].fd;if(s<0||!(p[i].revents&(POLLIN|POLLHUP|POLLERR)))continue;struct Message m;int fds[13],nf=0;int n=recv_msg(s,&m,fds,&nf);int rc=0;if(n<0)rc=-1;else switch(m.type){case D_ALLOC:case D_PLAIN:{int fd=alloc_buf(&m,m.type==D_ALLOC);if(log_alloc++<12){fprintf(stdout,"WINMONY_DISPLAY_ALLOC type=%u %dx%d fmt=%u stride=%u size=%llu result=%s\n",m.type,m.w,m.h,m.fmt,m.stride,(unsigned long long)m.size,fd>=0?"ok":"rejected");fflush(stdout);}rc=send_msg(s,&m,D_HEAD,fd);if(m.type==D_PLAIN&&fd>=0)close(fd);break;}case D_FREE:{struct Buffer*b=find(m.seq);if(b)drop(b);break;}case D_DISPLAY:m.type=D_HELLO;m.w=fb.v.xres;m.h=fb.v.yres;m.hz=60;m.dpi=160;rc=send_msg(s,&m,D_HEAD,-1);if(!rc){comp=s;fprintf(stdout,"WINMONY_DMSG_HELLO\n");fflush(stdout);}break;case D_SHOW:{if(log_submit++<12){fprintf(stdout,"WINMONY_DISPLAY_SUBMIT layers=%u len=%d fences=%d off=%d\n",m.n,n,nf,off);fflush(stdout);}uint64_t begin=now_ns();int failure=n<D_HEAD+(int)sizeof(struct Layer)?-8:off?-9:present(&fb,&m,fds,nf);uint64_t elapsed=now_ns()-begin;if(failure){fprintf(stderr,"WINMONY_DISPLAY_FRAME_UNSUPPORTED reason=%d fmt=%u flags=%u\n",failure,m.l[0].fmt,m.l[0].flags);rc=-1;}else{m.type=D_DONE;rc=send_msg(s,&m,D_HEAD,-1);if(!metric_start)metric_start=begin;metric_frames++;metric_ns+=elapsed;uint64_t mt=now_ns()-metric_start;if(mt>=1000000000ull){fprintf(stdout,"WINMONY_DISPLAY_METRICS frames=%u fps_x100=%llu blit_us_avg=%llu\n",metric_frames,(unsigned long long)((uint64_t)metric_frames*100000000000ull/mt),(unsigned long long)(metric_ns/metric_frames/1000));fflush(stdout);metric_start=now_ns();metric_frames=0;metric_ns=0;}if(log_present++<8){fprintf(stdout,"WINMONY_DISPLAY_FRAME_PRESENTED\n");fflush(stdout);}}break;}case D_POWER:off=(m.n!=0);fprintf(stdout,"WINMONY_DISPLAY_POWER off=%d\n",off);fflush(stdout);break;case D_LIGHT:light=m.n>255?255:m.n;fprintf(stdout,"WINMONY_DISPLAY_LIGHT %u\n",light);fflush(stdout);break;default:fprintf(stderr,"WINMONY_DISPLAY_UNHANDLED type=%u\n",m.type);rc=-1;break;}
 for(int j=0;j<nf;j++)close(fds[j]);if(rc){if(comp==s)comp=-1;close(s);p[i].fd=-1;}}
 uint64_t t=now_ns();if(comp>=0&&!off&&t>=tick){
     if(send_tick(comp,t)<0)comp=-1;
     tick+=((t-tick)/period+1)*period;
 }}
 return 0;}
static int connect_test(uint64_t magic){int s=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0);struct sockaddr_un a;socklen_t n=addr(&a,magic);for(int i=0;i<100;i++){if(!connect(s,(struct sockaddr*)&a,n))return s;usleep(10000);}close(s);return -1;}
static int self_test(void){uint64_t magic=0x7fe0cafe00000000ull;struct sockaddr_un check;const char expected[]="m7fe0cafe/dev/unix/socket/mshdisp";socklen_t checklen=addr(&check,magic);if(checklen!=offsetof(struct sockaddr_un,sun_path)+sizeof expected||check.sun_path[0]!=0||memcmp(check.sun_path+1,expected,sizeof expected-1)){fprintf(stderr,"WINMONY_ADDRESS_ABI_FAIL\n");return 2;}puts("WINMONY_ADDRESS_ABI_OK");fflush(stdout);pid_t child=fork();if(child<0)return 2;if(!child)_exit(server(magic,"/dev/fb0"));int fd=connect_test(magic),rc=2;int fs[13],nf=0;struct Message m={0};if(fd<0)goto done;m.type=D_DISPLAY;if(send_msg(fd,&m,D_HEAD,-1)||recv_msg(fd,&m,fs,&nf)<0||m.type!=D_HELLO)goto done;int w=m.w,h=m.h;m=(struct Message){0};m.type=D_ALLOC;m.w=w;m.h=h;m.fmt=12;m.stride=(uint32_t)w*4;m.size=(uint64_t)m.stride*h;if(send_msg(fd,&m,D_HEAD,-1))goto done;do{if(recv_msg(fd,&m,fs,&nf)<0)goto done;}while(m.type==D_VSYNC);if(nf!=1||m.type!=D_ALLOC)goto done;uint8_t*b=mmap(NULL,m.size,PROT_READ|PROT_WRITE,MAP_SHARED,fs[0],0);if(b==MAP_FAILED)goto done;for(uint64_t i=0;i<m.size;i+=4){b[i]=0x33;b[i+1]=0x66;b[i+2]=0x99;b[i+3]=0xff;}munmap(b,m.size);close(fs[0]);struct Message frame={0};frame.type=D_SHOW;frame.n=1;frame.seq=42;frame.l[0].ino=m.seq;frame.l[0].dst[2]=frame.l[0].crop[2]=w;frame.l[0].dst[3]=frame.l[0].crop[3]=h;frame.l[0].alpha=1;frame.l[0].fmt=12;frame.l[0].flags=2;frame.l[0].fence=-1;if(send_msg(fd,&frame,D_HEAD+sizeof(struct Layer),-1))goto done;for(int i=0;i<100;i++){if(recv_msg(fd,&m,fs,&nf)<0)break;for(int j=0;j<nf;j++)close(fs[j]);if(m.type==D_DONE&&m.seq==42){printf("WINMONY_DISPLAY_PROTOCOL_SELFTEST_OK %dx%d\n",w,h);rc=0;break;}}
 done:if(fd>=0)close(fd);kill(child,SIGTERM);waitpid(child,NULL,0);return rc;}
int main(int argc,char**argv){if(argc==2&&!strcmp(argv[1],"--self-test"))return test_tick_pressure() || self_test();if(argc!=3){fprintf(stderr,"usage: guest-display-bridge <guest-arena-file> <guest-fb-device>\n");return 2;}int f=open(argv[1],O_RDONLY|O_CLOEXEC);uint64_t magic=0;if(f<0||pread(f,&magic,8,0)!=8||!magic)return 2;close(f);return server(magic,argv[2]);}
