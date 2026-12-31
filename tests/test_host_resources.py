import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host_resources import HostResources,sizing
class HostResourceTests(unittest.TestCase):
    def test_current_fixture(self):
        p=sizing(HostResources('i7-11370H','intel','amd64',4,8,15700,8000));self.assertEqual(p['recommended_vcpus'],4);self.assertEqual(p['recommended_memory_mib'],4096);self.assertFalse(p['same_isa_virtualization'])
    def test_future_fixture(self):
        p=sizing(HostResources('i5-12490F','intel','amd64',6,12,32768,24000));self.assertEqual(p['recommended_vcpus'],6);self.assertEqual(p['max_vcpus'],10)
    def test_amd_fixture(self):
        p=sizing(HostResources('Ryzen','amd','amd64',8,16,32768,12000));self.assertEqual(p['recommended_vcpus'],8);self.assertFalse(p['same_isa_virtualization'])
    def test_low_memory(self):
        p=sizing(HostResources('small','unknown','amd64',2,4,4096,2400));self.assertEqual(p['recommended_memory_mib'],1024);self.assertLessEqual(p['max_memory_mib'],2048)
if __name__=='__main__':unittest.main()
