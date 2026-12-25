/*
 *  GRUB  --  GRand Unified Bootloader
 *  Copyright (C) 2010  Free Software Foundation, Inc.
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

#include <grub/relocator.h>
#include <grub/relocator_private.h>
#include <grub/memory.h>
#include <grub/efi/efi.h>
#include <grub/efi/api.h>
#include <grub/term.h>

#define NEXT_MEMORY_DESCRIPTOR(desc, size)	\
  ((grub_efi_memory_descriptor_t *) ((char *) (desc) + (size)))

#if defined (__mips__) && (_MIPS_SIM == _ABI64)
#define LOONGSON_XKPHYS 0x9800000000000000ULL
#define PHYS_LIMIT 0x100000000ULL

/* AllocatePages runs while the GRUB heap is disabled. Keep a page bitmap
   for FreePages, since a refreshed map no longer describes allocated pages
   as conventional and GRUB can release a partial allocation. */
static unsigned char tagged_pages[PHYS_LIMIT >> 15];
struct efi_span
{
  grub_uint64_t start, end, prefix;
};
static struct efi_span *spans;
static unsigned span_count, map_capacity;
struct page_request
{
  grub_uint64_t addr, size, status;
};
static struct page_request first_error, last_error, trace[64];
static unsigned requests, failures, trace_count, map_errors;
static grub_uint64_t largest_range;

void
grub_loongson_relocator_begin (void)
{
  requests = failures = trace_count = map_errors = 0;
  largest_range = 0;
  first_error = last_error = (struct page_request) {0, 0, 0};
}

void
grub_loongson_relocator_flush (void)
{
  unsigned i;
  for (i = 0; i < trace_count && i < 64; i++)
    grub_dprintf ("loongson", "EFI request=%llx size=%llx status=%llx\n",
                  (unsigned long long) trace[i].addr,
                  (unsigned long long) trace[i].size,
                  (unsigned long long) trace[i].status);
  if (trace_count > 64)
    grub_dprintf ("loongson", "EFI omitted %u more requests\n", trace_count - 64);
  trace_count = 0;
  grub_free (spans);
  spans = NULL;
  span_count = map_capacity = 0;
}

/* Sweep descriptor boundaries, independent of firmware ordering. Reserved
   pages win over either alias. Prefer plain addresses ONLY on overlap.
   N descriptors have at most 2N boundaries, hence fewer than 4N events. */
static unsigned
build_spans (grub_efi_memory_descriptor_t *map, grub_efi_uintn_t bytes,
             grub_efi_uintn_t step, struct grub_relocator_mmap_event *events)
{
  grub_efi_memory_descriptor_t *d;
  grub_uint64_t pos = 0;
  unsigned i;
  for (d = map; (char *) d < (char *) map + bytes;
       d = NEXT_MEMORY_DESCRIPTOR (d, step))
    {
      grub_uint64_t raw = d->physical_start;
      if ((raw >= PHYS_LIMIT && (raw >> 32) != (LOONGSON_XKPHYS >> 32))
          || !d->num_pages || (raw & 4095))
        {
          grub_dprintf ("loongson", "EFI raw=%llx pages=%llx type=%u skipped: high/empty/unaligned\n",
                        (unsigned long long) raw, (unsigned long long) d->num_pages,
                        (unsigned) d->type);
          d->num_pages = 0;
          continue;
        }
      grub_dprintf ("loongson", "EFI raw=%llx pages=%llx type=%u %s\n",
                    (unsigned long long) raw, (unsigned long long) d->num_pages,
                    (unsigned) d->type, d->type == GRUB_EFI_CONVENTIONAL_MEMORY
                    ? "candidate" : "blocked");
    }
  while (pos < PHYS_LIMIT)
    {
      grub_uint64_t next = PHYS_LIMIT, prefix = LOONGSON_XKPHYS;
      int usable = 0, blocked = 0;
      for (d = map; (char *) d < (char *) map + bytes;
           d = NEXT_MEMORY_DESCRIPTOR (d, step))
        {
          grub_uint64_t start, end;
          if (!d->num_pages)
            continue;
          start = d->physical_start & (PHYS_LIMIT - 1);
          if (start > pos)
            {
              if (start < next)
                next = start;
              continue;
            }
          end = d->num_pages >= ((PHYS_LIMIT - start) >> 12)
            ? PHYS_LIMIT : start + (d->num_pages << 12);
          if (end <= pos)
            continue;
          if (end < next)
            next = end;
          if (d->type != GRUB_EFI_CONVENTIONAL_MEMORY)
            blocked = 1;
          else
            {
              usable = 1;
              if (d->physical_start < PHYS_LIMIT)
                prefix = 0;
            }
        }
      if (usable && !blocked)
        {
          if (span_count && spans[span_count - 1].end == pos
              && spans[span_count - 1].prefix == prefix)
            spans[span_count - 1].end = next;
          else
            spans[span_count++] = (struct efi_span) {pos, next, prefix};
        }
      pos = next;
    }
  for (i = 0; i < span_count; i++)
    {
      struct efi_span *r = &spans[i];
      if (r->end - r->start > largest_range)
        largest_range = r->end - r->start;
      grub_dprintf ("loongson", "EFI accepted %llx..%llx prefix=%llx\n",
                    (unsigned long long) r->start, (unsigned long long) r->end,
                    (unsigned long long) r->prefix);
      events[2*i].type = REG_FIRMWARE_START;
      events[2*i].pos = r->start;
      events[2*i+1].type = REG_FIRMWARE_END;
      events[2*i+1].pos = r->end;
    }
  return 2 * span_count;
}
#endif

