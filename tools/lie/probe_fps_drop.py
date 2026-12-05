"""帧率敏感性：把 rec_success 的 59.9fps 帧降采样成 30/20fps 再跑同一条链。

为什么
实机 TRACK 段一直 20.2fps（p50 49.4ms），而所有离线验证都在 59.9fps 上做。
实机 50% vs 离线 80% 的差距，如果帧率是根因，降采样应当复现这个跌幅。
瓶颈已确认不是串口（move_by 单包 <1ms）：pipe.tick 27.3ms + 抓屏 16.6ms。

做法
每 stride 帧取 1 帧，时间戳按 stride/59.9 走，detector 用 period_sec=6.2667
（按时间戳取参考帧，不依赖帧数）。真值按同一帧号索引对齐。

用法
    python tools/lie/probe_fps_drop.py            # 60/30/20 三档
"""

import argparse
import sys

import numpy as np

sys.path.insert(0, ".")

from core.lie.beam import BeamFilter
from core.lie.detector import DiscMatchDetector
from core.lie.pipeline import ContinuityScorer
from core.lie.stabilizer import Stabilizer
from core.lie.tracker import DiscTracker2

DATA = "logs/rec_success"
FPS = 59.9
LO, HI = 376, 1460          # 原 60fps 帧号
P = 6.2667


def run(stride, cross, gray, tx, ty, has):
    # 用帧数口径（与基线 period=376 同口径）：376 帧/周期按 stride 缩放
    # 注意必须整除对齐——60fps 档用 375 会掉 15 点（lag 差 1 帧就换参考帧）
    per = int(round(376 / stride))
    det = DiscMatchDetector(period=per, ksize=111, resp_min=0.5, blank_r=110)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
    sc = ContinuityScorer()
    chosen = {}
    for k, i in enumerate(range(0, len(gray), stride)):
        t = i / FPS                      # 用原时间戳，降采样只减少样本
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        stb.step(bgr)
        cands = det.detect(bgr, t)
        ts = trk.update(t, bgr, cands, stb)
        best = sc(ts, t)
        lock = beam.update(t, best, stb)
        if lock is not None and lock.mode != "LOST":
            chosen[i] = (lock.x, lock.y)
            det.feed_lock((lock.x, lock.y))
    idx = [i for i in range(LO, HI + 1) if i in chosen and has[i]]
    e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i]) for i in idx])
    tot = int(has[LO:HI + 1].sum())
    seg = {}
    lo_i, hi_i = int(LO), int(HI)
    for tag, a, b in (("0..1P", int(LO), int(LO + P * FPS)),
                      ("1P..2P", int(LO + P * FPS), int(LO + 2 * P * FPS)),
                      (">=2P", int(LO + 2 * P * FPS), hi_i + 1)):
        sel = [np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i])
               for i in range(a, b) if i in chosen and has[i]]
        n0 = int(has[a:b].sum())
        seg[tag] = (100.0 * np.sum(np.array(sel) <= 55) / n0) if n0 else float("nan")
    return dict(cov=100.0 * len(idx) / tot, e50=np.median(e),
                a40=100 * (e <= 40).mean(), a55=100 * (e <= 55).mean(),
                full=100.0 * (e <= 55).sum() / tot, seg=seg, n=len(idx))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stride", type=int, nargs="*", default=[1, 2, 3])
    a = ap.parse_args()

    cross = np.load(DATA + "/judge_cross_1544_3004.npy")
    gray = np.load(DATA + "/judge_gray_1544_3004.npy")
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    print("%-12s %6s %7s %6s %6s %6s %7s %8s %8s %8s"
          % ("帧率", "帧数", "覆盖", "err50", "@40", "@55", "全段55", "0..1P", "1P..2P", ">=2P"))
    for s in a.stride:
        r = run(s, cross, gray, tx, ty, has)
        print("%-12s %6d %6.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %7.1f%% %7.1f%% %7.1f%%"
              % ("%.0ffps" % (FPS / s), r["n"], r["cov"], r["e50"], r["a40"], r["a55"],
                 r["full"], r["seg"]["0..1P"], r["seg"]["1P..2P"], r["seg"][">=2P"]))


if __name__ == "__main__":
    main()
