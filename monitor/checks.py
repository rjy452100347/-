"""Background, individually reported runtime checks."""
from dataclasses import asdict, dataclass
from pathlib import Path
import tempfile
import os
import threading
import time
import wave
from .journal import event, error


@dataclass(frozen=True)
class CheckResult:
    name: str
    state: str = "待检查"
    message: str = ""


NAMES = ("目标窗口", "新鲜画面", "识别模板", "声音文件", "声音播放接口", "人工试听", "日志目录", "录像目录", "录像编码")


class SelfCheck(threading.Thread):
    def __init__(self, target, config, frame_provider=None, session="", sound_result="尚未测试"):
        super().__init__(name="runtime-check", daemon=True)
        self.target, self.config, self.frame_provider = target, config, frame_provider
        self.session, self.sound_result = session, sound_result
        self.lock = threading.Lock()
        self.results = {name: CheckResult(name) for name in NAMES}

    def snapshot(self):
        with self.lock: return [asdict(value) for value in self.results.values()]

    def set(self, name, state, message):
        with self.lock: self.results[name] = CheckResult(name, state, message)
        event("self_check", session=self.session, check=name, state=state, reason=message)

    def check(self, name, function):
        self.set(name, "检查中", "")
        try: self.set(name, "通过", str(function() or "正常"))
        except Exception as exc: self.set(name, "失败", str(exc))

    def run(self):
        from .capture import WindowCapture
        from .detector import Detector
        from .paths import asset_dir, user_dir
        from .recording import check_directory, probe_codec
        capture = None
        try:
            import win32gui
            import win32process
            def window_check():
                if self.target is None: raise RuntimeError("请先选择窗口")
                if not win32gui.IsWindow(self.target.hwnd): raise RuntimeError("窗口已关闭")
                if win32process.GetWindowThreadProcessId(self.target.hwnd)[1] != self.target.pid:
                    raise RuntimeError("窗口身份已改变，请重新选择")
                if win32gui.IsIconic(self.target.hwnd): raise RuntimeError("窗口已最小化")
                return f"HWND={self.target.hwnd}"
            self.check("目标窗口", window_check)
            self.set("新鲜画面", "检查中", "最多等待 3 秒")
            try:
                if self.results["目标窗口"].state != "通过": raise RuntimeError("目标窗口未就绪")
                if self.frame_provider is None:
                    capture = WindowCapture(self.target)
                    provider = capture.get_frame_packet
                else: provider = self.frame_provider
                deadline = time.monotonic()+3
                packet = None
                while time.monotonic() < deadline:
                    packet = provider()
                    if packet is not None and 0 <= time.monotonic()-packet.captured_at <= .75: break
                    time.sleep(.05)
                else: raise RuntimeError("3 秒内未收到新鲜画面")
                h, w = packet.image.shape[:2]
                self.set("新鲜画面", "通过", f"{w} × {h}，序号 {packet.sequence}")
            except Exception as exc: self.set("新鲜画面", "失败", str(exc))
        finally:
            if capture:
                try: capture.stop()
                except Exception as exc: self.set("新鲜画面", "警告", f"释放捕获失败：{exc}")
        self.check("识别模板", lambda: f"已加载 {len(Detector().models)} 组模板")
        def wav_check():
            with wave.open(str(asset_dir()/"alarm.wav"), "rb") as stream:
                if stream.getnframes() <= 0: raise RuntimeError("声音文件为空")
                return f"WAV {stream.getframerate()} Hz"
        self.check("声音文件", wav_check)
        self.set("声音播放接口", "通过" if self.sound_result == "调用成功" else "警告", self.sound_result)
        self.set("人工试听", "待检查", "点击测试声音，听到后点击“已听到”")
        def log_check():
            directory = user_dir()
            fd, name = tempfile.mkstemp(prefix=".log-check-", dir=directory)
            os.close(fd); Path(name).unlink()
            if error(): raise OSError(error())
            return str(directory)
        self.check("日志目录", log_check)
        self.check("录像目录", lambda: check_directory(self.config["recording_dir"]) or self.config["recording_dir"])
        self.check("录像编码", lambda: " / ".join(probe_codec(self.config["recording_dir"])))
