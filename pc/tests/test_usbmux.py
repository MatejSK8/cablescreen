import plistlib
import socket
import struct
import threading

import pytest

from ipad_monitor import usbmux


class FakeMux:
    """A unix socket that answers one request like usbmuxd does."""

    def __init__(self, path, reply):
        self.path = str(path)
        self.reply = reply
        self.request = None
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(self.path)
        self.server.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        client, _ = self.server.accept()
        with client, client.makefile("rb") as stream:
            size, _, _, tag = struct.unpack("<IIII", stream.read(16))
            self.request = plistlib.loads(stream.read(size - 16))
            body = plistlib.dumps(self.reply)
            client.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, tag) + body)
            if self.reply.get("Number") == 0:
                client.sendall(stream.read(4))  # the tunnel is open: echo


def device(number, udid, kind):
    return {"DeviceID": number, "Properties": {"SerialNumber": udid, "ConnectionType": kind}}


def test_list_devices_keeps_only_usb(tmp_path):
    fake = FakeMux(tmp_path / "mux", {"DeviceList": [
        device(7, "UDID1", "USB"), device(8, "UDID2", "Network")]})
    assert usbmux.list_devices(fake.path) == [(7, "UDID1")]


def test_connect_opens_a_tunnel(tmp_path):
    fake = FakeMux(tmp_path / "mux", {"MessageType": "Result", "Number": 0})
    with usbmux.connect(7, 47321, fake.path) as sock:
        sock.sendall(b"ping")
        assert sock.recv(4) == b"ping"
    assert fake.request["PortNumber"] == socket.htons(47321)
    assert fake.request["DeviceID"] == 7


def test_refused_port_names_the_app(tmp_path):
    fake = FakeMux(tmp_path / "mux", {"MessageType": "Result", "Number": 3})
    with pytest.raises(usbmux.MuxError, match="Monitor app"):
        usbmux.connect(7, 47321, fake.path)


def test_no_usbmuxd_asks_for_the_cable(tmp_path):
    with pytest.raises(usbmux.MuxError, match="Connect it"):
        usbmux.list_devices(str(tmp_path / "missing"))


@pytest.mark.parametrize("code,trusted", [(0, True), (1, False)])
def test_is_trusted_follows_idevicepair(monkeypatch, code, trusted):
    seen = []

    def run(command, **_):
        seen.append(command)
        return type("Done", (), {"returncode": code})

    monkeypatch.setattr(usbmux.subprocess, "run", run)
    assert usbmux.is_trusted("UDID1") is trusted
    assert seen == [["idevicepair", "-u", "UDID1", "validate"]]
