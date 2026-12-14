"""Messages on the wire: u8 type, u32 big-endian length, payload."""
import struct

VIDEO = 1  # one H.264 frame in Annex B; types from 16 are reserved for input


def pack(kind: int, payload: bytes) -> bytes:
    return struct.pack(">BI", kind, len(payload)) + payload

# iPad to computer. Coordinates are fractions of the picture, 0 to 1.
PEN = 16      # >Bfffff: phase, x, y, pressure 0-1, altitude, azimuth (radians)
TOUCH = 17    # >BBff: phase, finger number, x, y
SQUEEZE = 18  # >B: 1 pressed, 0 released
MAX_INPUT = 64


class Reader:
    """Cuts the bytes coming from the iPad into (type, payload) messages."""

    def __init__(self):
        self._data = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self._data += data
        messages = []
        while len(self._data) >= 5:
            kind, length = struct.unpack_from(">BI", self._data)
            if length > MAX_INPUT:
                raise ValueError("oversized message from the iPad")
            if len(self._data) < 5 + length:
                break
            messages.append((kind, bytes(self._data[5:5 + length])))
            del self._data[:5 + length]
        return messages
