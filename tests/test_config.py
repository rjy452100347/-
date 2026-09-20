import json
import pytest
from monitor import paths


@pytest.mark.parametrize("contents", ["null", "[]", "broken", '{"title_threshold": 99}'])
def test_malformed_config_uses_safe_defaults(monkeypatch, tmp_path, contents):
    monkeypatch.setattr(paths, "user_dir", lambda: tmp_path)
    (tmp_path/"config.json").write_text(contents, encoding="utf-8")
    result = paths.load_config()
    assert result["title_threshold"] == .78


def test_save_and_load_unicode_config(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "user_dir", lambda: tmp_path)
    config = paths.load_config()
    config["last_window_title"] = "冒险岛"
    paths.save_config(config)
    assert paths.load_config()["last_window_title"] == "冒险岛"
    assert not list(tmp_path.glob("*.tmp"))
