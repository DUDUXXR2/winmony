import unittest
from serial_receipt import completed_receipt, tagged_command


class SerialReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tag = "012345abcdef"

    def test_input_echo_is_not_receipt(self):
        self.assertIsNone(completed_receipt("localhost:~# " + tagged_command("echo x", self.tag), self.tag))

    def test_old_receipt_is_not_current(self):
        self.assertIsNone(completed_receipt("WINMONY_DONE_abcdef012345=0\nlocalhost:~# ", self.tag))

    def test_receipt_without_prompt_is_pending(self):
        self.assertIsNone(completed_receipt("localhost:~# \nWINMONY_DONE_012345abcdef=0\n", self.tag))

    def test_nonzero_and_crlf(self):
        self.assertEqual(completed_receipt("result\r\nWINMONY_DONE_012345abcdef=17\r\nlocalhost:~# ", self.tag), 17)

    def test_success(self):
        self.assertEqual(completed_receipt("output\nWINMONY_DONE_012345abcdef=0\nlocalhost:~# ", self.tag), 0)


if __name__ == "__main__":
    unittest.main()
