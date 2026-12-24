#!/usr/bin/env python3
"""
===============================================================================
ESP32-C3 SOUND BANK BUILDER & FLASHER TOOL (CÔNG CỤ BIÊN TẬP / BUILD NỘI BỘ)
===============================================================================
- Chức năng:
  1. Quét file âm thanh WAV trong `sounds_input/` (và fallback `sounds_sample/`)
     để tạo gói nhị phân `sound_bank.bin`.
  2. Nạp trực tiếp `sound_bank.bin` vào phân vùng Flash 0x1E0000 của ESP32-C3
     (tự dò cổng USB ESP32-C3, bỏ qua COM1 / Bluetooth).
  3. Ghi trực tiếp file âm thanh mẫu vào thư mục xuất bản khách hàng khi cần.
===============================================================================
"""

import os
import sys
import glob
import wave
import struct
import argparse
import subprocess
import shutil

if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
CUSTOMER_DIR = os.path.join(ROOT_DIR, "release", "GIAO KHACH")
SAMPLE_DIR = os.path.join(CUSTOMER_DIR, "sounds_sample") if os.path.isdir(os.path.join(CUSTOMER_DIR, "sounds_sample")) else os.path.join(SCRIPT_DIR, "sounds_sample")
INPUT_DIR = os.path.join(CUSTOMER_DIR, "sounds_input") if os.path.isdir(os.path.join(CUSTOMER_DIR, "sounds_input")) else os.path.join(SCRIPT_DIR, "sounds_input")
DEFAULT_OUTPUT_BIN = os.path.join(CUSTOMER_DIR, "sound_bank.bin") if os.path.isdir(CUSTOMER_DIR) else os.path.join(SCRIPT_DIR, "sound_bank.bin")

os.makedirs(SAMPLE_DIR, exist_ok=True)
os.makedirs(INPUT_DIR, exist_ok=True)

FLASH_OFFSET = "0x1E0000"
MAGIC = 0x4B435544
VERSION = 1
MAX_SLOTS = 20
TARGET_SAMPLE_RATE = 22050
ANTI_POP_PADDING_SAMPLES = 220

DEFAULT_SLOT_NAMES = [
    "Slot 0: Vit Coi Xe Chuan (Duck 2)",
    "Slot 1: Vit Keu Don (Duck 1)",
    "Slot 2: Vit Coi Doi (Double Quack)",
    "Slot 3: Bo Rong (Cow Mooing)"
]


def load_wav_pcm(wav_path, target_rate=TARGET_SAMPLE_RATE, add_padding=True):
    with wave.open(wav_path, 'rb') as w:
        nchannels, sampwidth, framerate, nframes = w.getparams()[:4]
        raw = w.readframes(nframes)

    if sampwidth == 1:
        samples = [(b - 128) / 128.0 for b in raw]
    elif sampwidth == 2:
        samples = [s[0] / 32768.0 for s in struct.iter_unpack('<h', raw)]
    elif sampwidth == 3:
        samples = []
        for i in range(0, len(raw), 3):
            val = int.from_bytes(raw[i:i+3], byteorder='little', signed=True)
            samples.append(val / 8388608.0)
    else:
        raise ValueError(f"Không hỗ trợ định dạng âm thanh {sampwidth * 8}-bit trong file: {wav_path}")

    if nchannels > 1:
        samples = [sum(samples[i:i+nchannels]) / float(nchannels) for i in range(0, len(samples), nchannels)]

    if framerate != target_rate:
        ratio = framerate / float(target_rate)
        num_out = int(len(samples) / ratio)
        resampled = []
        for i in range(num_out):
            src = i * ratio
            low = int(src)
            high = min(low + 1, len(samples) - 1)
            frac = src - low
            val = (1.0 - frac) * samples[low] + frac * samples[high]
            resampled.append(val)
        samples = resampled

    mx = max(abs(s) for s in samples) if samples else 1.0
    scale = 0.98 / mx if mx > 0.05 else 1.0
    pcm = [max(0, min(255, int(round((s * scale * 127.0) + 128.0)))) for s in samples]

    start = 0
    while start < len(pcm) and abs(pcm[start] - 128) < 4:
        start += 1
    end = len(pcm) - 1
    while end > start and abs(pcm[end] - 128) < 4:
        end -= 1

    trimmed = pcm[start:end+1] if end >= start else pcm
    if add_padding:
        trimmed = [128] * ANTI_POP_PADDING_SAMPLES + trimmed

    return trimmed, target_rate


