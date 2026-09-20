"""Source-only native capture + 30-second recording + runtime-check integration test."""
import argparse
import json
import os
from pathlib import Path
import time
import cv2
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication, QWidget
from monitor.capture import WindowTarget
from monitor.worker import MonitorWorker
from monitor.checks import SelfCheck
from monitor.journal import setup, export_logs


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--video-dir",type=Path,required=True)
    parser.add_argument("--output-dir",type=Path,required=True)
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    journal=setup(args.output_dir/"logs")
    cap=cv2.VideoCapture(str(args.video_dir/"1.mp4"))
    ok,frame=cap.read();cap.release()
    if not ok: raise RuntimeError("Cannot read reference frame")
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    class Fixture(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("LieDetectorMonitor 30-second recording test")
            self.setAttribute(Qt.WA_ShowWithoutActivating)
            self.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
            self.resize(frame.shape[1],frame.shape[0])
            self.tick=0
            self.source=QImage(frame.data,frame.shape[1],frame.shape[0],frame.strides[0],QImage.Format_BGR888).copy()
        def paintEvent(self,event):
            painter=QPainter(self);painter.drawImage(self.rect(),self.source)
            painter.fillRect(0,0,12,12,QColor(self.tick%255,50,70))
        def advance(self): self.tick+=1;self.update()
    window=Fixture();window.show()
    target=WindowTarget(int(window.winId()),window.windowTitle(),os.getpid())
    config=dict(preview=False,title_threshold=.78,content_threshold=.78,auto_record=True,
        recording_dir=str(args.output_dir/"recordings"))
    worker=MonitorWorker(target,config)
    state={"checker":None,"muted":False,"minimized":False,"resumed":False,"deadline":time.monotonic()+42}
    report={"kind":"source controlled native capture; no physical speaker test", "passed":False,
        "device_pixel_ratio":window.devicePixelRatioF()}
    def checks():
        state["checker"]=SelfCheck(target,config,worker.frame_packet,worker.session)
        state["checker"].start()
    def poll():
        window.advance()
        status=worker.status()
        if status.events and not state["muted"]:
            worker.mute_requested.set();state["muted"]=True
        if "最小化" in status.text: state["minimized"]=True
        if state["minimized"] and status.detection is not None: state["resumed"]=True
    def finish():
        timer.stop();worker.stop_requested.set()
        # Poll shutdown without blocking Qt.
        def collect():
            if worker.is_alive() or (state["checker"] and state["checker"].is_alive()):
                if time.monotonic()>state["deadline"]:
                    report["error"]="shutdown timeout";write_report();return
                QTimer.singleShot(100,collect);return
            recording=worker.recorder.snapshot()
            reader=cv2.VideoCapture(recording.path)
            frames=0
            while reader.read()[0]: frames+=1
            fps=reader.get(cv2.CAP_PROP_FPS);reader.release()
            duration=frames/fps if fps else 0
            report.update(events=worker.status().events,muted=state["muted"],minimized=state["minimized"],
                resumed=state["resumed"],recording=recording.path,recording_error=recording.error,
                decoded_frames=frames,fps=fps,duration_seconds=duration,
                preview_disabled=worker.previews.take() is None,
                checks=state["checker"].snapshot() if state["checker"] else [])
            checks_ok=all(item["state"]=="通过" for item in report["checks"]
                if item["name"] not in ("声音播放接口","人工试听"))
            report["passed"]=(not recording.error and abs(duration-30)<=.5 and report["events"]==1
                and report["preview_disabled"] and checks_ok and state["minimized"] and state["resumed"])
            export_logs(args.output_dir/"diagnostics.zip",args.output_dir/"logs",config,report["checks"])
            write_report()
        collect()
    def write_report():
        journal.shutdown()
        (args.output_dir/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False),flush=True)
        window.close();app.exit(0 if report["passed"] else 1)
    timer=QTimer();timer.timeout.connect(poll);timer.start(50)
    QTimer.singleShot(400,worker.start)
    QTimer.singleShot(1700,checks)
    QTimer.singleShot(8000,lambda:window.resize(850,560))
    QTimer.singleShot(32400,window.showMinimized)
    QTimer.singleShot(33400,window.showNormal)
    QTimer.singleShot(35700,window.close)
    QTimer.singleShot(36400,finish)
    return app.exec()


if __name__=="__main__": raise SystemExit(main())
