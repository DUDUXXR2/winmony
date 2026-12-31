/* Winmony experimental single-runtime Vulkan API loader for an actual software ICD.
 * API calls are dispatched to real driver handles; unsupported direct calls fail explicitly.
 * No layer injection, no fake GPU properties, no fabricated execution receipts.
 */
#define VK_USE_PLATFORM_OHOS 1
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <fcntl.h>
#include <unistd.h>
#include "winmony_native_buffer_bridge.h"
#define PUB __attribute__((visibility("default")))
enum {K_GLOBAL,K_INSTANCE,K_PHYSICAL,K_DEVICE,K_QUEUE,K_COMMAND};
struct Entry {uintptr_t h,parent,aux; unsigned kind;};
static struct Entry map[16384];static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;static pthread_once_t once=PTHREAD_ONCE_INIT;static PFN_vkGetInstanceProcAddr gipa;
static void trace(const char *fmt,...){
 char buf[1024],path[180]; va_list a; va_start(a,fmt);
 int n=vsnprintf(buf,sizeof buf,fmt,a); va_end(a); if(n<0)return;
 size_t len=(size_t)n<sizeof buf?(size_t)n:sizeof buf-1;
 fprintf(stderr,"%s\n",buf);
 snprintf(path,sizeof path,"/data/log/winmony-vk-%ld.log",(long)getpid());
 int fd=open(path,O_CREAT|O_WRONLY|O_APPEND|O_CLOEXEC,0640);
 if(fd>=0){(void)write(fd,buf,len);(void)write(fd,"\n",1);close(fd);}
}
static void fatal(const char *n){fprintf(stderr,"WINMONY_VK_DIRECT_UNSUPPORTED %s\n",n);abort();}
static void load(void){
#ifdef WINMONY_MESA_LAVAPIPE
 void*l=dlopen("/system/lib64/winmony-mesa/libvulkan_lvp.so",RTLD_NOW|RTLD_LOCAL);
 trace("WINMONY_VK_BACKEND_REQUEST mesa-lavapipe-cpu");
#else
 void*l=dlopen("/vendor/lib64/passthrough/libvk_swiftshader.so",RTLD_NOW|RTLD_LOCAL);
 if(!l){trace("WINMONY_VK_DIRECT_VENDOR_OPEN_FAILED %s",dlerror());
    l=dlopen("/system/lib64/libvk_swiftshader.so",RTLD_NOW|RTLD_LOCAL);
 }
#endif
 if(!l){trace("WINMONY_VK_DIRECT_SYSTEM_OPEN_FAILED %s",dlerror());return;}
 typedef VkResult (VKAPI_PTR *PFN_ICDNegotiate)(uint32_t*);
 PFN_ICDNegotiate negotiate=(PFN_ICDNegotiate)dlsym(l,"vk_icdNegotiateLoaderICDInterfaceVersion");
 if(!negotiate){trace("WINMONY_VK_ICD_NEGOTIATE_MISSING");return;}
 // Interface v5 supports application versions greater than Vulkan 1.0.
 // The ICD negotiates the actual version; do not change the app request.
 uint32_t iface=5;VkResult nr=negotiate(&iface);
 trace("WINMONY_VK_ICD_NEGOTIATE result=%d interface=%u",nr,iface);
 if(nr!=VK_SUCCESS||iface<5||iface>5)return;
 gipa=(PFN_vkGetInstanceProcAddr)dlsym(l,"vk_icdGetInstanceProcAddr");
 trace("WINMONY_VK_DIRECT_BACKEND %s",gipa?"ready":"missing");
}
static uintptr_t find(unsigned k,uintptr_t h){uintptr_t p=0;pthread_mutex_lock(&lock);for(unsigned i=0;i<16384;i++)if(map[i].kind==k&&map[i].h==h){p=map[i].parent;break;}pthread_mutex_unlock(&lock);return p;}
static void remember(unsigned k,uintptr_t h,uintptr_t p,uintptr_t a){if(!h)return;pthread_mutex_lock(&lock);unsigned free=16384;for(unsigned i=0;i<16384;i++){if(map[i].h==0&&free==16384)free=i;if(map[i].kind==k&&map[i].h==h){map[i].parent=p;map[i].aux=a;pthread_mutex_unlock(&lock);return;}}if(free==16384){pthread_mutex_unlock(&lock);fatal("handle table exhausted");}map[free]=(struct Entry){h,p,a,k};pthread_mutex_unlock(&lock);}
static void erase(unsigned k,uintptr_t h){pthread_mutex_lock(&lock);for(unsigned i=0;i<16384;i++)if(map[i].kind==k&&map[i].h==h)memset(&map[i],0,sizeof map[i]);pthread_mutex_unlock(&lock);}
static void erase_children(unsigned k,uintptr_t p,uintptr_t a,int check_aux){pthread_mutex_lock(&lock);for(unsigned i=0;i<16384;i++)if(map[i].kind==k&&map[i].parent==p&&(!check_aux||map[i].aux==a))memset(&map[i],0,sizeof map[i]);pthread_mutex_unlock(&lock);}
static PFN_vkVoidFunction resolve(unsigned k,uintptr_t h,const char*n){pthread_once(&once,load);if(!gipa)return NULL;if(k==K_GLOBAL)return gipa(VK_NULL_HANDLE,n);if(k==K_INSTANCE)return gipa((VkInstance)h,n);if(k==K_PHYSICAL){uintptr_t p=find(K_PHYSICAL,h);return p?gipa((VkInstance)p,n):NULL;}uintptr_t d=k==K_DEVICE?h:find(k,h);uintptr_t in=find(K_DEVICE,d);if(!d||!in)return NULL;PFN_vkGetDeviceProcAddr gd=(PFN_vkGetDeviceProcAddr)gipa((VkInstance)in,"vkGetDeviceProcAddr");return gd?gd((VkDevice)d,n):NULL;}
static PFN_vkVoidFunction exported(const char*n,unsigned *kind);
static int native_name(const char*n){return !strcmp(n,"vkGetSwapchainGrallocUsageOHOS")||!strcmp(n,"vkAcquireImageOHOS")||!strcmp(n,"vkQueueSignalReleaseImageOHOS")||!strcmp(n,"vkSetNativeFenceFdOpenHarmony")||!strcmp(n,"vkGetNativeFenceFdOpenHarmony")||!strcmp(n,"vkGetNativeBufferPropertiesOHOS")||!strcmp(n,"vkGetMemoryNativeBufferOHOS");}
static int device_native_enabled(VkDevice d);
static void device_native_destroy(VkDevice d);
static void device_native_register(VkDevice d,VkPhysicalDevice p,VkInstance i,const VkDeviceCreateInfo*c);

