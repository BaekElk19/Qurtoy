/*
 * ARM64 Linux kernel header compatibility for the Ventoy 2.04 ARM64 loader.
 */

#ifndef GRUB_ARM64_LINUX_HEADER
#define GRUB_ARM64_LINUX_HEADER 1

#include <grub/efi/efi.h>

#define GRUB_LINUX_ARMXX_MAGIC_SIGNATURE 0x644d5241

grub_err_t grub_arch_efi_linux_check_image (struct linux_arch_kernel_header *lh);

#define grub_initrd_load(ctx, argv, target) grub_initrd_load ((ctx), (target))

#endif
