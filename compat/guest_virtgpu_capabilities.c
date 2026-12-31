/* Query only the Virtio GPU DRM device's actual guest capabilities. */
#include <stdio.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <errno.h>
#include <drm/virtgpu_drm.h>
int main(void) {
    int fd=open("/dev/dri/renderD128",O_RDWR|O_CLOEXEC);
    if(fd<0)fd=open("/dev/dri/card0",O_RDWR|O_CLOEXEC);
    if(fd<0){perror("virtgpu device");return 2;}
    uint64_t val=0,three_d=0,mask=0;
    unsigned params[]={VIRTGPU_PARAM_3D_FEATURES,VIRTGPU_PARAM_CAPSET_QUERY_FIX,VIRTGPU_PARAM_RESOURCE_BLOB,VIRTGPU_PARAM_HOST_VISIBLE,VIRTGPU_PARAM_CONTEXT_INIT,VIRTGPU_PARAM_SUPPORTED_CAPSET_IDs};
    for(unsigned i=0;i<sizeof(params)/sizeof(params[0]);i++){
        val=0;struct drm_virtgpu_getparam q={.param=params[i],.value=(uintptr_t)&val};
        int rc=ioctl(fd,DRM_IOCTL_VIRTGPU_GETPARAM,&q);printf("WINMONY_VIRTGPU_PARAM %u rc=%d errno=%d value=%llu\n",params[i],rc,rc<0?errno:0,(unsigned long long)val);
        if(i==0){if(rc<0){close(fd);return 3;}three_d=val;}
        if(params[i]==VIRTGPU_PARAM_SUPPORTED_CAPSET_IDs&&rc==0)mask=val;
    }
    close(fd);printf("WINMONY_VIRTGPU_CAPABILITIES_ACTUAL 3D=%llu CAPSETS=0x%llx\n",(unsigned long long)three_d,(unsigned long long)mask);
    return three_d?0:4;
}
