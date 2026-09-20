import threading
from types import SimpleNamespace
import numpy as np
from monitor.capture import WindowCapture


def bare_capture():
    capture = WindowCapture.__new__(WindowCapture)
    capture._lock = threading.Lock()
    capture._packet = None; capture._closed = False
    capture._sequence = 0; capture._last_accepted = -float("inf")
    capture._control = None
    return capture


def test_callback_owns_bgr_pixels_and_does_not_mutate_previous_packet(monkeypatch):
    now = [10.]
    monkeypatch.setattr("monitor.capture.time.monotonic", lambda: now[0])
    capture = bare_capture()
    source = np.full((5,7,3), 30, np.uint8)
    capture.on_frame_arrived(SimpleNamespace(frame_buffer=source), None)
    first = capture.get_frame_packet()
    source[:] = 99
    now[0] += .1
    capture.on_frame_arrived(SimpleNamespace(frame_buffer=source), None)
    assert np.all(first.image == 30)
    assert np.all(capture.get_frame_packet().image == 99)
    assert first.sequence == 1


def test_stale_and_closed_capture_returns_none(monkeypatch):
    now = [1.]
    monkeypatch.setattr("monitor.capture.time.monotonic", lambda: now[0])
    capture = bare_capture()
    capture.on_frame_arrived(SimpleNamespace(frame_buffer=np.ones((3,4,4),np.uint8)),None)
    assert capture.get_frame_packet().image.shape == (3,4,3)
    now[0] = 1.76
    assert capture.get_frame_packet() is None
    capture.on_closed()
    assert capture._packet is None


def test_stopped_capture_rejects_late_callback():
    capture = bare_capture()
    capture.stop()
    capture.on_frame_arrived(SimpleNamespace(frame_buffer=np.ones((3,4,3),np.uint8)),None)
    assert capture.get_frame_packet() is None
