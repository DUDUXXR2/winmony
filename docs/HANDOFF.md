# Winmony 研发交接（2026-12-31 14:24）

本次交接是当前真实进度快照，不是完成版、不是鸿蒙桌面截图。用户将在另一台 Windows 设备（Intel Core i5-12490F + NVIDIA RTX 4060）继续，优先适配该配置，同时保留 Intel Iris Xe/AMD 通用性。

## 已实测通过

1. Intel x86-64 宿主通过 QEMU TCG 执行 ARM64 Alpine 及原始 MateBook Pro 7.0.0.105 SP10（HAD-W24）用户态。六个原始分区按 SHA256 验证、只读映射；实际启动原固件 init、samgr、appspawn、foundation、storage_manager、storage_daemon 等服务。
2. 复用 Droidmony 公共 ARM64 runtime，SPM/Binder/系统调用兼容工作在 tests/patches 与 third_party/droidmony-runtime。原版 RenderService 曾自行报告 ready=true。虚拟显示桥握手、1280x800 实际缓冲分配、普通 Vulkan 1.2/1.3 独立像素验证、VK_OHOS_native_buffer 与 VK_OHOS_external_memory 的普通非保护资源测试通过。软件 SwiftShader 回退不等于 Iris/RTX 加速；未见真实 SceneBoard 首帧。
3. Droidmony v0.2.0 的软件安全芯片组件替换虚拟硬件对应后端后，原鸿蒙 HUKS SA3510 Publish result=0，自行 bootevent.huksService.ready=true，没有手工设定 ready。真实普通新 DE 测试密钥生成、HMAC 三次计算/验证（相同输入相同、不同输入不同）和删除均成功，实际返回 WINMONY_HUKS_HMAC_TEST=PASS DELETE=1。默认新用户密钥 Generate 返回 12000004，明确 MSG=Failed to read the key from an invalid key file. 不因此改变真实用户或账户所需的存储级别。
4. 空挂载点父目录 /data/storage/el1 与 /data/storage/el2 缺失已定位，创建空父目录后原版服务自行创建 el1/bundle、el2/base、el2/database（真实目录验证，未跨用户共享真实数据）。持久数据 QCOW2 结构 qemu-img check 无错误。
5. 宿主低内存时启动参数按资源调整：4 vCPU，TCG multi-thread，1536MiB 客体/128MB TCG cache，在内存较充裕时可提高至 1792/2304MiB；384MiB 客体 zram 已实际启用。均为实验参数，不保证是最优值。

## 尚未通过 / 当前首要阻塞

- 账号服务曾启动、重启，但官方 acm dump -a、acm create -n Winmony -t normal 未成功；SceneBoard 包查询也未成功，不能宣称桌面已经启动。
- 最后在隔离客体退出后只读读取 QCOW2 的 ext4 superblock：incompat=0x22c6，ro_compat=0x1046b；encrypt=False（特性位 0x10000 未设置），而客体 Linux /sys/fs/ext4/features/encryption 明确显示 supported。真实 FBE/用户加密存储是下一步重点。该发现尚未证明是账号失败的唯一根因；尚未修改文件系统。
- 之前串口命令超时造成回执错位，部分后期查询不能当作真实验证。最新 tests/run_pc_live_droidmony_receipt_probe.py 加入唯一完成标志 WINMONY_DONE_<tag>=<rc>、回车归一化、超时保护、精准过滤日志；源码已通过 Python 语法检查，尚未在新一轮客体内验证。旧回执不可误作完成证据。
- 用户要求真实鸿蒙桌面点亮后继续优化速度，禁止伪造桌面、手动置 ready、取消签名/权限验证、假冒设备硬件身份或使用旧设备密钥。

## 另一台设备重建

