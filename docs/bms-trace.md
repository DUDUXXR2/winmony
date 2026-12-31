# PC BMS 诊断记录（2026-12-31）

## 保存与恢复

运行 --trace-bms 或 --profile-owner 的客体时，在另一个已配置 D 盘临时目录的终端运行以下命令。工具只连接本机 QMP，检查客体名称、磁盘设备、容量和临时层深度。备份完成并通过 qemu-img check 后才会从 .partial 改名。

```powershell
& D:\Anaconda\python.exe -B tests/save_pc_checkpoint.py
```

记下 PC_CHECKPOINT 输出的文件名。完整磁盘副本含本地软件实例密钥，应留在私有实验目录。在线备份仅具备断电一致性。容器检查通过不保证 ext4 已干净卸载或主副库同步。用 Linux 在单独副本上回放 ext4 日志后，再读取数据库和 WAL。

上一实例完全退出后，将下面的示例文件名替换为实际输出。只接受实验目录中的检查点文件名，不能传入其他路径。--checkpoint 强制使用临时写入层，正常挂载时的日志回放不会修改检查点。--minutes 设置观察窗口，默认 30 分钟，范围 1 至 180 分钟。进程退出时临时层会丢弃，需要保留进度时请在退出前再次另存。

```powershell
& D:\Anaconda\python.exe -B tests/run_pc_live_droidmony_fresh_probe.py --profile-owner --checkpoint bms-1234567890123456789-20261231-120000.qcow2 --minutes 90
```

## 隔离复现

在项目根目录用 PowerShell 运行。先确认没有其他实例占用相同串口回执、脚本和数据盘，另存上一次 console.log。需要已经准备好的本地固件、独立软件实例、工具链和 runtime-probe 目录。

```powershell
$env:TEMP='D:\ToolCache\Temp'
$env:TMP=$env:TEMP
$env:PYTHONDONTWRITEBYTECODE='1'
& ./tests/build_bms_trace.ps1 -Llvm 'D:\DevEco Studio\sdk\default\openharmony\native\llvm\bin' -Lab D:\HarmonyPC-VM-Lab
& D:\Anaconda\python.exe -B tests/run_pc_live_droidmony_fresh_probe.py --trace-bms
```

使用 QEMU 的单盘 snapshot=on，退出即丢弃本轮数据盘写入。省略 --trace-bms 会写入持久盘。诊断版入口符号必须在 0x2000010000。记录来自运行时返回给调用者的值，包含虚拟有效 UID/GID。fchownat 在上游会转换为存在性检查，不能从 rc=0 推断 Linux 属主已改变。

通过 live-guest-request.json 按 run、id 串行发出动作，收到同一 run、id 的回执后再发下一条。先核验 PID 与进程名，旧 JSON 不代表在线。原始输出仅保存在本地。

| 动作 | 范围 |
| --- | --- |
| bms_access | 物理目录和首批文件调用 |
| bms_profile_calls | 最近的 profiles 访问 |
| bms_denials | 部分错误，包括 EPERM、EACCES、EROFS、ENOSPC、EIO、EAGAIN、ENOLCK |
| bms_early / bms_first_errors / bms_progress | 早期 hilog、Foundation 错误和近期事件 |
| bms_trace_page | page 为 0 到 255 的整数，按 16 KiB 分页读取客体过滤日志，返回 base64 |

路径诊断只覆盖选定的绝对路径调用与 profiles 的 fchmod。相对路径、直接进入内核的 fcntl、SQLite 事务不在本次跟踪范围内。nr 34/52/53/54/56/79 分别指 mkdirat、fchmod、fchmodat、fchownat、openat、newfstatat。arg2 以十六进制显示，fchmod 记录模式，newfstatat 隐去指针。用 PID 区分 init、toybox、Foundation。

## 已核验

- 15:17 和 15:28 两份离线 ext4 快照中，profiles 及其两个直属目录均为 0755、0:0。15:17 快照的 bms 和 bundle_manager_service 为 0755，bmsdb.db 为 0660。上述模式只代表采样时刻。
- 本地 Droidmony b7e88d8 已含 profile_mode、fd_is_profile 及虚拟身份映射。运行时 calls.h 没有拦截 ARM64 fcntl 或 flock。尚无锁失败的直接证据。
- 第一轮临时写入层中 Foundation 在创建 ShortcutEnabledDataStorageRdb、RouterDataStorageRdb 时伴随 SilentProxy.GetRdbService 27394049。其他服务也出现相同返回值。尚不能据此认定 ExecuteSql 失败或 HA 重建。对照 [OpenHarmony RdbDataManager](https://github.com/openharmony/bundlemanager_bundle_framework/blob/master/services/bundlemgr/src/rdb/rdb_data_manager.cpp)，需分别检查建表、打开、完整性检查和重建。公开代码与商用固件可能不同。
- [Rootstock](https://github.com/steelbrain/rootstock) 与 [Reims QEMU](https://github.com/steelbrain/reims-vgpu/blob/master/docs/qemu.md) 是独立性能实验方向。本机 qemu-system-aarch64 -accel help 仅列出 tcg。须先验证 Windows 上 virt、GIC、串口、virtio-blk、QMP 和多核 Linux，再对比同一快照从启动到 SA401、首个原生提交的时间与峰值内存。

## profiles 属主对照

上游 [b742b6f3 的 sys.cc](https://github.com/NarYuki/Droidmony/blob/b742b6f3cdd45084804ee5a2e8b1e1d8cf1906a9/runtime/sys.cc#L65-L69) 用 user.droidmony.owner 保存目录属主。本机 b7e88d8 对 fchownat 只检查存在性，普通自有文件的 stat 映射到 0:0。基线轮次 init 请求 fchmodat(0655) 及 fchownat(uid=3060) 均返回 0，物理目录仍为 0755。早期 profiles 两次 openat 返回 4，另有一次 bms 路径 openat 返回 -2，尚不能定位具体文件。

基线轮次出现三个 Foundation PID，RenderService 也更换 PID。SA401 OpenSo 用时 54440 ms。采样时 zram 使用 384/384 MiB，内核过滤日志未见 OOM。需结合 foundation_exit 回执区分服务退出原因，不据此判断内存耗尽或建表失败。

对照版本使用上面的构建命令加 -ProfileOwner 参数，启动命令以 --profile-owner 代替 --trace-bms。独立实现仅用于 profiles 下已解析的目录 fd，写入前检查目录类型与物理属主。用 profile_stat 比较 Alpine 物理模式和鸿蒙 toybox 视角。该实验未覆盖 statx、所有相对路径与其他目录的属主语义。bms_recent_calls 显示最后 100 条调用，foundation_exit 显示启动日志中的服务退出线索。

## 实机对照结果

在临时层中，init 前运行原版 toybox，profiles 显示 0:0。init 提交三次 uid 3060 后，profile_stat 返回物理 0:0、虚拟 3060:3060，均为 0755。下一轮重复确认。虚拟属主修正确实生效，但未阻止 Foundation 重启。

service_signals 同时读取运行时的 kill 请求和 Linux tracefs 实例。前者记录意图，后者独立确认内核生成信号。若无 WINMONY_SIGNAL_TRACE_ENABLED，请勿将缺少 tracefs 记录解释为未发送信号。service_policy 查看选定的原版 init 配置，render_early 查看早期日志中的退出和超时线索。过滤范围有限，输出为空不能作为排除依据。
