"""离线复查 [03] 的「起轨位置」与「盘外跳飞」来源（只读）。

要回答两个疑点（不动业务代码）：
  1. `blind_phase`（TRACK 开头 0.5P 内的盲区兜底）到底管不管得到起轨？——看
     0..0.5P / 0.5P..P / P 之后 三段里，**新起 track 的出生点**分别在哪，
     以及 [01] 从哪一帧才开始出候选。
  2. `LOCK` 跑到屏幕 (-90, 408) 是 [03] 在盘外起了新轨，还是 [02b] 累积偏移 /
     ContinuityScorer 外推带出去的 —— 逐帧打出生点、候选、stab 累积偏移。

坐标系：`detector` 给的候选是**盘内**（arena 裁切图内），`[03]` 的 track 是
**石盘**坐标（to_disc = 盘内 - 累积平移）。这里两边都换成盘内打出来，
`to_screen(qx,qy) = (qx+ox, qy+oy)`。

用法：
  PYTHONPATH=. python tools/lie/probe_track_birth.py --dir logs/live26/rec_124358
  # 想盯某一帧附近（相对本段第一帧的秒数）：
  PYTHONPATH=. python tools/lie/probe_track_birth.py --dir logs/live26/rec_124358 --focus 5.8
"""

import argparse
import glob
import math
import os
import re

import cv2
import numpy as np

from core.lie.detector import DiscMatchDetector
from core.lie.pipeline import ContinuityScorer
from core.lie.stabilizer import Stabilizer
from core.lie.stage_seed import (BOTTOM_EXCLUDE, EDGE_EX, SEED_EMA,
                                 TOP_EXCLUDE, WHITE_ON)
from core.lie.tracker import DiscTracker2

NAME = re.compile(r"^\d+_([\d.]+)\.jpg$")
CENTER = (375.0, 250.0)          # 盘心（盘内坐标）
ARENA = (750.0, 500.0)


def measure_white(gray):
    """现役口径（含 `:-EDGE_EX` 右切片）的白形质心，盘内坐标。"""
    roi = gray[TOP_EXCLUDE:-BOTTOM_EXCLUDE, :-EDGE_EX]
    mask = (roi > WHITE_ON).astype(np.uint8)
    if int(mask.sum()) < 200:
        return None
    n, _, st, cent = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None
    bi = max(range(1, n), key=lambda i: st[i, cv2.CC_STAT_AREA])
    if st[bi, cv2.CC_STAT_AREA] < 150:
        return None
    return (float(cent[bi][0]), float(cent[bi][1]) + TOP_EXCLUDE)


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((float(m.group(1)), f))
    out.sort(key=lambda r: r[0])
    return out


def outside(x, y):
    """盘内坐标是否跑出 arena（= 屏幕可见区）。"""
    return x < 0.0 or y < 0.0 or x > ARENA[0] or y > ARENA[1]


