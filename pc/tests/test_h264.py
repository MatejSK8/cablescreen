from ipad_monitor.h264 import Splitter, is_keyframe

AUD = b"\0\0\0\1\x09\xf0"
IDR = AUD + b"\0\0\0\1\x67S\0\0\0\1\x68P\0\0\1\x65KEY"
P = AUD + b"\0\0\1\x41DELTA"


def test_splitter_any_chunking():
    stream = IDR + P + AUD
    for size in (1, 3, 7, len(stream)):
        s = Splitter()
        out = [f for i in range(0, len(stream), size) for f in s.feed(stream[i:i + size])]
        assert out == [IDR, P]


def test_keyframe():
    assert is_keyframe(IDR) and not is_keyframe(P)
