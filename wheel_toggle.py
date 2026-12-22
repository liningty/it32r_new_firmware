"""Five-polling-batch fine step gesture for the iT32R V1.02."""

from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB

from build_firmware import FLASH_BASE


STATE = 0x2001FBC4
STEP_MODE = 0x20000115
FLASH_START = 0x0809C000
INIT = FLASH_START
RESET = FLASH_START + 0x40
BATCH_END = FLASH_START + 0x80
DOWN = FLASH_START + 0xC0
UP = FLASH_START + 0x100
STEPPER = 0x0802E4E4
REFRESH = 0x08059214
POST_BATCH = 0x08020E80

UP_HOOKS = {
    0x0801D902: "10f0effd",
    0x0801D920: "10f0e0fd",
    0x0801DB0A: "10f0ebfc",
    0x0801DB2A: "10f0dbfc",
}
DOWN_HOOKS = {
    0x0801499A: "19f0a3fd",
    0x080149B8: "19f094fd",
    0x08014AA8: "19f01cfd",
    0x08014AC0: "19f010fd",
    0x08014BAC: "19f09afc",
    0x08014BD0: "19f088fc",
}


def install(image: bytearray) -> None:
    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    state_address = f"movw ip, #{STATE & 0xFFFF}; movt ip, #{STATE >> 16}"
    mode_address = f"movw ip, #{STEP_MODE & 0xFFFF}; movt ip, #{STEP_MODE >> 16}"

    def write(address: int, source: str, expected: bytes | None = None) -> None:
        code, _ = assembler.asm(source, addr=address, as_bytes=True)
        if not code:
            raise ValueError(f"No Thumb code assembled at 0x{address:08X}")
        if expected is None:
            # Stubs occupy independent reserved slots in erased application padding.
            limit = 0x80 if address == UP else 0x40
            if len(code) > limit:
                raise ValueError(f"Thumb stub exceeds its slot at 0x{address:08X}")
            expected = b"\xff" * len(code)
        offset = address - FLASH_BASE
        if len(code) != len(expected) or image[offset:offset + len(code)] != expected:
            raise ValueError(f"Unexpected bytes at 0x{address:08X}")
        image[offset:offset + len(code)] = code

    # Reproduce the original prologue and keep the original 0.3 defaults.
    write(INIT, f"""
        push.w {{r4-r11, lr}}
        {state_address}
        mov.w r0, #0
        strh.w r0, [ip]
        b.w 0x080150AC
    """)
    # Keep the reset branch's comparison flags and r2 (mode pointer).
    write(RESET, f"""
        push.w {{ip}}
        {state_address}
        mov.w r2, #0
        strh.w r2, [ip]
        pop.w {{ip}}
        movw r2, #{STEP_MODE & 0xFFFF}
        movt r2, #{STEP_MODE >> 16}
        cmp r0, #1
        strb r3, [r2]
        b.w 0x08023F80
    """)
    # STATE[0] is the count (255 means latched), STATE[1] is the batch lock.
    write(BATCH_END, f"""
        push.w {{r0, ip}}
        {state_address}
        mov.w r0, #0
        strb.w r0, [ip, #1]
        pop.w {{r0, ip}}
        b.w {POST_BATCH:#x}
    """)
    write(DOWN, f"""
        {state_address}
        mov.w r0, #0
        strb.w r0, [ip]
        mov.w r0, #1
        strb.w r0, [ip, #1]
        b.w {STEPPER:#x}
    """)
    write(UP, f"""
        {state_address}
        cmp r1, #0
        beq at_full
        strb.w r0, [ip]
        movs r0, #1
        strb.w r0, [ip, #1]
        movs r0, #0
        b.w {STEPPER:#x}
    at_full:
        ldrb.w r1, [ip, #1]
        cbnz r1, return_full
        movs r1, #1
        strb.w r1, [ip, #1]
        ldrb.w r1, [ip]
        cmp r1, #255
        beq return_full
        adds r1, #1
        cmp r1, #5
        beq toggle
        strb.w r1, [ip]
    return_full:
        bx lr
    toggle:
        movs r1, #255
        strb.w r1, [ip]
        {mode_address}
        ldrb.w r1, [ip]
        eor r1, r1, #1
        strb.w r1, [ip]
        push {{r2, r3, lr}}
        bl {REFRESH:#x}
        movs r0, #0
        pop {{r2, r3, pc}}
    """)
    write(0x080150A8, f"b.w {INIT:#x}", bytes.fromhex("2de9f04f"))
    write(0x08023F7A, f"b.w {RESET:#x}; nop", bytes.fromhex("294a01281370"))
    write(0x08014494, f"bl {BATCH_END:#x}", bytes.fromhex("0cf0f4fc"))
    for address, old_call in UP_HOOKS.items():
        write(address, f"bl {UP:#x}", bytes.fromhex(old_call))
    for address, old_call in DOWN_HOOKS.items():
        write(address, f"bl {DOWN:#x}", bytes.fromhex(old_call))
