# -*- coding: utf-8 -*-
"""端到端 A/B：[01] 换 YOLO 选真 vs 现役 DiscMatch，同口径量 hitRatio。

旧闭环在方盘只有 12.1%、圆盘 47.0%（`probe_pipeline_closed --sweep diag2`），
病根是 `[01]` 自己封顶。这里把已验证 67.9%/69.8% 的 YOLO 选真接进真·五步栈，
用**同一段录像、同一套 [03][04]、同一个容差**跑一遍，看端到端还剩多少。

口径
----
真值：`--gt` 的 npy（第 i 行 = 帧 `--offset`+i，`[flag,x,y]`；flag>0 才计）。
命中：`lock` 与真值距离 ≤ `--hit`（默认 50px，和离线选真口径一致；另附 @40）。
COAST 的滑行位置计入（那就是实机输出），LOST / 无输出计 0。

分帧率
------
`--stride 2` = 每 2 帧喂 1 帧（帧号仍是原帧号，`t` 仍是真实时刻），
模拟实机 30fps；此时 `YoloDetector(fps=30, smooth_win=5)`，滞后压回 2 帧。

用法
----
python tools/lie/probe_pipeline_yolo.py --src logs/_sq/arena.avi \
    --gt logs/_sq/gt_cursor.npy --seg 0,1244 --det yolo,match
python tools/lie/probe_pipeline_yolo.py --src logs/_sq/arena.avi \
    --gt logs/_sq/gt_cursor.npy --seg 150,1244 --stride 2 --det yolo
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
                      LiePipeline, Stabilizer, YoloDetector)
from tools.lie.probe_pipeline_closed import _ReplayStage, pct      # noqa: E402


class Runner:
    def __init__(self, det, name, blind_sec=None, lock_mode="track"):
        self.det = det
        self.name = name
        self.stage = _ReplayStage(0, 10 ** 9, None)
        self.pipe = LiePipeline(self.stage, det, DiscTracker2(), Stabilizer(),
                                beam=BeamFilter(), blind_sec=blind_sec,
                                lock_mode=lock_mode)
        self.ms = []

    def tick(self, i, frame, t):
        self.stage.pos = i
        t0 = time.perf_counter()
        lock = self.pipe.tick(frame, t)
        self.ms.append((time.perf_counter() - t0) * 1e3)
        return lock


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--seg", default="", help="lo,hi 帧号（默认全片）")
    ap.add_argument("--hit", type=float, default=50.0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--det", default="yolo", help="逗号列表：yolo,match")
    ap.add_argument("--weights", default="logs/lie_runs/lie_try_v1/weights/best.pt")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--smooth-win", type=int, default=0, help="0=按 stride 自动(1→9, >1→5)")
    ap.add_argument("--blind-sec", type=float, default=None, help="默认问检测器")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--no-warm", action="store_true",
                    help="不喂 COUNT 预热帧（旧链会瞎 376 帧，只用于复现旧口径）")
    ap.add_argument("--start", type=int, default=-1,
                    help="TRACK 起始帧（默认=seg 下界）。之前的帧不喂，等于开局即测")
    ap.add_argument("--cursor-r", type=int, default=0,
                    help="只对 DiscMatch 生效：喂绿准心位置并挖 r 圆（查它是不是在读准心）")
    ap.add_argument("--shift", type=int, default=0,
                    help="零假设：真值错开 N 帧（查是不是锁到绿准心/位置先验）")
    a = ap.parse_args()

    gt = np.load(a.gt)
    truths = {a.offset + i: (float(gt[i, 1]), float(gt[i, 2]))
              for i in range(len(gt)) if gt[i, 0] > 0}
    if a.seg:
        lo, hi = (int(v) for v in a.seg.split(","))
    else:
        lo, hi = min(truths), max(truths)
    start = lo if a.start < 0 else a.start
    # 旧 `[01]` 要 COUNT 段养 hist，否则 TRACK 头 376 帧物理无输出（假失分）。
    # warm 起点默认往前推 377 帧，只喂不算分。
    # 预热起点：默认往前推 377 帧（够旧 [01] 攒满一个周期 P=376）。
    # `--no-warm` = 冷启动：TRACK 之前的帧一帧都不喂（复现旧口径）。
    warm = start if a.no_warm else max(0, start - 377)
    fps_in = 60.0 / a.stride
    win = a.smooth_win or (9 if a.stride == 1 else 5)

    seed = truths.get(lo - 1) or (374.0, 250.0)
    print("素材 %s | 帧 %d..%d（%d 真值帧，%.1fs @%.0ffps） | seed %s | hit<=%.0f"
          % (os.path.basename(a.src), lo, hi,
             sum(1 for f in truths if lo <= f <= hi), (hi - lo) / fps_in,
             fps_in, seed, a.hit))

    runners = []
    # `--det` 支持 `name:lock_mode`，例如 yolo,yolo:direct —— 一次解码跑两套下游，
    # 保证 [01] 的推理逐帧完全相同，单变量只差「要不要再套 [03][04]」。
    for spec in [s.strip() for s in a.det.split(",") if s.strip()]:
        nm, _, lm = spec.partition(":")
        lm = lm or "track"
        if nm == "yolo":
            det = YoloDetector(weights=a.weights, imgsz=a.imgsz, fps=fps_in,
                               smooth_win=win)
            bs = a.blind_sec if a.blind_sec is not None else None
            tag = "YOLO win%d" % win + ("" if lm == "track" else "/" + lm)
            runners.append(Runner(det, tag, bs, lock_mode=lm))
        elif nm == "match":
            # 抽帧时必须按时间戳取 t-P（帧号索引在 30fps 下会漂）；原帧率等价
            det = DiscMatchDetector(period=376, cursor_r=a.cursor_r,
                                    period_sec=(6.2667 if a.stride > 1 else 0.0))
            runners.append(Runner(det, "DiscMatch", 0.5 * 6.2667, lock_mode=lm))
        else:
            raise SystemExit("未知 --det %s" % nm)
    for r in runners:
        r.pipe.reset()
        r.stage.lo_seg = start            # 之前一律 TRACK（录像已是盘内裁切图）
        r.stage.seed = seed
        r.pipe._seed_px = seed            # blind_fill 用
        # 冷启动分支不走 COUNT，`tracker.set_seed` 不会被调用 → 种子轨缺失，
        # 那是第二个变量。这里显式建一次，保证 warm / no-warm 只差 hist 预热。
        if r.pipe.tracker is not None:
            r.pipe.tracker.set_seed(seed)
    print("配置：%s" % " | ".join(r.name for r in runners))

    cap = cv2.VideoCapture(a.src)
    recs = [[] for _ in runners]
    spd = [[] for _ in runners]
    rec_last = [None] * len(runners)
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if a.max_frames and i > a.max_frames:
            break
        if i > hi:
            break
        if i < warm:                      # 太早的帧直接跳（省解码）
            i += 1
            continue
        if a.stride > 1 and i % a.stride:
            i += 1
            continue
        t = i / 60.0
        if a.cursor_r and truths.get(i) is not None:
            for r in runners:
                r.det.set_cursor(truths[i])
        locks = [r.tick(i, frame, t) for r in runners]
        for k, lk in enumerate(locks):
            if lk is not None and start <= i <= hi:
                prev_lk = rec_last[k]
                rec_last[k] = (lk.x, lk.y)
                if prev_lk is not None:
                    spd[k].append(math.hypot(lk.x - prev_lk[0], lk.y - prev_lk[1])
                                  * (fps_in) / a.stride)
        if lo <= i <= hi:
            g = truths.get(i + a.shift)
            for k, lk in enumerate(locks):
                if g is None:
                    recs[k].append((i, "NOGT" if lk is None else lk.mode, 999.0, 0))
                elif lk is None:
                    recs[k].append((i, "LOST", 999.0, 1))
                else:
                    recs[k].append((i, lk.mode,
                                    math.hypot(lk.x - g[0], lk.y - g[1]), 1))
        i += 1
    cap.release()

    print("\n%-16s %6s %8s %8s %8s %8s  %s"
          % ("配置", "评帧", "hit@%.0f" % a.hit, "hit@40", "err_p50", "err_p90", "耗时/帧"))
    rows = []
    for k, r in enumerate(runners):
        rec = recs[k]
        if not rec:
            continue
        errs = np.asarray([e for _, _, e, h in rec if h and e < 900])
        has = np.asarray([h for *_, h in rec])
        hit = np.asarray([e <= a.hit for _, _, e, h in rec])
        hit40 = np.asarray([e <= 40.0 for _, _, e, h in rec])
        modes = {}
        for _, m, _, _ in rec:
            modes[m] = modes.get(m, 0) + 1
        n = len(rec)
        print("%-16s %6d %7.1f%% %7.1f%% %8.1f %8.1f  %6.1f ms"
              % (r.name, n, 100.0 * hit.mean(), 100.0 * hit40.mean(),
                 pct(errs, 50), pct(errs, 90), float(np.median(r.ms))))
        print("    mode: %s | 真值帧 %d"
              % (" ".join("%s=%d(%.0f%%)" % (m, c, 100.0 * c / n)
                          for m, c in sorted(modes.items())), int(has.sum())))
        sv = np.asarray(spd[k]) if spd[k] else np.zeros(1)
        print("    锁输出速度(px/s): p50 %.0f p90 %.0f | 真目标 110~136，鼠标 200~360 且抖"
              % (pct(sv, 50), pct(sv, 90)))
        # 早/中/晚三段，看开局盲区还占多少
        segs = []
        for q in range(3):
            part = rec[q * n // 3:(q + 1) * n // 3]
            segs.append(100.0 * np.mean([e <= a.hit for _, _, e, _ in part]))
        print("    分段 hit: 早 %.1f%% 中 %.1f%% 晚 %.1f%%" % tuple(segs))
        rows.append((r.name, 100.0 * hit.mean(), 100.0 * hit40.mean()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
