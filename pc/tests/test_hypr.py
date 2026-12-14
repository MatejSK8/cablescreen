import json

import pytest

from ipad_monitor import hypr


def fake(monitors, reply="ok"):
    calls = []

    def run(command, **_):
        calls.append(command)
        geometry = {"x": 0, "y": 0, "width": 1920, "height": 1200, "scale": 1.0}
        out = json.dumps([{"name": n, **geometry} for n in monitors]) if "monitors" in command else reply
        return type("Done", (), {"stdout": out, "returncode": 0})

    return calls, run


def test_create_adds_output_and_sets_mode():
    calls, run = fake(["eDP-1"])
    assert hypr.create(2360, 1640, 60, 2, "auto-right", run=run) == "IPAD"
    assert ["hyprctl", "output", "create", "headless", "IPAD"] in calls
    rule = calls[-1]
    assert rule[:2] == ["hyprctl", "eval"]
    for part in ('output="IPAD"', 'mode="2360x1640@60"', 'position="1920x0"', "scale=2"):
        assert part in rule[2]


def test_create_takes_over_a_leftover_output():
    calls, run = fake(["eDP-1", "IPAD"])
    hypr.create(2360, 1640, 60, 2, "auto-right", run=run)
    assert not any("create" in c for c in calls)


def test_rejected_rule_is_an_error():
    _, run = fake(["IPAD"], reply="error: bad mode")
    with pytest.raises(RuntimeError, match="bad mode"):
        hypr.create(1, 1, 60, 2, "auto-right", run=run)


def test_remove():
    calls, run = fake([])
    hypr.remove(run=run)
    assert calls == [["hyprctl", "output", "remove", "IPAD"]]


def test_auto_right_puts_the_monitor_beside_the_laptop_screen():
    # Hyprland's own auto-right uses y=0, which the pointer cannot reach from a lower screen.
    calls = []
    monitors = [
        {"name": "HDMI-A-1", "x": 3284, "y": 80, "width": 2560, "height": 1440, "scale": 1.0},
        {"name": "eDP-1", "x": 3593, "y": 1520, "width": 1920, "height": 1200, "scale": 1.0},
    ]

    def run(command, **_):
        calls.append(command)
        out = json.dumps(monitors) if "monitors" in command else "ok"
        return type("Done", (), {"stdout": out, "returncode": 0})

    hypr.create(2360, 1640, 60, 2, "auto-right", run=run)
    assert 'position="5513x1520"' in calls[-1][2]


def test_old_style_config_uses_keyword():
    calls = []

    def run(command, **_):
        calls.append(command)
        out = "[]" if "monitors" in command else ("unknown request" if "eval" in command else "ok")
        return type("Done", (), {"stdout": out, "returncode": 0})

    hypr.create(1920, 1080, 60, 1.5, "0x0", run=run)
    assert calls[-1] == ["hyprctl", "keyword", "monitor", "IPAD,1920x1080@60,0x0,1.5"]


def test_session_is_taken_from_the_running_hyprland():
    # A service started at login may have no or an old instance signature.
    def run(command, **_):
        assert command == ["hyprctl", "instances", "-j"]
        out = json.dumps([{"instance": "old", "time": 1, "wl_socket": "wayland-0"},
                          {"instance": "new", "time": 2, "wl_socket": "wayland-1"}])
        return type("Done", (), {"stdout": out, "returncode": 0})

    env = {"HYPRLAND_INSTANCE_SIGNATURE": "stale"}
    hypr.use_running_session(env, run=run)
    assert env == {"HYPRLAND_INSTANCE_SIGNATURE": "new", "WAYLAND_DISPLAY": "wayland-1"}


def test_no_hyprland_is_an_error():
    def run(command, **_):
        return type("Done", (), {"stdout": "[]", "returncode": 0})

    with pytest.raises(RuntimeError, match="Hyprland is not running"):
        hypr.use_running_session({}, run=run)


@pytest.mark.parametrize("external,expected", [
    ({"x": 1920, "y": 0, "width": 2560, "height": 1440, "scale": 1.0, "transform": 0}, "4480x0"),
    ({"x": 1920, "y": 0, "width": 2560, "height": 1440, "scale": 1.0, "transform": 1}, "3360x0"),
])
def test_auto_right_goes_past_a_screen_beside_the_laptop(external, expected):
    laptop = {"name": "eDP-1", "x": 0, "y": 0, "width": 1920, "height": 1200, "scale": 1.0}
    assert hypr._right_of_laptop([laptop, {"name": "DP-1", **external},
                                  {**laptop, "name": "IPAD", "x": 9000}]) == expected


def test_failing_hyprctl_says_why():
    def run(command, **_):
        raise hypr.subprocess.CalledProcessError(1, command, output="", stderr="no socket")

    with pytest.raises(RuntimeError, match="no socket"):
        hypr.create(1, 1, 60, 1, "0x0", run=run)


def test_pencil_and_touch_are_bound_to_the_virtual_monitor():
    calls, run = fake(["IPAD"])
    hypr.map_input(["cablescreen-pencil", "cablescreen-touch"], run=run)
    assert [c[1] for c in calls] == ["eval", "eval"]
    assert 'name="cablescreen-pencil"' in calls[0][2] and 'output="IPAD"' in calls[0][2]
