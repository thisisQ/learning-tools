# -*- coding: utf-8 -*-
"""[01] Top-3 → [02b] → [03] → [04] 串联离线验证：挑不挑得对。

要回答的唯一问题
----------------
`probe_disc_match` 已经证明 [01] 把真身塞进了候选池（top-3 命中 75.3%，
最近峰 p50=21px / p90=34px，top-1 只有 35%）。现在决定路线生死的是：
**把 3 个候选喂给 [03] 判真 + [04] 波束，最终锁住的是真身还是背景红区。**

零改动复用 `core/lie/` 现役模块，一行逻辑都不重写。前端（残差 / 掩膜 / Top-K）
直接从 `probe_disc_match` import，保证喂进去的候选和上一轮**完全同源**——
换一份实现就变成"新前端测旧结论"，没有意义。

两个关键衔接点（本探针专门测）
------------------------------
1. **丢帧容忍**：`MISS_MAX=2` 在 60fps 只有 33ms，而 top-3 每 4 帧就漏 1 次真身，
   连续 3 帧没进池整条轨会被删。默认值大概率断链。
2. **指派门限**：最近峰 p90=34px，`gate=max(GATE_MIN=30, GATE_V*dt)` 在 dt=1/60 时
   就是 30px，刚好压 p90 下面。抖动稍大就断。

所以探针一次解码、多套参数并行跑（`--sweep`），把这两条一次测清。

三条防自嗨
----------
A. **跳过盲区**：只用 `t-P` 已落进追踪段的帧（`i >= lo_seg+P`）。前 376 帧的
   `t-P` 在倒计时/白光盘阶段，相减出的残差是假的，喂进去只会污染统计。
B. **不用真值起轨**：`seed` 默认 None。用真值当 seed 等于把答案告诉 [03]，
   这条只作 `--seed-oracle` 上限参考，**不进过关判据**。
C. **必须报"锁错"而不是只报平均误差**：锁在背景红区上、误差 300px 的帧会被
   平均误差摊薄成"还行"。单独统计 `err > 80px 且 mode != LOST` 的比例。

判据（用户已定）
----------------
`hit_40 >= 70%` 且 `err_p50 <= 25px` → 路线成立，进 [01] 性能 A/B。

用法
----
    python tools/lie/probe_top3_track.py --dir logs/rec_success
    python tools/lie/probe_top3_track.py --dir logs/rec_success --sweep
    python tools/lie/probe_top3_track.py --selftest
"""

from __future__ import annotations

import argparse
import collections
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

from core.lie import tracker as TRK
from core.lie.beam import BeamFilter
from core.lie.schema import Cand
from core.lie.stabilizer import Stabilizer
from core.lie.tracker import DiscTracker2, pick_best
from tools.lie.judge_true_resid import auto_seg, find_crosshair, load_cursor, load_ts
from tools.lie.probe_disc_match import (extract_topk_peaks, green_mask,
                                        masked_disc_response)

def dist2(p, q) -> float:
    return float(math.hypot(p[0] - q[0], p[1] - q[1]))


# 判据
PASS_HIT = 70.0
PASS_P50 = 25.0
WRONG_PX = 80.0          # 锁到这个距离之外还报 LOCK/COAST = 锁错


