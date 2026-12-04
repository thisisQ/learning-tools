"""诊断 7：不跟踪，只统计「石盘坐标占用图」。

思路：诱饵在石盘坐标系里**位置固定**，所以它们会在同一格反复被检测到，形成
持久峰；真身一直在走，永远留不住。于是：
  密度图 D（8px 网格，指数衰减）+ 持久峰 = 诱饵 / 岩石特征点
  本帧离所有持久峰最远的那个检测 = 真身候选
完全不需要帧间身份，也就不会被 591 条轨迹那种抖动拖死。

验证：这个「离群点」的帧间位移是否平滑（真身 4px/帧 @32fps），
      以及它的石盘速度是否落在 125~220。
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


def load_any(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


CELL = 8.0
DECAY = 0.965
PEAK_REL = 0.35        # 峰阈值 = 全局最大密度 × 该系数
PEAK_MIN = 0.6         # 归一化后至少这么高


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    ext = sys.argv[3] if len(sys.argv) > 3 else ".bmp"
    dt = 0.032
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*" + ext)))
    H, W = load_any(files[0]).shape[:2]
    GW, GH = int(W / CELL) + 2, int(H / CELL) + 2
    D = np.zeros((GH, GW), np.float32)
    prev = None
    ax = ay = 0.0
    trail = []          # (t, qx, qy, 距离最近峰的距离)
    for i, p in enumerate(files):
        t = i * dt
        fr = load_any(p)
        if prev is not None:
            r = align_residual(prev, fr, bottom_exclude=0)
            ax += r.dx
            ay += r.dy
        prev = fr
        rr = m.predict(fr, imgsz=576, conf=0.08, verbose=False)[0]
        pts = []
        if rr.boxes is not None and len(rr.boxes):
            for bb in rr.boxes.xyxy.tolist():
                qx = (bb[0] + bb[2]) / 2 - ax
                qy = (bb[1] + bb[3]) / 2 - ay
                pts.append((qx, qy))
        for qx, qy in pts:
            cx, cy = int(qx / CELL), int(qy / CELL)
            if 0 <= cy < GH and 0 <= cx < GW:
                D[cy, cx] += 1.0
        D *= DECAY
        if i < 45 or not pts:
            continue
        mx = float(D.max())
        if mx <= 0:
            continue
        peaks = (D > max(PEAK_REL * mx, PEAK_MIN))
        ys, xs = np.nonzero(peaks)
        pk = np.stack([xs * CELL + CELL / 2, ys * CELL + CELL / 2], 1) if len(xs) else np.zeros((0, 2))
        best, bd = None, -1.0
        for qx, qy in pts:
            d = float(np.min(np.hypot(pk[:, 0] - qx, pk[:, 1] - qy))) if len(pk) else 999.0
            if d > bd:
                best, bd = (qx, qy), d
        trail.append((t, best[0], best[1], bd))

    if len(trail) < 10:
        print("样本太少")
        return 0
    a = np.array(trail)
    stp = np.hypot(np.diff(a[:, 1]), np.diff(a[:, 2]))
    spd = np.hypot(np.diff(a[:, 1]), np.diff(a[:, 2])) / dt
    print("帧 %d，离群点样本 %d" % (len(files), len(trail)))
    print("离群点距最近持久峰：中位 %.0f px  p10 %.0f  p90 %.0f"
          % (np.median(a[:, 3]), np.percentile(a[:, 3], 10), np.percentile(a[:, 3], 90)))
    print("逐帧位移：中位 %.1f px  p90 %.1f  （真身约 4.0，诱饵约 0）"
          % (np.median(stp), np.percentile(stp, 90)))
    print("瞬时速度：中位 %.0f px/s  p90 %.0f  （真身 125~220）"
          % (np.median(spd), np.percentile(spd, 90)))
    # 净位移速度：用 12 帧窗口
    w = 12
    net = []
    for k in range(0, len(a) - w):
        d = math.hypot(a[k + w, 1] - a[k, 1], a[k + w, 2] - a[k, 2])
        net.append(d / (w * dt))
    if net:
        print("12 帧窗口净速度：中位 %.0f px/s  p10 %.0f  p90 %.0f"
              % (np.median(net), np.percentile(net, 10), np.percentile(net, 90)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
