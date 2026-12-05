# -*- coding: utf-8 -*-
"""把 [01] 的候选关联成轨迹，量每条轨迹的「径向恒定度」，用来分离圆轨道目标与椭圆背景。

物理依据
--------
`assets_spec.json`: 背景水波是 `bg_ax_uv=0.30 / bg_ay_uv=0.20` 的**椭圆**（半轴 225x100,
`bg_omega_rad_s=1.0`）。目标走的是**圆**轨道。两者投影到极坐标后有个硬区别：

  椭圆上的点   r(θ) 在 100~225 之间以 6.27s 为周期大幅振荡（径向速度大）
  圆轨道上的点 r 恒定（径向速度 0）

所以「同一条轨迹上 r 的标准差」是一个结构性判据，和亮度/锐度/运动量这些
（已全部否证）不在一个维度上。

本探针不碰实机、不写盘、不改 [01]，只把 rec 帧的候选做贪心关联后统计 r。

用法
----
python tools/lie/probe_radial_track.py --a logs/live13/rec_093408 --b logs/live14/rec_093631
python tools/lie/probe_radial_track.py --rec logs/live24/rec_114729 --top 8
"""

import argparse
import os
import re

import cv2
import numpy as np

from core.lie.detector import DiscMatchDetector

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
CENTER = (375.0, 250.0)


def read_meta(d):
    per = 6.2667
    p = os.path.join(d, "meta.txt")
    if os.path.isfile(p):
        for ln in open(p, encoding="utf-8"):
            if ln.startswith("period_sec="):
                per = float(ln.split("=", 1)[1])
    return per


def load_frames(d):
    o = []
    for f in sorted(os.listdir(d)):
        m = NAME.match(f)
        if m:
            o.append((int(m.group(1)), float(m.group(2)), os.path.join(d, f)))
    o.sort(key=lambda r: r[1])
    return o


def collect(d, topk=12, resp_min=0.07, period=None):
    per = period or read_meta(d)
    det = DiscMatchDetector(period_sec=per, resp_min=resp_min, topk=int(topk))
    fr = load_frames(d)
    t00 = fr[0][1] if fr else 0.0
    seq = []
    for n, t, p in fr:
        img = cv2.imread(p)
        if img is None:
            continue
        det.detect(img, t)
        pk = [(float(a), float(b), float(c)) for a, b, c in (det.last_peaks or [])]
        if pk:
            seq.append((t - t00, pk))
    return seq, per


def assoc(seq, gate=55.0, max_miss=2):
    """贪心最近邻关联。返回 tracks: [{'pts': [(t,x,y,sc)]}]。"""
    tracks = []
    for t, cands in seq:
        used = set()
        # 已存在的轨迹先认领最近的候选
        pairs = []
        for ti, tr in enumerate(tracks):
            last = tr["pts"][-1]
            for ci, c in enumerate(cands):
                d = ((c[0] - last[1]) ** 2 + (c[1] - last[2]) ** 2) ** 0.5
                if d <= gate:
                    pairs.append((d, ti, ci))
        pairs.sort()
        for d, ti, ci in pairs:
            if ti in used or ci in used:
                continue
            tracks[ti]["pts"].append((t, cands[ci][0], cands[ci][1], cands[ci][2]))
            tracks[ti]["miss"] = 0
            used.add(ti)
        for ci, c in enumerate(cands):
            if ci in used:
                continue
            tracks.append({"pts": [(t, c[0], c[1], c[2])], "miss": 0})
        for ti, tr in enumerate(tracks):
            if tr["pts"][-1][0] != t:
                tr["miss"] += 1
        tracks = [tr for tr in tracks if tr["miss"] <= max_miss]
    return tracks


