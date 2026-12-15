"""TS-LINK Pro HID transport, CMSIS-DAP/SWD probe and offline firmware loader.

No third-party HID package is required. The 0xFF offline uploader writes and
verifies the firmware image stored inside the programmer. It does not erase or
program the target chip; the operator starts target programming with the physical
programming button. The legacy 0x51 simulator Flash path is not used for TS8001.
"""
from __future__ import annotations

import argparse
import ctypes as C
import ctypes.wintypes as W
import json
import sys
import time
from pathlib import Path

from cmsis_dap import (
    CMSISDAPError,
    build_connect as build_dap_connect,
    build_disconnect as build_dap_disconnect,
    build_swd_configure,
    build_swj_clock,
    build_swj_pins,
    build_swj_sequence,
    build_transfer_configure,
    build_transfer_read_dp_idcode,
    decode_connect_response,
    decode_status_response as decode_dap_status_response,
    decode_transfer_response,
)

from protocol import (
    FrameError,
    build_frame,
    build_offline_firmware_info_read_request,
    build_offline_firmware_info_write_request,
    build_offline_firmware_read_request,
    build_offline_firmware_write_request,
    build_online_flash_read_request,
    build_program_count_read_request,
    build_program_count_set_request,
    build_programmer_version_request,
    decode_chip_id_response,
    decode_offline_firmware_info_response,
    decode_offline_firmware_read_response,
    decode_online_flash_read_response,
    decode_program_count_response,
    decode_programmer_version_response,
    decode_status_payload,
    iter_offline_firmware_read_chunks,
    iter_online_flash_read_chunks,
    parse_frame,
    parse_offline_firmware_info,
    programming_algorithm_for_model,
    require_success_status,
)

from offline_firmware import build_offline_firmware_header, load_firmware_image

VID = 0x5453
PID = 0x1002
HID_CLASS_GUID = None
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x01
FILE_SHARE_WRITE = 0x02
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
INVALID_HANDLE_VALUE = C.c_void_p(-1).value
HIDP_STATUS_SUCCESS = 0x00110000


class HidProbeError(RuntimeError):
    pass


class GUID(C.Structure):
    _fields_ = [
        ("Data1", W.DWORD),
        ("Data2", W.WORD),
        ("Data3", W.WORD),
        ("Data4", C.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", W.DWORD),
        ("Reserved", C.c_void_p),
    ]


class HIDD_ATTRIBUTES(C.Structure):
    _fields_ = [
        ("Size", W.ULONG),
        ("VendorID", W.USHORT),
        ("ProductID", W.USHORT),
        ("VersionNumber", W.USHORT),
    ]


class HIDP_CAPS(C.Structure):
    _fields_ = [
        ("Usage", W.USHORT),
        ("UsagePage", W.USHORT),
        ("InputReportByteLength", W.USHORT),
        ("OutputReportByteLength", W.USHORT),
        ("FeatureReportByteLength", W.USHORT),
        ("Reserved", W.USHORT * 17),
        ("NumberLinkCollectionNodes", W.USHORT),
        ("NumberInputButtonCaps", W.USHORT),
        ("NumberInputValueCaps", W.USHORT),
        ("NumberInputDataIndices", W.USHORT),
        ("NumberOutputButtonCaps", W.USHORT),
        ("NumberOutputValueCaps", W.USHORT),
        ("NumberOutputDataIndices", W.USHORT),
        ("NumberFeatureButtonCaps", W.USHORT),
        ("NumberFeatureValueCaps", W.USHORT),
        ("NumberFeatureDataIndices", W.USHORT),
    ]


class OVERLAPPED(C.Structure):
    _fields_ = [
        ("Internal", C.c_void_p),
        ("InternalHigh", C.c_void_p),
        ("Offset", W.DWORD),
        ("OffsetHigh", W.DWORD),
        ("hEvent", W.HANDLE),
    ]


def _windows_apis():
    if sys.platform != "win32":
        raise HidProbeError("TS-LINK Pro HID probe currently requires Windows")
    setup = C.WinDLL("setupapi.dll", use_last_error=True)
    hid = C.WinDLL("hid.dll", use_last_error=True)
    kernel = C.WinDLL("kernel32.dll", use_last_error=True)

    hid.HidD_GetHidGuid.argtypes = [C.POINTER(GUID)]
    hid.HidD_GetHidGuid.restype = None
    hid.HidD_GetAttributes.argtypes = [W.HANDLE, C.POINTER(HIDD_ATTRIBUTES)]
    hid.HidD_GetAttributes.restype = W.BOOL
    hid.HidD_GetPreparsedData.argtypes = [W.HANDLE, C.POINTER(C.c_void_p)]
    hid.HidD_GetPreparsedData.restype = W.BOOL
    hid.HidD_FreePreparsedData.argtypes = [C.c_void_p]
    hid.HidD_FreePreparsedData.restype = W.BOOL
    hid.HidP_GetCaps.argtypes = [C.c_void_p, C.POINTER(HIDP_CAPS)]
    hid.HidP_GetCaps.restype = W.ULONG
    for name in (
        "HidD_GetManufacturerString",
        "HidD_GetProductString",
        "HidD_GetSerialNumberString",
    ):
        fn = getattr(hid, name)
        fn.argtypes = [W.HANDLE, C.c_void_p, W.ULONG]
        fn.restype = W.BOOL

    setup.SetupDiGetClassDevsW.argtypes = [
        C.POINTER(GUID), W.LPCWSTR, W.HWND, W.DWORD
    ]
    setup.SetupDiGetClassDevsW.restype = W.HANDLE
    setup.SetupDiEnumDeviceInterfaces.argtypes = [
        W.HANDLE, C.c_void_p, C.POINTER(GUID), W.DWORD,
        C.POINTER(SP_DEVICE_INTERFACE_DATA),
    ]
    setup.SetupDiEnumDeviceInterfaces.restype = W.BOOL
    setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        W.HANDLE, C.POINTER(SP_DEVICE_INTERFACE_DATA), C.c_void_p,
        W.DWORD, C.POINTER(W.DWORD), C.c_void_p,
    ]
    setup.SetupDiGetDeviceInterfaceDetailW.restype = W.BOOL
    setup.SetupDiDestroyDeviceInfoList.argtypes = [W.HANDLE]
    setup.SetupDiDestroyDeviceInfoList.restype = W.BOOL

    kernel.CreateFileW.argtypes = [
        W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE
    ]
    kernel.CreateFileW.restype = W.HANDLE
    kernel.CreateEventW.argtypes = [C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
    kernel.CreateEventW.restype = W.HANDLE
    kernel.WriteFile.argtypes = [
        W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD),
        C.POINTER(OVERLAPPED),
    ]
    kernel.WriteFile.restype = W.BOOL
    kernel.ReadFile.argtypes = [
        W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD),
        C.POINTER(OVERLAPPED),
    ]
    kernel.ReadFile.restype = W.BOOL
    kernel.GetOverlappedResult.argtypes = [
        W.HANDLE, C.POINTER(OVERLAPPED), C.POINTER(W.DWORD), W.BOOL
    ]
    kernel.GetOverlappedResult.restype = W.BOOL
    kernel.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    kernel.WaitForSingleObject.restype = W.DWORD
    kernel.CancelIoEx.argtypes = [W.HANDLE, C.POINTER(OVERLAPPED)]
    kernel.CancelIoEx.restype = W.BOOL
    kernel.CloseHandle.argtypes = [W.HANDLE]
    kernel.CloseHandle.restype = W.BOOL
    return setup, hid, kernel


