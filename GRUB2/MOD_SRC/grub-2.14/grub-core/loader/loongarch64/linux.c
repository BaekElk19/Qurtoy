/*
 *  GRUB  --  GRand Unified Bootloader
 *  Copyright (C) 2021 Free Software Foundation, Inc.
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

#include <grub/loader.h>
#include <grub/misc.h>
#include <grub/command.h>
#include <grub/i18n.h>
#include <grub/lib/cmdline.h>
#include <grub/linux.h>
#include <grub/cpu/linux.h>
#include <grub/efi/memory.h>
#include <grub/term.h>
#include <grub/env.h>

GRUB_MOD_LICENSE ("GPLv3+");

#define INITRD_MAX_ADDRESS_OFFSET (32ULL * 1024 * 1024 * 1024)

#define GRUB_EFI_LARCH_INITRD_MEDIA_GUID \
  { 0x5568e427, 0x68fc, 0x4f3d,  \
      { 0xac, 0x74, 0xca, 0x55, 0x52, 0x31, 0xcc, 0x68 } \
  }

static struct linux_loongarch64_kernel_params kernel_params;

static grub_addr_t phys_addr;
static grub_dl_t my_mod;
static int loaded;
static int grub_loongarch_linux_type = GRUB_LOONGARCH_LINUX_BAD;
struct efi_initrd *initrd_tbl;

#define LINUX_MAX_ARGC  1024
static int ventoy_debug = 0;
static int ventoy_initrd_called = 0;
static int ventoy_linux_argc = 0;
static char **ventoy_linux_args = NULL;
static int ventoy_extra_initrd_num = 0;
static char *ventoy_extra_initrd_list[256];

static grub_err_t
grub_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
		 int argc, char *argv[]);

extern grub_uint8_t *g_ventoy_cpio_buf;
extern grub_uint32_t g_ventoy_cpio_size;

grub_err_t
grub_loongarch_setup_initrd_params (void)
{
  grub_efi_boot_services_t *b;
  grub_guid_t initrd_media_guid = GRUB_EFI_LARCH_INITRD_MEDIA_GUID;
  grub_efi_status_t status;

  if (!kernel_params.ramdisk_addr || !kernel_params.ramdisk_size)
    {
      grub_error (GRUB_ERR_BAD_ARGUMENT,
		  N_("you need to load the initrd first"));
      return GRUB_ERR_BAD_ARGUMENT;
    }

  /* Set initrd info to system table*/
  b = grub_efi_system_table->boot_services;
  initrd_tbl = grub_efi_allocate_any_pages (GRUB_EFI_BYTES_TO_PAGES (sizeof(struct efi_initrd)));
  if (!initrd_tbl)
    return grub_error (GRUB_ERR_IO, "cannot allocate tbl memory");

  initrd_tbl->base = kernel_params.ramdisk_addr;
  initrd_tbl->size = kernel_params.ramdisk_size;
  status = b->install_configuration_table (&initrd_media_guid, initrd_tbl);
  if (status != GRUB_EFI_SUCCESS)
    {
      grub_error (GRUB_ERR_IO, "failed to install initrd media");
      goto free_tbl;
    }

  return GRUB_ERR_NONE;

free_tbl:
  if (initrd_tbl)
    {
      grub_efi_free_pages ((grub_addr_t) initrd_tbl,
               GRUB_EFI_BYTES_TO_PAGES (sizeof(struct efi_initrd)));
    }

  return GRUB_ERR_IO;
}

void
grub_loongarch_remove_initrd_params (void)
{
  grub_efi_boot_services_t *b;
  grub_guid_t initrd_media_guid = GRUB_EFI_LARCH_INITRD_MEDIA_GUID;

  if (!initrd_tbl)
    return;

  b = grub_efi_system_table->boot_services;
  b->install_configuration_table (&initrd_media_guid, NULL);

  grub_efi_free_pages ((grub_addr_t) initrd_tbl,
		       GRUB_EFI_BYTES_TO_PAGES (sizeof(struct efi_initrd)));

  initrd_tbl = NULL;
}

static void
ventoy_debug_pause (void)
{
  char key;

  if (ventoy_debug == 0)
    return;

  grub_printf ("press Enter to continue ......\n");
  while (1)
    {
      key = grub_getkey ();
      if (key == '\n' || key == '\r')
	break;
    }
}

