/* Test genuine Linux fscrypt on a disposable virtual-disk test directory.
 * The caller must verify the exact isolated VM data disk and its serial.
 * Never use existing keys or protected user data. */
#define _GNU_SOURCE
#include <linux/fscrypt.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/random.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
static void wipe(void *p,size_t n){volatile unsigned char *q=p;while(n--)*q++=0;}
static int err(const char *s){printf("WINMONY_FSCRYPT_%s_ERRNO=%d %s\n",s,errno,strerror(errno));return 1;}
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"/tmp/hmroot/data"))return 2;
 int fs=open(argv[1],O_RDONLY|O_DIRECTORY|O_CLOEXEC);if(fs<0)return err("OPEN");
 struct fscrypt_add_key_arg *a=calloc(1,sizeof(*a)+64);if(!a)return 2;
 a->key_spec.type=FSCRYPT_KEY_SPEC_TYPE_IDENTIFIER;a->raw_size=64;
 if(getrandom(a->raw,64,0)!=64){err("RANDOM");wipe(a,sizeof(*a)+64);free(a);close(fs);return 2;}
 if(ioctl(fs,FS_IOC_ADD_ENCRYPTION_KEY,a)<0){err("ADD_KEY");wipe(a,sizeof(*a)+64);free(a);close(fs);return 3;}
 puts("WINMONY_FSCRYPT_ADD_KEY_OK");
 int ok=0,dir=-1,file=-1;char dn[100];snprintf(dn,sizeof(dn),".winmony-fscrypt-selftest-%ld",(long)getpid());
 struct fscrypt_policy_v2 policy={.version=FSCRYPT_POLICY_V2,.contents_encryption_mode=FSCRYPT_MODE_AES_256_XTS,.filenames_encryption_mode=FSCRYPT_MODE_AES_256_CTS,.flags=FSCRYPT_POLICY_FLAGS_PAD_16};
 memcpy(policy.master_key_identifier,a->key_spec.u.identifier,sizeof(policy.master_key_identifier));
 if(mkdirat(fs,dn,0700)<0){err("MKDIR");goto cleanup;}
 dir=openat(fs,dn,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);if(dir<0){err("OPEN_DIR");goto cleanup;}
 if(ioctl(dir,FS_IOC_SET_ENCRYPTION_POLICY,&policy)<0){err("SET_POLICY");goto cleanup;}
 struct fscrypt_get_policy_ex_arg got={.policy_size=sizeof(got.policy)};
 if(ioctl(dir,FS_IOC_GET_ENCRYPTION_POLICY_EX,&got)<0){err("GET_POLICY");goto cleanup;}
 if(got.policy.version!=FSCRYPT_POLICY_V2||memcmp(got.policy.v2.master_key_identifier,policy.master_key_identifier,16)||got.policy.v2.contents_encryption_mode!=FSCRYPT_MODE_AES_256_XTS)goto cleanup;
 puts("WINMONY_FSCRYPT_POLICY_V2_VERIFIED");
 const char plain[]="Winmony virtual volume test, no user data";char buff[sizeof(plain)]={0};
 file=openat(dir,"fixture.txt",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);if(file<0){err("CREATE_ENCRYPTED_FILE");goto cleanup;}
 if(write(file,plain,sizeof(plain))!=sizeof(plain)||fsync(file)){err("WRITE_ENCRYPTED_FILE");goto cleanup;}
 close(file);file=-1;
 file=openat(dir,"fixture.txt",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(file<0){err("READ_ENCRYPTED_FILE");goto cleanup;}
 if(read(file,buff,sizeof(buff))!=sizeof(buff)||memcmp(buff,plain,sizeof(plain)))goto cleanup;
 puts("WINMONY_FSCRYPT_ENCRYPTED_FILE_IO_PASS");ok=1;
cleanup:
 if(file>=0)close(file);
 if(dir>=0){if(unlinkat(dir,"fixture.txt",0)<0&&errno!=ENOENT){err("UNLINK");ok=0;}close(dir);}
 if(unlinkat(fs,dn,AT_REMOVEDIR)<0&&errno!=ENOENT){err("RMDIR");ok=0;}
 struct fscrypt_remove_key_arg rm={0};rm.key_spec=a->key_spec;
 if(ioctl(fs,FS_IOC_REMOVE_ENCRYPTION_KEY,&rm)<0){err("REMOVE_KEY");ok=0;}
 printf("WINMONY_FSCRYPT_REMOVAL_FLAGS=%u\n",rm.removal_status_flags);
 struct fscrypt_get_key_status_arg st={0};st.key_spec=a->key_spec;
 if(ioctl(fs,FS_IOC_GET_ENCRYPTION_KEY_STATUS,&st)<0){err("KEY_STATUS");ok=0;}
 printf("WINMONY_FSCRYPT_KEY_STATUS=%u RESULT=%s\n",st.status,ok&&st.status==FSCRYPT_KEY_STATUS_ABSENT?"PASS":"FAIL");
 wipe(a,sizeof(*a)+64);free(a);close(fs);return ok&&st.status==FSCRYPT_KEY_STATUS_ABSENT?0:4;
}
