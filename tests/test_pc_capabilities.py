import unittest
from pc_capabilities import inspect_capabilities


class EmulatorProfileTest(unittest.TestCase):
    def setUp(self):
        self.help = {
            '-accel': 'Accelerators supported in QEMU binary:\ntcg\n',
            '-machine': 'virt  ARM platform\n',
            '-display': 'Available display backend types:\nsdl\n',
            '-cpu': '  cortex-a76\n',
            '-device': '\n'.join(f'name "{name}", bus PCI' for name in
                                ('virtio-gpu-pci', 'virtio-blk-pci', 'virtio-scsi-pci',
                                 'scsi-cd', 'virtio-keyboard-pci', 'virtio-mouse-pci'))
        }

    def inspect(self):
        return inspect_capabilities('qemu-system-aarch64', self.help.__getitem__)

    def test_exact_backend(self):
        self.assertEqual(self.inspect()['missing'], [])
        self.help['-accel'] = 'whpx\nrootstock\n'
        self.assertEqual(self.inspect()['missing'], ['accel:tcg'])

    def test_no_substring_matches(self):
        self.help['-machine'] = 'virt-11.2   platform\n'
        self.help['-cpu'] = 'cortex-a76-test\n'
        self.help['-display'] = 'sdl2\n'
        self.help['-device'] = self.help['-device'].replace('virtio-gpu-pci', 'virtio-gpu-pci-extra')
        self.assertEqual(self.inspect()['missing'], ['machine:virt', 'cpu:cortex-a76',
                                                      'display:sdl', 'device:virtio-gpu-pci'])

    def test_unavailable_probe_is_not_a_pass(self):
        del self.help['-device']
        with self.assertRaises(KeyError):
            self.inspect()