def find_slot_file(slot_idx):
    def_name = DEFAULT_SLOT_NAMES[slot_idx] if slot_idx < len(DEFAULT_SLOT_NAMES) else f"Slot {slot_idx}"
    for ext in ['.wav', '.WAV']:
        p = os.path.join(INPUT_DIR, f"slot{slot_idx}{ext}")
        if os.path.exists(p):
            return p, f"Custom Slot {slot_idx} ({os.path.basename(p)})"

    matches = glob.glob(os.path.join(INPUT_DIR, f"slot{slot_idx}*.*"))
    if matches:
        return matches[0], f"Custom Slot {slot_idx} ({os.path.basename(matches[0])})"

    sample_matches = glob.glob(os.path.join(SAMPLE_DIR, f"slot{slot_idx}*.*"))
    if sample_matches:
        return sample_matches[0], def_name

    return None, def_name


def build_sound_bank_binary(output_path=DEFAULT_OUTPUT_BIN):
    print("\n" + "=" * 65)
    print("[*] DANG KHOI TAO GOI AM THANH SOUND_BANK.BIN CHO ESP32-C3")
    print("=" * 65)

    import re
    slot_indices = set(range(4))
    for d in (INPUT_DIR, SAMPLE_DIR):
        for f in glob.glob(os.path.join(d, "slot*.*")):
            base = os.path.basename(f)
            m = re.match(r'slot(\d+)', base, re.I)
            if m:
                slot_indices.add(int(m.group(1)))

    num_slots = min(MAX_SLOTS, max(slot_indices) + 1 if slot_indices else 4)
    header_size = 512 if num_slots <= 11 else 1024
    header_buf = bytearray(header_size)
    struct.pack_into('<IHH', header_buf, 0, MAGIC, VERSION, num_slots)

    curr_offset = header_size
    pcm_chunks = []

    for idx in range(num_slots):
        file_path, display_name = find_slot_file(idx)
        if file_path and os.path.exists(file_path):
            try:
                pcm_data, rate = load_wav_pcm(file_path, TARGET_SAMPLE_RATE)
                print(f"[+] Slot {idx}: '{display_name}' <- {os.path.basename(file_path)}")
                print(f"    Dung lượng: {len(pcm_data):,} bytes ({len(pcm_data)/rate:.2f}s @ {rate}Hz)")
            except Exception as e:
                print(f"[!] Lỗi đọc file {file_path}: {e}. Sử dụng âm mẫu dự phòng.")
                pcm_data = [128] * 1600
                rate = 16000
        else:
            print(f"[-] Slot {idx}: Không tìm thấy file. Dùng âm đệm 0x80.")
            pcm_data = [128] * 1600
            rate = 16000

        length = len(pcm_data)
        name_bytes = display_name.encode('utf-8')[:31].ljust(32, b'\x00')
        slot_offset = 8 + idx * 44
        struct.pack_into('<IIHH32s', header_buf, slot_offset, curr_offset, length, rate, 0, name_bytes)

        pcm_chunks.append(bytes(pcm_data))
        curr_offset += length

    final_bin = bytes(header_buf) + b''.join(pcm_chunks)
    with open(output_path, "wb") as f:
        f.write(final_bin)

    print("-" * 65)
    print(f"[OK] TAO THANH CONG: {output_path}")
    print(f"[+] Tong dung luong goi am thanh: {len(final_bin):,} bytes (~{len(final_bin)/1024:.1f} KB)")
    print(f"[+] Phan vung Flash muc tieu: {FLASH_OFFSET}")
    print("=" * 65)
    return output_path


