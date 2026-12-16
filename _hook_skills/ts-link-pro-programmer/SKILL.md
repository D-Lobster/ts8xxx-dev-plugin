---
name: ts-link-pro-programmer
description: Use when identifying, communicating with, reverse-engineering or developing automation for the TS-LINK Pro USB HID programmer. Covers CMSIS-DAP information, the vendor 0x51 online target protocol, the separate 0xFF offline programmer-storage protocol, read-only inspection and TS8001 offline firmware upload. Separate from SEGGER J-Link and TS800X UART ROM download.
---

# TS-LINK Pro Programmer

## Scope

This Skill owns the TS-LINK Pro multi-function USB HID programmer. It is not a replacement for:

- `ts800x-flash`: SEGGER J-Link programming, RTT and debug.
- `ts800x-uart-download`: TS800X ROM bootloader UART download.
- `ts800x-ble-ota`: BLE OTA.

The TS-LINK Pro uses distinct protocol families:

- `0x51`: online target/debug/Flash operations.
- `0xFF`: offline programmer management and offline programming operations.
- CMSIS-DAP `0x00`: ARM SWD debug information and transport.

Do not mix their frame layouts, address widths or command semantics.

## Windows CLI

Use Chengxu Desktop Agent as the only Windows execution path. If Chengxu is unavailable or lacks a required operation, report BLOCKED and wait; do not switch executors. No third-party Python HID package is required; the implementation uses Windows HID / SetupAPI through Python ctypes.

From the TS8XXX plugin root:

```powershell
py .\_hook_skills\ts-link-pro-programmer\tslink_hid.py list
py .\_hook_skills\ts-link-pro-programmer\tslink_hid.py probe --serial 12345678 --target-model TS8001
```

The `probe` command only enumerates the programmer, reads CMSIS-DAP information, queries the programmer version and reads the target chip ID. It does not reset, power-cycle, erase or program the target.

Two read-only paths are available:

```powershell
# Read target TS8001 Flash through the online 0x51 protocol.
# Requires a verified 3.3 V path because initialization power-cycles/resets the target.
py .\_hook_skills\ts-link-pro-programmer\tslink_hid.py read-flash --serial 12345678 --target-model TS8001 --address 0x2000 --length 16 --initialize-online --confirm-3v3 --output .\ts8001_target_flash_0x2000.bin

# Read back firmware data already stored inside the TS-LINK Pro.
# This is NOT a read of the target chip Flash.
py .\_hook_skills\ts-link-pro-programmer\tslink_hid.py read-offline-firmware --serial 12345678 --target-model TS8001 --address 0x10002000 --length 256 --output .\tslink_offline_store_0x10002000.bin

# Load a TS8001 HEX/BIN into the programmer's offline image store.
# Without --firmware a local file picker opens. If password-protected,
# a masked local password prompt appears; the password is never logged.
py .\_hook_skills\ts-link-pro-programmer\tslink_hid.py load-offline-firmware --serial 12345678 --target-model TS8001
```

The online `read-flash` command requires both `--initialize-online` and `--confirm-3v3`. Online initialization power-cycles and resets the target. Do not run it until the VCC jumper / external target supply path has been checked and 3.3 V operation is confirmed.

The offline `read-offline-firmware` command uses `0xFF/0x23` to read back the user-firmware image stored inside the programmer. Its 32-bit address is the firmware-data offset/address used by the offline programmer; it does not access target Flash. Existing output files are not overwritten.

The load-offline-firmware command now uploads a TS800x image into the programmer's offline store. It does not burn the target chip. It validates the operator-confirmed target ID, parses Intel HEX using the existing TS800X UART-download parser (or accepts BIN with an explicit address), uses algorithm ID 0x02, writes the firmware header with 0xFF/0x21, streams data with 0xFF/0x22 in 56-byte chunks, then reads back the header/data (0xFF/0x20 + 0xFF/0x23) and compares them before returning ready_for_manual_program_button=true.

If the programmer reports 0x6810, the CLI prompts locally for the existing password. It reads the current remaining count using 0xFF/0x03, then uses the Qt-defined password-verified 0xFF/0x01 count setter with that same count and verifies the count did not change. The password is not written to logs. If a previous offline image exists, it is backed up before overwrite.

This upload path is implemented and unit-tested but has not yet completed a hardware upload on this programmer. The operator must still press the physical programming button and observe the programmer's result. No target Flash erase/program is issued by the PC-side upload command. Configuration-word writes, MAC writes, password changes and programmer IAP update are not exposed by this CLI.

## Device identification

Match the exact HID device:

- VID: `0x5453`
- PID: `0x1002`
- Product: `TS-Link CMSIS-DAP`
- Manufacturer: `TS-Device`
- Usage page / usage: `0xFF00 / 0x0001`
- Observed input/output report length: 65 bytes, including Report ID byte 0.
- CMSIS-DAP packet size/count: 64 / 64.

Do not identify the programmer by COM port. Do not select a generic HID device, Nordic SDFU device, CH340 port or SEGGER J-Link as a fallback. If no device matches or multiple devices match without an exact `--serial`, stop.

## Verified target identity and algorithm

The operator confirmed the connected target is **TS8001**. Three consecutive `0x51/0x03` reads returned:

```text
TX: 51 03 00 54
RX: 51 03 06 90 00 54 00 00 00 3E
```

- Status: `0x9000` (success, big-endian).
- Raw target chip ID: `0x00000054` (little-endian bytes `54 00 00 00`).
- Checksum: `0x3E`.

Treat `0x00000054` as the raw ID observed on this operator-confirmed board. This is a per-board correlation, not a universal raw-ID database entry.

Protocol V1.2's algorithm-family table lists:

- `0x01`: TS08F6xx.
- `0x02`: TS800x.

Therefore TS8001 uses the documented TS800x programming-algorithm family ID `0x02`. The algorithm ID is distinct from the raw chip ID `0x54`.

## Programmer firmware version query

The original Qt implementation's `Programmer_Get_Version` function sends:

```text
TX: FF 10 01 08 18
RX: FF 10 0A 90 00 01 00 06 00 14 19 07 19 FD
```

- Request PDU: one byte, `0x08`.
- Response status: `0x9000`.
- Raw version-info bytes: `01 00 06 00 14 19 07 19`.
- First four version-field bytes: `01 00 06 00`.
- Remaining build-info bytes: `14 19 07 19`.

This is the TS-LINK programmer firmware query. It is separate from CMSIS-DAP firmware version `2.0.0`. Earlier notes claiming a zero-length request or payload `0x04` were incorrect; use the Qt-confirmed `0x08` payload.

## Online target protocol: head 0x51

Frame layout:

```text
HEAD | CMD | LENGTH | PAYLOAD | CHECKSUM
 1B  | 1B  |   1B   | 0..60B  |    1B
```

Checksum is the low 8 bits of the additive sum of HEAD, CMD, LENGTH and PAYLOAD. The HID Report ID is outside this protocol frame.

The original Qt binary's online packagers are `simulator_Cmd_Write_Unpacking` and `simulator_Cmd_Read_Packaging`. They use a **16-bit big-endian target offset**:

- `0x51/0x03`: target chip-ID query; response PDU is 2-byte big-endian status + 4-byte little-endian raw chip ID.
- `0x51/0x09`: online Flash write; request PDU is 2-byte big-endian offset + data.
- `0x51/0x0A`: online Flash read; request PDU is 2-byte big-endian offset + 1-byte read length; response PDU is 2-byte big-endian status + returned data.

The Qt implementation uses 56-byte data chunks for both online read and write. The outer Flash wrapper groups work into 280-byte batches (five 56-byte transactions) and uses a 5-second operation timeout.

**Online address-space limitation:** the `0x51` packagers truncate the address to 16 bits. No online bank-selection or upper-address command was found in the inspected Qt call path. Do not pass a 32-bit absolute SDK address directly, and do not claim that this online path covers the complete TS8001 Flash region. For the SDK BLE/2.4G linker base `0x10002000`, the low 16-bit offset is `0x2000`; this correspondence still needs a successful hardware read. The SDK linker region is larger than 64 KiB, so complete online coverage remains unresolved.

## Offline programmer-storage protocol: head 0xFF

The Protocol V1.2 command table and Qt implementation establish that these commands manage the **user-firmware image stored inside the TS-LINK Pro**, not direct target-chip Flash:

- `0xFF/0x20`: read stored user-firmware header information. The Qt binary sends a one-byte request PDU `0x38`.
- `0xFF/0x21`: write user-firmware header information to the programmer.
- `0xFF/0x22`: download user-firmware data into the programmer's storage; request PDU is a 4-byte big-endian firmware offset/address + data.
- `0xFF/0x23`: read back user-firmware data from the programmer's storage; request PDU is a 4-byte big-endian firmware offset/address + 1-byte read length.
- Data chunks are 56 bytes.

The 32-bit address in `0xFF/0x22` and `0xFF/0x23` is associated with the stored user-firmware image / target programming address. It is **not** evidence of a 32-bit direct target-Flash address path. The Qt readback implementation and the successful hardware read confirm a response PDU of 2-byte status + requested data bytes.

