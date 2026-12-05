"""只读探针：验证"误差模长 = 环形核半径"这一几何自证。

如果 tracker 的位置其实是"绿准心 absdiff 强点在 ring 环上的一个随机方向偏移"，
那么把 target_radius 从 48 改成 100，误差 median 应同步从 ~37 涨到 ~75。
不分段，不滤波，只看模长直方图。
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import cv2
import numpy as np

DEFAULT_ROOT = r"C:/Users/43432/Downloads/liedetect_gemini_0908_ROI蓝框标注/liedetect_gemini"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-root", default=DEFAULT_ROOT)
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--radii", default="48,70,100")
    a = ap.parse_args()

    sys.path.insert(0, str(Path(a.gemini_root)))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    gt = np.load(a.gt)
    flags = gt[:, 0] > 0

    for rad in [float(x) for x in a.radii.split(",")]:
        cap = cv2.VideoCapture(a.avi)
        cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset)
        trk = CausalShapeTracker()
        errs, angs = [], []
        v = a.offset
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            gi = v - a.offset
            if gi >= len(gt):
                break
            r = trk.update(frame)
            if v > a.offset and trk.acquired:
                # 钉死环形核半径（每帧重设，不让它自己回退）
                trk._init_kernel(rad, r_in_scale=0.75)
            if flags[gi] and r.initialized:
                gx, gy = float(gt[gi, 1]), float(gt[gi, 2])
                dx, dy = r.x - gx, r.y - gy
                errs.append(math.hypot(dx, dy))
                angs.append(math.degrees(math.atan2(dy, dx)))
            v += 1
        cap.release()

        e = np.asarray(errs, np.float64)
        hist, edges = np.histogram(e, bins=[0, 10, 20, 30, 40, 50, 60, 70, 80, 100, 200])
        print("\n=== target_radius = %.0f (ring r_in=%.0f r_out=%.0f) | n=%d" %
              (rad, rad * 0.75, rad * 1.15, len(e)))
        print("   误差 median %.1f  mean %.1f  p95 %.1f  max %.1f" %
              (np.median(e), e.mean(), np.percentile(e, 95), e.max()))
        print("   直方图: " + "  ".join("%d-%d:%d" % (edges[i], edges[i + 1], hist[i])
                                        for i in range(len(hist)) if hist[i]))
        print("   within50 %.1f%%" % (100.0 * (e <= 50).mean()))

    # 误差方向是否随机：与 0度 的夹角直方图（若均匀 -> 方向无意义）
    h, _ = np.histogram(angs, bins=np.arange(-180, 200, 45))
    print("\n误差方向直方图(每45度一格): %s" % list(map(int, h)))


if __name__ == "__main__":
    main()
