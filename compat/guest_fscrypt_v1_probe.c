/* Independent Linux fscrypt legacy policy capability test. No original keys. */
#define _GNU_SOURCE
#include <linux/fscrypt.h>
#include <sys/ioctl.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void wipe(void *p,size_t n){volatile unsigned char *b=p;while(n--)*b++=0;}
static int report(const char *where){fprintf(stderr,"WINMONY_FSCRYPT_V1_%s errno=%d\n",where,errno);return 1;}
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"/tmp/wmdata"))return 2;
 int fs=open(argv[1],O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
 if(fs<0)return report("OPEN");
 struct fscrypt_add_key_arg *k=calloc(1,sizeof(*k)+64);
 if(!k){close(fs);return 2;}
 k->key_spec.type=FSCRYPT_KEY_SPEC_TYPE_DESCRIPTOR;k->raw_size=64;
 const char dirname[]=".winmony-v1-independent-test",filename[]=".winmony-v1-independent-test/payload";
 unsigned char expected[4096],actual[4096];
 int rc=1,added=0,created=0,dir=-1,file=-1;
 if(getrandom(k->raw,64,0)!=64||getrandom(k->key_spec.u.descriptor,8,0)!=8||getrandom(expected,sizeof(expected),0)!=sizeof(expected)){report("RANDOM");goto done;}
 if(ioctl(fs,FS_IOC_ADD_ENCRYPTION_KEY,k)<0){report("ADD_KEY");goto done;}added=1;
 struct fscrypt_policy_v1 p={.version=FSCRYPT_POLICY_V1,.contents_encryption_mode=FSCRYPT_MODE_AES_256_XTS,.filenames_encryption_mode=FSCRYPT_MODE_AES_256_CTS,.flags=FSCRYPT_POLICY_FLAGS_PAD_16};
 memcpy(p.master_key_descriptor,k->key_spec.u.descriptor,sizeof(p.master_key_descriptor));
 if(mkdirat(fs,dirname,0700)<0){report("MKDIR");goto done;}created=1;
 dir=openat(fs,dirname,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
 if(dir<0||ioctl(dir,FS_IOC_SET_ENCRYPTION_POLICY,&p)<0){report("SET_POLICY");goto done;}
 struct fscrypt_get_policy_ex_arg g={.policy_size=sizeof(g.policy)};
 if(ioctl(dir,FS_IOC_GET_ENCRYPTION_POLICY_EX,&g)<0||g.policy_size!=sizeof(p)||memcmp(&p,&g.policy.v1,sizeof(p))){report("GET_POLICY");goto done;}
 puts("WINMONY_FSCRYPT_V1_POLICY_VERIFIED");
 file=openat(dir,"payload",O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600);
 if(file<0||write(file,expected,sizeof(expected))!=sizeof(expected)||fsync(file)<0){report("WRITE");goto done;}
 close(file);file=-1;
 file=openat(dir,"payload",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(file<0||read(file,actual,sizeof(actual))!=sizeof(actual)||memcmp(actual,expected,sizeof(actual))){report("READ");goto done;}
 close(file);file=-1;close(dir);dir=-1;syncfs(fs);
 struct fscrypt_remove_key_arg r={0};r.key_spec=k->key_spec;
 if(ioctl(fs,FS_IOC_REMOVE_ENCRYPTION_KEY,&r)<0){report("REMOVE_KEY");goto done;}added=0;
 if(r.removal_status_flags){fprintf(stderr,"WINMONY_FSCRYPT_V1_REMOVAL_FLAGS=%u\n",r.removal_status_flags);goto done;}
 file=openat(fs,filename,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(file>=0){fprintf(stderr,"WINMONY_FSCRYPT_V1_UNEXPECTED_READABLE\n");goto done;}
 if(errno!=ENOKEY&&errno!=ENOENT){report("LOCKED_READ_OTHER_ERROR");goto done;}
 puts("WINMONY_FSCRYPT_V1_LOCKED_READ_DENIED");
 if(ioctl(fs,FS_IOC_ADD_ENCRYPTION_KEY,k)<0){report("RESTORE_KEY");goto done;}added=1;
 file=openat(fs,filename,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(file<0||read(file,actual,sizeof(actual))!=sizeof(actual)||memcmp(actual,expected,sizeof(actual))){report("RESTORED_READ");goto done;}
 close(file);file=-1;
 puts("WINMONY_FSCRYPT_V1_RESTORED_READ_VERIFIED");rc=0;
done:
 if(file>=0)close(file);
 if(dir>=0)close(dir);
 if(!added&&created&&ioctl(fs,FS_IOC_ADD_ENCRYPTION_KEY,k)==0)added=1;
 if(created){if(unlinkat(fs,filename,0)<0&&errno!=ENOENT)rc=report("UNLINK");if(unlinkat(fs,dirname,AT_REMOVEDIR)<0)rc=report("RMDIR");}
 if(added){struct fscrypt_remove_key_arg r={0};r.key_spec=k->key_spec;if(ioctl(fs,FS_IOC_REMOVE_ENCRYPTION_KEY,&r)<0||r.removal_status_flags)rc=report("FINAL_REMOVE");}
 if(!rc){struct fscrypt_get_key_status_arg s={0};s.key_spec=k->key_spec;if(ioctl(fs,FS_IOC_GET_ENCRYPTION_KEY_STATUS,&s)<0||s.status!=FSCRYPT_KEY_STATUS_ABSENT)rc=report("KEY_STATUS");}
 if(!rc)puts("WINMONY_FSCRYPT_V1_PASS");
 wipe(k,sizeof(*k)+64);wipe(expected,sizeof(expected));wipe(actual,sizeof(actual));free(k);close(fs);return rc;
}