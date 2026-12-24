/**
 * ============================================================================
 * DUCK COP - COI XE ESP32-C3 SPEED FX (TU LAM DIEN TU)
 * Ho tro 2 phien ban phan cung trong cung 1 repo bang build_flags:
 *
 * 1) ENABLE_WIFI == 0: [env:ban_1_no_wifi]
 *    - Nguon 12V truc tiep (xi nhan / phanh), standalone 0% WiFi/LwIP
 *    - Boot < 1ms, tu dong phat lap lai (nghi 1500ms giua cac lan)
 *    - Nut BOOT (GPIO9) + nut phu (GPIO1): nhan nha 35ms..1500ms -> doi slot
 *    - Luu slot vao RTC SRAM + NVS (coi_config/slot)
 *
 * 2) ENABLE_WIFI == 1: [env:ban_2_smart_wifi]
 *    - Nguon 12V sau khoa ACC, 3 chan trigger Active HIGH:
 *        TRIG_1 (GPIO1 - Xi nhan)
 *        TRIG_2 (GPIO2 - Phanh / Stop)
 *        TRIG_3 (GPIO4 - So lui / Nut phu)
 *    - Moi kenh luu rieng NVS: chX_slot, chX_mode (0 = 1 lan, 1 = lap khi HIGH)
 *    - MAC DINH WiFi TAT khi bat khoa xe
 *    - Nhan giu BOOT (GPIO9) >= 3000ms -> bat WiFi SoftAP COI-XE-SMART (khong luu trang thai, tu tat sau 120s)
 *    - Nhan nha BOOT 35ms..1500ms khi 1 kenh HIGH -> doi slot kenh do + phat thu
 *
 * Audio Engine dung chung: include/duck_config.h + include/duck_audio.h + src/duck_audio.cpp
 * ============================================================================
 */

#include <Arduino.h>

#include "duck_audio.h"
#include "duck_config.h"

#if ENABLE_WIFI
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#endif

// ============================================================================
// BAN 1: STANDALONE NO WIFI (ENABLE_WIFI == 0)
// ============================================================================
#if ENABLE_WIFI == 0

static const char DUCK_FW_VARIANT[] = "DUCK_FW_BAN1";

static void keepFirmwareVariantMarker() {
    const volatile char* p = DUCK_FW_VARIANT;
    volatile char sink = p[0];
    (void)sink;
}

static void switchNextSound() {
    uint8_t next = (current_slot + 1) % total_active_slots;
    applySlot(next);

    Preferences prefs;
    if (prefs.begin("coi_config", false)) {
        prefs.putUChar("slot", current_slot);
        prefs.end();
    }

    updateTimerRate(isr_sample_rate);
    armPlayback(true);
}

static void checkButton() {
    static unsigned long press_start = 0;
    static bool is_pressed = false;

    bool btn_down = (digitalRead(BOOT_PIN) == LOW) || (digitalRead(EXT_BUTTON_PIN) == LOW);

    if (btn_down) {
        if (!is_pressed) {
            is_pressed = true;
            press_start = millis();
        }
    } else {
        if (is_pressed) {
            unsigned long duration = millis() - press_start;
            is_pressed = false;
            if (duration >= 35 && duration < 1500) {
                switchNextSound();
            }
        }
    }
}

void setup() {
    keepFirmwareVariantMarker();
    pinMode(BOOT_PIN, INPUT_PULLUP);
    pinMode(EXT_BUTTON_PIN, INPUT_PULLUP);
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    initAudioPwm();
    initSoundBank();

    uint8_t slot_to_play = 0;
    if (rtc_valid && rtc_saved_slot < total_active_slots) {
        slot_to_play = rtc_saved_slot;
    } else {
        Preferences prefs;
        if (prefs.begin("coi_config", true)) {
            slot_to_play = prefs.getUChar("slot", 0);
            prefs.end();
        }
        if (slot_to_play >= total_active_slots) slot_to_play = 0;
    }
    applySlot(slot_to_play);

    armPlayback(true);
    initHardwareTimer(isr_sample_rate);
}

void loop() {
    checkButton();
    delay(10);
}

#else // ENABLE_WIFI == 1

// ============================================================================
// BAN 2: SMART WIFI - NGUON SAU KHOA ACC, 3 DAY TRIGGER, SOFTAP COI-XE-SMART
// ============================================================================
static const char DUCK_FW_VARIANT[] = "DUCK_FW_BAN2";

