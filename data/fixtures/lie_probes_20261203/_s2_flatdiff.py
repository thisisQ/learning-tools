# 【探针】S2 判定 4：在「平坦度特征图」上做时域差分（绕开整周期约束的关键实验）
#
# 逻辑链：
#   1. 真目标的可见后果是「局部立体感被抹平」= 局部 std 显著下降（F223 内核 42.5→26.3）。
#   2. 单帧直接阈值失败，因为地形本身有受光面/阴影面（F120 上 score 到 2.16）。
#   3. 但地形是静止的（只随背景摆动 6px/帧），所以「平坦度图」本身在时域上近似不变；
#      只有目标在移动 → 平坦度图的时域差分（F_t - F_{t-d}）应只留下目标。
#   4. 若成立，则只需 1 个历史帧即可每帧检测 → TRACK 前 5.15s 盲区消失。
#
# 量：F = box_std(40x40)；D = F_{t-d} - F_t（目标处变平 → D>0）；看目标位置 vs 全图分布。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
CX, CY, HALF = 670, 200, 45
WIN = 41           # box std 窗口
DELTAS = (1, 2, 5, 10, 20, 40, 103)


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i), cv2.IMREAD_GRAYSCALE).astype(np.float32)


def flat_map(g, win=WIN):
    """局部 std 图（O(1) per pixel）。"""
    m = cv2.boxFilter(g, -1, (win, win), normalize=True, borderType=cv2.BORDER_REFLECT)
    m2 = cv2.boxFilter(g * g, -1, (win, win), normalize=True, borderType=cv2.BORDER_REFLECT)
    return np.sqrt(np.maximum(0.0, m2 - m * m))


def stat_at(D, cx, cy, half=HALF):
    h, w = D.shape
    x0, x1 = max(0, cx - half), min(w, cx + half)
    y0, y1 = max(0, cy - half), min(h, cy + half)
    return float(D[y0:y1, x0:x1].max()), float(D[y0:y1, x0:x1].mean())


def main():
    os.makedirs(OUT, exist_ok=True)
    F = {}
    for f in (120, 180, 210, 213, 218, 221, 222, 223, 224, 226, 240, 327):
        p = os.path.join(R2, "g%04d.png" % f)
        if os.path.exists(p):
            F[f] = flat_map(load(f))
    print("平坦度图已算：%s" % sorted(F))

    base = F[223]
    print("\nD = F_223 - F_t（正值 = 帧 t 那里比 223 更「不平」，即 223 有东西把它抹平了）")
    print(" delta   frame   全图 p50    p95     p99     max | 目标处 max / mean | 目标分位")
    for d in DELTAS:
        t = 223 - d
        if t not in F:
            continue
        D = F[t] - base
        v = D.ravel()
        tmax, tmean = stat_at(D, CX, CY)
        pct = 100.0 * (v < tmax).mean()
        print(" %5d  %6d  %8.2f %7.2f %7.2f %7.2f | %8.2f / %6.2f | %5.1f%%"
              % (d, t, np.percentile(v, 50), np.percentile(v, 95),
                 np.percentile(v, 99), v.max(), tmax, tmean, pct))

    # 反向：D = F_223 - F_t（负值 = 223 更平）
    print("\nD' = F_223 - F_t（负值 = t 那里比 223 更平）—— 用于看目标是否是唯一的「223 更平」处")
    for d in DELTAS:
        t = 223 - d
        if t not in F:
            continue
        D = base - F[t]
        v = D.ravel()
        tmax, tmean = stat_at(D, CX, CY)
        pct = 100.0 * (v < tmax).mean()
        print(" %5d  目标处 max %6.2f mean %6.2f  全图 p50 %+.2f p99 %+.2f max %+.2f  分位 %5.1f%%"
              % (d, tmax, tmean, np.percentile(v, 50), np.percentile(v, 99), v.max(), pct))

    # 出图：d=10 的 D 图（热力）+ 目标框
    d = 10
    D = F[223 - d] - base
    vis = np.clip(D * 4, 0, 255).astype(np.uint8)
    vis = cv2.applyColorMap(vis, cv2.COLORMAP_JET)
    cv2.rectangle(vis, (CX - HALF, CY - HALF), (CX + HALF, CY + HALF), (255, 255, 255), 1)
    p = os.path.join(OUT, "s2_flatdiff_d%d.png" % d)
    cv2.imwrite(p, vis)
    print("\n写出 %s" % p)

    # 同时出 d=103（整周期）的对照
    if 120 in F:
        D = F[120] - base
        vis = np.clip(D * 4, 0, 255).astype(np.uint8)
        vis = cv2.applyColorMap(vis, cv2.COLORMAP_JET)
        cv2.rectangle(vis, (CX - HALF, CY - HALF), (CX + HALF, CY + HALF), (255, 255, 255), 1)
        p = os.path.join(OUT, "s2_flatdiff_d103.png")
        cv2.imwrite(p, vis)
        print("写出 %s" % p)


if __name__ == "__main__":
    main()
