#!/usr/bin/env python3
"""
===============================================================================
ESP32-C3 SOUND BANK BUILDER & FLASHER TOOL (DÀNH CHO KHÁCH HÀNG & NHÀ SẢN XUẤT)
===============================================================================
- Chức năng:
  1. Tự động chuyển đổi các file âm thanh WAV trong thư mục `sounds_input/`
     thành gói nhị phân độc lập `sound_bank.bin`.
  2. Nạp trực tiếp gói âm thanh `sound_bank.bin` vào phân vùng Flash 0x1E0000 của ESP32-C3.
  3. TUYỆT ĐỐI BẢO MẬT: Không chứa mã nguồn C++, không lộ thuật toán còi xe!
===============================================================================
"""

import os
import re
import shlex
import sys
import tempfile
import time
import wave
import struct
import argparse
import subprocess

# Đảm bảo in tiếng Việt trên mọi máy tính Windows không bị lỗi font / charmap
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
CUSTOMER_DIR = os.path.join(ROOT_DIR, "release", "GIAO KHACH")
APP_DIR = os.path.join(CUSTOMER_DIR, "01_NAP_NHAC_NHANH")
AUDIO_DIR = APP_DIR
SAMPLE_DIR = os.path.join(AUDIO_DIR, "sounds_sample")
INPUT_DIR = os.path.join(AUDIO_DIR, "sounds_input")
OUTPUT_BIN = os.path.join(APP_DIR, "sound_bank.bin")

FLASH_OFFSET = "0x1E0000"
MAGIC = 0x4B435544  # 'D','U','C','K' in little-endian
VERSION = 1
MAX_SLOTS = 20
TARGET_SAMPLE_RATE = 22050
ANTI_POP_PADDING_SAMPLES = 220  # 10ms of 0x80 (DC 128) at 22050Hz

DEFAULT_SLOT_NAMES = [
    "Slot 0: Vit Coi Xe Chuan (Duck 2)",
    "Slot 1: Vit Keu Don (Duck 1)",
    "Slot 2: Vit Coi Doi (Double Quack)",
    "Slot 3: Bo Rong (Cow Mooing)",
    "Slot 4: Coi Canh Sat (Police Siren)",
]

AUDIO_EXTENSIONS = (".wav", ".mp3")
BOOT_MAGIC = 0x544F4F42  # "BOOT" in little-endian
BOOT_SLOT_DISABLED = 255
CH_MAGIC = 0x46434843    # "CHCF" in little-endian
CH_TRAILER_SIZE = 24
DEFAULT_CH_SLOTS = [0, 1, 2]
DEFAULT_CH_MODES = [0, 0, 1]

FW_VARIANT_MARKERS = (
    (b"DUCK_FW_BAN1", "ban_1_no_wifi"),
    (b"DUCK_FW_BAN2", "ban_2_smart_wifi"),
)
FLASH_PROBE_OFFSET = "0x10000"
FLASH_PROBE_SIZE = 0x20000

FILE_DISPLAY_NAMES = {
    "slot0_vit_chuan.wav": "Vit Coi Xe Chuan (Duck 2)",
    "slot1_vit_don.wav": "Vit Keu Don (Duck 1)",
    "slot2_coi_doi.wav": "Vit Coi Doi (Double Quack)",
    "slot3_bo_rong.wav": "Bo Rong (Cow Mooing)",
    "slot4_canh_sat.wav": "Coi Canh Sat (Police Siren)",
    "am_thanh_chao_khoi_dong_carplay_vinfast_vf3_tieng_viet_giong_nu-www_tiengdong_com.mp3": "Chao khoi CarPlay VF3",
    "am_thanh_meme_oi_doi_oi_8211_huan_hoa_hong-www_tiengdong_com.mp3": "Oi Doi Oi Huan Hoa Hong",
    "dragon-studio-wow-423653.mp3": "Dragon Wow",
    "hello_thang_em8230_8211_bac_gau_vlog-www_tiengdong_com.mp3": "Hello Thang Em",
    "hi_chao_cau_8211_pewpew-www_tiengdong_com.mp3": "Hi Chao Cau",
    "sample_cho_sua.wav": "Cho Sua",
    "sample_de_cuu.wav": "De Cuu",
    "sample_ga_gay.wav": "Ga Gay",
    "sample_meme_wow.wav": "Meme Wow",
    "sample_vit_that.wav": "Vit Quac That",
    "tieng_dong_co_sieu_xe-www_tiengdong_com.mp3": "Dong Co Sieu Xe",
    "tieng_xe_may_chay-www_tiengdong_com.mp3": "Xe May Chay",
    "ua8230_ai_giong_anh_ba_qua_vay8230-www_tiengdong_com.mp3": "Giong Anh Ba Qua Vay",
    "yamate kudasai sound effect #shorts.mp3": "Yamate Kudasai",
}