unsigned
grub_relocator_firmware_get_max_events (void)
{
  grub_efi_uintn_t mmapsize = 0, descriptor_size = 0;
  grub_efi_uint32_t descriptor_version = 0;
  grub_efi_uintn_t key;
  grub_efi_get_memory_map (&mmapsize, NULL, &key, &descriptor_size,
			   &descriptor_version);
  /* Since grub_relocator_firmware_fill_events uses malloc
     we need some reserve. Hence +10.  */
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  grub_free (spans);
  spans = NULL;
  map_capacity = span_count = 0;
  if (descriptor_size < sizeof (grub_efi_memory_descriptor_t)
      || mmapsize / descriptor_size > 0x0ffffff0U)
    return 0;
  map_capacity = mmapsize / descriptor_size + 10;
  spans = grub_malloc (2 * map_capacity * sizeof (*spans));
  if (!spans)
    map_capacity = 0;
  return 4 * map_capacity;
#endif
  return 2 * (mmapsize / descriptor_size + 10);
}

unsigned
grub_relocator_firmware_fill_events (struct grub_relocator_mmap_event *events)
{
  grub_efi_uintn_t mmapsize = 0, desc_size = 0;
  grub_efi_uint32_t descriptor_version = 0;
  grub_efi_memory_descriptor_t *descs = NULL;
  grub_efi_uintn_t key;
  int counter = 0;
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  span_count = 0;
  map_errors++;
#else
  grub_efi_memory_descriptor_t *desc;
#endif

  grub_efi_get_memory_map (&mmapsize, NULL, &key, &desc_size,
			   &descriptor_version);
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  if (desc_size < sizeof (*descs) || !map_capacity ||
      desc_size > (~(grub_efi_uintn_t) 0) / map_capacity)
    return 0;
  mmapsize = desc_size * map_capacity;
#endif
  descs = grub_malloc (mmapsize);
  if (!descs)
    return 0;

#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  if (grub_efi_get_memory_map (&mmapsize, descs, &key, &desc_size,
                               &descriptor_version) != 1
      || desc_size < sizeof (*descs) || mmapsize % desc_size
      || mmapsize / desc_size > map_capacity)
    {
      grub_free (descs);
      return 0;
    }
  map_errors--;
  counter = build_spans (descs, mmapsize, desc_size, events);
  grub_free (descs);
