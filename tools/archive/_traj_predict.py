"""预测核对：把 t vs t+103 的残差当成"两个时刻的目标快照"，验证它们是否同步平移。

已知（帧120 vs 223）：帧120 目标在 (100,203)，帧223 目标在 (644,200)，
位移 544px / 103 帧 = 5.28 px/帧。

若这成立，则对 t = 120+k：
    帧 t     的目标应在 (100 + 5.28k, 203)
    帧 t+103 的目标应在 (644 + 5.28k, 200)
只需检查这两个预测点 ±18px 内是否真有残差峰（且显著高于局部中位）。

对照：同时检查"反方向预测"(100 - 5.28k) 和随机点，看是不是随便哪儿都有峰。
"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import lie

R2 = "logs/lie_grab_r2"
LAG = 103
VX = 544.0 / 103.0        # px/帧
P0_L = (100.0, 203.0)     # 帧120 的位置
P0_R = (644.0, 200.0)     # 帧223 的位置
RAD = 18


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i))


def peak_near(d, cx, cy, rad=RAD):
    """在 (cx,cy) ±rad 内找最大平滑残差，返回 (峰值, 局部中位, 比值, 实际坐标)。"""
    H, W = d.shape
    x0, x1 = int(max(0, cx - rad)), int(min(W, cx + rad + 1))
    y0, y1 = int(max(0, cy - rad)), int(min(H, cy + rad + 1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    sub = d[y0:y1, x0:x1]
    k = sub.max()
    iy, ix = np.unravel_index(sub.argmax(), sub.shape)
    med = float(np.median(d[max(0, y0 - 60):min(H, y1 + 60), max(0, x0 - 60):min(W, x1 + 60)]))
    return float(k), med, float(k / max(0.05, med)), (x0 + ix, y0 + iy)


def main():
    print("预测核对：t vs t+%d，VX=%.2f px/帧" % (LAG, VX))
    print("\n k   帧t     残差mean  resp | 左端点(预测->实测) 峰值/中位 | 右端点(预测->实测) 峰值/中位")
    print("-" * 104)
    hits_l = hits_r = 0
    ctrl_l = ctrl_r = 0
    for k in range(0, 22):
        t = 120 + k
        a, b = load(t), load(t + LAG)
        if a is None or b is None:
            break
        r = lie.align_residual(a, b)
        d = r.diff.copy()
        d[:30, :] = 0; d[-30:, :] = 0; d[:, :30] = 0; d[:, -30:] = 0
        d = cv2.GaussianBlur(d, (0, 0), 2.0)

        plx, ply = P0_L[0] + VX * k, P0_L[1]
        prx, pry = P0_R[0] + VX * k, P0_R[1]
        # 反方向预测作对照（若目标真在向右走，这里不该有系统性的峰）
        clx, cly = P0_L[0] - VX * k, P0_L[1]

        A = peak_near(d, plx, ply)
        B = peak_near(d, prx, pry)
        C = peak_near(d, clx, cly)
        if A is None or B is None:
            continue
        if A[2] > 1.6:
            hits_l += 1
        if B[2] > 1.6:
            hits_r += 1
        if C is not None and C[2] > 1.6:
            ctrl_l += 1
        print("%3d  %3d   %6.2f  %.2f | (%3.0f,%3.0f)->(%3d,%3d) %5.1f/%4.1f=%4.1fx | "
              "(%3.0f,%3.0f)->(%3d,%3d) %5.1f/%4.1f=%4.1fx"
              % (k, t, r.diff.mean(), r.response,
                 plx, ply, A[3][0], A[3][1], A[0], A[1], A[2],
                 prx, pry, B[3][0], B[3][1], B[0], B[1], B[2]))

    n = 22
    print("\n命中率(峰值/中位 > 1.6)：左端点 %d/%d  右端点 %d/%d  反方向对照 %d/%d"
          % (hits_l, n, hits_r, n, ctrl_l, n))


if __name__ == "__main__":
    main()
