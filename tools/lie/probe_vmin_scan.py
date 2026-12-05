# -*- coding: utf-8 -*-
"""扫 [03] 的 `V_MIN`：只改模块全局，不碰业务代码。

为什么 V_MIN 值得单独扫
----------------------
`DiscTracker2.score` 的速度项是 `spd/V_MIN` 的软斜坡（`V_MIN=125/V_MAX=220`），
但现役 `ContinuityScorer` 只在**历史不足 2 帧**时才用 score 选轨，之后一路用
`2*prev-prev2` 外推挑最近 —— 所以 V_MIN 的真正杠杆是「开局头两帧起哪条轨」，
起错就被外推带歪整局。`beam` 的 LOCK 置信度也读 score，影响 servo 的 alpha。

真身速度口径
------------
`rec_success` 的鼠标真值 0.5s 分箱只有 p50 14 / p90 144 px/s（52% 帧 <20px/s），
而 V_MIN=125 给 125~220 满分 —— 真身慢走时被压分，匀速漂移的水波反而满分。
这轮扫 125/60/30/1，看放宽到底是把真身捞出来，还是把静止纹理一起放出来。

判断标准
--------
* 命中率 `全段55` / `err50`：越高越低越好；
* `lock 速度 p50`：放宽后如果明显变慢（比如 <40），说明放出来的是「静止水波」，
  不是真身 —— 那就不能靠降 V_MIN 解决。

用法
----
    python tools/lie/probe_vmin_scan.py
"""

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import core.lie.tracker as T                                   # noqa: E402
from core.lie.beam import BeamFilter                            # noqa: E402
from core.lie.detector import DiscMatchDetector                 # noqa: E402
from core.lie.pipeline import ContinuityScorer                  # noqa: E402
from core.lie.stabilizer import Stabilizer                      # noqa: E402
from core.lie.tracker import DiscTracker2                       # noqa: E402

D = os.path.join(ROOT, "logs", "rec_success")
LO, HI = 376, 1460
P = 376
FPS = 59.9

CROSS = None
GRAY = None


def _load():
    global CROSS, GRAY
    if CROSS is None:
        CROSS = np.load(os.path.join(D, "judge_cross_1544_3004.npy"))
        GRAY = np.load(os.path.join(D, "judge_gray_1544_3004.npy"))


def binned_speed(ts, xs, ys, win=0.5):
    """0.5s 分箱速度（与 run_live 结算、真值口径一致）。"""
    ts, xs, ys = np.asarray(ts), np.asarray(xs), np.asarray(ys)
    if len(ts) < 8:
        return float("nan")
    v = []
    for b in np.arange(ts[0], ts[-1] - win, win):
        m0 = (ts >= b) & (ts < b + win)
        m1 = (ts >= b + win) & (ts < b + 2 * win)
        if m0.sum() < 2 or m1.sum() < 2:
            continue
        v.append(float(np.hypot(xs[m1].mean() - xs[m0].mean(),
                                ys[m1].mean() - ys[m0].mean())) / win)
    return float(np.median(v)) if v else float("nan")


def run(vmin):
    _load()
    T.V_MIN = float(vmin)
    tx, ty = CROSS[:, 1].astype(float), CROSS[:, 2].astype(float)
    has = CROSS[:, 0] > 0
    det = DiscMatchDetector(period=P, ksize=111, resp_min=0.5, blank_r=110)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
    sc = ContinuityScorer()
    chosen, ts_l, xs_l, ys_l = {}, [], [], []
    for i in range(len(GRAY)):
        bgr = np.repeat(GRAY[i][:, :, None], 3, axis=2)
        stb.step(bgr)
        cands = det.detect(bgr, i / FPS)
        tracks = trk.update(i / FPS, bgr, cands, stb)
        best = sc(tracks, i / FPS)
        lock = beam.update(i / FPS, best, stb)
        if lock is not None and lock.mode != "LOST":
            chosen[i] = (lock.x, lock.y)
            ts_l.append(i / FPS)
            xs_l.append(lock.x)
            ys_l.append(lock.y)
            det.feed_lock((lock.x, lock.y))
    idx = [i for i in range(LO, HI + 1) if i in chosen and has[i]]
    tot = int(has[LO:HI + 1].sum())
    if not idx:
        print("V_MIN=%-5.0f 无 LOCK" % vmin)
        return
    e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i]) for i in idx])
    print("V_MIN=%-5.0f 覆盖 %5.1f%%  err50 %5.1f  @40 %5.1f%%  @55 %5.1f%%"
          "  全段55 %5.1f%%  lock速度p50 %5.0f px/s"
          % (vmin, 100.0 * len(idx) / tot, np.median(e),
             100 * (e <= 40).mean(), 100 * (e <= 55).mean(),
             100.0 * (e <= 55).sum() / tot, binned_speed(ts_l, xs_l, ys_l)))


def main():
    _load()
    print("rec_success 判定段 %d..%d（%d 帧真值）  现役 ContinuityScorer + 全链"
          % (LO, HI, int((CROSS[LO:HI + 1, 0] > 0).sum())))
    print("真身参考：0.5s 分箱 p50 14 / p90 144 px/s；V_MIN=0 用 1 代替（避免除零，行为等价）")
    for v in (125.0, 60.0, 30.0, 1.0):
        run(v)
    T.V_MIN = 125.0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
