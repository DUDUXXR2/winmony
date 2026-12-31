"""Winmony: independent desktop manager; not a HarmonyOS boot image."""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, shutil, subprocess
from pathlib import Path
from PySide6.QtCore import QProcess, QSize, Qt, QTimer, QThread, Signal, QUrl
from PySide6.QtGui import QIcon, QFont, QPixmap, QFontDatabase, QColor, QPainter, QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QFrame,QPushButton,QProgressBar,QComboBox,QStackedWidget,QCheckBox,QSpinBox,
    QHBoxLayout,QVBoxLayout,QGridLayout,QPlainTextEdit,QLineEdit,QFileDialog,QMessageBox,
    QSizePolicy,QScrollArea)

import workflow
from vm_settings import VMSettings,create_test_disk,capabilities
from host_resources import resource_plan
ROOT=Path(__file__).resolve().parent
ASSETS=ROOT/'assets'/'openharmony'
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

def icon(name, color=None):
    if not (ASSETS/name).is_file():return QIcon()
    source=QIcon(str(ASSETS/name))
    if color is None:return source
    pix=source.pixmap(48,48);painter=QPainter(pix)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn);painter.fillRect(pix.rect(),QColor(color));painter.end()
    return QIcon(pix)

QSS="""
QMainWindow, QWidget#shell {background:#f3f5f8;color:#18212c;}
QWidget {font-family:'Microsoft YaHei UI','Segoe UI';font-size:13px;}
QFrame#card {background:#ffffff;border:1px solid #e7ebf1;border-radius:20px;}
QFrame#side {background:#e9edf3;border:0;border-radius:22px;}
QLabel#title {font-size:26px;font-weight:700;color:#172330;}
QLabel#section {font-size:17px;font-weight:650;color:#25364a;}
QLabel#sub {font-size:12px;color:#63758a;}
QLabel#chip {background:#e8f1fd;color:#0a5fcc;border-radius:10px;padding:6px 10px;font-weight:600;}
QLabel#good {color:#2563b8;font-weight:600;}
QLabel#wait {color:#a06015;font-weight:600;}
QPushButton {background:#edf1f7;color:#233850;border:0;border-radius:13px;padding:11px 15px;font-weight:600;}
QPushButton:hover {background:#e0e9f6;} QPushButton:pressed {background:#cbdcf4;}
QPushButton#primary {background:#0a63d8;color:#fff;} QPushButton#primary:hover {background:#0958bf;}
QPushButton:disabled {background:#e7ebf0;color:#99a4af;}
QPlainTextEdit {background:#172334;color:#e0ecff; border:0;border-radius:12px;padding:12px;font-family:Consolas;font-size:12px;}
QProgressBar{background:#e8edf5;border:0;border-radius:8px;text-align:center;color:#273849;font-weight:600;min-height:18px;} QProgressBar::chunk{background:#0a63d8;border-radius:8px;} QComboBox{background:#edf1f7;border:0;border-radius:10px;padding:9px 12px;} QScrollBar:vertical {width:8px;background:transparent;margin:2px;} QScrollBar::handle:vertical {background:#c2cbd8;border-radius:4px;min-height:30px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;} QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;} QLineEdit {background:#f1f4f8;border:1px solid #dce3ed;border-radius:10px;padding:9px;}
"""
def label(text,kind=''):
    w=QLabel(text);w.setObjectName(kind);w.setWordWrap(True);return w
def card():
    w=QFrame();w.setObjectName('card');v=QVBoxLayout(w);v.setContentsMargins(18,16,18,16);v.setSpacing(10);return w,v
def btn(text, image=None, primary=False):
    b=QPushButton(text)
    if image:b.setIcon(icon(image,'#ffffff' if primary else '#304258'));b.setIconSize(QSize(19,19))
    if primary:b.setObjectName('primary')
    return b

