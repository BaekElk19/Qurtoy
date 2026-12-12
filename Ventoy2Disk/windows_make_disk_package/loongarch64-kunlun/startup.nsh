echo -off
if exist fs0:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs0:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs1:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs1:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs2:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs2:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs3:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs3:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs4:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs4:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs5:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs5:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs6:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs6:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
if exist fs7:\EFI\BOOT\BOOTLOONGARCH64.EFI then
  fs7:\EFI\BOOT\BOOTLOONGARCH64.EFI
  if %lasterror% == 0 then
    exit /b 0
  endif
endif
echo Qurtoy LoongArch64 EFI was not found on fs0: through fs7: or returned an error.