def find_esptool():
    local_tool = os.path.join(SCRIPT_DIR, "esptool.exe")
    if os.path.exists(local_tool):
        return local_tool

    for cmd in ["esptool.exe", "esptool", "esptool.py"]:
        try:
            res = subprocess.run([cmd, "version"], capture_output=True, text=True)
            if res.returncode == 0:
                return cmd
        except Exception:
            pass

    pio_py = os.path.expanduser("~/.platformio/penv/Scripts/python.exe")
    pio_esptool = os.path.expanduser("~/.platformio/packages/tool-esptoolpy/esptool.py")
    if os.path.exists(pio_py) and os.path.exists(pio_esptool):
        return f'"{pio_py}" "{pio_esptool}"'

    python_dir = os.path.dirname(sys.executable)
    cand = os.path.join(python_dir, "Scripts", "esptool.exe")
    if os.path.exists(cand):
        return cand

    return None


def detect_esp32_ports():
    ports = []
    try:
        import serial.tools.list_ports
        esp_vids = {0x303A: 0, 0x1A86: 1, 0x10C4: 2, 0x0403: 3}
        candidates = []
        for p in serial.tools.list_ports.comports():
            hwid = (p.hwid or "").upper()
            if "BTHENUM" in hwid or "ACPI\\PNP" in hwid:
                continue
            if p.vid in esp_vids:
                candidates.append((esp_vids[p.vid], p.device, p.description or "USB Serial", hex(p.vid)))
        candidates.sort(key=lambda x: x[0])
        for _, dev, desc, vid in candidates:
            ports.append({"port": dev, "name": desc, "vid": vid})
        if ports:
            return ports
    except Exception:
        pass

    if sys.platform.startswith("win"):
        try:
            import json
            import re
            ps_cmd = (
                "Get-CimInstance Win32_PnPEntity | "
                "Where-Object { $_.Name -match '\\(COM\\d+\\)' -and $_.DeviceID -match '^USB\\\\VID_(303A|1A86|10C4|0403)' } | "
                "Select-Object Name, DeviceID | ConvertTo-Json -Compress"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5
            )
            raw = (res.stdout or "").strip()
            if raw:
                data = json.loads(raw)
                if isinstance(data, dict):
                    data = [data]
                priority = {"303A": 0, "1A86": 1, "10C4": 2, "0403": 3}
                candidates = []
                for item in data:
                    name = item.get("Name", "")
                    dev_id = item.get("DeviceID", "").upper()
                    m_com = re.search(r"\((COM\d+)\)", name, re.I)
                    m_vid = re.search(r"VID_([0-9A-F]{4})", dev_id, re.I)
                    if m_com and m_vid:
                        vid = m_vid.group(1).upper()
                        candidates.append((priority.get(vid, 9), m_com.group(1).upper(), name, f"0x{vid}"))
                candidates.sort(key=lambda x: x[0])
                for _, dev, desc, vid in candidates:
                    ports.append({"port": dev, "name": desc, "vid": vid})
        except Exception:
            pass

    return ports


def flash_to_esp32_with_log(bin_path=DEFAULT_OUTPUT_BIN, port=None):
    logs = []
    if not os.path.exists(bin_path):
        logs.append(f"[-] Không tìm thấy file {bin_path}! Đang tạo lại...")
        build_sound_bank_binary(bin_path)

    esptool = find_esptool()
    if not esptool:
        logs.append("[!] Không tìm thấy công cụ esptool trên máy!")
        return False, None, "\n".join(logs)

    candidate_ports = [port] if port else [p["port"] for p in detect_esp32_ports()]
    if not candidate_ports:
        candidate_ports = [None]

    for target_port in candidate_ports:
        cmd = [esptool, "--chip", "esp32c3"]
        if target_port:
            cmd.extend(["--port", target_port])
        cmd.extend(["--baud", "460800", "write_flash", FLASH_OFFSET, bin_path])

        header_msg = f"[*] Đang thử nạp vào cổng {target_port or 'Tự động'}..."
        print("\n" + "=" * 65)
        print(header_msg)
        print(f"   Lenh thuc thi: {' '.join(cmd)}")
        print("=" * 65)
        logs.append(header_msg)

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            if res.stdout:
                print(res.stdout)
                logs.append(res.stdout.strip())
            if res.stderr:
                print(res.stderr)
                logs.append(res.stderr.strip())

            if res.returncode == 0:
                ok_msg = f"[SUCCESS] NẠP ÂM THANH THÀNH CÔNG VÀO ESP32-C3 ({target_port or 'Auto'})!"
                print("\n" + "=" * 65)
                print(ok_msg)
                print("   Ban co the rut cap USB, bat khoa xe va trai nghiem ngay tieng coi moi!")
                print("=" * 65)
                logs.append(ok_msg)
                return True, target_port, "\n".join(logs)
            logs.append(f"[-] Cổng {target_port or 'Auto'} không phải ESP32-C3 hoặc nạp thất bại (code {res.returncode}).")
        except Exception as e:
            err_msg = f"[-] Lỗi khi gọi esptool trên {target_port or 'Auto'}: {e}"
            print(err_msg)
            logs.append(err_msg)

    return False, None, "\n".join(logs)


