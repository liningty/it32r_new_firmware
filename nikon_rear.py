"""Keep the Nikon rear-curtain state bit in X5N transmitter TTL and M."""

X5N_OFFSET = 0x0A0000
X5N_SIZE = 0x8000
X5N_FLASH_BASE = 0x08002000
MODE_CHECK = 0x08007AEA
PATCH_OFFSET = X5N_OFFSET + MODE_CHECK - X5N_FLASH_BASE


def install(image: bytearray) -> None:
    # Keep the exposure-mode checks that follow this branch, including Multi.
    if image[PATCH_OFFSET:PATCH_OFFSET + 2] != bytes.fromhex("05d1"):
        raise ValueError("Unexpected X5N rear-curtain mode check")
    image[PATCH_OFFSET:PATCH_OFFSET + 2] = bytes.fromhex("00bf")
