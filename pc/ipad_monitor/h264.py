"""Just enough Annex B parsing to cut a stream into frames."""

START = b"\0\0\1"
AUD = 9
IDR = 5


def _nals(data, begin=0):
    """Yield (offset of the start code, NAL type), 3 and 4 byte start codes alike."""
    at = data.find(START, begin)
    while at != -1 and at + 3 < len(data):
        yield at - (at > 0 and data[at - 1] == 0), data[at + 3] & 0x1F
        at = data.find(START, at + 3)


class Splitter:
    """A frame ends where the next access unit delimiter begins."""

    def __init__(self):
        self._data = bytearray()
        self._seen = 0

    def feed(self, data: bytes) -> list[bytes]:
        self._data += data
        frames = []
        cut = 0
        for offset, kind in _nals(self._data, self._seen):
            self._seen = offset + 4
            if kind == AUD and offset > cut:
                frames.append(bytes(self._data[cut:offset]))
                cut = offset
        del self._data[:cut]
        self._seen = max(self._seen - cut, 0)
        return frames


def is_keyframe(frame: bytes) -> bool:
    return any(kind == IDR for _, kind in _nals(frame))
