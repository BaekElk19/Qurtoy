/*
 * GRUB 2.14 compatibility helpers for the Ventoy 2.04 ARM64 Linux loader.
 */

#include <grub/cpu/linux.h>
#include <grub/err.h>
#include <grub/file.h>
#include <grub/types.h>

grub_err_t
grub_arch_efi_linux_load_image_header (grub_file_t file,
				       struct linux_arch_kernel_header *lh)
{
  grub_file_seek (file, 0);
  if (grub_file_read (file, lh, sizeof (*lh)) < (grub_ssize_t) sizeof (*lh))
    return grub_error (GRUB_ERR_FILE_READ_ERROR, "failed to read Linux image header");

  return grub_arch_efi_linux_check_image (lh);
}