def _truncate_utf8(text, max_bytes=31):
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    return raw[:max_bytes].decode("utf-8", errors="ignore")


def _display_name_for_file(file_path):
    lower = os.path.basename(file_path).lower()
    if lower in FILE_DISPLAY_NAMES:
        return FILE_DISPLAY_NAMES[lower]
    stem = os.path.splitext(os.path.basename(file_path))[0]
    return _truncate_utf8(stem)


def _list_audio_files(directory):
    if not os.path.isdir(directory):
        return []
    files = []
    for name in sorted(os.listdir(directory), key=str.casefold):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and name.lower().endswith(AUDIO_EXTENSIONS):
            files.append(path)
    return files


def build_slot_manifest():
    """Tra ve mapping slot -> {path, name, is_custom}.

    Thu tu mac dinh:
    1. File slotN.* trong sounds_input (khach tu thay the).
    2. File slotN.* trong sounds_sample.
    3. File con lai trong sounds_input, roi den sounds_sample (xep theo ten).
    """
    slots = {}
    used_paths = set()

    def assign(idx, path, is_custom):
        if idx < 0 or idx >= MAX_SLOTS or path in used_paths:
            return
        slots[idx] = {
            "path": path,
            "name": f"Custom Slot {idx} ({os.path.basename(path)})" if is_custom else _display_name_for_file(path),
            "is_custom": is_custom,
        }
        used_paths.add(path)

    for is_custom, directory in ((True, INPUT_DIR), (False, SAMPLE_DIR)):
        for path in _list_audio_files(directory):
            base = os.path.basename(path)
            m = re.match(r"slot(\d+)", base, re.I)
            if m:
                assign(int(m.group(1)), path, is_custom)

    for is_custom, directory in ((True, INPUT_DIR), (False, SAMPLE_DIR)):
        for path in _list_audio_files(directory):
            base = os.path.basename(path)
            if re.match(r"slot\d+", base, re.I):
                continue
            if path in used_paths:
                continue
            for idx in range(MAX_SLOTS):
                if idx not in slots:
                    assign(idx, path, is_custom)
                    break

    if MAX_SLOTS > 19 and 19 not in slots and 0 in slots:
        slots[19] = {
            "path": slots[0]["path"],
            "name": slots[0]["name"],
            "is_custom": False,
        }

    return slots


def default_greeting_slot(manifest):
    for idx in sorted(manifest):
        base = os.path.basename(manifest[idx]["path"]).lower()
        if "chao_khoi" in base:
            return idx
    for idx in sorted(manifest):
        base = os.path.basename(manifest[idx]["path"]).lower()
        if "hi_chao" in base or "hello_thang" in base:
            return idx
    return 0 if manifest else BOOT_SLOT_DISABLED