#else
  grub_efi_get_memory_map (&mmapsize, descs, &key, &desc_size,
			   &descriptor_version);

  for (desc = descs;
       (char *) desc < ((char *) descs + mmapsize);
       desc = NEXT_MEMORY_DESCRIPTOR (desc, desc_size))
    {
      grub_uint64_t start = desc->physical_start;
      grub_uint64_t end = desc->physical_start + (desc->num_pages << 12);

      /* post-4G addresses are never supported on 32-bit EFI.
	 Moreover it has been reported that some 64-bit EFI contrary to the
	 spec don't map post-4G pages. So if you enable post-4G allocations,
	 map pages manually or check that they are mapped.
       */
      if (end >= 0x100000000ULL)
	end = 0x100000000ULL;
      if (end <= start)
	continue;
      if (desc->type != GRUB_EFI_CONVENTIONAL_MEMORY)
	continue;
      events[counter].type = REG_FIRMWARE_START;
      events[counter].pos = start;
      counter++;
      events[counter].type = REG_FIRMWARE_END;
      events[counter].pos = end;
      counter++;
    }

#endif
  return counter;
}

int
grub_relocator_firmware_alloc_region (grub_addr_t start, grub_size_t size)
{
  grub_efi_boot_services_t *b;
  grub_efi_physical_address_t address = start;
  grub_efi_status_t status;

  if (grub_efi_is_finished)
    return 1;
#ifdef DEBUG_RELOCATOR_NOMEM_DPRINTF
  grub_dprintf ("relocator", "EFI alloc: %llx, %llx\n",
		(unsigned long long) start, (unsigned long long) size);
#endif
  b = grub_efi_system_table->boot_services;
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  unsigned i;
  grub_uint64_t raw;
  if (!size || ((start | size) & 4095))
    return 0;
  for (i = 0; i < span_count; i++)
    if (start >= spans[i].start && start < spans[i].end && size <= spans[i].end - start)
      break;
  if (i == span_count)
    return 0;
  raw = address = start | spans[i].prefix;
#endif
  status = b->allocate_pages (GRUB_EFI_ALLOCATE_ADDRESS,
			      GRUB_EFI_LOADER_DATA, size >> 12, &address);
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  /* GRUB's heap is disabled here. Defer printing until after the search. */
  struct page_request req = {raw, size, status};
  requests++;
  if (trace_count < 64)
    trace[trace_count] = req;
  trace_count++;
  if (status != GRUB_EFI_SUCCESS)
    {
      if (!failures++)
        first_error = req;
      last_error = req;
    }
  else
    for (i = start >> 12; i < (start + size) >> 12; i++)
      {
        if (raw >= PHYS_LIMIT)
          tagged_pages[i >> 3] |= 1U << (i & 7);
        else
          tagged_pages[i >> 3] &= ~(1U << (i & 7));
      }
#endif
  return (status == GRUB_EFI_SUCCESS);
}

void
grub_relocator_firmware_free_region (grub_addr_t start, grub_size_t size)
{
  grub_efi_boot_services_t *b;

  if (grub_efi_is_finished)
    return;

  b = grub_efi_system_table->boot_services;
#if defined (__mips__) && (_MIPS_SIM == _ABI64)
  if (start >= PHYS_LIMIT || size > PHYS_LIMIT - start)
    return;
  if (tagged_pages[start >> 15] & (1U << ((start >> 12) & 7)))
    start |= LOONGSON_XKPHYS;
#endif
  b->free_pages (start, size >> 12);
}

#if defined (__mips__) && (_MIPS_SIM == _ABI64)
void
grub_loongson_relocator_report (void)
{
  grub_printf ("MIPS64 EFI largest=%llx requests=%u errors=%u map_errors=%u\n",
               (unsigned long long) largest_range, requests, failures, map_errors);
  if (failures)
    {
      grub_printf ("EFI first=%llx size=%llx status=%llx\n",
                   (unsigned long long) first_error.addr,
                   (unsigned long long) first_error.size,
                   (unsigned long long) first_error.status);
      grub_printf ("EFI last=%llx size=%llx status=%llx\n",
                   (unsigned long long) last_error.addr,
                   (unsigned long long) last_error.size,
                   (unsigned long long) last_error.status);
    }
}
#endif
