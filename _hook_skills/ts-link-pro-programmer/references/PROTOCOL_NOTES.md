# TS-LINK Pro protocol notes

## Source documents and reverse-engineering inputs

Documents inspected:

- `TS-LINK Pro用户手册_V1.0.docx`
- `多功能编程器通信协议V1.2(1).docx`
- `TS_Programmer使用手册-V0.2.pdf`
- `TS_Offline_Programmer使用指南.pdf` (the extracted text identifies this as a TK_Debugger guide; do not treat it as a complete offline-programmer protocol specification)

The Qt build archive contains generated files and debug object files, but the original application `.cpp` sources were not found in the extracted package. Reverse engineering used the COFF symbol table, code sections and disassembly from:

- `usb_hid.o`
- `programmer_mainwindow.o`
- `utils.o`

Important recovered functions include:

- `Programmer_Get_Version`
- `flash_Process`
- `flash_ChipPowerOn`
- `flash_Write` / `flash_Read`
- `flash_FW_Program` / `flash_FW_Verify` / `flash_FW_ReadBack`
- `simulator_Cmd_Encode` / `simulator_Cmd_Decode`
- `simulator_Cmd_Write_Unpacking` / `simulator_Cmd_Read_Packaging`
- `hid_Cmd_Write_Unpacking` / `hid_Cmd_Read_Packaging`

## Verified HID transport

Observed on Windows:

- USB VID/PID: `0x5453:0x1002`.
- Product: `TS-Link CMSIS-DAP`.
- Manufacturer: `TS-Device`.
- Serial: `12345678` (observed unit; do not hardcode in general use).
- HID Usage Page / Usage: `0xFF00 / 0x0001`.
- Input/output report length: 65 bytes, first byte is Report ID 0.
- CMSIS-DAP packet size/count: `64 / 64`.
- CMSIS-DAP firmware version: `2.0.0`.
- CMSIS-DAP capabilities raw value: `31`.

The Windows implementation writes a 65-byte output report and reads a 65-byte input report, removing Report ID 0 before parsing the vendor frame.

## Verified programmer version query

The Qt `Programmer_Get_Version` function builds an offline command `0xFF/0x10` with a one-byte PDU `0x08`.

```text
TX FF 10 01 08 18
RX FF 10 0A 90 00 01 00 06 00 14 19 07 19 FD
```

- Status: `0x9000`.
- Raw version-info bytes: `01 00 06 00 14 19 07 19`.
- First four version-field bytes: `01 00 06 00`.
- Remaining build-info bytes: `14 19 07 19`.
- Response checksum: `0xFD`.

The version query was repeated through the CLI and succeeded. CMSIS-DAP firmware version `2.0.0` is a separate field and must not be confused with the TS-LINK programmer firmware version.

Earlier notes stating that `0xFF/0x10` had no PDU or a `0x04` PDU were incorrect. The Qt implementation and hardware response establish the `0x08` PDU.

## Verified online target-ID transaction

The operator confirmed the connected target is TS8001. Three consecutive reads returned the same valid response:

```text
TX 51 03 00 54
RX 51 03 06 90 00 54 00 00 00 3E
```

- Status: `0x9000` (success, big-endian).
- Raw target chip ID: `0x00000054` (little-endian).
- Checksum: `0x3E`, independently recomputed and matched.
- Model correlation: TS8001 is confirmed by the operator for this connected board; do not promote this single observation into a universal raw-ID table.

## TS8001 algorithm family

Protocol V1.2 table 1 maps:

- `0x01`: TS08F6xx.
- `0x02`: TS800x.

TS8001 belongs to the TS800x family, so the documented family algorithm ID is `0x02`. This is not the raw target chip ID `0x00000054`. The family mapping is recorded; actual Flash programming has not been validated.

## Online and offline address-width distinction

This distinction was established from separate Qt function families and must be preserved.

### Online target protocol: 0x51

The `simulator_Cmd_Write_Unpacking` and `simulator_Cmd_Read_Packaging` functions use a 16-bit big-endian address:

- `0x51/0x09` write PDU: 2-byte big-endian offset + data.
- `0x51/0x0A` read PDU: 2-byte big-endian offset + 1-byte read length.
- Read response PDU: 2-byte big-endian status + read data.

The code stores the online offset as a 16-bit word. It is not a 32-bit address. Do not attribute the offline 32-bit address field to the online protocol.

### Offline programmer protocol: 0xFF

The `hid_Cmd_Write_Unpacking` and `hid_Cmd_Read_Packaging` functions use a 32-bit big-endian address:

- `0xFF/0x22` write PDU: 4-byte big-endian address + data.
- `0xFF/0x23` read PDU: 4-byte big-endian address + 1-byte read length.
- Data chunks are 56 bytes.

This is the separate offline programmer path. Its end-to-end target Flash behavior has not yet been validated.

