"""Bounded asynchronous runtime and structured event logging."""
from collections import deque
from datetime import datetime
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import threading
import zipfile


class Journal(logging.Handler):
    def __init__(self, directory, capacity=2048):
        super().__init__()
        self.directory = Path(directory)
        self.capacity = capacity
        self.items = deque()
        self.condition = threading.Condition()
        self.error = ""
        self.dropped = 0
        self.closed_flag = False
        self.writing = False
        self.io_lock = threading.Lock()
        self.handlers = {}
        self.thread = threading.Thread(target=self._run, name="event-log", daemon=True)
        self.thread.start()

    def enqueue(self, kind, value, detail=False):
        with self.condition:
            if self.closed_flag:
                return
            if len(self.items) >= self.capacity:
                if detail:
                    self.dropped += 1
                    return
                index = next((i for i, item in enumerate(self.items) if item[2]), 0)
                del self.items[index]
                self.dropped += 1
            self.items.append((kind, value, detail))
            self.condition.notify()

    def emit(self, record):
        # Resolve arguments now; do not retain mutable caller objects.
        self.enqueue("runtime", self.format(record))

    def event(self, name, detail=False, **fields):
        data = dict(time=datetime.now().astimezone().isoformat(timespec="milliseconds"), event=name, **fields)
        self.enqueue("event", json.dumps(data, ensure_ascii=False), detail)

    def _write(self, kind, message):
        try:
            if kind not in self.handlers:
                self.directory.mkdir(parents=True, exist_ok=True)
                path = self.directory / ("events.jsonl" if kind == "event" else "monitor.log")
                handler = RotatingFileHandler(path, maxBytes=5*1024*1024, backupCount=5, encoding="utf-8")
                # Stream errors must become visible to the interface.
                def failed(record):
                    import sys
                    self.error = str(sys.exc_info()[1]) or "日志写入失败"
                handler.handleError = failed
                self.handlers[kind] = handler
            self.handlers[kind].emit(logging.LogRecord("monitor", logging.INFO, "", 0, message, (), None))
        except Exception as exc:
            self.error = str(exc)

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.items or self.closed_flag)
                if not self.items and self.closed_flag:
                    break
                kind, value, _ = self.items.popleft()
                dropped, self.dropped = self.dropped, 0
                self.writing = True
            with self.io_lock:
                if dropped:
                    self._write("event", json.dumps(dict(time=datetime.now().astimezone().isoformat(),
                        event="log_dropped", count=dropped)))
                self._write(kind, value)
            with self.condition:
                self.writing = False
                self.condition.notify_all()
        for handler in self.handlers.values():
            handler.close()

    def shutdown(self):
        with self.condition:
            self.closed_flag = True
            self.condition.notify()
        self.thread.join(timeout=5)

    def flush_pending(self):
        with self.condition:
            if not self.condition.wait_for(lambda: not self.items and not self.writing, timeout=5):
                raise RuntimeError("日志写入繁忙，请稍后重试导出")


_journal = None


def setup(directory):
    global _journal
    if _journal is None:
        _journal = Journal(directory)
        _journal.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        root.addHandler(_journal)
        import atexit
        atexit.register(_journal.shutdown)
    return _journal


def event(name, **fields):
    if _journal is not None:
        _journal.event(name, **fields)


def error():
    return _journal.error if _journal else ""


def export_logs(destination, directory, config, checks):
    from . import __version__
    if _journal: _journal.flush_pending()
    lock = _journal.io_lock if _journal else threading.Lock()
    with lock:
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            for pattern in ("monitor.log*", "events.jsonl*", "last_checks.json"):
                for path in Path(directory).glob(pattern):
                    if path.is_file():
                        archive.write(path, path.name)
            archive.writestr("diagnostics.json", json.dumps(dict(version=__version__, config=config,
                checks=checks), ensure_ascii=False, indent=2))
