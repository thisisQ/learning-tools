"""只读探针：时滞曲线。判 tracker 是在"跟绿准心但慢半拍"，还是"跟真身"。

若 tracker[t] 与 green[t-k] 的误差随 k 有明显最小值（k≈15~25 = 0.25~0.4s），
就是标准跟随时滞 -> 它在抄准心。若 k=0 最好且平台，才是跟真身。
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import cv2
import numpy as np

DEFAULT_ROOT = r"C:/Users/43432/Downloads/liedetect_gemini_0908_ROI蓝框标注/liedetect_gemini"


def green_centroid(frame):
    m = (frame[:, :, 1] > 175) & (frame[:, :, 0] < 120) & (frame[:, :, 2] < 120)
    if int(m.sum()) < 5:
        return None
    ys, xs = np.nonzero(m)
    return (float(xs.mean()), float(ys.mean()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-root", default=DEFAULT_ROOT)
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--max-lag", type=int, default=45)
    a = ap.parse_args()

    sys.path.insert(0, str(Path(a.gemini_root)))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    gt = np.load(a.gt)
    flags = gt[:, 0] > 0

    cap = cv2.VideoCapture(a.avi)
    cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset)
    trk = CausalShapeTracker()

    # 先跑一遍全序列（含无效帧也要跑，保持 tracker 状态连续）
    pos = []     # tracker 输出
    green = []   # 绿准心
    v = a.offset
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gi = v - a.offset
        if gi >= len(gt):
            break
        r = trk.update(frame)
        pos.append((r.x, r.y) if r.initialized else None)
        green.append(green_centroid(frame))
        v += 1
    cap.release()
    n = len(pos)
    print("序列 %d 帧" % n)

    def curve(ref, name):
        print("\n%s" % name)
        best = (1e9, -1)
        for k in range(0, a.max_lag + 1):
            ds = []
            for i in range(k, n):
                p = pos[i]
                g = ref[i - k]
                if p is None or g is None:
                    continue
                ds.append(math.hypot(p[0] - g[0], p[1] - g[1]))
            if len(ds) < 100:
                continue
            d = np.asarray(ds, np.float64)
            mark = ""
            if d.mean() < best[0]:
                best = (d.mean(), k)
            if k % 5 == 0:
                print("  k=%2d (%.2fs)  mean %6.1f  median %6.1f" % (k, k / 60.0, d.mean(), np.median(d)))
        print("  >>> 最优 lag = %d 帧 (%.2fs)，mean %.1f px" % (best[1], best[1] / 60.0, best[0]))
        return best

    curve(green, "tracker[t] vs green[t-k]（看是否跟准心、慢多少）")

    gtn = [(float(gt[i, 1]), float(gt[i, 2])) if flags[i] else None for i in range(n)]
    curve(gtn, "tracker[t] vs 真值[t-k]（真值≈准心，作对照）")

    # 反向：green[t] vs pos 无法测时滞意义，跳过


if __name__ == "__main__":
    main()
