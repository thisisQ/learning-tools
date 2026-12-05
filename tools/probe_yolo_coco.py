"""YOLO 路线前置验证：COCO 通用检测器在这批测谎素材上能不能检出「像物体」的东西。

不看类别对不对，只看「有没有框」。若通用模型在 TRACK 帧上 0 框，说明这些帧里
不存在 object-like 结构，任何单帧检测器都无从学起。

用法
----
PYTHONPATH=. python tools/probe_yolo_coco.py --dir logs/lie_yolo_all/images --weights yolo11n.pt
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
from collections import Counter

import cv2
import numpy as np


def imread_u(path: str):
    buf = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/lie_yolo_all/images")
    ap.add_argument("--weights", default="yolo11n.pt")
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--conf", type=float, default=0.25)
    a = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(a.weights)

    files = sorted(glob.glob(os.path.join(a.dir, "**", "*.jpg"), recursive=True))
    if not files:
        raise SystemExit("没有图片：%s" % a.dir)
    print("待检 %d 张，weights=%s imgsz=%d conf=%.2f" % (len(files), a.weights, a.imgsz, a.conf))

    agg = {}
    for k, p in enumerate(files):
        im = imread_u(p)
        if im is None:
            continue
        phase = "track" if "_track_" in p else "count"
        r = model.predict(im, imgsz=a.imgsz, conf=a.conf, iou=0.45, verbose=False)[0]
        n = 0 if r.boxes is None else len(r.boxes)
        confs = [] if n == 0 else r.boxes.conf.cpu().numpy().tolist()
        cls = [] if n == 0 else [model.names[int(c)] for c in r.boxes.cls.cpu().numpy()]
        d = agg.setdefault(phase, {"n": 0, "with_box": 0, "boxes": 0, "maxconf": 0.0,
                                   "cls": Counter(), "conf_all": []})
        d["n"] += 1
        d["boxes"] += n
        d["with_box"] += 1 if n else 0
        d["conf_all"] += confs
        if confs:
            d["maxconf"] = max(d["maxconf"], max(confs))
        d["cls"].update(cls)
        if (k + 1) % 25 == 0:
            print("  ... %d/%d" % (k + 1, len(files)))
            sys.stdout.flush()

    print("\n  阶段    张数  有框张数  框总数  框/张  最高conf  中位conf")
    for phase in ("count", "track"):
        d = agg.get(phase)
        if not d:
            continue
        med = float(np.median(d["conf_all"])) if d["conf_all"] else 0.0
        print("  %-6s %5d %8d(%4.0f%%) %7d %6.2f %8.2f %8.2f"
              % (phase.upper(), d["n"], d["with_box"],
                 100.0 * d["with_box"] / d["n"], d["boxes"],
                 d["boxes"] / d["n"], d["maxconf"], med))
        if d["cls"]:
            print("         类别分布：%s" % d["cls"].most_common(5))

    print("\n  判读：TRACK 段若 0 框 → 单帧里没有 object-like 结构，YOLO 无正样本可学。")


if __name__ == "__main__":
    main()
