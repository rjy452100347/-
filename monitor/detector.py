"""Detect static dialog chrome; never interpret the verification challenge."""
from __future__ import annotations

import json
from pathlib import Path
import cv2
import numpy as np

from .core import Detection
from .paths import asset_dir


def read_image(path, mode=cv2.IMREAD_GRAYSCALE):
    result = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), mode)
    if result is None:
        raise ValueError(f"Cannot read image: {path}")
    return result


class Detector:
    def __init__(self, title_threshold=0.78, content_threshold=0.78, assets: Path | None = None):
        root = assets or asset_dir()
        self.models = json.loads((root / "templates.json").read_text(encoding="utf-8"))
        self.title_threshold = title_threshold
        self.content_threshold = content_threshold
        for model in self.models:
            model["title_image"] = read_image(root / model["title_file"])
            model["content_image"] = read_image(root / model["content_file"])

    @staticmethod
    def headers(gray):
        """Find pale, thin, horizontal title strips before template matching."""
        found = []
        for threshold in (220, 205, 235):
            mask = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)[1]
            contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                if w < 130 or h < 4 or h > 65 or w / h < 8:
                    continue
                if any(abs(x-a) < 5 and abs(y-b) < 5 and abs(w-c) < 10
                       for a, b, c, _ in found):
                    continue
                found.append((x, y, w, h))
        return sorted(found, key=lambda r: r[2], reverse=True)[:100]

    @staticmethod
    def patch_score(gray, template, rect, scale, origin):
        dx, dy, _, _ = rect
        th, tw = template.shape
        width, height = max(2, round(tw*scale)), max(2, round(th*scale))
        scaled = cv2.resize(template, (width, height), interpolation=(
            cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC))
        px, py = origin[0] + dx*scale, origin[1] + dy*scale
        pad = max(3, round(5*scale))
        x1, y1 = max(0, round(px)-pad), max(0, round(py)-pad)
        x2, y2 = min(gray.shape[1], round(px)+width+pad), min(gray.shape[0], round(py)+height+pad)
        roi = gray[y1:y2, x1:x2]
        if roi.shape[0] < height or roi.shape[1] < width:
            return 0.0
        values = cv2.matchTemplate(roi, scaled, cv2.TM_CCOEFF_NORMED)
        return float(cv2.minMaxLoc(values)[1])

    def detect(self, frame):
        if frame is None or frame.size == 0 or frame.ndim != 3:
            return Detection()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        best = Detection()
        title_best = Detection()
        for x, y, w, h in self.headers(gray):
            for model in self.models:
                scale = w / model["header_size"][0]
                if not 0.45 <= scale <= 2.5:
                    continue
                if not 0.5 <= h / (model["header_size"][1] * scale) <= 1.8:
                    continue
                title_score = self.patch_score(gray, model["title_image"], model["title_rect"], scale, (x,y))
                if not title_best.title_checked or title_score > title_best.title_score:
                    title_best = Detection(False, model["phase"], None, title_score, 0., True, False)
                if title_score < self.title_threshold:
                    continue
                content_score = self.patch_score(gray, model["content_image"], model["content_rect"], scale, (x,y))
                dx, dy, dw, dh = model["panel_rect"]
                rect = (round(x+dx*scale), round(y+dy*scale), round(dw*scale), round(dh*scale))
                result = Detection(content_score >= self.content_threshold, model["phase"], rect,
                                   title_score, content_score, True, True)
                if not best.content_checked or result.score > best.score:
                    best = result
        return best if best.content_checked else title_best
