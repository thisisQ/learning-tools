"""时间平均旋度场：验证"目标自旋"能否从岩石高频纹理里累积出来。

原理：岩石纹理造成的伪光流在时间上是零均值随机，打平后趋零；
目标自旋产生的旋度持续同号，打平后保留。SNR 增益 ~ sqrt(N)。

纯离线，只读 logs/lie_grab_r3。不改项目任何模块。
"""
import sys
import glob

import cv2
import numpy as np

sys.path.insert(0, ".")
from core import lie

SCALE = 2          # 降采样倍数（375x250），Farneback 快 4 倍
STRIDE = 2         # 每 2 帧取一帧


def flow_curl(a, b, win=13):
    f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, win, 5, 7, 1.5, 0)
    u = cv2.GaussianBlur(f[..., 0], (9, 9), 0)
    v = cv2.GaussianBlur(f[..., 1], (9, 9), 0)
    duy = cv2.Sobel(u, cv2.CV_32F, 0, 1, ksize=3)
    dvx = cv2.Sobel(v, cv2.CV_32F, 1, 0, ksize=3)
    return dvx - duy


def main():
    fs = sorted(glob.glob("logs/lie_grab_r3/g*.bmp"))
    lo, hi = int(sys.argv[1]) if len(sys.argv) > 1 else 100, int(sys.argv[2]) if len(sys.argv) > 2 else 600
    idx = list(range(lo, min(hi, len(fs) - 1), STRIDE))
    print("用 %d 帧对（%d..%d，步长 %d），降采样 %dx" % (len(idx), lo, min(hi, len(fs)), STRIDE, SCALE))

    acc = None
    cnt = 0
    for k in idx:
        a = cv2.imread(fs[k], 0)
        b = cv2.imread(fs[k + 1], 0)
        # 准星必须在**算光流之前**就 inpaint 掉。事后挖 nan 没用：
        # Farneback 的金字塔窗口会把准星边缘的失配拖尾扩散到 ~100px 外，
        # 只会把一个巨大的假旋度环留在掩膜外面（实测 35.9x 全是这个）。
        z = cv2.dilate(lie.crosshair_zone(cv2.imread(fs[k])), np.ones((15, 15), np.uint8))
        a = cv2.inpaint(a, z, 5, cv2.INPAINT_TELEA)
        b = cv2.inpaint(b, z, 5, cv2.INPAINT_TELEA)
        a = cv2.resize(a, None, fx=1.0 / SCALE, fy=1.0 / SCALE, interpolation=cv2.INTER_AREA)
        b = cv2.resize(b, None, fx=1.0 / SCALE, fy=1.0 / SCALE, interpolation=cv2.INTER_AREA)
        c = flow_curl(a.astype(np.float32), b.astype(np.float32))
        zs = cv2.resize(z, (c.shape[1], c.shape[0]), interpolation=cv2.INTER_NEAREST)
        zs = cv2.dilate(zs, np.ones((9, 9), np.uint8))
        c[zs > 0] = np.nan
        if acc is None:
            acc = np.zeros_like(c)
        acc = np.nansum(np.stack([acc, c]), axis=0)
        cnt += 1
        if cnt % 40 == 0:
            print("   %d/%d" % (cnt, len(idx)))

    avg = acc / max(1, cnt)
    valid = np.isfinite(avg)
    m = avg[valid]
    print("\n时间平均旋度: mean %.5f  std %.5f  p1 %.5f  p99 %.5f  min %.5f  max %.5f"
          % (m.mean(), m.std(), np.percentile(m, 1), np.percentile(m, 99), m.min(), m.max()))

    # 峰值与噪声底之比：噪声底用中位绝对偏差
    mad = np.median(np.abs(m - np.median(m)))
    peak = np.nanmax(np.abs(avg))
    print("MAD %.5f   |峰值| %.5f   峰值/MAD = %.2f" % (mad, peak, peak / max(1e-9, mad)))

    # 平滑后找极值（3x3 平均，排除单点）
    sm = cv2.filter2D(np.nan_to_num(avg), -1, np.ones((5, 5), np.float32) / 25)
    i = np.unravel_index(np.abs(sm).argmax(), sm.shape)
    print("平滑后极值 %.5f @(%d,%d)  = 原图(%d,%d)  中位 %.5f  比 %.2f"
          % (sm[i], i[1], i[0], i[1] * SCALE, i[0] * SCALE,
             np.median(sm), abs(sm[i]) / max(1e-9, abs(np.median(sm)))))

    v = np.nan_to_num(avg)
    lim = np.percentile(np.abs(v), 99.5)
    vis = np.clip(127 + v / max(1e-9, lim) * 127, 0, 255).astype(np.uint8)
    vis = cv2.resize(vis, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_NEAREST)
    cv2.imwrite("logs/lie_tcurl.png", vis)
    print("saved logs/lie_tcurl.png")


if __name__ == "__main__":
    main()
