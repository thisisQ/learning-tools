# -*- coding: utf-8 -*-
"""YOLO 后端对拍：同一批实机帧，前后端各跑一遍，比命中数 / 框重合 / 单批耗时。

为什么以**模板后端**为参照而不是人工标注：
模板后端在本图跑了两个月的实机，它的框位置是可信的（只是慢、且会漏检）。
所以口径分成两种：
- 「模板也检出的目标」→ 算 IoU 和类别一致率，这是**精度**；
- 「只有 YOLO 检出的框」→ 单独统计，**不算错**（模板漏检是已知缺陷），
  要不要算误报只能看可视化图，脚本不替人下结论。

用法：
    python tools/probe_yolo.py                        # 默认跑 logs/_yolo_bg/raw_*.png
    python tools/probe_yolo.py --frames logs/_live --limit 20
    python tools/probe_yolo.py --yolo-only            # 只量 YOLO 自己的耗时
"""
from __future__ import annotations

import argparse
import glob
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core.config import load
from core.mobs import imread_any, imwrite_any


def _iou(a, b) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    iw, ih = x2 - x1, y2 - y1
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    return inter / float(aw * ah + bw * bh - inter)


def _pct(v, q):
    if not v:
        return 0.0
    s = sorted(v)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="logs/_yolo_bg/raw_*.png")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--yolo-only", action="store_true")
    ap.add_argument("--save", default="logs/_yolo_probe")
    ap.add_argument("--iou", type=float, default=0.30, help="算「同一个目标」的 IoU 下限")
    args = ap.parse_args()

    cfg = load()
    files = sorted(glob.glob(args.frames)) if not os.path.isdir(args.frames) \
        else sorted(glob.glob(os.path.join(args.frames, "*.png")))
    if args.limit:
        files = files[:args.limit]
    if not files:
        raise SystemExit("没有帧：%s" % args.frames)
    print("[帧] %d 张" % len(files))

    from core.yolo_matcher import YoloMatcher
    ym = YoloMatcher(cfg)
    print("[yolo] %s" % ym.info())

    tm = None
    if not args.yolo_only:
        from core.matcher import Matcher
        tm = Matcher(cfg, only={t.mob_id for t in ym.templates})
        print("[tpl ] %s" % tm.info())

    os.makedirs(args.save, exist_ok=True)
    y_ms, t_ms = [], []
    y_hits, t_hits = [], []
    matched, yolo_extra, tpl_extra, cls_same = 0, 0, 0, 0
    ious = []

    for i, p in enumerate(files):
        im = imread_any(p)
        if im is None:
            continue
        frame = np.ascontiguousarray(im[:, :, :3])
        r_y = ym.detect(frame)
        y_ms.append(r_y.total_ms)
        y_hits.append(len(r_y.detections))

        if tm is not None:
            r_t = tm.detect(frame)
            t_ms.append(r_t.total_ms)
            t_hits.append(len(r_t.detections))
            used = set()
            for d in r_y.detections:
                best, bi = 0.0, -1
                for k, e in enumerate(r_t.detections):
                    if k in used:
                        continue
                    v = _iou(d.box, e.box)
                    if v > best:
                        best, bi = v, k
                if best >= args.iou and bi >= 0:
                    used.add(bi)
                    matched += 1
                    ious.append(best)
                    if d.mob_id == r_t.detections[bi].mob_id:
                        cls_same += 1
            yolo_extra += len(r_y.detections) - len(used)
            tpl_extra += len(r_t.detections) - len(used)

            vis = frame.copy()
            for e in r_t.detections:
                x, y, w, h = e.box
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 200, 0), 1)
            for d in r_y.detections:
                x, y, w, h = d.box
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 0, 255), 1)
                cv2.putText(vis, "%d %.2f" % (d.mob_id % 10000, d.score),
                            (x, max(9, y - 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.32,
                            (0, 0, 255), 1, cv2.LINE_AA)
            cv2.putText(vis, "red=YOLO %.0fms  green=TPL %.0fms"
                        % (r_y.total_ms, r_t.total_ms), (8, 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
            imwrite_any(os.path.join(args.save, "cmp_%03d.png" % i), vis)
        else:
            vis = frame.copy()
            for d in r_y.detections:
                x, y, w, h = d.box
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 0, 255), 1)
            imwrite_any(os.path.join(args.save, "yolo_%03d.png" % i), vis)

    print("\n==== YOLO ====")
    print("命中/帧 中位 %.1f 合计 %d" % (statistics.median(y_hits), sum(y_hits)))
    print("耗时 ms 中位 %.1f  p95 %.1f  最大 %.1f"
          % (statistics.median(y_ms), _pct(y_ms, 0.95), max(y_ms)))
    if tm is not None:
        print("\n==== 模板（对照）====")
        print("命中/帧 中位 %.1f 合计 %d" % (statistics.median(t_hits), sum(t_hits)))
        print("耗时 ms 中位 %.1f  p95 %.1f  最大 %.1f"
              % (statistics.median(t_ms), _pct(t_ms, 0.95), max(t_ms)))
        print("\n==== 对拍（IoU>=%.2f 算同一目标）====" % args.iou)
        print("两边都有 %d 个 | 框 IoU 中位 %.3f | 类别一致 %d/%d（%.1f%%）"
              % (matched, statistics.median(ious) if ious else 0.0,
                 cls_same, matched, 100.0 * cls_same / max(1, matched)))
        print("仅 YOLO 有 %d 个（模板漏检 or YOLO 误报，需看 cmp_*.png）" % yolo_extra)
        print("仅模板有 %d 个（YOLO 漏检）" % tpl_extra)
        print("\n提速：%.1f ms → %.1f ms（%.1f 倍）"
              % (statistics.median(t_ms), statistics.median(y_ms),
                 statistics.median(t_ms) / max(1e-6, statistics.median(y_ms))))
    print("\n[图] %s" % args.save)


if __name__ == "__main__":
    main()
