ENTRY(lamp_poll)

SECTIONS
{
    .text 0x0809c400 : {
        KEEP(*(.text.lamp_poll))
        KEEP(*(.text.remote_display_power))
        KEEP(*(.text.remote_power_step))
        KEEP(*(.text.remote_tx_power))
        *(.text*)
        *(.rodata*)
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
    ASSERT(SIZEOF(.text) <= 0x300, "lamp payload exceeds flash slot")
}
