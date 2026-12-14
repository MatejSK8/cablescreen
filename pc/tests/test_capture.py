import socket

import pytest

from ipad_monitor import capture


def test_command_keeps_frames_coming_and_marks_them():
    command = capture.command("IPAD", 60, "/dev/dri/x")
    assert command[0] == "wf-recorder"
    assert "-D" in command and "aud=1" in command and "g=60" in command
    assert "-r" not in command  # its fps filter holds frames back


def test_recorder_output_reaches_the_socket(monkeypatch):
    frame = r"\000\000\000\001\011\360\000\000\001\145KEY"
    monkeypatch.setattr(capture, "command", lambda *_: [
        "sh", "-c", f"printf '{frame}{frame}'; sleep 0.3"])
    ours, theirs = socket.socketpair()
    with ours, theirs:
        with pytest.raises(RuntimeError):
            capture.stream(ours, "IPAD", 60, "dev")
        expected = b"\0\0\0\1\x09\xf0\0\0\1\x65KEY"
        assert theirs.recv(100) == b"\x01\x00\x00\x00\x0d" + expected


def test_dead_recorder_reports_its_stderr(monkeypatch):
    monkeypatch.setattr(capture, "command", lambda *_: ["sh", "-c", "echo boom >&2; exit 1"])
    ours, theirs = socket.socketpair()
    with ours, theirs, pytest.raises(RuntimeError, match="boom"):
        capture.stream(ours, "IPAD", 60, "dev")


def test_command_passes_the_real_render_node(tmp_path):
    # Through a by-path symlink wf-recorder thinks it is another GPU and copies frames via the CPU.
    node = tmp_path / "renderD128"
    node.touch()
    link = tmp_path / "pci-render"
    link.symlink_to(node)
    command = capture.command("IPAD", 60, str(link))
    assert command[command.index("-d") + 1] == str(node)


@pytest.mark.parametrize("drivers,expected", [
    ({"renderD128": "nvidia", "renderD129": "amdgpu"}, "renderD129"),
    ({"renderD128": "nvidia", "renderD129": "i915"}, "renderD129"),
    ({"renderD128": "nvidia"}, None),
])
def test_default_device_picks_a_vaapi_gpu(tmp_path, drivers, expected):
    sys, dev = tmp_path / "sys", tmp_path / "dev"
    dev.mkdir()
    for node, driver in drivers.items():
        (dev / node).touch()
        (sys / node / "device").mkdir(parents=True)
        (sys / node / "device" / "driver").symlink_to(tmp_path / "drivers" / driver)
    found = capture.default_device(str(sys), str(dev))
    assert found == (str(dev / expected) if expected else None)


@pytest.mark.parametrize("terminal", [True, False])
def test_statistics_are_printed_only_in_a_terminal(monkeypatch, capsys, terminal):
    frame = r"\000\000\000\001\011\360\000\000\001\145KEY"
    monkeypatch.setattr(capture, "command", lambda *_: [
        "sh", "-c", f"printf '{frame}{frame}'; sleep 0.2"])
    clock = iter(range(0, 1000, 2))
    monkeypatch.setattr(capture.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(capture.sys.stdout, "isatty", lambda: terminal, raising=False)
    ours, theirs = socket.socketpair()
    with ours, theirs, pytest.raises(RuntimeError):
        capture.stream(ours, "IPAD", 60, "dev")
    assert ("sent" in capsys.readouterr().out) is terminal
