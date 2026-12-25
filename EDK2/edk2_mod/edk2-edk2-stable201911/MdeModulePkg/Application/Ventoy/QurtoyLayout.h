/* MBR LBAs on the supported 512-byte disk path. */
static int
QurtoyMbrLayoutValid(unsigned first, unsigned count, unsigned second, unsigned sectors)
{
    return first == 2048 && sectors == 131072 && second > first && second - first == count;
}
