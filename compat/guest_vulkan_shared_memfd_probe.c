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
int main(int argc,char **argv){ int reference=argc==2 && !strcmp(argv[1],"--reference-loader");int v12=argc==2&&!strcmp(argv[1],"--v12");int loader=reference||v12||(argc==2 && !strcmp(argv[1],"--loader")); printf("WINMONY_VK_PATH %s\n",reference?"public-reference-loader":(loader?"original-loader":"direct-icd"));fflush(stdout);
 void *h=dlopen(reference?"/system/lib64/libwinmony_reference_vulkan.so":(loader?"libvulkan.so":"/vendor/lib64/passthrough/libvk_swiftshader.so"),RTLD_NOW|RTLD_LOCAL);if(!h){fprintf(stderr,"WINMONY_VK_DLOPEN_FAIL %s\n",dlerror());return 2;}
 PFN_vkGetInstanceProcAddr get=(PFN_vkGetInstanceProcAddr)dlsym(h,loader?"vkGetInstanceProcAddr":"vk_icdGetInstanceProcAddr");if(!get)return 3;VkInstance instance=VK_NULL_HANDLE;
 PFN_vkEnumerateInstanceVersion ver=(PFN_vkEnumerateInstanceVersion)get(instance,"vkEnumerateInstanceVersion");uint32_t actual=VK_API_VERSION_1_0;if(ver)CHECK(ver(&actual));printf("WINMONY_VK_ADVERTISED_API %u\n",actual);LOAD_I(vkCreateInstance); VkApplicationInfo ai={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="Winmony probe",.apiVersion=v12?VK_API_VERSION_1_2:VK_API_VERSION_1_0};const char *ext="VK_KHR_get_physical_device_properties2";VkInstanceCreateInfo ii={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&ai,.enabledExtensionCount=v12?1:0,.ppEnabledExtensionNames=v12?&ext:NULL};CHECK(vkCreateInstance(&ii,0,&instance));
 LOAD_I(vkEnumeratePhysicalDevices);LOAD_I(vkGetPhysicalDeviceProperties);LOAD_I(vkGetPhysicalDeviceQueueFamilyProperties);LOAD_I(vkGetPhysicalDeviceMemoryProperties);LOAD_I(vkCreateDevice);LOAD_I(vkGetDeviceProcAddr);
 uint32_t n=1;VkPhysicalDevice phy;CHECK(vkEnumeratePhysicalDevices(instance,&n,&phy));if(!n)return 5;VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(phy,&props);printf("WINMONY_VK_DEVICE %s type=%u api=%u\n",props.deviceName,props.deviceType,props.apiVersion);fflush(stdout);if(!strstr(props.deviceName,"SwiftShader")||props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU){fprintf(stderr,"WINMONY_VK_UNEXPECTED_BACKEND\n");return 7;}
 VkQueueFamilyProperties qp[32];n=32;vkGetPhysicalDeviceQueueFamilyProperties(phy,&n,qp);uint32_t q=0;while(q<n&&!(qp[q].queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_TRANSFER_BIT)))q++;if(q==n)return 5;float priority=1;VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=q,.queueCount=1,.pQueuePriorities=&priority};VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};const char *dev_ext="VK_EXT_external_memory_host";di.enabledExtensionCount=1;di.ppEnabledExtensionNames=&dev_ext;VkDevice dev;CHECK(vkCreateDevice(phy,&di,0,&dev));
 LOAD_D(vkGetDeviceQueue);LOAD_D(vkCreateBuffer);LOAD_D(vkGetBufferMemoryRequirements);LOAD_D(vkAllocateMemory);LOAD_D(vkBindBufferMemory);LOAD_D(vkCreateCommandPool);LOAD_D(vkAllocateCommandBuffers);LOAD_D(vkBeginCommandBuffer);LOAD_D(vkCmdFillBuffer);LOAD_D(vkEndCommandBuffer);LOAD_D(vkQueueSubmit);LOAD_D(vkQueueWaitIdle);LOAD_D(vkMapMemory);LOAD_D(vkUnmapMemory);LOAD_D(vkDestroyCommandPool);LOAD_D(vkDestroyBuffer);LOAD_D(vkFreeMemory);LOAD_D(vkDestroyDevice);LOAD_I(vkDestroyInstance);
 VkQueue queue;vkGetDeviceQueue(dev,q,0,&queue);VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.size=4096,.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};VkExternalMemoryBufferCreateInfo eb={.sType=VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT};bi.pNext=&eb;VkBuffer buf;CHECK(vkCreateBuffer(dev,&bi,0,&buf));VkMemoryRequirements req;vkGetBufferMemoryRequirements(dev,buf,&req);LOAD_I(vkGetPhysicalDeviceProperties2);
 LOAD_D(vkGetMemoryHostPointerPropertiesEXT);
 VkPhysicalDeviceExternalMemoryHostPropertiesEXT hp={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_MEMORY_HOST_PROPERTIES_EXT};
 VkPhysicalDeviceProperties2 p2={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2,.pNext=&hp};
 vkGetPhysicalDeviceProperties2(phy,&p2);
 printf("WINMONY_HOST_POINTER_ALIGNMENT %llu\n",(unsigned long long)hp.minImportedHostPointerAlignment);
 uint64_t align=hp.minImportedHostPointerAlignment;if(align<4096)align=4096;if(align>4096)return 9;
 uint64_t size=(req.size+align-1)&~(align-1);
 int fd=(int)syscall(SYS_memfd_create,"winmony-buffer-probe",1);if(fd<0||ftruncate(fd,(off_t)size)){perror("memfd");return 9;}
 void *host=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);if(host==MAP_FAILED){perror("mmap");return 9;}
 memset(host,0,size);
 VkMemoryHostPointerPropertiesEXT hprops={.sType=VK_STRUCTURE_TYPE_MEMORY_HOST_POINTER_PROPERTIES_EXT};CHECK(vkGetMemoryHostPointerPropertiesEXT(dev,VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT,host,&hprops));
 VkPhysicalDeviceMemoryProperties mp;vkGetPhysicalDeviceMemoryProperties(phy,&mp);uint32_t mi=0;uint32_t bits=req.memoryTypeBits&hprops.memoryTypeBits;
 while(mi<mp.memoryTypeCount&&(!(bits&(1u<<mi))||(mp.memoryTypes[mi].propertyFlags&(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))!=(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)))mi++;
 if(mi==mp.memoryTypeCount){fprintf(stderr,"WINMONY_NO_COHERENT_IMPORTED_TYPE\n");return 5;}
 VkImportMemoryHostPointerInfoEXT imp={.sType=VK_STRUCTURE_TYPE_IMPORT_MEMORY_HOST_POINTER_INFO_EXT,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT,.pHostPointer=host};
 VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.pNext=&imp,.allocationSize=size,.memoryTypeIndex=mi};VkDeviceMemory mem;CHECK(vkAllocateMemory(dev,&ma,0,&mem));CHECK(vkBindBufferMemory(dev,buf,mem,0));
 VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=q};VkCommandPool pool;CHECK(vkCreateCommandPool(dev,&pi,0,&pool));VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};VkCommandBuffer cb;CHECK(vkAllocateCommandBuffers(dev,&ca,&cb));VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};CHECK(vkBeginCommandBuffer(cb,&begin));vkCmdFillBuffer(cb,buf,0,4096,0x325a9c17);CHECK(vkEndCommandBuffer(cb));VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cb};CHECK(vkQueueSubmit(queue,1,&si,VK_NULL_HANDLE));CHECK(vkQueueWaitIdle(queue));void *m;CHECK(vkMapMemory(dev,mem,0,4096,0,&m));for(unsigned k=0;k<1024;k++)if(((uint32_t*)m)[k]!=0x325a9c17){fprintf(stderr,"WINMONY_VK_READBACK_FAIL\n");return 6;}vkUnmapMemory(dev,mem);uint32_t verify[1024];if(pread(fd,verify,sizeof verify,0)!=sizeof verify)return 10;for(unsigned k=0;k<1024;k++)if(verify[k]!=0x325a9c17){fprintf(stderr,"WINMONY_SHARED_MEMFD_READBACK_FAIL\n");return 10;}printf("WINMONY_SHARED_MEMFD_REAL_EXECUTION_OK bytes=4096\n");fflush(stdout);vkDestroyCommandPool(dev,pool,0);vkDestroyBuffer(dev,buf,0);vkFreeMemory(dev,mem,0);munmap(host,size);close(fd);vkDestroyDevice(dev,0);vkDestroyInstance(instance,0);dlclose(h);return 0;
}