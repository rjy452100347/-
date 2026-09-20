from __future__ import annotations

import logging
import os
from pathlib import Path
import time
import threading
import json
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap, QCloseEvent, QFont, QFontDatabase, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QPushButton, QVBoxLayout, QWidget, QFileDialog,
    QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea)

from .capture import list_windows
from .paths import load_config, save_config, recording_dir, user_dir
from .checks import SelfCheck, NAMES
from .journal import event, error as log_error, export_logs
from .sound import SoundPlayer
from .worker import MonitorWorker


STYLE = """
QMainWindow, QWidget#root { background: #111a23; color: #e6edf3; }
QLabel { color: #e6edf3; }
QLabel#heading { font-size: 25px; font-weight: 700; }
QLabel#subtitle, QLabel#metrics { color: #9eb0bf; }
QLabel#status { background: #1b2a38; border-radius: 8px; padding: 15px; font-size: 17px; }
QLabel#preview { background: #090f16; color: #8296a8; border: 1px solid #304152; border-radius: 8px; }
QPushButton { background: #243647; color: #e6edf3; border: 1px solid #3a5268;
    border-radius: 6px; padding: 9px 15px; font-size: 13px; }
QPushButton:hover { background: #30495f; }
QPushButton:disabled { color: #647685; background: #1a2631; }
QPushButton#start { background: #167765; border-color: #2ea88f; font-weight: 600; }
QPushButton#mute { background: #7f5728; border-color: #bc8544; }
QComboBox { background: #1b2a38; color: #e6edf3; border: 1px solid #3a5268;
    border-radius: 6px; padding: 9px; min-height: 22px; }
QComboBox QAbstractItemView { background: #1b2a38; color: #e6edf3; selection-background-color: #246d60; }
QCheckBox { color: #bccbd6; padding: 6px; }
QGroupBox { color: #bccbd6; border: 1px solid #304152; border-radius: 6px; margin-top: 12px; padding-top: 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; }
QTableWidget { background: #16222e; color: #e6edf3; gridline-color: #304152; border: 1px solid #304152; }
QHeaderView::section { background: #243647; color: #e6edf3; border: 1px solid #304152; padding: 5px; }
"""


