# -*- coding: utf-8 -*-
"""空间分辨率扫描：ksize / nms_r / blank_r 三参数同步下调 + edge_margin 扫档。

问题
----
第 22 局实机帧证明：`topk` 3->12 真身进候选比例一点不涨（72.8% 恒定），
真正抹掉真身的是 `nms_r=120`，而它被 `boxFilter(ksize=111)` 的 ~110px 晕染半径
绑死。物理含义：真身与水波折射像相距 <110px 时，残差图里分不开。

做法（纯只读，不改业务代码）
--------------------------
A) rec_success（60fps 完整帧 + 鼠标真值）跑**全链**，三组参数对照：

   | 组 | ksize | nms_r | blank_r | 分辨率 |
   |----|-------|-------|---------|--------|
   | 现役 | 111 | 120 | 110 | ~110px |
   | A  |  91 | 100 |  90 | ~90px  |
   | B  |  71 |  80 |  70 | ~70px  |

   指标：覆盖 / err50 / @40 / @55 / 全段@55 / 三段 / 帧均峰数 / 真身进top3。

B) 现役参数下把 `edge_margin` 扫 55 / 70 / 75，看 `(694,56)` 那只边缘假峰是否
   能切干净，以及真值贴边帧会被误伤多少（真值 x 最小到 53）。

C) 第 22 局实机帧（无真值、无绿准心路标）跑同一批参数，只看候选分布：
   帧均峰数 / 零点帧 / 峰分 p50 / 贴边峰数 / 盘外峰数 —— 判断 ksize 缩小后
   水波与岩石底噪会不会炸出一堆假峰。

用法
----
python tools/lie/probe_res_scan.py                # 全部
python tools/lie/probe_res_scan.py --skip-live    # 只跑 rec_success
"""

import argparse
import os
import re
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie.beam import BeamFilter              # noqa: E402
from core.lie.detector import DiscMatchDetector   # noqa: E402
from core.lie.pipeline import ContinuityScorer    # noqa: E402
from core.lie.stabilizer import Stabilizer        # noqa: E402
from core.lie.tracker import DiscTracker2         # noqa: E402

P_FRAMES = 376
FPS = 59.9
LO, HI = 376, 1460
FRAME_RE = re.compile(r"^(\d+)_([\d.]+)\.jpg$")

# (标签, ksize, nms_r, blank_r)
GROUPS = [
    ("现役 111/120/110", 111, 120, 110),
    ("A 91/100/90",       91, 100,  90),
    ("B 71/80/70",        71,  80,  70),
]


def make_det(ksize, nms_r, blank_r, edge_margin, top_margin=None):
    """构造 detector；`top_margin` 非空时把顶部禁峰加深成非对称（只读探针用）。"""
    det = DiscMatchDetector(period=P_FRAMES, ksize=ksize, nms_r=nms_r,
                            blank_r=blank_r, resp_min=0.5,
                            edge_margin=edge_margin)
    if top_margin is not None:
        def _peaks(resp, _d=det, top=int(top_margin)):
            work = resp.copy()
            e = _d.edge_margin
            work[:, :e] = 0.0
            work[:, -e:] = 0.0
            work[-e:, :] = 0.0
            work[:top, :] = 0.0          # 顶部用更大的 top
            out = []
            for _ in range(_d.topk):
                _, sc, _, loc = cv2.minMaxLoc(work)
                if not np.isfinite(sc) or sc <= 0.0:
                    break
                px, py = int(loc[0]), int(loc[1])
                out.append((px, py, float(sc)))
                cv2.circle(work, (px, py), _d.nms_r, -1.0, -1)
            return out
        det._peaks = _peaks
    return det


# ---------------------------------------------------------------- rec_success
def run_truth(ksize, nms_r, blank_r, edge_margin, cross, gray, tx, ty, has,
              top_margin=None):
    """全链跑一遍 rec_success，返回命中率与候选统计。"""
    det = make_det(ksize, nms_r, blank_r, edge_margin, top_margin)
    trk, stb, beam = DiscTracker2(), Stabilizer(), BeamFilter()
    sc = ContinuityScorer()
    chosen = {}
    ranks, npk = [], []
    for i in range(len(gray)):
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        stb.step(bgr)
        cands = det.detect(bgr, i / FPS)
        if LO <= i <= HI and has[i]:
            r = 0
            for j, (px, py, _s) in enumerate(det.last_peaks or [], 1):
                if np.hypot(px - tx[i], py - ty[i]) <= 40:
                    r = j
                    break
            ranks.append(r)
            npk.append(len(det.last_peaks or []))
        ts = trk.update(i / FPS, bgr, cands, stb)
        best = sc(ts, i / FPS)
        lock = beam.update(i / FPS, best, stb)
        if lock is not None and lock.mode != "LOST":
            chosen[i] = (lock.x, lock.y)
            det.feed_lock((lock.x, lock.y))

    idx = [i for i in range(LO, HI + 1) if i in chosen]
    tot = int(has[LO:HI + 1].sum())
    if not idx:
        return None
    e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i]) for i in idx])
    # 分段（相对 TRACK 起点 = LO 帧）
    seg, seg_n = {}, {}
    for lo, hi, tag in [(0, P_FRAMES, "0..1P"),
                        (P_FRAMES, 2 * P_FRAMES, "1P..2P"),
                        (2 * P_FRAMES, 10 ** 9, ">=2P")]:
        sel = [k for k, i in enumerate(idx) if lo <= i - LO < hi]
        seg[tag] = (100.0 * (e[sel] <= 55).mean()) if sel else float("nan")
        seg_n[tag] = len(sel)
    rk = np.array(ranks)
    return dict(cov=100.0 * len(idx) / tot, e50=np.median(e),
                a40=100 * (e <= 40).mean(), a55=100 * (e <= 55).mean(),
                full=100.0 * (e <= 55).sum() / tot, seg=seg, seg_n=seg_n,
                in3=100.0 * (rk > 0).mean(), top1=100.0 * (rk == 1).mean(),
                zero=100.0 * (np.array(npk) == 0).mean(),
                npk=float(np.mean(npk)))


