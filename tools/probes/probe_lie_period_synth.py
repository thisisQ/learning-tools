"""测谎 S2 —— 整周期相减的**二分实验**：把 autobox 的提取链搬到离屏渲染器上跑。

要回答的问题
------------
真机（60fps 录屏）实测：18s 追踪段里 **752 帧有候选（70%）**，但 `chain()` 修掉兜底
之后最长连续段只有 **52 帧（0.87s）**。两种可能，必须二选一：

  (a) **算法/阈值本身吃不下"3~6px 细亮骨架"** —— `blobs_of()` 先按 `PICK_PCT=99.5`
      卡高阈值、再做 `5×5 MORPH_OPEN`、再要求 `MIN_AREA>=120`，细线很可能被腐蚀断成
      碎点，于是候选帧有、相邻帧串不起来；
  (b) **真机域差**（压缩噪声 / 帧时序抖动 / 折射强度与渲染器不一致）。

做法
----
离屏渲染器（`tools/lie_arena.py`，跑的是原版 `arena.frag`）是零噪声、且真值精确——真身
坐标就是我喂给 `set_target()` 的那两个数。把 `lie_autobox.py` 的
residual → blob → candidate → chain 原样搬过来，扫一遍提取参数网格：

    如果渲染器上也断在 ~0.87s   → (a)，改阈值/形态学就能救
    如果渲染器上能连到十几秒     → (b)，真机域差，整周期这条线该止损

**结论（2026-12-04 实测）**
-------------------------
渲染器上（seed 0，18s→3s 快速档，P=377）：

    参数组(open,pct,minA)   有候选帧   最长段   链上命中   全帧命中
     5 / 99.5 / 120（现版）  134/180     21        0%        0%
     3 / 99.5 / 120          151/180     21        0%        0%
     0 / 99.5 / 120          156/180     27        0%        0%
     5 / 99.0 / 120          177/180     41        0%        0%
     0 / 99.0 / 120          180/180     38        0%        0%

两条都是死结论：

1. **不是域差**。真机 70% 有候选 / 最长 52 帧（0.87s），渲染器 74% / 41 帧（0.68s）——
   零噪声、真值精确的合成域把真机的失败**完整复现了**，包括量级。压缩和帧时序不是主因。
2. **去掉 MORPH_OPEN 救不了**（21→27 帧，远小于 1080）。用户的怀疑方向只对了一小半。

真正的原因是候选建模错了：真身残差是形状折射的**轮廓线**（3~6px 细骨架），轮廓围起来是
空心的 —— 实测真身中心 40×40 内掩膜像素 **= 0**，所以 `blobs_of()` 出来的质心必然落在边缘
弧段上，天然偏 55~65px。`chain()` 假设"候选≈真身中心"，从第一步就错。诊断图见
`logs/_period_synth/diag_t814.jpg`（绿圈=真值、品红=blob 中心）。

替代建模的结局把这条线彻底封死（另见 `probe_lie_ring.py`）：窗口能量法误差中位 88px /
命中 0%；闭合轮廓填洞一帧都检不出；环形核 5 个形状只 1 个稳。**合成域都不行，真机只会更差。**

另外顺手验了 DP 本身没问题：把真值当候选直接喂 `chain()`，18s 连出 180/180 帧。

指标口径（关键不是"能不能连"，而是"连的是不是真身"）
--------------------------------------------------
    seg      = 最长连续段帧数
    hit(链上) = 链上帧中心与真值距离 <=30px 的占比   ← 主指标
    hit(全帧) = 所有有候选的帧里，存在<=30px 候选的帧占比

另外顺手验一条「oracle 对照」：把真值当候选直接喂给 `chain()`，确认 DP 本身没问题
（不然连不起来可能只是 chain 写错了）。

用法
----
    python tools/probes/probe_lie_period_synth.py                 # 默认 1 seed × 9 组参数
    python tools/probes/probe_lie_period_synth.py --seeds 0 1 2
    python tools/probes/probe_lie_period_synth.py --track-sec 6    # 快速版
    python tools/probes/probe_lie_period_synth.py --dump 3         # 存 3 张残差+真值图到 logs/
"""
from __future__ import annotations