class PreviewLabel(QLabel):
    def __init__(self):
        super().__init__("开始监控后，这里显示选中的游戏窗口")
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(480, 270)
        self._source = None

    def show_frame(self, image):
        h,w,_ = image.shape
        self._source = QPixmap.fromImage(QImage(image.data, w, h, int(image.strides[0]),
                                               QImage.Format_BGR888).copy())
        self._render()

    def clear_frame(self, text="等待新的游戏画面…"):
        self._source = None
        self.clear()
        self.setText(text)

    def _render(self):
        if self._source is not None:
            self.setPixmap(self._source.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        if "Microsoft YaHei UI" not in QFontDatabase.families():
            fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
            for name in ("msyh.ttc", "msyhbd.ttc"):
                QFontDatabase.addApplicationFont(str(fonts/name))
        QApplication.instance().setFont(QFont("Microsoft YaHei UI", 10))
        self.setWindowTitle("谎言探测仪 · 画面预警")
        self.resize(920, 740)
        self.setMinimumWidth(660)
        self.config = load_config()
        self.config.setdefault("auto_record", True)
        self.config.setdefault("recording_dir", str(recording_dir()))
        self.checker = None
        self.check_results = []
        self.sound_result = "尚未测试，请点击测试声音"
        self.heard = False
        self.check_saved = True
        self.export_thread = None
        self.export_result = None
        self.export_pending = False
        self.last_recording = ""
        self.worker = None
        self.stopping = False
        self.closing = False
        self.ended_silenced = False
        self.awaiting_mute = False
        self.last_preview = 0.
        self.sound = SoundPlayer()
        self.sound_error = ""
        root = QWidget(); root.setObjectName("root")
        layout = QVBoxLayout(root); layout.setContentsMargins(24,24,24,20); layout.setSpacing(15)
        heading = QLabel("谎言探测仪 · 画面预警"); heading.setObjectName("heading")
        layout.addWidget(heading)
        subtitle = QLabel("选择游戏窗口，让声音提醒你及时处理验证。"); subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)
        row = QHBoxLayout()
        self.windows = QComboBox(); self.windows.setObjectName("windows")
        self.windows.setMinimumWidth(360)
        self.refresh = QPushButton("刷新窗口"); self.refresh.setObjectName("refresh")
        self.refresh.clicked.connect(self.refresh_windows)
        row.addWidget(self.windows, 1); row.addWidget(self.refresh); layout.addLayout(row)
        actions = QHBoxLayout()
        self.start = QPushButton("开始监控"); self.start.setObjectName("start")
        self.start.clicked.connect(self.toggle_monitor)
        self.mute = QPushButton("本次静音"); self.mute.setObjectName("mute")
        self.mute.setEnabled(False); self.mute.clicked.connect(self.acknowledge)
        self.test_sound = QPushButton("测试声音"); self.test_sound.clicked.connect(self.play_test)
        self.preview_toggle = QCheckBox("显示画面预览")
        self.preview_toggle.setChecked(self.config["preview"])
        self.preview_toggle.toggled.connect(self.toggle_preview)
        for widget in (self.start, self.mute, self.test_sound): actions.addWidget(widget)
        actions.addStretch(); actions.addWidget(self.preview_toggle); layout.addLayout(actions)
        self.status_label = QLabel("就绪 · 请选择游戏窗口"); self.status_label.setWordWrap(True)
        self.status_label.setObjectName("status"); layout.addWidget(self.status_label)
        recording_row = QHBoxLayout()
        self.auto_record = QCheckBox("测谎触发后自动录制 30 秒（无声）")
        self.auto_record.setChecked(self.config["auto_record"])
        self.auto_record.toggled.connect(self.set_auto_record)
        self.choose_directory = QPushButton("选择录像目录")
        self.choose_directory.clicked.connect(self.select_recording_dir)
        self.open_directory = QPushButton("打开录像目录")
        self.open_directory.clicked.connect(self.open_recording_dir)
        for widget in (self.auto_record, self.choose_directory, self.open_directory): recording_row.addWidget(widget)
        layout.addLayout(recording_row)
        self.recording_label = QLabel("录像目录：" + self.config["recording_dir"])
        self.recording_label.setWordWrap(True); self.recording_label.setTextFormat(Qt.PlainText)
        layout.addWidget(self.recording_label)
        diagnostics_row = QHBoxLayout()
        self.check_button = QPushButton("运行自检"); self.check_button.clicked.connect(self.run_checks)
        self.heard_button = QPushButton("已听到测试声音"); self.heard_button.setEnabled(False)
        self.heard_button.clicked.connect(self.confirm_heard)
        self.view_logs = QPushButton("查看日志"); self.view_logs.clicked.connect(self.open_logs)
        self.export_button = QPushButton("导出日志"); self.export_button.clicked.connect(self.export_diagnostics)
        for widget in (self.check_button, self.heard_button, self.view_logs, self.export_button): diagnostics_row.addWidget(widget)
        layout.addLayout(diagnostics_row)
        self.check_group = QGroupBox("逐项校验与识别明细（展开 / 收起）")
        self.check_group.setCheckable(True); self.check_group.setChecked(False)
        group_layout = QVBoxLayout(self.check_group)
        self.check_table = QTableWidget(len(NAMES), 3)
        self.check_table.setHorizontalHeaderLabels(["项目", "状态", "说明"])
        self.check_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.check_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.check_table.setMinimumHeight(315)
        self.check_table.verticalHeader().setVisible(False)
        for index, name in enumerate(NAMES):
            for col, value in enumerate((name, "待检查", "")):
                self.check_table.setItem(index, col, QTableWidgetItem(value))
        self.detail_label = QLabel("尚未监控"); self.detail_label.setWordWrap(True)
        group_layout.addWidget(self.check_table); group_layout.addWidget(self.detail_label)
        self.check_table.setVisible(False); self.detail_label.setVisible(False)
        self.check_group.toggled.connect(self.check_table.setVisible)
        self.check_group.toggled.connect(self.detail_label.setVisible)
        layout.addWidget(self.check_group)
        self.diagnostic_status = QLabel(""); self.diagnostic_status.setWordWrap(True)
        self.diagnostic_status.setTextFormat(Qt.PlainText); layout.addWidget(self.diagnostic_status)
        self.preview = PreviewLabel(); layout.addWidget(self.preview, 1)
        self.preview.setVisible(self.config["preview"])
        self.metrics = QLabel("本地识别  ·  声音持续到手动静音  ·  最小化游戏会暂停检测")
        self.metrics.setObjectName("metrics"); self.metrics.setWordWrap(True); layout.addWidget(self.metrics)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(root)
        self.setCentralWidget(scroll)
        self.setStyleSheet(STYLE)
        self.refresh_windows()
        self.timer = QTimer(self); self.timer.setInterval(100); self.timer.timeout.connect(self.poll)
        self.timer.start()

    def refresh_windows(self):
        selected = self.windows.currentData()
        self.windows.clear()
        try:
            targets = list_windows()
        except Exception as exc:
            self.status_label.setText(f"读取窗口列表失败：{exc}")
            return
        self.windows.addItem("请选择正在运行的游戏窗口", None)
        for target in targets:
            self.windows.addItem(f"{target.title}   [0x{target.hwnd:X}]", target)
            if selected and selected.hwnd == target.hwnd:
                self.windows.setCurrentIndex(self.windows.count()-1)
        self.windows.setToolTip("根据窗口标题选择；相同标题可用 HWND 区分。")

    def toggle_monitor(self):
        if self.worker is not None:
            self.stop_monitor()
            return
        target = self.windows.currentData()
        if target is None:
            self.status_label.setText("请先从列表中选择游戏窗口")
            return
        self.config["last_window_title"] = target.title
        self.persist()
        self.ended_silenced = False
        self.awaiting_mute = False
        self.sound_error = ""
        self.worker = MonitorWorker(target, self.config.copy())
        self.worker.start()
        self.auto_record.setEnabled(False); self.choose_directory.setEnabled(False)
        self.windows.setEnabled(False); self.refresh.setEnabled(False)
        self.start.setText("停止监控")
        self.status_label.setText("正在连接游戏窗口…")

    def stop_monitor(self):
        self.sound.stop()
        if self.worker is not None:
            self.stopping = True
            self.worker.stop_requested.set()
            self.start.setEnabled(False)
            self.status_label.setText("正在释放捕获…")

    def acknowledge(self):
        self.sound.stop()
        self.awaiting_mute = True
        if self.worker:
            if self.worker.is_alive():
                self.worker.mute_requested.set()
            else:
                self.ended_silenced = True
        self.mute.setEnabled(False)

    def play_test(self):
        try:
            self.sound.test()
            self.sound_result = "调用成功"
            self.heard = False
            self.heard_button.setEnabled(True)
            self.diagnostic_status.setText("声音接口调用成功；请试听，听到后点击“已听到测试声音”。")
            event("sound_test", state="接口调用成功，待人工确认")
        except RuntimeError as exc:
            self.sound_result = str(exc)
            event("sound_test", state="失败", reason=str(exc))
            QMessageBox.warning(self, "声音播放失败", f"请检查 Windows 声音输出。\n{exc}")
        if self.checker:
            self.checker.set("声音播放接口", "通过" if self.sound_result == "调用成功" else "失败", self.sound_result)
            self.checker.set("人工试听", "待检查", "听到声音后点击“已听到测试声音”")
            self.check_saved = False

    def confirm_heard(self):
        self.heard = True
        self.heard_button.setEnabled(False)
        self.diagnostic_status.setText("已记录：用户确认听到测试声音。")
        event("sound_heard", confirmed=True)
        if self.checker:
            self.checker.set("人工试听", "通过", "用户确认听到测试声音")
            self.check_saved = False

    def set_auto_record(self, enabled):
        self.config["auto_record"] = enabled
        self.persist()

    def select_recording_dir(self):
        directory = QFileDialog.getExistingDirectory(self, "选择录像保存目录", self.config["recording_dir"])
        if directory:
            self.config["recording_dir"] = directory
            self.recording_label.setText("录像目录：" + directory)
            self.persist()

    def open_recording_dir(self):
        try:
            path = Path(self.config["recording_dir"]); path.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except OSError as exc: self.diagnostic_status.setText(f"无法打开录像目录：{exc}")

    def open_logs(self):
        try: QDesktopServices.openUrl(QUrl.fromLocalFile(str(user_dir())))
        except OSError as exc: self.diagnostic_status.setText(f"无法打开日志目录：{exc}")

    def run_checks(self):
        if self.checker and self.checker.is_alive(): return
        target = self.worker.target if self.worker else self.windows.currentData()
        provider = self.worker.frame_packet if self.worker else None
        self.checker = SelfCheck(target, self.config.copy(), provider,
            self.worker.session if self.worker else "", self.sound_result)
        self.check_saved = False
        self.checker.start()
        self.choose_directory.setEnabled(False)
        self.check_button.setEnabled(False)
        self.check_group.setChecked(True)
        if self.worker is None:
            self.start.setEnabled(False); self.windows.setEnabled(False); self.refresh.setEnabled(False)

    def export_diagnostics(self):
        if self.export_thread and self.export_thread.is_alive(): return
        filename, _ = QFileDialog.getSaveFileName(self, "导出诊断日志", "LieDetectorMonitor-logs.zip", "ZIP (*.zip)")
        if not filename: return
        self.export_result = None; self.export_pending = True
        self.export_button.setEnabled(False)
        config, checks = self.config.copy(), list(self.check_results)
        def work():
            try:
                export_logs(filename, user_dir(), config, checks)
                self.export_result = "日志已导出：" + filename
            except Exception as exc: self.export_result = "日志导出失败：" + str(exc)
        self.export_thread = threading.Thread(target=work, name="export-logs", daemon=True)
        self.export_thread.start()

    def poll_diagnostics(self):
        if self.checker:
            self.check_results = self.checker.snapshot()
            for row, result in enumerate(self.check_results):
                for col, key in enumerate(("name", "state", "message")):
                    self.check_table.item(row, col).setText(result[key])
            if not self.checker.is_alive():
                self.check_button.setEnabled(True)
                if not self.check_saved:
                    if self.heard:
                        self.checker.set("人工试听", "通过", "用户确认听到测试声音")
                        self.check_results = self.checker.snapshot()
                    self.check_saved = True
                    try:
                        (user_dir()/"last_checks.json").write_text(json.dumps(self.check_results, ensure_ascii=False, indent=2), encoding="utf-8")
                    except OSError as exc: self.diagnostic_status.setText(f"保存自检结果失败：{exc}")
                if self.worker is None:
                    self.start.setEnabled(True); self.windows.setEnabled(True); self.refresh.setEnabled(True)
                    self.choose_directory.setEnabled(True)
        if self.export_pending and self.export_result:
            self.diagnostic_status.setText(self.export_result)
            self.export_button.setEnabled(True); self.export_pending = False
        if log_error(): self.diagnostic_status.setText("日志保存失败：" + log_error())
        if self.closing and self.worker is None and not (self.checker and self.checker.is_alive()) and not (self.export_thread and self.export_thread.is_alive()):
            self.close()

    def update_recording_status(self, worker):
        if not hasattr(worker, "recorder"): return
        state = worker.recorder.snapshot()
        text = f"录像中，剩余 {state.remaining:.1f} 秒" if state.active else state.message
        self.last_recording = text + ("\n" + state.path if state.path else "") + ("\n错误：" + state.error if state.error else "")
        self.recording_label.setText("录像目录：" + self.config["recording_dir"] + "\n" + self.last_recording)

    def toggle_preview(self, enabled):
        self.config["preview"] = enabled
        self.preview.setVisible(enabled)
        if self.worker:
            if enabled: self.worker.preview_enabled.set()
            else:
                self.worker.preview_enabled.clear()
                self.worker.previews.take()
                self.preview.clear_frame()
        self.persist()

    def persist(self):
        try:
            save_config(self.config)
        except OSError:
            logging.exception("Cannot save settings")

    def poll(self):
        self.poll_diagnostics()
        worker = self.worker
        if worker is None:
            return
        if self.stopping:
            self.update_recording_status(worker)
            if not worker.is_alive():
                self.worker = None
                self.stopping = False
                self.start.setEnabled(True); self.start.setText("开始监控")
                self.windows.setEnabled(True); self.refresh.setEnabled(True)
                self.mute.setEnabled(False)
                self.test_sound.setEnabled(True)
                self.auto_record.setEnabled(True); self.choose_directory.setEnabled(True)
                self.status_label.setText("已停止监控")
                self.preview.clear_frame("已停止监控")
                if self.closing: self.close()
            return
        state = worker.status()
        self.update_recording_status(worker)
        result = state.detection
        title = f"{result.title_score:.3f}" if result and result.title_checked else "未检查"
        content = f"{result.content_score:.3f}" if result and result.content_checked else "未检查"
        age = f"{state.frame_age:.2f} 秒" if state.frame_age is not None else "画面不可用"
        phase = result.phase if result and result.phase else "未命中"
        self.detail_label.setText(f"帧龄：{age}　尺寸：{state.dimensions or '—'}　阶段：{phase}\n"
            f"标题：{title} / {self.config['title_threshold']:.2f}　固定内容：{content} / {self.config['content_threshold']:.2f}\n"
            f"连续确认：{state.confirmation}/2　结果：{'命中' if result and result.detected else '未命中'}")
        if self.awaiting_mute and not state.ringing:
            self.awaiting_mute = False
        # Acknowledgement is reflected immediately while worker consumes command.
        ringing = state.ringing and not self.ended_silenced and not self.awaiting_mute and not worker.mute_requested.is_set()
        try:
            self.sound.set_alarm(ringing)
        except RuntimeError as exc:
            self.sound_error = f"声音播放失败，请检查输出设备：{exc}"
        self.mute.setEnabled(ringing)
        self.test_sound.setEnabled(not ringing)
        self.status_label.setText(state.text + (f"\n{self.sound_error}" if self.sound_error else ""))
        self.metrics.setText(f"已提醒 {state.events} 次  ·  匹配分数 {state.score:.2f}  ·  "
                             f"本帧识别 {state.detection_ms:.0f} ms  ·  预览覆盖 {worker.previews.dropped} 帧")
        if "不可用" in state.text or "最小化" in state.text or state.ended:
            self.preview.clear_frame(state.text)
        elif self.preview_toggle.isChecked() and time.monotonic()-self.last_preview >= .2:
            image = worker.previews.take()
            if image is not None:
                self.preview.show_frame(image)
                self.last_preview = time.monotonic()

    def closeEvent(self, event: QCloseEvent):
        if self.worker is not None:
            self.closing = True
            self.stop_monitor()
            event.ignore()
        elif (self.checker and self.checker.is_alive()) or (self.export_thread and self.export_thread.is_alive()):
            self.closing = True
            self.sound.stop()
            event.ignore()
        else:
            self.sound.stop()
            self.persist()
            event.accept()


def run():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("LieDetectorMonitor")
    window = MainWindow()
    window.show()
    return app.exec()
