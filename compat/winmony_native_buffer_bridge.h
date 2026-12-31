/* Winmony experimental non-protected RGBA staging bridge.
 * Ordinary project-owned memfd only. Uses actual Vulkan commands and wait receipts.
 * Does not claim or weaken protected-memory support.
 */
#ifndef WINMONY_NATIVE_BUFFER_BRIDGE_H
#define WINMONY_NATIVE_BUFFER_BRIDGE_H
#include <vulkan/vulkan.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <poll.h>
typedef struct {
 int32_t fd,width,stride,height,size,format;
 uint64_t usage;
} WinmonyHandlePrefix;
typedef struct {
 VkDevice dev; VkPhysicalDevice physical; VkQueue queue; uint32_t family;
 PFN_vkGetDeviceProcAddr gdpa; PFN_vkGetPhysicalDeviceMemoryProperties getMemory;
 VkImage image; VkDeviceMemory image_mem;
 VkBuffer shared; VkDeviceMemory shared_mem;
 uint32_t width,height,rowpixels; int fd;
 VkImageLayout layout; int owns_image;
} WinmonyNativeImage;
#define WN(fn) PFN_##fn fn=(PFN_##fn)b->gdpa(b->dev,#fn);if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT
#define WN_RUN(fn) do {VkResult result=(fn);if(result!=VK_SUCCESS)return result;}while(0)
static int winmony_accept_handle(const WinmonyHandlePrefix *h) {
 if(!h||h->fd<0||h->width<=0||h->height<=0||h->width>4096||h->height>4096||
    h->stride<h->width*4||h->stride%4||h->size<=0||
    (h->format!=11&&h->format!=12))return 0;
 // Only explicit normal CPU/DMA/render/texture flags known to this virtual backend.
 const uint64_t allowed=1ull|2ull|8ull|32ull|256ull|512ull|65536ull|262144ull;
 if(!(h->usage&8ull)||(h->usage&~allowed))return 0;
 uint64_t required=(uint64_t)h->stride*(uint64_t)h->height;
 if(required>(uint64_t)h->size||required>128ull*1024*1024)return 0;
 struct stat st;if(fstat(h->fd,&st)||!S_ISREG(st.st_mode)||
     (uint64_t)st.st_size<required||(uint64_t)st.st_size>128ull*1024*1024)return 0;
 char path[80],target[128];snprintf(path,sizeof path,"/proc/self/fd/%d",h->fd);
 ssize_t n=readlink(path,target,sizeof target-1);
 if(n<0||n>=(ssize_t)sizeof target-1)return 0;target[n]=0;
 return !strcmp(target,"/memfd:winmony-frame (deleted)")||!strcmp(target,"/memfd:winmony-frame");
}
static uint32_t winmony_memtype(WinmonyNativeImage*b,uint32_t bits,VkMemoryPropertyFlags want) {
 VkPhysicalDeviceMemoryProperties m;b->getMemory(b->physical,&m);
 for(uint32_t i=0;i<m.memoryTypeCount;i++)if((bits&(1u<<i))&&
    (m.memoryTypes[i].propertyFlags&want)==want)return i;
 return UINT32_MAX;
}
static void winmony_native_destroy(WinmonyNativeImage*b) {
 if(b->dev&&b->gdpa){
  PFN_vkDeviceWaitIdle idle=(PFN_vkDeviceWaitIdle)b->gdpa(b->dev,"vkDeviceWaitIdle");if(idle)idle(b->dev);
  PFN_vkDestroyImage di=(PFN_vkDestroyImage)b->gdpa(b->dev,"vkDestroyImage");
  PFN_vkDestroyBuffer db=(PFN_vkDestroyBuffer)b->gdpa(b->dev,"vkDestroyBuffer");
  PFN_vkFreeMemory fm=(PFN_vkFreeMemory)b->gdpa(b->dev,"vkFreeMemory");
  if(b->owns_image&&b->image&&di)di(b->dev,b->image,NULL);
  if(b->image_mem&&fm)fm(b->dev,b->image_mem,NULL);
  if(b->shared&&db)db(b->dev,b->shared,NULL);
  if(b->shared_mem&&fm)fm(b->dev,b->shared_mem,NULL);
 }
 if(b->fd>=0)close(b->fd);
 memset(b,0,sizeof(*b));b->fd=-1;
}
static VkResult winmony_native_stage(WinmonyNativeImage*b,const WinmonyHandlePrefix*h) {
 if(!winmony_accept_handle(h)||b->width!=(uint32_t)h->width||b->height!=(uint32_t)h->height)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 if(b->fd<0)b->fd=fcntl(h->fd,F_DUPFD_CLOEXEC,0);if(b->fd<0)return VK_ERROR_INVALID_EXTERNAL_HANDLE;b->rowpixels=h->stride/4;
 WN(vkCreateBuffer);WN(vkGetBufferMemoryRequirements);WN(vkAllocateMemory);WN(vkBindBufferMemory);
 VkMemoryRequirements req;
#ifdef WINMONY_MESA_LAVAPIPE
 /* A compositor memfd is not necessarily an ICD-exported OPAQUE_FD. Mesa's
  * software backend uses an ordinary coherent Vulkan staging allocation and
  * actual CPU copies at ownership-transfer boundaries, never fabricates imports. */
 VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
    .size=(uint64_t)h->stride*h->height,.usage=VK_BUFFER_USAGE_TRANSFER_SRC_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
 WN_RUN(vkCreateBuffer(b->dev,&bi,NULL,&b->shared));vkGetBufferMemoryRequirements(b->dev,b->shared,&req);
 uint32_t mi=winmony_memtype(b,req.memoryTypeBits,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
 if(mi==UINT32_MAX)return VK_ERROR_FEATURE_NOT_PRESENT;
 VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mi};
 WN_RUN(vkAllocateMemory(b->dev,&ma,NULL,&b->shared_mem));
 WN_RUN(vkBindBufferMemory(b->dev,b->shared,b->shared_mem,0));
 fprintf(stderr,"WINMONY_MESA_CPU_STAGE_REAL bytes=%llu\n",(unsigned long long)bi.size);
#else
 VkExternalMemoryBufferCreateInfo external={.sType=VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT};
 VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.pNext=&external,
    .size=(uint64_t)h->stride*h->height,.usage=VK_BUFFER_USAGE_TRANSFER_SRC_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
 WN_RUN(vkCreateBuffer(b->dev,&bi,NULL,&b->shared));vkGetBufferMemoryRequirements(b->dev,b->shared,&req);
 struct stat st;if(fstat(b->fd,&st)||(uint64_t)st.st_size<req.size)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 uint32_t mi=winmony_memtype(b,req.memoryTypeBits,VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);if(mi==UINT32_MAX)return VK_ERROR_FEATURE_NOT_PRESENT;
 int dupfd=fcntl(b->fd,F_DUPFD_CLOEXEC,0);if(dupfd<0)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 VkImportMemoryFdInfoKHR im={.sType=VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT,.fd=dupfd};
 VkMemoryAllocateInfo ma=(VkMemoryAllocateInfo){.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.pNext=&im,.allocationSize=req.size,.memoryTypeIndex=mi};
 VkResult r=vkAllocateMemory(b->dev,&ma,NULL,&b->shared_mem);if(r!=VK_SUCCESS){close(dupfd);return r;}
 WN_RUN(vkBindBufferMemory(b->dev,b->shared,b->shared_mem,0));
#endif
 return VK_SUCCESS;
}
static VkResult winmony_native_create(WinmonyNativeImage*b,const WinmonyHandlePrefix*h,
                                      const VkImageCreateInfo*request) {
 if(!winmony_accept_handle(h)||!request||request->flags||request->imageType!=VK_IMAGE_TYPE_2D||
    request->format!=VK_FORMAT_R8G8B8A8_UNORM||request->extent.width!=(uint32_t)h->width||
    request->extent.height!=(uint32_t)h->height||request->extent.depth!=1||request->mipLevels!=1||
    request->arrayLayers!=1||request->samples!=VK_SAMPLE_COUNT_1_BIT||
    request->sharingMode!=VK_SHARING_MODE_EXCLUSIVE||request->pNext)return VK_ERROR_FORMAT_NOT_SUPPORTED;
 b->fd=fcntl(h->fd,F_DUPFD_CLOEXEC,0);if(b->fd<0)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 b->width=h->width;b->height=h->height;b->rowpixels=h->stride/4;b->owns_image=1;
 WN(vkCreateImage);WN(vkGetImageMemoryRequirements);WN(vkAllocateMemory);WN(vkBindImageMemory);
 WN(vkCreateBuffer);WN(vkGetBufferMemoryRequirements);WN(vkBindBufferMemory);
 VkImageCreateInfo ci=*request;ci.tiling=VK_IMAGE_TILING_OPTIMAL;
 ci.usage|=VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT;
 WN_RUN(vkCreateImage(b->dev,&ci,NULL,&b->image));VkMemoryRequirements req;
 vkGetImageMemoryRequirements(b->dev,b->image,&req);
 uint32_t mi=winmony_memtype(b,req.memoryTypeBits,0);if(mi==UINT32_MAX)return VK_ERROR_FEATURE_NOT_PRESENT;
 VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mi};
 WN_RUN(vkAllocateMemory(b->dev,&ma,NULL,&b->image_mem));
 WN_RUN(vkBindImageMemory(b->dev,b->image,b->image_mem,0));
 b->layout=ci.initialLayout;return winmony_native_stage(b,h);
}


