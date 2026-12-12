/*
 *  GRUB  --  GRand Unified Bootloader
 *  Copyright (C) 2013  Free Software Foundation, Inc.
 *
 *  GRUB is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  GRUB is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with GRUB.  If not, see <http://www.gnu.org/licenses/>.
 */

#include <grub/charset.h>
#include <grub/command.h>
#include <grub/err.h>
#include <grub/file.h>
#include <grub/fdt.h>
#include <grub/linux.h>
#include <grub/loader.h>
#include <grub/mm.h>
#include <grub/types.h>
#include <grub/efi/efi.h>
#include <grub/efi/fdtload.h>
#include <grub/efi/memory.h>
#include <grub/efi/pe32.h>
#include <grub/efi/sb.h>
#include <grub/i18n.h>
#include <grub/lib/cmdline.h>
#include <grub/verify.h>
#include <grub/term.h>
#include <grub/env.h>

GRUB_MOD_LICENSE ("GPLv3+");

static grub_dl_t my_mod;
static int loaded;

static void *kernel_addr;
static grub_uint64_t kernel_size;

static char *linux_args;
static grub_uint32_t cmdline_size;

static grub_addr_t initrd_start;
static grub_addr_t initrd_end;

static struct grub_linux_initrd_context initrd_ctx = {0, 0, 0};
static grub_efi_handle_t initrd_lf2_handle = NULL;

#define LINUX_MAX_ARGC  1024
static int ventoy_debug = 0;
static int ventoy_initrd_called = 0;
static int ventoy_linux_argc = 0;
static char **ventoy_linux_args = NULL;
static int ventoy_extra_initrd_num = 0;
static char *ventoy_extra_initrd_list[256];
static bool initrd_use_loadfile2 = false;

static grub_guid_t load_file2_guid = GRUB_EFI_LOAD_FILE2_PROTOCOL_GUID;
static grub_guid_t device_path_guid = GRUB_EFI_DEVICE_PATH_GUID;

/*
 * Clang will produce a warning for missing initializer for the
 * zero-length array "vendor_defined_data" inside this structure.
 * Suppress this warning which is treated as an error.
 */
#ifdef __clang__
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
static initrd_media_device_path_t initrd_lf2_device_path = {
  {
    {
      GRUB_EFI_MEDIA_DEVICE_PATH_TYPE,
      GRUB_EFI_VENDOR_MEDIA_DEVICE_PATH_SUBTYPE,
      sizeof(grub_efi_vendor_media_device_path_t),
    },
    LINUX_EFI_INITRD_MEDIA_GUID
  }, {
    GRUB_EFI_END_DEVICE_PATH_TYPE,
    GRUB_EFI_END_ENTIRE_DEVICE_PATH_SUBTYPE,
    sizeof(grub_efi_device_path_t)
  }
};

extern grub_err_t
grub_cmd_linux_x86_legacy (grub_command_t cmd, int argc, char *argv[]);

extern grub_err_t
grub_cmd_initrd_x86_legacy (grub_command_t cmd, int argc, char *argv[]);

static grub_efi_status_t __grub_efi_api
grub_efi_initrd_load_file2 (grub_efi_load_file2_t *this,
                            grub_efi_device_path_t *device_path,
                            grub_efi_boolean_t boot_policy,
                            grub_efi_uintn_t *buffer_size,
                            void *buffer);

static grub_efi_load_file2_t initrd_lf2 = {
  grub_efi_initrd_load_file2
};

static grub_err_t __attribute__ ((unused))
grub_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
                 int argc, char *argv[]);

static int
ventoy_bootopt_hook (int argc, char *argv[]);

int
ventoy_efi_linux_preboot (void);

extern grub_uint8_t *g_ventoy_cpio_buf;
extern grub_uint32_t g_ventoy_cpio_size;

grub_err_t
grub_arch_efi_linux_load_image_header (grub_file_t file,
                                      struct linux_arch_kernel_header * lh)
{
  grub_file_seek (file, 0);
  if (grub_file_read (file, lh, sizeof (*lh)) < (grub_ssize_t) sizeof (*lh))
    return grub_error(GRUB_ERR_FILE_READ_ERROR, "failed to read Linux image header");

  if ((lh->code0 & 0xffff) != GRUB_PE32_MAGIC)
    return grub_error (GRUB_ERR_NOT_IMPLEMENTED_YET,
		       N_("plain image kernel not supported - rebuild with CONFIG_(U)EFI_STUB enabled"));

  grub_dprintf ("linux", "UEFI stub kernel:\n");
  grub_dprintf ("linux", "PE/COFF header @ %08x\n", lh->hdr_offset);

