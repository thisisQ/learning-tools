"""把合成强度标定到真图水平。

真值锚点：F120(干净) 与 F223(同相位、目标在 670,200)。
两者差异 = 纯目标信号，是最干净的标定量。
要求：合成图与底图的差异量级 == 真图与底图的差异量级。
"""
import os
import sys

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from synth_lie import (RefractParams, apply_target, clean_base, load_sdf,  # noqa: E402
                       sdf_to_frame)

GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")
FA = os.path.join(GRAB, "g0120.png")
FB = os.path.join(GRAB, "g0223.png")


def main():
    base = clean_base([FA, FB], (98, 183))
    real = cv2.imread(FB, cv2.IMREAD_COLOR)
    gb = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gr = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY).astype(np.float32)

    sdf = load_sdf(13)
    geoms = {}
    for tag, cxx, cyy in (("right", 670, 200),):
        f = sdf_to_frame(sdf, base.shape[:2], (cxx, cyy), 1.0, 0.0)
        m = (f < 0).astype(np.uint8)
        x, y, w, h = cv2.boundingRect(m)
        geoms[tag] = (x, y, w, h, f)

    x, y, w, h, f = geoms["right"]
    bbox = (slice(y, y + h), slice(x, x + w))
    inner = cv2.erode((f < 0).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    # 边界环 5px
    ring = ((np.abs(f) < 5) & (f > -8)).astype(bool)

    d = np.abs(gr - gb)
    print("真图 @(%d,%d) %dx%d" % (x, y, w, h))
    print("  bbox 内 mean|d| = %.2f   p90 = %.2f" % (d[bbox].mean(), np.percentile(d[bbox], 90)))
    print("  边界 5px 环 mean|d| = %.2f" % d[ring].mean())
    print("  内部 mean|d| = %.2f" % d[inner].mean())
    print("  底图自身噪声 mean|d| 参考: 0")

    print("\n strength  stroke  shadow   bbox|d|  环|d|  内部|d|   (目标: %.1f / %.1f / %.1f)"
          % (d[bbox].mean(), d[ring].mean(), d[inner].mean()))
    rows = []
    for st in (1.5, 2.0, 2.5, 3.0, 3.6):
        for ks in (1.0, 1.6, 2.4):
            p = RefractParams(strength=st, stroke=14.0 * ks, shadow=10.0 * ks)
            im = apply_target(base, f, p, np.random.default_rng(11))
            gs = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
            ds = np.abs(gs - gb)
            b1, r1, i1 = ds[bbox].mean(), ds[ring].mean(), ds[inner].mean()
            # 误差 = 三个量相对真值的偏差
            err = (abs(b1 - d[bbox].mean()) / d[bbox].mean()
                   + abs(r1 - d[ring].mean()) / d[ring].mean()
                   + abs(i1 - d[inner].mean()) / max(d[inner].mean(), 0.5))
            rows.append((err, st, ks, b1, r1, i1))
            print("  %-8.1f %-7.1f %-7.1f %-9.2f %-6.2f %-8.2f" %
                  (st, 14 * ks, 10 * ks, b1, r1, i1))
    rows.sort()
    print("\n最接近:")
    for e, st, ks, b1, r1, i1 in rows[:3]:
        print("  strength=%.1f stroke=%.1f shadow=%.1f  err=%.2f  (bbox %.1f 环 %.1f 内 %.1f)"
              % (st, 14 * ks, 10 * ks, e, b1, r1, i1))


if __name__ == "__main__":
    main()
