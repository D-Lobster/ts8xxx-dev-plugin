"""TS-LINK Pro frame codec and verified protocol metadata."""
from dataclasses import dataclass

MAX_HID_DATA_SIZE = 64
MAX_PAYLOAD_SIZE = MAX_HID_DATA_SIZE - 4
ONLINE_FLASH_CHUNK_SIZE = 56
ONLINE_FLASH_ADDRESS_MAX = 0xFFFF
OFFLINE_FIRMWARE_CHUNK_SIZE = 56
OFFLINE_FIRMWARE_ADDRESS_MAX = 0xFFFFFFFF

# Status strings recovered from the original Qt programmer's error-code table.
STATUS_TEXT = {
    0x0000: "usual",
    0x6800: "usual",
    0x6801: "frame verify",
    0x6802: "frame format",
    0x6803: "frame length",
    0x6804: "frame timeout",
    0x6805: "frame parse",
    0x6806: "frame cmd",
    0x6807: "frame execute",
    0x6808: "frame busy",
    0x6809: "address",
    0x680A: "chip connect",
    0x680B: "sram run",
    0x680C: "firmware verify",
    0x680D: "busy",
    0x680E: "password invalid",
    0x680F: "CRC32 invalid",
    0x6810: "config word invalid",
    0x6811: "unknown",
}

# Protocol V1.2: 0x02 is the TS800x firmware programming-algorithm family.
# TS8001 is an operator-confirmed member of that family for this project.
_MODEL_ALGORITHMS = {
    "TS8001": ("TS800x", 0x02),
}


class FrameError(ValueError):
    """Malformed frame, invalid response, or unsupported chip-model mapping."""


@dataclass(frozen=True)
class Frame:
    head: int
    command: int
    payload: bytes
    checksum: int


def build_frame(head: int, command: int, payload: bytes = b"") -> bytes:
    if not 0 <= head <= 0xFF or not 0 <= command <= 0xFF:
        raise FrameError("head and command must be bytes")
    payload = bytes(payload)
    if len(payload) > MAX_PAYLOAD_SIZE:
        raise FrameError(f"payload exceeds {MAX_PAYLOAD_SIZE} bytes")
    body = bytes((head, command, len(payload))) + payload
    return body + bytes((sum(body) & 0xFF,))


def parse_frame(
    raw: bytes,
    expected_head: int | None = None,
    expected_command: int | None = None,
) -> Frame:
    raw = bytes(raw)
    if len(raw) < 4:
        raise FrameError("frame is shorter than the 4-byte minimum")
    head, command, length = raw[:3]
    if length > MAX_PAYLOAD_SIZE:
        raise FrameError(f"declared payload length {length} exceeds HID limit")
    frame_size = 4 + length
    if len(raw) < frame_size:
        raise FrameError(
            f"truncated frame: expected {frame_size} bytes, received {len(raw)}"
        )
    frame = raw[:frame_size]
    checksum = frame[-1]
    calculated = sum(frame[:-1]) & 0xFF
    if checksum != calculated:
        raise FrameError(
            f"checksum mismatch: received 0x{checksum:02X}, "
            f"calculated 0x{calculated:02X}"
        )
    if expected_head is not None and head != expected_head:
        raise FrameError(
            f"unexpected frame head 0x{head:02X}; expected 0x{expected_head:02X}"
        )
    if expected_command is not None and command != expected_command:
        raise FrameError(
            f"unexpected command 0x{command:02X}; expected 0x{expected_command:02X}"
        )
    return Frame(head, command, frame[3:-1], checksum)


def decode_status_payload(payload: bytes) -> tuple[int, bytes]:
    payload = bytes(payload)
    if len(payload) < 2:
        raise FrameError(f"response PDU must contain a 2-byte status, got {len(payload)}")
    return int.from_bytes(payload[:2], "big"), payload[2:]


def status_description(status: int) -> str:
    return STATUS_TEXT.get(status, "unmapped status")


def require_success_status(status: int) -> None:
    if status != 0x9000:
        detail = status_description(status)
        raise FrameError(f"target returned status 0x{status:04X} ({detail})")


def decode_chip_id_response(payload: bytes) -> tuple[int, int]:
    """Decode 0x51/0x03 PDU: BE status word + LE 32-bit raw chip ID."""
    payload = bytes(payload)
    if len(payload) != 6:
        raise FrameError(f"chip-ID response must contain 6 PDU bytes, got {len(payload)}")
    status = int.from_bytes(payload[:2], "big")
    chip_id = int.from_bytes(payload[2:6], "little")
    return status, chip_id


