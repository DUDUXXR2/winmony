/* Isolated guest-only diagnostic. Reports actual dynamic loader outcome. */
#include <stdio.h>
#include <dlfcn.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
  const char *paths[] = {"/vendor/lib64/libdisplay_composer_vdi_impl.z.so", "/vendor/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so"};
  unsigned ok=0;
  for(unsigned i=0;i<2;i++) {
    void *h=dlopen(paths[i],RTLD_NOW|RTLD_LOCAL);
    if(!h){fprintf(stderr,"WINMONY_DIAG_DLOPEN_FAIL %s: %s\n",paths[i],dlerror());continue;}
    printf("WINMONY_DIAG_DLOPEN_OK %s\n",paths[i]);fflush(stdout);ok++;
    if(i==0 && argc==2 && !strcmp(argv[1],"--handshake")) {
      int (*init)(unsigned)= (int(*)(unsigned))dlsym(h,"InitDisplay");
      if(!init){fprintf(stderr,"WINMONY_DIAG_SYMBOL_FAIL %s\n",dlerror());return 3;}
      int rc=init(0); printf("WINMONY_DIAG_INITDISPLAY_RC %d\n",rc);fflush(stdout);sleep(1);_exit(rc==0?0:4);
    }
    dlclose(h);
  }
  return ok==2?0:2;
}