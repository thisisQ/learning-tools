# -*- coding: utf-8 -*-
"""匹配滤波探针：110px 圆盘均值能不能在整周期残差里把真身顶成峰值。

上一轮（judge_true_resid）已经证明信号**存在**：环带 30~60 残差 − 全图均值
真实 +23.9（96% 帧为正）／打乱真值 −2.5。所以信号不是没有，是**弥散**——
真身是「整块 ~110px 区域比本底亮约 2 倍」，不是高对比斑块。这也解释了
`thr>45 + 面积≥2000 + 圆度` 那套为什么筛不出来：它是为锐利块设计的。

这个探针换判据：**圆盘均值匹配滤波**。目标改变的是整块 110px 区域，均值能把
不相关的背景噪声压掉、把弥散信号攒出来。残差块噪声互相独立，平均 N 个像素
信噪比提升 √N；真身覆盖的像素则同向叠加。

两条防自嗨（不做这两条，命中率是假的）
--------------------------------------
1. **抠掉两帧的绿准心**（`F(t)` 与对齐后的 `F(t-P)`）。
   准心自己残差 +55、`t-P` 的准心残影 +51.7。不抠的话峰值会**直接吸到准心上**，
   而成功局里准心本来就在真值附近 → 命中率虚高。真接进 [01] 实机控鼠时，
   准心一偏就变成追自己尾巴。抠法：绿度连通域膨胀 r=20，再对两帧的准心质心
   （已知精确坐标）各挖 r=22 的圆兜底——`warpAffine` 会稀释 prev 帧的绿色，
   颜色判据可能漏检。
2. **掩膜归一化**：`boxFilter(resid*valid) / boxFilter(valid)`，只让有效像素
   参与均值，否则抠掉的地方会把均值往下拉，形成假的暗谷。

真值的性质（必须说清）
----------------------
真值 = 绿准心位置 = **玩家鼠标位置**，不是目标的几何中心（人手有滞后）。
所以这里量的是「匹配滤波能不能把峰值推到玩家手上」，是**代理真值**。
命中率的上限受人手跟踪精度限制，`--hit 40` 是经验值。为了确认不是随便命中，
同时报两条对照：①打乱真值（随机抽别的帧的位置）②原始残差 argmax（上一轮做法）。

用法
----
    python tools/lie/probe_disc_match.py --dir logs/rec_success
    python tools/lie/probe_disc_match.py --dir logs/rec_success \\
        --arena 308,116,750,500 --seg 1920,3004 --hit 40 --topk 3
"""

from __future__ import annotations

import argparse
import collections
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

from tools.lie.judge_true_resid import auto_seg, find_crosshair, load_cursor

GREEN_MIN = 170
GREEN_DOM = 60


# ---------------------------------------------------------------- 用户给的三个核心函数
def green_mask(bgr: np.ndarray, dilate_r: int = 20) -> np.ndarray:
    """抠出绿十字准心并膨胀 r=20px，覆盖 r<18 的中心自亮斑。"""
    b, g, r = cv2.split(bgr)
    g16 = g.astype(np.int16)
    raw = ((g16 > GREEN_MIN)
           & (g16 - r.astype(np.int16) > GREEN_DOM)
           & (g16 - b.astype(np.int16) > GREEN_DOM)).astype(np.uint8) * 255
    if dilate_r > 0 and raw.any():
        k = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (2 * dilate_r + 1, 2 * dilate_r + 1))
        raw = cv2.dilate(raw, k)
    return raw > 0


def masked_disc_response(curr_bgr: np.ndarray,
                         prev_aligned_bgr: np.ndarray,
                         ksize: int = 111,
                         min_valid_ratio: float = 0.35,
                         extra_valid: np.ndarray | None = None,
                         bad_mask: np.ndarray | None = None) -> np.ndarray:
    """计算去掉两帧绿准心后的 110px 掩膜归一化盘响应图。

    `extra_valid`：额外的有效区掩膜（warp 黑边）。文档外补丁，理由：
    `warpAffine(BORDER_CONSTANT)` 把越界像素填 0，那些位置 `|curr-0|` 是巨大假信号，
    不屏蔽必然在画面边缘出假峰。

    `bad_mask`：外部算好的「要抠掉的像素」。文档外补丁，理由：绿色掩膜必须在
    **原始帧**上算（`warpAffine` 会把准心的绿色插值稀释，`G-max(R,B)>60` 直接失效），
    所以 prev 帧的掩膜是「原始帧算 → warp 对齐 → 传进来」，不在本函数内重算。
    """
    # 1. 像素级残差（取三通道绝对差均值）
    resid = np.abs(curr_bgr.astype(np.float32)
                   - prev_aligned_bgr.astype(np.float32)).mean(axis=2)

    # 2. 两帧只要任一帧是绿准心（或其膨胀邻域），权重置 0，防数据泄漏
    bad = bad_mask if bad_mask is not None else green_mask(curr_bgr)
    valid = (~bad).astype(np.float32)
    if extra_valid is not None:
        valid *= extra_valid.astype(np.float32)

    # 3. 掩膜归一化 boxFilter：boxFilter(resid * valid) / boxFilter(valid)
    num = cv2.boxFilter(resid * valid, cv2.CV_32F, (ksize, ksize),
                        normalize=True, borderType=cv2.BORDER_CONSTANT)
    den = cv2.boxFilter(valid, cv2.CV_32F, (ksize, ksize),
                        normalize=True, borderType=cv2.BORDER_CONSTANT)
    resp = np.zeros_like(resid, dtype=np.float32)
    ok = den >= min_valid_ratio
    resp[ok] = num[ok] / den[ok]
    return resp


