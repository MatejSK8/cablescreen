"""Record one output with wf-recorder and push its frames down the socket."""
import glob
import os
import subprocess
import sys
import tempfile
import threading
import time

from .h264 import Splitter, is_keyframe
from .protocol import VIDEO, pack
from .queue import FrameQueue


def command(output: str, fps: int, device: str) -> list[str]:
    return ["wf-recorder", "-y", "-o", output, "-D", "-c", "h264_vaapi",
            "-d", os.path.realpath(device), "-b", "0", "-p", "aud=1", "-p", f"g={fps}", "-p", "async_depth=1",
            "-m", "h264", "-f", "/dev/stdout"]


def default_device(drm: str = "/sys/class/drm", dev: str = "/dev/dri") -> str | None:
    """A render node that can encode H.264 through VAAPI: AMD first, then Intel."""
    found = {}
    for node in sorted(glob.glob(os.path.join(dev, "renderD*"))):
        driver = os.path.realpath(os.path.join(drm, os.path.basename(node), "device", "driver"))
        found.setdefault(os.path.basename(driver), node)
    return found.get("amdgpu") or found.get("i915") or found.get("xe")


def _read(pipe, queue):
    splitter = Splitter()
    while data := pipe.read1(1 << 16):
        for frame in splitter.feed(data):
            queue.push(frame, is_keyframe(frame))
    queue.close()


def stream(sock, output: str, fps: int, device: str) -> None:
    pump(sock, command(output, fps, device))


def pump(sock, recorder_command: list[str], pass_fds: tuple[int, ...] = ()) -> None:
    """Runs until the socket fails (OSError) or the recorder ends (RuntimeError)."""
    queue = FrameQueue()
    with tempfile.TemporaryFile() as errors:
        recorder = subprocess.Popen(recorder_command, pass_fds=pass_fds, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=errors)
        reader = threading.Thread(target=_read, args=(recorder.stdout, queue), daemon=True)
        reader.start()
        try:
            sock.settimeout(5)
            sent, reported, dropped = 0, time.monotonic(), 0
            while (frame := queue.pop()) is not None:
                sock.sendall(pack(VIDEO, frame))
                sent += 1
                if sys.stdout.isatty() and time.monotonic() - reported >= 1:
                    print(f"sent {sent}/s, dropped {queue.dropped - dropped}/s", flush=True)
                    sent, reported, dropped = 0, time.monotonic(), queue.dropped
            errors.seek(0)
            raise RuntimeError(f"{recorder_command[0]} stopped:\n" + errors.read().decode(errors="replace")[-2000:])
        finally:
            recorder.kill()
            recorder.wait()
            reader.join()
            recorder.stdout.close()
