from pathlib import Path
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import shutil
import sys
import tempfile


def asset_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"


def user_dir():
    path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LieDetectorMonitor"
    path.mkdir(parents=True, exist_ok=True)
    return path


def init_logging():
    from .journal import setup
    try:
        directory = user_dir()
    except OSError:
        directory = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LieDetectorMonitor"
    return setup(directory)


def recording_dir():
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    return root / "recordings"


def load_config():
    defaults = json.loads((asset_dir() / "defaults.json").read_text(encoding="utf-8"))
    defaults.update(auto_record=True, recording_dir=str(recording_dir()))
    try:
        config_path = user_dir() / "config.json"
    except OSError:
        config_path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LieDetectorMonitor" / "config.json"
    if config_path.exists():
        try:
            saved = json.loads(config_path.read_text(encoding="utf-8"))
            if not isinstance(saved, dict):
                raise ValueError("Configuration must be an object")
            for key in defaults:
                if key in saved:
                    defaults[key] = saved[key]
        except (ValueError, OSError):
            logging.exception("Cannot load user configuration; using defaults")
    for key in ("title_threshold", "content_threshold"):
        value = defaults[key]
        if not isinstance(value, (int, float)) or not 0.5 <= value <= 0.99:
            defaults[key] = 0.78
    defaults["preview"] = bool(defaults["preview"])
    defaults["auto_record"] = defaults["auto_record"] if isinstance(defaults["auto_record"], bool) else True
    if not isinstance(defaults["recording_dir"], str) or not defaults["recording_dir"].strip():
        defaults["recording_dir"] = str(recording_dir())
    return defaults


def save_config(config):
    target = user_dir() / "config.json"
    descriptor, name = tempfile.mkstemp(prefix="config-", suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(config, stream, ensure_ascii=False, indent=2)
        try:
            temporary.replace(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 17 and exc.errno != 18:
                raise
            # Redirected app-data providers may reject a same-directory rename.
            shutil.copyfile(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