  /*
   * The PE/COFF spec permits the COFF header to appear anywhere in the file, so
   * we need to double check whether it was where we expected it, and if not, we
   * must load it from the correct offset into the pe_image_header field of
   * struct linux_arch_kernel_header.
   */
  if ((grub_uint8_t *) lh + lh->hdr_offset != (grub_uint8_t *) &lh->pe_image_header)
    {
      if (grub_file_seek (file, lh->hdr_offset) == (grub_off_t) -1
          || grub_file_read (file, &lh->pe_image_header,
                             sizeof (struct grub_pe_image_header))
             != sizeof (struct grub_pe_image_header))
        return grub_error (GRUB_ERR_FILE_READ_ERROR, "failed to read COFF image header");
    }

  if (lh->pe_image_header.optional_header.magic != GRUB_PE32_NATIVE_MAGIC)
    return grub_error (GRUB_ERR_NOT_IMPLEMENTED_YET, "non-native image not supported");

  /*
   * Linux kernels built for any architecture are guaranteed to support the
   * LoadFile2 based initrd loading protocol if the image version is >= 1.
   */
  if (lh->pe_image_header.optional_header.major_image_version >= 1)
    initrd_use_loadfile2 = true;
  else
    initrd_use_loadfile2 = false;

  grub_dprintf ("linux", "LoadFile2 initrd loading %sabled\n",
                initrd_use_loadfile2 ? "en" : "dis");

  return GRUB_ERR_NONE;
}

#if !defined(__i386__) && !defined(__x86_64__)
static grub_err_t
finalize_params_linux (void)
{
  int node, retval;

  void *fdt;

  /* Set initrd info */
  if (initrd_start && initrd_end > initrd_start)
    {
      fdt = grub_fdt_load (GRUB_EFI_LINUX_FDT_EXTRA_SPACE);

      if (!fdt)
       goto failure;

      node = grub_fdt_find_subnode (fdt, 0, "chosen");
      if (node < 0)
       node = grub_fdt_add_subnode (fdt, 0, "chosen");

      if (node < 1)
       goto failure;

      grub_dprintf ("linux", "Initrd @ %p-%p\n",
		    (void *) initrd_start, (void *) initrd_end);

      retval = grub_fdt_set_prop64 (fdt, node, "linux,initrd-start",
				    initrd_start);
      if (retval)
	goto failure;
      retval = grub_fdt_set_prop64 (fdt, node, "linux,initrd-end",
				    initrd_end);
      if (retval)
	goto failure;
    }

  if (grub_fdt_install() != GRUB_ERR_NONE)
    goto failure;

  return GRUB_ERR_NONE;

failure:
  grub_fdt_unload();
  return grub_error(GRUB_ERR_BAD_OS, "failed to install/update FDT");
}
#endif

grub_err_t
grub_arch_efi_linux_boot_image (grub_addr_t addr, grub_size_t size, char *args)
{
  grub_efi_memory_mapped_device_path_t *mempath;
  grub_efi_handle_t image_handle;
  grub_efi_status_t status;
  grub_efi_loaded_image_t *loaded_image;
  grub_size_t len;
  grub_size_t args_len;

  mempath = grub_malloc (2 * sizeof (grub_efi_memory_mapped_device_path_t));
  if (!mempath)
    return grub_errno;

  mempath[0].header.type = GRUB_EFI_HARDWARE_DEVICE_PATH_TYPE;
  mempath[0].header.subtype = GRUB_EFI_MEMORY_MAPPED_DEVICE_PATH_SUBTYPE;
  mempath[0].header.length = grub_cpu_to_le16_compile_time (sizeof (*mempath));
  mempath[0].memory_type = GRUB_EFI_LOADER_DATA;
  mempath[0].start_address = addr;
  mempath[0].end_address = addr + size;

  mempath[1].header.type = GRUB_EFI_END_DEVICE_PATH_TYPE;
  mempath[1].header.subtype = GRUB_EFI_END_ENTIRE_DEVICE_PATH_SUBTYPE;
  mempath[1].header.length = sizeof (grub_efi_device_path_t);

  image_handle = grub_efi_get_last_verified_image_handle ();
  if (image_handle == NULL)
    {
      status = grub_efi_load_image (0, grub_efi_image_handle,
				    (grub_efi_device_path_t *) mempath,
				    (void *) addr, size, &image_handle);
      if (status != GRUB_EFI_SUCCESS)
	{
	  grub_free (mempath);
	  return grub_error (GRUB_ERR_BAD_OS, "cannot load image");
	}
    }

  grub_free (mempath);

  grub_dprintf ("linux", "linux command line: '%s'\n", args);

  /* Convert command line to UTF-16. */
  loaded_image = grub_efi_get_loaded_image (image_handle);
  if (loaded_image == NULL)
    {
      grub_error (GRUB_ERR_BAD_FIRMWARE, "missing loaded_image proto");
      goto unload;
    }
  args_len = grub_strlen (args);
  len = (args_len + 1) * sizeof (grub_efi_char16_t);
  loaded_image->load_options =
    grub_efi_allocate_any_pages (GRUB_EFI_BYTES_TO_PAGES (len));
  if (!loaded_image->load_options)
    return grub_errno;

  len = grub_utf8_to_utf16 (loaded_image->load_options, len,
			    (grub_uint8_t *) args, args_len, NULL);
  /* NUL terminate. */
  ((grub_efi_char16_t *) loaded_image->load_options)[len++] = 0;
  loaded_image->load_options_size = len * sizeof (grub_efi_char16_t);

  grub_dprintf ("linux", "starting image %p\n", image_handle);
  status = grub_efi_start_image (image_handle, 0, NULL);

  /* When successful, not reached */
  grub_error (GRUB_ERR_BAD_OS, "start_image() returned 0x%" PRIxGRUB_EFI_UINTN_T, status);
  grub_efi_free_pages ((grub_addr_t) loaded_image->load_options,
		       GRUB_EFI_BYTES_TO_PAGES (len));
  loaded_image->load_options = NULL;
unload:
  grub_efi_unload_image (image_handle);

  return grub_errno;
}


