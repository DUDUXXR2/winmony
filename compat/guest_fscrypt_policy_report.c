/* Read only the kernel's actual fscrypt directory-policy metadata. Never print
 * key identifiers, key data, file contents, account contents or path listings. */
#define _GNU_SOURCE
#include <linux/fscrypt.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
struct target { const char *label,*path; };
static const struct target targets[]={
 {"root","/tmp/hmroot/data"},
 {"service-el1","/tmp/hmroot/data/service/el1"},
 {"service-public","/tmp/hmroot/data/service/el1/public"},
 {"account-store","/tmp/hmroot/data/service/el1/public/account"},
 {"huks-store","/tmp/hmroot/data/service/el1/public/huks_service"},
 {"userauth-store","/tmp/hmroot/data/service/el1/public/useriam"},
 {"storage-el1","/tmp/hmroot/data/storage/el1"},
 {"storage-el2","/tmp/hmroot/data/storage/el2"},
 {"service-el2","/tmp/hmroot/data/service/el2"},
 {"app-el2","/tmp/hmroot/data/app/el2"},
 {"user100-service-el2","/tmp/hmroot/data/service/el2/100"},
 {"user100-app-el2","/tmp/hmroot/data/app/el2/100"}
};
int main(void){
 int root=open(targets[0].path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
 struct stat rootst;
 struct statfs fs;
 if(root<0||fstat(root,&rootst)<0||fstatfs(root,&fs)<0||fs.f_type!=0xEF53){if(root>=0)close(root);puts("WMFSPOLICY_ROOT_NOT_EXT4");return 2;}
 close(root);
 unsigned present=0,none=0,missing=0,other=0;
 for(size_t i=0;i<sizeof(targets)/sizeof(targets[0]);i++){
  const struct target *t=&targets[i];int fd=open(t->path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
  if(fd<0){int e=errno;printf("WMFSPOLICY label=%s open_errno=%d\n",t->label,e);if(e==ENOENT)missing++;else other++;continue;}
  struct stat st;
  if(fstat(fd,&st)<0||st.st_dev!=rootst.st_dev){printf("WMFSPOLICY label=%s not_data_device\n",t->label);other++;close(fd);continue;}
  struct fscrypt_get_policy_ex_arg a={0};a.policy_size=sizeof(a.policy);
  if(ioctl(fd,FS_IOC_GET_ENCRYPTION_POLICY_EX,&a)<0){int e=errno;printf("WMFSPOLICY label=%s policy_errno=%d\n",t->label,e);if(e==ENODATA)none++;else other++;}
  else if(a.policy.version==FSCRYPT_POLICY_V1&&a.policy_size==sizeof(a.policy.v1)){
   printf("WMFSPOLICY label=%s version=1 contents=%u filenames=%u flags=%u\n",t->label,a.policy.v1.contents_encryption_mode,a.policy.v1.filenames_encryption_mode,a.policy.v1.flags);present++;
  }else if(a.policy.version==FSCRYPT_POLICY_V2&&a.policy_size==sizeof(a.policy.v2)){
   printf("WMFSPOLICY label=%s version=2 contents=%u filenames=%u flags=%u\n",t->label,a.policy.v2.contents_encryption_mode,a.policy.v2.filenames_encryption_mode,a.policy.v2.flags);present++;
  }else{printf("WMFSPOLICY label=%s unknown_policy_version=%u\n",t->label,a.policy.version);other++;}
  /* Discard the kernel-returned descriptor/identifier without logging it. */
  volatile unsigned char *wipe=(volatile unsigned char *)&a;for(size_t n=0;n<sizeof(a);n++)wipe[n]=0;
  close(fd);
 }
 printf("WMFSPOLICY_SUMMARY present=%u unencrypted=%u missing=%u other=%u\n",present,none,missing,other);
 return 0; /* observation completed, not an encryption success assertion */
}