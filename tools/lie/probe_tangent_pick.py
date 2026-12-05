# -*- coding: utf-8 -*-
"""切向方向先验的纯只读验证（不改业务代码）。

要验的物理前提
--------------
真身绕盘心做圆周运动：`ω_orbit = bgOmega = 1.0 rad/s`、`R = v/ω`，
所以真身的**帧间位移方向**应平行于「半径的切线」；假峰是水波流动带的，
方向随机。速度**大小**先验（V_PRIOR=105）已在 137d0f1 证伪，**方向**从未验过。

两道关卡，任一不过就直接否决：
  关卡 1  真值本身是不是规矩切向运动？（如果真身走走停停/乱窜，一票否决）
  关卡 2  3 个候选里，切向判据能不能把真身挑出来（随机基线 1/3）？

两个坐标口径（用户提示的坑）
--------------------------
诱饵是**随背景水波一起转的**（bgOmega=1.0），在**画面坐标**里算帧间位移，诱饵
自己也会带出绕盘的切向分量；换到**石盘坐标**（`stab.to_disc` 减累积偏移）后
诱饵理论上接近静止。两套都打，看切向判据在哪套里分得开。

60fps 的坑
----------
单帧位移只有 1~2px，方向估计噪声极大。所以按 lag = 1 / 3 / 5 / 10 帧分别量
（lag=5 ≈ 83ms ≈ 5~9px），看区分度随窗口变长怎么变。

用法
----
PYTHONPATH=. python tools/lie/probe_tangent_pick.py --dir logs/rec_success
PYTHONPATH=. python tools/lie/probe_tangent_pick.py --dir logs/rec_success --lags 3,5,10
"""

import argparse
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe_pipeline_closed as PB          # noqa: E402
from core.lie import DiscMatchDetector, Stabilizer   # noqa: E402

CEN = (375.0, 250.0)          # 盘心（盘内坐标）


def _dir_of(p0, p1, cen):
    """p0 -> p1 的位移方向与「p0 半径切线」的夹角余弦（无量纲）。

    返回 (cos, cos_abs, cross_sign, 位移长度)。cos 带符号，符号即转向。
    """
    vx, vy = p1[0] - p0[0], p1[1] - p0[1]
    m = math.hypot(vx, vy)
    if m < 1e-6:
        return None
    rx, ry = p0[0] - cen[0], p0[1] - cen[1]
    rm = math.hypot(rx, ry)
    if rm < 1e-6:
        return None
    tx, ty = -ry / rm, rx / rm            # 切向单位向量（逆时针取法）
    cos = (vx * tx + vy * ty) / m
    cross = (rx * vy - ry * vx)           # >0 与切线同向
    return cos, abs(cos), (1 if cross > 0 else -1), m


