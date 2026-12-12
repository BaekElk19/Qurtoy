#!/bin/sh

rm -f vlnk_64
rm -f vlnk_32
rm -f vlnk_aa64

SRCS="src/crc32.c src/main_linux.c src/vlnk.c"

gcc -Os -static -D_FILE_OFFSET_BITS=64 $SRCS -Isrc -o vlnk_64

i686-linux-gnu-gcc -Os -static -D_FILE_OFFSET_BITS=64 $SRCS -Isrc -o vlnk_32

aarch64-linux-gnu-gcc -static -O2 -D_FILE_OFFSET_BITS=64 $SRCS -Isrc -o vlnk_aa64

if [ -e vlnk_64 ] && [ -e vlnk_32 ] && [ -e vlnk_aa64 ]; then
    echo -e "\n===== success =======\n"
    
    i686-linux-gnu-strip --strip-all vlnk_32
    strip --strip-all vlnk_64
    aarch64-linux-gnu-strip --strip-all vlnk_aa64
    
    [ -d ../INSTALL/tool/i386/ ] && mv vlnk_32 ../INSTALL/tool/i386/vlnk
    [ -d ../INSTALL/tool/x86_64/ ] && mv vlnk_64 ../INSTALL/tool/x86_64/vlnk
    [ -d ../INSTALL/tool/aarch64/ ] && mv vlnk_aa64 ../INSTALL/tool/aarch64/vlnk
else
    echo -e "\n===== failed =======\n"
    exit 1
fi
