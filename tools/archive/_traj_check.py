"""用 t vs t+103 的过零帧对，把整段目标轨迹连出来。

原理：背景摆动周期 103 帧，t 与 t+103 的背景几乎完全重合（实测 120vs327 NCC=1.000），
相减后只剩"独立运动的东西"。目标以 ~108px/s 匀速平移，所以每个 t 都能炸出它当时的位置。

r2 有 364 帧 -> t 取 17..220 共 204 对，若轨迹连续成直线，即为铁证。
"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import lie

R2 = "logs/lie_grab_r2"
LAG = 103              # 一个摆动周期


def load(i):
    p = os.path.join(R2, "g%04d.png" % i)
    return cv2.imread(p)


def main():
    n = len([f for f in os.listdir(R2) if f.endswith(".png")])
    print("r2 共 %d 帧，取 t=%d..%d 与 t+%d 配对" % (n, 17, n - LAG - 1, LAG))
    rows = []
    for t in range(17, n - LAG, 1):
        a = load(t)
        b = load(t + LAG)
        if a is None or b is None:
            continue
        r = lie.align_residual(a, b)
        if r.response < 0.45:
            continue
        d = r.diff.copy()
        # 裁边框：warp 与 UI 边框的伪影
        d[:30, :] = 0
        d[-30:, :] = 0
        d[:, :30] = 0
        d[:, -30:] = 0
        dd = cv2.GaussianBlur(d, (0, 0), 2.0)
        thr = np.percentile(dd[dd > 0], 98.5)
        m = (dd > thr).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        ncc_, lab, st, cent = cv2.connectedComponentsWithStats(m, 8)
        blobs = [(int(st[k, 4]), float(cent[k][0]), float(cent[k][1]))
                 for k in range(1, ncc_) if st[k, 4] >= 800]
        blobs.sort(reverse=True)
        rows.append((t, r.dx, r.dy, r.response, r.diff.mean(), blobs[:3]))

    print("\n帧   shift(resp)  残差mean   最大块(面积,cx,cy) 前2")
    print("-" * 82)
    for t, dx, dy, resp, mean, bl in rows:
        s = "(%5.2f,%5.2f) %.2f" % (dx, dy, resp)
        b1 = "%5d@(%3.0f,%3.0f)" % bl[0] if len(bl) > 0 else "        -     "
        b2 = "%5d@(%3.0f,%3.0f)" % bl[1] if len(bl) > 1 else "        -     "
        print("%3d  %s  %6.2f   %s  %s" % (t, s, mean, b1, b2))

    # 只保留最大块，串成轨迹，看是否单调向西/东移动
    print("\n=== 最大块中心轨迹（应随 t 单调平移）===")
    pts = [(t, bl[0][1], bl[0][2]) for t, dx, dy, resp, mean, bl in rows if bl]
    if len(pts) >= 5:
        ts = np.array([p[0] for p in pts], float)
        xs = np.array([p[1] for p in pts], float)
        ys = np.array([p[2] for p in pts], float)
        # 线性回归 vx, vy
        A = np.vstack([ts, np.ones_like(ts)]).T
        (kx, bx), res_x = np.linalg.lstsq(A, xs, rcond=None)[0], None
        (ky, by) = np.linalg.lstsq(A, ys, rcond=None)[0]
        pred_x = kx * ts + bx
        pred_y = ky * ts + by
        res = np.hypot(xs - pred_x, ys - pred_y)
        fps = 364 / 22.0
        print("  样本 %d 个（t=%d..%d）" % (len(pts), int(ts.min()), int(ts.max())))
        print("  vx = %+.3f px/帧  ->  %+.0f px/s (按 %.1f fps)" % (kx, kx * fps, fps))
        print("  vy = %+.3f px/帧  ->  %+.0f px/s" % (ky, ky * fps))
        print("  轨迹拟合残差: mean %.1f px  p50 %.1f  max %.1f" %
              (res.mean(), np.median(res), res.max()))
        print("  前 8 个点: %s" % [(int(t), int(x), int(y)) for t, x, y in pts[:8]])
        print("  后 8 个点: %s" % [(int(t), int(x), int(y)) for t, x, y in pts[-8:]])

        # 叠一张轨迹图
        canvas = cv2.cvtColor(load(150), cv2.COLOR_BGR2GRAY)
        canvas = cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)
        canvas = (canvas * 0.45).astype(np.uint8)
        for t, x, y in pts:
            c = (int(120 + 135 * (t - ts.min()) / max(1, ts.max() - ts.min())), 255 - int(120 * (t - ts.min()) / max(1, ts.max() - ts.min())), 255)
            cv2.circle(canvas, (int(x), int(y)), 3, c, -1)
        cv2.line(canvas, (int(kx * ts.min() + bx), int(ky * ts.min() + by)),
                 (int(kx * ts.max() + bx), int(ky * ts.max() + by)), (0, 255, 0), 1)
        cv2.imwrite("logs/lie_traj.png", canvas)
        print("  已存 logs/lie_traj.png")


if __name__ == "__main__":
    main()