PUB VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance i,const char*n){if(!n)return NULL;pthread_once(&once,load);if(!gipa)return NULL;if(!strcmp(n,"vkGetInstanceProcAddr"))return (PFN_vkVoidFunction)vkGetInstanceProcAddr;if(!strcmp(n,"vkEnumerateInstanceLayerProperties"))return (PFN_vkVoidFunction)vkEnumerateInstanceLayerProperties;unsigned k;PFN_vkVoidFunction ours=exported(n,&k);if(native_name(n)&&i)return ours;PFN_vkVoidFunction raw=gipa(i,n);if(!raw){trace("WINMONY_VK_GIPA_MISSING %s",n);return NULL;}return ours?ours:raw;}
PUB VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice d,const char*n){if(!d||!n)return NULL;unsigned k;PFN_vkVoidFunction ours=exported(n,&k);if(native_name(n))return device_native_enabled(d)?ours:NULL;PFN_vkVoidFunction raw=resolve(K_DEVICE,(uintptr_t)d,n);if(!raw){trace("WINMONY_VK_GDPA_MISSING %s",n);return NULL;}return ours&&k>=K_DEVICE?ours:raw;}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateInstanceLayerProperties(uint32_t*n,VkLayerProperties*p){if(!n)return VK_ERROR_INITIALIZATION_FAILED;(void)p;*n=0;return VK_SUCCESS;}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkCreateInstance(const VkInstanceCreateInfo*c,const VkAllocationCallbacks*a,VkInstance*out){
 if(!c||!out)return VK_ERROR_INITIALIZATION_FAILED;
 trace("WINMONY_VK_INSTANCE_REQUEST api=%u layers=%u extensions=%u flags=%u",c->pApplicationInfo?c->pApplicationInfo->apiVersion:0,c->enabledLayerCount,c->enabledExtensionCount,c->flags);
 for(uint32_t k=0;k<c->enabledLayerCount&&k<64;k++)trace("WINMONY_VK_INSTANCE_LAYER %s",c->ppEnabledLayerNames[k]);
 for(uint32_t k=0;k<c->enabledExtensionCount&&k<128;k++)trace("WINMONY_VK_INSTANCE_EXTENSION %s",c->ppEnabledExtensionNames[k]);
 if(c->enabledLayerCount){trace("WINMONY_VK_INSTANCE_RESULT %d",VK_ERROR_LAYER_NOT_PRESENT);return VK_ERROR_LAYER_NOT_PRESENT;}
 PFN_vkCreateInstance f=(PFN_vkCreateInstance)resolve(K_GLOBAL,0,"vkCreateInstance");
 if(!f){trace("WINMONY_VK_INSTANCE_RESULT %d",VK_ERROR_INCOMPATIBLE_DRIVER);return VK_ERROR_INCOMPATIBLE_DRIVER;}
 VkResult r=f(c,a,out);trace("WINMONY_VK_INSTANCE_RESULT %d",r);
 if(r==VK_SUCCESS)remember(K_INSTANCE,(uintptr_t)*out,(uintptr_t)*out,0);return r;
}
PUB VKAPI_ATTR void VKAPI_CALL vkDestroyInstance(VkInstance i,const VkAllocationCallbacks*a){if(!i)return;PFN_vkDestroyInstance f=(PFN_vkDestroyInstance)resolve(K_INSTANCE,(uintptr_t)i,"vkDestroyInstance");if(!f)fatal("vkDestroyInstance");f(i,a);erase_children(K_PHYSICAL,(uintptr_t)i,0,0);erase(K_INSTANCE,(uintptr_t)i);}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkEnumeratePhysicalDevices(VkInstance i,uint32_t*n,VkPhysicalDevice*p){if(!n)return VK_ERROR_INITIALIZATION_FAILED;PFN_vkEnumeratePhysicalDevices f=(PFN_vkEnumeratePhysicalDevices)resolve(K_INSTANCE,(uintptr_t)i,"vkEnumeratePhysicalDevices");if(!f)return VK_ERROR_INITIALIZATION_FAILED;uint32_t cap=p?*n:0;VkResult r=f(i,n,p);if(p&&(r==VK_SUCCESS||r==VK_INCOMPLETE))for(uint32_t j=0;j<*n&&j<cap;j++)remember(K_PHYSICAL,(uintptr_t)p[j],(uintptr_t)i,0);return r;}
static VkResult groups(VkInstance i,uint32_t*n,VkPhysicalDeviceGroupProperties*p,const char*name){if(!n)return VK_ERROR_INITIALIZATION_FAILED;PFN_vkEnumeratePhysicalDeviceGroups f=(PFN_vkEnumeratePhysicalDeviceGroups)resolve(K_INSTANCE,(uintptr_t)i,name);if(!f)return VK_ERROR_EXTENSION_NOT_PRESENT;uint32_t cap=p?*n:0;VkResult r=f(i,n,p);if(p&&(r==VK_SUCCESS||r==VK_INCOMPLETE))for(uint32_t j=0;j<*n&&j<cap;j++)for(uint32_t k=0;k<p[j].physicalDeviceCount&&k<VK_MAX_DEVICE_GROUP_SIZE;k++)remember(K_PHYSICAL,(uintptr_t)p[j].physicalDevices[k],(uintptr_t)i,0);return r;}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkEnumeratePhysicalDeviceGroups(VkInstance i,uint32_t*n,VkPhysicalDeviceGroupProperties*p){return groups(i,n,p,"vkEnumeratePhysicalDeviceGroups");}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkEnumeratePhysicalDeviceGroupsKHR(VkInstance i,uint32_t*n,VkPhysicalDeviceGroupProperties*p){return groups(i,n,p,"vkEnumeratePhysicalDeviceGroupsKHR");}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkCreateDevice(VkPhysicalDevice p,const VkDeviceCreateInfo*c,const VkAllocationCallbacks*a,VkDevice*out){
 if(!c||!out||c->enabledExtensionCount>240)return VK_ERROR_INITIALIZATION_FAILED;uintptr_t i=find(K_PHYSICAL,(uintptr_t)p);
 PFN_vkCreateDevice f=(PFN_vkCreateDevice)resolve(K_PHYSICAL,(uintptr_t)p,"vkCreateDevice");if(!i||!f)return VK_ERROR_INITIALIZATION_FAILED;
 const char*ext[256];uint32_t n=0;int native=0,external=0,opaque=0;
 for(uint32_t k=0;k<c->enabledExtensionCount;k++){const char*e=c->ppEnabledExtensionNames[k];trace("WINMONY_VK_DEVICE_EXTENSION %s",e);
  if(!strcmp(e,VK_OHOS_NATIVE_BUFFER_EXTENSION_NAME)){native=1;continue;}if(!strcmp(e,VK_OHOS_EXTERNAL_MEMORY_EXTENSION_NAME)){external=1;continue;}
  if(!strcmp(e,VK_KHR_EXTERNAL_MEMORY_FD_EXTENSION_NAME))opaque=1;ext[n++]=e;}
 if((native||external)&&!opaque)ext[n++]=VK_KHR_EXTERNAL_MEMORY_FD_EXTENSION_NAME;
 VkDeviceCreateInfo v=*c;v.enabledLayerCount=0;v.ppEnabledLayerNames=NULL;v.enabledExtensionCount=n;v.ppEnabledExtensionNames=ext;
 VkResult r=f(p,&v,a,out);trace("WINMONY_VK_DIRECT_DEVICE_RESULT %d native=%d",r,native);
 if(r==VK_SUCCESS){remember(K_DEVICE,(uintptr_t)*out,i,0);if(native||external)device_native_register(*out,p,(VkInstance)i,c);}return r;
}
PUB VKAPI_ATTR void VKAPI_CALL vkDestroyDevice(VkDevice d,const VkAllocationCallbacks*a){if(!d)return;device_native_destroy(d);PFN_vkDestroyDevice f=(PFN_vkDestroyDevice)resolve(K_DEVICE,(uintptr_t)d,"vkDestroyDevice");if(!f)fatal("vkDestroyDevice");f(d,a);erase_children(K_QUEUE,(uintptr_t)d,0,0);erase_children(K_COMMAND,(uintptr_t)d,0,0);erase(K_DEVICE,(uintptr_t)d);}
PUB VKAPI_ATTR void VKAPI_CALL vkGetDeviceQueue(VkDevice d,uint32_t f,uint32_t i,VkQueue*q){PFN_vkGetDeviceQueue fn=(PFN_vkGetDeviceQueue)resolve(K_DEVICE,(uintptr_t)d,"vkGetDeviceQueue");if(!fn)fatal("vkGetDeviceQueue");fn(d,f,i,q);if(q)remember(K_QUEUE,(uintptr_t)*q,(uintptr_t)d,0);}
PUB VKAPI_ATTR void VKAPI_CALL vkGetDeviceQueue2(VkDevice d,const VkDeviceQueueInfo2*i,VkQueue*q){PFN_vkGetDeviceQueue2 f=(PFN_vkGetDeviceQueue2)resolve(K_DEVICE,(uintptr_t)d,"vkGetDeviceQueue2");if(!f)fatal("vkGetDeviceQueue2");f(d,i,q);if(q)remember(K_QUEUE,(uintptr_t)*q,(uintptr_t)d,0);}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkAllocateCommandBuffers(VkDevice d,const VkCommandBufferAllocateInfo*i,VkCommandBuffer*b){PFN_vkAllocateCommandBuffers f=(PFN_vkAllocateCommandBuffers)resolve(K_DEVICE,(uintptr_t)d,"vkAllocateCommandBuffers");if(!f)return VK_ERROR_INITIALIZATION_FAILED;VkResult r=f(d,i,b);if(r==VK_SUCCESS&&i&&b)for(uint32_t k=0;k<i->commandBufferCount;k++)remember(K_COMMAND,(uintptr_t)b[k],(uintptr_t)d,(uintptr_t)i->commandPool);return r;}
PUB VKAPI_ATTR void VKAPI_CALL vkFreeCommandBuffers(VkDevice d,VkCommandPool p,uint32_t n,const VkCommandBuffer*b){PFN_vkFreeCommandBuffers f=(PFN_vkFreeCommandBuffers)resolve(K_DEVICE,(uintptr_t)d,"vkFreeCommandBuffers");if(!f)fatal("vkFreeCommandBuffers");f(d,p,n,b);if(b)for(uint32_t i=0;i<n;i++)erase(K_COMMAND,(uintptr_t)b[i]);}
PUB VKAPI_ATTR void VKAPI_CALL vkDestroyCommandPool(VkDevice d,VkCommandPool p,const VkAllocationCallbacks*a){PFN_vkDestroyCommandPool f=(PFN_vkDestroyCommandPool)resolve(K_DEVICE,(uintptr_t)d,"vkDestroyCommandPool");if(!f)fatal("vkDestroyCommandPool");f(d,p,a);erase_children(K_COMMAND,(uintptr_t)d,(uintptr_t)p,1);}
#include "winmony_native_api_external_core.inc"
#include "winmony_external_native_api.inc"
#include "vulkan_external_native_generated.inc"