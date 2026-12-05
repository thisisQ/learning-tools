# -*- coding: utf-8 -*-
"""只读：把 TRACK 段的目标按不同特征图串成轨迹，用「轨迹平滑度」反选特征。

背景（为什么这么写）：
  服务端 14 局真值（probe_server_records.py）给出每局 `targetSpeedPxS` 均值 109、
  `targetSpinDegS` ±78~106 方向随机、`passRatio` 恒 0.6；`assets_spec.json` 说
  `refract_scale=2.0`（目标把覆盖区纹理放大 2 倍）、`base_bilinear=0.1` /
  `band_bilinear=0.85`。目标本体 bbox 125~151px、eff_radius 47~60、circularity
  0.28~0.55（20 种全不规则），倒计时段是清晰二值白形且**原地静止自转**，
  TRACK 段变透明、只剩折射。

  所以「找目标」不是找一个亮点，而是找**一块物理性质与背景不同的区域**。
  候选特征各有各的道理，猜没意义 —— 这里把 4 种一起跑，用「能不能串成
  一条速度合理、方向连贯的长轨迹」来反选。这就是本探针的唯一目的。

特征（都是越大越像目标，内部已取负号统一方向）：
  lap_lo    局部 Laplacian 能量低（纹理被放大 -> 高频变少）
  canny_lo  局部白线密度低（bilinear 把锐利轮廓糊掉）
  diff_hi   帧间差局部能量高（目标内部纹理位移是背景的 ~2 倍）
  scale_hi  大尺度/小尺度能量比高（放大 2 倍的直接度量）

用法：
  python tools/lie/probe_target_orbit.py --dir logs/live13/rec_093408
  python tools/lie/probe_target_orbit.py --dir logs/live24/rec_114729 --feat lap_lo
  python tools/lie/probe_target_orbit.py --dir ... --dump 8      # 每特征画 8 帧 montage
"""
import argparse
import glob
import json
import math
import os
import re

import cv2
import numpy as np

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
EDGE = 70          # 边界安全带：折射会在图边产生假的低频/低密度区
NMS_R = 55         # 大于目标半宽（eff_radius 47~60），小于诱饵间距
TOPK = 14          # 一帧最多留 14 个候选（10 decoy + 余量）
V_MAX = 170.0      # 目标 109px/s，留 1.6 倍余量
V_INIT = 220.0     # 起步允许更快（plateau 结束后有加速）


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    out.sort(key=lambda r: r[1])
    return out


def feat_lap_lo(g):
    s = cv2.GaussianBlur(g, (0, 0), 1.2)
    lap = cv2.Laplacian(s, cv2.CV_32F, ksize=3)
    e = cv2.boxFilter(lap * lap, -1, (41, 41))
    return -e


def feat_canny_lo(g):
    e = cv2.Canny(g, 40, 110)
    return -cv2.boxFilter((e > 0).astype(np.float32), -1, (81, 81))


def _bp(g, s):
    b = cv2.GaussianBlur(g, (0, 0), s)
    r = cv2.GaussianBlur(g, (0, 0), s * 2.5)
    return cv2.boxFilter((b - r) ** 2, -1, (31, 31))


def feat_scale_hi(g):
    return _bp(g, 4.0) / (_bp(g, 1.6) + 1e-6)


def feat_diff_hi(cur, prev):
    if prev is None:
        return np.zeros_like(cur)
    return cv2.boxFilter(np.abs(cur - prev), -1, (41, 41))


def normalize(m):
    """按「稳健分位」归一化，别再用 min/max。

    上一版用 min/max：边界被压到 -1e9 后 min 就是 -1e9，非边界最低值直接映射到
    0 附近，于是 NMS 屏蔽掉真峰之后捡到的全是 0 值噪声点 —— 每条假轨迹锁死在
    (70,70)/(126,70) 这种边界内侧，速度恒 0。改成中位/分位标定：
      z = (v - p50) / (p99 - p50)，clamp 到 [0,1]
    """
    m = m.astype(np.float32)
    if EDGE > 0:
        m[:EDGE, :] = np.nan
        m[-EDGE:, :] = np.nan
        m[:, :EDGE] = np.nan
        m[:, -EDGE:] = np.nan
    p50 = float(np.nanpercentile(m, 50))
    p99 = float(np.nanpercentile(m, 99))
    z = (m - p50) / (p99 - p50 + 1e-9)
    z = np.clip(z, 0.0, 1.0)
    z = np.nan_to_num(z, nan=-1.0)
    return z


