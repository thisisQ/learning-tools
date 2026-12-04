# -*- coding: utf-8 -*-
"""实机录相离线复算：同一批 arena 帧，跑同一条链，和实机 lock 逐帧对。

用途（本轮的问题）
------------------
第 5 局 61.0% PASSED，第 6/8 局 32.0/21.7% 被打回，锁速度 p50 从 106 涨到
144/155px/s（真身只有 110px/s）。到底是 `[01]~[04]` 在这批帧上自己选错，
还是实机侧（seed / 坐标 / 时间戳）和离线不一样 —— 只有拿录相同的帧复算才知道。

做法
----
录相是 `run_live --rec` 存的 **arena 裁切图**（`%05d_%07.3f.jpg`），没有整窗 UI，
所以不能走 `StageManager.update()`（那要整帧找盘）。这里用 `update_arena()`：
phase 判定（COUNT->TRACK->DONE）和 seed（`_measure_white` + EMA）都是**现役代码**，
只跳过外围找盘那一步。

真值
----
**没有真值**。实机这一局鼠标是我们自己驱动的，绿准心只说明"我们的鼠标在哪"，
不能当真值。所以本探针只回答一个问题：离线复算的 lock 轨道和实机一致吗？
  * 一致且都抖 → 是 `[01]~[04]` 在这批帧上选错，可在离线迭代修；
  * 离线平滑而实机抖 → 实机侧链路问题（时间戳/arena/seed），别再改算法。

用法
----
python tools/lie/probe_live_replay.py --dir logs/rec_live/rec_191056 \
    --live-log logs/live5/live_20261204_191051.txt --every 6
"""

import argparse
import os
import re
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie import (BeamFilter, DiscMatchDetector, DiscTracker2,  # noqa: E402
                      LiePipeline, Stabilizer)
from core.lie.stage_seed import StageManager                          # noqa: E402

FRAME_RE = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
LIVE_RE = re.compile(r"\s*(\d+)\s+([\d.]+)\s+TRACK.*?\((\d+),(\d+),(\w+)")


class _ArenaStage:
    """把 `StageManager.update_arena()` 包成 pipeline 认的 stage（只喂 arena 图）。"""

    def __init__(self, asset_dir: str) -> None:
        self.sm = StageManager(asset_dir)

    def reset(self) -> None:
        self.sm.reset()

    def update(self, arena_bgr, t):
        return self.sm.update_arena(arena_bgr, t)

    @property
    def phase(self) -> str:
        return self.sm.phase


def load_frames(d: str):
    out = []
    for name in os.listdir(d):
        m = FRAME_RE.match(name)
        if m:
            out.append((int(m.group(1)), float(m.group(2)), name))
    out.sort()
    return out


def load_live(path: str):
    rows = {}
    if not path or not os.path.isfile(path):
        return rows
    for ln in open(path, encoding="utf-8", errors="replace"):
        m = LIVE_RE.match(ln)
        if m:
            rows[int(m.group(1))] = (float(m.group(2)), int(m.group(3)),
                                     int(m.group(4)), m.group(5))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="run_live --rec 生成的 rec_* 目录")
    ap.add_argument("--live-log", default="", help="同一局的 live_*.txt，用于逐帧对")
    ap.add_argument("--asset-dir", default="assets/lie_ui")
    ap.add_argument("--period-sec", type=float, default=6.277)
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--every", type=int, default=6, help="每几帧打一行")
    a = ap.parse_args()

    frames = load_frames(a.dir)
    if not frames:
        print("目录里没有 %%05d_%%07.3f.jpg：%s" % a.dir)
        return 1
    live = load_live(a.live_log)

    stage = _ArenaStage(a.asset_dir)
    pipe = LiePipeline(stage, DiscMatchDetector(period_sec=a.period_sec,
                                                resp_min=a.resp_min),
                       DiscTracker2(), Stabilizer(), beam=BeamFilter(), servo=None)
    print("复算 %d 帧  %s  seed 走 update_arena/_measure_white" % (len(frames), a.dir))

    rows = []
    for n, t, name in frames:
        img = cv2.imread(os.path.join(a.dir, name), cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            continue
        lock = pipe.tick(img, t)
        if stage.phase == "TRACK":
            rows.append((n, t, None if lock is None else (lock.x, lock.y, lock.mode),
                         pipe.stab.ox, pipe.stab.oy))

    if not rows:
        print("没有 TRACK 帧（录制里 COUNT 之后没进 TRACK？）")
        return 1

    print("\n%5s %7s %-22s %-22s %s" % ("帧", "t(s)", "离线lock", "实机lock", "Δpx"))
    both = []
    for n, t, lock, ox, oy in rows:
        if n % a.every:
            continue
        off = "-" if lock is None else "(%.0f,%.0f,%-5s)" % lock
        lv = live.get(n)
        if lv is None:
            print("%5d %7.2f %-22s %-22s %s" % (n, t, off, "-", "-"))
            continue
        lvs = "(%d,%d,%-5s)" % (lv[1], lv[2], lv[3])
        if lock is None:
            d = "-"
        else:
            d = "%.0f" % float(np.hypot(lock[0] - lv[1], lock[1] - lv[2]))
            both.append(float(np.hypot(lock[0] - lv[1], lock[1] - lv[2])))
        print("%5d %7.2f %-22s %-22s %s" % (n, t, off, lvs, d))

    # 锁速度分布：真身只有 110px/s，p50 明显更大就说明在轨之间跳
    def speed(seq):
        v = [float(np.hypot(b[0] - c[0], b[1] - c[1])) / (b[2] - c[2])
             for c, b in zip(seq, seq[1:]) if b[2] - c[2] > 1e-6]
        return np.array(sorted(v))

    off_seq = [(r[2][0], r[2][1], r[1]) for r in rows if r[2] and r[2][2] == "LOCK"]
    lv_seq = [(v[1], v[2], v[0]) for k, v in sorted(live.items())]
    so, sl = speed(off_seq), speed(lv_seq)
    print("\nLOCK 点 %d（离线） / %d（实机）" % (len(off_seq), len(lv_seq)))
    for tag, s in (("离线", so), ("实机", sl)):
        if len(s):
            print("  %s 锁速度 p50 %6.1f  p90 %6.1f  max %6.1f  >300px/s %d/%d"
                  % (tag, np.median(s), np.percentile(s, 90), s[-1],
                     int((s > 300).sum()), len(s)))
    if both:
        b = np.array(both)
        print("  离线 vs 实机 lock 距离：p50 %.1fpx  p90 %.1fpx  最大 %.1fpx"
              % (np.median(b), np.percentile(b, 90), b.max()))
    xs = [r[0] for r in off_seq] or [0]
    ys = [r[1] for r in off_seq] or [0]
    print("  离线 x %d..%d  y %d..%d" % (min(xs), max(xs), min(ys), max(ys)))
    print("  稳定冲量 ox %.1f oy %.1f（末帧，石盘坐标=盘内-(ox,oy)）"
          % (rows[-1][3], rows[-1][4]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
