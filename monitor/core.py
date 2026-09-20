from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FramePacket:
    image: Any
    captured_at: float
    sequence: int


@dataclass(frozen=True)
class Detection:
    detected: bool = False
    phase: str = ""
    rect: tuple[int, int, int, int] | None = None
    title_score: float = 0.0
    content_score: float = 0.0
    title_checked: bool = False
    content_checked: bool = False

    @property
    def score(self):
        return min(self.title_score, self.content_score)


class LatestSlot:
    """Capacity-one mailbox, adapted from maple/src/visualization.py (MIT)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._value = None
        self.dropped = 0

    def publish(self, value):
        with self._lock:
            if self._value is not None:
                self.dropped += 1
            self._value = value

    def take(self):
        with self._lock:
            value, self._value = self._value, None
            return value


class AlarmState:
    """Detection episode and sound latch are deliberately independent."""

    def __init__(self, confirm_frames=2, clear_seconds=1.0, stale_seconds=0.75):
        self.confirm_frames = confirm_frames
        self.clear_seconds = clear_seconds
        self.stale_seconds = stale_seconds
        self.events = 0
        self.episode = False
        self.muted = False
        self.ringing = False
        self.hits = 0
        self.absent_since = None
        self.last_sequence = None
        self.last_captured_at = None

    def unavailable(self):
        self.hits = 0
        self.absent_since = None

    def acknowledge(self):
        self.ringing = False
        self.muted = self.episode

    def observe(self, result: Detection, packet: FramePacket, now: float):
        if now - packet.captured_at > self.stale_seconds or packet.captured_at > now:
            self.unavailable()
            return False
        if self.last_sequence is not None and packet.sequence <= self.last_sequence:
            return False
        if self.last_captured_at is not None:
            if packet.captured_at < self.last_captured_at:
                self.unavailable()
                return False
            if packet.captured_at - self.last_captured_at > self.stale_seconds:
                self.unavailable()
        self.last_sequence = packet.sequence
        self.last_captured_at = packet.captured_at
        if result.detected:
            self.absent_since = None
            self.hits += 1
            if not self.episode and self.hits >= self.confirm_frames:
                self.episode = True
                self.muted = False
                self.ringing = True
                self.events += 1
                return True
        else:
            self.hits = 0
            if self.episode:
                if self.absent_since is None:
                    self.absent_since = packet.captured_at
                elif packet.captured_at - self.absent_since >= self.clear_seconds:
                    self.episode = False
                    self.muted = False
                    self.absent_since = None
        return False
