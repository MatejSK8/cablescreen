"""A short queue between the recorder and the cable. Late frames are dropped, not delayed."""
import threading
from collections import deque


class FrameQueue:
    def __init__(self, limit: int = 3):
        self._frames = deque()
        self._limit = limit
        self._ready = threading.Condition()
        self._broken = False  # a frame was dropped, so deltas are useless until a keyframe
        self._closed = False
        self.dropped = 0

    def push(self, frame: bytes, keyframe: bool) -> None:
        with self._ready:
            if keyframe:
                self.dropped += len(self._frames)
                self._frames.clear()
                self._broken = False
            elif self._broken or len(self._frames) >= self._limit:
                self._broken = True
                self.dropped += 1
                return
            self._frames.append(frame)
            self._ready.notify()

    def pop(self, timeout: float | None = None) -> bytes | None:
        with self._ready:
            self._ready.wait_for(lambda: self._frames or self._closed, timeout)
            return self._frames.popleft() if self._frames else None

    def close(self) -> None:
        with self._ready:
            self._closed = True
            self._ready.notify_all()
