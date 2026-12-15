import tempfile
import unittest
from pathlib import Path

from protocol import (
    FrameError,
    build_offline_firmware_info_read_request,
    build_offline_firmware_info_write_request,
    build_offline_firmware_write_request,
    build_program_count_read_request,
    build_program_count_set_request,
    decode_program_count_response,
    parse_frame,
)
from offline_firmware import (
    FirmwareImageError,
    build_offline_firmware_header,
    checksum32_words,
    crc32_mpeg2,
    load_firmware_image,
)


def ihex_record(address, record_type, data):
    data = bytes(data)
    body = bytes((len(data),)) + address.to_bytes(2, "big") + bytes((record_type,)) + data
    checksum = (-sum(body)) & 0xFF
    return ":" + (body + bytes((checksum,))).hex().upper()


class OfflineFirmwareTests(unittest.TestCase):
    def test_crc32_mpeg2_known_vector(self):
        self.assertEqual(crc32_mpeg2(b"123456789"), 0x0376E6E7)

    def test_checksum32_matches_qt_word_sum(self):
        self.assertEqual(
            checksum32_words(bytes.fromhex("01 02 03 04 05 06")),
            0x0403020C,
        )

    def test_build_header_layout_and_crc(self):
        image = bytes(range(16))
        header = build_offline_firmware_header(
            image, 0x10002000, "TS8001_TEST", algorithm_id=0x02
        )
        self.assertEqual(len(header), 56)
        self.assertEqual(header[:11], b"TS8001_TEST")
        self.assertEqual(header[30], 0x02)
        self.assertEqual(header[31:36], bytes(5))
        self.assertEqual(int.from_bytes(header[36:40], "big"), len(image))
        self.assertEqual(int.from_bytes(header[40:44], "big"), crc32_mpeg2(image))
        self.assertEqual(int.from_bytes(header[44:48], "big"), checksum32_words(image))
        self.assertEqual(int.from_bytes(header[48:52], "big"), 0x10002000)
        check = bytearray(header)
        expected = int.from_bytes(check[52:56], "big")
        check[52:56] = bytes(4)
        self.assertEqual(crc32_mpeg2(check), expected)

    def test_reject_long_description(self):
        with self.assertRaisesRegex(FirmwareImageError, "29 bytes"):
            build_offline_firmware_header(b"1234", 0x10002000, "X" * 30)

    def test_parse_ts800x_intel_hex_with_extended_linear_address(self):
        content = "\n".join((
            ihex_record(0, 0x04, bytes.fromhex("10 00")),
            ihex_record(0x2000, 0x00, bytes.fromhex("01 02 03 04 05")),
            ihex_record(0, 0x01, b""),
            "",
        ))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ts8001_test.hex"
            path.write_text(content, encoding="ascii")
            data, address = load_firmware_image(path)
        self.assertEqual(address, 0x10002000)
        self.assertEqual(data, bytes.fromhex("01 02 03 04 05"))

    def test_bin_requires_explicit_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.bin"
            path.write_bytes(b"test")
            with self.assertRaisesRegex(FirmwareImageError, "explicit --address"):
                load_firmware_image(path)

    def test_bin_accepts_explicit_ts800x_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.bin"
            path.write_bytes(b"test")
            data, address = load_firmware_image(path, 0x10002000)
        self.assertEqual(data, b"test")
        self.assertEqual(address, 0x10002000)

    def test_offline_info_read_request(self):
        frame = parse_frame(build_offline_firmware_info_read_request())
        self.assertEqual(
            (frame.head, frame.command, frame.payload),
            (0xFF, 0x20, bytes((0x38,))),
        )

    def test_offline_info_write_request_uses_56_byte_header(self):
        request = build_offline_firmware_info_write_request(bytes(56))
        frame = parse_frame(request, expected_head=0xFF, expected_command=0x21)
        self.assertEqual(len(frame.payload), 56)

    def test_offline_firmware_write_uses_32bit_big_endian_address(self):
        request = build_offline_firmware_write_request(0x10002000, b"abc")
        frame = parse_frame(request, expected_head=0xFF, expected_command=0x22)
        self.assertEqual(frame.payload, bytes.fromhex("10 00 20 00 61 62 63"))

    def test_offline_write_rejects_more_than_56_bytes(self):
        with self.assertRaisesRegex(FrameError, "1..56"):
            build_offline_firmware_write_request(0x10002000, bytes(57))

    def test_program_count_read_request(self):
        frame = parse_frame(build_program_count_read_request())
        self.assertEqual(
            (frame.head, frame.command, frame.payload),
            (0xFF, 0x03, bytes((0x04,))),
        )

    def test_program_count_set_request_preserves_count_and_pads_password(self):
        request = build_program_count_set_request(0xFFFFFFFF, b"secret")
        frame = parse_frame(request, expected_head=0xFF, expected_command=0x01)
        self.assertEqual(len(frame.payload), 20)
        self.assertEqual(frame.payload[:4], bytes.fromhex("FF FF FF FF"))
        self.assertEqual(frame.payload[4:10], b"secret")
        self.assertEqual(frame.payload[10:], bytes(10))

    def test_decode_program_count(self):
        self.assertEqual(
            decode_program_count_response(bytes.fromhex("90 00 FF FF FF FF")),
            0xFFFFFFFF,
        )


if __name__ == "__main__":
    unittest.main()