1. 克隆本仓库。使用 D 盘独立目录（例如 D:\winmony、D:\HarmonyPC-VM-Lab）；所有工具、依赖、日志、临时文件、模型、缓存都放 D:\ToolCache，TEMP/TMP 指向 D:\ToolCache\Temp。禁止写 C 盘缓存。确认网络接口：固件下载按群主要求走有线网络，不消耗无线/VPN流量。
2. 复制 config.example.json 为 local-config.json，按实际路径配置 lab_root、qemu_root、firmware_path、temp_dir。Python/PySide6、LLVM/DevEco Native SDK、QEMU system-aarch64 与 Alpine ARM64 virt ISO 均从正规渠道安装。原机器 QEMU 11.2.0 和 Alpine virt 3.25.1。参考 ISO 名 alpine-virt-3.25.1-aarch64.iso；SHA256 cf1d3e11b10a910f56c09f5c72209f895ad568cc1bf05518958c3d1675bd4ebd；Alpine direct-boot vmlinuz-virt SHA256 76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a，initramfs-virt SHA256 ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5。版本变化要重新核验，勿以相同文件名假定哈希匹配。
3. 用户合法提供 MateBook Pro HAD-W24 7.0.0.105 SP10 BASE OTA（非 GEM-W00 平板、非 VYG 手机）。通过 GUI 导入再 python -B prepare.py --profile pc，验证分区。固件、QCOW2、密钥、个人文件、私有配置均未上传 GitHub；不要请求或生成真实物理设备密钥。
4. 通过 third_party/droidmony-runtime/README.md、原 Droidmony runtime/build.sh、tests/patches 重建当前 ARM64 freestanding runtime；源码快照包含实际 SPM bootstrap 修改，输出 D:\HarmonyPC-VM-Lab\runtime-probe\msh-spm-bootstrap 等。重建 compat/arm64-libc-stubgen、guest-display-bridge、guest-input-bridge、guest-vdi-elf-symbols、Vulkan native/external loaders 和测试；compat/generated 包含实际生成的包装代码。依据各 C/C++ 源和现有 tests/run_pc_* 脚本中实际文件名、ABI、符号和输入输出，编译后逐个验证，不冒称本仓库内已经有所有二进制。
5. Droidmony 正式开源 Release: https://github.com/NarYuki/Droidmony/releases/tag/v0.2.0 。APK droidmony-0.2.0.apk SHA256 677ff3cda274d7450d34e5cb1d8da7ee2bf8045ed8021f699888548af74fbdb3。由 ZIP 的 assets/msh.bin（gzip tar）取得三个公开软件后端；严格检查源及 SHA256：
   - root/vendor/lib64/passthrough/indirect/libhuks_ca_hdi.z.so — 6049de99873994a3d8528a8b569b43cda3d887c7c66b99aefffe3d0e83aff05f
   - root/vendor/lib64/libpin_auth_interface_service_3.0.z.so — 8880d34901b165c4e478f0fe182635201f537088c2a5dba66f2a135454e09664
   - root/vendor/lib64/libuser_auth_interface_service_4.1.z.so — cb5683253c7610d4aa912c1ecc4088307667a6207eeb99f7851160a7eae6015c
   取出后按 tests/run_pc_live_droidmony_receipt_probe.py 所需命名放到 runtime-probe（droidmony- 前缀），仅新隔离客体自己用 /dev/urandom 生成每个实例的新 root/token，限制权限、永不上传、不能替换现有实例密钥。上游仅软件 attestation，不能伪造华为硬件资质。原版 top-level HUKS/账号/权限保持不变。缺失的 hks_compatibility_bin 曾用公开 OpenHarmony QEMU v20261213 参考实现补齐并返回 status=0，仅作为备选普通兼容工具，不要替换整套鸿蒙。