def peaks(z, topk=TOPK, nms_r=NMS_R, vmin=0.2):
    out = []
    w = z.copy()
    for _ in range(topk):
        idx = np.unravel_index(int(np.argmax(w)), w.shape)
        v = float(w[idx])
        # vmin 这个门很要紧：不设的话屏蔽掉真峰之后会一路捡 0 值噪声，
        # 串出来的"轨迹"全是静止的边界点。
        if v < vmin:
            break
        y, x = int(idx[0]), int(idx[1])
        out.append((float(x), float(y), v))
        cv2.circle(w, (x, y), nms_r, -1.0, -1)
    return out


class Track(object):
    def __init__(self, i, t, x, y, v):
        self.id = i
        self.t = [t]
        self.x = [x]
        self.y = [y]
        self.v = [v]
        self.miss = 0

    @property
    def last(self):
        return self.t[-1], self.x[-1], self.y[-1]

    def speed(self):
        if len(self.t) < 2:
            return 0.0
        d = math.hypot(self.x[-1] - self.x[-2], self.y[-1] - self.y[-2])
        dt = max(self.t[-1] - self.t[-2], 1e-3)
        return d / dt

    def add(self, t, x, y, v):
        self.t.append(t)
        self.x.append(x)
        self.y.append(y)
        self.v.append(v)
        self.miss = 0


def associate(tracks, peaks, t, max_step, max_miss=2):
    """全局最近邻：每个峰最多接一条轨迹，每条轨迹每帧最多吃一个峰。"""
    used_p = set()
    used_t = set()
    pairs = []
    for ti, tr in enumerate(tracks):
        if tr.miss > max_miss:
            continue
        lt, lx, ly = tr.last
        dt = t - lt
        if dt <= 0:
            continue
        lim = max_step * dt + 2.0
        for pi, (px, py, pv) in enumerate(peaks):
            d = math.hypot(px - lx, py - ly)
            if d <= lim:
                pairs.append((d, ti, pi))
    pairs.sort()
    for d, ti, pi in pairs:
        if ti in used_t or pi in used_p:
            continue
        used_t.add(ti)
        used_p.add(pi)
        tracks[ti].add(t, peaks[pi][0], peaks[pi][1], peaks[pi][2])
    for ti, tr in enumerate(tracks):
        if ti not in used_t:
            tr.miss += 1
    for pi, (px, py, pv) in enumerate(peaks):
        if pi not in used_p and pv > 0.35:
            tracks.append(Track(len(tracks), t, px, py, pv))
    return [tr for tr in tracks if tr.miss <= max_miss]


def orbit_stats(xs, ys, cx, cy):
    r = [math.hypot(a - cx, b - cy) for a, b in zip(xs, ys)]
    th = [math.atan2(b - cy, a - cx) for a, b in zip(xs, ys)]
    dth = []
    for i in range(1, len(th)):
        d = th[i] - th[i - 1]
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        dth.append(d)
    return r, th, dth


