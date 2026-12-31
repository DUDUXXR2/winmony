"""Read-only Windows Vulkan GPU capability test. No device settings, driver changes or external network."""
import ctypes as c, struct, json, sys
from pathlib import Path
U=c.c_uint32; P=c.c_void_p; I=c.c_int32
class InstanceInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('pApplicationInfo',P),('enabledLayerCount',U),('ppEnabledLayerNames',P),('enabledExtensionCount',U),('ppEnabledExtensionNames',P)]
class QueueInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('queueFamilyIndex',U),('queueCount',U),('pQueuePriorities',c.POINTER(c.c_float))]
class DeviceInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('queueCreateInfoCount',U),('pQueueCreateInfos',c.POINTER(QueueInfo)),('enabledLayerCount',U),('ppEnabledLayerNames',P),('enabledExtensionCount',U),('ppEnabledExtensionNames',P),('pEnabledFeatures',P)]
class QueueProps(c.Structure):
    _fields_=[('queueFlags',U),('queueCount',U),('timestampValidBits',U),('minImageTransferGranularity',U*3)]
class BufferInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('size',c.c_uint64),('usage',U),('sharingMode',U),('queueFamilyIndexCount',U),('pQueueFamilyIndices',P)]
class MemReq(c.Structure):
    _fields_=[('size',c.c_uint64),('alignment',c.c_uint64),('memoryTypeBits',U)]
class MemInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('allocationSize',c.c_uint64),('memoryTypeIndex',U)]
class PoolInfo(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('queueFamilyIndex',U)]
class CmdAlloc(c.Structure):
    _fields_=[('sType',U),('pNext',P),('commandPool',P),('level',U),('commandBufferCount',U)]
class CmdBegin(c.Structure):
    _fields_=[('sType',U),('pNext',P),('flags',U),('pInheritanceInfo',P)]
class MemBarrier(c.Structure):
    _fields_=[('sType',U),('pNext',P),('srcAccessMask',U),('dstAccessMask',U)]
class Submit(c.Structure):
    _fields_=[('sType',U),('pNext',P),('waitSemaphoreCount',U),('pWaitSemaphores',P),('pWaitDstStageMask',P),('commandBufferCount',U),('pCommandBuffers',c.POINTER(P)),('signalSemaphoreCount',U),('pSignalSemaphores',P)]
