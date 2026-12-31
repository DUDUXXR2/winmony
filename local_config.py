"""Headless local paths and QEMU command planning shared with the GUI."""
from __future__ import annotations
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ISO_NAME='alpine-virt-3.25.1-aarch64.iso'
ISO_SHA='cf1d3e11b10a910f56c09f5c72209f895ad568cc1bf05518958c3d1675bd4ebd'
ANSI=re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))')
class LocalConfig:
    def __init__(self, path=ROOT/'local-config.json'):
        self.data=json.loads(path.read_text(encoding='utf-8'))
        self.lab=Path(self.data['lab_root']).resolve()
        self.qemu=Path(self.data['qemu_root']).resolve()
        self.iso=self.lab/'images'/ISO_NAME
        self.msh=self.lab/'runtime-probe'/'msh'
        self.firmware=Path(self.data['firmware_path']).resolve()
        self.temp=Path(self.data['temp_dir']).resolve()
    def executable(self):
        return self.qemu/'bin'/'qemu-system-aarch64.exe'
    def bios(self):
        paths=list(self.qemu.rglob('edk2-aarch64-code.fd')) if self.qemu.is_dir() else []
        if len(paths)!=1: raise RuntimeError('缺少唯一 ARM64 UEFI 文件')
        return paths[0]
    def check_iso(self):
        if not self.iso.is_file(): raise RuntimeError('找不到已验证测试 ISO')
        if self.iso.stat().st_size != 106985472: raise RuntimeError('ISO 大小不匹配')
        h=hashlib.sha256()
        with self.iso.open('rb') as f:
            for data in iter(lambda:f.read(4*1024*1024),b''):h.update(data)
        if h.hexdigest()!=ISO_SHA: raise RuntimeError('ISO SHA256 校验失败')
        return h.hexdigest()
    def command(self, mapped=False):
        self.check_iso()
        exe=self.executable()
        if not exe.is_file():raise RuntimeError('QEMU ARM64 不存在')
        bios=self.bios()
        if ',' in str(self.iso):raise RuntimeError('ISO 路径不应含逗号')
        args=['-L',str(self.qemu/'share'/'qemu'),'-machine','virt','-accel','tcg,thread=multi,tb-size=256',
              '-cpu','cortex-a57','-smp','2','-m','1024','-bios',str(bios),
              '-drive',f'if=none,id=cd,media=cdrom,format=raw,readonly=on,file={self.iso}',
              '-device','virtio-scsi-pci','-device','scsi-cd,drive=cd',
              '-boot','d','-display','none','-serial','stdio','-monitor','none','-nic','none','-no-reboot']
        # Only an explicitly prepared test folder, never a physical disk or arbitrary host path.
        if mapped:
            folder=(self.lab/'runtime-probe').resolve()
            if not folder.is_relative_to(self.lab) or not self.msh.is_file():raise RuntimeError('缺少独立测试目录')
            if ',' in str(folder):raise RuntimeError('目录路径不应含逗号')
            args+=['-drive',f'if=none,id=probe,format=raw,readonly=on,file=fat:{folder.as_posix()}',
                   '-device','virtio-blk-pci,drive=probe']
        return str(exe),args
    def statuses(self):
        firmware_ok=self.firmware.is_file() and self.firmware.stat().st_size==11960779168
        return [('QEMU ARM64', self.executable().is_file(),'TCG 指令转译'),
                ('ARM64 Linux ISO',self.iso.is_file() and self.iso.stat().st_size==106985472,'启动时复核 SHA256'),
                ('Droidmony msh',self.msh.is_file(),'公开运行时编译产物'),
                ('MateBook OTA',firmware_ok,'设备专用更新包，不可直接启动')]
