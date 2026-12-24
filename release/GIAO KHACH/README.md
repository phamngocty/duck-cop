# 🦆 CÒI XE ESP32-C3 SPEED FX — HƯỚNG DẪN KHÁCH HÀNG

**Tác giả / Kênh:** TỰ LÀM ĐIỆN TỬ (Phạm Ngọc Tỷ) • **Phiên bản:** v2.0.0

> Gói này chứa mọi thứ bạn cần để đổi tiếng còi và cấu hình còi xe ESP32-C3:
> Web Studio (GitHub Pages), công cụ nạp offline Windows, 18 âm mặc định,
> 18 file âm thanh mẫu và hướng dẫn chi tiết.

---

## 🚀 Bắt đầu trong 30 giây (không cần cài đặt)

1. Cắm **cáp USB Type-C truyền dữ liệu** từ còi xe vào máy tính hoặc điện thoại Android (qua cáp OTG).
2. Mở trình duyệt **Google Chrome** hoặc **Microsoft Edge**.
3. Truy cập **`https://phamngocty.github.io/duck-cop/`** (hoặc nhấp đúp **`nap_tieng_coi.bat`** để dùng bản offline).
4. Chọn tiếng → bấm **⚡ Nạp Còi Xe (Web Serial)** → chọn cổng **USB Serial Device** của ESP32-C3 → nạp xong trong 3 giây.
5. Muốn tải âm mới miễn phí? Vào **`https://tiengdong.com/`** → tải MP3/WAV → bấm **Đổi bằng file MP3/WAV** trong Web Studio.

> ⚠️ Dùng cáp **truyền dữ liệu (data)**. Nếu hộp thoại không hiện cổng, giữ nút **BOOT** trên mạch còi rồi cắm lại cáp.

---

## 📁 Thư mục giao khách (`GIAO KHACH/`) có gì?

| File / Thư mục | Công dụng |
| :--- | :--- |
| **`nap_tieng_coi.bat`** | Nhấp đúp để nạp còi ngay (mở Web Studio cục bộ hoặc nạp offline `sound_bank.bin`) |
| **`huong-dan.html`** | Hướng dẫn hoàn chỉnh duy nhất (bắt đầu nhanh, lắp đặt, Bản 1/Bản 2, âm chào, 18 âm, Web Studio, offline, sự cố, FAQ) |
| **`01_NAP_NHAC_NHANH/`** | Gộp Web Studio + công cụ + âm mẫu: `index.html`, `convert_audio.py`, `build_sound_bank.py`, `esptool.exe`, `esptool-bundle.js`, `sound_bank.bin`, `boot_config.json`, `sounds_sample/`, `sounds_input/` |

Bạn **không cần** đụng vào các file `.py`, `.js`, `.exe` — chỉ làm theo 3 cách dưới đây.

---

## 🛠️ 3 cách sử dụng còi xe

### Cách 1 — Nạp trực tuyến 1-Click (khuyên dùng, không cần cài gì)
1. Mở `https://phamngocty.github.io/duck-cop/` bằng Chrome hoặc Edge.
2. Chọn Slot **0–17** muốn đổi:
   - Bấm **🎵 Thư Viện Mẫu (9+)** để chọn tiếng có sẵn, hoặc
   - Bấm **Đổi bằng file MP3/WAV** để tải bài hát của bạn lên.
   - Chưa có file? Tải âm thanh MP3/WAV miễn phí tại **`https://tiengdong.com/`** rồi tải lên Studio.
3. Kéo chuột trên biểu đồ sóng âm để cắt đoạn ưng ý; chỉnh âm lượng; bấm nghe thử.
4. Cắm cáp USB Type-C từ còi xe vào máy tính / OTG Android.
5. Bấm **⚡ Nạp Còi Xe (Web Serial)** → chọn cổng **USB Serial Device** → chờ 3 giây.
6. Rút cáp, bật khóa xe và thử tiếng mới.

### Cách 2 — Nạp offline trên Windows (khi không có mạng)
1. Cắm cáp USB Type-C từ còi xe vào máy tính.
2. Nhấp đúp **`nap_tieng_coi.bat`** ngay thư mục `GIAO KHACH`:
   - Máy có Python 3 → tự mở Web Studio cục bộ tại `http://127.0.0.1:<cổng>` → bấm **⚡ Nạp Còi Xe (Web Serial)** hoặc **🛠️ Tự Dò & Nạp (esptool)**.
   - Máy chưa có Python → tự mở link Online, và hỏi có nạp thẳng `sound_bank.bin` qua `esptool.exe` không (bấm `Y`).
3. **Cách thả file nhanh:** thả file nhạc vào `01_NAP_NHAC_NHANH/sounds_input`, đổi tên `slot0.wav`, `slot1.wav`, … rồi chạy `nap_tieng_coi.bat`.

### Cách 3 — Đổi tiếng trực tiếp trên xe (không cần máy tính/điện thoại)
- **Bản 1 — `ban_1_no_wifi` (nguồn 12V theo nhịp xi nhan/phanh):**
  - Bật chìa khóa xe → nhấn nhả nhanh **nút phụ trên tay lái** (35ms – 1.5s) → còi nhảy xoay vòng `Slot 0 → Slot 1 → … → Slot cuối → Slot 0`, phát thử và tự lưu nhớ.
