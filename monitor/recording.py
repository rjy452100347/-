"""Independent bounded frame recorder. No audio or capture annotations."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import os
import shutil
import tempfile
import threading
import time
import uuid
import cv2
import numpy as np
from .journal import event

MIN_FREE = 1024**3


def check_directory(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(directory).free < MIN_FREE:
        raise OSError("录像目录剩余空间不足 1 GB")
    fd, name = tempfile.mkstemp(prefix=".write-check-", dir=directory)
    os.close(fd)
    Path(name).unlink()


def probe_codec(directory):
    check_directory(directory)
    errors = []
    for codec, suffix in (("mp4v", ".mp4"), ("MJPG", ".avi")):
        path = Path(directory) / (".codec-check-" + uuid.uuid4().hex + suffix)
        writer = reader = None
        try:
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*codec), 10., (64, 48))
            if not writer.isOpened():
                raise RuntimeError("编码器无法打开")
            for _ in range(3):
                writer.write(np.full((48, 64, 3), 80, np.uint8))
            writer.release()
            reader = cv2.VideoCapture(str(path))
            ok, frame = reader.read()
            if not ok or frame.shape[:2] != (48, 64):
                raise RuntimeError("编码文件回读失败")
            return codec, suffix
        except Exception as exc:
            errors.append(f"{codec}: {exc}")
        finally:
            if writer is not None: writer.release()
            if reader is not None: reader.release()
            path.unlink(missing_ok=True)
    raise RuntimeError("；".join(errors))


@dataclass(frozen=True)
class RecordingStatus:
    active: bool = False
    remaining: float = 0.
    path: str = ""
    message: str = "等待测谎事件"
    error: str = ""


def fit_frame(image, size):
    width, height = size
    h, w = image.shape[:2]
    ratio = min(width/w, height/h)
    nw, nh = max(1, round(w*ratio)), max(1, round(h*ratio))
    canvas = np.zeros((height, width, 3), np.uint8)
    x, y = (width-nw)//2, (height-nh)//2
    canvas[y:y+nh, x:x+nw] = cv2.resize(image, (nw, nh))
    return canvas


class Recorder:
    def __init__(self, directory, session, duration=30.):
        self.directory, self.session, self.duration = Path(directory), session, duration
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.thread = None
        self.latest = None
        self.reason = None
        self.status = RecordingStatus()
        self.codec = None
        self.events = []

    def snapshot(self):
        with self.lock: return self.status

    def _status(self, **values):
        with self.lock: self.status = RecordingStatus(**values)

    def trigger(self, packet, event_id):
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.events.append(event_id)
                event("recording_associated", session=self.session, event_id=event_id, path=self.status.path)
                return
            self.latest, self.reason, self.events = packet, None, [event_id]
            started = time.monotonic()
            self.status = RecordingStatus(True, self.duration, message="正在准备录像")
            self.thread = threading.Thread(target=self._run, args=(packet, event_id, started),
                name="video-writer", daemon=True)
            self.thread.start()

    def submit(self, packet):
        with self.lock:
            self.latest = packet
        self.wake.set()

    def stop(self, reason, wait=False):
        with self.lock:
            if self.reason is None: self.reason = (reason, time.monotonic())
        self.wake.set()
        if wait and self.thread: self.thread.join()

    def _run(self, first, event_id, started):
        writer = None
        temporary = None
        count = 0
        dropped = 0
        final = None
        try:
            check_directory(self.directory)
            if self.codec is None: self.codec = probe_codec(self.directory)
            codec, suffix = self.codec
            stem = f"{datetime.now():%Y%m%d_%H%M%S_%f}_{self.session}_{event_id}"
            final = self.directory / (stem + suffix)
            temporary = self.directory / (stem + ".unfinished" + suffix)
            h, w = first.image.shape[:2]
            size = (w + w % 2, h + h % 2)
            writer = cv2.VideoWriter(str(temporary), cv2.VideoWriter_fourcc(*codec), 10., size)
            if not writer.isOpened(): raise RuntimeError("无法创建录像文件")
            event("recording_started", session=self.session, event_id=event_id, path=str(final), codec=codec)
            next_space = started
            last_sequence = first.sequence
            # The confirmed frame belongs to t=0 even if encoder initialization is slow.
            writer.write(fit_frame(first.image, size)); count = 1
            reason = "completed"
            while True:
                now = time.monotonic()
                with self.lock:
                    packet, stop = self.latest, self.reason
                if stop:
                    reason = stop[0]
                    break
                if now-started >= self.duration: break
                if packet is None or now-packet.captured_at > .75:
                    reason = "画面过期或不可用"
                    break
                if now >= next_space:
                    if shutil.disk_usage(self.directory).free < MIN_FREE:
                        reason = "剩余空间不足 1 GB"
                        break
                    next_space = now + 1.
                target_count = min(round(self.duration*10), int((now-started)*10)+1)
                if count < target_count:
                    dropped += max(0, packet.sequence-last_sequence-1)
                    last_sequence = packet.sequence
                    pixels = fit_frame(packet.image, size)
                    # Fill CFR timestamp slots without accumulating captured frame objects.
                    while count < target_count:
                        writer.write(pixels)
                        count += 1
                self._status(active=True, remaining=max(0., self.duration-(now-started)),
                    path=str(final), message="正在录像")
                self.wake.wait(.025); self.wake.clear()
            writer.release(); writer = None
            reader = cv2.VideoCapture(str(temporary))
            try:
                ok, _ = reader.read()
                actual_count = int(reader.get(cv2.CAP_PROP_FRAME_COUNT))
                if not ok or actual_count <= 0: raise RuntimeError("录像回读失败，保留未完成文件")
                if actual_count != count: raise RuntimeError("录像帧数校验失败，保留未完成文件")
            finally: reader.release()
            temporary.replace(final)
            with self.lock: ids = list(self.events)
            event("recording_finished", session=self.session, event_id=event_id, related_events=ids,
                path=str(final), reason=reason, duration_seconds=actual_count/10., skipped_source_frames=dropped)
            warning = reason if reason == "剩余空间不足 1 GB" else ""
            self._status(path=str(final), message=f"已保存 {actual_count/10.:.1f} 秒；{reason}", error=warning)
        except Exception as exc:
            event("recording_failed", session=self.session, event_id=event_id,
                path=str(temporary or ""), reason=str(exc))
            self._status(path=str(temporary or ""), message="录像失败", error=str(exc))
        finally:
            if writer is not None: writer.release()
