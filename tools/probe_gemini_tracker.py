"""只读探针：把第三方 CausalShapeTracker 拿到 rec_success 上跑，用我们自己的真值量误差。

不改任何现役代码，只 import 对方 tracker。真值 judge_cross_1544_3004.npy，
第 i 行 = 视频帧 1544+i，flag>0 才是有效真值帧。
"""
from __future__ import annotations

import argparse
import math
import sys
import time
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
    ap.add_argument("--tol", type=float, default=50.0)
    ap.add_argument("--dump", default="logs/_gemini_viz")
    a = ap.parse_args()

    root = Path(a.gemini_root)
    if not root.exists():
        raise SystemExit("gemini 项目不存在: %s" % root)
    sys.path.insert(0, str(root))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    gt = np.load(a.gt)
    flags = gt[:, 0] > 0
    print("真值 %d 行，有效 %d 帧（frame %d..%d）"
          % (len(gt), int(flags.sum()), a.offset, a.offset + len(gt) - 1))

    cap = cv2.VideoCapture(a.avi)
    trk = CausalShapeTracker()
    rec = []          # (帧号, 预测xy, conf, acquired, err)
    t_cost = []
    v = a.offset
    cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset)
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gi = v - a.offset
        if gi >= len(gt):
            break
        t0 = time.perf_counter()
        r = trk.update(frame)
        t_cost.append((time.perf_counter() - t0) * 1000.0)

        if flags[gi]:
            gx, gy = float(gt[gi, 1]), float(gt[gi, 2])
            err = math.hypot(r.x - gx, r.y - gy)
            rec.append((v, (r.x, r.y), float(r.confidence), bool(r.initialized), err))
        v += 1
    cap.release()

    if not rec:
        raise SystemExit("没有可用帧")

    errs = np.array([e for *_, e in rec], np.float64)
    inits = np.array([i for _, _, _, i, _ in rec])
    confs = np.array([c for _, _, c, _, _ in rec])
    roi = trk.dialog_roi
    print("\nROI = %s   （首帧判定）" % (str(roi),))
    print("帧数 %d | initialized %d (%.1f%%)"
          % (len(rec), int(inits.sum()), 100.0 * inits.mean()))
    print("误差 px：mean %.2f  median %.2f  p95 %.2f  max %.2f"
          % (errs.mean(), np.median(errs), np.percentile(errs, 95), errs.max()))
    print("within50 %.1f%%   within80 %.1f%%"
          % (100.0 * (errs <= 50).mean(), 100.0 * (errs <= 80).mean()))
    print("conf：median %.3f  p10 %.3f  <0.5 占比 %.1f%%"
          % (np.median(confs), np.percentile(confs, 10), 100.0 * (confs < 0.5).mean()))
    tc = np.array(t_cost)
    print("耗时 ms/帧：median %.2f  p95 %.2f  max %.2f（含 resize 与全部滤波）"
          % (np.median(tc), np.percentile(tc, 95), tc.max()))

    # 分段：按局内时间（60fps），COUNT 段 t<=1.3s，TRACK t>=2.4s
    t_sec = (np.arange(len(rec)) + (a.offset - 1544)) / 60.0
    rec_t = np.array([(v - a.offset) / 60.0 for v, *_ in rec])
    for name, m in (("COUNT t<=1.3", rec_t <= 1.3),
                    ("MIX  1.3~2.4", (rec_t > 1.3) & (rec_t < 2.4)),
                    ("TRACK t>=2.4", rec_t >= 2.4)):
        if m.sum() == 0:
            continue
        e = errs[m]
        print("  %-14s n=%4d | within50 %.1f%% | median %.1fpx"
              % (name, int(m.sum()), 100.0 * (e <= 50).mean(), np.median(e)))

    if a.dump:
        import os
        os.makedirs(a.dump, exist_ok=True)
        # 挑 4 帧：最好 / 中位 / 最差 / TRACK 段中位
        order = np.argsort(errs)
        pick = [order[len(order) // 20], order[0], order[-1], order[len(order) // 2]]
        cap = cv2.VideoCapture(a.avi)
        for k, pi in enumerate(pick):
            fno, (px, py), cf, init, err = rec[pi]
            cap.set(cv2.CAP_PROP_POS_FRAMES, fno)
            ok, fr = cap.read()
            if not ok:
                continue
            d = fr.copy()
            if roi:
                x0, y0, w0, h0 = roi
                cv2.rectangle(d, (x0, y0), (x0 + w0, y0 + h0), (255, 128, 0), 1)
            gi = fno - a.offset
            gx, gy = int(gt[gi, 1]), int(gt[gi, 2])
            cv2.drawMarker(d, (gx, gy), (0, 255, 255), cv2.MARKER_CROSS, 26, 2)
            cv2.circle(d, (gx, gy), 50, (0, 255, 255), 1)
            cv2.circle(d, (int(px), int(py)), 22, (0, 0, 255), 2)
            cv2.drawMarker(d, (int(px), int(py)), (0, 0, 255), cv2.MARKER_CROSS, 18, 2)
            cv2.putText(d, "err %.1fpx conf %.2f  f%d" % (err, cf, fno), (10, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255) if err > 50 else (0, 200, 0), 2)
            pygame = Path(a.dump) / ("gem_%02d_f%d.png" % (k, fno))
            cv2.imwrite(str(pygame), d)
            print("  dump -> %s" % pygame)
        cap.release()


if __name__ == "__main__":
    main()
