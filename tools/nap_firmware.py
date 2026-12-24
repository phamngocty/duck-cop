#!/usr/bin/env python3
"""
===============================================================================
ESP32-C3 DUCK COP — FIRMWARE FLASHER TOOL (TOOLS)
===============================================================================
- Nạp firmware hoàn chỉnh (bootloader + partitions + boot_app0 + app) cho:
    1) ban_1_no_wifi    (ENABLE_WIFI=0: standalone, Fast Boot < 1ms)
    2) ban_2_smart_wifi (ENABLE_WIFI=1: 3 kênh trigger, WiFi SoftAP COI-XE-SMART)
- Hỗ trợ nạp gói âm thanh `sound_bank.bin` tại 0x1E0000.
- Tự dò cổng USB ESP32 (VID 303A / 1A86 / 10C4 / 0403), bỏ qua COM1 / Bluetooth.
- Hỗ trợ chế độ `--check` để kiểm tra file build sẵn có mà không cần mạch.
===============================================================================
"""

import argparse
import os
import subprocess
import sys
import tempfile

if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
GIAO_KHACH_DIR = os.path.join(ROOT_DIR, "release", "GIAO KHACH")
SOUND_BANK_PATH = os.path.join(GIAO_KHACH_DIR, "01_NAP_NHAC_NHANH", "sound_bank.bin")
PIO_DIR = os.path.join(ROOT_DIR, ".pio", "build")

BOOTLOADER_OFFSET = "0x0"
PARTITIONS_OFFSET = "0x8000"
BOOT_APP0_OFFSET = "0xe000"
APP0_OFFSET = "0x10000"
SOUND_BANK_OFFSET = "0x1E0000"

ENV_MAP = {
    "ban_1_no_wifi": {
        "label": "Bản 1 - Standalone No WiFi (Fast Boot < 1ms)",
        "env": "ban_1_no_wifi",
        "app": os.path.join(PIO_DIR, "ban_1_no_wifi", "firmware.bin"),
    },
    "ban_2_smart_wifi": {
        "label": "Bản 2 - Smart WiFi 3 kênh (SoftAP COI-XE-SMART, BOOT 3s tự tắt sau 2 phút)",
        "env": "ban_2_smart_wifi",
        "app": os.path.join(PIO_DIR, "ban_2_smart_wifi", "firmware.bin"),
    },
}

try:
    import build_sound_bank
except ImportError:
    sys.path.insert(0, SCRIPT_DIR)
    import build_sound_bank