static void keepFirmwareVariantMarker() {
    const volatile char* p = DUCK_FW_VARIANT;
    volatile char sink = p[0];
    (void)sink;
}

#define TRIG_DEBOUNCE_MS   15
#define BOOT_SHORT_MIN_MS  35
#define BOOT_SHORT_MAX_MS  1500
#define BOOT_LONG_MS       3000

static const uint8_t TRIG_PINS[3] = {TRIG_1_PIN, TRIG_2_PIN, TRIG_3_PIN};
static const char* CH_KEY_SLOT[3] = {"ch0_slot", "ch1_slot", "ch2_slot"};
static const char* CH_KEY_MODE[3] = {"ch0_mode", "ch1_mode", "ch2_mode"};
static const uint8_t DEFAULT_CH_SLOT[3] = {0, 1, 2};
static const uint8_t DEFAULT_CH_MODE[3] = {0, 0, 1};

static uint8_t ch_slot[3];
static uint8_t ch_mode[3];
static uint8_t boot_greet_slot = SOUND_BANK_BOOT_NONE;
static bool boot_greet_enabled = true;

static bool trig_state[3] = {false, false, false};
static bool trig_raw[3] = {false, false, false};
static unsigned long trig_raw_since[3] = {0, 0, 0};
static int active_loop_ch = -1;

static uint8_t clampSlot(int s) {
    if (s < 0 || s >= total_active_slots) return 0;
    return (uint8_t)s;
}

static void loadChannelConfig() {
    for (int i = 0; i < 3; i++) {
        ch_slot[i] = clampSlot(DEFAULT_CH_SLOT[i]);
        ch_mode[i] = DEFAULT_CH_MODE[i];
    }
    boot_greet_slot = (sound_bank_boot_slot < total_active_slots) ? sound_bank_boot_slot : SOUND_BANK_BOOT_NONE;
    boot_greet_enabled = true;

    uint32_t nvs_cfg_ver = 0;
    bool has_nvs = false;
    Preferences prefs;
    if (prefs.begin("coi_config", true)) {
        has_nvs = true;
        for (int i = 0; i < 3; i++) {
            uint8_t s = prefs.getUChar(CH_KEY_SLOT[i], ch_slot[i]);
            ch_slot[i] = clampSlot(s);
            uint8_t m = prefs.getUChar(CH_KEY_MODE[i], ch_mode[i]);
            ch_mode[i] = (m != 0) ? 1 : 0;
        }
        if (prefs.isKey("boot_ver")) {
            uint8_t bs = prefs.getUChar("boot_slot", boot_greet_slot);
            boot_greet_slot = (bs == SOUND_BANK_BOOT_NONE || bs < total_active_slots) ? bs : boot_greet_slot;
            boot_greet_enabled = prefs.getUChar("boot_en", 1) != 0;
        }
        nvs_cfg_ver = prefs.getUInt("ch_ver", 0);
        prefs.end();
    }

    if (sound_bank_ch_ver != 0 && (!has_nvs || nvs_cfg_ver != sound_bank_ch_ver)) {
        for (int i = 0; i < 3; i++) {
            ch_slot[i] = clampSlot(sound_bank_ch_slot[i]);
            ch_mode[i] = sound_bank_ch_mode[i] ? 1 : 0;
        }
        if (sound_bank_boot_slot < total_active_slots) {
            boot_greet_slot = sound_bank_boot_slot;
            boot_greet_enabled = true;
        } else if (sound_bank_boot_slot == SOUND_BANK_BOOT_NONE) {
            boot_greet_slot = (5 < total_active_slots) ? 5 : 0;
            boot_greet_enabled = false;
        }
        Preferences w;
        if (w.begin("coi_config", false)) {
            for (int i = 0; i < 3; i++) {
                w.putUChar(CH_KEY_SLOT[i], ch_slot[i]);
                w.putUChar(CH_KEY_MODE[i], ch_mode[i]);
            }
            w.putUChar("boot_slot", boot_greet_slot);
            w.putUChar("boot_en", boot_greet_enabled ? 1 : 0);
            w.putUChar("boot_ver", 1);
            w.putUInt("ch_ver", sound_bank_ch_ver);
            w.end();
        }
    }
}

