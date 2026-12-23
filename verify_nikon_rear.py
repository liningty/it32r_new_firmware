"""Check the optional X5N branch against the unmodified embedded image."""

import argparse
from hashlib import md5
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R5, UC_ARM_REG_R7, UC_CPU_ARM_CORTEX_M0

from build_firmware import BODY_END, read_stock
from nikon_rear import PATCH_OFFSET, X5N_FLASH_BASE, X5N_OFFSET, X5N_SIZE
from verify_firmware import run


def rear_flag(image: bytes, work_mode: int, flags: int, samples: int) -> int:
    cpu = Uc(UC_ARCH_ARM, UC_MODE_MCLASS | UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
    cpu.mem_map(X5N_FLASH_BASE, X5N_SIZE)
    cpu.mem_write(X5N_FLASH_BASE, image[X5N_OFFSET:X5N_OFFSET + X5N_SIZE])
    cpu.mem_map(0x20000000, 0x1000)
    cpu.mem_write(0x20000133, bytes([work_mode]))
    cpu.mem_write(0x20000128, bytes([flags]))
    cpu.reg_write(UC_ARM_REG_R5, samples)
    cpu.reg_write(UC_ARM_REG_R7, ((~samples) & 0x0F) << 28)
    run(cpu, 0x08007AD0, 0x08007AFA)
    return cpu.mem_read(0x20000128, 1)[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("feature_base", type=Path, help="Same build without --nikon-rear")
    parser.add_argument("experimental", type=Path)
    args = parser.parse_args()
    stock = read_stock(args.stock)
    base = args.feature_base.read_bytes()
    patched = args.experimental.read_bytes()
    if len(base) != len(stock) or len(patched) != len(stock):
        raise AssertionError("Package length differs from stock")
    if (base[X5N_OFFSET:BODY_END] != stock[X5N_OFFSET:BODY_END]
            or base[:PATCH_OFFSET] != patched[:PATCH_OFFSET]
            or base[PATCH_OFFSET + 2:BODY_END] != patched[PATCH_OFFSET + 2:BODY_END]
            or patched[PATCH_OFFSET:PATCH_OFFSET + 2] != bytes.fromhex("00bf")
            or base[BODY_END + 16:] != patched[BODY_END + 16:]
            or patched[BODY_END:BODY_END + 16] != md5(patched[:BODY_END]).digest()):
        raise AssertionError("Expected only the X5N branch and package checksum to change")

    cases = (
        # work mode, original state, four samples, stock result, patched result
        (0, 0x00, 0x0F, 0x08, 0x08),  # On-camera TTL.
        (3, 0x00, 0x0F, 0x00, 0x08),  # TX TTL.
        (3, 0x01, 0x0F, 0x01, 0x09),  # TX M.
        (3, 0x0A, 0x0F, 0x02, 0x02),  # Multi cannot use rear.
        (3, 0x09, 0x00, 0x01, 0x01),  # Switching back to front curtain.
        (3, 0x09, 0x07, 0x09, 0x09),  # Debounce preserves state during transition.
    )
    for work_mode, flags, samples, expected_stock, expected_patched in cases:
        if (rear_flag(stock, work_mode, flags, samples) != expected_stock
                or rear_flag(patched, work_mode, flags, samples) != expected_patched):
            raise AssertionError(f"Unexpected rear state for {work_mode=}, {flags=}, {samples=}")
    print("X5N rear state: stock comparison, TX TTL/M, Multi exclusion, front and debounce passed")


if __name__ == "__main__":
    main()
