"""python -m monitor.replay VIDEO_OR_DIRECTORY --output report.json"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import cv2
import numpy as np
from .core import AlarmState, FramePacket
from .detector import Detector


def replay(path, detector, scale=1.):
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"Cannot open {path}")
    fps = capture.get(cv2.CAP_PROP_FPS)
    state = AlarmState()
    frames = []; events = []; costs = []; first = None
    next_sample = 0.
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok: break
        at = index/fps
        index += 1
        if at+1e-6 < next_sample: continue
        next_sample += .1
        if scale != 1.:
            frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        start = time.perf_counter()
        result = detector.detect(frame)
        costs.append((time.perf_counter()-start)*1000)
        if result.detected and first is None: first = round(at,3)
        if state.observe(result, FramePacket(frame, at, index), at):
            events.append(round(at,3))
        frames.append({"seconds": round(at,3), "hit": result.detected, "phase": result.phase,
                       "title": round(result.title_score,4), "content": round(result.content_score,4)})
    capture.release()
    return {"file": str(path), "scale": scale, "first_detection_seconds": first,
            "alarm_times_seconds": events, "event_count": state.events,
            "sample_count": len(frames), "hits": sum(f["hit"] for f in frames),
            "detection_p95_ms": round(float(np.percentile(costs,95)),2) if costs else None,
            "frames": frames}


def main():
    parser = argparse.ArgumentParser(description="离线检测视频；不播放声音")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("replay_report.json"))
    parser.add_argument("--scale", type=float, default=1.)
    parser.add_argument("--title-threshold", type=float, default=.78)
    parser.add_argument("--content-threshold", type=float, default=.78)
    args = parser.parse_args()
    paths = sorted(args.input.glob("*.mp4")) if args.input.is_dir() else [args.input]
    detector = Detector(args.title_threshold, args.content_threshold)
    reports = []; duplicates = []; seen = {}
    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            duplicates.append({"file": str(path), "same_as": str(seen[digest])}); continue
        seen[digest] = path
        result = replay(path, detector, args.scale)
        result["sha256"] = digest
        reports.append(result)
        print(json.dumps({k:v for k,v in result.items() if k != "frames"}, ensure_ascii=False))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"videos": reports, "duplicates": duplicates},
                                     ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
