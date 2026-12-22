"""Compare stock and experimental iT32R V1.02 code in a Cortex-M emulator."""

import argparse
from hashlib import md5
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP,
)

from build_firmware import BODY_END, FLASH_BASE, build, read_stock


RAM_BASE = 0x20000000
RAM_SIZE = 0x20000
STACK = RAM_BASE + RAM_SIZE - 0x100
STEP_MODE = 0x20000115
BRAND = 0x200000BC
GROUP_INDEX = 0x20000B19
GROUP_POWER = 0x20000B07
RETURN = FLASH_BASE + 0x9FFF0


def machine(image: bytes) -> Uc:
    cpu = Uc(UC_ARCH_ARM, UC_MODE_MCLASS | UC_MODE_THUMB)
    cpu.mem_map(FLASH_BASE, 0xA0000)
    cpu.mem_write(FLASH_BASE, image[:0xA0000])
    cpu.mem_map(RAM_BASE, RAM_SIZE)
    cpu.reg_write(UC_ARM_REG_SP, STACK)
    cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
    return cpu


def run(cpu: Uc, address: int, end: int) -> None:
    cpu.emu_start(address | 1, end, count=2000)
    if cpu.reg_read(UC_ARM_REG_PC) != end:
        raise AssertionError(f"Execution did not reach 0x{end:08X}")


def init_state(image: bytes, brand: int) -> bytes:
    cpu = machine(image)
    cpu.mem_write(BRAND, bytes([brand]))
    cpu.mem_write(STEP_MODE, b"\xff")
    run(cpu, 0x080150A8, RETURN)
    return bytes(cpu.mem_read(RAM_BASE, RAM_SIZE))


def reset_state(image: bytes, branch: int) -> bytes:
    cpu = machine(image)
    cpu.mem_write(STEP_MODE, b"\xff")
    cpu.reg_write(UC_ARM_REG_R0, branch)
    cpu.reg_write(UC_ARM_REG_R5, 0)
    run(cpu, 0x08023F68, 0x08023F82)
    return bytes(cpu.mem_read(RAM_BASE, RAM_SIZE))


def check_mode_byte(stock: bytes, patched: bytes) -> None:
    offset = STEP_MODE - RAM_BASE
    expected = stock[:offset] + b"\x00" + stock[offset + 1:]
    if stock[offset] != 1 or patched != expected:
        raise AssertionError("Expected only the step mode to change from 1 to 0")


def wheel(image: bytes, mode: int, power: int, group: bool) -> int:
    cpu = machine(image)
    cpu.mem_write(STEP_MODE, bytes([mode]))
    cpu.mem_write(GROUP_POWER, bytes([power]))
    if group:
        cpu.reg_write(UC_ARM_REG_R1, 0)
        cpu.reg_write(UC_ARM_REG_R4, GROUP_INDEX)
        cpu.mem_write(STACK + 16, struct.pack("<I", RETURN | 1))
        run(cpu, 0x0801D8F4, RETURN)
    else:
        run(cpu, 0x0801DAF8, 0x0801DA7C)
    return cpu.mem_read(GROUP_POWER, 1)[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("experimental", type=Path)
    args = parser.parse_args()
    stock = read_stock(args.stock)
    patched = args.experimental.read_bytes()

    changed = {offset for offset in range(BODY_END) if stock[offset] != patched[offset]}
    expected = {address - FLASH_BASE for address in (0x0801517B, 0x080152C1, 0x080152C2, 0x08023F7E)}
    if (patched != build(stock) or changed != expected
            or patched[BODY_END:BODY_END + 16] != md5(patched[:BODY_END]).digest()
            or patched[BODY_END + 16:] != stock[BODY_END + 16:]):
        raise AssertionError("Unexpected body or package changes")
    print("Image: four application bytes changed; checksum and metadata verified")

    for brand in range(8):
        check_mode_byte(init_state(stock, brand), init_state(patched, brand))
    for branch in (0, 1):
        check_mode_byte(reset_state(stock, branch), reset_state(patched, branch))
    print("Default/reset: stock 0.3, patched 0.1; all other RAM matches")

    mode_offset = STEP_MODE - RAM_BASE
    stock_mode = init_state(stock, 0)[mode_offset]
    patched_mode = init_state(patched, 0)[mode_offset]
    for group in (False, True):
        # Power index 10 is 1/2. Turning towards 1/1 reduces the index.
        if wheel(stock, stock_mode, 10, group) != 7:
            raise AssertionError("Expected the stock wheel path to step by 1/3")
        if wheel(patched, patched_mode, 10, group) != 9:
            raise AssertionError("Expected the patched wheel path to step by 0.1")
        if wheel(patched, patched_mode, 0, group) != 0:
            raise AssertionError("Expected the stock 1/1 clamp")
    print("Single/TX group wheel: 10 → 9 instead of 10 → 7; 1/1 clamp verified")


if __name__ == "__main__":
    main()
