/* Read-only original package metadata diagnostic. Never decrypt, modify, or
 * replace the original security verdict. Exact known original inputs only. */
#include <dlfcn.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

/* This 24-byte original libc++ ABI was verified in the actual original
 * HasEncryptedSoLibraries function's default string initialization. Use the
 * original exported assign/destructor rather than constructing string bytes. */
struct original_string { unsigned long opaque[3]; };
_Static_assert(sizeof(struct original_string)==24,"original AArch64 string ABI");
typedef void *(*assign_t)(struct original_string *,const char *,unsigned long);
typedef void (*destroy_t)(struct original_string *);
typedef int (*inspect_t)(const struct original_string *,bool *);

int main(int argc,char **argv) {
  const bool lower_context=argc==2&&!strcmp(argv[1],"--foundation-context");
  if(argc!=1&&!lower_context)return 6;
  if(lower_context){
    if(getuid()!=0||setgid(1000)||setuid(5523)||getuid()!=5523||getgid()!=1000){puts("WINMONY_CODECRYPTO_GUEST_UID_DROP_FAILED");return 7;}
  }
  printf("WINMONY_CODECRYPTO_GUEST_UID %u GID %u\n",(unsigned)getuid(),(unsigned)getgid());
  static const char relative[]="system/lib64/libcode_crypto_metadata_process_utils.z.so";
  static const char absolute[]="/system/lib64/libcode_crypto_metadata_process_utils.z.so";
  static const char *const paths[]={"/system/app/SceneBoard/SceneBoard.hap","/system/app/AILife/phone-default-signed.hap","/system/app/AppNotepad/AppNotepad.hap","/system/app/NumberIdentity/NumberIdentity.hap","/system/app/SettingsData/SettingsData.hap","/data/app/el1/bundle/public/winmony-diagnostic/SceneBoard.hap","/data/app/el1/bundle/public/winmony-diagnostic/SettingsData.hap"};
  static const char *const labels[]={"sceneboard","ailife","notepad","numberidentity","settingsdata","sceneboard-copy","settingsdata-copy"};
  char cwd[128]; if(getcwd(cwd,sizeof cwd)) printf("WINMONY_CODECRYPTO_CWD %s\n",cwd);
  void *rel=dlopen(relative,RTLD_NOW|RTLD_LOCAL);
  printf("WINMONY_CODECRYPTO_RELATIVE_LOAD %s\n",rel?"ok":"failed");
  if(!rel){const char *e=dlerror();if(e)printf("WINMONY_CODECRYPTO_RELATIVE_ERROR %.240s\n",e);}
  void *abs=dlopen(absolute,RTLD_NOW|RTLD_LOCAL);
  printf("WINMONY_CODECRYPTO_ABSOLUTE_LOAD %s\n",abs?"ok":"failed");
  if(!abs){const char *e=dlerror();if(e)printf("WINMONY_CODECRYPTO_ABSOLUTE_ERROR %.240s\n",e);}
  if(!abs&&!rel)return 2;
  void *lib=rel?rel:abs;
  void *cxx=dlopen("libc++.so",RTLD_NOW|RTLD_LOCAL);
  if(!cxx){puts("WINMONY_ORIGINAL_CXX_LOAD_FAILED");return 3;}
  assign_t assign=(assign_t)dlsym(cxx,"_ZNSt3__h12basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm");
  destroy_t destroy=(destroy_t)dlsym(cxx,"_ZNSt3__h12basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev");
  inspect_t inspect=(inspect_t)dlsym(lib,"_ZN4OHOS8Security10CodeCrypto15CodeCryptoUtils23HasEncryptedSoLibrariesERKNSt3__h12basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEERb");
  if(!assign||!destroy||!inspect){puts("WINMONY_CODECRYPTO_ORIGINAL_ABI_SYMBOLS_MISSING");return 4;}
  puts("WINMONY_CODECRYPTO_ORIGINAL_ABI_SYMBOLS_PRESENT");
  for(unsigned i=0;i<(lower_context?sizeof paths/sizeof paths[0]:5);++i){
    errno=0;int accessible=access(paths[i],R_OK);int access_errno=errno;
    printf("WINMONY_CODECRYPTO_INPUT %s access=%d errno=%d\n",labels[i],accessible,access_errno);
    if(accessible)continue;
    struct original_string string={{0,0,0}};
    if(assign(&string,paths[i],strlen(paths[i]))!=&string){puts("WINMONY_CODECRYPTO_STRING_ABI_MISMATCH");return 5;}
    bool encrypted=true;
    int rc=inspect(&string,&encrypted);
    if(rc==0)printf("WINMONY_CODECRYPTO_ORIGINAL_RESULT %s rc=0 encrypted=%d\n",labels[i],(int)encrypted);
    else printf("WINMONY_CODECRYPTO_ORIGINAL_RESULT %s rc=%d unknown\n",labels[i],rc);
    destroy(&string);
  }
  puts("WINMONY_CODECRYPTO_READONLY_PROBE_COMPLETE");
  return 0;
}
