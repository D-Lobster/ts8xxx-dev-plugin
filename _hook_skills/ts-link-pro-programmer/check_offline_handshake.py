from tslink_hid import _select_device, TSLinkHID
from protocol import build_frame, parse_frame
dev=_select_device("12345678")
with TSLinkHID(dev, timeout_ms=5000) as p:
    for cmd,payload in [(0x00,b""),(0x03,b"\x04"),(0x20,b"\x38")]:
        raw=p.transact(build_frame(0xFF,cmd,payload))
        print(f"CMD=0x{cmd:02X} RAW={raw[:16].hex(' ')}")
        try:
            frame=parse_frame(raw)
            print(f" RESP_HEAD=0x{frame.head:02X} RESP_CMD=0x{frame.command:02X} PDU={frame.payload.hex(' ')}")
        except Exception as e:
            print("PARSE_ERR",e)
