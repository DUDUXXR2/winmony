import unittest
from pathlib import Path
from verified_fscrypt_plan import derive_policy, verified_fscrypt_plan, EXPECTED

class OriginalFscryptTests(unittest.TestCase):
    def test_original_mode_is_preserved(self):
        text="/dev/block/by-name/userdata /data hmfs noatime,fscrypt="+EXPECTED+" wait"
        self.assertEqual(derive_policy(text),EXPECTED)

    def test_reject_unknown_missing_or_duplicate_config(self):
        prefix="/dev/block/by-name/userdata /data hmfs "
        for text in (prefix+"ro wait",prefix+"fscrypt=0 wait",
                     prefix+"fscrypt=2:aes-256-cts:aes-256-xts wait",
                     prefix+"fscrypt="+EXPECTED+" wait\n"+prefix+"fscrypt="+EXPECTED+" wait"):
            with self.subTest(text=text),self.assertRaises(RuntimeError):
                derive_policy(text)

    def test_insert_only_before_original_init(self):
        init="env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0"
        candidate=Path("storage-daemon-original-fscrypt-123.cfg"),"a"*64,"b"*64
        source=["before",init,"echo INIT_PID=$!"]
        result=verified_fscrypt_plan(source,candidate)
        self.assertEqual(result[0],source[0])
        self.assertEqual(result[2:],source[1:])
        self.assertIn("sha256sum /tmp/hmroot/system/etc/init/storage_daemon.cfg",result[1])
        self.assertIn("WINMONY_VERIFIED_ORIGINAL_ENCRYPTION_CONFIGURATION_INSTALLED",result[1])
        with self.assertRaises(RuntimeError):
            verified_fscrypt_plan([init,init],candidate)
if __name__=="__main__":unittest.main()