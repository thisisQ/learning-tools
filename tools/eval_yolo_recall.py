"""测谎 YOLO 路线验收：在 rec_success 连续录像上量 Recall@50px。

真值口径
--------
``judge_cross_1544_3004.npy`` 每行 ``[flag, x, y]``，第 i 行对应视频帧 ``1544 + i``；
``flag > 0`` 表示该帧有真身坐标（TRACK 段）。坐标与视频同为 750x500 arena 口径。

指标
----
* ``Recall@50px``：真身中心落进任一预测框中心 50px 内的帧占比（判定同第 4 步约定）
* 平均框数 / 帧，以及命中帧的平均最近框距离

用法
----
PYTHONPATH=. python tools/eval_yolo_recall.py \
  --weights logs/lie_runs/lie_all_v1/weights/best.pt \
  --avi logs/rec_success/frames.avi --gt logs/rec_success/judge_cross_1544_3004.npy
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="yolo11n.pt")
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544, help="gt 第 0 行对应的视频帧号")
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.45)
    ap.add_argument("--tol", type=float, default=50.0, help="Recall 判定半径 px")
    ap.add_argument("--stride", type=int, default=1, help="只评每 n 个有真值帧，加速用")
    ap.add_argument("--dump", default="", help="导出带标注的帧目录（最多 12 张）")
    a = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(a.weights)

    gt = np.load(a.gt)
    n_gt = len(gt)
    if not os.path.exists(a.avi):
        raise SystemExit("找不到视频：%s" % a.avi)
    cap = cv2.VideoCapture(a.avi)
    total_v = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("视频 %d 帧 | 真值 %d 行（frame %d..%d）| weights=%s conf=%.2f"
          % (total_v, n_gt, a.offset, a.offset + n_gt - 1, a.weights, a.conf))
    need = [i for i in range(n_gt) if gt[i, 0] > 0][::max(1, a.stride)]
    last_v = a.offset + max(need)
    print("待评 %d 帧（有真值 %d，stride=%d），读到视频帧 %d"
          % (len(need), int((gt[:, 0] > 0).sum()), a.stride, last_v))

    if a.dump:
        os.makedirs(a.dump, exist_ok=True)

    hit = 0
    n = 0
    box_sum = 0
    near = []
    dumped = 0
    idx = 0
    while idx <= last_v:
        ok, frame = cap.read()
        if not ok:
            break
        gi = idx - a.offset
        idx += 1
        if gi < 0 or gi >= n_gt or gt[gi, 0] <= 0:
            continue
        if gi not in set(need):
            continue
        gx, gy = float(gt[gi, 1]), float(gt[gi, 2])
        r = model.predict(frame, imgsz=a.imgsz, conf=a.conf, iou=a.iou, verbose=False)[0]
        boxes = np.zeros((0, 4), np.float32) if r.boxes is None else r.boxes.xyxy.cpu().numpy()
        n += 1
        box_sum += len(boxes)
        dmin = float("inf")
        for x1, y1, x2, y2 in boxes:
            d = math.hypot((x1 + x2) * 0.5 - gx, (y1 + y2) * 0.5 - gy)
            dmin = min(dmin, d)
        near.append(dmin)
        if dmin <= a.tol:
            hit += 1
        if a.dump and dumped < 12 and (dumped % 2 == 0 or dmin <= a.tol):
            im = frame.copy()
            cv2.drawMarker(im, (int(gx), int(gy)), (0, 255, 255), cv2.MARKER_CROSS, 20, 2)
            cv2.circle(im, (int(gx), int(gy)), int(a.tol), (0, 255, 255), 1)
            for x1, y1, x2, y2 in boxes:
                cv2.rectangle(im, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            cv2.putText(im, "v%04d dmin=%.0f boxes=%d" % (idx - 1, dmin, len(boxes)),
                        (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imwrite(os.path.join(a.dump, "eval_%04d.png" % (idx - 1)), im)
            dumped += 1
        if n % 50 == 0:
            print("  ... %d 帧  hit=%.1f%%" % (n, 100.0 * hit / n))
            sys.stdout.flush()
    cap.release()

    fine = [d for d in near if math.isfinite(d)]
    print("\n  Recall@%.0fpx = %d/%d (%.1f%%)" % (a.tol, hit, n, 100.0 * hit / max(1, n)))
    print("  平均框数 = %.2f / 帧" % (box_sum / max(1, n)))
    if fine:
        print("  最近框距离 p10=%.0f p50=%.0f p90=%.0f px | 完全无框 %d 帧 (%.1f%%)"
              % (np.percentile(fine, 10), np.percentile(fine, 50), np.percentile(fine, 90),
                 sum(1 for d in near if not math.isfinite(d)),
                 100.0 * sum(1 for d in near if not math.isfinite(d)) / max(1, n)))
    print("\n  判读：>=85% 可接 pipeline；70~85% 补同类难例；<70% 止损。")


if __name__ == "__main__":
    main()