static void saveBootConfig() {
    Preferences prefs;
    if (prefs.begin("coi_config", false)) {
        prefs.putUChar("boot_slot", boot_greet_slot);
        prefs.putUChar("boot_en", boot_greet_enabled ? 1 : 0);
        prefs.putUChar("boot_ver", 1);
        prefs.putUInt("ch_ver", sound_bank_ch_ver);
        prefs.end();
    }
}

static void saveChannelConfig(int ch) {
    Preferences prefs;
    if (prefs.begin("coi_config", false)) {
        prefs.putUChar(CH_KEY_SLOT[ch], ch_slot[ch]);
        prefs.putUChar(CH_KEY_MODE[ch], ch_mode[ch]);
        prefs.putUInt("ch_ver", sound_bank_ch_ver);
        prefs.end();
    }
}

static void initTriggers() {
    for (int i = 0; i < 3; i++) {
        pinMode(TRIG_PINS[i], INPUT_PULLDOWN);
        bool r = (digitalRead(TRIG_PINS[i]) == HIGH);
        trig_raw[i] = r;
        trig_state[i] = r;
        trig_raw_since[i] = millis();
    }
}

static int activeHighChannel() {
    for (int i = 0; i < 3; i++) {
        if (trig_state[i]) return i;
    }
    return -1;
}

static void testPlaySlot(uint8_t slot) {
    active_loop_ch = -1;
    startPlayback(slot, false);
}

static void checkTriggers() {
    unsigned long now = millis();
    for (int i = 0; i < 3; i++) {
        bool raw = (digitalRead(TRIG_PINS[i]) == HIGH);
        if (raw != trig_raw[i]) {
            trig_raw[i] = raw;
            trig_raw_since[i] = now;
        } else if (raw != trig_state[i] && (now - trig_raw_since[i]) >= TRIG_DEBOUNCE_MS) {
            trig_state[i] = raw;
            if (raw) {
                uint8_t slot = clampSlot(ch_slot[i]);
                if (ch_mode[i] == 1) {
                    active_loop_ch = i;
                    startPlayback(slot, true);
                } else {
                    active_loop_ch = -1;
                    startPlayback(slot, false);
                }
            } else {
                if (active_loop_ch == i) {
                    active_loop_ch = -1;
                    stopPlayback();
                }
            }
        }
    }
}

// ----------------------------------------------------------------------------
// WiFi SoftAP Portal (COI-XE-SMART @ 192.168.4.1)
// ----------------------------------------------------------------------------
static WebServer server(HTTP_PORT);
static DNSServer dnsServer;
static bool wifi_portal_active = false;
static unsigned long wifi_portal_start_ms = 0;
static bool portal_routes_ready = false;