def build_programmer_version_request() -> bytes:
    """Build the Qt-confirmed offline programmer version request: FF 10 01 08 18."""
    return build_frame(0xFF, 0x10, b"\x08")


def decode_programmer_version_response(payload: bytes) -> bytes:
    """Decode 0xFF/0x10 PDU: 2-byte status followed by 8 raw version-info bytes."""
    status, version_info = decode_status_payload(payload)
    require_success_status(status)
    if len(version_info) != 8:
        raise FrameError(
            f"programmer version response must contain 8 info bytes, got {len(version_info)}"
        )
    return version_info


def build_online_flash_read_request(address: int, read_length: int) -> bytes:
    """Build online 0x51/0x0A request: 16-bit BE offset + one-byte length."""
    if not 0 <= address <= ONLINE_FLASH_ADDRESS_MAX:
        raise FrameError("online Flash offset must fit in 16 bits")
    if not 1 <= read_length <= ONLINE_FLASH_CHUNK_SIZE:
        raise FrameError(
            f"online Flash read length must be 1..{ONLINE_FLASH_CHUNK_SIZE} bytes"
        )
    pdu = address.to_bytes(2, "big") + bytes((read_length,))
    return build_frame(0x51, 0x0A, pdu)


def decode_online_flash_read_response(payload: bytes, expected_length: int) -> bytes:
    """Decode online 0x51/0x0A PDU: BE status word followed by read data."""
    status, data = decode_status_payload(payload)
    require_success_status(status)
    if len(data) != expected_length:
        raise FrameError(
            f"Flash read returned {len(data)} data bytes; expected {expected_length}"
        )
    return data


def iter_online_flash_read_chunks(address: int, length: int):
    """Yield (16-bit offset, chunk length) without wrapping the online address."""
    if not 0 <= address <= ONLINE_FLASH_ADDRESS_MAX:
        raise FrameError("online Flash offset must fit in 16 bits")
    if length <= 0:
        raise FrameError("Flash read length must be positive")
    if address + length > ONLINE_FLASH_ADDRESS_MAX + 1:
        raise FrameError("online Flash read would wrap the 16-bit address space")
    current = address
    remaining = length
    while remaining:
        chunk = min(ONLINE_FLASH_CHUNK_SIZE, remaining)
        yield current, chunk
        current += chunk
        remaining -= chunk


def build_offline_firmware_read_request(address: int, read_length: int) -> bytes:
    """Build offline 0xFF/0x23: 32-bit BE address + one-byte read length."""
    if not 0 <= address <= OFFLINE_FIRMWARE_ADDRESS_MAX:
        raise FrameError("offline programmer firmware-store address must fit in 32 bits")
    if not 1 <= read_length <= OFFLINE_FIRMWARE_CHUNK_SIZE:
        raise FrameError(
            f"offline programmer firmware-store read length must be 1..{OFFLINE_FIRMWARE_CHUNK_SIZE} bytes"
        )
    pdu = address.to_bytes(4, "big") + bytes((read_length,))
    return build_frame(0xFF, 0x23, pdu)


def decode_offline_firmware_read_response(payload: bytes, expected_length: int) -> bytes:
    """Decode offline 0xFF/0x23 response: BE status word followed by Flash data."""
    status, data = decode_status_payload(payload)
    require_success_status(status)
    if len(data) != expected_length:
        raise FrameError(
            f"offline programmer firmware-store read returned {len(data)} data bytes; expected {expected_length}"
        )
    return data


def iter_offline_firmware_read_chunks(address: int, length: int):
    """Yield (32-bit address, chunk length) using the Qt 56-byte chunk size."""
    if not 0 <= address <= OFFLINE_FIRMWARE_ADDRESS_MAX:
        raise FrameError("offline programmer firmware-store address must fit in 32 bits")
    if length <= 0:
        raise FrameError("Flash read length must be positive")
    if address + length > OFFLINE_FIRMWARE_ADDRESS_MAX + 1:
        raise FrameError("offline programmer firmware-store read would overflow the 32-bit address space")
    current = address
    remaining = length
    while remaining:
        chunk = min(OFFLINE_FIRMWARE_CHUNK_SIZE, remaining)
        yield current, chunk
        current += chunk
        remaining -= chunk


def programming_algorithm_for_model(model: str) -> tuple[str, int]:
    """Return (family, algorithm ID) from the V1.2 model-family table."""
    normalized = str(model).strip().upper()
    try:
        return _MODEL_ALGORITHMS[normalized]
    except KeyError as exc:
        raise FrameError(f"no verified TS-LINK algorithm mapping for {model!r}") from exc