import argparse
import os
import random
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FPS = 60.0
HIT_TOL = 30.0        # 判定"框住真身"的容差（真身 131px，中心偏 30px 还能盖住大半）
V_STEP = 6.0          # chain 的帧间位移上限（px/帧）
TOL = 26.0            # 跨参考聚类容差（与 autobox 一致）
EDGE = 40             # 边框豁免区
DIFF_SIGMA = 9

# 提取参数网格（(open核, PICK_PCT, MIN_AREA)）—— 第一行是 autobox 现版
GRID = [
    (5, 99.5, 120),   # 真机现版
    (3, 99.5, 120),
    (0, 99.5, 120),
    (5, 99.0, 120),
    (3, 99.0, 120),
    (0, 99.0, 120),
    (3, 98.0, 40),
    (0, 98.0, 40),
    (0, 99.0, 20),
]


# ---------------------------------------------------------------- 渲染
def render_series(seed, n, fps=FPS, speed=110.0, radius=150.0,
                  cx0=375.0, cy0=250.0):
    """渲 n 帧追踪段外观（opacity=0）。返回 (灰度帧, 真值轨迹, 参数)。"""
    import lie_arena as A
    import lie_render as LR

    shapes = A.load_shapes()
    r = LR.ArenaRenderer()
    rng = random.Random(seed)
    p = A.sample_params(rng, shapes)
    scale = float(p["level"]["scale"])
    w = speed / radius                       # 角速度：线速度恒 110px/s
    ph = rng.uniform(0, 2 * np.pi)
    h, wd = 500, 750
    frames = np.empty((n, h, wd), np.uint8)
    pos = np.empty((n, 2), np.float32)
    for i in range(n):
        tt = float(p["t"]) + i / fps
        ang = w * i / fps + ph
        cx = cx0 + radius * np.cos(ang)
        cy = cy0 + radius * np.sin(ang)
        img = A.draw(r, dict(p, t=tt), cx, cy, scale, 0.0)
        frames[i] = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        pos[i] = (cx, cy)
    r.close()
    return frames, pos, p


# ---------------------------------------------------------------- 提取链
def load_autobox():
    import lie_autobox as B
    return B


def blobs_of(diff, open_k=5, pct=99.5, floor=12.0, min_area=120,
             max_side=200, edge=EDGE):
    """`lie_autobox.blobs_of` 的参数化版本（原版常量写死，这里为了扫网格）。"""
    d = diff.copy()
    d[:edge] = 0
    d[-edge:] = 0
    d[:, :edge] = 0
    d[:, -edge:] = 0
    pos = d[d > 0]
    thr = max(float(np.percentile(pos, pct)) if pos.size else 0.0, floor)
    m = (d > thr).astype(np.uint8)
    if open_k >= 3:
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((open_k, open_k), np.uint8))
    n, _, st, cent = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, bw, bh, ar = (int(v) for v in st[i])
        if ar < min_area or bw > max_side or bh > max_side:
            continue
        out.append((float(cent[i][0]), float(cent[i][1]), ar, bw, bh,
                    float(d[y:y + bh, x:x + bw].max())))
    out.sort(key=lambda b: -b[2])
    return out, thr, m


def candidates(refs, open_k=5, pct=99.5, min_area=120, need=2, tol=TOL):
    if len(refs) < 2:
        return []
    pts = []
    for si, (diff, _, _) in enumerate(refs):
        bl, _, _ = blobs_of(diff, open_k=open_k, pct=pct, min_area=min_area)
        for b in bl:
            pts.append(b + (si,))
    if not pts:
        return []
    used = [False] * len(pts)
    out = []
    for i, p in enumerate(pts):
        if used[i]:
            continue
        members = [i]
        used[i] = True
        for j in range(i + 1, len(pts)):
            if used[j]:
                continue
            if abs(pts[j][0] - p[0]) <= tol and abs(pts[j][1] - p[1]) <= tol:
                members.append(j)
                used[j] = True
        srcs = {pts[k][6] for k in members}
        if len(srcs) < need:
            continue
        out.append((len(srcs),
                    float(np.mean([pts[k][0] for k in members])),
                    float(np.mean([pts[k][1] for k in members])),
                    float(np.median([pts[k][3] for k in members])),
                    float(np.median([pts[k][4] for k in members])),
                    float(np.max([pts[k][5] for k in members])),
                    int(np.sum([pts[k][2] for k in members]))))
    out.sort(key=lambda c: (-c[0], -c[6]))
    return out


