"""换掉 [03] 之后的"挑一条轨"规则：默认是 `max(score)`，改成"离外推最近"。

本轮实测（probe_peak_prec / probe_cycle_pair，rec_success 判定段 1085 帧）：
  现役全链（greedy max score + hist 回灌）  @40px 34.8%   @55px 36.2%
  oracle（hist 灌真值）                     @40px 50.7%   @55px 60.7%
  裸峰 + 常速外推挑最近（无 [03][04]）       @40px 66.4%   @55px 78.7%

也就是说：**问题不在 [01] 找到的峰，而在"用分数挑峰"**。真身与鬼影同亮度，
分数几乎并列；鬼影只是"上一个周期真身的位置"，它也在平滑移动，所以只有
**运动连续性**能分开。默认 `_default_scorer` 取 `max(score)` 等于每帧重新
赌一次，赌错就自锁到鬼影上（err≈|p(t)-p(t-P)|≈190px）。

本探针保留 [03] 的关联与 [04] 的波束，只把 scorer 换成"离外推最近"，
看同一条链上能拿到多少。
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from core.lie.beam import BeamFilter                    # noqa: E402
from core.lie.detector import DiscMatchDetector         # noqa: E402
from core.lie.pipeline import _default_scorer           # noqa: E402
from core.lie.stabilizer import Stabilizer              # noqa: E402
from core.lie.tracker import DiscTracker2               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
D = os.path.join(ROOT, "logs", "rec_success")
P = 376
LO, HI = 376, 1460


class ContScorer:
    """离「上一帧 + 上一帧速度」最近的那条轨（无历史时退回分数最高）。"""

    def __init__(self):
        self._h = []            # [(x, y)]

    def reset(self):
        self._h.clear()

    def __call__(self, tracks):
        live = [t for t in tracks if t.miss == 0]
        if not live:
            return None
        if len(self._h) < 2:
            best = max(live, key=lambda t: (t.score, t.n))
        else:
            px = 2 * self._h[-1][0] - self._h[-2][0]
            py = 2 * self._h[-1][1] - self._h[-2][1]
            best = min(live, key=lambda t: np.hypot(t.qx - px, t.qy - py))
        self._h.append((best.qx, best.qy))
        if len(self._h) > 4:
            self._h.pop(0)
        return best


def run(mode, blank_r=110, feed=True):
    cross = np.load(os.path.join(D, "judge_cross_1544_3004.npy"))
    gray = np.load(os.path.join(D, "judge_gray_1544_3004.npy"))
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    det = DiscMatchDetector(period=P, ksize=111, resp_min=0.5, blank_r=blank_r)
    trk = DiscTracker2()
    stb = Stabilizer()
    beam = BeamFilter()
    sc = ContScorer() if mode == "cont" else _default_scorer

    chosen = {}
    for i in range(len(gray)):
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        stb.step(bgr)
        cands = det.detect(bgr, i / 59.9)
        ts = trk.update(i / 59.9, bgr, cands, stb)
        best = sc(ts)
        lock = beam.update(i / 59.9, best, stb)
        if lock is not None and lock.mode != "LOST":
            chosen[i] = (lock.x, lock.y)
            if feed:
                det.feed_lock((lock.x, lock.y))
    idx = [i for i in range(LO, HI + 1) if i in chosen and has[i]]
    e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i])
                  for i in idx])
    tot = int(has[LO:HI + 1].sum())
    print("%-22s 覆盖 %5.1f%%  err50 %5.1f  40px %5.1f%%  55px %5.1f%%"
          "  全段40 %5.1f%%  全段55 %5.1f%%"
          % (mode, 100.0 * len(idx) / tot, np.median(e),
             100 * (e <= 40).mean(), 100 * (e <= 55).mean(),
             100.0 * (e <= 40).sum() / tot, 100.0 * (e <= 55).sum() / tot))


def main():
    print("rec_success 判定段 %d..%d（%d 帧真值）" % (LO, HI, int(
        (np.load(os.path.join(D, "judge_cross_1544_3004.npy"))[LO:HI + 1, 0] > 0).sum())))
    run("score(现役)")
    run("cont")
    run("cont", blank_r=0)
    run("cont", feed=False)


if __name__ == "__main__":
    main()