def _read_wav_samples(wav_path, target_rate):
    with wave.open(wav_path, "rb") as w:
        nchannels, sampwidth, framerate, nframes = w.getparams()[:4]
        raw = w.readframes(nframes)

    if sampwidth == 1:
        samples = [(b - 128) / 128.0 for b in raw]
    elif sampwidth == 2:
        samples = [s[0] / 32768.0 for s in struct.iter_unpack("<h", raw)]
    elif sampwidth == 3:
        samples = []
        for i in range(0, len(raw), 3):
            val = int.from_bytes(raw[i:i + 3], byteorder="little", signed=True)
            samples.append(val / 8388608.0)
    else:
        raise ValueError(f"Khong ho tro dinh dang am thanh {sampwidth * 8}-bit trong file: {wav_path}")

    if nchannels > 1:
        samples = [sum(samples[i:i + nchannels]) / float(nchannels) for i in range(0, len(samples), nchannels)]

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

    return samples


def _read_mp3_samples(mp3_path, target_rate):
    try:
        import miniaudio
    except ImportError as exc:
        raise RuntimeError(
            "Thieu thu vien miniaudio de doc MP3. Chay: pip install miniaudio"
        ) from exc

    decoded = miniaudio.decode_file(
        mp3_path,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=target_rate,
    )
    return [s / 32768.0 for s in decoded.samples]


def load_wav_pcm(wav_path, target_rate=TARGET_SAMPLE_RATE, add_padding=True):
    """Doc WAV/MP3, chuan hoa 8-bit unsigned PCM o tan so target_rate."""
    if wav_path.lower().endswith(".mp3"):
        samples = _read_mp3_samples(wav_path, target_rate)
    else:
        samples = _read_wav_samples(wav_path, target_rate)

    mx = max(abs(s) for s in samples) if samples else 1.0
    scale = 0.98 / mx if mx > 0.05 else 1.0
    pcm = [max(0, min(255, int(round((s * scale * 127.0) + 128.0)))) for s in samples]

    start = 0
    while start < len(pcm) and abs(pcm[start] - 128) < 4:
        start += 1
    end = len(pcm) - 1
    while end > start and abs(pcm[end] - 128) < 4:
        end -= 1

    trimmed = pcm[start:end + 1] if end >= start else pcm
    if add_padding:
        trimmed = [128] * ANTI_POP_PADDING_SAMPLES + trimmed

    return trimmed, target_rate


def find_slot_file(slot_idx):
    entry = build_slot_manifest().get(slot_idx)
    if entry:
        return entry["path"], entry["name"]
    return None, f"Slot {slot_idx}"