static void
ventoy_extra_initrd_clear (void)
{
  int i;

  for (i = 0; i < ventoy_extra_initrd_num; i++)
    grub_free (ventoy_extra_initrd_list[i]);

  ventoy_extra_initrd_num = 0;
  grub_memset (ventoy_extra_initrd_list, 0, sizeof (ventoy_extra_initrd_list));
}

static int
ventoy_extra_initrd_add (const char *path)
{
  if (!path || ventoy_extra_initrd_num >= (int) ARRAY_SIZE (ventoy_extra_initrd_list))
    return 0;

  ventoy_extra_initrd_list[ventoy_extra_initrd_num] = grub_strdup (path);
  if (!ventoy_extra_initrd_list[ventoy_extra_initrd_num])
    return 0;

  ventoy_extra_initrd_num++;
  return 1;
}

static void
ventoy_extra_initrd_add_base (void)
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

static int
ventoy_preboot (void)
{
  int i;

  if (ventoy_debug)
    {
      grub_printf ("ventoy_preboot %d %d\n", ventoy_linux_argc, ventoy_initrd_called);
      ventoy_debug_pause ();
    }

  if (ventoy_linux_argc == 0)
    return 0;

  if (ventoy_initrd_called)
    {
      ventoy_initrd_called = 0;
      return 0;
    }

  ventoy_extra_initrd_add_base ();

  if (ventoy_debug)
    {
      grub_printf ("========== initrd list ==========\n");
      for (i = 0; i < ventoy_extra_initrd_num; i++)
	grub_printf ("%s\n", ventoy_extra_initrd_list[i]);
      grub_printf ("=================================\n");
      ventoy_debug_pause ();
    }

  grub_dprintf ("linux", "Ventoy preboot injects %d initrd components\n",
		ventoy_extra_initrd_num);
  grub_cmd_initrd (NULL, ventoy_extra_initrd_num, ventoy_extra_initrd_list);

  return 0;
}

static int
ventoy_boot_opt_filter (char *opt)
{
  if (grub_strcmp (opt, "noinitrd") == 0)
    return 1;

  if (grub_strcmp (opt, "vga=current") == 0)
    return 1;

  if (grub_strncmp (opt, "rdinit=", 7) == 0)
    {
      if (grub_strcmp (opt, "rdinit=/vtoy/vtoy") != 0)
	{
	  opt[0] = 'v';
	  opt[1] = 't';
	}
      return 0;
    }

  if (grub_strncmp (opt, "init=", 5) == 0)
    {
      opt[0] = 'v';
      opt[1] = 't';
      return 0;
    }

  if (grub_strncmp (opt, "dm=", 3) == 0)
    {
      opt[0] = 'D';
      opt[1] = 'M';
      return 0;
    }

  if (ventoy_debug)
    {
      if (grub_strcmp (opt, "quiet") == 0)
	return 1;

      if (grub_strncmp (opt, "loglevel=", 9) == 0)
	return 1;

      if (grub_strcmp (opt, "splash") == 0)
	return 1;
    }

  return 0;
}

static int
ventoy_bootopt_hook (int argc, char *argv[])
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
      if (ventoy_boot_opt_filter (argv[TmpIdx]))
	continue;

      if (grub_strncmp (argv[TmpIdx], "--", 2) == 0)
	break;

      ventoy_linux_args[count++] = grub_strdup (argv[TmpIdx]);
    }

  for (i = 0; i < ventoy_linux_argc; i++)
    {
      ventoy_linux_args[count] = ventoy_linux_args[i + (LINUX_MAX_ARGC / 2)];
      ventoy_linux_args[i + (LINUX_MAX_ARGC / 2)] = NULL;

      if (ventoy_linux_args[count][0] == '@')
	{
	  env = grub_env_get (ventoy_linux_args[count] + 1);
	  if (env)
	    {
	      grub_free (ventoy_linux_args[count]);

	      newenv = grub_strdup (env);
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
			  if (ventoy_boot_opt_filter (last) == 0)
			    ventoy_linux_args[count++] = grub_strdup (last);
			  *pos = c;
			  break;
			}
		    }

		  if (*pos == 0)
		    {
		      if (ventoy_boot_opt_filter (last) == 0)
			ventoy_linux_args[count++] = grub_strdup (last);
		      break;
		    }

		  last = pos + 1;
		}
	      grub_free (newenv);
	    }
	  else
	    count++;
	}
      else
	count++;
    }

  while (TmpIdx < argc)
    {
      if (ventoy_boot_opt_filter (argv[TmpIdx]))
	{
	  TmpIdx++;
	  continue;
	}

      ventoy_linux_args[count++] = grub_strdup (argv[TmpIdx]);
      TmpIdx++;
    }

  if (ventoy_debug)
    ventoy_linux_args[count++] = grub_strdup ("loglevel=7");

  ventoy_linux_argc = count;

  if (ventoy_debug)
    {
      grub_printf ("========== bootoption ==========\n");
      for (i = 0; i < count; i++)
	grub_printf ("%s ", ventoy_linux_args[i]);
      grub_printf ("\n================================\n");
    }

  return 0;
}

