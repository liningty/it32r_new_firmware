"""Emulate the additional iT32R V1.02 power and modeling lamp features."""

import argparse
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_SP,
)

from build_firmware import BODY_END, FLASH_BASE, build, read_stock
from lamp_shortcut import MAIN_ORIGINAL, MENU, PENDING
from low_power import SITES
from verify_firmware import RETURN, machine, run, verify_toggle


def verify_power(stock: bytes, extended: bytes) -> None:
    base = build(stock, "wheel-toggle")
    allowed = {address - FLASH_BASE + (0 if len(opcode) == 4 else 2)
               for address, opcode, _ in SITES}
    low_power = build(stock, "wheel-toggle", power_256=True)
    changed = {i for i in range(BODY_END) if base[i] != low_power[i]}
    if changed != allowed or len(changed) != 88:
        raise AssertionError("Expected exactly 88 remapped low-power instructions")

    for address, size in ((0x0806264A, 162), (0x08062A8E, 162)):
        offset = address - FLASH_BASE
        values = struct.unpack_from("<81H", stock, offset)
        if (extended[offset:offset + size] != stock[offset:offset + size]
                or not all(0 < first <= second for first, second in zip(values, values[1:]))):
            raise AssertionError("Expected an intact native pulse table")

    def step(image: bytes, direction: int, index: int, increment: int, hss: bool = False) -> int:
        cpu = machine(image)
        cpu.mem_write(0x20000AFB, bytes([0x10 if hss else 0]))
        cpu.reg_write(UC_ARM_REG_R0, direction)
        cpu.reg_write(UC_ARM_REG_R1, index)
        cpu.reg_write(UC_ARM_REG_R2, increment)
        run(cpu, 0x0802E4E4, RETURN)
        return cpu.reg_read(UC_ARM_REG_R0)

    for index, increment, expected in ((70, 1, 71), (77, 3, 80), (80, 1, 80), (80, 3, 80)):
        if step(stock, 1, index, increment) != 70 or step(extended, 1, index, increment) != expected:
            raise AssertionError("M power did not follow the expected extended limits")
    if step(extended, 0, 80, 1) != 79 or step(extended, 1, 0xFF, 1) != 0xFF:
        raise AssertionError("Expected an upward fine step and an untouched OFF sentinel")
    if step(stock, 1, 40, 1, hss=True) != 40 or step(extended, 1, 40, 1, hss=True) != 40:
        raise AssertionError("Local HSS limit must stay at 1/16")

    for image, index, expected in ((stock, 80, 70), (extended, 80, 80)):
        cpu = machine(image)
        optical_power = 0x20000AF8
        cpu.mem_write(optical_power, bytes([index]))
        run(cpu, 0x080149E8, 0x080149F4)
        if cpu.mem_read(optical_power, 1)[0] != expected:
            raise AssertionError("S1/S2 physical dial limit is incorrect")
        cpu.mem_write(optical_power, b"\x51")
        run(cpu, 0x08023F12, 0x08023F1E)
        if cpu.mem_read(optical_power, 1)[0] != expected:
            raise AssertionError("S1/S2 settings restore limit is incorrect")
    print("1/256: 88 instruction changes, native pulse tables, M/S1/S2 bounds and local HSS passed")


def verify_lamp(image: bytes) -> None:
    lamp_on = 0x20000AEA
    menu_lamp_on = 0x20001581
    key_lock = 0x20000B88
    cpu = machine(image)
    cpu.reg_write(UC_ARM_REG_SP, struct.unpack_from("<I", image)[0])
    cpu.mem_write(PENDING, b"\xff")
    run(cpu, 0x0800D32E, 0x0800D332)
    if cpu.mem_read(PENDING, 1)[0] != 0:
        raise AssertionError("Lamp request was not initialized")
    cpu.mem_write(0x200000A4, b"\x02")
    cpu.mem_write(lamp_on + 1, b"\x3c")  # Existing brightness.
    pressed = False
    short_calls = []

    def mock_inputs(machine, address, size, data):
        if address == 0x0801A198:
            menu_pin = machine.reg_read(UC_ARM_REG_R1) == 2
            machine.reg_write(UC_ARM_REG_R0, int(not (menu_pin and pressed)))
        elif address == MENU:
            short_calls.append(address)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    for address in (0x0801A198, 0x0802EDC8, 0x0802A180, MENU):
        cpu.hook_add(UC_HOOK_CODE, mock_inputs, begin=address, end=address)

    def scan(count: int) -> None:
        for _ in range(count):
            cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
            run(cpu, 0x0801E124, RETURN)

    def poll(expected: int) -> None:
        run(cpu, 0x08055CFC, MAIN_ORIGINAL)
        if (cpu.mem_read(lamp_on, 1)[0] != expected
                or cpu.mem_read(menu_lamp_on, 1)[0] != expected
                or cpu.mem_read(lamp_on + 1, 1)[0] != 60):
            raise AssertionError("Lamp state, menu sync, or brightness changed incorrectly")

    pressed = True
    scan(8)
    if short_calls:
        raise AssertionError("MENU short action fired before release")
    pressed = False
    scan(1)
    if len(short_calls) != 1:
        raise AssertionError("MENU short action did not fire once upon release")

    for expected in (1, 0):
        pressed = True
        scan(70)
        if cpu.mem_read(PENDING, 1)[0] != 1:
            raise AssertionError("Long press was not queued")
        poll(expected)
        scan(70)
        poll(expected)
        pressed = False
        scan(1)
    if len(short_calls) != 1:
        raise AssertionError("Releasing a long press also triggered the short action")

    cpu.mem_write(key_lock, b"\x01")
    pressed = True
    scan(70)
    pressed = False
    scan(1)
    poll(0)
    if len(short_calls) != 1:
        raise AssertionError("Locked MENU triggered a short action")
    print("MENU: short release, local lamp on/off, hold latch, lock and brightness passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("experimental", type=Path)
    args = parser.parse_args()
    stock = read_stock(args.stock)
    actual = args.experimental.read_bytes()
    expected = build(stock, "wheel-toggle", power_256=True, lamp_shortcut=True)
    if (actual != expected or actual[:0x280] != stock[:0x280]
            or actual[0xA0000:BODY_END] != stock[0xA0000:BODY_END]
            or actual[BODY_END + 16:] != stock[BODY_END + 16:]):
        raise AssertionError("Image, vector table, X5 region or package metadata mismatch")
    verify_power(stock, actual)
    verify_lamp(actual)
    verify_toggle(stock, actual, power_limit=80)


if __name__ == "__main__":
    main()
