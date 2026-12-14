import os
import signal
import shutil
import subprocess

import pytest

from ipad_monitor import __main__ as app


def test_second_instance_touches_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    first = app.lock()
    assert first is not None

    def forbidden(*_, **__):
        raise AssertionError("the second instance must not touch the iPad or the monitor")

    monkeypatch.setattr(app.usbmux, "list_devices", forbidden)
    monkeypatch.setattr(app.hypr, "remove", forbidden)
    assert app.main([]) == 1
    assert "already running" in capsys.readouterr().out

    first.close()
    again = app.lock()
    assert again is not None
    again.close()


class Sock:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


@pytest.fixture
def world(monkeypatch, tmp_path):
    """Everything outside the program, replaced; `events` records what it did."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    events = []
    monkeypatch.setattr(app.usbmux, "list_devices", lambda: [(1, "U")])
    monkeypatch.setattr(app.usbmux, "is_trusted", lambda _: True)
    monkeypatch.setattr(app.usbmux, "connect", lambda *_: events.append("connect") or Sock())
    monkeypatch.setattr(app.hypr, "create", lambda *a: events.append(("create", a)) or "IPAD")
    monkeypatch.setattr(app.hypr, "remove", lambda: events.append("remove"))
    monkeypatch.setattr(app.hypr, "use_running_session", lambda: None, raising=False)
    monkeypatch.setattr(app.capture, "default_device", lambda: "/dev/dri/renderD128")
    monkeypatch.setattr(app.inject, "create", lambda: None, raising=False)
    waits = iter(range(50))

    def sleep(_):
        if next(waits, None) is None:
            raise AssertionError("the loop never got anywhere")

    monkeypatch.setattr(app.time, "sleep", sleep)
    monkeypatch.setattr(app.shutil, "which", lambda _: "/bin/x")
    old = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    yield events
    for number, handler in old.items():
        signal.signal(number, handler)


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_signal_removes_the_monitor_once(world, monkeypatch, number):
    monkeypatch.setattr(app.capture, "stream", lambda *_: os.kill(os.getpid(), number))
    assert app.main([]) == 0
    assert world.count("remove") == 1


def test_reconnects_and_sets_the_monitor_again(world, monkeypatch, capsys):
    failures = [ConnectionError(), RuntimeError("wf-recorder stopped"),
                subprocess.CalledProcessError(1, "hyprctl")]

    def stream(*_):
        if failures:
            raise failures.pop(0)
        raise KeyboardInterrupt

    monkeypatch.setattr(app.capture, "stream", stream)
    assert app.main([]) == 0
    assert world.count("connect") == 4
    assert sum(e[0] == "create" for e in world if isinstance(e, tuple)) == 4
    assert world.count("remove") == 1


def test_untrusted_ipad_is_not_connected_and_said_once(world, monkeypatch, capsys):
    answers = [False, False, False]

    def trusted(_):
        if answers:
            return answers.pop()
        raise KeyboardInterrupt

    monkeypatch.setattr(app.usbmux, "is_trusted", trusted)
    assert app.main([]) == 0
    assert world == []  # nothing created, so nothing to remove
    assert capsys.readouterr().out.count("Trust") == 1


def test_options_reach_the_monitor(world, monkeypatch):
    def stream(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(app.capture, "stream", stream)
    app.main(["--size", "1920x1080", "--fps", "30", "--scale", "1.5", "--position", "0x0"])
    assert world[1] == ("create", (1920, 1080, 30, 1.5, "0x0"))


def test_no_usable_gpu_is_explained(world, monkeypatch, capsys):
    monkeypatch.setattr(app.capture, "default_device", lambda: None)
    assert app.main([]) == 1
    assert "--device" in capsys.readouterr().out


def test_missing_program_is_named(world, monkeypatch, capsys):
    monkeypatch.setattr(app.shutil, "which", lambda name: None if name == "wf-recorder" else "/bin/x")
    assert app.main([]) == 1
    assert "wf-recorder" in capsys.readouterr().out


def test_monitor_goes_away_with_the_ipad_and_comes_back(world, monkeypatch):
    # Running in the background, an unplugged iPad must not leave windows on an invisible screen.
    plugged = [[(1, "U")], [], [], [(1, "U")]]

    def list_devices():
        if plugged:
            return plugged.pop(0)
        raise KeyboardInterrupt

    def stream(*_):
        raise ConnectionError

    monkeypatch.setattr(app.usbmux, "list_devices", list_devices)
    monkeypatch.setattr(app.capture, "stream", stream)
    assert app.main([]) == 0
    kinds = [e[0] if isinstance(e, tuple) else e for e in world]
    assert kinds == ["connect", "create", "remove", "connect", "create", "remove"]


def test_an_iphone_on_the_same_computer_is_skipped(world, monkeypatch):
    monkeypatch.setattr(app.usbmux, "list_devices", lambda: [(1, "PHONE"), (2, "PAD")])

    def connect(number, _):
        if number == 1:
            raise app.usbmux.MuxError("The Monitor app is not running.")
        world.append(f"connect {number}")
        return Sock()

    def stream(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(app.usbmux, "connect", connect)
    monkeypatch.setattr(app.capture, "stream", stream)
    assert app.main([]) == 0
    assert "connect 2" in world


def test_check_reports_every_requirement(world, monkeypatch, capsys):
    monkeypatch.setattr(app.hypr, "use_running_session", lambda: None)
    assert app.main(["--check"]) == 0
    out = capsys.readouterr().out
    for name in ("programs", "graphics", "Hyprland", "iPad", "trust", "app"):
        assert f"OK   {name}" in out
    assert not any(e[0] == "create" for e in world if isinstance(e, tuple))


def test_check_says_what_is_missing(world, monkeypatch, capsys):
    monkeypatch.setattr(app.usbmux, "list_devices", lambda: [])
    monkeypatch.setattr(app.capture, "default_device", lambda: None)
    assert app.main(["--check"]) == 1
    out = capsys.readouterr().out
    assert "FAIL graphics" in out and "FAIL iPad" in out


class Injector:
    def __init__(self, log):
        self.log = log

    def handle(self, *message):
        self.log.append(message)

    def release(self):
        self.log.append("release")


def test_input_is_wired_to_the_monitor_and_released(world, monkeypatch):
    log = []
    monkeypatch.setattr(app.inject, "create", lambda: Injector(log))
    monkeypatch.setattr(app.hypr, "map_input", lambda names: log.append(("map", tuple(names))))

    def stream(sock, output, fps, device, on_message=None):
        on_message(18, b"\x01")
        raise KeyboardInterrupt

    monkeypatch.setattr(app.capture, "stream", stream)
    assert app.main([]) == 0
    assert log == [("map", ("cablescreen-pencil", "cablescreen-touch")), (18, b"\x01"), "release"]


def test_without_evdev_it_is_still_a_monitor(world, monkeypatch, capsys):
    def missing():
        raise ImportError("No module named 'evdev'")

    def stream(sock, output, fps, device):
        raise KeyboardInterrupt

    monkeypatch.setattr(app.inject, "create", missing)
    monkeypatch.setattr(app.capture, "stream", stream)
    assert app.main([]) == 0
    assert "python3-evdev" in capsys.readouterr().out
