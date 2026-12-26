# 从源码构建 Qurtoy

命令从产品仓库根目录执行。版本以 [grub.cfg](INSTALL/grub/grub.cfg) 和 Windows 资源文件为准。请用同一份源码，跨平台传输时保留文件字节和换行。

## Linux 引导材料

1. 执行 `bash scripts/prepare-qurtoy-cross-env.sh --check` 检查 ARM64 和 LoongArch64 基础依赖。另需原生 GCC、i686、mips64el-linux-gnuabi64（可用 gcc-12）、aarch64、loongarch64 的 GCC、binutils、静态 libc，以及 [GRUB 所需环境](DOC/BuildVentoyFromSource.txt)。
2. 准备 Python 3.9+、curl、NASM、make、7z、cpio、xz、lz4、mtools、mkisofs、dosfstools、util-linux 和 loop 挂载权限。QEMU user 需提供 qemu-i386、qemu-x86_64、qemu-aarch64、qemu-loongarch64、qemu-mips64el。普通构建用户需要可用的 user 和 mount 命名空间，测试只在独立命名空间挂载模拟 sysfs。
3. 安装 dpkg-deb。将同版的龙芯运行时源码包以名称 `source.tar` 放在 `QURTOY_DEBIAN_DIR` 中。按[输入清单](IMG/loongarch64-debian-inputs.tsv)第三列下载七个 .deb，保存为第一列的文件名。可复用经哈希验证的本地缓存。构建时核对包、源码、版权文件及最终嵌入的文件。缺失或不符即停止。BusyBox 使用 Debian 静态版，dmsetup 通过 /ventoy/loongarch64 内的独立加载器启动。保留 ISO 自身的系统库。
4. [EDK2 构建脚本](EDK2/build-apps.sh) 固定 edk2、brotli、public-mipi-sys-t、pylibfdt、EfiFs 和其 GRUB 子模块的提交与压缩包 SHA-256。首次下载需要网络，离线可将六个 `<commit>.tgz` 预置于 `QURTOY_EDK_CACHE`。缓存只存源码包，每次编译使用新目录。`QURTOY_QEMU_DIR` 可指定用户态模拟器所在目录。

```sh
export QURTOY_DEBIAN_DIR=/absolute/path/debian-loong64
sudo --preserve-env=QURTOY_DEBIAN_DIR,QURTOY_EDK_CACHE,QURTOY_QEMU_DIR,QURTOY_WINDOWS_BUILD bash build-release-materials.sh
```

[总入口](build-release-materials.sh) 构建 GRUB 2.14 的六个目标、EFI 启动 ISO 和安装材料。生产源码位于 [GRUB 2.14](GRUB2/MOD_SRC/grub-2.14/)。2.04 仅供对照。为避免源文件被 root 拥有，建议从普通用户用 sudo 启动。

每次打包执行 [build-runtime.sh](scripts/build-runtime.sh)，在临时目录编译五个 VtoyTool、八个 EFI 应用及 ARM64 ISO9660 驱动。对每个架构从 CPIO 中取出实际工具，逐字节比对并执行 vtoydump。完成后生成 `INSTALL/.qurtoy-runtime.json`，GRUB 编译后生成 `INSTALL/.qurtoy-grub.json`。请勿手工刷新这两个记录来跳过构建。缺工具链、编译失败、记录与源码不符、混入旧程序都会阻断对应的构建或检查。其余 ISO9660/UDF 驱动、Plugson、Vlnk 等现有配套文件仍属独立输入。

