"""诊断 2：诱饵群到底是「纯平移」「刚体旋转+平移」还是「各自独立运动」。

背景：RigidVote 用「两两相对位移向量 std ≤ 5px」判刚体，r3 实测中位 24.4px、
只有 0.8% 配对达标 → 星座网 0%。但框宽 123px、hist 中位 16 帧，身份不差。
所以更可能是**运动模型错了**，不是跟踪坏了。

三种模型的判别量（对每条成熟轨迹的 hist 窗口）：
  A 纯平移      : 相对位移向量恒定  → std(dx,dy) 小
  B 刚体旋转+平移: 两两距离恒定、向量方向可变 → std(|d|) 小，向量 std 大
  C 独立运动    : 两者都大

另外用 Umeyama 拟合相邻帧全部成熟点（只旋转+平移），报残差与内点数。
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


def umeyama_rt(src, dst):
    """2D 相似变换（旋转+平移，不缩放）最小二乘；返回 (R, t, rms)。"""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s0, d0 = src - mu_s, dst - mu_d
    H = s0.T @ d0
    U, _, Vt = np.linalg.svd(H)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = Vt.T @ U.T
    t = mu_d - R @ mu_s
    res = dst - (src @ R.T + t)
    return R, t, float(np.sqrt((res ** 2).sum(1).mean()))


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    ext = sys.argv[3] if len(sys.argv) > 3 else ".bmp"
    dt, imgsz, conf = 0.032, 576, 0.08
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*" + ext)))
    rv = RigidVote(dt_hint=dt)

    vec_sd, dist_rel_sd = [], []   # A vs B
    rot_deg, um_rms, um_in = [], [], []

    for i, p in enumerate(files):
        t = i * dt
        frame = load_any(p)
        r = m.predict(frame, imgsz=imgsz, conf=conf, verbose=False)[0]
        cands = []
        if r.boxes is not None and len(r.boxes):
            for bb, cf in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
        s = rv.update(t, cands)
        if i < 42:
            continue
        mat = [tr for tr in rv.tracks if t - tr.t0 >= MATURE_SEC and len(tr.hist) >= 8]
        idx = list(range(len(mat)))
        for a in range(len(mat)):
            for b in range(a + 1, len(mat)):
                A = {round(h[0], 4): (h[1], h[2]) for h in mat[a].hist}
                B = {round(h[0], 4): (h[1], h[2]) for h in mat[b].hist}
                com = sorted(set(A) & set(B))
                if len(com) < 8:
                    continue
                rel = np.array([[A[k][0] - B[k][0], A[k][1] - B[k][1]] for k in com])
                vec_sd.append(float(np.hypot(rel[:, 0].std(), rel[:, 1].std())))
                d = np.hypot(rel[:, 0], rel[:, 1])
                md = d.mean()
                if md > 15:      # 太近的两点方向噪声大，只看有间距的配对
                    dist_rel_sd.append(float(d.std() / md))

        # 相邻两帧的 Umeyama：用 t 与 t-dt 都在 hist 里的点
        cur, prev, ids = [], [], []
        for k, tr in enumerate(mat):
            if len(tr.hist) >= 2 and abs(tr.hist[-1][0] - t) < 1e-9:
                cur.append(tr.hist[-1][1:])
                prev.append(tr.hist[-2][1:])
                ids.append(k)
        if len(cur) >= 3:
            P, Q = np.array(prev), np.array(cur)
            R, tr_, rms = umeyama_rt(P, Q)
            rot_deg.append(math.degrees(math.atan2(R[1, 0], R[0, 0])))
            um_rms.append(rms)
            # 内点：残差 <= 3px
            res = np.linalg.norm(Q - (P @ R.T + tr_), axis=1)
            um_in.append(int((res <= 3.0).sum()))

    def P(a, q):
        return float(np.percentile(a, q)) if a else float("nan")

    print("帧数 %d（跳过前 42 帧成熟期）" % len(files))
    print()
    print("A 相对位移**向量** std ：中位 %.2f  p30 %.2f  p90 %.2f   (现判据 REL_TOL=5)"
          % (np.median(vec_sd), P(vec_sd, 30), P(vec_sd, 90)))
    print("B 两两**距离**相对变化 ：中位 %.3f  p30 %.3f  p90 %.3f  (0 表示距离恒定=刚体)"
          % (np.median(dist_rel_sd), P(dist_rel_sd, 30), P(dist_rel_sd, 90)))
    print("   距离变化 <1%% 的配对占比 %.1f%%   <2%% 占比 %.1f%%"
          % (100 * np.mean(np.array(dist_rel_sd) < 0.01),
             100 * np.mean(np.array(dist_rel_sd) < 0.02)))
    print()
    print("Umeyama(旋转+平移) 帧间残差 rms：中位 %.2f px  p90 %.2f px"
          % (np.median(um_rms), P(um_rms, 90)))
    print("帧间旋转角：中位 %.2f°/帧  p90 %.2f°/帧  → 折算 %.0f°/s (自旋 spec 55~85)"
          % (np.median(rot_deg), P(rot_deg, 90), np.median(rot_deg) / dt))
    print("内点(残差<=3px) 个数：中位 %.0f  最大 %d" % (np.median(um_in), max(um_in) if um_in else 0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