def flash_to_esp32(bin_path=DEFAULT_OUTPUT_BIN, port=None):
    ok, _, _ = flash_to_esp32_with_log(bin_path=bin_path, port=port)
    return ok


def sample_to_lfs_image(output_path):
    """Đóng gói thư mục sounds_sample/ thành ảnh LittleFS (cần mklittlefs)."""
    tool = shutil.which("mklittlefs") or shutil.which("mklittlefs.exe")
    if not tool:
        print("[!] Không tìm thấy mklittlefs trong PATH. Bỏ qua tạo ảnh LittleFS.")
        return False
    cmd = [tool, "-c", SAMPLE_DIR, "-b", "4096", "-p", "256", "-s", "0x210000", output_path]
    res = subprocess.run(cmd)
    return res.returncode == 0


def mirror_release_to_docs():
    """Đồng bộ thư mục GIAO KHACH sang docs/ cho GitHub Pages."""
    docs_dir = os.path.join(ROOT_DIR, "docs")
    if not os.path.isdir(docs_dir):
        print("[-] Không tìm thấy thư mục docs/ để đồng bộ.")
        return False
    copied = 0
    for rel in ("index.html", "huong-dan.html", "esptool-bundle.js"):
        src = os.path.join(CUSTOMER_DIR, rel)
        dst = os.path.join(docs_dir, rel)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            copied += 1
    print(f"[OK] Đã đồng bộ {copied} file từ GIAO KHACH -> docs/")
    return copied > 0


def main():
    parser = argparse.ArgumentParser(description="ESP32-C3 Sound Bank Builder & Flasher")
    parser.add_argument("--build", action="store_true", help="Chỉ tạo file sound_bank.bin")
    parser.add_argument("--flash", action="store_true", help="Nạp sound_bank.bin vào ESP32-C3")
    parser.add_argument("--port", type=str, default=None, help="Cổng COM (ví dụ: COM3)")
    parser.add_argument("--output", type=str, default=DEFAULT_OUTPUT_BIN, help="Đường dẫn file .bin xuất ra")
    parser.add_argument("--lfs", action="store_true", help="Đóng gói sounds_sample/ thành ảnh LittleFS")
    parser.add_argument("--sync-docs", action="store_true", help="Đồng bộ file web từ release/GIAO KHACH sang docs/")

    args = parser.parse_args()

    if args.sync_docs:
        mirror_release_to_docs()
    elif args.lfs:
        out = args.output.replace(".bin", ".littlefs.bin") if args.output == DEFAULT_OUTPUT_BIN else args.output
        sample_to_lfs_image(out)
    elif args.flash:
        build_sound_bank_binary(args.output)
        flash_to_esp32(args.output, args.port)
    else:
        build_sound_bank_binary(args.output)
        print("\n💡 GỢI Ý:")
        print("  - Để nạp vào còi xe, cắm cáp Type-C và chạy lệnh: python build_sound_bank.py --flash")
        print("  - Hoặc mở index.html trên trình duyệt Chrome để nạp bằng giao diện đồ họa.")


if __name__ == "__main__":
    main()
