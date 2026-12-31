"""Generate actual Vulkan dispatch wrappers from installed public SDK declarations."""
import pathlib,re,sys
headers=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);
handles={'VkInstance':'K_INSTANCE','VkPhysicalDevice':'K_PHYSICAL','VkDevice':'K_DEVICE','VkQueue':'K_QUEUE','VkCommandBuffer':'K_COMMAND'}
custom={'vkGetInstanceProcAddr':'K_INSTANCE','vkGetDeviceProcAddr':'K_DEVICE','vkEnumerateInstanceLayerProperties':'K_GLOBAL','vkCreateInstance':'K_GLOBAL','vkDestroyInstance':'K_INSTANCE','vkEnumeratePhysicalDevices':'K_INSTANCE','vkEnumeratePhysicalDeviceGroups':'K_INSTANCE','vkEnumeratePhysicalDeviceGroupsKHR':'K_INSTANCE','vkCreateDevice':'K_PHYSICAL','vkDestroyDevice':'K_DEVICE','vkGetDeviceQueue':'K_DEVICE','vkGetDeviceQueue2':'K_DEVICE','vkAllocateCommandBuffers':'K_DEVICE','vkFreeCommandBuffers':'K_DEVICE','vkDestroyCommandPool':'K_DEVICE'}
custom.update({"vkEnumerateDeviceExtensionProperties":"K_PHYSICAL","vkCreateImage":"K_DEVICE","vkDestroyImage":"K_DEVICE","vkGetSwapchainGrallocUsageOHOS":"K_DEVICE","vkAcquireImageOHOS":"K_DEVICE","vkQueueSignalReleaseImageOHOS":"K_QUEUE","vkSetNativeFenceFdOpenHarmony":"K_DEVICE","vkGetNativeFenceFdOpenHarmony":"K_QUEUE"})
custom.update({"vkGetNativeBufferPropertiesOHOS":"K_DEVICE","vkGetMemoryNativeBufferOHOS":"K_DEVICE","vkAllocateMemory":"K_DEVICE","vkFreeMemory":"K_DEVICE","vkBindImageMemory":"K_DEVICE","vkBindImageMemory2":"K_DEVICE","vkBindImageMemory2KHR":"K_DEVICE","vkGetPhysicalDeviceImageFormatProperties2":"K_PHYSICAL","vkGetPhysicalDeviceImageFormatProperties2KHR":"K_PHYSICAL"})
protos={}
for f in ('vulkan_core.h','vulkan_ohos.h'):
 s=(headers/f).read_text(encoding='utf-8',errors='replace');s=re.sub(r'/\*.*?\*/|//[^\n]*','',s,flags=re.S);s=re.sub(r'__attribute__\s*\(\(__availability__\([^)]*\)\)\)','',s)
 for ret,name,args in re.findall(r'VKAPI_ATTR\s+([\w\s*]+?)\s+VKAPI_CALL\s+(vk\w+)\s*\((.*?)\)\s*;',s,re.S):
  ret=' '.join(ret.split());args=' '.join(args.split());protos[name]=(ret,args)
lines=['/* generated from public SDK declarations; do not edit */'];table=[];unsupported=[]
for name,(ret,args) in sorted(protos.items()):
 params=[] if args in ('','void') else args.split(',');arg_names=[]
 for par in params:
  m=re.search(r'([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*$',par.strip())
  if not m:raise RuntimeError(f'unparsed param {name}: {par}')
  arg_names.append(m.group(1))
 first=re.search(r'\b(Vk\w+)\b',params[0]) if params else None;k=handles.get(first.group(1),'K_GLOBAL') if first else 'K_GLOBAL';k=custom.get(name,k);table.append((name,k))
 if name in custom:continue
 h='(uintptr_t)'+arg_names[0] if k!='K_GLOBAL' else '0';call=f'f({", ".join(arg_names)})'
 result=f'return {call};' if ret!='void' else f'{call};'
 failure='return VK_ERROR_EXTENSION_NOT_PRESENT;' if ret=='VkResult' else f'fatal("{name}");'+('return 0;' if ret!='void' else 'return;')
 lines.append(f'PUB VKAPI_ATTR {ret} VKAPI_CALL {name}({args or "void"})'+'{'+f'PFN_{name} f=(PFN_{name})resolve({k},{h},"{name}");if(!f){{fprintf(stderr,"WINMONY_VK_UNAVAILABLE {name}\\n");{failure}}}{result}'+'}')
for name,k in custom.items():
 if name not in protos:table.append((name,k))
lines.append('static struct {const char*n;PFN_vkVoidFunction f;unsigned kind;} direct_exports[]={')
lines.extend(f'{{"{name}",(PFN_vkVoidFunction){name},{k}}},' for name,k in table)
lines.append('};')
lines.append('static PFN_vkVoidFunction exported(const char*n,unsigned*k){for(unsigned i=0;i<sizeof direct_exports/sizeof direct_exports[0];i++)if(!strcmp(n,direct_exports[i].n)){if(k)*k=direct_exports[i].kind;return direct_exports[i].f;}return NULL;}')
out.write_text('\n'.join(lines)+'\n',encoding='utf-8');print('Generated declarations',len(protos),'exports',len(table))