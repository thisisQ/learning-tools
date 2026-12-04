"""诊断 4：9px/帧 的「抖动」到底是检测器噪声，还是把多条目标混进了一条轨迹。

对每条活够长的轨迹，用 hist 拟合 x(t)、y(t) 的直线：
  - 残差 std = 检测噪声（若 ~2px，说明框其实很稳，问题在别处）
  - 斜率     = 该轨迹速度（诱饵 ≈0，真身 125~220）
再看「同一时刻 6 条干净轨迹」是否同时存在。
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


def fit(tr):
    h = np.array([[x[0], x[1], x[2]] for x in tr.hist], dtype=np.float64)
    A = np.stack([h[:, 0], np.ones(len(h))], axis=1)
    cx, *_ = np.linalg.lstsq(A, h[:, 1], rcond=None)
    cy, *_ = np.linalg.lstsq(A, h[:, 2], rcond=None)
    rx = h[:, 1] - A @ cx
    ry = h[:, 2] - A @ cy
    spd = math.hypot(cx[0], cy[0])
    return spd, float(np.hypot(rx.std(), ry.std())), len(h)


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    ext = sys.argv[3] if len(sys.argv) > 3 else ".bmp"
    dt, imgsz, conf = 0.032, 576, 0.08
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*" + ext)))
    rv = RigidVote(dt_hint=dt)

    recs = []
    per_frame_clean = []
    for i, p in enumerate(files):
        t = i * dt
        frame = load_any(p)
        r = m.predict(frame, imgsz=imgsz, conf=conf, verbose=False)[0]
        cands = []
        if r.boxes is not None and len(r.boxes):
            for bb, cf in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
        rv.update(t, cands)
        if i % 50 == 0 and i > 42:
            # 此刻仍在更新、且 hist>=10 的轨迹
            live = [tr for tr in rv.tracks if abs(tr.t_last - t) < 1e-9 and len(tr.hist) >= 10]
            per_frame_clean.append((len(live),
                                    sum(1 for tr in live if fit(tr)[1] <= 2.5)))

    for tr in rv.tracks:
        if len(tr.hist) >= 15:
            spd, res, n = fit(tr)
            recs.append((tr.tid, n, spd, res))

    recs.sort(key=lambda r: -r[1])
    print("总轨迹 %d，活够 15 帧的 %d 条" % (len(rv.tracks), len(recs)))
    print()
    print(" tid  帧数  速度px/s  直线拟合残差std px")
    for tid, n, spd, res in recs[:18]:
        print(" %3d  %4d  %8.1f  %8.2f" % (tid, n, spd, res))
    print()
    a = np.array([[r[2], r[3]] for r in recs])
    print("拟合残差 std：中位 %.2f  p10 %.2f  p90 %.2f" % (
        np.median(a[:, 1]), np.percentile(a[:, 1], 10), np.percentile(a[:, 1], 90)))
    print("速度 >80 的轨迹 %d 条；<20 的 %d 条" % (
        int((a[:, 0] > 80).sum()), int((a[:, 0] < 20).sum())))
    q = np.array(per_frame_clean)
    if len(q):
        print("抽样帧：同时活着 hist>=10 的轨迹 中位 %.0f，其中残差<=2.5px 的 中位 %.0f"
              % (np.median(q[:, 0]), np.median(q[:, 1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
