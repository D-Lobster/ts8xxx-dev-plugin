"""CMSIS-DAP packet helpers for the TS-LINK Pro SWD transport.

This module is deliberately separate from the vendor 0x51 / 0xFF frames.
"""
from dataclasses import dataclass


DAP_INFO = 0x00
DAP_CONNECT = 0x02
DAP_DISCONNECT = 0x03
DAP_TRANSFER_CONFIGURE = 0x04
DAP_TRANSFER = 0x05
DAP_SWJ_PINS = 0x10
DAP_SWJ_CLOCK = 0x11
DAP_SWJ_SEQUENCE = 0x12
DAP_SWD_CONFIGURE = 0x13

DAP_PORT_SWD = 0x01
DAP_TRANSFER_DP_READ = 0x02
DAP_TRANSFER_ACK_OK = 0x01
DAP_TRANSFER_ACK_WAIT = 0x02
DAP_TRANSFER_ACK_FAULT = 0x04
DAP_TRANSFER_ACK_NO_ACK = 0x07


class CMSISDAPError(ValueError):
    """Malformed CMSIS-DAP response or failed SWD transaction."""


@dataclass(frozen=True)
class DAPTransferResult:
    count: int
    response: int
    data: tuple[int, ...]

    @property
    def ack(self) -> int:
        return self.response & 0x07


def build_connect(port: int = DAP_PORT_SWD) -> bytes:
    if port not in (0, DAP_PORT_SWD, 2):
        raise CMSISDAPError("unsupported CMSIS-DAP port")
    return bytes((DAP_CONNECT, port))


def build_disconnect() -> bytes:
    return bytes((DAP_DISCONNECT,))


def build_transfer_configure(
    idle_cycles: int = 0,
    wait_retry: int = 1000,
    match_retry: int = 100,
) -> bytes:
    if not 0 <= idle_cycles <= 0xFF:
        raise CMSISDAPError("idle_cycles must fit in one byte")
    if not 0 <= wait_retry <= 0xFFFF or not 0 <= match_retry <= 0xFFFF:
        raise CMSISDAPError("retry values must fit in 16 bits")
    return (
        bytes((DAP_TRANSFER_CONFIGURE, idle_cycles))
        + wait_retry.to_bytes(2, "little")
        + match_retry.to_bytes(2, "little")
    )


def build_swj_clock(clock_hz: int) -> bytes:
    if not 1 <= clock_hz <= 0xFFFFFFFF:
        raise CMSISDAPError("SWJ clock must be in the range 1..0xFFFFFFFF Hz")
    return bytes((DAP_SWJ_CLOCK,)) + clock_hz.to_bytes(4, "little")


def build_swd_configure(turnaround: int = 0, data_phase: bool = False) -> bytes:
    if not 0 <= turnaround <= 3:
        raise CMSISDAPError("SWD turnaround must be 0..3")
    config = turnaround | (0x04 if data_phase else 0)
    return bytes((DAP_SWD_CONFIGURE, config))


def build_swj_sequence(bit_count: int, data: bytes) -> bytes:
    data = bytes(data)
    if not 1 <= bit_count <= 256:
        raise CMSISDAPError("SWJ sequence bit count must be 1..256")
    expected = (bit_count + 7) // 8
    if len(data) != expected:
        raise CMSISDAPError(
            f"SWJ sequence requires {expected} data bytes for {bit_count} bits"
        )
    encoded_count = 0 if bit_count == 256 else bit_count
    return bytes((DAP_SWJ_SEQUENCE, encoded_count)) + data


def build_swj_pins(pin_value: int = 0, pin_select: int = 0, wait_us: int = 0) -> bytes:
    if not 0 <= pin_value <= 0xFF or not 0 <= pin_select <= 0xFF:
        raise CMSISDAPError("SWJ pin value/select must fit in one byte")
    if not 0 <= wait_us <= 0xFFFFFFFF:
        raise CMSISDAPError("SWJ pin wait time must fit in 32 bits")
    return (
        bytes((DAP_SWJ_PINS, pin_value, pin_select))
        + wait_us.to_bytes(4, "little")
    )


def build_transfer_read_dp_idcode() -> bytes:
    """Read DP register address 0x00 (IDCODE) using one SWD DP read."""
    return bytes((DAP_TRANSFER, 0x00, 0x01, DAP_TRANSFER_DP_READ))


def decode_status_response(response: bytes, expected_command: int) -> int:
    response = bytes(response)
    if len(response) < 2:
        raise CMSISDAPError("CMSIS-DAP status response is truncated")
    if response[0] != expected_command:
        raise CMSISDAPError(
            f"unexpected CMSIS-DAP response command 0x{response[0]:02X}; "
            f"expected 0x{expected_command:02X}"
        )
    status = response[1]
    if status != 0:
        raise CMSISDAPError(
            f"CMSIS-DAP command 0x{expected_command:02X} returned status 0x{status:02X}"
        )
    return status


def decode_connect_response(response: bytes, expected_port: int = DAP_PORT_SWD) -> int:
    response = bytes(response)
    if len(response) < 2 or response[0] != DAP_CONNECT:
        raise CMSISDAPError("invalid DAP_Connect response")
    if response[1] != expected_port:
        raise CMSISDAPError(
            f"DAP_Connect selected port 0x{response[1]:02X}; "
            f"expected 0x{expected_port:02X}"
        )
    return response[1]


def decode_transfer_response(
    response: bytes,
    expected_count: int = 1,
) -> DAPTransferResult:
    """Decode DAP_Transfer; data words are little-endian."""
    response = bytes(response)
    if len(response) < 3 or response[0] != DAP_TRANSFER:
        raise CMSISDAPError("invalid DAP_Transfer response")
    count = response[1]
    transfer_status = response[2]
    ack = transfer_status & 0x07

    if ack == DAP_TRANSFER_ACK_NO_ACK:
        raise CMSISDAPError(
            "SWD DAP_Transfer returned NO_ACK "
            f"(transfer_count={count}, response=0x{transfer_status:02X})"
        )
    if ack == DAP_TRANSFER_ACK_WAIT:
        raise CMSISDAPError(
            f"SWD DAP_Transfer returned WAIT (response=0x{transfer_status:02X})"
        )
    if ack == DAP_TRANSFER_ACK_FAULT:
        raise CMSISDAPError(
            f"SWD DAP_Transfer returned FAULT (response=0x{transfer_status:02X})"
        )
    if transfer_status & 0x08:
        raise CMSISDAPError(
            f"SWD DAP_Transfer protocol error (response=0x{transfer_status:02X})"
        )
    if transfer_status & 0x10:
        raise CMSISDAPError(
            f"DAP_Transfer value mismatch (response=0x{transfer_status:02X})"
        )
    if ack != DAP_TRANSFER_ACK_OK:
        raise CMSISDAPError(
            f"unexpected SWD ACK 0x{ack:02X} (response=0x{transfer_status:02X})"
        )
    if count != expected_count:
        raise CMSISDAPError(
            f"DAP_Transfer completed {count}/{expected_count} transfers"
        )

    data_end = 3 + count * 4
    if len(response) < data_end:
        raise CMSISDAPError(
            f"DAP_Transfer response is truncated: expected {data_end} bytes, "
            f"received {len(response)}"
        )
    words = tuple(
        int.from_bytes(response[offset:offset + 4], "little")
        for offset in range(3, data_end, 4)
    )
    return DAPTransferResult(count, transfer_status, words)
