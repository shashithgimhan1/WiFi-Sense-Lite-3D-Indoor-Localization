#include <stdio.h>
#include <string.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "esp_wifi.h"
#include "esp_now.h"
#include "esp_mac.h"

// --- CONFIGURATION ---
#define WIFI_CHANNEL 6   // Match router or 2.4 GHz mobile hotspot channel
#define NUM_SUBCARRIERS 8

uint8_t TARGET_MAC[] = {0xFC, 0x93, 0x6B, 0x66, 0xEC, 0x02}; // Update if using Hotspot BSSID
const char* NODE_ID = "ESP32_NODE_1";

// 8 active subcarriers inside [-27, +27], avoiding guard bands and DC null
const int SUBCARRIER_INDICES[NUM_SUBCARRIERS] = {-26, -19, -11, -3, 3, 11, 19, 26};

// Must match Slave struct_message byte-for-byte
typedef struct struct_message {
    char node_id[15];
    int rssi;
    int amplitudes[NUM_SUBCARRIERS];
    float phases[NUM_SUBCARRIERS];
} struct_message;

// Callback 1: Master's own CSI capture
void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info) {
    if (memcmp(info->mac, TARGET_MAC, 6) == 0 && info->buf != NULL) {
        int8_t *csi_buf = (int8_t *)info->buf;
        int amplitudes[NUM_SUBCARRIERS];
        float phases[NUM_SUBCARRIERS];

        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            int sc_idx = SUBCARRIER_INDICES[i];
            int buf_idx = (sc_idx + 32) * 2; // Map [-32, +31] to [0, 126] byte offset

            // Bounds-checked extraction (works for both 64-byte LLTF and 128-byte HT-LTF)
            if (buf_idx + 1 < info->len) {
                int8_t imag = csi_buf[buf_idx];
                int8_t real = csi_buf[buf_idx + 1];
                amplitudes[i] = (int)sqrtf((float)(real * real + imag * imag));
                phases[i] = atan2f((float)imag, (float)real);
            } else {
                amplitudes[i] = 0;
                phases[i] = 0.0f;
            }
        }

        printf("{\"node_id\": \"%s\", \"rssi\": %d, \"amplitudes\": [", NODE_ID, info->rx_ctrl.rssi);
        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            printf("%d%s", amplitudes[i], (i < NUM_SUBCARRIERS - 1) ? ", " : "");
        }
        printf("], \"phases\": [");
        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            printf("%.3f%s", phases[i], (i < NUM_SUBCARRIERS - 1) ? ", " : "");
        }
        printf("]}\n");
    }
}

// Callback 2: Wireless ESP-NOW data from Slave nodes
void espnow_recv_cb(const esp_now_recv_info_t *esp_now_info, const uint8_t *data, int data_len) {
    if (data_len == sizeof(struct_message)) {
        struct_message *incomingData = (struct_message *)data;

        printf("{\"node_id\": \"%s\", \"rssi\": %d, \"amplitudes\": [", incomingData->node_id, incomingData->rssi);
        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            printf("%d%s", incomingData->amplitudes[i], (i < NUM_SUBCARRIERS - 1) ? ", " : "");
        }
        printf("], \"phases\": [");
        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            printf("%.3f%s", incomingData->phases[i], (i < NUM_SUBCARRIERS - 1) ? ", " : "");
        }
        printf("]}\n");
    }
}

#ifdef __cplusplus
extern "C" {
#endif

void app_main(void) {
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }

    esp_netif_init();
    esp_event_loop_create_default();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    esp_wifi_init(&cfg);
    esp_wifi_set_mode(WIFI_MODE_STA);
    esp_wifi_start();

    esp_wifi_set_promiscuous(true);
    esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE);

    esp_now_init();
    esp_now_register_recv_cb(espnow_recv_cb);

    esp_wifi_set_csi(true);

    wifi_csi_config_t csi_config;
    memset(&csi_config, 0, sizeof(csi_config));
    csi_config.lltf_en = true;
    csi_config.htltf_en = true;
    csi_config.stbc_htltf2_en = true;
    csi_config.ltf_merge_en = true;
    csi_config.channel_filter_en = true;
    csi_config.manu_scale = false;
    csi_config.shift = false;

    esp_wifi_set_csi_config(&csi_config);
    esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, NULL);

    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

#ifdef __cplusplus
}
#endif         