# Qurtoy

**一只 U 盘，启动 x86、ARM64、龙芯 LoongArch64 与 MIPS64EL（实验性）。**

用 Qurtoy 制盘一次，就能把 x86 的 WinPE、ARM64 的 Linux 安装镜像和龙芯系统镜像放在同一只 U 盘。换机时从 U 盘启动，在菜单里选对应的镜像。添加或替换镜像和复制普通文件一样，无需重新制盘。

[构建与安装](#构建与安装) · [启动模式](#启动模式) · [兼容性验证](#兼容性验证) · [提交测试记录](#提交测试记录)

## 构建与安装

[构建说明](BUILD.md)提供 Windows 制盘工具的编译命令和 Linux 引导材料的构建入口。

**获取激活码。** 可在微信公众号「小瞿进化录」领取，也可参考本仓库公开的验码逻辑，自行构造兼容的激活码。

**下载安装包。** 在 [Releases](https://github.com/BaekElk19/Qurtoy/releases) 下载 `qurtoy-1.1.19-qur.1.0.6-windows.zip`，内含 64 位和 32 位 Windows 制盘工具、启动文件和许可声明。

1. **安装。** 备份 U 盘，解压安装包，64 位 Windows 运行 `Ventoy2Disk_X64.exe`，32 位运行 `Ventoy2Disk.exe`，选中目标盘，按提示输入激活码并点击「激活」。首次安装会清空目标盘。
2. **复制镜像。** 把镜像放到 U 盘的数据分区。可以混放多种架构的镜像，也可以分目录存放。
3. **启动。** 在机器的固件启动菜单里选择 U 盘，再在 Qurtoy 菜单里选择与目标机器架构匹配的镜像。

<p><img src="docs/qurtoy-loongarch64-menu.png" width="640" alt="Qurtoy 1.1.19-qur.1.0.5 的龙芯启动菜单，显示两条测试 ISO"></p>

*Qurtoy 1.1.19-qur.1.0.5 在 LoongArch64 QEMU 中的启动菜单。*

## 启动模式

| 目标架构 | 同一只 U 盘上的启动入口 |
| --- | --- |
| **x86 / x86-64** | Legacy BIOS、IA32 UEFI、x86-64 UEFI |
| **ARM64 / AArch64** | ARM64 UEFI |
| **龙芯 LoongArch64** | LoongArch64 UEFI。用 Windows 工具全新制盘时，Qurtoy 还会把龙芯 EFI 入口写入数据分区，供部分昆仑固件识别。 |
| **龙芯 MIPS64EL（实验性）** | MIPS64EL UEFI（GRUB 2.14 移植，已内置 `BOOTMIPS.EFI` 与 180 个模块，实机启动待验证）。 |

## 常用功能

- **从镜像直接启动。** 支持 ISO、WIM、IMG、VHD/VHDX、EFI。可用格式取决于目标架构和镜像。
- **在一只盘上管理镜像。** `F3` 在列表和树形菜单之间切换，`F2` [浏览本地磁盘](https://www.ventoy.net/en/doc_browser.html)。
- **按目标机器选择制盘方式。** 支持 [MBR 和 GPT](https://www.ventoy.net/en/doc_mbr_vs_gpt.html)，也可以通过 [Ventoy 插件](https://www.ventoy.net/en/plugin_entry.html) 设置菜单别名、镜像列表和主题。

## 兼容性验证

| 环境 | 版本 | 已验证到的阶段 |
| --- | --- | --- |
| 龙芯 MIPS64EL · 编译与安装包核对 | 1.1.19-qur.1.0.6 | GRUB 2.14 交叉编译 BOOTMIPS.EFI 及 180 个模块并打入 VTOYEFI 镜像；龙芯 MIPS 实机启动待验证 |
| 龙芯 LoongArch64 · QEMU | 1.1.19-qur.1.0.5 | 进入 Qurtoy 中文图形菜单并识别测试 ISO |
| 龙芯 LoongArch64 · QEMU | 1.1.19-qur.1.0.3 | ISO9660 和 UDF 测试镜像执行了镜像内的 EFI 程序 |
| x86-64 · QEMU | 1.1.19-qur.1.0.3 | 从升级后的启动盘进入测试 ISO 的 Linux init |
| ARM64 · 安装包核对 | 1.1.19-qur.1.0.5 | 核对了安装包里的 ARM64 UEFI 启动文件。该版本的系统启动待复测。 |

## 提交测试记录

在 GitHub 上新建议题时，选择「兼容性报告」。已有记录可以补充 **Qurtoy 版本、机型、固件模式、镜像名**和**到达的启动阶段**。成功和失败都有参考价值。

[查看兼容性报告模板](.github/ISSUE_TEMPLATE/compatibility.md)

## 上游与许可

Qurtoy 由 Qur 维护。当前版本 **1.1.19-qur.1.0.6** 基于 Ventoy 1.1.19，感谢 longpanda 和 Ventoy 贡献者。[Ventoy 项目](https://github.com/ventoy/Ventoy)

Qurtoy 自有代码及对 Ventoy 自研模块的修改采用 GPL-3.0-or-later。第三方组件和图标适用各自的许可。[COPYING](COPYING) · [第三方许可](License/) · [Ventoy 标志许可](License/license-logo.txt) · [上游二进制材料清单](BLOB_List.md)
