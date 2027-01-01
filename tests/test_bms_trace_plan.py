import unittest
from bms_trace_plan import trace_bms_plan, BEFORE_INIT, AFTER_INIT, ACCOUNT_MONITOR, SCENE_MONITOR, READ_ONLY_ACTIONS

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
        self.assertEqual(out.count(SCENE_MONITOR),1)
        self.assertIn("hilog -x",SCENE_MONITOR)
        self.assertIn("rc=$?",SCENE_MONITOR)
        self.assertIn('head -c "$left"',SCENE_MONITOR)
        for term in ("installs/BMSInstalld", "OpenEncryptionHandle", "foundation/BMS", "CODE_CRYPTO", "SoEncr",
                     "CreateBundleAndDataDir", "CheckCriticalAppAreInstalled",
                     "UpdateBundleInstallState", "grep -viE", "credential"):
            self.assertIn(term,SCENE_MONITOR)
        for action in ("scene_install_trace","scene_native_trace"):
            self.assertIn("/tmp/scene-install.log",READ_ONLY_ACTIONS[action])
        self.assertIn("needReInstall",READ_ONLY_ACTIONS["scene_install_trace"])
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
