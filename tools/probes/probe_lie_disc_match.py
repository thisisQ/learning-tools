"""诊断 8：把匹配搬到**石盘坐标**里做，门限 18px，不用 NCC、不用刚体投票。

前七轮已经排除：刚体相对位移方差（噪声 10px）、对齐相减（0/60）、
EMA 背景（0/60）、NCC 模板（粘背景）、占用图离群点（随机跳）。

这一轮的假设：churn 的根因是「在屏幕坐标里匹配，门限要给到 55px 才够」，
于是垃圾框能把真轨迹抢走。**减掉背景位移后**，真身每帧只走 4px、诱饵 0px，
门限给 18px 就绰绰有余，垃圾框抢不动。YOLO 出什么就用什么，不加别的。
"""
from __future__ import annotations

import glob
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from core.lie import align_residual
from core.lie_track import Cand, hungarian, track_disc_speed


class T:
    __slots__ = ("tid", "qx", "qy", "t0", "tl", "n", "hist", "cx", "cy", "qhist")

    def __init__(self, tid, qx, qy, t):
        self.tid, self.qx, self.qy = tid, qx, qy
        self.t0 = self.tl = t
        self.n = 1
        self.hist = [(t, qx, qy)]
        self.qhist = self.hist
        self.cx = self.cy = 0.0


def run(gate=18.0, sep=45.0, max_miss=10, dt=0.032, limit=0):
    from ultralytics import YOLO
    m = YOLO("logs/lie_runs/lie_synth_v3/weights/best.pt")
    files = sorted(glob.glob("logs/lie_grab_r3/*.bmp"))
    if limit:
        files = files[:limit]
    prev = None
    ax = ay = 0.0
    tracks = []
    nid = 0
    spd_hist = []

    for i, p in enumerate(files):
        t = i * dt
        fr = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)
        if prev is not None:
            r = align_residual(prev, fr, bottom_exclude=0)
            ax += r.dx
            ay += r.dy
        prev = fr
        rr = m.predict(fr, imgsz=576, conf=0.08, verbose=False)[0]
        qs = []
        if rr.boxes is not None and len(rr.boxes):
            for bb, cf in zip(rr.boxes.xyxy.tolist(), rr.boxes.conf.tolist()):
                qs.append(((bb[0] + bb[2]) / 2 - ax, (bb[1] + bb[3]) / 2 - ay, float(cf)))

        live = [tr for tr in tracks if t - tr.tl <= dt * (max_miss + 1)]
        if live and qs:
            C = np.full((len(live), len(qs)), 1e6)
            for a, tr in enumerate(live):
                for b, (qx, qy, cf) in enumerate(qs):
                    d = math.hypot(qx - tr.qx, qy - tr.qy)
                    if d <= gate:
                        C[a, b] = d
            hit = set()
            for a, b in hungarian(C):
                if C[a, b] >= 1e5:
                    continue
                tr = live[a]
                qx, qy, cf = qs[b]
                tr.qx, tr.qy = qx, qy
                tr.tl = t
                tr.n += 1
                tr.hist.append((t, qx, qy))
                if len(tr.hist) > 12:
                    tr.hist.pop(0)
                hit.add(b)
            for b, (qx, qy, cf) in enumerate(qs):
                if b in hit:
                    continue
                if any(math.hypot(qx - tr.qx, qy - tr.qy) < sep for tr in live):
                    continue
                tracks.append(T(nid, qx, qy, t))
                nid += 1
        else:
            for qx, qy, cf in qs:
                if any(math.hypot(qx - tr.qx, qy - tr.qy) < sep for tr in tracks):
                    continue
                tracks.append(T(nid, qx, qy, t))
                nid += 1
        tracks = [tr for tr in tracks if t - tr.tl <= dt * (max_miss + 1)]
        if i > 45:
            spd_hist.append(sorted([track_disc_speed(tr) for tr in tracks], reverse=True)[:3])

    made = nid
    arr = np.array(spd_hist)
    top = arr[:, 0]
    print("gate %.0f sep %.0f：建过 %d 条  末帧存活 %d  成熟 %d"
          % (gate, sep, made, len(tracks),
             sum(1 for tr in tracks if t - tr.t0 >= 0.4)))
    print("  每帧最快轨迹速度：中位 %.0f  落在 125~220 的帧占 %.0f%%  >80 占 %.0f%%"
          % (np.median(top), 100 * np.mean((top >= 125) & (top <= 220)),
             100 * np.mean(top > 80)))
    print("  每帧第 2 快：中位 %.0f   第 3 快：中位 %.0f"
          % (np.median(arr[:, 1]), np.median(arr[:, 2])))
    return made


if __name__ == "__main__":
    for g in (12.0, 18.0, 26.0):
        run(gate=g)
        print()
