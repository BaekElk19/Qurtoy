'Compare the EFI sweep against a page model and exercise the aligned-boot fallback.'
from pathlib import Path
import ast
import os
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
lib = root/"GRUB2/MOD_SRC/grub-2.14/grub-core/lib"
harness = ast.parse((root/"scripts/test-mips-relocator.py").read_text())
prefix = next(node.value for node in ast.walk(harness) if isinstance(node, ast.Constant)
              and isinstance(node.value, str) and '#include <stdint.h>' in node.value)
efi = (lib/"efi/relocator.c").read_text()
common = (lib/"relocator.c").read_text()
code = prefix + efi[efi.index('#define NEXT_MEMORY_DESCRIPTOR'):] + r'''
#define GRUB_MACHINE_EFI 1
#define GRUB_RELOCATOR_PREFERENCE_HIGH 2
#define GRUB_RELOCATOR_PREFERENCE_LOW 1
#define GRUB_MEMORY_AVAILABLE 1
#define ALIGN_DOWN(a,b) ((a)&~((b)-1))
#define ALIGN_UP(a,b) ALIGN_DOWN((a)+(b)-1,b)
#define min(a,b) ((a)<(b)?(a):(b))
typedef uint64_t grub_phys_addr_t;
typedef int grub_memory_type_t;
struct grub_relocator_chunk {uint64_t target;};
''' + common[common.index('struct grub_relocator_alloc_chunk_align_ctx'):
             common.index('\ngrub_err_t\ngrub_relocator_alloc_chunk_align (')] + r'''
static void fallback(void) {
    struct grub_relocator_chunk chunk={0};
    struct grub_relocator_alloc_chunk_align_ctx ctx={0,0xffffffff,8192,4096,2,&chunk,0};
    grub_relocator_alloc_chunk_align_iter(TAG|0x100000000ULL,0x200000,1,&ctx);
    grub_relocator_alloc_chunk_align_iter(0x100000000ULL,0x200000,1,&ctx);
    grub_relocator_alloc_chunk_align_iter(TAG|0xfffff000,0x200000,1,&ctx);
    grub_relocator_alloc_chunk_align_iter(TAG|0x04000000,0x200000,0,&ctx);
    assert(!ctx.found);
    grub_relocator_alloc_chunk_align_iter(TAG|0x04000000,0x200000,1,&ctx);
    assert(ctx.found && chunk.target==0x041fe000);
    grub_relocator_alloc_chunk_align_iter(TAG|0xffff0000,0x200000,1,&ctx);
    assert(ctx.found && chunk.target==0xffffe000);
    ctx.preference=1;
    grub_relocator_alloc_chunk_align_iter(0x03000001,0x200000,1,&ctx);
    assert(chunk.target==0x03001000);
}
int main(void) {
    fallback();
    srand(108);
    for (unsigned trial=0;trial<2000;trial++) {
        struct grub_relocator_mmap_event events[64]={0};
        unsigned model[128]={0}, actual[128]={0};
        for (unsigned d=0;d<sizeof(map)/sizeof(map[0]);d++) {
            unsigned start=rand()%96, pages=rand()%33;
            int tagged=rand()%2, free_page=rand()%4!=0;
            map[d]=(grub_efi_memory_descriptor_t){(tagged?TAG:0)|(start*4096),pages,free_page?7:0};
            for (unsigned k=start;k<start+pages;k++)
                model[k]|=free_page?(tagged?2:1):4;
        }
        unsigned limit=grub_relocator_firmware_get_max_events();
        unsigned n=grub_relocator_firmware_fill_events(events);
        assert(n<=limit && n==span_count*2);
        for (unsigned j=0;j<n;j+=2) {
            assert(events[j].type==REG_FIRMWARE_START && events[j+1].type==REG_FIRMWARE_END);
            assert(events[j].pos<events[j+1].pos && events[j+1].pos<=128*4096);
            for (unsigned k=events[j].pos>>12;k<events[j+1].pos>>12;k++) {
                assert(!actual[k]);
                actual[k]=spans[j/2].prefix?2:1;
            }
        }
        for (unsigned k=0;k<128;k++)
            assert(actual[k]==((model[k]&4)?0:(model[k]&1)?1:model[k]));
        grub_loongson_relocator_flush();
    }
    puts("PASS aligned fallback, high addresses, 2000 mixed maps / 256000 page comparisons");
}
'''
with tempfile.TemporaryDirectory() as d:
    exe = Path(d)/"maps"
    for compiler, opts, runner in [
        ("gcc", ["-fsanitize=address,undefined","-no-pie"], []),
        (shutil.which("mips64el-linux-gnuabi64-gcc") or "mips64el-linux-gnuabi64-gcc-12",
         ["-static"], [str(Path(os.environ.get("QURTOY_QEMU_DIR") or "")/"qemu-mips64el")])
    ]:
        print(compiler, flush=True)
        subprocess.run([compiler,"-DTEST_TAGS","-Wall","-Werror",*opts,"-x","c","-","-o",exe],
                       input=code, text=True, check=True)
        subprocess.run([*runner,exe],check=True)
