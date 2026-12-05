"""跳变重置 A/B：锁位置单帧位移超过 R 就把 `_h` 清空，打断跑飞链。

为什么不沿用速度门
`probe_hist_gate` 已否证：按 px/s 设门在 60fps 离线数据上完全失效——
第一周期锁位置抖动就有 20~30px/帧（1200~1800 px/s），门把正常抖动也拒了，
`_h` 冻死后退化成每帧赌峰（0..1P 44.7% -> 2.1%）。

这里换成「绝对位移」判据：真身单帧最多走 144/59.9 ≈ 2.4px，留 50 倍余量取
R=120px。触发时 **清空** 历史（不是冻结），下一帧退回 `max(score)` 重新起，
一次假峰不会污染后续外推（第 18 局 26.66s 1219px/s 之后飞了 7 秒）。

用法
    python tools/lie/probe_jump_reset.py                 # R=120/80/60 + 基线
    python tools/lie/probe_jump_reset.py --r 120 100
"""

import argparse
import math
import sys

import numpy as np

sys.path.insert(0, ".")

from core.lie.beam import BeamFilter
from core.lie.detector import DiscMatchDetector
from core.lie.pipeline import ContinuityScorer
from core.lie.stabilizer import Stabilizer
from core.lie.tracker import DiscTracker2

DATA = "logs/rec_success"
LO, HI = 376, 1460
P = 376


class JumpResetScorer(ContinuityScorer):
    def __init__(self, r: float = 120.0) -> None:
        super().__init__()
        self.r = float(r)
        self.n_reset = 0

    def __call__(self, tracks, t: float = None):
        live = [x for x in tracks if x.miss == 0]
        if not live:
            return None
        if len(self._h) < 2:
            best = max(live, key=lambda x: (x.score, x.n))
        else:
            px = 2.0 * self._h[-1][0] - self._h[-2][0]
            py = 2.0 * self._h[-1][1] - self._h[-2][1]
            best = min(live, key=lambda x: math.hypot(x.qx - px, x.qy - py))
        if self._h and math.hypot(best.qx - self._h[-1][0],
                                  best.qy - self._h[-1][1]) > self.r:
            self._h.clear()
            self.n_reset += 1
        self._h.append((best.qx, best.qy))
        if len(self._h) > 4:
            self._h.pop(0)
        return best


def run(scorer, cross, gray, tx, ty, has):
    det = DiscMatchDetector(period=376, ksize=111, resp_min=0.5, blank_r=110)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
    sc = scorer
    chosen = {}
    for i in range(len(gray)):
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        stb.step(bgr)
        cands = det.detect(bgr, i / 59.9)
        ts = trk.update(i / 59.9, bgr, cands, stb)
        best = sc(ts, i / 59.9)
        lock = beam.update(i / 59.9, best, stb)
        if lock is not None and lock.mode != "LOST":
            chosen[i] = (lock.x, lock.y)
            det.feed_lock((lock.x, lock.y))
    idx = [i for i in range(LO, HI + 1) if i in chosen and has[i]]
    e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i]) for i in idx])
    tot = int(has[LO:HI + 1].sum())
    seg = {}
    for tag, lo, hi in (("0..1P", LO, LO + P), ("1P..2P", LO + P, LO + 2 * P), (">=2P", LO + 2 * P, HI + 1)):
        sel = [np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i])
               for i in range(lo, hi) if i in chosen and has[i]]
        n0 = int(has[lo:hi].sum())
        seg[tag] = (100.0 * np.sum(np.array(sel) <= 55) / n0) if n0 else float("nan")
    return dict(cov=100.0 * len(idx) / tot, e50=np.median(e),
                a40=100 * (e <= 40).mean(), a55=100 * (e <= 55).mean(),
                full=100.0 * (e <= 55).sum() / tot, seg=seg,
                n=getattr(sc, "n_reset", 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--r", type=float, nargs="*", default=[120.0, 80.0, 60.0])
    a = ap.parse_args()

    cross = np.load(DATA + "/judge_cross_1544_3004.npy")
    gray = np.load(DATA + "/judge_gray_1544_3004.npy")
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    print("%-10s %6s %6s %6s %6s %7s %8s %8s %8s %6s"
          % ("R", "覆盖", "err50", "@40", "@55", "全段55", "0..1P", "1P..2P", ">=2P", "重置"))
    for r in list(a.r) + [float("inf")]:
        tag = "∞(基线)" if r == float("inf") else "%g" % r
        res = run(JumpResetScorer(r), cross, gray, tx, ty, has)
        print("%-10s %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %7.1f%% %7.1f%% %7.1f%% %6d"
              % (tag, res["cov"], res["e50"], res["a40"], res["a55"], res["full"],
                 res["seg"]["0..1P"], res["seg"]["1P..2P"], res["seg"][">=2P"], res["n"]))


if __name__ == "__main__":
    main()
