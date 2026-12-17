idf_component_register(SRCS "main.c" "main.C"
                       INCLUDE_DIRS "."
                       REQUIRES esp_wifi esp_netif nvs_flash esp_hw_support)