class ImportThread(QThread):
    progress=Signal(object,object);result=Signal(dict);failed=Signal(str)
    def __init__(self,path,profile,parent=None):super().__init__(parent);self.path=path;self.profile=profile
    def run(self):
        try:self.result.emit(workflow.inspect(self.path,self.profile,self.progress.emit,self.isInterruptionRequested))
        except Exception as e:workflow.event('import-'+self.profile,'failed',str(e));self.failed.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self, config):
        super().__init__();self.cfg=config;self.setWindowTitle('Winmony · 桌面实验室');self.resize(1120,850)
        self.setMinimumSize(850,650);self.setStyleSheet(QSS);self.setWindowIcon(icon('ohos_ic_public_device_matebook.svg'))
        self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.MergedChannels);self.process.readyReadStandardOutput.connect(self.read_log);self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.error);self.raw_log='';self.boot_verified=False
        shell=QWidget();shell.setObjectName('shell');self.setCentralWidget(shell);outer=QHBoxLayout(shell);outer.setContentsMargins(16,16,16,16);outer.setSpacing(16)
        side=QFrame();side.setObjectName('side');side.setFixedWidth(210);s=QVBoxLayout(side);s.setContentsMargins(16,22,16,20);s.setSpacing(10)
        s.addWidget(label('Winmony','section'));s.addWidget(label('独立桌面兼容实验室','sub'));s.addSpacing(16)
        self.nav=btn('  运行环境','ohos_ic_public_device_matebook.svg');s.addWidget(self.nav)
        self.flow_nav=btn('固件与处理进度','ohos_ic_public_play.svg');s.addWidget(self.flow_nav)
        self.settings_nav=btn('虚拟机设置');s.addWidget(self.settings_nav)
        folder=btn('本地实验目录','ohos_ic_normal_white_grid_folder.svg');folder.clicked.connect(lambda:os.startfile(str(self.cfg.lab)));s.addWidget(folder);s.addStretch()
        s.addWidget(label('研发版 · 0.1.0','chip'));s.addWidget(label('非华为官方产品\n不携带系统固件','sub'));outer.addWidget(side)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.NoFrame);scroll.setStyleSheet('QScrollArea{border:0;background:transparent;}');self.stack=QStackedWidget();self.stack.addWidget(scroll);outer.addWidget(self.stack,1);self.runtime_scroll=scroll
        self.nav.clicked.connect(lambda:self.stack.setCurrentWidget(self.runtime_scroll))
        panel=QWidget();panel.setObjectName('shell');scroll.setWidget(panel);v=QVBoxLayout(panel);v.setContentsMargins(4,4,4,4);v.setSpacing(14)
        row=QHBoxLayout();titlecol=QVBoxLayout();titlecol.addWidget(label('运行环境','title'));titlecol.addWidget(label('ARM64 仿真、运行时与安全隔离','sub'));row.addLayout(titlecol,1);self.badge=label('离线 · 待启动','chip');row.addWidget(self.badge,0,Qt.AlignRight|Qt.AlignTop);v.addLayout(row)
        c,cl=card();header=QHBoxLayout();header.addWidget(label('鸿蒙 PC','section'),1);header.addWidget(label('尚不可启动','wait'));cl.addLayout(header)
        cl.addWidget(label('已验证 CPU 转译和 msh 运行时入口。仍缺完整鸿蒙客体、桌面图形及硬件适配；不会尝试将 OTA 作为启动盘。','sub')); hm=btn('启动鸿蒙桌面','ohos_ic_public_play.svg');hm.setEnabled(False);cl.addWidget(hm);v.addWidget(c)
        c,cl=card();cl.addWidget(label('ARM64 Linux 实验机','section'));cl.addWidget(label('只读 Alpine ISO · 2 vCPU · 1 GiB 内存 · 无网络 · 不挂载实体磁盘','sub'))
        actions=QHBoxLayout();self.start_btn=btn('启动测试客体','ohos_ic_public_play.svg',True);self.start_btn.clicked.connect(self.start_guest);actions.addWidget(self.start_btn,1)
        self.stop_btn=btn('关机','ohos_ic_public_close.svg');self.stop_btn.setEnabled(False);self.stop_btn.clicked.connect(self.shutdown);actions.addWidget(self.stop_btn);cl.addLayout(actions);v.addWidget(c)
        c,cl=card();cl.addWidget(label('组件检测','section'));grid=QGridLayout();grid.setColumnStretch(0,1);grid.setColumnStretch(1,1)
        for i,(name,ok,hint) in enumerate(self.cfg.statuses()):grid.addWidget(label(name),i,0);grid.addWidget(label(('可用 · ' if ok else '缺失 · ')+hint,'good' if ok else 'wait'),i,1)
        cl.addLayout(grid);v.addWidget(c)
        c,cl=card();cl.addWidget(label('实时客体控制台','section'));self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(2600);self.log.setMinimumHeight(160);self.log.setPlaceholderText('客体启动日志将显示在这里');cl.addWidget(self.log)
        r=QHBoxLayout();self.command_input=QLineEdit();self.command_input.setPlaceholderText('例如 uname -m（仅客体命令）');self.command_input.returnPressed.connect(self.send_command);self.command_input.setEnabled(False);r.addWidget(self.command_input,1);self.send_button=btn('发送');self.send_button.setEnabled(False);self.send_button.clicked.connect(self.send_command);r.addWidget(self.send_button);cl.addLayout(r);v.addWidget(c,1)
        self.build_workflow();self.build_settings();self.stack.setCurrentWidget(self.workflow_scroll);self.settings_nav.clicked.connect(lambda:self.stack.setCurrentWidget(self.settings_scroll));self.flow_nav.clicked.connect(lambda:self.stack.setCurrentWidget(self.workflow_scroll))
    def build_settings(self):
        self.settings_scroll=QScrollArea();self.settings_scroll.setWidgetResizable(True);self.settings_scroll.setFrameShape(QFrame.NoFrame);self.stack.addWidget(self.settings_scroll)
        pane=QWidget();pane.setObjectName('shell');self.settings_scroll.setWidget(pane);v=QVBoxLayout(pane);v.setContentsMargins(4,4,4,4);v.setSpacing(14)
        v.addWidget(label('虚拟机设置','title'));v.addWidget(label('当前配置实际应用于 ARM64 Linux 实验客体，鸿蒙设备能力仍待独立验收','sub'))
        settings=VMSettings.load();limits=resource_plan();c,l=card();l.addWidget(label('计算资源','section'));g=QGridLayout()
        self.cpu_box=QSpinBox();self.cpu_box.setRange(1,limits['max_vcpus']);self.cpu_box.setValue(settings.cpus);g.addWidget(label('虚拟 CPU 数量'),0,0);g.addWidget(self.cpu_box,0,1)
        self.mem_box=QComboBox();self.mem_box.addItems([str(x) for x in limits['memory_options']]);self.mem_box.setCurrentText(str(settings.memory_mib));g.addWidget(label('内存 (MiB)'),1,0);g.addWidget(self.mem_box,1,1);l.addLayout(g);v.addWidget(c)
        c,l=card();l.addWidget(label('显示与网络','section'));g=QGridLayout();self.net_box=QComboBox();self.net_box.addItems(['离线（默认）','NAT（需主动选择）']);self.net_box.setCurrentIndex(int(settings.network=='nat'));g.addWidget(label('虚拟网络'),0,0);g.addWidget(self.net_box,0,1)
        self.display_box=QComboBox();self.display_box.addItems(['串口控制台','QEMU 图形窗口（软件渲染）']);self.display_box.setCurrentIndex(int(settings.display=='window'));g.addWidget(label('显示方式'),1,0);g.addWidget(self.display_box,1,1)
        self.full_box=QCheckBox('图形窗口全屏');self.full_box.setChecked(settings.full_screen);self.usb_box=QCheckBox('虚拟 USB 键盘、鼠标');self.usb_box.setChecked(settings.usb_input);g.addWidget(self.full_box,2,0);g.addWidget(self.usb_box,2,1);l.addLayout(g);l.addWidget(label('NAT 不等于鸿蒙 Wi-Fi 驱动；实体 USB、蓝牙和 GPU 加速尚待专门桥接验证。','sub'));v.addWidget(c)
        c,l=card();l.addWidget(label('存储与共享','section'));self.disk_box=QCheckBox('挂载独立测试虚拟磁盘（使用临时快照）');self.disk_box.setChecked(settings.test_disk);l.addWidget(self.disk_box);b=btn('创建 8 GiB 稀疏测试磁盘');b.clicked.connect(self.create_disk_clicked);l.addWidget(b);self.share_box=QCheckBox('只读共享独立 runtime-probe 测试目录');self.share_box.setChecked(settings.shared_probe);l.addWidget(self.share_box);l.addWidget(label('不自动访问实体磁盘、U盘或私人目录；这不是鸿蒙双向共享验证。','sub'));v.addWidget(c)
        self.save_settings=btn('保存虚拟机配置',primary=True);self.save_settings.clicked.connect(self.save_vm_settings);v.addWidget(self.save_settings);self.settings_status=label('配置在下一次测试客体启动时生效','sub');v.addWidget(self.settings_status);v.addStretch()
    def create_disk_clicked(self):
        try:self.settings_status.setText('已创建：'+create_test_disk(self.cfg).name)
        except Exception as e:self.settings_status.setText(str(e))
    def save_vm_settings(self):
        try:
            x=VMSettings(self.cpu_box.value(),int(self.mem_box.currentText()),'nat' if self.net_box.currentIndex() else 'offline','window' if self.display_box.currentIndex() else 'serial',self.full_box.isChecked(),self.disk_box.isChecked(),self.share_box.isChecked(),self.usb_box.isChecked()).checked()
            if x.network=='nat' and QMessageBox.question(self,'允许客体网络','下一次 ARM64 测试客体启动将允许通过 NAT 联网。是否确认选择？')!=QMessageBox.Yes:return
            x.save();self.settings_status.setText('已保存；下一次启动生效。实际鸿蒙设备驱动仍待验证。')
        except Exception as e:self.settings_status.setText(str(e))
    def build_workflow(self):
        workflow.init_verified();self.import_thread=None;self.imported=None
        self.workflow_scroll=QScrollArea();self.workflow_scroll.setWidgetResizable(True);self.workflow_scroll.setFrameShape(QFrame.NoFrame);self.stack.addWidget(self.workflow_scroll)
        base=QWidget();base.setObjectName('shell');self.workflow_scroll.setWidget(base);v=QVBoxLayout(base);v.setContentsMargins(4,4,4,4);v.setSpacing(13)
        v.addWidget(label('固件与处理进度','title'));v.addWidget(label('导入固件 · 自动识别 · 完整校验 · 就绪后启动','sub'))
        c,l=card();h=QHBoxLayout();h.addWidget(label('设备配置','section'),1);self.profile=QComboBox();self.profile.addItems(['鸿蒙 PC（优先）','鸿蒙手机版（未验证）']);self.profile.currentIndexChanged.connect(self.on_profile);h.addWidget(self.profile);l.addLayout(h)
        self.import_label=label('尚未导入固件；软件不内置系统镜像。','sub');l.addWidget(self.import_label)
        h=QHBoxLayout();self.download_firmware=btn('下载固件');self.download_firmware.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(workflow.DESKTOP_URL)));h.addWidget(self.download_firmware)
        self.import_btn=btn('导入本地固件','ohos_ic_normal_white_grid_folder.svg',True);self.import_btn.clicked.connect(self.pick_firmware);h.addWidget(self.import_btn,1);self.cancel_import=btn('取消校验');self.cancel_import.setEnabled(False);self.cancel_import.clicked.connect(self.cancel_current_import);h.addWidget(self.cancel_import);l.addLayout(h);self.prepare_btn=btn('准备运行环境');self.prepare_btn.clicked.connect(self.maybe_prepare);l.addWidget(self.prepare_btn)
        self.import_bar=QProgressBar();self.import_bar.setRange(0,100);self.import_bar.setValue(0);self.import_bar.setTextVisible(False);l.addWidget(self.import_bar);self.import_status=label('等待导入 ZIP','sub');l.addWidget(self.import_status);v.addWidget(c)
        c,l=card();l.addWidget(label('运行能力验收','section'));self.milestone_bar=QProgressBar();self.milestone_bar.setRange(0,len(workflow.STAGES));self.milestone_bar.setTextVisible(False);l.addWidget(self.milestone_bar)
        self.active_stage=label('等待下一步实际验证','sub');l.addWidget(self.active_stage);self.step_bar=QProgressBar();self.step_bar.setTextVisible(False);l.addWidget(self.step_bar);self.stage_labels={}
        grid=QGridLayout()
        for i,(key,name) in enumerate(workflow.STAGES):
            x=label(name);y=label('待处理','sub');grid.addWidget(x,i%4,(i//4)*2);grid.addWidget(y,i%4,(i//4)*2+1);self.stage_labels[key]=y
        l.addLayout(grid);self.hm_launch=btn('启动鸿蒙桌面','ohos_ic_public_play.svg');self.hm_launch.setEnabled(False);l.addWidget(self.hm_launch);v.addWidget(c)
        c,l=card();l.addWidget(label('处理日志','section'));self.work_log=QPlainTextEdit();self.work_log.setReadOnly(True);self.work_log.setMinimumHeight(180);self.work_log.setMaximumBlockCount(1600);l.addWidget(self.work_log);v.addWidget(c,1)
        self.workflow_timer=QTimer(self);self.workflow_timer.setInterval(1200);self.workflow_timer.timeout.connect(self.refresh_workflow);self.workflow_timer.start();self.on_profile();self.refresh_workflow()
    def selected_profile(self):return 'pc' if self.profile.currentIndex()==0 else 'mobile'
    def on_profile(self,*_):
        profile=self.selected_profile();self.download_firmware.setEnabled(profile=='pc' and self.import_thread is None)
        self.download_firmware.setToolTip('在浏览器打开华为官方固件链接' if profile=='pc' else '手机版暂无已核实官方下载地址；可导入已有合法固件')
        r=workflow.record(profile);self.imported=r
        if r:
            self.import_label.setText(f"{r['model']} · {r['version']} · {r['bytes']/1e9:.2f} GB；已完成本地文件校验")
            self.import_bar.setValue(100);self.import_status.setText('100% · 本地 SHA256 已计算；不等于官方签名或可启动性验证')
        else:
            self.import_label.setText('尚未导入固件；软件不内置系统镜像。');self.import_bar.setRange(0,100);self.import_bar.setValue(0);self.import_status.setText('等待选择 ZIP')
        self.update_prepare_button()
        if profile=='mobile':self.hm_launch.setText('启动鸿蒙手机版（未验证）')
        else:self.hm_launch.setText('启动鸿蒙桌面')
    def pick_firmware(self):
        path,_=QFileDialog.getOpenFileName(self,'选择华为 OTA 固件 ZIP',str(self.cfg.lab),'固件 ZIP (*.zip)')
        if path:self.begin_import(path)
    def begin_import(self,path):
        if self.import_thread is not None:return
        self.import_bar.setRange(0,0);self.import_status.setText('检查固件格式与分区表…');self.import_label.setText(Path(path).name);self.profile.setEnabled(False);self.import_btn.setEnabled(False);self.download_firmware.setEnabled(False);self.cancel_import.setEnabled(True)
        self.import_thread=ImportThread(path,self.selected_profile(),self);self.import_thread.progress.connect(self.import_progress);self.import_thread.result.connect(self.import_result);self.import_thread.failed.connect(self.import_failed);self.import_thread.finished.connect(self.import_finished);self.import_thread.start()
    def import_progress(self,done,total):
        self.import_bar.setRange(0,100);self.import_bar.setValue(int(done*100/max(total,1)));self.import_status.setText(f'{int(done*100/max(1,total))}% · 计算本地 SHA256：{done/1e9:.2f} / {total/1e9:.2f} GB')
    def import_result(self,result):
        self.imported=result;self.import_status.setText('固件结构与本地校验完成；等待实际系统适配');self.import_bar.setRange(0,100);self.import_bar.setValue(100)
        print('IMPORT_UI_PASS',result['model'],result['version'],result['sha256'],flush=True)
        if result['profile']=='pc':self.maybe_prepare()
    def import_failed(self,message):
        self.import_bar.setRange(0,100);self.import_status.setText(message);print('IMPORT_UI_FAIL',message,flush=True)
    def import_finished(self):
        thread=self.import_thread;self.import_thread=None;self.profile.setEnabled(True);self.import_btn.setEnabled(True);self.cancel_import.setEnabled(False);self.download_firmware.setEnabled(self.selected_profile()=='pc')
        if self.imported:self.on_profile()
        if thread:thread.deleteLater()
    def cancel_current_import(self):
        if self.import_thread:self.import_thread.requestInterruption()
    def prepared(self):
        r=workflow.record('pc');receipt=self.cfg.lab/'winmony-data'/'pc'/'partitions'/'verified-images.json'
        if not r or not receipt.is_file():return False
        try:
            j=json.loads(receipt.read_text(encoding='utf-8'));return j['source_sha256']==r['sha256'] and all(Path(i['path']).is_file() and Path(i['path']).stat().st_size==i['bytes'] for i in j['images'])
        except (OSError,KeyError,ValueError):return False
    def update_prepare_button(self):
        if not hasattr(self,'prepare_btn'):return
        if self.selected_profile()=='mobile':self.prepare_btn.setText('手机版准备（未验证）');self.prepare_btn.setEnabled(False);return
        if self.prepared():self.prepare_btn.setText('系统分区已准备');self.prepare_btn.setEnabled(False);return
        if (workflow.STATE/'prepare-pc.lock').is_file():self.prepare_btn.setText('正在准备系统分区…');self.prepare_btn.setEnabled(False);return
        self.prepare_btn.setText('准备运行环境');self.prepare_btn.setEnabled(bool(workflow.record('pc')) and self.import_thread is None)
    def maybe_prepare(self):
        if self.selected_profile()!='pc' or not workflow.record('pc') or self.prepared() or (workflow.STATE/'prepare-pc.lock').exists():self.update_prepare_button();return
        env=os.environ.copy();env['TEMP']=str(self.cfg.temp);env['TMP']=str(self.cfg.temp);env['PYTHONDONTWRITEBYTECODE']='1';exe=Path(sys.executable).with_name('python.exe')
        try:
            with (workflow.STATE/'prepare-launch.log').open('ab') as out:
                subprocess.Popen([str(exe),'-B',str(ROOT/'prepare.py'),'--profile','pc'],cwd=ROOT,env=env,stdout=out,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.prepare_btn.setEnabled(False);self.prepare_btn.setText('正在准备系统分区…')
        except OSError as e:workflow.event('rootfs','failed',str(e));self.update_prepare_button()
    def refresh_workflow(self):
        self.update_prepare_button()
        recent=workflow.events();latest={}
        if self.selected_profile()=='mobile':
            for key in self.stage_labels:self.stage_labels[key].setText('未验证')
            self.milestone_bar.setValue(0);self.active_stage.setText('手机版独立配置 · 本轮不做运行验证');self.step_bar.hide()
            text='\n'.join(f"{e['time'][11:19]}  [{e['stage']}] {e['message']}" for e in recent[-160:] if 'mobile' in e['stage'])
            if self.work_log.toPlainText()!=text:self.work_log.setPlainText(text)
            return
        for e in recent:latest[e['stage']]=e
        count=0;active=None;word={'complete':'通过','pending':'待处理','in_progress':'处理中','failed':'未通过','blocked':'有阻塞'}
        for key,name in workflow.STAGES:
            e=latest.get(key,{});st=e.get('status','pending');self.stage_labels[key].setText(word.get(st,st));count+=st=='complete'
            if st=='in_progress':active=e
        self.milestone_bar.setValue(count);self.milestone_bar.setFormat(f'已验收 {count}/{len(workflow.STAGES)} 个里程碑（不是耗时百分比）')
        if active:
            self.active_stage.setText(f'已验收 {count}/{len(workflow.STAGES)} 个里程碑（不是启动时间百分比）\n'+active['message'])
            total=active.get('total');done=active.get('done')
            if total and done is not None:self.step_bar.setRange(0,100);self.step_bar.setValue(int(done*100/total));self.step_bar.show()
            else:self.step_bar.hide()
        else:self.active_stage.setText(f'已验收 {count}/{len(workflow.STAGES)} 个里程碑 · 鸿蒙桌面尚未可启动');self.step_bar.hide()
        text='\n'.join(f"{e['time'][11:19]}  [{e['stage']}] {e['message']}" for e in recent[-160:])
        if self.work_log.toPlainText()!=text:self.work_log.setPlainText(text);self.work_log.verticalScrollBar().setValue(self.work_log.verticalScrollBar().maximum())
    def append(self,text):
        text=ANSI.sub('',text).replace('\r','');self.raw_log=(self.raw_log+text)[-300000:];self.log.moveCursor(self.log.textCursor().MoveOperation.End);self.log.insertPlainText(text);self.log.ensureCursorVisible()
    def start_guest(self):
        if self.process.state()!=QProcess.NotRunning:return
        try:
            actual=VMSettings.load();exe,args=self.cfg.command(mapped=actual.shared_probe);args=actual.apply(args,self.cfg)
        except Exception as e:QMessageBox.critical(self,'启动失败',str(e));return
        self.log.clear();self.raw_log='';self.boot_verified=False;self.start_btn.setEnabled(False);self.stop_btn.setEnabled(True);self.command_input.setEnabled(True);self.send_button.setEnabled(True)
        env=self.process.processEnvironment();from PySide6.QtCore import QProcessEnvironment
        env=QProcessEnvironment.systemEnvironment();env.insert('TEMP',str(self.cfg.temp));env.insert('TMP',str(self.cfg.temp));env.insert('PATH',str(self.cfg.qemu/'bin')+os.pathsep+env.value('PATH'));self.process.setProcessEnvironment(env)
        self.process.setWorkingDirectory(str(self.cfg.lab));self.process.setProgram(exe);self.process.setArguments(args);self.badge.setText('启动中 · ARM64 Linux');self.process.start()
    def read_log(self):
        self.append(bytes(self.process.readAllStandardOutput()).decode('utf-8','replace'))
        if 'localhost login:' in self.raw_log and not self.boot_verified:self.boot_verified=True;self.badge.setText('已启动 · ARM64 Linux')
    def send_command(self):
        s=self.command_input.text();self.command_input.clear()
        if s and self.process.state()==QProcess.Running:self.process.write((s+'\n').encode())
    def shutdown(self):
        if self.process.state()==QProcess.Running:
            if self.boot_verified:self.process.write(b'poweroff\n');self.badge.setText('正在关机')
            else:
                if QMessageBox.question(self,'停止实验客体','客体尚未完成启动，是否停止此离线测试进程？')==QMessageBox.Yes:self.process.kill()
    def finished(self, code, status):
        self.read_log();self.badge.setText('已停止 · ARM64 Linux');self.append(f'\n[宿主] 客体进程退出 {code}\n');self.start_btn.setEnabled(True);self.stop_btn.setEnabled(False);self.command_input.setEnabled(False);self.send_button.setEnabled(False)
    def error(self, err):self.append(f'\n[宿主] {self.process.errorString()}\n')
    def closeEvent(self,event):
        if self.import_thread is not None:
            self.import_thread.requestInterruption();event.ignore();return
        if self.process.state()!=QProcess.NotRunning:
            if QMessageBox.question(self,'退出','关闭窗口将停止当前离线实验客体，是否继续？')!=QMessageBox.Yes:event.ignore();return
            self.process.kill();self.process.waitForFinished(3000)
        event.accept()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--diagnose',action='store_true');ap.add_argument('--render');ap.add_argument('--smoke-start',action='store_true');ap.add_argument('--smoke-import');ns=ap.parse_args();cfg=LocalConfig()
    if ns.diagnose:
        print(json.dumps({'assets':[(x,y,z) for x,y,z in cfg.statuses()], 'iso_sha256':cfg.check_iso(), 'command':cfg.command()},ensure_ascii=False,indent=2));return 0
    app=QApplication(sys.argv[:1])
    windows_fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    for name in ('msyh.ttc','msyhbd.ttc','consola.ttf'):
        if (windows_fonts/name).is_file():QFontDatabase.addApplicationFont(str(windows_fonts/name))
    app.setFont(QFont('Microsoft YaHei UI',10));w=MainWindow(cfg);w.show()
    if ns.render:
        app.processEvents();QPixmap(w.grab()).save(ns.render);return 0
    if ns.smoke_import:
        w.begin_import(ns.smoke_import);t=QTimer(w);t.setInterval(1000)
        def finish_import():
            if w.import_thread is None:app.exit(0 if w.imported and Path(w.imported['path'])==Path(ns.smoke_import).resolve() else 2)
        t.timeout.connect(finish_import);t.start()
    if ns.smoke_start:
        # Real same-button entrypoint; verify guest login, no network and no host disks.
        w.stack.setCurrentWidget(w.runtime_scroll);w.start_btn.click();timer=QTimer(w);timer.setInterval(1000)
        phase={'n':0,'ticks':0}
        def tick():
            phase['ticks']+=1
            if phase['n']==0 and w.boot_verified:print('UI_BOOT_PASS',flush=True);w.process.write(b'root\n');phase['n']=1
            if phase['n']==1 and 'localhost:~#' in w.raw_log:w.process.write(b'uname -m\n');phase['n']=2
            if phase['n']==2 and 'uname -m' in w.raw_log and re.search(r'\naarch64\s*\n',w.raw_log):print('UI_ARCH_PASS',flush=True);w.process.write(b'poweroff\n');phase['n']=3
            if phase['n']==3 and w.process.state()==QProcess.NotRunning:print('UI_SHUTDOWN_PASS',flush=True);app.exit(0)
            elif phase['ticks']>105:w.process.kill();print('SMOKE_TIMEOUT',w.raw_log[-1500:],flush=True);app.exit(2)
        timer.timeout.connect(tick);timer.start()
    return app.exec()
if __name__=='__main__':raise SystemExit(main())
