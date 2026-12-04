# -*- coding: utf-8 -*-
"""破对称性探针：整周期残差里的「远端热点」到底是真身影子还是背景？

## 为什么要这个探针

`probe_top3_track` 证明 [03] 判真≈随机（36.5% vs 33.3%），`probe_rigid_comp`
证明「靠候选点位移判真」结构性不可行（三种补偿下两组速度分布重合，分离比 1.36~1.38）。

当时给出的解释是「远端候选 = 真身 6.27s 前的周期残影，同速同形，任何全局运动补偿
都分不开」。**但这只是推测**，支撑它的只有 106 vs 110 两个数的接近，没有直接证据。

如果假说成立，那远端热点就该落在 `hist[t-P]`（6.27s 前真身所在位置）附近 —— 这是
可以直接量的。所以本探针第一件事不是挖掘，是**给 top-1 失败帧分类**：

    真身(<=40px) / 鬼影(离 hist[t-P] <=65px) / 第三方(都不是)

分类结果决定后面两条路有没有必要：

- 鬼影占比高 → 抹掉 hist[t-P] 就是正解（用户方案「钥匙一」）
- 鬼影占比低 → 竞争者是岩石错位块，抹鬼影救不了，这条整周期法该收敛了

## 四项读数

A. 鬼影身份判决：top-1 峰落在 真身 / hist[t-P] / 第三方 的占比
B. 抹鬼影 A/B：none / 抹 hist[t-P] / **抹随机位置**（同半径、3 个种子）。
   随机挖洞是必须的对照——挖掉一个峰会让第 4 名递补上来，命中率自然涨几个点，
   没有这个对照就会把「挖洞本身」误读成「抹鬼影有效」。
C. 双周期交叉 `min(resp_1P, resp_2P)`：不需要 hist 轨迹（免疫闭环误差），
   t>=2P 时自动消鬼影。这是比「钥匙一」更稳的一条。
D. COUNT 段对齐：t-P 落在倒计时段时遮掉数字带(y<156)与白光(>210)，只拿岩石算
   phaseCorrelate，看 fresp 能否稳住 —— 决定盲区能不能从 65% 覆盖拉到 82%。

## 防自嗨

1. 真值 = 绿准心（人手有滞后），是**代理真值**，`--hit 40` 是经验值。
2. hist[t-P] 用的是**真值轨迹**（天花板），不是我们自己的 [03] 输出。本探针只回答
   「假设轨迹准，抹鬼影能到多少」，闭环能不能保住轨迹是下一轮的事。
3. 抹鬼影**不加区分地**抹 hist[t-P]：如果那一刻真身恰好在别处、远热点恰恰是真身，
   就会误伤 —— 这个误伤量在 B 的对照里能直接看出来（ghost 组低于 rand 组就是误伤）。

## 用法

    python tools/lie/probe_ghost_split.py --selftest
    python tools/lie/probe_ghost_split.py --dir logs/rec_success
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

from tools.lie.judge_true_resid import auto_seg, find_crosshair, load_cursor
from tools.lie.probe_disc_match import (extract_topk_peaks, green_mask,
                                        masked_disc_response)

TOP_EXCLUDE = 156       # COUNT 阶段数字带（倒计时/提示文字）的下沿
WHITE_ON = 210          # COUNT 阶段白光真身的亮度门限
GHOST_R = 65            # 抹鬼影半径（目标盘约 110px，取半径稍大于半盘）
GHOST_TOL = 65.0        # 判「这个峰就是鬼影」的距离容差


# ---------------------------------------------------------------- 用户给的两个函数
def count_clean_mask(bgr: np.ndarray, dilate_r: int = 24) -> np.ndarray:
    """[01/02b] 遮掉 COUNT 阶段的顶部数字带(y<156)与中心白光真身(>210)，只留纯岩石区。"""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bad = np.zeros(gray.shape, dtype=np.uint8)
    bad[:TOP_EXCLUDE, :] = 255
    white = (gray > WHITE_ON).astype(np.uint8) * 255
    if dilate_r > 0 and white.any():
        k = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (2 * dilate_r + 1, 2 * dilate_r + 1))
        white = cv2.dilate(white, k)
    bad |= white
    return bad == 0          # True = 可用于对齐/参与残差的有效岩石像素


def min_valid_resp(a1: np.ndarray, a2: np.ndarray) -> np.ndarray:
    """两张响应图逐像素取 min，但**只在双方都有效的位置**。

    `masked_disc_response` 在 `den < min_valid_ratio` 处留 0.0（warp 黑边、
    遮罩区）。直接 `np.minimum` 会把这些 0 当成「真实的低响应」，把另一张图里
    本来有效的真身峰一起压成 0 —— 真 bug，会系统性压低双周期的命中率。
    """
    both = (a1 > 0) & (a2 > 0)
    out = a1.copy()
    out[both] = np.minimum(a1[both], a2[both])
    return out


def suppress_ghost_peak(resp: np.ndarray, ghost_xy, radius: int = GHOST_R):
    """[01] 已知 t-P 时刻的目标位置 ghost_xy 时，直接在响应图上抹掉该鬼影。"""
    if ghost_xy is None:
        return resp
    out = resp.copy()
    gx, gy = int(round(ghost_xy[0])), int(round(ghost_xy[1]))
    cv2.circle(out, (gx, gy), radius, 0.0, -1)
    return out


def align_masked_stone(curr_bgr: np.ndarray, prev_bgr: np.ndarray,
                       valid_prev: np.ndarray):
    """用有效岩石区域估计 prev -> curr 平移，避免被 COUNT 阶段白块/数字带偏。"""
    cg = cv2.cvtColor(curr_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    pg = cv2.cvtColor(prev_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    roi_c = cg[TOP_EXCLUDE:, :]
    roi_p = pg[TOP_EXCLUDE:, :]
    mask = valid_prev[TOP_EXCLUDE:, :]

    # 用均值填充被遮掉的白块洞，防止硬边界产生假相关峰
    mean_p = float(roi_p[mask].mean()) if mask.any() else float(roi_p.mean())
    roi_p_clean = np.where(mask, roi_p, mean_p)

    h, w = roi_c.shape
    hann = cv2.createHanningWindow((w, h), cv2.CV_32F)
    a = (roi_p_clean - float(roi_p_clean.mean())) * hann
    b = (roi_c - float(roi_c.mean())) * hann
    (dx, dy), fresp = cv2.phaseCorrelate(a, b)
    return float(dx), float(dy), float(fresp)


# ---------------------------------------------------------------- 响应图构建（复用 [01] 前端）
def build_resp(cur_bgr: np.ndarray, prev_bgr: np.ndarray,
               ksize: int, dilate: int, min_valid: float, resp_min: float,
               clean_count: bool = False):
    """整周期残差 + 110px 掩膜归一化响应图。返回 (resp, pc_resp) 或 (None, pc)。

    与 probe_disc_match 完全同源：绿掩膜在**原始帧**上算，prev 的掩膜跟着 warp 过来，
    warp 黑边通过「全 1 图跟着 warp」剔掉。

    `clean_count=True`：prev 是 COUNT 段（白光盘 + 数字带）。此时
    ① 对齐改用 `align_masked_stone`（遮数字带/白光 + 均值填洞），
    ② 被遮的区域一并排除出残差有效区 —— 否则 `|岩石 − 255|` 是个比真身大一个
       数量级的假峰，把 top-1 全吃掉。实测：不遮时 COUNT 段 top-1 命中 0.0%。
    """
    gr = cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2GRAY)
    pg = cv2.cvtColor(prev_bgr, cv2.COLOR_BGR2GRAY)
    vp = count_clean_mask(prev_bgr) if clean_count else None
    if clean_count:
        dx, dy, pc = align_masked_stone(cur_bgr, prev_bgr, vp)
    else:
        (dx, dy), pc = cv2.phaseCorrelate(np.float32(gr), np.float32(pg))
    if pc < resp_min:
        return None, float(pc)

    h, w = gr.shape
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    al = cv2.warpAffine(prev_bgr, M, (w, h), flags=cv2.INTER_LINEAR)
    ones = np.full((h, w), 255, np.uint8)
    valid = cv2.warpAffine(ones, M, (w, h), flags=cv2.INTER_LINEAR) > 250

    bad_c = green_mask(cur_bgr, dilate)
    bad_p = cv2.warpAffine(
        green_mask(prev_bgr, dilate).astype(np.uint8) * 255,
        M, (w, h), flags=cv2.INTER_NEAREST) > 127
    bad = bad_c | bad_p
    if clean_count:
        vpm = vp.astype(np.uint8) * 255
        bad = bad | (cv2.warpAffine(vpm, M, (w, h),
                                    flags=cv2.INTER_NEAREST) < 128)
    if bad.mean() > 0.5:          # 倒计时大片绿：这一帧盘响应没意义
        return None, float(pc)

    return masked_disc_response(cur_bgr, al, ksize, min_valid,
                                extra_valid=valid, bad_mask=bad), float(pc)


# ---------------------------------------------------------------- selftest
def selftest() -> int:
    ok_all = True
    rng = np.random.default_rng(3)

    # ① suppress_ghost_peak：抹掉的地方归零，半径外一点不动
    r = np.ones((120, 160), np.float32)
    r[50, 60] = 9.0
    out = suppress_ghost_peak(r, (60.0, 50.0), radius=20)
    c1 = (out[50, 60] == 0.0 and out[50, 60 + 25] == 1.0
          and out[50, 60 + 19] == 0.0)
    print("[1] 抹鬼影几何     中心 %.1f  半径内 %.1f  半径外 %.1f      → %s"
          % (out[50, 60], out[50, 60 + 19], out[50, 60 + 25],
             "OK" if c1 else "FAIL"))
    ok_all &= c1

    # ② 抹对了有效 / 抹错了无效（证明 A/B 有分辨力）
    def blob(img, cx, cy, amp, sigma=28.0):
        yy, xx = np.ogrid[:img.shape[0], :img.shape[1]]
        img += amp * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2)
                              / (2.0 * sigma * sigma))).astype(np.float32)
        return img

    resp = np.zeros((500, 750), np.float32)
    truth = (300, 250)
    ghost = (330, 250)                       # 鬼影比真身强，且挨着
    blob(resp, truth[0], truth[1], 0.80)
    blob(resp, ghost[0], ghost[1], 0.95)
    pk_raw = extract_topk_peaks(resp, 3, 120)
    pk_gh = extract_topk_peaks(suppress_ghost_peak(resp, ghost), 3, 120)
    pk_rd = extract_topk_peaks(suppress_ghost_peak(resp, (700, 460)), 3, 120)
    d = lambda p, q: float(math.hypot(p[0] - q[0], p[1] - q[1]))
    c2 = (d(pk_raw[0], ghost) <= GHOST_TOL
          and d(pk_gh[0], truth) <= 40.0
          and d(pk_rd[0], ghost) <= GHOST_TOL)
    print("[2] 抹对/抹错     原top1→鬼影 %.0fpx  抹鬼影后→真身 %.0fpx  "
          "抹远处后仍→鬼影 %.0fpx  → %s"
          % (d(pk_raw[0], ghost), d(pk_gh[0], truth), d(pk_rd[0], ghost),
             "OK" if c2 else "FAIL"))
    ok_all &= c2

    # ③ 双周期 min：两个鬼影在不同位置，真身位置相同 → min 后只剩真身
    r1 = np.zeros((500, 750), np.float32)
    r2 = np.zeros((500, 750), np.float32)
    blob(r1, truth[0], truth[1], 0.85)
    blob(r2, truth[0], truth[1], 0.85)
    blob(r1, 150, 120, 1.00)                      # 1P 鬼影（强）
    blob(r2, 600, 400, 1.00)                      # 2P 鬼影（强，另一处）
    pk1 = extract_topk_peaks(r1, 2, 120)
    pkm = extract_topk_peaks(np.minimum(r1, r2), 2, 120)
    c3 = d(pk1[0], (150, 120)) <= GHOST_TOL and d(pkm[0], truth) <= 40.0
    print("[3] 双周期 min    单周期top1→鬼影 %.0fpx  min后top1→真身 %.0fpx   → %s"
          % (d(pk1[0], (150, 120)), d(pkm[0], truth), "OK" if c3 else "FAIL"))
    ok_all &= c3

    # ④ count_clean_mask：数字带 + 白光块必须被遮，岩石区必须保留
    frame = (rng.normal(90, 30, (500, 750, 3))).clip(0, 255).astype(np.uint8)
    frame[:120, 100:600] = 250                     # 顶部倒计时白字带
    cv2.circle(frame, (375, 250), 60, (255, 255, 255), -1)   # 中心白光真身
    valid = count_clean_mask(frame)
    c4 = (not valid[40, 300]) and (not valid[250, 375]) and bool(
        valid[400, 200]) and bool(valid[300, 700])
    print("[4] COUNT 清洁掩膜 数字带 %s  白光 %s  岩石区 %s          → %s"
          % ("遮" if not valid[40, 300] else "漏",
             "遮" if not valid[250, 375] else "漏",
             "留" if valid[400, 200] else "误遮", "OK" if c4 else "FAIL"))
    ok_all &= c4

    # ⑤ align_masked_stone：合成平移(7,3) + 大块白光干扰，遮罩版必须读回
    tex = rng.normal(100, 40, (500, 750)).clip(0, 255).astype(np.uint8)
    tex = cv2.GaussianBlur(tex, (5, 5), 1.2)
    prev = cv2.cvtColor(tex, cv2.COLOR_GRAY2BGR)
    cur = cv2.cvtColor(np.roll(np.roll(tex, 3, axis=0), 7, axis=1),
                       cv2.COLOR_GRAY2BGR)
    cv2.circle(prev, (375, 260), 90, (255, 255, 255), -1)    # COUNT 白光在 prev
    vp = count_clean_mask(prev)
    dx, dy, fr = align_masked_stone(cur, prev, vp)
    c5 = math.hypot(dx - 7.0, dy - 3.0) <= 2.0
    print("[5] 遮罩对齐      dx=%.1f dy=%.1f fresp=%.2f（期望 7/3）      → %s"
          % (dx, dy, fr, "OK" if c5 else "FAIL"))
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
    ap.add_argument("--hit", type=float, default=40.0)
    ap.add_argument("--nms", type=int, default=120)
    ap.add_argument("--topk", type=int, default=3)
    ap.add_argument("--min-valid", type=float, default=0.35)
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--dilate", type=int, default=20)
    ap.add_argument("--seeds", type=int, default=3, help="随机挖洞对照的种子数")
    ap.add_argument("--blank-r", type=int, default=110,
                    help="抹鬼影半径。110 是实测最优：boxFilter ksize=111 把强残差块"
                         "晕染到 ~110px，只抹 65 会在 65~110px 留一圈亮环压过真身"
                         "（P..2P 段 43.1%% -> 67.3%%）")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--vis", default="logs/ghost_split_vis.png")
    a = ap.parse_args()

    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
        a.ts = a.ts or os.path.join(a.dir, "ts.csv")
        a.cursor = a.cursor or os.path.join(a.dir, "cursor.csv")
    if not a.src:
        print("要给 --dir 或 --src")
        return 1

    ax, ay, aw, ah = (int(v) for v in a.arena.split(","))
    cap0 = cv2.VideoCapture(a.src)
    if not cap0.isOpened():
        print("打不开 %s" % a.src)
        return 1
    fw = int(cap0.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap0.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap0.release()
    if aw <= 0 or ah <= 0:
        ax = ay = 0
        aw, ah = fw, fh

    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
    else:
        auto = auto_seg(a.src, ax, ay, aw, ah)
        if auto is None:
            print("自动找不到追踪段，请用 --seg lo,hi")
            return 1
        lo_seg, hi_seg = auto
    print("录像 %dx%d  石盘 (%d,%d,%d,%d)  追踪段 %d..%d  %.2fs  P=%d"
          % (fw, fh, ax, ay, aw, ah, lo_seg, hi_seg,
             (hi_seg - lo_seg) / 60.0, a.period))

    # ------------------------------------------------ 阶段 1：帧表入内存（JPEG 压缩）
    # 起点提前到 lo_seg-P：要有 COUNT 段的那 376 帧，才能验「钥匙二」
    # （t-P 落在倒计时阶段时能不能相减，那 180 帧是白捡的覆盖率）。
    curb = load_cursor(a.cursor)
    load_lo = max(0, lo_seg - a.period)
    cap = cv2.VideoCapture(a.src)
    i = 0
    while i < load_lo:
        if not cap.grab():
            break
        i += 1
    if i < load_lo:
        print("录像没到 %d 帧，实际 %d" % (load_lo, i))
        return 1

    t_load = time.perf_counter()
    jpegs, truths = {}, {}
    why = {}
    n = 0
    while i <= hi_seg:
        ok, f = cap.read()
        if not ok:
            break
        sub = f[ay:ay + ah, ax:ax + aw]
        ok2, enc = cv2.imencode(".jpg", sub, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if ok2:
            jpegs[i] = enc
        pos, reason = find_crosshair(sub)
        why[reason] = why.get(reason, 0) + 1
        if pos is not None:
            truths[i] = (float(pos[0]), float(pos[1]))
        else:
            c = curb.get(i)
            if c is not None:
                truths[i] = (float(c[0] - ax), float(c[1] - ay))
        i += 1
        n += 1
        if a.max_frames and n >= a.max_frames:
            break
    cap.release()
    print("帧表 %d 帧  真值 %d 帧（%.0f%%）  拒因 %s  载入 %.1fs"
          % (len(jpegs), len(truths), 100.0 * len(truths) / max(1, len(jpegs)),
             why, time.perf_counter() - t_load))

    def frame(idx):
        jb = jpegs.get(idx)
        if jb is None:
            return None
        return cv2.imdecode(jb, cv2.IMREAD_COLOR)

    P = a.period
    idx_lo = min(jpegs) if jpegs else lo_seg
    idx_hi = max(jpegs) if jpegs else hi_seg

    # ------------------------------------------------ 阶段 2：A/B/C 一次流式跑完
    recs_a = []      # (idx, d_truth, d_ghost, ok_1p2p)
    pc_seg = {1: [], 2: []}
    amp = {1: {"truth": [], "ghost": [], "max": []},
           2: {"truth": [], "ghost": [], "max": []}}
    abl = {}         # P..2P 段抑制策略消融
    res = {k: {"h1": [], "h3": [], "e": []}
           for k in ("none", "ghost", "ghost110", "rand", "min2", "ghost2p", "mix")}
    res["mix"]["seg"] = []      # 0=COUNT 段 1=抹鬼影 2=双周期
    n_pc_bad = n_badgreen = 0
    t_cost = []
    vis = []
    rng = np.random.default_rng(0)
    # F：hist 带误差的衰减。① 独立加噪 σ（单帧偏差、不连锁＝乐观上界）
    # ② 自输出闭环：hist 取自己上一帧的 top-1，错一次会连锁（悲观，但这是实机口径）
    hist_noise = {}                                     # σ -> {"e": [], "seg": []}
    closed = {"e": [], "seg": [], "n_fallback": 0}
    self_out = {}                                       # idx -> 闭环本帧输出的 top-1

    recs_d = []      # tier2：t-P 落在 COUNT 段的帧 (idx, pc, truth, ghost, pk_raw, pk_抹)
    for idx in range(idx_lo, idx_hi + 1):
        truth = truths.get(idx)
        if truth is None or idx - P < idx_lo:
            continue
        cur = frame(idx)
        prev = frame(idx - P)
        if cur is None or prev is None:
            continue
        t0 = time.perf_counter()
        is_tier2 = idx < lo_seg + P     # t-P 落在 COUNT 段 → 走遮罩版对齐
        resp1, pc1 = build_resp(cur, prev, a.ksize, a.dilate,
                                a.min_valid, a.resp_min,
                                clean_count=is_tier2)
        if resp1 is None:
            if pc1 < a.resp_min:
                n_pc_bad += 1
            else:
                n_badgreen += 1
            # tier2 的失败帧也要进分母，否则「可用率」会有幸存者偏差
            if is_tier2:
                recs_d.append((idx, pc1, truth, None, None, None))
            continue

        ghost = truths.get(idx - P)
        pk_raw = extract_topk_peaks(resp1, max(a.topk, 6), a.nms)
        if not pk_raw:
            if is_tier2:
                recs_d.append((idx, pc1, truth, None, None, None))
            continue

        # ---- tier2：t-P 在 COUNT 段。真身那时静止在 seed，鬼影位置已知 → 白捡覆盖
        if is_tier2:
            pk_g = (extract_topk_peaks(
                suppress_ghost_peak(resp1, ghost, a.blank_r),
                max(a.topk, 6), a.nms) if ghost is not None else pk_raw)
            recs_d.append((idx, pc1, truth, ghost, pk_raw, pk_g))
            # 组合策略：这一段没有 2P 可用（t<2P），只能抹已知的 seed 鬼影
            e = math.hypot(pk_g[0][0] - truth[0], pk_g[0][1] - truth[1]) \
                if pk_g else 999.0
            res["mix"]["h1"].append(1.0 if e <= a.hit else 0.0)
            res["mix"]["h3"].append(1.0 if pk_g and any(
                math.hypot(p[0] - truth[0], p[1] - truth[1]) <= a.hit
                for p in pk_g[:a.topk]) else 0.0)
            res["mix"]["e"].append(e)
            res["mix"]["seg"].append(0)
            t_cost.append(time.perf_counter() - t0)
            continue

        seg_k = 1 if idx < lo_seg + 2 * P else 2
        pc_seg[seg_k].append(pc1)

        def peak_at(img, xy, r=6):
            x, y = int(xy[0]), int(xy[1])
            x0, x1 = max(0, x - r), min(img.shape[1], x + r + 1)
            y0, y1 = max(0, y - r), min(img.shape[0], y + r + 1)
            sub_ = img[y0:y1, x0:x1]
            return float(sub_.max()) if sub_.size else 0.0

        amp[seg_k]["truth"].append(peak_at(resp1, truth))
        amp[seg_k]["max"].append(float(resp1.max()))
        if ghost is not None:
            amp[seg_k]["ghost"].append(peak_at(resp1, ghost))
        d_truth = math.hypot(pk_raw[0][0] - truth[0], pk_raw[0][1] - truth[1])
        d_ghost = (math.hypot(pk_raw[0][0] - ghost[0], pk_raw[0][1] - ghost[1])
                   if ghost is not None else float("nan"))
        recs_a.append((idx, d_truth, d_ghost, truth, ghost, pk_raw))

        def record(tag, pk):
            if not pk:
                res[tag]["h1"].append(0.0)
                res[tag]["h3"].append(0.0)
                res[tag]["e"].append(999.0)
                return
            e = math.hypot(pk[0][0] - truth[0], pk[0][1] - truth[1])
            res[tag]["h1"].append(1.0 if e <= a.hit else 0.0)
            res[tag]["h3"].append(1.0 if any(
                math.hypot(p[0] - truth[0], p[1] - truth[1]) <= a.hit
                for p in pk[:a.topk]) else 0.0)
            res[tag]["e"].append(e)

        record("none", pk_raw[:a.topk])
        # ---- E：P..2P 段三种抑制策略并排（一次遍历跑完，省一次 90s 重测）
        # 动机：hist[t-P] 处鬼影 41.7 > 真身 25.8，但抹 r=65 只到 43.1%。
        # 两个候选解释 —— ① boxFilter 111 窗口把强块晕染到 ~110px，r=65 抹不干净；
        # ② 前几秒白光淡出的余晖贴在石盘中心，抹 hist[t-P] 根本抹偏了。
        # 这三种策略分别对应：只信② / 只信① / 两个都抹。
        if seg_k == 1:
            ctr = (aw / 2.0, ah / 2.0)
            for nm, m in (
                ("center120", suppress_ghost_peak(resp1, ctr, 120)),
                ("hist110", suppress_ghost_peak(resp1, ghost, 110)
                 if ghost is not None else resp1),
                ("both", suppress_ghost_peak(
                    suppress_ghost_peak(resp1, ctr, 120), ghost, 85)
                 if ghost is not None else suppress_ghost_peak(resp1, ctr, 120)),
            ):
                pk_a = extract_topk_peaks(m, 1, a.nms)
                if not pk_a:
                    continue
                e_a = math.hypot(pk_a[0][0] - truth[0], pk_a[0][1] - truth[1])
                abl.setdefault(nm, []).append(e_a)
                # 错峰落点：假峰到底是贴着中心余晖，还是贴着 hist 鬼影
                if nm == "center120" and e_a > a.hit and ghost is not None:
                    abl.setdefault("fail_dc", []).append(
                        math.hypot(pk_a[0][0] - ctr[0], pk_a[0][1] - ctr[1]))
                    abl.setdefault("fail_dh", []).append(
                        math.hypot(pk_a[0][0] - ghost[0], pk_a[0][1] - ghost[1]))
        pk_gh = None
        if ghost is not None:
            pk_gh = extract_topk_peaks(
                suppress_ghost_peak(resp1, ghost), max(a.topk, 6), a.nms)
            record("ghost", pk_gh)
            res["ghost"].setdefault("seg", []).append(seg_k)
            pk_gh2 = extract_topk_peaks(
                suppress_ghost_peak(resp1, ghost, 110), max(a.topk, 6), a.nms)
            record("ghost110", pk_gh2)
            res["ghost110"].setdefault("seg", []).append(seg_k)
            if pk_gh2:
                pk_gh = pk_gh2
            # 对照：同半径挖随机位置（多次取平均，避免单次运气）
            h1s, h3s, es = [], [], []
            for s in range(a.seeds):
                rx = float(rng.uniform(120, aw - 120))
                ry = float(rng.uniform(TOP_EXCLUDE + 10.0, ah - 120))
                pk_r = extract_topk_peaks(
                    suppress_ghost_peak(resp1, (rx, ry)), max(a.topk, 6), a.nms)
                if pk_r:
                    e = math.hypot(pk_r[0][0] - truth[0], pk_r[0][1] - truth[1])
                    h1s.append(1.0 if e <= a.hit else 0.0)
                    h3s.append(1.0 if any(
                        math.hypot(p[0] - truth[0], p[1] - truth[1]) <= a.hit
                        for p in pk_r[:a.topk]) else 0.0)
                    es.append(e)
                else:
                    h1s.append(0.0)
                    h3s.append(0.0)
                    es.append(999.0)
            res["rand"]["h1"].append(float(np.mean(h1s)))
            res["rand"]["h3"].append(float(np.mean(h3s)))
            res["rand"]["e"].append(float(np.mean(es)))

        # ---- F：hist 带误差的衰减（决定闭环能不能成立）
        # 现有 78.3% 的 hist 全是绿准心真值 = 天花板。实机 hist 是 [04] 的输出。
        # ① 独立加噪：每一帧单独偏，误差不累积 → 乐观上界
        # ② 自输出闭环：hist 用自己上一帧的 top-1 → 错一次连锁抹偏 → 悲观但真实
        if ghost is not None:
            for sig in (0, 10, 20, 30, 45):
                gxy = ghost if sig == 0 else (
                    ghost[0] + float(rng.normal(0, sig)),
                    ghost[1] + float(rng.normal(0, sig)))
                pk_s = extract_topk_peaks(
                    suppress_ghost_peak(resp1, gxy, a.blank_r), 1, a.nms)
                d_s = hist_noise.setdefault(sig, {"e": [], "seg": []})
                d_s["e"].append(
                    math.hypot(pk_s[0][0] - truth[0], pk_s[0][1] - truth[1])
                    if pk_s else 999.0)
                d_s["seg"].append(seg_k)

        g_cl = self_out.get(idx - P)
        if g_cl is None and ghost is not None:
            g_cl = ghost            # 盲区：t-P 落在 COUNT，真值兜底并单独计数
            closed["n_fallback"] += 1
        if g_cl is not None:
            pk_c = extract_topk_peaks(
                suppress_ghost_peak(resp1, g_cl, a.blank_r), max(a.topk, 6), a.nms)
            closed["e"].append(
                math.hypot(pk_c[0][0] - truth[0], pk_c[0][1] - truth[1])
                if pk_c else 999.0)
            closed["seg"].append(seg_k)
            if pk_c:                # 本帧输出就是下一轮（+P 帧）的 hist 来源
                self_out[idx] = (float(pk_c[0][0]), float(pk_c[0][1]))

        # C：双周期交叉。**只在 t-2P 仍落在追踪段内时可用**——t-2P 落在 COUNT 段
        # 时那一帧被白光遮掉大半有效区，实测那条只能到 22%，硬扩反而把 82.9% 稀释
        # 到 61.8%（已验）。所以门槛写 lo_seg，不是 idx_lo。
        if idx - 2 * P >= lo_seg:
            prev2 = frame(idx - 2 * P)
            if prev2 is not None:
                resp2, _pc2 = build_resp(cur, prev2, a.ksize, a.dilate,
                                         a.min_valid, a.resp_min)
                if resp2 is not None:
                    pk_m = extract_topk_peaks(min_valid_resp(resp1, resp2),
                                              max(a.topk, 6), a.nms)
                    record("min2", pk_m)
                    if pk_gh is not None:
                        # 同段对照：抹 hist[t-P] 比双周期更好（88.6% vs 82.9%）
                        record("ghost2p", pk_gh)
                        record("mix", pk_gh)
                    else:
                        record("mix", pk_m)
                    res["mix"]["seg"].append(2)
                    t_cost.append(time.perf_counter() - t0)
                    continue
        if pk_gh is not None:
            record("mix", pk_gh)              # t<2P 段只能抹 hist[t-P]
            res["mix"]["seg"].append(1)
        t_cost.append(time.perf_counter() - t0)
        if idx < lo_seg + 2 * P and len(recs_a) % 60 == 0 and len(vis) < 6:
            vis.append((idx, truth, ghost, pk_raw, cur.copy(),
                        np.clip(resp1 * 3.0, 0, 255).astype(np.uint8)))

    if not recs_a:
        print("没有可用帧")
        return 1

    print("\n=== 覆盖 ===")
    print("  有效帧 %d  pc<%.1f %d 帧  大片绿 %d 帧"
          % (len(recs_a), a.resp_min, n_pc_bad, n_badgreen))
    if t_cost:
        print("  单帧耗时 p50 %.1fms p90 %.1fms（含 1P+2P 两次响应图）"
              % (1000 * float(np.median(t_cost)),
                 1000 * float(np.percentile(t_cost, 90))))

    # ------------------------------------------------ A：鬼影身份判决
    dt = np.array([r[1] for r in recs_a])
    dg = np.array([r[2] for r in recs_a])
    has_g = np.isfinite(dg)
    is_truth = dt <= a.hit
    is_ghost = has_g & (~is_truth) & (dg <= GHOST_TOL)
    is_third = has_g & (~is_truth) & (~is_ghost)
    N = len(recs_a)
    print("\n=== A. top-1 峰是什么（决定抹鬼影有没有意义）===")
    print("  真身 (<=%.0fpx)        %5.1f%%  (%d)"
          % (a.hit, 100.0 * is_truth.sum() / N, int(is_truth.sum())))
    print("  鬼影 (<=%.0fpx of t-P)  %5.1f%%  (%d)   ← 假说预测这一项应该很高"
          % (GHOST_TOL, 100.0 * is_ghost.sum() / N, int(is_ghost.sum())))
    print("  第三方（岩石错位等）    %5.1f%%  (%d)"
          % (100.0 * is_third.sum() / N, int(is_third.sum())))
    if is_truth.sum() + is_ghost.sum() > 0:
        print("  失败帧里鬼影占 %.1f%%"
              % (100.0 * is_ghost.sum() / max(1, N - is_truth.sum())))
    if bool(has_g.any()):
        print("  d(top1, hist[t-P])  p10 %.0f  p50 %.0f  p90 %.0f px"
              % tuple(np.percentile(dg[has_g], [10, 50, 90])))

    # ------------------------------------------------ A2：真身自身 P 帧位移
    # 若轨迹周期恰好=P（EllipseMotion 的 ω=1.003 -> 6.264s = 376 帧），
    # 那 hist[t-P] 与 truth[t] 会重合，抹鬼影就是抹真身。这条决定 P..2P 段
    # 为什么只有 43%。
    dv_p, dv_2p, ovl = [], [], 0
    for idx in range(idx_lo + P, idx_hi + 1):
        t0_, g0 = truths.get(idx), truths.get(idx - P)
        if t0_ is None or g0 is None:
            continue
        d = math.hypot(t0_[0] - g0[0], t0_[1] - g0[1])
        if idx < lo_seg + 2 * P:
            dv_p.append(d)
        else:
            dv_2p.append(d)
        if d <= GHOST_R + 20:
            ovl += 1
    print("\n=== A2. 真身自身 P 帧位移（决定抹鬼影会不会误伤自己）===")
    for tag, arr in (("t<P..2P 段", dv_p), ("t>=2P 段", dv_2p)):
        if arr:
            v = np.array(arr)
            print("  %-12s n=%4d  p10 %3.0f  p50 %3.0f  p90 %3.0f px   "
                  "<=%dpx 占 %.0f%%"
                  % (tag, len(v), np.percentile(v, 10), np.median(v),
                     np.percentile(v, 90), GHOST_R + 20,
                     100.0 * (v <= GHOST_R + 20).mean()))
    print("  → 若 p50 接近 0，说明真身轨迹周期=P，抹 hist[t-P] 等于抹真身")

    # 绿准心自身的帧间速度：远超真身 110px/s 说明玩家在"追"，这段真值滞后于真身
    sp_p, sp_2p = [], []
    for idx in range(idx_lo + 1, idx_hi + 1):
        p1, p0 = truths.get(idx), truths.get(idx - 1)
        if p1 is None or p0 is None:
            continue
        v = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * 60.0
        (sp_p if idx < lo_seg + 2 * P else sp_2p).append(v)
    print("  绿准心帧间速度（真身 110px/s 为参照）：")
    for tag, arr in (("t<P..2P 段", sp_p), ("t>=2P 段", sp_2p)):
        if arr:
            v = np.array(arr)
            print("    %-12s n=%4d  p10 %3.0f  p50 %3.0f  p90 %3.0f px/s   "
                  ">200 占 %.0f%%"
                  % (tag, len(v), np.percentile(v, 10), np.median(v),
                     np.percentile(v, 90), 100.0 * (v > 200).mean()))

    print("  resp1 响应强度（真身 / 鬼影 / 全图最大）：")
    for k, nm in ((1, "P..2P"), (2, "t>=2P")):
        if amp[k]["truth"]:
            for key in ("truth", "ghost", "max"):
                v = np.array(amp[k][key])
                if v.size:
                    print("    %-6s %-6s p50 %5.1f  p90 %5.1f"
                          % (nm, key, float(np.median(v)),
                             float(np.percentile(v, 90))))
    print("  resp1 对齐质量 pc：")
    for k, nm in ((1, "P..2P"), (2, "t>=2P")):
        if pc_seg[k]:
            v = np.array(pc_seg[k])
            print("    %-6s n=%3d  p10 %.2f  p50 %.2f  p90 %.2f"
                  % (nm, len(v), np.percentile(v, 10), np.median(v),
                     np.percentile(v, 90)))

    # ------------------------------------------------ B/C：命中率对表
    print("\n=== B/C. 命中率对表（hit<=%.0fpx, NMS=%d）===" % (a.hit, a.nms))
    print("  %-24s %8s %8s %8s %8s" % ("策略", "top-1", "top-%d" % a.topk,
                                        "err_p50", "n"))
    for tag, name in (("none", "不抹（基线）"),
                      ("ghost", "抹 hist[t-P] r=65"),
                      ("ghost110", "抹 hist[t-P] r=110"),
                      ("rand", "抹随机位置（对照）"),
                      ("min2", "min(1P, 2P) 双周期"),
                      ("ghost2p", "t>=2P 抹鬼影（同段对照）"),
                      ("mix", "组合（三段拼接）")):
        d = res[tag]
        if not d["h1"]:
            print("  %-24s   无样本（t<2P 段没有双周期）" % name)
            continue
        print("  %-24s %7.1f%% %7.1f%% %8.1f %8d"
              % (name, 100.0 * float(np.mean(d["h1"])),
                 100.0 * float(np.mean(d["h3"])),
                 float(np.median(d["e"])), len(d["h1"])))
    print("  （rand 为 %d 个随机位置的均值；ghost 组若低于 rand，说明抹鬼影在误伤真身）"
          % a.seeds)
    for gkey, gtag in (("ghost", "r=65"), ("ghost110", "r=110")):
      if "seg" in res[gkey]:
        gs = np.array(res[gkey]["seg"])
        ge = np.array(res[gkey]["e"])
        gh1 = np.array(res[gkey]["h1"])
        for k, nm in ((1, "P..2P"), (2, "t>=2P")):
            m = gs == k
            if m.any():
                print("    抹鬼影 %-6s %-6s n=%3d  top-1 %.1f%%  err p50 %.0f  p90 %.0f"
                      % (gtag, nm, int(m.sum()), 100.0 * gh1[m].mean(),
                         float(np.median(ge[m])),
                         float(np.percentile(ge[m], 90))))
    if abl:
        print("\n=== E. P..2P 段抑制消融（同一批帧，三种策略并排）===")
        for nm, label in (("center120", "只抹中心 r=120"),
                          ("hist110", "只抹 hist[t-P] r=110"),
                          ("both", "中心120 + hist85")):
            arr = abl.get(nm)
            if arr:
                v = np.array(arr)
                print("  %-20s top-1 %.1f%%   err p50 %3.0f  p90 %3.0f   n=%d"
                      % (label, 100.0 * (v <= a.hit).mean(),
                         float(np.median(v)), float(np.percentile(v, 90)), len(v)))
        print("  对照：抹 hist[t-P] r=65 = 43.1%%（上面 ghost 段），不抹 = 37.4%%")
        if abl.get("fail_dc"):
            dc = np.array(abl["fail_dc"])
            dh = np.array(abl["fail_dh"])
            print("  只抹中心仍失败的帧（n=%d）假峰落点：" % len(dc))
            print("    距石盘中心   p10 %3.0f  p50 %3.0f  p90 %3.0f px"
                  % tuple(np.percentile(dc, [10, 50, 90])))
            print("    距 hist[t-P] p10 %3.0f  p50 %3.0f  p90 %3.0f px"
                  % tuple(np.percentile(dh, [10, 50, 90])))
            if np.median(dc) < 60:
                print("    → 假峰仍咬在中心：白光余晖假说成立，且 r=120 不够")
            elif np.median(dh) < 60:
                print("    → 假峰仍咬在 hist[t-P]：鬼影晕染没抹干净，半径要加到 ~110")
            else:
                print("    → 假峰两头都不沾：第三方源（不是余晖也不是鬼影）")

    if res["mix"]["seg"]:
        seg = np.array(res["mix"]["seg"])
        h1m = np.array(res["mix"]["h1"])
        names = {0: "COUNT 段", 1: "P..2P 抹鬼影", 2: "t>=2P 双周期"}
        print("  组合分段：")
        for k in (0, 1, 2):
            m = seg == k
            if m.any():
                print("    %-16s n=%3d  top-1 %.1f%%"
                      % (names[k], int(m.sum()), 100.0 * h1m[m].mean()))

    # ------------------------------------------------ F：hist 带误差
    print("\n=== F. hist 带误差的衰减（决定能不能闭环）===")
    print("  ① 独立加噪（每帧单独偏、不累积，乐观上界）")
    print("  %-8s %8s %8s %8s %8s" % ("σ(px)", "全段top-1", "P..2P", "t>=2P", "err_p50"))
    for sig in (0, 10, 20, 30, 45):
        d_f = hist_noise.get(sig)
        if not d_f or not d_f["e"]:
            continue
        v = np.array(d_f["e"])
        s = np.array(d_f["seg"])
        m1, m2 = s == 1, s == 2
        r1 = 100.0 * (v[m1] <= a.hit).mean() if m1.any() else float("nan")
        r2 = 100.0 * (v[m2] <= a.hit).mean() if m2.any() else float("nan")
        print("  %-8d %7.1f%% %7.1f%% %7.1f%% %8.1f"
              % (sig, 100.0 * (v <= a.hit).mean(), r1, r2,
                 float(np.median(v))))
    if closed["e"]:
        v = np.array(closed["e"])
        s = np.array(closed["seg"])
        print("  ② 自输出闭环（hist = 自己上一帧的 top-1，错一次连锁；"
              "真值兜底 %d/%d 帧）" % (closed["n_fallback"], len(v)))
        print("     全段   top-1 %6.1f%%   err p50 %5.1f"
              % (100.0 * (v <= a.hit).mean(), float(np.median(v))))
        for k, nm in ((1, "P..2P"), (2, "t>=2P")):
            m = s == k
            if m.any():
                print("     %-6s top-1 %6.1f%%   err p50 %5.1f   n=%d"
                      % (nm, 100.0 * (v[m] <= a.hit).mean(),
                         float(np.median(v[m])), int(m.sum())))
    n20 = hist_noise.get(20, {}).get("e")
    if n20:
        r20 = 100.0 * (np.array(n20) <= a.hit).mean()
        print("  判据：σ=20 独立加噪 %.1f%% → %s"
              % (r20, "闭环可行，按精简方案改 core"
                 if r20 >= 68.0 else
                 "先解决 hist 来源（用 [04] 的 LOCK/COAST 反灌）再改 core"))

    # ------------------------------------------------ D：COUNT 段（t-P 在倒计时）
    print("\n=== D. t-P 落在 COUNT 段（盲区 %d 帧）===" % a.period)
    if recs_d:
        pcs = np.array([r[1] for r in recs_d])
        okd = [r for r in recs_d if r[4] is not None]
        n_try, n_ok = len(recs_d), len(okd)
        print("  可相减帧 %d / %d（%.0f%%）  越界/大片绿 = 不可用"
              % (n_ok, n_try, 100.0 * n_ok / max(1, n_try)))
        if n_ok:
            pcv = np.array([r[1] for r in okd])
            print("  phaseCorrelate  fresp p10 %.2f  p50 %.2f  p90 %.2f"
                  % (np.percentile(pcv, 10), np.median(pcv),
                     np.percentile(pcv, 90)))
            d1 = np.array([math.hypot(r[4][0][0] - r[2][0], r[4][0][1] - r[2][1])
                           for r in okd])
            d2 = np.array([math.hypot(r[5][0][0] - r[2][0], r[5][0][1] - r[2][1])
                           for r in okd])
            print("  不抹鬼影 top-1 命中 %.1f%%   err p50 %.0fpx"
                  % (100.0 * (d1 <= a.hit).mean(), np.median(d1)))
            print("  抹 hist[t-P] top-1 命中 %.1f%%   err p50 %.0fpx"
                  % (100.0 * (d2 <= a.hit).mean(), np.median(d2)))
            # 鬼影位置是否真的都在 seed 附近（若真身 COUNT 段静止，应聚成一团）
            gd = np.array([[r[3][0], r[3][1]] for r in okd if r[3] is not None])
            if len(gd) > 20:
                print("  hist[t-P] 位置  中位 (%.0f, %.0f)  离散 p90 %.0fpx"
                      % (float(np.median(gd[:, 0])), float(np.median(gd[:, 1])),
                         float(np.percentile(
                             np.hypot(gd[:, 0] - np.median(gd[:, 0]),
                                      gd[:, 1] - np.median(gd[:, 1])), 90))))
            print("  → COUNT 相减 %s"
                  % ("对齐可用，真身信号强度见命中率"
                     if np.median(pcv) >= a.resp_min
                     else "不可用（背景对不上）"))
    else:
        print("  无样本")

    # ------------------------------------------------ 判决
    print("\n=== 判决 ===")
    base = 100.0 * float(np.mean(res["none"]["h1"])) if res["none"]["h1"] else 0.0
    gh = 100.0 * float(np.mean(res["ghost"]["h1"])) if res["ghost"]["h1"] else 0.0
    rd = 100.0 * float(np.mean(res["rand"]["h1"])) if res["rand"]["h1"] else 0.0
    m2 = 100.0 * float(np.mean(res["min2"]["h1"])) if res["min2"]["h1"] else 0.0
    print("  基线 top-1 %.1f%%  →  抹鬼影 %.1f%%  （随机挖洞对照 %.1f%%）"
          % (base, gh, rd))
    print("  双周期 min top-1 %.1f%%" % m2)
    if max(gh, m2) >= 70.0 and max(gh, m2) > rd + 8.0:
        print("  → 成立：破对称性有效，top-1 过 70%%，可以接进 [01]。")
    elif max(gh, m2) > max(base, rd) + 8.0:
        print("  → 方向对但没到家（%.1f%%）。可叠加，但不足以单独支撑 [01]，"
              "需要和别的判据组合。" % max(gh, m2))
    else:
        print("  → 不成立：抹鬼影 / 双周期都没有实质提升。竞争者是岩石错位块，"
              "整周期相减这条路的判真能力到此为止。")

    # ------------------------------------------------ 样张
    if vis:
        tiles = []
        for idx, truth, ghost, pk, bgr, ru8 in vis:
            tile = bgr.copy()
            cv2.circle(tile, (int(truth[0]), int(truth[1])), 8, (0, 255, 0), 2)
            if ghost:
                cv2.circle(tile, (int(ghost[0]), int(ghost[1])), GHOST_R,
                           (255, 0, 255), 2)
            for k, (px, py, _sc) in enumerate(pk[:3]):
                col = [(0, 0, 255), (0, 165, 255), (255, 0, 0)][k]
                cv2.circle(tile, (px, py), 26, col, 2)
                cv2.putText(tile, str(k + 1), (px + 26, py - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2)
            cv2.putText(tile, "#%d" % idx, (12, ah - 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            tiles.append(np.hstack([tile, cv2.cvtColor(ru8, cv2.COLOR_GRAY2BGR)]))
        os.makedirs(os.path.dirname(os.path.abspath(a.vis)), exist_ok=True)
        cv2.imwrite(a.vis, np.vstack(tiles))
        print("\n样张 %s（左=画面 绿圈真值 紫圈鬼影 红圈top1；右=响应图）" % a.vis)
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
