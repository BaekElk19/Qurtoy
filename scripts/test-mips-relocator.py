#!/usr/bin/env python3
"""Compile the product EFI relocator with mock boot services, including a MIPS run."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1]/"GRUB2/MOD_SRC/grub-2.14/grub-core/lib/efi/relocator.c"
product = src.read_text()
code = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#ifdef TEST_TAGS
#ifndef __mips__
#define __mips__ 1
#define _MIPS_SIM 3
#define _ABI64 3
#endif
#endif
#define grub_malloc malloc
#define grub_free free
#define grub_dprintf(...) ((void)0)
#define grub_printf printf
typedef uint64_t grub_uint64_t, grub_efi_uintn_t, grub_efi_physical_address_t;
typedef uint64_t grub_addr_t, grub_size_t, grub_efi_status_t;
typedef uint32_t grub_efi_uint32_t;
typedef struct {uint64_t physical_start, num_pages; int type;} grub_efi_memory_descriptor_t;
struct grub_relocator_mmap_event {int type; uint64_t pos;};
enum {REG_FIRMWARE_START, REG_FIRMWARE_END, GRUB_EFI_CONVENTIONAL_MEMORY=7,
      GRUB_EFI_ALLOCATE_ADDRESS=2, GRUB_EFI_LOADER_DATA=3, GRUB_EFI_SUCCESS=0};
static uint64_t allocated, released;
static int fail, partial, grub_efi_is_finished;
static uint64_t alloc(int kind, int type, uint64_t pages, uint64_t *addr) {
    assert(kind==2 && type==3 && pages==8);
    allocated=*addr;
    return fail ? 8+fail : 0;
}
static void release(uint64_t addr, uint64_t pages) {
    assert(pages==8);
    released=addr;
}
typedef struct {
    uint64_t (*allocate_pages)(int,int,uint64_t,uint64_t*);
    void (*free_pages)(uint64_t,uint64_t);
} grub_efi_boot_services_t;
static grub_efi_boot_services_t bs={alloc,release};
static struct {grub_efi_boot_services_t *boot_services;} st={&bs}, *grub_efi_system_table=&st;
#define TAG 0x9800000000000000ULL
static grub_efi_memory_descriptor_t map[] = {
    {0x04000000,16384,7},{0xff000000,16384,7},{0x100000000ULL,64,7},
    {0x01000000,128,0},{0x9000000000100000ULL,1024,7},{0x0,0,7}
};
static int grub_efi_get_memory_map(uint64_t *bytes,grub_efi_memory_descriptor_t *buf,
                                   uint64_t *key,uint64_t *step,uint32_t *version) {
    (void)key; (void)version;
    *step=sizeof(map[0]);
    if (buf) {
        assert(*bytes>=sizeof(map));
        if(partial) return 0;
        memcpy(buf,map,sizeof(map));
    }
    *bytes=sizeof(map);
    return !!buf;
}
''' + product[product.index('#define NEXT_MEMORY_DESCRIPTOR'):] + r'''
int main(int argc, char **argv) {
    const uint64_t tag=argc>1 ? TAG : 0;
    struct grub_relocator_mmap_event ev[64]={0};
    (void)argv;
    for (unsigned i=0;i<4;i++) map[i].physical_start |= tag;
    if (!tag) map[5]=(grub_efi_memory_descriptor_t){TAG|0x04000000,16384,7};
    assert(grub_relocator_firmware_get_max_events()>=12);
    unsigned count=grub_relocator_firmware_fill_events(ev);
    assert(count==4 && ev[0].pos==0x04000000 && ev[1].pos==0x08000000);
    assert(ev[2].pos==0xff000000 && ev[3].pos==0x100000000ULL);
    assert(grub_relocator_firmware_alloc_region(ev[0].pos,32768)==1);
    assert(allocated==(tag|0x04000000));
    grub_relocator_firmware_free_region(ev[0].pos,32768);
    assert(released==allocated);
    fail=1;
    assert(grub_relocator_firmware_alloc_region(0x04001000,32768)==0);
#ifdef TEST_TAGS
    assert(last_error.status==9 && last_error.addr==(tag|0x04001000));
    grub_loongson_relocator_report();
    /* A small plain range must not hide a separate cached bank. */
    map[0]=(grub_efi_memory_descriptor_t){0x01000000,256,7};
    map[1]=(grub_efi_memory_descriptor_t){TAG|0x04000000,16384,7};
    map[3]=(grub_efi_memory_descriptor_t){0,0,0};
    map[5]=map[3];
    assert(grub_relocator_firmware_fill_events(ev)==4);
    assert(ev[1].pos==0x01100000 && ev[2].pos==0x04000000 && ev[3].pos==0x08000000);
    assert(first_error.status==9 && failures==1);
    fail=0;
    assert(grub_relocator_firmware_alloc_region(0x04000000,32768));
    assert(allocated==(TAG|0x04000000));
    map[0]=(grub_efi_memory_descriptor_t){0x04000000,256,7};
    map[3]=(grub_efi_memory_descriptor_t){0x04200000,256,0};
    assert(grub_relocator_firmware_fill_events(ev)==6);
    assert(ev[1].pos==0x04100000 && ev[2].pos==0x04100000);
    assert(ev[3].pos==0x04200000 && ev[4].pos==0x04300000);
    assert(!grub_relocator_firmware_alloc_region(0x04200000,32768));
    assert(!grub_relocator_firmware_alloc_region(0x040ff000,32768));
    grub_relocator_firmware_free_region(0x04000000,32768);
    assert(released==(TAG|0x04000000));
    fail=2;
    assert(!grub_relocator_firmware_alloc_region(0x04000000,32768));
    assert(first_error.status==9 && last_error.status==10 && failures==2);
    assert(last_error.addr==0x04000000);
    grub_loongson_relocator_flush();
    grub_loongson_relocator_report();
    puts("PASS disjoint, partial aliases, reserved conflict, refreshed free, first/last errors");
    assert(grub_relocator_firmware_get_max_events()>=12);
    partial=1;
    assert(!grub_relocator_firmware_fill_events(ev));
    assert(map_errors==1 && failures==2);
    grub_loongson_relocator_flush();
    grub_loongson_relocator_begin();
    assert(!failures && !requests && !map_errors && !largest_range);
#endif
    uint64_t before= released;
    grub_efi_is_finished=1;
    assert(grub_relocator_firmware_alloc_region(0x05000000,32768)==1);
    grub_relocator_firmware_free_region(0x05000000,32768);
    assert(released==before);
    puts("PASS available, reserved, mixed, 4GiB, allocation and release");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/"probe"
    cross = shutil.which("mips64el-linux-gnuabi64-gcc") or "mips64el-linux-gnuabi64-gcc-12"
    for cc, flags, runner in [
        ("gcc", [], []), ("gcc", ["-DTEST_TAGS"], []),
        (cross, ["-DTEST_TAGS", "-static"], [str(Path(os.environ.get("QURTOY_QEMU_DIR") or "")/"qemu-mips64el")])
    ]:
        print(cc, flags, flush=True)
        subprocess.run([cc, "-Wall", "-Werror", *flags, "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True)
        subprocess.run([*runner, exe], check=True)
        if flags:
            subprocess.run([*runner, exe, "tagged"], check=True)