The Qt binary's offline state machine confirms the sequence: load/parse the selected image, send the 56-byte firmware header with 0xFF/0x21, write image data with 0xFF/0x22, and read/verify the stored image with 0xFF/0x23. flash_FW_Program calls the offline flash_Write wrapper; in Offline mode this selects command 0x22, while Online mode selects 0x09. flash_FW_Verify reads the stored data and compares it byte-for-byte.

The 56-byte header layout recovered from Qt is: description[30], algorithm ID, error code, INFO_EN, MAC_EN, reserved[2], firmware size BE32, image CRC32/MPEG-2 BE32, 32-bit word checksum BE32, program start address BE32, header CRC32/MPEG-2 BE32. Qt passes 0x38 bytes to 0xFF/0x21, despite the Protocol V1.2 table's shorter 0x34 notation; use the observed Qt implementation. TS8001 uses algorithm ID 0x02.

Image CRC uses polynomial 0x04C11DB7, initial value 0xFFFFFFFF, MSB-first, no final XOR. The image checksum is the low 32-bit sum of little-endian 32-bit words plus any trailing bytes. The header CRC is calculated over all 56 bytes with its final four-byte field zero, then stored big-endian in that field.

load-offline-firmware performs programmer-store upload and read-back only. It does not execute the target programming operation. After successful read-back, the operator presses the physical button; target erase/program/verify then runs inside the programmer. Keep this path distinct from direct online target programming.

## Qt-derived online initialization sequence

The original Qt online workflow selects `radioButton_OnlineMode` and executes:

1. `0x51/0x02`, empty PDU.
2. Wait 500 ms.
3. `0x51/0x01`, empty PDU.
4. Wait 30 ms.
5. `0x51/0x04`, empty PDU.
6. `0x51/0x03`, empty PDU, then validate the chip ID.

The Qt code performs this sequence before the online Flash workflow. The current CLI exposes it only behind `--initialize-online --confirm-3v3`. It has not yet been executed on this target because the programmer VCC jumper / target supply path has not been visually or electrically confirmed.

## Status codes recovered from the Qt binary

The original Qt error table maps:

- `0x6803`: frame length.
- `0x6806`: frame command.
- `0x6809`: address.
- `0x680A`: chip connect.
- `0x680C`: firmware verify.

The full mapping is in `protocol.py`. A direct online read attempt before the Qt initialization sequence returned `0x6806` (frame command), not a length error. Do not conclude that Flash Read is unsupported until the source-derived initialization sequence has been tested.

## TS8001 SDK memory layout

The local TS800X SDK v1.6.4 contains:

- BLE / 2.4G linker scripts: Flash info base `0x10000000`; application ROM base `0x10002000`; application region size `0x0003E000`.
- MCU linker script: load region `0x10000000`, size `0x00040000`.

These are SDK linker layouts. The online 16-bit offset mapping and any bank mechanism for the full application region remain unverified.

## Electrical safety

The TS-LINK Pro manual describes a VCC jumper for 3.3 V / 5 V output and Vout as a controlled target-board supply. It also describes using external VCC as the target voltage reference.

**For the connected TS8001 target, use 3.3 V only. Do not select 5 V.** Before any online power-cycle or reset sequence, verify the VCC jumper, VCC/Vout wiring and actual target voltage. A connected programmer and a successful chip-ID read do not prove that the VCC jumper is safe.

## Development workflow

1. Read `references/PROTOCOL_NOTES.md` and the supplied TS-LINK Pro manuals.
2. Enumerate exact VID/PID, product, serial and HID report sizes.
3. Run the read-only `probe`; record CMSIS-DAP information, programmer version response and raw target chip ID.
4. Keep raw chip ID, operator-confirmed model and algorithm-family ID as separate fields.
5. Before online initialization, verify the 3.3 V target power path.
6. Run the Qt-derived initialization sequence, then test one small online Flash read at a known SDK offset.
7. Validate returned status, response length and checksum before saving any data.
8. For offline programming, validate the firmware image range, back up any previous programmer-store image, upload header/data, read back and compare every byte, then leave the physical programming-button action to the operator.
9. Treat the target's actual erase/program/verify result as a separate hardware acceptance step; PC-side offline-store verification is not target-programming verification.

Keep TS-LINK Pro code and evidence separate from J-Link and UART implementations. If the Windows host, HID device or target is unavailable, report BLOCKED / pending hardware verification; do not fabricate a successful operation.