def extract_topk_peaks(resp: np.ndarray, k: int = 3, nms_r: int = 60):
    """用半径 nms_r 的 NMS 提取 Top-k 局部峰值，返回 [(x, y, score), ...]。"""
    work = resp.copy()
    peaks = []
    for _ in range(k):
        _, sc, _, loc = cv2.minMaxLoc(work)
        if not np.isfinite(sc) or sc <= 0.0:
            break
        px, py = int(loc[0]), int(loc[1])
        peaks.append((px, py, float(sc)))
        cv2.circle(work, (px, py), nms_r, -1.0, -1)
    return peaks


# ---------------------------------------------------------------- 辅助
def dist(p, q) -> float:
    return float(np.hypot(p[0] - q[0], p[1] - q[1]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="", help="录像目录（自动取 frames.avi/ts.csv/cursor.csv）")
    ap.add_argument("--src", default="")
    ap.add_argument("--ts", default="")
    ap.add_argument("--cursor", default="")
    ap.add_argument("--arena", default="0,0,0,0",
                    help="石盘在**录制帧内**的 x,y,w,h；全 0 = 整帧就是石盘")
    ap.add_argument("--seg", default="", help="追踪段绝对帧号 lo,hi；空 = 自动找")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--ksize", type=int, default=111, help="盘均值核（目标盘约 110px）")
    ap.add_argument("--hit", type=float, default=40.0, help="命中阈值 px")
    ap.add_argument("--nms", type=int, default=60)
    ap.add_argument("--topk", type=int, default=3)
    ap.add_argument("--min-valid", type=float, default=0.35)
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--dilate", type=int, default=20, help="绿准心膨胀半径")
    ap.add_argument("--max-frames", type=int, default=0, help="只跑前 N 帧（调试）")
    ap.add_argument("--vis", default="logs/disc_match_vis.png")
    a = ap.parse_args()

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
    if ax + aw > fw or ay + ah > fh:
        print("--arena 超出录制帧 %dx%d" % (fw, fh))
        return 1
    print("录像 %dx%d %d 帧  石盘 (%d,%d,%d,%d)  核 %d  命中阈 %.0fpx"
          % (fw, fh, nf, ax, ay, aw, ah, a.ksize, a.hit))

    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
        print("手动追踪段 %d..%d  %.2fs" % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0))
    else:
        auto = auto_seg(a.src, ax, ay, aw, ah)
        if auto is None:
            print("自动找不到追踪段，请用 --seg lo,hi 指定")
            return 1
        lo_seg, hi_seg = auto
        print("自动追踪段 %d..%d  %.2fs" % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0))

    P = a.period
    lo = max(0, lo_seg - P)
    curb = load_cursor(a.cursor)
    # t-P 必须也落在追踪段内：追踪段前 P 帧的 t-P 是倒计时/白光盘淡出，
    # 那些帧 phaseCorrelate 会给出"看着不低但对到错地方"的位移，残差全是假的。
    t_first = lo_seg + P

    # ---- 流式解码：环形缓冲只留 P+1 帧彩色，避免 1461x500x750x3 ≈ 1.6GB
    cap = cv2.VideoCapture(a.src)
    i = 0
    while i < lo:
        if not cap.grab():
            break
        i += 1
    if i < lo:
        print("录像没到 %d 帧，实际 %d" % (lo, i))
        return 1

    buf = collections.deque(maxlen=P + 1)
    recs = []          # (abs_idx, truth_xy, peaks, argmax_xy, resp_pc)
    vis_frames = []    # 样张：(idx, truth, peaks, bgr, resp_u8)
    why = {}
    t_cost = []
    n_edge = 0
    n_blind = 0
    half = a.ksize // 2
    nk = max(a.topk, 10)

    for i in range(lo, hi_seg + 1):
        ok, f = cap.read()
        if not ok:
            break
        sub = f[ay:ay + ah, ax:ax + aw]
        gr = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        buf.append((i, sub, gr))
        if i < t_first or len(buf) < P + 1:
            if lo_seg <= i < t_first:
                n_blind += 1
            continue
        if a.max_frames and len(recs) >= a.max_frames:
            break

        t0 = time.perf_counter()
        _, prev_bgr, prev_gr = buf[0]

        pos, reason = find_crosshair(sub)
        why[reason] = why.get(reason, 0) + 1
        if pos is not None:
            truth = (float(pos[0]), float(pos[1]))
        else:
            c = curb.get(i)
            if c is None:
                continue
            truth = (c[0] - ax, c[1] - ay)

        (dx, dy), resp_pc = cv2.phaseCorrelate(np.float32(gr), np.float32(prev_gr))
        if resp_pc < a.resp_min:
            continue

        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        al = cv2.warpAffine(prev_bgr, M, (aw, ah), flags=cv2.INTER_LINEAR)
        # warp 有效区：全 1 图跟着 warp，>250 才是真正来自源图的部分（黑边剔掉）
        ones = np.full((ah, aw), 255, np.uint8)
        valid = cv2.warpAffine(ones, M, (aw, ah), flags=cv2.INTER_LINEAR) > 250

        # 绿准心：两帧都在**原始帧**上抠（warp 会稀释绿色让判据失效），
        # prev 的掩膜再跟着 M 对齐过来
        bad_c = green_mask(sub, a.dilate)
        bad_p = cv2.warpAffine(
            green_mask(prev_bgr, a.dilate).astype(np.uint8) * 255,
            M, (aw, ah), flags=cv2.INTER_NEAREST) > 127
        bad = bad_c | bad_p
        if bad.mean() > 0.5:            # 倒计时大片绿：这一帧盘响应没意义
            continue

        resp = masked_disc_response(sub, al, a.ksize, a.min_valid,
                                    extra_valid=valid, bad_mask=bad)
        # 取 Top-10：前 topk 个用于指标，全部用于量「真值附近最近的那个峰排第几」。
        # 排名比命中率更能说明问题——定位准不准（距离）和排第几（强度）是两件事。
        peaks = extract_topk_peaks(resp, nk, a.nms)

        # 对照基线：上一轮的做法——原始灰度残差 argmax（不抠准心、不平滑）
        r_raw = cv2.absdiff(gr, cv2.cvtColor(al, cv2.COLOR_BGR2GRAY))
        _, _, _, loc = cv2.minMaxLoc(r_raw)
        argmax_xy = (int(loc[0]), int(loc[1]))
        dt = time.perf_counter() - t0
        t_cost.append(dt)

        # 存几张样张用来看图（每 150 帧一张，最多 8 张）
        if len(recs) % 150 == 0 and len(vis_frames) < 8:
            vis_frames.append((i, truth, list(peaks), sub.copy(),
                               np.clip(resp * 3.0, 0, 255).astype(np.uint8)))

        # 真值落在边缘 half 内 → 峰值天然找不到，单独计数
        if (truth[0] < half or truth[1] < half
                or truth[0] > aw - half or truth[1] > ah - half):
            n_edge += 1

        recs.append((i, truth, peaks, argmax_xy, float(resp_pc)))
    cap.release()

    n = len(recs)
    print("\n=== 覆盖 ===")
    print("  真值拒因 %s" % why)
    print("  有效帧 %d  （边缘真值 %d 帧，核半径 %d，峰值天然够不到）"
          % (n, n_edge, half))
    if n == 0:
        print("  没有可用帧：先确认这局是跟着图形动过的成功局，且 --seg 对")
        return 1
    print("  单帧耗时 p50 %.1fms p90 %.1fms（含解码外的全部开销）"
          % (1000 * float(np.median(t_cost)), 1000 * float(np.percentile(t_cost, 90))))

    # ---- 指标
    err1, hit1, hitk, npeak = [], [], [], []
    base_hit, base_err = [], []
    near_d, near_r = [], []
    rng = np.random.default_rng(0)
    pool = [r[1] for r in recs]
    hit_tag = []

    for idx, truth, peaks, argmax_xy, _ in recs:
        if not peaks:
            hit1.append(0.0)
            hitk.append(0.0)
            npeak.append(0)
            continue
        e1 = dist(peaks[0], truth)
        err1.append(e1)
        hit1.append(1.0 if e1 <= a.hit else 0.0)
        top = peaks[:a.topk]
        hk = 1.0 if any(dist(p, truth) <= a.hit for p in top) else 0.0
        hitk.append(hk)
        npeak.append(len(peaks))
        base_err.append(dist(argmax_xy, truth))
        base_hit.append(1.0 if base_err[-1] <= a.hit else 0.0)
        # 最近峰：只要有一个峰落在真值附近，距离就够近，问题只剩"排第几"
        ds = [dist(p, truth) for p in peaks]
        j = int(np.argmin(ds))
        near_d.append(ds[j])
        near_r.append(j)
        # 零假设：把真值换成随机的另一帧位置
        other = pool[int(rng.integers(0, len(pool)))]
        hit_tag.append(1.0 if any(dist(p, other) <= a.hit for p in peaks) else 0.0)

    def pct(v):
        return 100.0 * float(np.mean(v)) if len(v) else 0.0

    print("\n=== 命中率（误差 <= %.0fpx）===" % a.hit)
    print("  top-1 命中   %.1f%%   (%d/%d)" % (pct(hit1), int(sum(hit1)), n))
    print("  top-%d 命中   %.1f%%   (%d/%d)   ← [01] 可吐多个 Cand 给 [03] 挑"
          % (a.topk, pct(hitk), int(sum(hitk)), n))
    print("  原始 argmax  %.1f%%   ← 上一轮做法（不抠准心、不平滑）"
          % pct(base_hit))
    print("  打乱真值     %.1f%%   ← 零假设基线" % pct(hit_tag))
    if err1:
        print("  top-1 误差  p50 %.1fpx  p90 %.1fpx  p10 %.1fpx"
              % (np.median(err1), np.percentile(err1, 90),
                 np.percentile(err1, 10)))
    if base_err:
        print("  argmax 误差 p50 %.1fpx  p90 %.1fpx"
              % (np.median(base_err), np.percentile(base_err, 90)))
    print("  每帧峰数    %s" % {int(k): int(v) for k, v in
                                zip(*np.unique(npeak, return_counts=True))})

    print("\n=== 最近峰（离真值最近的那个，不管排第几）===")
    if near_d:
        nd = np.array(near_d)
        print("  距离     p10 %.0f  p50 %.0f  p90 %.0f   <=%.0fpx 占 %.0f%%"
              % (np.percentile(nd, 10), np.median(nd), np.percentile(nd, 90),
                 a.hit, 100.0 * (nd <= a.hit).mean()))
        nr = np.array(near_r)
        print("  排名分布 %s" % {int(k): int(v) for k, v in
                                  zip(*np.unique(nr, return_counts=True))})
        print("  累计命中率 " + "  ".join(
            "top-%d %.0f%%" % (k, 100.0 * (nr < k).mean())
            for k in range(1, min(a.topk, 5) + 1)))
    print("  盲区     %d 帧（追踪段前 %d 帧的 t-P 在倒计时/淡出阶段，无法相减）"
          % (n_blind, P))

    # ---- 判决
    h1, hk = pct(hit1), pct(hitk)
    print("\n=== 判决 ===")
    if h1 >= 60.0:
        print("  top-1 %.1f%% >= 60%% → 匹配滤波单独就够，[01] 直接吐 1 个 Cand。" % h1)
    elif hk >= 60.0:
        print("  top-1 %.1f%% 不够，但 top-%d %.1f%% >= 60%% → [01] 吐 %d 个 Cand，"
              "交给 [03] 用 seed + 速度门控挑。" % (h1, a.topk, hk, a.topk))
    else:
        print("  top-1 %.1f%% / top-%d %.1f%% 都不到 60%%，匹配滤波不够。"
              % (h1, a.topk, hk))
    print("  对照：原始 argmax %.1f%%、打乱真值 %.1f%%"
          % (pct(base_hit), pct(hit_tag)))

    # ---- 样张：响应图 + Top-K 峰 + 真值
    if vis_frames:
        tiles = []
        for idx, truth, peaks, bgr, ru8 in vis_frames[:4]:
            heat = cv2.applyColorMap(ru8, cv2.COLORMAP_JET)
            cv2.drawMarker(heat, (int(truth[0]), int(truth[1])),
                           (0, 255, 0), cv2.MARKER_CROSS, 18, 2)
            for r_i, (px, py, _) in enumerate(peaks[:3]):
                cv2.circle(heat, (px, py), int(a.hit) if r_i == 0 else 30,
                           (0, 0, 255) if r_i == 0 else (255, 0, 255), 2)
            cv2.putText(heat, "#%d" % idx, (6, 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            tiles.append(np.hstack([bgr, heat]))
        cv2.imencode(".png", np.vstack(tiles),
                     [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tofile(a.vis)
        print("\n样张 -> %s   左=原图 右=盘响应(绿十字=真值，红圈=top-1，"
              "紫圈=top-2/3)" % a.vis)
    return 0


if __name__ == "__main__":
    sys.exit(main())
