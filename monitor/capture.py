"""Windows capture, adapted from maple GameWindowCapturor (MIT).

Only window enumeration and pixels are used. No game input or process memory.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import threading
import time
import cv2
import win32gui
import win32process

from .core import FramePacket


@dataclass(frozen=True)
class WindowTarget:
    hwnd: int
    title: str
    pid: int


def list_windows():
    result = []
    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not title or pid == os.getpid():
            return
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right-left >= 160 and bottom-top >= 100:
            result.append(WindowTarget(hwnd, title, pid))
    win32gui.EnumWindows(visit, None)
    return sorted(result, key=lambda target: target.title.casefold())


class WindowCapture:
    def __init__(self, target: WindowTarget):
        from windows_capture import WindowsCapture
        self.target = target
        self._lock = threading.Lock()
        self._packet = None
        self._closed = False
        self._sequence = 0
        self._last_accepted = -float("inf")
        self._control = None
        self._capture = WindowsCapture(window_hwnd=target.hwnd, cursor_capture=False)
        self._capture.event(self.on_frame_arrived)
        self._capture.event(self.on_closed)
        self._control = self._capture.start_free_threaded()

    def on_frame_arrived(self, frame, capture_control):
        now = time.monotonic()
        if now-self._last_accepted < 1/15:
            return
        source = frame.frame_buffer
        if source.ndim != 3 or source.shape[2] not in (3,4):
            return
        # Own pixels before returning from the native callback.
        owned = cv2.cvtColor(source, cv2.COLOR_BGRA2BGR) if source.shape[2] == 4 else source.copy()
        with self._lock:
            if self._closed:
                return
            self._sequence += 1
            self._packet = FramePacket(owned, now, self._sequence)
            self._last_accepted = now

    def on_closed(self):
        with self._lock:
            self._closed = True
            self._packet = None

    def status(self):
        if not win32gui.IsWindow(self.target.hwnd):
            return "closed"
        try:
            if win32process.GetWindowThreadProcessId(self.target.hwnd)[1] != self.target.pid:
                return "closed"
            if win32gui.IsIconic(self.target.hwnd):
                return "minimized"
        except Exception:
            return "closed"
        with self._lock:
            return "closed" if self._closed else "open"

    def get_frame_packet(self):
        with self._lock:
            if self._closed or self._packet is None:
                return None
            if time.monotonic()-self._packet.captured_at > .75:
                return None
            # Immutable packet: producer replaces, never mutates owned pixels.
            return self._packet

    def stop(self):
        self.on_closed()
        if self._control is not None:
            self._control.stop()
            self._control = None