#ifdef WINMONY_MESA_LAVAPIPE
static VkResult winmony_mesa_copy_shared(WinmonyNativeImage*b,int upload){
 if(b->fd<0||!b->shared_mem||!b->rowpixels||!b->height)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 uint64_t total=(uint64_t)b->rowpixels*4*b->height;
 if(!total||total>128ull*1024*1024)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 struct stat st;if(fstat(b->fd,&st)||(uint64_t)st.st_size<total)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 WN(vkMapMemory);WN(vkUnmapMemory);void*ptr=NULL;
 VkResult r=vkMapMemory(b->dev,b->shared_mem,0,total,0,&ptr);if(r!=VK_SUCCESS)return r;
 uint64_t done=0;while(done<total){size_t count=(size_t)(total-done);if(count>1048576)count=1048576;
  ssize_t n=upload?pread(b->fd,(char*)ptr+done,count,(off_t)done):pwrite(b->fd,(char*)ptr+done,count,(off_t)done);
  if(n<0&&errno==EINTR)continue;if(n<=0){r=VK_ERROR_INVALID_EXTERNAL_HANDLE;break;}done+=(size_t)n;
 }
 vkUnmapMemory(b->dev,b->shared_mem);
 if(r==VK_SUCCESS)fprintf(stderr,"WINMONY_MESA_CPU_COPY_DONE upload=%d bytes=%llu\n",upload,(unsigned long long)done);
 return r;
}
#endif
/* upload=1 copies real native contents to the image; upload=0 copies the
 * actual completed image to its shared buffer. The caller supplies the known
 * image layout at this synchronization boundary. Never modifies a protected image.
 * For now, queue wait is deliberate: release fd=-1 is valid only after the
 * real queue completed. This is a baseline, not a claim of GPU acceleration.
 */