static const char WEB_PORTAL_HTML[] PROGMEM = R"HTML(<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Duck Cop - COI-XE-SMART</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:16px;font-family:system-ui,sans-serif;background:#08162b;color:#e6f1ff}
h1{font-size:18px;margin:0 0 6px;color:#00f0aa}.sub{font-size:12px;color:#8ba3c7;margin-bottom:14px}
.card{background:#0d2242;border:1px solid #173766;border-radius:12px;padding:14px;margin-bottom:12px}
.card h2{font-size:14px;margin:0 0 10px}label{display:block;font-size:11px;color:#8ba3c7;margin:8px 0 4px}
select{width:100%;padding:9px;border-radius:8px;border:1px solid #27538c;background:#08162b;color:#e6f1ff;font-size:13px}
.row{display:flex;gap:8px;margin-top:12px}button{flex:1;padding:10px;border:0;border-radius:8px;font-weight:700;font-size:13px;cursor:pointer}
.save{background:#00f0aa;color:#08162b}.test{background:#2d7ff9;color:#fff}
.msg{font-size:12px;color:#00f0aa;margin-top:8px;min-height:16px}.hint{font-size:11px;color:#8ba3c7;line-height:1.5}
</style></head><body>
<h1>Duck Cop &mdash; COI-XE-SMART</h1>
<div class="sub">WiFi: <b>COI-XE-SMART</b> &middot; http://192.168.4.1 &middot; Giữ BOOT &ge; 3s để bật WiFi (tự tắt sau 2 phút)</div>
<div id="app">Đang tải cấu hình...</div>
<div class="hint">Nạp gói âm thanh mới (sound_bank.bin) qua Web Serial index.html hoặc esptool.exe tại địa chỉ 0x1E0000. WiFi mặc định TẮT khi bật chìa khóa và tự tắt sau 2 phút.</div>
<script>
const CH_NAMES=['Dây 1 (GPIO1 - Xi nhan)','Dây 2 (GPIO2 - Phanh/Stop)','Dây 3 (GPIO4 - Số lùi/Nút phụ)'];
let state=null;
async function loadState(){
  const r=await fetch('/api/status',{cache:'no-store'});state=await r.json();render();
}
function render(){
  const app=document.getElementById('app');app.innerHTML='';
  for(let ch=0;ch<3;ch++){
    const c=state.channels[ch];
    const card=document.createElement('div');card.className='card';
    let opts='';
    for(const s of state.slots){opts+=`<option value="${s.index}"${s.index===c.slot?' selected':''}>${s.index}: ${s.name}</option>`;}
    card.innerHTML=`<h2>${CH_NAMES[ch]}${c.high?' <span style="color:#00f0aa">[HIGH]</span>':''}</h2>
      <label>Âm thanh (Slot)</label><select id="slot${ch}">${opts}</select>
      <label>Chế độ phát</label><select id="mode${ch}">
        <option value="0"${c.mode===0?' selected':''}>0 - Phát 1 lần khi kích hoạt</option>
        <option value="1"${c.mode===1?' selected':''}>1 - Lặp lại liên tục khi giữ điện</option>
      </select>
      <div class="row"><button class="save" onclick="saveCh(${ch})">Lưu vào NVS</button>
      <button class="test" onclick="testCh(${ch})">Test nghe thử</button></div>
      <div class="msg" id="msg${ch}"></div>`;
    app.appendChild(card);
  }
  const bootCard=document.createElement('div');bootCard.className='card';
  let bootOpts='';
  for(const s of state.slots){bootOpts+=`<option value="${s.index}"${state.boot_greet.slot===s.index?' selected':''}>${s.index}: ${s.name}</option>`;}
  bootCard.innerHTML=`<h2>Âm thanh chào khởi động</h2>
    <label>Bật khi cấp nguồn (Bản 2)</label>
    <select id="boot_en">
      <option value="1"${state.boot_greet.enabled?' selected':''}>Bật - Phát âm chào khi bật chìa khóa</option>
      <option value="0"${!state.boot_greet.enabled?' selected':''}>Tắt</option>
    </select>
    <label>Chọn âm thanh chào (Slot)</label>
    <select id="boot_slot">${bootOpts}</select>
    <div class="row"><button class="save" onclick="saveBoot()">Lưu vào NVS</button>
    <button class="test" onclick="testBoot()">Test âm chào</button></div>
    <div class="msg" id="msgBoot"></div>`;
  app.appendChild(bootCard);
}
async function saveBoot(){
  const en=document.getElementById('boot_en').value;
  const slot=document.getElementById('boot_slot').value;
  const r=await fetch('/api/save_boot',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:`enabled=${en}&slot=${slot}`});
  const j=await r.json();
  document.getElementById('msgBoot').textContent=j.ok?'Đã lưu âm chào vào NVS!':'Lỗi lưu âm chào';
  if(j.ok) await loadState();
}
async function testBoot(){
  const slot=document.getElementById('boot_slot').value;
  document.getElementById('msgBoot').textContent='Đang phát thử...';
  await fetch('/api/test',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:`slot=${slot}`});
  document.getElementById('msgBoot').textContent='Đã phát thử âm chào ra loa xe!';
}
async function saveCh(ch){
  const slot=document.getElementById('slot'+ch).value;
  const mode=document.getElementById('mode'+ch).value;
  const r=await fetch('/api/save',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:`ch=${ch}&slot=${slot}&mode=${mode}`});
  const j=await r.json();
  document.getElementById('msg'+ch).textContent=j.ok?'Đã lưu vào NVS!':'Lỗi lưu cấu hình';
  if(j.ok) await loadState();
}
async function testCh(ch){
  document.getElementById('msg'+ch).textContent='Đang phát thử...';
  await fetch('/api/test',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:`ch=${ch}`});
  document.getElementById('msg'+ch).textContent='Đã phát thử ra loa xe!';
}
loadState();
</script></body></html>)HTML";

static void appendJsonEscaped(String& out, const char* s) {
    if (!s) return;
    for (const char* p = s; *p; p++) {
        char c = *p;
        if (c == '"' || c == '\\') {
            out += '\\';
            out += c;
        } else if ((unsigned char)c >= 0x20) {
            out += c;
        }
    }
}

static void handlePortalRoot() {
    server.send_P(200, "text/html; charset=utf-8", WEB_PORTAL_HTML, sizeof(WEB_PORTAL_HTML) - 1);
}

static void handlePortalApiStatus() {
    String json;
    json.reserve(384 + total_active_slots * 56);
    json += "{\"ap\":\"";
    json += AP_SSID;
    json += "\",\"slot_count\":";
    json += String(total_active_slots);
    json += ",\"slots\":[";
    for (int i = 0; i < total_active_slots; i++) {
        if (i) json += ',';
        json += "{\"index\":";
        json += String(i);
        json += ",\"name\":\"";
        appendJsonEscaped(json, slot_names[i]);
        json += "\"}";
    }
    json += "],\"channels\":[";
    for (int i = 0; i < 3; i++) {
        if (i) json += ',';
        json += "{\"slot\":";
        json += String(ch_slot[i]);
        json += ",\"mode\":";
        json += String(ch_mode[i]);
        json += ",\"high\":";
        json += trig_state[i] ? "true" : "false";
        json += '}';
    }
    json += "],\"boot_greet\":{\"enabled\":";
    json += boot_greet_enabled ? "true" : "false";
    json += ",\"slot\":";
    json += String(boot_greet_slot);
    json += "}}";
    server.send(200, "application/json", json);
}

static void handlePortalApiSave() {
    if (!server.hasArg("ch") || !server.hasArg("slot") || !server.hasArg("mode")) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"missing_args\"}");
        return;
    }
    int ch = server.arg("ch").toInt();
    int slot = server.arg("slot").toInt();
    int mode = server.arg("mode").toInt();
    if (ch < 0 || ch > 2 || slot < 0 || slot >= total_active_slots || (mode != 0 && mode != 1)) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"invalid_args\"}");
        return;
    }
    ch_slot[ch] = (uint8_t)slot;
    ch_mode[ch] = (uint8_t)mode;
    saveChannelConfig(ch);
    server.send(200, "application/json", "{\"ok\":true}");
}

