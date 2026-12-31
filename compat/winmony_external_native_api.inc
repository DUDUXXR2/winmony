/* Experimental normal-only OHOS external-memory import; no protected or
 * arbitrary fd access, no export of unsupported private allocations. */
struct NativeMemory {VkDevice d;VkDeviceMemory memory;struct OH_NativeBuffer*buffer;WinmonyHandlePrefix h;};
struct PendingImage {VkDevice d;VkImage image;uint32_t width,height;VkFormat format;};
static struct NativeMemory nm[1024];
static struct PendingImage pi_native[1024];
typedef const WinmonyHandlePrefix*(*NativeGetHandle)(const struct OH_NativeBuffer*);
typedef int32_t(*NativeRef)(struct OH_NativeBuffer*);
static NativeGetHandle gethandle;
static NativeRef ref_native,unref_native;
static pthread_once_t nb_once=PTHREAD_ONCE_INIT;
static void nb_load(void){
 void*l=dlopen("libsurface.z.so",RTLD_NOW|RTLD_LOCAL);
 gethandle=(NativeGetHandle)dlsym(RTLD_DEFAULT,"OH_NativeBuffer_GetBufferHandle");
 if(!gethandle&&l)gethandle=(NativeGetHandle)dlsym(l,"OH_NativeBuffer_GetBufferHandle");
 void*n=dlopen("libnative_buffer.so",RTLD_NOW|RTLD_LOCAL);
 ref_native=(NativeRef)dlsym(RTLD_DEFAULT,"OH_NativeBuffer_Reference");
 unref_native=(NativeRef)dlsym(RTLD_DEFAULT,"OH_NativeBuffer_Unreference");
 if(n){if(!ref_native)ref_native=(NativeRef)dlsym(n,"OH_NativeBuffer_Reference");if(!unref_native)unref_native=(NativeRef)dlsym(n,"OH_NativeBuffer_Unreference");}
 if(l){if(!ref_native)ref_native=(NativeRef)dlsym(l,"OH_NativeBuffer_Reference");if(!unref_native)unref_native=(NativeRef)dlsym(l,"OH_NativeBuffer_Unreference");}
 trace("WINMONY_NATIVE_BUFFER_SYMBOLS handle=%d ref=%d unref=%d",!!gethandle,!!ref_native,!!unref_native);
}
static const WinmonyHandlePrefix* native_handle(const struct OH_NativeBuffer*b){pthread_once(&nb_once,nb_load);if(!b||!gethandle)return NULL;const WinmonyHandlePrefix*h=gethandle(b);return winmony_accept_handle(h)?h:NULL;}
static struct PendingImage*pending(VkDevice d,VkImage im){for(unsigned j=0;j<1024;j++)if(pi_native[j].d==d&&pi_native[j].image==im)return &pi_native[j];return NULL;}
static struct NativeMemory*memory_entry(VkDevice d,VkDeviceMemory m){for(unsigned j=0;j<1024;j++)if(nm[j].d==d&&nm[j].memory==m)return &nm[j];return NULL;}
static int external_pending_image(VkDevice d,VkImage im,const VkImageCreateInfo*c){for(unsigned j=0;j<1024;j++)if(!pi_native[j].d){pi_native[j]=(struct PendingImage){d,im,c->extent.width,c->extent.height,c->format};return 1;}return 0;}
static void external_remove_image(VkDevice d,VkImage im){struct PendingImage*p=pending(d,im);if(p)memset(p,0,sizeof(*p));}
static void external_mem_clear(struct NativeMemory*m){if(m->buffer&&unref_native)unref_native(m->buffer);memset(m,0,sizeof(*m));}
static void external_remove_device(VkDevice d){for(unsigned j=0;j<1024;j++){if(nm[j].d==d)external_mem_clear(&nm[j]);if(pi_native[j].d==d)memset(&pi_native[j],0,sizeof(pi_native[j]));}}
static int external_image_info(const VkImageCreateInfo*c,VkImageCreateInfo*out){
 const VkBaseInStructure*s=(const VkBaseInStructure*)c->pNext;int ours=0,unknown=0;unsigned steps=0;
 for(;s&&steps++<16;s=s->pNext){
  if(s->sType==VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO){const VkExternalMemoryImageCreateInfo*e=(const VkExternalMemoryImageCreateInfo*)s;if(e->handleTypes==VK_EXTERNAL_MEMORY_HANDLE_TYPE_OH_NATIVE_BUFFER_BIT_OHOS)ours=1;else unknown=1;}
  else if(s->sType==VK_STRUCTURE_TYPE_EXTERNAL_FORMAT_OHOS){const VkExternalFormatOHOS*e=(const VkExternalFormatOHOS*)s;if(e->externalFormat&&e->externalFormat!=11&&e->externalFormat!=12)return -1;ours=1;}
  else if(s->sType==VK_STRUCTURE_TYPE_SWAPCHAIN_IMAGE_CREATE_INFO_OHOS){const VkSwapchainImageCreateInfoOHOS*e=(const VkSwapchainImageCreateInfoOHOS*)s;if(e->usage)return -1;ours=1;}
  else unknown=1;
 }
 if(!ours)return 0;if(unknown||s||c->flags||c->imageType!=VK_IMAGE_TYPE_2D||c->extent.depth!=1||c->mipLevels!=1||c->arrayLayers!=1||c->samples!=VK_SAMPLE_COUNT_1_BIT||c->sharingMode!=VK_SHARING_MODE_EXCLUSIVE||(c->format!=VK_FORMAT_R8G8B8A8_UNORM&&c->format!=VK_FORMAT_UNDEFINED))return -1;
 *out=*c;out->pNext=NULL;out->format=VK_FORMAT_R8G8B8A8_UNORM;out->tiling=VK_IMAGE_TILING_OPTIMAL;out->usage|=VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT;return 1;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetNativeBufferPropertiesOHOS(VkDevice d,const struct OH_NativeBuffer*b,VkNativeBufferPropertiesOHOS*out){
 if(!out)return VK_ERROR_INITIALIZATION_FAILED;const WinmonyHandlePrefix*h=native_handle(b);if(!h)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 pthread_mutex_lock(&native_lock);struct NativeDev*e=dev_entry(d);if(!e){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
 PFN_vkCreateImage ci=(PFN_vkCreateImage)resolve(K_DEVICE,(uintptr_t)d,"vkCreateImage");PFN_vkGetImageMemoryRequirements mr=(PFN_vkGetImageMemoryRequirements)resolve(K_DEVICE,(uintptr_t)d,"vkGetImageMemoryRequirements");PFN_vkDestroyImage di=(PFN_vkDestroyImage)resolve(K_DEVICE,(uintptr_t)d,"vkDestroyImage");
 PFN_vkGetPhysicalDeviceFormatProperties fp=(PFN_vkGetPhysicalDeviceFormatProperties)gipa(e->i,"vkGetPhysicalDeviceFormatProperties");
 if(!ci||!mr||!di||!fp){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
 VkImageCreateInfo c={.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,.imageType=VK_IMAGE_TYPE_2D,.format=VK_FORMAT_R8G8B8A8_UNORM,.extent={(uint32_t)h->width,(uint32_t)h->height,1},.mipLevels=1,.arrayLayers=1,.samples=VK_SAMPLE_COUNT_1_BIT,.tiling=VK_IMAGE_TILING_OPTIMAL,.usage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE,.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED};
 VkImage im;VkResult ret=ci(d,&c,NULL,&im);if(ret!=VK_SUCCESS){pthread_mutex_unlock(&native_lock);return ret;}
 VkMemoryRequirements req;mr(d,im,&req);di(d,im,NULL);VkFormatProperties fmt;fp(e->p,c.format,&fmt);pthread_mutex_unlock(&native_lock);
 struct stat st;if(fstat(h->fd,&st)||(uint64_t)st.st_size<req.size)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 out->allocationSize=st.st_size;out->memoryTypeBits=req.memoryTypeBits;
 for(VkBaseOutStructure*t=(VkBaseOutStructure*)out->pNext;t;t=t->pNext)if(t->sType==VK_STRUCTURE_TYPE_NATIVE_BUFFER_FORMAT_PROPERTIES_OHOS){VkNativeBufferFormatPropertiesOHOS*f=(VkNativeBufferFormatPropertiesOHOS*)t;f->format=VK_FORMAT_R8G8B8A8_UNORM;f->externalFormat=(uint64_t)h->format;f->formatFeatures=fmt.optimalTilingFeatures;f->samplerYcbcrConversionComponents=(VkComponentMapping){VK_COMPONENT_SWIZZLE_IDENTITY,VK_COMPONENT_SWIZZLE_IDENTITY,VK_COMPONENT_SWIZZLE_IDENTITY,VK_COMPONENT_SWIZZLE_IDENTITY};f->suggestedYcbcrModel=VK_SAMPLER_YCBCR_MODEL_CONVERSION_RGB_IDENTITY;f->suggestedYcbcrRange=VK_SAMPLER_YCBCR_RANGE_ITU_FULL;f->suggestedXChromaOffset=f->suggestedYChromaOffset=VK_CHROMA_LOCATION_COSITED_EVEN;}
 trace("WINMONY_NATIVE_EXTERNAL_PROPERTIES %dx%d bytes=%llu bits=%x",h->width,h->height,(unsigned long long)out->allocationSize,out->memoryTypeBits);return VK_SUCCESS;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetMemoryNativeBufferOHOS(VkDevice d,const VkMemoryGetNativeBufferInfoOHOS*c,struct OH_NativeBuffer**out){
 if(!c||!out)return VK_ERROR_INITIALIZATION_FAILED;
 pthread_mutex_lock(&native_lock);struct NativeMemory*m=memory_entry(d,c->memory);if(!m||!ref_native||ref_native(m->buffer)){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}*out=m->buffer;pthread_mutex_unlock(&native_lock);return VK_SUCCESS;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkAllocateMemory(VkDevice d,const VkMemoryAllocateInfo*c,const VkAllocationCallbacks*a,VkDeviceMemory*out){
 PFN_vkAllocateMemory f=(PFN_vkAllocateMemory)resolve(K_DEVICE,(uintptr_t)d,"vkAllocateMemory");if(!f||!c||!out)return VK_ERROR_INITIALIZATION_FAILED;
 const VkImportNativeBufferInfoOHOS*im=NULL;const VkMemoryDedicatedAllocateInfo*ded=NULL;int unknown=0;unsigned n=0;
 for(const VkBaseInStructure*s=(const VkBaseInStructure*)c->pNext;s&&n++<16;s=s->pNext){if(s->sType==VK_STRUCTURE_TYPE_IMPORT_NATIVE_BUFFER_INFO_OHOS)im=(const VkImportNativeBufferInfoOHOS*)s;else if(s->sType==VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO)ded=(const VkMemoryDedicatedAllocateInfo*)s;else unknown=1;}
 if(!im)return f(d,c,a,out);if(unknown||n>=16||a)return VK_ERROR_FEATURE_NOT_PRESENT;
 const WinmonyHandlePrefix*h=native_handle(im->buffer);if(!h||!ref_native||!unref_native)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 VkNativeBufferPropertiesOHOS props={.sType=VK_STRUCTURE_TYPE_NATIVE_BUFFER_PROPERTIES_OHOS};VkResult r=vkGetNativeBufferPropertiesOHOS(d,im->buffer,&props);if(r!=VK_SUCCESS)return r;
 if(c->memoryTypeIndex>=32||!(props.memoryTypeBits&(1u<<c->memoryTypeIndex))||c->allocationSize!=props.allocationSize)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 pthread_mutex_lock(&native_lock);struct NativeMemory*m=NULL;for(unsigned j=0;j<1024;j++)if(!nm[j].d){m=&nm[j];break;}
 if(!m||ref_native(im->buffer)){pthread_mutex_unlock(&native_lock);return VK_ERROR_OUT_OF_HOST_MEMORY;}
 VkMemoryAllocateInfo a2=*c;VkMemoryDedicatedAllocateInfo d2;if(ded){d2=*ded;d2.pNext=NULL;a2.pNext=&d2;}else a2.pNext=NULL;
 r=f(d,&a2,a,out);if(r==VK_SUCCESS){*m=(struct NativeMemory){d,*out,im->buffer,*h};trace("WINMONY_NATIVE_EXTERNAL_MEMORY_ALLOCATED");}else unref_native(im->buffer);
 pthread_mutex_unlock(&native_lock);return r;
}
PUB VKAPI_ATTR void VKAPI_CALL vkFreeMemory(VkDevice d,VkDeviceMemory memory,const VkAllocationCallbacks*a){
 pthread_mutex_lock(&native_lock);struct NativeMemory*m=memory_entry(d,memory);if(m)external_mem_clear(m);pthread_mutex_unlock(&native_lock);
 PFN_vkFreeMemory f=(PFN_vkFreeMemory)resolve(K_DEVICE,(uintptr_t)d,"vkFreeMemory");if(!f)fatal("vkFreeMemory");f(d,memory,a);
}
static VkResult external_attach_bound(VkDevice d,VkImage im,const WinmonyHandlePrefix*h,VkDeviceMemory own){
 struct NativeDev*e=dev_entry(d);struct PendingImage*p=pending(d,im);if(!e||!p||p->width!=(uint32_t)h->width||p->height!=(uint32_t)h->height||p->format!=VK_FORMAT_R8G8B8A8_UNORM)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
 WinmonyNativeImage*b=NULL;for(unsigned j=0;j<1024;j++)if(!ni[j].dev){b=&ni[j];break;}if(!b)return VK_ERROR_OUT_OF_HOST_MEMORY;
 PFN_vkGetDeviceProcAddr gd=(PFN_vkGetDeviceProcAddr)gipa(e->i,"vkGetDeviceProcAddr");PFN_vkGetPhysicalDeviceMemoryProperties gm=(PFN_vkGetPhysicalDeviceMemoryProperties)gipa(e->i,"vkGetPhysicalDeviceMemoryProperties");if(!gd||!gm)return VK_ERROR_FEATURE_NOT_PRESENT;
 *b=(WinmonyNativeImage){.dev=d,.physical=e->p,.queue=e->queue,.family=e->family,.gdpa=gd,.getMemory=gm,.image=im,.image_mem=own,.width=p->width,.height=p->height,.layout=VK_IMAGE_LAYOUT_UNDEFINED,.fd=-1};
 VkResult r=winmony_native_stage(b,h);if(r==VK_SUCCESS)r=winmony_native_acquire(b,-1,VK_NULL_HANDLE,VK_NULL_HANDLE);
 if(r!=VK_SUCCESS)winmony_native_destroy(b);else trace("WINMONY_NATIVE_EXTERNAL_IMAGE_BOUND");return r;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkBindImageMemory(VkDevice d,VkImage im,VkDeviceMemory memory,VkDeviceSize offset){
 PFN_vkBindImageMemory f=(PFN_vkBindImageMemory)resolve(K_DEVICE,(uintptr_t)d,"vkBindImageMemory");if(!f)return VK_ERROR_INITIALIZATION_FAILED;
 pthread_mutex_lock(&native_lock);struct NativeMemory*m=memory_entry(d,memory);if(m&&(!pending(d,im)||offset)){pthread_mutex_unlock(&native_lock);return VK_ERROR_INVALID_EXTERNAL_HANDLE;}
 VkResult r=f(d,im,memory,offset);if(r==VK_SUCCESS&&m)r=external_attach_bound(d,im,&m->h,VK_NULL_HANDLE);pthread_mutex_unlock(&native_lock);return r;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkBindImageMemory2(VkDevice d,uint32_t n,const VkBindImageMemoryInfo*infos){
 if(n&&!infos)return VK_ERROR_INITIALIZATION_FAILED;PFN_vkBindImageMemory2 f=(PFN_vkBindImageMemory2)resolve(K_DEVICE,(uintptr_t)d,"vkBindImageMemory2");if(!f)return VK_ERROR_FEATURE_NOT_PRESENT;
 for(uint32_t k=0;k<n;k++)if(infos[k].pNext){const VkBaseInStructure*p=(const VkBaseInStructure*)infos[k].pNext;
 if(p->sType==VK_STRUCTURE_TYPE_NATIVE_BUFFER_OHOS&&!p->pNext&&n==1){
  const WinmonyHandlePrefix*h=(const WinmonyHandlePrefix*)((const VkNativeBufferOHOS*)p)->handle;if(!winmony_accept_handle(h)||infos[k].memoryOffset)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
  pthread_mutex_lock(&native_lock);struct NativeDev*e=dev_entry(d);struct PendingImage*pending_im=pending(d,infos[k].image);if(!e||!pending_im){pthread_mutex_unlock(&native_lock);return VK_ERROR_INVALID_EXTERNAL_HANDLE;}
  PFN_vkGetImageMemoryRequirements reqfn=(PFN_vkGetImageMemoryRequirements)resolve(K_DEVICE,(uintptr_t)d,"vkGetImageMemoryRequirements");
  PFN_vkAllocateMemory alloc=(PFN_vkAllocateMemory)resolve(K_DEVICE,(uintptr_t)d,"vkAllocateMemory");PFN_vkBindImageMemory bind=(PFN_vkBindImageMemory)resolve(K_DEVICE,(uintptr_t)d,"vkBindImageMemory");
  PFN_vkGetPhysicalDeviceMemoryProperties props=(PFN_vkGetPhysicalDeviceMemoryProperties)gipa(e->i,"vkGetPhysicalDeviceMemoryProperties");
  if(!reqfn||!alloc||!bind||!props){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
  VkMemoryRequirements req;reqfn(d,infos[k].image,&req);VkPhysicalDeviceMemoryProperties mp;props(e->p,&mp);uint32_t mi=0;while(mi<mp.memoryTypeCount&&!(req.memoryTypeBits&(1u<<mi)))mi++;
  if(mi==mp.memoryTypeCount){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}
  VkMemoryAllocateInfo ma={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mi};VkDeviceMemory own;VkResult r=alloc(d,&ma,NULL,&own);
  if(r==VK_SUCCESS){r=bind(d,infos[k].image,own,0);if(r==VK_SUCCESS)r=external_attach_bound(d,infos[k].image,h,own);else{PFN_vkFreeMemory fr=(PFN_vkFreeMemory)resolve(K_DEVICE,(uintptr_t)d,"vkFreeMemory");if(fr)fr(d,own,NULL);}}
  pthread_mutex_unlock(&native_lock);return r;
 }}
 if(n==1&&!infos[0].pNext)return vkBindImageMemory(d,infos[0].image,infos[0].memory,infos[0].memoryOffset);
 pthread_mutex_lock(&native_lock);for(uint32_t k=0;k<n;k++)if(memory_entry(d,infos[k].memory)){pthread_mutex_unlock(&native_lock);return VK_ERROR_FEATURE_NOT_PRESENT;}pthread_mutex_unlock(&native_lock);return f(d,n,infos);
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkBindImageMemory2KHR(VkDevice d,uint32_t n,const VkBindImageMemoryInfo*infos){return vkBindImageMemory2(d,n,infos);}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetPhysicalDeviceImageFormatProperties2(VkPhysicalDevice p,const VkPhysicalDeviceImageFormatInfo2*c,VkImageFormatProperties2*out){
 PFN_vkGetPhysicalDeviceImageFormatProperties2 f=(PFN_vkGetPhysicalDeviceImageFormatProperties2)resolve(K_PHYSICAL,(uintptr_t)p,"vkGetPhysicalDeviceImageFormatProperties2");if(!f||!c||!out)return VK_ERROR_INITIALIZATION_FAILED;
 const VkBaseInStructure*x=(const VkBaseInStructure*)c->pNext;
 if(!x||x->sType!=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO||((const VkPhysicalDeviceExternalImageFormatInfo*)x)->handleType!=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OH_NATIVE_BUFFER_BIT_OHOS)return f(p,c,out);
 if(x->pNext||c->flags||c->type!=VK_IMAGE_TYPE_2D||c->format!=VK_FORMAT_R8G8B8A8_UNORM)return VK_ERROR_FORMAT_NOT_SUPPORTED;
 VkPhysicalDeviceImageFormatInfo2 c2=*c;c2.pNext=NULL;c2.tiling=VK_IMAGE_TILING_OPTIMAL;c2.usage|=VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT;
 VkImageFormatProperties2 o2={.sType=VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2};VkResult ret=f(p,&c2,&o2);if(ret!=VK_SUCCESS)return ret;out->imageFormatProperties=o2.imageFormatProperties;
 for(VkBaseOutStructure*t=(VkBaseOutStructure*)out->pNext;t;t=t->pNext){if(t->sType==VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES){VkExternalImageFormatProperties*ep=(VkExternalImageFormatProperties*)t;ep->externalMemoryProperties=(VkExternalMemoryProperties){.externalMemoryFeatures=VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT|VK_EXTERNAL_MEMORY_FEATURE_DEDICATED_ONLY_BIT,.compatibleHandleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_OH_NATIVE_BUFFER_BIT_OHOS,.exportFromImportedHandleTypes=0};}
 else if(t->sType==VK_STRUCTURE_TYPE_NATIVE_BUFFER_USAGE_OHOS)((VkNativeBufferUsageOHOS*)t)->OHOSNativeBufferUsage=8ull|256ull|512ull;else return VK_ERROR_FORMAT_NOT_SUPPORTED;}
 return VK_SUCCESS;
}
PUB VKAPI_ATTR VkResult VKAPI_CALL vkGetPhysicalDeviceImageFormatProperties2KHR(VkPhysicalDevice p,const VkPhysicalDeviceImageFormatInfo2*c,VkImageFormatProperties2*out){return vkGetPhysicalDeviceImageFormatProperties2(p,c,out);}