static VkResult winmony_native_transfer(WinmonyNativeImage*b,int upload,
 VkImageLayout old_layout,VkImageLayout final_layout,uint32_t wait_count,
 const VkSemaphore*waits,VkSemaphore signal,VkFence fence) {
 if(!b->queue||!b->image||!b->shared||wait_count>64||
    (wait_count&&!waits))return VK_ERROR_INITIALIZATION_FAILED;
#ifdef WINMONY_MESA_LAVAPIPE
 if(upload){VkResult copy=winmony_mesa_copy_shared(b,1);if(copy!=VK_SUCCESS)return copy;}
#endif
 WN(vkCreateCommandPool);WN(vkDestroyCommandPool);WN(vkAllocateCommandBuffers);
 WN(vkBeginCommandBuffer);WN(vkEndCommandBuffer);WN(vkCmdPipelineBarrier);
 WN(vkCmdCopyImageToBuffer);WN(vkCmdCopyBufferToImage);WN(vkQueueSubmit);WN(vkQueueWaitIdle);
 VkCommandPool pool=VK_NULL_HANDLE;VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=b->family,.flags=VK_COMMAND_POOL_CREATE_TRANSIENT_BIT};
 VkResult r=vkCreateCommandPool(b->dev,&pi,NULL,&pool);if(r!=VK_SUCCESS)return r;
 VkCommandBuffer cb;VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
 r=vkAllocateCommandBuffers(b->dev,&ca,&cb);if(r!=VK_SUCCESS)goto end;
 VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
 r=vkBeginCommandBuffer(cb,&begin);if(r!=VK_SUCCESS)goto end;
 VkImageSubresourceRange range={.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT,.levelCount=1,.layerCount=1};
 VkImageLayout transfer=upload?VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL:VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
 VkImageMemoryBarrier bar={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,.srcAccessMask=old_layout==VK_IMAGE_LAYOUT_UNDEFINED?0:VK_ACCESS_MEMORY_READ_BIT|VK_ACCESS_MEMORY_WRITE_BIT,
 .dstAccessMask=upload?VK_ACCESS_TRANSFER_WRITE_BIT:VK_ACCESS_TRANSFER_READ_BIT,.oldLayout=old_layout,.newLayout=transfer,
 .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=b->image,.subresourceRange=range};
 VkBufferMemoryBarrier bb={.sType=VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,.srcAccessMask=upload?VK_ACCESS_HOST_WRITE_BIT:0,
 .dstAccessMask=upload?VK_ACCESS_TRANSFER_READ_BIT:VK_ACCESS_TRANSFER_WRITE_BIT,.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.buffer=b->shared,.offset=0,.size=VK_WHOLE_SIZE};
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT|VK_PIPELINE_STAGE_HOST_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,1,&bb,1,&bar);
 VkBufferImageCopy copy={.bufferOffset=0,.bufferRowLength=b->rowpixels,.bufferImageHeight=b->height,.imageSubresource={.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT,.layerCount=1},.imageExtent={b->width,b->height,1}};
 if(upload)vkCmdCopyBufferToImage(cb,b->shared,b->image,transfer,1,&copy);else vkCmdCopyImageToBuffer(cb,b->image,transfer,b->shared,1,&copy);
 bar.srcAccessMask=upload?VK_ACCESS_TRANSFER_WRITE_BIT:VK_ACCESS_TRANSFER_READ_BIT;bar.dstAccessMask=VK_ACCESS_MEMORY_READ_BIT;
 bar.oldLayout=transfer;bar.newLayout=final_layout;bb.srcAccessMask=upload?VK_ACCESS_TRANSFER_READ_BIT:VK_ACCESS_TRANSFER_WRITE_BIT;bb.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT|VK_PIPELINE_STAGE_HOST_BIT,0,0,NULL,1,&bb,1,&bar);
 r=vkEndCommandBuffer(cb);if(r!=VK_SUCCESS)goto end;
 VkPipelineStageFlags stages[64];for(uint32_t k=0;k<wait_count;k++)stages[k]=VK_PIPELINE_STAGE_TRANSFER_BIT;
 VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.waitSemaphoreCount=wait_count,.pWaitSemaphores=waits,.pWaitDstStageMask=stages,.commandBufferCount=1,.pCommandBuffers=&cb,.signalSemaphoreCount=signal?1:0,.pSignalSemaphores=signal?&signal:NULL};
 r=vkQueueSubmit(b->queue,1,&si,fence);if(r!=VK_SUCCESS)goto end;
 r=vkQueueWaitIdle(b->queue);if(r==VK_SUCCESS)b->layout=final_layout;
