idf_component_register(
    SRCS
        "main.c"
        "node_logic.c"
        "scan_asm.c"
        "power_dsp.c"
        "can_bus.c"
        "stop_path.c"
        "net_mqtt.c"
        "power_adc.c"
    INCLUDE_DIRS "."
    REQUIRES
        esp_driver_twai
        esp_driver_gptimer
        esp_driver_gpio
        hal
        soc
        esp_adc
        esp_wifi
        esp_event
        esp_netif
        esp_timer
        nvs_flash
        mqtt
)

target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Wdouble-promotion)
