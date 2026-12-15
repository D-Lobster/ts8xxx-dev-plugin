# TS-LINK Pro hardware validation baseline

Validation date: 2026-12-10
Host: Windows DESKTOP-M4J5TO1
Operation class: read-only USB/HID queries and protocol inspection

## Programmer

- Device: TS-Link CMSIS-DAP
- VID/PID: `0x5453 / 0x1002`
- USB device version: `0x0100`
- Product / manufacturer: `TS-Link CMSIS-DAP / TS-Device`
- Serial: `12345678` (observed unit; do not hardcode)
- HID usage: `0xFF00 / 0x0001`
- HID input/output reports: `65 / 65` bytes (Report ID included)
- CMSIS-DAP firmware: `2.0.0`
- CMSIS-DAP packet count / size: `64 / 64`
- CMSIS-DAP capabilities raw value: `0x31`

## Programmer firmware version

The Qt-derived offline version query was executed successfully:

```text
TX FF 10 01 08 18
RX FF 10 0A 90 00 01 00 06 00 14 19 07 19 FD
```

- Status: `0x9000`.
- Version-info bytes: `01 00 06 00 14 19 07 19`.
- Version field: `01 00 06 00`.
- Build-info field: `14 19 07 19`.
- Response checksum: `0xFD`.

This is distinct from CMSIS-DAP firmware version `2.0.0`.

## Target identity

- Target model: **TS8001**, confirmed by the operator for this connected board.
- Raw chip ID: `0x00000054`.
- Correlation scope: this board only; the raw ID is not yet an authoritative universal TS8001 ID mapping.
- Documented TS800x algorithm family ID: `0x02` (Protocol V1.2 table; distinct from raw chip ID).

Three consecutive `0x51/0x03` reads returned the same valid response:

```text
TX 51 03 00 54
RX 51 03 06 90 00 54 00 00 00 3E
```

- Status: `0x9000`.
- Checksum: `0x3E`, independently recomputed and matched.

## Qt-derived protocol distinction

- Online `0x51/0x09` write and `0x51/0x0A` read packagers use a 16-bit big-endian offset.
- Offline `0xFF/0x22` write and `0xFF/0x23` read packagers use a 32-bit big-endian address.
- Both paths use 56-byte data chunks in the inspected Qt build.
- Online Flash read response PDU is status(2) + data; Qt verifies returned data length.

## SDK linker layout checked

From local TS800X SDK v1.6.4:

- Flash info base: `0x10000000`.
- BLE / 2.4G app base: `0x10002000`.
- BLE / 2.4G app region size: `0x0003E000`.
- MCU load region: `0x10000000 / 0x00040000`.

The online command carries only a 16-bit offset. The low 16 bits of the BLE / 2.4G app base are `0x2000`; full-region online addressing / bank selection remains unresolved.

## Online read attempt before initialization

```text
TX 51 0A 03 20 00 10 8E
RX status 0x6806
```

- Requested offset: `0x2000`.
- Requested length: 16 bytes.
- Qt error map: `0x6806 = frame cmd`.
- No Flash data was returned.
- This request was sent before the Qt online initialization sequence; it is not accepted as proof that online Flash read is unsupported.

## Qt online initialization sequence recovered, not yet executed

The original Qt `flash_Process` path performs:

1. `0x51/0x02` (empty PDU).
2. Wait 500 ms.
3. `0x51/0x01` (empty PDU).
4. Wait 30 ms.
5. `0x51/0x04` (empty PDU).
6. `0x51/0x03` chip-ID query.

This sequence power-cycles and resets the target. It has not been executed because the TS-LINK VCC jumper / external supply path has not been confirmed at 3.3 V.

The CLI safety guard was tested: `read-flash` without `--confirm-3v3` refused before sending any target power/reset command.

## Software validation

- Protocol unit tests: 18/18 passed.
- Live CLI `probe`: passed; CMSIS-DAP information, programmer version and target ID all returned valid data.
- CLI `read-flash --help`: passed.
- CLI safety gate: without `--confirm-3v3`, `read-flash` refused before sending target power/reset commands.
- Plugin `npm run check:plugin`: passed.
- Plugin `npm run test:app-audit`: passed.
- `git diff --check`: passed.
- Live online Flash read: not yet passed; waiting for safe online initialization.

## Explicitly not performed

- No target power-cycle or reset.
- No Flash read returned valid data.
- No Flash erase or program.
- No configuration-word or MAC write.
- No password or programming-count change.
- No programmer IAP update.

## Next action

Confirm the TS-LINK Pro VCC jumper and target supply path are set to 3.3 V. Then execute the Qt-derived online initialization sequence and retry a 16-byte read at offset `0x2000`. Do not add Flash erase/program support until read, address mapping and verification are established.
