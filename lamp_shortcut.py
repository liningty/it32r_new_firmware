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
PENDING = 0x2001FBC6
LOCK = 0x20000B88
MENU = 0x08020A18
MAIN_ORIGINAL = 0x080273BC


def compile_payload() -> bytes:
    source = Path(__file__).resolve().parent / "firmware"
    # Use the pinned Python Zig distribution and its bundled ARM compiler.
    zig = [sys.executable, "-m", "ziglang"]
    with tempfile.TemporaryDirectory(prefix="it32r-lamp-") as temporary:
        elf = Path(temporary) / "lamp.elf"
        subprocess.run([
            *zig, "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4",
            "-Os", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
            "-ffunction-sections", "-fno-unwind-tables", "-nostdlib",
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
            return text.data()


def install(image: bytearray, flash_base: int) -> None:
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

    # Initialize the ISR-to-main-loop byte before the stock settings initializer.
    stub(BOOT, f"""
        push.w {{r0, ip}}
        {pending}
        mov.w r0, #0
        strb.w r0, [ip]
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
    code = compile_payload()
    if len(code) > 0x100:
        raise ValueError("Compiled lamp payload exceeds flash slot")
    write(LAMP_POLL, code, b"\xff" * len(code))

    hook(0x0800D32E, f"bl {BOOT:#x}", "07f0bbfe")
    hook(0x0801E19A, f"b.w {LONG:#x}; nop", "04bf70702878")
    hook(0x0801E1A4, f"b.w {RELEASE:#x}", "30780128")
    hook(0x0801E2C4, "bx lr; nop", "02f0a8bb")
    hook(0x08055CFC, f"bl {MAIN:#x}", "d1f75efb")
