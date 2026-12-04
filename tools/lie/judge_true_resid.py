# -*- coding: utf-8 -*-
"""终审探针：整周期残差里，真身所在处到底有没有显著信号。

为什么要有这个探针
------------------
`probe_lie_select.py` 已经把「圆度筛候选 + tracker 连轨」否掉了，但那是**间接**
证据：连不出轨迹，也可能是筛法/门控的锅。要一刀切断，必须绕过所有筛选，直接用
**真值位置**去问一个更基础的问题：

    在真身所在的那一小块，整周期残差的强度是否显著高于全图？

显著 → 整周期法的信号是有的，问题出在「怎么从多个候选里挑」，换筛法还能救。
不显著 → 真身和背景同周期自抵消，整周期法是数学死局，当场否掉，不再耗。

真值从哪来（优先级）
--------------------
1. **画面里的绿十字准心**（`servo.detect_crosshair_or_glove`，`G-max(R,B)>30`）。
   岩石区里游戏隐藏系统光标、改画自绘准心，这是零帧差、零偏移的真值。
2. `cursor.csv`（`rec_game.py --log-cursor` 记的 `GetCursorPos`）。只在绿准心
   缺失且落在盘内时才用——它可能与画面差 1~2 帧，或被游戏锁死。

两个内建自检（不做这两条，数字没法信）
------------------------------------
- **对准自检**：真值点在 t 与 t-P 位置不同（玩家在跟着图形动），所以 t-P 的准心
  在新帧里是「岩石」→ 残差在 `p(t-P)` 处应当明显偏高。它不高，说明坐标算错了
  或者准心根本没动，后面的结论一律作废。
- **对照点**：同一个环带挪到 `p+(250,0)` 再量一遍。真身环带与对照点没差别，就是
  没有信号——这比跟全图均值比更能排除「亮区天然残差大」的偏置。

输出
----
    judge_patch.png   左=以真值为中心平均后的残差（121x121），右=对照点平均
    终端报告         覆盖计数、环带/对照/幽灵的配对差值、径向剖面、判决

用法
----
    python tools/lie/judge_true_resid.py --dir logs/rec_success
    python tools/lie/judge_true_resid.py --src logs/rec_success/frames.avi \\
        --ts ... --cursor ... --arena 308,116,750,500 --seg 3066,4139
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

HALF = 60                 # 平均图半径（环带外径 60）
GREEN_MIN = 170
GREEN_DOM = 30
GREEN_PX_MIN = 12         # 准心是个几十像素的小十字
GREEN_PX_MAX = 400
GREEN_BOX_MAX = 40        # 十字外接框不会超过 40px


def find_crosshair(bgr):
    """严格版绿准心：只认小、紧、孤立的绿色连通域。

    为什么不用 `servo.detect_crosshair_or_glove`：它取**全部**绿像素的中位数，
    而倒计时/白场切换会把整屏染绿（实测盘内 1.6~2.5 万绿像素铺满 x[0,749]
    y[0,485]），中位数落在画面中间，根本不是准心。这里按「像素数 + 外接框」卡死。
    """
    b, g, r = cv2.split(bgr)
    g16 = g.astype(np.int16)
    m = ((g16 > GREEN_MIN) & (g16 - r.astype(np.int16) > GREEN_DOM)
         & (g16 - b.astype(np.int16) > GREEN_DOM)).astype(np.uint8)
    n = int(m.sum())
    if n < GREEN_PX_MIN:
        return None, "none"
    if n > GREEN_PX_MAX:
        return None, "大片绿色"
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE,
                         cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    nn, _, st, cen = cv2.connectedComponentsWithStats(m)
    if nn <= 1:
        return None, "none"
    j = 1 + int(np.argmax(st[1:, 4]))
    if st[j, 2] > GREEN_BOX_MAX or st[j, 3] > GREEN_BOX_MAX:
        return None, "连通域过大(%dx%d)" % (st[j, 2], st[j, 3])
    return (float(cen[j][0]), float(cen[j][1])), "ok"


# ---------------------------------------------------------------- 数据载入
def load_segment(src, ax, ay, aw, ah, lo, hi, cg, cc):
    """解码 [lo, hi] 的盘内灰度 + 每帧绿准心，返回 (gray(n,h,w), cross(n,3))。"""
    if cg and cc and os.path.exists(cg) and os.path.exists(cc):
        g = np.load(cg, mmap_mode="r")
        c = np.load(cc)
        if (g.shape[0] == c.shape[0] and g.shape[1:] == (ah, aw)
                and g.shape[0] >= (hi - lo + 1)):
            print("缓存命中 %s %s" % (cg, g.shape))
            return g, c
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit("打不开 %s" % src)
    gs, cs, why = [], [], {}
    i = 0
    while i <= hi:
        ok, f = cap.read()
        if not ok:
            break
        if i >= lo:
            sub = f[ay:ay + ah, ax:ax + aw]
            gs.append(cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY))
            pos, reason = find_crosshair(sub)
            why[reason] = why.get(reason, 0) + 1
            cs.append((1.0 if pos else 0.0,
                       pos[0] if pos else 0.0, pos[1] if pos else 0.0))
        i += 1
    cap.release()
    g = np.stack(gs)
    c = np.array(cs, dtype=np.float32)
    print("解码 %d 帧 %s  绿准心命中 %d (%.0f%%)  拒因 %s"
          % (g.shape[0], g.shape[1:], int(c[:, 0].sum()),
             100.0 * c[:, 0].mean(), why))
    if cg:
        np.save(cg, g)
    if cc:
        np.save(cc, c)
    return g, c


def auto_seg(src, ax, ay, aw, ah, thr=210, low=3, step=4):
    """粗扫盘内亮像素，返回最长「亮像素 <= low」区间（绝对帧号）。

    测谎追踪段全程没有白光，盘内亮像素恒 ~0；倒计时/结算则上万。用 grab() 跳帧
    采样（不 retrieve）约 3ms/帧，8200 帧 ~25s，只解码采样帧，比全解码省一个量级。
    """
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        return None
    vals, i = [], 0
    while True:
        if not cap.grab():
            break
        if i % step == 0:
            ok, f = cap.retrieve()
            vals.append((i, 10 ** 9 if not ok else
                         int((cv2.cvtColor(f[ay:ay + ah, ax:ax + aw],
                                           cv2.COLOR_BGR2GRAY) > thr).sum())))
        i += 1
    cap.release()
    run, best = None, (0, 0)
    for idx, b in vals:
        if b <= low:
            run = [idx, idx] if run is None else [run[0], idx]
        else:
            if run and run[1] - run[0] > best[1] - best[0]:
                best = tuple(run)
            run = None
    if run and run[1] - run[0] > best[1] - best[0]:
        best = tuple(run)
    if best[1] <= best[0]:
        return None
    # 采样边界往回/往外各让一格，靠后面 phaseCorrelate 的 resp 兜住
    return (max(0, best[0] - step), min(i - 1, best[1] + step))


def load_ts(path):
    t = []
    with open(path, encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.strip().split(",")
            if len(p) >= 2:
                t.append(float(p[1]))
    return np.array(t)


def load_cursor(path):
    """返回 {绝对帧号: (x, y)}（录制帧内坐标）。"""
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split(",")
        if "x" not in head:
            return out
        ix, iy, ii = head.index("x"), head.index("y"), head.index("inside")
        for line in f:
            p = line.strip().split(",")
            if len(p) <= max(ix, iy, ii):
                continue
            if p[ii] != "1":
                continue
            out[int(p[0])] = (float(p[ix]), float(p[iy]))
    return out


# ---------------------------------------------------------------- 度量
def patch(r, cx, cy, grids):
    """在残差图上以 (cx,cy) 为中心取 121x121，返回 (环带均值, 内芯均值) 或 None。"""
    d_ring, d_inner = grids
    x0, y0 = int(round(cx)) - HALF, int(round(cy)) - HALF
    if x0 < 0 or y0 < 0 or x0 + 2 * HALF + 1 > r.shape[1] \
            or y0 + 2 * HALF + 1 > r.shape[0]:
        return None
    p = r[y0:y0 + 2 * HALF + 1, x0:x0 + 2 * HALF + 1]
    return float(p[d_ring].mean()), float(p[d_inner].mean())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="", help="录像目录（自动取 frames.avi/ts.csv/cursor.csv）")
    ap.add_argument("--src", default="")
    ap.add_argument("--ts", default="")
    ap.add_argument("--cursor", default="")
    ap.add_argument("--arena", default="0,0,0,0",
                    help="石盘在**录制帧内**的 x,y,w,h；全 0 = 整帧就是石盘")
    ap.add_argument("--seg", default="", help="追踪段绝对帧号 lo,hi；空 = 全段")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--ring", default="20,60", help="环带内/外半径")
    ap.add_argument("--inner", type=float, default=14.0, help="准心内芯半径（排除）")
    ap.add_argument("--resp-min", type=float, default=0.5)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--vis", default="logs/judge_patch.png")
    a = ap.parse_args()

    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
        a.ts = a.ts or os.path.join(a.dir, "ts.csv")
        a.cursor = a.cursor or os.path.join(a.dir, "cursor.csv")
        base = a.dir.rstrip("/\\")
    else:
        base = None
    if not a.src:
        print("要给 --dir 或 --src")
        return 1

    ax, ay, aw, ah = (int(v) for v in a.arena.split(","))
    cap_tmp = cv2.VideoCapture(a.src)
    fw = int(cap_tmp.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap_tmp.get(cv2.CAP_PROP_FRAME_HEIGHT))
    nf = int(cap_tmp.get(cv2.CAP_PROP_FRAME_COUNT))
    cap_tmp.release()
    if aw <= 0 or ah <= 0:
        ax = ay = 0
        aw, ah = fw, fh
    if ax + aw > fw or ay + ah > fh:
        print("--arena 超出录制帧 %dx%d" % (fw, fh))
        return 1
    print("录像 %dx%d %d 帧  石盘在帧内 (%d,%d,%d,%d)" % (fw, fh, nf, ax, ay, aw, ah))

    lo_seg, hi_seg = (0, nf - 1) if not a.seg else (int(v) for v in a.seg.split(","))
    if not a.seg:
        auto = auto_seg(a.src, ax, ay, aw, ah)
        if auto is None:
            print("自动找不到追踪段（盘内亮像素恒低的长区间），请用 --seg lo,hi 指定")
            return 1
        lo_seg, hi_seg = auto
        print("自动追踪段 %d..%d  %.2fs" % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0))
    P = a.period
    lo = max(0, lo_seg - P)
    # 缓存名带区间：不同 segment 绝不能命中同一份缓存（起点不同会让下标全错）
    if base:
        cg = os.path.join(base, "judge_gray_%d_%d.npy" % (lo, hi_seg))
        cc = os.path.join(base, "judge_cross_%d_%d.npy" % (lo, hi_seg))
    else:
        cg = cc = None
    g, cross = load_segment(a.src, ax, ay, aw, ah, lo, hi_seg, cg, cc)
    i0 = lo_seg - lo
    n = g.shape[0] - i0
    ts = load_ts(a.ts) if a.ts and os.path.exists(a.ts) else np.array([])
    curb = load_cursor(a.cursor)

    r_in, r_out = (float(v) for v in a.ring.split(","))
    yy, xx = np.ogrid[-HALF:HALF + 1, -HALF:HALF + 1]
    dd = np.hypot(xx, yy)
    grids = ((dd >= r_in) & (dd <= r_out), dd < a.inner)

    def truth(k):
        """第 k 帧（g 的下标）的真值位置：绿准心优先，回落 cursor.csv。"""
        if cross[k, 0] > 0:
            return cross[k, 1], cross[k, 2], "GREEN"
        p = curb.get(lo + k)
        if p is not None:
            return p[0] - ax, p[1] - ay, "CURSOR"
        return None

    acc_true = np.zeros((2 * HALF + 1, 2 * HALF + 1), np.float64)
    acc_ctrl = np.zeros_like(acc_true)
    acc_n = 0
    d_ring_ctrl, d_ghost = [], []
    prof_bins = [0, 14, 30, 50, 70, 100, 150, 400]
    prof_acc = [[] for _ in range(len(prof_bins) - 1)]
    src_count = {"GREEN": 0, "CURSOR": 0, "NONE": 0}
    ghost_ok = 0

    for k in range(i0, g.shape[0], max(1, a.stride)):
        t = truth(k)
        tp = truth(k - P) if k - P >= 0 else None
        if t is None:
            src_count["NONE"] += 1
            continue
        px, py, how = t
        src_count[how] += 1
        g1 = np.float32(g[k])
        g2 = np.float32(g[k - P])
        (dx, dy), resp = cv2.phaseCorrelate(g1, g2)
        if resp < a.resp_min:
            continue
        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        al = cv2.warpAffine(np.asarray(g[k - P]), M, (aw, ah),
                            flags=cv2.INTER_LINEAR)
        r = cv2.GaussianBlur(cv2.absdiff(np.asarray(g[k]), al),
                             (5, 5), 0).astype(np.float32)
        gmean = float(r.mean())

        st = patch(r, px, py, grids)
        sc = patch(r, px + 250, py, grids)
        if st is None or sc is None:
            continue
        # 环带 / 对照 的**配对差**，抵掉逐帧整体亮度与压缩噪声的缩放
        d_ring_ctrl.append(st[0] - sc[0])

        # 径向剖面
        x0 = int(round(px)) - HALF
        y0 = int(round(py)) - HALF
        if x0 >= 0 and y0 >= 0 and x0 + 2 * HALF < aw and y0 + 2 * HALF < ah:
            pp = r[y0:y0 + 2 * HALF + 1, x0:x0 + 2 * HALF + 1]
            for bi in range(len(prof_bins) - 1):
                m = (dd >= prof_bins[bi]) & (dd < prof_bins[bi + 1])
                if m.any():
                    prof_acc[bi].append(float(pp[m].mean()))
            acc_true += pp
            q0 = int(round(px + 250)) - HALF
            if 0 <= q0 and q0 + 2 * HALF < aw:
                acc_ctrl += r[y0:y0 + 2 * HALF + 1, q0:q0 + 2 * HALF + 1]
                acc_n += 1

        # 对准自检：t-P 的准心位置现在应是岩石
        if tp is not None:
            sg = patch(r, tp[0], tp[1], grids)
            if sg is not None:
                d_ghost.append(sg[1] - gmean)
                ghost_ok += 1

    used = src_count["GREEN"] + src_count["CURSOR"]
    print("\n=== 真值来源 ===")
    print("  GREEN %d   CURSOR %d   NONE %d   可用 %d 帧"
          % (src_count["GREEN"], src_count["CURSOR"], src_count["NONE"], used))
    if used == 0:
        print("  没有任何真值位置，无法判决。先确认这局是真跟着图形动过的成功局。")
        return 1

    print("\n=== 对准自检（t-P 处准心残影） ===")
    if d_ghost:
        v = np.array(d_ghost)
        print("  残影内芯 - 全图均值: p50 %+.1f   >+10 的帧占 %.0f%%"
              % (np.median(v), 100.0 * (v > 10).mean()))
        if np.median(v) < 3:
            print("  ⚠ 残影不明显 → 要么准心基本没动，要么坐标映射错，别急着信下面的数")
    else:
        print("  无可用帧（缺 t-P 真值）")

    print("\n=== 环带 vs 对照点（配对差，同一帧同一张残差图） ===")
    v = np.array(d_ring_ctrl)
    print("  环带均值 - 对照均值: p10 %+.2f  p50 %+.2f  p90 %+.2f   环带更高的帧占 %.0f%%"
          % (np.percentile(v, 10), np.median(v), np.percentile(v, 90),
             100.0 * (v > 0).mean()))

    print("\n=== 以真值为中心的径向剖面（残差绝对值） ===")
    for bi, name in enumerate(["  0~14", " 14~30", " 30~50", " 50~70",
                               " 70~100", "100~150", "150+"]):
        if prof_acc[bi]:
            print("  r=%-8s p50 %6.2f" % (name, np.median(prof_acc[bi])))

    verdict_ok = np.median(v) > 1.0 and 100.0 * (v > 0).mean() > 70.0
    print("\n=== 判决 ===")
    if verdict_ok:
        print("  真身环带残差**显著高于对照**（p50 %+.2f，环带胜 %.0f%% 的帧）"
              % (np.median(v), 100.0 * (v > 0).mean()))
        print("  → 整周期法有信号，问题在「怎么从多个候选里挑真身」，换筛法还有救。")
    else:
        print("  真身环带与对照点无差异（p50 %+.2f，环带胜 %.0f%%）"
              % (np.median(v), 100.0 * (v > 0).mean()))
        print("  → 实测支持「真身与背景同周期自抵消」，整周期法判死，换方向。")

    if acc_n:
        left = (acc_true / acc_n).astype(np.float32)
        right = (acc_ctrl / acc_n).astype(np.float32)
        both = np.hstack([left, np.full((left.shape[0], 6), 255, np.float32), right])
        im = cv2.applyColorMap(np.clip(both / max(both.max(), 1e-6) * 255,
                                       0, 255).astype(np.uint8), cv2.COLORMAP_JET)
        for imx in (HALF, 2 * HALF + 6 + HALF):
            cv2.circle(im, (imx, HALF), int(r_in), (255, 255, 255), 1)
            cv2.circle(im, (imx, HALF), int(r_out), (255, 255, 255), 1)
        cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tofile(a.vis)
        print("\n平均残差图 -> %s   （左=真值中心，右=对照 +250px，%d 帧平均）"
              % (a.vis, acc_n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
