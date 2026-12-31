import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_pc_live_droidmony_fresh_probe as live
from save_pc_checkpoint import request


class TraceTests(unittest.TestCase):
    def test_hilog_limits(self):
        self.assertLessEqual(len(live.early_filter().encode()), 127)
        with patch.object(live, 'EARLY_FILTER', 'a' * 128):
            with self.assertRaises(ValueError):
                live.early_filter()

    def test_disk_allowlist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            name = 'bms-1234567890123456789-20261231-120000.qcow2'
            (root/name).touch()
            self.assertEqual(live.select_disk(root, name), (root/name).resolve())
            for other in ('../'+name, 'winmony-desktop-data.qcow2', name+'.partial', '', 'C:/'+name):
                with self.assertRaises(ValueError):
                    live.select_disk(root, other)

    def test_qmp_ignores_events(self):
        class Reply(io.BytesIO):
            def write(self, payload):
                return len(payload)
        stream = Reply(b'{"event":"BLOCK_JOB_COMPLETED"}\n{"id":"query-name","return":{"name":"PC"}}\n')
        self.assertEqual(request(stream, 'query-name')['name'], 'PC')
        with self.assertRaises(RuntimeError):
            request(Reply(b'{"id":"query-name","error":"bad"}\n'), 'query-name')
        with self.assertRaises(ConnectionError):
            request(Reply(), 'query-name')
