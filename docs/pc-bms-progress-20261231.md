# PC 阶段报告 · 2026-12-31 16:46 CST

**已从缺表推进到原版 BMS 批量安装。** 在本轮临时层上，原版服务自行建出了先前缺失的表，SA401 记录初始化完成，原版 RenderService 持续运行。默认账户、SceneBoard 安装和原生桌面首帧仍未验收。保留的旧数据盘没有被这些临时写入改变。

## 服务重启与本轮变化

- 上轮 Linux 信号跟踪发现 init 向 Foundation 发送 SIGKILL。这次直接核对固件 system/etc/init/graphic.cfg，RenderService 的重启任务明确要求重置 Foundation、allocator_host 和 composer_host。这解释了上轮退出顺序。RenderService 首次以退出码 0 结束的原因仍待定位。
- 本轮为 x64 Windows、QEMU 11.2.0、4 vCPU、TCG 多线程、1536 MiB、384 MiB zram，使用 --profile-owner 和更新后的 VSYNC 桥。已记录原版显示握手、开屏和 1280×800 缓冲分配，未见可验收的 D_SHOW。多项条件同时变化，暂不能把稳定性提升归因于单个修改。
- 原版 SAFWK 记录 SA401 初始化耗时 188452 ms。稍后分布式数据服务的日志从无法取得 BMS 代理变成查询特定包失败，Foundation 内可见 BMSQuery 日志。初始化完成不能代替每个客户端的查询验证。

## 数据盘取证

使用 QMP blockdev-backup 从运行中的临时数据层导出独立 qcow2。先用 qemu-img check 验证容器，再转换出另外一份副本，交给隔离的 ARM64 Linux 挂载 ext4、回放文件系统日志并卸载。仅对副本提取 SQLite 文件和 WAL，查询表集合、完整性和汇总数。表内记录未提交。

| 采样时间 | 主库已安装 | 主库预装 | 副库已安装 | 副库预装 |
| --- | ---: | ---: | ---: | ---: |
| 16:28:58 | 20 | 26 | 1 | 1 |
| 16:31:59 | 20 | 103 | 20 | 89 |
| 16:36:55 | 27 | 176 | 24 | 176 |
| 16:39:18 | 30 | 176 | 24 | 176 |
| 16:43:52 | 24 | 176 | 65 | 176 |

以上样本回放后两库 quick_check 都为 ok。16:28 和 16:36 的未回放副本曾报页错误，16:31 的未回放副本不能完整解析 extent。不要将活跃文件系统的原始快照直接判定为数据库损坏。16:26 首个样本中两库各有 17 张表，16:31 回放后各有 19 张，包括 installed_bundle、preinstalled_bundle、router_map_V2 和 bms_param。表集合相同不代表数据已经同步。

## 当前阻塞

- 16:39 的主库中，SceneBoard 与 SettingsData 的包名均匹配预装键，未匹配已安装键。bm dump 查询 SceneBoard 失败。尚未用原版 Ability Manager 验证启动。
- 原版 accountmgr 查询用户 100 的 TEE 账户类型返回 4194355，account.ready 为 false，acm dump -a 失败。HUKS、UserIAM 和 RenderService 的就绪参数为 true。不能由这些参数推断默认账户已激活。
- 部分面向用户 0 的安装出现 Check singleton failed 8519714，后续还有未指定用户及无效用户 -1 的记录。参考 [OpenHarmony CheckSingleton](https://github.com/openharmony/bundlemanager_bundle_framework/blob/master/services/bundlemgr/src/base_bundle_installer.cpp#L1511-L1529)，须按实际用户区分单实例和普通应用。公开代码与 PC 固件可能不同。
- [OpenHarmony 包校验流程](https://github.com/openharmony/security_appverify/blob/master/interfaces/innerkits/appverify/src/verify/hap_verify_v2.cpp#L822-L830) 在 HiTLS 不适用时还会尝试 OpenSSL。单条 HiTLS 错误不能作为最终失败依据。保留原版签名校验、账户规则和就绪事件。

## 本轮上游对照

[1401 启动设计](https://github.com/nullmoth/1401/blob/main/docs/HOW-IT-WORKS.md) 为兼容 PC 选择 OpenCore 配置并校验输出。Winmony 采用启动前能力核验，独立查询目标 QEMU 的加速器、机型、CPU、显示后端和六种设备。本机只列出 TCG。1401 没有提供 ARM64 到 x64 的运行时。跨指令集候选继续跟踪 [Rootstock](https://github.com/steelbrain/rootstock) 和 [Reims](https://github.com/steelbrain/reims-vgpu/blob/master/docs/qemu.md)，尚无本机性能数据。

[Droidmony Firmware.kt](https://github.com/NarYuki/Droidmony/blob/b7e88d8/shared/src/jvmMain/kotlin/Firmware.kt) 从原固件匹配驱动服务。实测 composer_host、allocator_host 编号为 9、10，保留固件编号。上游新版本的 [teec.c](https://github.com/NarYuki/Droidmony/blob/b742b6f3cdd45084804ee5a2e8b1e1d8cf1906a9/chip/teec.c) 描述了较新 UserIAM 的适配，不能直接假定涵盖本机 7.0.0.105 的账户类型查询。

## 下一次复现

见 [检查点和诊断步骤](bms-trace.md)。先核对原版用户 100 的建立、存储准备、激活与系统包安装顺序，再查 SettingsData、SceneBoard。禁止通过写死就绪值或更改签名校验来报告完成。早期 hilog 过滤器曾超过 127 字节被拒绝，已加入长度检查，本轮相关证据来自独立 init、内核、按需 hilog 和磁盘副本。

## 16:46 恢复测试

16:43 副本回放后，主库 21 张表，副库 19 张，差异是 quick_fix 和 idle_info。两库完整性检查均通过，SceneBoard 和 SettingsData 仍只匹配预装键。主库已安装计数回落，同期出现应用清理和 RemoveSignProfile 通信失败，尚未确认因果。16:46 已从该检查点通过 --checkpoint、--profile-owner、--minutes 90 在新的临时写入层启动原版 init。此结果只验证恢复入口，不能证明账户和桌面可用。主机与 PC 诊断共 14 项测试通过。
