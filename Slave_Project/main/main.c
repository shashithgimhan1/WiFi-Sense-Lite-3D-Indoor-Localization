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
#define WIFI_CHANNEL 6 // ROUTER CHANNEL
#define NUM_SUBCARRIERS 8

uint8_t MASTER_MAC[] = {0x44, 0x1B, 0xF6, 0xD4, 0x15, 0x78}; // Node 1's MAC
uint8_t TARGET_MAC[] = {0xFC, 0x93, 0x6B, 0x66, 0xEC, 0x02}; // Phone's True MAC
const char* NODE_ID = "ESP32_NODE_2"; // Update to NODE_3, NODE_4, NODE_5, NODE_6 on other boards

// Exact active subcarrier indices matching Master firmware (-32 to +31 range, skipping guard bands & DC)
const int SUBCARRIER_INDICES[NUM_SUBCARRIERS] = {-26, -19, -11, -3, 3, 11, 19, 26};

// Payload structure: Must exactly match Master's struct_message
typedef struct struct_message {
    char node_id[15];
    int rssi;
    int amplitudes[NUM_SUBCARRIERS];
    float phases[NUM_SUBCARRIERS];
} struct_message;

struct_message myData;

void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info) {
    // Verify target MAC and ensure full 64-subcarrier buffer (128 bytes) is present
    if (memcmp(info->mac, TARGET_MAC, 6) == 0 && info->len >= 128) {
        int8_t *csi_buf = (int8_t *)info->buf;
        strcpy(myData.node_id, NODE_ID);
        
        // Extract RSSI from packet metadata
        myData.rssi = info->rx_ctrl.rssi;
        
        // Extract Amplitude and Phase for the 8 selected subcarriers (-26 to +26)
        for (int i = 0; i < NUM_SUBCARRIERS; i++) {
            int sc_idx = SUBCARRIER_INDICES[i];
            int buf_idx = (sc_idx + 32) * 2; // Map [-32, +31] to [0, 126] byte offset

            // ESP-IDF CSI buffer layout: byte 0 is Imaginary, byte 1 is Real
            int8_t imag = csi_buf[buf_idx];
            int8_t real = csi_buf[buf_idx + 1];
            
            // Calculate Amplitude
            myData.amplitudes[i] = (int)sqrtf((float)(real * real + imag * imag));
            
            // Calculate Phase (returns radians from -pi to +pi)
            myData.phases[i] = atan2f((float)imag, (float)real);
        }
        
        esp_now_send(MASTER_MAC, (uint8_t *)&myData, sizeof(myData));
    }
}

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
    esp_now_peer_info_t peerInfo = {};
    memcpy(peerInfo.peer_addr, MASTER_MAC, 6);
    peerInfo.channel = WIFI_CHANNEL;  
    peerInfo.encrypt = false;
    esp_now_add_peer(&peerInfo);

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