import unittest
from storage_only_plan import storage_only_plan


class StorageOnlyPlanTests(unittest.TestCase):
    def test_keeps_original_init_and_storage(self):
        lines=["echo original storage","modprobe virtio_gpu || true","display replacement","echo WINMONY_ACTUAL_VDI_OVERLAY_READY","huks setup","/mnt/guest-display-bridge /tmp/run/arena /dev/fb0","vulkan replacement","echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED","env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot original-init"]
        result=storage_only_plan(lines)
        self.assertIn("echo original storage",result)
        self.assertIn("huks setup",result)
        self.assertIn(lines[-1],result)
        self.assertNotIn("display replacement",result)
        self.assertNotIn("vulkan replacement",result)
        self.assertIn("echo WINMONY_STORAGE_ONLY_NO_GRAPHICS_OR_DESKTOP_CLAIM",result)

    def test_fails_closed_on_changed_graphics_boundaries(self):
        with self.assertRaises(RuntimeError):storage_only_plan(["echo unexpected"])


if __name__=="__main__":unittest.main()
