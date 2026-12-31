/* Retarget only verified open-source Mesa dependency copies inside the isolated
 * guest's RAM overlay. Never modify original firmware, the Alpine installation,
 * or a libc executable. This is an explicit ABI experiment, not a compatibility claim. */
#define _GNU_SOURCE
#include <elf.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
static const char prefix[]="/tmp/hmroot/system/lib64/winmony-mesa/";
static const char original[]="libc.musl-aarch64.so.1";
static const char replacement[]="libc.so";
static int valid(size_t n,uint64_t p,uint64_t len){return p<=n&&len<=n-p;}
int main(int argc,char **argv){
 if(argc!=2||strncmp(argv[1],prefix,sizeof prefix-1)||!argv[1][sizeof prefix-1])return 2;
 const char *name=argv[1]+sizeof prefix-1;if(strchr(name,'/')||strstr(name,"..")||!strstr(name,".so")||!strncmp(name,"libc.",5)||!strncmp(name,"ld-",3))return 2;
 int f=open(argv[1],O_RDWR|O_NOFOLLOW);struct stat st;
 if(f<0||fstat(f,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_size<64||st.st_size>512*1024*1024)return 3;
 size_t n=st.st_size;unsigned char*b=mmap(NULL,n,PROT_READ|PROT_WRITE,MAP_SHARED,f,0);if(b==MAP_FAILED)return 3;
 Elf64_Ehdr*h=(Elf64_Ehdr*)b;
 if(memcmp(h->e_ident,"\177ELF\2\1",6)||h->e_machine!=EM_AARCH64||h->e_type!=ET_DYN||h->e_phentsize!=sizeof(Elf64_Phdr)||!valid(n,h->e_phoff,(uint64_t)h->e_phnum*sizeof(Elf64_Phdr)))return 4;
 Elf64_Phdr*p=(Elf64_Phdr*)(b+h->e_phoff);Elf64_Dyn*d=NULL;size_t dn=0;uint64_t sva=0,slen=0,soff=0;int found=0;
 for(unsigned i=0;i<h->e_phnum;i++)if(p[i].p_type==PT_DYNAMIC){if(d||!valid(n,p[i].p_offset,p[i].p_filesz))return 4;d=(Elf64_Dyn*)(b+p[i].p_offset);dn=p[i].p_filesz/sizeof(*d);}
 if(!d)return 4;
 for(size_t i=0;i<dn&&d[i].d_tag!=DT_NULL;i++){if(d[i].d_tag==DT_STRTAB)sva=d[i].d_un.d_ptr;if(d[i].d_tag==DT_STRSZ)slen=d[i].d_un.d_val;}
 if(!sva||!slen)return 4;
 for(unsigned i=0;i<h->e_phnum;i++)if(p[i].p_type==PT_LOAD&&sva>=p[i].p_vaddr&&sva-p[i].p_vaddr<=p[i].p_filesz&&slen<=p[i].p_filesz-(sva-p[i].p_vaddr)){soff=p[i].p_offset+sva-p[i].p_vaddr;found++;}
 if(found!=1||!valid(n,soff,slen))return 4;
 unsigned count=0;char *strings=(char*)b+soff;size_t pos=0;
 for(size_t i=0;i<dn&&d[i].d_tag!=DT_NULL;i++)if(d[i].d_tag==DT_NEEDED){uint64_t j=d[i].d_un.d_val;if(j>=slen||!memchr(strings+j,0,slen-j))return 4;if(!strcmp(strings+j,original)){pos=j;count++;}}
 if(count>1)return 4;
 if(count){
    int driver=!strcmp(name,"libvulkan_lvp.so");
    const char guard[]="libwmguard.so";size_t nullidx=0;
    if(driver){
       /* Exact signed Mesa 26.3.2 input: 23-byte old libc string has space
        * for libc.so and guard; the observed five spare DT_NULL entries
        * allow a normal extra dependency. Its SHA is checked by the caller.
        * Do not change namespace policy or remove any original dependency. */
       while(nullidx<dn&&d[nullidx].d_tag!=DT_NULL)nullidx++;
       if(pos!=14064||slen!=14144||dn!=55||nullidx!=49||d[nullidx+1].d_tag!=DT_NULL||
           sizeof replacement+sizeof guard>sizeof original)return 4;
    }
    memset(strings+pos,0,sizeof original);memcpy(strings+pos,replacement,sizeof replacement);
    if(driver){memcpy(strings+pos+sizeof replacement,guard,sizeof guard);
       d[nullidx].d_tag=DT_NEEDED;d[nullidx].d_un.d_val=pos+sizeof replacement;}
    if(msync(b,n,MS_SYNC))return 5;
    if(driver)puts("WINMONY_MESA_NORMAL_CANCEL_GUARD_DEPENDENCY");
 }
 printf("WINMONY_MESA_NEEDED %s retargeted=%u\n",name,count);munmap(b,n);close(f);return 0;
}
