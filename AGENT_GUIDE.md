# AGENT_GUIDE.md — Ground Truth Specification

> **Repo hiện tại là Sự Thật Duy Nhất (Ground Truth).** Mọi thay đổi phải đối chiếu mã nguồn thực tế, không giả định thông số phần cứng hay thư viện.

## 1. Phần cứng & môi trường
- Vi điều khiển: **ESP32-C3 Super Mini** (RISC-V 160MHz, Flash 4MB, SRAM 320KB).
- Framework: PlatformIO + Arduino-ESP32 (`platformio.ini`), 2 môi trường:
  - `ban_1_no_wifi` (`ENABLE_WIFI=0`): Standalone cấp nguồn trực tiếp 12V theo nhịp xi nhan/phanh, không WiFi/LwIP, Fast Boot < 1ms.
  - `ban_2_smart_wifi` (`ENABLE_WIFI=1`): Nguồn sau khóa ACC, 3 kênh trigger Active HIGH, WiFi SoftAP `COI-XE-SMART` mặc định TẮT.
- Audio Engine dùng chung:
  - `AUDIO_PIN` = **GPIO3**, LEDC PWM 8-bit @ **156.25 kHz** qua lọc RC **1 kΩ + 100 nF (104)** → PAM8403.
  - `LED_PIN` = **GPIO8** (Active LOW, sáng khi đang phát).
  - `BOOT_PIN` = **GPIO9** (Active LOW, INPUT_PULLUP).
  - `ban_1_no_wifi`: `EXT_BUTTON_PIN` = **GPIO1** (nút phụ tay lái, nhấn nhả 35–1500ms để đổi slot).
  - `ban_2_smart_wifi`: `TRIG_1_PIN` = **GPIO1** (Xi nhan), `TRIG_2_PIN` = **GPIO2** (Phanh/Stop), `TRIG_3_PIN` = **GPIO4** (Số lùi/Nút phụ); chống dội 15ms; nhấn giữ `BOOT` ≥ 3000ms để bật WiFi SoftAP (không lưu trạng thái, tự tắt sau 120s timeout).
- Bộ nhớ âm thanh:
  - Phân vùng `littlefs` tại `0x1E0000` (2.06 MB), đọc gói `sound_bank.bin` qua `esp_partition_mmap` (magic `0x4B435544`, version 1, tối đa 20 slot, mẫu 4000–48000 Hz).
  - Fallback PROGMEM: `PRELOADED_SOUNDS[]` trong `include/sound_bank.h` (`SOUND_BANK_COUNT = 5`).
- Lưu NVS:
  - `ban_1_no_wifi`: namespace `coi_config`, key `slot` + RTC SRAM `rtc_saved_slot`.
  - `ban_2_smart_wifi`: namespace `coi_config`, keys `ch0_slot`, `ch0_mode`, `ch1_slot`, `ch1_mode`, `ch2_slot`, `ch2_mode` (mode `0` = 1 lần, `1` = lặp liên tục khi giữ HIGH).

## 2. Web & Công cụ nạp (nguồn phát hành: `release/GIAO KHACH/`)
- Cấu trúc giao khách: `huong-dan.html` (hướng dẫn hoàn chỉnh duy nhất), `nap_tieng_coi.bat` (thư mục gốc), `01_NAP_NHAC_NHANH/` (gộp `index.html`, `convert_audio.py`, `build_sound_bank.py`, `esptool.exe`, `esptool-bundle.js`, `sound_bank.bin`, `sounds_sample/`, `sounds_input/`), `04_TAI_LIEU_KY_THUAT/` (`HUONG_DAN_SU_DUNG.txt`).
- Công cụ nội bộ thuần: `tools/` (`build_sound_bank.py`, `convert_audio.py`, `nap_tieng_coi.bat`, `nap_firmware.py`, `nap_firmware.bat`); không chứa âm thanh/HTML khách hàng trùng lặp.
- GitHub Pages: `https://phamngocty.github.io/duck-cop/` (Studio Web Serial) và `https://phamngocty.github.io/duck-cop/huong-dan.html` (Cẩm nang khách).
- Nạp âm thanh: `index.html` (Web Serial lọc `ESP_SERIAL_FILTERS` + nút Tự Dò & Nạp `esptool` khi chạy local), `convert_audio.py` (server local, `SO_EXCLUSIVEADDRUSE`, `/api/ports`, `/api/flash`), `build_sound_bank.py` (`detect_esp32_ports`, `flash_to_esp32_with_log`), `nap_tieng_coi.bat` (hỗ trợ `python`/`py -3`, fallback Online + nạp offline `esptool.exe` tự dò cổng USB ESP32).

## 3. Quy trình bắt buộc
- Chạy `bash .agent/scripts/verify-harness.sh` (qua Git Bash) trước khi báo hoàn thành.
- Không dùng suppression comments hoặc ghi chú vá tạm.
- Đồng bộ các bản sao `release/GIAO KHACH/`, `tools/`, `docs/` khi sửa công cụ/HTML.
- Không commit `__pycache__/`, `.pio/`.
