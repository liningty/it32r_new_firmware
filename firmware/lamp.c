#include <stdint.h>

#define BYTE_AT(address) (*(volatile uint8_t *)(uintptr_t)(address))

#define MENU_LONG_PENDING BYTE_AT(0x2001FBC6u)
#define KEY_LOCK BYTE_AT(0x20000B88u)
#define MODEL_LAMP_ON BYTE_AT(0x20000AEAu)
#define MODEL_LAMP_MENU_ON BYTE_AT(0x20001581u)

void lamp_poll(void)
{
    if (MENU_LONG_PENDING == 0u) {
        return;
    }
    MENU_LONG_PENDING = 0u;
    if (KEY_LOCK != 0u) {
        return;
    }

    const uint8_t on = MODEL_LAMP_ON == 0u;
    MODEL_LAMP_MENU_ON = on;
    MODEL_LAMP_ON = on;
}
