# Qurtoy

**一只 U 盘，启动 x86、ARM64、龙芯 LoongArch64 与 MIPS64EL（实验性）。**

用 Qurtoy 制盘一次，就能把 x86 的 WinPE、ARM64 的 Linux 安装镜像和龙芯系统镜像放在同一只 U 盘。换机时从 U 盘启动，在菜单里选对应的镜像。添加或替换镜像和复制普通文件一样，无需重新制盘。

[构建与安装](#构建与安装) · [启动模式](#启动模式) · [兼容性验证](#兼容性验证) · [提交测试记录](#提交测试记录)

## 构建与安装

[构建说明](BUILD.md)提供 Windows 制盘工具的编译命令和 Linux 引导材料的构建入口。

**获取激活码。** 可在微信公众号「小瞿进化录」领取，也可参考本仓库公开的验码逻辑，自行构造兼容的激活码。

**下载安装包。** 在 [Releases](https://github.com/BaekElk19/Qurtoy/releases) 下载 `qurtoy-1.1.19-qur.1.1.0-windows.zip`，内含 64 位和 32 位 Windows 制盘工具、启动文件和许可声明。

1. **安装。** 备份 U 盘，解压安装包，64 位 Windows 运行 `Ventoy2Disk_X64.exe`，32 位运行 `Ventoy2Disk.exe`，选中目标盘，按提示输入激活码并点击「激活」。首次安装会清空目标盘。
2. **复制镜像。** 把镜像放到 U 盘的数据分区。可以混放多种架构的镜像，也可以分目录存放。
3. **启动。** 在机器的固件启动菜单里选择 U 盘，再在 Qurtoy 菜单里选择与目标机器架构匹配的镜像。

<p><img src="docs/qurtoy-loongarch64-menu.png" width="640" alt="Qurtoy 1.1.19-qur.1.0.5 的龙芯启动菜单，显示两条测试 ISO"></p>

*Qurtoy 1.1.19-qur.1.0.5 在 LoongArch64 QEMU 中的启动菜单。*

## 1.1.0 阶段版

本版沿用 1.0.9 的启动逻辑，新增打包前的自动回归检查。测试覆盖镜像分段映射、EFI 驱动、龙芯旧格式 LZ4 解压和 MIPS 内核重定位。各机型的实际兼容性以对应硬件、固件和镜像的测试结果为准。

使用 GRUB2 模式时，可在 ISO 列表按 R 或 Ctrl+R，确认屏幕显示 GRUB2 后再选镜像。也可在二级菜单选择 GRUB2。反馈问题时请注明使用的入口，并记录 ISO 文件名、固件版本和最后画面。

## 1.0.9 启动修复

- **飞腾等 ARM64 平台**。GRUB2 模式下保留完整的启动参数和附加启动脚本，避免进入镜像菜单后找不到 Live 文件系统。
- **exFAT 数据分区**。修正 ISO 分散存放时的扇区换算，避免镜像映射出现空段。
- **龙芯 LoongArch64**。正常模式补齐旧格式 LZ4 解压工具，解决因缺少 `lz4cat` 导致的 `INIT NOT FOUND`。如果选择模式后停住，请记录屏幕上最后一行 `Qurtoy LA` 编号。

手动部署过第一分区备用入口的用户，请一并更新同架构的备用文件，以免固件继续加载旧版。

## 启动模式

| 目标架构 | 同一只 U 盘上的启动入口 |
| --- | --- |
| **x86 / x86-64** | Legacy BIOS、IA32 UEFI、x86-64 UEFI |
| **ARM64 / AArch64** | ARM64 UEFI |
| **龙芯 LoongArch64** | LoongArch64 UEFI。用 Windows 工具全新制盘时，Qurtoy 还会把龙芯 EFI 入口写入数据分区，供部分昆仑固件识别。 |
| **龙芯 MIPS64EL（实验性）** | MIPS64EL UEFI（GRUB 2.14 移植，已内置 `BOOTMIPS.EFI` 与 180 个模块；QEMU 已通过至最小 Linux `/init`，实机启动待验证）。 |

## 常用功能

- **从镜像直接启动。** 支持 ISO、WIM、IMG、VHD/VHDX、EFI。可用格式取决于目标架构和镜像。
- **在一只盘上管理镜像。** `F3` 在列表和树形菜单之间切换，`F2` [浏览本地磁盘](https://www.ventoy.net/en/doc_browser.html)。
- **按目标机器选择制盘方式。** 支持 [MBR 和 GPT](https://www.ventoy.net/en/doc_mbr_vs_gpt.html)，也可以通过 [Ventoy 插件](https://www.ventoy.net/en/plugin_entry.html) 设置菜单别名、镜像列表和主题。

## 兼容性验证

| 环境 | 版本 | 已验证到的阶段 |
| --- | --- | --- |
| ARM64 · QEMU | 1.1.19-qur.1.0.9 | UOS 安装盘和 LiveCD 的启动文件样本在 GRUB2 模式下均执行了附加脚本，并成功挂载分段存放的 ISO。测试使用精简镜像，未验证完整安装与桌面。 |
| 龙芯 LoongArch64 · QEMU | 1.1.19-qur.1.0.9 | 20260414 LiveCD 两种模式均到达串口登录提示。旧版 UOS 1070 安装镜像正常模式通过配置与内核校验，启动安装器服务，同时记录到内核模块加载服务失败。使用了临时虚拟机参数，图形桌面未验证。 |
| 五架构全量 · QEMU | 1.1.19-qur.1.0.9 | `x86_64`、`i386`、`ARM64`、`LoongArch64`、`MIPS64EL` 全部通过 `full` 冒烟及 10 项对抗性启动测试（双 FAT32、第二分区定位、强制 ISO9660 驱动、无 GOP 文本回退） |
| 龙芯 MIPS64EL · QEMU | 1.1.19-qur.1.0.8 | 完整验证 `BOOTMIPS.EFI` → GRUB 2.14 → 内核重定位 → 最小 Linux `/init`，串口与 USB 键盘均进入 `grub>`；实机待验证 |
| 龙芯 LoongArch64 · QEMU | 1.1.19-qur.1.0.8 | 进入测试 EFI 程序，并通过 PE 交接探针与 BPI 内存表边界回归；新旧世界真机待验证 |
| x86-64 · QEMU | 1.1.19-qur.1.0.8 | GRUB2 模式启动测试 ISO 至 Linux `/init`；Deepin udev 钩子回归通过 |
| ARM64 / IA32 · QEMU | 1.1.19-qur.1.0.8 | 进入各架构测试 EFI 程序；ARM64 强制挂载 ISO9660（EfiFs v1.13 重建）通过 |
| 昆仑主板待复测 | 1.1.19-qur.1.0.9 | 飞腾 D2000 的 GRUB2 启动、龙芯 3A6000 的 LiveCD 黑框和 3A4000 的 LiveCD 正常模式 ELF 报错仍需现场确认。3A4000 遇到该报错可先选 GRUB2 模式。 |

## 提交测试记录

在 GitHub 上新建议题时，选择「兼容性报告」。已有记录可以补充 **Qurtoy 版本、机型、固件模式、镜像名**和**到达的启动阶段**。成功和失败都有参考价值。

[查看兼容性报告模板](.github/ISSUE_TEMPLATE/compatibility.md)

## 上游与许可

Qurtoy 由 Qur 维护。当前源码版本 **1.1.19-qur.1.1.0** 基于 Ventoy 1.1.19，感谢 longpanda 和 Ventoy 贡献者。[Ventoy 项目](https://github.com/ventoy/Ventoy)

Qurtoy 自有代码及对 Ventoy 自研模块的修改采用 GPL-3.0-or-later。第三方组件和图标适用各自的许可。[COPYING](COPYING) · [第三方许可](License/) · [Ventoy 标志许可](License/license-logo.txt) · [上游二进制材料清单](BLOB_List.md)
