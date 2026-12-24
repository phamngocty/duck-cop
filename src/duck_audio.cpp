#include "duck_audio.h"

ActiveSound active_sounds[SOUND_BANK_MAX_SLOTS];
uint8_t total_active_slots = SOUND_BANK_COUNT;
#if ENABLE_WIFI
char slot_names[SOUND_BANK_MAX_SLOTS][33];
uint8_t sound_bank_boot_slot = SOUND_BANK_BOOT_NONE;
uint8_t sound_bank_ch_slot[3] = {0, 1, 2};
uint8_t sound_bank_ch_mode[3] = {0, 0, 1};
uint32_t sound_bank_ch_ver = 0;
#endif

RTC_DATA_ATTR uint8_t rtc_saved_slot = 0;
RTC_DATA_ATTR bool    rtc_valid = false;

hw_timer_t* timer = NULL;
volatile size_t sample_idx = 0;
volatile bool is_playing = false;
volatile bool isr_active = false;
volatile bool isr_loop = true;
volatile uint32_t pause_ticks = 0;

volatile const uint8_t* isr_pcm_data = sound_data;
volatile size_t isr_pcm_length = SOUND_DATA_LENGTH;
volatile uint32_t isr_sample_rate = SOUND_SAMPLE_RATE;
uint8_t current_slot = 0;

void IRAM_ATTR onSampleTimer() {
    if (!isr_active) {
        pwmWrite(128);
        return;
    }

    if (is_playing) {
        if (sample_idx < isr_pcm_length) {
            uint8_t sample = isr_pcm_data[sample_idx++];
            pwmWrite(sample);
            gpio_set_level((gpio_num_t)LED_PIN, 0);
        } else {
            sample_idx = 0;
            if (isr_loop) {
                is_playing = false;
                pause_ticks = (isr_sample_rate * LOOP_PAUSE_MS) / 1000;
                pwmWrite(128);
                gpio_set_level((gpio_num_t)LED_PIN, 1);
            } else {
                isr_active = false;
                is_playing = false;
                pwmWrite(128);
                gpio_set_level((gpio_num_t)LED_PIN, 1);
            }
        }
    } else {
        if (pause_ticks > 0) {
            pause_ticks--;
        } else if (isr_loop) {
            is_playing = true;
        } else {
            isr_active = false;
        }
    }
}

void initAudioPwm() {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcAttach(AUDIO_PIN, PWM_FREQ, PWM_RESOLUTION);
    ledcWrite(AUDIO_PIN, 128);
#else
    ledcSetup(PWM_CHANNEL, PWM_FREQ, PWM_RESOLUTION);
    ledcAttachPin(AUDIO_PIN, PWM_CHANNEL);
    ledcWrite(PWM_CHANNEL, 128);
#endif
}

void initHardwareTimer(uint32_t rate) {
    if (rate < 4000 || rate > 48000) rate = SOUND_SAMPLE_RATE;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    timer = timerBegin(1000000);
    timerAttachInterrupt(timer, &onSampleTimer);
    timerAlarm(timer, 1000000 / rate, true, 0);
#else
    timer = timerBegin(0, 80, true);
    timerAttachInterrupt(timer, &onSampleTimer, true);
    timerAlarmWrite(timer, 1000000 / rate, true);
    timerAlarmEnable(timer);
#endif
}

void updateTimerRate(uint32_t rate) {
    if (!timer) return;
    if (rate < 4000 || rate > 48000) rate = SOUND_SAMPLE_RATE;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    timerAlarm(timer, 1000000 / rate, true, 0);
#else
    timerAlarmDisable(timer);
    timerAlarmWrite(timer, 1000000 / rate, true);
    timerWrite(timer, 0);
    timerAlarmEnable(timer);
#endif
}

void applySlot(uint8_t slot) {
    if (slot >= total_active_slots) slot = 0;
    current_slot = slot;
    rtc_saved_slot = slot;
    rtc_valid = true;

    isr_pcm_data = active_sounds[slot].pcm_data;
    isr_pcm_length = active_sounds[slot].length;
    isr_sample_rate = active_sounds[slot].sample_rate;
}

void armPlayback(bool loop) {
    isr_active = false;
    is_playing = false;
    pause_ticks = 0;
    sample_idx = 0;
    pwmWrite(128);
    gpio_set_level((gpio_num_t)LED_PIN, 1);

    isr_loop = loop;
    sample_idx = 0;
    pause_ticks = 0;
    is_playing = true;
    isr_active = true;
}

void stopPlayback() {
    isr_active = false;
    is_playing = false;
    pause_ticks = 0;
    sample_idx = 0;
    pwmWrite(128);
    gpio_set_level((gpio_num_t)LED_PIN, 1);
}

void startPlayback(uint8_t slot, bool loop) {
    if (slot >= total_active_slots) slot = 0;
    stopPlayback();
    applySlot(slot);
    updateTimerRate(isr_sample_rate);
    armPlayback(loop);
}

#if ENABLE_WIFI
void copySlotName(uint8_t idx, const char* name) {
    if (!name || name[0] == '\0') name = "Slot";
    strncpy(slot_names[idx], name, 32);
    slot_names[idx][32] = '\0';
}
#endif

