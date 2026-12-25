#!/usr/bin/env python3
"""Exercise LoongArch allocation failure and firmware boot parameter selection."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1] /
                    'GRUB2/MOD_SRC/grub-2.14/grub-core/loader/loongarch64/linux-elf.c')
args = parser.parse_args()
source = args.source.read_text()
body = source[source.index('void*\ngrub_linux_loongarch_alloc_virtual_mem_align'):
              source.index('static grub_uint8_t\ngrub_kernel_update_checksum')]
body += source[source.index('\ngrub_linux_loongarch_elf_make_argv'):
               source.index('\ngrub_err_t\ngrub_linux_loongarch_elf_linux_boot_image')]
body = body.replace('\ngrub_linux_loongarch_elf_make_argv', '\n' +
                    ('grub_err_t' if 'static grub_err_t\ngrub_linux_loongarch_elf_make_argv' in source
                     else 'void') + '\ngrub_linux_loongarch_elf_make_argv', 1)
prefix = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t grub_addr_t, grub_size_t, grub_uint64_t;
typedef unsigned grub_err_t, grub_guid_t;
typedef struct { unsigned vendor_guid; void *vendor_table; } grub_efi_configuration_table_t;
struct boot_params_interface { char signature[8]; };
struct linux_loongarch64_kernel_params {
  int linux_argc;
  char *linux_args;
  grub_addr_t linux_argv, ramdisk_addr, ramdisk_size;
};
static struct {
  grub_efi_configuration_table_t *configuration_table;
  unsigned num_table_entries;
} st, *grub_efi_system_table = &st;
typedef void *grub_relocator_chunk_t;
static void *relocator;
static unsigned calls, fail_count, grub_errno;
static unsigned char payload[128] __attribute__((aligned(8)));
#define GRUB_RELOCATOR_PREFERENCE_LOW 1
#define GRUB_RELOCATOR_PREFERENCE_HIGH 2
#define GRUB_ERR_NONE 0
#define GRUB_ERR_OUT_OF_MEMORY 9
#define GRUB_EFI_LOONGSON_BPI_TABLE_GUID 7
#define N_(s) (s)
#define ALIGN_UP(n, a) (((n) + (a) - 1) & ~((a)-1))
#define GRUB_RD_START_STRING "rd_start=0x0000000000000000"
#define GRUB_RD_SIZE_STRING "rd_size=0x0000000000000000"
#define GRUB_INITRD_STRING "initrd=0x0000000000000000,0x0000000000000000"
#define grub_memcmp memcmp
#define grub_strncmp strncmp
#define grub_memcpy memcpy
#define grub_free free
#define grub_strlen strlen
#define grub_snprintf snprintf
#define grub_error(e, ...) (e)
static grub_err_t grub_relocator_alloc_chunk_align(void *rel, void **out, uint64_t min,
    uint64_t max, uint64_t size, uint64_t align, int pref, int avoid) {
  (void)rel; (void)size; (void)align; (void)pref; (void)avoid;
  assert(min <= max && max <= UINT32_MAX);
  *out = NULL;
  if (++calls <= fail_count)
    return grub_errno = GRUB_ERR_OUT_OF_MEMORY;
  *out = payload;
  return GRUB_ERR_NONE;
}
static void *get_virtual_current_address(void *chunk) {
  assert(chunk == payload);
  return chunk;
}
'''
main = r'''
int main(int argc, char **argv) {
  grub_err_t err = GRUB_ERR_NONE;
  const char *test = argv[1];
  assert(argc == 2);
  if (strcmp(test, "bpi") == 0) {
    struct boot_params_interface good = {"BPI0100"}, bad = {"OTHER"};
    grub_efi_configuration_table_t tables[] = {{7, NULL}, {7, &bad}, {7, &good}};
    struct boot_params_interface *found = &good;
    st.configuration_table = tables;
    st.num_table_entries = 2;
    assert(!grub_linux_loongarch_elf_get_boot_params(&found) && !found);
    st.num_table_entries = 3;
    assert(grub_linux_loongarch_elf_get_boot_params(&found) && found == &good);
  } else if (strcmp(test, "argv") == 0) {
    struct linux_loongarch64_kernel_params kernel = {
      .linux_argc = 1, .linux_args = strdup("root=test")
    };
    fail_count = 1;
    grub_linux_loongarch_elf_make_argv(&kernel);
    assert(calls == 1 && !kernel.linux_argv && !strcmp(kernel.linux_args, "root=test"));
    grub_linux_loongarch_elf_make_argv(&kernel);
    uint64_t *linux_argv = (uint64_t *)kernel.linux_argv;
    assert(calls == 2 && !strcmp((char *)linux_argv[0], "root=test") && !linux_argv[1]);
    free(kernel.linux_args);
  } else if (strcmp(test, "all-banks") == 0) {
    fail_count = 2;
    assert(!grub_linux_loongarch_alloc_initrd_mem_align(8192, 65536, &err));
    assert(calls == 2 && err == GRUB_ERR_OUT_OF_MEMORY);
  } else if (strcmp(test, "fallback") == 0) {
    fail_count = 1;
    assert(grub_linux_loongarch_alloc_initrd_mem_align(8192, 65536, &err) == payload);
    assert(calls == 2 && !err && !grub_errno);
  } else if (strcmp(test, "oversized") == 0) {
    fail_count = 2;
    assert(!grub_linux_loongarch_alloc_initrd_mem_align(0x10000001, 65536, &err));
    assert(calls == 1 && err == GRUB_ERR_OUT_OF_MEMORY);
    assert(!grub_linux_loongarch_alloc_initrd_mem_align(0xf0000001, 65536, &err));
    assert(calls == 1 && err == GRUB_ERR_OUT_OF_MEMORY);
  } else {
    assert(!"invalid test");
  }
  printf("PASS LoongArch %s\n", test);
}
'''
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / 'loongarch-loader'
    subprocess.run([os.environ.get('CC', 'gcc'), '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-no-pie', '-x', 'c', '-', '-o', binary],
                   input=prefix + body + main, text=True, check=True)
    results = [subprocess.run([binary, case]).returncode for case in
               ('bpi', 'argv', 'all-banks', 'fallback', 'oversized')]
    raise SystemExit(any(results))
