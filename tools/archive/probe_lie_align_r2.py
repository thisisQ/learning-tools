"""诊断 3：既然框心抖动 9px/帧、信噪比 <0.5，就看「对齐相减」能不能替代框心判真。

做法：r2 有用户人工标注的 60 帧真身框（g0120~g0179）。
对相邻两帧做相位相关对齐（背景是刚性平移，实测残差 0.2~0.9px）后相减：
  - 跟着背景走的东西（诱饵、岩石）应当相消
  - 自己会动的东西（真身）应当留下残差
指标：真身框内的残差 p99 / 全图其余区域的残差 p99，比值越大越可用。
"""
from __future__ import annotations

import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from core.lie import align_residual


def load_any(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_grab_r2"
    lab = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r2/labels"
    lo, hi = 120, 179
    files = sorted(glob.glob(os.path.join(src, "*.png")))

    rows = []
    prev = None
    for i, p in enumerate(files):
        if i < lo - 1:
            continue
        if i > hi:
            break
        cur = load_any(p)
        if prev is not None:
            r = align_residual(prev, cur, bottom_exclude=0)
            d = r.diff
            h, w = d.shape[:2]
            lp = os.path.join(lab, "g%04d.txt" % i)
            if os.path.exists(lp):
                s = open(lp).read().split()
                if len(s) >= 5:
                    _, cx, cy, bw, bh = [float(v) for v in s[:5]]
                    x0, y0 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
                    x1, y1 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
                    x0, y0 = max(0, x0), max(0, y0)
                    x1, y1 = min(w, x1), min(h, y1)
                    inside = d[y0:y1, x0:x1]
                    mask = np.ones(d.shape[:2], bool)
                    mask[y0:y1, x0:x1] = False
                    outside = d[mask]
                    ys, xs = np.unravel_index(np.argmax(d), d.shape[:2])
                    rows.append((i, r.response, r.shift,
                                 float(np.percentile(inside, 99)), float(inside.max()),
                                 float(np.percentile(outside, 99.5)),
                                 float(np.percentile(outside, 99.9)),
                                 x0 <= xs < x1 and y0 <= ys < y1))
        prev = cur

    a = np.array([[r[1], r[2], r[3], r[4], r[5], r[6], 1.0 if r[7] else 0.0] for r in rows])
    print("帧对 %d（r2，dt≈62ms，真身 7.8px/帧）" % len(rows))
    print("相位相关响应 中位 %.3f  对齐位移 中位 %.2f px" % (np.median(a[:, 0]), np.median(a[:, 1])))
    print()
    print("框内残差 p99      中位 %.2f   p10 %.2f  p90 %.2f" % tuple(
        [np.median(a[:, 2]), np.percentile(a[:, 2], 10), np.percentile(a[:, 2], 90)]))
    print("框外残差 p99.5    中位 %.2f   p10 %.2f  p90 %.2f" % tuple(
        [np.median(a[:, 3]), np.percentile(a[:, 3], 10), np.percentile(a[:, 3], 90)]))
    print("框外残差 p99.9    中位 %.2f" % np.median(a[:, 4]))
    ratio = a[:, 2] / np.maximum(a[:, 3], 1e-3)
    print("框内/框外 比值    中位 %.2f   >1.5 的帧占 %.0f%%"
          % (np.median(ratio), 100 * np.mean(ratio > 1.5)))
    print("全图最大残差落在真身框内：%d/%d 帧（%.0f%%）"
          % (int(a[:, 6].sum()), len(a), 100 * a[:, 6].mean()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