static void ventoy_debug_pause(void)
{
  char key;

  if (ventoy_debug == 0)
    return;

  grub_printf("press Enter to continue ......\n");
  while (1)
    {
      key = grub_getkey();
      if (key == '\n' || key == '\r')
        break;
    }
}

static void ventoy_extra_initrd_clear(void)
{
  int i;

  for (i = 0; i < ventoy_extra_initrd_num; i++)
    grub_free (ventoy_extra_initrd_list[i]);

  ventoy_extra_initrd_num = 0;
  grub_memset (ventoy_extra_initrd_list, 0, sizeof (ventoy_extra_initrd_list));
}

static int ventoy_extra_initrd_add(const char *path)
{
  if (!path || ventoy_extra_initrd_num >= (int) ARRAY_SIZE (ventoy_extra_initrd_list))
    return 0;

  ventoy_extra_initrd_list[ventoy_extra_initrd_num] = grub_strdup (path);
  if (!ventoy_extra_initrd_list[ventoy_extra_initrd_num])
    return 0;

  ventoy_extra_initrd_num++;
  return 1;
}

static void ventoy_extra_initrd_add_base(void)
{
  const char *addr;
  const char *size;
  const char *file;
  char buf[128];

  addr = grub_env_get ("ventoy_cpio_addr");
  size = grub_env_get ("ventoy_cpio_size");
  if (addr && size)
    {
      grub_snprintf (buf, sizeof (buf), "mem:%s:size:%s", addr, size);
      ventoy_extra_initrd_add (buf);
    }
  else if (g_ventoy_cpio_buf && g_ventoy_cpio_size)
    {
      grub_snprintf (buf, sizeof (buf), "mem:0x%llx:size:%u",
                     (unsigned long long) (grub_addr_t) g_ventoy_cpio_buf,
                     g_ventoy_cpio_size);
      ventoy_extra_initrd_add (buf);
      grub_dprintf ("linux",
                    "Ventoy initrd uses cpio globals addr=%p size=%u\n",
                    g_ventoy_cpio_buf, g_ventoy_cpio_size);
    }

  file = grub_env_get ("vtoy_img_part_file");
  if (file)
    ventoy_extra_initrd_add (file);
}

static int ventoy_preboot(void)
{
  int i;

  if (ventoy_debug)
    {
      grub_printf("ventoy_preboot %d %d\n", ventoy_linux_argc, ventoy_initrd_called);
      ventoy_debug_pause();
    }

  if (ventoy_linux_argc == 0)
    return 0;

  if (ventoy_initrd_called)
    {
      ventoy_initrd_called = 0;
      return 0;
    }

  ventoy_extra_initrd_add_base();

  if (ventoy_debug)
    {
      grub_printf("========== initrd list ==========\n");
      for (i = 0; i < ventoy_extra_initrd_num; i++)
        grub_printf("%s\n", ventoy_extra_initrd_list[i]);
      grub_printf("=================================\n");
      ventoy_debug_pause();
    }

  grub_dprintf ("linux", "Ventoy preboot injects %d initrd components\n",
                ventoy_extra_initrd_num);
#if defined(__i386__) || defined(__x86_64__)
  grub_cmd_initrd_x86_legacy (NULL, ventoy_extra_initrd_num,
                              ventoy_extra_initrd_list);
#else
  grub_cmd_initrd(NULL, ventoy_extra_initrd_num, ventoy_extra_initrd_list);
#endif

  return 0;
}

