import unittest

from protocol import (
    FrameError,
    build_frame,
    build_offline_firmware_read_request,
    build_online_flash_read_request,
    build_programmer_version_request,
    decode_chip_id_response,
    decode_offline_firmware_read_response,
    decode_online_flash_read_response,
    decode_programmer_version_response,
    iter_offline_firmware_read_chunks,
    iter_online_flash_read_chunks,
    parse_frame,
    programming_algorithm_for_model,
)


class TSLinkProtocolTests(unittest.TestCase):
    def test_build_chip_id_request(self):
        self.assertEqual(build_frame(0x51, 0x03), bytes.fromhex("51 03 00 54"))

    def test_parse_verified_chip_id_response(self):
        raw = bytes.fromhex("51 03 06 90 00 54 00 00 00 3E")
        frame = parse_frame(raw, expected_head=0x51, expected_command=0x03)
        status, chip_id = decode_chip_id_response(frame.payload)
        self.assertEqual(status, 0x9000)
        self.assertEqual(chip_id, 0x00000054)
        self.assertEqual(frame.checksum, 0x3E)

    def test_build_programmer_version_request_from_qt_implementation(self):
        self.assertEqual(
            build_programmer_version_request(),
            bytes.fromhex("FF 10 01 08 18"),
        )

    def test_decode_programmer_version_response(self):
        info = decode_programmer_version_response(
            bytes.fromhex("90 00 01 00 06 00 14 19 07 19")
        )
        self.assertEqual(info, bytes.fromhex("01 00 06 00 14 19 07 19"))

    def test_build_online_flash_read_request(self):
        self.assertEqual(
            build_online_flash_read_request(0x2000, 16),
            bytes.fromhex("51 0A 03 20 00 10 8E"),
        )

    def test_decode_online_flash_read_response(self):
        data = bytes(range(16))
        payload = bytes.fromhex("90 00") + data
        self.assertEqual(decode_online_flash_read_response(payload, 16), data)

    def test_online_flash_read_reports_frame_command_error(self):
        with self.assertRaisesRegex(FrameError, "0x6806.*frame cmd"):
            decode_online_flash_read_response(bytes.fromhex("68 06"), 16)

    def test_online_flash_read_rejects_wrong_data_length(self):
        with self.assertRaisesRegex(FrameError, "expected 16"):
            decode_online_flash_read_response(bytes.fromhex("90 00 01 02"), 16)

    def test_online_flash_read_chunks_at_56_bytes(self):
        self.assertEqual(
            list(iter_online_flash_read_chunks(0x2000, 57)),
            [(0x2000, 56), (0x2038, 1)],
        )

    def test_online_flash_read_rejects_16_bit_wrap(self):
        with self.assertRaisesRegex(FrameError, "wrap"):
            list(iter_online_flash_read_chunks(0xFFF0, 32))

    def test_online_flash_read_rejects_zero_length(self):
        with self.assertRaisesRegex(FrameError, "positive"):
            list(iter_online_flash_read_chunks(0x2000, 0))

    def test_online_flash_read_request_rejects_more_than_56_bytes(self):
        with self.assertRaisesRegex(FrameError, "1..56"):
            build_online_flash_read_request(0x2000, 57)


    def test_build_offline_firmware_read_request_uses_32bit_big_endian_address(self):
        self.assertEqual(
            build_offline_firmware_read_request(0x10002000, 16),
            bytes.fromhex("FF 23 05 10 00 20 00 10 67"),
        )

    def test_decode_offline_firmware_read_response(self):
        data = bytes(range(16))
        payload = bytes.fromhex("90 00") + data
        self.assertEqual(decode_offline_firmware_read_response(payload, 16), data)

    def test_offline_firmware_store_read_reports_frame_command_error(self):
        with self.assertRaisesRegex(FrameError, "0x6806.*frame cmd"):
            decode_offline_firmware_read_response(bytes.fromhex("68 06"), 16)

    def test_offline_firmware_store_read_rejects_wrong_data_length(self):
        with self.assertRaisesRegex(FrameError, "expected 16"):
            decode_offline_firmware_read_response(bytes.fromhex("90 00 01 02"), 16)

    def test_offline_firmware_store_read_chunks_at_56_bytes(self):
        self.assertEqual(
            list(iter_offline_firmware_read_chunks(0x10002000, 57)),
            [(0x10002000, 56), (0x10002038, 1)],
        )

    def test_offline_firmware_store_read_rejects_32bit_overflow(self):
        with self.assertRaisesRegex(FrameError, "overflow"):
            list(iter_offline_firmware_read_chunks(0xFFFFFFF0, 32))

    def test_offline_firmware_store_read_rejects_zero_length(self):
        with self.assertRaisesRegex(FrameError, "positive"):
            list(iter_offline_firmware_read_chunks(0x10002000, 0))

    def test_offline_firmware_store_read_rejects_more_than_56_bytes_per_request(self):
        with self.assertRaisesRegex(FrameError, "1..56"):
            build_offline_firmware_read_request(0x10002000, 57)

    def test_reject_bad_checksum(self):
        with self.assertRaises(FrameError):
            parse_frame(bytes.fromhex("51 03 00 55"))

    def test_reject_truncated_frame(self):
        with self.assertRaises(FrameError):
            parse_frame(bytes.fromhex("51 03 06 90 00 54"))

    def test_reject_wrong_command(self):
        with self.assertRaises(FrameError):
            parse_frame(
                bytes.fromhex("51 03 00 54"),
                expected_command=0x09,
            )

    def test_reject_payload_over_hid_limit(self):
        with self.assertRaises(FrameError):
            build_frame(0x51, 0x09, bytes(61))

    def test_ts8001_uses_ts800x_algorithm_family(self):
        self.assertEqual(programming_algorithm_for_model("TS8001"), ("TS800x", 0x02))

    def test_unknown_model_has_no_guessed_algorithm(self):
        with self.assertRaises(FrameError):
            programming_algorithm_for_model("TS8100")


if __name__ == "__main__":
    unittest.main()
