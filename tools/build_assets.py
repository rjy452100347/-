"""Reproduce fixed UI templates from user-supplied local reference videos."""
import argparse
import hashlib
import json
from pathlib import Path
import wave
import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video_dir", type=Path)
    args = parser.parse_args()
    output = Path(__file__).resolve().parents[1] / "assets"
    output.mkdir(exist_ok=True)
    specs = [
        ("intro", "1.mp4", 0., (245,146,436,16), (247,147,65,15),
         (323,400,281,92), (240,142,446,395)),
        ("game", "1.mp4", 4., (85,44,756,16), (87,45,65,15),
         (358,591,212,22), (80,40,766,598)),
        ("game", "4.mp4", 1., (274,133,604,13), (275,134,54,12),
         (492,568,170,18), (270,129,612,477)),
    ]
    models = []
    for index, (phase, name, sec, header, title, content, panel) in enumerate(specs):
        path = args.video_dir / name
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_MSEC, sec*1000)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            raise RuntimeError(f"Cannot decode {path} at {sec}")
        model = {"phase": phase, "source": name, "source_seconds": sec,
                 "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "header_size": list(header[2:])}
        for label, rect in (("title", title), ("content", content)):
            x,y,w,h = rect
            image = frame[y:y+h,x:x+w]
            file = f"{index}_{label}.png"
            cv2.imencode(".png", image)[1].tofile(str(output/file))
            model[label+"_file"] = file
            model[label+"_rect"] = [x-header[0], y-header[1], w, h]
        x,y,w,h = panel
        model["panel_rect"] = [x-header[0], y-header[1], w, h]
        models.append(model)
    (output/"templates.json").write_text(json.dumps(models, indent=2), encoding="utf-8")
    rate = 44100
    signal = np.zeros(round(1.4*rate), dtype=np.float64)
    for offset in (0., .32, .64):
        t = np.arange(round(.22*rate))/rate
        envelope = np.minimum(t/.02, 1)*np.minimum((.22-t)/.03, 1)
        tone = .3*envelope*(np.sin(2*np.pi*880*t)+.35*np.sin(2*np.pi*1320*t))
        start = round(offset*rate)
        signal[start:start+len(tone)] = tone
    with wave.open(str(output/"alarm.wav"), "wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(rate)
        wav.writeframes((signal*32767).astype("<i2").tobytes())
    print(f"Created {len(models)} template sets and alarm.wav in {output}")


if __name__ == "__main__":
    main()
