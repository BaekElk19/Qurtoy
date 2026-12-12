<p align="center"><img src="docs/qurtoy-header.png" width="800" alt="Qurtoy"></p>

**Qurtoy 是由 Qur 维护的 Ventoy 衍生项目，用于制作多架构启动盘。** 把多个系统镜像放进同一只 U 盘，再从启动菜单选择要启动的镜像。

本仓库版本为 `1.1.19-qur.1.0.5`，基于 Ventoy 1.1.19。

## Qurtoy 的改动

- **GRUB 2.14。** 将 Ventoy 的引导逻辑移植到 GRUB 2.14。[GRUB 源码](GRUB2/MOD_SRC/grub-2.14/)
- **龙芯启动入口。** Windows 制盘工具在全新制盘时会在数据分区写入 `EFI/BOOT/BOOTLOONGARCH64.EFI`。当前启动菜单已在 LoongArch64 QEMU 验证。
- **Qurtoy 主题。** 图形启动菜单把版本号放在快捷键末尾。文本菜单和 Windows 制盘工具的“关于”显示维护者 Qur。

## 构建与反馈

构建入口、依赖和版本来源见 [构建说明](BUILD.md)。报告启动问题时，请附上 Qurtoy 版本、机器架构、固件模式、镜像名称，以及停在哪一步。若问题发生在制盘过程中，请注明是全新安装还是升级。

## 上游与许可

Qurtoy 基于 Ventoy，感谢 longpanda 和 Ventoy 贡献者。Qurtoy 自有代码及对 Ventoy 自研模块的修改采用 GPL-3.0-or-later。第三方组件和图标适用各自的许可。[Ventoy](https://github.com/ventoy/Ventoy) · [COPYING](COPYING) · [许可声明](License/) · [Ventoy 标志许可](License/license-logo.txt) · [上游二进制材料清单](BLOB_List.md)
