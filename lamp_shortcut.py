"""Install the iT32R MENU shortcut with a main-loop payload compiled from C."""

from pathlib import Path
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB


BOOT = 0x0809C200
LONG = 0x0809C240
RELEASE = 0x0809C280
MAIN = 0x0809C300
LAMP_POLL = 0x0809C400
POWER_STUBS = 0x0809C700
GROUP_DISPLAY = 0x0809C8C0
TX_POWER = 0x0809C900
PENDING = 0x2001FBC6
LOCK = 0x20000B88
MENU = 0x08020A18
MAIN_ORIGINAL = 0x080273BC


def compile_payload(rx_group_push: bool = False) -> tuple[bytes, dict[str, int]]:
    source = Path(__file__).resolve().parent / "firmware"
    # Use the pinned Python Zig distribution and its bundled ARM compiler.
    zig = [sys.executable, "-m", "ziglang"]
    with tempfile.TemporaryDirectory(prefix="it32r-lamp-") as temporary:
        elf = Path(temporary) / "lamp.elf"
        subprocess.run([
            *zig, "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4",
            "-Os", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
            "-ffunction-sections", "-fno-unwind-tables", "-nostdlib",
            *(["-DRX_GROUP_PUSH", "-g"] if rx_group_push else []),
            "-Wl,--gc-sections,--entry=lamp_poll", "-T", str(source / "lamp.ld"),
            str(source / "lamp.c"), "-o", str(elf),
        ], check=True)
        with elf.open("rb") as stream:
            payload = ELFFile(stream)
            text = payload.get_section_by_name(".text")
            if (payload["e_machine"] != "EM_ARM" or payload["e_entry"] != (LAMP_POLL | 1)
                    or text is None or text["sh_addr"] != LAMP_POLL):
                raise ValueError("Lamp payload must be linked at its assigned Thumb entry")
            if any(section["sh_flags"] & 2 and section["sh_size"] and section.name != ".text"
                   for section in payload.iter_sections()):
                raise ValueError("Lamp payload has sections that require additional storage")
            entries = {}
            if rx_group_push:
                symbols = payload.get_section_by_name(".symtab")
                for name in ("remote_display_power", "remote_power_step", "remote_tx_power"):
                    match = symbols.get_symbol_by_name(name) if symbols else None
                    if not match or match[0]["st_value"] & 1 == 0:
                        raise ValueError(f"Missing Thumb entry: {name}")
                    entries[name] = match[0]["st_value"] & ~1
            return text.data(), entries


