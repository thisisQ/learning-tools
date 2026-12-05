# -*- coding: utf-8 -*-
"""第 22 局实机录制：把 [01] 每帧的候选峰全摊开（第一次有实机 TRACK 帧可查）。

为什么
------
6 局实机（54.2 / 53.6 / 64.7 / 36.6 / 36.0 / 27.5）成组落在 53~65% 与 27~36% 两档，
而 fps / LOST 帧数 / 步长 / 速度 / 半径全部区分不开好坏局。锁点坐标这个可观测量
已经穷举，四条选轨补丁（速度门 / 跳变重置 / tid 沿用 / V_MIN）全部离线否证。
唯一没看过的东西是：**[01] 那一刻给了哪些峰、真身排第几**。

判据思路
--------
真值是鼠标（rec_success）0.5s 分箱 p50 **14px/s**、52% 帧 <20px/s —— 走走停停。
水波图案是绕盘匀速转（ω=1.003 rad/s），峰只会一直匀速漂。
所以若候选峰里存在「长时间几乎不动的峰」，那才像真身；全程匀速的峰是水波。

用法
----
python tools/lie/probe_live22_peaks.py --dir logs/live22/rec_105419 \
    --t0 49.43 --t1 52.5 --topn 5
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


class _ArenaStage:
    def __init__(self, asset_dir: str) -> None:
        self.sm = StageManager(asset_dir)

    def reset(self) -> None:
        self.sm.reset()

    def update(self, arena_bgr, t):
        return self.sm.update_arena(arena_bgr, t)


def load_frames(d: str):
    out = []
    for fn in sorted(os.listdir(d)):
        m = FRAME_RE.match(fn)
        if m:
            out.append((int(m.group(1)), float(m.group(2)), fn))
    out.sort(key=lambda z: z[1])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--assets", default="assets/lie_ui")
    ap.add_argument("--period-sec", type=float, default=6.2667)
    ap.add_argument("--t0", type=float, default=None, help="只看这之后（帧内时间戳）")
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--topn", type=int, default=5)
    a = ap.parse_args()

    frames = load_frames(a.dir)
    print("帧 %d   时间 %.3f .. %.3f s" % (len(frames), frames[0][1], frames[-1][1]))

    stage = _ArenaStage(a.assets)
    pipe = LiePipeline(stage, DiscMatchDetector(period_sec=a.period_sec),
                       DiscTracker2(), Stabilizer(), beam=BeamFilter(), servo=None)

    rows = []
    for n, t, fn in frames:
        img = cv2.imread(os.path.join(a.dir, fn), cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            continue
        lock = pipe.tick(img, t)
        if stage.sm.phase != "TRACK":
            continue
        pk = list(getattr(pipe.det, "last_peaks", []) or [])
        pk.sort(key=lambda z: -z[2])
        rows.append(dict(n=n, t=t, peaks=pk,
                         lock=(lock.x, lock.y) if lock is not None else None,
                         mode=lock.mode if lock is not None else "-"))

    if not rows:
        print("没有 TRACK 帧")
        return 1
    t_trk0 = rows[0]["t"]
    print("TRACK 首帧 t=%.3f  共 %d 帧" % (t_trk0, len(rows)))

    lo = a.t0 if a.t0 is not None else -1e9
    hi = a.t1 if a.t1 is not None else 1e9
    sel = [r for r in rows if lo <= r["t"] <= hi]

    print("\n每帧峰（相对 TRACK 起点 %.3f）：" % t_trk0)
    print("%8s %6s %-22s %s" % ("t(s)", "峰数", "lock", "top%d (x,y,score)" % a.topn))
    for r in sel:
        pts = "  ".join("(%3.0f,%3.0f,%.1f)" % (p[0], p[1], p[2])
                        for p in r["peaks"][:a.topn])
        lk = "-" if r["lock"] is None else "(%3.0f,%3.0f,%s)" % (
            r["lock"][0], r["lock"][1], r["mode"])
        print("%8.2f %6d %-22s %s" % (r["t"] - t_trk0, len(r["peaks"]), lk, pts))

    cnt = np.array([len(r["peaks"]) for r in rows])
    print("\n峰数量分布：p10 %d  p50 %d  p90 %d  max %d   零峰帧 %.0f%%"
          % (np.percentile(cnt, 10), np.percentile(cnt, 50), np.percentile(cnt, 90),
             cnt.max(), 100.0 * (cnt == 0).mean()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
