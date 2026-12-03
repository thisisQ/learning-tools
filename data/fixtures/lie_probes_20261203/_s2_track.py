# 【探针】S2 判定 7：逐帧配对 F_t vs F_{t+207} —— 还原目标轨迹，验证「目标与背景同周期」
#
# 已知：F120 与 F327 相隔 207 帧时背景严格复位（diff mean 3.43），
#       且该对差分只剩 1 个 blob 在左侧 (98,183) → 目标在两帧都靠左。
#       而 F223 的目标在右侧 (670,200)。
# 若这条普遍成立（目标 10.3s 往返一次，与背景同周期），则 S2 不必每帧都检测：
#   只要测出半个周期的轨迹，就能外推整局。
#
# 做法：对 t = 120..156 逐帧算 |F_t - F_{t+207}|，
#   每对给出两个目标位置（t 的、t+207 的），同时记录该对的背景复位质量。
#   准星区（绿十字，会随玩家移动）单独掩掉，避免混进候选。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
LAG = 207
T0, T1 = 120, 156
MIN_AREA = 600


def load(i, cache={}):
    if i not in cache:
        im = cv2.imread(os.path.join(R2, "g%04d.png" % i))
        cache[i] = im
    return cache[i]


def green_zone(bgr, pad=26):
    b, g, r = bgr[:, :, 0].astype(np.int16), bgr[:, :, 1].astype(np.int16), bgr[:, :, 2].astype(np.int16)
    m = ((g - np.maximum(r, b)) > 30) & (g > 100)
    m = m.astype(np.uint8)
    if m.sum() < 20:
        return None
    ys, xs = np.where(m > 0)
    return (int(xs.mean()), int(ys.mean()))


def find_target(d, exclude, min_area=MIN_AREA):
    m = (d > 45).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    if exclude:
        cv2.circle(m, exclude, 46, 0, -1)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    best = None
    for i in range(1, n):
        a = stats[i, cv2.CC_STAT_AREA]
        if a < min_area:
            continue
        w, h = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        if w > 260 or h > 260:
            continue
        if best is None or a > best[0]:
            best = (int(a), int(cent[i][0]), int(cent[i][1]), int(w), int(h))
    return best


def main():
    os.makedirs(OUT, exist_ok=True)
    print(" t    t+207  bgdiff  |  pos_t (area,w,h)      |  pos_t+207")
    recs = []
    for t in range(T0, T1 + 1):
        a, b = load(t), load(t + LAG)
        if a is None or b is None:
            continue
        d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2).astype(np.uint8)
        bg = float(d.mean())
        ex = green_zone(a)
        pa = find_target(d, ex)
        exb = green_zone(b)
        pb = find_target(d, exb)
        fmt = lambda p: "(a%5d %3dx%3d @%3d,%3d)" % p if p else "      none          "
        print("%3d  %5d  %6.2f  | %s  | %s"
              % (t, t + LAG, bg, fmt(pa), fmt(pb)))
        if pa and pb:
            recs.append((t, pa[1], pa[2], pb[1], pb[2]))

    if recs:
        arr = np.array(recs, np.float32)
        print("\n轨迹摘要（%d 对）:" % len(recs))
        print("  F_t      x: %.0f ~ %.0f (mean %.0f)   y: %.0f ~ %.0f (mean %.0f)"
              % (arr[:, 1].min(), arr[:, 1].max(), arr[:, 1].mean(),
                 arr[:, 2].min(), arr[:, 2].max(), arr[:, 2].mean()))
        print("  F_t+207  x: %.0f ~ %.0f (mean %.0f)   y: %.0f ~ %.0f (mean %.0f)"
              % (arr[:, 3].min(), arr[:, 3].max(), arr[:, 3].mean(),
                 arr[:, 4].min(), arr[:, 4].max(), arr[:, 4].mean()))
        # 每帧位移（同一条轨迹上相隔 207 帧的两点不构成位移，这里看相邻帧变化）
        dx = np.diff(arr[:, 1])
        print("  F_t 相邻帧 dx: p50 %.1f  max %.1f px/帧" % (np.median(np.abs(dx)), np.abs(dx).max()))
        np.savetxt(os.path.join(OUT, "s2_track_pairs.csv"), arr, delimiter=",",
                   header="t,x_t,y_t,x_lag,y_lag", comments="")
        print("  写出 %s/s2_track_pairs.csv" % OUT)


if __name__ == "__main__":
    main()