static grub_err_t
grub_cmd_set_boot_opt (grub_command_t cmd __attribute__ ((unused)),
		       int argc, char *argv[])
{
  int i;
  const char *vtdebug;

  for (i = 0; i < argc && ventoy_linux_argc < (LINUX_MAX_ARGC / 2); i++)
    {
      ventoy_linux_args[ventoy_linux_argc + (LINUX_MAX_ARGC / 2)] = grub_strdup (argv[i]);
      ventoy_linux_argc++;
    }

  vtdebug = grub_env_get ("vtdebug_flag");
  if (vtdebug && vtdebug[0])
    ventoy_debug = 1;

  if (ventoy_debug)
    grub_printf ("ventoy set boot opt %d\n", ventoy_linux_argc);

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
    grub_free (ventoy_linux_args[i]);

  ventoy_debug = 0;
  ventoy_linux_argc = 0;
  ventoy_initrd_called = 0;
  grub_memset (ventoy_linux_args, 0, sizeof (char *) * LINUX_MAX_ARGC);
  ventoy_extra_initrd_clear ();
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
      newclen = (int) grub_strlen (end + 1);
      if ((110 + newclen) % 4 == 0)
	grub_snprintf (buf, sizeof (buf), "newc:.%s:%s", end + 1, argv[0]);
      else
	grub_snprintf (buf, sizeof (buf), "newc:%s:%s", end + 1, argv[0]);

      ventoy_extra_initrd_add (buf);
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

  ventoy_extra_initrd_clear ();
  return 0;
}

static grub_err_t
grub_linux_boot (void)
{
  ventoy_preboot ();

  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI) {
      if (finalize_efi_params_linux (&kernel_params) != GRUB_ERR_NONE)
        return grub_errno;
      return (grub_arch_efi_linux_boot_image((grub_addr_t) kernel_params.kernel_addr,
					     kernel_params.kernel_size,
					     kernel_params.linux_args));
  }
  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_ELF) {
      return grub_linux_loongarch_elf_linux_boot_image (&kernel_params);
  }

  return GRUB_ERR_NONE;
}

static grub_err_t
grub_linux_unload (void)
{

  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI) {
      if (kernel_params.ramdisk_addr)
	grub_efi_free_pages ((grub_efi_physical_address_t) kernel_params.ramdisk_addr,
			     GRUB_EFI_BYTES_TO_PAGES (kernel_params.ramdisk_size));
      kernel_params.ramdisk_size = 0;

      if (kernel_params.kernel_addr)
	grub_efi_free_pages ((grub_addr_t) kernel_params.kernel_addr,
			     GRUB_EFI_BYTES_TO_PAGES (kernel_params.kernel_size));
      kernel_params.kernel_addr = 0;
  }

  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_ELF) {
      grub_linux_loongarch_elf_relocator_unload ();
  }

  grub_free (kernel_params.linux_args);
  grub_memset (&kernel_params, 0, sizeof (kernel_params));
  grub_dl_unref (my_mod);
  loaded = 0;
  grub_loongarch_linux_type = GRUB_LOONGARCH_LINUX_BAD;

  return GRUB_ERR_NONE;
}