# ---------------------------------------------------------------- 参数组合
class _Chain:
    """一套 (gate, miss_max, seed) 参数 + 它自己的 [03]/[04] 状态与统计。"""

    def __init__(self, name: str, gate: float, miss_max: int,
                 seed=None) -> None:
        self.name = name
        self.gate = gate
        self.miss_max = miss_max
        self.tracker = DiscTracker2(gate=gate, seed=seed)
        self.beam = BeamFilter()
        self.modes = collections.Counter()
        # 波束最终输出
        self.errs = []
        self.hit = 0
        self.n_gt = 0
        self.wrong = 0
        # [03] pick_best 单独口径（隔离 [03] 与 [04] 的贡献）
        self.pick_errs = []
        self.pick_hit = 0
        self.pick_none = 0
        # 首锁质量：COAST 之前锁的第一个点，错一次后面全错
        self.first_err = None
        self.ntrack_p50 = []

    def step(self, t: float, arena, cands, stab, truth):
        old = TRK.MISS_MAX
        TRK.MISS_MAX = self.miss_max
        try:
            tracks = self.tracker.update(t, arena, cands, stab)
        finally:
            TRK.MISS_MAX = old
        best = pick_best(tracks)
        self.ntrack_p50.append(len(tracks))

        if truth is not None:
            if best is not None:
                sx, sy = stab.to_screen(best.qx, best.qy)
                e = math.hypot(sx - truth[0], sy - truth[1])
                self.pick_errs.append(e)
                if e <= 40.0:
                    self.pick_hit += 1
            else:
                self.pick_none += 1

        lock = self.beam.update(t, best, stab)
        self.modes[lock.mode] += 1
        if truth is not None and lock.mode != "LOST":
            e = math.hypot(lock.x - truth[0], lock.y - truth[1])
            self.errs.append(e)
            self.n_gt += 1
            if e <= 40.0:
                self.hit += 1
            if e > WRONG_PX:
                self.wrong += 1
            if self.first_err is None:
                self.first_err = e
        return lock

    def summary(self) -> dict:
        errs = np.array(self.errs) if self.errs else np.array([999.0])
        pe = np.array(self.pick_errs) if self.pick_errs else np.array([999.0])
        return {
            "name": self.name,
            "modes": dict(self.modes),
            "hit": 100.0 * self.hit / max(1, self.n_gt),
            "wrong": 100.0 * self.wrong / max(1, self.n_gt),
            "p50": float(np.median(errs)),
            "p90": float(np.percentile(errs, 90)),
            "pick_hit": 100.0 * self.pick_hit / max(1, len(self.pick_errs)),
            "pick_p50": float(np.median(pe)),
            "pick_none": self.pick_none,
            "first": self.first_err,
            "ntrack": int(np.median(self.ntrack_p50)) if self.ntrack_p50 else 0,
            "n_gt": self.n_gt,
        }


def build_chains(sweep: bool, seed=None):
    if not sweep:
        return [_Chain("默认 gate=30 miss=2", 30.0, 2, seed)]
    out = [
        _Chain("gate30 miss2  (现役)", 30.0, 2, seed),
        _Chain("gate30 miss6", 30.0, 6, seed),
        _Chain("gate30 miss10", 30.0, 10, seed),
        _Chain("gate45 miss6", 45.0, 6, seed),
        _Chain("gate45 miss10", 45.0, 10, seed),
    ]
    return out


# ---------------------------------------------------------------- selftest
class _IdentStab:
    """恒等坐标（不跑 phaseCorrelate），selftest 用。"""

    ox = oy = 0.0

    def step(self, arena_bgr):
        return 0.0, 0.0, True

    def to_disc(self, sx, sy):
        return sx, sy

    def to_screen(self, qx, qy):
        return qx, qy


