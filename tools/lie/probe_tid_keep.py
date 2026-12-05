"""按 track id 沿用（迟滞）A/B：上帧锁到的轨还在就不再重选。

为什么
第 19 局步长 p50 只有 8.8px（多数帧极连贯），却 >120px 跳了 18 次：
每跳一次 servo 冷却 0.3s 不跟目标，18 次 ≈ 5.4s ≈ 全段 30%。
17 局只跳 1 次 -> 64.7%；18 局 6 次 / 19 局 18 次 -> 36.6% / 36.0%。
「离外推点最近」每帧都可能换轨，而真身相邻帧只走 2.4px、假峰一次 300px。

变体
keep    : 上帧 tid 本帧还在就无条件沿用（最激进）
gap=X   : 沿用，除非另一条轨 score 高出 X 以上
base    : 现役（离外推点最近）

离线数据带绿准心真值、轨迹本来就稳，所以这里主要验「不伤害」；
真收益要实机看跳变次数。

用法
    python tools/lie/probe_tid_keep.py            # base / keep / gap=0.05/0.15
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


class TidKeepScorer(ContinuityScorer):
    def __init__(self, gap=None) -> None:
        super().__init__()
        self._tid = None
        self.gap = gap          # None = 无条件沿用
        self.n_switch = 0

    def set_seed(self, seed, t: float = None) -> None:
        super().set_seed(seed, t)
        self._tid = None

    def __call__(self, tracks, t: float = None):
        live = [x for x in tracks if x.miss == 0]
        if not live:
            return None
        keep = [x for x in live if x.tid == self._tid] if self._tid is not None else []
        if keep:
            best = keep[0]
            if self.gap is not None:
                alt = max(live, key=lambda x: x.score)
                if alt.tid != best.tid and alt.score - best.score > self.gap:
                    best = alt
        elif len(self._h) < 2:
            best = max(live, key=lambda x: (x.score, x.n))
        else:
            px = 2.0 * self._h[-1][0] - self._h[-2][0]
            py = 2.0 * self._h[-1][1] - self._h[-2][1]
            best = min(live, key=lambda x: math.hypot(x.qx - px, x.qy - py))
        if best.tid != self._tid:
            self.n_switch += 1
            self._tid = best.tid
        self._h.append((best.qx, best.qy))
        if len(self._h) > 4:
            self._h.pop(0)
        return best


def run(sc, cross, gray, tx, ty, has):
    det = DiscMatchDetector(period=376, ksize=111, resp_min=0.5, blank_r=110)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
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
                sw=getattr(sc, "n_switch", 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gap", type=float, nargs="*", default=[0.05, 0.15])
    a = ap.parse_args()

    cross = np.load(DATA + "/judge_cross_1544_3004.npy")
    gray = np.load(DATA + "/judge_gray_1544_3004.npy")
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    cands = [("base(现役)", ContinuityScorer())]
    cands.append(("keep(无条件)", TidKeepScorer(None)))
    for g in a.gap:
        cands.append(("gap=%g" % g, TidKeepScorer(g)))

    print("%-14s %6s %6s %6s %6s %7s %8s %8s %8s %6s"
          % ("变体", "覆盖", "err50", "@40", "@55", "全段55", "0..1P", "1P..2P", ">=2P", "换轨"))
    for tag, sc in cands:
        r = run(sc, cross, gray, tx, ty, has)
        print("%-14s %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %7.1f%% %7.1f%% %7.1f%% %6d"
              % (tag, r["cov"], r["e50"], r["a40"], r["a55"], r["full"],
                 r["seg"]["0..1P"], r["seg"]["1P..2P"], r["seg"][">=2P"], r["sw"]))


if __name__ == "__main__":
    main()