grub_err_t
grub_linux_loongarch_elf_load_kernel (grub_elf_t elf, const char *filename)
{
  Elf64_Addr base;
  grub_err_t err;
  grub_uint8_t *playground;
  grub_uint64_t addr;
  int flag;

  /* Linux's entry point incorrectly contains a virtual address.  */
  kernel_params.kernel_addr = elf->ehdr.ehdr64.e_entry;
  kernel_params.kernel_size = grub_elf64_size (elf, &base, 0);

  if (kernel_params.kernel_size == 0)
    return grub_errno;

  phys_addr = base;
  kernel_params.kernel_size = ALIGN_UP (base + kernel_params.kernel_size - base, 8);

  asm volatile ("csrrd %0, 0x181" : "=r" (addr));
  if (addr & 0x1) {
    flag = GRUB_ELF_LOAD_FLAGS_NONE;
  } else {
    flag = GRUB_ELF_LOAD_FLAGS_30BITS;
    base &= ~ELF64_LOADMASK;
    kernel_params.kernel_addr &= ~ELF64_LOADMASK;
  }

  playground = grub_linux_loongarch_alloc_virtual_mem_addr (phys_addr,
							    kernel_params.kernel_size,
							    &err);
  if (playground == NULL)
    return err;

  /* Now load the segments into the area we claimed.  */
  return grub_elf64_load (elf, filename, playground - base,
			  flag, 0, 0);
}

static grub_err_t
grub_cmd_linux (grub_command_t cmd __attribute__ ((unused)),
		int argc, char *argv[])
{
  grub_file_t file = 0;
  struct linux_loongarch64_kernel_header lh;
  struct boot_params_interface *boot_params = NULL;
  grub_elf_t elf = NULL;
  grub_err_t err;
  grub_size_t cmdline_size;
  int i;

  grub_dl_ref (my_mod);

  /* Release the previously used memory.  */
  grub_loader_unset ();

  if (argc == 0)
    {
      grub_error (GRUB_ERR_BAD_ARGUMENT, N_("filename expected"));
      goto fail;
    }

  if (ventoy_linux_argc)
    {
      ventoy_bootopt_hook (argc, argv);
      argc = ventoy_linux_argc;
      argv = ventoy_linux_args;
    }

  file = grub_file_open (argv[0], GRUB_FILE_TYPE_LINUX_KERNEL);
  if (!file)
    goto fail;

  kernel_params.kernel_size = grub_file_size (file);
  grub_dprintf ("linux", "kernel file size: %" PRIuGRUB_SIZE "\n",
		kernel_params.kernel_size);

  if (grub_file_read (file, &lh, sizeof (lh)) < (long) sizeof (lh))
    return grub_errno;

  if (grub_arch_efi_linux_check_image (&lh) == GRUB_ERR_NONE) {
    grub_loongarch_linux_type = GRUB_LOONGARCH_LINUX_EFI;
  }

  if (grub_loongarch_linux_type != GRUB_LOONGARCH_LINUX_EFI) {
    elf = grub_elf_file (file, argv[0]);
    if (elf != NULL)
    {
      /* linux kernel type is ELF */
      grub_loongarch_linux_type = GRUB_LOONGARCH_LINUX_ELF;
      if (elf->ehdr.ehdr64.e_type != ET_EXEC)
	{
	  grub_error (GRUB_ERR_UNKNOWN_OS,
		      N_("this ELF file is not of the right type"));
	  goto fail;
	}
      if (elf->ehdr.ehdr64.e_machine != EM_LOONGARCH)
	{
	  grub_error (GRUB_ERR_BAD_OS, "invalid magic number");
	  goto fail;
	}

      if (grub_elf_is_elf64 (elf))
	{
	  err = grub_linux_loongarch_elf_load_kernel (elf, argv[0]);
	  if (err)
	    goto fail;
	} else {
	    grub_error (GRUB_ERR_BAD_OS, N_("invalid arch-dependent ELF magic"));
	    goto fail;
	}
      grub_dprintf ("linux", "kernel @ %p\n", (void*) elf->ehdr.ehdr64.e_entry);
    }
  } else {
      if (grub_file_seek (file, 0) == (grub_off_t) -1)
	goto fail;

      if (grub_file_read (file, &lh, sizeof (lh)) < (grub_ssize_t) sizeof (lh))
	{
	  if (!grub_errno)
	    grub_error (GRUB_ERR_BAD_OS, N_("premature end of file %s"),
			argv[0]);
	  goto fail;
	}

      if (grub_arch_efi_linux_check_image (&lh) != GRUB_ERR_NONE)
	{
	  goto fail;
	}
      /* linux kernel type is EFI */
      grub_loongarch_linux_type = GRUB_LOONGARCH_LINUX_EFI;
      kernel_params.kernel_addr = (grub_addr_t) grub_efi_allocate_any_pages (
				GRUB_EFI_BYTES_TO_PAGES (kernel_params.kernel_size));
      grub_dprintf ("linux", "kernel numpages: %" PRIuGRUB_SIZE "\n",
		    GRUB_EFI_BYTES_TO_PAGES (kernel_params.kernel_size));
      if (!kernel_params.kernel_addr)
	{
	  grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
	  goto fail;
	}

      grub_file_seek (file, 0);
      if (grub_file_read (file, (void*) kernel_params.kernel_addr, kernel_params.kernel_size)
	  < (grub_int64_t) kernel_params.kernel_size)
	{
	  if (!grub_errno)
	    grub_error (GRUB_ERR_BAD_OS, N_("premature end of file %s"), argv[0]);
	  goto fail;
	}

      grub_dprintf ("linux", "kernel @ %p\n", (void*) kernel_params.kernel_addr);
    }

  cmdline_size = grub_loader_cmdline_size (argc, argv) + sizeof (LINUX_IMAGE)
                 + sizeof (GRUB_INITRD_STRING);
  kernel_params.ramdisk_args_len = grub_loader_cmdline_size (argc, argv)
                                   + sizeof (LINUX_IMAGE);
  kernel_params.linux_argc = argc;
  kernel_params.linux_args = grub_malloc (cmdline_size);
  if (!kernel_params.linux_args)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }

  grub_memcpy (kernel_params.linux_args, LINUX_IMAGE, sizeof (LINUX_IMAGE));

  /* PE load options always use a single command line, even on BPI firmware. */
  if (grub_loongarch_linux_type != GRUB_LOONGARCH_LINUX_ELF ||
      !grub_linux_loongarch_elf_get_boot_params (&boot_params))
    {
      err = grub_create_loader_cmdline (argc, argv,
					(char*) ((grub_addr_t) kernel_params.linux_args + sizeof (LINUX_IMAGE) - 1),
					kernel_params.ramdisk_args_len,
					GRUB_VERIFY_KERNEL_CMDLINE);
      if (err)
	goto fail;
    } else {
      /* save args from linux cmdline */
      char *p = kernel_params.linux_args;

      p += sizeof (LINUX_IMAGE) - 1;
      for (i=0; i < argc; i++)
	{
	  grub_memcpy (p, argv[i], grub_strlen(argv[i]) + 1);
	  p += grub_strlen(argv[i]) + 1;
	}
  }

  if (grub_errno == GRUB_ERR_NONE)
    {
      grub_loader_set (grub_linux_boot, grub_linux_unload, 0);
      loaded = 1;
    }

