idf_component_register(
    SRCS
        "main.c"
        "drive_logic.c"
        "motor_driver.c"
        "encoder_pcnt.c"
        "can_drive.c"
        "cli_bench.c"
    INCLUDE_DIRS "."
    REQUIRES
        esp_driver_twai
        esp_driver_ledc
        esp_driver_pcnt
        esp_driver_gpio
        esp_timer
)

target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Wdouble-promotion)