# Offline user-firmware metadata and upload commands (Protocol V1.2 + Qt binary).
OFFLINE_FIRMWARE_INFO_SIZE = 56
OFFLINE_FIRMWARE_INFO_READ_SIZE = 0x38
OFFLINE_FIRMWARE_ALGORITHM_TS800X = 0x02


def build_offline_firmware_info_read_request() -> bytes:
    """Qt-confirmed FF/20 request: one-byte PDU 0x38 asks for 56-byte header."""
    return build_frame(0xFF, 0x20, bytes((OFFLINE_FIRMWARE_INFO_READ_SIZE,)))


def decode_offline_firmware_info_response(payload: bytes) -> bytes:
    """Decode FF/20 response: BE status + 56-byte firmware header."""
    status, data = decode_status_payload(payload)
    require_success_status(status)
    if len(data) != OFFLINE_FIRMWARE_INFO_SIZE:
        raise FrameError(
            f"offline firmware info must contain {OFFLINE_FIRMWARE_INFO_SIZE} bytes, "
            f"got {len(data)}"
        )
    return data


def parse_offline_firmware_info(data: bytes) -> dict:
    """Decode the 56-byte header layout recovered from the Qt implementation."""
    data = bytes(data)
    if len(data) != OFFLINE_FIRMWARE_INFO_SIZE:
        raise FrameError(
            f"offline firmware info must contain {OFFLINE_FIRMWARE_INFO_SIZE} bytes, "
            f"got {len(data)}"
        )
    return {
        "description_raw": data[0:30],
        "description": data[0:30].split(bytes((0,)), 1)[0].decode("latin-1", "replace"),
        "algorithm_id": data[30],
        "error_code": data[31],
        "info_enable": data[32],
        "mac_enable": data[33],
        "reserved": data[34:36],
        "firmware_size": int.from_bytes(data[36:40], "big"),
        "firmware_crc32": int.from_bytes(data[40:44], "big"),
        "firmware_checksum": int.from_bytes(data[44:48], "big"),
        "program_start_address": int.from_bytes(data[48:52], "big"),
        "header_crc32": int.from_bytes(data[52:56], "big"),
        "raw": data,
    }


def build_offline_firmware_info_write_request(header: bytes) -> bytes:
    """Build FF/21 header upload; Qt binary sends exactly 0x38 bytes."""
    header = bytes(header)
    if len(header) != OFFLINE_FIRMWARE_INFO_SIZE:
        raise FrameError(
            f"offline firmware header must be {OFFLINE_FIRMWARE_INFO_SIZE} bytes"
        )
    return build_frame(0xFF, 0x21, header)


def build_offline_firmware_write_request(address: int, data: bytes) -> bytes:
    """Build FF/22: 32-bit BE target-program address + up to 56 firmware bytes."""
    data = bytes(data)
    if not 0 <= address <= OFFLINE_FIRMWARE_ADDRESS_MAX:
        raise FrameError("offline firmware write address must fit in 32 bits")
    if not 1 <= len(data) <= OFFLINE_FIRMWARE_CHUNK_SIZE:
        raise FrameError(
            f"offline firmware write data length must be 1..{OFFLINE_FIRMWARE_CHUNK_SIZE}"
        )
    return build_frame(0xFF, 0x22, address.to_bytes(4, "big") + data)


def build_program_count_set_request(count: int, password: bytes) -> bytes:
    """Build FF/01: unchanged-or-new count (BE32) + 16-byte password field."""
    if not 0 <= count <= 0xFFFFFFFF:
        raise FrameError("program count must fit in 32 bits")
    password = bytes(password)
    if len(password) > 16:
        raise FrameError("programmer password must be at most 16 bytes")
    password_field = password.ljust(16, bytes((0,)))
    return build_frame(0xFF, 0x01, count.to_bytes(4, "big") + password_field)


def build_program_count_read_request() -> bytes:
    """Build Qt-confirmed FF/03 request with one-byte PDU 0x04."""
    return build_frame(0xFF, 0x03, bytes((0x04,)))


def decode_program_count_response(payload: bytes) -> int:
    """Decode FF/03 response: BE status + 4-byte BE remaining count."""
    status, data = decode_status_payload(payload)
    require_success_status(status)
    if len(data) != 4:
        raise FrameError(f"program count response must contain 4 bytes, got {len(data)}")
    return int.from_bytes(data, "big")
