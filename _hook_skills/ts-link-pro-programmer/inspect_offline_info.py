from tslink_hid import enumerate_devices, TSLinkHID, _select_device
from protocol import build_frame, parse_frame, decode_status_payload
dev=_select_device("12345678")
with TSLinkHID(dev, timeout_ms=5000) as p:
    ver=p.read_programmer_version()
    chip=p.read_target_chip_id()
    raw=p.transact(build_frame(0xFF,0x20,b"\x38"))
    frame=parse_frame(raw,expected_head=0xFF,expected_command=0x20)
    status,data=decode_status_payload(frame.payload)
    print("PROGRAMMER_VERSION",ver)
    print("TARGET_ID",hex(chip["chip_id"]))
    print("INFO_STATUS",hex(status))
    print("INFO_LENGTH",len(data))
    print("INFO_HEX",data.hex(" "))
