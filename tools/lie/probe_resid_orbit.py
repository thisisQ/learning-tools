# -*- coding: utf-8 -*-
"""只读：把整周期残差里的团块质心串成轨迹，量目标的真实运动规律。

为什么存在：
  服务端真值（probe_server_records.py）给出 speed 95~121（均值 109）、
  |spin| 78~106、方向随机、passRatio 恒 0.6；背景 bg_omega 恒 1.0。
  画面结构（probe_target_orbit.py 已量）：倒计时段真身在盘心、清晰白形、原地自转；
  追踪段真身透明只剩折射（refract_scale=2.0），而 14 个诱饵在追踪段出的
  「低边缘密度」团块与真身同分，单帧分不开。

  但整周期残差（absdiff(curr, hist[t-P])）不一样：背景波动周期就是 P，
  会被消掉；**诱饵静止**也会被消掉；只有真身在动，才会留下残差。
  实测 live13 的 4 个时刻，残差图里只有 1~2 个直径 100~150px 的团块
  —— 这是目前唯一能「唯一分离真身」的判据。

  本探针不做检测器替代，只回答一个问题：这些团块质心的轨迹是什么形状？
  圆形（r 恒定、θ 匀速）/ 折返 / 随机游走。答案决定 servo 该怎么预测。

用法：
  python tools/lie/probe_resid_orbit.py --dir logs/live13/rec_093408
  python tools/lie/probe_resid_orbit.py --dir logs/live24/rec_114729 --dump 12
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


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    return sorted(out, key=lambda r: r[1])


def resid(a, b, k=41):
    """a=curr, b=t-P 参考帧；相位相关对齐后取归一化残差（valid 掩膜防黑边假峰）。"""
    (dx, dy), resp = cv2.phaseCorrelate(b, a)
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    b2 = cv2.warpAffine(b, M, (b.shape[1], b.shape[0]),
                        flags=cv2.INTER_LINEAR, borderValue=0)
    valid = cv2.warpAffine(np.ones_like(b), M, (b.shape[1], b.shape[0]),
                           flags=cv2.INTER_NEAREST, borderValue=0)
    r = np.abs(a - b2) * valid
    num = cv2.boxFilter(r, -1, (k, k))
    den = cv2.boxFilter(valid, -1, (k, k))
    r = num / np.maximum(den, 1e-3)
    r[valid < 0.99] = 0.0
    return r, dx, dy, resp


def blobs(r, k, thr_ratio=0.45, edge=60):
    m = r.copy()
    if edge > 0:
        m[:edge, :] = 0
        m[-edge:, :] = 0
        m[:, :edge] = 0
        m[:, -edge:] = 0
    hi = float(m.max())
    if hi < 1e-6:
        return [], hi
    bw = (m >= hi * thr_ratio).astype(np.uint8)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    ncc, lbl, st, cen = cv2.connectedComponentsWithStats(bw)
    out = []
    for i in range(1, ncc):
        x, y, w, h, a = st[i]
        if a < 250:          # 太小的当噪声（41 窗口下 100px 团块 >2000）
            continue
        out.append({"x": float(cen[i][0]), "y": float(cen[i][1]),
                    "area": int(a), "w": int(w), "h": int(h),
                    "v": float(r[int(cen[i][1]), int(cen[i][0])])})
    out.sort(key=lambda o: -o["area"])
    return out, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--center", default="375,250")
    ap.add_argument("--period", type=float, default=6.2667)
    ap.add_argument("--k", type=int, default=41)
    ap.add_argument("--thr", type=float, default=0.45)
    ap.add_argument("--start", type=float, default=0.0, help="从 t0+start 开始（跳过 COUNT）")
    ap.add_argument("--dump", type=int, default=0, help="画前 N 帧残差+质心")
    ap.add_argument("--outdir", default="logs/orbit")
    a = ap.parse_args()

    cx, cy = [float(v) for v in a.center.split(",")]
    fr = frames(a.dir)
    if not fr:
        print("没有帧")
        return 1
    t0 = fr[0][1]
    ts = [x[1] for x in fr]
    gs = []
    for n, t, p in fr:
        im = cv2.imread(p)
        gs.append(np.float32(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)))

    rows = []
    dump_imgs = []
    for i, (n, t, p) in enumerate(fr):
        if t - t0 < a.start:
            continue
        j = int(np.argmin([abs(x - (t - a.period)) for x in ts]))
        if abs(ts[j] - (t - a.period)) > 0.25:
            continue          # t-P 落在录制窗口外，跳过（别用近似参考帧）
        r, dx, dy, resp = resid(gs[i], gs[j], a.k)
        bs, hi = blobs(r, a.k, a.thr)
        if not bs:
            rows.append({"t": round(t - t0, 3), "n": 0})
            continue
        b0 = bs[0]
        r_ = math.hypot(b0["x"] - cx, b0["y"] - cy)
        th = math.degrees(math.atan2(b0["y"] - cy, b0["x"] - cx))
        rows.append({"t": round(t - t0, 3), "n": len(bs),
                     "x": round(b0["x"], 1), "y": round(b0["y"], 1),
                     "area": b0["area"], "r": round(r_, 1), "th": round(th, 1),
                     "v": round(b0["v"], 1),
                     "x2": round(bs[1]["x"], 1) if len(bs) > 1 else None,
                     "y2": round(bs[1]["y"], 1) if len(bs) > 1 else None,
                     "area2": bs[1]["area"] if len(bs) > 1 else None,
                     "dx": round(dx, 2), "dy": round(dy, 2), "resp": round(resp, 3)})
        if a.dump and len(dump_imgs) < a.dump:
            v = ((r / (r.max() + 1e-6)) * 255).clip(0, 255).astype(np.uint8)
            v = cv2.applyColorMap(v, cv2.COLORMAP_TURBO)
            for b in bs[:2]:
                cv2.circle(v, (int(b["x"]), int(b["y"])), 9, (255, 255, 255), 2)
            cv2.putText(v, "t=%.1f n=%d" % (t - t0, len(bs)), (10, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            dump_imgs.append(v)

    got = [r for r in rows if r.get("n")]
    print("目录 %s  残差帧 %d / 有效 %d" % (a.dir, len(rows), len(got)))
    print("%6s %3s %6s %6s %7s %7s %7s %6s %7s"
          % ("t", "n", "x", "y", "area", "r", "theta", "v", "resp"))
    step = max(1, len(got) // 40)
    for k in range(0, len(got), step):
        o = got[k]
        print("%6.2f %3d %6.0f %6.0f %7d %7.1f %7.1f %6.1f %7.3f"
              % (o["t"], o["n"], o["x"], o["y"], o["area"], o["r"], o["th"], o["v"], o["resp"]))

    if len(got) > 4:
        xs = np.array([o["x"] for o in got])
        ys = np.array([o["y"] for o in got])
        tt = np.array([o["t"] for o in got])
        rr = np.array([o["r"] for o in got])
        th = np.unwrap(np.radians([o["th"] for o in got]))
        sp = []
        for i in range(1, len(xs)):
            dt = tt[i] - tt[i - 1]
            if dt > 0:
                sp.append(math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]) / dt)
        print("\n--- 轨迹统计（n=%d，%d 帧带双团块）---" % (len(got),
                                                       sum(1 for o in got if o["n"] > 1)))
        print("r    : p10 %.0f  p50 %.0f  p90 %.0f   std %.1f   [%.0f..%.0f]"
              % (*np.percentile(rr, [10, 50, 90]), rr.std(), rr.min(), rr.max()))
        if sp:
            print("速度 : p10 %.0f  p50 %.0f  p90 %.0f   （真值 95~121，均值 109）"
                  % tuple(np.percentile(sp, [10, 50, 90])))
        if len(th) > 4:
            pw = np.polyfit(tt, th, 1)[0]
            res = th - np.polyval(np.polyfit(tt, th, 1), tt)
            print("角速度: %.1f °/s （真值 |spin| 78~106）  theta 直线拟合残差 std %.1f°"
                  % (math.degrees(pw), math.degrees(res.std())))
        print("离盘心最远 %.0f px，最近 %.0f px" % (rr.max(), rr.min()))
        # 双团块时，两块的间距（看是不是固定结构）
        gaps = []
        for o in got:
            if o["n"] > 1 and o["x2"] is not None:
                gaps.append(math.hypot(o["x2"] - o["x"], o["y2"] - o["y"]))
        if gaps:
            print("双团块间距: p50 %.0f  [%.0f..%.0f]  帧数 %d"
                  % (np.median(gaps), min(gaps), max(gaps), len(gaps)))

    os.makedirs(a.outdir, exist_ok=True)
    tag = os.path.basename(a.dir.rstrip("/\\"))
    with open(os.path.join(a.outdir, "orbit_%s.json" % tag), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    if dump_imgs:
        cols = 4
        while len(dump_imgs) % cols:
            dump_imgs.append(np.zeros_like(dump_imgs[0]))
        grid = np.vstack([np.hstack(dump_imgs[i:i + cols])
                          for i in range(0, len(dump_imgs), cols)])
        p = os.path.join(a.outdir, "resid_%s_grid.png" % tag)
        cv2.imwrite(p, grid)
        print("\n残差+质心图 -> %s" % p)
    print("轨迹 json -> %s" % os.path.join(a.outdir, "orbit_%s.json" % tag))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
