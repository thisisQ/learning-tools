"""历史门 A/B：给 ContinuityScorer 的 `_h` 加物理速度上限，看离线会不会受伤。

为什么
第 18 局实机铁证（logs/live_20261205_100953.txt）：1P..2P 期 5 次大跳是
530 / 582 / 866 / 908 / 1219 px/s，而成功局真值 0.5s 分箱 p90 只有 144 px/s。
现在的 ContinuityScorer 无条件把每次 `best` 写进 `_h`，一次假峰就让外推点
`2*prev - prev2` 飞出画面，之后连续挑离外推点最近的边缘候选 —— 第 18 局
26.66s 那次 1219px/s 之后，坐标一路 (253,389)->(189,347)->(80,188)->(191,55)
向左上角跑，就是这条自我强化链。

门的作用：超速样本仍然 `return best`（servo 自己的 jump_gate 会处理），
只是不写进 `_h`，外推用的历史必须物理可行。

离线预期：rec_success 轨迹本来就稳（绿准心压着目标），三档应当一致。
若入门掉点，说明 v_max 太紧、把真身也拒了。

用法
    python tools/lie/probe_hist_gate.py                 # 三档 300/200/∞
    python tools/lie/probe_hist_gate.py --vmax 300      # 单档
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


class HistGateScorer(ContinuityScorer):
    """现役 scorer + 历史门（只影响写 `_h`，不影响返回值）。"""

    def __init__(self, v_max: float = 300.0) -> None:
        super().__init__()
        self.v_max = float(v_max)
        self._ht = None
        self.n_reject = 0

    def set_seed(self, seed, t: float = None) -> None:
        super().set_seed(seed, t)
        self._ht = None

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
        ok = True
        if self._ht is not None and t is not None and self._h:
            dt = max(float(t) - self._ht, 1e-3)
            step = math.hypot(best.qx - self._h[-1][0], best.qy - self._h[-1][1])
            if step / dt > self.v_max:
                ok = False
                self.n_reject += 1
        if ok:
            self._h.append((best.qx, best.qy))
            if len(self._h) > 4:
                self._h.pop(0)
            self._ht = None if t is None else float(t)
        return best


def run(v_max, cross, gray, tx, ty, has):
    det = DiscMatchDetector(period=376, ksize=111, resp_min=0.5, blank_r=110)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
    sc = HistGateScorer(v_max)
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
    P = 376
    seg = {}
    for tag, lo, hi in (("0..1P", LO, LO + P), ("1P..2P", LO + P, LO + 2 * P), (">=2P", LO + 2 * P, HI + 1)):
        sel = [np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i])
               for i in range(lo, hi) if i in chosen and has[i]]
        n0 = int(has[lo:hi].sum())
        seg[tag] = (100.0 * np.sum(np.array(sel) <= 55) / n0) if n0 else float("nan")
    return dict(cov=100.0 * len(idx) / tot, e50=np.median(e),
                a40=100 * (e <= 40).mean(), a55=100 * (e <= 55).mean(),
                full=100.0 * (e <= 55).sum() / tot, seg=seg,
                rej=sc.n_reject)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vmax", type=float, nargs="*", default=[300.0, 200.0])
    a = ap.parse_args()

    cross = np.load(DATA + "/judge_cross_1544_3004.npy")
    gray = np.load(DATA + "/judge_gray_1544_3004.npy")
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    print("%-10s %6s %6s %6s %6s %7s %8s %8s %8s %6s"
          % ("v_max", "覆盖", "err50", "@40", "@55", "全段55", "0..1P", "1P..2P", ">=2P", "拒收"))
    for v in list(a.vmax) + [float("inf")]:
        tag = "∞(基线)" if v == float("inf") else "%g" % v
        r = run(v, cross, gray, tx, ty, has)
        print("%-10s %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %7.1f%% %7.1f%% %7.1f%% %6d"
              % (tag, r["cov"], r["e50"], r["a40"], r["a55"], r["full"],
                 r["seg"]["0..1P"], r["seg"]["1P..2P"], r["seg"][">=2P"], r["rej"]))


if __name__ == "__main__":
    main()