- **Bản 2 — `ban_2_smart_wifi` (nguồn sau khóa ACC, 3 kênh Xi nhan / Phanh / Số lùi):**
  - **Âm thanh chào khởi động:** khi bật chìa khóa (không kênh nào HIGH), còi phát âm chào (mặc định Slot 5 — "Chào khởi CarPlay VF3"). Trên trang chính `index.html`, mục **👋 Âm thanh chào khởi động (Bản 2)**: bấm **🔊 Tiếng chào: BẬT/TẮT**, chọn **Slot 0–17**, bấm **▶ Nghe thử** → **💾 Lưu âm chào** → **⚡ Nạp Còi Xe** (local server lưu `boot_config.json` + rebuild `sound_bank.bin`), hoặc đổi trong WiFi Portal `192.168.4.1`.
  - **3 kênh TRIG (Bản 2):** mục **🔌 Cấu hình 3 kênh TRIG — Bản 2** chọn Slot cho `TRIG_1` (GPIO1 Xi nhan), `TRIG_2` (GPIO2 Phanh/Stop), `TRIG_3` (GPIO4 Số lùi/Nút phụ) → **💾 Lưu 3 kênh TRIG** → **⚡ Nạp Còi Xe**. Khi 1 kênh HIGH, nhấn nhả nhanh **BOOT 35ms–1500ms** để đổi slot riêng kênh đó + phát thử.
  - **Tự nhận diện Bản 1 / Bản 2 khi nạp:** đầu mỗi firmware có marker `DUCK_FW_BAN1` / `DUCK_FW_BAN2`; khi bấm nạp, công cụ đọc app partition `0x10000` để nhận diện. Bản 1 tự động tắt tiếng chào (`BOOT` = 255); Bản 2 nạp kèm cấu hình 3 kênh TRIG.
  - Khi 1 kênh đang điện (HIGH), nhấn nhả nhanh **BOOT** (35ms – 1.5s) để đổi slot riêng kênh đó (tự lưu NVS + phát thử).
  - Nhấn giữ **BOOT ≥ 3 giây** để bật/tắt WiFi **`COI-XE-SMART`** → mở `http://192.168.4.1` (Web Portal tích hợp trong firmware, không phải file `index.html`) để chọn Slot & Chế độ phát cho từng kênh, chọn **Âm thanh chào khởi động** và bấm **Test nghe thử**.

---

## 🔌 Lắp đặt lên xe máy (3 bước)

1. **Dây đỏ (+):** nối vào dây dương sau rơ-le xi nhan (hoặc còi zin / đèn phanh).
2. **Dây đen (−):** bắt vào ốc sườn kim loại xe (Mass).
3. **Củ loa:** gắn vị trí thoáng trong dàn áo (hốc mặt nạ / dưới yếm), miệng loa chúc nhẹ xuống đất để thoát nước.

> **Bản 2 (`ban_2_smart_wifi`):** 3 dây tín hiệu Active HIGH — `GPIO1` (Xi nhan), `GPIO2` (Phanh/Stop), `GPIO4` (Số lùi/Nút phụ).

---

## 🎵 18 âm mặc định (build từ `01_NAP_NHAC_NHANH/sounds_sample`)

Slot 0–4: 5 tiếng còi chuẩn (Vịt Chuẩn, Vịt Đơn, Vịt Đôi, Bò Rống, Cảnh Sát).  
Slot 5–17: 13 file mẫu còn lại — gồm **Slot 5: Chào khởi CarPlay VF3** (mặc định âm chào Bản 2), Dragon Wow, Hello Thằng Em, Hi Chào Cậu, Chó Sủa, Dê Cừu, Gà Gáy, Meme Wow, Vịt Quạc Thật, Động Cơ Siêu Xe, Xe Máy Chạy, Giọng Anh Ba Quá Vay, Yamate Kudasai.

---

## ❓ Xử lý sự cố nhanh

| Hiện tượng | Cách xử lý |
| :--- | :--- |
| Không thấy cổng COM nào | Dùng cáp **data**, thử cổng USB khác, giữ **BOOT** rồi cắm lại cáp. |
| Thấy COM1 / Bluetooth lẫn vào | Tick **“Chỉ hiện cổng USB ESP32”**, hoặc bấm **🛠️ Tự Dò & Nạp (esptool)**. |
| Nạp báo sai chip | Chọn lại cổng **USB Serial Device** khác (nếu máy cắm nhiều mạch ESP). |
| Web không mở cổng COM | Đừng mở file `file://`; dùng link GitHub Pages hoặc `nap_tieng_coi.bat`. |
| Còi bị câm sau khi nạp | Nạp lại Slot 0; firmware tự fallback về Slot 0 nếu dữ liệu lỗi. |

---

## 📞 Liên hệ & tài liệu

- 🌐 Web Studio nạp nhạc: `https://phamngocty.github.io/duck-cop/`
- 📖 Hướng dẫn kỹ thuật & sơ đồ: `https://phamngocty.github.io/duck-cop/huong-dan.html`
- 🌐 Tải âm thanh miễn phí: `https://tiengdong.com/`
- 👤 Tác giả / Kênh **TỰ LÀM ĐIỆN TỬ** (Phạm Ngọc Tỷ)

---
*Chúc bạn dùng còi xe vui vẻ và an toàn!*
