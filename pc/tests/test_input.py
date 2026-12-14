import math
import socket
import struct

from ipad_monitor import capture, inject
from ipad_monitor.inject import ABS_MT_SLOT, ABS_MT_TRACKING_ID, ABS_PRESSURE, ABS_TILT_X, ABS_TILT_Y, ABS_X, ABS_Y
from ipad_monitor.inject import BTN_STYLUS, BTN_TOOL_PEN, BTN_TOUCH, EV_ABS, EV_KEY
from ipad_monitor.protocol import PEN, SQUEEZE, TOUCH, Reader, pack


class Device:
    def __init__(self):
        self.events = []

    def write(self, kind, code, value):
        self.events.append((kind, code, value))

    def syn(self):
        self.events.append("syn")

    def last(self, kind, code):
        return [e[2] for e in self.events if e != "syn" and e[:2] == (kind, code)][-1]


def pen(phase, x=0.5, y=0.25, pressure=0.0, altitude=math.pi / 2, azimuth=0.0):
    return struct.pack(">Bfffff", phase, x, y, pressure, altitude, azimuth)


def touch(phase, finger, x=0.0, y=0.0):
    return struct.pack(">BBff", phase, finger, x, y)


def make():
    stylus, fingers = Device(), Device()
    return inject.Injector(stylus, fingers), stylus, fingers


def test_pen_hovers_presses_and_leaves():
    injector, stylus, _ = make()
    injector.handle(PEN, pen(inject.HOVER))
    assert stylus.last(EV_KEY, BTN_TOOL_PEN) == 1 and stylus.last(EV_KEY, BTN_TOUCH) == 0
    assert stylus.last(EV_ABS, ABS_X) == 16384 and stylus.last(EV_ABS, ABS_Y) == 8192
    injector.handle(PEN, pen(inject.DOWN, pressure=0.5))
    assert stylus.last(EV_KEY, BTN_TOUCH) == 1 and stylus.last(EV_ABS, ABS_PRESSURE) == 4096
    injector.handle(PEN, pen(inject.UP))
    assert stylus.last(EV_KEY, BTN_TOUCH) == 0 and stylus.last(EV_ABS, ABS_PRESSURE) == 0
    injector.handle(PEN, pen(inject.GONE))
    assert stylus.last(EV_KEY, BTN_TOOL_PEN) == 0
    assert stylus.events[-1] == "syn"


def test_pen_tilt_follows_altitude_and_azimuth():
    injector, stylus, _ = make()
    injector.handle(PEN, pen(inject.DOWN, pressure=1, altitude=math.pi / 4, azimuth=0))
    assert stylus.last(EV_ABS, ABS_TILT_X) == 45 and stylus.last(EV_ABS, ABS_TILT_Y) == 0
    injector.handle(PEN, pen(inject.MOVE, pressure=1, altitude=math.pi / 4, azimuth=math.pi / 2))
    assert stylus.last(EV_ABS, ABS_TILT_X) == 0 and stylus.last(EV_ABS, ABS_TILT_Y) == 45


def test_values_off_the_screen_are_clamped():
    injector, stylus, _ = make()
    injector.handle(PEN, pen(inject.DOWN, x=-1, y=2, pressure=9))
    assert stylus.last(EV_ABS, ABS_X) == 0 and stylus.last(EV_ABS, ABS_Y) == 32767
    assert stylus.last(EV_ABS, ABS_PRESSURE) == 8191


def test_squeeze_is_the_stylus_button():
    injector, stylus, _ = make()
    injector.handle(SQUEEZE, b"\x01")
    assert stylus.last(EV_KEY, BTN_STYLUS) == 1
    injector.handle(SQUEEZE, b"\x00")
    assert stylus.last(EV_KEY, BTN_STYLUS) == 0


def test_two_fingers_use_two_slots():
    injector, _, fingers = make()
    injector.handle(TOUCH, touch(inject.TOUCH_DOWN, 0, 0.1, 0.1))
    injector.handle(TOUCH, touch(inject.TOUCH_DOWN, 1, 0.9, 0.9))
    slots = [e[2] for e in fingers.events if e != "syn" and e[1] == ABS_MT_SLOT]
    assert slots == [0, 1]
    injector.handle(TOUCH, touch(inject.TOUCH_UP, 0))
    assert fingers.last(EV_ABS, ABS_MT_TRACKING_ID) == -1 and fingers.last(EV_KEY, BTN_TOUCH) == 1
    injector.handle(TOUCH, touch(inject.TOUCH_UP, 1))
    assert fingers.last(EV_KEY, BTN_TOUCH) == 0


def test_lost_connection_releases_everything():
    injector, stylus, fingers = make()
    injector.handle(PEN, pen(inject.DOWN, pressure=1))
    injector.handle(SQUEEZE, b"\x01")
    injector.handle(TOUCH, touch(inject.TOUCH_DOWN, 3))
    injector.release()
    assert stylus.last(EV_KEY, BTN_TOUCH) == 0 and stylus.last(EV_KEY, BTN_STYLUS) == 0
    assert stylus.last(EV_KEY, BTN_TOOL_PEN) == 0
    assert fingers.last(EV_ABS, ABS_MT_TRACKING_ID) == -1 and fingers.last(EV_KEY, BTN_TOUCH) == 0


def test_broken_and_unknown_messages_are_ignored():
    injector, stylus, fingers = make()
    injector.handle(PEN, b"\x01")
    injector.handle(TOUCH, touch(inject.TOUCH_DOWN, 200))
    injector.handle(99, b"x")
    assert stylus.events == [] and fingers.events == []


def test_reader_joins_split_messages():
    data = pack(PEN, b"abc") + pack(SQUEEZE, b"\x01")
    reader = Reader()
    out = [m for i in range(len(data)) for m in reader.feed(data[i:i + 1])]
    assert out == [(PEN, b"abc"), (SQUEEZE, b"\x01")]


def test_messages_from_the_ipad_reach_the_handler(monkeypatch):
    monkeypatch.setattr(capture, "command", lambda *_: ["sh", "-c", "sleep 0.3"])
    ours, theirs = socket.socketpair()
    got = []
    with ours, theirs:
        theirs.sendall(pack(SQUEEZE, b"\x01"))
        try:
            capture.stream(ours, "IPAD", 60, "dev", on_message=lambda *m: got.append(m))
        except RuntimeError:
            pass
    assert got == [(SQUEEZE, b"\x01")]
