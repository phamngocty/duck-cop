#pragma once

#include <stdint.h>

// ----------------------------------------------------------------------------
// Fixed hardware pins
// ----------------------------------------------------------------------------
#define AUDIO_PIN          3
#define LED_PIN            8
#define BOOT_PIN           9

#ifndef ENABLE_WIFI
#define ENABLE_WIFI 0
#endif

#if ENABLE_WIFI == 0
#define EXT_BUTTON_PIN     1
#else
#define TRIG_1_PIN         1
#define TRIG_2_PIN         2
#define TRIG_3_PIN         4
#define AP_SSID            "COI-XE-SMART"
#define DNS_PORT           53
#define HTTP_PORT          80
#define WIFI_PORTAL_TIMEOUT_MS 120000UL
#endif

// ----------------------------------------------------------------------------
// Audio PWM and Sound Bank constants
// ----------------------------------------------------------------------------
#define PWM_CHANNEL        0
#define PWM_FREQ           156250
#define PWM_RESOLUTION     8
#define LOOP_PAUSE_MS      1500

#define SOUND_BANK_MAGIC      0x4B435544
#define SOUND_BANK_BOOT_MAGIC 0x544F4F42
#define SOUND_BANK_BOOT_NONE  255
#define SOUND_BANK_CH_MAGIC   0x46434843
#define SOUND_BANK_CH_TRAILER_SIZE 24
#define SOUND_BANK_MAX_SLOTS  20

struct SoundSlotMeta {
    uint32_t offset;
    uint32_t length;
    uint16_t sample_rate;
    uint16_t reserved;
    char     name[32];
};

struct SoundBankHeader {
    uint32_t magic;
    uint16_t version;
    uint16_t slot_count;
    SoundSlotMeta slots[SOUND_BANK_MAX_SLOTS];
};

struct ActiveSound {
    const uint8_t* pcm_data;
    size_t length;
    uint32_t sample_rate;
};