int
ventoy_efi_linux_preboot (void)
{
  return ventoy_preboot ();
}

static int ventoy_boot_opt_filter(char *opt)
{
  if (grub_strcmp(opt, "noinitrd") == 0)
    return 1;

  if (grub_strcmp(opt, "vga=current") == 0)
    return 1;

  if (grub_strncmp(opt, "rdinit=", 7) == 0)
    {
      if (grub_strcmp(opt, "rdinit=/vtoy/vtoy") != 0)
        {
          opt[0] = 'v';
          opt[1] = 't';
        }
      return 0;
    }

  if (grub_strncmp(opt, "init=", 5) == 0)
    {
      opt[0] = 'v';
      opt[1] = 't';
      return 0;
    }

  if (grub_strncmp(opt, "dm=", 3) == 0)
    {
      opt[0] = 'D';
      opt[1] = 'M';
      return 0;
    }

  if (ventoy_debug)
    {
      if (grub_strcmp(opt, "quiet") == 0)
        return 1;

      if (grub_strncmp(opt, "loglevel=", 9) == 0)
        return 1;

      if (grub_strcmp(opt, "splash") == 0)
        return 1;
    }

  return 0;
}

static int ventoy_bootopt_hook(int argc, char *argv[])
{
  int i;
  int TmpIdx;
  int count = 0;
  const char *env;
  char c;
  char *newenv;
  char *last, *pos;

  if (ventoy_linux_argc == 0)
    return 0;

  for (TmpIdx = 0; TmpIdx < argc; TmpIdx++)
    {
      if (ventoy_boot_opt_filter(argv[TmpIdx]))
        continue;

      if (grub_strncmp(argv[TmpIdx], "--", 2) == 0)
        break;

      ventoy_linux_args[count++] = grub_strdup(argv[TmpIdx]);
    }

  for (i = 0; i < ventoy_linux_argc; i++)
    {
      ventoy_linux_args[count] = ventoy_linux_args[i + (LINUX_MAX_ARGC / 2)];
      ventoy_linux_args[i + (LINUX_MAX_ARGC / 2)] = NULL;

      if (ventoy_linux_args[count][0] == '@')
        {
          env = grub_env_get(ventoy_linux_args[count] + 1);
          if (env)
            {
              grub_free(ventoy_linux_args[count]);

              newenv = grub_strdup(env);
              last = newenv;

              while (*last)
                {
                  while (*last)
                    {
                      if (*last != ' ' && *last != '\t')
                        break;
                      last++;
                    }

                  if (*last == 0)
                    break;

                  for (pos = last; *pos; pos++)
                    {
                      if (*pos == ' ' || *pos == '\t')
                        {
                          c = *pos;
                          *pos = 0;
                          if (ventoy_boot_opt_filter(last) == 0)
                            ventoy_linux_args[count++] = grub_strdup(last);
                          *pos = c;
                          break;
                        }
                    }

                  if (*pos == 0)
                    {
                      if (ventoy_boot_opt_filter(last) == 0)
                        ventoy_linux_args[count++] = grub_strdup(last);
                      break;
                    }

                  last = pos + 1;
                }
              grub_free(newenv);
            }
          else
            count++;
        }
      else
        count++;
    }

  while (TmpIdx < argc)
    {
      if (ventoy_boot_opt_filter(argv[TmpIdx]))
        {
          TmpIdx++;
          continue;
        }

      ventoy_linux_args[count++] = grub_strdup(argv[TmpIdx]);
      TmpIdx++;
    }

  if (ventoy_debug)
    ventoy_linux_args[count++] = grub_strdup("loglevel=7");

  ventoy_linux_argc = count;

  if (ventoy_debug)
    {
      grub_printf("========== bootoption ==========\n");
      for (i = 0; i < count; i++)
        grub_printf("%s ", ventoy_linux_args[i]);
      grub_printf("\n================================\n");
    }

  return 0;
}

