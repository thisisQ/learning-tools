"""扫整周期：在 arena 录制上找「残差最小」的时间间隔，就是游戏动画的真实周期。

为什么需要：显示器从 60Hz 换到 260Hz 后实测客户端渲染 ~254Hz。如果测谎的
水波图案是**按渲染帧推进**，整周期就从 376 帧/60fps = 6.267s 缩到
376 帧/254fps ≈ 1.48s；如果按墙钟推进则不变。这直接决定 `period_sec`，
而 `period_sec` 错 1.3ms 就能让 P..2P 段从 75.3% 掉到 18.9%（2026-12-04 实测）。

判据：水波图案每 P 秒完整重复，所以 t 与 t-P 的缩略图差最小。
注意 **2P / 3P 的残差同样低（次谐波）**，所以默认报「第一个显著波谷」，
并把它的整数倍列出来对照，不直接取全局最小。

    python tools/lie/probe_period_scan.py --dir logs/rec_live/rec_191056
    python tools/lie/probe_period_scan.py --dir logs/rec_live/rec_xxxx --lo 0.6 --hi 8

参考帧按 `ts.csv`（或文件名里的时间戳）取，不按帧号 —— 录制帧率本身有抖动，
按帧号会把波谷拉偏。
"""

import argparse
import glob
import os
import sys

import cv2
import numpy as np


def load_rec(dirpath):
    """读 --rec 产物：文件名 `%05d_%07.3f.jpg`（帧号 + 秒）。"""
    fs = sorted(glob.glob(os.path.join(dirpath, "[0-9]*_*.jpg")))
    if not fs:
        return [], np.zeros(0), np.zeros(0)
    idx, ts = [], []
    for p in fs:
        stem = os.path.basename(p)[:-4]
        a, b = stem.split("_", 1)
        idx.append(int(a))
        ts.append(float(b))
    return fs, np.array(idx), np.array(ts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--lo", type=float, default=0.8, help="扫描下界（秒）")
    ap.add_argument("--hi", type=float, default=8.0, help="扫描上界（秒）")
    ap.add_argument("--step", type=float, default=0.02, help="扫描步长（秒）")
    ap.add_argument("--tol", type=float, default=0.025,
                    help="参考帧时间戳允许偏差（秒），超了就跳过这一对")
    ap.add_argument("--thumb", default="96x64")
    ap.add_argument("--every", type=int, default=3, help="每几帧取一对，降耗时")
    ap.add_argument("--top-exclude", type=int, default=156,
                    help="遮掉顶部倒计时数字带（源图 y 坐标）")
    a = ap.parse_args()

    fs, idx, ts = load_rec(a.dir)
    if len(fs) < 40:
        print("帧太少（%d），给够 10s 以上的录制" % len(fs))
        return 1
    tw, th = (int(v) for v in a.thumb.lower().split("x"))
    im0 = cv2.imread(fs[0], cv2.IMREAD_GRAYSCALE)
    sh, sw = im0.shape[:2]
    cut = int(round(float(a.top_exclude) * th / sh))     # 顶部数字带在缩略图上的行数
    S = np.empty((len(fs), tw * th), np.int16)
    for k, p in enumerate(fs):
        g = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        s = cv2.resize(g, (tw, th), interpolation=cv2.INTER_AREA).astype(np.int16)
        if cut > 0:
            s[:cut, :] = 0                    # 数字带对位不敏感（同一位置），归零最省事
        S[k] = s.reshape(-1)
    del im0

    span = ts[-1] - ts[0]
    print("录制 %d 帧 / %.2fs（%.1f fps，实际间隔 p50 %.1f ms）  源图 %dx%d  缩略 %dx%d"
          % (len(fs), span, len(fs) / max(span, 1e-6),
             np.median(np.diff(ts)) * 1000, sw, sh, tw, th))

    taus = np.arange(a.lo, a.hi + 1e-9, a.step)
    i_all = np.arange(0, len(ts), max(1, int(a.every)))
    curve = np.full(len(taus), np.nan)
    for n, tau in enumerate(taus):
        ref = ts[i_all] - tau
        j = np.searchsorted(ts, ref)
        j = np.clip(j, 1, len(ts) - 1)
        left = j - 1
        pick = np.where(np.abs(ts[left] - ref) <= np.abs(ts[j] - ref), left, j)
        ok = (np.abs(ts[pick] - ref) <= a.tol) & (i_all > pick)
        if ok.sum() < 20:
            continue
        d = np.abs(S[i_all[ok]] - S[pick[ok]]).mean(axis=1)
        curve[n] = float(np.median(d))

    good = ~np.isnan(curve)
    if good.sum() < 10:
        print("可用 lag 太少，检查 --lo/--hi/--tol")
        return 1
    sm = curve.copy()
    k = 3
    for n in range(len(sm)):
        lo, hi = max(0, n - k), min(len(sm), n + k + 1)
        sm[n] = np.nanmedian(curve[lo:hi])

    floor = float(np.nanmin(sm))
    ceil = float(np.nanmax(sm))
    med = float(np.nanmedian(sm))
    print("残差曲线：min %.2f  median %.2f  max %.2f（灰度级）" % (floor, med, ceil))

    # 局部极小：左右各 3 个点内最小
    mins = []
    for n in range(3, len(sm) - 3):
        win = sm[n - 3:n + 4]
        if np.isnan(win).any():
            continue
        if sm[n] <= win.min() + 1e-9:
            # 显著度：相对「中位数」下降够多才算波谷，不是噪声抖一下
            if sm[n] < med - 0.25 * (med - floor):
                mins.append((taus[n], float(sm[n])))
    # 相邻 0.15s 内的极值合并，保留最低
    merged = []
    for tau, v in sorted(mins):
        if merged and tau - merged[-1][0] < 0.15:
            if v < merged[-1][1]:
                merged[-1] = (tau, v)
        else:
            merged.append((tau, v))

    if not merged:
        print("没找到显著波谷，把 --lo/--hi 放宽或加大 --step 试试")
        return 1

    tau1 = merged[0][0]
    print("\n波谷（按时间先后）：")
    for tau, v in merged[:8]:
        ratio = tau / tau1
        tag = ""
        if tau1 > 0 and abs(ratio - round(ratio)) < 0.03 and round(ratio) >= 1:
            tag = "  = %d x %.4fs" % (round(ratio), tau1)
        print("  %.3fs  残差 %.2f  (降 %.1f%%)%s"
              % (tau, v, 100.0 * (med - v) / max(med, 1e-6), tag))

    print("\n第一个波谷（真实周期）：%.4f s" % tau1)
    print("  对应 %.0f fps 下 %.0f 帧；若 60Hz 下 376 帧则 6.2667s" % (254, tau1 * 254))
    if tau1 * 1.2 < 3.0:
        print("  !! 明显短于 6.27s —— 动画按渲染帧推进，period_sec 必须改成这个值")
    elif abs(tau1 - 6.2667) < 0.3:
        print("  与 6.2667s 一致 —— 动画按墙钟推进，260Hz 不影响周期")
    gmin = taus[int(np.nanargmin(sm))]
    if abs(gmin - tau1) > 0.1:
        print("  注：全局最小在 %.3fs，是 %.1f 倍频（次谐波），别用它" % (gmin, gmin / tau1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
