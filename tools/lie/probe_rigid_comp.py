# -*- coding: utf-8 -*-
"""[02b] 升级判决实验：背景到底是「平移」还是「刚体旋转」。

为什么非要做这一步
------------------
上一轮（probe_top3_track）把 [01] Top-3 喂进 [02b]→[03]→[04]，结果是：
`[03]` pick_best 命中 36.5%（随机 33.3%），最终 hit 35.4%、锁错 55.7%，
改 gate/miss 一字节不变。根因量化出来是**速度分布重合**：

    真值附近   p50 151px/s      背景候选   p50 141px/s      （都远高于真身 110）

平移模型下这俩分不开。物理解释只有两个，必须分开：
  (a) **模型错**：背景在以 ω≈1.0rad/s 旋转，平移每帧漏 `r·Δθ`
      ≈ 200px/s@r=200 —— 那 141 是模型误差，不是诱饵真的在跑；
  (b) **抖动主导**：峰位本身每帧抖 ~1.7px（=102px/s），两个分布都是噪声。
(b) 成立的话「靠运动判真」整条线判死；(a) 成立则换刚体模型就能拉开。

本探针同时给两条判据把 (a)/(b) 拆开：
  1. 估出的相邻帧旋转角 `|d_deg|` 是否稳在 `ω/60 ≈ 0.96°`，`scale` 是否贴 1.0
     —— 这一条**不依赖任何判据**，独立验证"背景在转"；
  2. 残差速度分布 + **0.2s 窗口的残差矢量合成速度**：
     抖动是不相干的，12 帧矢量相加会互相抵消（合成速度 ≈ σ/√n/dt ≈ 30px/s）；
     真运动是相干的，合成速度还是 110px/s。所以合成速度才是真正能用的判据。

坐标与方向的坑（用户点出来的，必须照做）
------------------------------------------
* `estimateAffinePartial2D(a=prev, b=curr)` 给的是 **prev → curr**。所以
  `Δp = p_curr − M·p_prev` 才是"扣掉背景运动后的残差"。写成 `M_acc·p_curr`
  等于顺着旋转再转一次（速度变 2ω），符号就反了。
* 不累乘 `M_acc`：相邻帧只转 ~1°，累乘只会引入 690° 的漂移误差。
* `scale` 必须卡 0.98~1.02：石盘是纯刚体，RANSAC 角点少时会拟合出缩放假解。
* 绿准心必须挖掉再提角点，否则光流跟着鼠标走（和残差那条坑同源）。

判据（跑完看这三行）
--------------------
* `|d_deg|` p50 ∈ [0.8, 1.2] 且 `scale` p50 ∈ [0.995, 1.005] → 实锤旋转场；
* 背景候选残差 p50 掉到 ≤50px/s（对比平移模型的 141）→ 刚体模型成立；
* 窗口合成速度：真值 ≥90px/s 且 背景 ≤40px/s → 判据可用，去改 [02b]/[03]。

用法
----
    python tools/lie/probe_rigid_comp.py --dir logs/rec_success
    python tools/lie/probe_rigid_comp.py --dir logs/rec_success --seg 1920,3004
    python tools/lie/probe_rigid_comp.py --selftest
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

from tools.lie.judge_true_resid import auto_seg, find_crosshair, load_cursor, load_ts
from tools.lie.probe_disc_match import (extract_topk_peaks, green_mask,
                                        masked_disc_response)

NEAR_PX = 40.0       # 离真值多近算"真身候选"
CHAIN_GATE = 26.0    # 帧间候选续链的最大位移（刚体补偿后应远小于此）
WIN = 12             # 矢量合成窗口帧数（12 帧 @60fps = 0.2s）


# ---------------------------------------------------------------- 刚体估计
def rigid_estimate(prev_bgr, curr_bgr, cross_xy=None, mask_r=26):
    """[02b] 相邻帧刚体估计 (prev -> curr)。

    返回 (M_2x3 | None, inlier_ratio, d_deg, scale)。
    """
    pg = cv2.cvtColor(prev_bgr, cv2.COLOR_BGR2GRAY)
    cg = cv2.cvtColor(curr_bgr, cv2.COLOR_BGR2GRAY)
    m = np.full(pg.shape, 255, np.uint8)
    if cross_xy is not None:          # 准心不随背景转，挖掉再提角点
        cv2.circle(m, (int(cross_xy[0]), int(cross_xy[1])), mask_r, 0, -1)
    p0 = cv2.goodFeaturesToTrack(pg, 220, 0.01, 12, mask=m)
    if p0 is None or len(p0) < 20:
        return None, 0.0, 0.0, 1.0
    p1, st, _ = cv2.calcOpticalFlowPyrLK(
        pg, cg, p0, None, winSize=(21, 21), maxLevel=3,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    good = st.reshape(-1) == 1
    a = p0.reshape(-1, 2)[good]
    b = p1.reshape(-1, 2)[good]
    if len(a) < 12:
        return None, 0.0, 0.0, 1.0
    M, inl = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC,
                                         ransacReprojThreshold=1.5)
    if M is None:
        return None, 0.0, 0.0, 1.0
    scale = math.hypot(float(M[0, 0]), float(M[1, 0]))
    d_deg = math.degrees(math.atan2(float(M[1, 0]), float(M[0, 0])))
    inl_ratio = float(inl.mean()) if inl is not None else 0.0
    if not (0.98 <= scale <= 1.02) or inl_ratio < 0.35:
        return None, inl_ratio, d_deg, scale
    return M, inl_ratio, d_deg, scale


def apply_M(M, p):
    return (float(M[0, 0]) * p[0] + float(M[0, 1]) * p[1] + float(M[0, 2]),
            float(M[1, 0]) * p[0] + float(M[1, 1]) * p[1] + float(M[1, 2]))


# ---------------------------------------------------------------- 场漂移
class RespFieldDrift:
    """估计 resp 热点场自身的全局平移 (prev -> curr)。

    两个处理：
    1. **裁掉 60px 边框**：`den < min_valid_ratio` 的位置 resp 是 0.0，整图减均值
       会在内部留一圈锐利的静止负台阶，把相关峰往 (0,0) 拉。实测口径：本探针的
       合成数据上没复现出失效（不裁边也读回 7/3），但裁边零成本，照裁。
    2. **减均值 + 汉宁窗**：resp 有大的 DC 分量，不加窗的话裁切边沿的周期延拓
       会把相关峰拉偏。
    """

    def __init__(self, border: int = 60, min_fresp: float = 0.20) -> None:
        self.border = border
        self.min_fresp = min_fresp
        self._prev: np.ndarray | None = None
        self._hann: np.ndarray | None = None

    def reset(self) -> None:
        self._prev = None

    def step(self, resp: np.ndarray, dt: float):
        """-> (fx, fy, fresp, field_v, ok)。(fx,fy) 是 prev -> curr 的场位移。"""
        b = self.border
        roi = resp[b:resp.shape[0] - b, b:resp.shape[1] - b].astype(np.float32)
        cur = roi - float(roi.mean())
        if self._hann is None or self._hann.shape != cur.shape:
            self._hann = cv2.createHanningWindow((cur.shape[1], cur.shape[0]),
                                                 cv2.CV_32F)
        cur = cur * self._hann
        if self._prev is None:
            self._prev = cur
            return 0.0, 0.0, 0.0, 0.0, False
        (fx, fy), fresp = cv2.phaseCorrelate(self._prev, cur)
        self._prev = cur
        ok = fresp >= self.min_fresp and dt > 1e-6
        field_v = math.hypot(fx, fy) / dt if ok else 0.0
        return float(fx), float(fy), float(fresp), float(field_v), ok


# ---------------------------------------------------------------- 残差统计
class _ResidStat:
    """按"预测位置最近邻"配对，出单帧残差速度 + 0.2s 窗口矢量合成速度。

    `pred` 是对**上一帧候选**做出的预测（刚体 M 或场漂移各一套），
    这样同一份 peaks 能分别用两种运动模型量，结果可直接对照。
    """

    def __init__(self, win: int = WIN, gate: float = CHAIN_GATE) -> None:
        self.win = win
        self.gate = gate
        self.chains = []
        self.single = {"near": [], "far": []}
        self.window = {"near": [], "far": []}

    def feed(self, peaks, pred, truth, dt) -> None:
        if not pred or dt <= 1e-6:
            return
        for px, py, _sc in peaks:
            ds = [math.hypot(px - qx, py - qy) for qx, qy in pred]
            j = int(np.argmin(ds))
            if ds[j] > self.gate:
                continue
            v = (px - pred[j][0], py - pred[j][1])
            near = math.hypot(px - truth[0], py - truth[1]) <= NEAR_PX
            k = "near" if near else "far"
            self.single[k].append(math.hypot(v[0], v[1]) / dt)

            hit = None
            for ch in self.chains:
                if math.hypot(px - ch["last"][0], py - ch["last"][1]) <= self.gate:
                    hit = ch
                    break
            if hit is None:
                hit = {"last": (px, py),
                       "vecs": collections.deque(maxlen=self.win)}
                self.chains.append(hit)
            hit["last"] = (px, py)
            hit["vecs"].append(v)
            if len(hit["vecs"]) == self.win:
                vx = sum(a for a, _ in hit["vecs"]) / (self.win * dt)
                vy = sum(b for _, b in hit["vecs"]) / (self.win * dt)
                self.window[k].append(math.hypot(vx, vy))

        if len(self.chains) > 40:
            self.chains = [c for c in self.chains if len(c["vecs"]) >= self.win // 2][-30:]


def _stat_line(arr) -> str:
    if not arr:
        return "无样本"
    v = np.array(arr)
    return ("n=%5d  p10 %5.0f  p50 %5.0f  p90 %5.0f px/s"
            % (len(v), np.percentile(v, 10), np.median(v), np.percentile(v, 90)))



# ---------------------------------------------------------------- selftest
def _rigid_warp(img, deg, tx=0.0, ty=0.0):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), deg, 1.0)
    M[0, 2] += tx
    M[1, 2] += ty
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR)


def selftest() -> int:
    """合成一张纯旋转背景，看 rigid_estimate 能不能把角度/尺度读回来。"""
    ok_all = True
    rng = np.random.default_rng(3)
    base = rng.integers(60, 200, (240, 320), dtype=np.uint8)
    base = cv2.GaussianBlur(base, (5, 5), 0)
    base = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)

    # ① 纯旋转 0.96° → 必须读回 ~0.96°，scale ~1.0
    cur = _rigid_warp(base, 0.96)
    M, inl, d, sc = rigid_estimate(base, cur)
    c1 = M is not None and abs(abs(d) - 0.96) < 0.22 and abs(sc - 1.0) < 0.006
    print("[1] 纯旋转0.96°   d=%.2f° scale=%.3f inl=%.2f  → %s"
          % (d, sc, inl, "OK" if c1 else "FAIL"))
    ok_all &= c1

    # ② 反方向 -0.96° → 符号必须反过来（M 方向写反就会一模一样）
    cur2 = _rigid_warp(base, -0.96)
    M2, _, d2, _ = rigid_estimate(base, cur2)
    c2 = M2 is not None and d2 * d < 0
    print("[2] 反方向-0.96°  d=%.2f°（与 [1] 反号）              → %s"
          % (d2, "OK" if c2 else "FAIL"))
    ok_all &= c2

    # ③ 残差速度：钉在背景上的"诱饵"残差必须≈0，自己走 110px/s 的"真身"必须留着
    #    注意：刚体补偿后"静止"指的是**世界系里不动**（跟着背景转），不是屏幕上不动。
    M, _, _, _ = rigid_estimate(base, cur)
    dt = 1.0 / 60.0
    decoy_prev = (100.0, 120.0)
    decoy_curr = apply_M(M, decoy_prev)                      # 跟着背景刚体走
    true_prev = (150.0, 120.0)
    tx, ty = apply_M(M, true_prev)
    true_curr = (tx + 110.0 * dt, ty)                        # 刚体 + 自己 110px/s
    def rspd(p0, p1):
        q = apply_M(M, p0)
        return math.hypot(p1[0] - q[0], p1[1] - q[1]) / dt
    s_still, s_mot = rspd(decoy_prev, decoy_curr), rspd(true_prev, true_curr)
    c3 = s_still < 8.0 and 100.0 <= s_mot <= 120.0
    print("[3] 残差速度       诱饵 %.1fpx/s  真身 %.1fpx/s（期望 ~0 / ~110）→ %s"
          % (s_still, s_mot, "OK" if c3 else "FAIL"))
    ok_all &= c3

    # ④ 尺度异常帧必须被门限挡掉
    bad = cv2.resize(base, None, fx=1.06, fy=1.06)[:240, :320]
    Mb, _, _, scb = rigid_estimate(base, bad)
    c4 = Mb is None
    print("[4] 缩放1.06 假解    返回 %s（期望 None）                  → %s"
          % ("None" if Mb is None else "M(!)", "OK" if c4 else "FAIL"))
    ok_all &= c4

    # ⑤ 场漂移：resp 四周有一圈 0（den<min_valid），必须先裁边才能测出来
    r0 = np.zeros((300, 400), np.float32)
    cv2.circle(r0, (200, 150), 34, 1.0, -1)
    r0 = cv2.GaussianBlur(r0, (31, 31), 0)
    r0[:60, :] = r0[-60:, :] = 0
    r0[:, :60] = r0[:, -60:] = 0
    r1 = np.zeros_like(r0)
    sh = np.float32([[1, 0, 7], [0, 1, 3]])
    r1 = cv2.warpAffine(r0, sh, (400, 300))
    d5 = RespFieldDrift(border=60)
    d5.step(r0, dt)
    fx, fy, fr, fv, ok5 = d5.step(r1, dt)
    c5 = ok5 and abs(fx - 7.0) < 1.5 and abs(fy - 3.0) < 1.5
    print("[5] 场漂移(裁边)     fx=%.1f fy=%.1f fresp=%.2f（期望 7/3）  → %s"
          % (fx, fy, fr, "OK" if c5 else "FAIL"))
    ok_all &= c5

    print("\nselftest %s" % ("全过" if ok_all else "有 FAIL"))
    return 0 if ok_all else 1


# ---------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="")
    ap.add_argument("--src", default="")
    ap.add_argument("--ts", default="")
    ap.add_argument("--cursor", default="")
    ap.add_argument("--arena", default="0,0,0,0")
    ap.add_argument("--seg", default="")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--ksize", type=int, default=111)
    ap.add_argument("--nms", type=int, default=60)
    ap.add_argument("--min-valid", type=float, default=0.35)
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--dilate", type=int, default=20)
    ap.add_argument("--max-frames", type=int, default=0)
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
    cap_t.release()
    if aw <= 0 or ah <= 0:
        ax = ay = 0
        aw, ah = fw, fh
    print("录像 %dx%d  石盘 (%d,%d,%d,%d)" % (fw, fh, ax, ay, aw, ah))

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
    t_first = lo_seg + P

    ts = None
    if a.ts and os.path.exists(a.ts):
        ts = load_ts(a.ts)
        if len(ts) < hi_seg + 2:
            ts = None
    def tt(i):
        return float(ts[i]) - float(ts[lo]) if ts is not None else (i - lo) / 60.0

    curb = load_cursor(a.cursor)
    cap = cv2.VideoCapture(a.src)
    i = 0
    while i < lo:
        if not cap.grab():
            break
        i += 1

    buf = collections.deque(maxlen=P + 1)
    d_degs, scales, inls = [], [], []
    fvs, fresps = [], []
    n_gate = 0
    stat_m = _ResidStat()        # 对照：扣岩石平移（刚体 M）
    stat_f = _ResidStat()        # 实验：扣 resp 热点场自身漂移
    drift = RespFieldDrift(border=max(60, a.ksize // 2 + 5))
    t_cost = []
    why = {}
    prev_pk = []                 # 上一帧候选（盘内坐标）
    prev_idx = None

    for i in range(lo, hi_seg + 1):
        ok, f = cap.read()
        if not ok:
            break
        sub = f[ay:ay + ah, ax:ax + aw]
        gr = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        prev_sub = buf[-1][1] if len(buf) else None
        buf.append((i, sub, gr))
        if i < t_first or len(buf) < P + 1:
            continue
        if a.max_frames and len(rsp_near) + len(rsp_far) >= a.max_frames:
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
                continue
            truth = (c[0] - ax, c[1] - ay)

        # ---- [02b] 刚体：相邻帧 prev -> curr
        M, inl, d_deg, sc = rigid_estimate(prev_sub, sub, cross_xy=truth)
        if M is None:
            n_gate += 1
        else:
            d_degs.append(abs(d_deg))
            scales.append(sc)
            inls.append(inl)

        # ---- [01] 残差峰（t 与 t-P）
        (dx, dy), resp_pc = cv2.phaseCorrelate(np.float32(gr), np.float32(prev_gr))
        if resp_pc < a.resp_min:
            continue
        Mw = np.float32([[1, 0, -dx], [0, 1, -dy]])
        al = cv2.warpAffine(prev_bgr, Mw, (aw, ah), flags=cv2.INTER_LINEAR)
        ones = np.full((ah, aw), 255, np.uint8)
        vmask = cv2.warpAffine(ones, Mw, (aw, ah), flags=cv2.INTER_LINEAR) > 250
        bad = green_mask(sub, a.dilate) | (
            cv2.warpAffine(green_mask(prev_bgr, a.dilate).astype(np.uint8) * 255,
                           Mw, (aw, ah), flags=cv2.INTER_NEAREST) > 127)
        if bad.mean() > 0.5:
            continue
        resp = masked_disc_response(sub, al, a.ksize, a.min_valid,
                                    extra_valid=vmask, bad_mask=bad)
        peaks = extract_topk_peaks(resp, max(6, 1), a.nms)
        t_cost.append(time.perf_counter() - t0)

        # ---- 残差速度：同一份 peaks 分别用「岩石平移」和「场漂移」两种模型量
        consecutive = prev_idx == i - 1
        dt = max(1e-4, t - tt(prev_idx)) if (consecutive and prev_idx is not None) else 0.0
        if consecutive and prev_pk and dt > 0:
            pred_m = [apply_M(M, p) for p in prev_pk] if M is not None else []
            stat_m.feed(peaks, pred_m, truth, dt)

        fx, fy, fr, fv, dok = drift.step(resp, dt)
        fresps.append(fr)
        if dok:
            fvs.append(fv)
            if consecutive and prev_pk:
                stat_f.feed(peaks, [(p[0] + fx, p[1] + fy) for p in prev_pk], truth, dt)

        prev_pk = [(float(px), float(py)) for px, py, _ in peaks]
        prev_idx = i
    cap.release()

    # ---------------------------------------------------------------- 输出
    n_pair = len(stat_m.single["near"]) + len(stat_m.single["far"])
    print("\n=== 真值 ===")
    print("  %s" % why)
    print("  候选匹配 %d 对  刚体被门限挡掉 %d 帧  场漂移可用 %.1f%%"
          % (n_pair, n_gate, 100.0 * len(fvs) / max(1, len(fresps))))
    if t_cost:
        print("  单帧耗时 p50 %.1fms p90 %.1fms（含 [01] 全流程 + 刚体估计 + 场漂移）"
              % (1000 * float(np.median(t_cost)), 1000 * float(np.percentile(t_cost, 90))))
    if not d_degs:
        print("\n刚体全部被门限挡掉，后面没有可比的量")
        return 1

    d = np.array(d_degs)
    sc = np.array(scales)
    il = np.array(inls)
    theory = 1.003 / 60.0 * 180.0 / math.pi
    print("\n=== ① 背景是不是刚体旋转（不依赖任何判据）===")
    print("  |d_deg|  p10 %.2f  p50 %.2f  p90 %.2f 度/帧   理论 ω/60 = %.2f"
          % (np.percentile(d, 10), np.median(d), np.percentile(d, 90), theory))
    print("  scale    p10 %.4f  p50 %.4f  p90 %.4f"
          % (np.percentile(sc, 10), np.median(sc), np.percentile(sc, 90)))
    print("  inlier   p10 %.2f  p50 %.2f" % (np.percentile(il, 10), np.median(il)))
    rot_ok = 0.6 * theory <= float(np.median(d)) <= 1.6 * theory
    print("  → 旋转场 %s（|d_deg| p50 落在 0.6~1.6×理论）"
          % ("成立" if rot_ok else "不成立，背景是纯平移"))

    if fresps:
        fr = np.array(fresps)
        print("\n=== ② resp 热点场自身的漂移（用户点出的那一步）===")
        print("  fresp    p10 %.2f  p50 %.2f  p90 %.2f（门限 %.2f）"
              % (np.percentile(fr, 10), np.median(fr), np.percentile(fr, 90), 0.20))
        if fvs:
            print("  field_v  %s" % _stat_line(fvs))

    print("\n=== ③ 单帧残差速度：扣岩石平移(M) vs 扣场漂移(F) ===")
    for tag, st in (("M 岩石平移", stat_m), ("F 场漂移", stat_f)):
        print("  [%s] 近真值 %s" % (tag, _stat_line(st.single["near"])))
        print("  [%s] 背景   %s" % (tag, _stat_line(st.single["far"])))

    print("\n=== ④ 0.2s 窗口矢量合成速度（抖动被平均掉，只剩相干运动）===")
    for tag, st in (("M 岩石平移", stat_m), ("F 场漂移", stat_f)):
        print("  [%s] 近真值 %s" % (tag, _stat_line(st.window["near"])))
        print("  [%s] 背景   %s" % (tag, _stat_line(st.window["far"])))

    # ---------------------------------------------------------------- 判决
    print("\n=== 判决 ===")
    def _med(a, dflt=0.0):
        return float(np.median(a)) if a else dflt
    m_n, m_f = _med(stat_m.window["near"]), _med(stat_m.window["far"], 999.0)
    f_n, f_f = _med(stat_f.window["near"]), _med(stat_f.window["far"], 999.0)
    r_m = m_n / max(1e-6, m_f)
    r_f = f_n / max(1e-6, f_f)
    print("  扣岩石平移：近 %.0f / 背景 %.0f → 分离比 %.2f（上一轮基线）" % (m_n, m_f, r_m))
    print("  扣场  漂移：近 %.0f / 背景 %.0f → 分离比 %.2f（本轮实验）" % (f_n, f_f, r_f))
    if f_n >= 90.0 and f_f <= 40.0:
        print("  → 成：扣掉热点场自身漂移后真身/背景彻底分开。"
              "方向定为「[02b] 扣场漂移」，再改 [03] score，判真就有地基。")
    elif r_f >= 2.5 and r_f > 1.25 * r_m:
        print("  → 半成：场漂移明显优于岩石平移（%.2f vs %.2f），但没到家。"
              "可以顺着这条路收阈值，但要先想清楚背景那 %.0fpx/s 剩的是什么。"
              % (r_f, r_m, f_f))
    else:
        print("  → 不成：扣场漂移没带来实质分离（%.2f vs %.2f）。"
              "真身信息不在「候选点的位移」里，「靠运动判真」这条线到此为止。"
              % (r_f, r_m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
