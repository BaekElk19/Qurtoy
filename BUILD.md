# 构建 Qurtoy

以下命令均从 Qurtoy 产品仓库执行。先核对源代码根目录下的 [版本设置](INSTALL/grub/grub.cfg)，再选择需要构建的部分。

## Linux 引导材料

1. 检查 ARM64 和 LoongArch64 的交叉编译依赖。

   ```sh
   bash scripts/prepare-qurtoy-cross-env.sh --check
   ```

2. 准备 [Ventoy 构建说明](DOC/BuildVentoyFromSource.txt) 中对应的其余工具和固件。构建需要可用的交叉编译器和 loop 挂载权限。
3. 如果要刷新 LoongArch64 运行时，把环境变量 `QURTOY_LOONGARCH64_ISO` 设为构建所用的原始 UOS LoongArch64 ISO 路径。[运行时构建脚本](IMG/mkloongarch64cpio.sh) 从镜像的 initrd 提取 BusyBox、xzcat 和 dmsetup。仓库内这批材料对应的 ISO 文件名和 SHA-256 见[材料清单](INSTALL/.qurtoy-materials-manifest)。
4. 运行引导材料入口。它编译 GRUB、生成 EFI 启动 ISO，并刷新 `INSTALL/` 中的安装材料。

   ```sh
   sudo --preserve-env=QURTOY_LOONGARCH64_ISO bash build-release-materials.sh
   ```

构建后可在 Linux 上校验引导材料。校验需要 loop 挂载权限。

```sh
sudo bash INSTALL/tool/qurtoy_materials_manifest.sh verify INSTALL
```

生产版 GRUB 源码位于 [GRUB 2.14](GRUB2/MOD_SRC/grub-2.14/)。`GRUB2/MOD_SRC/grub-2.04/` 保存 Ventoy 基线供对照。

## Windows 制盘工具

安装 Visual Studio 2022 Build Tools，选用 C++ 桌面开发、MSVC v143 和 Windows SDK。在 Developer PowerShell 中构建对应的平台。

```powershell
MSBuild.exe .\Ventoy2Disk\Ventoy2Disk.sln /t:Build /p:Configuration=Release /p:Platform=Win32 /p:PlatformToolset=v143
MSBuild.exe .\Ventoy2Disk\Ventoy2Disk.sln /t:Build /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143
```

这里构建的是制盘工具。安装包还需要相同源码版本对应的引导材料、语言文件和第三方许可声明。
