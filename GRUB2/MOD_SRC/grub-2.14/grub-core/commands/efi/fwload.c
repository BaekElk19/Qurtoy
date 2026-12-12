/*
 *  GRUB  --  GRand Unified Bootloader
 *  Copyright (C) 2022  Free Software Foundation, Inc.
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

#include <grub/dl.h>
#include <grub/efi/api.h>
#include <grub/efi/efi.h>
#include <grub/err.h>
#include <grub/extcmd.h>
#include <grub/file.h>
#include <grub/i18n.h>
#include <grub/misc.h>
#include <grub/mm.h>
#include <grub/types.h>

GRUB_MOD_LICENSE ("GPLv3+");

static grub_efi_status_t
grub_efi_connect_all (void)
{
  grub_efi_status_t status;
  grub_efi_uintn_t handle_count;
  grub_efi_handle_t *handle_buffer;
  grub_efi_uintn_t index;
  grub_efi_boot_services_t *b;

  grub_dprintf ("efi", "Connecting ...\n");
  b = grub_efi_system_table->boot_services;
  status = b->locate_handle_buffer (GRUB_EFI_ALL_HANDLES, NULL, NULL,
                                    &handle_count, &handle_buffer);
  if (status != GRUB_EFI_SUCCESS)
    return status;

  for (index = 0; index < handle_count; index++)
    b->connect_controller (handle_buffer[index], NULL, NULL, 1);

  if (handle_buffer)
    b->free_pool (handle_buffer);

  return GRUB_EFI_SUCCESS;
}

static grub_err_t
grub_efi_load_driver (grub_size_t size, void *boot_image, int connect)
{
  grub_efi_status_t status;
  grub_efi_handle_t driver_handle = NULL;

  status = grub_efi_load_image (0, grub_efi_image_handle, NULL, boot_image,
                                size, &driver_handle);
  if (status != GRUB_EFI_SUCCESS)
    {
      if (status == GRUB_EFI_OUT_OF_RESOURCES)
        grub_error (GRUB_ERR_OUT_OF_MEMORY, "out of resources");
      else
        grub_error (GRUB_ERR_BAD_OS, "cannot load image");
      goto fail;
    }

  if (! grub_efi_get_loaded_image (driver_handle))
    {
      grub_error (GRUB_ERR_BAD_OS, "no loaded image available");
      goto fail;
    }

  grub_dprintf ("efi", "StartImage: %p\n", boot_image);
  status = grub_efi_start_image (driver_handle, NULL, NULL);
  if (status != GRUB_EFI_SUCCESS)
    {
      grub_error (GRUB_ERR_BAD_OS, "StartImage failed");
      goto fail;
    }

  if (connect)
    {
      status = grub_efi_connect_all ();
      if (status != GRUB_EFI_SUCCESS)
        {
          grub_error (GRUB_ERR_BAD_OS, "cannot connect controllers");
          goto fail;
        }
    }

  grub_dprintf ("efi", "Driver installed\n");
  return GRUB_ERR_NONE;

 fail:
  if (driver_handle)
    grub_efi_unload_image (driver_handle);
  return grub_errno;
}

static const struct grub_arg_option options_fwload[] =
{
  {"nc", 'n', 0, N_("Loads the driver, but does not connect the driver."), 0, 0},
  {0, 0, 0, 0, 0, 0}
};

static grub_err_t
grub_cmd_fwload (grub_extcmd_context_t ctxt, int argc, char **args)
{
  struct grub_arg_list *state = ctxt->state;
  int connect = 1;
  grub_file_t file = 0;
  grub_efi_boot_services_t *b;
  grub_efi_status_t status;
  grub_efi_uintn_t pages = 0;
  grub_ssize_t size;
  grub_efi_physical_address_t address = 0;
  void *boot_image = 0;

  b = grub_efi_system_table->boot_services;
  if (argc != 1)
    return grub_error (GRUB_ERR_BAD_ARGUMENT, N_("filename expected"));

  file = grub_file_open (args[0], GRUB_FILE_TYPE_EFI_CHAINLOADED_IMAGE);
  if (! file)
    goto fail;

  size = grub_file_size (file);
  if (!size)
    {
      grub_error (GRUB_ERR_BAD_OS, N_("premature end of file %s"), args[0]);
      goto fail;
    }

  pages = GRUB_EFI_BYTES_TO_PAGES (size);
  status = b->allocate_pages (GRUB_EFI_ALLOCATE_ANY_PAGES,
                              GRUB_EFI_LOADER_CODE, pages, &address);
  if (status != GRUB_EFI_SUCCESS)
    {
      grub_error (GRUB_ERR_OUT_OF_MEMORY, N_("out of memory"));
      goto fail;
    }

  boot_image = (void *) ((grub_addr_t) address);
  if (grub_file_read (file, boot_image, size) != size)
    {
      if (grub_errno == GRUB_ERR_NONE)
        grub_error (GRUB_ERR_BAD_OS, N_("premature end of file %s"), args[0]);
      goto fail;
    }

  grub_file_close (file);
  file = 0;

  if (state[0].set)
    connect = 0;

  if (grub_efi_load_driver (size, boot_image, connect))
    goto fail;

  b->free_pages (address, pages);
  return GRUB_ERR_NONE;

 fail:
  if (file)
    grub_file_close (file);
  if (address)
    b->free_pages (address, pages);
  return grub_errno;
}

static grub_err_t
grub_cmd_fwconnect (grub_extcmd_context_t ctxt __attribute__ ((unused)),
                    int argc __attribute__ ((unused)),
                    char **args __attribute__ ((unused)))
{
  grub_efi_connect_all ();
  return GRUB_ERR_NONE;
}

static grub_extcmd_t cmd_fwload, cmd_fwconnect;

GRUB_MOD_INIT(fwload)
{
  cmd_fwload = grub_register_extcmd ("fwload", grub_cmd_fwload, 0, N_("FILE"),
                                     N_("Install UEFI driver."), options_fwload);
  cmd_fwconnect = grub_register_extcmd ("fwconnect", grub_cmd_fwconnect, 0,
                                        NULL, N_("Connect drivers."), 0);
}

GRUB_MOD_FINI(fwload)
{
  grub_unregister_extcmd (cmd_fwload);
  grub_unregister_extcmd (cmd_fwconnect);
}
