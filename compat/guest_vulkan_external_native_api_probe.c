/* Isolated guest software Vulkan test: no desktop or GPU acceleration claim. */
#define VK_NO_PROTOTYPES
#define VK_USE_PLATFORM_OHOS 1
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#include "winmony_native_buffer_bridge.h"
#define LOAD_I(name) PFN_##name name=(PFN_##name)get(instance,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define LOAD_D(name) PFN_##name name=(PFN_##name)vkGetDeviceProcAddr(dev,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define CHECK(call) do{VkResult r=(call);if(r!=VK_SUCCESS){fprintf(stderr,"WINMONY_VK_FAILURE %s=%d\n",#call,r);return 4;}}while(0)
int main(int argc,char **argv){setvbuf(stdout,NULL,_IONBF,0); int reference=argc==2 && !strcmp(argv[1],"--reference-loader");int v12=argc==2&&!strcmp(argv[1],"--v12");int loader=reference||v12||(argc==2 && !strcmp(argv[1],"--loader")); printf("WINMONY_VK_PATH %s\n",reference?"public-reference-loader":(loader?"original-loader":"direct-icd"));fflush(stdout);
#ifdef WINMONY_MESA_LAVAPIPE
 v12=1;loader=1;
 void *h=dlopen("/system/lib64/libwinmony_mesa_vulkan.so",RTLD_NOW|RTLD_LOCAL);
#else
 void *h=dlopen(reference?"/system/lib64/libwinmony_reference_vulkan.so":(loader?"libvulkan.so":"/vendor/lib64/passthrough/libvk_swiftshader.so"),RTLD_NOW|RTLD_LOCAL);
#endif
if(!h){fprintf(stderr,"WINMONY_VK_DLOPEN_FAIL %s\n",dlerror());return 2;}
 PFN_vkGetInstanceProcAddr get=(PFN_vkGetInstanceProcAddr)dlsym(h,loader?"vkGetInstanceProcAddr":"vk_icdGetInstanceProcAddr");if(!get)return 3;VkInstance instance=VK_NULL_HANDLE;
 PFN_vkEnumerateInstanceVersion ver=(PFN_vkEnumerateInstanceVersion)get(instance,"vkEnumerateInstanceVersion");uint32_t actual=VK_API_VERSION_1_0;if(ver)CHECK(ver(&actual));printf("WINMONY_VK_ADVERTISED_API %u\n",actual);LOAD_I(vkCreateInstance); VkApplicationInfo ai={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="Winmony probe",.apiVersion=v12?VK_API_VERSION_1_2:VK_API_VERSION_1_0};const char *ext="VK_KHR_get_physical_device_properties2";VkInstanceCreateInfo ii={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&ai,.enabledExtensionCount=v12?1:0,.ppEnabledExtensionNames=v12?&ext:NULL};CHECK(vkCreateInstance(&ii,0,&instance));
 LOAD_I(vkEnumeratePhysicalDevices);LOAD_I(vkGetPhysicalDeviceProperties);LOAD_I(vkGetPhysicalDeviceQueueFamilyProperties);LOAD_I(vkGetPhysicalDeviceMemoryProperties);LOAD_I(vkCreateDevice);LOAD_I(vkGetDeviceProcAddr);
 uint32_t n=1;VkPhysicalDevice phy;CHECK(vkEnumeratePhysicalDevices(instance,&n,&phy));if(!n)return 5;VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(phy,&props);printf("WINMONY_VK_DEVICE %s type=%u api=%u\n",props.deviceName,props.deviceType,props.apiVersion);fflush(stdout);if(!strstr(props.deviceName,
#ifdef WINMONY_MESA_LAVAPIPE
 "llvmpipe"
#else
 "SwiftShader"
#endif
 )||props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU){fprintf(stderr,"WINMONY_VK_UNEXPECTED_BACKEND\n");return 7;}
 VkQueueFamilyProperties qp[32];n=32;vkGetPhysicalDeviceQueueFamilyProperties(phy,&n,qp);uint32_t q=0;while(q<n&&!(qp[q].queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_TRANSFER_BIT)))q++;if(q==n)return 5;float priority=1;VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=q,.queueCount=1,.pQueuePriorities=&priority};VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};const char *dev_ext[]={"VK_OHOS_native_buffer","VK_OHOS_external_memory"};di.enabledExtensionCount=2;di.ppEnabledExtensionNames=dev_ext;VkDevice dev;CHECK(vkCreateDevice(phy,&di,0,&dev));


 LOAD_I(vkGetPhysicalDeviceImageFormatProperties2);
 VkPhysicalDeviceExternalImageFormatInfo ex={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OH_NATIVE_BUFFER_BIT_OHOS};
 VkPhysicalDeviceImageFormatInfo2 query={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2,.pNext=&ex,.format=VK_FORMAT_R8G8B8A8_UNORM,.type=VK_IMAGE_TYPE_2D,.tiling=VK_IMAGE_TILING_OPTIMAL,.usage=VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT|VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_SAMPLED_BIT};
 VkExternalImageFormatProperties extprops={.sType=VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES};
 VkNativeBufferUsageOHOS usageq={.sType=VK_STRUCTURE_TYPE_NATIVE_BUFFER_USAGE_OHOS,.pNext=&extprops};VkImageFormatProperties2 resultp={.sType=VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2,.pNext=&usageq};
 CHECK(vkGetPhysicalDeviceImageFormatProperties2(phy,&query,&resultp));
 if(!(extprops.externalMemoryProperties.externalMemoryFeatures&VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT)||extprops.externalMemoryProperties.externalMemoryFeatures&VK_EXTERNAL_MEMORY_FEATURE_EXPORTABLE_BIT)return 9;
 puts("WINMONY_NATIVE_EXTERNAL_IMAGE_QUERY_VERIFIED");
 LOAD_D(vkGetNativeBufferPropertiesOHOS);VkNativeBufferPropertiesOHOS invalid_props={.sType=VK_STRUCTURE_TYPE_NATIVE_BUFFER_PROPERTIES_OHOS};
 if(vkGetNativeBufferPropertiesOHOS(dev,NULL,&invalid_props)!=VK_ERROR_INVALID_EXTERNAL_HANDLE)return 9;
 const uint32_t W=1280,H=800;const uint64_t size=(uint64_t)W*H*4+8192;
 int fd=(int)syscall(SYS_memfd_create,"winmony-frame",1);if(fd<0||ftruncate(fd,(off_t)size))return 9;
 unsigned char row[1280*4];for(uint32_t x=0;x<W;x++){row[4*x]=17;row[4*x+1]=33;row[4*x+2]=66;row[4*x+3]=255;}
 for(uint32_t y=0;y<H;y++)if(pwrite(fd,row,sizeof row,(off_t)y*W*4)!=sizeof row)return 9;
 WinmonyHandlePrefix hnd={.fd=fd,.width=W,.height=H,.stride=W*4,.size=W*H*4,.format=12,.usage=8|256|512};
 WinmonyHandlePrefix invalid=hnd;invalid.usage|=1ull<<63;if(winmony_accept_handle(&invalid))return 9;
 if(!winmony_accept_handle(&hnd)){puts("WINMONY_REAL_HANDLE_REJECTED");return 9;}
 VkQueue queue;LOAD_D(vkGetDeviceQueue);vkGetDeviceQueue(dev,q,0,&queue);
 LOAD_D(vkCreateImage);LOAD_D(vkDestroyImage);LOAD_D(vkGetSwapchainGrallocUsageOHOS);LOAD_D(vkAcquireImageOHOS);LOAD_D(vkQueueSignalReleaseImageOHOS);
 uint64_t usage=0;CHECK(vkGetSwapchainGrallocUsageOHOS(dev,VK_FORMAT_R8G8B8A8_UNORM,VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT,&usage));hnd.usage=usage;
 VkNativeBufferOHOS native={.sType=VK_STRUCTURE_TYPE_NATIVE_BUFFER_OHOS,.handle=(struct OHBufferHandle*)&hnd};
 VkImageCreateInfo request={.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,.pNext=&native,.imageType=VK_IMAGE_TYPE_2D,.format=VK_FORMAT_R8G8B8A8_UNORM,.extent={W,H,1},.mipLevels=1,.arrayLayers=1,.samples=VK_SAMPLE_COUNT_1_BIT,.tiling=VK_IMAGE_TILING_OPTIMAL,.usage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_SAMPLED_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE,.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED};
 VkImage image;CHECK(vkCreateImage(dev,&request,NULL,&image));puts("WINMONY_NATIVE_API_RESOURCE_CREATED");
 CHECK(vkAcquireImageOHOS(dev,image,-1,VK_NULL_HANDLE,VK_NULL_HANDLE));
 // Deliberately change shared memory after upload. Release must restore the
 // real image contents, proving the upload was not a no-op.
 memset(row,0,sizeof row);for(uint32_t y=0;y<H;y++)if(pwrite(fd,row,sizeof row,(off_t)y*W*4)!=sizeof row)return 9;
 int32_t fence=123;CHECK(vkQueueSignalReleaseImageOHOS(queue,0,NULL,image,&fence));if(fence!=-1)return 9;
 for(uint32_t y=0;y<H;y++){if(pread(fd,row,sizeof row,(off_t)y*W*4)!=sizeof row)return 9;for(uint32_t x=0;x<W;x++)if(row[x*4]!=17||row[x*4+1]!=33||row[x*4+2]!=66||row[x*4+3]!=255)return 10;}
 puts("WINMONY_NATIVE_API_UPLOAD_RELEASE_VERIFIED pixels=1024000");
 LOAD_D(vkCreateCommandPool);LOAD_D(vkAllocateCommandBuffers);LOAD_D(vkBeginCommandBuffer);LOAD_D(vkCmdPipelineBarrier);LOAD_D(vkCmdClearColorImage);LOAD_D(vkEndCommandBuffer);LOAD_D(vkQueueSubmit);LOAD_D(vkQueueWaitIdle);LOAD_D(vkDestroyCommandPool);LOAD_D(vkDestroyDevice);LOAD_I(vkDestroyInstance);
 VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=q};VkCommandPool pool;CHECK(vkCreateCommandPool(dev,&pi,0,&pool));
 VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};VkCommandBuffer cb;CHECK(vkAllocateCommandBuffers(dev,&ca,&cb));
 VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};CHECK(vkBeginCommandBuffer(cb,&begin));
 VkImageSubresourceRange range={.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT,.levelCount=1,.layerCount=1};
 VkImageMemoryBarrier bar={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,.srcAccessMask=VK_ACCESS_MEMORY_READ_BIT,.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.oldLayout=VK_IMAGE_LAYOUT_GENERAL,.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=image,.subresourceRange=range};
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,NULL,0,NULL,1,&bar);
 VkClearColorValue color={.float32={0.125f,0.25f,0.5f,1.0f}};vkCmdClearColorImage(cb,image,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,&color,1,&range);
 bar.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;bar.dstAccessMask=VK_ACCESS_MEMORY_READ_BIT;bar.oldLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;bar.newLayout=VK_IMAGE_LAYOUT_GENERAL;
 vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,0,0,NULL,0,NULL,1,&bar);CHECK(vkEndCommandBuffer(cb));
 VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cb};CHECK(vkQueueSubmit(queue,1,&si,VK_NULL_HANDLE));CHECK(vkQueueWaitIdle(queue));
 CHECK(vkQueueSignalReleaseImageOHOS(queue,0,NULL,image,&fence));
 for(uint32_t y=0;y<H;y++){if(pread(fd,row,sizeof row,(off_t)y*W*4)!=sizeof row)return 9;for(uint32_t x=0;x<W;x++){unsigned char *c=row+x*4;if(c[0]<31||c[0]>33||c[1]<63||c[1]>65||c[2]<127||c[2]>129||c[3]!=255)return 10;}}
 puts("WINMONY_NATIVE_API_RENDER_RELEASE_VERIFIED pixels=1024000");
 vkDestroyCommandPool(dev,pool,0);vkDestroyImage(dev,image,NULL);close(fd);vkDestroyDevice(dev,0);vkDestroyInstance(instance,0);dlclose(h);return 0;
}
