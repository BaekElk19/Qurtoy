Qurtoy 昆仑固件兼容入口（LoongArch64）

使用 Qurtoy 1.0.4 及后续版本的 Windows Ventoy2Disk 全新制盘时，安装器会把龙芯
兼容入口写入第一数据分区。如果需要手动添加，例如用 Linux 制盘或给旧盘
补入口，请将本目录里的 EFI 文件夹复制到存放 ISO 的分区根目录。最后应得到
EFI\BOOT\BOOTLOONGARCH64.EFI。请保留已有的其他 EFI 文件。
随包的 EFI\BOOT\.ventoyignore 让 Qurtoy 跳过这个目录，避免菜单列出
兼容入口。复制时请保留它。放在其他目录的 ISO 和 EFI 文件照常扫描。

如果目标位置已有同名文件，先确认它的来源并备份。升级 Qurtoy 后，请用
同一版本发行包中的文件更新这份副本。安装器只更新它所管理的引导分区。

在昆仑主板的启动菜单中选择 U 盘。若需要从 UEFI Shell 启动，可以把
startup.nsh 复制到同一数据分区根目录。它从 fs0 到 fs7 探测启动文件。
连接多个启动盘时，可在 Shell 中用 map 查看卷映射，然后手动运行所需
卷中的 EFI\BOOT\BOOTLOONGARCH64.EFI。固件需要能读取该分区的文件系统。