6. 当前虚拟磁盘逻辑期望 16GiB、QCOW2 单独文件及 serial WINMONYDATA。新设备可以从全新空白实验盘构建：独立 Alpine 离线安装 e2fsprogs，然后 mkfs.ext4 -O encrypt -L WINMONYDATA **仅作用于已核对序列号、16GiB大小且确认为新建的虚拟磁盘**，保留 .winmony-data-volume marker。不得针对宿主物理磁盘、真实手机盘或已有数据直接格式化。对于已有实验盘，先创建独立副本、校验哈希，确认 unmounted；仅该副本用官方 tune2fs 的 encrypt feature，核验 superblock 特性位及 e2fsck，并执行真实 fscrypt 测试（新测试目录/新密钥，合法加解密和正常删除）。之后启动原系统让用户账号/储存服务正常完成初始化。若失败，读取实际错误，不能关闭 FBE 或将所有密钥改成 DE。
7. 启动最新 receipt probe，优先使用实际输出：HUKS 的两项普通 API 测试、storage_services、path_metadata、disk_fscrypt_feature、huks_logs_exact、account_logs_exact、useriam_logs_exact、boot_params；每条查询都需匹配唯一回执。确认账户服务正常并用官方 acm 操作新虚拟本地账户，保留正常签名验证。真实 SceneBoard 原 manifest 的 bundleName com.ohos.sceneboard，MainAbility com.ohos.sceneboard.MainAbility，按正常包管理/能力启动。只有原版桌面首帧+真实交互才算点亮，最后验证窗口、音频、网络、USB、文件双向共享与性能，不能用静态 UI 代替。
8. 新设备 i5-12490F + RTX 4060：先实际读取 CPU/RAM/GPU 驱动能力，保留宿主内存，不随意结束其他工作。TCG 是 ARM64→x86-64 翻译，Intel VT-x 对不同 ISA 不能直接消除翻译。采用 QEMU multi-thread、根据宿主资源调整 vCPU/RAM/cache，使用真实阶段计时；RTX 4060 优先研究真实 Vulkan/Venus/Gfxstream/图形桥，验证实际 GPU 像素和原生 compositor 路径，独立 Vulkan host test 将不等于已启用客体硬件加速。兼顾 Intel Iris Xe/AMD 的通用后端。

## 验收标准

完整原版鸿蒙 PC 桌面可见、可操控，真实启动/绘制日志和截屏相符；HUKS 正常新密钥运算、用户账户及文件加密、BMS 与 SceneBoard 实际通过；记录冷启动/热启动、CPU/GPU/内存以及视听输入。任何不支持的硬件能力明确标为未验证，不造假。不要把 Linux shell、合成帧或通过的虚拟缓冲测试作为桌面完成。

## 当前对象与源码

- GitHub：DUDUXXR2/winmony，本次 source-only 快照。
- 代码目录：desktop.py/workflow.py/prepare.py/vm_settings.py/host_resources.py、compat/、tests/、third_party/、docs/。
- 关键测试：tests/run_pc_live_droidmony_chip_probe.py；tests/run_pc_live_droidmony_path_probe.py（真实 DE HMAC 通过）；tests/run_pc_live_droidmony_receipt_probe.py（最新唯一回执修复，未实际运行）。
- 另见 docs/droidmony-porting-gap.md，保留 AGPL-3.0 上游许可与变更记录。

## 2026-12-31 — CHINAMI host handoff progress (15:28 UTC+08)

- Verified baseline `a961ffb1a3dbbe12dea49ca75844bcd08bff30f5` on an independent development branch; host CPU i5-12490F and RTX 4060 detected (driver 610.88, 8188 MiB reported). GitHub CLI authentication succeeded. Firmware CDN HEAD was HTTP 200, direct physical Wi-Fi interface with explicit no-proxy; expected 11,960,779,168 bytes and existing known SHA256. The full download is still running; firmware contents have not been verified or imported.
- Prepared portable Python 3.13.10 after verifying the NuGet repository signature; Alpine 3.25.1 ISO, vmlinuz and initramfs SHA256 all matched the pinned handoff values. Official Alpine fscryptctl APK downloaded; its authenticity still must be verified by Alpine apk inside the guest. QEMU 11.2.0 download and PySide6 install are pending. All new project tools and temporary paths use D:.
- Added isolated, uniquely named 16 GiB virtual-disk fscrypt probe: verify serial and size before formatting only its newly created image; require ext4 encryption, actual policy, write/read, lock denial after remount, and unlock/read. No original disk or firmware mapped. The ordinary marker and fscrypt test marker are written only after successful test operations. A failure retains its own disk and serial log. **Not yet executed in a guest.**
- Shared unique serial receipt parser with the live receipt probe. Fixed data-device selection for the superblock query, preserved the underlying hilog query status, required explicit independently prepared encrypted disk, and removed implicit formatting from the live service probe. On fresh hosts, workflow initialization now reports pending rather than marking prior-machine tests complete. **18 local Python unit tests passed**, including five receipt tests; not evidence of real serial or guest encryption yet.
- Next: verify and extract exact QEMU 11.2.0, run `tests/run_pc_isolated_fscrypt_probe.py --lab D:\HarmonyPC-VM-Lab --qemu D:\ToolCache\QEMU`; use the successfully tested disk via `tests/run_pc_live_droidmony_receipt_probe.py --data-disk <that disk>` only after firmware and runtime reconstruction. Do not treat either host GPU or synthetic frame samples as a desktop. Account, BMS, SceneBoard, hardware acceleration and all interactive desktop acceptance tests remain pending.