def verify_gpu_commands(bind,physical,logical,queue,idx):
    """Submit a real Vulkan transfer command and check the GPU-produced bytes, not just device enumeration."""
    V=c.c_uint64
    create_buffer=bind('vkCreateBuffer',I,[P,c.POINTER(BufferInfo),P,c.POINTER(P)]);destroy_buffer=bind('vkDestroyBuffer',None,[P,P,P]);get_req=bind('vkGetBufferMemoryRequirements',None,[P,P,c.POINTER(MemReq)]);get_mem=bind('vkGetPhysicalDeviceMemoryProperties',None,[P,P]);alloc=bind('vkAllocateMemory',I,[P,c.POINTER(MemInfo),P,c.POINTER(P)]);free=bind('vkFreeMemory',None,[P,P,P]);bind_mem=bind('vkBindBufferMemory',I,[P,P,P,V]);map_mem=bind('vkMapMemory',I,[P,P,V,V,U,c.POINTER(P)]);unmap=bind('vkUnmapMemory',None,[P,P]);create_pool=bind('vkCreateCommandPool',I,[P,c.POINTER(PoolInfo),P,c.POINTER(P)]);destroy_pool=bind('vkDestroyCommandPool',None,[P,P,P]);alloc_cmd=bind('vkAllocateCommandBuffers',I,[P,c.POINTER(CmdAlloc),c.POINTER(P)]);begin=bind('vkBeginCommandBuffer',I,[P,c.POINTER(CmdBegin)]);fill=bind('vkCmdFillBuffer',None,[P,P,V,V,U]);barrier=bind('vkCmdPipelineBarrier',None,[P,U,U,U,U,c.POINTER(MemBarrier),U,P,U,P]);end=bind('vkEndCommandBuffer',I,[P]);submit=bind('vkQueueSubmit',I,[P,U,c.POINTER(Submit),P]);wait=bind('vkQueueWaitIdle',I,[P]);size=65536;value=0x11223344;b=P();m=P();pool=P();mapped=P()
    def check(rc,stage):
        if rc!=0:raise RuntimeError(f'{stage}={rc}')
    try:
        bi=BufferInfo();bi.sType=12;bi.size=size;bi.usage=2;check(create_buffer(logical,c.byref(bi),None,c.byref(b)),'buffer')
        req=MemReq();get_req(logical,b,c.byref(req));mp=c.create_string_buffer(1024);get_mem(physical,mp);n=struct.unpack_from('<I',mp.raw)[0];assert n<=32
        mt=next((i for i in range(n) if req.memoryTypeBits&(1<<i) and struct.unpack_from('<I',mp.raw,4+i*8)[0]&6==6),None)
        if mt is None:return {'gpu_fill_verified':False,'reason':'no host-visible/coherent compatible memory'}
        mi=MemInfo();mi.sType=5;mi.allocationSize=req.size;mi.memoryTypeIndex=mt;check(alloc(logical,c.byref(mi),None,c.byref(m)),'allocate');check(bind_mem(logical,b,m,0),'bind');check(map_mem(logical,m,0,size,0,c.byref(mapped)),'map');c.memset(mapped,0,size)
        pi=PoolInfo();pi.sType=39;pi.queueFamilyIndex=idx;check(create_pool(logical,c.byref(pi),None,c.byref(pool)),'pool');ca=CmdAlloc();ca.sType=40;ca.commandPool=pool;ca.commandBufferCount=1;cmd=P();check(alloc_cmd(logical,c.byref(ca),c.byref(cmd)),'command buffer');cb=CmdBegin();cb.sType=42;cb.flags=1;check(begin(cmd,c.byref(cb)),'begin');fill(cmd,b,0,size,value);mb=MemBarrier();mb.sType=46;mb.srcAccessMask=0x1000;mb.dstAccessMask=0x2000;barrier(cmd,0x1000,0x4000,0,1,c.byref(mb),0,None,0,None);check(end(cmd),'end');su=Submit();su.sType=4;su.commandBufferCount=1;su.pCommandBuffers=c.pointer(cmd);check(submit(queue,1,c.byref(su),None),'submit');check(wait(queue),'queue wait');data=c.string_at(mapped,size);expected=struct.pack('<I',value)*(size//4);return {'gpu_fill_verified':data==expected,'bytes_verified':size if data==expected else 0}
    except Exception as e:return {'gpu_fill_verified':False,'reason':str(e)}
    finally:
        if mapped:unmap(logical,m)
        if pool:destroy_pool(logical,pool,None)
        if b:destroy_buffer(logical,b,None)
        if m:free(logical,m,None)
def main():
    lib=c.WinDLL('vulkan-1.dll')
    def bind(name,ret,args):
        fn=getattr(lib,name);fn.restype=ret;fn.argtypes=args;return fn
    create=bind('vkCreateInstance',I,[c.POINTER(InstanceInfo),P,c.POINTER(P)]);destroy=bind('vkDestroyInstance',None,[P,P]);enumerate_devices=bind('vkEnumeratePhysicalDevices',I,[P,c.POINTER(U),c.POINTER(P)]);props=bind('vkGetPhysicalDeviceProperties',None,[P,P]);queues=bind('vkGetPhysicalDeviceQueueFamilyProperties',None,[P,c.POINTER(U),c.POINTER(QueueProps)]);create_dev=bind('vkCreateDevice',I,[P,c.POINTER(DeviceInfo),P,c.POINTER(P)]);destroy_dev=bind('vkDestroyDevice',None,[P,P]);get_queue=bind('vkGetDeviceQueue',None,[P,U,U,c.POINTER(P)]);wait_idle=bind('vkQueueWaitIdle',I,[P])
    instance=P();info=InstanceInfo();info.sType=1;rc=create(c.byref(info),None,c.byref(instance));result=[]
    if rc!=0:raise RuntimeError(f'vkCreateInstance={rc}')
    try:
        n=U();rc=enumerate_devices(instance,c.byref(n),None)
        if rc!=0 or n.value>64:raise RuntimeError(f'vkEnumeratePhysicalDevices={rc}, count={n.value}')
        devs=(P*n.value)();rc=enumerate_devices(instance,c.byref(n),devs)
        if rc!=0:raise RuntimeError(f'vkEnumeratePhysicalDevices={rc}')
        for dev in devs:
            buf=c.create_string_buffer(4096);props(dev,buf);api,driver,vendor,device,kind=struct.unpack_from('<5I',buf.raw);name=buf.raw[20:276].split(b'\0')[0].decode('utf-8','replace');version=f'{(api>>22)&127}.{(api>>12)&1023}.{api&4095}'
            count=U();queues(dev,c.byref(count),None);families=(QueueProps*count.value)();queues(dev,c.byref(count),families)
            idx=next((i for i,x in enumerate(families) if x.queueFlags&1 and x.queueCount),None);status='no_graphics_queue';qstatus=None;command_test={}
            if idx is not None:
                priority=c.c_float(1);qi=QueueInfo();qi.sType=2;qi.queueCount=1;qi.queueFamilyIndex=idx;qi.pQueuePriorities=c.pointer(priority);di=DeviceInfo();di.sType=3;di.queueCreateInfoCount=1;di.pQueueCreateInfos=c.pointer(qi);logical=P();rc=create_dev(dev,c.byref(di),None,c.byref(logical));status=f'vkCreateDevice={rc}'
                if rc==0:
                    try:
                        queue=P();get_queue(logical,idx,0,c.byref(queue));qstatus=wait_idle(queue) if queue else None
                        if qstatus==0:command_test=verify_gpu_commands(bind,dev,logical,queue,idx)
                    finally:destroy_dev(logical,None)
            result.append({'name':name,'vendor_id':f'0x{vendor:04x}','device_id':f'0x{device:04x}','device_type':kind,'vulkan_api':version,'graphics_queue_family':idx,'logical_device':status,'queue_idle_result':qstatus,**command_test})
    finally:destroy(instance,None)
    print(json.dumps({'devices':result,'note':'real host GPU command submission and readback; not guest rendering'},indent=2));return 0 if any(x['logical_device']=='vkCreateDevice=0' and x['queue_idle_result']==0 for x in result) else 2
if __name__=='__main__':raise SystemExit(main())
