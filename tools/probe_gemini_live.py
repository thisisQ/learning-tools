"""只读探针：在真实整窗录像（1366x768）上评第三方 gemini tracker。

真值来自录制时同步抓的 cursor.csv（系统光标真实坐标，屏幕系），
减去客户区原点后与 tracker 输出同系。追踪段由光标速度自动定（默认 640:1810）。
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import cv2
import numpy as np

DEFAULT_ROOT = r"C:/Users/43432/Downloads/liedetect_gemini_0908_ROI蓝框标注/liedetect_gemini"


def load_cursor(path, ox, oy):
    out = {}
    for row in csv.DictReader(open(path, encoding="utf-8")):
        i = int(row["idx"])
        try:
            x = float(row["x"])
            y = float(row["y"])
        except (TypeError, ValueError):
            continue
        if int(row.get("inside", "0")) != 1:
            continue
        out[i] = (x - ox, y - oy)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-root", default=DEFAULT_ROOT)
    ap.add_argument("--dir", default="logs/_gemini_live/real1")
    ap.add_argument("--ox", type=int, default=80, help="客户区原点屏幕 x")
    ap.add_argument("--oy", type=int, default=75, help="客户区原点屏幕 y")
    ap.add_argument("--range", default="640:1810", help="统计区间 lo:hi（含 lo 不含 hi）")
    ap.add_argument("--dump", default="logs/_gemini_viz")
    a = ap.parse_args()

    sys.path.insert(0, str(Path(a.gemini_root)))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    avi = str(Path(a.dir) / "frames.avi")
    gt = load_cursor(str(Path(a.dir) / "cursor.csv"), a.ox, a.oy)
    lo, hi = [int(s) for s in a.range.split(":")]
    print("真值帧 %d | 统计区间 [%d,%d)" % (len(gt), lo, hi))

    cap = cv2.VideoCapture(avi)
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    trk = CausalShapeTracker()

    errs, confs, inits = [], [], []
    first_acq = None
    roi_by_frame = {}
    trace = {}
    costs = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t0 = cv2.getTickCount()
        r = trk.update(frame)
        costs.append((cv2.getTickCount() - t0) / cv2.getTickFrequency() * 1000.0)
        if first_acq is None and r.initialized:
            first_acq = i
        if trk.dialog_roi is not None:
            roi_by_frame.setdefault(trk.dialog_roi, 0)
            roi_by_frame[trk.dialog_roi] += 1
        if lo <= i < hi and i in gt:
            gx, gy = gt[i]
            errs.append(math.hypot(r.x - gx, r.y - gy))
            confs.append(r.confidence)
            inits.append(r.initialized)
            trace[i] = (r.x, r.y, gx, gy, r.confidence)
        if a.dump and lo <= i < hi and i in gt and i % 200 == 0:
            vis = frame.copy()
            if trk.dialog_roi:
                x0, y0, w0, h0 = trk.dialog_roi
                cv2.rectangle(vis, (x0, y0), (x0 + w0, y0 + h0), (255, 140, 0), 2)
            cv2.drawMarker(vis, (int(gx), int(gy)), (0, 255, 255), cv2.MARKER_CROSS, 30, 2)
            cv2.circle(vis, (int(gx), int(gy)), 50, (0, 255, 255), 1)
            cv2.circle(vis, (int(r.x), int(r.y)), 20, (0, 0, 255), 2)
            cv2.drawMarker(vis, (int(r.x), int(r.y)), (0, 0, 255), cv2.MARKER_CROSS, 18, 2)
            e_now = math.hypot(r.x - gx, r.y - gy)
            cv2.putText(vis, "err %.1f conf %.2f f%d" % (e_now, r.confidence, i),
                        (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (0, 0, 255) if e_now > 50 else (0, 200, 0), 2)
            Path(a.dump).mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(Path(a.dump) / ("live_f%04d.png" % i)), vis)
        i += 1
    cap.release()

    e = np.asarray(errs, np.float64)
    print("总帧 %d | 首次 acquire 于 f%s" % (n_total, first_acq))
    print("\n=== 真实整窗 1366x768，追踪段 [%d,%d)，有效真值帧 %d ===" % (lo, hi, len(e)))
    print("  within50 %.1f%% | within80 %.1f%% | median %.1fpx | mean %.1f | max %.1f"
          % (100.0 * (e <= 50).mean(), 100.0 * (e <= 80).mean(),
             np.median(e), e.mean(), e.max()))
    print("  initialized %.1f%% | conf median %.3f | 耗时 median %.2fms p95 %.2fms"
          % (100.0 * np.mean(inits), float(np.median(confs)),
             float(np.median(costs)), float(np.percentile(costs, 95))))
    hist, edges = np.histogram(e, bins=[0, 10, 20, 30, 40, 50, 60, 80, 120, 200, 400, 800])
    print("  模长直方图: " + "  ".join("%d-%d:%d" % (edges[i], edges[i + 1], hist[i])
                                        for i in range(len(hist)) if hist[i]))
    print("\n  ROI 出现过的种类：")
    for roi, cnt in sorted(roi_by_frame.items(), key=lambda kv: -kv[1])[:5]:
        print("    %-28s %d 帧" % (str(roi), cnt))

    # 分段：追踪段三等分
    idxs = np.array([k for k in trace.keys()])
    if len(idxs):
        q = len(idxs) // 3
        keys = sorted(trace.keys())
        for nm, sl in (("前1/3", keys[:q]), ("中1/3", keys[q:2 * q]), ("后1/3", keys[2 * q:])):
            dd = np.array([errs[keys.index(k)] if False else
                           math.hypot(trace[k][0] - trace[k][2], trace[k][1] - trace[k][3])
                           for k in sl])
            print("  %s n=%d | within50 %.1f%% | median %.1fpx"
                  % (nm, len(dd), 100.0 * (dd <= 50).mean(), np.median(dd)))


if __name__ == "__main__":
    main()
