# -*- coding: utf-8 -*-
"""判据探针：整周期残差 → 圆度筛候选 → DiscTracker2 连轨，看能不能连出真身。

背景（为什么是这个顺序）
------------------------
`logs/rec_devtest` 那局实测：整周期 P=376 帧对齐 resp 0.878（可比 60fps 无损），
但每帧残差里有 **2~10 个** 实心斑块（面积 p50=7499），argmax 会在候选间跳 300px。
所以「先筛形状、再交给 [03] 用运动学连」是唯一没试过的组合。

三条筛法（都是本仓库既有组件，不新发明）
--------------------------------------
1. **形状**：面积 2000~20000 + 圆度 `4πA/P² >= 0.45`。真身是直径约 110px 的圆盘，
   背景纹理错位块是不规则角块，圆度天然低。阈值放宽是因为真身偶尔和旁边岩石粘连
   会拉长周长，卡太死会把粘连帧一起砍掉。
2. **起点**：不盲选 argmax。倒计时白光在切 COUNT→TRACK 前最后一帧还在（盘内亮像素
   5000+），它的质心就是真身零误差起点，直接 `DiscTracker2.set_seed()`。
   这样第一帧远处的假块根本进不了种子轨。
3. **不只留 top-1**：所有过筛候选全塞给 `DiscTracker2`，它自带 hungarian 指派 +
   `GATE_V=260` 随 dt 放宽的门限，让运动学去挑。

输出两条硬指标：过滤后每帧候选数、最长连续轨迹帧数。

用法
----
    python tools/lie/probe_lie_select.py                       # 默认跑现成录像
    python tools/lie/probe_lie_select.py --no-stab             # 对照：不开背景补偿
    python tools/lie/probe_lie_select.py --circ 0.35 --area 1500 30000
"""

from __future__ import annotations

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

from core.lie.schema import Cand
from core.lie.stabilizer import Stabilizer
from core.lie.tracker import DiscTracker2

WHITE_ON = 210          # 倒计时白光判据（和 stage_seed 一致）
SEED_BRIGHT = 1000      # 盘内亮像素超过它，说明白光还在


# ---------------------------------------------------------------- 载入
def load_segment(src: str, ax: int, ay: int, aw: int, ah: int,
                 s0: int, s1: int, cache: str | None) -> np.ndarray:
    """取 [s0-warm, s1] 的盘内灰度，返回 (n, ah, aw)。带 npy 缓存。"""
    warm = 80
    lo = max(0, s0 - warm)
    if cache and os.path.exists(cache):
        arr = np.load(cache, mmap_mode="r")
        if arr.shape[0] >= (s1 - lo + 1) and arr.shape[1:] == (ah, aw):
            print("缓存命中 %s  %s" % (cache, arr.shape))
            return arr
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit("打不开 %s" % src)
    out, i = [], 0
    while i <= s1:
        ok, f = cap.read()
        if not ok:
            break
        if i >= lo:
            out.append(cv2.cvtColor(f[ay:ay + ah, ax:ax + aw], cv2.COLOR_BGR2GRAY))
        i += 1
    cap.release()
    arr = np.stack(out)
    print("解码 %d 帧 -> %s" % (arr.shape[0], arr.shape[1:]))
    if cache:
        np.save(cache, arr)
        print("已缓存 %s (%.0f MB)" % (cache, arr.nbytes / 1048576))
    return arr


