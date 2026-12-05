# -*- coding: utf-8 -*-
"""决定性实验：真身慢速/静止时，它那个位置的残差到底弱到什么程度。

问题
----
`resid = |curr - curr(t-P)|`。对**静止**物体，t 与 t-P 两帧一模一样 → 残差 **0**
→ 根本不出峰。而水波图案一直在动 → 一直有强峰。
如果这是真的，那「锁飞」不是选轨判据的问题，而是这批帧里真身根本没有峰，
选什么都只能选水波 —— 过去四条选轨补丁全部否证也就顺理成章了。

做法
----
用 `rec_success`（成功局，60fps 完整帧 + 鼠标真值）跑现役 detector，逐帧量：
    r_hit  = 真身位置（鼠标真值）±30px 窗口内的最大 resp
    r_max  = 全图最大 resp（已含边界禁峰）
按鼠标真值速度分箱，看 `r_hit / r_max` 随速度怎么变。

判据
----
* 慢速帧 r_hit/r_max 显著低于快速帧 → 「静止真身无残差」成立，残差路线有天顶；
* 各速度档比值都接近 1 → 真身一直有强峰，问题仍在选轨。

注意：rec_success 的鼠标全程压着目标、绿准心盖住真身，`valid` 会把那块剔除，
r_hit 可能被人为压低。所以另外统计 `进 top-3 的比例`（是否被 120px NMS 截断）。

用法
python tools/lie/probe_hit_resp.py
"""

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie.detector import DiscMatchDetector   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/rec_success")
    ap.add_argument("--lo", type=int, default=376)
    ap.add_argument("--hi", type=int, default=1460)
    ap.add_argument("--win", type=int, default=30)
    a = ap.parse_args()

    D = a.dir
    cross = np.load(D + "/judge_cross_1544_3004.npy")
    gray = np.load(D + "/judge_gray_1544_3004.npy")
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0
    print("帧 %d  真值可用 %d" % (len(gray), has.sum()))

    det = DiscMatchDetector(period=376, ksize=111, resp_min=0.5, blank_r=110)

    # 真值速度：前后各 0.25s 位移 / 0.5s（避免像素量化，与 DONE 的 0.5s 分箱一致）
    n = len(gray)
    fps = 59.9
    k = int(round(0.25 * fps))
    spd = np.full(n, np.nan)
    for i in range(k, n - k):
        if has[i - k] and has[i + k]:
            spd[i] = np.hypot(tx[i + k] - tx[i - k], ty[i + k] - ty[i - k]) / \
                ((i + k - (i - k)) / fps)

    rec = []
    for i in range(n):
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        det.detect(bgr, i / fps)
        r = det.last_resp
        if r is None or not has[i] or not np.isfinite(spd[i]):
            continue
        h, w = r.shape[:2]
        xi, yi = int(round(tx[i])), int(round(ty[i]))
        if not (a.win <= xi < w - a.win and a.win <= yi < h - a.win):
            continue
        sub = r[yi - a.win:yi + a.win + 1, xi - a.win:xi + a.win + 1]
        r_hit = float(sub.max())
        r_max = float(r.max())
        pk = det.last_peaks or []
        # 真身进 top-3 了吗（40px 内算命中）、排第几
        rank = 0
        for j, (px, py, _s) in enumerate(pk, 1):
            if np.hypot(px - tx[i], py - ty[i]) <= 40:
                rank = j
                break
        rec.append((spd[i], r_hit, r_max, rank, len(pk), i))

    if not rec:
        print("没有可用帧")
        return 1
    spd = np.array([r[0] for r in rec])
    rh = np.array([r[1] for r in rec])
    rm = np.array([r[2] for r in rec])
    rk = np.array([r[3] for r in rec])
    npk = np.array([r[4] for r in rec])
    inb = (rk > 0)

    print("\n%-12s %6s %8s %8s %9s %9s %9s"
          % ("真身速度", "n", "r_hit", "r_max", "比值p50", "进top3%", "top1%"))
    edges = [(-1, 20), (20, 60), (60, 100), (100, 150), (150, 250), (250, 1e9)]
    for lo, hi in edges:
        s = (spd >= lo) & (spd < hi)
        if s.sum() < 5:
            continue
        tag = "%.0f..%.0f" % (max(lo, 0), min(hi, 999))
        print("%-12s %6d %8.1f %8.1f %9.3f %8.0f%% %8.0f%%"
              % (tag, s.sum(), np.median(rh[s]), np.median(rm[s]),
                 np.median(rh[s] / np.maximum(rm[s], 1e-6)),
                 100.0 * inb[s].mean(), 100.0 * (rk[s] == 1).mean()))

    print("\n总体：真身进 top3 %.1f%%、排第1 %.1f%%、根本没峰 %.1f%%（帧均峰数 %.1f）"
          % (100.0 * inb.mean(), 100.0 * (rk == 1).mean(),
             100.0 * (npk == 0).mean(), npk.mean()))
    print("比值 r_hit/r_max：p10 %.3f  p50 %.3f  p90 %.3f" %
          tuple(np.percentile(rh / np.maximum(rm, 1e-6), [10, 50, 90])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