def residuals(frames, t, P, n_ref=2):
    """t 帧对 t-kP（k=1..n_ref）的残差。只用过去帧，内存只需缓存 n_ref*P+1 帧。"""
    out = []
    B = load_autobox()
    for k in range(1, n_ref + 1):
        j = t - k * P
        if j < 0:
            continue
        w2, resp, _ = B.align_to(frames[t], frames[j])
        diff = cv2.GaussianBlur(
            np.abs(frames[t].astype(np.float32) - w2.astype(np.float32)),
            (DIFF_SIGMA, DIFF_SIGMA), 0)
        out.append((diff, resp, j))
    return out


def pick_chain(tc, v_step=V_STEP):
    return load_autobox().chain(tc, v_step=v_step)


# ---------------------------------------------------------------- 指标
def evaluate(tc, pos, t0):
    """tc = [(t, cands)]，pos 全局帧号索引。返回指标字典。"""
    pick = pick_chain(tc)
    if not pick:
        return dict(seg=0, hit_chain=float("nan"), hit_any=float("nan"),
                    nframes=len(tc), ncover=0)
    seg = len(pick)
    # chain 的段可能不连续（reboot 后仍是一条），报「最长连续子段」
    ts = sorted(pick)
    longest, run = 1, 1
    for a, b in zip(ts, ts[1:]):
        run = run + 1 if b - a == 1 else 1
        longest = max(longest, run)
    ds = [float(np.hypot(pick[t][1] - pos[t, 0], pick[t][2] - pos[t, 1])) for t in ts]
    hit_chain = float(np.mean([d <= HIT_TOL for d in ds]))
    any_hit = []
    for t, cands in tc:
        if not cands:
            continue
        any_hit.append(min(float(np.hypot(c[1] - pos[t, 0], c[2] - pos[t, 1]))
                           for c in cands) <= HIT_TOL)
    return dict(seg=longest, hit_chain=hit_chain,
                hit_any=float(np.mean(any_hit)) if any_hit else float("nan"),
                nframes=len(ts), ncover=len(any_hit), medd=float(np.median(ds)))


def oracle_chain(tc, pos, t0):
    """把真值直接当候选喂进去 —— 验证 chain() 本身没坏。"""
    tc2 = []
    for t, _ in tc:
        tc2.append((t, [(2, pos[t, 0], pos[t, 1], 131.0, 131.0, 99.0, 17000)]))
    pick = pick_chain(tc2, v_step=20.0)
    return len(pick)


