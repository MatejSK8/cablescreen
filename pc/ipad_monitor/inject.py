"""Pencil and fingers from the iPad, played into Linux as a graphics tablet and a touchscreen."""
import math
import struct

from .protocol import PEN, SQUEEZE, TOUCH

EV_KEY, EV_ABS = 1, 3
BTN_TOOL_PEN, BTN_TOUCH, BTN_STYLUS = 0x140, 0x14A, 0x14B
ABS_X, ABS_Y, ABS_PRESSURE, ABS_TILT_X, ABS_TILT_Y = 0x00, 0x01, 0x18, 0x1A, 0x1B
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2F, 0x35, 0x36, 0x39

HOVER, DOWN, MOVE, UP, GONE = range(5)
TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP = range(3)
FINGERS = 10
AXIS_MAX, PRESSURE_MAX = 32767, 8191
PEN_NAME, TOUCH_NAME = "cablescreen-pencil", "cablescreen-touch"


def _scale(value, maximum):
    return round(min(max(value, 0.0), 1.0) * maximum) if math.isfinite(value) else 0


class Injector:
    def __init__(self, pen, touch):
        self._pen, self._touch = pen, touch
        self._in_range = self._button = False
        self._fingers, self._tracking = set(), 0

    def handle(self, kind: int, payload: bytes) -> None:
        if kind == PEN and len(payload) == struct.calcsize(">Bfffff"):
            self._on_pen(*struct.unpack(">Bfffff", payload))
        elif kind == TOUCH and len(payload) == struct.calcsize(">BBff"):
            self._on_touch(*struct.unpack(">BBff", payload))
        elif kind == SQUEEZE and len(payload) == 1:
            self._press(payload[0] == 1)

    def release(self) -> None:
        """Nothing may stay held down when the cable is pulled."""
        for finger in list(self._fingers):
            self._on_touch(TOUCH_UP, finger, 0, 0)
        if self._button:
            self._press(False)
        if self._in_range:
            self._on_pen(GONE, 0, 0, 0, math.pi / 2, 0)

    def _on_pen(self, phase, x, y, pressure, altitude, azimuth):
        if phase > GONE:
            return
        write = self._pen.write
        down = phase in (DOWN, MOVE)
        self._in_range = phase != GONE
        if phase != GONE:
            write(EV_ABS, ABS_X, _scale(x, AXIS_MAX))
            write(EV_ABS, ABS_Y, _scale(y, AXIS_MAX))
            lean = 1 / math.tan(min(max(altitude, 0.02), math.pi / 2))
            write(EV_ABS, ABS_TILT_X, round(math.degrees(math.atan(math.cos(azimuth) * lean))))
            write(EV_ABS, ABS_TILT_Y, round(math.degrees(math.atan(math.sin(azimuth) * lean))))
        write(EV_KEY, BTN_TOOL_PEN, int(self._in_range))
        write(EV_KEY, BTN_TOUCH, int(down))
        write(EV_ABS, ABS_PRESSURE, _scale(pressure, PRESSURE_MAX) if down else 0)
        self._pen.syn()

    def _press(self, pressed):
        self._button = pressed
        self._pen.write(EV_KEY, BTN_STYLUS, int(pressed))
        self._pen.syn()

    def _on_touch(self, phase, finger, x, y):
        if finger >= FINGERS or (phase != TOUCH_DOWN and finger not in self._fingers):
            return
        write = self._touch.write
        write(EV_ABS, ABS_MT_SLOT, finger)
        if phase == TOUCH_UP:
            self._fingers.discard(finger)
            write(EV_ABS, ABS_MT_TRACKING_ID, -1)
        else:
            if phase == TOUCH_DOWN:
                self._fingers.add(finger)
                self._tracking = (self._tracking + 1) % 65536
                write(EV_ABS, ABS_MT_TRACKING_ID, self._tracking)
            write(EV_ABS, ABS_MT_POSITION_X, _scale(x, AXIS_MAX))
            write(EV_ABS, ABS_MT_POSITION_Y, _scale(y, AXIS_MAX))
            write(EV_ABS, ABS_X, _scale(x, AXIS_MAX))
            write(EV_ABS, ABS_Y, _scale(y, AXIS_MAX))
        write(EV_KEY, BTN_TOUCH, int(bool(self._fingers)))
        self._touch.syn()


def create() -> Injector:
    """The two virtual devices. Needs python-evdev and write access to /dev/uinput."""
    from evdev import AbsInfo, UInput  # only here: the display works without it

    def axis(minimum, maximum, resolution=0):
        return AbsInfo(0, minimum, maximum, 0, 0, resolution)

    # A resolution (units per mm) is required, or libinput rejects the tablet. About 11" wide.
    place = [(ABS_X, axis(0, AXIS_MAX, 140)), (ABS_Y, axis(0, AXIS_MAX, 200))]
    pen = UInput({EV_KEY: [BTN_TOOL_PEN, BTN_TOUCH, BTN_STYLUS],
                  EV_ABS: place + [(ABS_PRESSURE, axis(0, PRESSURE_MAX)),
                                   (ABS_TILT_X, axis(-90, 90, 57)), (ABS_TILT_Y, axis(-90, 90, 57))]},
                 name=PEN_NAME, input_props=[1])  # INPUT_PROP_DIRECT: a screen, not a pad
    touch = UInput({EV_KEY: [BTN_TOUCH],
                    EV_ABS: place + [(ABS_MT_SLOT, axis(0, FINGERS - 1)), (ABS_MT_TRACKING_ID, axis(0, 65535)),
                                     (ABS_MT_POSITION_X, axis(0, AXIS_MAX, 140)),
                                     (ABS_MT_POSITION_Y, axis(0, AXIS_MAX, 200))]},
                   name=TOUCH_NAME, input_props=[1])
    return Injector(pen, touch)
