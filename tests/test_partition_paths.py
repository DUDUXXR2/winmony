import tempfile,unittest
from pathlib import Path
from partition_paths import configured_overflow, location, verify_image_path

class PartitionPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/"default";self.root.mkdir()
        self.over=Path(self.tmp.name).resolve()/"overflow";self.over.mkdir()
        self.normal=self.root/"system.img";self.normal.write_bytes(b"default")
        self.alt=self.over/"system.img";self.alt.write_bytes(b"overflow")
    def test_default_location(self):
        self.assertEqual(location(self.root,"system",{}),self.normal)
        self.assertEqual(verify_image_path(self.root,{"name":"system","path":str(self.normal),"bytes":7},{}),self.normal)
    def test_one_explicit_overflow(self):
        cfg=configured_overflow({"pc_partition_overflow":{"system":str(self.alt)}})
        self.assertEqual(verify_image_path(self.root,{"name":"system","path":str(self.alt),"bytes":8},cfg),self.alt)
        self.assertEqual(location(self.root,"vendor",cfg),self.root/"vendor.img")
    def test_reject_manifest_arbitrary_location_even_if_same_name(self):
        with self.assertRaises(RuntimeError):verify_image_path(self.root,{"name":"system","path":str(self.alt),"bytes":8},{})
    def test_reject_default_when_overflow_explicit(self):
        with self.assertRaises(RuntimeError):verify_image_path(self.root,{"name":"system","path":str(self.normal),"bytes":7},{"system":str(self.alt)})
    def test_reject_wrong_size(self):
        with self.assertRaises(RuntimeError):verify_image_path(self.root,{"name":"system","path":str(self.normal),"bytes":1},{})
    def test_reject_relative_wrong_filename_or_unknown(self):
        for bad in ("system.img",str(self.over/"vendor.img")):
            with self.assertRaises(ValueError):location(self.root,"system",{"system":bad})
        with self.assertRaises(ValueError):configured_overflow({"pc_partition_overflow":{"other":str(self.alt)}})
