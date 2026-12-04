"""离线复算实机录制（`run_live.py --rec` 的产物），定位 [01] 为什么不出峰。

用法：
    python tools/lie/probe_live_rec.py logs/_live_rec/rec_175957 188

输出三段：
  1. 逐秒统计：每帧候选数、最高分；
  2. 峰位连续性：相邻出峰帧的跳距（真身 110px/s @29fps ≈ 3.8px/帧）；
  3. 若全程无峰，打印 `_align` 的失败原因（cur/prev 尺寸、白像素数）。

只读诊断，不改任何判据。
"""

import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie.detector import DiscMatchDetector   # noqa: E402
from core.lie.stabilizer import Stabilizer       # noqa: E402


def main(argv) -> int:
    d = argv[1] if len(argv) > 1 else ""
    if not d or not os.path.isdir(d):
        print("用法: probe_live_rec.py <rec_dir> [period]")
        return 1
    period = int(argv[2]) if len(argv) > 2 else 188
    fs = sorted(glob.glob(os.path.join(d, "*.jpg")))
    if not fs:
        print("目录里没有 jpg")
        return 1
    ts = np.array([float(os.path.basename(p).split("_")[-1][:-4]) for p in fs])
    print("帧数 %d  t %.2f~%.2f s  period=%d" % (len(fs), ts[0], ts[-1], period))

    det = DiscMatchDetector(period=period)
    stab = Stabilizer()
    rows = []
    for p, t in zip(fs, ts):
        ar = cv2.imread(p)
        if ar is None or ar.size == 0:
            continue
        stab.step(ar)
        c = list(det.detect(ar, float(t)))
        top = c[0] if c else None
        rows.append((float(t), len(c),
                     float(getattr(top, "score", 0.0)) if top else 0.0,
                     float(getattr(top, "x", 0.0)) if top else 0.0,
                     float(getattr(top, "y", 0.0)) if top else 0.0,
                     float(getattr(det, "last_pc", 0.0))))

    hit = [r for r in rows if r[1] > 0]
    print("\n出峰帧 %d / %d = %.1f%%" % (len(hit), len(rows),
                                          100.0 * len(hit) / max(1, len(rows))))
    print("\n   t(s)   帧  cand  topScore   (x,y)      pc")
    step = max(1, len(rows) // 24)
    for i in range(0, len(rows), step):
        t, nc, sc, x, y, pc = rows[i]
        print("  %6.2f  %3d  %4d  %8.3f   (%3.0f,%3.0f)  %5.3f %s"
              % (t, i, nc, sc, x, y, pc, "" if nc else "LOST"))

    if len(hit) > 1:
        dd = [float(np.hypot(hit[i + 1][3] - hit[i][3], hit[i + 1][4] - hit[i][4]))
              for i in range(len(hit) - 1)
              if hit[i + 1][0] - hit[i][0] < 0.5]
        if dd:
            dd.sort()
            print("\n相邻出峰跳距 p50 %.0fpx  p90 %.0fpx  max %.0fpx（真身约 3.8px/帧）"
                  % (dd[len(dd) // 2], dd[int(len(dd) * 0.9)], dd[-1]))
    else:
        print("\n== 全程无峰，看 [01] 内部计数 ==")
        print("  n_hist_use=%s  n_hist_none=%s  n=%s"
              % (getattr(det, "n_hist_use", "?"), getattr(det, "n_hist_none", "?"),
                 getattr(det, "_n", "?")))
        for k in ("n_white_fill", "n_blank", "n_align_fail", "n_valid_fail"):
            if hasattr(det, k):
                print("  %s=%s" % (k, getattr(det, k)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
