static int external_pending_image(VkDevice d,VkImage im,const VkImageCreateInfo*c);
static void external_remove_image(VkDevice d,VkImage im);
static void external_remove_device(VkDevice d);
static int external_image_info(const VkImageCreateInfo*c,VkImageCreateInfo*adapt);
/* Experimental ordinary native_buffer subset. Driver operations are real.
 * Does not advertise VK_OHOS_external_memory until its distinct API is implemented.
 */
struct NativeDev {VkDevice d;VkPhysicalDevice p;VkInstance i;VkQueue queue;uint32_t family;};
static struct NativeDev nd[32];
static WinmonyNativeImage ni[1024];
static pthread_mutex_t native_lock=PTHREAD_MUTEX_INITIALIZER;
static struct NativeDev *dev_entry(VkDevice d){for(unsigned j=0;j<32;j++)if(nd[j].d==d)return &nd[j];return NULL;}
static WinmonyNativeImage*img_entry(VkDevice d,VkImage im){for(unsigned j=0;j<1024;j++)if(ni[j].dev==d&&ni[j].image==im)return &ni[j];return NULL;}
static int device_native_enabled(VkDevice d){pthread_mutex_lock(&native_lock);int yes=dev_entry(d)!=NULL;pthread_mutex_unlock(&native_lock);return yes;}
static void device_native_register(VkDevice d,VkPhysicalDevice p,VkInstance i,const VkDeviceCreateInfo*c){
 uint32_t family=UINT32_MAX;VkQueue queue=VK_NULL_HANDLE;
 for(uint32_t k=0;k<c->queueCreateInfoCount;k++)if(!c->pQueueCreateInfos[k].flags&&c->pQueueCreateInfos[k].queueCount){family=c->pQueueCreateInfos[k].queueFamilyIndex;break;}
 if(family==UINT32_MAX)return;
 PFN_vkGetDeviceQueue g=(PFN_vkGetDeviceQueue)resolve(K_DEVICE,(uintptr_t)d,"vkGetDeviceQueue");if(!g)return;g(d,family,0,&queue);if(!queue)return;
 remember(K_QUEUE,(uintptr_t)queue,(uintptr_t)d,family);
 pthread_mutex_lock(&native_lock);for(unsigned j=0;j<32;j++)if(!nd[j].d){nd[j]=(struct NativeDev){d,p,i,queue,family};break;}pthread_mutex_unlock(&native_lock);
}
static void device_native_destroy(VkDevice d){
 pthread_mutex_lock(&native_lock);for(unsigned j=0;j<1024;j++)if(ni[j].dev==d){winmony_native_destroy(&ni[j]);}external_remove_device(d);struct NativeDev *e=dev_entry(d);if(e)memset(e,0,sizeof(*e));pthread_mutex_unlock(&native_lock);
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateDeviceExtensionProperties(VkPhysicalDevice p,const char*layer,uint32_t*count,VkExtensionProperties*out){
 if(!count)return VK_ERROR_INITIALIZATION_FAILED;
 PFN_vkEnumerateDeviceExtensionProperties f=(PFN_vkEnumerateDeviceExtensionProperties)resolve(K_PHYSICAL,(uintptr_t)p,"vkEnumerateDeviceExtensionProperties");
 if(!f)return VK_ERROR_INITIALIZATION_FAILED;if(layer)return f(p,layer,count,out);
 uint32_t n=0;VkResult r=f(p,NULL,&n,NULL);if(r!=VK_SUCCESS||n>4096)return r?r:VK_ERROR_INITIALIZATION_FAILED;
 VkExtensionProperties *props=calloc(n+2,sizeof(*props));if(!props)return VK_ERROR_OUT_OF_HOST_MEMORY;
 r=f(p,NULL,&n,props);if(r!=VK_SUCCESS){free(props);return r;}int opaque=0,already=0,ext_already=0;
 for(uint32_t k=0;k<n;k++){if(!strcmp(props[k].extensionName,VK_KHR_EXTERNAL_MEMORY_FD_EXTENSION_NAME))opaque=1;if(!strcmp(props[k].extensionName,VK_OHOS_NATIVE_BUFFER_EXTENSION_NAME))already=1;if(!strcmp(props[k].extensionName,VK_OHOS_EXTERNAL_MEMORY_EXTENSION_NAME))ext_already=1;}
 if(opaque&&!already){strcpy(props[n].extensionName,VK_OHOS_NATIVE_BUFFER_EXTENSION_NAME);props[n++].specVersion=VK_OHOS_NATIVE_BUFFER_SPEC_VERSION;}
 if(opaque&&!ext_already){strcpy(props[n].extensionName,VK_OHOS_EXTERNAL_MEMORY_EXTENSION_NAME);props[n++].specVersion=VK_OHOS_EXTERNAL_MEMORY_SPEC_VERSION;}
 if(!out){*count=n;free(props);return VK_SUCCESS;}uint32_t cap=*count<n?*count:n;memcpy(out,props,cap*sizeof(*props));free(props);*count=cap;return cap<n?VK_INCOMPLETE:VK_SUCCESS;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkCreateImage(VkDevice d,const VkImageCreateInfo*c,const VkAllocationCallbacks*a,VkImage*out){
 if(!c||!out)return VK_ERROR_INITIALIZATION_FAILED;PFN_vkCreateImage f=(PFN_vkCreateImage)resolve(K_DEVICE,(uintptr_t)d,"vkCreateImage");if(!f)return VK_ERROR_INITIALIZATION_FAILED;
 const VkBaseInStructure*next=(const VkBaseInStructure*)c->pNext;
 if(!next||next->sType!=VK_STRUCTURE_TYPE_NATIVE_BUFFER_OHOS){
 VkImageCreateInfo adapted;int mode=external_image_info(c,&adapted);if(mode<0)return VK_ERROR_FORMAT_NOT_SUPPORTED;
 if(!mode)return f(d,c,a,out);if(a||!device_native_enabled(d))return VK_ERROR_FEATURE_NOT_PRESENT;
 VkResult rr=f(d,&adapted,a,out);if(rr==VK_SUCCESS){pthread_mutex_lock(&native_lock);int ready=external_pending_image(d,*out,&adapted);pthread_mutex_unlock(&native_lock);if(!ready){PFN_vkDestroyImage del=(PFN_vkDestroyImage)resolve(K_DEVICE,(uintptr_t)d,"vkDestroyImage");if(del)del(d,*out,a);return VK_ERROR_OUT_OF_HOST_MEMORY;}}
 return rr;}

 // Restrict this experimental path to the supported single OHOS native node.
 if(next->pNext||a)return VK_ERROR_FEATURE_NOT_PRESENT;
 const VkNativeBufferOHOS *nb=(const VkNativeBufferOHOS*)next;
 pthread_mutex_lock(&native_lock);struct NativeDev *e=dev_entry(d);WinmonyNativeImage *b=NULL;
 if(e)for(unsigned j=0;j<1024;j++)if(!ni[j].dev){b=&ni[j];break;}
 if(!e||!b){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
 PFN_vkGetDeviceProcAddr gd=(PFN_vkGetDeviceProcAddr)gipa(e->i,"vkGetDeviceProcAddr");
 PFN_vkGetPhysicalDeviceMemoryProperties gm=(PFN_vkGetPhysicalDeviceMemoryProperties)gipa(e->i,"vkGetPhysicalDeviceMemoryProperties");
 if(!gd||!gm){pthread_mutex_unlock(&native_lock);return VK_ERROR_INITIALIZATION_FAILED;}
 *b=(WinmonyNativeImage){.dev=d,.physical=e->p,.queue=e->queue,.family=e->family,.gdpa=gd,.getMemory=gm,.fd=-1};
 VkImageCreateInfo ci=*c;ci.pNext=NULL;
 VkResult r=winmony_native_create(b,(const WinmonyHandlePrefix*)nb->handle,&ci);
 if(r==VK_SUCCESS){*out=b->image;trace("WINMONY_NATIVE_API_IMAGE_CREATED %u x %u",b->width,b->height);}else{trace("WINMONY_NATIVE_API_IMAGE_FAILED %d",r);winmony_native_destroy(b);}
 pthread_mutex_unlock(&native_lock);return r;
}
PUB VKAPI_ATTR void VKAPI_CALL vkDestroyImage(VkDevice d,VkImage im,const VkAllocationCallbacks*a){
 pthread_mutex_lock(&native_lock);WinmonyNativeImage *b=img_entry(d,im);if(b){int own=b->owns_image;winmony_native_destroy(b);external_remove_image(d,im);pthread_mutex_unlock(&native_lock);if(own)return;}else{external_remove_image(d,im);pthread_mutex_unlock(&native_lock);}
 PFN_vkDestroyImage f=(PFN_vkDestroyImage)resolve(K_DEVICE,(uintptr_t)d,"vkDestroyImage");if(!f)fatal("vkDestroyImage");f(d,im,a);
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetSwapchainGrallocUsageOHOS(VkDevice d,VkFormat fmt,VkImageUsageFlags usage,uint64_t*out){
 if(!out||!device_native_enabled(d)||fmt!=VK_FORMAT_R8G8B8A8_UNORM||(usage&~(VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT)))return VK_ERROR_FORMAT_NOT_SUPPORTED;
 *out=8ull|256ull|512ull;return VK_SUCCESS;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkAcquireImageOHOS(VkDevice d,VkImage im,int32_t fd,VkSemaphore semaphore,VkFence fence){
 pthread_mutex_lock(&native_lock);WinmonyNativeImage*b=img_entry(d,im);if(!b){pthread_mutex_unlock(&native_lock);if(fd>=0)close(fd);return VK_ERROR_INVALID_EXTERNAL_HANDLE;}
 VkResult r=winmony_native_acquire(b,fd,semaphore,fence);pthread_mutex_unlock(&native_lock);return r;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkQueueSignalReleaseImageOHOS(VkQueue q,uint32_t count,const VkSemaphore*waits,VkImage im,int32_t*fd){
 VkDevice d=(VkDevice)find(K_QUEUE,(uintptr_t)q);pthread_mutex_lock(&native_lock);WinmonyNativeImage*b=img_entry(d,im);if(!b||b->queue!=q){pthread_mutex_unlock(&native_lock);return VK_ERROR_INVALID_EXTERNAL_HANDLE;}
 VkResult r=winmony_native_release(b,VK_IMAGE_LAYOUT_GENERAL,count,waits,fd);pthread_mutex_unlock(&native_lock);return r;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkSetNativeFenceFdOpenHarmony(VkDevice d,int32_t fd,VkSemaphore semaphore,VkFence fence){
 // No image is supplied by this legacy interface. A real fd wait and queue
 // signal are required; forward only when backend supplies the native API.
 __typeof__(&vkSetNativeFenceFdOpenHarmony) f=(__typeof__(&vkSetNativeFenceFdOpenHarmony))resolve(K_DEVICE,(uintptr_t)d,"vkSetNativeFenceFdOpenHarmony");
 if(f)return f(d,fd,semaphore,fence);
 if(fd>=0){struct pollfd p={fd,POLLIN,0};int v;do v=poll(&p,1,5000);while(v<0&&errno==EINTR);close(fd);if(v!=1||!(p.revents&POLLIN))return v==0?VK_TIMEOUT:VK_ERROR_INVALID_EXTERNAL_HANDLE;}
 pthread_mutex_lock(&native_lock);struct NativeDev*e=dev_entry(d);if(!e){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
 PFN_vkQueueSubmit submit=(PFN_vkQueueSubmit)resolve(K_DEVICE,(uintptr_t)d,"vkQueueSubmit");PFN_vkQueueWaitIdle idle=(PFN_vkQueueWaitIdle)resolve(K_DEVICE,(uintptr_t)d,"vkQueueWaitIdle");
 if(!submit||!idle){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
 VkSubmitInfo info={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.signalSemaphoreCount=semaphore?1:0,.pSignalSemaphores=semaphore?&semaphore:NULL};VkResult v=submit(e->queue,1,&info,fence);if(v==VK_SUCCESS)v=idle(e->queue);pthread_mutex_unlock(&native_lock);return v;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetNativeFenceFdOpenHarmony(VkQueue q,uint32_t count,const VkSemaphore*sems,VkImage im,int32_t*fd){
 return vkQueueSignalReleaseImageOHOS(q,count,sems,im,fd);
}
