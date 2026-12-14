"""Talk to usbmuxd, which forwards TCP connections to an iPad over the cable."""
import plistlib
import socket
import struct
import subprocess

SOCKET = "/var/run/usbmuxd"
NO_DEVICE = "No iPad found. Connect it with a cable and unlock it."


class MuxError(Exception):
    pass


def _exact(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise MuxError("usbmuxd closed the connection.")
        data += chunk
    return data


def _request(path, message):
    """Send one plist request; return the open socket and the reply."""
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.settimeout(5)
        sock.connect(path)
        body = plistlib.dumps({**message, "ClientVersionString": "ipad-monitor", "ProgName": "ipad-monitor"})
        sock.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, 1) + body)
        size = struct.unpack("<IIII", _exact(sock, 16))[0]
        return sock, plistlib.loads(_exact(sock, size - 16))
    except OSError as error:
        sock.close()
        # usbmuxd only runs while a device is plugged in.
        raise MuxError(NO_DEVICE) from error
    except BaseException:
        sock.close()
        raise


def list_devices(path: str = SOCKET) -> list[tuple[int, str]]:
    sock, reply = _request(path, {"MessageType": "ListDevices"})
    sock.close()
    return [(d["DeviceID"], d["Properties"]["SerialNumber"])
            for d in reply.get("DeviceList", [])
            if d["Properties"].get("ConnectionType") == "USB"]


def connect(device_id: int, port: int, path: str = SOCKET) -> socket.socket:
    sock, reply = _request(path, {"MessageType": "Connect", "DeviceID": device_id,
                                  "PortNumber": socket.htons(port)})
    if reply.get("Number") != 0:
        sock.close()
        if reply.get("Number") == 3:
            raise MuxError("The Monitor app is not running on the iPad. Open it.")
        raise MuxError(NO_DEVICE)
    sock.settimeout(None)
    return sock


def is_trusted(udid: str) -> bool:
    """usbmuxd forwards ports without pairing, so ask for the trust explicitly."""
    return subprocess.run(["idevicepair", "-u", udid, "validate"], capture_output=True).returncode == 0
