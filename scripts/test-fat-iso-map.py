#!/usr/bin/env python3
"""Replay the physical FAT32 extents emitted by GRUB's adjusted disk read hook."""
from pathlib import Path
import subprocess
import tempfile

core = Path(__file__).resolve().parents[1] / 'GRUB2/MOD_SRC/grub-2.14/grub-core'
source = (core/'ventoy/ventoy_cmd.c').read_text()
body = source[source.index('int ventoy_get_block_list('):source.index('static grub_err_t ventoy_cmd_img_sector(')]
prelude = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <strings.h>
#include <string.h>
typedef uint32_t grub_uint32_t;
typedef uint64_t grub_off_t, grub_disk_addr_t;
typedef void (*grub_disk_read_hook_t)(void);
typedef struct {unsigned img_start_sector,img_end_sector; uint64_t disk_start_sector,disk_end_sector;} chunk;
typedef struct {unsigned cur_chunk; chunk *chunk;} ventoy_img_chunk_list;
struct fs {const char *name;};
typedef struct file {struct fs *fs; const char *name; uint64_t size; grub_disk_read_hook_t read_hook; void *read_hook_data;} *grub_file_t;
enum {ventoy_fs_fat,ventoy_fs_exfat,ventoy_fs_ext,ventoy_fs_btrfs,ventoy_fs_udf};
static int fs;
#define ventoy_get_fs_type(x) fs
#define grub_exfat_get_file_chunk(a,b,c) assert(0)
#define grub_ext_get_file_chunk(a,b,c) assert(0)
#define grub_btrfs_get_file_chunk(a,b,c) assert(0)
#define grub_disk_blocklist_read NULL
#define grub_strlen strlen
#define grub_strncasecmp strncasecmp
#define VTOY_SIZE_1GB (1ULL<<30)
#define grub_file_read(file,buf,n) ((void)(n))
'''
tests = r'''
int main(void) {
  struct file f={.name="guest.iso",.size=8792064};
  for (int mode=0; mode<3; ++mode) {
    fs = mode==2 ? ventoy_fs_udf : ventoy_fs_fat;
    chunk c[]={{0,17171,3906,21077},{0,0,0,0}};
    ventoy_img_chunk_list list={1,c};
    if (mode==1) {
      c[0]=(chunk){0,7,3906,3913};
      c[1]=(chunk){8,17171,8192,25355};
      list.cur_chunk=2;
    }
    assert(ventoy_get_block_list(&f,&list,2048)==0);
    assert(c[0].disk_start_sector==3906 && c[0].img_start_sector==0);
    assert(c[list.cur_chunk-1].img_end_sector==4292);
    if (mode==1) assert(c[0].img_end_sector==1 && c[1].img_start_sector==2 && c[1].disk_start_sector==8192);
  }
  const char *names[]={"disk.img","disk.vhd","disk.vhdx","disk.vtoy"};
  fs=ventoy_fs_fat;
  for (unsigned i=0;i<4;i++) {
    f.name=names[i];
    chunk c[]={{0,7,3906,3913},{8,17171,8192,25355}};
    ventoy_img_chunk_list list={2,c};
    assert(ventoy_get_block_list(&f,&list,2048)==0);
    assert(c[0].img_start_sector==0 && c[0].img_end_sector==1);
    assert(c[1].img_start_sector==2 && c[1].img_end_sector==4292);
    assert(c[0].disk_start_sector==3906 && c[1].disk_start_sector==8192);
  }
  puts("PASS FAT32 IMG, VHD, VHDX and VTOY start at image sector zero");
  puts("PASS FAT32 physical LBA 3906, 4293 ISO sectors, fragmented FAT32 and UDF control");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/'map'
    subprocess.run(['gcc','-Wall','-Werror','-x','c','-','-o',exe], input=prelude+body+tests,text=True,check=True)
    subprocess.run([exe],check=True)