#if defined(__i386__) || defined(__x86_64__)
static grub_err_t
ventoy_cmd_linux_x86_legacy (grub_command_t cmd, int argc, char *argv[])
{
  loaded = 0;
  initrd_use_loadfile2 = false;

  if (ventoy_linux_argc)
    {
      ventoy_bootopt_hook (argc, argv);
      return grub_cmd_linux_x86_legacy (cmd, ventoy_linux_argc,
                                        ventoy_linux_args);
    }

  return grub_cmd_linux_x86_legacy (cmd, argc, argv);
}
#endif

static grub_err_t
grub_cmd_set_boot_opt (grub_command_t cmd __attribute__ ((unused)),
                       int argc, char *argv[])
{
  int i;
  const char *vtdebug;

  for (i = 0; i < argc && ventoy_linux_argc < (LINUX_MAX_ARGC / 2); i++)
    {
      ventoy_linux_args[ventoy_linux_argc + (LINUX_MAX_ARGC / 2)] = grub_strdup(argv[i]);
      ventoy_linux_argc++;
    }

  vtdebug = grub_env_get("vtdebug_flag");
  if (vtdebug && vtdebug[0])
    ventoy_debug = 1;

  if (ventoy_debug)
    grub_printf("ventoy set boot opt %d\n", ventoy_linux_argc);

  return 0;
}

static grub_err_t
grub_cmd_unset_boot_opt (grub_command_t cmd __attribute__ ((unused)),
                         int argc, char *argv[])
{
  int i;

  (void) argc;
  (void) argv;

  for (i = 0; i < LINUX_MAX_ARGC; i++)
    grub_free(ventoy_linux_args[i]);

  ventoy_debug = 0;
  ventoy_linux_argc = 0;
  ventoy_initrd_called = 0;
  grub_memset(ventoy_linux_args, 0, sizeof(char *) * LINUX_MAX_ARGC);
  ventoy_extra_initrd_clear();
  return 0;
}

static grub_err_t
grub_cmd_extra_initrd_append (grub_command_t cmd __attribute__ ((unused)),
                             int argc, char *argv[])
{
  int newclen = 0;
  char *pos = NULL;
  char *end = NULL;
  char buf[256] = {0};

  if (argc != 1)
    return 1;

  for (pos = argv[0]; *pos; pos++)
    {
      if (*pos == '/')
        end = pos;
    }

  if (end)
    {
      newclen = (int) grub_strlen(end + 1);
      if ((110 + newclen) % 4 == 0)
        grub_snprintf(buf, sizeof(buf), "newc:.%s:%s", end + 1, argv[0]);
      else
        grub_snprintf(buf, sizeof(buf), "newc:%s:%s", end + 1, argv[0]);

      ventoy_extra_initrd_add(buf);
    }

  return 0;
}

static grub_err_t
grub_cmd_extra_initrd_reset (grub_command_t cmd __attribute__ ((unused)),
                            int argc, char *argv[])
{
  (void) cmd;
  (void) argc;
  (void) argv;

  ventoy_extra_initrd_clear();
  return 0;
}

static grub_err_t
grub_linux_boot (void)
{
  ventoy_preboot();

#if !defined(__i386__) && !defined(__x86_64__)
  if (finalize_params_linux () != GRUB_ERR_NONE)
    return grub_errno;
#endif

  return grub_arch_efi_linux_boot_image ((grub_addr_t) kernel_addr,
					 kernel_size, linux_args);
}

static grub_err_t
grub_linux_unload (void)
{
  grub_efi_boot_services_t *b = grub_efi_system_table->boot_services;

  grub_dl_unref (my_mod);
  loaded = 0;
  if (initrd_start)
    grub_efi_free_pages ((grub_efi_physical_address_t) initrd_start,
			 GRUB_EFI_BYTES_TO_PAGES (initrd_end - initrd_start));
  initrd_start = initrd_end = 0;
  grub_free (linux_args);
  if (kernel_addr)
    grub_efi_free_pages ((grub_addr_t) kernel_addr,
			 GRUB_EFI_BYTES_TO_PAGES (kernel_size));
#if !defined(__i386__) && !defined(__x86_64__)
  grub_fdt_unload ();
#endif

  if (initrd_lf2_handle != NULL)
    {
      b->uninstall_multiple_protocol_interfaces (initrd_lf2_handle,
                                                 &load_file2_guid,
                                                 &initrd_lf2,
                                                 &device_path_guid,
                                                 &initrd_lf2_device_path,
                                                 NULL);
      initrd_lf2_handle = NULL;
      initrd_use_loadfile2 = false;
    }
  return GRUB_ERR_NONE;
}

