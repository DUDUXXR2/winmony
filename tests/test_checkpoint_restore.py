import tempfile
import unittest
from pathlib import Path
from checkpoint_restore import verified_checkpoint,sha256_file
from software_provision_plan import complete_provision_plan,RESTORE_COMPLETE


class CheckpointRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent=Path(self.tmp.name).resolve()
        self.directory=self.parent/"snapshot-temp"
        self.directory.mkdir()
        self.image=self.directory/"bms-1234567890123456789-20261231-200000.qcow2"
        self.image.write_bytes(b"checkpoint test only")
        self.sha=sha256_file(self.image)

    def test_verified_checkpoint_exact_scope_and_digest(self):
        self.assertEqual(verified_checkpoint(self.image,self.directory,{self.parent},self.sha),self.image)

    def test_different_digest_fails(self):
        with self.assertRaises(RuntimeError):
            verified_checkpoint(self.image,self.directory,{self.parent},"0"*64)

    def test_unapproved_directory_or_partial_fails(self):
        with self.assertRaises(RuntimeError):
            verified_checkpoint(self.image,self.directory,set(),self.sha)
        part=self.image.with_suffix(".partial")
        part.write_bytes(self.image.read_bytes())
        with self.assertRaises(RuntimeError):
            verified_checkpoint(part,self.directory,{self.parent},self.sha)

    def test_same_name_outside_approved_directory_fails(self):
        outside=self.parent/self.image.name
        outside.write_bytes(self.image.read_bytes())
        with self.assertRaises(RuntimeError):
            verified_checkpoint(outside,self.directory,{self.parent},self.sha)

    def test_restore_uses_existing_complete_material_only(self):
        before=["first","if [ ! -d data/.winmony-software-chip ]; then baseline; fi","last"]
        self.assertEqual(complete_provision_plan(before,restore=True),["first",RESTORE_COMPLETE,"last"])
        self.assertIn("test ! -e data/.winmony-software-chip.new",RESTORE_COMPLETE)
        self.assertIn("anon_dev.key",RESTORE_COMPLETE)
        for forbidden in ("/dev/urandom","openssl gen","provision_droidmony_software_instance.sh","rm -","mkdir"):
            self.assertNotIn(forbidden,RESTORE_COMPLETE)

    def test_restore_rejects_missing_provision_step(self):
        with self.assertRaises(RuntimeError):complete_provision_plan(["unrelated"],restore=True)
