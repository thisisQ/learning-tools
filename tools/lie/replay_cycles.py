"""离线回归：[02] 阶段机 + 白光锁种，跑真机 `photo1/cycle_*` 实拍切片。

素材形态（实测）
---------------
`photo1/cycle_00001..00352/`，每个目录 40 张 `750x500` BMP + `capture.txt`：
    cycle_00001_0000001_000.011218s.bmp
文件名里**自带时间戳**（秒），相邻两张差 8ms，等于每个时刻抓了两帧。
帧已是石盘裁切图（`capture.txt` 里 `ROI=(309,147,750,500)`），所以走
`StageManager.update_arena()`，不需要外围找盘。

用法
----
    python tools/lie/replay_cycles.py                    # 前 5 组
    python tools/lie/replay_cycles.py --cycles 20        # 前 20 组
    python tools/lie/replay_cycles.py --verbose          # 逐帧打
 
验收口径（M2）
-------------
* `COUNT` 期间**锁种率**：能测到白光质心的时刻占比，目标 100%；
* 切 `TRACK` 的时刻是否落在 `cd_start` / 亮像素跌破 1500；
* 每组的 seed 抖动（同一组 20 个时刻质心应几乎不动）。
"""

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2
import numpy as np

from core.lie.stage_seed import StageManager

DEFAULT_ROOT = r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1"
TS_RE = re.compile(r"_(\d+\.\d+)s\.bmp$")


def read_bgr(path: str):
    """OpenCV 读不了中文路径，必须 fromfile + imdecode。"""
    buf = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def cycle_frames(d: str):
    """返回 [(t_sec, path)]，按文件名里的时间戳升序。"""
    out = []
    for p in glob.glob(os.path.join(d, "*.bmp")):
        m = TS_RE.search(os.path.basename(p))
        if m:
            out.append((float(m.group(1)), p))
    out.sort()
    return out


def run_cycle(d: str, mgr: StageManager, verbose: bool = False):
    items = cycle_frames(d)
    if not items:
        return None
    mgr.reset()
    seeds, brights, phases = [], [], []
    track_at = None
    n_count = 0          # COUNT 期间喂过多少帧（锁种率的分母只能是这个）
    n_lock = 0
    for t, p in items:
        bgr = read_bgr(p)
        if bgr is None:
            continue
        out = mgr.update_arena(bgr, t)
        c, cnt = mgr._measure_white(bgr)
        phases.append(out.phase)
        brights.append(cnt)
        # 只在**严格 COUNT** 的帧上算锁种率：切 TRACK 那一帧白光已淡出，
        # 记进去会把分母抬高、把指标压低（第一版就吃了这个亏：85.7%）
        if out.phase == "COUNT":
            n_count += 1
            if c is not None:
                n_lock += 1
        if c is not None:
            seeds.append((t, c))
        if out.phase == "TRACK" and track_at is None:
            track_at = t
        if verbose:
            print("    t=%7.3f  %-6s  bright=%5d  white=%s  seed=%s"
                  % (t, out.phase, cnt,
                     "-" if c is None else "(%.0f,%.0f)" % c,
                     "-" if out.seed is None else "(%.0f,%.0f)" % out.seed))
    n = len(phases)
    return {
        "name": os.path.basename(d),
        "n": n,
        "lock": n_lock,
        "count_n": n_count,
        "lock_rate": (n_lock / n_count) if n_count else 0.0,
        "track_at": track_at,
        "seed": mgr.seed,
        "bright_max": int(max(brights)) if brights else 0,
        "bright_min": int(min(brights)) if brights else 0,
        "phases": "".join({"COUNT": "C", "TRACK": "T", "DONE": "D",
                           "IDLE": ".", "NOTICE": "N"}.get(x, "?") for x in phases),
        "seed_spread": (float(np.hypot(np.ptp([s[1][0] for s in seeds]),
                                       np.ptp([s[1][1] for s in seeds])))
                        if len(seeds) > 1 else 0.0),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--cycles", type=int, default=5)
    ap.add_argument("--asset-dir", default="")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)

    dirs = sorted(d for d in glob.glob(os.path.join(a.root, "cycle_*"))
                  if os.path.isdir(d))[:a.cycles]
    if not dirs:
        print("没找到 cycle_* 目录: %s" % a.root)
        return 1

    mgr = StageManager(a.asset_dir)
    print("素材 %d 组；石盘定位可用=%s  特效可用=%s"
          % (len(dirs), mgr.locator.usable, mgr.fx.usable))
    print()
    print("%-12s %4s %8s %8s %9s %10s %7s  %s"
          % ("cycle", "帧", "锁种率", "切TRACK", "seed", "质心抖动", "亮峰", "阶段"))
    rows = []
    for d in dirs:
        r = run_cycle(d, mgr, verbose=a.verbose)
        if r is None:
            continue
        rows.append(r)
        print("%-12s %4d %5.0f%% %8s %9s %8.1fpx %7d  %s"
              % (r["name"], r["n"], 100 * r["lock_rate"],
                 "-" if r["track_at"] is None else "%.2fs" % r["track_at"],
                 "-" if r["seed"] is None else "(%.0f,%.0f)" % r["seed"],
                 r["seed_spread"], r["bright_max"], r["phases"]))
    if rows:
        lr = float(np.mean([r["lock_rate"] for r in rows]))
        print()
        print("平均锁种率 %.1f%%（目标 100%%）；切 TRACK 的组占 %.0f%%"
              % (100 * lr, 100 * np.mean([r["track_at"] is not None for r in rows])))
    print("\n注：'C' 倒计时 / 'T' 追踪 / 'D' 结束 / '.' 未入局 / 'N' 预警")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
