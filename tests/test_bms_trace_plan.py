import unittest
from bms_trace_plan import trace_bms_plan, BEFORE_INIT, AFTER_INIT, ACCOUNT_MONITOR, SCENE_MONITOR, SCENE_NATIVE_MONITOR, READ_ONLY_ACTIONS

class TracePlanTests(unittest.TestCase):
    def test_only_init_is_replaced(self):
        cmd="env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0 >/tmp/init.log 2>&1 &"
        lines=["/mnt/msh-spm-bootstrap -d /tmp/hmroot",cmd,"echo INIT_PID=$!","sleep 10"]
        out=trace_bms_plan(lines)
        self.assertEqual(out[0],lines[0])
        self.assertEqual(out[1],BEFORE_INIT)
        self.assertEqual(out[2],cmd.replace("msh-spm-bootstrap","msh-bms-trace"))
        self.assertEqual(out[3:],[lines[2],AFTER_INIT,ACCOUNT_MONITOR,lines[3]])
        self.assertEqual(lines[1],cmd)
    def test_restore_preserves_exact_scene_installer_observation(self):
        cmd="env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0 >/tmp/init.log 2>&1 &"
        out=trace_bms_plan([cmd,"echo INIT_PID=$!"],scene_monitor=True)
        self.assertIn(SCENE_MONITOR,out)
        self.assertIn(SCENE_NATIVE_MONITOR,out)
        self.assertIn("CreateBundleAndDataDir",SCENE_NATIVE_MONITOR)
        self.assertIn("[ -s /tmp/scene-install.log ]",SCENE_MONITOR)
        self.assertIn("CheckCriticalAppAreInstalled",SCENE_MONITOR)
        self.assertIn("head -c 2097152",SCENE_MONITOR)
        self.assertIn("foundation/BMS",READ_ONLY_ACTIONS["scene_install_trace"])
        self.assertIn("CODE_CRYPTO",READ_ONLY_ACTIONS["scene_install_trace"])
        self.assertIn("scene-install-error.log",SCENE_MONITOR)
        self.assertNotIn("bm install",SCENE_MONITOR)
    def test_fail_closed_on_unknown_init(self):
        with self.assertRaises(RuntimeError):trace_bms_plan(["echo INIT_PID=$!"])
    def test_readonly_no_service_control(self):
        self.assertFalse(any("param set" in v or "kill -" in v for v in READ_ONLY_ACTIONS.values()))

    def test_account_db_observation_only_filters_metadata(self):
        command=READ_ONLY_ACTIONS["account_db_calls"]
        self.assertIn("^WMACCOUNTDB ",command)
        self.assertNotIn("param set",command)
        self.assertNotIn("/data/",command)
