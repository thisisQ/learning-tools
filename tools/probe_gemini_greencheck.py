"""只读探针：查 93% 的高分是不是"跟着绿准心跑"造成的。

真值 judge_cross 记录的是绿准心（鼠标）位置。如果第三方 tracker 实际跟的是准心，
它的"高命中"就只是抄了真值，不是找到了目标。三路同时量：
 A) 绿像素质心 vs 真值        —— 真值本身离准心多远
 B) tracker 输出 vs 绿像素质心 —— tracker 是不是在跟准心
 C) 强制 is_circle=False（走带绿掩膜免疫的分支）后的命中 —— 断掉抄准心的路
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
    b, g, r = frame[:, :, 0], frame[:, :, 1], frame[:, :, 2]
    m = (g > 175) & (b < 120) & (r < 120)
    n = int(m.sum())
    if n < 5:
        return None, n
    ys, xs = np.nonzero(m)
    return (float(xs.mean()), float(ys.mean())), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-root", default=DEFAULT_ROOT)
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    a = ap.parse_args()

    sys.path.insert(0, str(Path(a.gemini_root)))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    gt = np.load(a.gt)
    flags = gt[:, 0] > 0

    cap = cv2.VideoCapture(a.avi)
    cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset)

    trk = CausalShapeTracker()
    trk_nogreen = CausalShapeTracker()   # 强制走非圆分支（带绿掩膜免疫）

    rows = []
    v = a.offset
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gi = v - a.offset
        if gi >= len(gt):
            break
        r1 = trk.update(frame)
        r2 = trk_nogreen.update(frame)
        # 首帧之后强行把 is_circle 钉死为 False，让它走带 green 掩膜的分支
        if v > a.offset:
            trk_nogreen.is_circle = False
            trk_nogreen.use_ring = False

        if flags[gi]:
            gx, gy = float(gt[gi, 1]), float(gt[gi, 2])
            gc, ng = green_centroid(frame)
            rows.append(dict(
                f=v, gx=gx, gy=gy,
                x1=r1.x, y1=r1.y, c1=r1.confidence, i1=r1.initialized,
                x2=r2.x, y2=r2.y, c2=r2.confidence, i2=r2.initialized,
                gx2=gc[0] if gc else None, gy2=gc[1] if gc else None, ng=ng,
            ))
        v += 1
    cap.release()

    n = len(rows)
    print("有效帧 %d | 真值坐标系 750x500" % n)

    def stat(vals):
        v_ = np.asarray(vals, np.float64)
        return ("mean %.1f median %.1f p95 %.1f | within50 %.1f%%"
                % (v_.mean(), np.median(v_), np.percentile(v_, 95), 100.0 * (v_ <= 50).mean()))

    # A) 真值 vs 绿准心
    dA = [math.hypot(r["gx"] - r["gx2"], r["gy"] - r["gy2"]) for r in rows
          if r["gx2"] is not None]
    print("\nA) 真值 <-> 绿像素质心 (n=%d 有绿帧 %d):" % (len(dA), sum(1 for r in rows if r["gx2"] is not None)))
    print("   " + stat(dA))

    # B) tracker 输出 vs 绿准心
    dB = [math.hypot(r["x1"] - r["gx2"], r["y1"] - r["gy2"]) for r in rows if r["gx2"] is not None]
    print("\nB) tracker(默认) <-> 绿像素质心:")
    print("   " + stat(dB))

    # 主表：三种输出的命中
    print("\nC) 各种输出的 within50 / within80（真值=准心真值）:")
    for name, keys in (("tracker 默认(is_circle=True)", ("x1", "y1")),
                       ("tracker 强制非圆(有绿掩膜)", ("x2", "y2"))):
        d = [math.hypot(r[keys[0]] - r["gx"], r[keys[1]] - r["gy"]) for r in rows]
        d_ = np.asarray(d, np.float64)
        print("   %-30s median %.1fpx | within50 %.1f%% | within80 %.1f%% | init %.1f%%"
              % (name, np.median(d_), 100.0 * (d_ <= 50).mean(),
                 100.0 * (d_ <= 80).mean(),
                 100.0 * np.mean([r["i1" if keys[0] == "x1" else "i2"] for r in rows])))

    # 直接拿绿准心当输出（不初始化、不滤波）
    dC = [math.hypot(r["gx2"] - r["gx"], r["gy2"] - r["gy"]) for r in rows if r["gx2"] is not None]
    d_C = np.asarray(dC, np.float64)
    print("   %-30s median %.1fpx | within50 %.1f%% | within80 %.1f%%（绿帧填，缺绿填上次）"
          % ("裸绿准心质心当输出", np.median(d_C), 100.0 * (d_C <= 50).mean(),
             100.0 * (d_C <= 80).mean()))

    # 覆盖填洞版：缺绿时沿用上一帧
    fill = []
    last = None
    for r in rows:
        if r["gx2"] is not None:
            last = (r["gx2"], r["gy2"])
        if last is None:
            fill.append(None)
        else:
            fill.append(math.hypot(last[0] - r["gx"], last[1] - r["gy"]))
    fill = [f for f in fill if f is not None]
    f_ = np.asarray(fill, np.float64)
    print("   %-30s median %.1fpx | within50 %.1f%% | within80 %.1f%%（缺绿沿用上一帧, n=%d）"
          % ("绿准心+保持", np.median(f_), 100.0 * (f_ <= 50).mean(),
             100.0 * (f_ <= 80).mean(), len(fill)))


if __name__ == "__main__":
    main()
