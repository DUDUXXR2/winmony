/* Winmony guest-only QEMU evdev bridge. Based on public Droidmony FIFO/sysfs ABI.
 * Only isolated virtio keyboard/mouse events are accepted; never reads host input.
 */
#include <linux/input.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define ROOT "/tmp/hmroot"
struct Device {int src,dst,kind;unsigned long count,dropped;};
static int mkdirs(const char*p){char b[512];if(strlen(p)>=sizeof b||strncmp(p,ROOT "/",strlen(ROOT)+1))return -1;strcpy(b,p);for(char*c=b+strlen(ROOT)+1;*c;c++)if(*c=='/'){*c=0;if(mkdir(b,0755)&&errno!=EEXIST)return -1;*c='/';}return mkdir(b,0755)&&errno!=EEXIST?-1:0;}
static int put(const char*p,const char*s){int f=open(p,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0644);if(f<0)return -1;size_t n=strlen(s);ssize_t got=write(f,s,n);close(f);return got==(ssize_t)n?0:-1;}
static int link_one(const char*target,const char*path){return symlink(target,path)&&errno!=EEXIST?-1:0;}
static int make_device(int n){char dev[256],ev[256],p[512],b[512],target[256];const char*name=n==2?"msh keyboard":"msh mouse";const char*what=n==2?"PROP=0\nEV=100003\nKEY=1ffffffffffffff ffffffffffffffff ffffffffffffffff fffffffffffffffe\n":"PROP=0\nEV=7\nKEY=1f0000 0 0 0 0\nREL=1943\n";
 snprintf(dev,sizeof dev,ROOT "/sys/devices/virtual/input/input%d",n);snprintf(ev,sizeof ev,"%s/event%d",dev,n);if(mkdirs(ev)||mkdirs(ROOT "/sys/class/input")||mkdirs(ROOT "/sys/dev/char")||mkdirs(ROOT "/dev/input"))return -1;
 snprintf(p,sizeof p,"%s/name",dev);snprintf(b,sizeof b,"%s\n",name);if(put(p,b))return -1;
 snprintf(p,sizeof p,"%s/uevent",dev);snprintf(b,sizeof b,"PRODUCT=6/1/1/1\nNAME=\"%s\"\nPHYS=\"msh/input%d\"\n%s",name,n,what);if(put(p,b))return -1;
 snprintf(p,sizeof p,"%s/uevent",ev);snprintf(b,sizeof b,"MAJOR=13\nMINOR=%d\nDEVNAME=input/event%d\n",64+n,n);if(put(p,b))return -1;
 snprintf(p,sizeof p,"%s/dev",ev);snprintf(b,sizeof b,"13:%d\n",64+n);if(put(p,b))return -1;
 snprintf(p,sizeof p,"%s/subsystem",dev);if(link_one("../../../../../class/input",p))return -1;snprintf(p,sizeof p,"%s/subsystem",ev);if(link_one("../../../../../../class/input",p))return -1;
 snprintf(p,sizeof p,ROOT "/sys/class/input/input%d",n);snprintf(target,sizeof target,"../../devices/virtual/input/input%d",n);if(link_one(target,p))return -1;
 snprintf(p,sizeof p,ROOT "/sys/class/input/event%d",n);snprintf(target,sizeof target,"../../devices/virtual/input/input%d/event%d",n,n);if(link_one(target,p))return -1;
 snprintf(p,sizeof p,ROOT "/sys/dev/char/13:%d",64+n);if(link_one(target,p))return -1;
 snprintf(p,sizeof p,ROOT "/dev/input/event%d",n);if(mkfifo(p,0600)||chmod(p,01660|n))return -1;return open(p,O_RDWR|O_NONBLOCK|O_CLOEXEC);
}
static int allowed(const struct input_event*e,int k){if(e->type==EV_SYN)return 1;if(k==2&&e->type==EV_KEY&&e->code<=248)return 1;if(k==3&&e->type==EV_KEY&&e->code>=BTN_LEFT&&e->code<=BTN_EXTRA)return 1;if(k==3&&e->type==EV_REL&&(e->code==REL_X||e->code==REL_Y||e->code==REL_WHEEL||e->code==REL_HWHEEL))return 1;return 0;}
int main(void){struct Device d[2]={{-1,-1,2,0,0},{-1,-1,3,0,0}};for(int i=0;i<64;i++){char path[64],name[128]={0};snprintf(path,sizeof path,"/dev/input/event%d",i);int f=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC);if(f<0)continue;if(ioctl(f,EVIOCGNAME(sizeof name),name)<0){close(f);continue;}int k=!strcmp(name,"QEMU Virtio Keyboard")?0:!strcmp(name,"QEMU Virtio Mouse")?1:-1;if(k<0||d[k].src>=0){close(f);continue;}d[k].dst=make_device(d[k].kind);if(d[k].dst<0){perror("input metadata");close(f);continue;}d[k].src=f;printf("WINMONY_INPUT_DEVICE_READY kind=%d source=%s name=%s\n",d[k].kind,path,name);fflush(stdout);}
 if(d[0].src<0&&d[1].src<0){fprintf(stderr,"WINMONY_INPUT_NO_QEMU_DEVICE\n");return 2;}struct pollfd p[2]={{d[0].src,POLLIN,0},{d[1].src,POLLIN,0}};for(;;){int rc=poll(p,2,1000);if(rc<0&&errno==EINTR)continue;if(rc<0)return 3;for(int k=0;k<2;k++)if(p[k].revents&POLLIN){struct input_event e[32];ssize_t n=read(d[k].src,e,sizeof e);if(n<=0)continue;for(unsigned j=0;j<(size_t)n/sizeof e[0];j++)if(allowed(&e[j],d[k].kind)){if(write(d[k].dst,&e[j],sizeof e[j])==(ssize_t)sizeof e[j]){if(d[k].count++==0){printf("WINMONY_INPUT_FIRST_REAL_EVENT kind=%d\n",d[k].kind);fflush(stdout);}}else d[k].dropped++;}}}return 0;}