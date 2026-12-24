"""Verify the Gr and RX test image through the native A9 packet formatter."""

import argparse
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SP,
)

from build_firmware import BODY_END, build, read_stock
from lamp_shortcut import MAIN_ORIGINAL, PENDING
from verify_firmware import machine, run


def verify_image(stock: bytes, experimental: bytes) -> None:
    if experimental != build(stock, "wheel-toggle", rx_group_push=True):
        raise AssertionError("Image differs from the reproducible RX group test build")
    if experimental[0xA0000:BODY_END] != stock[0xA0000:BODY_END]:
        raise AssertionError("Embedded X5 firmware changed")

    cpu = machine(experimental)
    packets: list[bytes] = []
    recoveries: list[int] = []
    rx_restart = 0x20000841
    group_base = 0x200000C9
    rx_group = 0x20000B3D
    powers = 0x20000B07
    tx_cache = 0x20000859
    display_cache = 0x2000098C
    shadows = PENDING + 1

    def trace(machine, address, size, ctx):
        if address == 0x08030B40:
            if machine.mem_read(0x20000828, 1)[0] == 4 and not machine.reg_read(UC_ARM_REG_PRIMASK):
                raise AssertionError("Unexpected interrupt state during RF transmission")
            packets.append(bytes(machine.mem_read(0x20000863, 4)))
        if address == 0x0803180C:
            recoveries.append(machine.mem_read(rx_restart, 1)[0])
            # The radio and GPIO peripherals are substituted at their native boundary.
            machine.mem_write(rx_restart, b"\x00")
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    for address in (0x08030B40, 0x08036BE0, 0x0803180C):
        cpu.hook_add(UC_HOOK_CODE, trace, begin=address, end=address)
    cpu.mem_write(PENDING, b"\xff" * 4)
    run(cpu, 0x0800D32E, 0x080150A8)
    if bytes(cpu.mem_read(PENDING, 4)) != bytes(4):
        raise AssertionError("Boot must clear the pending byte and all group powers")
    cpu.mem_write(0x20000828, b"\x04")
    cpu.mem_write(0x20000BE7, b"\x02")
    cpu.mem_write(0x20000AFB, b"\x01")

    def press_menu() -> None:
        cpu.mem_write(PENDING, b"\x01")
        run(cpu, 0x08055CFC, MAIN_ORIGINAL)
        if cpu.mem_read(PENDING, 1)[0] or cpu.reg_read(UC_ARM_REG_PRIMASK):
            raise AssertionError("Menu processing did not release state")

    for base in (0, 1):
        cpu.mem_write(group_base, bytes([base]))
        for index, value in enumerate((30, 70, 50)):
            cpu.mem_write(rx_group, bytes([base + index]))
            cpu.mem_write(powers + base + index, bytes([value]))
            press_menu()
            group = index + 0x0A
            if packets[-2:] != [bytes((0xA9, group, 0xB1, 1)), bytes((0xA9, group, 0xBC, value))]:
                raise AssertionError("Incorrect group address or M power")
    if len(packets) != 12 or recoveries != [1] * 6:
        raise AssertionError("Each group update must request RX restoration exactly once")

    for address, blocked, normal in (
        (0x20000BE7, 0, 2), (0x20000AFB, 0, 1), (0x200000A5, 0x80, 0),
        (rx_restart, 1, 0), (rx_group, 4, 3), (powers + 3, 80, 50),
        (0x20000B88, 1, 0),
    ):
        cpu.mem_write(address, bytes([blocked]))
        press_menu()
        cpu.mem_write(address, bytes([normal]))
    if len(packets) != 12 or recoveries != [1] * 6:
        raise AssertionError("A blocked menu action sent a wireless frame")

    def display(group: int, denominator: int) -> None:
        cpu.reg_write(UC_ARM_REG_SP, 0x2001FBC0)
        cpu.reg_write(UC_ARM_REG_R8, powers + group)
        run(cpu, 0x0802008C, 0x08020150)
        if int.from_bytes(cpu.mem_read(0x20000E3A, 2), "little") != denominator:
            raise AssertionError(f"Group {group} must display 1/{denominator}")

    def step(site: int, direction: int, group: int, *, touch: bool = False, new_batch: bool = True) -> None:
        if new_batch:
            cpu.mem_write(0x2001FBC5, b"\x00")
        frame = 32 if touch else (16 if direction else 20)
        cpu.reg_write(UC_ARM_REG_SP, 0x2001FBC0 - frame)
        cpu.reg_write(UC_ARM_REG_R0, direction)
        cpu.reg_write(UC_ARM_REG_R1, 70)
        cpu.reg_write(UC_ARM_REG_R2, 3)
        cpu.reg_write(UC_ARM_REG_R3, powers)
        cpu.reg_write(UC_ARM_REG_R4, 0x20000AEC)
        cpu.reg_write(UC_ARM_REG_R5, powers)
        cpu.mem_write(0x20000AEC, bytes([group]))
        run(cpu, site, site + 4)
        if cpu.reg_read(UC_ARM_REG_R0) != 70:
            raise AssertionError("Remote override escaped into the lamp's own power")

    for group in (1, 2, 3):
        cpu.mem_write(rx_group, bytes([group]))
        cpu.mem_write(powers + group, b"\x46")
        for power, denominator in ((80, 256), (90, 512)):
            cpu.mem_write(display_cache + group, b"\x46")
            step(0x08014AA8, 1, group)
            if cpu.mem_read(display_cache + group, 1)[0] != 0xFF:
                raise AssertionError("Changing an RX group must invalidate its display cache")
            step(0x08014AA8, 1, group, new_batch=False)
            display(group, denominator)
            press_menu()
            if packets[-1] != bytes((0xA9, 9 + group, 0xBC, power)):
                raise AssertionError("RX group override did not reach the native radio formatter")
        for denominator in (256, 128):
            step(0x0801DB0A, 0, group)
            display(group, denominator)

    cpu.mem_write(0x20000828, b"\x03")
    cpu.mem_write(0x20000BE7, b"\x01")
    cpu.mem_write(0x20000AFC, b"\x01" * 4)
    cpu.mem_write(powers, b"\x46" * 4)
    cpu.mem_write(tx_cache, b"\x46" * 4)

    def poll_group(group: int, power: int) -> None:
        cpu.reg_write(UC_ARM_REG_R0, group)
        cpu.reg_write(UC_ARM_REG_R4, group - 1)
        cpu.reg_write(UC_ARM_REG_R5, group_base)
        cpu.reg_write(UC_ARM_REG_R6, tx_cache)
        cpu.reg_write(UC_ARM_REG_R7, powers)
        run(cpu, 0x080276BE, 0x080276D6)
        if packets[-1] != bytes((0xA9, 9 + group, 0xBC, power)):
            raise AssertionError("Incorrect TX power from the stock update poll")
        if cpu.mem_read(tx_cache + group, 1)[0] != 70:
            raise AssertionError("Stock group power cache was not synchronized")

    step(0x08024F80, 1, 1, touch=True)
    display(1, 256)
    poll_group(1, 80)
    for site in (0x08024FA2, 0x0801499A):
        step(site, 1, 2, touch=site == 0x08024FA2)
    display(2, 512)
    poll_group(2, 90)
    display(1, 256)
    display(3, 128)
    step(0x08024F80, 1, 0, touch=True)
    display(0, 128)
    if bytes(cpu.mem_read(shadows, 3)) != bytes((80, 90, 0)):
        raise AssertionError("Changing one group must leave all other groups unchanged")

    # The shutter and test-flash send paths also use the A9 formatter.
    for command, power, sent in ((0xBC, 70, 90), (0xBC, 0xFF, 0xFF), (0xBD, 70, 70)):
        cpu.reg_write(UC_ARM_REG_R0, 2)
        cpu.reg_write(UC_ARM_REG_R1, command)
        cpu.reg_write(UC_ARM_REG_R2, power)
        run(cpu, 0x08018F40, 0x08018F44)
        if packets[-1] != bytes((0xA9, 0x0B, command, sent)):
            raise AssertionError("Incorrect shutter-time A9 packet")

    step(0x08024F3C, 0, 2, touch=True)
    display(2, 256)
    poll_group(2, 80)
    step(0x0801D902, 0, 2)
    display(2, 128)
    poll_group(2, 70)
    if bytes(cpu.mem_read(powers, 4)) != b"\x46" * 4:
        raise AssertionError("Remote extension changed iT32R local power")
    print("RX MENU: A/B/C native frame bytes, RX restore call and rejected states passed")
    print("TX Gr and RX: group isolation, wheel/touch, native 1/256 and 1/512 display and RF payload passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    verify_image(read_stock(args.stock), args.image.read_bytes())


if __name__ == "__main__":
    main()
