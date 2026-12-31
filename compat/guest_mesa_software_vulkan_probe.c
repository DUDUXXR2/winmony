/* Actual Mesa Lavapipe Vulkan CPU fallback test, adapted from the repository's independent software ICD probe. No original desktop or GPU acceleration claim. */
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define LOAD_I(name) PFN_##name name=(PFN_##name)get(instance,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define LOAD_D(name) PFN_##name name=(PFN_##name)vkGetDeviceProcAddr(dev,#name); if(!name){fprintf(stderr,"WINMONY_VK_MISSING %s\n",#name);return 3;}
#define CHECK(call) do{VkResult r=(call);if(r!=VK_SUCCESS){fprintf(stderr,"WINMONY_VK_FAILURE %s=%d\n",#call,r);return 4;}}while(0)
int main(void){ int v12=1,loader=0;
 printf("WINMONY_VK_PATH mesa-lavapipe-direct-icd\n");fflush(stdout);
#ifdef WINMONY_ORIGINAL_MESA
 void *thread_symbol=dlsym(RTLD_DEFAULT,"pthread_self");
 if(!thread_symbol){fprintf(stderr,"WINMONY_MESA_ORIGINAL_THREAD_SYMBOL_MISSING\n");return 2;}
 /* Guard is a normal direct DT_NEEDED on the RAM copy, not RTLD_GLOBAL leakage. */
 void *h=dlopen("/system/lib64/winmony-mesa/libvulkan_lvp.so",RTLD_NOW|RTLD_LOCAL);
 if(h&&dlsym(RTLD_DEFAULT,"pthread_self")!=thread_symbol){fprintf(stderr,"WINMONY_MESA_C_RUNTIME_CHANGED\n");return 2;}
#else
 void *h=dlopen("libvulkan_lvp.so",RTLD_NOW|RTLD_LOCAL);
#endif
if(!h){fprintf(stderr,"WINMONY_VK_DLOPEN_FAIL %s\n",dlerror());return 2;}
 typedef VkResult (VKAPI_PTR *Negotiate)(uint32_t*);
 Negotiate negotiate=(Negotiate)dlsym(h,"vk_icdNegotiateLoaderICDInterfaceVersion");
 uint32_t iface=5;if(!negotiate)return 3;CHECK(negotiate(&iface));printf("WINMONY_VK_ICD_INTERFACE %u\n",iface);if(iface!=5)return 3;
 PFN_vkGetInstanceProcAddr get=(PFN_vkGetInstanceProcAddr)dlsym(h,loader?"vkGetInstanceProcAddr":"vk_icdGetInstanceProcAddr");if(!get)return 3;VkInstance instance=VK_NULL_HANDLE;
 PFN_vkEnumerateInstanceVersion ver=(PFN_vkEnumerateInstanceVersion)get(instance,"vkEnumerateInstanceVersion");uint32_t actual=VK_API_VERSION_1_0;if(ver)CHECK(ver(&actual));printf("WINMONY_VK_ADVERTISED_API %u\n",actual);LOAD_I(vkCreateInstance); VkApplicationInfo ai={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="Winmony probe",.apiVersion=v12?VK_API_VERSION_1_2:VK_API_VERSION_1_0};const char *ext="VK_KHR_get_physical_device_properties2";VkInstanceCreateInfo ii={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&ai,.enabledExtensionCount=v12?1:0,.ppEnabledExtensionNames=v12?&ext:NULL};CHECK(vkCreateInstance(&ii,0,&instance));
 LOAD_I(vkEnumeratePhysicalDevices);LOAD_I(vkEnumerateDeviceExtensionProperties);LOAD_I(vkGetPhysicalDeviceProperties);LOAD_I(vkGetPhysicalDeviceQueueFamilyProperties);LOAD_I(vkGetPhysicalDeviceMemoryProperties);LOAD_I(vkCreateDevice);LOAD_I(vkGetDeviceProcAddr);
 uint32_t n=1;VkPhysicalDevice phy;CHECK(vkEnumeratePhysicalDevices(instance,&n,&phy));if(!n)return 5;VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(phy,&props);printf("WINMONY_VK_DEVICE %s type=%u api=%u\n",props.deviceName,props.deviceType,props.apiVersion);fflush(stdout);if(!strstr(props.deviceName,"llvmpipe")||props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU){fprintf(stderr,"WINMONY_VK_UNEXPECTED_BACKEND\n");return 7;}
 uint32_t nExt=0;CHECK(vkEnumerateDeviceExtensionProperties(phy,NULL,&nExt,NULL));
 if(nExt>512)return 6;VkExtensionProperties ex[512];CHECK(vkEnumerateDeviceExtensionProperties(phy,NULL,&nExt,ex));
 unsigned extfd=0,semfd=0;for(uint32_t j=0;j<nExt;j++){if(!strcmp(ex[j].extensionName,"VK_KHR_external_memory_fd"))extfd=1;if(!strcmp(ex[j].extensionName,"VK_KHR_external_semaphore_fd"))semfd=1;}
 printf("WINMONY_MESA_DEVICE_EXTENSIONS external_memory_fd=%u external_semaphore_fd=%u\n",extfd,semfd);
 VkQueueFamilyProperties qp[32];n=32;vkGetPhysicalDeviceQueueFamilyProperties(phy,&n,qp);uint32_t q=0;while(q<n&&!(qp[q].queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_TRANSFER_BIT)))q++;if(q==n)return 5;float priority=1;VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=q,.queueCount=1,.pQueuePriorities=&priority};VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};VkDevice dev;CHECK(vkCreateDevice(phy,&di,0,&dev));
 LOAD_D(vkGetDeviceQueue);LOAD_D(vkCreateBuffer);LOAD_D(vkGetBufferMemoryRequirements);LOAD_D(vkAllocateMemory);LOAD_D(vkBindBufferMemory);LOAD_D(vkCreateCommandPool);LOAD_D(vkAllocateCommandBuffers);LOAD_D(vkBeginCommandBuffer);LOAD_D(vkCmdFillBuffer);LOAD_D(vkEndCommandBuffer);LOAD_D(vkQueueSubmit);LOAD_D(vkQueueWaitIdle);LOAD_D(vkMapMemory);LOAD_D(vkUnmapMemory);LOAD_D(vkDestroyCommandPool);LOAD_D(vkDestroyBuffer);LOAD_D(vkFreeMemory);LOAD_D(vkDestroyDevice);LOAD_I(vkDestroyInstance);
 VkQueue queue;vkGetDeviceQueue(dev,q,0,&queue);VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.size=4096,.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};VkBuffer buf;CHECK(vkCreateBuffer(dev,&bi,0,&buf));VkMemoryRequirements req;vkGetBufferMemoryRequirements(dev,buf,&req);VkPhysicalDeviceMemoryProperties mp;vkGetPhysicalDeviceMemoryProperties(phy,&mp);uint32_t mi=0;while(mi<mp.memoryTypeCount&&(!(req.memoryTypeBits&(1u<<mi))||(mp.memoryTypes[mi].propertyFlags&(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))!=(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)))mi++;if(mi==mp.memoryTypeCount)return 5;VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mi};VkDeviceMemory mem;CHECK(vkAllocateMemory(dev,&ma,0,&mem));CHECK(vkBindBufferMemory(dev,buf,mem,0));
 VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=q};VkCommandPool pool;CHECK(vkCreateCommandPool(dev,&pi,0,&pool));VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};VkCommandBuffer cb;CHECK(vkAllocateCommandBuffers(dev,&ca,&cb));VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};CHECK(vkBeginCommandBuffer(cb,&begin));vkCmdFillBuffer(cb,buf,0,4096,0x325a9c17);CHECK(vkEndCommandBuffer(cb));VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cb};CHECK(vkQueueSubmit(queue,1,&si,VK_NULL_HANDLE));CHECK(vkQueueWaitIdle(queue));void *m;CHECK(vkMapMemory(dev,mem,0,4096,0,&m));for(unsigned k=0;k<1024;k++)if(((uint32_t*)m)[k]!=0x325a9c17){fprintf(stderr,"WINMONY_VK_READBACK_FAIL\n");return 6;}vkUnmapMemory(dev,mem);printf("WINMONY_GUEST_VULKAN_EXECUTION_OK bytes=4096\n");fflush(stdout);vkDestroyCommandPool(dev,pool,0);vkDestroyBuffer(dev,buf,0);vkFreeMemory(dev,mem,0);vkDestroyDevice(dev,0);vkDestroyInstance(instance,0);dlclose(h);return 0;
}