def find_boot_app0():
    candidates = [
        os.path.join(os.environ.get("USERPROFILE", ""), ".platformio", "packages",
                     "framework-arduinoespressif32", "tools", "partitions", "boot_app0.bin"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".platformio", "packages",
                     "framework-arduinoespressif32", "tools", "partitions", "boot_app0.bin"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def resolve_firmware_files(env_name, bootloader_file=None, partitions_file=None, boot_app0_file=None, app_file=None):
    info = ENV_MAP[env_name]
    build_dir = os.path.join(PIO_DIR, info["env"])
    files = {
        "bootloader": bootloader_file or os.path.join(build_dir, "bootloader.bin"),
        "partitions": partitions_file or os.path.join(build_dir, "partitions.bin"),
        "boot_app0": boot_app0_file or find_boot_app0(),
        "app": app_file or info["app"],
    }
    missing = [k for k, v in files.items() if not v or not os.path.exists(v)]
    return info, files, missing


TARGET_FW_MARKERS = {
    "ban_1_no_wifi": b"DUCK_FW_BAN1",
    "ban_2_smart_wifi": b"DUCK_FW_BAN2",
}


def detect_flash_variant(port=None, baud="460800"):
    return build_sound_bank.detect_flash_variant(port=port, baud=baud)


def prepare_sound_bank_for_env(env_name):
    """Trả về đường dẫn sound_bank phù hợp; Ban 1 tắt tiếng chào trên bản sao tạm."""
    sb = SOUND_BANK_PATH
    if not os.path.exists(sb):
        print(f"[!] Không tìm thấy {sb}, chỉ nạp firmware.")
        return None
    if env_name == "ban_1_no_wifi":
        with open(sb, "rb") as f:
            patched = build_sound_bank.disable_boot_in_binary_bytes(f.read())
        fd, tmp_path = tempfile.mkstemp(prefix="sound_bank_ban1_", suffix=".bin")
        os.close(fd)
        with open(tmp_path, "wb") as f:
            f.write(patched)
        return tmp_path
    return sb


def print_plan(env_name, port=None, include_sound_bank=False):
    info, files, missing = resolve_firmware_files(env_name)
    print("=" * 70)
    print(f"  ESP32-C3 DUCK COP — {info['label']}")
    print("=" * 70)
    print(f"[*] Môi trường PlatformIO: {info['env']}")
    print(f"[*] Cổng COM: {port or 'TỰ ĐỘNG DÒ (%s)' % ', '.join(p['port'] for p in build_sound_bank.detect_esp32_ports() or [{'port': 'không tìm thấy'}] )}")
    print(f"[*] bootloader.bin : {BOOTLOADER_OFFSET}  <- {files['bootloader']}")
    print(f"[*] partitions.bin : {PARTITIONS_OFFSET}  <- {files['partitions']}")
    print(f"[*] boot_app0.bin  : {BOOT_APP0_OFFSET}  <- {files['boot_app0']}")
    print(f"[*] firmware.bin   : {APP0_OFFSET} <- {files['app']}")
    print(f"[*] Firmware marker: {TARGET_FW_MARKERS[env_name].decode('ascii')} (trong app {APP0_OFFSET})")
    if include_sound_bank:
        sb = SOUND_BANK_PATH
        extra = " (tắt tiếng chào cho Ban 1)" if env_name == "ban_1_no_wifi" else ""
        print(f"[*] sound_bank.bin : {SOUND_BANK_OFFSET} <- {sb}{extra}")
    if missing:
        print(f"\n[!] THIẾU FILE BUILD: {', '.join(missing)}")
        print("    Hãy chạy trước: pio run -e " + info["env"])
        return info, files, missing
    return info, files, missing


def flash_firmware(env_name, port=None, baud="460800", include_sound_bank=False):
    info, files, missing = resolve_firmware_files(env_name)
    if missing:
        print(f"[-] Không thể nạp vì thiếu file: {', '.join(missing)}")
        print(f"    Chạy: pio run -e {info['env']}")
        return False

    esptool = build_sound_bank.find_esptool()
    if not esptool:
        print("[-] Không tìm thấy esptool.exe!")
        return False

    candidate_ports = [port] if port else [p["port"] for p in build_sound_bank.detect_esp32_ports()]
    if not candidate_ports:
        print("[-] Không tìm thấy cổng USB ESP32 (VID 303A/1A86/10C4/0403).")
        return False

    sound_bank_path = prepare_sound_bank_for_env(env_name) if include_sound_bank else None
    cleanup_sound_bank = bool(sound_bank_path and sound_bank_path != SOUND_BANK_PATH)
    try:
        for target_port in candidate_ports:
            cmd = [
                esptool, "--chip", "esp32c3", "--port", target_port, "--baud", str(baud),
                "write_flash", "--flash_mode", "keep", "--flash_freq", "keep", "--flash_size", "keep",
                BOOTLOADER_OFFSET, files["bootloader"],
                PARTITIONS_OFFSET, files["partitions"],
                BOOT_APP0_OFFSET, files["boot_app0"],
                APP0_OFFSET, files["app"],
            ]
            if sound_bank_path:
                cmd.extend([SOUND_BANK_OFFSET, sound_bank_path])

            print("\n" + "=" * 70)
            print(f"[*] Đang nạp {info['label']} qua cổng {target_port}...")
            print(f"    Lệnh: {' '.join(cmd)}")
            print("=" * 70)

            try:
                res = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace")
                if res.returncode == 0:
                    print(f"\n[SUCCESS] Đã nạp {info['env']} qua cổng {target_port}!")
                    return True
                print(f"[-] Cổng {target_port} không phải ESP32-C3 hoặc nạp thất bại (code {res.returncode}).")
            except Exception as e:
                print(f"[-] Lỗi khi nạp qua {target_port}: {e}")
    finally:
        if cleanup_sound_bank and sound_bank_path and os.path.exists(sound_bank_path):
            try:
                os.remove(sound_bank_path)
            except OSError:
                pass

    print("[-] Nạp firmware thất bại trên mọi cổng USB ESP32-C3 khả dụng.")
    return False


def main():
    parser = argparse.ArgumentParser(description="Nạp firmware ban_1_no_wifi hoặc ban_2_smart_wifi cho ESP32-C3")
    parser.add_argument("env", choices=["ban_1_no_wifi", "ban_2_smart_wifi", "all"], help="Bản firmware cần nạp")
    parser.add_argument("--port", type=str, default=None, help="Cổng COM (ví dụ: COM29), mặc định tự dò")
    parser.add_argument("--baud", type=str, default="460800", help="Tốc độ baud (mặc định 460800)")
    parser.add_argument("--with-sound-bank", action="store_true", help="Nạp kèm sound_bank.bin vào 0x1E0000")
    parser.add_argument("--check", action="store_true", help="Chỉ kiểm tra file build và in lệnh dự phòng")

    args = parser.parse_args()

    if args.env == "all":
        if args.check:
            for env_name in ("ban_1_no_wifi", "ban_2_smart_wifi"):
                _, _, missing = print_plan(env_name, args.port, args.with_sound_bank)
                if missing:
                    return 1
            print("\n[OK] Cả 2 bản firmware đã build sẵn sàng.")
            return 0
        print("[-] Chế độ 'all' chỉ dùng để kiểm tra. Hãy chọn 1 bản cụ thể để nạp.")
        return 1

    if args.env in ("ban_1_no_wifi", "ban_2_smart_wifi") and not args.check:
        det, det_info = detect_flash_variant(port=args.port)
        if det:
            print(f"[*] Firmware dang nam trong mach: {det} (cong {det_info})")
        else:
            print(f"[!] Chua nhan dien duoc firmware hien tai: {det_info}")
            print(f"    Se nap ban chon: {args.env} (marker {TARGET_FW_MARKERS[args.env].decode('ascii')})")

    if args.check:
        _, _, missing = print_plan(args.env, args.port, args.with_sound_bank)
        if missing:
            return 1
        print("\n[OK] File build đầy đủ.")
        return 0

    print_plan(args.env, args.port, args.with_sound_bank)
    ok = flash_firmware(args.env, port=args.port, baud=args.baud, include_sound_bank=args.with_sound_bank)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
