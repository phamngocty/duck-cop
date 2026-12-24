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
import wave
import json
import socket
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
SAMPLE_DIR = os.path.join(CUSTOMER_DIR, "sounds_sample") if os.path.isdir(os.path.join(CUSTOMER_DIR, "sounds_sample")) else os.path.join(SCRIPT_DIR, "sounds_sample")
INPUT_DIR = os.path.join(CUSTOMER_DIR, "sounds_input") if os.path.isdir(os.path.join(CUSTOMER_DIR, "sounds_input")) else os.path.join(SCRIPT_DIR, "sounds_input")
HTML_PATH = os.path.join(CUSTOMER_DIR, "index.html") if os.path.exists(os.path.join(CUSTOMER_DIR, "index.html")) else os.path.join(SCRIPT_DIR, "index.html")
OUTPUT_BIN = os.path.join(CUSTOMER_DIR, "sound_bank.bin") if os.path.isdir(CUSTOMER_DIR) else os.path.join(SCRIPT_DIR, "sound_bank.bin")

os.makedirs(SAMPLE_DIR, exist_ok=True)
os.makedirs(INPUT_DIR, exist_ok=True)

try:
    import build_sound_bank
except ImportError:
    sys.path.insert(0, SCRIPT_DIR)
    import build_sound_bank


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
            self.end_headers()
            self.wfile.write(content)
            return

        elif path == "/esptool-bundle.js":
            bundle_path = os.path.join(SCRIPT_DIR, "esptool-bundle.js")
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

        elif path == "/api/ports":
            ports = build_sound_bank.detect_esp32_ports()
            self._send_json_response(200, {"success": True, "ports": ports})
            return

        else:
            self.send_error(404, "Endpoint not found")

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/save_slot":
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
                build_sound_bank.build_sound_bank_binary(OUTPUT_BIN)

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

                success, used_port, log_text = build_sound_bank.flash_to_esp32_with_log(OUTPUT_BIN, port=port)
                if success:
                    self._send_json_response(200, {
                        "success": True,
                        "port": used_port,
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
        build_sound_bank.build_sound_bank_binary(OUTPUT_BIN)
    elif len(sys.argv) > 1 and sys.argv[1] == "--flash":
        build_sound_bank.build_sound_bank_binary(OUTPUT_BIN)
        build_sound_bank.flash_to_esp32(OUTPUT_BIN)
    else:
        start_gui_server()


if __name__ == "__main__":
    main()