## Online Flash chunking and HID frame limits

The Qt online packagers use 56-byte data chunks. The outer `flash_Write` / `flash_Read` wrapper groups operations into 280-byte batches (five 56-byte packets) and uses a 5-second timeout.

Online read request format:

```text
51 0A 03 OFFSET_H OFFSET_L READ_LEN CHECKSUM
```

The response PDU contains a 2-byte status followed by exactly the requested number of data bytes. The Qt `simulator_Cmd_Read_Packaging` checks that response PDU length minus the status word equals the requested chunk length, then copies data starting after the two status bytes.

## Online initialization sequence from Qt

The original Qt UI defaults to Offline Mode. When Online Mode is selected, the `flash_Process` path executes:

1. `flash_ChipPowerOn`: command `0x51/0x02`, empty PDU.
2. Wait 500 ms.
3. `flash_ChipPowerOn`: command `0x51/0x01`, empty PDU.
4. Wait 30 ms.
5. `flash_Process`: command `0x51/0x04`, empty PDU.
6. `flash_Process`: command `0x51/0x03`, empty PDU, then check chip ID.

This sequence is source-derived from the compiled Qt implementation. It power-cycles and resets the target. It has not yet been executed in this validation because the TS-LINK VCC jumper / external supply path has not been confirmed as 3.3 V.

The CLI's `read-flash` command requires `--initialize-online --confirm-3v3` before it will execute this sequence.

## Status code mapping recovered from the Qt binary

The original Qt `hid_Cmd_ErrorCodeString` mapping includes:

| Status | Text |
|---|---|
| `0x6801` | frame verify |
| `0x6802` | frame format |
| `0x6803` | frame length |
| `0x6804` | frame timeout |
| `0x6805` | frame parse |
| `0x6806` | frame cmd |
| `0x6807` | frame execute |
| `0x6808` | frame busy |
| `0x6809` | address |
| `0x680A` | chip connect |
| `0x680B` | SRAM run |
| `0x680C` | firmware verify |
| `0x680D` | busy |
| `0x680E` | password invalid |
| `0x680F` | CRC32 invalid |
| `0x6810` | config word invalid |
| `0x6811` | unknown |

## Online address-space limitation

The online `0x51` packagers only transmit a 16-bit offset. No bank-select or upper-address command was found in the inspected `flash_Process`, `flash_Read`, `flash_Write` or online packager path.

The local TS800X SDK v1.6.4 linker scripts define:

- Flash info base: `0x10000000`.
- BLE / 2.4G application base: `0x10002000`.
- BLE / 2.4G application region size: `0x0003E000`.
- MCU load region: `0x10000000`, size `0x00040000`.

The low 16 bits of the BLE / 2.4G application base are `0x2000`, which is the test offset used below. However, a 16-bit online offset alone cannot represent the full SDK application region. Do not claim full 248 KiB online coverage until a bank mechanism or another supported path is identified.

The offline `0xFF` implementation uses 32-bit addresses, but offline target programming/read-back remains unvalidated.

## Hardware test results

### Direct online Flash read before initialization

A read-only request was sent without the Qt online initialization sequence:

```text
TX 51 0A 03 20 00 10 8E
RX status 0x6806
```

- Requested offset: `0x2000`.
- Requested length: 16 bytes.
- Status: `0x6806` = `frame cmd`.
- No Flash data was returned.
- This is not a frame-length error. The next test must follow the Qt power-up/reset sequence after confirming the 3.3 V target supply path.

### Safety gate

The CLI refuses to perform the online power-cycle unless both `--initialize-online` and `--confirm-3v3` are supplied. The guard was exercised without `--confirm-3v3` and correctly refused before sending target power/reset commands.

## Unresolved / not accepted as verified

1. Online Flash read has not yet succeeded; status `0x6806` was returned before the Qt initialization sequence.
2. The target power-cycle/reset sequence has not been run; confirm VCC jumper and actual target supply at 3.3 V first.
3. The online 16-bit address window does not explain the SDK's full 248 KiB application region; no bank mechanism has been found in the inspected Qt path.
4. Offline `0xFF/0x22` and `0xFF/0x23` Flash operations have not been validated end-to-end.
5. CMSIS-DAP SWD DP-IDCODE read remains unverified: `DAP_Connect(SWD)` succeeded, but `DAP_Transfer` returned transfer count `0` and status `0x07`.
6. Original Qt `.cpp` sources were not recovered from the archive; analysis is based on compiled object symbols and machine code.

## Explicitly not performed

- No target power-cycle or reset.
- No target Flash read returned valid data.
- No Flash erase or program.
- No configuration-word or MAC write.
- No password or programming-count change.
- No programmer IAP update.

The verified target-ID and programmer-version queries are read-only. The next hardware action is the Qt-derived online initialization followed by a 16-byte read at offset `0x2000`, but only after confirming the target supply is 3.3 V.
