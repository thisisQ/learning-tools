# -*- coding: utf-8 -*-
"""闭环回归：把录像按时间喂进真·五步栈，量**真实** hit_40。

和前几个探针的区别
------------------
`probe_ghost_split` 里的 `hist[t-P]` 一直是**绿准心真值**，那是天花板。
这里 `hist` 来自 `[04] BeamFilter` 自己的输出 —— 错一次就会带着错下去。
只有这个数才决定能不能接 `[05]` 实机。

跑的是现役 `core/lie/`，一行不改：
    _ReplayStage(02a) -> Stabilizer(02b) -> DiscMatchDetector(01)
      -> DiscTracker2(03) -> BeamFilter(04)

为什么用假 stage
----------------
录像已经是 750×500 的石盘裁切图，里面没有 PRE_NOTICE / PASS / FAIL 这些整窗 UI，
`StageManager.update()` 找不到盘会一直 IDLE。所以按帧号直接报 COUNT / TRACK，
把 02a 的 UI 识别绕开 —— 这不是放宽标准，02a 在 M1/M2 已单独验收过。

口径
----
真值 = 绿准心（`find_crosshair`，严格判据），回落 `cursor.csv`（只取 inside=1）。
命中 = `lock` 与真值距离 ≤ `--hit`（默认 40px，与前几轮一致）。COAST 的滑行位置
也计入（它就是实机那一刻会输出给 [05] 的位置），LOST 计 0。

用法
----
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success --bgr   # 三通道残差对照
"""

import argparse
import math
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie import (BeamFilter, DiscMatchDetector, DiscTracker2,  # noqa: E402
                      LiePipeline, Stabilizer)
from core.lie.stage_seed import StageOut                             # noqa: E402
from tools.lie.judge_true_resid import (auto_seg, find_crosshair,    # noqa: E402
                                        load_cursor)


def load_ts(path):
    """ts.csv -> 每帧相对时间（秒）。"""
    out = []
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split(",")
        it = head.index("t_rel")
        for line in f:
            p = line.strip().split(",")
            if len(p) > it:
                try:
                    out.append(float(p[it]))
                except ValueError:
                    pass
    return out


class _ReplayStage:
    """鸭子型 [02a]：按帧号报 COUNT / TRACK / DONE，不碰 UI 识别。"""

    def __init__(self, lo_seg: int, hi_seg: int, seed=None) -> None:
        self.lo_seg = int(lo_seg)
        self.hi_seg = int(hi_seg)
        self.seed = seed
        self.i = -1

    def reset(self) -> None:
        self.i = -1

    def update(self, frame_bgr, t):
        self.i += 1
        if self.i > self.hi_seg + 30:
            return StageOut("DONE", None, None, self.seed, None)
        if self.i < self.lo_seg:
            return StageOut("COUNT", (0, 0), frame_bgr, self.seed, None)
        return StageOut("TRACK", (0, 0), frame_bgr, self.seed, None)


def build_truth(src, ax, ay, aw, ah):
    """逐帧绿准心（严格判据），回落 cursor.csv。返回 (truths, n_green, n_cursor)。

    两个来源的分工：绿准心只在鼠标压在岩石上时才会被游戏画出来（实测整段只有
    357/2100 帧可测），所以大部分帧必须靠 `cursor.csv` 补 —— 那是鼠标的真实位置，
    绿准心就画在那，只是判定阈值（12~400 像素、外接框 ≤40）拿不到。
    """
    curb = load_cursor(os.path.join(os.path.dirname(src), "cursor.csv"))
    cap = cv2.VideoCapture(src)
    truths, n_green, n_cur = {}, 0, 0
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        sub = frame[ay:ay + ah, ax:ax + aw] if aw > 0 else frame
        pos, _why = find_crosshair(sub)
        if pos is not None:
            truths[i] = (float(pos[0]), float(pos[1]))
            n_green += 1
        c = curb.get(i)
        if c is not None:
            n_cur += 1
            truths.setdefault(i, c)
        i += 1
    cap.release()
    return truths, n_green, n_cur


