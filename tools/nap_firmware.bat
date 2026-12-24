@echo off
chcp 65001 >nul
title ESP32-C3 DUCK COP - NAP FIRMWARE BAN 1 / BAN 2
color 0b

:menu
cls
echo ======================================================================
echo   ESP32-C3 DUCK COP - NAP FIRMWARE (BAN 1 / BAN 2)
echo   Tu Lam Dien Tu - Chon phien ban can nap qua cong USB Type-C
echo ======================================================================
echo.
echo   [1] Ban 1 - ban_1_no_wifi    : Standalone No WiFi (Fast Boot ^< 1ms)
echo   [2] Ban 2 - ban_2_smart_wifi : Smart WiFi, 3 kenh trigger (BOOT 3s, WiFi tu tat 2 phut)
echo   [3] Kiem tra file build ca 2 ban (khong nap)
echo   [4] Nap kem sound_bank.bin (0x1E0000)
echo   [0] Thoat
echo.
choice /c 12340 /n /m "Chon chuc nang [1-4, 0=Thoat]: "
set "CH=%errorlevel%"
if "%CH%"=="1" set "TARGET=1"
if "%CH%"=="2" set "TARGET=2"
if "%CH%"=="3" set "TARGET=3"
if "%CH%"=="4" set "TARGET=4"
if "%CH%"=="5" goto :EOF

if "%TARGET%"=="1" set "ENV=ban_1_no_wifi" & set "EXTRA="
if "%TARGET%"=="2" set "ENV=ban_2_smart_wifi" & set "EXTRA="
if "%TARGET%"=="3" (
    call :run_py all --check
    echo.
    pause
    goto :menu
)
if "%TARGET%"=="4" (
    echo.
    echo   [4a] Nap Ban 1 + sound_bank  -^> 1
    echo   [4b] Nap Ban 2 + sound_bank  -^> 2
    choice /c 12 /n /m "Chon ban nap kem sound_bank [1/2]: "
    if errorlevel 2 (
        set "ENV=ban_2_smart_wifi"
        set "EXTRA=--with-sound-bank"
    ) else (
        set "ENV=ban_1_no_wifi"
        set "EXTRA=--with-sound-bank"
    )
)

echo.
echo [*] Dang chay nap_firmware.py %ENV% %EXTRA% ...
call :run_py %ENV% %EXTRA%
echo.
pause
goto :menu

:run_py
where python >nul 2>nul
if %errorlevel% equ 0 (
    python "%~dp0nap_firmware.py" %*
    exit /b %errorlevel%
)
where py >nul 2>nul
if %errorlevel% equ 0 (
    py -3 "%~dp0nap_firmware.py" %*
    exit /b %errorlevel%
)
echo [!] May tinh chua cai Python 3. Cai Python 3 hoac dung PlatformIO:
echo     pio run -e %ENV% -t upload
exit /b 1
