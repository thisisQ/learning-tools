"""一次性诊断：为什么 RigidVote 在 r3 真帧上 group 恒为 0。

只读探针（tools/_*.py 已被 gitignore）。打印：
  - YOLO 框尺寸分布（是不是碎块）
  - 轨迹数 / 成熟数 / hist 长度分布（身份是否稳）
  - 两两相对位移 std 的分布（REL_TOL=5 是否根本达不到）
  - 每帧最大团大小
"""
from __future__ import annotations

import glob
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from core.lie_track import MATURE_SEC, Cand
from probe_lie_common import REL_TOL, ScreenTracker as RigidVote


def load_any(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def pairwise_sd(cand):
    n = len(cand)
    out = []
    for i in range(n):
        for j in range(i + 1, n):
            a = {round(h[0], 4): (h[1], h[2]) for h in cand[i].hist}
            b = {round(h[0], 4): (h[1], h[2]) for h in cand[j].hist}
            common = sorted(set(a) & set(b))
            if len(common) < 6:
                continue
            rel = np.array([[a[k][0] - b[k][0], a[k][1] - b[k][1]] for k in common])
            out.append(float(np.hypot(rel[:, 0].std(), rel[:, 1].std())))
    return out


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    ext = sys.argv[3] if len(sys.argv) > 3 else ".bmp"
    dt = 0.032
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*" + ext)))

    rv = RigidVote(dt_hint=dt)
    ws, hs = [], []
    sds, cliques = [], []
    ntr, nmat = [], []
    hist_at_mature = []

    for i, p in enumerate(files):
        t = i * dt
        frame = load_any(p)
        r = m.predict(frame, imgsz=576, conf=0.08, verbose=False)[0]
        cands = []
        if r.boxes is not None and len(r.boxes):
            for bb, cf in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
                ws.append(bb[2] - bb[0])
                hs.append(bb[3] - bb[1])
        s = rv.update(t, cands)
        ntr.append(len(rv.tracks))
        mat = [tr for tr in rv.tracks if t - tr.t0 >= MATURE_SEC]
        nmat.append(len(mat))
        if i > 40:
            cand = [tr for tr in mat if len(tr.hist) >= 8]
            hist_at_mature.extend(len(tr.hist) for tr in mat)
            sds.extend(pairwise_sd(cand))
            cliques.append(len(s["group"]))

    def pct(a, q):
        return float(np.percentile(a, q)) if a else float("nan")

    print("帧数 %d  dt=%.3f" % (len(files), dt))
    print("框宽 中位 %.1f  p10 %.1f  p90 %.1f   (人工标注真机标准 133)"
          % (np.median(ws), pct(ws, 10), pct(ws, 90)))
    print("框高 中位 %.1f  p10 %.1f  p90 %.1f" % (np.median(hs), pct(hs, 10), pct(hs, 90)))
    print("轨迹数/帧 中位 %.0f  p90 %.0f  峰值 %d" % (np.median(ntr), pct(ntr, 90), max(ntr)))
    print("成熟轨迹/帧 中位 %.0f  p90 %.0f" % (np.median(nmat), pct(nmat, 90)))
    print("成熟轨迹 hist 长度 中位 %.0f  p10 %.0f  p90 %.0f"
          % (np.median(hist_at_mature), pct(hist_at_mature, 10), pct(hist_at_mature, 90)))
    print("两两相对位移 std：样本 %d  中位 %.2f  p10 %.2f  p30 %.2f  p90 %.2f  (REL_TOL=%.1f)"
          % (len(sds), np.median(sds), pct(sds, 10), pct(sds, 30), pct(sds, 90), REL_TOL))
    print("小于 REL_TOL 的配对占比 %.1f%%" % (100.0 * np.mean(np.array(sds) <= REL_TOL)))
    print("group 大小 中位 %.0f  >=3 的帧占 %.1f%%"
          % (np.median(cliques), 100.0 * np.mean(np.array(cliques) >= 3)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
