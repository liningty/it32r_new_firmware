"""Enable the two existing 1/256 flash-power table ranges on iT32R V1.02."""

# Matched iT32R instructions for the semantics described by iT32-unleashed v1.0.
# Each entry stores the complete stock instruction and its new immediate.
SITES = (
    # M stepper (HSS on-camera clamp is separate)
    (0x0802E674, "4629", 0x50),
    (0x0802E67C, "4621", 0x50),
    (0x0802E696, "4629", 0x50),
    # Displayed power
    (0x08020048, "4628", 0x50),
    (0x08020050, "4620", 0x50),
    # Group mode transitions
    (0x0801FDA6, "4ff0460e", 0x50),
    (0x0801FE08, "bcf1460f", 0x50),
    (0x0801FE7E, "bcf1460f", 0x50),
    # Settings restore, direct setter, and TTL-to-M transfer
    (0x08023B62, "4629", 0x50),
    (0x08023B66, "4621", 0x50),
    (0x08026DC8, "462a", 0x50),
    (0x08026DD0, "4622", 0x50),
    (0x0802FA32, "4628", 0x50),
    (0x0802FA36, "4620", 0x50),
    # S1/S2 physical dial and settings restore
    (0x080149EC, "4629", 0x50),
    (0x080149F0, "4620", 0x50),
    (0x08014A06, "4629", 0x50),
    (0x08014A0A, "4620", 0x50),
    (0x0801D966, "4628", 0x50),
    (0x0801D96A, "4620", 0x50),
    (0x0801D998, "4628", 0x50),
    (0x0801D99C, "4620", 0x50),
    (0x08023F16, "4629", 0x50),
    (0x08023F1A, "4621", 0x50),
    # LVGL slider and bar refresh (three layouts)
    (0x0805924A, "4ff04608", 0x50),
    (0x0805924E, "4ff01509", 0x18),
    (0x0805937E, "4722", 0x51),
    (0x0805938C, "c0f14600", 0x50),
    (0x080593AA, "1522", 0x18),
    (0x080593B2, "1528", 0x18),
    (0x080593C0, "4622", 0x50),
    (0x080593C8, "4628", 0x50),
    (0x080594F8, "4722", 0x51),
    (0x08059506, "c0f14600", 0x50),
    (0x08059524, "1522", 0x18),
    (0x0805952C, "1528", 0x18),
    (0x08059532, "4622", 0x50),
    (0x0805953A, "4628", 0x50),
    (0x080596D8, "4722", 0x51),
    (0x080596EA, "c0f14600", 0x50),
    (0x08059708, "1522", 0x18),
    (0x08059710, "1528", 0x18),
    (0x08059714, "1520", 0x18),
    (0x08059786, "4622", 0x50),
    (0x0805978E, "4628", 0x50),
    (0x08059792, "4620", 0x50),
    # LVGL slider event handlers
    (0x080258A0, "c2f14602", 0x50),
    (0x080258B2, "1528", 0x18),
    (0x080258B6, "bbf1150f", 0x18),
    (0x080258F6, "1528", 0x18),
    (0x080258FE, "baf1150f", 0x18),
    (0x0802599C, "4628", 0x50),
    (0x080259A4, "bcf1460f", 0x50),
    (0x080259CA, "462a", 0x50),
    (0x080259DA, "4622", 0x50),
    (0x080259DC, "c2f14600", 0x50),
    (0x08025A7A, "152a", 0x18),
    (0x08025A7E, "1522", 0x18),
    (0x08025A80, "c2f11500", 0x18),
    (0x08025AB4, "c0f14600", 0x50),
    (0x080264FC, "c0f14600", 0x50),
    (0x0802650C, "152a", 0x18),
    (0x08026510, "152f", 0x18),
    (0x08026550, "152a", 0x18),
    (0x08026554, "152f", 0x18),
    (0x08026566, "1528", 0x18),
    (0x0802656A, "1520", 0x18),
    (0x0802656C, "c0f11500", 0x18),
    (0x080265A0, "c0f14700", 0x51),
    (0x080265B4, "462a", 0x50),
    (0x080265B8, "bcf1460f", 0x50),
    (0x080265CE, "4628", 0x50),
    (0x080265D2, "4620", 0x50),
    (0x080265D4, "c0f14602", 0x50),
    (0x0802AB90, "c0f14600", 0x50),
    (0x0802ABA0, "152a", 0x18),
    (0x0802ABA4, "152f", 0x18),
    (0x0802ABE4, "152a", 0x18),
    (0x0802ABE8, "152f", 0x18),
    (0x0802ABFA, "1528", 0x18),
    (0x0802ABFE, "1520", 0x18),
    (0x0802AC00, "c0f11500", 0x18),
    (0x0802AC34, "c0f14700", 0x51),
    (0x0802AC48, "462a", 0x50),
    (0x0802AC4C, "bcf1460f", 0x50),
    (0x0802AC62, "4628", 0x50),
    (0x0802AC66, "4620", 0x50),
    (0x0802AC68, "c0f14602", 0x50),
)


def install(image: bytearray, flash_base: int) -> None:
    for address, stock_hex, new_immediate in SITES:
        stock = bytes.fromhex(stock_hex)
        offset = address - flash_base
        if image[offset:offset + len(stock)] != stock:
            raise ValueError(f"Unexpected low-power instruction at 0x{address:08X}")
        immediate_offset = 0 if len(stock) == 2 else 2
        image[offset + immediate_offset] = new_immediate
