"""把 probe_yolo_pick 的选真结果画出来（诊断用，只读）。

用法
PYTHONPATH=. python tools/viz_pick_one.py --frames 1600,2200,2800 \
  --cache logs/_det_v1_640.npz --out logs/_pick_viz
"""
from __future__ import annotations

import argparse
import math
import os

import cv2
import numpy as np

from probe_yolo_pick import apply_A, match_tracks, rigid_pred, track_index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="logs/_det_v1_640.npz")
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--frames", default="1600,2200,2800")
    ap.add_argument("--gate", type=float, default=24.0)
    ap.add_argument("--max-gap", type=int, default=5)
    ap.add_argument("--min-len", type=int, default=5)
    ap.add_argument("--lags", default="1,5,10,15,20")
    ap.add_argument("--need-pairs", type=int, default=3)
    ap.add_argument("--tol", type=float, default=50.0)
    ap.add_argument("--edge-margin", type=float, default=45.0)
    ap.add_argument("--iou-track", type=float, default=0.35)
    ap.add_argument("--out", default="logs/_pick_viz")
    a = ap.parse_args()

    dets = [list(d) for d in np.load(a.cache, allow_pickle=True)["dets"]]
    gt = np.load(a.gt)
    gt_at = {a.offset + i: (float(gt[i, 1]), float(gt[i, 2]))
             for i in range(len(gt)) if gt[i, 0] > 0}
    lags = [int(s) for s in a.lags.split(",")]
    tracks = match_tracks(dets, a.gate, a.max_gap, iou_gate=a.iou_track)
    tidx, by_frame, _ = track_index(tracks)
    os.makedirs(a.out, exist_ok=True)

    want = [int(s) for s in a.frames.split(",")]
    cap = cv2.VideoCapture(a.avi)
    for cur in want:
        orig = None
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            orig = frame
            if cap.get(cv2.CAP_PROP_POS_FRAMES) - 1 >= cur:
                break
        if orig is None:
            continue
        g = gt_at.get(cur)
        if g is None:
            continue
        # 各 lag 的残差速率
        score = {}
        for L in lags:
            pre = cur - L
            if pre < 0:
                continue
            cand = [(ti, xy) for (ti, xy) in by_frame.get(cur, [])
                    if len(tracks[ti]["f"]) >= a.min_len and (ti, pre) in tidx
                    and a.edge_margin <= xy[0] <= 750 - a.edge_margin
                    and a.edge_margin <= xy[1] <= 500 - a.edge_margin]
            if len(cand) < 4:
                continue
            src = [tidx[(ti, pre)] for ti in range(len(tracks))
                   if (ti, pre) in tidx and (ti, cur) in tidx]
            dst = [tidx[(ti, cur)] for ti in range(len(tracks))
                   if (ti, pre) in tidx and (ti, cur) in tidx]
            A, _ = rigid_pred(src, dst)
            if A is None:
                continue
            cur_pts = np.asarray([xy for _, xy in cand], np.float32)
            pre_pts = np.asarray([tidx[(ti, pre)] for ti, _ in cand], np.float32)
            resid = np.linalg.norm(cur_pts - apply_A(A, pre_pts), axis=1) / L
            for i, (ti, xy) in enumerate(cand):
                score.setdefault(ti, []).append((float(resid[i]), xy))
        items = [(float(np.median([r for r, _ in v])), ti, v[0][1])
                 for ti, v in score.items() if len(v) >= a.need_pairs]
        items.sort(reverse=True)
        im = orig.copy()
        for rank, (s, ti, xy) in enumerate(items):
            d = math.hypot(xy[0] - g[0], xy[1] - g[1])
            if rank == 0:
                col, th = (0, 0, 255), 3
            elif rank < 3:
                col, th = (0, 140, 255), 2
            else:
                col, th = (120, 200, 120), 1
            cv2.rectangle(im, (int(xy[0]) - 20, int(xy[1]) - 18),
                          (int(xy[0]) + 20, int(xy[1]) + 18), col, th)
            cv2.putText(im, "#%d %.2f%s" % (rank + 1, s, "*" if d <= a.tol else ""),
                        (int(xy[0]) - 26, int(xy[1]) - 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.38, col, 1, cv2.LINE_AA)
        cv2.drawMarker(im, (int(g[0]), int(g[1])), (0, 255, 255), cv2.MARKER_CROSS, 20, 2)
        cv2.circle(im, (int(g[0]), int(g[1])), int(a.tol), (0, 255, 255), 1)
        top1_hit = bool(items) and math.hypot(items[0][2][0] - g[0], items[0][2][1] - g[1]) <= a.tol
        cv2.putText(im, "f%d  cand=%d  top1 %s  (red=top1, orange=top3, *=within %dpx)"
                    % (cur, len(items), "HIT" if top1_hit else "MISS", int(a.tol)),
                    (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (0, 200, 0) if top1_hit else (0, 0, 255), 1, cv2.LINE_AA)
        p = os.path.join(a.out, "pick_f%04d.png" % cur)
        cv2.imwrite(p, im)
        print(p)
    cap.release()


if __name__ == "__main__":
    main()
