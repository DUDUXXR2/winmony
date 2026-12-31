import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host_profile import assess

def sample(vendor='0x8086',kind=1,passed=True):
    return {'name':'synthetic test fixture','vendor_id':vendor,'device_id':'0x0000','device_type':kind,'logical_device':'vkCreateDevice=0','queue_idle_result':0,'gpu_fill_verified':passed,'bytes_verified':65536,'vulkan_api':'1.2.0'}
class Rules(unittest.TestCase):
    def test_intel_host_only(self):
        v=assess([sample(),sample()]);self.assertTrue(v['host_command_test_passed']);self.assertEqual(len(v['eligible_gpus']),1);self.assertEqual(v['recommended_display'],'virtio-software')
    def test_nvidia_discrete_preferred(self):
        v=assess([sample(),sample('0x10de',2)]);self.assertEqual(v['selected_gpu']['vendor'],'nvidia');self.assertFalse(v['harmony_hardware_rendering_verified'])
    def test_failed_gpu_not_claimed(self):self.assertFalse(assess([sample(passed=False)])['host_command_test_passed'])
    def test_guest_evidence_must_match(self):
        e={'backend':'vulkan','host_vendor_id':'0x10de','host_device_id':'0x0000','harmony_frame_verified':True,'output_pixels_verified':True};self.assertFalse(assess([sample()],e)['harmony_hardware_rendering_verified'])
if __name__=='__main__':unittest.main()
