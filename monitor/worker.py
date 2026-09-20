from __future__ import annotations

from dataclasses import dataclass
import logging
import threading
import time
import uuid
import cv2

from .core import AlarmState, LatestSlot
from .detector import Detector
from .core import Detection
from .journal import event
from .recording import Recorder
from .paths import recording_dir


@dataclass(frozen=True)
class MonitorStatus:
    text: str = "准备开始"
    ringing: bool = False
    muted: bool = False
    events: int = 0
    score: float = 0.0
    detection_ms: float = 0.0
    ended: bool = False
    frame_age: float | None = None
    dimensions: tuple[int, int] | None = None
    detection: Detection | None = None
    confirmation: int = 0


class MonitorWorker(threading.Thread):
    def __init__(self, target, config, capture_factory=None):
        super().__init__(name="window-monitor", daemon=True)
        self.target = target
        self.config = config
        self.capture_factory = capture_factory
        self.stop_requested = threading.Event()
        self.mute_requested = threading.Event()
        self.preview_enabled = threading.Event()
        if config["preview"]:
            self.preview_enabled.set()
        self.previews = LatestSlot()
        self._status_lock = threading.Lock()
        self._status = MonitorStatus("正在连接游戏窗口…")
        self.session = uuid.uuid4().hex[:12]
        self.recorder = Recorder(config.get("recording_dir", str(recording_dir())), self.session)
        self._latest_packet = None
        self._latest_result = None
        self._capture_state = None
        self._last_detail = 0.

    def frame_packet(self):
        with self._status_lock:
            return self._latest_packet

    def status(self):
        with self._status_lock:
            return self._status

    def publish_status(self, text, alarm, score=0., elapsed=0., ended=False):
        with self._status_lock:
            self._status = MonitorStatus(text, alarm.ringing, alarm.muted,
                                         alarm.events, score, elapsed, ended,
                max(0., time.monotonic()-self._latest_packet.captured_at) if self._latest_packet else None,
                (self._latest_packet.image.shape[1], self._latest_packet.image.shape[0]) if self._latest_packet else None,
                self._latest_result, min(alarm.hits, alarm.confirm_frames))

    def run(self):
        capture = None
        alarm = AlarmState()
        last_sequence = None
        last_preview = 0.
        try:
            if self.capture_factory is None:
                from .capture import WindowCapture
                self.capture_factory = WindowCapture
            detector = Detector(self.config["title_threshold"], self.config["content_threshold"])
            capture = self.capture_factory(self.target)
            logging.info("Monitor started HWND=%s", self.target.hwnd)
            event("monitor_started", session=self.session, hwnd=self.target.hwnd)
            while not self.stop_requested.is_set():
                tick = time.monotonic()
                if self.mute_requested.is_set():
                    alarm.acknowledge()
                    event("alarm_muted", session=self.session, event_id=alarm.events)
                    self.mute_requested.clear()
                state = capture.status()
                if state == "closed":
                    self.recorder.stop("窗口已关闭")
                    with self._status_lock: self._latest_packet = None
                    self._latest_result = None
                    event("capture_closed", session=self.session, hwnd=self.target.hwnd)
                    self.previews.take()
                    alarm.unavailable()
                    self.publish_status("窗口已关闭，请停止后重新选择", alarm, ended=True)
                    return
                packet = capture.get_frame_packet() if state == "open" else None
                current_state = state if packet is not None or state != "open" else "unavailable"
                if current_state != self._capture_state:
                    event("capture_state", session=self.session, hwnd=self.target.hwnd, state=current_state)
                    self._capture_state = current_state
                with self._status_lock: self._latest_packet = packet
                if packet is not None:
                    self.recorder.submit(packet)
                if packet is None:
                    self._latest_result = None
                    self.recorder.stop("窗口最小化" if state == "minimized" else "画面不可用")
                    alarm.unavailable()
                    self.previews.take()
                    text = "游戏窗口已最小化，监控暂停" if state == "minimized" else "画面不可用，等待新画面…"
                    self.publish_status(text, alarm)
                elif packet.sequence != last_sequence:
                    last_sequence = packet.sequence
                    begin = time.perf_counter()
                    result = detector.detect(packet.image)
                    elapsed = (time.perf_counter()-begin)*1000
                    now = time.monotonic()
                    if now-packet.captured_at > .75:
                        self.recorder.stop("识别画面已过期")
                        self._latest_result = None
                        alarm.unavailable()
                        self.publish_status("识别画面已过期，等待新画面…", alarm)
                        continue
                    triggered = alarm.observe(result, packet, now)
                    self._latest_result = result
                    if triggered:
                        logging.info("Alarm event=%d phase=%s score=%.3f", alarm.events, result.phase, result.score)
                        event("verification_confirmed", session=self.session, hwnd=self.target.hwnd,
                            event_id=alarm.events, phase=result.phase, title=result.title_score, content=result.content_score)
                        if self.config.get("auto_record", False):
                            self.recorder.trigger(packet, alarm.events)
                    if now-self._last_detail >= 1:
                        event("detection_detail", detail=True, session=self.session, event_id=alarm.events,
                            hwnd=self.target.hwnd, phase=result.phase, detected=result.detected,
                            title=result.title_score if result.title_checked else None,
                            content=result.content_score if result.content_checked else None,
                            frame_age=now-packet.captured_at, dimensions=list(packet.image.shape[:2]),
                            confirmation=min(alarm.hits, alarm.confirm_frames))
                        self._last_detail = now
                    text = "本次已静音" if alarm.muted else "发现验证，请手动处理" if alarm.ringing else "监控中"
                    self.publish_status(text, alarm, result.score, elapsed)
                    if self.preview_enabled.is_set() and now-last_preview >= .2:
                        image = packet.image.copy()
                        if result.detected and result.rect:
                            x,y,w,h = result.rect
                            cv2.rectangle(image, (x,y), (x+w,y+h), (30,180,255), 3)
                        if image.shape[1] > 1100:
                            image = cv2.resize(image, (1100, round(image.shape[0]*1100/image.shape[1])))
                        self.previews.publish(image)
                        last_preview = now
                else:
                    # A mute request must take effect even between new frames.
                    previous = self.status()
                    self.publish_status("本次已静音" if alarm.muted else previous.text,
                                        alarm, previous.score, previous.detection_ms)
                self.stop_requested.wait(max(0., .1-(time.monotonic()-tick)))
        except Exception as exc:
            logging.exception("Monitor failed")
            self.publish_status(f"监控失败：{exc}", alarm, ended=True)
        finally:
            self.recorder.stop("停止监控或退出", wait=True)
            if capture is not None:
                try:
                    capture.stop()
                except Exception:
                    logging.exception("Capture stop failed")
            logging.info("Capture released")
            event("monitor_stopped", session=self.session, hwnd=self.target.hwnd)
