# -*- coding: utf-8 -*-
"""第 22 局录制：把全图峰都抓出来做轨迹关联，找「走走停停」的那个峰。

背景
----
现役 `DiscMatchDetector` 是 `topk=3` + `nms_r=120`：选一个峰就把 120px 内全抹掉，
而 `boxFilter(ksize=111)` 本身把强残差晕到 ~110px。所以 [01] 每帧只递 3 个候选，
且 3 个峰两两相距 >=120px —— 「真身排第几」其实是在 3 个里挑，甚至可能排第 4 被
截断，我们从来没看过。

实机数据（第 22 局，交棒后）已经暴露两处分数并列：
  t=3.78  55.3 / 53.5 / 51.4   ← 三个峰几乎并列，选谁都是抛硬币
  t=6.28  50.6 / 50.0          ← 差 0.6 分
而 ContinuityScorer 只按外推距离选，**完全不看「这个峰像不像会走走停停的真身」**。

判据
----
真值（rec_success 鼠标）0.5s 分箱 p50 14px/s、52% 帧 <20px/s = 走走停停；
水波图案绕盘匀速转（ω=1.003 rad/s），峰只会匀速漂。
所以这里放开 topk/nms 取全图峰，用最近邻关联成轨迹，看有没有「长时间低位移」的轨迹。

用法
----
python tools/lie/probe_live22_peaks.py            # 峰数分布
python tools/lie/probe_peak_tracks.py --dir logs/live22/rec_105419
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
    ap.add_argument("--topk", type=int, default=8)
    # nms_r 必须 >= boxFilter 晕染半径（ksize=111 把强残差晕到 ~110px），
    # 否则抓到的多个峰只是同一晕染块内的局部抖动 —— 12 个峰、位移全都 30~65px
    # 却「静止占比 1%」就是这么来的，不是真身。
    ap.add_argument("--nms-r", type=int, default=120)
    ap.add_argument("--link-r", type=float, default=80.0)
    ap.add_argument("--link-dt", type=float, default=0.45)
    a = ap.parse_args()

    frames = load_frames(a.dir)
    stage = _ArenaStage(a.assets)
    det = DiscMatchDetector(period_sec=a.period_sec, topk=a.topk, nms_r=a.nms_r)
    pipe = LiePipeline(stage, det, DiscTracker2(), Stabilizer(),
                       beam=BeamFilter(), servo=None)

    rows = []
    for n, t, fn in frames:
        img = cv2.imread(os.path.join(a.dir, fn), cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            continue
        lock = pipe.tick(img, t)
        if stage.sm.phase != "TRACK":
            continue
        pk = sorted(list(getattr(det, "last_peaks", []) or []), key=lambda z: -z[2])
        rows.append(dict(t=t, peaks=pk,
                         lock=(lock.x, lock.y) if lock is not None else None,
                         mode=lock.mode if lock is not None else "-"))
    if not rows:
        print("没有 TRACK 帧")
        return 1
    t0 = rows[0]["t"]

    cnt = np.array([len(r["peaks"]) for r in rows])
    print("TRACK %d 帧 / %.1fs   topk=%d nms_r=%d   峰数 p50 %d p90 %d max %d"
          % (len(rows), rows[-1]["t"] - t0, a.topk, a.nms_r,
             np.percentile(cnt, 50), np.percentile(cnt, 90), cnt.max()))

    # ---- 最近邻关联成轨迹（一帧只能喂一条轨迹，否则 dt=0 会把速度算成天文数字）
    tracks = []       # [ [(t,x,y,sc), ...], ... ]
    for r in rows:
        used = set()
        for px, py, sc in r["peaks"]:
            best, bd = None, a.link_r
            for k, tr in enumerate(tracks):
                if k in used or r["t"] - tr[-1][0] > a.link_dt:
                    continue
                d = float(np.hypot(px - tr[-1][1], py - tr[-1][2]))
                if d < bd:
                    bd, best = d, k
            if best is not None:
                used.add(best)
                tracks[best].append((r["t"], px, py, sc))
            else:
                tracks.append([(r["t"], px, py, sc)])
                used.add(len(tracks) - 1)

    tracks.sort(key=lambda tr: -len(tr))
    print("\n%-4s %5s %7s %7s %7s %8s %8s %8s %7s %14s"
          % ("#", "帧数", "t起", "t止", "位移p50", "速度p50", "速度p90", "静止%", "分p50",
             "位置中位(x,y)"))
    keep = [tr for tr in tracks if len(tr) >= 12]
    for i, tr in enumerate(keep[:14], 1):
        t = np.array([z[0] for z in tr]); x = np.array([z[1] for z in tr])
        y = np.array([z[2] for z in tr]); s = np.array([z[3] for z in tr])
        step = np.hypot(np.diff(x), np.diff(y))
        dt = np.maximum(np.diff(t), 1e-9)
        v = step / dt
        print("%-4d %5d %7.1f %7.1f %7.1f %8.0f %8.0f %7.0f%% %7.1f %14s"
              % (i, len(tr), t[0] - t0, t[-1] - t0, np.median(step),
                 np.median(v), np.percentile(v, 90),
                 100.0 * (v < 40).mean(), np.median(s),
                 "(%3.0f, %3.0f)" % (np.median(x), np.median(y))))
    print("\n（速度 p50 < 40px/s 且静止占比 > 40% 的才像真身；真值 p50 14 / 静止 52%）")

    # ---- lock 自己的轨迹
    lt = [(r["t"], r["lock"][0], r["lock"][1]) for r in rows
          if r["lock"] is not None and r["mode"] != "LOST"]
    if len(lt) > 5:
        t = np.array([z[0] for z in lt]); x = np.array([z[1] for z in lt])
        y = np.array([z[2] for z in lt])
        v = np.hypot(np.diff(x), np.diff(y)) / np.maximum(np.diff(t), 1e-9)
        print("\n现役 lock：速度 p50 %.0f p90 %.0f   静止(<40px/s) %.0f%%"
              % (np.median(v), np.percentile(v, 90), 100.0 * (v < 40).mean()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
