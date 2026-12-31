/* Isolated guest-only fatal RenderService observation. No register modification,
 * signal suppression, memory-content capture, or changes to service policy. */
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
static long number(const char *s){char *end;long n=strtol(s,&end,10);return n>1&&!*end?n:0;}
static int match(pid_t p){
 char path[80],b[512];snprintf(path,sizeof path,"/proc/%d/comm",p);
 FILE*f=fopen(path,"r");if(!f)return 0;
 int ok=fgets(b,sizeof b,f)&&!strcmp(b,"render_service\n");fclose(f);if(!ok)return 0;
 snprintf(path,sizeof path,"/proc/%d/cmdline",p);f=fopen(path,"rb");if(!f)return 0;
 size_t n=fread(b,1,sizeof b-1,f);fclose(f);if(!n)return 0;
 for(size_t i=0;i<n;i++)if(!b[i])b[i]=' ';b[n]=0;
 return strstr(b,"/tmp/hmroot")&&strstr(b,"/system/bin/render_service");
}
static pid_t find_target(void){DIR*d=opendir("/proc");if(!d)return 0;struct dirent*e;pid_t p=0;while((e=readdir(d))){long n=number(e->d_name);if(n&&match((pid_t)n)){p=n;break;}}closedir(d);return p;}
static void location(pid_t p,const char*what,uint64_t pc){
 char path[80],line[1024];snprintf(path,sizeof path,"/proc/%d/maps",p);FILE*f=fopen(path,"r");if(!f)return;
 while(fgets(line,sizeof line,f)){unsigned long long a,b,off;char perms[8],dev[32],name[512]={0};unsigned long ino;
  if(sscanf(line,"%llx-%llx %7s %llx %31s %lu %511s",&a,&b,perms,&off,dev,&ino,name)>=6&&pc>=a&&pc<b){
   char*base=strrchr(name,'/');base=base?base+1:name;
   printf("WINMONY_RENDER_FAULT_MAP %s module=%s file_offset=0x%llx\n",what,*base?base:"anonymous",off+pc-a);break;
  }
 }fclose(f);
}
static void seize_tasks(pid_t p){
 char path[80];snprintf(path,sizeof path,"/proc/%d/task",p);DIR*d=opendir(path);if(!d)return;struct dirent*e;
 while((e=readdir(d))){long n=number(e->d_name);if(n&&n!=p){if(!ptrace(PTRACE_SEIZE,n,NULL,(void*)(uintptr_t)PTRACE_O_TRACECLONE))printf("WINMONY_RENDER_THREAD_TRACED tid=%ld\n",n);}}closedir(d);
}
int main(void){
 setvbuf(stdout,NULL,_IONBF,0);
 pid_t p=0;for(int i=0;i<12000&&!p;i++){p=find_target();if(!p)usleep(20000);}
 if(!p){puts("WINMONY_RENDER_TARGET_NOT_FOUND");return 2;}
 if(ptrace(PTRACE_SEIZE,p,NULL,(void*)(uintptr_t)PTRACE_O_TRACECLONE)<0){printf("WINMONY_RENDER_TRACE_FAILED errno=%d\n",errno);return 2;}
 printf("WINMONY_RENDER_TRACED pid=%d\n",p);seize_tasks(p);
 for(;;){int status;pid_t t=waitpid(-1,&status,__WALL);
  if(t<0&&errno==EINTR)continue;if(t<0)break;
  if(WIFEXITED(status)||WIFSIGNALED(status)){if(t==p){printf("WINMONY_RENDER_EXIT status=%d signal=%d\n",status,WIFSIGNALED(status)?WTERMSIG(status):0);return 0;}continue;}
  if(!WIFSTOPPED(status))continue;
  int sig=WSTOPSIG(status);unsigned event=(unsigned)status>>16;
  if(event){ptrace(PTRACE_CONT,t,NULL,NULL);continue;}
  if(sig==SIGSEGV||sig==SIGBUS||sig==SIGILL){
   struct A64Regs regs={0};struct iovec io={&regs,sizeof regs};siginfo_t info={0};
   int si=ptrace(PTRACE_GETSIGINFO,t,NULL,&info);
   if(!ptrace(PTRACE_GETREGSET,t,(void*)(uintptr_t)NT_PRSTATUS,&io)){
    printf("WINMONY_RENDER_OBSERVED_SIGNAL=%d tid=%d si_code=%d info_rc=%d pc=0x%llx lr=0x%llx fault_addr=0x%llx\n",sig,t,info.si_code,si,(unsigned long long)regs.pc,(unsigned long long)regs.x[30],(unsigned long long)(uintptr_t)info.si_addr);
    location(t,"pc",regs.pc);location(t,"lr",regs.x[30]);
   }else printf("WINMONY_RENDER_GETREGSET_FAILED errno=%d\n",errno);
   /* Re-deliver the signal unchanged. SIGILL may be a handled CPU capability
    * probe; continue observing until the original process really exits. */
   ptrace(PTRACE_CONT,t,NULL,(void*)(intptr_t)sig);
   continue;
  }
  ptrace(PTRACE_CONT,t,NULL,(void*)(intptr_t)sig);
 }return 1;
}