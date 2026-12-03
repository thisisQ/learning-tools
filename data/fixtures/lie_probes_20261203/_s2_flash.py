# 【探针】S2 判定 8：TRACK 起始的 flash 窗口 —— 目标以「清晰白色二值形状」出现
#
# 观察：F40 帧上准星处有一个纯白星形（清晰二值），上方还有倒计时数字；F70 之后完全隐身。
# spec: countdown_crisp_binary=true（倒计时阶段目标清晰二值）、flash_duration_sec=0.22。
#
# 若 flash 期间目标可见且移动，则「取两帧白形状质心」即可得到速度矢量，
# 配合「直线 + 墙面镜面反射」模型外推整局轨迹 → 盲区消失。
#
# 本脚本只量事实：
#   1) 逐帧统计「高亮白像素」的 blob，给出质心与面积，看 flash 何时开始/结束、移动多少；
#   2) 输出 flash 窗口内若干帧的放大裁剪图，供肉眼确认形状与位移。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
T_TOP = 0            # 不排除顶部：倒计时数字也想知道在哪
WHITE = 228
MIN_AREA = 200


def main():
    os.makedirs(OUT, exist_ok=True)
    cache = {}
    for t in range(20, 80):
        p, q = os.path.join(R2, "g%04d.png" % t), os.path.join(R2, "g%04d.png" % (t + 1))
        if not (os.path.exists(p) and os.path.exists(q)):
            continue
        im = cv2.imread(p)
        if im is None:
            continue
        cache[t] = im

    print(" t   白像素  blob(面积>=%d)  [area  cx  cy  w  h]" % MIN_AREA)
    hits = []
    for t in sorted(cache):
        im = cache[t]
        b, g, r = im[:, :, 0], im[:, :, 1], im[:, :, 2]
        m = ((b > WHITE) & (g > WHITE) & (r > WHITE)).astype(np.uint8)
        cnt = int(m.sum())
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        bl = []
        for i in range(1, n):
            a = stats[i, cv2.CC_STAT_AREA]
            if a >= MIN_AREA:
                bl.append((int(a), int(cent[i][0]), int(cent[i][1]),
                           int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT])))
        bl.sort(reverse=True)
        if bl:
            hits.append((t, bl))
        print("%3d  %6d  %s" % (t, cnt, "  ".join("[%5d %3d %3d %3d %3d]" % x for x in bl[:4])))

    # flash 窗口出图
    if hits:
        t0 = hits[0][0]
        print("\n白 blob 首次出现于 F%d" % t0)
        tiles = []
        for t in range(t0, min(t0 + 12, 80)):
            im = cache.get(t)
            if im is None:
                continue
            z = cv2.resize(im, None, fx=0.62, fy=0.62)
            cv2.rectangle(z, (0, 0), (z.shape[1] - 1, 20), (0, 0, 0), -1)
            cv2.putText(z, "F%d" % t, (5, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            tiles.append(z)
        rows = [np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]
        w = max(r.shape[1] for r in rows)
        rows = [np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0))) for r in rows]
        p = os.path.join(OUT, "s2_flash_frames.png")
        cv2.imwrite(p, np.vstack(rows))
        print("写出 %s" % p)


if __name__ == "__main__":
    main()
