import time
from types import SimpleNamespace
import cv2
import numpy as np
import pytest
from monitor.core import FramePacket
from monitor.recording import Recorder, check_directory, fit_frame, probe_codec


def packet(sequence=1, at=None, size=(48,64)):
    return FramePacket(np.full((*size,3),100,np.uint8), time.monotonic() if at is None else at, sequence)


def wait_end(recorder):
    recorder.thread.join(5)
    assert not recorder.thread.is_alive()
    return recorder.snapshot()


def test_codec_roundtrip_and_probe_cleanup(tmp_path):
    assert probe_codec(tmp_path)[0] in ("mp4v", "MJPG")
    assert list(tmp_path.iterdir()) == []


def test_complete_clip_association_and_resize(tmp_path, monkeypatch):
    events=[]
    monkeypatch.setattr("monitor.recording.event", lambda name, **kw: events.append((name,kw)))
    recorder=Recorder(tmp_path,"session",duration=.6)
    recorder.trigger(packet(),1)
    recorder.trigger(packet(),2)
    until=time.monotonic()+.8
    seq=2
    while time.monotonic()<until and recorder.snapshot().active:
        recorder.submit(packet(seq,size=(80,40)));seq+=1;time.sleep(.03)
    state=wait_end(recorder)
    assert not state.error and not state.active
    cap=cv2.VideoCapture(state.path)
    assert cap.isOpened() and cap.read()[0]
    assert cap.get(cv2.CAP_PROP_FRAME_WIDTH)==64
    assert abs(cap.get(cv2.CAP_PROP_FRAME_COUNT)/10-.6)<=.1
    cap.release()
    finished=next(data for name,data in events if name=="recording_finished")
    assert finished["related_events"]==[1,2]
    assert len(list(tmp_path.glob("*.mp4")))+len(list(tmp_path.glob("*.avi")))==1


@pytest.mark.parametrize("reason", ["窗口最小化","窗口已关闭","停止监控或退出","画面不可用"])
def test_interruption_finalizes_short_file(tmp_path, reason):
    recorder=Recorder(tmp_path,"short")
    recorder.trigger(packet(),1)
    time.sleep(.15)
    recorder.stop(reason,wait=True)
    state=recorder.snapshot()
    assert not state.error and reason in state.message
    assert ".unfinished" not in state.path
    reader=cv2.VideoCapture(state.path)
    assert reader.read()[0];reader.release()


def test_stale_frame_stops_without_fabricating_30_seconds(tmp_path):
    recorder=Recorder(tmp_path,"stale")
    recorder.trigger(packet(at=time.monotonic()-2),1)
    state=wait_end(recorder)
    assert "过期" in state.message and not state.error


def test_low_space_does_not_create_video(tmp_path, monkeypatch):
    monkeypatch.setattr("monitor.recording.shutil.disk_usage", lambda _:SimpleNamespace(free=100))
    recorder=Recorder(tmp_path,"full")
    recorder.trigger(packet(),1)
    assert "1 GB" in wait_end(recorder).error
    assert list(tmp_path.iterdir())==[]


def test_unwritable_target_is_reported(tmp_path):
    target=tmp_path/"file";target.write_text("occupied")
    recorder=Recorder(target,"bad")
    recorder.trigger(packet(),1)
    assert wait_end(recorder).error
    assert target.read_text()=="occupied"


def test_both_codecs_fail(monkeypatch,tmp_path):
    monkeypatch.setattr("monitor.recording.cv2.VideoWriter",lambda *a:SimpleNamespace(isOpened=lambda:False,release=lambda:None))
    with pytest.raises(RuntimeError,match="MJPG"): probe_codec(tmp_path)


def test_mp4_failure_falls_back_to_avi(monkeypatch,tmp_path):
    real=cv2.VideoWriter
    def writer(path,*args):
        if path.endswith(".mp4"): return SimpleNamespace(isOpened=lambda:False,release=lambda:None)
        return real(path,*args)
    monkeypatch.setattr("monitor.recording.cv2.VideoWriter",writer)
    assert probe_codec(tmp_path)==("MJPG",".avi")


def test_latest_frame_is_bounded_even_if_encoder_is_busy(monkeypatch,tmp_path):
    import threading
    gate=threading.Event()
    real=probe_codec
    def slow(directory):
        gate.wait(2)
        return real(directory)
    monkeypatch.setattr("monitor.recording.probe_codec",slow)
    recorder=Recorder(tmp_path,"busy")
    recorder.trigger(packet(),1)
    for seq in range(2,500): recorder.submit(packet(seq))
    assert recorder.latest.sequence==499
    recorder.stop("test")
    gate.set()
    assert not wait_end(recorder).error


def test_letterbox_preserves_aspect():
    output=fit_frame(np.full((100,50,3),255,np.uint8),(100,100))
    assert output.shape==(100,100,3)
    assert not output[:,0].any() and output[:,50].all()


def test_space_runs_out_during_recording_saves_short_clip(monkeypatch,tmp_path):
    available=[3*1024**3]
    monkeypatch.setattr("monitor.recording.shutil.disk_usage",lambda _:SimpleNamespace(free=available[0]))
    recorder=Recorder(tmp_path,"running-full")
    recorder.trigger(packet(),1)
    until=time.monotonic()+2
    while time.monotonic()<until and recorder.snapshot().active:
        recorder.submit(packet())
        if time.monotonic()>until-1.8: available[0]=100
        time.sleep(.05)
    state=wait_end(recorder)
    assert "1 GB" in state.error
    assert ".unfinished" not in state.path
