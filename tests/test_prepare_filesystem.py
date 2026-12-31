import tempfile
import unittest
from pathlib import Path
from prepare import filesystem_type


class VerifiedFilesystemTypeTests(unittest.TestCase):
    def test_known_types_and_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"sample.img"
            sample=bytearray(4096)
            sample[1080:1082]=bytes.fromhex("53ef")
            p.write_bytes(sample)
            self.assertEqual(filesystem_type(p),"ext4")
            sample=bytearray(4096)
            sample[1024:1028]=bytes.fromhex("e2e1f5e0")
            p.write_bytes(sample)
            self.assertEqual(filesystem_type(p),"erofs")
            p.write_bytes(bytes(4096))
            with self.assertRaises(ValueError):
                filesystem_type(p)


if __name__=="__main__":unittest.main()
