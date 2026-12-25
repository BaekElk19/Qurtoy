#!/usr/bin/env python3
"""Run GRUB's exFAT extent walker and disk hook on a mock FAT chain."""
from pathlib import Path
import subprocess
import tempfile
import sys

core = Path(__file__).resolve().parents[1] / 'GRUB2/MOD_SRC/grub-2.14/grub-core'
disk = (core/'kern/disk.c').read_text()
fat = (Path(sys.argv[1]) if len(sys.argv) > 1 else core/'fs/fat.c').read_text()
hook = disk[disk.index('grub_err_t\ngrub_disk_blocklist_read ('):]
hook = hook[:hook.index('\n}') + 2]
walker = fat[fat.index('int\ngrub_exfat_get_file_chunk ('):]
walker = walker[:walker.index('\n}') + 2]
prefix = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
typedef uint64_t grub_uint64_t, grub_disk_addr_t, grub_size_t;
typedef uint32_t grub_uint32_t;
typedef int grub_err_t;
#define MODE_EXFAT 1
#define GRUB_DISK_SECTOR_BITS 9
#define GRUB_ERR_NONE 0
#define grub_errno 9
#define GRUB_ERR_OUT_OF_MEMORY 9
#define grub_error(...) abort()
#define grub_le_to_cpu32(x) (x)
#define grub_realloc realloc
typedef struct { unsigned img_start_sector, img_end_sector;
                 uint64_t disk_start_sector, disk_end_sector; } ventoy_img_chunk;
typedef struct { unsigned cur_chunk, max_chunk; ventoy_img_chunk *chunk; } ventoy_img_chunk_list;
typedef struct { unsigned log_sector_size; } *grub_disk_t;
struct device { grub_disk_t disk; };
struct layout { unsigned cluster_sector, cluster_bits, fat_size, fat_sector, cluster_eof_mark, num_clusters; };
typedef struct { struct layout *data; unsigned file_cluster, is_contiguous, cur_cluster, cur_cluster_num; } *grub_fshelp_node_t;
typedef struct { struct device *device; grub_fshelp_node_t data; uint64_t size; } *grub_file_t;
static int grub_disk_read(grub_disk_t disk, unsigned sec, unsigned off, unsigned len, unsigned *next) {
    assert(disk->log_sector_size == 9 && !sec && len == 4);
    *next = off == 8 ? 3 : 7;
    return 0;
}
"""
main = r"""
int main(void) {
    struct layout l = {448, 6, 32, 0, 0xfffffff, 100};
    struct device d = { &(typeof(*((grub_disk_t)0))){9} };
    for (int fast = 0; fast <= 1; ++fast) {
        typeof(*((grub_fshelp_node_t)0)) node = { &l, 2, fast, 2, 0 };
        typeof(*((grub_file_t)0)) f = { &d, &node, 3*32768 };
        ventoy_img_chunk c[2] = {0};
        ventoy_img_chunk_list list = {0, 2, c};
        assert(!grub_exfat_get_file_chunk(2048, &f, &list));
        assert(list.cur_chunk == (fast ? 1 : 2));
        unsigned next = 0;
        for (unsigned i = 0; i < list.cur_chunk; ++i) {
            assert(c[i].disk_start_sector == (i ? 2816 : 2496));
            assert(c[i].img_start_sector * 4 == next);
            next += c[i].disk_end_sector + 1 - c[i].disk_start_sector;
            assert((c[i].img_end_sector + 1) * 4 == next);
        }
        assert(next == 192);
        printf("PASS exFAT %s: 48 ISO sectors, 192 mapped sectors, physical LBAs preserved\n",
               fast ? "contiguous" : "fragmented");
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/'map'
    subprocess.run(['gcc', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                   input=prefix+hook+'\n'+walker+main, text=True, check=True)
    subprocess.run([exe], check=True)