def pct(arr, q):
    return float(np.percentile(arr, q)) if len(arr) else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="")
    ap.add_argument("--src", default="")
    ap.add_argument("--seg", default="")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--hit", type=float, default=40.0)
    ap.add_argument("--blank-r", type=int, default=110)
    ap.add_argument("--gate", type=float, default=0.0, help="0=用 [03] 默认")
    ap.add_argument("--bgr", action="store_true",
                    help="三通道残差（和探针严格同源，但要多 280MB 内存）")
    ap.add_argument("--cursor-r", type=int, default=26)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--oracle-hist", action="store_true",
                    help="hist 换成真值（分锅用：判 [01] 实现有没有 bug，不代表实机）")
    a = ap.parse_args()

    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
    if not a.src:
        print("要 --dir 或 --src")
        return 1
    ts = load_ts(os.path.join(os.path.dirname(a.src), "ts.csv"))
    cap0 = cv2.VideoCapture(a.src)
    if not cap0.isOpened():
        print("打不开 %s" % a.src)
        return 1
    fw = int(cap0.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap0.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap0.release()
    ax = ay = 0
    aw, ah = fw, fh          # 录像本身就是石盘裁切图，整帧即 arena
    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
    else:
        seg = auto_seg(a.src, ax, ay, aw, ah)
        if seg is None:
            print("自动分段失败，用 --seg lo,hi 指定")
            return 1
        lo_seg, hi_seg = seg
    print("追踪段 %d..%d（%.1fs）  周期 %d 帧  hit<=%.0fpx  残差=%s"
          % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0, a.period, a.hit,
             "BGR" if a.bgr else "灰度"))

    t0 = time.perf_counter()
    truths, n_green, n_cur = build_truth(a.src, ax, ay, aw, ah)
    print("真值 %d 帧（绿准心 %d + cursor 补齐 %d），加载 %.1fs"
          % (len(truths), n_green, n_cur, time.perf_counter() - t0))

    seed = truths.get(lo_seg - 1) or (376.0, 253.0)
    det = DiscMatchDetector(period=a.period, blank_r=a.blank_r,
                            cursor_r=a.cursor_r, store_bgr=a.bgr)
    trk = DiscTracker2(gate=a.gate) if a.gate > 0 else DiscTracker2()
    pipe = LiePipeline(_ReplayStage(lo_seg, hi_seg, seed), det, trk,
                       Stabilizer(), beam=BeamFilter())

    cap = cv2.VideoCapture(a.src)
    curb = load_cursor(os.path.join(os.path.dirname(a.src), "cursor.csv"))
    recs = []          # (i, mode, err, has_truth, seg_k)
    d1 = []            # [01] 原始 top-1 误差（绕过 [03][04]，用来分锅）
    t_cost = []
    t_work = []
    i = 0
    n_cand = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if a.max_frames and i > a.max_frames:
            break
        if i > hi_seg + 60:            # 结算后再跑 1s 只为验证 DONE 复位
            break
        t = ts[i] if i < len(ts) else i / 60.0
        det.set_cursor(curb.get(i))
        t1 = time.perf_counter()
        lock = pipe.tick(frame, t)
        if a.oracle_hist:
            # 覆盖 [04] 回传的 hist，让下一周期抹的位置是"真值"而不是自己的输出。
            # 只用来分离「[01] 实现错」和「闭环误差连锁」，不是实机口径。
            det.feed_lock(truths.get(i))
        dt = time.perf_counter() - t1
        t_cost.append(dt)
        if lo_seg <= i <= hi_seg:
            n_cand += int(getattr(det, "last_resp", None) is not None)
            if getattr(det, "last_resp", None) is not None:
                t_work.append(dt)
            g = truths.get(i)
            pk = det.last_peaks if hasattr(det, "last_peaks") else None
            if g is not None and pk:
                d1.append(math.hypot(pk[0][0] - g[0], pk[0][1] - g[1]))
            if g is not None:
                if lock is None:
                    recs.append((i, "LOST", 999.0, 1, i))
                else:
                    e = math.hypot(lock.x - g[0], lock.y - g[1])
                    recs.append((i, lock.mode, e, 1, i))
            else:
                recs.append((i, "LOST" if lock is None else lock.mode, 999.0, 0, i))
        i += 1
    cap.release()

    if not recs:
        print("没录到有效帧")
        return 1

    print("\n=== 闭环命中（%d 帧，其中有效真值 %d 帧）==="
          % (len(recs), sum(r[3] for r in recs)))
    modes = {}
    for r in recs:
        modes[r[1]] = modes.get(r[1], 0) + 1
    print("  mode 分布：" + "  ".join("%s %d(%.0f%%)" % (
        k, v, 100.0 * v / len(recs)) for k, v in sorted(modes.items())))
    print("  resp 有输出的帧 %d / %d（%.0f%%）"
          % (n_cand, len(recs), 100.0 * n_cand / max(1, len(recs))))

    segs = (("盲区 t<P", lambda k: k < lo_seg + a.period),
            ("P..2P", lambda k: lo_seg + a.period <= k < lo_seg + 2 * a.period),
            ("t>=2P", lambda k: k >= lo_seg + 2 * a.period))
    print("\n  %-10s %6s %8s %8s %8s" % ("分段", "n", "hit_40", "err_p50", "err_p90"))
    all_e = []
    for nm, fn in segs:
        sub = [r for r in recs if r[3] and fn(r[0])]
        if not sub:
            continue
        e = np.array([r[2] for r in sub])
        all_e.extend(e.tolist())
        print("  %-10s %6d %7.1f%% %8.1f %8.1f"
              % (nm, len(sub), 100.0 * (e <= a.hit).mean(),
                 float(np.median(e)), pct(e, 90)))
    ae = np.array(all_e)
    print("  %-10s %6d %7.1f%% %8.1f %8.1f"
          % ("全段", len(ae), 100.0 * (ae <= a.hit).mean(),
             float(np.median(ae)), pct(ae, 90)))

    if d1:
        v = np.array(d1)
        print("\n=== 分锅：[01] 原始 top-1（绕过 [03][04]）===")
        print("  命中 %6.1f%%   err p50 %5.1f  p90 %6.1f   n=%d"
              % (100.0 * (v <= a.hit).mean(), float(np.median(v)),
                 pct(v, 90), len(v)))
        print("  → 这个数高而上面的闭环低 = 锅在 [03]/[04]；两者都低 = 锅在 [01]")

    tc = np.array(t_cost)
    print("\n=== 性能 ===\n  单帧 p50 %.1fms  p90 %.1fms（预算 16.7ms）"
          % (1000 * float(np.median(tc)), 1000 * pct(tc, 90)))
    if t_work:
        tw = np.array(t_work)
        print("  真跑满的帧 p50 %.1fms  p90 %.1fms  n=%d（含 [01] 全流程 + [03][04]）"
              % (1000 * float(np.median(tw)), 1000 * pct(tw, 90), len(tw)))
    print("  判据：hit_40 >= 70%% 且 err_p50 <= 25px → 可接 [05] 实机")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
