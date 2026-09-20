import threading
import time
from types import SimpleNamespace
import numpy as np
from monitor.core import Detection, FramePacket
from monitor.worker import MonitorWorker


def test_worker_alarms_without_preview_and_minimize_does_not_rearm(monkeypatch):
    monkeypatch.setattr("monitor.worker.Detector", lambda *args: SimpleNamespace(
        detect=lambda frame: Detection(True, "intro", (0,0,3,3), .95, .95)))
    class FakeCapture:
        def __init__(self, target):
            self.sequence = 0; self.mode = "open"; self.stopped = False
        def status(self): return self.mode
        def get_frame_packet(self):
            self.sequence += 1
            return FramePacket(np.zeros((5,5,3),np.uint8), time.monotonic(), self.sequence)
        def stop(self): self.stopped = True
    capture = FakeCapture(None)
    worker = MonitorWorker(SimpleNamespace(hwnd=42),
        dict(preview=False, title_threshold=.78, content_threshold=.78), lambda _:capture)
    worker.start()
    def wait_for(predicate):
        until = time.monotonic()+3
        while not predicate() and time.monotonic()<until: time.sleep(.02)
        assert predicate()
    try:
        wait_for(lambda: worker.status().events == 1)
        assert worker.status().ringing and worker.previews.take() is None
        worker.mute_requested.set()
        wait_for(lambda: worker.status().muted)
        capture.mode = "minimized"
        wait_for(lambda: "最小化" in worker.status().text)
        capture.mode = "open"
        wait_for(lambda: "静音" in worker.status().text)
        assert worker.status().events == 1 and not worker.status().ringing
        capture.mode = "closed"
        wait_for(lambda: worker.status().ended)
    finally:
        worker.stop_requested.set(); worker.join(3)
    assert not worker.is_alive() and capture.stopped


def test_recording_failure_does_not_disable_alarm_or_repeat_same_event(monkeypatch,tmp_path):
    monkeypatch.setattr("monitor.worker.Detector",lambda *a:SimpleNamespace(
        detect=lambda frame:Detection(True,"intro",(0,0,3,3),.95,.95,True,True)))
    class Capture:
        mode="open"
        seq=0
        def status(self): return self.mode
        def get_frame_packet(self):
            self.seq+=1
            return FramePacket(np.zeros((48,64,3),np.uint8),time.monotonic(),self.seq)
        def stop(self): pass
    target=tmp_path/"occupied";target.write_text("not a directory")
    capture=Capture()
    worker=MonitorWorker(SimpleNamespace(hwnd=5),dict(preview=False,title_threshold=.78,
        content_threshold=.78,auto_record=True,recording_dir=str(target)),lambda _:capture)
    worker.start()
    try:
        deadline=time.monotonic()+3
        while not worker.recorder.snapshot().error and time.monotonic()<deadline: time.sleep(.02)
        assert worker.recorder.snapshot().error
        assert worker.status().ringing and worker.is_alive()
        thread=worker.recorder.thread
        worker.mute_requested.set()
        time.sleep(.25)
        capture.mode="minimized";time.sleep(.15)
        capture.mode="open";time.sleep(.25)
        assert worker.status().events==1 and worker.status().muted
        assert worker.recorder.thread is thread
        assert worker.previews.take() is None
    finally:
        worker.stop_requested.set();worker.join(3)
    assert not worker.is_alive()
