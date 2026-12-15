import unittest

from cmsis_dap import (
    CMSISDAPError,
    build_connect,
    build_disconnect,
    build_swd_configure,
    build_swj_clock,
    build_swj_pins,
    build_swj_sequence,
    build_transfer_configure,
    build_transfer_read_dp_idcode,
    decode_connect_response,
    decode_status_response,
    decode_transfer_response,
)


class CMSISDAPTests(unittest.TestCase):
    def test_build_swd_connect(self):
        self.assertEqual(build_connect(), bytes.fromhex("02 01"))

    def test_build_disconnect(self):
        self.assertEqual(build_disconnect(), bytes.fromhex("03"))

    def test_build_transfer_configure(self):
        self.assertEqual(
            build_transfer_configure(0, 1000, 100),
            bytes.fromhex("04 00 E8 03 64 00"),
        )

    def test_build_swj_clock_100khz(self):
        self.assertEqual(
            build_swj_clock(100000),
            bytes.fromhex("11 A0 86 01 00"),
        )

    def test_build_swd_configure_default(self):
        self.assertEqual(build_swd_configure(), bytes.fromhex("13 00"))

    def test_build_swj_line_reset_56_clocks(self):
        self.assertEqual(
            build_swj_sequence(56, b"\xFF" * 7),
            bytes.fromhex("12 38 FF FF FF FF FF FF FF"),
        )

    def test_build_swj_pins_read_only(self):
        self.assertEqual(
            build_swj_pins(0, 0, 0),
            bytes.fromhex("10 00 00 00 00 00 00"),
        )

    def test_build_dp_idcode_read(self):
        self.assertEqual(
            build_transfer_read_dp_idcode(),
            bytes.fromhex("05 00 01 02"),
        )

    def test_decode_swd_connect_response(self):
        self.assertEqual(
            decode_connect_response(bytes.fromhex("02 01")),
            1,
        )

    def test_decode_status_response(self):
        self.assertEqual(
            decode_status_response(bytes.fromhex("11 00"), 0x11),
            0,
        )

    def test_decode_dp_idcode_response(self):
        result = decode_transfer_response(
            bytes.fromhex("05 01 01 54 0B 00 00"),
            expected_count=1,
        )
        self.assertEqual(result.count, 1)
        self.assertEqual(result.ack, 1)
        self.assertEqual(result.data, (0x00000B54,))

    def test_decode_no_ack(self):
        with self.assertRaisesRegex(CMSISDAPError, "NO_ACK"):
            decode_transfer_response(bytes.fromhex("05 00 07"))

    def test_decode_wait(self):
        with self.assertRaisesRegex(CMSISDAPError, "WAIT"):
            decode_transfer_response(bytes.fromhex("05 00 02"))

    def test_decode_fault(self):
        with self.assertRaisesRegex(CMSISDAPError, "FAULT"):
            decode_transfer_response(bytes.fromhex("05 00 04"))

    def test_decode_protocol_error(self):
        with self.assertRaisesRegex(CMSISDAPError, "protocol error"):
            decode_transfer_response(bytes.fromhex("05 00 09"))

    def test_reject_transfer_count_mismatch(self):
        with self.assertRaisesRegex(CMSISDAPError, "0/1"):
            decode_transfer_response(bytes.fromhex("05 00 01"))

    def test_reject_truncated_transfer_data(self):
        with self.assertRaisesRegex(CMSISDAPError, "truncated"):
            decode_transfer_response(bytes.fromhex("05 01 01 54 0B"))

    def test_reject_wrong_command(self):
        with self.assertRaisesRegex(CMSISDAPError, "invalid DAP_Transfer"):
            decode_transfer_response(bytes.fromhex("04 00 00"))


if __name__ == "__main__":
    unittest.main()
