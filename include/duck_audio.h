#pragma once

#include <Arduino.h>
#include <Preferences.h>
#include <esp_arduino_version.h>
#include <esp_partition.h>
#include <esp_spi_flash.h>

#include "duck_config.h"
#include "sound_bank.h"

// Shared Audio Engine state
extern ActiveSound active_sounds[SOUND_BANK_MAX_SLOTS];
extern uint8_t total_active_slots;
#if ENABLE_WIFI
extern char slot_names[SOUND_BANK_MAX_SLOTS][33];
extern uint8_t sound_bank_boot_slot;
extern uint8_t sound_bank_ch_slot[3];
extern uint8_t sound_bank_ch_mode[3];
extern uint32_t sound_bank_ch_ver;
#endif

extern RTC_DATA_ATTR uint8_t rtc_saved_slot;
extern RTC_DATA_ATTR bool    rtc_valid;

extern hw_timer_t* timer;
extern volatile size_t sample_idx;
extern volatile bool is_playing;
extern volatile bool isr_active;
extern volatile bool isr_loop;
extern volatile uint32_t pause_ticks;
extern volatile const uint8_t* isr_pcm_data;
extern volatile size_t isr_pcm_length;
extern volatile uint32_t isr_sample_rate;
extern uint8_t current_slot;

static inline void IRAM_ATTR pwmWrite(uint8_t value) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcWrite(AUDIO_PIN, value);
#else
    ledcWrite(PWM_CHANNEL, value);
#endif
}

void initAudioPwm();
void initHardwareTimer(uint32_t rate);
void updateTimerRate(uint32_t rate);
void applySlot(uint8_t slot);
void armPlayback(bool loop);
void stopPlayback();
void startPlayback(uint8_t slot, bool loop);
void initSoundBank();
#if ENABLE_WIFI
void copySlotName(uint8_t idx, const char* name);
#endif
