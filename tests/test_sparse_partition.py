import hashlib, os, pathlib, tempfile, unittest
from prepare_pc_sparse import SparseWriter, allocation_bound, PAGE

class SparsePartitionTests(unittest.TestCase):
    def test_zero_bound_and_partial_nonzero_page(self):
        self.assertEqual(allocation_bound(bytes(PAGE*2)),0)
        self.assertEqual(allocation_bound(bytes(PAGE)+b"a"),PAGE)

    @unittest.skipUnless(os.name=="nt","NTFS-specific")
    def test_real_sparse_file_digest(self):
        with tempfile.TemporaryDirectory(dir=r"D:\ToolCache\Temp") as td:
            p=pathlib.Path(td)/"sparse-test.img"
            data=bytes(PAGE*16)+bytes(range(256))*256+bytes(PAGE*16)+b"end"
            with p.open("wb") as f:
                w=SparseWriter(f);w.write(data);w.finish()
            self.assertEqual(p.stat().st_size,len(data))
            self.assertEqual(hashlib.sha256(p.read_bytes()).digest(),hashlib.sha256(data).digest())
            self.assertTrue(p.stat().st_file_attributes & 0x200)
            import ctypes
            k=ctypes.WinDLL("kernel32",use_last_error=True);fn=k.GetCompressedFileSizeW
            fn.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_ulong)];fn.restype=ctypes.c_ulong
            upper=ctypes.c_ulong();lower=fn(str(p),ctypes.byref(upper));physical=(upper.value<<32)|lower
            self.assertLessEqual(physical,allocation_bound(data))

if __name__=="__main__":unittest.main()
