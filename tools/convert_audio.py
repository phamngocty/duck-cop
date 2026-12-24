#!/usr/bin/env python3
"""
===============================================================================
AUDIO STUDIO WEB SERVER & CONVERTER FOR ESP32-C3 SPEED FX HORN (TOOLS)
===============================================================================
- Giao diện trực quan đồ họa sóng âm (Waveform Visualizer)
- Cắt tỉa (Trim start/end), điều chỉnh tốc độ, chuẩn hóa âm lượng (Normalize)
- Đóng gói Sound Bank thành sound_bank.bin và nạp thẳng qua USB
- Là công cụ nội bộ: đọc/ghi âm thanh tham chiếu trong release/GIAO KHACH
===============================================================================
"""

import sys
import os
import time
import wave
import json
import socket
import tempfile
import webbrowser
import mimetypes
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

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
TOOLS_DIR = APP_DIR
GUIDE_PATH = os.path.join(CUSTOMER_DIR, "huong-dan.html")
SAMPLE_DIR = os.path.join(AUDIO_DIR, "sounds_sample") if os.path.isdir(os.path.join(AUDIO_DIR, "sounds_sample")) else os.path.join(SCRIPT_DIR, "sounds_sample")
INPUT_DIR = os.path.join(AUDIO_DIR, "sounds_input") if os.path.isdir(os.path.join(AUDIO_DIR, "sounds_input")) else os.path.join(SCRIPT_DIR, "sounds_input")
HTML_PATH = os.path.join(APP_DIR, "index.html") if os.path.exists(os.path.join(APP_DIR, "index.html")) else os.path.join(SCRIPT_DIR, "index.html")
OUTPUT_BIN = os.path.join(TOOLS_DIR, "sound_bank.bin") if os.path.isdir(TOOLS_DIR) else os.path.join(SCRIPT_DIR, "sound_bank.bin")
BOOT_CFG_PATH = os.path.join(TOOLS_DIR, "boot_config.json") if os.path.isdir(TOOLS_DIR) else os.path.join(SCRIPT_DIR, "boot_config.json")
CH_CFG_PATH = os.path.join(TOOLS_DIR, "ch_config.json") if os.path.isdir(TOOLS_DIR) else os.path.join(SCRIPT_DIR, "ch_config.json")

os.makedirs(SAMPLE_DIR, exist_ok=True)
os.makedirs(INPUT_DIR, exist_ok=True)

try:
    import build_sound_bank
except ImportError:
    sys.path.insert(0, SCRIPT_DIR)
    import build_sound_bank


