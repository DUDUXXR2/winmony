# Winmony

> **状态：正在实现（开发中）**。尚未完成真实鸿蒙 PC 桌面启动和全功能适配，欢迎对 ARM64 转译、Droidmony 移植、原生显示、音频/输入和系统服务研究感兴趣的开发者一起参与。可先阅读 [研发交接](docs/HANDOFF.md)，通过 Issue 或 Pull Request 交流，提供可复现、真实的验证证据。

Droidmony 架构的 Windows/x86-64 兼容运行时研发项目。目标是在真实 ARM64 HarmonyOS PC 用户态上实现可交互桌面，并逐步支持音频、输入、网络、USB 和宿主文件共享。未宣称有华为官方授权。固件由使用者合法提供，本库不包含固件、虚拟磁盘、凭据或本地缓存。

## 当前状态（2026-12-31）
- ARM64 QEMU TCG、真实 Droidmony 运行时和原版鸿蒙服务启动已验证。
- 原版 RenderService 曾实际 ready；1280×800 显示缓冲分配和普通 Vulkan 像素测试通过。**尚未出现真实桌面首帧，GPU 硬件加速未验证。**
- Droidmony v0.2.0 软件安全芯片移植：原版 HUKS 实际注册并自行 ready，标准 DE 新密钥 HMAC 创建、运算、校验、删除全部通过。默认用户密钥仍报无效密钥文件，本地账户与 SceneBoard 尚未通过。
- 发现原虚拟 ext4 数据盘未开启 encryption feature（内核支持 fscrypt），下一步在保留原盘的单独实验副本上验证真实文件加密与账号初始化。不要改成 DE 来绕过默认用户密钥。
- 详情及另一台机器的接手步骤：[研发交接](docs/HANDOFF.md)；[架构和边界](docs/architecture.md)；[移植记录](docs/droidmony-porting-gap.md)。

## 本地运行
Python/PySide6；复制 config.example.json 为 local-config.json，填写本机 QEMU、ARM64 Alpine 和合法固件、D 盘实验路径。python -B desktop.py --diagnose 用于只读诊断。当前 GUI 的桌面启动按钮不代表完整系统已经启动。此仓库不包含编译产物。请先阅读交接文档并重建外部工具链和实验数据。

Droidmony [上游](https://github.com/NarYuki/Droidmony) AGPL-3.0 衍生运行时/显示源及补丁保留原许可，见 [第三方声明](THIRD_PARTY_NOTICES.md)。本仓库为开发快照。