def _pcts(a):
    if not len(a):
        return "  (无样本)"
    a = np.asarray(a, dtype=float)
    return "n=%5d  p10 %.2f  p50 %.2f  p90 %.2f  |>0.8| %.1f%%" % (
        len(a), np.percentile(a, 10), np.percentile(a, 50),
        np.percentile(a, 90), 100.0 * np.mean(a > 0.8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/rec_success")
    ap.add_argument("--src", default="")
    ap.add_argument("--seg", default="")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--blank-r", type=int, default=110)
    ap.add_argument("--hit", type=float, default=50.0,
                    help="候选算「命中真身」的距离（默认 50px，与 nms A/B 一致）")
    ap.add_argument("--lags", default="1,3,5,10")
    a = ap.parse_args()

    src = a.src or os.path.join(a.dir, "frames.avi")
    if not os.path.exists(src):
        print("找不到录像 %s" % src)
        return 1
    base_dir = os.path.dirname(src)
    ts = PB.load_ts(os.path.join(base_dir, "ts.csv"))
    lags = [int(v) for v in a.lags.split(",") if v.strip()]

    cap0 = cv2.VideoCapture(src)
    fw = int(cap0.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap0.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap0.release()

    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
    else:
        seg = PB.auto_seg(src, 0, 0, fw, fh)
        if seg is None:
            print("自动分段失败，用 --seg lo,hi 指定")
            return 1
        lo_seg, hi_seg = seg

    truths, n_green, n_cur = PB.build_truth(src, 0, 0, fw, fh)
    print("追踪段 %d..%d（%.1fs）  真值 %d 帧（绿准心 %d + cursor %d）"
          % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0, len(truths),
             n_green, n_cur))
    seed = truths.get(lo_seg - 1) or (376.0, 253.0)

    stab = Stabilizer()
    det = DiscMatchDetector(period=a.period, blank_r=a.blank_r, cursor_r=0,
                            prev_white_fill=False)
    det.reset()
    cands = {}                 # i -> [(x,y), ...] 画面坐标
    offs = {}                  # i -> (ox, oy)
    cap = cv2.VideoCapture(src)
    curb = PB.load_cursor(os.path.join(base_dir, "cursor.csv"))
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok or i > hi_seg + 60:
            break
        t = ts[i] if i < len(ts) else i / 60.0
        if i < lo_seg:
            det.observe_count(frame, t, seed)
        else:
            stab.step(frame)            # 对齐 pipeline：只有 TRACK 段做稳像
            det.set_cursor(curb.get(i))
            cs = det.detect(frame, t)
            cands[i] = [(float(c.cx), float(c.cy)) for c in cs]
            offs[i] = (float(stab.ox), float(stab.oy))
        i += 1
    cap.release()
    print("候选帧 %d（%.1f%% 有峰）" % (len(cands),
                                      100.0 * np.mean([bool(v) for v in cands.values()])))

    # 盘心在画面坐标下取 (375,250)，石盘坐标下同样 (375,250)（偏移已扣掉）

    # ---------------------------------------------------------- 关卡 1：真值
    for coord in ("画面坐标", "石盘坐标"):
        print("\n=== 关卡1  真值位移方向是否贴切向（%s，盘心 375,250）===" % coord)
        for lag in lags:
            cs_, signs, mv = [], [], []
            for k in range(lo_seg, hi_seg - lag + 1):
                p0, p1 = truths.get(k), truths.get(k + lag)
                if p0 is None or p1 is None:
                    continue
                if coord == "石盘坐标":
                    o0, o1 = offs.get(k), offs.get(k + lag)
                    if o0 is None or o1 is None:
                        continue
                    p0 = (p0[0] - o0[0], p0[1] - o0[1])
                    p1 = (p1[0] - o1[0], p1[1] - o1[1])
                r = _dir_of(p0, p1, CEN)
                if r is None:
                    continue
                cs_.append(r[1])
                signs.append(r[2])
                mv.append(r[3])
            if not cs_:
                print("  lag=%-2d %s" % (lag, _pcts(cs_)))
                continue
            sg = np.array(signs)
            frac = max((sg > 0).mean(), (sg < 0).mean())
            print("  lag=%-2d %s  |位移| p50 %.1fpx  转向一致 %.1f%%(%s)"
                  % (lag, _pcts(cs_), np.median(mv), 100.0 * frac,
                     "+" if (sg > 0).mean() > 0.5 else "-"))

    # ---------------------------------------------------------- 关卡 2：候选
    for coord in ("画面坐标", "石盘坐标"):
        print("\n=== 关卡2  3 个候选能否用切向挑出真身（%s）===" % coord)
        print("  %-6s %-38s %-38s %7s %7s" %
              ("lag", "真身候选 |cos|", "假峰候选 |cos|", "差异", "挑对率"))
        for lag in lags:
            tc, fc, ok_n, tot_n = [], [], 0, 0
            for k in range(lo_seg + lag, hi_seg + 1):
                cur, prev = cands.get(k), cands.get(k - lag)
                g = truths.get(k)
                if not cur or not prev or g is None:
                    continue
                oc, op, og = offs.get(k), offs.get(k - lag), None
                if coord == "石盘坐标" and (oc is None or op is None):
                    continue
                rows = []
                for c in cur:
                    # 在上一帧候选里找最近点当前驱
                    best, bd = None, 1e9
                    for q in prev:
                        d = math.hypot(c[0] - q[0], c[1] - q[1])
                        if d < bd:
                            best, bd = q, d
                    if best is None or bd > 2.0 * lag + 10:
                        continue
                    if coord == "石盘坐标":
                        c0 = (best[0] - op[0], best[1] - op[1])
                        c1 = (c[0] - oc[0], c[1] - oc[1])
                        is_t = math.hypot(c1[0] - (g[0] - oc[0]),
                                          c1[1] - (g[1] - oc[1])) <= a.hit
                    else:
                        c0, c1 = best, c
                        is_t = math.hypot(c[0] - g[0], c[1] - g[1]) <= a.hit
                    r = _dir_of(c0, c1, CEN)
                    if r is None:
                        continue
                    rows.append((r[1], is_t))
                if not rows:
                    continue
                for cv_, is_t in rows:
                    (tc if is_t else fc).append(cv_)
                if len(rows) >= 2 and any(x[1] for x in rows):
                    tot_n += 1
                    if max(rows, key=lambda x: x[0])[1]:
                        ok_n += 1
            dif = (np.median(tc) - np.median(fc)) if (tc and fc) else float("nan")
            print("  %-6d %-38s %-38s %7.2f %6.1f%% (n=%d)"
                  % (lag, _pcts(tc), _pcts(fc), dif,
                     100.0 * ok_n / tot_n if tot_n else float("nan"), tot_n))

    print("\n判据：关卡1 |cos|p50 >= 0.8 且转向一致 >= 80%；"
          "关卡2 挑对率显著高于 33% 才算有区分度")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
