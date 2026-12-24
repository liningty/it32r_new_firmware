"""Build an iT32R V1.02 experimental step-control image."""

import argparse
from hashlib import md5, sha256
from pathlib import Path
import subprocess
import zipfile


FLASH_BASE = 0x0800C000
BODY_END = 0x0E1000
STOCK_SHA256 = "42292e1dc1b80e85564af0d586e7eab08a2c671a1c4a756e5d561f5b1a4ddb13"
STOCK_FILENAME = "iT32R_V1.02.bin"

# Step mode at 0x20000115: 0 selects the native tenth-stop path.
# In the initializer r0 is zero until the epilogue. The two callers
# discard its return value, and r1 is caller-saved.
# In the settings reset routine r5 is the existing zero register.
PATCHES = (
    (0x08015178, "8cf80020", "8cf80000"),
    (0x080152C0, "20480270", "20490870"),
    (0x08023F7E, "1370", "1570"),
)


def read_stock(path: Path) -> bytes:
    if path.suffix.lower() != ".zip":
        return path.read_bytes()

    with zipfile.ZipFile(path) as archive:
        candidates = [
            entry for entry in archive.infolist()
            if entry.filename.rsplit("/", 1)[-1] == STOCK_FILENAME
        ]
        if len(candidates) != 1 or candidates[0].file_size != 921641:
            raise ValueError("Expected exactly one stock iT32R V1.02 image in the ZIP")
        return archive.read(candidates[0])


def build(
    stock: bytes,
    profile: str = "fine-step",
    *,
    power_256: bool = False,
    lamp_shortcut: bool = False,
    nikon_rear: bool = False,
    rx_group_push: bool = False,
) -> bytes:
    if sha256(stock).hexdigest() != STOCK_SHA256:
        raise ValueError("Input does not match the official iT32R V1.02 image")
    if rx_group_push and profile != "wheel-toggle":
        raise ValueError("RX group push uses the wheel-toggle polling hooks")

    image = bytearray(stock)
    if profile == "wheel-toggle":
        from wheel_toggle import install

        install(image)
    elif profile == "fine-step":
        apply_fixed_step(stock, image)
    else:
        raise ValueError(f"Unknown profile: {profile}")

    if power_256:
        from low_power import install as install_low_power

        install_low_power(image, FLASH_BASE)
    if lamp_shortcut or rx_group_push:
        from lamp_shortcut import install as install_lamp_shortcut

        install_lamp_shortcut(image, FLASH_BASE, rx_group_push=rx_group_push)
    if nikon_rear:
        from nikon_rear import install as install_nikon_rear

        install_nikon_rear(image)

    # Preserve the package format and update its body checksum.
    image[BODY_END:BODY_END + 16] = md5(image[:BODY_END]).digest()
    return bytes(image)


def apply_fixed_step(stock: bytes, image: bytearray) -> None:
    for address, expected_hex, replacement_hex in PATCHES:
        offset = address - FLASH_BASE
        expected = bytes.fromhex(expected_hex)
        replacement = bytes.fromhex(replacement_hex)
        if len(expected) != len(replacement) or stock[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected instructions at 0x{address:08X}")
        image[offset:offset + len(expected)] = replacement


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path, help="Official iT32R V1.02 ZIP or BIN")
    parser.add_argument("output_dir", type=Path, help="Directory for the experimental BIN")
    parser.add_argument("--profile", choices=("fine-step", "wheel-toggle"), default="fine-step")
    parser.add_argument("--power-256", action="store_true", help="Extend M and S1/S2 to 1/256")
    parser.add_argument("--lamp-shortcut", action="store_true", help="Toggle the local lamp with MENU hold")
    parser.add_argument("--nikon-rear", action="store_true", help="Keep the X5N rear state in TX mode")
    parser.add_argument("--rx-group-push", action="store_true",
                        help="Extend remote Gr power and send the selected RX group on MENU hold")
    args = parser.parse_args()

    try:
        image = build(
            read_stock(args.stock), args.profile,
            power_256=args.power_256, lamp_shortcut=args.lamp_shortcut,
            nikon_rear=args.nikon_rear,
            rx_group_push=args.rx_group_push,
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / STOCK_FILENAME
        with output.open("xb") as stream:
            stream.write(image)
    except (OSError, ValueError, ImportError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")

    print(output.resolve())
    print(f"SHA-256 {sha256(image).hexdigest()}")


if __name__ == "__main__":
    main()