# ---------------------------------------------------------------- 实机帧
def run_live(d, ksize, nms_r, blank_r, edge_margin, cx=387.0, cy=262.0):
    """只跑 [01]（不需要 tracker/beam），看候选分布。"""
    frames = []
    for name in os.listdir(d):
        m = FRAME_RE.match(name)
        if m:
            frames.append((int(m.group(1)), float(m.group(2)), name))
    if not frames:
        return None
    frames.sort()
    det = DiscMatchDetector(period_sec=6.2667, ksize=ksize, nms_r=nms_r,
                            blank_r=blank_r, resp_min=0.5,
                            edge_margin=edge_margin)
    npk, tops, edges, out_disc, zero = [], [], [], [], 0
    for _n, t, name in frames:
        img = cv2.imread(os.path.join(d, name), cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            continue
        det.detect(img, t)
        pk = det.last_peaks or []
        npk.append(len(pk))
        if not pk:
            zero += 1
            continue
        tops.append(pk[0][2])
        e = min(min(px, py, img.shape[1] - 1 - px, img.shape[0] - 1 - py)
                for px, py, _s in pk)
        edges.append(1 if min(min(px, py, img.shape[1] - 1 - px,
                                 img.shape[0] - 1 - py) for px, py, _s in pk) < 100
                     else 0)
        out_disc.append(sum(1 for px, py, _s in pk
                            if np.hypot(px - cx, py - cy) > 220))
    n = len(npk)
    if not n:
        return None
    return dict(n=n, npk=float(np.mean(npk)),
                zero=100.0 * zero / n,
                top50=float(np.median(tops)) if tops else 0.0,
                topmax=float(max(tops)) if tops else 0.0,
                edge=100.0 * np.mean(edges) if edges else 0.0,
                outd=float(np.mean(out_disc)) if out_disc else 0.0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--truth-dir", default="logs/rec_success")
    ap.add_argument("--live-dir", default="logs/live22/rec_105419")
    ap.add_argument("--skip-live", action="store_true")
    ap.add_argument("--skip-truth", action="store_true")
    ap.add_argument("--mode", default="all",
                    choices=["all", "groups", "edge", "edge2", "live"])
    a = ap.parse_args()

    cross = gray = tx = ty = has = None
    if not a.skip_truth:
        D = a.truth_dir
        cross = np.load(D + "/judge_cross_1544_3004.npy")
        gray = np.load(D + "/judge_gray_1544_3004.npy")
        tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
        has = cross[:, 0] > 0
        print("rec_success: 帧 %d 真值可用 %d" % (len(gray), has.sum()))

    # ---- B0：真值贴边分布（决定 edge_margin 能切多深）
    if has is not None:
        sel = [i for i in range(LO, HI + 1) if has[i]]
        d_edge = np.array([min(tx[i], ty[i], 750 - tx[i], 500 - ty[i]) for i in sel])
        print("\n真值到画面边界距离（x 750 / y 500 的弹窗坐标）")
        print("  p01 %.0f  p05 %.0f  p50 %.0f" % tuple(
            np.percentile(d_edge, [1, 5, 50])))
        for m in (55, 70, 75, 90):
            print("  < %2dpx 的帧占 %.2f%%" % (m, 100.0 * (d_edge < m).mean()))

    # ---- A：三组参数全链
    if gray is not None and a.mode in ("all", "groups"):
        print("\n[rec_success] 三组空间分辨率（全链 + 现役 scoring）")
        print("%-18s %6s %6s %6s %6s %7s %8s %8s %8s %6s %6s"
              % ("组", "覆盖", "err50", "@40", "@55", "全段55",
                 "0..1P", "1P..2P", ">=2P", "进top3", "排1"))
        for tag, ks, nms, br in GROUPS:
            r = run_truth(ks, nms, br, 55, cross, gray, tx, ty, has)
            print("%-18s %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %7.1f%% %7.1f%% %7.1f%% %5.0f%% %5.0f%%"
                  % (tag, r["cov"], r["e50"], r["a40"], r["a55"], r["full"],
                     r["seg"]["0..1P"], r["seg"]["1P..2P"], r["seg"][">=2P"],
                     r["in3"], r["top1"]))

    # ---- B：edge_margin 扫档
    if gray is not None and a.mode in ("all", "edge"):
        print("\n[rec_success] edge_margin 扫档（现役 111/120/110 不变）")
        print("%-10s %6s %6s %6s %6s %7s %10s %10s %10s"
              % ("edge", "覆盖", "err50", "@40", "@55", "全段55",
                 "0..1P(n)", "1P..2P(n)", ">=2P(n)"))
        for em in (55, 70, 75):
            r = run_truth(111, 120, 110, em, cross, gray, tx, ty, has)
            g, gn = r["seg"], r["seg_n"]
            print("%-10d %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %6.1f%%(%3d) %6.1f%%(%3d) %6.1f%%(%3d)"
                  % (em, r["cov"], r["e50"], r["a40"], r["a55"], r["full"],
                     g["0..1P"], gn["0..1P"], g["1P..2P"], gn["1P..2P"],
                     g[">=2P"], gn[">=2P"]))

    # ---- B2：非对称边缘（顶部加深，其余 55）
    if gray is not None and a.mode in ("all", "edge", "edge2"):
        print("\n[rec_success] 非对称边缘：顶部单独加深，左右/底部保持 55")
        print("  真值实测 y 最小 81、y 最大 443、x 最小 53 → 顶部可加深，底部/左右不能动")
        print("%-16s %6s %6s %6s %6s %7s %10s %10s %10s"
              % ("顶/其余", "覆盖", "err50", "@40", "@55", "全段55",
                 "0..1P(n)", "1P..2P(n)", ">=2P(n)"))
        for top in (55, 65, 70, 75, 80):
            r = run_truth(111, 120, 110, 55, cross, gray, tx, ty, has,
                          top_margin=top)
            g, gn = r["seg"], r["seg_n"]
            print("%-16s %5.1f%% %6.1f %5.1f%% %5.1f%% %6.1f%% %6.1f%%(%3d) %6.1f%%(%3d) %6.1f%%(%3d)"
                  % ("%d/55" % top, r["cov"], r["e50"], r["a40"], r["a55"],
                     r["full"], g["0..1P"], gn["0..1P"], g["1P..2P"],
                     gn["1P..2P"], g[">=2P"], gn[">=2P"]))

    # ---- C：实机帧候选分布
    if a.mode in ("all", "live") and not a.skip_live and os.path.isdir(a.live_dir):
        print("\n[live22 实机帧，无真值] 候选分布（岩盘中心按真值 (387,262)）")
        print("%-18s %5s %7s %7s %7s %7s %7s %7s"
              % ("组", "帧", "帧均峰", "零点%", "峰分p50", "峰分max", "贴边%", "盘外峰"))
        for tag, ks, nms, br in GROUPS:
            r = run_live(a.live_dir, ks, nms, br, 55)
            if r is None:
                continue
            print("%-18s %5d %7.2f %6.1f%% %7.1f %7.1f %6.1f%% %7.2f"
                  % (tag, r["n"], r["npk"], r["zero"], r["top50"],
                     r["topmax"], r["edge"], r["outd"]))
        print("\n[过滤提示] 贴边% = 最近峰距边界 <100px 的帧占比；"
              "盘外峰 = 距盘心 >220px 的峰个数（帧均）")

        # 边缘环带诊断：55~70px 这一圈到底有多少峰、强不强、在哪儿
        print("\n[live22] 现役参数 margin=55 下，峰按「距边界距离」分桶"
              "（这就是 margin 70 会切掉的东西）")
        frames = []
        for name in os.listdir(a.live_dir):
            m = FRAME_RE.match(name)
            if m:
                frames.append((int(m.group(1)), float(m.group(2)), name))
        frames.sort()
        det = DiscMatchDetector(period_sec=6.2667, ksize=111, nms_r=120,
                                blank_r=110, resp_min=0.5, edge_margin=55)
        buckets = {"<55": 0, "55..70": 0, "70..100": 0, ">=100": 0}
        where = {}
        for _n, t, name in frames:
            img = cv2.imread(os.path.join(a.live_dir, name), cv2.IMREAD_COLOR)
            if img is None or img.size == 0:
                continue
            det.detect(img, t)
            for px, py, _s in det.last_peaks or []:
                h, w = img.shape[:2]
                d = min(px, py, w - 1 - px, h - 1 - py)
                key = ("<55" if d < 55 else "55..70" if d < 70
                       else "70..100" if d < 100 else ">=100")
                buckets[key] += 1
                if key == "55..70":
                    k2 = (round(px / 20) * 20, round(py / 20) * 20)
                    where[k2] = where.get(k2, 0) + 1
        tot = sum(buckets.values())
        print("  峰总数 %d：" % tot + "  ".join(
            "%s %d (%.1f%%)" % (k, v, 100.0 * v / max(tot, 1))
            for k, v in buckets.items()))
        if where:
            top = sorted(where.items(), key=lambda z: -z[1])[:5]
            print("  55..70 环带峰位（20px 网格）Top5：" + "  ".join(
                "(%d,%d)×%d" % (k[0], k[1], v) for k, v in top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
