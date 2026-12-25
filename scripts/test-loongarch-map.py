"""Exercise the LoongArch BPI memory-map extension using the production C function."""

import argparse
import re
import subprocess
import tempfile
from pathlib import Path


GRUB_PATH = Path("GRUB2/MOD_SRC/grub-2.14")
LOADER_PATH = Path("grub-core/loader/loongarch64/linux-elf.c")


def extract(source, pattern):
    match = re.search(pattern, source, re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError(f"Cannot find required source definition: {pattern}")
    return match.group()


def find_grub_root():
    for directory in Path(__file__).resolve().parents:
        for product in (directory, directory / "Qurtoy"):
            grub = product / GRUB_PATH
            if (grub / LOADER_PATH).is_file():
                return grub
    raise FileNotFoundError(f"Cannot locate {GRUB_PATH / LOADER_PATH}")


def make_harness(source, grub):
    api = (grub / "include/grub/efi/api.h").read_text()
    memory = (grub / "include/grub/efi/memory.h").read_text()
    loongarch = (grub / "include/grub/loongarch64/linux.h").read_text()
    parts = [r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define GRUB_PACKED __attribute__((packed))
typedef uint8_t grub_uint8_t;
typedef uint32_t grub_uint32_t;
typedef uint64_t grub_uint64_t;
typedef uint32_t grub_efi_uint32_t;
typedef uint64_t grub_efi_uint64_t;
typedef uint64_t grub_efi_uintn_t;
typedef uint64_t grub_efi_physical_address_t;
typedef uint64_t grub_efi_virtual_address_t;
"""]
    for text, names in (
        (memory, ("GRUB_EFI_PAGE_SHIFT", "GRUB_EFI_PAGE_SIZE")),
        (loongarch, ("GRUB_EFI_MAX_PHY_ADDRESS", "GRUB_LOONGSON3_BOOT_MEM_MAP_MAX")),
        (source, ("GRUB_ADDRESS_TYPE_SYSRAM", "GRUB_ADDRESS_TYPE_RESERVED",
                  "GRUB_ADDRESS_TYPE_ACPI", "GRUB_ADDRESS_TYPE_NVS")),
    ):
        parts.extend(extract(text, rf"^#define[ \t]+{name}[ \t]+[^\n]+") for name in names)
    parts.extend((
        extract(api, r"^enum grub_efi_memory_type\n.*?^  \};"),
        extract(api, r"^struct grub_efi_memory_descriptor\n.*?^typedef struct grub_efi_memory_descriptor grub_efi_memory_descriptor_t;"),
        extract(loongarch, r"^struct _extention_list_hdr \{.*?^\} GRUB_PACKED;"),
        extract(loongarch, r"^struct loongsonlist_mem_map \{.*?^\}GRUB_PACKED;"),
        extract(source, r"^static int\nloongarch_append_efi_map \(.*?^\}"),
        TESTS,
    ))
    return "\n".join(parts)


TESTS = r"""
#define PAGE GRUB_EFI_PAGE_SIZE
#define LIMIT GRUB_LOONGSON3_BOOT_MEM_MAP_MAX
typedef grub_efi_memory_descriptor_t descriptor;
typedef struct loongsonlist_mem_map bpi_map;

static descriptor range(unsigned type, uint64_t start, uint64_t pages)
{
    return (descriptor){.type = type, .physical_start = start, .num_pages = pages};
}

static void entry(const bpi_map *bpi, unsigned index, unsigned type,
                  uint64_t start, uint64_t pages)
{
    assert(index < bpi->map_count);
    assert(bpi->map[index].mem_type == type);
    assert(bpi->map[index].mem_start == start);
    assert(bpi->map[index].mem_size == pages * PAGE);
}

static void unchanged_after_preview(bpi_map *bpi, const void *map, size_t size,
                                    size_t stride, unsigned reserved, int fits)
{
    bpi_map before = *bpi;
    assert(loongarch_append_efi_map(map, size, stride, bpi, reserved, 0) == fits);
    assert(!memcmp(&before, bpi, sizeof before));
}

static void preserve_firmware_entries(void)
{
    bpi_map bpi = {.header = {.signature = 0x4d454d, .length = sizeof(bpi), .checksum = 33},
                   .map_count = 2,
                   .map = {{GRUB_ADDRESS_TYPE_SYSRAM, PAGE, PAGE},
                           {GRUB_ADDRESS_TYPE_RESERVED, 32 * PAGE, 2 * PAGE}}};
    bpi_map before = bpi;
    descriptor map[] = {range(GRUB_EFI_CONVENTIONAL_MEMORY, 2 * PAGE, 2)};
    unchanged_after_preview(&bpi, map, sizeof map, sizeof *map, 2, 1);
    assert(loongarch_append_efi_map(map, sizeof map, sizeof *map, &bpi, 2, 1));
    assert(!memcmp(&before.header, &bpi.header, sizeof bpi.header));
    assert(!memcmp(before.map, bpi.map, 2 * sizeof bpi.map[0]));
    assert(bpi.map_count == 3);
    entry(&bpi, 2, GRUB_ADDRESS_TYPE_SYSRAM, 2 * PAGE, 2);
    puts("PASS firmware BPI entries preserved");
}

static void mixed_types(void)
{
    const uint64_t dmw = UINT64_C(0x9000000000000000);
    descriptor map[] = {
        range(GRUB_EFI_BOOT_SERVICES_CODE, dmw | PAGE, 1),
        range(GRUB_EFI_ACPI_MEMORY_NVS, 2 * PAGE, 1),
        range(GRUB_EFI_CONVENTIONAL_MEMORY, 3 * PAGE, 1),
        range(GRUB_EFI_LOADER_DATA, 4 * PAGE, 1),
        range(GRUB_EFI_ACPI_MEMORY_NVS, 5 * PAGE, 2),
        range(GRUB_EFI_ACPI_RECLAIM_MEMORY, 7 * PAGE, 1),
        range(GRUB_EFI_MEMORY_MAPPED_IO, 8 * PAGE, 1),
        range(GRUB_EFI_RUNTIME_SERVICES_DATA, 9 * PAGE, 1),
        range(GRUB_EFI_CONVENTIONAL_MEMORY, 10 * PAGE, 0),
    };
    bpi_map bpi = {0};
    unchanged_after_preview(&bpi, map, sizeof map, sizeof *map, 29, 1);
    assert(loongarch_append_efi_map(map, sizeof map, sizeof *map, &bpi, 29, 1));
    assert(bpi.map_count == 6);
    entry(&bpi, 0, GRUB_ADDRESS_TYPE_SYSRAM, PAGE, 1);
    entry(&bpi, 1, GRUB_ADDRESS_TYPE_SYSRAM, 3 * PAGE, 2);
    entry(&bpi, 2, GRUB_ADDRESS_TYPE_ACPI, 7 * PAGE, 1);
    entry(&bpi, 3, GRUB_ADDRESS_TYPE_NVS, 2 * PAGE, 1);
    entry(&bpi, 4, GRUB_ADDRESS_TYPE_NVS, 5 * PAGE, 2);
    entry(&bpi, 5, 29, 8 * PAGE, 2);
    puts("PASS interleaved RAM/ACPI/NVS, physical alias and different adjacent classes");
}

static void fragmented_limit(void)
{
    descriptor map[LIMIT];
    bpi_map bpi = {.map_count = 1, .map = {{GRUB_ADDRESS_TYPE_RESERVED, 0, PAGE}}};
    for (unsigned i = 0; i < LIMIT; i++)
        map[i] = range(GRUB_EFI_CONVENTIONAL_MEMORY, (2 + 2 * i) * PAGE, 1);
    unchanged_after_preview(&bpi, map, sizeof map, sizeof *map, 2, 0);
    unchanged_after_preview(&bpi, map, sizeof map - sizeof *map, sizeof *map, 2, 1);
    assert(loongarch_append_efi_map(map, sizeof map - sizeof *map, sizeof *map, &bpi, 2, 1));
    assert(bpi.map_count == LIMIT);
    entry(&bpi, LIMIT - 1, GRUB_ADDRESS_TYPE_SYSRAM, (2 * LIMIT - 2) * PAGE, 1);
    puts("PASS combined entry limit and rejection of excess fragmentation");
}

static void merge_above_limit(void)
{
    descriptor map[LIMIT + 3];
    bpi_map bpi = {0};
    for (unsigned i = 0; i < sizeof map / sizeof *map; i++)
        map[i] = range(i % 2 ? GRUB_EFI_BOOT_SERVICES_DATA : GRUB_EFI_CONVENTIONAL_MEMORY,
                       (i + 1) * PAGE, 1);
    unchanged_after_preview(&bpi, map, sizeof map, sizeof *map, 2, 1);
    assert(loongarch_append_efi_map(map, sizeof map, sizeof *map, &bpi, 2, 1));
    assert(bpi.map_count == 1);
    entry(&bpi, 0, GRUB_ADDRESS_TYPE_SYSRAM, PAGE, LIMIT + 3);
    puts("PASS more than 128 EFI descriptors coalesce into one entry");
}

static void extended_stride(void)
{
    struct extended_descriptor {
        descriptor base;
        uint64_t extension[3];
    } map[3];
    memset(map, 0xff, sizeof map);
    map[0].base = range(GRUB_EFI_LOADER_CODE, PAGE, 1);
    map[1].base = range(GRUB_EFI_CONVENTIONAL_MEMORY, 2 * PAGE, 1);
    map[2].base = range(GRUB_EFI_ACPI_MEMORY_NVS, 3 * PAGE, 1);
    bpi_map bpi = {0};
    unchanged_after_preview(&bpi, map, sizeof map, sizeof *map, 2, 1);
    assert(loongarch_append_efi_map(map, sizeof map, sizeof *map, &bpi, 2, 1));
    assert(bpi.map_count == 2);
    entry(&bpi, 0, GRUB_ADDRESS_TYPE_SYSRAM, PAGE, 2);
    entry(&bpi, 1, GRUB_ADDRESS_TYPE_NVS, 3 * PAGE, 1);
    puts("PASS extended EFI descriptor stride");
}

static void invalid_inputs(void)
{
    descriptor map[] = {range(GRUB_EFI_CONVENTIONAL_MEMORY,
                              GRUB_EFI_MAX_PHY_ADDRESS - PAGE + 1, 2)};
    bpi_map bpi = {0};
    unchanged_after_preview(&bpi, map, 0, sizeof *map, 2, 0);
    unchanged_after_preview(&bpi, map, sizeof *map, sizeof *map - 8, 2, 0);
    unchanged_after_preview(&bpi, map, sizeof *map - 1, sizeof *map, 2, 0);
    unchanged_after_preview(&bpi, map, sizeof *map, sizeof *map, 2, 0);
    map[0].num_pages = 1;
    unchanged_after_preview(&bpi, map, sizeof *map, sizeof *map, 2, 1);
    bpi.map_count = LIMIT + 1;
    unchanged_after_preview(&bpi, map, sizeof *map, sizeof *map, 2, 0);
    puts("PASS malformed descriptor sizes, address limits and invalid original count");
}

int main(void)
{
    preserve_firmware_entries();
    mixed_types();
    fragmented_limit();
    merge_above_limit();
    extended_stride();
    invalid_inputs();
    return 0;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Override the linux-elf.c under test")
    parser.add_argument("--cc", default="gcc", help="Host C compiler (default: gcc)")
    args = parser.parse_args()
    source = args.source.resolve() if args.source else None
    source_grub = source.parents[3] if source and len(source.parents) > 3 else None
    grub = (source_grub if source_grub and (source_grub / "include/grub/efi/api.h").is_file()
            else find_grub_root())
    source = source or grub / LOADER_PATH
    harness = make_harness(source.read_text(), grub)
    with tempfile.TemporaryDirectory() as directory:
        executable = Path(directory) / "loongarch-map"
        subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie",
                        "-x", "c", "-", "-o", executable],
                       input=harness, text=True, check=True)
        subprocess.run([executable], check=True)


if __name__ == "__main__":
    main()
