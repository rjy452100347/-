"""Exercise real WGC against a controlled Qt window, never the user's game.

Run: python -m tools.capture_smoke --video-dir PATH --output reports/capture_smoke.json
This is an integration fixture, not normal-game or physical-DPI validation.
"""
import argparse
import json
import os
from pathlib import Path
import time
import cv2
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication, QWidget
from monitor.capture import WindowCapture, WindowTarget
from monitor.core import AlarmState
from monitor.detector import Detector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sound", action="store_true", help="Play one short bundled sound")
    args = parser.parse_args()
    cap = cv2.VideoCapture(str(args.video_dir/"1.mp4"))
    ok, frame = cap.read(); cap.release()
    if not ok: raise RuntimeError("Cannot read fixture")
    app = QApplication([]); app.setQuitOnLastWindowClosed(False)
    class Fixture(QWidget):
        def __init__(self):
            super().__init__(); self.setWindowTitle("LieDetectorMonitor capture fixture")
            self.setAttribute(Qt.WA_ShowWithoutActivating)
            self.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
            self.resize(frame.shape[1],frame.shape[0]); self.tick = 0
            self.qimage = QImage(frame.data, frame.shape[1], frame.shape[0],
                                 frame.strides[0], QImage.Format_BGR888).copy()
            self.animation = QTimer(self); self.animation.timeout.connect(self.advance)
            self.animation.start(50)
        def advance(self):
            self.tick += 1; self.update()
        def paintEvent(self, event):
            painter = QPainter(self)
            painter.drawImage(self.rect(), self.qimage)
            painter.fillRect(0,0,12,12,QColor(self.tick%255,40,80))
    window = Fixture(); window.show()
    detector = Detector(); alarm = AlarmState()
    report = {"kind":"controlled Qt fixture using reference image", "passed":False,
              "device_pixel_ratio": window.devicePixelRatioF(), "frames":0, "detections":0,
              "events_before_minimize":0, "minimized_detected":False, "resumed":False,
              "closed_detected":False}
    if args.sound:
        from monitor.sound import SoundPlayer
        sound = SoundPlayer()
        try:
            sound.test()
            report["sound_api_ok"] = True
        except Exception as exc:
            report["error"] = repr(exc)
    state = {"capture":None,"sequence":None,"phase":"start","start":time.monotonic()}
    def begin():
        try:
            state["capture"] = WindowCapture(WindowTarget(int(window.winId()), window.windowTitle(),os.getpid()))
        except Exception as exc:
            report["error"] = repr(exc); finish()
    def poll():
        capture = state["capture"]
        if capture is None: return
        mode = capture.status()
        if mode == "minimized":
            report["minimized_detected"] = True
            alarm.unavailable(); return
        if mode == "closed":
            report["closed_detected"] = True; return
        packet = capture.get_frame_packet()
        if packet is None or packet.sequence == state["sequence"]: return
        state["sequence"] = packet.sequence
        result = detector.detect(packet.image)
        report["frames"] += 1
        report["detections"] += int(result.detected)
        alarm.observe(result, packet, time.monotonic())
        if state["phase"] == "resumed" and result.detected:
            report["resumed"] = True
        if alarm.ringing: alarm.acknowledge()
    def minimize():
        report["events_before_minimize"] = alarm.events
        window.showMinimized()
    def restore():
        state["phase"] = "resumed"
        window.showNormal(); window.move(window.x()+20,window.y()+10)
    def finish():
        timer.stop()
        if args.sound: sound.stop()
        capture = state["capture"]
        if capture:
            try: capture.stop()
            except Exception as exc: report["stop_error"] = repr(exc)
        report["events"] = alarm.events
        report["passed"] = (report["frames"] >= 10 and report["detections"] >= 10
            and report["events_before_minimize"] == 1 and alarm.events == 1
            and report["minimized_detected"] and report["resumed"] and report["closed_detected"]
            and "error" not in report and "stop_error" not in report)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False),flush=True)
        window.close(); app.exit(0 if report["passed"] else 1)
    timer=QTimer();timer.timeout.connect(poll);timer.start(100)
    QTimer.singleShot(400,begin)
    QTimer.singleShot(2400,minimize)
    QTimer.singleShot(3200,restore)
    QTimer.singleShot(5400,window.close)
    QTimer.singleShot(6000,finish)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