def run(d, period_sec, focus, track_t):
    fr = frames(d)
    if not fr:
        return
    stab = Stabilizer()
    det = DiscMatchDetector(period_sec=period_sec)
    trk = DiscTracker2()
    scorer = ContinuityScorer()

    t_start = fr[0][0]
    prev_tids = set()
    born_all = []        # (rel_t, tid, sx, sy, ox, oy, ncand, cands_screen)
    first_cand_t = None
    per_frame = []
    ema = None
    seed_used = None

    for t, p in fr:
        img = cv2.imread(p)
        if img is None:
            continue
        # COUNT 段照 pipeline 的做法喂 seed：`_measure_white` + SEED_EMA，
        # 再 `to_disc` 到石盘坐标。注意 pipeline 在 COUNT 段**不跑** `stab.step`，
        # 所以这里的 `step` 也必须放到 TRACK 段，否则 seed 会被已经攒下的偏移
        # 再平移一次（22 局 (403,224) 会被转成 (149,229)）。
        if track_t is not None and t < track_t:
            c = measure_white(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
            if c is not None:
                ema = c if ema is None else (ema[0] + SEED_EMA * (c[0] - ema[0]),
                                             ema[1] + SEED_EMA * (c[1] - ema[1]))
                seed_used = stab.to_disc(ema[0], ema[1])
                scorer.set_seed(seed_used, t)
        else:
            stab.step(img)
            scorer.set_offset(stab.ox, stab.oy)
        cands = det.detect(img, t)
        tracks = trk.update(t, img, cands, stab)
        best = scorer(tracks, t)

        rel = t - t_start
        if cands and first_cand_t is None:
            first_cand_t = rel
        # 候选换成盘内 = 石盘 + 累积平移
        cs_screen = [(c.cx, c.cy, c.conf) for c in cands]
        tid_now = {s.tid for s in tracks}
        for s in tracks:
            if s.tid in prev_tids:
                continue
            sx, sy = s.qx + stab.ox, s.qy + stab.oy
            born_all.append((rel, s.tid, sx, sy, stab.ox, stab.oy, len(cands), cs_screen))
        prev_tids = tid_now

        bx, by = (best.qx + stab.ox, best.qy + stab.oy) if best is not None else (None, None)
        per_frame.append((rel, len(cands), best.tid if best else -1,
                          bx, by, stab.ox, stab.oy, [s.tid for s in tracks],
                          [(c.cx, c.cy) for c in cands]))

    pr = 1000.0 if not born_all else None
    # ---------------------------------------------------------------- 概况
    print("===== %s =====" % d)
    print("  帧数 %d  时间 %.2f~%.2f s（相对首帧 %.2f s）"
          % (len(per_frame), fr[0][0], fr[-1][0], per_frame[-1][0] if per_frame else 0))
    ncand = [x[1] for x in per_frame]
    print("  每帧候选数：max %d  p90 %.0f  p50 %.0f  平均 %.2f"
          % (max(ncand), np.percentile(ncand, 90), np.percentile(ncand, 50), np.mean(ncand)))
    print("  [01] 首次出候选：%s  → 你担心的「0..0.5P 有没有候选」看这行"
          % ("%.2f s（相对首帧）" % first_cand_t if first_cand_t is not None else "全段无候选"))
    if seed_used is not None:
        print("  喂给 scorer 的 seed（石盘坐标）= (%.0f, %.0f)"
              % (seed_used[0], seed_used[1]))

    # ---------------------------------------------------------------- 起轨分段
    P = period_sec
    seg = [("0..0.5P", 0.0, 0.5 * P), ("0.5P..P", 0.5 * P, P), ("t>=P", P, 1e9)]
    print("\n  --- 新起 track 按时间分段（相对首帧）---")
    for name, lo, hi in seg:
        sub = [b for b in born_all if lo <= b[0] < hi]
        if not sub:
            print("  %-9s 起轨 0 条" % name)
            continue
        dists = [math.hypot(b[2] - CENTER[0], b[3] - CENTER[1]) for b in sub]
        out_n = sum(1 for b in sub if outside(b[2], b[3]))
        print("  %-9s 起轨 %3d 条，离盘心 p50 %.0f  p90 %.0f  max %.0f，出 arena %d 条"
              % (name, len(sub), np.percentile(dists, 50), np.percentile(dists, 90),
                 max(dists), out_n))
        far = [(b[0], b[1], b[2], b[3], b[4], b[5], b[6]) for b in sub
               if math.hypot(b[2] - CENTER[0], b[3] - CENTER[1]) > 200]
        for b in far[:12]:
            print("      远起轨 t=%.2f tid=%d 盘内(%.1f,%.1f) 累积偏移(%.1f,%.1f) 候选 %d 个"
                  % b)

    # ---------------------------------------------------------------- best 越界
    far_best = [x for x in per_frame if x[3] is not None and outside(x[3], x[4])]
    print("\n  --- best 落点跑出 arena 的帧 ---")
    if not far_best:
        print("  无（[03]+[04] 从未把落点送到屏幕外）")
    else:
        print("  共 %d 帧 / %d" % (len(far_best), len(per_frame)))
        for x in far_best[:10]:
            print("      t=%.2f 最佳tid=%d 盘内(%.1f,%.1f) 候选%d 偏移(%.1f,%.1f) 轨%s"
                  % (x[0], x[2], x[3], x[4], x[1], x[5], x[6], x[7]))

    big_jump = []
    for i in range(1, len(per_frame)):
        a, b = per_frame[i - 1], per_frame[i]
        if a[3] is None or b[3] is None:
            continue
        dd = math.hypot(b[3] - a[3], b[4] - a[4])
        if dd > 120.0:
            big_jump.append((b[0], dd, a[2], b[2], (a[3], a[4]), (b[3], b[4]), b[1],
                             b[5], b[6], b[8]))
    print("\n  --- best 单帧位移 >120px 的跳变 ---")
    if not big_jump:
        print("  无")
    for j in big_jump:
        print("      t=%.2f 跳 %.0fpx  tid %d->%d  (%.1f,%.1f)->(%.1f,%.1f) 候选%d 偏移(%.1f,%.1f)"
              % (j[0], j[1], j[2], j[3], j[4][0], j[4][1], j[5][0], j[5][1], j[6], j[7], j[8]))
        print("         候选: %s" % (" ".join("(%.0f,%.0f)" % c for c in j[9]) or "无"))

    # ---------------------------------------------------------------- focus
    if focus is not None:
        print("\n  --- focus %.2fs 前后各 8 帧 ---" % focus)
        idx = min(range(len(per_frame)), key=lambda i: abs(per_frame[i][0] - focus))
        for i in range(max(0, idx - 8), min(len(per_frame), idx + 9)):
            x = per_frame[i]
            print("      t=%.2f cand%d best_tid=%d lock(%s) 偏移(%.1f,%.1f) 轨%s 候选%s"
                  % (x[0], x[1], x[2],
                     ("%.1f,%.1f" % (x[3], x[4])) if x[3] is not None else "None",
                     x[5], x[6], x[7],
                     (" ".join("(%.0f,%.0f)" % c for c in x[8]) or "无")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--period-sec", type=float, default=6.2667)
    ap.add_argument("--focus", type=float, default=None, help="盯某一时刻（相对首帧秒）")
    ap.add_argument("--track-t", type=float, default=None,
                    help="该局 TRACK 起点（日志里的绝对 t）；给了才喂 scorer seed")
    a = ap.parse_args()
    run(a.dir, a.period_sec, a.focus, a.track_t)


if __name__ == "__main__":
    main()
