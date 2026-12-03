# 【探针】S2 判定 1 第二轮：反向判据「目标内部比周围更平」
#
# 上一步的事实：F120 同位置是一块圆润立体凸起（有渐变、有阴影），F223 同位置被抹平成
# 一片几乎无渐变的浅色平面，边界变硬直线。即折射的可见后果是「局部立体感被抹平」。
#
# 过去 12 个判据全在找「更亮 / 更锐 / 更会动」，唯一没试的是「更平」。
# 本脚本量三件事（纯描述，不落地）：
#   1) 同位置 40x40 内核，F120 与 F223 的 std / |lap| / 梯度方向一致性 差值；
#   2) 单帧内「中心 40x40 vs 环带」的平坦度落差，在 F223 全图滑窗上的分布，
#      看 (670,200) 是否离群 —— 这是不需要参考帧的单帧判据雏形；
#   3) 同一判据在干净帧 F120 上跑一遍，看假阳性有多少。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
CX, CY = 670, 200
CORE = 40          # 内核边长
RING = 90          # 外环边长（环带 = 90x90 去掉 40x40）
STEP = 50          # 全图滑窗步长（内核 40 + 间隔）


def flat_metrics(g, cx, cy):
    """返回 (core_std, ring_std, core_lap, ring_lap, core_coh, ring_coh)。"""
    h, w = g.shape

    def box(half):
        x0, x1 = max(0, cx - half), min(w, cx + half)
        y0, y1 = max(0, cy - half), min(h, cy + half)
        return g[y0:y1, x0:x1]

    core = box(CORE // 2)

    outer = box(RING // 2)
    mask = np.ones(outer.shape, np.uint8)
    oy, ox = (outer.shape[0] - core.shape[0]) // 2, (outer.shape[1] - core.shape[1]) // 2
    mask[oy:oy + core.shape[0], ox:ox + core.shape[1]] = 0
    ring = outer[mask == 1]
    ring_core = outer.reshape(-1)  # 仅用于 lap 无法取掩膜，改算整块

    def std_lap_coh(px):
        if px.size < 100:
            return 0.0, 0.0, 0.0
        return float(px.std()), float(np.abs(np.diff(px)).mean()), 0.0

    cs, cl, _ = std_lap_coh(core.reshape(-1))
    rs, rl, _ = std_lap_coh(ring)

    def coh(a):
        a = a.astype(np.float32)
        gx = cv2.Sobel(a, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(a, cv2.CV_32F, 0, 1, ksize=3)
        jxx, jyy, jxy = (gx * gx).mean(), (gy * gy).mean(), (gx * gy).mean()
        return float(np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / max(1e-6, jxx + jyy))

    return cs, rs, cl, rl, coh(core), coh(outer)


def main():
    os.makedirs(OUT, exist_ok=True)
    out = {}
    for f in (120, 223, 327):
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        cs, rs, cl, rl, cc, rc = flat_metrics(g, CX, CY)
        out[f] = (cs, rs, cl, rl, cc, rc)
        print("F%d 内核 %dx%d @(%d,%d):  std %.2f | |d| %.2f | coh %.3f"
              "    环带 %dx%d: std %.2f | |d| %.2f | coh %.3f"
              % (f, CORE, CORE, CX, CY, cs, cl, cc, RING, RING, rs, rl, rc))
        print("       平坦度落差  core/ring std = %.3f   |d| = %.3f   coh 差 = %+.3f"
              % (cs / max(1e-6, rs), cl / max(1e-6, rl), cc - rc))

    print("\n单帧判据雏形：score = ring_std / core_std（越大 = 中心越平），全图滑窗")
    for f in (223, 120):
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        h, w = g.shape
        rows = []
        for y in range(RING // 2, h - RING // 2, STEP):
            for x in range(RING // 2, w - RING // 2, STEP):
                cs, rs, cl, rl, cc, rc = flat_metrics(g, x, y)
                rows.append((rs / max(1e-6, cs), x, y, cs, rs))
        rows.sort(reverse=True)
        v = np.array([r[0] for r in rows])
        tgt = [r for r in rows if abs(r[1] - CX) <= STEP and abs(r[2] - CY) <= STEP]
        print("  F%d  滑窗 %d 个  score p50 %.2f p90 %.2f p99 %.2f max %.2f"
              % (f, len(rows), np.percentile(v, 50), np.percentile(v, 90),
                 np.percentile(v, 99), v.max()))
        print("       真目标处 score %s" % ("(%.2f @%d,%d)" % (tgt[0][0], tgt[0][1], tgt[0][2])
                                       if tgt else "无对应滑窗"))
        print("       top5: " + ", ".join("%.2f@(%d,%d)" % (r[0], r[1], r[2]) for r in rows[:5]))


if __name__ == "__main__":
    main()
