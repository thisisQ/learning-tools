"""判决：同一位置在三个摆动周期里，是否只有一个周期离群。

原理：背景是 5.15s 周期摆动，帧 120 / 223 / 327 是相邻两个整周期
（+103 / +207 帧），同位置应当看到**同一块岩石**。
若某位置某周期被折射体压过，那一帧就会离群，另外两帧互相相似。

  (100,203) 假设帧120 有目标  -> 120 离群，223 与 327 相似
  (644,200) 假设帧223 有目标  -> 223 离群，120 与 327 相似
  (其余位置)                  -> 三者都相似

只读 logs/lie_grab_r2。
"""
import os
import sys

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
FRAMES = [120, 223, 327]     # 相邻两个整周期
HALF = 65
ZOOM = 3
SIGMA = 9.0


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i), 0).astype(np.float32)


def bandpass(g):
    return g - cv2.GaussianBlur(g, (0, 0), SIGMA)


def patch(g, cx, cy):
    x0, y0 = max(0, cx - HALF), max(0, cy - HALF)
    return g[y0:y0 + 2 * HALF, x0:x0 + 2 * HALF]


def ncc(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).sum() / max(1e-6, np.sqrt((a * a).sum() * (b * b).sum())))


def to_u8(x):
    """带通浮点 -> 0..255，按该 patch 自身 2/98 分位拉伸。"""
    lo, hi = np.percentile(x, 2), np.percentile(x, 98)
    return np.clip((x - lo) / max(1e-6, hi - lo) * 255, 0, 255).astype(np.uint8)


def tile(img, txt):
    x = cv2.resize(img, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC)
    if x.ndim == 2:
        x = cv2.cvtColor(x, cv2.COLOR_GRAY2BGR)
    cv2.rectangle(x, (0, 0), (x.shape[1] - 1, 18), (0, 0, 0), -1)
    cv2.putText(x, txt, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    return x


def main():
    G = {i: load(i) for i in FRAMES}
    print("已载入帧 %s" % FRAMES)
    POS = {"A_left(100,203)": (100, 203),
           "B_right(644,200)": (644, 200),
           "C_ctrl(370,330)": (370, 330),      # 对照：石盘下方，假设无目标
           "D_ctrl(200,120)": (200, 120)}      # 对照：左上

    rows = []
    print("\n位置                 120vs223  120vs327  223vs327   离群帧(最低者)")
    print("-" * 74)
    for name, (cx, cy) in POS.items():
        p = {i: bandpass(patch(G[i], cx, cy)) for i in FRAMES}
        a, b, c = (ncc(p[FRAMES[0]], p[FRAMES[1]]),
                   ncc(p[FRAMES[0]], p[FRAMES[2]]),
                   ncc(p[FRAMES[1]], p[FRAMES[2]]))
        # 每帧与另两帧的平均相似度
        s = {FRAMES[0]: (a + b) / 2, FRAMES[1]: (a + c) / 2, FRAMES[2]: (b + c) / 2}
        odd = min(s, key=s.get)
        print("%-20s %+8.3f  %+8.3f  %+8.3f   %d (%.3f)"
              % (name, a, b, c, odd, s[odd]))
        row = [tile(to_u8(p[i]), "%s f%d" % (name.split("(")[0], i)) for i in FRAMES]
        row.append(tile(to_u8(np.abs(p[FRAMES[0]] - p[FRAMES[1]])), "|120-223|"))
        rows.append(np.hstack(row))

    # 背景分布：随机 400 个位置的三方相似度
    rng = np.random.default_rng(1)
    H, W = G[FRAMES[0]].shape
    vals = []
    for _ in range(400):
        cx = int(rng.integers(HALF, W - HALF))
        cy = int(rng.integers(HALF, H - 120 - HALF))
        q = {i: bandpass(patch(G[i], cx, cy)) for i in FRAMES}
        vals.append((ncc(q[FRAMES[0]], q[FRAMES[1]]),
                     ncc(q[FRAMES[0]], q[FRAMES[2]]),
                     ncc(q[FRAMES[1]], q[FRAMES[2]])))
    vals = np.array(vals)
    print("\n背景基线 400 个随机位置：")
    for k, lbl in enumerate(["120vs223", "120vs327", "223vs327"]):
        v = vals[:, k]
        print("  %s  mean %+.3f  std %.3f  p5 %+.3f  p50 %+.3f  p95 %+.3f"
              % (lbl, v.mean(), v.std(), np.percentile(v, 5), np.percentile(v, 50),
                 np.percentile(v, 95)))
    mn = vals.min(axis=1)
    print("  三者最小值的分布: mean %+.3f  p5 %+.3f  p50 %+.3f  -> 低于 %.3f 算离群"
          % (mn.mean(), np.percentile(mn, 5), np.percentile(mn, 50), np.percentile(mn, 5)))

    out = np.vstack(rows)
    cv2.imwrite("logs/lie_3cycle.png", out)
    print("\n已存 logs/lie_3cycle.png  %dx%d（每行：帧120 / 帧223 / 帧327 / |120-223|）"
          % (out.shape[1], out.shape[0]))


if __name__ == "__main__":
    main()
