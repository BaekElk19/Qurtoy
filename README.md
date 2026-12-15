<p align="center"><img src="docs/qurtoy-header.png" width="800" alt="Qurtoy"></p>

# 一只 U 盘，启动 x86、ARM64 和龙芯

**Qurtoy 是由 Qur 维护、基于 Ventoy 的多架构启动盘工具。** 制盘一次，把三种架构的系统镜像都放进同一只 U 盘。换一台机器，从 U 盘启动，在菜单里选对应的镜像。增删镜像就像复制或删除普通文件，无需重新格式化。

做系统安装、故障救援或跨平台测试时，可以随身带一只维护盘，里面同时放着 x86 的 WinPE、ARM64 的 Linux 安装镜像和龙芯版系统镜像。

## 同一只盘上的启动入口

| 架构 | 固件启动方式 |
| --- | --- |
| **x86 / x86-64**（Intel、AMD） | Legacy BIOS、32 位 UEFI、64 位 UEFI |
| **ARM64**（AArch64） | 64 位 UEFI |
| **龙芯 LoongArch64** | 64 位 UEFI。Windows 全新制盘时还会在数据分区放置龙芯 EFI 入口，供部分昆仑固件识别 |

选用与目标机器架构匹配的镜像。实际兼容性取决于机器固件和镜像。下图是 `1.1.19-qur.1.0.5` 在 LoongArch64 QEMU 中的启动菜单。

<p align="center"><img src="docs/qurtoy-loongarch64-menu.png" width="800" alt="Qurtoy 1.0.5 在 LoongArch64 QEMU 中显示中文启动菜单和两条 ISO 镜像选项"></p>

## Qurtoy 做了什么

- **把龙芯接进同一套制盘流程。** LoongArch64 引导和运行时随盘安装，和 x86、ARM64 的启动入口共存。
- **把 Ventoy 的引导逻辑移植到 GRUB 2.14。** 引导源码和构建入口随仓库提供。[GRUB 2.14 源码](GRUB2/MOD_SRC/grub-2.14/)
- **保留 Ventoy 直接引导镜像的体验。** 支持 ISO、WIM、IMG、VHD/VHDX 和 EFI 等格式，适用格式随架构和镜像而异。

## 三步上手

1. 备份 U 盘。在 Windows 上运行 Qurtoy 制盘工具 `Ventoy2Disk.exe`，选中 U 盘并点击「安装」。64 位 Windows 也可使用 `Ventoy2Disk_X64.exe`。如果工具提示激活，按提示输入激活码。首次安装会清空目标盘。
2. 把系统镜像复制到 U 盘的数据分区。三种架构的镜像可以一起存放。
3. 在目标机器的固件启动菜单中选这只 U 盘，再在 Qurtoy 菜单中选镜像。

## 构建与反馈

当前版本为 `1.1.19-qur.1.0.5`，基于 Ventoy 1.1.19。[构建说明](BUILD.md)

如果 Qurtoy 帮你少带了一只 U 盘，欢迎给项目点个 Star，也欢迎分享跑通的机型和镜像。报告兼容性问题时，请附上 Qurtoy 版本、机型、固件模式、镜像名称，以及停在哪一步。制盘问题请注明是全新安装还是升级。

## 上游与许可

Qurtoy 由 Qur 维护，基于 Ventoy。感谢 longpanda 及 Ventoy 贡献者。[Ventoy](https://github.com/ventoy/Ventoy)

Qurtoy 自有代码及对 Ventoy 自研模块的修改采用 GPL-3.0-or-later。第三方组件和图标适用各自的许可。[COPYING](COPYING) · [许可声明](License/) · [Ventoy 标志许可](License/license-logo.txt) · [上游二进制材料清单](BLOB_List.md)