#if !defined(__i386__) && !defined(__x86_64__)
/*
 * As per linux/Documentation/arm/Booting
 * ARM initrd needs to be covered by kernel linear mapping,
 * so place it in the first 512MB of DRAM.
 *
 * As per linux/Documentation/arm64/booting.txt
 * ARM64 initrd needs to be contained entirely within a 1GB aligned window
 * of up to 32GB of size that covers the kernel image as well.
 * Since the EFI stub loader will attempt to load the kernel near start of
 * RAM, place the buffer in the first 32GB of RAM.
 */
#ifdef __arm__
#define INITRD_MAX_ADDRESS_OFFSET (512U * 1024 * 1024)
#else /* __aarch64__ */
#define INITRD_MAX_ADDRESS_OFFSET (32ULL * 1024 * 1024 * 1024)
#endif

/*
 * This function returns a pointer to a legally allocated initrd buffer,
 * or NULL if unsuccessful
 */
static void *
allocate_initrd_mem (int initrd_pages)
{
  grub_addr_t max_addr;

  if (grub_efi_get_ram_base (&max_addr) != GRUB_ERR_NONE)
    return NULL;

  max_addr += INITRD_MAX_ADDRESS_OFFSET - 1;

  return grub_efi_allocate_pages_real (max_addr, initrd_pages,
				       GRUB_EFI_ALLOCATE_MAX_ADDRESS,
				       GRUB_EFI_LOADER_DATA);
}
#endif

static grub_efi_status_t __grub_efi_api
grub_efi_initrd_load_file2 (grub_efi_load_file2_t *this,
                            grub_efi_device_path_t *device_path,
                            grub_efi_boolean_t boot_policy,
                            grub_efi_uintn_t *buffer_size,
                            void *buffer)
{
  grub_efi_status_t status = GRUB_EFI_SUCCESS;
  grub_efi_uintn_t initrd_size;

  if (this != &initrd_lf2 || buffer_size == NULL)
    return GRUB_EFI_INVALID_PARAMETER;

  if (device_path->type != GRUB_EFI_END_DEVICE_PATH_TYPE ||
      device_path->subtype != GRUB_EFI_END_ENTIRE_DEVICE_PATH_SUBTYPE)
    return GRUB_EFI_NOT_FOUND;

  if (boot_policy)
    return GRUB_EFI_UNSUPPORTED;

  initrd_size = grub_get_initrd_size (&initrd_ctx);
  if (buffer == NULL || *buffer_size < initrd_size)
    {
      *buffer_size = initrd_size;
      return GRUB_EFI_BUFFER_TOO_SMALL;
    }

  grub_dprintf ("linux", "Providing initrd via EFI_LOAD_FILE2_PROTOCOL\n");

  if (grub_initrd_load (&initrd_ctx, buffer))
    status = GRUB_EFI_DEVICE_ERROR;
  else
    *buffer_size = initrd_size;

  grub_initrd_close (&initrd_ctx);
  return status;
}

static grub_err_t
grub_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
		 int argc, char *argv[])
{
  int __attribute__ ((unused)) initrd_size, initrd_pages;
  void *__attribute__ ((unused)) initrd_mem = NULL;
  grub_efi_boot_services_t *b = grub_efi_system_table->boot_services;
  grub_efi_status_t status;

  if (argc == 0)
    {
      grub_error (GRUB_ERR_BAD_ARGUMENT, N_("filename expected"));
      goto fail;
    }

#if defined(__i386__) || defined(__x86_64__)
  if (!initrd_use_loadfile2)
    return grub_cmd_initrd_x86_legacy (cmd, argc, argv);
#endif

  if (!loaded)
    {
      grub_error (GRUB_ERR_BAD_ARGUMENT,
		  N_("you need to load the kernel first"));
      goto fail;
    }

  if (grub_initrd_init (argc, argv, &initrd_ctx))
    goto fail;

  if (initrd_use_loadfile2)
    {
      if (initrd_lf2_handle == NULL)
        {
          status = b->install_multiple_protocol_interfaces (&initrd_lf2_handle,
                                                            &load_file2_guid,
                                                            &initrd_lf2,
                                                            &device_path_guid,
                                                            &initrd_lf2_device_path,
                                                            NULL);
          if (status == GRUB_EFI_OUT_OF_RESOURCES)
            {
              grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
              goto fail;
            }
          else if (status != GRUB_EFI_SUCCESS)
            {
              grub_error (GRUB_ERR_BAD_ARGUMENT, N_("failed to install protocols"));
              goto fail;
            }
        }
      grub_dprintf ("linux", "Using LoadFile2 initrd loading protocol\n");
      return GRUB_ERR_NONE;
    }

#if !defined(__i386__) && !defined(__x86_64__)
  initrd_size = grub_get_initrd_size (&initrd_ctx);
  grub_dprintf ("linux", "Loading initrd\n");

  initrd_pages = (GRUB_EFI_BYTES_TO_PAGES (initrd_size));
  initrd_mem = allocate_initrd_mem (initrd_pages);

  if (!initrd_mem)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }

  if (grub_initrd_load (&initrd_ctx, initrd_mem))
    {
      grub_efi_free_pages ((grub_addr_t) initrd_mem, initrd_pages);
      goto fail;
    }

  initrd_start = (grub_addr_t) initrd_mem;
  initrd_end = initrd_start + initrd_size;
  grub_dprintf ("linux", "[addr=%p, size=0x%x]\n",
		(void *) initrd_start, initrd_size);