void initSoundBank() {
    total_active_slots = SOUND_BANK_COUNT;
#if ENABLE_WIFI
    sound_bank_boot_slot = SOUND_BANK_BOOT_NONE;
    sound_bank_ch_slot[0] = 0;
    sound_bank_ch_slot[1] = 1;
    sound_bank_ch_slot[2] = 2;
    sound_bank_ch_mode[0] = 0;
    sound_bank_ch_mode[1] = 0;
    sound_bank_ch_mode[2] = 1;
    sound_bank_ch_ver = 0;
#endif
    if (total_active_slots > SOUND_BANK_MAX_SLOTS) total_active_slots = SOUND_BANK_MAX_SLOTS;

    for (int i = 0; i < total_active_slots; i++) {
        active_sounds[i].pcm_data = PRELOADED_SOUNDS[i].pcm_data;
        active_sounds[i].length = PRELOADED_SOUNDS[i].length;
        active_sounds[i].sample_rate = PRELOADED_SOUNDS[i].sample_rate;
#if ENABLE_WIFI
        copySlotName(i, PRELOADED_SOUNDS[i].name);
#endif
    }
    for (int i = total_active_slots; i < SOUND_BANK_MAX_SLOTS; i++) {
        active_sounds[i] = active_sounds[0];
    }

    const esp_partition_t *part = esp_partition_find_first(
        ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_SPIFFS, "littlefs");
    if (part != nullptr) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
        esp_partition_mmap_handle_t mmap_handle;
#else
        spi_flash_mmap_handle_t mmap_handle;
#endif
        const void *mapped_data = nullptr;
        if (esp_partition_mmap(part, 0, part->size, SPI_FLASH_MMAP_DATA, &mapped_data, &mmap_handle) == ESP_OK) {
            const SoundBankHeader *bank = (const SoundBankHeader*)mapped_data;
            if (bank->magic == SOUND_BANK_MAGIC && bank->version == 1) {
                uint8_t count = bank->slot_count;
                if (count > SOUND_BANK_MAX_SLOTS) count = SOUND_BANK_MAX_SLOTS;
                if (count > 0) {
                    total_active_slots = count;
#if ENABLE_WIFI
                    uint32_t header_size = (count <= 11) ? 512 : 1024;
                    if (header_size >= 12 && header_size <= part->size) {
                        uint32_t boot_magic = 0;
                        memcpy(&boot_magic, ((const uint8_t*)mapped_data) + header_size - 8, 4);
                        uint8_t boot_slot = ((const uint8_t*)mapped_data)[header_size - 4];
                        if (boot_magic == SOUND_BANK_BOOT_MAGIC) {
                            sound_bank_boot_slot = (boot_slot < count || boot_slot == SOUND_BANK_BOOT_NONE)
                                ? boot_slot : SOUND_BANK_BOOT_NONE;
                        }
                    }
                    if (header_size >= SOUND_BANK_CH_TRAILER_SIZE && header_size <= part->size) {
                        const uint8_t* ch_tr = ((const uint8_t*)mapped_data) + header_size - SOUND_BANK_CH_TRAILER_SIZE;
                        uint32_t ch_magic = 0;
                        memcpy(&ch_magic, ch_tr, 4);
                        if (ch_magic == SOUND_BANK_CH_MAGIC) {
                            uint8_t s0 = ch_tr[4];
                            uint8_t s1 = ch_tr[5];
                            uint8_t s2 = ch_tr[6];
                            uint8_t m0 = ch_tr[7];
                            uint8_t m1 = ch_tr[8];
                            uint8_t m2 = ch_tr[9];
                            uint32_t ver = 0;
                            memcpy(&ver, ch_tr + 10, 4);
                            if (s0 < count) sound_bank_ch_slot[0] = s0;
                            if (s1 < count) sound_bank_ch_slot[1] = s1;
                            if (s2 < count) sound_bank_ch_slot[2] = s2;
                            sound_bank_ch_mode[0] = (m0 != 0) ? 1 : 0;
                            sound_bank_ch_mode[1] = (m1 != 0) ? 1 : 0;
                            sound_bank_ch_mode[2] = (m2 != 0) ? 1 : 0;
                            sound_bank_ch_ver = ver;
                        }
                    }
#endif
                    for (int i = 0; i < count; i++) {
                        uint32_t off = bank->slots[i].offset;
                        uint32_t len = bank->slots[i].length;
                        uint16_t rate = bank->slots[i].sample_rate;
                        if (len > 0 && off <= part->size && len <= (part->size - off) &&
                            rate >= 4000 && rate <= 48000) {
                            active_sounds[i].pcm_data = ((const uint8_t*)mapped_data) + off;
                            active_sounds[i].length = len;
                            active_sounds[i].sample_rate = rate;
#if ENABLE_WIFI
                            if (bank->slots[i].name[0] != '\0') {
                                copySlotName(i, bank->slots[i].name);
                            }
#endif
                        }
                    }
                }
            }
        }
    }
}