def load_boot_config():
    default_slot = build_sound_bank.default_greeting_slot(build_sound_bank.build_slot_manifest())
    if default_slot == build_sound_bank.BOOT_SLOT_DISABLED:
        default_slot = 5
    cfg = {"enabled": True, "slot": int(default_slot)}
    try:
        with open(BOOT_CFG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            if isinstance(data.get("enabled"), bool):
                cfg["enabled"] = data["enabled"]
            if isinstance(data.get("slot"), int) and data["slot"] >= 0:
                cfg["slot"] = data["slot"]
    except Exception:
        pass
    return cfg


def save_boot_config(enabled, slot):
    cfg = {"enabled": bool(enabled), "slot": int(slot)}
    try:
        with open(BOOT_CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except Exception:
        pass
    return cfg


def detect_flash_variant(port=None, baud="460800"):
    return build_sound_bank.detect_flash_variant(port=port, baud=baud)


def load_ch_config():
    cfg = {
        "slots": list(build_sound_bank.DEFAULT_CH_SLOTS),
        "modes": list(build_sound_bank.DEFAULT_CH_MODES),
        "ver": int(time.time()) & 0xFFFFFFFF or 1,
    }
    try:
        with open(CH_CFG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            slots = data.get("slots")
            modes = data.get("modes")
            if isinstance(slots, list) and len(slots) == 3:
                cfg["slots"] = [int(v) for v in slots]
            if isinstance(modes, list) and len(modes) == 3:
                cfg["modes"] = [1 if int(v) else 0 for v in modes]
            if isinstance(data.get("ver"), int) and data["ver"] > 0:
                cfg["ver"] = data["ver"]
    except Exception:
        pass
    return cfg


def save_ch_config(slots, modes):
    prev = load_ch_config()
    ver = (int(prev.get("ver", 0)) + 1) & 0xFFFFFFFF
    if ver == 0:
        ver = 1
    cfg = {
        "slots": [int(slots[0]), int(slots[1]), int(slots[2])],
        "modes": [1 if int(modes[0]) else 0, 1 if int(modes[1]) else 0, 1 if int(modes[2]) else 0],
        "ver": ver,
    }
    try:
        with open(CH_CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except Exception:
        pass
    return cfg


def rebuild_bank_with_boot():
    cfg = load_boot_config()
    ch_cfg = load_ch_config()
    greet_slot = cfg["slot"] if cfg["enabled"] else build_sound_bank.BOOT_SLOT_DISABLED
    build_sound_bank.build_sound_bank_binary(
        OUTPUT_BIN,
        greeting_slot=greet_slot,
        ch_slots=ch_cfg["slots"],
        ch_modes=ch_cfg["modes"],
        ch_ver=ch_cfg["ver"],
    )
    return cfg


def make_ban1_flash_copy(bin_path):
    """Tạo bản sao tạm đã tắt tiếng chào cho Bản 1, không sửa file gốc."""
    with open(bin_path, "rb") as f:
        patched = build_sound_bank.disable_boot_in_binary_bytes(f.read())
    fd, tmp_path = tempfile.mkstemp(prefix="sound_bank_ban1_", suffix=".bin")
    os.close(fd)
    with open(tmp_path, "wb") as f:
        f.write(patched)
    return tmp_path


def write_wav(file_path, pcm_bytes, sample_rate=16000):
    with wave.open(file_path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(sample_rate)
        w.writeframes(bytes(pcm_bytes))


class AudioStudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        sys.stdout.write(f"[Studio Web] {args[0]} {args[1]}\n")

    def _send_json_response(self, status_code, payload):
        response_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(response_bytes)
        try:
            self.wfile.flush()
        except Exception:
            pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path in ["/", "/index.html"]:
            target_html = HTML_PATH if os.path.exists(HTML_PATH) else os.path.join(SCRIPT_DIR, "index.html")
            if not os.path.exists(target_html):
                self.send_error(404, "index.html not found")
                return
            with open(target_html, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)
            return

        elif path in ["/huong-dan.html", "/04_TAI_LIEU_KY_THUAT/huong-dan.html"]:
            guide_path = GUIDE_PATH
            if not os.path.exists(guide_path):
                self.send_error(404, "huong-dan.html not found")
                return
            with open(guide_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)
            return

        elif path == "/esptool-bundle.js":
            bundle_path = os.path.join(TOOLS_DIR, "esptool-bundle.js")
            if not os.path.exists(bundle_path):
                self.send_error(404, "esptool-bundle.js not found")
                return
            with open(bundle_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(content)
            return

        elif path == "/api/audio_file":
            filename = query.get("name", [""])[0]
            if not filename:
                self.send_error(400, "Missing filename")
                return

            clean_name = os.path.basename(filename)
            file_path = os.path.join(INPUT_DIR, clean_name)
            if not os.path.exists(file_path):
                file_path = os.path.join(SAMPLE_DIR, clean_name)
            if not os.path.exists(file_path):
                self.send_error(404, f"File {clean_name} not found")
                return

            mime_type, _ = mimetypes.guess_type(file_path)
            if not mime_type:
                mime_type = "audio/wav"
            with open(file_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mime_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(content)
            return

        elif path == "/api/list_slots":
            slots_data = []
            for i in range(20):
                fpath, name = build_sound_bank.find_slot_file(i)
                slots_data.append({
                    "slot": i,
                    "name": name,
                    "filename": os.path.basename(fpath) if fpath else "",
                    "is_custom": (fpath is not None and "sounds_input" in fpath)
                })
            self._send_json_response(200, {"success": True, "slots": slots_data})
            return

        elif path == "/api/boot_config":
            cfg = load_boot_config()
            self._send_json_response(200, {"success": True, "enabled": cfg["enabled"], "slot": cfg["slot"]})
            return

        elif path == "/api/ch_config":
            ch_cfg = load_ch_config()
            self._send_json_response(200, {"success": True, "slots": ch_cfg["slots"], "modes": ch_cfg["modes"], "ver": ch_cfg["ver"]})
            return

        elif path == "/api/ports":
            ports = build_sound_bank.detect_esp32_ports()
            self._send_json_response(200, {"success": True, "ports": ports})
            return

        elif path == "/api/detect_variant":
            port = query.get("port", [None])[0]
            variant, info = detect_flash_variant(port=port, baud=query.get("baud", ["460800"])[0])
            self._send_json_response(200, {"success": bool(variant), "variant": variant, "port": info})
            return

        else:
            self.send_error(404, "Endpoint not found")

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/save_boot":
            try:
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length) if content_length > 0 else b"{}"
                data = json.loads(body.decode("utf-8"))
                enabled = bool(data.get("enabled", True))
                slot = int(data.get("slot", 5))
                manifest = build_sound_bank.build_slot_manifest()
                num_slots = max(manifest.keys()) + 1 if manifest else 0
                if slot < 0 or (num_slots and slot >= num_slots):
                    self._send_json_response(400, {"success": False, "error": "Invalid greeting slot"})
                    return
                save_boot_config(enabled, slot)
                rebuild_bank_with_boot()
                msg = f"Đã lưu tiếng chào: {'Slot ' + str(slot) if enabled else 'TẮT'} vào sound_bank.bin!"
                self._send_json_response(200, {"success": True, "enabled": enabled, "slot": slot, "message": msg})
            except Exception as e:
                self._send_json_response(500, {"success": False, "error": str(e)})

        elif parsed.path == "/api/save_ch":
            try:
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length) if content_length > 0 else b"{}"
                data = json.loads(body.decode("utf-8"))
                manifest = build_sound_bank.build_slot_manifest()
                num_slots = max(manifest.keys()) + 1 if manifest else 0
                cur = load_ch_config()
                slots = list(cur["slots"])
                modes = list(cur["modes"])
                in_slots = data.get("slots")
                in_modes = data.get("modes")
                if isinstance(in_slots, list) and len(in_slots) == 3:
                    slots = [int(v) for v in in_slots]
                if isinstance(in_modes, list) and len(in_modes) == 3:
                    modes = [1 if int(v) else 0 for v in in_modes]
                for sv in slots:
                    if sv < 0 or (num_slots and sv >= num_slots):
                        self._send_json_response(400, {"success": False, "error": "Invalid trigger slot"})
                        return
                ch_cfg = save_ch_config(slots, modes)
                rebuild_bank_with_boot()
                self._send_json_response(200, {
                    "success": True,
                    "slots": ch_cfg["slots"],
                    "modes": ch_cfg["modes"],
                    "ver": ch_cfg["ver"],
                    "message": "Da luu 3 kenh TRIG vao sound_bank.bin!",
                })
            except Exception as e:
                self._send_json_response(500, {"success": False, "error": str(e)})

        elif parsed.path == "/api/save_slot":
            try:
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length)
                data = json.loads(body.decode("utf-8"))

                slot_idx = int(data.get("slot", 0))
                if slot_idx < 0 or slot_idx >= 20:
                    self._send_json_response(400, {"success": False, "error": "Slot index must be 0-19"})
                    return

                pcm_data = data.get("pcm", [])
                sample_rate = int(data.get("sample_rate", 16000))
                if not pcm_data:
                    self._send_json_response(400, {"success": False, "error": "No PCM data provided"})
                    return

                target_wav = os.path.join(INPUT_DIR, f"slot{slot_idx}.wav")
                write_wav(target_wav, pcm_data, sample_rate)
                rebuild_bank_with_boot()

                self._send_json_response(200, {
                    "success": True,
                    "slot": slot_idx,
                    "length": len(pcm_data),
                    "sample_rate": sample_rate,
                    "message": f"Đã lưu thành công vào Slot {slot_idx} và cập nhật sound_bank.bin!"
                })
            except Exception as e:
                self._send_json_response(500, {"success": False, "error": str(e)})

        elif parsed.path == "/api/flash":
            try:
                import base64
                content_length = int(self.headers.get("Content-Length", 0))
                port = None
                if content_length > 0:
                    body = self.rfile.read(content_length)
                    data = json.loads(body.decode("utf-8"))
                    port = data.get("port") or None
                    bin_b64 = data.get("bin_base64")
                    if bin_b64:
                        with open(OUTPUT_BIN, "wb") as bf:
                            bf.write(base64.b64decode(bin_b64))

                variant, _src = detect_flash_variant(port=port)
                if not bin_b64 and not os.path.exists(OUTPUT_BIN):
                    rebuild_bank_with_boot()
                flash_bin = OUTPUT_BIN
                tmp_bin = None
                if variant == "ban_1_no_wifi":
                    # Ban 1 khong co WiFi/TRIG/boot greeting: tat boot greet tren ban sao tam
                    tmp_bin = make_ban1_flash_copy(OUTPUT_BIN)
                    flash_bin = tmp_bin
                try:
                    success, used_port, log_text = build_sound_bank.flash_to_esp32_with_log(flash_bin, port=port)
                finally:
                    if tmp_bin and os.path.exists(tmp_bin):
                        try:
                            os.remove(tmp_bin)
                        except OSError:
                            pass
                if success:
                    self._send_json_response(200, {
                        "success": True,
                        "port": used_port,
                        "variant": variant,
                        "log": log_text,
                        "message": f"Nạp còi xe thành công qua cổng {used_port or 'Auto'}!"
                    })
                else:
                    self._send_json_response(500, {
                        "success": False,
                        "port": used_port,
                        "log": log_text,
                        "error": "Không tìm thấy ESP32-C3 hoặc nạp thất bại. Kiểm tra cáp USB Type-C (cáp data) và thử lại."
                    })
            except Exception as e:
                self._send_json_response(500, {"success": False, "error": str(e)})

        else:
            self.send_error(404, "Endpoint not found")


def start_gui_server(port=8765):
    for p in range(port, port + 20):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                s.bind(("127.0.0.1", p))
                port = p
                break
        except OSError:
            continue

    server_address = ("127.0.0.1", port)
    httpd = HTTPServer(server_address, AudioStudioHandler)
    url = f"http://127.0.0.1:{port}"

    print("=" * 65)
    print("🦆 CÒI XE ESP32-C3 - GIAO DIỆN TÙY CHỈNH ÂM THANH (AUDIO STUDIO)")
    print("=" * 65)
    print(f"[+] Máy chủ đang chạy tại: {url}")
    print("[+] Tự động mở trình duyệt web...")
    print("[+] Nhấn Ctrl+C trong cửa sổ này để dừng máy chủ khi hoàn tất.")
    print("=" * 65)

    webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Đã đóng Audio Studio. Chúc bạn một ngày tốt lành!")
        httpd.server_close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--build":
        rebuild_bank_with_boot()
    elif len(sys.argv) > 1 and sys.argv[1] == "--flash":
        variant, info = detect_flash_variant()
        print(f"[*] Nhận diện firmware trong mạch: {variant or 'không rõ'} ({info})")
        rebuild_bank_with_boot()
        flash_bin = OUTPUT_BIN
        tmp_bin = None
        if variant == "ban_1_no_wifi":
            tmp_bin = make_ban1_flash_copy(OUTPUT_BIN)
            flash_bin = tmp_bin
        try:
            build_sound_bank.flash_to_esp32(flash_bin)
        finally:
            if tmp_bin and os.path.exists(tmp_bin):
                try:
                    os.remove(tmp_bin)
                except OSError:
                    pass
    else:
        start_gui_server()


if __name__ == "__main__":
    main()
