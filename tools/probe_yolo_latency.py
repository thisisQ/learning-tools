"""YOLO 选真链路 CPU 单帧耗时摸底（只读探针，不接现役 pipeline）。

把「实机跑一帧」拆成可单独归责的几段，全部用真实素材计时：

  1) YOLO 单帧：cap.read / 预处理(letterbox) / 网络前向 / NMS+取框转 numpy
  2) 串轨单步：IoU 匈牙利，只维护最近 max_gap+1 帧的活跃轨（对齐 match_tracks 逻辑，
     先断言与 match_tracks 全量输出逐轨一致，再计单步耗时）
  3) RANSAC 刚性拟合：真实轨点集，逐 lag 计时；顺带扫 maxIters 500/200/150/100
  4) 投票/排序/平滑 的纯 numpy 开销
最后给出「一帧总账 vs 16.7ms(60fps) / 33.3ms(30fps)」。

用法
----
PYTHONPATH=. python tools/probe_yolo_latency.py \
  --weights logs/lie_runs/lie_try_v1/weights/best.pt \
  --avi logs/rec_success/frames.avi --cache logs/_det_v1_640_5.npz --n 200
"""
from __future__ import annotations

import argparse
import math
import os
import time

import numpy as np

from tools.probe_yolo_pick import _assign, _iou, match_tracks


# ---------------------------------------------------------------- 串轨单步
def match_tracks_stepwise(dets_by_frame, gate, max_gap, iou_gate=0.0, on_step=None):
    """与 probe_yolo_pick.match_tracks 同逻辑，但每帧回调一次（用于单步计时）。

    只保留活跃轨（0 < t-last <= max_gap+1）参与代价矩阵，不扫全历史。
    """
    use_iou = iou_gate > 0.0
    tracks = []
    for t, dets in enumerate(dets_by_frame):
        if not dets:
            if on_step:
                on_step(t, 0, 0)
            continue
        has_wh = len(dets[0]) >= 5
        live = [ti for ti, tr in enumerate(tracks)
                if 0 < t - tr["f"][-1] <= max_gap + 1]
        n_live = len(live)
        if live:
            C = np.full((len(live), len(dets)), 1e6, np.float64)
            for r, ti in enumerate(live):
                tr = tracks[ti]
                lx, ly = tr["xy"][-1]
                lw, lh = tr["wh"][-1] if tr["wh"] else (0.0, 0.0)
                gap = t - tr["f"][-1]
                if use_iou and has_wh and lw > 0:
                    lim_iou = iou_gate if gap == 1 else max(0.12, iou_gate - 0.08 * (gap - 1))
                    for c, det in enumerate(dets):
                        v = _iou((lx, ly, lw, lh), (det[0], det[1], det[3], det[4]))
                        if v >= lim_iou:
                            C[r, c] = 1.0 - v
                else:
                    lim = gate * gap
                    for c, det in enumerate(dets):
                        d = math.hypot(det[0] - lx, det[1] - ly)
                        if d <= lim:
                            C[r, c] = d
            used = set()
            for r, c in _assign(C):
                if C[r, c] >= 1e6:
                    continue
                tr = tracks[live[r]]
                det = dets[c]
                tr["f"].append(t)
                tr["xy"].append((det[0], det[1]))
                tr["cf"].append(float(det[2]))
                tr["wh"].append((float(det[3]), float(det[4])) if len(det) >= 5 else (0.0, 0.0))
                used.add(c)
        else:
            used = set()
        for c, det in enumerate(dets):
            if c in used:
                continue
            tracks.append({"f": [t], "xy": [(det[0], det[1])], "cf": [float(det[2])],
                           "wh": [(float(det[3]), float(det[4])) if len(det) >= 5 else (0.0, 0.0)]})
        if on_step:
            on_step(t, n_live, len(dets))
    return tracks


