#include <stdint.h>
#include <stdbool.h>

#define BYTE_AT(address) (*(volatile uint8_t *)(uintptr_t)(address))

#define MENU_LONG_PENDING BYTE_AT(0x2001FBC6u)
#define KEY_LOCK BYTE_AT(0x20000B88u)
#define MODEL_LAMP_ON BYTE_AT(0x20000AEAu)
#define MODEL_LAMP_MENU_ON BYTE_AT(0x20001581u)

#ifdef RX_GROUP_PUSH
#define SYSTEM_MODE BYTE_AT(0x20000828u)
#define UI_SCREEN BYTE_AT(0x20000BE7u)
#define RX_GROUP BYTE_AT(0x20000B3Du)
#define GROUP_BASE BYTE_AT(0x200000C9u)
#define EXPOSURE_MODE BYTE_AT(0x20000AFBu)
#define RF_FLAGS BYTE_AT(0x200000A5u)
#define RX_RESTART BYTE_AT(0x20000841u)
#define BATCH_LOCK BYTE_AT(0x2001FBC5u)
#define REMOTE_POWER_ADDRESS 0x2001FBC7u
#define GROUP_MODE_ADDRESS 0x20000AFCu
#define GROUP_POWER_ADDRESS 0x20000B07u
#define GROUP_POWER_DISPLAY_CACHE 0x2000098Cu
#define GROUP_POWER_TX_CACHE 0x20000859u
#define GROUP_COUNT 3u
#define STOCK_MINIMUM_POWER 70u

static unsigned remote_group_index(unsigned group)
{
    const uint8_t base = GROUP_BASE;
    return base <= 1u ? group - base : GROUP_COUNT;
}

static bool tx_manual_group(unsigned group)
{
    return SYSTEM_MODE == 3u && (EXPOSURE_MODE & 3u) != 2u
        && BYTE_AT(GROUP_MODE_ADDRESS + group) == 1u;
}

static bool editing_group(unsigned group)
{
    if (SYSTEM_MODE == 4u) {
        return UI_SCREEN == 2u && (EXPOSURE_MODE & 3u) == 1u && group == RX_GROUP;
    }
    return UI_SCREEN == 1u && tx_manual_group(group);
}

/* The stock group power byte still drives the local flash. */
unsigned remote_display_power(unsigned power, uintptr_t source)
{
    const unsigned group = source - GROUP_POWER_ADDRESS;
    const unsigned index = remote_group_index(group);
    if (power == STOCK_MINIMUM_POWER && index < GROUP_COUNT && editing_group(group)) {
        const unsigned extra = BYTE_AT(REMOTE_POWER_ADDRESS + index);
        if (extra != 0u) {
            return extra;
        }
    }
    return power;
}

unsigned remote_tx_power(unsigned group, unsigned command, unsigned power)
{
    const unsigned index = remote_group_index(group);
    if (command == 0xBCu && power == STOCK_MINIMUM_POWER
            && index < GROUP_COUNT && tx_manual_group(group)) {
        const unsigned extra = BYTE_AT(REMOTE_POWER_ADDRESS + index);
        if (extra != 0u) {
            return extra;
        }
    }
    return power;
}

bool remote_power_step(unsigned weaker, unsigned power, unsigned group, unsigned wheel)
{
    const unsigned index = remote_group_index(group);
    if (index >= GROUP_COUNT || !editing_group(group)) {
        return false;
    }
    volatile uint8_t *const extra = (void *)(REMOTE_POWER_ADDRESS + index);
    if (power != STOCK_MINIMUM_POWER) {
        *extra = 0;
        return false;
    }
    if (wheel && BATCH_LOCK != 0u) {
        return true;
    }

    const unsigned current = *extra;
    if ((weaker && current == 90u) || (!weaker && current == 0u)) {
        return weaker != 0u;
    }
    *extra = weaker ? (current == 0u ? 80u : 90u) : (current == 90u ? 80u : 0u);
    if (wheel) {
        BATCH_LOCK = 1u;
    }
    BYTE_AT(GROUP_POWER_DISPLAY_CACHE + group) = 0xFFu;
    if (SYSTEM_MODE == 3u) {
        // Force the original TX poll to send the group even though its stock power is still 70.
        BYTE_AT(GROUP_POWER_TX_CACHE + group) = 0xFEu;
    }
    return true;
}

static void send_rx_group(void)
{
    if (UI_SCREEN != 2u || (EXPOSURE_MODE & 3u) != 1u || (RF_FLAGS & 0x80u)) {
        return;
    }
    const uint8_t group = RX_GROUP;
    if (remote_group_index(group) >= GROUP_COUNT) {
        return;
    }
    const uintptr_t address = GROUP_POWER_ADDRESS + group;
    const uint8_t local_power = BYTE_AT(address);
    if (local_power > STOCK_MINIMUM_POWER || RX_RESTART != 0u) {
        return;
    }
    const unsigned power = remote_display_power(local_power, address);

    void (*const send)(unsigned, unsigned, unsigned) = (void *)0x08022E81u;
    void (*const delay)(unsigned) = (void *)0x08036BE1u;
    void (*const restore_receiver)(void) = (void *)0x0803180Du;
    unsigned interrupt_mask;
    // The stock SPI transaction and receive recovery must not interleave.
    __asm__ volatile("mrs %0, primask\n\tcpsid i" : "=r"(interrupt_mask) :: "memory");
    if (SYSTEM_MODE == 4u && (RF_FLAGS & 0x80u) == 0u && RX_RESTART == 0u) {
        send(group, 0xB1u, 1u);
        delay(500u);
        send(group, 0xBCu, power);
        RX_RESTART = 1u;
        restore_receiver();
    }
    __asm__ volatile("msr primask, %0" :: "r"(interrupt_mask) : "memory");
}
#endif

void lamp_poll(void)
{
#ifdef RX_GROUP_PUSH
    const unsigned base = GROUP_BASE;
    if (base <= 1u) {
        for (unsigned index = 0; index < GROUP_COUNT; ++index) {
            if (BYTE_AT(REMOTE_POWER_ADDRESS + index)
                    && BYTE_AT(GROUP_POWER_ADDRESS + base + index) != STOCK_MINIMUM_POWER) {
                BYTE_AT(REMOTE_POWER_ADDRESS + index) = 0;
            }
        }
    }
#endif
    if (MENU_LONG_PENDING == 0u) {
        return;
    }
    MENU_LONG_PENDING = 0u;
    if (KEY_LOCK != 0u) {
        return;
    }

#ifdef RX_GROUP_PUSH
    if (SYSTEM_MODE == 4u) {
        send_rx_group();
        return;
    }
#endif
    const uint8_t on = MODEL_LAMP_ON == 0u;
    MODEL_LAMP_MENU_ON = on;
    MODEL_LAMP_ON = on;
}