fail:
  if (elf != NULL) {
      /* grub_elf_close will call grub_file_close() */
      grub_elf_close (elf);
  } else {
      if (file)
	grub_file_close (file);
  }

  if (grub_errno != GRUB_ERR_NONE)
    {
      grub_dl_unref (my_mod);
      loaded = 0;
    }

  if (kernel_params.linux_args && !loaded)
    {
      grub_free (kernel_params.linux_args);
      kernel_params.linux_args = NULL;
    }

  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI) {
      if (kernel_params.kernel_addr && !loaded)
	grub_efi_free_pages ((grub_addr_t) kernel_params.kernel_addr,
			     GRUB_EFI_BYTES_TO_PAGES (kernel_params.kernel_size));
  }

  return grub_errno;
}

static grub_err_t
grub_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
		 int argc, char *argv[])
{
  struct grub_linux_initrd_context initrd_ctx = { 0, 0, 0 };
  grub_size_t initrd_size;
  void *initrd_mem = NULL;
  grub_err_t err;

  if (argc == 0)
    {
      return grub_error (GRUB_ERR_BAD_ARGUMENT, N_("filename expected"));
      goto fail;
    }

  if (!loaded)
    {
      return grub_error (GRUB_ERR_BAD_ARGUMENT, N_("you need to load the kernel first"));
      goto fail;
    }

  if (grub_initrd_init (argc, argv, &initrd_ctx))
    goto fail;

  initrd_size = grub_get_initrd_size (&initrd_ctx);
  grub_dprintf ("linux", "Loading initrd\n");

  /* The PE loader owns EFI pages. Only ELF loading creates a relocator. */
  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI)
    initrd_mem = grub_efi_allocate_any_pages (GRUB_EFI_BYTES_TO_PAGES (initrd_size));
  else
    {
      initrd_mem = grub_linux_loongarch_alloc_initrd_mem_align (initrd_size, 0x10000, &err);
      if (err)
        goto fail;
    }

  if (!initrd_mem)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }

  if (grub_initrd_load (&initrd_ctx, initrd_mem))
    {
      if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI)
        grub_efi_free_pages ((grub_addr_t) initrd_mem, GRUB_EFI_BYTES_TO_PAGES (initrd_size));
      goto fail;
    }

  if (grub_loongarch_linux_type == GRUB_LOONGARCH_LINUX_EFI && kernel_params.ramdisk_addr)
    grub_efi_free_pages (kernel_params.ramdisk_addr,
                         GRUB_EFI_BYTES_TO_PAGES (kernel_params.ramdisk_size));

  /* save ramdisk addr and size */
  kernel_params.ramdisk_addr = (grub_addr_t) initrd_mem;
  kernel_params.ramdisk_size = initrd_size;
  grub_dprintf ("linux", "ramdisk [addr=%p, size=0x%lx]\n",
                 (void *) initrd_mem, initrd_size);
