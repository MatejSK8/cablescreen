"""Turn a USB connected iPad into a second monitor: `python3 -m ipad_monitor`."""
import argparse
import fcntl
import os
import shutil
import signal
import subprocess
import time

from . import capture, hypr, inject, usbmux

PORT = 47321
PROGRAMS = ("hyprctl", "wf-recorder", "idevicepair")
UNTRUSTED = "The iPad does not trust this computer. Unlock it and tap Trust."


def lock():
    """A second copy would be refused by the app and then remove the first one's monitor."""
    handle = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ipad-monitor.lock"), "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _size(text):
    width, height = text.lower().split("x")
    return int(width), int(height)


def _options(argv):
    parser = argparse.ArgumentParser(prog="ipad_monitor", description="Use an iPad as a second monitor over USB.")
    parser.add_argument("--size", type=_size, default=(2360, 1640), help="resolution, e.g. 2360x1640")
    parser.add_argument("--fps", type=int, default=60, help="refresh rate")
    parser.add_argument("--scale", type=float, default=2, help="monitor scale")
    parser.add_argument("--position", default="auto-right", help="position, e.g. auto-right or 0x0")
    parser.add_argument("--device", help="VAAPI render node, e.g. /dev/dri/renderD128")
    parser.add_argument("--check", action="store_true", help="report what is ready and what is missing, then exit")
    return parser.parse_args(argv)


def check(options) -> int:
    """One line per requirement, for people and for AI agents. Changes nothing."""
    ok = True

    def report(name, good, detail):
        nonlocal ok
        ok = ok and good
        print(f"{'OK  ' if good else 'FAIL'} {name}: {detail}")

    missing = [p for p in PROGRAMS if not shutil.which(p)]
    report("programs", not missing, "missing " + ", ".join(missing) if missing else ", ".join(PROGRAMS))
    device = options.device or capture.default_device()
    report("graphics", bool(device), device or "no AMD or Intel render node, try --device")
    try:
        hypr.use_running_session()
        report("Hyprland", True, "running")
    except (OSError, RuntimeError) as error:
        report("Hyprland", False, str(error))
    try:
        devices = usbmux.list_devices()
    except usbmux.MuxError:
        devices = []
    report("iPad", bool(devices), f"{len(devices)} Apple device(s) on USB" if devices else usbmux.NO_DEVICE)
    trusted = "idevicepair" not in missing and any(usbmux.is_trusted(udid) for _, udid in devices)
    report("trust", trusted, "paired" if trusted else "run `idevicepair pair` and tap Trust on the iPad")
    try:
        with _open_ipad():
            report("app", True, "the Monitor app is listening")
    except (OSError, usbmux.MuxError) as error:
        report("app", False, str(error))
    return 0 if ok else 1


def _stop(*_):
    raise KeyboardInterrupt


def _open_ipad():
    """The first USB device that trusts us and runs the app; an iPhone may be plugged in too."""
    failure = usbmux.MuxError(usbmux.NO_DEVICE)
    for number, udid in usbmux.list_devices():
        if not usbmux.is_trusted(udid):
            failure = usbmux.MuxError(UNTRUSTED)
            continue
        try:
            return usbmux.connect(number, PORT)
        except usbmux.MuxError as error:
            failure = error
    raise failure


def main(argv: list[str] | None = None) -> int:
    options = _options(argv)
    if options.check:
        return check(options)
    held = lock()
    if held is None:
        print("ipad-monitor is already running.")
        return 1
    with held:
        missing = [p for p in PROGRAMS if not shutil.which(p)]
        if missing:
            print("Missing programs: " + ", ".join(missing) + ". See the README.")
            return 1
        device = options.device or capture.default_device()
        if not device:
            print("No VAAPI graphics card (AMD or Intel) found. Try --device.")
            return 1
        return run(options, device)


def _injector():
    try:
        return inject.create()
    except (ImportError, OSError) as error:
        print(f"Touch and Pencil are off ({error}). Install python3-evdev and allow /dev/uinput.", flush=True)
        return None


def run(options, device) -> int:
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, _stop)
    created, said = False, None
    pencil = _injector()  # once: the devices live as long as the program
    scale = int(options.scale) if options.scale == int(options.scale) else options.scale
    try:
        while True:
            try:
                with _open_ipad() as sock:
                    # On every connection: a Hyprland reload forgets the rule.
                    hypr.use_running_session()
                    created = True
                    output = hypr.create(*options.size, options.fps, scale, options.position)
                    print("Connected. Press Ctrl+C to stop.", flush=True)
                    said = None
                    if pencil:
                        hypr.map_input([inject.PEN_NAME, inject.TOUCH_NAME])
                    try:
                        back = {"on_message": pencil.handle} if pencil else {}
                        capture.stream(sock, output, options.fps, device, **back)
                    finally:
                        if pencil:
                            pencil.release()
            except (usbmux.MuxError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
                message = str(error) if isinstance(error, (usbmux.MuxError, RuntimeError)) \
                    else "Connection lost, reconnecting."
                # The iPad is gone or the app is closed: give the windows back.
                if created and isinstance(error, usbmux.MuxError):
                    hypr.remove()
                    created = False
                if message != said:
                    print(message, flush=True)
                    said = message
                time.sleep(1)
    except KeyboardInterrupt:
        return 0
    finally:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)  # do not interrupt the clean up
        if created:
            try:
                hypr.remove()
            except (OSError, subprocess.CalledProcessError):
                print("Could not remove the virtual monitor: hyprctl output remove IPAD")


if __name__ == "__main__":
    raise SystemExit(main())