def _same_tracks(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x["f"] != y["f"]:
            return False
        if len(x["xy"]) != len(y["xy"]):
            return False
        for p, q in zip(x["xy"], y["xy"]):
            if abs(p[0] - q[0]) > 1e-6 or abs(p[1] - q[1]) > 1e-6:
                return False
    return True


# ---------------------------------------------------------------- RANSAC
def rigid_pred_iters(src, dst, max_iters=500, thr=3.0, conf=0.995):
    import cv2
    if len(src) < 4:
        return None
    return cv2.estimateAffinePartial2D(
        np.asarray(src, np.float32), np.asarray(dst, np.float32),
        method=cv2.RANSAC, ransacReprojThreshold=thr, maxIters=max_iters, confidence=conf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_try_v1/weights/best.pt")
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--cache", default="logs/_det_v1_640_5.npz")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.05)
    ap.add_argument("--iou", type=float, default=0.45)
    ap.add_argument("--max-boxes", type=int, default=20)
    ap.add_argument("--n", type=int, default=200, help="YOLO 推理计时帧数")
    ap.add_argument("--quiet-frames", type=int, default=10, help="预热帧数")
    ap.add_argument("--threads", default="8,4", help="torch 线程数（逗号列表，逐个测）")
    ap.add_argument("--iou-track", type=float, default=0.35)
    ap.add_argument("--gate", type=float, default=12.0)
    ap.add_argument("--max-gap", type=int, default=3)
    ap.add_argument("--min-len", type=int, default=15)
    ap.add_argument("--lags", default="1,5,10,12,15,20")
    ap.add_argument("--edge-margin", type=float, default=45.0)
    ap.add_argument("--it-choices", default="500,200,150,100")
    ap.add_argument("--budget", type=float, default=16.7)
    a = ap.parse_args()

    import cv2
    import torch

    print("=" * 78)
    print("环境: cv2 %s | np %s | torch %s | 物理核 %s | torch 默认线程 %d"
          % (cv2.__version__, np.__version__, torch.__version__,
             os.cpu_count(), torch.get_num_threads()))
    print("素材: %s (%dx%d) | 缓存 %s" % (a.avi, 750, 500, a.cache))

    # ============================================================ 1) YOLO
    print("\n[1] YOLO 单帧（%d×500 原图 → letterbox %d）" % (750, a.imgsz))
    from ultralytics import YOLO
    model = YOLO(a.weights)
    cap = cv2.VideoCapture(a.avi)
    frames = []
    while len(frames) < a.quiet_frames + a.n:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    print("  取到 %d 帧用于计时" % len(frames))

    def letterbox(frame, imgsz):
        """与 ultralytics 同款 letterbox：等比缩放到短边=imgsz，再补到 stride 倍数（非方形）。"""
        h, w = frame.shape[:2]
        r = min(imgsz / h, imgsz / w)
        nw, nh = int(round(w * r)), int(round(h * r))
        im = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        pw = (32 - nw % 32) % 32
        ph = (32 - nh % 32) % 32
        dw, dh = (pw // 2, pw - pw // 2), (ph // 2, ph - ph // 2)
        im = cv2.copyMakeBorder(im, dh[0], dh[1], dw[0], dw[1],
                                cv2.BORDER_CONSTANT, value=(114, 114, 114))
        im = im[:, :, ::-1].transpose(2, 0, 1)
        return torch.from_numpy(np.ascontiguousarray(im)).float().div(255.0).unsqueeze(0)

    for th in [int(s) for s in str(a.threads).split(",") if s.strip()]:
        torch.set_num_threads(th)
        for f in frames[:a.quiet_frames]:
            model.predict(f, imgsz=a.imgsz, conf=a.conf, iou=a.iou, verbose=False, device="cpu")
        t_pre, t_pred, t_conv = [], [], []

        for f in frames[a.quiet_frames:]:
            t0 = time.perf_counter()
            im = letterbox(f, a.imgsz)
            t1 = time.perf_counter()
            t_pre.append((t1 - t0) * 1e3)
            del im

            t0 = time.perf_counter()
            r = model.predict(f, imgsz=a.imgsz, conf=a.conf, iou=a.iou,
                              verbose=False, device="cpu")[0]
            t1 = time.perf_counter()
            t_pred.append((t1 - t0) * 1e3)
            # 取框 → numpy → 排序截断（pipeline 实际要做的后处理）
            t0 = time.perf_counter()
            boxes = []
            if r.boxes is not None and len(r.boxes) > 0:
                for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy(),
                                              r.boxes.conf.cpu().numpy()):
                    boxes.append(((x1 + x2) * 0.5, (y1 + y2) * 0.5, float(c),
                                  float(x2 - x1), float(y2 - y1)))
                boxes.sort(key=lambda b: -b[2])
                boxes = boxes[:a.max_boxes]
            t1 = time.perf_counter()
            t_conv.append((t1 - t0) * 1e3)

        def st(name, v):
            v = np.asarray(v)
            print("    %-22s p50 %6.2f  mean %6.2f  p90 %6.2f  max %6.2f ms"
                  % (name, np.median(v), v.mean(), np.percentile(v, 90), v.max()))

        print("  threads=%d" % th)
        st("letterbox 单算", t_pre)
        st("predict 总(预+网+NMS)", t_pred)
        st("取框→numpy→topk", t_conv)
        print("    --> 检测段合计 %.2f ms（predict 总 + 取框）"
              % (np.median(t_pred) + np.median(t_conv)))
        if th == int(str(a.threads).split(",")[0]):
            det_ref = (np.median(t_pred), np.median(t_conv))

    # ============================================================ 2) 串轨
    print("\n[2] IoU 串轨单步（gate=%.2f iou, max_gap=%d）" % (a.iou_track, a.max_gap))
    dets_by_frame = [list(d) for d in np.load(a.cache, allow_pickle=True)["dets"]]
    print("  缓存 %d 帧 | 平均 %.2f 框/帧 | 最多 %d"
          % (len(dets_by_frame), np.mean([len(d) for d in dets_by_frame]),
             max(len(d) for d in dets_by_frame)))

    # 先验证单步版与全量版逐轨一致
    ref = match_tracks(dets_by_frame, a.gate, a.max_gap, iou_gate=a.iou_track)
    live_n, det_n = [], []

    def hook(t, nl, nd):
        live_n.append(nl)
        det_n.append(nd)

    got = match_tracks_stepwise(dets_by_frame, a.gate, a.max_gap, a.iou_track, on_step=hook)
    ok = _same_tracks(ref, got)
    print("  一致性: 全量 %d 轨 / 单步 %d 轨 → %s"
          % (len(ref), len(got), "逐轨一致 OK" if ok else "!! 不一致，计时不可信"))

    # 逐帧计时（重复 3 轮取中位，减少调度抖动）
    step_ms = []
    for rep in range(3):
        cur = []
        def hook_t(t, nl, nd, _cur=cur):
            pass
        # 用外部计时包住每帧：直接在 on_step 里记上一帧结束时刻
        last = [None]
        def hook2(t, nl, nd):
            now = time.perf_counter()
            if last[0] is not None:
                cur.append((now - last[0]) * 1e3)
            last[0] = now
        match_tracks_stepwise(dets_by_frame, a.gate, a.max_gap, a.iou_track, on_step=hook2)
        if rep == 0:
            step_ms = cur
        else:
            step_ms = [min(p, q) for p, q in zip(step_ms, cur)]
    step_ms = np.asarray(step_ms)
    ln = np.asarray(live_n[1:])
    dn = np.asarray(det_n[1:])
    print("  活跃轨 p50 %.0f p90 %.0f | 每帧框 p50 %.0f"
          % (np.percentile(ln, 50), np.percentile(ln, 90), np.percentile(dn, 50)))
    print("  单步 p50 %.3f mean %.3f p90 %.3f max %.3f ms"
          % (np.median(step_ms), step_ms.mean(), np.percentile(step_ms, 90), step_ms.max()))

    # ============================================================ 3) RANSAC
    print("\n[3] RANSAC 刚性拟合（真实轨点集，逐 lag）")
    gt = np.load(a.gt)
    gtf = gt[:, 0] > 0
    gt_at = {a.offset + i: (float(gt[i, 1]), float(gt[i, 2])) for i in range(len(gt)) if gtf[i]}
    lags = [int(s) for s in str(a.lags).split(",") if s.strip()]
    min_len = a.min_len
    W, H = 750, 500

    tracks = ref
    tidx = {}
    by_frame = {}
    for ti, tr in enumerate(tracks):
        for f, xy in zip(tr["f"], tr["xy"]):
            tidx[(ti, f)] = xy
            by_frame.setdefault(f, []).append((ti, xy))
    long_ti = [ti for ti, tr in enumerate(tracks) if len(tr["f"]) >= min_len]
    print("  轨 %d 条，其中 >=min_len(%d) %d 条" % (len(tracks), min_len, len(long_ti)))

    samples = [f for f in sorted(gt_at)][::6]
    per_lag_sets = {L: [] for L in lags}
    for cur in samples:
        for L in lags:
            pre = cur - L
            if pre < 0:
                continue
            src, dst = [], []
            for ti in long_ti:
                p0 = tidx.get((ti, pre))
                p1 = tidx.get((ti, cur))
                if p0 is None or p1 is None:
                    continue
                # 与 evaluate 一致：候选贴边丢弃（影响点数，不影响拟合耗时量级）
                if not (a.edge_margin <= p1[0] <= W - a.edge_margin
                        and a.edge_margin <= p1[1] <= H - a.edge_margin):
                    continue
                src.append(p0)
                dst.append(p1)
            if len(src) >= 4:
                per_lag_sets[L].append((src, dst))

    def time_rigid(pairs, iters):
        if not pairs:
            return None, 0
        import cv2  # noqa: F401
        # 预热一次真实点对
        s0, d0 = pairs[0]
        rigid_pred_iters(s0, d0, iters)
        t = []
        for s, d in pairs:
            t0 = time.perf_counter()
            rigid_pred_iters(s, d, iters)
            t.append((time.perf_counter() - t0) * 1e3)
        return np.asarray(t), len(pairs)

    print("  lag   帧数  点数p50  p50ms  p90ms")
    tot_500 = 0.0
    iters = [int(s) for s in str(a.it_choices).split(",") if s.strip()]
    res = {}
    for L in lags:
        sets = per_lag_sets[L]
        t, n = time_rigid(sets, 500)
        if t is None:
            print("  %3d  %5d  (无样本)" % (L, n))
            continue
        pts = np.percentile([len(s) for s, _ in sets], 50)
        res[L] = (t, sets)
        tot_500 += np.median(t)
        print("  %3d  %5d   %5.0f  %6.3f  %6.3f" % (L, n, pts, np.median(t), np.percentile(t, 90)))
    print("  --> %d 个 lag 合计(中位) %.2f ms" % (len(res), tot_500))

    print("\n  maxIters 扫描（5 个 lag 的合计中位）")
    for it in iters:
        s = 0.0
        for L in lags:
            if L not in res:
                continue
            sets = res[L][1]
            t, _ = time_rigid(sets, it)
            s += np.median(t)
        print("    maxIters=%-4d 合计 %6.2f ms（较 500 %+.1f%%）"
              % (it, s, 100.0 * (s - tot_500) / max(1e-6, tot_500)))

    # ============================================================ 3.5) [03][04]
    print("\n[3.5] [03] 判真关联 + [04] 锁定（喂 YOLO 候选流，真实候选规模）")
    try:
        from core.lie.schema import Cand
        from core.lie.stabilizer import Stabilizer
        from core.lie.tracker import DiscTracker2, pick_best
        from core.lie.beam import BeamFilter

        stab = Stabilizer()
        trk = DiscTracker2(seed=None)
        bm = BeamFilter()
        t34 = []
        cand_sizes = []
        for f in sorted(gt_at):
            boxes = dets_by_frame[f] if f < len(dets_by_frame) else []
            cands = [Cand(float(b[0]), float(b[1]), float(b[3]), float(b[4]), float(b[2]))
                     for b in boxes]
            cand_sizes.append(len(cands))
            t0 = time.perf_counter()
            tracks = trk.update(f / 60.0, None, cands, stab)
            best = pick_best(tracks)
            bm.update(f / 60.0, best, stab)
            t34.append((time.perf_counter() - t0) * 1e3)
        t34 = np.asarray(t34)
        print("  候选 p50 %.0f 个/帧 | 单帧 p50 %.3f p90 %.3f max %.3f ms"
              % (np.percentile(cand_sizes, 50), np.median(t34),
                 np.percentile(t34, 90), t34.max()))
    except Exception as e:  # noqa: BLE001
        t34 = None
        print("  跳过（%s: %s）" % (type(e).__name__, e))

    # ============================================================ 4) 投票/平滑
    print("\n[4] 投票+排序+平滑（纯 numpy，真实候选规模）")
    rng = np.random.default_rng(0)
    cand_n = len(per_lag_sets[lags[2]][0][0]) if lags[2] in per_lag_sets and per_lag_sets[lags[2]] else 20
    print("  单 lag 候选数 p50 ≈ %d" % cand_n)
    t_vote = []
    for _ in range(200):
        per_lag = {L: ([(i, (rng.uniform(50, 700), rng.uniform(80, 450))) for i in range(cand_n)],
                       rng.random(cand_n), rng.random(cand_n)) for L in lags}
        t0 = time.perf_counter()
        score, xy_of = {}, {}
        for L, (cand, rate, dgt) in per_lag.items():
            for i, (ti, xy) in enumerate(cand):
                score.setdefault(ti, []).append(rate[i])
                xy_of[ti] = xy
        items = []
        for ti, v in score.items():
            if len(v) < 3:
                continue
            items.append((float(np.median(np.asarray(v))), ti))
        items.sort(reverse=True)
        d_top = [math.hypot(xy_of[ti][0] - 400, xy_of[ti][1] - 250) for _, ti in items]
        t_vote.append((time.perf_counter() - t0) * 1e3)
    t_vote = np.asarray(t_vote)
    print("  投票排序 p50 %.3f p90 %.3f ms" % (np.median(t_vote), np.percentile(t_vote, 90)))

    # ============================================================ 5) 总账
    print("\n[5] 一帧总账（实机链路，60fps 预算 %.1f ms）" % a.budget)
    det_ms = det_ref[0] + det_ref[1]
    trk_ms = np.median(step_ms)
    ransac_ms = tot_500
    vote_ms = np.median(t_vote)
    t04 = float(np.median(t34)) if t34 is not None else 0.0
    total = det_ms + trk_ms + ransac_ms + vote_ms + t04
    rows = [("YOLO predict", det_ref[0]), ("取框转 numpy", det_ref[1]),
            ("串轨单步", trk_ms), ("RANSAC × %d lag" % len(res), ransac_ms),
            ("投票排序", vote_ms), ("[03]+[04]", t04)]
    for name, v in rows:
        print("  %-16s %7.2f ms  (%5.1f%% 预算)" % (name, v, 100.0 * v / a.budget))
    print("  " + "-" * 46)
    print("  合计 %7.2f ms  → 60fps 余量 %+7.2f ms | 30fps 余量 %+7.2f ms"
          % (total, a.budget - total, 2 * a.budget - total))


if __name__ == "__main__":
    main()
