ENTRY(lamp_poll)

SECTIONS
{
    .text 0x0809c400 : {
        KEEP(*(.text.lamp_poll))
        *(.text*)
        *(.rodata*)
    }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
    ASSERT(SIZEOF(.text) <= 0x100, "lamp payload exceeds flash slot")
}
