'''Run the product driver enumerator against distinct EFI name protocols.'''
from pathlib import Path
import subprocess
import tempfile

driver = next((Path(__file__).resolve().parents[1]/"EDK2/edk2_mod").glob(
    "*/MdeModulePkg/Application/VtoyUtil/VtoyDrv.c"))
source = driver.read_text()
mock = r'''
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#define IN
#define STATIC static
#define CONST const
#define VOID void
#define EFI_ERROR(x) (x)
#define EFI_SUCCESS 0
#define EFI_OUT_OF_RESOURCES 9
#define ByProtocol 0
#define Printf printf
#define StrCmp strcmp
#define FreePool free
typedef unsigned UINTN;
typedef char CHAR16;
typedef int EFI_GUID, EFI_STATUS, EFI_COMPONENT_NAME_PROTOCOL, EFI_COMPONENT_NAME2_PROTOCOL;
typedef void *EFI_HANDLE;
static int gEfiComponentNameProtocolGuid=1, gEfiComponentName2ProtocolGuid=2, mask;
static int list(int by,int *id,void *unused,UINTN *n,EFI_HANDLE **handles) {
    if (!(mask & *id)) return 1;
    *n=1;
    *handles=malloc(sizeof(void*));
    (*handles)[0]=id;
    return 0;
}
static int get(EFI_HANDLE h,int *id,void **out) { *out=h; return h!=id; }
static struct {__typeof__(list)*LocateHandleBuffer;__typeof__(get)*HandleProtocol;}
    services={list,get}, *gBS=&services;
static int VtoyGetComponentName(int version,void *proto,char **name) {
    if (!proto || *(int*)proto!=version) exit(42);
    *name=version==1 ? "legacy" : "modern";
    return 0;
}
'''
main = r'''
int main(int argc,char **argv) {
    mask=atoi(argv[1]);
    ShowEfiDrivers(NULL,NULL);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    exe = Path(d)/"probe"
    subprocess.run(["gcc","-Wall","-Werror","-x","c","-","-o",exe],
                   input=mock+source[source.index("STATIC UINTN g_EfiDriverNameCnt"):]+main,
                   text=True, check=True)
    for mask in (3,1,2,0):
        names = subprocess.check_output([exe,str(mask)],text=True).splitlines()
        expected = [name for bit,name in ((2,"modern"),(1,"legacy")) if bit & mask]
        if [line.split()[-1] for line in names] != expected:
            raise SystemExit("Incorrect EFI driver list for mask "+str(mask))
    print("PASS EFI name protocols v1, v2, both and neither")

# Exercise the production filesystem enumerator with adversarial handle order.
ventoy = (driver.parent.parent/'Ventoy/Ventoy.c').read_text()
start = ventoy.index("STATIC EFI_STATUS EFIAPI ventoy_find_iso_disk_fs(")
end = ventoy.index("STATIC EFI_STATUS EFIAPI ventoy_load_isoefi_driver(", start)
fs_mock = r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#define STATIC static
#define EFIAPI
#define IN
#define VOID void
#define EFI_ERROR(x) (x)
#define EFI_SUCCESS 0
#define EFI_NOT_FOUND 14
#define EFI_OPEN_PROTOCOL_GET_PROTOCOL 2
#define ByProtocol 0
#define debug(...) ((void)0)
#define FreePool free
#define MEDIA_DEVICE_PATH 4
#define MEDIA_HARDDRIVE_DP 1
typedef unsigned int UINTN, EFI_STATUS, EFI_SIMPLE_FILE_SYSTEM_PROTOCOL;
typedef void *EFI_HANDLE;
typedef struct path {
    unsigned type, subtype, len, PartitionNumber;
    EFI_HANDLE parent;
} EFI_DEVICE_PATH_PROTOCOL, HARDDRIVE_DEVICE_PATH;
#define DevicePathType(n) ((n)->type)
#define DevicePathSubType(n) ((n)->subtype)
#define DevicePathNodeLength(n) ((n)->len)
#define IsDevicePathEnd(n) ((n)->type==0x7f)
#define NextDevicePathNode(n) ((n)+1)
static unsigned gEfiSimpleFileSystemProtocolGuid, gEfiDevicePathProtocolGuid;
static struct {
    EFI_HANDLE RawBlockIoHandle, DiskFsHandle;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *pDiskFs;
    EFI_DEVICE_PATH_PROTOCOL *pDiskFsDevPath;
} gBlockData;
static int disk,other;
static struct path paths[7][3];
static EFI_HANDLE handles[7];
static UINTN count;
static EFI_HANDLE ventoy_get_parent_handle(struct path *p) { return p->parent; }
static int list(int by, unsigned *id, void *ctx, UINTN *n, EFI_HANDLE **h) {
    *n=count; *h=malloc(count*sizeof(**h)); memcpy(*h,handles,count*sizeof(**h)); return 0;
}
static int get(EFI_HANDLE h, unsigned *id, void **p) { *p=h; return 0; }
static int open_path(EFI_HANDLE h, unsigned *id, void **p, EFI_HANDLE a, EFI_HANDLE b, int access) {
    *p=h; return h==paths[5];
}
static struct {__typeof__(list)*LocateHandleBuffer;__typeof__(get)*HandleProtocol;
               __typeof__(open_path)*OpenProtocol;} bs={list,get,open_path}, *gBS=&bs;
'''
fs_main = r'''
int main(void) {
    gBlockData.RawBlockIoHandle=&disk;
    for (unsigned i=0;i<7;i++) {
        handles[i]=paths[i];
        paths[i][0]=(struct path){1,1,sizeof(struct path),0,&disk};
        paths[i][1]=(struct path){4,1,sizeof(struct path),2,&disk};
        paths[i][2].type=0x7f;
    }
    paths[0][1].PartitionNumber=1;
    paths[1][0].parent=&other;
    paths[2][1].subtype=2;
    paths[3][1].len=4;
    paths[4][1].PartitionNumber=3;
    count=7;
    assert(ventoy_find_iso_disk_fs(NULL)==0 && gBlockData.DiskFsHandle==paths[6]);
    handles[6]=paths[0]; handles[0]=paths[6];
    assert(ventoy_find_iso_disk_fs(NULL)==0 && gBlockData.DiskFsHandle==paths[6]);
    handles[0]=paths[0];
    assert(ventoy_find_iso_disk_fs(NULL)==EFI_NOT_FOUND && !gBlockData.DiskFsHandle &&
           !gBlockData.pDiskFs && !gBlockData.pDiskFsDevPath);
    gBlockData.RawBlockIoHandle=NULL;
    paths[0][0].parent=NULL; paths[0][1].PartitionNumber=2;
    assert(ventoy_find_iso_disk_fs(NULL)==EFI_NOT_FOUND && !gBlockData.DiskFsHandle);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    exe = Path(d)/'partition'
    for target in ('X64','IA32','AARCH64','LOONGARCH64'):
        subprocess.run(['gcc','-Wall','-Werror','-DMDE_CPU_'+target,'-x','c','-','-o',exe],
                       input=fs_mock+ventoy[start:end]+fs_main, text=True, check=True)
        subprocess.run([exe], check=True)
        print('PASS EFI partition selection',target,'both orders, other disk, invalid/missing paths')
