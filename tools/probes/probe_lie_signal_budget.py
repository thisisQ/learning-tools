"""测谎 S2 —— 信号预算：真身到底能不能在单帧里被看见（2026-12-04 定案）。

这份探针把「单帧 YOLO 为什么行不通」「短 lag 相减为什么行不通」两件事量成了数字，
以后不要再靠猜。三个子命令，都是只读测量，不改任何在线逻辑。

    python tools/probes/probe_lie_signal_budget.py all
    python tools/probes/probe_lie_signal_budget.py shape      # 不需要录屏
    python tools/probes/probe_lie_signal_budget.py local --src <录屏>
    python tools/probes/probe_lie_signal_budget.py timeline --src <录屏>

结论一：真身在单帧里不是「看不见」，而是贡献一条 3~6px 的**细亮骨架**
--------------------------------------------------------------------------
`shape` 子命令用离屏渲染器（`tools/lie_render.py`，跑的是原版 arena.frag）在
**同一 t** 渲两遍、只把目标挪到画布外，两张相减 = 纯折射贡献，零背景噪声：

    岩石自身 std          54.4
    真身贡献（中心180×180）mean 13.9   max 161
    背景 t→t+0.3s 变化    45.4

圆盘只占那个 180×180 框的 41% 面积，折算到盘内 mean ≈ 34 —— 仍然小于 45.4。

骨架形态是「⌐ + V」这种折线，不是圆盘也不是环 —— 和岩石的等高线**是同一类东西**。
这就是 v1~v3 全部学成「找岩石凸起」的真因：正样本和负样本同构，不是训练集不够。

结论二：背景自己在变形，短 lag 相减的 SNR 从物理上 < 1
----------------------------------------------------
shader 里 `cb0[15] = (t/20, t, 2t, 3t)`，四个时间尺度叠加 → 只有整周期
T=2π=6.283s 能让背景回到自己（实测 376 帧 = 6.2667s，差 0.26%，resp 0.882
的天花板就是这么来的）。`local` 子命令测 200×200 小窗的对齐质量：

    lag(s)   0.1    0.2    0.3    0.4    0.5    0.75
    ECC cc  0.913  0.804  0.722  0.651  0.617  0.453

估计转角恒为 0.00°～0.06° → **局部确实近似纯平移，几何畸变可以忽略**
（用户假设的这半是对的）。但 cc 随时间单调掉，说明死在「纹理自己在变形」，
再好的对齐也压不掉 —— 0.3s 时背景残差 45 已经大于真身贡献 34。

所以「0.3~0.5s 局部精对齐 + 残差」这条路在数学上不成立，别再试。

结论三：整周期相减的盲区是 3.5s / 18s，不是 48%
------------------------------------------------
`timeline` 子命令扫全片（server.log 记的 duration 是 18.0s，不是 12s）：

    6.5s  石盘开始渲染（白形渐隐中）
    9.3s  追踪段开始
    12.8s 才有 t−2π 的参考帧  → 前 3.5s 盲区 = 19.4%，覆盖率 81%

过关线只有 passRatio 60%（server.log 12 条全是 60%），所以整周期口径理论上够，
但双斑块消歧还没做。

素材依赖
--------
* `shape` 用 `data/lie_webgl/`（shader + stone.png），不需要录屏，任何机器都能跑。
* `local` / `timeline` 需要 60fps 无损录屏；BitBlt 抓帧（31fps、帧间隔抖动）算出来的
  周期 resp 只有 0.534，整周期对不齐，别用。
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

DEFAULT_SRC = r"C:/Users/43432/Videos/NVIDIA/Desktop/Desktop 2026.12.03 - 09.58.32.01.mp4"
CROP = (558, 180, 748, 500)     # 录屏里石盘窗口（含白边框），load_frames 会再收边
ROCK = (561, 203, 742, 474)     # rock_rect 实测值，timeline 直接用


# ---------------------------------------------------------------- shape
def run_shape(verbose=True):
    """离屏渲染器：量化「真身贡献」与「背景自变化」的量级。不需要真机素材。"""
    import lie_gen_dataset as G
    import lie_render as LR

    r = LR.ArenaRenderer()
    rng = random.Random(0)
    shapes = json.load(open(os.path.join(ROOT, "data", "lie_webgl", "shapes.json"),
                            encoding="utf-8"))
    p = G.sample_params(rng, shapes)
    scale = float(p["level"]["scale"])

    # 白形剪影当几何校验：真机实测 131×131，离屏若对不上说明渲染器跑偏了
    sil = G.draw(r, p, 375, 250, scale, 1.0)
    box = G.white_bbox(sil)
    if verbose and box:
        print("白形 bbox %dx%d（真机 131x131，差 <=2px 才算域对齐）"
              % (box[2], box[3]))

    t = 3.0
    p["t"] = t

    def render(cx, cy, tt=None):
        q = dict(p)
        if tt is not None:
            q["t"] = tt
        return G.draw(r, q, cx, cy, scale, 0.0).astype(np.float32)

    A = render(375, 250)                 # 目标在中心
    B = render(375.0, -600.0)            # 目标挪出画布，背景同 t
    D = A - B
    c = D[250 - 90:250 + 90, 375 - 90:375 + 90]
    E = render(375, 250, tt=t + 0.3) - A  # 同位置，只让时间走 0.3s

    out = {
        "rock_std": float(B.std()),
        "shape_mean_in_disc": float(np.abs(c).mean()),
        "shape_max": float(np.abs(c).max()),
        "bg_0.3s_mean": float(np.abs(E).mean()),
    }
    out["ratio"] = out["shape_mean_in_disc"] / max(1e-6, out["bg_0.3s_mean"])
    if verbose:
        print("岩石 std                      %.2f" % out["rock_std"])
        print("真身贡献(中心180x180) mean    %.2f  max %.1f"
              % (out["shape_mean_in_disc"], out["shape_max"]))
        print("  折算到盘内(圆盘占框41%%)     %.2f"
              % (out["shape_mean_in_disc"] / 0.41))
        print("背景 t->t+0.3s                %.2f" % out["bg_0.3s_mean"])
        print("真身 / 背景自变化             %.2f  （<1 = 0.3s 相减分不开）"
              % out["ratio"])

        d8 = np.clip(np.abs(D) * 4, 0, 255).astype(np.uint8)
        dst = os.path.join(ROOT, "logs", "_lie_evidence", "shape_contrib_x4.png")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        cv2.imwrite(dst, d8)
        print("证据图（4 倍增强）  ", dst)
    r.close()
    return out


# ---------------------------------------------------------------- local
def run_local(src, n_sample=12, verbose=True):
    """200×200 小窗：平移 / 欧氏对齐能撑多长 lag。需要 60fps 录屏。"""
    from lie_period_probe import load_frames

    frames, fps, _, _, used = load_frames(src, CROP)
    H, W = frames.shape[1:]
    if verbose:
        print("帧 %d fps=%.0f 石盘区 %s" % (len(frames), fps, used))
    t0, t1 = int(10.0 * fps), int(20.0 * fps)
    idx = np.linspace(t0, t1, n_sample).astype(int)
    WIN, PAD = 200, 60
    centers = [(W // 2, H // 2), (W // 2 - 180, H // 2), (W // 2 + 180, H // 2),
               (W // 2, H // 2 - 120), (W // 2, H // 2 + 120)]
    rows = []
    for L in (6, 12, 18, 24, 30, 45):
        ccs, r_ecc, r_shift, angs, resps = [], [], [], [], []
        for t in idx:
            if t - L < 0:
                continue
            for cx, cy in centers:
                x0, y0 = cx - WIN // 2, cy - WIN // 2
                by, bx = y0 - PAD, x0 - PAD
                if by < 0 or bx < 0:
                    continue
                ref = frames[t][y0:y0 + WIN, x0:x0 + WIN]
                big = frames[t - L][by:by + WIN + 2 * PAD, bx:bx + WIN + 2 * PAD]
                if big.shape[0] < WIN or big.shape[1] < WIN:
                    continue
                # 纯平移：matchTemplate 给整数位移，phaseCorrelate 出亚像素 resp
                m = cv2.matchTemplate(big, ref, cv2.TM_CCOEFF_NORMED)
                _, _, _, loc = cv2.minMaxLoc(m)
                a0 = big[loc[1]:loc[1] + WIN, loc[0]:loc[0] + WIN]
                if a0.shape != ref.shape:
                    continue
                (dx, dy), resp = cv2.phaseCorrelate(ref.astype(np.float32),
                                                    a0.astype(np.float32))
                M = np.float32([[1, 0, -dx], [0, 1, -dy]])
                sf = cv2.warpAffine(a0, M, (WIN, WIN), flags=cv2.INTER_LINEAR,
                                    borderMode=cv2.BORDER_REPLICATE)
                resps.append(resp)
                r_shift.append(float(cv2.absdiff(ref, sf).mean()))
                # 欧氏：matchTemplate 初值 + ECC 补旋转
                warp = np.array([[1, 0, loc[0]], [0, 1, loc[1]]], np.float32)
                crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5)
                try:
                    cc, warp = cv2.findTransformECC(ref, big, warp,
                                                    cv2.MOTION_EUCLIDEAN, crit, None, 5)
                except cv2.error:
                    continue
                ae = cv2.warpAffine(big, warp, (WIN, WIN),
                                    flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                    borderMode=cv2.BORDER_REPLICATE)
                ccs.append(float(cc))
                r_ecc.append(float(cv2.absdiff(ref, ae).mean()))
                angs.append(np.degrees(np.arctan2(warp[1, 0], warp[0, 0])))
        if not ccs:
            continue
        rows.append(dict(lag=L, sec=L / fps, cc=float(np.median(ccs)),
                         resid=float(np.median(r_ecc)),
                         resid_shift=float(np.median(r_shift)),
                         ang=float(np.median(angs)),
                         resp=float(np.median(resps))))
    if verbose and rows:
        print("\n%5s %7s %8s %10s %11s %8s %9s" %
              ("lag", "sec", "ECC cc", "残差(EU)", "残差(平移)", "转角°", "平移resp"))
        for x in rows:
            print("%5d %7.2f %8.3f %10.2f %11.2f %8.2f %9.3f"
                  % (x["lag"], x["sec"], x["cc"], x["resid"],
                     x["resid_shift"], x["ang"], x["resp"]))
        print("\n转角恒 ≈0 → 局部近似纯平移；cc 单调掉 → 死在纹理变形，不是几何")
    return rows


# ---------------------------------------------------------------- timeline
def run_timeline(src, verbose=True):
    """石盘从第几秒开始渲染 / 白光何时在。决定整周期相减的盲区大小。"""
    x, y, w, h = ROCK
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit("打不开视频：%s" % src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    rows = []
    for i in range(0, n, int(fps // 2)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, f = cap.read()
        if not ok:
            break
        c = f[y:y + h, x:x + w]
        hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
        beige = cv2.inRange(hsv, np.array([8, 55, 90]),
                            np.array([34, 255, 255])).mean() / 255
        white = (cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) > 205).mean() * 100
        rows.append(dict(t=i / fps, beige=float(beige), white=float(white)))
        if verbose:
            tag = "无石盘" if beige < 0.5 else ("石盘+白光" if white > 3
                                              else "石盘(纯岩石)")
            print("%6.1f  米黄%.2f  白%5.2f%%  %s" % (i / fps, beige, white, tag))
    cap.release()
    if verbose:
        rock = [r["t"] for r in rows if r["beige"] >= 0.9]
        if rock:
            print("\n石盘首次渲染 %.1fs  ->  +2pi=6.283s 后才有参考帧 = %.1fs"
                  % (rock[0], rock[0] + 2 * np.pi))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="测谎信号预算探针")
    ap.add_argument("what", nargs="?", default="shape",
                    choices=["shape", "local", "timeline", "all"])
    ap.add_argument("--src", default=DEFAULT_SRC)
    a = ap.parse_args(argv)

    if a.what in ("shape", "all"):
        print("=== shape：真身单帧贡献 vs 背景自变化 ===")
        run_shape()
    if a.what in ("all", "local"):
        print("\n=== local：局部小窗对齐能撑多长 lag ===")
        run_local(a.src)
    if a.what in ("all", "timeline"):
        print("\n=== timeline：石盘渲染时间线 ===")
        run_timeline(a.src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