def selftest() -> int:
    """合成候选流：验证接线与"真的在用速度判真"，不是空跑。"""
    ok_all = True
    rng = np.random.default_rng(7)
    dt = 1.0 / 60.0
    zeros = np.zeros((8, 8, 3), np.uint8)

    def run(truth_v, decoy_v, n=150):
        ch = _Chain("t", 30.0, 2)
        stab = _IdentStab()
        tp = np.array([200.0, 250.0])
        dp = np.array([520.0, 250.0])
        ang = math.radians(20.0)
        # 抖动必须小：3px/帧 在 60fps 下 = 254px/s，会把 s_spd 直接灌满，
        # 那时候测的不是接线而是"抖动惩罚"（真机数据里这条要单独看）。
        J = 0.6
        for k in range(n):
            t = k * dt
            if k:
                tp = tp + np.array([math.cos(ang), math.sin(ang)]) * truth_v * dt
                dp = dp + np.array([0.0, 1.0]) * decoy_v * dt
            truth = (float(tp[0]), float(tp[1]))
            cands = [
                Cand(float(tp[0] + rng.normal(0, J)), float(tp[1] + rng.normal(0, J)),
                     110.0, 110.0, 1.0),
                Cand(float(dp[0] + rng.normal(0, J)), float(dp[1] + rng.normal(0, J)),
                     110.0, 110.0, 0.9),
                # 第二个背景候选也必须是**准静态**的：真实残差峰是背景红区的稳定响应，
                # 不是每帧乱跳的点。用随机点会造出"候选被劫持→速度爆炸→预测漂走→
                # 继续被劫持"的死亡螺旋，测出来的是合成假象，不是接线对不对。
                Cand(322.0 + rng.normal(0, J), 132.0 + rng.normal(0, J),
                     110.0, 110.0, 0.5),
            ]
            if k % 4 == 3:            # 25% 帧漏掉真身（真实 top-3 命中率 75.3%）
                cands = [cands[1], cands[2]]
            ch.step(t, zeros, cands, stab, truth)
        s = ch.summary()
        return s

    # ① 真身 110px/s、诱饵静止 → 必须锁真身
    #    pick_hit 的天花板是 75%（25% 的帧真身根本不在候选里，pick_best 只能挑诱饵），
    #    所以这条按 70% 判，只看"有没有在挑真身"。
    s = run(110.0, 0.0)
    c1 = s["pick_hit"] >= 70.0 and s["hit"] >= 70.0
    print("[1] 真身110/诱饵静   pick_hit %.1f%% 锁hit %.1f%% err p50 %.1fpx  → %s"
          % (s["pick_hit"], s["hit"], s["p50"], "OK" if c1 else "FAIL"))
    ok_all &= c1

    # ② 真身静止、诱饵 150px/s → 必须锁到诱饵（证明速度项真的在起作用）
    s = run(0.0, 150.0)
    c2 = s["hit"] <= 30.0
    print("[2] 真身静/诱饵150   锁hit %.1f%%（期望低，说明速度项生效）    → %s"
          % (s["hit"], "OK" if c2 else "FAIL"))

    # ③ 两个都静止 → 分不开，只要求不崩
    s = run(0.0, 0.0)
    c3 = s["n_gt"] > 0
    print("[3] 双静止不崩       n_gt %d 锁hit %.1f%%                       → %s"
          % (s["n_gt"], s["hit"], "OK" if c3 else "FAIL"))
    ok_all &= c3
    ok_all &= c2

    # ④ MISS_MAX 热改是否真的生效（不改就白测）
    ch4 = _Chain("t", 30.0, 8)
    zeros4 = np.zeros((8, 8, 3), np.uint8)
    ch4.step(0.0, zeros4, [Cand(100.0, 100.0, 110.0, 110.0, 1.0)], _IdentStab(), None)
    for k in range(1, 7):
        ch4.step(k * dt, zeros4, [], _IdentStab(), None)
    n8 = len(ch4.tracker.tracks)
    c4 = n8 == 1
    print("[4] MISS_MAX 热改     空跑 8 帧后仍存活 %d 条（期望 1）          → %s"
          % (n8, "OK" if c4 else "FAIL"))
    ok_all &= c4

    print("\nselftest %s" % ("全过" if ok_all else "有 FAIL"))
    return 0 if ok_all else 1


