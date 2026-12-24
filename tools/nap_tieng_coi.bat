@echo off
chcp 65001 >nul
title ESP32-C3 Speed FX Audio Studio - Nap Tieng Coi Xe Truc Tiep
color 0b

echo =================================================================
echo   ESP32-C3 SPEED FX AUDIO STUDIO - NAP COI XE TRUC TIEP 1-CLICK
echo   Tu Lam Dien Tu - Flash Offset: 0x1E0000 - Web Serial / esptool
echo =================================================================
echo.
echo [*] Link Web nap truc tuyen (khong can cai Python):
echo     https://phamngocty.github.io/duck-cop/
echo.
echo [*] Dang khoi dong may chu Web Studio cuc bo (tu dong chon cong trong)...
echo [*] Trinh duyet web se tu dong mo trong giay lat.
echo.
echo =================================================================
echo   HUONG DAN NAP TIENG COI:
echo   1. Chon tieng, chinh am luong va cat doan song am ung y.
echo   2. Cam cap USB Type-C (cap data) tu coi xe vao may tinh.
echo   3. Bam nut [Nap Coi Xe (Web Serial)] tren thanh cong cu web.
echo   4. Chon cong USB Serial Device cua ESP32-C3 va cho nap 3 giay!
echo      (Hoac bam nut [Tu Do & Nap (esptool)] de tu dong tim dung ESP32-C3).
echo =================================================================
echo.
echo [*] Giu cua so nay mo trong khi dung Web. Nhan Ctrl+C de dong.
echo.

where python >nul 2>nul
if %errorlevel% equ 0 (
    python "%~dp0..\release\GIAO KHACH\01_NAP_NHAC_NHANH\convert_audio.py"
    if %errorlevel% neq 0 pause
    goto :EOF
)

where py >nul 2>nul
if %errorlevel% equ 0 (
    py -3 "%~dp0..\release\GIAO KHACH\01_NAP_NHAC_NHANH\convert_audio.py"
    if %errorlevel% neq 0 pause
    goto :EOF
)

:NO_PYTHON
echo [!] May tinh chua cai dat Python de chay may chu local.
echo [*] Dang mo trang Web Studio Online (HTTPS) de ho tro Web Serial...
start "" "https://phamngocty.github.io/duck-cop/"
echo.
echo [*] Neu may tinh khong co mang Internet, ban co the:
echo     - Cai dat Python 3 de chay giao dien offline, HOAC
echo     - Nap truc tiep goi sound_bank.bin co san bang esptool.exe.
echo.
choice /c YN /n /m "Ban co muon nap luon file sound_bank.bin mac dinh qua esptool.exe khong? [Y/N]: "
if errorlevel 2 goto :END

echo.
echo [*] Dang tu dong do cong COM cua ESP32-C3 (bo qua COM1 / Bluetooth)...
powershell -NoProfile -Command "$ports = Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' -and $_.DeviceID -match '^USB\\VID_(303A|1A86|10C4|0403)' }; $ok = $false; foreach ($item in $ports) { if ($item.Name -match '\((COM\d+)\)') { $com = $matches[1]; Write-Host ('[*] Dang thu nap ESP32-C3 qua cong ' + $com + '...'); & '%~dp0esptool.exe' --chip esp32c3 --port $com --baud 460800 write_flash 0x1E0000 '%~dp0..\release\GIAO KHACH\01_NAP_NHAC_NHANH\sound_bank.bin'; if ($LASTEXITCODE -eq 0) { $ok = $true; break } } }; if (-not $ok) { exit 1 }"
if %errorlevel% neq 0 (
    echo [!] Khong tim thay hoac nap that bai qua cong USB. Thu quet tu dong bang esptool...
    "%~dp0esptool.exe" --chip esp32c3 --baud 460800 write_flash 0x1E0000 "%~dp0..\release\GIAO KHACH\01_NAP_NHAC_NHANH\sound_bank.bin"
)

:END
echo.
pause
