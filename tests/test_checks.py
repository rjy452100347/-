import time
from types import SimpleNamespace
import numpy as np
from monitor.checks import SelfCheck
from monitor.core import FramePacket


def test_check_reuses_existing_capture_and_distinguishes_sound(monkeypatch,tmp_path):
    import win32gui, win32process
    monkeypatch.setattr(win32gui,"IsWindow",lambda hwnd:True)
    monkeypatch.setattr(win32gui,"IsIconic",lambda hwnd:False)
    monkeypatch.setattr(win32process,"GetWindowThreadProcessId",lambda hwnd:(0,55))
    def forbidden(*args): raise AssertionError("must reuse monitor capture")
    monkeypatch.setattr("monitor.capture.WindowCapture",forbidden)
    monkeypatch.setattr("monitor.paths.user_dir",lambda:tmp_path/"logs")
    (tmp_path/"logs").mkdir()
    provider=lambda:FramePacket(np.zeros((30,40,3),np.uint8),time.monotonic(),1)
    checker=SelfCheck(SimpleNamespace(hwnd=3,pid=55),{"recording_dir":str(tmp_path/"videos")},provider,sound_result="调用成功")
    checker.run()
    results={value["name"]:value for value in checker.snapshot()}
    assert results["新鲜画面"]["state"]=="通过"
    assert results["录像编码"]["state"]=="通过"
    assert results["声音播放接口"]["state"]=="通过"
    assert results["人工试听"]["state"]=="待检查"


def test_no_window_does_not_prevent_other_checks(monkeypatch,tmp_path):
    monkeypatch.setattr("monitor.paths.user_dir",lambda:tmp_path)
    checker=SelfCheck(None,{"recording_dir":str(tmp_path/"video")})
    checker.run()
    results={value["name"]:value["state"] for value in checker.snapshot()}
    assert results["目标窗口"]=="失败" and results["新鲜画面"]=="失败"
    assert results["识别模板"]=="通过" and results["录像编码"]=="通过"


def test_expired_capture_fails_after_bounded_wait(monkeypatch,tmp_path):
    import win32gui, win32process
    monkeypatch.setattr(win32gui,"IsWindow",lambda hwnd:True)
    monkeypatch.setattr(win32gui,"IsIconic",lambda hwnd:False)
    monkeypatch.setattr(win32process,"GetWindowThreadProcessId",lambda hwnd:(0,55))
    monkeypatch.setattr("monitor.paths.user_dir",lambda:tmp_path)
    checker=SelfCheck(SimpleNamespace(hwnd=3,pid=55),{"recording_dir":str(tmp_path/"videos")},lambda:None)
    start=time.monotonic();checker.run()
    assert 3<=time.monotonic()-start<5
    assert next(r for r in checker.snapshot() if r["name"]=="新鲜画面")["state"]=="失败"
