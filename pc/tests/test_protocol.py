from ipad_monitor.protocol import VIDEO, pack


def test_pack():
    assert pack(VIDEO, b"ab") == b"\x01\x00\x00\x00\x02ab"
