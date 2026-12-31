/* Read-only ELF metadata diagnostic; does not load or execute firmware. */
#include <elf.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int range(uint64_t o,uint64_t n,uint64_t end){return o<=end && n<=end-o;}
static int wanted(const char *n){return strstr(n,"ComposerVdi")||strstr(n,"BufferVdi")||strstr(n,"DisplayVdi")||strstr(n,"RegHotPlugCallback")||strstr(n,"InitDisplay")||strstr(n,"DeinitDisplay")||strstr(n,"GetDisplayCapability")||strstr(n,"GetDisplaySupportedModes")||strstr(n,"AllocMem")||strstr(n,"FreeMem");}
int main(int argc,char **argv){for(int k=1;k<argc;k++){int fd=open(argv[k],O_RDONLY|O_CLOEXEC);if(fd<0){perror("open");continue;}struct stat st;Elf64_Ehdr h;if(fstat(fd,&st)||pread(fd,&h,sizeof h,0)!=sizeof h||memcmp(h.e_ident,ELFMAG,SELFMAG)||h.e_ident[EI_CLASS]!=ELFCLASS64||h.e_ident[EI_DATA]!=ELFDATA2LSB||h.e_shentsize!=sizeof(Elf64_Shdr)||!h.e_shnum||h.e_shnum>4096||!range(h.e_shoff,(uint64_t)h.e_shnum*sizeof(Elf64_Shdr),st.st_size)){close(fd);continue;}Elf64_Shdr *sh=malloc(h.e_shnum*sizeof *sh);if(!sh||pread(fd,sh,h.e_shnum*sizeof *sh,h.e_shoff)!=(ssize_t)(h.e_shnum*sizeof *sh)){free(sh);close(fd);continue;}printf("WINMONY_VDI_ELF %s\n",argv[k]);for(unsigned i=0;i<h.e_shnum;i++){Elf64_Shdr d=sh[i];if(d.sh_type!=SHT_DYNSYM||d.sh_entsize!=sizeof(Elf64_Sym)||d.sh_link>=h.e_shnum||d.sh_size>32u*1024*1024||!range(d.sh_offset,d.sh_size,st.st_size))continue;Elf64_Shdr t=sh[d.sh_link];if(t.sh_size>8u*1024*1024||!range(t.sh_offset,t.sh_size,st.st_size))continue;char *names=malloc(t.sh_size+1);Elf64_Sym *sym=malloc(d.sh_size);if(!names||!sym||pread(fd,names,t.sh_size,t.sh_offset)!=(ssize_t)t.sh_size||pread(fd,sym,d.sh_size,d.sh_offset)!=(ssize_t)d.sh_size){free(names);free(sym);continue;}names[t.sh_size]=0;for(unsigned long j=0;j<d.sh_size/sizeof *sym;j++){if(sym[j].st_name>=t.sh_size)continue;const char*n=names+sym[j].st_name;if(!wanted(n))continue;printf("WINMONY_VDI_SYMBOL %s %s\n",sym[j].st_shndx==SHN_UNDEF?"UND":"DEF",n);}free(names);free(sym);}free(sh);close(fd);}return 0;}