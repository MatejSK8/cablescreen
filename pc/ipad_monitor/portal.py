"""Virtual monitor through the ScreenCast portal (KDE Plasma, GNOME). EXPERIMENTAL."""
import os
from pathlib import Path

VIRTUAL, EMBEDDED, UNTIL_REVOKED = 4, 2, 2


class Refused(Exception):
    """A person said no to the dialog; asking again would nag them every second."""


class Screen:
    """One portal session: it owns the virtual monitor, which lives as long as the session does."""

    def __init__(self, bus, token: Path):
        self._bus, self._token = bus, token
        self._session = self._target = None

    def open(self) -> tuple[str, int]:
        """Return the pipewiresrc target and a fresh PipeWire connection (one per recorder)."""
        if self._target is None:
            try:
                self._start()
            except BaseException:
                self.close()
                raise
        return self._target, self._bus.open_remote(self._session)

    def _start(self):
        self._session = self._bus.request("CreateSession", None, {})["session_handle"]
        options = {"types": ("u", VIRTUAL), "multiple": ("b", False),
                   "cursor_mode": ("u", EMBEDDED), "persist_mode": ("u", UNTIL_REVOKED)}
        if self._token.exists():
            options["restore_token"] = ("s", self._token.read_text())
        self._bus.request("SelectSources", self._session, options)
        result = self._bus.request("Start", self._session, {})
        if result.get("restore_token"):  # single use: keep the newest one
            self._token.parent.mkdir(parents=True, exist_ok=True)
            self._token.write_text(result["restore_token"])
        node, properties = result["streams"][0]
        serial = properties.get("pipewire-serial")
        self._target = f"target-object={serial}" if serial is not None else f"path={node}"

    def close(self):
        if self._session:
            self._bus.close(self._session)
        self._session = self._target = None


def command(fd: int, target: str, fps: int) -> list[str]:
    # keepalive-time: a still screen must keep sending, or the app takes the link for dead.
    pipeline = (f"pipewiresrc fd={fd} {target} do-timestamp=true keepalive-time={1000 // fps} "
                "! vapostproc ! video/x-raw(memory:VAMemory),format=NV12 "
                f"! vah264enc aud=true b-frames=0 ref-frames=1 key-int-max={fps} target-usage=7 "
                "! video/x-h264,stream-format=byte-stream,alignment=au ! fdsink fd=1 sync=false")
    return ["gst-launch-1.0", "-q", *pipeline.split()]


class DBus:
    """The real portal, through PyGObject (imported only here: Hyprland users do not need it)."""

    NAME, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"

    def __init__(self):
        try:
            from gi.repository import Gio, GLib
        except ImportError as error:
            raise RuntimeError("Install PyGObject (python3-gobject) for KDE or GNOME.") from error
        self._gio, self._glib = Gio, GLib
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._count = 0

    def request(self, method, session, options):
        """Call a ScreenCast method and wait for the Response signal of its request."""
        Gio, GLib = self._gio, self._glib
        self._count += 1
        token = f"cablescreen{os.getpid()}_{self._count}"
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        values = {key: GLib.Variant(*value) for key, value in options.items()}
        values["handle_token"] = GLib.Variant("s", token)
        if method == "CreateSession":
            values["session_handle_token"] = GLib.Variant("s", token)
            arguments = GLib.Variant("(a{sv})", (values,))
        elif method == "Start":
            arguments = GLib.Variant("(osa{sv})", (session, "", values))
        else:
            arguments = GLib.Variant("(oa{sv})", (session, values))
        loop, answer = GLib.MainLoop(), []

        def response(*signal):
            answer.append(signal[5].unpack())
            loop.quit()

        subscription = self._bus.signal_subscribe(
            self.NAME, "org.freedesktop.portal.Request", "Response",
            f"{self.PATH}/request/{sender}/{token}", None, Gio.DBusSignalFlags.NONE, response)
        timeout = GLib.timeout_add_seconds(120, loop.quit)  # a person may have to click Allow
        try:
            self._bus.call_sync(self.NAME, self.PATH, "org.freedesktop.portal.ScreenCast", method,
                                arguments, None, Gio.DBusCallFlags.NONE, -1, None)
            loop.run()
        except GLib.Error as error:
            raise RuntimeError(f"ScreenCast portal: {error.message}") from error
        finally:
            self._bus.signal_unsubscribe(subscription)
            if answer:
                GLib.source_remove(timeout)
        if not answer or answer[0][0] != 0:
            raise Refused("Screen sharing was not allowed.")
        return answer[0][1]

    def open_remote(self, session):
        Gio, GLib = self._gio, self._glib
        try:
            reply, fds = self._bus.call_with_unix_fd_list_sync(
                self.NAME, self.PATH, "org.freedesktop.portal.ScreenCast", "OpenPipeWireRemote",
                GLib.Variant("(oa{sv})", (session, {})), None, Gio.DBusCallFlags.NONE, -1, None, None)
        except GLib.Error as error:
            raise RuntimeError(f"ScreenCast portal: {error.message}") from error
        return fds.get(reply.unpack()[0])

    def close(self, session):
        try:
            self._bus.call_sync(self.NAME, session, "org.freedesktop.portal.Session", "Close",
                                None, None, self._gio.DBusCallFlags.NONE, -1, None)
        except self._glib.Error:
            pass  # already gone


def default_screen() -> Screen:
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return Screen(DBus(), state / "cablescreen" / "restore-token")
