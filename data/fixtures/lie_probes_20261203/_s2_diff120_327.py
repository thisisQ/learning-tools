# 【探针】S2 判定 6：F120 vs F327 直接差分 —— 背景像素级相同，差分里只剩「非背景」
#
# 已确认 F120 与 F327 相隔两周期、背景严格复位（std 42.46 精确一致、hf 完全相同）。
# 所以这一对的差分不需要任何对齐，剩下来的就是「F120 与 F327 各自多出来的东西」：
#   目标（两帧各一个位置）+ 玩家移动过的准星（绿十字）。
# 用来回答：TRACK 起点帧 F120 的目标到底在哪（是不是石盘正中/准星下）。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i)).astype(np.int16)


def blobs(d, thresh, min_area=300):
    m = (d > thresh).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        a = stats[i, cv2.CC_STAT_AREA]
        if a >= min_area:
            out.append((int(a), int(cent[i][0]), int(cent[i][1]),
                        int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT])))
    out.sort(reverse=True)
    return out, m


def main():
    os.makedirs(OUT, exist_ok=True)
    a, b = load(120), load(327)
    d = np.abs(a - b).max(axis=2).astype(np.uint8)
    print("F120 vs F327  |diff| : mean %.2f  p99 %d  max %d"
          % (d.mean(), np.percentile(d, 99), d.max()))
    for th in (25, 40, 60):
        bl, m = blobs(d, th)
        print("\n阈值 %d  -> %d 个面积>=300 的连通域" % (th, len(bl)))
        for ar, cx, cy, w, h in bl[:10]:
            print("   area %6d  center (%3d,%3d)  bbox %dx%d" % (ar, cx, cy, w, h))
        p = os.path.join(OUT, "s2_diff_120_327_th%d.png" % th)
        vis = cv2.applyColorMap(np.clip(d * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_JET)
        cv2.imwrite(p, vis)
    print("\n写出 %s/s2_diff_120_327_th*.png" % OUT)

    # 同一套跑 F120 vs F223（已做 warp 对齐的那一对），做对照
    print("\n--- 对照：F120 vs F223（未对齐，仅看量级）---")
    c = load(223)
    d2 = np.abs(a - c).max(axis=2).astype(np.uint8)
    print("mean %.2f  p99 %d  max %d" % (d2.mean(), np.percentile(d2, 99), d2.max()))


if __name__ == "__main__":
    main()
