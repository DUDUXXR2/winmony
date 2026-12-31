import unittest
from storage_only_plan import storage_only_plan,native_display_plan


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

    def test_native_display_preserves_real_vdi_and_keeps_original_vulkan(self):
        lines=["modprobe virtio_gpu || true","display replacement","echo WINMONY_ACTUAL_VDI_OVERLAY_READY","huks setup","/mnt/guest-display-bridge /tmp/run/arena /dev/fb0","input setup","mkdir -p vendor/lib64/passthrough system/bin","cp /mnt/libvk_swiftshader.so system/lib64/libvk_swiftshader.so","reference vulkan","echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED","original-init"]
        result=native_display_plan(lines)
        self.assertIn("display replacement",result)
        self.assertIn("input setup",result)
        self.assertIn("original-init",result)
        self.assertNotIn("reference vulkan",result)
        self.assertIn("echo WINMONY_ORIGINAL_VULKAN_RETAINED_NO_EXTERNAL_REFERENCE",result)
        with self.assertRaises(RuntimeError):native_display_plan(lines[:6])

    def test_fails_closed_on_changed_graphics_boundaries(self):
        with self.assertRaises(RuntimeError):storage_only_plan(["echo unexpected"])


if __name__=="__main__":unittest.main()
