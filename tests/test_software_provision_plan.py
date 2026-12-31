import unittest
from software_provision_plan import complete_provision_plan, PROVISION_COMPLETE

class CompleteProvisionTests(unittest.TestCase):
    def test_replaces_only_known_baseline_provision(self):
        lines=["before","if [ ! -d data/.winmony-software-chip ]; then baseline; fi","after"]
        self.assertEqual(complete_provision_plan(lines),["before",PROVISION_COMPLETE,"after"])
        self.assertTrue(lines[1].endswith("baseline; fi"))
    def test_fail_closed_without_unique_known_step(self):
        with self.assertRaises(RuntimeError):complete_provision_plan(["unrelated"])
    def test_provision_guards_existing_state(self):
        self.assertIn("WINMONY_EXISTING_SOFTWARE_CHIP_NOT_REPLACED",PROVISION_COMPLETE)
        self.assertIn("WINMONY_OLD_KEYSTORE_PRESENT_DO_NOT_REPLACE",PROVISION_COMPLETE)
        self.assertIn("apk add --no-network",PROVISION_COMPLETE)
        self.assertNotIn("--allow-untrusted",PROVISION_COMPLETE)