def build_sound_bank_binary(output_path=OUTPUT_BIN, greeting_slot=None, ch_slots=None, ch_modes=None, ch_ver=None):
    print("\n" + "=" * 65)
    print("[*] DANG KHOI TAO GOI AM THANH SOUND_BANK.BIN CHO ESP32-C3")
    print("=" * 65)

    manifest = build_slot_manifest()
    if manifest:
        num_slots = min(MAX_SLOTS, max(manifest.keys()) + 1)
    else:
        num_slots = 4
    if greeting_slot is None:
        greeting_slot = default_greeting_slot(manifest)

    if ch_slots is None:
        ch_slots = list(DEFAULT_CH_SLOTS)
    if ch_modes is None:
        ch_modes = list(DEFAULT_CH_MODES)
    if ch_ver is None:
        ch_ver = int(time.time()) & 0xFFFFFFFF
        if ch_ver == 0:
            ch_ver = 1

    header_size = 512 if num_slots <= 11 else 1024
    header_buf = bytearray(header_size)
    struct.pack_into("<IHH", header_buf, 0, MAGIC, VERSION, num_slots)

    if greeting_slot == BOOT_SLOT_DISABLED or 0 <= greeting_slot < num_slots:
        struct.pack_into("<I", header_buf, header_size - 8, BOOT_MAGIC)
        header_buf[header_size - 4] = greeting_slot

    ch_norm_slots = []
    ch_norm_modes = []
    for idx in range(3):
        try:
            sv = int(ch_slots[idx])
        except Exception:
            sv = DEFAULT_CH_SLOTS[idx]
        if sv < 0 or sv >= num_slots:
            sv = 0
        ch_norm_slots.append(sv)
        try:
            mv = int(ch_modes[idx])
        except Exception:
            mv = DEFAULT_CH_MODES[idx]
        ch_norm_modes.append(1 if mv else 0)
    ch_off = header_size - CH_TRAILER_SIZE
    struct.pack_into(
        "<4sBBBBBB",
        header_buf,
        ch_off,
        CH_MAGIC.to_bytes(4, "little"),
        ch_norm_slots[0],
        ch_norm_slots[1],
        ch_norm_slots[2],
        ch_norm_modes[0],
        ch_norm_modes[1],
        ch_norm_modes[2],
    )
    struct.pack_into("<I", header_buf, ch_off + 10, int(ch_ver) & 0xFFFFFFFF)

    curr_offset = header_size
    pcm_chunks = []

    for idx in range(num_slots):
        entry = manifest.get(idx)
        file_path = entry["path"] if entry else None
        display_name = entry["name"] if entry else f"Slot {idx}"
        if file_path and os.path.exists(file_path):
            try:
                pcm_data, rate = load_wav_pcm(file_path, TARGET_SAMPLE_RATE)
                print(f"[+] Slot {idx}: '{display_name}' <- {os.path.basename(file_path)}")
                print(f"    Dung luong: {len(pcm_data):,} bytes ({len(pcm_data)/rate:.2f}s @ {rate}Hz)")
            except Exception as e:
                print(f"[!] Loi doc file {file_path}: {e}. Su dung am mau du phong.")
                pcm_data = [128] * 1600
                rate = 16000
        else:
            print(f"[-] Slot {idx}: Khong tim thay file. Dung am dem 0x80.")
            pcm_data = [128] * 1600
            rate = 16000

        length = len(pcm_data)
        name_bytes = display_name.encode("utf-8")[:31].ljust(32, b"\x00")
        slot_offset = 8 + idx * 44
        struct.pack_into("<IIHH32s", header_buf, slot_offset, curr_offset, length, rate, 0, name_bytes)

        pcm_chunks.append(bytes(pcm_data))
        curr_offset += length

    final_bin = bytes(header_buf) + b"".join(pcm_chunks)
    with open(output_path, "wb") as f:
        f.write(final_bin)

    greet_label = "TAT" if greeting_slot == BOOT_SLOT_DISABLED else f"Slot {greeting_slot}"
    print("-" * 65)
    print(f"[OK] TAO THANH CONG: {output_path}")
    print(f"[+] Tong dung luong goi am thanh: {len(final_bin):,} bytes (~{len(final_bin)/1024:.1f} KB)")
    print(f"[+] Am thanh chao khoi dong (Ban 2): {greet_label}")
    print(f"[+] Cau hinh 3 kenh TRIG (Ban 2): CH1=Slot {ch_norm_slots[0]} (mode {ch_norm_modes[0]}), "
          f"CH2=Slot {ch_norm_slots[1]} (mode {ch_norm_modes[1]}), CH3=Slot {ch_norm_slots[2]} (mode {ch_norm_modes[2]})")
    print(f"[+] Phan vung Flash muc tieu: {FLASH_OFFSET}")
    print("=" * 65)
    return output_path

def build_sound_bank_for_variant(output_path=OUTPUT_BIN, variant="ban_2_smart_wifi", greeting_slot=None,
                                  ch_slots=None, ch_modes=None, ch_ver=None):
    """Build sound_bank.bin cho dung ban firmware: Ban 1 luon tat boot greeting."""
    if variant == "ban_1_no_wifi":
        return build_sound_bank_binary(
            output_path,
            greeting_slot=BOOT_SLOT_DISABLED,
            ch_slots=ch_slots,
            ch_modes=ch_modes,
            ch_ver=ch_ver,
        )
    return build_sound_bank_binary(
        output_path,
        greeting_slot=greeting_slot,
        ch_slots=ch_slots,
        ch_modes=ch_modes,
        ch_ver=ch_ver,
    )