ARM64 ISO9660 使用 [EfiFs v1.13](https://github.com/pbatard/EfiFs/tree/0f1b63b92f61f23fe17697d24df7164f1d13fa1f)、[对应 GRUB](https://github.com/rhboot/grub2/tree/f10ad08fa2a02dce95774c1b5caee38254b30531) 和仓内 `EDK2/efifs-ventoy.patch`，需要 patch。旧驱动在 AArch64 QEMU 强制挂载时发生同步异常。只替换此驱动的对照通过后，已把它纳入运行时构建记录和镜像复核。

龙芯 LoongArch64 的早期启动环境使用仓库内的 [smallz4cat](LZIP/smallz4cat.c) 静态构建 `tool/lz4cat`。[许可声明](License/license-smallz4.txt) 随 Windows 包分发。`check-runtime.py --probe` 会从嵌套的 CPIO 中取出这个文件，用 QEMU 检查跨 8 MiB 分块的旧格式 LZ4 解压结果。

## Windows 制盘程序和本地候选包

在 Visual Studio 2022 的 Developer PowerShell 中安装好 C++ 桌面开发、MSVC v143、Windows SDK、Python，确保 MSBuild.exe 在 PATH 中。

```powershell
python scripts/build-windows.py C:\build\qurtoy-win
```

将同次 Rebuild 的 `Ventoy2Disk.exe`、`Ventoy2Disk_X64.exe`、`windows-build.json` 放入 Linux 上同一个目录。可在执行总入口前设置 `QURTOY_WINDOWS_BUILD` 为该目录的绝对路径，或已有材料时单独运行下列命令。未指定该目录时总入口只生成引导材料，旧版 `INSTALL/ventoy_pack.sh` 也跳过 Windows ZIP，不再复制 INSTALL 中的旧制盘程序。

```sh
export QURTOY_WINDOWS_BUILD=/absolute/path/qurtoy-win
python3 scripts/package-windows.py "$QURTOY_WINDOWS_BUILD"
python3 scripts/check-runtime.py "$QURTOY_WINDOWS_BUILD/qurtoy-$(cat INSTALL/ventoy/version)-windows.zip"
```

打包先生成临时 ZIP，验证 Windows 源码摘要、程序摘要、PE 架构、版本、引导材料、昆仑备用入口以及 FAT 内部文件后再改名。构建记录用于发现误用旧文件，不提供数字签名。授权生成器不参与构建。打包和公开分发前需核对第三方来源、许可和对应源码。

### 候选包必测项

[打包程序](scripts/package-windows.py) 在临时 ZIP 改名前调用 [引导回归](scripts/test-boot-regressions.py)。它会检查最终 ZIP 和引导工具，执行龙芯旧格式 LZ4 解压与错误架构、缺失、不可执行三种反例，运行下文的文件映射、EFI、MIPS、LoongArch、Deepin 和 GRUB 语法测试。需要上文列出的 Linux 编译器、QEMU user、ASan、UBSan 和 grub-script-check。任一用例失败都不会用新文件覆盖现有候选包。单独重跑时执行 `python3 scripts/test-boot-regressions.py /path/to/candidate.zip`。

候选包通过本地检查后，正式分发前还须以该 ZIP 运行团队的系统模拟和真机回归。ARM64 安装盘和 LiveCD 要分别验证二级菜单、R、Ctrl+R 的启动参数、附加启动包和碎片盘挂载。龙芯要复核正常模式、GRUB2、LiveCD 图形菜单及安装器。MIPS 要核实 ELF 加载、重定位和内核交接。模拟器记录与昆仑主板验收分开保存。固件、系统镜像和维护授权均不随公开源码分发。

## 单独复核

```sh
python3 scripts/test-mips-relocator.py
python3 scripts/test-efi-drivers.py
python3 scripts/test-mips-maps.py
python3 scripts/check-runtime.py --probe
python3 scripts/check-runtime.py INSTALL/ventoy/ventoy.disk.img.xz
sudo --preserve-env=QURTOY_DEBIAN_DIR bash INSTALL/tool/qurtoy_materials_manifest.sh verify INSTALL
```

昆仑与龙芯兼容改动还需执行以下回归。它们覆盖 exFAT 连续与分段 ISO 的扇区换算、FAT32 的 ISO 区间及其他后缀、龙架构旧世界的重定位失败和 BPI 内存表容量、Deepin 两种 initramfs 路径以及 GRUB 配置语法。运行时使用具有 ASan、UBSan 的主机 GCC。

```sh
python3 scripts/test-fat-iso-map.py
python3 scripts/test-exfat-iso-map.py
python3 scripts/test-loongarch-loader.py
python3 scripts/test-loongarch-map.py
python3 scripts/test-deepin-hook.py
grub-script-check INSTALL/grub/grub.cfg
```

如保留了 1.0.6 旧镜像，可用 `python3 scripts/test-stale-materials.py /path/to/old.img.xz /path/to/candidate.zip` 注入旧文件和损坏的 ZIP 成员，检查错误能否被拦截。

本节首个代码块的前四项执行模拟用例，其中内存表对照测试需要主机 GCC 的 ASan 和 UBSan 库。第五项核对当前源码、构建记录和镜像，第六项验证材料及嵌入文件的哈希。用户侧的 Linux 制盘包只使用随包清单校验，无须携带源码树和编译环境。

MIPS64EL 真机出现重定位失败时记录屏幕上的目标地址、跨度、最大空闲块、EFI 申请次数、内存表读取错误数、EFI first 和 EFI last 的地址、长度及状态。需要详细日志时，在 GRUB 命令行执行 `set debug=loongson,relocator` 后返回菜单重新引导。记录 ELF PT_LOAD、EFI raw、EFI accepted 和 EFI request 行。单轮最多展示 64 次申请，超出后提示省略数量，首末错误另存。模拟用例不代表昆仑真机已经进入系统。

## 可选的第一分区 UEFI 入口

仅在固件能读取第一分区 FAT32、无法发现第二分区入口时使用。先完成上方同版引导材料校验，执行以下命令导出到一个新的本地目录。导出不修改 U 盘，Windows 默认安装流程不变。

```sh
bash INSTALL/qurtoy_kunlun_payload.sh /tmp/qurtoy-entries arm64
```

架构参数可选 `arm64`、`loongarch64`、`mips64el`、`x86_64` 或 `i386`。保留第一分区已有文件并先备份同名项。将导出目录 `kunlun-<架构>/EFI/` 的内容合并到数据分区的 `EFI/`，包括隐藏的 `.ventoyignore`。龙芯龙架构保留双文件名，x86 保留随包的完整加载链。第二分区仍须存在，升级时同步更新备用入口。FAT32 单文件须小于 4 GiB。若已使用 exFAT，请勿为尝试备用入口而直接格式化现有盘。

可选的 `startup.nsh` 只访问当前卷。在 UEFI Shell 先用 `map -r` 核实盘符，切到目标数据卷后从根目录执行。它不会自动遍历其他磁盘。多架构合并时只选用目标机器的一份脚本。固件拒绝签名时，由设备管理员依照主板规则配置自有签名，或在策略允许时关闭安全启动。备用入口不改变 SM2/SM3、厂商 CA 或固件信任策略。纯 PMON、仅支持特定 BPI 的内核与不匹配的固件不属于此入口的适用范围。

新增回归可分别执行 `python3 scripts/test-fat-iso-map.py`、`python3 scripts/test-loongarch-loader.py` 和 `python3 scripts/test-loongarch-map.py`。这些用例验证 FAT 映射、分配回退和 BPI 内存表边界。QEMU 及合成内存表不能替代真机验收。
