/* Isolated guest software Vulkan test: no desktop or GPU acceleration claim. */
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#define LOAD_I(name) PFN_##name name=(PFN_##name)get(instance,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define LOAD_D(name) PFN_##name name=(PFN_##name)vkGetDeviceProcAddr(dev,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define CHECK(call) do{VkResult r=(call);if(r!=VK_SUCCESS){fprintf(stderr,"WINMONY_VK_FAILURE %s=%d\n",#call,r);return 4;}}while(0)
int main(int argc,char **argv){setvbuf(stdout,NULL,_IONBF,0); int reference=argc==2 && !strcmp(argv[1],"--reference-loader");int v12=argc==2&&!strcmp(argv[1],"--v12");int loader=reference||v12||(argc==2 && !strcmp(argv[1],"--loader")); printf("WINMONY_VK_PATH %s\n",reference?"public-reference-loader":(loader?"original-loader":"direct-icd"));fflush(stdout);
 void *h=dlopen(reference?"/system/lib64/libwinmony_reference_vulkan.so":(loader?"libvulkan.so":"/vendor/lib64/passthrough/libvk_swiftshader.so"),RTLD_NOW|RTLD_LOCAL);if(!h){fprintf(stderr,"WINMONY_VK_DLOPEN_FAIL %s\n",dlerror());return 2;}
 PFN_vkGetInstanceProcAddr get=(PFN_vkGetInstanceProcAddr)dlsym(h,loader?"vkGetInstanceProcAddr":"vk_icdGetInstanceProcAddr");if(!get)return 3;VkInstance instance=VK_NULL_HANDLE;
 PFN_vkEnumerateInstanceVersion ver=(PFN_vkEnumerateInstanceVersion)get(instance,"vkEnumerateInstanceVersion");uint32_t actual=VK_API_VERSION_1_0;if(ver)CHECK(ver(&actual));printf("WINMONY_VK_ADVERTISED_API %u\n",actual);LOAD_I(vkCreateInstance); VkApplicationInfo ai={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="Winmony probe",.apiVersion=v12?VK_API_VERSION_1_2:VK_API_VERSION_1_0};const char *ext="VK_KHR_get_physical_device_properties2";VkInstanceCreateInfo ii={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&ai,.enabledExtensionCount=v12?1:0,.ppEnabledExtensionNames=v12?&ext:NULL};CHECK(vkCreateInstance(&ii,0,&instance));
 LOAD_I(vkEnumeratePhysicalDevices);LOAD_I(vkGetPhysicalDeviceProperties);LOAD_I(vkGetPhysicalDeviceQueueFamilyProperties);LOAD_I(vkGetPhysicalDeviceMemoryProperties);LOAD_I(vkCreateDevice);LOAD_I(vkGetDeviceProcAddr);
 uint32_t n=1;VkPhysicalDevice phy;CHECK(vkEnumeratePhysicalDevices(instance,&n,&phy));if(!n)return 5;VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(phy,&props);printf("WINMONY_VK_DEVICE %s type=%u api=%u\n",props.deviceName,props.deviceType,props.apiVersion);fflush(stdout);if(!strstr(props.deviceName,"SwiftShader")||props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU){fprintf(stderr,"WINMONY_VK_UNEXPECTED_BACKEND\n");return 7;}
 VkQueueFamilyProperties qp[32];n=32;vkGetPhysicalDeviceQueueFamilyProperties(phy,&n,qp);uint32_t q=0;while(q<n&&!(qp[q].queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_TRANSFER_BIT)))q++;if(q==n)return 5;float priority=1;VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=q,.queueCount=1,.pQueuePriorities=&priority};VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};const char *dev_ext="VK_KHR_external_memory_fd";di.enabledExtensionCount=1;di.ppEnabledExtensionNames=&dev_ext;VkDevice dev;CHECK(vkCreateDevice(phy,&di,0,&dev));

 LOAD_I(vkGetPhysicalDeviceImageFormatProperties2);
 LOAD_D(vkGetDeviceQueue);LOAD_D(vkCreateImage);LOAD_D(vkGetImageMemoryRequirements);LOAD_D(vkGetImageSubresourceLayout);LOAD_D(vkCreateBuffer);LOAD_D(vkGetBufferMemoryRequirements);LOAD_D(vkBindBufferMemory);LOAD_D(vkDestroyBuffer);LOAD_D(vkCmdCopyImageToBuffer);
 LOAD_D(vkAllocateMemory);LOAD_D(vkBindImageMemory);LOAD_D(vkCreateCommandPool);LOAD_D(vkAllocateCommandBuffers);LOAD_D(vkBeginCommandBuffer);LOAD_D(vkCmdPipelineBarrier);LOAD_D(vkCmdClearColorImage);LOAD_D(vkEndCommandBuffer);LOAD_D(vkQueueSubmit);LOAD_D(vkQueueWaitIdle);LOAD_D(vkDestroyCommandPool);LOAD_D(vkDestroyImage);LOAD_D(vkFreeMemory);LOAD_D(vkDestroyDevice);LOAD_I(vkDestroyInstance);
 const uint32_t W=1280,H=800;
 VkPhysicalDeviceExternalImageFormatInfo extinfo={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT};
 VkPhysicalDeviceImageFormatInfo2 query={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2,.pNext=NULL,.format=VK_FORMAT_R8G8B8A8_UNORM,.type=VK_IMAGE_TYPE_2D,.tiling=VK_IMAGE_TILING_OPTIMAL,.usage=VK_IMAGE_USAGE_TRANSFER_DST_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_SAMPLED_BIT};
 VkExternalImageFormatProperties eprops={.sType=VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES};
 VkImageFormatProperties2 props2={.sType=VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2};
 puts("WINMONY_STAGE_QUERY_IMAGE");CHECK(vkGetPhysicalDeviceImageFormatProperties2(phy,&query,&props2));
