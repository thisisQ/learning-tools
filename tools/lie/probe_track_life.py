"""实测 track 寿命与「速度先验有没有着力点」（只读）。

背景：第 26 局给 [03] 匈牙利指派加了速度先验（V_PRIOR=105px/s 软约束），
结果 err 189.64，比第 24 局基线 92.11 差一倍。单局不能定论（历史 err 跨 92~493），
所以先查一个更根本的问题：**速度先验只在「同一 track 的连续两帧」之间起作用**。
若 track 大多活不过 2 帧（每帧重建），这刀根本没有着力点，改它注定无效。

输出：
  * track 寿命分布（帧数）、单帧短命轨占比
  * 被选为 best 的那条轨，寿命分布
  * W_V=0 与 W_V=V_PRIOR_W 的对照（同帧序列，单变量）
  * 两模式选出的 best 位置差、跳变次数

用法：
  PYTHONPATH=. python tools/lie/probe_track_life.py --dir logs/live26/rec_124358
  PYTHONPATH=. python tools/lie/probe_track_life.py --dir logs/live26/rec_124358 --wv 0,0.6
"""

import argparse
import glob
import math
import os
import re
from collections import Counter, defaultdict

import cv2
import numpy as np

from core.lie.detector import DiscMatchDetector
from core.lie.pipeline import ContinuityScorer
from core.lie.stabilizer import Stabilizer
from core.lie.tracker import DiscTracker2
import core.lie.tracker as TK

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    out.sort(key=lambda r: r[1])
    return out


def run(d, wv, period_sec):
    """跑一遍完整 [02b]->[01]->[03]->[04]，记 track 寿命与 best 轨迹。"""
    TK.W_V = float(wv)
    fr = frames(d)
    if not fr:
        return None
    stab = Stabilizer()
    det = DiscMatchDetector(period_sec=period_sec)
    trk = DiscTracker2()
    scorer = ContinuityScorer()

    born = {}          # tid -> 出生帧序号
    last_seen = {}     # tid -> 最后出现的帧序号
    life = {}          # tid -> 存活帧数（出现次数）
    best_tids = []
    best_xy = []
    prev_t = None
    jumps = 0
    steps = []

    for k, (n, t, p) in enumerate(fr):
        img = cv2.imread(p)
        if img is None:
            continue
        dt = 60.0 if prev_t is None else (t - prev_t)
        prev_t = t
        stab.step(img)
        cands = det.detect(img, t)
        tracks = trk.update(t, img, cands, stab)
        best = scorer(tracks, t)

        for s in tracks:
            if s.tid not in born:
                born[s.tid] = k
            last_seen[s.tid] = k
            life[s.tid] = life.get(s.tid, 0) + 1

        if best is not None:
            best_tids.append(best.tid)
            best_xy.append((best.qx, best.qy))
            if len(best_xy) > 1 and best_xy[-2] is not None:
                d0 = math.hypot(best_xy[-1][0] - best_xy[-2][0],
                                best_xy[-1][1] - best_xy[-2][1])
                steps.append(d0 / max(dt, 1e-3))     # px/s（dt 已是秒）
                if d0 > 120.0:
                    jumps += 1
        else:
            best_xy.append(None)

    return dict(life=life, best_tids=best_tids, best_xy=best_xy,
                jumps=jumps, steps=steps, nframes=len(fr))


def describe(tag, r):
    if r is None:
        print("%s: 无帧" % tag)
        return
    life = r["life"]
    vals = sorted(life.values(), reverse=True)
    short = sum(1 for v in vals if v <= 2)
    print("\n===== %s =====" % tag)
    print("  帧数 %d，track 总数 %d" % (r["nframes"], len(vals)))
    if vals:
        print("  寿命（出现帧数）：max %d  p90 %.0f  p50 %.0f  p10 %.0f"
              % (vals[0], np.percentile(vals, 90), np.percentile(vals, 50),
                 np.percentile(vals, 10)))
        print("  寿命<=2 帧的 track 占比 %.1f%%（每帧重建 = 速度先验无着力点）"
              % (100.0 * short / len(vals)))
        print("  寿命>=8 帧的 track 数 %d" % sum(1 for v in vals if v >= 8))
    # best 轨的寿命
    bl = [life.get(tid, 0) for tid in r["best_tids"]]
    if bl:
        print("  被选为 best 的轨寿命：p50 %.0f  p90 %.0f  max %d"
              % (np.percentile(bl, 50), np.percentile(bl, 90), max(bl)))
        print("  best 轨「首次出现」占比 %.1f%%（选中刚起的新轨）"
              % (100.0 * sum(1 for x in bl if x == 1) / len(bl)))
    st = r["steps"]
    if st:
        print("  best 跳变（单帧>120px）%d 次 / %d 步" % (r["jumps"], len(st)))
        print("  best 速度 p50 %.0f  p90 %.0f px/s" % (
            np.percentile(st, 50), np.percentile(st, 90)))


def compare(d, wvs, period_sec):
    res = {}
    for wv in wvs:
        res[wv] = run(d, wv, period_sec)
    keys = [w for w in wvs if res[w] is not None]
    for wv in keys:
        describe("W_V = %.2f" % wv, res[wv])
    if len(keys) == 2:
        a, b = res[keys[0]], res[keys[1]]
        n = min(len(a["best_xy"]), len(b["best_xy"]))
        dif = []
        for i in range(n):
            p, q = a["best_xy"][i], b["best_xy"][i]
            if p is None or q is None:
                continue
            dif.append(math.hypot(p[0] - q[0], p[1] - q[1]))
        if dif:
            dif = np.array(dif)
            print("\n--- 两模式 best 位置差（同帧序列，石盘坐标）---")
            print("  差 >60px 的帧占比 %.1f%%  p50 %.1f  p90 %.1f  max %.0f"
                  % (100.0 * (dif > 60).mean(), np.percentile(dif, 50),
                     np.percentile(dif, 90), dif.max()))
            print("  → 若占比极低，说明这刀在实际数据里几乎没改变任何指派")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--wv", default="0,0.6", help="逗号分隔的 W_V 值")
    ap.add_argument("--period-sec", type=float, default=6.2667)
    a = ap.parse_args()
    wvs = [float(x) for x in a.wv.split(",") if x.strip()]
    compare(a.dir, wvs, a.period_sec)


if __name__ == "__main__":
    main()
