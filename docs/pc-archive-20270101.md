# Winmony 实验归档 · 2027-01-01

**原版 SceneBoard 安装调用已返回 0。桌面首帧和交互尚未通过验收。**

## 错误 1 的前序原因

在 HAD-W24 7.0.0.105 SP10 上，用户 100 的 SceneBoard 安装过程中，原版 installs 服务（SA 511）无法按相对路径加载 libcode_crypto_metadata_process_utils.z.so。随后同一 Foundation 安装线程依次报告 CheckSoEncryption、InnerProcessNativeLibs、ExtractModule 失败。ProcessBundleInstallStatus 第 3154 行报告模块提取失败，第 1242 行向上传递错误 1。独立探针的工作目录和身份与安装服务不同。

提交 d99e448 为指定服务增加可选工作目录修复。使用 --installs-cwd 构建和恢复时，仅当相对路径不存在且原版绝对路径可读，才切换到客体根目录。两次原版启动都观察到相对访问从 ENOENT 变为成功，原版库成功打开。未改动原厂校验、账户数据或服务就绪参数。主机单元测试 62 项通过。

## 最后一次实测

- 1 月 1 日 10:29:51，原版 BMS 的 InstallBundleByBundleName 对 com.ohos.sceneboard 返回 0，随后出现表单与图标处理。后续包查询仍失败，未证实安装持续有效。
- HUKS、UserIAM 和 RenderService 报告就绪。账户类型查询仍出现 4194355，账户未就绪。
- 显示桥完成握手和 1280×800 缓冲分配。未确认 D_SHOW、桌面画面或真实输入响应。RTX 客体加速未验证。
- 虚拟机已正常关闭，基盘校验一致。归档仅保留源码和阶段结论，不含固件、私有磁盘、密钥、数据库或原始日志。仅凭仓库无法恢复原实验现场。

若重新开展实验，需另行准备合法固件和独立数据盘，优先核实用户 100 安装事务是否回滚、账户创建是否完成，再验证原版桌面送显与交互。