#endif

 fail:
  grub_initrd_close (&initrd_ctx);

  return grub_errno;
}

static grub_err_t
grub_cmd_linux (grub_command_t cmd __attribute__ ((unused)),
		int argc, char *argv[])
{
  grub_file_t file = 0;
  struct linux_arch_kernel_header lh;
  grub_err_t err;

  grub_dl_ref (my_mod);

  if (grub_is_using_legacy_shim_lock_protocol () == true)
    {
#if defined(__i386__) || defined(__x86_64__)
      grub_dprintf ("linux", "using legacy shim_lock protocol, falling back to legacy Linux kernel loader\n");

      err = ventoy_cmd_linux_x86_legacy (cmd, argc, argv);

      if (err == GRUB_ERR_NONE)
	return GRUB_ERR_NONE;
      else
	goto fail;
#else
      grub_dprintf ("linux", "using legacy shim_lock protocol on non-x86, only db verifiable kernels will work\n");
#endif
    }

  if (argc == 0)
    {
      grub_error (GRUB_ERR_BAD_ARGUMENT, N_("filename expected"));
      goto fail;
    }

#if defined(__i386__) || defined(__x86_64__)
  /*
   * Ventoy's x86 UEFI Linux path relies on the legacy loader to pass the
   * generated cpio/initrd through the boot params.  The GRUB 2.14 EFI-stub
   * LoadFile2 path can leave older distro kernels without an initrd.
   */
  return ventoy_cmd_linux_x86_legacy (cmd, argc, argv);
#endif

  file = grub_file_open (argv[0], GRUB_FILE_TYPE_LINUX_KERNEL);
  if (!file)
    goto fail;

  grub_loader_unset();

  kernel_size = grub_file_size (file);

  if (grub_arch_efi_linux_load_image_header (file, &lh) != GRUB_ERR_NONE)
#if !defined(__i386__) && !defined(__x86_64__)
    goto fail;
#else
    goto fallback;

  if (!initrd_use_loadfile2)
    {
      /*
       * This is a EFI stub image but it is too old to implement the LoadFile2
       * based initrd loading scheme, and Linux/x86 does not support the DT
       * based method either. So fall back to the x86-specific loader that
       * enters Linux in EFI mode but without going through its EFI stub.
       */
fallback:
      grub_file_close (file);
      return ventoy_cmd_linux_x86_legacy (cmd, argc, argv);
    }
#endif

  grub_dprintf ("linux", "kernel file size: %lld\n", (long long) kernel_size);
  kernel_addr = grub_efi_allocate_any_pages (GRUB_EFI_BYTES_TO_PAGES (kernel_size));
  grub_dprintf ("linux", "kernel numpages: %lld\n",
		(long long) GRUB_EFI_BYTES_TO_PAGES (kernel_size));
  if (!kernel_addr)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }

  grub_file_seek (file, 0);
  if (grub_file_read (file, kernel_addr, kernel_size)
      < (grub_int64_t) kernel_size)
    {
      if (!grub_errno)
	grub_error (GRUB_ERR_BAD_OS, N_("premature end of file %s"), argv[0]);
      goto fail;
    }

  grub_dprintf ("linux", "kernel @ %p\n", kernel_addr);

  if (ventoy_linux_argc)
    ventoy_bootopt_hook(argc, argv);

  cmdline_size = grub_loader_cmdline_size (ventoy_linux_argc ? ventoy_linux_argc : argc,
                                           ventoy_linux_argc ? ventoy_linux_args : argv) + sizeof (LINUX_IMAGE);
  linux_args = grub_malloc (cmdline_size);
  if (!linux_args)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }
  grub_memcpy (linux_args, LINUX_IMAGE, sizeof (LINUX_IMAGE));
  err = grub_create_loader_cmdline (ventoy_linux_argc ? ventoy_linux_argc : argc,
                                      ventoy_linux_argc ? ventoy_linux_args : argv,
                                      linux_args + sizeof (LINUX_IMAGE) - 1,
                                      cmdline_size,
                                      GRUB_VERIFY_KERNEL_CMDLINE);
  if (err)
    goto fail;

  if (grub_errno == GRUB_ERR_NONE)
    {
      grub_loader_set (grub_linux_boot, grub_linux_unload, 0);
      loaded = 1;
    }

