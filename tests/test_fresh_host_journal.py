import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import workflow


class FreshHostJournalTests(unittest.TestCase):
    def test_no_inherited_ready_states(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / "state"
            log = state / "workflow.jsonl"
            with patch.object(workflow, "STATE", state), patch.object(workflow, "LOG", log):
                workflow.init_verified()
                events = workflow.events()
                self.assertEqual(len(events), len(workflow.STAGES))
                self.assertTrue(all(x["status"] == "pending" for x in events))
                self.assertEqual(len(workflow.stage_snapshot()), len(workflow.STAGES))
                workflow.init_verified()
                self.assertEqual(workflow.events(), events)


if __name__ == "__main__":
    unittest.main()
