import unittest
from mesa_software_plan import mesa_stage_plan

class MesaSoftwarePlanTests(unittest.TestCase):
    def base(self):
        return ["echo WINMONY_ACTUAL_VDI_OVERLAY_READY",
                "echo WINMONY_ORIGINAL_VULKAN_RETAINED_NO_EXTERNAL_REFERENCE",
                "echo ORIGINAL_PERMISSION_POLICIES_UNCHANGED",
                "env PATH=/system/bin:/bin:/sbin /mnt/msh-bms-owner 1/tmp/hmroot /system/bin/init /bin/init",
                "echo INIT_PID=$!"]
    def test_stages_actual_backend_before_original_init(self):
        result=mesa_stage_plan(self.base(),"/dev/vdi")
        s="\n".join(result)
        self.assertIn("= WMMESA",s)
        self.assertIn("mount -o ro /dev/vdi1",s)
        self.assertIn("apk add --no-network",s)
        self.assertIn("ORIGINAL_PERMISSION_POLICIES_UNCHANGED",s)
        self.assertIn("LD_LIBRARY_PATH=/system/lib64/winmony-mesa",s)
        self.assertIn("WINMONY_MESA_NATIVE_BUFFER_SOFTWARE_BACKEND_STAGED_NOT_DESKTOP",s)
        self.assertLess(s.index("WINMONY_MESA_NATIVE_BUFFER_SOFTWARE_BACKEND_STAGED_NOT_DESKTOP"),s.index("/system/bin/init /bin/init"))
    def test_requires_exact_original_plan_and_device(self):
        for bad in ("C:", "/dev/sda", "/dev/vdi; false"):
            with self.assertRaises(RuntimeError):mesa_stage_plan(self.base(),bad)
        with self.assertRaises(RuntimeError):mesa_stage_plan(self.base()[2:],"/dev/vdi")
        with self.assertRaises(RuntimeError):mesa_stage_plan(self.base()+self.base(),"/dev/vdi")
