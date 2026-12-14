"""Messages on the wire: u8 type, u32 big-endian length, payload."""
import struct

VIDEO = 1  # one H.264 frame in Annex B; types from 16 are reserved for input


def pack(kind: int, payload: bytes) -> bytes:
    return struct.pack(">BI", kind, len(payload)) + payload
