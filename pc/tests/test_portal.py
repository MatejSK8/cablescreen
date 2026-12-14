import pytest

from ipad_monitor import portal


class FakeBus:
    """Plays the desktop's side of the ScreenCast portal."""

    def __init__(self, refuse=None, props=None):
        self.calls, self.closed, self.refuse = [], [], refuse
        self.props = {"pipewire-serial": 900} if props is None else props

    def request(self, method, session, options):
        self.calls.append((method, session, options))
        if method == self.refuse:
            raise portal.Refused("Screen sharing was not allowed.")
        if method == "CreateSession":
            return {"session_handle": "/session/1"}
        if method == "Start":
            return {"streams": [(42, self.props)], "restore_token": "new-token"}
        return {}

    def open_remote(self, session):
        return 17

    def close(self, session):
        self.closed.append(session)


def test_asks_for_a_virtual_monitor_and_remembers_the_permission(tmp_path):
    token = tmp_path / "state" / "token"
    bus = FakeBus()
    screen = portal.Screen(bus, token)
    assert screen.open() == ("target-object=900", 17)
    select = bus.calls[1]
    assert select[0] == "SelectSources"
    assert select[2]["types"] == ("u", 4)          # VIRTUAL
    assert select[2]["cursor_mode"] == ("u", 2)    # the pointer is in the picture
    assert select[2]["persist_mode"] == ("u", 2)
    assert "restore_token" not in select[2]
    assert token.read_text() == "new-token"

    again = FakeBus()
    portal.Screen(again, token).open()
    assert again.calls[1][2]["restore_token"] == ("s", "new-token")


def test_one_session_serves_reconnects_until_closed(tmp_path):
    bus = FakeBus(props={})
    screen = portal.Screen(bus, tmp_path / "token")
    assert screen.open() == ("path=42", 17)   # older portals give only the node id
    screen.open()
    assert [c[0] for c in bus.calls] == ["CreateSession", "SelectSources", "Start"]
    screen.close()
    screen.close()
    assert bus.closed == ["/session/1"]


def test_refusal_closes_the_session(tmp_path):
    bus = FakeBus(refuse="Start")
    screen = portal.Screen(bus, tmp_path / "token")
    with pytest.raises(portal.Refused, match="not allowed"):
        screen.open()
    assert bus.closed == ["/session/1"]


def test_pipeline_keeps_sending_and_marks_frames():
    command = " ".join(portal.command(17, "target-object=900", 60))
    assert command.startswith("gst-launch-1.0 -q pipewiresrc fd=17 target-object=900 ")
    for part in ("keepalive-time=", "vah264enc", "aud=true", "b-frames=0", "key-int-max=60",
                 "stream-format=byte-stream", "fdsink fd=1"):
        assert part in command