def load_ts(path: str) -> np.ndarray:
    t = []
    with open(path, encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.strip().split(",")
            if len(p) >= 2:
                t.append(float(p[1]))
    return np.array(t)


# ---------------------------------------------------------------- 候选
def residual_cands(f1: np.ndarray, f2: np.ndarray, period_shift: tuple,
                   thr: float, amin: float, amax: float,
                   circ_min: float):
    """f2 对齐到 f1 后做残差，返回 [(cx, cy, area, circ, resp)]。"""
    (dx, dy), resp = period_shift
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    al = cv2.warpAffine(f2, M, (f1.shape[1], f1.shape[0]), flags=cv2.INTER_LINEAR)
    r = cv2.GaussianBlur(cv2.absdiff(f1, al), (5, 5), 0)
    th = cv2.morphologyEx((r > thr).astype(np.uint8) * 255, cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        a = cv2.contourArea(c)
        if a < amin or a > amax:
            continue
        p = cv2.arcLength(c, True)
        if p < 1e-6:
            continue
        cc = 4.0 * math.pi * a / (p * p)
        if cc < circ_min:
            continue
        m = cv2.moments(c)
        if m["m00"] < 1e-6:
            continue
        out.append((m["m10"] / m["m00"], m["m01"] / m["m00"], a, cc, resp))
    out.sort(key=lambda x: -x[2])
    return out


def find_seed(frames: np.ndarray, s0_index: int) -> tuple:
    """从追踪段起点往回找最后一帧白光，返回其亮像素质心（盘内坐标）。"""
    for k in range(s0_index - 1, max(0, s0_index - 90), -1):
        g = frames[k]
        mask = (g > WHITE_ON)
        n = int(mask.sum())
        if n >= SEED_BRIGHT:
            ys, xs = np.nonzero(mask)
            return (float(xs.mean()), float(ys.mean())), k, n
    return None, -1, 0


# ---------------------------------------------------------------- 主流程
def run(a) -> int:
    ax, ay, aw, ah = a.arena
    s0, s1 = a.seg
    frames = load_segment(a.src, ax, ay, aw, ah, s0, s1, a.cache)
    ts = load_ts(a.ts)
    warm = 80
    base = max(0, s0 - warm)          # frames[0] 的绝对帧号
    i0 = s0 - base                    # 追踪段起点在 frames 里的下标

    seed, seed_k, seed_n = find_seed(frames, i0)
    if seed is None:
        print("找不到白光起点（盘内亮像素 >= %d 的帧）" % SEED_BRIGHT)
        return 1
    print("白光 seed: 盘内 (%.1f, %.1f)  来自第 %d 帧 亮像素 %d"
          % (seed[0], seed[1], base + seed_k, seed_n))

    stab = Stabilizer()
    trk = DiscTracker2(gate=a.gate, seed=seed)
    P = a.period

    per_frame = []
    best_tids = []
    peak = {}                          # tid -> 最长连续观测量
    curr = {}
    last_seen = {}
    t_prev = None

    for k in range(i0 + P, frames.shape[0]):
        g = frames[k]
        f_prev = frames[k - P]
        (dx, dy), resp = cv2.phaseCorrelate(np.float32(g), np.float32(f_prev))
        if resp < a.resp_min:
            per_frame.append(0)
            continue
        cands_raw = residual_cands(g, f_prev, ((dx, dy), resp), a.thr,
                                   a.area_min, a.area_max, a.circ)
        per_frame.append(len(cands_raw))

        if a.no_stab:
            stab.ox = stab.oy = 0.0
            stab.step(g)                # 只为推进 prev，位移不生效
            stab.ox = stab.oy = 0.0
        else:
            stab.step(g)

        cands = [Cand(float(x), float(y), 2 * math.sqrt(ar / math.pi),
                      2 * math.sqrt(ar / math.pi), float(cc))
                 for x, y, ar, cc, _ in cands_raw]
        t = float(ts[base + k]) if base + k < len(ts) else float(k) / 60.0
        states = trk.update(t, g, cands, stab)

        live = [s for s in states if s.miss == 0]
        if live:
            best = max(live, key=lambda s: (s.n, s.score))
            best_tids.append((k, best.tid, best.qx, best.qy,
                              float(np.hypot(best.vx, best.vy)), best.n))
        for s in live:
            if last_seen.get(s.tid) == k - 1:
                curr[s.tid] = curr.get(s.tid, 1) + 1
            else:
                curr[s.tid] = 1
            peak[s.tid] = max(peak.get(s.tid, 0), curr[s.tid])
            last_seen[s.tid] = k

    per_frame = np.array(per_frame)
    nfr = len(per_frame)
    print("\n=== 候选过滤 ===")
    print("  每帧候选数  mean %.1f  p50 %.0f  p90 %.0f  max %d   （0 个的帧 %d/%d）"
          % (per_frame.mean(), np.percentile(per_frame, 50),
             np.percentile(per_frame, 90), per_frame.max(),
             int((per_frame == 0).sum()), nfr))

    print("\n=== DiscTracker2 轨迹 ===")
    print("  轨迹总数 %d" % len(peak))
    if peak:
        lens = np.array(sorted(peak.values(), reverse=True))
        print("  最长连续观测 %d 帧 (%.2fs)   前 5 长: %s"
              % (lens[0], lens[0] / 60.0, lens[:5].tolist()))
        print("  >=60 帧(1s) 的轨迹 %d 条   >=300 帧(5s) 的 %d 条"
              % (int((lens >= 60).sum()), int((lens >= 300).sum())))

    # 最长那条轨迹的速度与位移
    if peak:
        top_tid = max(peak, key=lambda k2: peak[k2])
        pts = [(k, x, y, v) for k, tid, x, y, v, n in best_tids if tid == top_tid]
        if len(pts) >= 10:
            v = np.array([p[3] for p in pts])
            span = math.hypot(pts[-1][1] - pts[0][1], pts[-1][2] - pts[0][2])
            print("  最长轨迹 tid=%d  观测 %d 帧  速度 p50 %.0f px/s (真身 spec 110)"
                  % (top_tid, len(pts), np.median(v)))
            print("  首末位移 %.0f px，覆盖 %.1fs" % (span, len(pts) / 60.0))

    # 可视化：石盘底图 + 过筛候选 + 最长轨迹
    base_img = cv2.cvtColor(frames[-1], cv2.COLOR_GRAY2BGR)
    if peak:
        top_tid = max(peak, key=lambda k2: peak[k2])
        prev = None
        for k, tid, x, y, v, n in best_tids:
            if tid != top_tid:
                prev = None
                continue
            cur = (int(x), int(y))
            if prev is not None and math.hypot(cur[0] - prev[0], cur[1] - prev[1]) < 60:
                cv2.line(base_img, prev, cur, (0, 255, 0), 2)
            cv2.circle(base_img, cur, 3, (0, 0, 255), -1)
            prev = cur
    cv2.imencode(".png", base_img, [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tofile(a.vis)
    print("\n可视化 -> %s" % a.vis)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="logs/rec_devtest/frames.avi")
    ap.add_argument("--ts", default="logs/rec_devtest/ts.csv")
    ap.add_argument("--cache", default="logs/rec_devtest/seg_gray.npy")
    ap.add_argument("--arena", default="308,116,750,500", help="x,y,w,h（客户区内）")
    ap.add_argument("--seg", default="3066,4139", help="追踪段绝对帧号 lo,hi")
    ap.add_argument("--period", type=int, default=376, help="整周期帧数（6.266s@60）")
    ap.add_argument("--thr", type=float, default=45.0, help="残差阈值")
    ap.add_argument("--area-min", type=float, default=2000.0)
    ap.add_argument("--area-max", type=float, default=20000.0)
    ap.add_argument("--circ", type=float, default=0.45, help="圆度下限 4piA/P^2")
    ap.add_argument("--resp-min", type=float, default=0.5, help="相位相关可信下限")
    ap.add_argument("--gate", type=float, default=8.0,
                    help="指派门限 px（真身 1.83px/帧，GATE_MIN=30 太宽）")
    ap.add_argument("--no-stab", action="store_true", help="对照：不启用背景补偿")
    ap.add_argument("--vis", default="logs/select_vis.png")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    a.arena = tuple(int(v) for v in a.arena.split(","))
    a.seg = tuple(int(v) for v in a.seg.split(","))
    if a.out:
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run(a)
        txt = buf.getvalue()
        print(txt)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(txt)
        return rc
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