def install(image: bytearray, flash_base: int, *, rx_group_push: bool = False) -> None:
    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)

    def write(address: int, code: bytes, expected: bytes) -> None:
        offset = address - flash_base
        if not code or len(code) != len(expected) or image[offset:offset + len(code)] != expected:
            raise ValueError(f"Unexpected lamp shortcut bytes at 0x{address:08X}")
        image[offset:offset + len(code)] = code

    def hook(address: int, source: str, expected: str) -> None:
        code, _ = assembler.asm(source, addr=address, as_bytes=True)
        write(address, code, bytes.fromhex(expected))

    def stub(address: int, source: str, limit: int) -> None:
        code, _ = assembler.asm(source, addr=address, as_bytes=True)
        if len(code) > limit:
            raise ValueError(f"Lamp shortcut exceeds flash slot at 0x{address:08X}")
        write(address, code, b"\xff" * len(code))

    pending = f"movw ip, #{PENDING & 0xffff}; movt ip, #{PENDING >> 16}"
    load_lock = f"movw ip, #{LOCK & 0xffff}; movt ip, #{LOCK >> 16}; ldrb.w ip, [ip]"
    clear_pending = "strh.w r0, [ip]; strh.w r0, [ip, #2]" if rx_group_push else "strb.w r0, [ip]"

    # Initialize the ISR-to-main-loop byte before the stock settings initializer.
    stub(BOOT, f"""
        push.w {{r0, ip}}
        {pending}
        mov.w r0, #0
        {clear_pending}
        pop.w {{r0, ip}}
        b.w 0x080150a8
    """, 0x40)

    # Enter with the condition flags used by the stock MENU hold latch.
    stub(LONG, f"""
        bne done
        strb r0, [r6, #1]
        ldrb r0, [r5]
        tst r0, #2
        beq done
        {load_lock}
        cmp.w ip, #0
        bne done
        {pending}
        mov.w r0, #1
        strb.w r0, [ip]
    done:
        b.w 0x0801e1a0
    """, 0x40)

    # MENU short-press handling moves from press to release. The stock
    # release path still receives its original r0 value and comparison flags.
    stub(RELEASE, f"""
        push.w {{r0-r3, ip, lr}}
        ldrb r0, [r6]
        cmp r0, #1
        bne done
        ldrh r0, [r6, #14]
        cmp r0, #4
        bne done
        ldrb r0, [r6, #1]
        cbnz r0, done
        ldrb r0, [r5]
        tst r0, #2
        beq done
        {load_lock}
        cmp.w ip, #0
        bne done
        bl {MENU:#x}
    done:
        pop.w {{r0-r3, ip, lr}}
        ldrb r0, [r6]
        cmp r0, #1
        b.w 0x0801e1a8
    """, 0x80)

    stub(MAIN, f"""
        push.w {{r0-r3, ip, lr}}
        bl {LAMP_POLL:#x}
        pop.w {{r0-r3, ip, lr}}
        b.w {MAIN_ORIGINAL:#x}
    """, 0x40)
    code, entries = compile_payload(rx_group_push)
    if len(code) > POWER_STUBS - LAMP_POLL:
        raise ValueError("Compiled lamp payload exceeds flash slot")
    write(LAMP_POLL, code, b"\xff" * len(code))

    hook(0x0800D32E, f"bl {BOOT:#x}", "07f0bbfe")
    hook(0x0801E19A, f"b.w {LONG:#x}; nop", "04bf70702878")
    hook(0x0801E1A4, f"b.w {RELEASE:#x}", "30780128")
    hook(0x0801E2C4, "bx lr; nop", "02f0a8bb")
    hook(0x08055CFC, f"bl {MAIN:#x}", "d1f75efb")

    if rx_group_push:
        from wheel_toggle import DOWN, STEPPER, UP

        editor = entries["remote_power_step"]
        # The two wheel directions enter with 20- and 16-byte caller frames.
        rx_group = "movw r2, #0x0b3d; movt r2, #0x2000; ldrb r2, [r2]"
        tx_group = "ldrb r2, [r4]"
        inputs = (
            (UP, rx_group, True, (0x0801DB0A, 0x0801DB2A)),
            (DOWN, rx_group, True, (0x08014AA8, 0x08014AC0, 0x08014BAC, 0x08014BD0)),
            (UP, tx_group, True, (0x0801D902, 0x0801D920)),
            (DOWN, tx_group, True, (0x0801499A, 0x080149B8)),
            (STEPPER, tx_group, False, (0x08024F3C, 0x08024F4A, 0x08024F80, 0x08024FA2)),
            (STEPPER, "ldrb r2, [r6]", False, (0x08026E70, 0x08026E8E)),
        )
        for index, (original, load_group, wheel, sites) in enumerate(inputs):
            address = POWER_STUBS + index * 0x40
            registers = "r0-r4, ip, lr" if original == UP else "r0-r3, ip, lr"
            stub(address, f"""
                push.w {{{registers}}}
                {load_group}
                movs r3, #{int(wheel)}
                bl {editor:#x}
                cmp r0, #0
                pop.w {{{registers}}}
                beq stock
                mov r0, r1
                bx lr
            stock:
                b.w {original:#x}
            """, 0x40)
            for site in sites:
                expected, _ = assembler.asm(f"bl {original:#x}", addr=site, as_bytes=True)
                hook(site, f"bl {address:#x}", expected.hex())

        stub(GROUP_DISPLAY, f"""
            push.w {{r1-r4, ip, lr}}
            ldrb.w r0, [r8]
            mov r1, r8
            bl {entries['remote_display_power']:#x}
            pop.w {{r1-r4, ip, pc}}
        """, 0x40)
        hook(0x0802008C, f"bl {GROUP_DISPLAY:#x}", "98f80000")

        # Apply at the common A9 sender so periodic updates and shutter-time
        # settings both use the same extended power. Replay its original prologue.
        stub(TX_POWER, f"""
            push.w {{r0, r1, r3, r4, ip, lr}}
            bl {entries['remote_tx_power']:#x}
            mov r2, r0
            pop.w {{r0, r1, r3, r4, ip, lr}}
            movw r3, #0xa4
            movt r3, #0x2000
            ldrb r3, [r3, #1]
            b.w 0x08022e84
        """, 0x40)
        hook(0x08022E80, f"b.w {TX_POWER:#x}", "0c4b5b78")