static void handlePortalApiSaveBoot() {
    if (!server.hasArg("enabled") || !server.hasArg("slot")) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"missing_args\"}");
        return;
    }
    int enabled = server.arg("enabled").toInt();
    int slot = server.arg("slot").toInt();
    if ((enabled != 0 && enabled != 1) || slot < 0 || slot >= total_active_slots) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"invalid_args\"}");
        return;
    }
    boot_greet_enabled = (enabled != 0);
    boot_greet_slot = (uint8_t)slot;
    saveBootConfig();
    server.send(200, "application/json", "{\"ok\":true}");
}

static void handlePortalApiTest() {
    if (server.hasArg("slot")) {
        int slot = server.arg("slot").toInt();
        if (slot < 0 || slot >= total_active_slots) {
            server.send(400, "application/json", "{\"ok\":false,\"error\":\"invalid_slot\"}");
            return;
        }
        testPlaySlot((uint8_t)slot);
        server.send(200, "application/json", "{\"ok\":true}");
        return;
    }
    if (!server.hasArg("ch")) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"missing_ch\"}");
        return;
    }
    int ch = server.arg("ch").toInt();
    if (ch < 0 || ch > 2) {
        server.send(400, "application/json", "{\"ok\":false,\"error\":\"invalid_ch\"}");
        return;
    }
    testPlaySlot(clampSlot(ch_slot[ch]));
    server.send(200, "application/json", "{\"ok\":true}");
}

static void handleCaptiveRedirect() {
    server.sendHeader("Location", "http://192.168.4.1/", true);
    server.send(302, "text/plain", "");
}

static void handlePortalNotFound() {
    if (server.uri().startsWith("/api/")) {
        server.send(404, "application/json", "{\"ok\":false,\"error\":\"not_found\"}");
        return;
    }
    String host = server.hostHeader();
    if (host.length() > 0 && host.indexOf("192.168.4.1") < 0) {
        handleCaptiveRedirect();
    } else {
        handlePortalRoot();
    }
}