fail:
  grub_initrd_close (&initrd_ctx);

  return grub_errno;
}

static grub_err_t
ventoy_cmd_initrd (grub_command_t cmd __attribute__ ((unused)),
		   int argc, char *argv[])
{
  int i;

  if (ventoy_debug)
    grub_printf ("ventoy_cmd_initrd %d\n", ventoy_linux_argc);

  if (ventoy_linux_argc == 0)
    return grub_cmd_initrd (cmd, argc, argv);

  ventoy_extra_initrd_add_base ();

  for (i = 0; i < argc; i++)
    ventoy_extra_initrd_add (argv[i]);

  ventoy_initrd_called = 1;

  if (ventoy_debug)
    {
      grub_printf ("========== initrd list ==========\n");
      for (i = 0; i < ventoy_extra_initrd_num; i++)
	grub_printf ("%s\n", ventoy_extra_initrd_list[i]);
      grub_printf ("=================================\n");
    }

  grub_dprintf ("linux", "Ventoy initrd command injects %d initrd components\n",
		ventoy_extra_initrd_num);
  return grub_cmd_initrd (cmd, ventoy_extra_initrd_num, ventoy_extra_initrd_list);
}

static grub_command_t cmd_linux, cmd_initrd;
static grub_command_t cmd_set_bootopt, cmd_unset_bootopt;
static grub_command_t cmd_extra_initrd_append, cmd_extra_initrd_reset;

GRUB_MOD_INIT(linux)
{
  cmd_linux = grub_register_command ("linux", grub_cmd_linux,
				     N_("FILE [ARGS...]"), N_("Load Linux."));
  cmd_initrd = grub_register_command ("initrd", ventoy_cmd_initrd,
				      N_("FILE"), N_("Load initrd."));
  cmd_set_bootopt = grub_register_command ("vt_set_boot_opt",
					   grub_cmd_set_boot_opt, 0,
					   N_("set ext boot opt"));
  cmd_unset_bootopt = grub_register_command ("vt_unset_boot_opt",
					     grub_cmd_unset_boot_opt, 0,
					     N_("unset ext boot opt"));
  cmd_extra_initrd_append = grub_register_command ("vt_img_extra_initrd_append",
						   grub_cmd_extra_initrd_append,
						   0, N_(""));
  cmd_extra_initrd_reset = grub_register_command ("vt_img_extra_initrd_reset",
						  grub_cmd_extra_initrd_reset,
						  0, N_(""));
  ventoy_linux_args = grub_zalloc (sizeof (char *) * LINUX_MAX_ARGC);
  my_mod = mod;
}

GRUB_MOD_FINI(linux)
{
  grub_unregister_command (cmd_linux);
  grub_unregister_command (cmd_initrd);
  grub_unregister_command (cmd_set_bootopt);
  grub_unregister_command (cmd_unset_bootopt);
  grub_unregister_command (cmd_extra_initrd_append);
  grub_unregister_command (cmd_extra_initrd_reset);
  grub_free (ventoy_linux_args);
  ventoy_extra_initrd_clear ();
}
