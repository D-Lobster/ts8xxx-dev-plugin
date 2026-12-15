"""TS-LINK Pro offline firmware image preparation.

The Intel HEX parser is reused from the existing TS800X UART-download skill so
address handling and overlap checks stay consistent across the plugin.
"""
from pathlib import Path
import sys


TS800X_FLASH_BASE = 0x10000000
TS800X_FLASH_END = 0x10040000
TS800X_FLASH_SIZE = TS800X_FLASH_END - TS800X_FLASH_BASE
TS800X_APPLICATION_BASE = 0x10002000


class FirmwareImageError(ValueError):
    pass


def crc32_mpeg2(data: bytes, seed: int = 0xFFFFFFFF) -> int:
    """Match Utils::utils_Calc_Crc32_MPEG2 (poly 04C11DB7, no xorout)."""
    crc = seed & 0xFFFFFFFF
    for byte in bytes(data):
        crc ^= byte << 24
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
    return crc


def checksum32_words(data: bytes) -> int:
    """Match Utils::utils_Calc_CheckSum32: LE uint32 word sum + trailing bytes."""
    data = bytes(data)
    total = 0
    full = len(data) & ~3
    for offset in range(0, full, 4):
        total = (total + int.from_bytes(data[offset:offset + 4], "little")) & 0xFFFFFFFF
    for byte in data[full:]:
        total = (total + byte) & 0xFFFFFFFF
    return total


def _parse_intel_hex(path: Path) -> tuple[bytes, int]:
    uart_skill_dir = Path(__file__).resolve().parent.parent / "ts800x-uart-download"
    if not (uart_skill_dir / "uart_download.py").is_file():
        raise FirmwareImageError(
            "existing ts800x-uart-download/uart_download.py parser is unavailable"
        )
    skill_path = str(uart_skill_dir)
    if skill_path not in sys.path:
        sys.path.insert(0, skill_path)
    try:
        from uart_download import parse_hex
    except Exception as exc:
        raise FirmwareImageError(
            f"cannot load the existing TS800X Intel HEX parser: {exc}"
        ) from exc
    try:
        data, address = parse_hex(str(path), max_span=TS800X_FLASH_SIZE)
    except Exception as exc:
        raise FirmwareImageError(f"Intel HEX parse failed: {exc}") from exc
    return bytes(data), int(address)


def load_firmware_image(path: str | Path, address: int | None = None) -> tuple[bytes, int]:
    """Load HEX (address from records) or BIN (explicit base address)."""
    image_path = Path(path)
    if not image_path.is_file():
        raise FirmwareImageError(f"firmware file does not exist: {image_path}")

    suffix = image_path.suffix.lower()
    if suffix == ".hex":
        data, start_address = _parse_intel_hex(image_path)
    elif suffix == ".bin":
        if address is None:
            raise FirmwareImageError("BIN requires an explicit --address")
        data = image_path.read_bytes()
        start_address = int(address)
    else:
        raise FirmwareImageError("only Intel HEX (.hex) and raw binary (.bin) are supported")

    if not data:
        raise FirmwareImageError("firmware image is empty")
    if start_address % 4:
        raise FirmwareImageError(
            f"firmware start address 0x{start_address:08X} is not 4-byte aligned"
        )
    end_address = start_address + len(data)
    if start_address < TS800X_FLASH_BASE or end_address > TS800X_FLASH_END:
        raise FirmwareImageError(
            f"firmware range 0x{start_address:08X}..0x{end_address - 1:08X} "
            f"exceeds TS800X Flash 0x{TS800X_FLASH_BASE:08X}..0x{TS800X_FLASH_END - 1:08X}"
        )
    if len(data) > TS800X_FLASH_SIZE:
        raise FirmwareImageError("firmware image exceeds the 256 KiB TS800X Flash window")
    return data, start_address


def build_offline_firmware_header(
    data: bytes,
    start_address: int,
    description: str,
    algorithm_id: int = 0x02,
    info_enable: int = 0,
    mac_enable: int = 0,
) -> bytes:
    """Build the Qt-confirmed 56-byte FF/21 firmware header."""
    data = bytes(data)
    if not data:
        raise FirmwareImageError("firmware image is empty")
    if not 0 <= start_address <= 0xFFFFFFFF:
        raise FirmwareImageError("firmware start address must fit in 32 bits")
    if not 0 <= algorithm_id <= 0xFF:
        raise FirmwareImageError("algorithm ID must fit in one byte")
    if not 0 <= info_enable <= 0xFF or not 0 <= mac_enable <= 0xFF:
        raise FirmwareImageError("INFO_EN and MAC_EN must fit in one byte")
    if len(data) > 0xFFFFFFFF:
        raise FirmwareImageError("firmware image is too large for the 32-bit size field")

    try:
        description_bytes = description.encode("latin-1")
    except UnicodeEncodeError as exc:
        raise FirmwareImageError(
            "firmware description must be Latin-1 / ASCII compatible"
        ) from exc
    if len(description_bytes) > 29:
        raise FirmwareImageError("firmware description must be at most 29 bytes")

    # Layout recovered from Qt flash_DL_FirmwareHeadInfo:
    # desc[30], algo, error, INFO_EN, MAC_EN, reserved[2],
    # size BE32, image CRC32/MPEG-2 BE32, word checksum BE32,
    # target start address BE32, header CRC32/MPEG-2 BE32.
    header = bytearray(56)
    header[0:30] = description_bytes.ljust(30, bytes((0,)))
    header[30] = algorithm_id
    header[31] = 0
    header[32] = info_enable
    header[33] = mac_enable
    header[34:36] = bytes((0, 0))
    header[36:40] = len(data).to_bytes(4, "big")
    header[40:44] = crc32_mpeg2(data).to_bytes(4, "big")
    header[44:48] = checksum32_words(data).to_bytes(4, "big")
    header[48:52] = start_address.to_bytes(4, "big")
    header[52:56] = bytes((0, 0, 0, 0))

    # Qt computes CRC32/MPEG-2 over all 0x38 bytes while this field is zero,
    # then stores the result in the final four bytes.
    header_crc = crc32_mpeg2(header)
    header[52:56] = header_crc.to_bytes(4, "big")
    return bytes(header)