### 15:34 host-only verification and further prep
- CPU discovery returned 6 physical cores / 12 logical CPUs, 32610 MiB RAM, 22360 MiB available at measurement. RTX 4060 Vulkan device (10de:2882), API 1.4.341, graphics queue 0, logical creation/queue idle successful; actual Vulkan fill/readback matched all 65,536 bytes. **This verifies Windows host command execution only; HarmonyOS guest rendering and GPU acceleration are still unverified.**
- Official Droidmony v0.2.0 APK SHA256 matched. The three named software backends were individually hash-verified and extracted under the independent lab. No private or hardware security keys were copied. Added an explicit build script for the upstream freestanding ARM64 runtime with ELF/symbol verification; the source syntax passes, compilation/runtime execution still pending LLVM. Official LLVM 20.1.8 portable extraction download is in progress.
- Added regression test for fresh-host workflow journal. Local test suite: 19 passed. No guest storage, account, BMS or SceneBoard success claimed. QEMU, firmware, and PySide6 are still in progress; continue with isolated storage once QEMU verifies.

### 15:36 automated continuation
- Partition preparation now preserves the verified filesystem type when reusing a hash-matched image and rejects unidentified filesystem headers. Synthetic ext4/EROFS/header regression test passed. **20 local unit tests passed**; no claim of guest storage success.
- D: local configuration prepared. Background QEMU bootstrap will verify the official executable SHA512, perform portable extraction and validate version, then run the isolated fscrypt test. Separate firmware bootstrap waits for direct download completion, checks size/SHA/model and preflights the exact selected bytes, and only prepares userland copies if D: has measured room with reserve. These are running jobs; no output verification yet. Firmware transfer is direct from the physical Wi-Fi interface; independent QEMU/LLVM/GitHub tooling may use the selected VPN proxy.

### 15:48 — real ARM64 guest fscrypt PASS (CHINAMI)
- QEMU Windows portable 11.2.0 verified against the official SHA512; actual ARM64 Alpine 3.25, kernel 7.3.9-0-virt booted on this x86-64 host. Real serial receipts returned matching nonzero error codes for failed attempts, including empty BusyBox blkid (rc 11), unloaded ext4 (rc 1), and diskless unsigned-repository-mode rejection (rc 99); never formatted those earlier blank disks. Fixed the empty signature judgment while adding full host all-zero extent verification; loaded ext4 and used a normal Alpine-signed offline community APKINDEX. No signature bypass or force install. Actual kernel encryption feature was supported.
- First complete guest run returned all fscrypt markers and a unique rc=0; Windows GBK stdout raised an encoding exception afterwards. Raw serial log and independent qemu-img check confirmed the guest success. Fixed host output error handling/incremental UTF-8 decoding and reran using a **different fresh** 16 GiB QCOW2. Full host process exited 0 on `winmony-desktop-data-fscrypt-77c8597ecb39.qcow2`. The ext4 incompat bit 0x10000 was set; policy v2 AES-256-XTS / AES-256-CTS; 4096-byte random payload was written and read back byte-for-byte, denied after key removal/unmount/remount, and recovered with re-add; test key was deleted; guest e2fsck and host qemu-img check both passed. Guest serial returned exactly matching unique receipts for the mount and probe commands. This isolated new volume is the next receipt-probe data-disk input. All failed disks were preserved independently; the prior data disk was never touched.
- Reproducible command: `python -B tests/run_pc_isolated_fscrypt_probe.py --lab D:\HarmonyPC-VM-Lab --qemu D:\ToolCache\QEMU`; ensure signed Alpine v3.25 community APKINDEX and fscryptctl APK in the read-only offline repository. Observe the exact unique receipts, cryptographic policy and readback/lock/unlock markers, and process exit 0. No test key material is committed.
- **Scope:** this verifies local real guest serial and ordinary fscrypt, not proprietary HarmonyOS account setup or DE/default-user HUKS. Original firmware and LLVM toolchain downloads are still running; HUKS/account/BMS/SceneBoard and guest GPU path remain pending.