# ---------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="")
    ap.add_argument("--src", default="")
    ap.add_argument("--ts", default="")
    ap.add_argument("--cursor", default="")
    ap.add_argument("--arena", default="0,0,0,0",
                    help="石盘在**录制帧内**的 x,y,w,h；全 0 = 整帧就是石盘")
    ap.add_argument("--seg", default="", help="追踪段绝对帧号 lo,hi；空 = 自动")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--ksize", type=int, default=111)
    ap.add_argument("--nms", type=int, default=60)
    ap.add_argument("--topk", type=int, default=3)
    ap.add_argument("--min-valid", type=float, default=0.35)
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--dilate", type=int, default=20)
    ap.add_argument("--sweep", action="store_true", help="跑 5 组参数对照")
    ap.add_argument("--seed-oracle", action="store_true",
                    help="用真值起轨（上限参考，不进判据）")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--vis", default="logs/top3_track_vis.png")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
        a.ts = a.ts or os.path.join(a.dir, "ts.csv")
        a.cursor = a.cursor or os.path.join(a.dir, "cursor.csv")
    if not a.src:
        print("要给 --dir 或 --src")
        return 1

    ax, ay, aw, ah = (int(v) for v in a.arena.split(","))
    cap_t = cv2.VideoCapture(a.src)
    if not cap_t.isOpened():
        print("打不开 %s" % a.src)
        return 1
    fw = int(cap_t.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap_t.get(cv2.CAP_PROP_FRAME_HEIGHT))
    nf = int(cap_t.get(cv2.CAP_PROP_FRAME_COUNT))
    cap_t.release()
    if aw <= 0 or ah <= 0:
        ax = ay = 0
        aw, ah = fw, fh
    print("录像 %dx%d %d 帧  石盘 (%d,%d,%d,%d)" % (fw, fh, nf, ax, ay, aw, ah))

    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
    else:
        auto = auto_seg(a.src, ax, ay, aw, ah)
        if auto is None:
            print("自动找不到追踪段，请用 --seg lo,hi")
            return 1
        lo_seg, hi_seg = auto
    print("追踪段 %d..%d  %.2fs" % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0))

    P = a.period
    lo = max(0, lo_seg - P)
    t_first = lo_seg + P          # 盲区护栏：t-P 必须已在追踪段内

    ts = None
    if a.ts and os.path.exists(a.ts):
        ts = load_ts(a.ts)
        if len(ts) < hi_seg + 2:
            ts = None
    def tt(i):
        return float(ts[i]) - float(ts[lo]) if ts is not None else (i - lo) / 60.0

    curb = load_cursor(a.cursor)
    chains = build_chains(a.sweep)
    stab = Stabilizer()

    cap = cv2.VideoCapture(a.src)
    i = 0
    while i < lo:
        if not cap.grab():
            break
        i += 1

    buf = collections.deque(maxlen=P + 1)
    why = {}
    t_cost = []
    recs = []
    rec_pk = []
    vis = []
    n_blind = n_lowresp = n_green = n_nogt = 0
    step_mag = []
    prev_disc = []          # 上一帧候选的石盘坐标 [(qx,qy,near)]
    spd_near, spd_far = [], []
    seeded = False

    for i in range(lo, hi_seg + 1):
        ok, f = cap.read()
        if not ok:
            break
        sub = f[ay:ay + ah, ax:ax + aw]
        gr = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        buf.append((i, sub, gr))

        ox, oy, sok = stab.step(sub)
        if sok:
            step_mag.append(math.hypot(ox - getattr(stab, "_px", 0.0),
                                       oy - getattr(stab, "_py", 0.0)))
        stab._px, stab._py = ox, oy

        if i < t_first or len(buf) < P + 1:
            if lo_seg <= i < t_first:
                n_blind += 1
            continue
        if a.max_frames and len(recs) >= a.max_frames:
            break

        t0 = time.perf_counter()
        _, prev_bgr, prev_gr = buf[0]
        t = tt(i)

        pos, reason = find_crosshair(sub)
        why[reason] = why.get(reason, 0) + 1
        if pos is not None:
            truth = (float(pos[0]), float(pos[1]))
        else:
            c = curb.get(i)
            if c is None:
                n_nogt += 1
                continue
            truth = (c[0] - ax, c[1] - ay)

        (dx, dy), resp_pc = cv2.phaseCorrelate(np.float32(gr), np.float32(prev_gr))
        if resp_pc < a.resp_min:
            n_lowresp += 1
            continue

        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        al = cv2.warpAffine(prev_bgr, M, (aw, ah), flags=cv2.INTER_LINEAR)
        ones = np.full((ah, aw), 255, np.uint8)
        vmask = cv2.warpAffine(ones, M, (aw, ah), flags=cv2.INTER_LINEAR) > 250

        bad_c = green_mask(sub, a.dilate)
        bad_p = cv2.warpAffine(green_mask(prev_bgr, a.dilate).astype(np.uint8) * 255,
                               M, (aw, ah), flags=cv2.INTER_NEAREST) > 127
        bad = bad_c | bad_p
        if bad.mean() > 0.5:
            n_green += 1
            continue

        resp = masked_disc_response(sub, al, a.ksize, a.min_valid,
                                    extra_valid=vmask, bad_mask=bad)
        peaks = extract_topk_peaks(resp, max(a.topk, 6), a.nms)
        t_cost.append(time.perf_counter() - t0)

        # ---- 候选在石盘坐标里的净速度：判 [03] 的地基到底成不成立
        cur_disc = []
        for px, py, _sc in peaks:
            qx, qy = stab.to_disc(float(px), float(py))
            d_truth = math.hypot(px - truth[0], py - truth[1])
            near = d_truth <= 40.0
            cur_disc.append((qx, qy, near))
        if prev_disc:
            dtp = max(1e-4, t - recs[-1][0]) if recs else 1.0 / 60.0
            for qx, qy, near in cur_disc:
                ds = [math.hypot(qx - a2, qy - b2) for a2, b2, _ in prev_disc]
                j = int(np.argmin(ds))
                if ds[j] <= 30.0:                 # 只认同一条候选的延续
                    spd = ds[j] / dtp
                    (spd_near if near else spd_far).append(spd)
        prev_disc = cur_disc

        rec_pk.append([(float(px), float(py)) for px, py, _ in peaks[:a.topk]])
        cands = [Cand(cx=float(px), cy=float(py), w=110.0, h=110.0, conf=float(sc))
                 for px, py, sc in peaks[:a.topk]]

        # --seed-oracle：把首帧真值当 seed 喂进去（只作上限参考，不进判据）。
        # 必须在第一帧 update **之前**设，tracker 才会建确定性轨。
        if a.seed_oracle and not seeded:
            for ch in chains:
                ch.tracker.set_seed(truth)
            seeded = True

        locks = {}
        for ch in chains:
            locks[ch.name] = ch.step(t, sub, cands, stab, truth)

        if len(recs) % 120 == 0 and len(vis) < 6:
            vis.append((i, truth, list(peaks[:a.topk]), sub.copy(),
                        locks[chains[0].name], np.clip(resp * 3.0, 0, 255).astype(np.uint8)))

        recs.append((t, truth, len(peaks), any(
            math.hypot(p[0] - truth[0], p[1] - truth[1]) <= 40.0
            for p in peaks[:a.topk]),
            any(math.hypot(p[0] - truth[0], p[1] - truth[1]) <= 40.0
                for p in peaks)))
    cap.release()

    n = len(recs)
    print("\n=== 覆盖 ===")
    print("  真值拒因 %s" % why)
    print("  有效帧 %d   盲区 %d   低响 %d   大片绿 %d   无真值 %d"
          % (n, n_blind, n_lowresp, n_green, n_nogt))
    if n == 0:
        print("  没有可用帧")
        return 1
    ceil = 100.0 * sum(1 for r in recs if r[3]) / n
    ceil6 = 100.0 * sum(1 for r in recs if r[4]) / n
    print("  候选池天花板 top-%d %.1f%% / top-6 %.1f%%  （有峰落在真值 40px 内）"
          % (a.topk, ceil, ceil6))
    print("  单帧耗时 p50 %.1fms p90 %.1fms"
          % (1000 * float(np.median(t_cost)), 1000 * float(np.percentile(t_cost, 90))))
    if step_mag:
        sm = np.array(step_mag)
        print("  [02b] 相邻帧背景位移 p50 %.2fpx 累计 |o| %.0fpx（%.0fs）"
              % (float(np.median(sm)), math.hypot(stab.ox, stab.oy), tt(hi_seg)))

    # ---- 候选独立性：top-k 之间到底隔多远（NMS 半径 60px vs 亮块直径 150px）
    print("\n=== 候选独立性（top-k 两两间距）===")
    gaps = []
    for r in rec_pk:
        if len(r) >= 2:
            gaps.append(dist2(r[0], r[1]))
    if gaps:
        g = np.array(gaps)
        print("  峰1-峰2 间距 p10 %.0f  p50 %.0f  p90 %.0f px   <=%.0fpx 占 %.0f%%"
              % (np.percentile(g, 10), np.median(g), np.percentile(g, 90),
                 a.nms + 20, 100.0 * (g <= a.nms + 20).mean()))
        print("  → 间距贴着 NMS(%dpx) 说明它们是**同一团亮块**的重复采样，"
              "不是 %d 个独立假设" % (a.nms, a.topk))

    # ---- [03] 地基体检：真身 vs 背景候选的石盘净速度
    print("\n=== [03] 地基：候选在石盘坐标里的净速度 ===")
    for tag, arr in (("真值附近 ≤40px", spd_near), ("背景候选 >40px", spd_far)):
        if arr:
            v = np.array(arr)
            print("  %-14s n=%5d  p10 %5.0f  p50 %5.0f  p90 %5.0f px/s  >TRUE_SPEED(80) %.0f%%"
                  % (tag, len(v), np.percentile(v, 10), np.median(v),
                     np.percentile(v, 90), 100.0 * (v > 80.0).mean()))
        else:
            print("  %-14s 无样本" % tag)

    # ---- 各参数组合结果
    print("\n=== 串联结果（波束最终输出 vs 绿准心真值）===")
    rows = [ch.summary() for ch in chains]
    print("  %-22s %6s %6s %6s %7s %7s %6s %5s  %s"
          % ("参数", "LOCK%", "COAST%", "LOST%", "hit40", "锁错", "p50", "p90", "首锁px"))
    for s in rows:
        tot = max(1, sum(s["modes"].values()))
        print("  %-22s %6.1f %6.1f %6.1f %6.1f%% %6.1f%% %6.1f %5.1f  %s"
              % (s["name"],
                 100.0 * s["modes"].get("LOCK", 0) / tot,
                 100.0 * s["modes"].get("COAST", 0) / tot,
                 100.0 * s["modes"].get("LOST", 0) / tot,
                 s["hit"], s["wrong"], s["p50"], s["p90"],
                 "-" if s["first"] is None else "%.0f" % s["first"]))
    print("\n  [03] 单独口径（不含 [04] 的 COAST 兜底；None = 本帧无可用轨）")
    print("  %-22s %8s %8s %8s %6s" % ("参数", "pick命中", "pick误差", "无轨帧", "轨数"))
    for s in rows:
        print("  %-22s %7.1f%% %7.1fpx %8d %6d"
              % (s["name"], s["pick_hit"], s["pick_p50"], s["pick_none"], s["ntrack"]))

    # ---- 判决
    best = max(rows, key=lambda s: (s["hit"], -s["p50"]))
    print("\n=== 判决 ===")
    pass_ok = best["hit"] >= PASS_HIT and best["p50"] <= PASS_P50
    print("  最好一组：%s" % best["name"])
    print("    hit40 %.1f%% (≥%.0f%%)   err p50 %.1fpx (≤%.0fpx)   锁错 %.1f%%"
          % (best["hit"], PASS_HIT, best["p50"], PASS_P50, best["wrong"]))
    if pass_ok:
        print("  → 路线成立：Top-3 喂 [03]+[04] 能锁住真身，可以进 [01] 性能 A/B。")
    else:
        gap_c = best["hit"] - ceil
        print("  → 未过关。候选池天花板 %.1f%% vs 实得 %.1f%%（差 %.1fpt）" % (ceil, best["hit"], gap_c))
        if best["pick_hit"] < best["hit"] - 10.0:
            print("    主因在 [03] 挑错（pick 命中 %.1f%% 低于波束 %.1f%%）"
                  % (best["pick_hit"], best["hit"]))
        if best["wrong"] > 30.0:
            print("    [03] 大量锁到背景候选（锁错 %.1f%%）→ 石盘坐标没能把诱饵冻结"
                  "（看上面净速度体检：背景 >80px/s 占比）" % best["wrong"])
        elif best["p50"] > PASS_P50:
            print("    误差偏大但没到锁错，多半是 [01] 定位精度 + [04] 惯性滞后叠加")
        if best["modes"].get("LOST", 0) > 0.2 * max(1, sum(best["modes"].values())):
            print("    LOST 占比偏高 → 断链，重点放宽 miss_max / gate")

    # ---- 样张
    if vis:
        os.makedirs(os.path.dirname(a.vis) or ".", exist_ok=True)
        tiles = []
        for idx, truth, peaks, bgr, lock, ru8 in vis:
            heat = cv2.applyColorMap(ru8, cv2.COLORMAP_JET)
            cv2.drawMarker(heat, (int(truth[0]), int(truth[1])),
                           (0, 255, 0), cv2.MARKER_CROSS, 18, 2)
            for r_i, (px, py, _) in enumerate(peaks):
                cv2.circle(heat, (px, py), 40 if r_i == 0 else 26,
                           (0, 0, 255) if r_i == 0 else (255, 0, 255), 2)
            ok_lock = lock.mode != "LOST"
            e = math.hypot(lock.x - truth[0], lock.y - truth[1]) if ok_lock else 999
            col = (255, 255, 0) if e <= 40 else (0, 0, 255) if e > 80 else (0, 165, 255)
            if ok_lock:
                cv2.drawMarker(heat, (int(lock.x), int(lock.y)), col,
                               cv2.MARKER_TILTED_CROSS, 22, 2)
            cv2.putText(heat, "#%d %s err=%.0f" % (idx, lock.mode, min(e, 999)),
                        (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            tiles.append(np.hstack([bgr, heat]))
        cv2.imencode(".png", np.vstack(tiles),
                     [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tofile(a.vis)
        print("\n样张 -> %s  左=原图 右=响应图（绿十字=真值，红圈=top-1，"
              "紫圈=top-2/3，黄叉=锁定且准，橙叉=偏，红叉=锁错）" % a.vis)
    return 0 if pass_ok else 2


if __name__ == "__main__":
    sys.exit(main())