#ifdef WINMONY_MESA_LAVAPIPE
 if(r==VK_SUCCESS&&!upload)r=winmony_mesa_copy_shared(b,0);
#endif
 end:vkDestroyCommandPool(b->dev,pool,NULL);return r;
}
static VkResult winmony_native_acquire(WinmonyNativeImage*b,int fd,VkSemaphore semaphore,VkFence fence) {
 if(fd>=0){struct pollfd p={fd,POLLIN,0};int r;do r=poll(&p,1,5000);while(r<0&&errno==EINTR);close(fd);
 if(r!=1||!(p.revents&POLLIN))return r==0?VK_TIMEOUT:VK_ERROR_INVALID_EXTERNAL_HANDLE;}
 return winmony_native_transfer(b,1,b->layout,VK_IMAGE_LAYOUT_GENERAL,0,NULL,semaphore,fence);
}
static VkResult winmony_native_release(WinmonyNativeImage*b,VkImageLayout actual_layout,
 uint32_t count,const VkSemaphore*waits,int32_t*out_fd) {
 if(!out_fd)return VK_ERROR_INITIALIZATION_FAILED;
 VkResult r=winmony_native_transfer(b,0,actual_layout,VK_IMAGE_LAYOUT_GENERAL,count,waits,VK_NULL_HANDLE,VK_NULL_HANDLE);
 if(r==VK_SUCCESS)*out_fd=-1;return r;
}
#undef WN
#undef WN_RUN
#endif
