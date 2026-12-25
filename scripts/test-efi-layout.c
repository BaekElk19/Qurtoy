#include <assert.h>
#include "QurtoyLayout.h"

int main(void)
{
    assert(QurtoyMbrLayoutValid(2048, 1000000, 1002048, 131072));
    assert(!QurtoyMbrLayoutValid(2048, 1000000, 1002048, 65536));
    assert(!QurtoyMbrLayoutValid(2048, 1000000, 1002049, 131072));
    assert(!QurtoyMbrLayoutValid(2047, 1000000, 1002047, 131072));
    assert(!QurtoyMbrLayoutValid(2048, 0xffffffff, 2047, 131072));
    return 0;
}