def main():
    global NMS_R, EDGE
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--feat", default="lap_lo,canny_lo,diff_hi,scale_hi")
    ap.add_argument("--center", default="375,250", help="盘心（arena 内坐标）")
    ap.add_argument("--topk", type=int, default=TOPK)
    ap.add_argument("--max-miss", type=int, default=2)
    ap.add_argument("--dump", type=int, default=0, help="每个特征画前 N 帧 montage")
    ap.add_argument("--outdir", default="logs/orbit")
    ap.add_argument("--diag", action="store_true", help="只打每帧 top1/top3，不做关联")
    ap.add_argument("--nms", type=int, default=NMS_R)
    ap.add_argument("--edge", type=int, default=EDGE)
    ap.add_argument("--ntop", type=int, default=3)
    a = ap.parse_args()

    NMS_R, EDGE = a.nms, a.edge
    cx, cy = [float(v) for v in a.center.split(",")]
    fr = frames(a.dir)
    if not fr:
        print("没有帧")
        return 1
    t0 = fr[0][1]
    print("目录 %s  帧 %d  t0=%.3f  盘心=(%.0f,%.0f)" % (a.dir, len(fr), t0, cx, cy))

    feats = [f.strip() for f in a.feat.split(",") if f.strip()]
    prev_g = None
    imgs = []
    for n, t, p in fr:
        im = cv2.imread(p)
        if im is None:
            continue
        imgs.append((t, im, cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0))

    for fn in feats:
        if a.diag:
            print("\n===== 特征 %s（诊断：每帧 top3 峰）=====" % fn)
            prev = None
            for k, (t, im, g) in enumerate(imgs):
                if k % max(1, len(imgs) // 24) != 0 and k not in (0, len(imgs) - 1):
                    prev = g
                    continue
                if fn == "lap_lo":
                    m = feat_lap_lo(g)
                elif fn == "canny_lo":
                    m = feat_canny_lo((g * 255).astype(np.uint8))
                elif fn == "diff_hi":
                    m = feat_diff_hi(g, prev)
                else:
                    m = feat_scale_hi(g)
                prev = g
                z = normalize(m)
                pk = peaks(z, a.ntop)
                s = " ".join("(%3.0f,%3.0f|%.2f,r=%3.0f)" % (
                    x, y, v, math.hypot(x - cx, y - cy)) for x, y, v in pk)
                print("  t=%6.2f  %s" % (t - t0, s or "无峰"))
            continue

        tracks = []
        maps = []
        prev = None
        for t, im, g in imgs:
            if fn == "lap_lo":
                m = feat_lap_lo(g)
            elif fn == "canny_lo":
                m = feat_canny_lo((g * 255).astype(np.uint8))
            elif fn == "diff_hi":
                m = feat_diff_hi(g, prev)
            elif fn == "scale_hi":
                m = feat_scale_hi(g)
            else:
                raise SystemExit("未知特征 %s" % fn)
            prev = g
            z = normalize(m)
            maps.append((t, z))
            pk = peaks(z, a.topk)
            tracks = associate(tracks, pk, t, V_MAX, a.max_miss)

        live = [tr for tr in tracks if len(tr.t) >= 8]
        live.sort(key=lambda tr: -len(tr.t))
        print("\n===== 特征 %s：候选轨迹 %d 条，>=8 帧的 %d 条 =====" % (fn, len(tracks), len(live)))
        print("%4s %5s %7s %8s %9s %9s %10s %s"
              % ("id", "n", "span", "x0,y0", "x1,y1", "spd p50", "r p50±std", "前程/末程"))
        for tr in live[:6]:
            sp = []
            for i in range(1, len(tr.t)):
                d = math.hypot(tr.x[i] - tr.x[i - 1], tr.y[i] - tr.y[i - 1])
                dt = max(tr.t[i] - tr.t[i - 1], 1e-3)
                sp.append(d / dt)
            r, th, dth = orbit_stats(tr.x, tr.y, cx, cy)
            rp50 = float(np.median(r))
            rst = float(np.std(r))
            print("%4d %5d %6.1fs (%3.0f,%3.0f) (%3.0f,%3.0f) %9.0f %6.0f±%5.1f %s"
                  % (tr.id, len(tr.t), tr.t[-1] - tr.t[0], tr.x[0], tr.y[0],
                     tr.x[-1], tr.y[-1], float(np.median(sp)), rp50, rst,
                     "%.0f->%.0f" % (float(np.median(sp[:len(sp) // 2 + 1])),
                                     float(np.median(sp[len(sp) // 2:])))))
            if len(dth) > 4:
                ang = float(np.median(dth)) / max(np.median(np.diff(tr.t)), 1e-3)
                print("      角速度中位 %.1f °/s（真值 |spin| 78~106）  半径范围 %.0f~%.0f"
                      % (math.degrees(ang), min(r), max(r)))

        if a.dump and maps:
            os.makedirs(a.outdir, exist_ok=True)
            step = max(1, len(maps) // a.dump)
            for k in range(0, min(len(maps), step * a.dump), step):
                t, z = maps[k]
                v = ((z + 1.0) * 127.5).astype(np.uint8)
                v = cv2.applyColorMap(v, cv2.COLORMAP_TURBO)
                cv2.imwrite(os.path.join(a.outdir, "%s_%06.2f.jpg" % (fn, t - t0)), v)
            print("      热图已写入 %s/%s_*.jpg" % (a.outdir, fn))

    # 顺带：COUNT 段白形质心（判断是否每局都从盘心出发）
    print("\n===== COUNT 段白形质心 =====")
    for t, im, g in imgs[:min(len(imgs), 40)]:
        b, gg, r_ = cv2.split(im)
        m = ((b > 195) & (gg > 195) & (r_ > 195)).astype(np.uint8)
        m[:150, :] = 0
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        ncc, lbl, st, cen = cv2.connectedComponentsWithStats(m)
        if ncc < 2:
            continue
        i = 1 + int(np.argmax(st[1:, 4]))
        if st[i, 4] < 1500:
            continue
        print("  t=%6.2f  质心(%5.1f,%5.1f)  离盘心 %5.1fpx  面积%6d  bbox %dx%d"
              % (t - t0, cen[i][0], cen[i][1], math.hypot(cen[i][0] - cx, cen[i][1] - cy),
                 st[i, 4], st[i, 2], st[i, 3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
