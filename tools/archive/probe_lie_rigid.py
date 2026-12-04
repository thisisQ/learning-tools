"""测谎 S2 —— A′ 判据探针：「刚性自洽性」能不能把真身从底岩里分出来。

**结论（2026-12-04，实测否定）**
-------------------------------
A′ 的假设是「真身是刚体平移的，底岩不是，所以真身那块纯平移 NCC 最高」。
离屏渲染器上量下来，事实**符号反了**，而且反过来的方向也救不了：

    lag=0.10s   真身 0.497 | 环90 0.782 | 环170 0.916   → 真身比底岩更不自洽
    lag=0.20s   真身 0.305 | 环90 0.374 | 环170 0.401   → 差距掉到 0.10 以下
    lag=0.30s+                                          → 没了

也就是说：真身内部纹理**动得比底岩更快**（折射把底岩位移了 δ，纹理速度被放大），
所以它是"最不一致"的那块，不是"最刚"的那块。物理上说得通，但**不能当检测器**：

    lag   0.05s   0.10s   0.15s
    真身全图 rank   0.939   0.931   0.911     （0=最低，勉强落在最低 6~9%）
    最低点命中      17%      0%      0%       （门槛 80%）

真身位确实在偏低那一撮里，但**全局最低点几乎从不落在它身上**——岩石里比它更不
一致的疙瘩一大把。所以「纯平移自洽性」无论取高还是取低都定位不了真身，A′ 关闭。

留这个探针是为了两件事：① 结论可复现；② 以后要试别的判据时，同一套精确真值
（离屏渲染器 + 已知中心）能直接拿来当裁判，不用再上真机赌。

---
原始设计（已证伪，保留作对照）
------------------------------
背景：`probe_lie_signal_budget.py` 把两条路钉死 —— 单帧直接找真身（贡献是 3~6px
细亮骨架，和岩石等高线同构）、短 lag 相减（背景 0.3s 自身变化 45.4 > 真身 33.9）。
当时设想剩下的物理差别只有「刚体 vs 非刚体」，于是判据取：

    NCC_best(p) = max_{|s|<=S} NCC( F_t[patch(p)], F_{t+k}[patch(p+s)] )

只跑离屏渲染器（原版 arena.frag，白形 bbox 132×130 vs 真机 131×131），因为这里
才有逐帧精确真值。`core/lie_track.py` 全程未动。

用法
----
    python tools/probes/probe_lie_rigid.py                    # 单点对比
    python tools/probes/probe_lie_rigid.py --map --grid 24    # 全图定位（较慢）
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

FPS = 60.0
V_TARGET = 110.0      # 真机下发速度（!devtest speed=110）
PATCH = 72            # 判据 patch 边长（真身 131，取盘芯）
SEARCH = 20           # 平移搜索半径（k=12 帧走 22px，够）
RINGS = (90.0, 170.0)  # 对照环半径：90 已出盘（盘半径 ~65），170 纯底岩


def load_shapes():
    import lie_arena as G
    return G.load_shapes()


def render_seq(r, shapes, seed, n, t0=3.0, c0=(300.0, 200.0), vx=V_TARGET):
    """渲一段：背景时间按 FPS 走，真身从 c0 以 vx 匀速平移。返回 [(img, cx, cy)]。"""
    import lie_arena as G

    p = G.sample_params(random.Random(seed), shapes)
    scale = float(p["level"]["scale"])
    out = []
    for i in range(n):
        p["t"] = t0 + i / FPS
        cx, cy = c0[0] + vx * i / FPS, c0[1]
        out.append((G.draw(r, p, cx, cy, scale, 0.0), cx, cy))
    return out


def ncc_best(ref, frame, x0, y0, search=SEARCH):
    """ref 在 frame 的 (x0,y0) 附近 ±search 内做纯平移匹配，返回最高 NCC。"""
    H, W = frame.shape[:2]
    side = ref.shape[0]
    xa, ya = max(0, x0 - search), max(0, y0 - search)
    xb, yb = min(W, x0 + side + search), min(H, y0 + side + search)
    big = frame[ya:yb, xa:xb]
    if big.shape[0] < side or big.shape[1] < side:
        return -1.0
    m = cv2.matchTemplate(big, ref, cv2.TM_CCOEFF_NORMED)
    return float(m.max())


def patch_at(frame, cx, cy, side=PATCH):
    H, W = frame.shape[:2]
    x0 = int(round(cx - side / 2))
    y0 = int(round(cy - side / 2))
    if x0 < 0 or y0 < 0 or x0 + side > W or y0 + side > H:
        return None, 0, 0
    return frame[y0:y0 + side, x0:x0 + side], x0, y0


def controls(cx, cy, radii=RINGS, n_ang=8):
    pts = []
    for r in radii:
        for k in range(n_ang):
            a = 2 * np.pi * k / n_ang + r * 0.01
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return pts


def run(seeds, lags, verbose=True):
    import lie_render as LR

    shapes = load_shapes()
    r = LR.ArenaRenderer()
    n = max(lags) + 2
    rows = []
    for seed in seeds:
        seq = render_seq(r, shapes, seed, n)
        for lag in lags:
            gaps, ctrl_in, ctrl_out, hi_rank, lo_rank = [], [], [], [], []
            for i in range(0, n - lag, max(1, (n - lag) // 4)):
                f0, cx, cy = seq[i]
                f1 = seq[i + lag][0]
                ref, x0, y0 = patch_at(f0, cx, cy)
                if ref is None:
                    continue
                s = ncc_best(ref, f1, x0, y0)
                if s < 0:
                    continue
                gaps.append(s)
                rings = {r_: [] for r_ in RINGS}
                for px, py in controls(cx, cy):
                    r2, u0, v0 = patch_at(f0, px, py)
                    if r2 is None:
                        continue
                    s2 = ncc_best(r2, f1, u0, v0)
                    if s2 < 0:
                        continue
                    d = float(np.hypot(px - cx, py - cy))
                    rings[min(RINGS, key=lambda z: abs(z - d))].append(s2)
                for r_, arr in rings.items():
                    if not arr:
                        continue
                    (ctrl_in if abs(r_ - RINGS[0]) < 1 else ctrl_out).append(
                        float(np.mean(arr)))
                allv = gaps[-1:] + [v for a in rings.values() for v in a]
                if len(allv) > 3:
                    hi_rank.append(float(np.mean([v <= s + 1e-9 for v in allv])))
                    lo_rank.append(float(np.mean([v >= s - 1e-9 for v in allv])))
            if not gaps:
                continue
            rows.append(dict(seed=seed, lag=lag, sec=lag / FPS,
                             target=float(np.mean(gaps)),
                             ctrl_in=float(np.mean(ctrl_in)) if ctrl_in else float("nan"),
                             ctrl_out=float(np.mean(ctrl_out)) if ctrl_out else float("nan"),
                             hi=float(np.mean(hi_rank)) if hi_rank else float("nan"),
                             lo=float(np.mean(lo_rank)) if lo_rank else float("nan"),
                             n=len(gaps)))
    r.close()
    if verbose and rows:
        print("\n%5s %4s %6s %9s %9s %10s %8s %8s %5s"
              % ("seed", "lag", "sec", "真身NCC", "环90", "环170", "排最高", "排最低", "n"))
        for x in rows:
            print("%5d %4d %6.2f %9.3f %9.3f %10.3f %7.0f%% %7.0f%% %5d"
                  % (x["seed"], x["lag"], x["sec"], x["target"], x["ctrl_in"],
                     x["ctrl_out"], 100 * x["hi"], 100 * x["lo"], x["n"]))
        agg = {}
        for x in rows:
            agg.setdefault(x["lag"], []).append(x)
        print("\n汇总（跨 seed 平均）：")
        for lag, xs in sorted(agg.items()):
            t = np.mean([y["target"] for y in xs])
            ci = np.nanmean([y["ctrl_in"] for y in xs])
            co = np.nanmean([y["ctrl_out"] for y in xs])
            hi = np.nanmean([y["hi"] for y in xs])
            lo = np.nanmean([y["lo"] for y in xs])
            print("  lag=%2d (%.2fs)  真身 %.3f | 环90 %.3f | 环170 %.3f"
                  "  | 排最高 %.0f%% 排最低 %.0f%%"
                  % (lag, lag / FPS, t, ci, co, 100 * hi, 100 * lo))
        print("\n判据过关（任一侧都行）：真身与两侧对照差 >= 0.10，且 排最高或排最低 >= 80%")
    return rows


def run_map(seeds, lags, grid=24, verbose=True):
    """全图定位测试：把 NCC_best 铺满整块画布，看真身位**全局排名**。

    单点对比只能说明「真身那块不一样」，能不能用取决于：它在全图里是不是
    稳定落在最低的那一小撮。排名进不了前 2%，这个判据就没法当检测器。
    """
    import lie_render as LR

    shapes = load_shapes()
    r = LR.ArenaRenderer()
    n = max(lags) * 3 + 2          # 每个 lag 至少 3 个采样点，不然统计没意义
    rows = []
    for seed in seeds:
        seq = render_seq(r, shapes, seed, n)
        H, W = seq[0][0].shape[:2]
        xs = list(range(PATCH // 2, W - PATCH // 2, grid))
        ys = list(range(PATCH // 2, H - PATCH // 2, grid))
        for lag in lags:
            ranks, hit = [], []
            for i in range(1, n - lag, max(1, (n - lag) // 3)):
                f0, cx, cy = seq[i]
                f1 = seq[i + lag][0]
                vals = []
                for gy in ys:
                    for gx in xs:
                        ref, x0, y0 = patch_at(f0, gx, gy)
                        if ref is None:
                            continue
                        s = ncc_best(ref, f1, x0, y0)
                        if s >= 0:
                            vals.append((s, gx, gy))
                if len(vals) < 50:
                    continue
                vals.sort()
                tv, tx, ty = min(vals, key=lambda v: (v[1] - cx) ** 2 + (v[2] - cy) ** 2)
                rk = 1.0 - float(np.mean([v[0] <= tv + 1e-9 for v in vals]))
                ranks.append(rk)          # 0 = 最低（想要的），1 = 最高
                lo, lx, ly = vals[0]
                hit.append(float(np.hypot(lx - cx, ly - cy) <= 40))
            if ranks:
                rows.append(dict(seed=seed, lag=lag, sec=lag / FPS,
                                 rank=float(np.mean(ranks)),
                                 hit=float(np.mean(hit)), n=len(ranks)))
    r.close()
    if verbose and rows:
        print("\n全图定位（越低越好；rank=0 表示真身位是全图 NCC 最低）")
        print("%5s %4s %6s %10s %10s %5s"
              % ("seed", "lag", "sec", "真身rank", "最低点命中", "n"))
        for x in rows:
            print("%5d %4d %6.2f %10.3f %9.0f%% %5d"
                  % (x["seed"], x["lag"], x["sec"], x["rank"],
                     100 * x["hit"], x["n"]))
        agg = {}
        for x in rows:
            agg.setdefault(x["lag"], []).append(x)
        print("")
        for lag, xs in sorted(agg.items()):
            print("  lag=%2d (%.2fs)  真身rank %.3f  最低点命中 %.0f%%"
                  % (lag, lag / FPS, np.mean([y["rank"] for y in xs]),
                     100 * np.mean([y["hit"] for y in xs])))
        print("\n可用门槛：rank <= 0.02（前 2%）且 最低点命中 >= 80%")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="刚性自洽性判据探针（只跑离屏渲染器）")
    ap.add_argument("--seed", type=int, action="append", default=None)
    ap.add_argument("--lags", type=int, action="append", default=None)
    ap.add_argument("--map", action="store_true", help="跑全图定位测试（较慢）")
    ap.add_argument("--grid", type=int, default=24, help="全图网格步长")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args(argv)
    seeds = a.seed or [0, 1, 7]
    lags = a.lags or [6, 12, 18, 24]
    run(seeds, lags)
    if a.map:
        run_map(seeds, a.lags or [3, 6, 9, 12], grid=a.grid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