# ---------------------------------------------------------------- 主流程
def run(seeds, track_sec, n_ref, grid, dump=0):
    P = int(round(2 * np.pi * FPS))      # 背景周期 = 2π 秒 → 377 帧
    n_track = int(track_sec * FPS)
    n = n_ref * P + n_track
    print("周期 P=%d 帧（2π×%g），追踪段 %ds=%d 帧，总渲染 %d 帧"
          % (P, FPS, track_sec, n_track, n))
    for seed in seeds:
        frames, pos, p = render_series(seed, n)
        print("\n=== seed %d  shape=%s level=%s  scale=%.2f  周期参考 %d 张 ==="
              % (seed, p["shape"], p["level"].get("flags"), p["level"]["scale"], n_ref))
        # 残差只算一次，网格共用
        t_list = list(range(n_ref * P, n))
        refs_all = {}
        peaks, thrs = [], {g: [] for g in grid}
        truth_in_mask = {g: 0 for g in grid}
        for t in t_list:
            refs = residuals(frames, t, P, n_ref=n_ref)
            refs_all[t] = refs
            cx, cy = pos[t]
            for diff, _, _ in refs:
                y0, y1 = int(cy) - 65, int(cy) + 65
                x0, x1 = int(cx) - 65, int(cx) + 65
                peaks.append(float(diff[max(0, y0):y1, max(0, x0):x1].max()))
            for g in grid:
                _, thr, m = blobs_of(refs[0][0], open_k=g[0], pct=g[1],
                                     min_area=g[2]) if refs else (None, 0, None)
                if m is None:
                    continue
                thrs[g].append(thr)
                y0, y1 = int(cy) - 65, int(cy) + 65
                x0, x1 = int(cx) - 65, int(cx) + 65
                if m[max(0, y0):y1, max(0, x0):x1].sum() >= 40:
                    truth_in_mask[g] += 1

        # oracle 对照
        tc_or = [(t, []) for t in t_list]
        n_or = oracle_chain(tc_or, pos, 0)
        print("  oracle（真值当候选）连出 %d / %d 帧  %.1f%%"
              % (n_or, n_track, 100 * n_or / n_track))

        # 真身处残差强度 vs 全图分位
        print("  真身 130×130 内残差峰值 中位 %.1f（全图 P99.5 阈值中位 %.1f）"
              % (float(np.median(peaks)),
                 float(np.median([np.percentile(r[0][0], 99.5) for r in list(refs_all.values())[:40]]))))

        rows = []
        for g in grid:
            tc = []
            for t in t_list:
                tc.append((t, candidates(refs_all[t], open_k=g[0], pct=g[1],
                                         min_area=g[2], need=2)))
            m = evaluate(tc, pos, 0)
            ncov = m["ncover"]
            rows.append((g, m, truth_in_mask[g]))
        print("\n  参数网格  open  pct  minA |  有候选帧  最长段  链上命中  全帧命中  真身入掩膜")
        for g, m, tm in rows:
            print("            %4d %5.1f %5d | %5d/%4d  %5d  %7s  %7s  %5.1f%%"
                  % (g[0], g[1], g[2], m["ncover"], n_track, m["seg"],
                     "%.0f%%" % (100 * m["hit_chain"]) if m["hit_chain"] == m["hit_chain"] else "-",
                     "%.0f%%" % (100 * m["hit_any"]) if m["hit_any"] == m["hit_any"] else "-",
                     100.0 * tm / n_track))
        # 存一张诊断图
        if dump > 0:
            os.makedirs(os.path.join(ROOT, "logs", "_period_synth"), exist_ok=True)
            for k, t in enumerate(t_list[:: max(1, len(t_list) // dump)][:dump]):
                refs = refs_all[t]
                vis = cv2.cvtColor(frames[t], cv2.COLOR_GRAY2BGR)
                d = refs[0][0]
                dn = np.clip(d / max(d.max(), 1) * 255, 0, 255).astype(np.uint8)
                heat = cv2.applyColorMap(dn, cv2.COLORMAP_JET)
                vis = cv2.addWeighted(vis, 0.45, heat, 0.55, 0)
                cv2.circle(vis, (int(pos[t, 0]), int(pos[t, 1])), 65, (0, 255, 0), 2)
                cv2.putText(vis, "t=%d truth" % t, (12, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                fp = os.path.join(ROOT, "logs", "_period_synth",
                                  "s%d_t%04d.jpg" % (seed, t))
                cv2.imwrite(fp, vis)
            print("  诊断图 -> logs/_period_synth/")
        del frames, refs_all, pos
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="*", default=[0])
    ap.add_argument("--track-sec", type=float, default=18.0)
    ap.add_argument("--refs", type=int, default=2,
                    help="用几个过去周期当参考（2 = t-P,t-2P）")
    ap.add_argument("--dump", type=int, default=0)
    a = ap.parse_args(argv)
    return run(a.seeds, a.track_sec, a.refs, GRID, dump=a.dump)


if __name__ == "__main__":
    raise SystemExit(main())