fail:
  if (file)
    grub_file_close (file);

  if (grub_errno != GRUB_ERR_NONE)
    {
      grub_dl_unref (my_mod);
      loaded = 0;
    }

  if (linux_args && !loaded)
    grub_free (linux_args);

  if (kernel_addr && !loaded)
    grub_efi_free_pages ((grub_addr_t) kernel_addr,
			 GRUB_EFI_BYTES_TO_PAGES (kernel_size));

  return grub_errno;
}



static grub_err_t
ventoy_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
                   int argc, char *argv[])
{
  int i;

  if (ventoy_debug)
    grub_printf("ventoy_cmd_initrd %d\n", ventoy_linux_argc);

  if (ventoy_linux_argc == 0)
#if defined(__i386__) || defined(__x86_64__)
    return grub_cmd_initrd_x86_legacy (cmd, argc, argv);
#else
    return grub_cmd_initrd(cmd, argc, argv);
#endif

  ventoy_extra_initrd_add_base();

  for (i = 0; i < argc; i++)
    ventoy_extra_initrd_add(argv[i]);

  ventoy_initrd_called = 1;

  if (ventoy_debug)
    {
      grub_printf("========== initrd list ==========\n");
      for (i = 0; i < ventoy_extra_initrd_num; i++)
        grub_printf("%s\n", ventoy_extra_initrd_list[i]);
      grub_printf("=================================\n");
    }

  grub_dprintf ("linux", "Ventoy initrd command injects %d initrd components\n",
                ventoy_extra_initrd_num);
#if defined(__i386__) || defined(__x86_64__)
  return grub_cmd_initrd_x86_legacy (cmd, ventoy_extra_initrd_num,
                                     ventoy_extra_initrd_list);
#else
  return grub_cmd_initrd(cmd, ventoy_extra_initrd_num, ventoy_extra_initrd_list);
#endif
}

static grub_command_t cmd_linux, cmd_initrd, cmd_linuxefi, cmd_initrdefi;
static grub_command_t cmd_set_bootopt, cmd_unset_bootopt, cmd_extra_initrd_append, cmd_extra_initrd_reset;

GRUB_MOD_INIT (linux)
{
  cmd_linux = grub_register_command ("linux", grub_cmd_linux, 0,
				     N_("Load Linux."));
  cmd_initrd = grub_register_command ("initrd", ventoy_cmd_initrd, 0,
                                      N_("Load initrd."));
  cmd_linuxefi = grub_register_command ("linuxefi", grub_cmd_linux, 0,
                                        N_("Load Linux."));
  cmd_initrdefi = grub_register_command ("initrdefi", ventoy_cmd_initrd, 0,
                                         N_("Load initrd."));
  cmd_set_bootopt = grub_register_command ("vt_set_boot_opt", grub_cmd_set_boot_opt, 0, N_("set ext boot opt"));
  cmd_unset_bootopt = grub_register_command ("vt_unset_boot_opt", grub_cmd_unset_boot_opt, 0, N_("unset ext boot opt"));
  cmd_extra_initrd_append = grub_register_command ("vt_img_extra_initrd_append", grub_cmd_extra_initrd_append, 0, N_(""));
  cmd_extra_initrd_reset = grub_register_command ("vt_img_extra_initrd_reset", grub_cmd_extra_initrd_reset, 0, N_(""));
  ventoy_linux_args = grub_zalloc(sizeof(char *) * LINUX_MAX_ARGC);
  my_mod = mod;
}

GRUB_MOD_FINI (linux)
{
  grub_unregister_command (cmd_linux);
  grub_unregister_command (cmd_initrd);
  grub_unregister_command (cmd_linuxefi);
  grub_unregister_command (cmd_initrdefi);
  grub_unregister_command (cmd_set_bootopt);
  grub_unregister_command (cmd_unset_bootopt);
  grub_unregister_command (cmd_extra_initrd_append);
  grub_unregister_command (cmd_extra_initrd_reset);
  grub_free(ventoy_linux_args);
  ventoy_extra_initrd_clear();
}
