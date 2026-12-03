"""B-1 前置验证：能否用「干净图 + 相位相关 warp」给任意帧产出同相位底图。

思路
----
1. clean_base(F120, F223) -> 全干净图 R（含 F120 的相位）；
2. 对任意帧 X：phaseCorrelate(R, X) 求整体平移，把 R warp 到 X 坐标系 -> R_X；
3. 若 R_X 在背景区与 X 几乎一致、只在目标处不一致 -> 方案成立，
   每帧都能出一张多相位底图，且顺带得到一个零标注的目标定位器。

判据
----
* 背景区 mean|R_X - X| 应接近相邻帧差分的噪声地板；
* NCC 低环检测出的 blob 应与已知真值 (98,183) / (670,200) 对上。
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from synth_lie import clean_base  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")


def green_zone(frame, pad=20):
    b, g, r = cv2.split(frame.astype(np.int16))
    m = ((g - np.maximum(r, b) > 30) & (g > 100)).astype(np.uint8)
    if not m.any():
        return None
    ys, xs = np.nonzero(m)
    return int(xs.min()) - pad, int(ys.min()) - pad, int(xs.max()) + pad, int(ys.max()) + pad


def drop_zone(img, box):
    if box is None:
        return img
    x0, y0, x1, y1 = box
    h, w = img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    out = img.copy()
    out[y0:y1, x0:x1] = 0
    return out


def local_ncc(a, b, k=11):
    ma = cv2.blur(a, (k, k))
    mb = cv2.blur(b, (k, k))
    va = cv2.blur(a * a, (k, k)) - ma * ma
    vb = cv2.blur(b * b, (k, k)) - mb * mb
    cab = cv2.blur(a * b, (k, k)) - ma * mb
    return cab / np.sqrt(np.maximum(va * vb, 1e-6))


def main():
    fa = os.path.join(GRAB, "g0120.png")
    fb = os.path.join(GRAB, "g0223.png")
    R = clean_base([fa, fb], (98, 183))
    h, w = R.shape[:2]
    Rg = cv2.cvtColor(R, cv2.COLOR_BGR2GRAY).astype(np.float32)
    win = cv2.createHanningWindow((w, h), cv2.CV_32F)

    frames = sorted(glob.glob(os.path.join(GRAB, "g0*.png")))
    print("frames=%d  shape=%dx%d" % (len(frames), w, h))

    samples = [120, 140, 160, 180, 200, 223, 250, 280, 300, 327, 350]
    print("\n%-6s %-14s %-8s %-9s %-9s %-9s %s"
          % ("frame", "shift", "resp", "bg|d|", "tgt|d|", "ncc_min", "blob"))
    for idx in samples:
        if idx >= len(frames):
            continue
        X = cv2.imread(frames[idx], cv2.IMREAD_COLOR)
        if X is None:
            continue
        zx = green_zone(X)
        zr = green_zone(R)
        Xg = cv2.cvtColor(X, cv2.COLOR_BGR2GRAY).astype(np.float32)
        # 两帧都挖准星，避免固定绿点污染相位相关与 NCC
        mask = np.ones((h, w), np.float32)
        for z in (zx, zr):
            if z is None:
                continue
            x0, y0, x1, y1 = max(0, z[0]), max(0, z[1]), min(w, z[2]), min(h, z[3])
            mask[y0:y1, x0:x1] = 0.0
        Rm = Rg * mask
        Xm = Xg * mask
        (sx, sy), resp = cv2.phaseCorrelate(Rm, Xm, win)

        # 两个方向都试，取残差小的（相位相关符号约定容易搞反）
        cands = []
        for name, M in (("R->X +", np.float32([[1, 0, sx], [0, 1, sy]])),
                        ("R->X -", np.float32([[1, 0, -sx], [0, 1, -sy]]))):
            RX = cv2.warpAffine(R, M, (w, h), flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_REFLECT)
            d = np.abs(cv2.cvtColor(RX, cv2.COLOR_BGR2GRAY).astype(np.float32) - Xg)
            cands.append((float(d[mask > 0].mean()), name, RX))
        cands.sort(key=lambda t: t[0])
        bake, bname, RX = cands[0]

        RXg = cv2.cvtColor(RX, cv2.COLOR_BGR2GRAY).astype(np.float32)
        ncc = local_ncc(RXg, Xg)
        low = ((ncc < 0.35) & (mask > 0)).astype(np.uint8)
        low = cv2.morphologyEx(low, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        n, lab, stats, cent = cv2.connectedComponentsWithStats(low, 8)
        blob = "-"
        if n > 1:
            big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            blob = "(%d,%d) a=%d" % (cent[big][0], cent[big][1], stats[big, cv2.CC_STAT_AREA])
            bx, by, bw2, bh2 = (stats[big, 0], stats[big, 1],
                                stats[big, 2], stats[big, 3])
            tgt = np.abs(RXg - Xg)[by:by + bh2, bx:bx + bw2].mean()
            bgm = mask.copy()
            bgm[max(0, by - 20):by + bh2 + 20, max(0, bx - 20):bx + bw2 + 20] = 0
            bg = float(np.abs(RXg - Xg)[bgm > 0].mean())
        else:
            tgt = bg = float("nan")
        print("%-6d %-14s %-8.4f %-9.2f %-9.2f %-9.3f %s"
              % (idx, "%s %.1f,%.1f" % (bname[-1], sx, sy), resp, bg, tgt,
                 float(ncc[mask > 0].min()), blob))


if __name__ == "__main__":
    main()