def _hid_paths(setup, hid):
    guid = GUID()
    hid.HidD_GetHidGuid(C.byref(guid))
    info_set = setup.SetupDiGetClassDevsW(
        C.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if info_set in (None, INVALID_HANDLE_VALUE):
        raise OSError(C.get_last_error(), "SetupDiGetClassDevsW failed")
    try:
        for index in range(256):
            item = SP_DEVICE_INTERFACE_DATA()
            item.cbSize = C.sizeof(item)
            if not setup.SetupDiEnumDeviceInterfaces(
                info_set, None, C.byref(guid), index, C.byref(item)
            ):
                break
            required = W.DWORD(0)
            setup.SetupDiGetDeviceInterfaceDetailW(
                info_set, C.byref(item), None, 0, C.byref(required), None
            )
            if not required.value:
                continue
            detail = C.create_string_buffer(required.value)
            C.cast(detail, C.POINTER(W.DWORD))[0] = (
                8 if C.sizeof(C.c_void_p) == 8 else 6
            )
            if not setup.SetupDiGetDeviceInterfaceDetailW(
                info_set, C.byref(item), detail, required.value,
                C.byref(required), None
            ):
                continue
            yield C.wstring_at(C.addressof(detail) + 4)
    finally:
        setup.SetupDiDestroyDeviceInfoList(info_set)


def _hid_string(hid, handle, function_name):
    buffer = C.create_unicode_buffer(128)
    fn = getattr(hid, function_name)
    if fn(handle, buffer, C.sizeof(buffer)):
        return buffer.value
    return ""


def _device_record(setup, hid, kernel, path):
    handle = kernel.CreateFileW(
        path, GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL, None,
    )
    if handle in (None, INVALID_HANDLE_VALUE):
        return None
    try:
        attributes = HIDD_ATTRIBUTES()
        attributes.Size = C.sizeof(attributes)
        if not hid.HidD_GetAttributes(handle, C.byref(attributes)):
            return None
        if attributes.VendorID != VID or attributes.ProductID != PID:
            return None

        preparsed = C.c_void_p()
        if not hid.HidD_GetPreparsedData(handle, C.byref(preparsed)):
            raise OSError(C.get_last_error(), "HidD_GetPreparsedData failed")
        try:
            caps = HIDP_CAPS()
            status = hid.HidP_GetCaps(preparsed, C.byref(caps))
        finally:
            hid.HidD_FreePreparsedData(preparsed)
        if status != HIDP_STATUS_SUCCESS:
            raise HidProbeError(f"HidP_GetCaps returned 0x{status:08X}")

        return {
            "path": path,
            "vendor_id": attributes.VendorID,
            "product_id": attributes.ProductID,
            "device_version": attributes.VersionNumber,
            "manufacturer": _hid_string(hid, handle, "HidD_GetManufacturerString"),
            "product": _hid_string(hid, handle, "HidD_GetProductString"),
            "serial": _hid_string(hid, handle, "HidD_GetSerialNumberString"),
            "usage_page": caps.UsagePage,
            "usage": caps.Usage,
            "input_report_length": caps.InputReportByteLength,
            "output_report_length": caps.OutputReportByteLength,
            "feature_report_length": caps.FeatureReportByteLength,
        }
    finally:
        kernel.CloseHandle(handle)


def enumerate_devices():
    setup, hid, kernel = _windows_apis()
    devices = []
    for path in _hid_paths(setup, hid):
        record = _device_record(setup, hid, kernel, path)
        if record is not None:
            devices.append(record)
    return devices


class TSLinkHID:
    def __init__(self, device_info, timeout_ms=1500):
        self.info = device_info
        self.timeout_ms = timeout_ms
        _, _, self.kernel = _windows_apis()
        self.handle = self.kernel.CreateFileW(
            device_info["path"], GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OVERLAPPED, None,
        )
        if self.handle in (None, INVALID_HANDLE_VALUE):
            raise OSError(C.get_last_error(), "cannot open TS-LINK Pro HID interface")
        self.input_length = device_info["input_report_length"]
        self.output_length = device_info["output_report_length"]
        if self.input_length != 65 or self.output_length != 65:
            self.close()
            raise HidProbeError(
                "unexpected HID report size; expected 65-byte input/output "
                f"reports, got {self.input_length}/{self.output_length}"
            )

    def close(self):
        if getattr(self, "handle", None) not in (None, INVALID_HANDLE_VALUE):
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def _overlapped_io(self, write, data_or_length):
        event = self.kernel.CreateEventW(None, True, False, None)
        if not event:
            raise OSError(C.get_last_error(), "CreateEventW failed")
        overlapped = OVERLAPPED()
        overlapped.hEvent = event
        transferred = W.DWORD(0)
        if write:
            payload = bytes(data_or_length)
            buffer = (C.c_ubyte * len(payload)).from_buffer_copy(payload)
            ok = self.kernel.WriteFile(
                self.handle, buffer, len(payload), C.byref(transferred),
                C.byref(overlapped),
            )
        else:
            length = int(data_or_length)
            buffer = (C.c_ubyte * length)()
            ok = self.kernel.ReadFile(
                self.handle, buffer, length, C.byref(transferred),
                C.byref(overlapped),
            )

        if not ok:
            error = C.get_last_error()
            if error != ERROR_IO_PENDING:
                self.kernel.CloseHandle(event)
                raise OSError(error, "HID WriteFile/ReadFile failed")
            wait_result = self.kernel.WaitForSingleObject(event, self.timeout_ms)
            if wait_result != WAIT_OBJECT_0:
                self.kernel.CancelIoEx(self.handle, C.byref(overlapped))
                self.kernel.WaitForSingleObject(event, 100)
                self.kernel.CloseHandle(event)
                if wait_result == WAIT_TIMEOUT:
                    raise TimeoutError("TS-LINK Pro HID response timeout")
                raise HidProbeError(f"unexpected wait result: {wait_result}")
            if not self.kernel.GetOverlappedResult(
                self.handle, C.byref(overlapped), C.byref(transferred), False
            ):
                error = C.get_last_error()
                self.kernel.CloseHandle(event)
                raise OSError(error, "GetOverlappedResult failed")

        self.kernel.CloseHandle(event)
        if write:
            if transferred.value != len(payload):
                raise HidProbeError(
                    f"short HID write: {transferred.value}/{len(payload)} bytes"
                )
            return transferred.value
        return bytes(buffer[:transferred.value])

    def transact(self, command_packet):
        command_packet = bytes(command_packet)
        if len(command_packet) > self.output_length - 1:
            raise HidProbeError("command exceeds HID report capacity")
        report = bytearray(self.output_length)
        report[0] = 0  # HID Report ID
        report[1:1 + len(command_packet)] = command_packet
        self._overlapped_io(True, report)
        response = self._overlapped_io(False, self.input_length)
        if len(response) != self.input_length:
            raise HidProbeError(
                f"short HID read: {len(response)}/{self.input_length} bytes"
            )
        if response[0] != 0:
            raise HidProbeError(f"unexpected HID Report ID 0x{response[0]:02X}")
        return response[1:]

    def dap_info(self, info_id):
        response = self.transact(bytes((0x00, info_id)))
        if len(response) < 2 or response[0] != 0x00:
            raise HidProbeError("invalid CMSIS-DAP DAP_Info response")
        length = response[1]
        return response[2:2 + length]

    def cmsis_dap_command(self, packet):
        """Send one raw CMSIS-DAP command through the 64-byte HID packet."""
        packet = bytes(packet)
        response = self.transact(packet)
        if not response or response[0] != packet[0]:
            got = response[0] if response else None
            raise HidProbeError(
                f"unexpected CMSIS-DAP response command {got!r}; expected 0x{packet[0]:02X}"
            )
        return response

    def _cmsis_dap_expect_status(self, packet):
        response = self.cmsis_dap_command(packet)
        decode_dap_status_response(response, packet[0])
        return response

    def probe_swd(self, clock_hz=100000):
        """Read ARM SWD DP-IDCODE without powering, resetting or programming target."""
        capabilities = self.dap_info(0xF0)
        if not capabilities or not (capabilities[0] & 0x01):
            raise HidProbeError(
                f"CMSIS-DAP adapter does not report SWD capability: {capabilities.hex()}"
            )
        dap_version = self.dap_info(0x04).decode("ascii", "replace").rstrip("\x00")
        target_before = self.read_target_chip_id()

        pin_state_before = None
        pin_read_before_error = None
        try:
            pins_before = self.cmsis_dap_command(build_swj_pins(0, 0, 0))
            if len(pins_before) >= 2:
                pin_state_before = pins_before[1]
        except Exception as exc:
            pin_read_before_error = str(exc)

        connect_response = self.cmsis_dap_command(build_dap_connect())
        decode_connect_response(connect_response)

        transfer_raw = None
        transfer_result = None
        first_error = None
        retry_error = None
        activation_retry = False
        pin_state_after = None
        disconnect_response = None
        try:
            self._cmsis_dap_expect_status(build_transfer_configure())
            self._cmsis_dap_expect_status(build_swj_clock(clock_hz))
            self._cmsis_dap_expect_status(build_swd_configure())

            # Read pin state only; do not assert/deassert nRESET or change VCC.
            pins_after = self.cmsis_dap_command(build_swj_pins(0, 0, 0))
            if len(pins_after) < 2:
                raise CMSISDAPError("DAP_SWJ_Pins response is truncated")
            pin_state_after = pins_after[1]

            # SWD line reset: SWDIO high for 56 SWCLK cycles.
            self._cmsis_dap_expect_status(build_swj_sequence(56, b"\xFF" * 7))
            transfer_raw = self.cmsis_dap_command(build_transfer_read_dp_idcode())
            try:
                transfer_result = decode_transfer_response(transfer_raw, expected_count=1)
            except CMSISDAPError as exc:
                first_error = str(exc)
                # Explicit JTAG-to-SWD activation sequence, then retry once.
                self._cmsis_dap_expect_status(build_swj_sequence(16, b"\x9E\xE7"))
                self._cmsis_dap_expect_status(build_swj_sequence(56, b"\xFF" * 7))
                activation_retry = True
                transfer_raw = self.cmsis_dap_command(build_transfer_read_dp_idcode())
                try:
                    transfer_result = decode_transfer_response(
                        transfer_raw, expected_count=1
                    )
                except CMSISDAPError as retry_exc:
                    retry_error = str(retry_exc)
        finally:
            try:
                disconnect_response = self.cmsis_dap_command(build_dap_disconnect())
            except Exception:
                disconnect_response = None

        target_after = self.read_target_chip_id()
        return {
            "ok": transfer_result is not None,
            "transport": "CMSIS-DAP/SWD",
            "cmsis_dap_version": dap_version,
            "capabilities_raw": capabilities.hex(),
            "clock_hz": clock_hz,
            "connect_response": connect_response[:2].hex(" "),
            "pin_state_before_connect": (
                f"0x{pin_state_before:02X}" if pin_state_before is not None else None
            ),
            "pin_read_before_error": pin_read_before_error,
            "pin_state_after_connect": (
                f"0x{pin_state_after:02X}" if pin_state_after is not None else None
            ),
            "nreset_high_before_connect": (
                bool(pin_state_before & 0x80) if pin_state_before is not None else None
            ),
            "nreset_high_after_connect": (
                bool(pin_state_after & 0x80) if pin_state_after is not None else None
            ),
            "dp_idcode": f"0x{transfer_result.data[0]:08X}" if transfer_result else None,
            "transfer_count": transfer_result.count if transfer_result else 0,
            "transfer_response": (
                f"0x{transfer_result.response:02X}" if transfer_result else None
            ),
            "transfer_raw": transfer_raw[:8].hex(" ") if transfer_raw else None,
            "first_attempt_error": first_error,
            "retry_error": retry_error,
            "activation_sequence_retry": activation_retry,
            "disconnect_response": (
                disconnect_response[:2].hex(" ") if disconnect_response else None
            ),
            "target_chip_id_before": f"0x{target_before['chip_id']:08X}",
            "target_chip_id_after": f"0x{target_after['chip_id']:08X}",
            "target_power_cycle_performed": False,
            "target_reset_performed": False,
            "flash_erase_performed": False,
            "flash_program_performed": False,
        }

    def read_target_chip_id(self):
        request = build_frame(0x51, 0x03)
        response = self.transact(request)
        frame = parse_frame(response, expected_head=0x51, expected_command=0x03)
        status, chip_id = decode_chip_id_response(frame.payload)
        if status != 0x9000:
            raise HidProbeError(f"target chip-ID query failed: status 0x{status:04X}")
        return {"status": status, "chip_id": chip_id, "response_checksum": frame.checksum}

    def read_programmer_version(self):
        """Read the programmer version using the Qt-confirmed FF/10 + 08 request."""
        request = build_programmer_version_request()
        response = self.transact(request)
        frame = parse_frame(response, expected_head=0xFF, expected_command=0x10)
        version_info = decode_programmer_version_response(frame.payload)
        return {
            "status": 0x9000,
            "version_info": version_info,
            "response_checksum": frame.checksum,
        }

    def _send_online_status_command(self, command):
        response = self.transact(build_frame(0x51, command))
        frame = parse_frame(response, expected_head=0x51, expected_command=command)
        status, extra = decode_status_payload(frame.payload)
        require_success_status(status)
        return {"status": status, "extra": extra, "checksum": frame.checksum}

    def initialize_online_target(self, expected_chip_id=None):
        """Run the Qt source-derived online power-up/reset sequence.

        This changes target power/reset state. Call only after verifying the
        TS8001 target power path and 3.3 V VCC selection.
        """
        self._send_online_status_command(0x02)  # programmer/target power off
        time.sleep(0.500)
        self._send_online_status_command(0x01)  # programmer/target power on
        time.sleep(0.030)
        self._send_online_status_command(0x04)  # target reboot/reset
        target = self.read_target_chip_id()     # 0x51/0x03
        if expected_chip_id is not None and target["chip_id"] != expected_chip_id:
            raise HidProbeError(
                f"unexpected target ID 0x{target['chip_id']:08X}; "
                f"expected 0x{expected_chip_id:08X}"
            )
        return target

    def read_online_flash(self, address, length):
        """Read online Flash in Qt-compatible 56-byte chunks; never writes Flash."""
        result = bytearray()
        for chunk_address, chunk_length in iter_online_flash_read_chunks(address, length):
            request = build_online_flash_read_request(chunk_address, chunk_length)
            response = self.transact(request)
            frame = parse_frame(
                response,
                expected_head=0x51,
                expected_command=0x0A,
            )
            result.extend(
                decode_online_flash_read_response(frame.payload, chunk_length)
            )
        return bytes(result)



    def read_program_count(self):
        """Read the remaining manual-program count via FF/03."""
        response = self.transact(build_program_count_read_request())
        frame = parse_frame(response, expected_head=0xFF, expected_command=0x03)
        return decode_program_count_response(frame.payload)

    def set_program_count(self, count, password):
        """Set the count using FF/01. Caller may pass the unchanged current count."""
        request = build_program_count_set_request(count, password)
        response = self.transact(request)
        frame = parse_frame(response, expected_head=0xFF, expected_command=0x01)
        status, extra = decode_status_payload(frame.payload)
        require_success_status(status)
        if extra:
            raise HidProbeError("FF/01 response unexpectedly contains extra data")
        return status

    def read_offline_firmware_info(self):
        """Read the 56-byte user-firmware header stored inside the programmer."""
        response = self.transact(build_offline_firmware_info_read_request())
        frame = parse_frame(response, expected_head=0xFF, expected_command=0x20)
        header = decode_offline_firmware_info_response(frame.payload)
        return parse_offline_firmware_info(header)

    def write_offline_firmware(self, address, data):
        """Upload firmware bytes to programmer storage with Qt-compatible 56B chunks."""
        data = bytes(data)
        if not data:
            raise HidProbeError("offline firmware image is empty")
        if address < 0 or address + len(data) > 0x100000000:
            raise HidProbeError("offline firmware write range overflows 32-bit address space")
        completed = 0
        while completed < len(data):
            chunk = data[completed:completed + 56]
            request = build_offline_firmware_write_request(address + completed, chunk)
            response = self.transact(request)
            frame = parse_frame(response, expected_head=0xFF, expected_command=0x22)
            status, extra = decode_status_payload(frame.payload)
            require_success_status(status)
            if extra:
                raise HidProbeError("FF/22 response unexpectedly contains extra data")
            completed += len(chunk)
        return completed

    def upload_offline_firmware(
        self,
        data,
        start_address,
        description,
        password=None,
        backup_dir=None,
    ):
        """Store a TS800x image in the programmer; does not program the target chip."""
        data = bytes(data)
        if not data:
            raise HidProbeError("offline firmware image is empty")

        remaining_count = self.read_program_count()
        if remaining_count == 0:
            raise HidProbeError("programmer remaining program count is zero")

        try:
            previous_info = self.read_offline_firmware_info()
        except FrameError as exc:
            if "0x6810" not in str(exc) or password is None:
                raise
            # FF/01 is the vendor password-verified program-count setter.
            # Re-submit the already-read count unchanged; do not alter the limit.
            self.set_program_count(remaining_count, password)
            count_after_auth = self.read_program_count()
            if count_after_auth != remaining_count:
                raise HidProbeError(
                    "program count changed during password validation; aborting upload"
                )
            previous_info = self.read_offline_firmware_info()

        backup_path = None
        previous_size = int(previous_info["firmware_size"])
        if previous_size:
            previous_start = int(previous_info["program_start_address"])
            if (
                previous_start < 0x10000000
                or previous_start + previous_size > 0x10040000
            ):
                raise HidProbeError(
                    "existing offline image metadata has an invalid TS800x Flash range; "
                    "refusing to overwrite"
                )
            if backup_dir is None:
                raise HidProbeError(
                    "existing offline firmware is present; a backup directory is required"
                )
            from pathlib import Path
            import time
            backup_root = Path(backup_dir)
            backup_root.mkdir(parents=True, exist_ok=True)
            backup_path_obj = backup_root / (
                f"TS_LINK_offline_backup_{time.strftime('%Y%m%d_%H%M%S')}.bin"
            )
            if backup_path_obj.exists():
                raise HidProbeError(
                    f"backup file already exists; refusing to overwrite: {backup_path_obj}"
                )
            old_data = self.read_offline_firmware(previous_start, previous_size)
            if len(old_data) != previous_size:
                raise HidProbeError("existing offline firmware backup length mismatch")
            backup_path_obj.write_bytes(old_data)
            backup_path = str(backup_path_obj)

        header = build_offline_firmware_header(
            data,
            start_address,
            description,
            algorithm_id=0x02,
            info_enable=0,
            mac_enable=0,
        )
        response = self.transact(build_offline_firmware_info_write_request(header))
        frame = parse_frame(response, expected_head=0xFF, expected_command=0x21)
        status, extra = decode_status_payload(frame.payload)
        require_success_status(status)
        if extra:
            raise HidProbeError("FF/21 response unexpectedly contains extra data")

        written = self.write_offline_firmware(start_address, data)
        if written != len(data):
            raise HidProbeError(f"offline upload wrote {written}/{len(data)} bytes")

        # Verify the stored header and every uploaded byte before asking the
        # operator to press the programmer's physical programming button.
        stored_info = self.read_offline_firmware_info()
        if stored_info["raw"] != header:
            raise HidProbeError("offline firmware header read-back mismatch")
        readback = self.read_offline_firmware(start_address, len(data))
        if readback != data:
            mismatch = next(
                (i for i, (a, b) in enumerate(zip(readback, data)) if a != b),
                min(len(readback), len(data)),
            )
            raise HidProbeError(
                f"offline firmware data read-back mismatch at offset 0x{mismatch:X}"
            )
        count_after = self.read_program_count()
        if count_after != remaining_count:
            raise HidProbeError("programmer remaining count changed during firmware upload")

        return {
            "ok": True,
            "protocol": "TS-LINK Pro offline FF/21 + FF/22 + FF/23",
            "target_model": "TS8001",
            "algorithm_id": 0x02,
            "description": description,
            "start_address": f"0x{start_address:08X}",
            "firmware_size": len(data),
            "firmware_crc32": f"0x{int.from_bytes(header[40:44], 'big'):08X}",
            "firmware_checksum": f"0x{int.from_bytes(header[44:48], 'big'):08X}",
            "header_crc32": f"0x{int.from_bytes(header[52:56], 'big'):08X}",
            "readback_verified": True,
            "remaining_program_count": count_after,
            "backup_path": backup_path,
            "target_chip_programmed": False,
            "target_flash_erased": False,
            "target_flash_written": False,
            "ready_for_manual_program_button": True,
        }

    def read_offline_firmware(self, address, length):
        """Read user-firmware bytes stored in the programmer via 0xFF/0x23.

        This reads the programmer's offline image store, indexed by the target
        firmware address. It does not access target Flash or alter target state.
        """
        result = bytearray()
        for chunk_address, chunk_length in iter_offline_firmware_read_chunks(address, length):
            request = build_offline_firmware_read_request(chunk_address, chunk_length)
            response = self.transact(request)
            frame = parse_frame(
                response,
                expected_head=0xFF,
                expected_command=0x23,
            )
            result.extend(
                decode_offline_firmware_read_response(frame.payload, chunk_length)
            )
        return bytes(result)

def _tk_choose_firmware():
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise HidProbeError(f"cannot open firmware file picker: {exc}") from exc
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askopenfilename(
            parent=root,
            title="Select TS8001 firmware for TS-LINK Pro offline programming",
            filetypes=[
                ("Firmware", "*.hex *.bin"),
                ("Intel HEX", "*.hex"),
                ("Binary", "*.bin"),
                ("All files", "*.*"),
            ],
        )
    finally:
        root.destroy()


def _tk_prompt_password():
    try:
        import tkinter as tk
        from tkinter import simpledialog
    except Exception as exc:
        raise HidProbeError(f"cannot open local password prompt: {exc}") from exc
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return simpledialog.askstring(
            "TS-LINK Pro password",
            "The programmer returned 0x6810 (password verification failed).\n"
            "Enter its existing password (max 16 Latin-1 bytes).\n"
            "The password is used locally and is not written to logs.",
            parent=root,
            show="*",
        )
    finally:
        root.destroy()


def _tk_prompt_bin_address():
    try:
        import tkinter as tk
        from tkinter import simpledialog
    except Exception as exc:
        raise HidProbeError(f"cannot open BIN address prompt: {exc}") from exc
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return simpledialog.askstring(
            "TS-LINK Pro BIN address",
            "Enter the TS8001 firmware base address (hex), e.g. 0x10002000:",
            initialvalue="0x10002000",
            parent=root,
        )
    finally:
        root.destroy()


def _select_device(serial=None):
    devices = enumerate_devices()
    if serial is not None:
        devices = [item for item in devices if item["serial"] == serial]
    if not devices:
        raise HidProbeError("no matching TS-LINK Pro device found")
    if len(devices) != 1:
        raise HidProbeError(
            "multiple TS-LINK Pro devices found; specify --serial to select one"
        )
    return devices[0]


def main():
    parser = argparse.ArgumentParser(
        description="TS-LINK Pro CMSIS-DAP/SWD probe and offline firmware loader"
    )
    parser.add_argument("command", choices=("list", "probe", "swd-probe", "read-flash", "read-offline-firmware", "load-offline-firmware"))
    parser.add_argument("--serial", help="exact USB serial string when multiple devices exist")
    parser.add_argument(
        "--target-model",
        choices=("TS8001",),
        help="operator-confirmed target model; required for TS8001 Flash reads",
    )
    parser.add_argument("--timeout-ms", type=int, default=5000)
    parser.add_argument("--clock-hz", type=int, default=100000, help="CMSIS-DAP SWD clock for swd-probe")
    parser.add_argument("--address", type=lambda value: int(value, 0))
    parser.add_argument("--length", type=int)
    parser.add_argument("--output", help="optional new binary output path; existing files are not overwritten")
    parser.add_argument("--firmware", help="HEX/BIN to store in TS-LINK Pro offline memory; if omitted, a local file picker opens")
    parser.add_argument("--description", help="firmware description shown by the programmer (max 29 Latin-1 bytes)")
    args = parser.parse_args()

    try:
        if args.command == "list":
            print(json.dumps(enumerate_devices(), indent=2))
            return 0

        device = _select_device(args.serial)

        if args.command == "swd-probe":
            if args.target_model != "TS8001":
                raise HidProbeError("swd-probe requires --target-model TS8001")
            with TSLinkHID(device, timeout_ms=args.timeout_ms) as programmer:
                result = programmer.probe_swd(clock_hz=args.clock_hz)
            print(json.dumps(result, indent=2))
            return 0 if result["ok"] else 2

        if args.command == "load-offline-firmware":
            if args.target_model != "TS8001":
                raise HidProbeError("load-offline-firmware requires --target-model TS8001")
            firmware_path = args.firmware or _tk_choose_firmware()
            if not firmware_path:
                raise HidProbeError("firmware selection cancelled")
            firmware_address = args.address
            if Path(firmware_path).suffix.lower() == ".bin" and firmware_address is None:
                address_text = _tk_prompt_bin_address()
                if not address_text:
                    raise HidProbeError("BIN address entry cancelled")
                try:
                    firmware_address = int(address_text, 0)
                except ValueError as exc:
                    raise HidProbeError("invalid BIN base address") from exc
            data, start_address = load_firmware_image(firmware_path, firmware_address)
            description = args.description or Path(firmware_path).stem.encode("ascii", "ignore").decode("ascii")[:29]
            if not description:
                description = "TS8001"

            password = None
            with TSLinkHID(device, timeout_ms=args.timeout_ms) as programmer:
                target = programmer.read_target_chip_id()
                if target["chip_id"] != 0x00000054:
                    raise HidProbeError(
                        f"unexpected target ID 0x{target['chip_id']:08X}; "
                        "expected operator-confirmed TS8001 ID 0x00000054"
                    )
                try:
                    result = programmer.upload_offline_firmware(
                        data,
                        start_address,
                        description,
                        password=None,
                        backup_dir=r"D:/YunQuan/my_project/ts_link_pro/offline_backup",
                    )
                except FrameError as exc:
                    if "0x6810" not in str(exc):
                        raise
                    password_text = _tk_prompt_password()
                    if password_text is None:
                        raise HidProbeError("password prompt cancelled")
                    try:
                        password = password_text.encode("latin-1")
                    except UnicodeEncodeError as encode_exc:
                        raise HidProbeError(
                            "password must contain only Latin-1 characters"
                        ) from encode_exc
                    if len(password) > 16:
                        raise HidProbeError("password must be at most 16 bytes")
                    result = programmer.upload_offline_firmware(
                        data,
                        start_address,
                        description,
                        password=password,
                        backup_dir=r"D:/YunQuan/my_project/ts_link_pro/offline_backup",
                    )
                    password = None
            result.update({
                "firmware_file": str(Path(firmware_path)),
                "firmware_sha256": __import__("hashlib").sha256(data).hexdigest(),
                "target_chip_id": "0x00000054",
                "programmer_button_action": "operator must press manually",
            })
            print(json.dumps(result, indent=2))
            return 0

        if args.command == "read-offline-firmware":
            if args.target_model != "TS8001":
                raise HidProbeError("read-offline-firmware requires --target-model TS8001")
            if args.address is None or args.length is None:
                raise HidProbeError("read-offline-firmware requires --address and --length")
            if args.length <= 0:
                raise HidProbeError("read-offline-firmware length must be positive")
            if args.address < 0x10000000 or args.address + args.length > 0x10040000:
                raise HidProbeError(
                    "TS8001 read range must stay within the SDK Flash window "
                    "0x10000000..0x1003FFFF"
                )
            if args.output is None and args.length > 256:
                raise HidProbeError("reads over 256 bytes require --output")
            with TSLinkHID(device, timeout_ms=args.timeout_ms) as programmer:
                target = programmer.read_target_chip_id()
                if target["chip_id"] != 0x00000054:
                    raise HidProbeError(
                        f"unexpected target ID 0x{target['chip_id']:08X}; "
                        "expected operator-confirmed TS8001 ID 0x00000054"
                    )
                data = programmer.read_offline_firmware(args.address, args.length)
            output_path = None
            if args.output:
                output = Path(args.output)
                if output.exists():
                    raise HidProbeError(
                        f"output file already exists; refusing to overwrite: {output}"
                    )
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(data)
                output_path = str(output)
            result = {
                "programmer_firmware_store_read_only": True,
                "protocol_mode": "offline_programmer_storage",
                "command": "0xFF/0x23",
                "target_flash_read": False,
                "target_power_cycle_performed": False,
                "target_reset_performed": False,
                "flash_erase_performed": False,
                "flash_program_performed": False,
                "target_model": args.target_model,
                "chip_id_raw": f"0x{target['chip_id']:08X}",
                "address_32bit": f"0x{args.address:08X}",
                "length": len(data),
                "chunk_size": 56,
                "data_hex": data.hex(" ") if output_path is None else None,
                "output_path": output_path,
            }
            print(json.dumps(result, indent=2))
            return 0

        if args.command == "read-flash":
            raise HidProbeError(
                "disabled for TS8001: 0x51/0x0A is the legacy 16-bit simulator path; "
                "use swd-probe and the CMSIS-DAP/SWD path for TS800x ARM32"
            )

        algorithm = (
            programming_algorithm_for_model(args.target_model)
            if args.target_model else None
        )
        with TSLinkHID(device, timeout_ms=args.timeout_ms) as programmer:
            version_info = programmer.read_programmer_version()
            version = programmer.dap_info(0x04).decode("ascii", "replace").rstrip("\x00")
            capabilities = programmer.dap_info(0xF0)
            packet_count = programmer.dap_info(0xFE)
            packet_size = programmer.dap_info(0xFF)
            target = programmer.read_target_chip_id()
        result = {
            "read_only": True,
            "device": {
                "product": device["product"],
                "manufacturer": device["manufacturer"],
                "serial": device["serial"],
                "vid": f"0x{device['vendor_id']:04X}",
                "pid": f"0x{device['product_id']:04X}",
                "device_version": f"0x{device['device_version']:04X}",
                "usage_page": f"0x{device['usage_page']:04X}",
                "usage": f"0x{device['usage']:04X}",
                "input_report_length": device["input_report_length"],
                "output_report_length": device["output_report_length"],
            },
            "cmsis_dap": {
                "firmware_version": version,
                "capabilities_raw": capabilities.hex(),
                "packet_count": int.from_bytes(packet_count, "little") if packet_count else None,
                "packet_size": int.from_bytes(packet_size, "little") if packet_size else None,
            },
            "programmer_firmware": {
                "version_info_raw": version_info["version_info"].hex(" "),
                "version_field_raw": version_info["version_info"][:4].hex(" "),
                "build_field_raw": version_info["version_info"][4:].hex(" "),
                "response_checksum": f"0x{version_info['response_checksum']:02X}",
            },
            "target": {
                "status": f"0x{target['status']:04X}",
                "chip_id_raw": f"0x{target['chip_id']:08X}",
                "chip_id_value": target["chip_id"],
                "response_checksum": f"0x{target['response_checksum']:02X}",
                "operator_confirmed_model": args.target_model,
                "model_identity_source": "operator-confirmed" if args.target_model else "not-provided",
                "raw_id_correlation": "observed on this operator-confirmed target only" if args.target_model else "unresolved",
                "algorithm_family": algorithm[0] if algorithm else None,
                "algorithm_id": f"0x{algorithm[1]:02X}" if algorithm else None,
                "algorithm_id_source": "Protocol V1.2 family table" if algorithm else None,
            },
        }
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
