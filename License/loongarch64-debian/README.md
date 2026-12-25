# Debian loong64 runtime sources

The Qurtoy LoongArch64 overlay includes Debian loong64 BusyBox 1:1.38.0-3+b2, dmsetup and libdevmapper 2:1.02.205-2+b2, libc6 2.43-9, libudev1 263~rc3-1, libselinux1 3.12-1 and libpcre2-8-0 10.49-1. The package copyright files are included here. The BusyBox package also declares glibc 2.43-7 in its `Built-Using` field.

The [input manifest](loongarch64-debian-inputs.tsv) lists SHA-256 digests, download locations and source versions. The runtime source companion archive contains each Debian source descriptor, upstream tarball and Debian packaging files, including configuration and patches. Keep the corresponding source archive available alongside the Windows ZIP and the matching Qurtoy source snapshot. See BUILD.md in the Qurtoy source for the runtime assembly command.

The Qurtoy-specific helpers are built from VtoyTool and BUSYBOX/chmod, and are statically linked by the cross toolchain. The Debian loader and shared libraries under /ventoy/loongarch64 are private to dmsetup.
