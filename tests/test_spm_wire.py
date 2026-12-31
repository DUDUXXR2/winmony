import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from compat.spm_wire import *
def fixture(token=1,op=37,version=1,reserved=0,offset=4):
    name=b'init';bitmap=bytearray(256);struct.pack_into('<I',bitmap,(op//32)*4,1<<(op%32));body=name+bitmap
    e=ENTRY.pack(version,1,token,0,0,len(name),0,0,0,0,0,256,0,offset,len(name)+256,0x1000,*([reserved]+[0]*31));return HEADER.pack(1,0)+e,lambda addr,size:bytes(body) if addr==0x1000 and size==len(body) else b''
class SPMTests(unittest.TestCase):
    def test_real_wire_layout(self):
        b,r=fixture();x=parse_update(b,r)[0];self.assertEqual(x.token,1);self.assertEqual(len(x.bitmap),256)
    def test_reject_malformed(self):
        for kwargs in ({'token':0},{'version':2},{'reserved':1},{'offset':3}):
            b,r=fixture(**kwargs)
            with self.assertRaises(WireError):parse_update(b,r)
    def test_inaccessible_guest(self):
        b,_=fixture()
        with self.assertRaises(WireError):parse_update(b,lambda *_:b'')
    def test_authorization_and_bitmap(self):
        issuer=object();t=PermissionTable(issuer);b,r=fixture();es=parse_update(b,r)
        with self.assertRaises(PermissionError):t.add(object(),es)
        t.add(issuer,es);self.assertTrue(t.permits(1,37));self.assertFalse(t.permits(1,36));self.assertFalse(t.permits(99,37));self.assertFalse(t.permits_extended(1,37))
        with self.assertRaises(FileExistsError):t.add(issuer,es)
        t.remove(issuer,1);self.assertFalse(t.permits(1,37))
    def test_update_and_atomic_duplicate(self):
        issuer=object();t=PermissionTable(issuer);b,r=fixture(op=1);t.add(issuer,parse_update(b,r));b,r=fixture(op=2);t.update(issuer,parse_update(b,r));self.assertFalse(t.permits(1,1));self.assertTrue(t.permits(1,2))
        with self.assertRaises(FileExistsError):t.add(issuer,parse_update(b,r)*2)
if __name__=='__main__':unittest.main()
