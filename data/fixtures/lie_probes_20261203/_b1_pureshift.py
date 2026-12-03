"""验背景是否纯刚体平移：F120(锚点) 对其它帧暴力搜最优平移。

若最小残差能降到接近「同相位帧」的水平（F120 vs F223 残差 ~1），
则背景 = 刚体平移成立 -> 底图可以直接由干净图随机平移生成，无需逐帧抠洞。
用 1/4 降采样做粗搜（位移 225px -> 56px，Hanning 窗影响小），再全分辨率精修。
"""
import glob
import os

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")


def gray(p):
    return cv2.cvtColor(cv2.imread(p, cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)


def coarse_shift(A, B, down=4, pad=140):
    """在降采样图上暴力搜平移，返回全分辨率 (dx, dy, ncc)。"""
    h, w = A.shape
    a = cv2.resize(A, (w // down, h // down), interpolation=cv2.INTER_AREA).astype(np.float32)
    b = cv2.resize(B, (w // down, h // down), interpolation=cv2.INTER_AREA).astype(np.float32)
    ph, pw = a.shape
    m = pad // down
    tpl = a[m:ph - m, m:pw - m]
    res = cv2.matchTemplate(b, tpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    # 模板左上角在 b 中的位置 loc；在 a 中的位置是 (m,m)
    dx = (loc[0] - m) * down
    dy = (loc[1] - m) * down
    return dx, dy, float(mx)


def refine(A, B, dx, dy, rad=6):
    """在粗位移附近全分辨率精搜（只在中心区域算，避开边界）。"""
    h, w = A.shape
    m = 120
    tpl = A[m:h - m, m:w - m].astype(np.float32)
    best = (-2.0, dx, dy)
    for oy in range(-rad, rad + 1, 2):
        for ox in range(-rad, rad + 1, 2):
            x0, y0 = m + dx + ox, m + dy + oy
            if x0 < 0 or y0 < 0 or x0 + tpl.shape[1] > w or y0 + tpl.shape[0] > h:
                continue
            c = B[y0:y0 + tpl.shape[0], x0:x0 + tpl.shape[1]].astype(np.float32)
            cc = c - c.mean()
            tt = tpl - tpl.mean()
            d = np.sqrt((cc * cc).sum() * (tt * tt).sum())
            v = float((cc * tt).sum() / d) if d > 1e-6 else 0.0
            if v > best[0]:
                best = (v, dx + ox, dy + oy)
    return best


def main():
    A = gray(os.path.join(GRAB, "g0120.png"))
    frames = sorted(glob.glob(os.path.join(GRAB, "g0*.png")))
    print("anchor=g0120  frames=%d  %dx%d" % (len(frames), A.shape[1], A.shape[0]))
    print("\n%-6s %-12s %-9s %-12s %-8s" % ("frame", "coarse", "ncc_c", "refined", "ncc_r"))
    for idx in (110, 120, 130, 140, 150, 160, 175, 190, 205, 223, 240, 260, 280, 300, 320, 340):
        if idx >= len(frames):
            continue
        B = gray(frames[idx])
        if B is None:
            continue
        cx, cy, nc = coarse_shift(A, B)
        v, rx, ry = refine(A, B, cx, cy)
        print("%-6d (%+5d,%+5d) %-9.3f (%+5d,%+5d) %-8.3f"
              % (idx, cx, cy, nc, rx, ry, v))

    # 对照：同相位帧 F223，答案应为 (0,0) 且 ncc 极高
    print("\n[对照] F223 与 F120 应完全重合：")
    B = gray(os.path.join(GRAB, "g0223.png"))
    cx, cy, nc = coarse_shift(A, B)
    v, rx, ry = refine(A, B, cx, cy)
    print("  coarse (%+d,%+d) ncc=%.3f   refined (%+d,%+d) ncc=%.3f"
          % (cx, cy, nc, rx, ry, v))


if __name__ == "__main__":
    main()
