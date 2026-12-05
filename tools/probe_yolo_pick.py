"""测谎 YOLO 选真：长窗口累计残差 + RANSAC 扣背景刚体运动 + 闪现框过滤。

只读探针，不改现役任何代码。核心问题：

    把 YOLO 的候选池（conf>=0.05，~19 框/帧）串成轨，用 lag 帧累计位移做
    "旋转+平移"刚性拟合扣掉背景公共运动（岩石纹理/诱饵），
    真身能不能靠"残差最大"排进 top-1 / top-3？

三条设计（对应用户给的两个细节）
------------------------------
1. **拉长窗口**：V1 框中心帧间抖动 p50=2.7px，真身单帧只走 ~1.8px，
   lag=1 必被淹没。扫 lag 1/5/10/12/15/20，并额外做**多 lag 残差一致性投票**
   （真身速度恒定 → resid/lag 在各 lag 上一致；闪现框只在小 lag 上有对应）。
2. **闪现框过滤**：轨必须连续匹配 >= min_len 帧才进排序；多 lag 投票时
   候选必须在过半天窗口内都有对应。
3. **串轨用匈牙利最优分配**（贪心最近邻在密布框上会互相抢，实测每帧 25% 换 id）。

用法
----
PYTHONPATH=. python tools/probe_yolo_pick.py \
  --weights logs/lie_runs/lie_try_v1/weights/best.pt --imgsz 640 --conf 0.05 \
  --cache logs/_det_v1_640.npz --lags 1,5,10,12,15,20 --sweep
"""
from __future__ import annotations

import argparse
import bisect
import math
import os
from collections import deque

import numpy as np


