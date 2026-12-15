<p align="center"><img src="docs/qurtoy-header.png" width="368" alt="Qurtoy"></p>

# 一只 U 盘，三种架构

**x86 / x86-64 · ARM64 · 龙芯 LoongArch64**

Qurtoy 是基于 Ventoy 的多架构启动盘工具。制盘一次，就能把 PC 的 WinPE、ARM64 的 Linux 安装镜像和龙芯版系统镜像放在同一只 U 盘上。换机时插上同一只盘，从菜单选择适合该机器的镜像。换镜像只需复制文件，无需重新制盘。

[快速开始](#快速开始) · [兼容性](#兼容性) · [功能与文档](#功能与文档) · [从源码构建](BUILD.md)

## 快速开始

1. **安装到 U 盘。** 备份 U 盘，解压 Qurtoy Windows 安装包，运行 `Ventoy2Disk.exe`，选中 U 盘并点「安装」。首次安装会清空目标盘。制盘时按工具提示输入激活码。
2. **复制镜像。** 把适用于各台机器的镜像放进 U 盘的数据分区。架构不同的镜像可以放在一起，也可按目录归类。
3. **从 U 盘启动。** 在机器的固件启动菜单里选择这只 U 盘，然后在 Qurtoy 菜单里选镜像。

已有 Qurtoy 启动盘时，制盘工具提供「升级」入口。添加或替换镜像只需修改数据分区里的文件。

## 兼容性

| 目标机器 | 同一只盘提供的启动方式 |
| --- | --- |
| **Intel / AMD PC** · x86、x86-64 | Legacy BIOS、IA32 UEFI、x86-64 UEFI |
| **ARM64 服务器与工作站** · AArch64 | ARM64 UEFI |
| **龙芯电脑** · LoongArch64 | LoongArch64 UEFI。Windows 全新制盘时还会在数据分区写入龙芯 EFI 入口，供部分昆仑固件识别 |

启动的镜像须与机器架构匹配。下面是 Qurtoy 的验证记录，方便按版本和启动阶段判断能用到哪一步。

| 环境 | 版本 | 已观察到的结果 |
| --- | --- | --- |
| LoongArch64 QEMU | `1.1.19-qur.1.0.5` | 进入 Qurtoy 中文图形菜单，识别测试 ISO。见下图 |
| LoongArch64 QEMU | `1.1.19-qur.1.0.3` | ISO9660 和 UDF 测试镜像均执行了镜像内的 EFI 程序 |
| x86-64 QEMU | `1.1.19-qur.1.0.3` | 从升级后的启动盘进入测试 ISO 的 Linux init |
| ARM64 | `1.1.19-qur.1.0.5` | 安装包内已核对 ARM64 EFI 入口和 GRUB 模块，当前版系统启动待复测 |

<img src="docs/qurtoy-loongarch64-menu.png" width="660" alt="Qurtoy 1.0.5 的龙芯启动菜单，显示两条测试 ISO 及底部中文快捷键">

## 功能与文档

| 你可以用它做什么 | 怎么用 |
| --- | --- |
| **一只盘装下多份系统和救援工具** | 直接从菜单选 ISO、WIM、IMG、VHD/VHDX 或 EFI 文件。可用格式取决于镜像和启动环境 |
| **在几十个镜像里按目录找文件** | 按 `F3` 在列表和树形菜单之间切换，按 `F2` 浏览本地磁盘。[浏览本地磁盘](https://www.ventoy.net/en/doc_browser.html) |
| **按机器选择分区表** | 制盘支持 MBR 和 GPT。数据分区也可以用来存放普通文件。[MBR 与 GPT 的区别](https://www.ventoy.net/en/doc_mbr_vs_gpt.html) |
| **定制自己的维护菜单** | 用继承自 Ventoy 的插件设置镜像别名、显示列表和主题。[插件配置](https://www.ventoy.net/en/plugin_entry.html) |
| **从源码编译制盘工具和引导材料** | Qurtoy 将 Ventoy 引导逻辑移植到了 GRUB 2.14，增加了龙芯引导和运行时。[构建说明](BUILD.md) · [GRUB 2.14 源码](GRUB2/MOD_SRC/grub-2.14/) |

## 分享你的兼容性结果

如果 Qurtoy 在你的机器上跑通了，欢迎给项目点个 Star，也欢迎提交机型和镜像。成功和失败都可以反馈，请附上 Qurtoy 版本、机器型号、固件模式、镜像文件名，以及到达的阶段（固件启动菜单 → Qurtoy 菜单 → 镜像菜单 → 系统）。

## 上游与许可

Qurtoy 由 Qur 维护。当前版本 `1.1.19-qur.1.0.5` 基于 Ventoy 1.1.19，感谢 longpanda 及 Ventoy 贡献者。[Ventoy 项目](https://github.com/ventoy/Ventoy)

Qurtoy 自有代码及对 Ventoy 自研模块的修改采用 GPL-3.0-or-later。第三方组件和图标适用各自的许可。[COPYING](COPYING) · [第三方许可](License/) · [Ventoy 标志许可](License/license-logo.txt) · [上游二进制材料清单](BLOB_List.md)