printf("WINMONY_OPTIMAL_IMAGE_SUPPORTED\n");
 VkImageCreateInfo ii2={.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,.imageType=VK_IMAGE_TYPE_2D,.format=VK_FORMAT_R8G8B8A8_UNORM,.extent={W,H,1},.mipLevels=1,.arrayLayers=1,.samples=VK_SAMPLE_COUNT_1_BIT,.tiling=VK_IMAGE_TILING_OPTIMAL,.usage=query.usage,.sharingMode=VK_SHARING_MODE_EXCLUSIVE,.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED};
 VkImage im;puts("WINMONY_STAGE_CREATE_IMAGE");CHECK(vkCreateImage(dev,&ii2,0,&im));VkMemoryRequirements req;vkGetImageMemoryRequirements(dev,im,&req);
 VkPhysicalDeviceMemoryProperties mp;vkGetPhysicalDeviceMemoryProperties(phy,&mp);uint32_t mi=0;
 while(mi<mp.memoryTypeCount&&!(req.memoryTypeBits&(1u<<mi)))mi++;if(mi==mp.memoryTypeCount)return 5;
 VkMemoryAllocateInfo image_ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mi};VkDeviceMemory image_mem;CHECK(vkAllocateMemory(dev,&image_ma,0,&image_mem));CHECK(vkBindImageMemory(dev,im,image_mem,0));puts("WINMONY_STAGE_IMAGE_BIND_OK");
 VkExternalMemoryBufferCreateInfo eb={.sType=VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT};
 VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.pNext=&eb,.size=(uint64_t)W*H*4,.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};VkBuffer buffer;CHECK(vkCreateBuffer(dev,&bi,0,&buffer));vkGetBufferMemoryRequirements(dev,buffer,&req);
 uint64_t size=(req.size+4095)&~4095ULL;int fd=(int)syscall(SYS_memfd_create,"winmony-image-stage",1);if(fd<0||ftruncate(fd,(off_t)size))return 9;
 mi=0;while(mi<mp.memoryTypeCount&&(!(req.memoryTypeBits&(1u<<mi))||(mp.memoryTypes[mi].propertyFlags&VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)==0))mi++;if(mi==mp.memoryTypeCount)return 5;
 int dupfd=fcntl(fd,F_DUPFD_CLOEXEC,0);if(dupfd<0)return 9;
 VkImportMemoryFdInfoKHR import={.sType=VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT,.fd=dupfd};
 VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.pNext=&import,.allocationSize=size,.memoryTypeIndex=mi};
 VkDeviceMemory mem;VkResult ar=vkAllocateMemory(dev,&ma,0,&mem);if(ar!=VK_SUCCESS){close(dupfd);return 9;}CHECK(vkBindBufferMemory(dev,buffer,mem,0));puts("WINMONY_STAGE_SHARED_BUFFER_BIND_OK");
 VkQueue queue;vkGetDeviceQueue(dev,q,0,&queue);
 VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=q};VkCommandPool pool;CHECK(vkCreateCommandPool(dev,&pi,0,&pool));
 VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
 VkCommandBuffer cb;CHECK(vkAllocateCommandBuffers(dev,&ca,&cb));VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};CHECK(vkBeginCommandBuffer(cb,&begin));
 VkImageSubresourceRange range={.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT,.baseMipLevel=0,.levelCount=1,.baseArrayLayer=0,.layerCount=1};
 VkImageMemoryBarrier bar={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,.srcAccessMask=0,.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.oldLayout=VK_IMAGE_LAYOUT_UNDEFINED,.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=im,.subresourceRange=range};
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,0,NULL,1,&bar);
 VkClearColorValue color={.float32={0.125f,0.25f,0.5f,1.0f}};puts("WINMONY_STAGE_RECORD_CLEAR");vkCmdClearColorImage(cb,im,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,&color,1,&range);puts("WINMONY_STAGE_CLEAR_RECORDED");
 bar.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;bar.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;bar.oldLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;bar.newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,0,NULL,1,&bar);
 VkBufferImageCopy copy={.bufferOffset=0,.bufferRowLength=W,.bufferImageHeight=H,.imageSubresource={.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT,.mipLevel=0,.baseArrayLayer=0,.layerCount=1},.imageExtent={W,H,1}};
 vkCmdCopyImageToBuffer(cb,im,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,buffer,1,&copy);puts("WINMONY_STAGE_COPY_RECORDED");
 VkBufferMemoryBarrier bb={.sType=VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.dstAccessMask=VK_ACCESS_HOST_READ_BIT,.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.buffer=buffer,.offset=0,.size=VK_WHOLE_SIZE};
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,0,NULL,1,&bb,0,NULL);
 CHECK(vkEndCommandBuffer(cb));VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cb};puts("WINMONY_STAGE_SUBMIT");CHECK(vkQueueSubmit(queue,1,&si,VK_NULL_HANDLE));puts("WINMONY_STAGE_SUBMITTED");CHECK(vkQueueWaitIdle(queue));puts("WINMONY_STAGE_IDLE");
 unsigned char row[1280*4];uint64_t verified=0;
 for(uint32_t y=0;y<H;y++){if(pread(fd,row,sizeof row,(off_t)y*W*4)!=sizeof row)return 10;for(uint32_t x=0;x<W;x++){unsigned char *p=row+x*4;if(p[0]<31||p[0]>33||p[1]<63||p[1]>65||p[2]<127||p[2]>129||p[3]!=255){fprintf(stderr,"WINMONY_REAL_IMAGE_PIXEL_MISMATCH x=%u y=%u rgba=%u,%u,%u,%u\n",x,y,p[0],p[1],p[2],p[3]);return 10;}verified++;}}
 printf("WINMONY_STAGED_RGBA_IMAGE_EXECUTION_OK pixels=%llu\n",(unsigned long long)verified);
 vkDestroyCommandPool(dev,pool,0);vkDestroyImage(dev,im,0);vkFreeMemory(dev,image_mem,0);vkDestroyBuffer(dev,buffer,0);vkFreeMemory(dev,mem,0);close(fd);vkDestroyDevice(dev,0);vkDestroyInstance(instance,0);dlclose(h);return 0;
}