static void ensurePortalRoutes() {
    if (portal_routes_ready) return;
    portal_routes_ready = true;

    server.on("/", HTTP_GET, handlePortalRoot);
    server.on("/api/status", HTTP_GET, handlePortalApiStatus);
    server.on("/api/save", HTTP_POST, handlePortalApiSave);
    server.on("/api/save_boot", HTTP_POST, handlePortalApiSaveBoot);
    server.on("/api/test", HTTP_POST, handlePortalApiTest);

    server.on("/generate_204", HTTP_GET, handleCaptiveRedirect);
    server.on("/gen_204", HTTP_GET, handleCaptiveRedirect);
    server.on("/hotspot-detect.html", HTTP_GET, handleCaptiveRedirect);
    server.on("/canonical.html", HTTP_GET, handleCaptiveRedirect);
    server.on("/ncsi.txt", HTTP_GET, handleCaptiveRedirect);
    server.on("/connecttest.txt", HTTP_GET, handleCaptiveRedirect);
    server.onNotFound(handlePortalNotFound);
}

static void startWiFiPortal() {
    wifi_portal_start_ms = millis();
    if (wifi_portal_active) return;
    WiFi.persistent(false);
    WiFi.disconnect(true, true);
    WiFi.mode(WIFI_AP);

    IPAddress apIP(192, 168, 4, 1);
    IPAddress netMsk(255, 255, 255, 0);
    WiFi.softAPConfig(apIP, apIP, netMsk);
    WiFi.softAP(AP_SSID);

    dnsServer.setErrorReplyCode(DNSReplyCode::NoError);
    dnsServer.start(DNS_PORT, "*", apIP);

    ensurePortalRoutes();
    server.begin();
    wifi_portal_active = true;
}

static void stopWiFiPortal() {
    if (!wifi_portal_active) return;
    dnsServer.stop();
    server.stop();
    WiFi.softAPdisconnect(true);
    WiFi.mode(WIFI_OFF);
    wifi_portal_active = false;
    wifi_portal_start_ms = 0;
}

static void checkBootButton() {
    static bool btn_was_down = false;
    static unsigned long press_start = 0;
    static bool long_fired = false;

    bool down = (digitalRead(BOOT_PIN) == LOW);
    unsigned long now = millis();

    if (down) {
        if (!btn_was_down) {
            btn_was_down = true;
            press_start = now;
            long_fired = false;
        } else if (!long_fired && (now - press_start) >= BOOT_LONG_MS) {
            long_fired = true;
            startWiFiPortal();
        }
    } else if (btn_was_down) {
        unsigned long duration = now - press_start;
        btn_was_down = false;
        if (!long_fired && duration >= BOOT_SHORT_MIN_MS && duration <= BOOT_SHORT_MAX_MS) {
            int ch = activeHighChannel();
            if (ch >= 0) {
                ch_slot[ch] = (uint8_t)((ch_slot[ch] + 1) % total_active_slots);
                saveChannelConfig(ch);
                if (ch_mode[ch] == 1) {
                    active_loop_ch = ch;
                    startPlayback(ch_slot[ch], true);
                } else {
                    testPlaySlot(ch_slot[ch]);
                }
            }
        }
    }
}

void setup() {
    keepFirmwareVariantMarker();
    pinMode(BOOT_PIN, INPUT_PULLUP);
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, HIGH);

    initAudioPwm();
    initSoundBank();
    loadChannelConfig();
    initTriggers();

    isr_active = false;
    is_playing = false;
    pause_ticks = 0;
    initHardwareTimer(SOUND_SAMPLE_RATE);

    // Âm thanh chào khởi động (Bản 2): chỉ phát khi bật chìa khóa và không kênh nào HIGH.
    bool any_high = trig_state[0] || trig_state[1] || trig_state[2];
    if (boot_greet_enabled && !any_high && boot_greet_slot < total_active_slots) {
        testPlaySlot(boot_greet_slot);
    }
}

void loop() {
    checkTriggers();
    checkBootButton();
    if (wifi_portal_active) {
        if ((millis() - wifi_portal_start_ms) >= WIFI_PORTAL_TIMEOUT_MS) {
            stopWiFiPortal();
        } else {
            dnsServer.processNextRequest();
            server.handleClient();
        }
    }
    delay(5);
}

#endif // ENABLE_WIFI
