"""测谎 YOLO 路线诊断：把 Recall@50px 拆开看，找失败模式。

eval_yolo_recall.py 只给一个总数，不够定位。这个探针答四件事：

1. **分段**：白字/白光残留段（画面仍 >190 亮像素多）vs 纯 TRACK 段，召回差多少；
2. **conf 扫描**：14 框/帧里有多少是假阳性，提高阈值能压到几框、召回掉多少；
3. **口径对比**：真身落进「任一框内部」（框 151x134，比中心 50px 宽松）vs 落进
   「框中心 50px 内」；
4. **top-1**：如果只取 conf 最高的一个框，命中率是多少（这是下游 [03] 的输入上限）。

用法
----
PYTHONPATH=. python tools/probe_yolo_breakdown.py --weights <best.pt> --stride 3
"""
from __future__ import annotations

import argparse
import math

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_try_v1/weights/best.pt")
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--tol", type=float, default=50.0)
    ap.add_argument("--stride", type=int, default=3)
    ap.add_argument("--bright", type=int, default=190, help="判定「白字残留帧」的灰度阈值")
    ap.add_argument("--bright-n", type=int, default=6000, help="亮像素超过这个数算白字残留帧")
    a = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(a.weights)
    gt = np.load(a.gt)
    need = [i for i in range(len(gt)) if gt[i, 0] > 0][::max(1, a.stride)]

    cap = cv2.VideoCapture(a.avi)
    recs = []          # (rel_i, n_box, nearest_d, in_box, top1_d, top1_in, confs, bright)
    for k, i in enumerate(need):
        cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset + i)
        ok, frame = cap.read()
        if not ok:
            break
        gx, gy = float(gt[i, 1]), float(gt[i, 2])
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        bright = int((gray > a.bright).sum())
        r = model.predict(frame, imgsz=a.imgsz, conf=0.05, iou=0.45, verbose=False)[0]
        boxes = []
        if r.boxes is not None and len(r.boxes) > 0:
            for (cx, cy, w, h), c in zip(r.boxes.xywh.cpu().numpy(),
                                         r.boxes.conf.cpu().numpy()):
                boxes.append((float(cx), float(cy), float(w), float(h), float(c)))
        boxes.sort(key=lambda t: -t[4])
        if boxes:
            ds = [math.hypot(b[0] - gx, b[1] - gy) for b in boxes]
            nearest = min(ds)
            inside = any(abs(b[0] - gx) <= b[2] / 2 and abs(b[1] - gy) <= b[3] / 2
                         for b in boxes)
            t1 = ds[0]
            t1in = abs(boxes[0][0] - gx) <= boxes[0][2] / 2 and \
                   abs(boxes[0][1] - gy) <= boxes[0][3] / 2
        else:
            nearest, inside, t1, t1in = 1e9, False, 1e9, False
        recs.append(dict(rel=i, nb=len(boxes), nd=nearest, ins=inside,
                         t1=t1, t1in=t1in, confs=[b[4] for b in boxes], bright=bright,
                         bx=boxes, g=(gx, gy)))
        if (k + 1) % 60 == 0:
            print("  ... %d/%d" % (k + 1, len(need)))

    print("\n共评 %d 帧（stride=%d, offset=%d）" % (len(recs), a.stride, a.offset))
    if not recs:
        return

    def frac(sub, key, thr=None):
        if thr is None:
            return 100.0 * np.mean([r[key] for r in sub]) if sub else 0.0
        return 100.0 * np.mean([r[key] <= thr for r in sub]) if sub else 0.0

    segs = [("全部", recs),
            ("白字残留(亮>%d)" % a.bright_n, [r for r in recs if r["bright"] > a.bright_n]),
            ("纯 TRACK", [r for r in recs if r["bright"] <= a.bright_n])]
    print("\n  --- 分段（conf>=0.05，NMS 后全框）---")
    print("  %-20s %5s %9s %9s %9s %9s" %
          ("区间", "帧数", "框/帧", "中心≤tol", "落在框内", "top1落框内"))
    for name, sub in segs:
        if not sub:
            print("  %-20s     0" % name)
            continue
        print("  %-20s %5d %9.1f %8.1f%% %8.1f%% %8.1f%%"
              % (name, len(sub), np.mean([r["nb"] for r in sub]),
                 frac(sub, "nd", a.tol), frac(sub, "ins"), frac(sub, "t1in")))

    print("\n  --- conf 阈值扫描（只保留 conf>=thr 的框）---")
    print("  %-6s %9s %9s %9s %9s" % ("thr", "框/帧", "中心≤tol", "落在框内", "top1落框内"))
    for thr in (0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.45, 0.55):
        nbs, hits, inss, t1s = [], [], [], []
        for r in recs:
            # 必须用 conf>=thr 的框重新算 nearest / inside / top1，
            # 否则这一行等于没过滤（上一版就是这样，四行全是 94.1%）。
            kept = [b for b in r["bx"] if b[4] >= thr]
            nbs.append(len(kept))
            if not kept:
                hits.append(False); inss.append(False); t1s.append(False)
                continue
            gx, gy = r["g"]
            ds = [math.hypot(b[0] - gx, b[1] - gy) for b in kept]
            hits.append(min(ds) <= a.tol)
            inss.append(any(abs(b[0] - gx) <= b[2] / 2 and abs(b[1] - gy) <= b[3] / 2
                            for b in kept))
            t1s.append(abs(kept[0][0] - gx) <= kept[0][2] / 2
                       and abs(kept[0][1] - gy) <= kept[0][3] / 2)
        print("  %-6.2f %9.1f %8.1f%% %8.1f%% %8.1f%%"
              % (thr, np.mean(nbs), 100 * np.mean(hits), 100 * np.mean(inss),
                 100 * np.mean(t1s)))

    pure = [r for r in recs if r["bright"] <= a.bright_n]
    if pure:
        ds = [r["nd"] for r in pure if r["nd"] < 1e8]
        print("\n  纯 TRACK 段最近框距离：p10=%.0f p50=%.0f p90=%.0f  (tol=%.0f)"
              % (np.percentile(ds, 10), np.percentile(ds, 50),
                 np.percentile(ds, 90), a.tol))


if __name__ == "__main__":
    main()
