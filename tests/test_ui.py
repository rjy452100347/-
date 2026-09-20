from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QApplication
from monitor.core import LatestSlot
from monitor.worker import MonitorStatus


class FakeSound:
    def __init__(self): self.ringing = False
    def set_alarm(self, value): self.ringing = value
    def stop(self): self.ringing = False
    def test(self): pass


@pytest.fixture
def window(monkeypatch, tmp_path):
    import monitor.ui as ui
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ui, "SoundPlayer", FakeSound)
    monkeypatch.setattr(ui, "load_config", lambda: dict(preview=True, title_threshold=.78,
                                                       content_threshold=.78, last_window_title=""))
    monkeypatch.setattr(ui, "save_config", lambda config: None)
    monkeypatch.setattr(ui, "list_windows", lambda: [])
    widget = ui.MainWindow()
    widget.timer.stop()
    yield widget
    widget.worker = None
    widget.close()
    app.processEvents()


def test_start_requires_explicit_window_selection(window):
    window.toggle_monitor()
    assert window.worker is None
    assert "请先" in window.status_label.text()


def test_sound_can_be_acknowledged_after_source_closes(window):
    from threading import Event
    window.worker = SimpleNamespace(status=lambda: MonitorStatus("窗口已关闭", True, ended=True),
        is_alive=lambda: False, mute_requested=Event(), previews=LatestSlot())
    window.poll()
    assert window.sound.ringing
    window.acknowledge()
    window.poll()
    assert not window.sound.ringing


def test_hiding_preview_does_not_stop_monitoring(window):
    from threading import Event
    flag = Event(); flag.set()
    worker = SimpleNamespace(preview_enabled=flag, previews=LatestSlot())
    window.worker = worker
    window.toggle_preview(False)
    assert window.worker is worker and not flag.is_set()


def test_stop_clears_sound_and_finishes_ui(window):
    from threading import Event
    worker = SimpleNamespace(stop_requested=Event(), is_alive=lambda:False)
    window.worker = worker
    window.sound.ringing = True
    window.stop_monitor()
    assert worker.stop_requested.is_set() and not window.sound.ringing
    window.poll()
    assert window.worker is None and window.start.isEnabled()


def test_mute_cannot_briefly_restart_sound_while_worker_publishes_ack(window):
    from threading import Event
    event = Event()
    state = [MonitorStatus("发现验证", True)]
    window.worker = SimpleNamespace(status=lambda: state[0], is_alive=lambda: True,
                                    mute_requested=event, previews=LatestSlot())
    window.poll()
    window.acknowledge()
    event.clear()  # Worker consumed the command, but has not published yet.
    window.poll()
    assert not window.sound.ringing
    state[0] = MonitorStatus("本次已静音", False, muted=True)
    window.poll()
    assert not window.awaiting_mute


def test_recording_defaults_are_visible_and_sound_requires_human(window):
    assert window.auto_record.isChecked()
    assert "recordings" in window.recording_label.text()
    assert not window.heard
    window.play_test()
    assert window.sound_result=="调用成功" and not window.heard
    window.confirm_heard()
    assert window.heard


def test_disabling_recording_preserves_detection_options(window):
    window.set_auto_record(False)
    assert not window.config["auto_record"]
    assert window.config["title_threshold"]==.78
