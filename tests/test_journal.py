import json
import logging
import threading
import zipfile
from monitor.journal import Journal, export_logs


def test_events_flush_and_export_excludes_recordings(tmp_path):
    journal=Journal(tmp_path)
    journal.event("verification_confirmed", session="test",event_id=1)
    journal.emit(logging.LogRecord("test",20,"",0,"hello",(),None))
    journal.shutdown()
    assert json.loads((tmp_path/"events.jsonl").read_text())["event_id"]==1
    (tmp_path/"private.mp4").write_bytes(b"test")
    export_logs(tmp_path/"logs.zip",tmp_path,{"auto_record":True},[])
    with zipfile.ZipFile(tmp_path/"logs.zip") as archive:
        assert "events.jsonl" in archive.namelist()
        assert "private.mp4" not in archive.namelist()
        assert "diagnostics.json" in archive.namelist()


def test_logging_failure_is_visible_and_nonfatal(tmp_path):
    path=tmp_path/"file";path.write_text("busy")
    journal=Journal(path)
    journal.event("test")
    journal.shutdown()
    assert journal.error


def test_queue_prefers_event_over_periodic_details(tmp_path):
    journal=Journal(tmp_path,capacity=3)
    with journal.condition:
        journal.event("detail",detail=True)
        journal.event("detail",detail=True)
        journal.event("detail",detail=True)
        journal.event("critical")
        assert len(journal.items)==3
        assert any("critical" in value for _,value,_ in journal.items)
    journal.shutdown()
    assert "log_dropped" in (tmp_path/"events.jsonl").read_text()


def test_rotation_preserves_backups(tmp_path):
    journal=Journal(tmp_path)
    journal.event("first"); journal.flush_pending()
    journal.handlers["event"].maxBytes=150
    for number in range(15): journal.event("rotate",index=number,payload="x"*50)
    journal.shutdown()
    assert (tmp_path/"events.jsonl.1").exists()
    assert len(list(tmp_path.glob("events.jsonl*")))<=6
