/* Isolated guest-only diagnostic: log the fatal instruction and original mapped executable.
 * Attach only to an appspawn launched through the Winmony sandbox runtime. No register writes,
 * signal suppression, permission changes, or capture of application data. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <dirent.h>
#include <unistd.h>
#include <sys/ptrace.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <signal.h>
#include <errno.h>
#include <elf.h>
#include <time.h>
struct A64Regs {uint64_t x[31],sp,pc,pstate;};
static int match(pid_t p){char path[80],b[512];snprintf(path,sizeof path,"/proc/%d/comm",p);FILE*f=fopen(path,"r");if(!f)return 0;int ok=fgets(b,sizeof b,f)&&!strcmp(b,"appspawn\n");fclose(f);if(!ok)return 0;snprintf(path,sizeof path,"/proc/%d/cmdline",p);f=fopen(path,"rb");if(!f)return 0;size_t n=fread(b,1,sizeof b-1,f);fclose(f);if(!n)return 0;for(size_t i=0;i<n;i++)if(!b[i])b[i]=' ';b[n]=0;return strstr(b,"/tmp/hmroot")&&strstr(b,"/system/bin/appspawn");}
static pid_t find(void){DIR*d=opendir("/proc");if(!d)return 0;struct dirent*e;pid_t found=0;while((e=readdir(d))){char*end;long n=strtol(e->d_name,&end,10);if(n>1&&!*end&&match((pid_t)n)){found=(pid_t)n;break;}}closedir(d);return found;}
static void location(pid_t p,uint64_t pc){char path[80],line[1024];snprintf(path,sizeof path,"/proc/%d/maps",p);FILE*f=fopen(path,"r");if(!f)return;while(fgets(line,sizeof line,f)){unsigned long long a,b,off;char perms[8],dev[32],name[512]={0};unsigned long ino;if(sscanf(line,"%llx-%llx %7s %llx %31s %lu %511s",&a,&b,perms,&off,dev,&ino,name)>=6&&pc>=a&&pc<b){char*base=strrchr(name,'/');base=base?base+1:name;printf("WINMONY_APPSPAWN_FAULT_MAP %s file_offset=0x%llx\n",*base?base:"anonymous",off+pc-a);break;}}fclose(f);}
int main(void){pid_t p=0;for(int i=0;i<9000&&!p;i++){p=find();if(!p)usleep(20000);}if(!p){puts("WINMONY_APPSPAWN_NOT_FOUND");return 2;}if(ptrace(PTRACE_SEIZE,p,NULL,NULL)<0){printf("WINMONY_APPSPAWN_TRACE_FAILED errno=%d\n",errno);return 2;}printf("WINMONY_APPSPAWN_TRACED pid=%d\n",p);fflush(stdout);for(;;){int status;pid_t r=waitpid(p,&status,__WALL);if(r<0&&errno==EINTR)continue;if(r<0)break;if(WIFEXITED(status)||WIFSIGNALED(status)){printf("WINMONY_APPSPAWN_EXIT status=%d\n",status);break;}if(!WIFSTOPPED(status))continue;int sig=WSTOPSIG(status);if(sig==SIGILL){struct A64Regs regs={0};struct iovec io={&regs,sizeof regs};if(ptrace(PTRACE_GETREGSET,p,(void*)(uintptr_t)NT_PRSTATUS,&io)==0){errno=0;long word=ptrace(PTRACE_PEEKTEXT,p,(void*)(uintptr_t)regs.pc,NULL);printf("WINMONY_APPSPAWN_SIGILL pc=0x%llx instruction=0x%08x peek_errno=%d\n",(unsigned long long)regs.pc,(uint32_t)word,errno);location(p,regs.pc);}fflush(stdout);ptrace(PTRACE_DETACH,p,NULL,(void*)(intptr_t)sig);return 0;}ptrace(PTRACE_CONT,p,NULL,(void*)(intptr_t)sig);}return 0;}