def stats(tr):
    pts = tr["pts"]
    t = np.array([p[0] for p in pts])
    x = np.array([p[1] for p in pts])
    y = np.array([p[2] for p in pts])
    s = np.array([p[3] for p in pts])
    r = np.hypot(x - CENTER[0], y - CENTER[1])
    th = np.degrees(np.arctan2(y - CENTER[1], x - CENTER[0]))
    dt = np.diff(t)
    ok = dt > 1e-6
    v = np.hypot(np.diff(x), np.diff(y))[ok] / dt[ok] if ok.any() else np.array([0.0])
    return dict(n=len(pts), span=float(t[-1] - t[0]),
                r_mean=float(r.mean()), r_std=float(r.std()),
                r_min=float(r.min()), r_max=float(r.max()),
                th_span=float(np.ptp(th)),
                v_p50=float(np.percentile(v, 50)), v_p90=float(np.percentile(v, 90)),
                sc_p50=float(np.percentile(s, 50)))


def show(d, label, top=8, min_n=15):
    seq, per = collect(d)
    if not seq:
        print("[%s] 没有候选" % label)
        return
    tracks = assoc(seq)
    rows = [(stats(tr), tr) for tr in tracks]
    rows = [(s, tr) for s, tr in rows if s["n"] >= min_n]
    rows.sort(key=lambda r: (-r[0]["n"], r[0]["r_std"]))
    tmax = seq[-1][0]
    print("\n===== %s  (period %.4fs, %d 帧有候选/跨 %.1fs) =====" %
          (label, per, len(seq), tmax))
    print("  轨迹总数 %d（长度>=%d 的 %d 条）" % (len(tracks), min_n, len(rows)))
    if not rows:
        return
    print("  %-4s %5s %6s %7s %7s %6s %6s %7s %7s %6s" %
          ("#", "n", "span", "r_mean", "r_std", "r_min", "r_max", "v_p50", "v_p90", "sc50"))
    for i, (s, tr) in enumerate(rows[:top]):
        print("  %-4d %5d %6.1f %7.1f %7.1f %6.0f %6.0f %7.0f %7.0f %6.1f" %
              (i, s["n"], s["span"], s["r_mean"], s["r_std"], s["r_min"], s["r_max"],
               s["v_p50"], s["v_p90"], s["sc_p50"]))
    # 全部长轨迹里 r_std 最小的一批（径向最恒定的）
    long_rows = [r for r in rows if r[0]["n"] >= 0.5 * max(x[0]["n"] for x in rows)]
    long_rows.sort(key=lambda r: r[0]["r_std"])
    print("  —— 长轨迹中 r_std 最小的 3 条（圆轨道候选）——")
    for s, tr in long_rows[:3]:
        print("    n=%d span=%.1fs r=%.0f±%.1f (%.0f~%.0f) v_p50=%.0f sc50=%.1f" %
              (s["n"], s["span"], s["r_mean"], s["r_std"], s["r_min"], s["r_max"],
               s["v_p50"], s["sc_p50"]))
    # 开局（首帧）各候选及其后续 r_std —— 看 seed 该往哪条轨上押
    print("  首帧候选归属：")
    for ci, c in enumerate(seq[0][1][:6]):
        best = None
        for s, tr in rows:
            if any(abs(p[0] - seq[0][0]) < 1e-6 and abs(p[1] - c[0]) < 1 and abs(p[2] - c[1]) < 1
                   for p in tr["pts"]):
                best = (s, tr)
                break
        if best:
            s = best[0]
            print("    (%.0f,%.0f|%.1f) → n=%d r=%.0f±%.1f v_p50=%.0f sc50=%.1f" %
                  (c[0], c[1], c[2], s["n"], s["r_mean"], s["r_std"], s["v_p50"], s["sc_p50"]))
        else:
            print("    (%.0f,%.0f|%.1f) → 无后续" % (c[0], c[1], c[2]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec")
    ap.add_argument("--a")
    ap.add_argument("--b")
    ap.add_argument("--label", default="")
    ap.add_argument("--topk", type=int, default=12)
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--min-n", type=int, default=15)
    a = ap.parse_args()
    if a.a and a.b:
        show(a.a, os.path.basename(os.path.dirname(a.a)), a.top, a.min_n)
        show(a.b, os.path.basename(os.path.dirname(a.b)), a.top, a.min_n)
        return 0
    if not a.rec:
        ap.error("给 --rec 或 --a/--b")
    show(a.rec, a.label or os.path.basename(a.rec.rstrip("/\\")), a.top, a.min_n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