def detect_variant_in_bytes(raw):
    """Nhan dien ban firmware tu vung app partition doc duoc."""
    if not raw:
        return None
    for marker, name in FW_VARIANT_MARKERS:
        if marker in raw:
            return name
    if b"COI-XE-SMART" in raw or b"ch0_slot" in raw:
        return "ban_2_smart_wifi"
    if len(raw) >= 16:
        return "unknown"
    return None


def disable_boot_in_binary_bytes(raw):
    """Tra ve ban sao sound_bank.bin voi boot trailer dat 255 (Ban 1 khong chao)."""
    data = bytearray(raw)
    if len(data) < 12:
        return bytes(data)
    magic, version, slot_count = struct.unpack_from("<IHH", data, 0)
    if magic != MAGIC or version != VERSION or slot_count == 0 or slot_count > MAX_SLOTS:
        return bytes(data)
    header_size = 512 if slot_count <= 11 else 1024
    if len(data) < header_size:
        return bytes(data)
    struct.pack_into("<I", data, header_size - 8, BOOT_MAGIC)
    data[header_size - 4] = BOOT_SLOT_DISABLED
    return bytes(data)


def patch_boot_slot_disabled(bin_path):
    """Tat boot greeting tai cho trong file sound_bank.bin, giu nguyen PCM."""
    if not bin_path or not os.path.exists(bin_path):
        return False
    with open(bin_path, "rb") as f:
        raw = f.read()
    patched = disable_boot_in_binary_bytes(raw)
    if patched == raw:
        return False
    with open(bin_path, "wb") as f:
        f.write(patched)
    return True


def _esptool_cmd_prefix(esptool):
    if not esptool:
        return []
    if os.path.exists(esptool):
        return [esptool]
    if '"' in esptool:
        try:
            parts = shlex.split(esptool)
            if parts:
                return parts
        except ValueError:
            pass
    return [esptool]


def detect_flash_variant(port=None, baud="460800"):
    """Doc app partition 128KB tren ESP32-C3 de nhan dien Ban 1 / Ban 2."""
    esptool = find_esptool()
    if not esptool:
        return None, "Khong tim thay esptool"
    ports = [port] if port else [p["port"] for p in detect_esp32_ports()]
    if not ports:
        return None, "Khong tim thay cong USB ESP32"
    last_err = "Khong doc duoc flash"
    probe = os.path.join(tempfile.gettempdir(), f"_duck_fw_probe_{os.getpid()}.bin")
    for target in ports:
        try:
            if os.path.exists(probe):
                os.remove(probe)
            cmd = _esptool_cmd_prefix(esptool) + [
                "--chip", "esp32c3", "--port", target, "--baud", str(baud),
                "read_flash", FLASH_PROBE_OFFSET, hex(FLASH_PROBE_SIZE), probe,
            ]
            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25
            )
            if os.path.exists(probe):
                with open(probe, "rb") as f:
                    raw = f.read()
                try:
                    os.remove(probe)
                except OSError:
                    pass
                if res.returncode == 0 and len(raw) >= 16:
                    variant = detect_variant_in_bytes(raw)
                    if variant in ("ban_1_no_wifi", "ban_2_smart_wifi"):
                        return variant, target
                    return "unknown", target
            last_err = (res.stderr or res.stdout or "read_flash that bai").strip()[-160:]
        except Exception as e:
            last_err = str(e)
    return None, last_err


def find_esptool():
    """Tìm đường dẫn esptool trên máy tính"""
    # 0. Ưu tiên esptool.exe đi kèm ngay trong thư mục tools (100% độc lập, không cần Python)
    local_tool = os.path.join(SCRIPT_DIR, "esptool.exe")
    if os.path.exists(local_tool):
        return local_tool

    # 1. Thử gọi trực tiếp từ PATH
    for cmd in ["esptool.exe", "esptool", "esptool.py"]:
        try:
            res = subprocess.run([cmd, "version"], capture_output=True, text=True)
            if res.returncode == 0:
                return cmd
        except Exception:
            pass

    # 2. Tìm trong PlatformIO penv
    pio_py = os.path.expanduser("~/.platformio/penv/Scripts/python.exe")
    pio_esptool = os.path.expanduser("~/.platformio/packages/tool-esptoolpy/esptool.py")
    if os.path.exists(pio_py) and os.path.exists(pio_esptool):
        return f'"{pio_py}" "{pio_esptool}"'

    # 3. Tìm trong Python Scripts
    python_dir = os.path.dirname(sys.executable)
    cand = os.path.join(python_dir, "Scripts", "esptool.exe")
    if os.path.exists(cand):
        return cand

    return None

