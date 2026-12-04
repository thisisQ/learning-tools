"""只读诊断：量 [01] 的 `_pick_lag` 到底取到了**第几帧**。

不跑残差/相减，只把帧推进 ring 再调 `_pick_lag`，因此比闭环探针快 40 倍。
用来回答「按时间戳取参考帧」为什么会让 P..2P 从 75.3% 掉到 18.9%：
是帧选的偏了，还是选得对但残差本身不行。

    python tools/lie/probe_lag_pick.py --dir logs/rec_success --period-sec 6.2667

输出 `lag = n - j` 的分布。`lag == period` 才是帧号口径的那一帧；`lag == period+1`
说明稳定取早一帧（周期常量给大了半个帧间隔就会这样 —— 6.277 就是这种情况）。
"""

import argparse
import os
import sys
from collections import Counter

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie.detector import DiscMatchDetector  # noqa: E402


def load_ts(path):
    if not os.path.exists(path):
        return None
    out = []
    for ln in open(path, encoding="utf-8").read().splitlines()[1:]:
        parts = ln.split(",")
        if len(parts) > 1 and parts[1].strip():
            out.append(float(parts[1]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="")
    ap.add_argument("--src", default="")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--period-sec", type=float, default=6.2667)
    ap.add_argument("--max-frames", type=int, default=0)
    a = ap.parse_args()

    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
    if not a.src or not os.path.exists(a.src):
        print("要 --dir 或 --src")
        return 1
    ts = load_ts(os.path.join(os.path.dirname(a.src), "ts.csv"))
    if ts is None:
        print("缺 ts.csv，没法按时间戳量")
        return 1

    det = DiscMatchDetector(period=a.period, period_sec=a.period_sec)
    cap = cv2.VideoCapture(a.src)
    if not cap.isOpened():
        print("打不开 %s" % a.src)
        return 1
    dt = []
    lags = Counter()
    none_n = 0
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if a.max_frames and i >= a.max_frames:
            break
        t = ts[i] if i < len(ts) else i / 60.0
        det._push(frame, False, t)
        j = det._pick_lag(t)
        if j is None:
            none_n += 1
        else:
            lag = det._n - ((det._n - len(det._frames) + 1) + j)
            lags[lag] += 1
            dt.append(t - det._t[j])
        i += 1
    cap.release()

    tot = sum(lags.values())
    print("帧 %d  有 lag %d  无 lag %d" % (i, tot, none_n))
    if not tot:
        return 0
    print("lag(=n-j) 分布：")
    for k in sorted(lags):
        print("  lag=%d  %5d 帧  %5.1f%%   %s"
              % (k, lags[k], 100.0 * lags[k] / tot,
                 "<- 帧号口径" if k == a.period else ""))
    diffs = [k - a.period for k in lags for _ in range(lags[k])]
    diffs.sort()
    print("lag-period: p5 %.0f  p50 %.0f  p95 %.0f  (0=与帧号口径一致)"
          % tuple([diffs[int(len(diffs) * q)] for q in (0.05, 0.5, 0.95)]))
    print("实际取到的 (t - t_ref) p5 %.4f p50 %.4f p95 %.4f s（标称 %.4f）"
          % (sorted(dt)[int(len(dt) * .05)], sorted(dt)[int(len(dt) * .5)],
             sorted(dt)[int(len(dt) * .95)], a.period_sec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
