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


@pytest.mark.parametrize("env,expected", [
    ({"XDG_CURRENT_DESKTOP": "KDE"}, "portal"),
    ({"XDG_CURRENT_DESKTOP": "GNOME"}, "portal"),
    ({"XDG_CURRENT_DESKTOP": "Hyprland"}, "hyprland"),
    ({"XDG_CURRENT_DESKTOP": "KDE", "HYPRLAND_INSTANCE_SIGNATURE": "x"}, "hyprland"),
    ({}, "hyprland"),
])
def test_backend_follows_the_desktop(env, expected):
    assert app.backend("auto", env) == expected
    assert app.backend("portal", env) == "portal"


def test_portal_backend_streams_and_gives_the_screen_back(world, monkeypatch):
    log = []

    class Screen:
        def open(self):
            log.append("open")
            return "path=1", os.open(os.devnull, os.O_RDONLY)

        def close(self):
            log.append("close")

    def pump(sock, command, pass_fds):
        log.append(("pump", command[0], len(pass_fds)))
        raise KeyboardInterrupt

    monkeypatch.setattr(app.portal, "default_screen", Screen)
    monkeypatch.setattr(app.capture, "pump", pump)
    assert app.main(["--backend", "portal"]) == 0
    assert log == ["open", ("pump", "gst-launch-1.0", 1), "close"]
    assert not any(e[0] == "create" for e in world if isinstance(e, tuple))


def portal_world(monkeypatch, pump, open_error=None):
    log = []

    class Screen:
        def open(self):
            log.append("open")
            if open_error:
                raise open_error
            return "path=1", os.open(os.devnull, os.O_RDONLY)

        def close(self):
            log.append("close")

    monkeypatch.setattr(app.portal, "default_screen", Screen)
    monkeypatch.setattr(app.capture, "pump", pump)
    return log


def test_refused_screen_sharing_is_not_asked_again(world, monkeypatch, capsys):
    log = portal_world(monkeypatch, None, app.portal.Refused("Screen sharing was not allowed."))
    assert app.main(["--backend", "portal"]) == 0  # 0: the service must not restart and ask again
    assert log == ["open"]
    assert "not allowed" in capsys.readouterr().out


def test_ended_screen_sharing_starts_a_new_session(world, monkeypatch):
    failures = [RuntimeError("gst-launch-1.0 stopped:")]

    def pump(*_):
        if failures:
            raise failures.pop()
        raise KeyboardInterrupt

    log = portal_world(monkeypatch, pump)
    assert app.main(["--backend", "portal"]) == 0
    assert log == ["open", "close", "open", "close"]