def detect_esp32_ports():
    """Tự động tìm các cổng COM USB phù hợp cho ESP32-C3 (loại bỏ COM1 và Bluetooth)."""
    ports = []

    # 1. Thử dùng pyserial nếu có sẵn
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

    # 2. Fallback trên Windows dùng PowerShell CIM/WMI (không cần cài thêm thư viện)
    if sys.platform.startswith("win"):
        try:
            import json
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
                import re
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


def flash_to_esp32_with_log(bin_path=OUTPUT_BIN, port=None):
    """Nạp file binary vào phân vùng Flash 0x1E0000 của ESP32-C3 và trả về (ok, used_port, log_text)."""
    logs = []
    if not os.path.exists(bin_path):
        logs.append(f"[-] Không tìm thấy file {bin_path}! Đang tạo lại...")
        build_sound_bank_binary(bin_path)

    esptool = find_esptool()
    if not esptool:
        msg = "Không tìm thấy công cụ esptool trên máy!"
        logs.append(f"[!] {msg}")
        return False, None, "\n".join(logs)

    candidate_ports = [port] if port else [p["port"] for p in detect_esp32_ports()]
    if not candidate_ports:
        candidate_ports = [None]

    for target_port in candidate_ports:
        cmd = _esptool_cmd_prefix(esptool) + ["--chip", "esp32c3"]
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
            else:
                logs.append(f"[-] Cổng {target_port or 'Auto'} không phải ESP32-C3 hoặc nạp thất bại (code {res.returncode}).")
        except Exception as e:
            err_msg = f"[-] Lỗi khi gọi esptool trên {target_port or 'Auto'}: {e}"
            print(err_msg)
            logs.append(err_msg)

    return False, None, "\n".join(logs)


def flash_to_esp32(bin_path=OUTPUT_BIN, port=None):
    """Nạp file binary vào phân vùng Flash 0x1E0000 của ESP32-C3"""
    ok, _, _ = flash_to_esp32_with_log(bin_path=bin_path, port=port)
    return ok

def main():
    parser = argparse.ArgumentParser(description="ESP32-C3 Sound Bank Builder & Flasher")
    parser.add_argument("--build", action="store_true", help="Chỉ tạo file sound_bank.bin")
    parser.add_argument("--flash", action="store_true", help="Nạp sound_bank.bin vào ESP32-C3")
    parser.add_argument("--port", type=str, default=None, help="Cổng COM (ví dụ: COM3)")
    parser.add_argument("--output", type=str, default=OUTPUT_BIN, help="Đường dẫn file .bin xuất ra")

    args = parser.parse_args()

    if args.flash:
        variant, info = detect_flash_variant(port=args.port)
        print(f"[*] Nhan dien firmware trong mach: {variant or 'khong ro'} ({info})")
        build_variant = variant if variant in ("ban_1_no_wifi", "ban_2_smart_wifi") else "ban_2_smart_wifi"
        build_sound_bank_for_variant(args.output, variant=build_variant)
        flash_to_esp32(args.output, args.port)
    else:
        build_sound_bank_binary(args.output)
        print("\n💡 GỢI Ý:")
        print("  - Để nạp vào còi xe, cắm cáp Type-C và chạy lệnh: python build_sound_bank.py --flash")
        print("  - Hoặc mở file Audio_Studio.html trên trình duyệt Chrome để nạp bằng giao diện đồ họa.")

if __name__ == "__main__":
    main()
