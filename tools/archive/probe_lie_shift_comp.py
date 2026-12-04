"""诊断 5：10px 的「抖动」是不是全局的（背景椭圆摆动）？

若背景真在摆动，则**每条轨迹减去同一个全局位移**后应变成直线（残差 ~2px）：
诱饵速度≈0，真身 125~220。
RigidVote 现在用「诱饵群质心」估背景位移，可群永远建不起来 → acc 恒 0，
等于完全没做背景补偿。这里改用 phaseCorrelate 直接测全局位移来验证。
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
from core.lie_track import Cand
from probe_lie_common import REL_TOL, ScreenTracker as RigidVote


def load_any(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def fit_line(h, offx=None, offy=None):
    """h: [(t,x,y)]；offx/offy 为**逐点**累积全局位移（传常数等于没减）。"""
    t = np.array([x[0] for x in h])
    x = np.array([x[1] for x in h])
    y = np.array([x[2] for x in h])
    if offx is not None:
        x = x - np.asarray(offx, dtype=np.float64)
        y = y - np.asarray(offy, dtype=np.float64)
    A = np.stack([t, np.ones(len(t))], axis=1)
    (vx, bx), *_ = np.linalg.lstsq(A, x, rcond=None)
    (vy, by), *_ = np.linalg.lstsq(A, y, rcond=None)
    rx, ry = x - (A @ [vx, bx]), y - (A @ [vy, by])
    return math.hypot(vx, vy), float(np.hypot(rx.std(), ry.std()))


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    ext = sys.argv[3] if len(sys.argv) > 3 else ".bmp"
    dt, imgsz, conf = 0.032, 576, 0.08
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*" + ext)))

    rv = RigidVote(dt_hint=dt)
    acc_x = acc_y = 0.0
    ACC = []            # 每帧的累积全局位移 (ax, ay)
    prev = None
    shifts = []
    stats = []          # (tid, n, 原速度/残差, 补偿后速度/残差)
    live_at = []

    for i, p in enumerate(files):
        t = i * dt
        frame = load_any(p)
        if prev is not None:
            r = align_residual(prev, frame, bottom_exclude=0)
            acc_x += r.dx
            acc_y += r.dy
            shifts.append((r.dx, r.dy))
        prev = frame
        ACC.append((acc_x, acc_y))
        r = m.predict(frame, imgsz=imgsz, conf=conf, verbose=False)[0]
        cands = []
        if r.boxes is not None and len(r.boxes):
            for bb, cf in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
        rv.update(t, cands)
        if i > 42 and i % 20 == 0:
            live_at.append(sum(1 for tr in rv.tracks
                               if abs(tr.t_last - t) < 1e-9 and len(tr.hist) >= 10))

    # 逐点减累积全局位移：acc 数组按下标取，不能只减一个常数（常数不影响斜率/残差）
    for tr in rv.tracks:
        if len(tr.hist) < 15:
            continue
        h = tr.hist
        raw_v, raw_r = fit_line(h)
        idx = [int(round(pt[0] / dt)) for pt in h]
        ox = [ACC[i][0] for i in idx]
        oy = [ACC[i][1] for i in idx]
        comp_v, comp_r = fit_line(h, ox, oy)
        stats.append((tr.tid, len(h), raw_v, raw_r, comp_v, comp_r))

    sh = np.array(shifts)
    mag = np.hypot(sh[:, 0], sh[:, 1])
    print("帧 %d  全局位移/帧 中位 %.2f px  p90 %.2f" % (len(files), np.median(mag), np.percentile(mag, 90)))
    print("同时活着 hist>=10 的轨迹 中位 %.0f" % np.median(live_at))
    print()
    print(" tid  帧数  原速度  原残差 |  补偿后速度  补偿后残差")
    for tid, n, rv_, rr, cv_, cr in sorted(stats, key=lambda s: -s[1])[:12]:
        print(" %3d  %4d  %7.1f  %6.2f |  %9.1f  %8.2f" % (tid, n, rv_, rr, cv_, cr))
    if stats:
        a = np.array([[s[3], s[5]] for s in stats])
        print()
        print("残差 std：补偿前 中位 %.2f  →  补偿后 中位 %.2f" % (
            np.median(a[:, 0]), np.median(a[:, 1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
