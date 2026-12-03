"""按「同相位分组」抠干净底图 + 零标注真值框。

依据：背景是确定性函数 f(theta)，theta = omega*t mod 2pi，周期 ~103 帧。
      所以帧号相差 ~103 整数倍的两帧背景几乎逐像素相同（F120/F223 ncc 0.86，
      差分只剩 1 个目标 blob）。

做法：
1. 对帧 i，在 [i+95, i+115] 找「背景差异最小」的伙伴 j（自动吸收抓帧抖动）；
2. 差分 |F_i - F_j| -> 目标 blob（两个目标位置各一个，若重合则合并且变小）；
3. 用 j 的同位置像素填掉 i 的目标 -> 干净底图；反之亦然。

判据：
* 伙伴残差应 << 目标区差异（~19）；
* blob 应落在已知真值 (98,183) / (670,200) 附近。
"""
import glob
import os
import sys

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")
FRAMES = sorted(glob.glob(os.path.join(GRAB, "g0*.png")))
CACHE = {}


def gray(i):
    if i not in CACHE:
        CACHE[i] = cv2.cvtColor(cv2.imread(FRAMES[i], cv2.IMREAD_COLOR),
                                cv2.COLOR_BGR2GRAY).astype(np.float32)
    return CACHE[i]


def color(i):
    return cv2.imread(FRAMES[i], cv2.IMREAD_COLOR)


def find_partner(i, lo=95, hi=118):
    A = gray(i)
    best = (1e9, -1)
    for j in range(i + lo, min(len(FRAMES), i + hi + 1)):
        v = float(np.abs(A - gray(j))[120:380, 120:630].mean())
        if v < best[0]:
            best = (v, j)
    return best[1], best[0]


def blobs(i, j, thr=40, min_area=1500):
    d = np.abs(gray(i) - gray(j))
    m = (d > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, lab, st, ce = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for k in range(1, n):
        if st[k, cv2.CC_STAT_AREA] >= min_area:
            out.append((st[k, 0], st[k, 1], st[k, 2], st[k, 3],
                        int(st[k, cv2.CC_STAT_AREA]), ce[k][0], ce[k][1]))
    out.sort(key=lambda t: -t[4])
    return out


def main():
    print("frames=%d\n" % len(FRAMES))
    print("%-6s %-7s %-8s %-5s %s" % ("frame", "partner", "resid", "nblob", "blobs (x,y,w,h,area,cx,cy)"))
    pairs = []
    for i in (20, 60, 100, 120, 130, 150, 170, 200, 223, 240, 260, 300, 327, 340):
        if i >= len(FRAMES):
            continue
        j, r = find_partner(i)
        bs = blobs(i, j)
        pairs.append((i, j, r, bs))
        txt = " | ".join("(%d,%d,%dx%d a=%d c=(%.0f,%.0f))" % b for b in bs[:3])
        print("%-6d %-7d %-8.2f %-5d %s" % (i, j, r, len(bs), txt))

    # 填洞质量：用伙伴像素填掉 blob 后，看填洞区与周围的梯度是否连续
    print("\n[填洞质量] 用伙伴同位置像素覆盖目标 bbox 外扩 12px，量填充区边缘梯度跳变")
    for i, j, r, bs in pairs[:6]:
        if not bs:
            continue
        A = color(i)
        B = color(j)
        x, y, w, h = bs[0][:4]
        pad = 12
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(A.shape[1], x + w + pad), min(A.shape[0], y + h + pad)
        A[y0:y1, x0:x1] = B[y0:y1, x0:x1]
        g = cv2.cvtColor(A, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, 3))
        # 接缝处（bbox 边界一圈）vs 填充区内部
        seam = np.concatenate([gx[y0, x0:x1], gx[y1 - 1, x0:x1],
                               gx[y0:y1, x0], gx[y0:y1, x1 - 1]])
        inner = gx[y0 + 20:y1 - 20, x0 + 20:x1 - 20]
        print("  F%-4d blob@(%d,%d)  seam|gx|=%.2f  inner|gx|=%.2f" %
              (i, x, y, float(seam.mean()), float(inner.mean())))


if __name__ == "__main__":
    main()