# ---------------------------------------------------------------- 串轨
def _assign(C):
    """最小代价一一分配（e-maxx 匈牙利，O(n^3)），返回 [(row, col)]。"""
    n, m = C.shape
    if n == 0 or m == 0:
        return []
    tr = False
    if n > m:
        C = C.T
        n, m = m, n
        tr = True
    INF = 1e18
    u = np.zeros(n + 1)
    v = np.zeros(m + 1)
    p = np.zeros(m + 1, int)
    way = np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = np.full(m + 1, INF)
        used = np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = C[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = [(p[j] - 1, j - 1) for j in range(1, m + 1) if p[j] != 0]
    return [(c, r) for r, c in out] if tr else out


def _iou(a, b):
    """a, b = (cx, cy, w, h) -> IoU。任一宽高 <=0 返回 0。"""
    if a[2] <= 0 or a[3] <= 0 or b[2] <= 0 or b[3] <= 0:
        return 0.0
    ax1, ay1 = a[0] - a[2] * 0.5, a[1] - a[3] * 0.5
    ax2, ay2 = a[0] + a[2] * 0.5, a[1] + a[3] * 0.5
    bx1, by1 = b[0] - b[2] * 0.5, b[1] - b[3] * 0.5
    bx2, by2 = b[0] + b[2] * 0.5, b[1] + b[3] * 0.5
    iw = min(ax2, bx2) - max(ax1, bx1)
    ih = min(ay2, by2) - max(ay1, by1)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    ua = a[2] * a[3] + b[2] * b[3] - inter
    return inter / ua if ua > 0 else 0.0


def match_tracks(dets_by_frame, gate, max_gap, iou_gate=0.0):
    """匈牙利最优分配串轨。

    dets_by_frame[t] = [(cx, cy, conf[, w, h]), ...]
    iou_gate>0 且 det 带宽高时，代价改用 1-IoU（大框中心抖动 3px 时中心距会误判，
    IoU 仍 0.9+）；gap>1 的补连把 IoU 门限线性放宽，避免漏检 1 帧后接不回来。
    """
    use_iou = iou_gate > 0.0
    tracks = []
    for t, dets in enumerate(dets_by_frame):
        if not dets:
            continue
        has_wh = len(dets[0]) >= 5
        live = [ti for ti, tr in enumerate(tracks)
                if 0 < t - tr["f"][-1] <= max_gap + 1]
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
    return tracks


def track_index(tracks):
    idx, by_frame, pos2ti = {}, {}, {}
    for ti, tr in enumerate(tracks):
        for f, xy in zip(tr["f"], tr["xy"]):
            idx[(ti, f)] = xy
            by_frame.setdefault(f, []).append((ti, xy))
            pos2ti[(f, xy[0], xy[1])] = ti
    return idx, by_frame, pos2ti


# ---------------------------------------------------------------- 刚性拟合
def rigid_pred(src, dst):
    import cv2
    if len(src) < 4:
        return None, 0
    A, inl = cv2.estimateAffinePartial2D(
        np.asarray(src, np.float32), np.asarray(dst, np.float32),
        method=cv2.RANSAC, ransacReprojThreshold=3.0, maxIters=500, confidence=0.995)
    if A is None:
        return None, 0
    return A, int(inl.sum()) if inl is not None else 0


def apply_A(A, pts):
    P = np.hstack([np.asarray(pts, np.float32), np.ones((len(pts), 1), np.float32)])
    return (P @ A.T).astype(np.float32)


# ---------------------------------------------------------------- 评估
def evaluate(tracks, gt_at, tol, lags, min_len, need_pairs=3, score_mode="median",
             margin=0.0, wh=(750, 500), vis_margin=0.0, smooth_win=5,
             smooth_alpha=0.35, smooth_hyst=0.10, dump_rows=None,
             prefix_len=False):
    """返回 (metrics, extra)。metrics[L] = dict(t1,t3,disp1,conf1,pool,n)

    vis_margin>0 时启用「全程可见」过滤：候选轨在 [cur-lag, cur] 区间内
    任何一个已检出点的中心贴边，就既不进 RANSAC 拟合也不进排序。
    这样边缘进出框不会把刚体拟合带偏，也不会误杀本身合法的贴边真值。
    """
    tidx, by_frame, _ = track_index(tracks)
    metrics = {L: dict(t1=0, t3=0, disp1=0, conf1=0, pool=0, n=0) for L in lags}
    multi = dict(t1=0, t3=0, pool=0, n=0)
    W0, H0 = wh
    vm = vis_margin
    # 每轨的「贴边帧」升序表，用 bisect 判区间内是否可见（比逐点扫快）
    edge_f = []
    for tr in tracks:
        if vm > 0:
            edge_f.append([ff for ff, xy in zip(tr["f"], tr["xy"])
                           if not (vm <= xy[0] <= W0 - vm and vm <= xy[1] <= H0 - vm)])
        else:
            edge_f.append([])

    def vis(ti, lo, hi):
        lst = edge_f[ti]
        if not lst:
            return True
        i = bisect.bisect_left(lst, lo)
        return i >= len(lst) or lst[i] > hi

    f0, f1 = min(gt_at), max(gt_at)
    seg = {0: dict(t1=0, t3=0, pool=0, n=0), 1: dict(t1=0, t3=0, pool=0, n=0),
           2: dict(t1=0, t3=0, pool=0, n=0)}
    rtrue, rother = {L: [] for L in lags}, {L: [] for L in lags}
    angs = {L: [] for L in lags}
    voted = 0
    # 平滑臂：坐标中值 / EMA得分+迟滞锁轨
    sm = dict(t1=0, t3=0, n=0, err=[])
    hs = dict(t1=0, n=0, err=[], sw=0)
    hist_xy = deque(maxlen=max(1, smooth_win))
    st = dict(ti=None, last=None, ema={})

    for cur in sorted(gt_at):
        g = gt_at[cur]
        # 每帧：对每个 lag 算残差表
        per_lag = {}
        for L in lags:
            pre = cur - L
            if pre < 0:
                continue
            W, H = wh
            def nlen(ti):
                # prefix_len：只数「已经发生」的帧（真机只能看到过去）。默认关=旧口径，
                # 会用未来帧数当轨长 → 一条当前 13 帧、未来 26 帧的轨被判成"长轨"，
                # 纪实器根本拿不到，离线数字虚高约 4 点（圆盘 67.2% vs 实测 63.5%）。
                if not prefix_len:
                    return len(tracks[ti]["f"])
                return bisect.bisect_right(tracks[ti]["f"], cur)
            cand = [(ti, xy) for (ti, xy) in by_frame.get(cur, [])
                    if nlen(ti) >= min_len and (ti, pre) in tidx
                    and margin <= xy[0] <= W - margin and margin <= xy[1] <= H - margin
                    and (vm <= 0 or vis(ti, pre, cur))]
            if not cand:
                continue
            src, dst = [], []
            for ti in range(len(tracks)):
                p0 = tidx.get((ti, pre))
                if p0 is None:
                    continue
                p1 = tidx.get((ti, cur))
                if p1 is None:
                    continue
                if vm > 0 and not vis(ti, pre, cur):
                    continue
                src.append(p0)
                dst.append(p1)
            A, n_inl = rigid_pred(src, dst)
            if A is None:
                continue
            angs[L].append(math.degrees(math.atan2(A[1, 0], A[0, 0])))
            cur_pts = np.asarray([xy for (_, xy) in cand], np.float32)
            pre_pts = np.asarray([tidx[(ti, pre)] for (ti, _) in cand], np.float32)
            resid = np.linalg.norm(cur_pts - apply_A(A, pre_pts), axis=1)
            disp = np.linalg.norm(cur_pts - pre_pts, axis=1)
            confs = np.asarray([tracks[ti]["cf"][tracks[ti]["f"].index(cur)] for (ti, _) in cand])
            dgt = np.hypot(cur_pts[:, 0] - g[0], cur_pts[:, 1] - g[1])
            h = metrics[L]
            h["n"] += 1
            if dgt.min() <= tol:
                h["pool"] += 1
            if dgt[np.argmax(resid)] <= tol:
                h["t1"] += 1
            if (dgt <= tol)[np.argsort(-resid)[:3]].any():
                h["t3"] += 1
            if dgt[np.argmax(disp)] <= tol:
                h["disp1"] += 1
            if dgt[np.argmax(confs)] <= tol:
                h["conf1"] += 1
            for i in range(len(cand)):
                (rtrue[L] if dgt[i] <= tol else rother[L]).append(float(resid[i]))
            per_lag[L] = (cand, resid / max(1, L), dgt)

        # 多 lag 一致性投票：score = 各 lag 的 (resid/lag) 中位数，需 >=need_pairs 个 lag 有对应
        if len(per_lag) >= need_pairs:
            score = {}
            xy_of = {}
            for L, (cand, rate, dgt) in per_lag.items():
                for i, (ti, xy) in enumerate(cand):
                    score.setdefault(ti, []).append(rate[i])
                    xy_of[ti] = xy
            items = []
            for ti, v in score.items():
                if len(v) < need_pairs:
                    continue
                a = np.asarray(v)
                if score_mode == "min":
                    s = float(a.min())
                elif score_mode == "meanstd":
                    s = float(a.mean() - a.std())
                else:
                    s = float(np.median(a))
                items.append((s, ti))
            if items:
                items.sort(reverse=True)
                voted += 1
                multi["n"] += 1
                k = min(2, int((cur - f0) * 3 // max(1, f1 - f0 + 1)))
                seg[k]["n"] += 1
                d_top = [math.hypot(xy_of[ti][0] - g[0], xy_of[ti][1] - g[1]) for _, ti in items]
                if min(d_top) <= tol:
                    multi["pool"] += 1
                    seg[k]["pool"] += 1
                if d_top[0] <= tol:
                    multi["t1"] += 1
                    seg[k]["t1"] += 1
                if min(d_top[:3]) <= tol:
                    multi["t3"] += 1
                    seg[k]["t3"] += 1
                # ---- 平滑臂 1：top1 坐标做 smooth_win 帧中值
                hist_xy.append(xy_of[items[0][1]])
                if len(hist_xy) >= 3:
                    mx = float(np.median([p[0] for p in hist_xy]))
                    my = float(np.median([p[1] for p in hist_xy]))
                    sm["n"] += 1
                    if dump_rows is not None:
                        txy = xy_of[items[0][1]]
                        dump_rows.append((cur, mx, my, items[0][1],
                                          float(txy[0]), float(txy[1]),
                                          float(items[0][0])))
                    e = math.hypot(mx - g[0], my - g[1])
                    sm["err"].append(e)
                    if e <= tol:
                        sm["t1"] += 1
                # ---- 平滑臂 2：轨得分 EMA + 换轨迟滞（模拟 [04] 状态锁定）
                for s_, ti_ in items:
                    pe = st["ema"].get(ti_)
                    st["ema"][ti_] = s_ if pe is None else (
                        smooth_alpha * s_ + (1.0 - smooth_alpha) * pe)
                best_ti = max(items, key=lambda z: st["ema"].get(z[1], -1e9))[1]
                if st["ti"] is None:
                    st["ti"] = best_ti
                elif st["ti"] not in xy_of:
                    st["ti"] = best_ti
                    hs["sw"] += 1
                elif best_ti != st["ti"] and (
                        st["ema"].get(best_ti, -1e9)
                        > st["ema"].get(st["ti"], -1e9) * (1.0 + smooth_hyst)):
                    st["ti"] = best_ti
                    hs["sw"] += 1
                out = xy_of.get(st["ti"])
                if out is None:
                    out = st["last"]
                if out is not None:
                    st["last"] = out
                    hs["n"] += 1
                    e = math.hypot(out[0] - g[0], out[1] - g[1])
                    hs["err"].append(e)
                    if e <= tol:
                        hs["t1"] += 1
    return metrics, multi, seg, rtrue, rother, angs, sm, hs


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_try_v1/weights/best.pt")
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.05)
    ap.add_argument("--iou", type=float, default=0.45)
    ap.add_argument("--max-boxes", type=int, default=20)
    ap.add_argument("--gate", default="12", help="单帧串轨门限 px（支持逗号列表配合 --sweep）")
    ap.add_argument("--max-gap", type=int, default=3)
    ap.add_argument("--min-len", default="15", help="最短轨长（支持逗号列表配合 --sweep）")
    ap.add_argument("--lags", default="1,5,10,12,15,20")
    ap.add_argument("--tol", type=float, default=50.0)
    ap.add_argument("--cache", default="logs/_det_v1_640.npz")
    ap.add_argument("--diag", action="store_true")
    ap.add_argument("--sweep", action="store_true", help="扫 gate/max_gap/min_len")
    ap.add_argument("--edge-margin", type=float, default=45.0,
                    help="丢掉贴边候选（框心离画面边 < margin）")
    ap.add_argument("--vis-margin", type=float, default=0.0,
                    help="全程可见过滤边距：轨在 [cur-lag,cur] 内任一检出点贴边即剔除"
                         "（同时不参与 RANSAC 拟合）。实测无增益，默认关闭")
    ap.add_argument("--iou-track", type=float, default=0.0,
                    help="串轨代价改用 1-IoU 的 IoU 门限（0=用中心距 gate）。需缓存带 w,h")
    ap.add_argument("--smooth-win", type=int, default=5)
    ap.add_argument("--smooth-alpha", type=float, default=0.35)
    ap.add_argument("--smooth-hyst", type=float, default=0.10)
    ap.add_argument("--score", default="median", choices=["median", "min", "meanstd"])
    ap.add_argument("--need-pairs", type=int, default=3)
    ap.add_argument("--null", default="shift", choices=["none", "shift", "random"],
                    help="零假设对照：shift=真值错开 300 帧 / random=画面内均匀随机")
    ap.add_argument("--prefix-len", action="store_true",
                    help="轨长只数已发生的帧（去未来信息泄漏，与真机同口径）")
    ap.add_argument("--dump", default="", help="写出每帧平滑坐标 csv：frame,x,y,top1_ti")
    a = ap.parse_args()

    import cv2
    gt = np.load(a.gt)
    flags = gt[:, 0] > 0
    last_v = a.offset + len(gt) - 1
    gt_at = {a.offset + i: (float(gt[i, 1]), float(gt[i, 2])) for i in range(len(gt)) if flags[i]}
    lags = [int(s) for s in a.lags.split(",") if s.strip()]

    # ---- 检测（有缓存直接读）
    if a.cache and os.path.exists(a.cache):
        dets_by_frame = [list(d) for d in np.load(a.cache, allow_pickle=True)["dets"]]
        has_wh = bool(dets_by_frame) and any(d and len(d[0]) >= 5 for d in dets_by_frame if d)
        print("读缓存 %s：%d 帧 | 宽高 %s"
              % (a.cache, len(dets_by_frame), "有" if has_wh else "无(旧格式)"))
        if a.iou_track > 0 and not has_wh:
            print("  !! 缓存无 w/h，--iou-track 退回中心距。删掉缓存重跑可生成五元组")
    else:
        from ultralytics import YOLO
        model = YOLO(a.weights)
        cap = cv2.VideoCapture(a.avi)
        dets_by_frame = []
        v = 0
        while v <= last_v:
            ok, frame = cap.read()
            if not ok:
                break
            r = model.predict(frame, imgsz=a.imgsz, conf=a.conf, iou=a.iou, verbose=False)[0]
            boxes = []
            if r.boxes is not None and len(r.boxes) > 0:
                for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy(),
                                              r.boxes.conf.cpu().numpy()):
                    boxes.append(((x1 + x2) * 0.5, (y1 + y2) * 0.5, float(c),
                                  float(x2 - x1), float(y2 - y1)))
                boxes.sort(key=lambda b: -b[2])
                boxes = boxes[:a.max_boxes]
            dets_by_frame.append(boxes)
            if len(dets_by_frame) % 400 == 0:
                print("  ... 检测 %d 帧" % len(dets_by_frame))
            v += 1
        cap.release()
        if a.cache:
            np.savez_compressed(a.cache, dets=np.array(dets_by_frame, dtype=object))
            print("写缓存 %s" % a.cache)
    seq = dets_by_frame
    print("共 %d 帧 | 平均框数 %.2f/帧 | 真值 %d 帧"
          % (len(seq), np.mean([len(d) for d in seq]), len(gt_at)))

    dump_rows = []
    def run(gate, max_gap, min_len, diag=False, gts=None, tag=""):
        tracks = match_tracks(seq, gate, max_gap, iou_gate=a.iou_track)
        lens = np.array([len(t["f"]) for t in tracks])
        if diag:
            _, _, pos2ti = track_index(tracks)
            Lh, breaks, tot, prev = [], 0, 0, None
            for f in sorted(gt_at):
                dets, g = seq[f] if f < len(seq) else [], gt_at[f]
                if not dets:
                    prev = None
                    continue
                k = min(range(len(dets)), key=lambda j: math.hypot(dets[j][0] - g[0], dets[j][1] - g[1]))
                if math.hypot(dets[k][0] - g[0], dets[k][1] - g[1]) > a.tol:
                    prev = None
                    continue
                ti = pos2ti.get((f, dets[k][0], dets[k][1]))
                if ti is None:
                    prev = None
                    continue
                Lh.append(len(tracks[ti]["f"]))
                tot += 1
                if prev is not None and ti != prev:
                    breaks += 1
                prev = ti
            Lh = np.array(Lh) if Lh else np.zeros(1, int)
            print("  诊断: 真身可定位 %d | 轨长 p10/p50/p90 = %d/%d/%d | >=min_len %.1f%% | 换 id %.1f%%"
                  % (tot, np.percentile(Lh, 10), np.percentile(Lh, 50), np.percentile(Lh, 90),
                     100.0 * (Lh >= min_len).mean(), 100.0 * breaks / max(1, tot - 1)))
        m, multi, seg, rt, ro, angs, sm, hs = evaluate(
            tracks, gts if gts is not None else gt_at,
            a.tol, lags, min_len, need_pairs=a.need_pairs,
            score_mode=a.score, margin=a.edge_margin, vis_margin=a.vis_margin,
            smooth_win=a.smooth_win, smooth_alpha=a.smooth_alpha,
            smooth_hyst=a.smooth_hyst,
            dump_rows=dump_rows if gts is None else None,
            prefix_len=a.prefix_len)
        print("  轨 %d 条 | >=min_len(%d) %d 条 | 长度 p50=%.0f p90=%.0f"
              % (len(tracks), min_len, int((lens >= min_len).sum()),
                 np.percentile(lens, 50), np.percentile(lens, 90)))
        print("  lag   评帧   池内    残差t1   残差t3  |  裸位移t1  conf_t1  转角p50°")
        for L in lags:
            h = m[L]
            n = max(1, h["n"])
            ang = np.median(angs[L]) if angs[L] else float("nan")
            print("  %3d  %5d  %5.1f%%  %6.1f%%  %6.1f%%  |  %6.1f%%  %6.1f%%   %+.2f"
                  % (L, h["n"], 100.0 * h["pool"] / n, 100.0 * h["t1"] / n,
                     100.0 * h["t3"] / n, 100.0 * h["disp1"] / n, 100.0 * h["conf1"] / n, ang))
        nm = max(1, multi["n"])
        print("  多lag投票: 评帧 %d | 池内 %.1f%% | t1 %.1f%% | t3 %.1f%%"
              % (multi["n"], 100.0 * multi["pool"] / nm, 100.0 * multi["t1"] / nm,
                 100.0 * multi["t3"] / nm))
        print("    分段(早/中/晚) 池内/ t1 / t3：", end="")
        for k in (0, 1, 2):
            s = seg[k]
            q = max(1, s["n"])
            print(" [%d] %.0f/%.0f/%.0f%%" % (k, 100.0 * s["pool"] / q,
                                               100.0 * s["t1"] / q, 100.0 * s["t3"] / q), end="")
        print()
        # 条件命中率（池内命中为分母）
        for L in lags:
            h = m[L]
            if h["pool"]:
                print("    cond lag=%2d: t1=%.1f%%  t3=%.1f%%"
                      % (L, 100.0 * h["t1"] / h["pool"], 100.0 * h["t3"] / h["pool"]))
        if multi["pool"]:
            print("    cond 多lag: t1=%.1f%%  t3=%.1f%%"
                  % (100.0 * multi["t1"] / multi["pool"], 100.0 * multi["t3"] / multi["pool"]))
        if sm["n"]:
            se = np.asarray(sm["err"])
            print("  平滑臂1 top1坐标中值(%d帧): 评帧 %d | 命中 %.1f%% | 误差 p50 %.1f p90 %.1f"
                  % (a.smooth_win, sm["n"], 100.0 * sm["t1"] / sm["n"],
                     np.median(se), np.percentile(se, 90)))
        if hs["n"]:
            he = np.asarray(hs["err"])
            print("  平滑臂2 EMA得分+迟滞(a=%.2f h=%.2f): 评帧 %d | 命中 %.1f%% | 换轨 %d 次"
                  " | 误差 p50 %.1f p90 %.1f"
                  % (a.smooth_alpha, a.smooth_hyst, hs["n"], 100.0 * hs["t1"] / hs["n"],
                     hs["sw"], np.median(he), np.percentile(he, 90)))
        print("  残差分离(px) lag: 真身p50/p90 vs 其他p50/p90")
        for L in lags:
            if rt[L] and ro[L]:
                a1 = np.percentile(rt[L], [50, 90])
                b1 = np.percentile(ro[L], [50, 90])
                print("    %3d: %5.1f/%5.1f  vs %5.1f/%5.1f  (%.2fx)"
                      % (L, a1[0], a1[1], b1[0], b1[1], a1[0] / max(1e-6, b1[0])))
        return m, multi

    if a.sweep:
        mls = [int(s) for s in str(a.min_len).split(",") if s.strip()]
        gls = [float(s) for s in str(a.gate).split(",") if s.strip()]
        for gate in gls:
            for ml in mls:
                print("\n=== gate=%.0f max_gap=%d min_len=%d ===" % (gate, a.max_gap, ml))
                run(gate, a.max_gap, ml, diag=False)
    else:
        print("\n=== 真值（绿准心）gate=%s max_gap=%d min_len=%s ==="
              % (a.gate, a.max_gap, a.min_len))
        run(float(a.gate), a.max_gap, int(a.min_len), diag=a.diag)
        if a.dump and dump_rows:
            with open(a.dump, "w", encoding="utf-8") as f:
                f.write("frame,x,y,ti,tx,ty,score\n")
                for cur, mx, my, ti, tx, ty, sc in dump_rows:
                    f.write("%d,%.3f,%.3f,%d,%.3f,%.3f,%.4f\n"
                            % (cur, mx, my, ti, tx, ty, sc))
            print("写 %s：%d 帧" % (a.dump, len(dump_rows)))
        # 零假设对照：同一套串轨与排序，只把"真值"换掉
        if a.null != "none":
            if a.null == "shift":
                gts = {f: gt_at[f + 300] for f in gt_at if (f + 300) in gt_at}
                lbl = "真值错开 300 帧"
            else:
                rng = np.random.default_rng(7)
                gts = {f: (float(rng.uniform(53, 695)), float(rng.uniform(81, 443)))
                       for f in gt_at}
                lbl = "画面内均匀随机"
            print("\n=== 零假设对照（%s，%d 帧）===" % (lbl, len(gts)))
            run(float(a.gate), a.max_gap, int(a.min_len), gts=gts)

    print("\n  判读：池内命中 >=90% 且 cond t1 >=60% 才算选真有信号。")


if __name__ == "__main__":
    main()
