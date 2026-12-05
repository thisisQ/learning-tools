# -*- coding: utf-8 -*-
"""用 --rec 录的 arena 帧离线复算 [01]，逐帧量「残差质量」+ 候选结构，定位双稳态成因。

为什么需要它
-----------
服务端只回一个全局 hitRatio，客户端真值 dump 是死代码（见 probe_gt_flag.py）。
于是「59.5% vs 31.7%」找不到可观测差异。但 `--rec` 把每局 TRACK 段（每 3 帧 1 张）
的 arena 裁切存成 JPG，帧名带绝对时间戳 —— 按原时间戳喂回 DiscMatchDetector 就能
复算「当时每帧有哪些候选、各多少分」，不需要碰实机、不需要真值。

关键用途：`--topk 12` 看真身到底排第几，`--excl-r 40` 看「排除盘心固定结构后」
top1 换成了谁、会不会形成一条稳定轨迹。

用法
----
python tools/lie/probe_resid_quality.py --rec logs/live13/rec_093408 --label live13_59.5
python tools/lie/probe_resid_quality.py --a logs/live13/rec_093408 --b logs/live14/rec_093631
python tools/lie/probe_resid_quality.py --rec logs/live13/rec_093408 --topk 12 --excl-r 40 --show 12
"""

import argparse
import os
import re

import cv2
import numpy as np

from core.lie.detector import DiscMatchDetector

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
CENTER = (375.0, 250.0)          # 750x500 arena 裁切的几何中心


def read_meta(rec_dir):
    per = 6.2667
    p = os.path.join(rec_dir, "meta.txt")
    if os.path.isfile(p):
        for ln in open(p, encoding="utf-8"):
            if ln.startswith("period_sec="):
                per = float(ln.split("=", 1)[1])
    return per


def load_frames(rec_dir):
    out = []
    for f in sorted(os.listdir(rec_dir)):
        m = NAME.match(f)
        if m:
            out.append((int(m.group(1)), float(m.group(2)), os.path.join(rec_dir, f)))
    out.sort(key=lambda r: r[1])
    return out


def dist(x, y):
    return ((x - CENTER[0]) ** 2 + (y - CENTER[1]) ** 2) ** 0.5


def run(rec_dir, label, resp_min=0.07, period=None, topk=3, excl_r=0.0, step=1):
    per = float(period) if period else read_meta(rec_dir)
    frames = load_frames(rec_dir)
    if not frames:
        print("[%s] 没有帧" % label)
        return None
    det = DiscMatchDetector(period_sec=per, resp_min=resp_min, topk=int(topk))
    rows = []
    t00 = frames[0][1]
    for i, (n, t, path) in enumerate(frames):
        if i % step:
            continue
        img = cv2.imread(path)
        if img is None:
            continue
        det.detect(img, t)
        pk = [tuple(p) for p in (getattr(det, "last_peaks", []) or [])]
        if not pk:
            rows.append(dict(t=t - t00, out=False, all=[], pick=None))
            continue
        keep = [p for p in pk if dist(p[0], p[1]) >= excl_r]
        pick = max(keep, key=lambda p: p[2]) if keep else None
        rows.append(dict(t=t - t00, out=True, all=pk, pick=pick,
                         n_center=sum(1 for p in pk if dist(p[0], p[1]) < excl_r)))
    return dict(label=label, per=per, rows=rows, topk=topk, excl_r=excl_r)


def summarize(r, show=0):
    rows = r["rows"]
    out = [x for x in rows if x["out"]]
    t_sp = rows[-1]["t"] if rows else 0.0
    print("\n===== %s  (period=%.4fs, %d 帧, 跨 %.2fs, topk=%d, excl_r=%.0f) =====" %
          (r["label"], r["per"], len(rows), t_sp, r["topk"], r["excl_r"]))
    if not out:
        print("  没有任何帧出峰")
        return
    fo = out[0]
    print("  首帧出峰 t=%.2fs  → 盲区 %.0f%%" % (fo["t"], 100.0 * fo["t"] / t_sp))
    print("  出峰帧 %d/%d = %.1f%%" % (len(out), len(rows), 100.0 * len(out) / len(rows)))

    s = np.array([x["all"][0][2] for x in out])
    print("  top1 score  p10 %.1f p50 %.1f p90 %.1f" % tuple(np.percentile(s, [10, 50, 90])))

    # 盘心占席：每个出峰帧里，有几个候选落在 excl_r 内
    if r["excl_r"] > 0:
        nc = np.array([x["n_center"] for x in out])
        print("  excl_r 内候选占比：平均 %.2f/帧，占满 top1 的帧 %.0f%%" %
              (nc.mean(), 100.0 * (nc > 0).mean()))
        picked = [x for x in out if x["pick"] is not None]
        print("  排除后仍有候选 %d/%d = %.1f%%" % (len(picked), len(out),
                                              100.0 * len(picked) / len(out)))
        if not picked:
            return
        src = [x for x in picked]
    else:
        src = out

    # 轨迹稳定性：相邻有效帧位置差（抽帧间隔 ~0.08s）
    picks = [(x["t"], x["pick"]) for x in src if x["pick"] is not None]
    dd = []
    for i in range(1, len(picks)):
        dt = picks[i][0] - picks[i - 1][0]
        if dt <= 1e-6:
            continue
        d = ((picks[i][1][0] - picks[i - 1][1][0]) ** 2 +
             (picks[i][1][1] - picks[i - 1][1][1]) ** 2) ** 0.5
        dd.append(d / dt)
    if dd:
        dd = np.array(dd)
        print("  逐帧速度 p50 %.0f p90 %.0f px/s  (>250 占比 %.0f%%)" %
              (np.percentile(dd, 50), np.percentile(dd, 90), 100.0 * (dd > 250).mean()))
    rad = np.array([dist(p[0], p[1]) for _, p in picks])
    print("  离盘心半径 p10 %.0f p50 %.0f p90 %.0f px" % tuple(np.percentile(rad, [10, 50, 90])))

    if show:
        print("  --- 首 %d 帧候选（x,y|score, 距离盘心）---" % show)
        for x in out[:show]:
            txt = "  ".join("%.0f,%.0f|%.1f(%.0f)" % (p[0], p[1], p[2], dist(p[0], p[1]))
                            for p in x["all"])
            print("    t=%.2f  %s" % (x["t"], txt))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec")
    ap.add_argument("--label", default="")
    ap.add_argument("--a")
    ap.add_argument("--b")
    ap.add_argument("--resp-min", type=float, default=0.07)
    ap.add_argument("--period", type=float, default=0.0)
    ap.add_argument("--topk", type=int, default=12)
    ap.add_argument("--excl-r", type=float, default=40.0)
    ap.add_argument("--show", type=int, default=12)
    ap.add_argument("--step", type=int, default=1)
    a = ap.parse_args()

    def go(d, lab):
        return run(d, lab, a.resp_min, a.period or None, a.topk, a.excl_r, a.step)

    if a.a and a.b:
        summarize(go(a.a, os.path.basename(os.path.dirname(a.a))), a.show)
        summarize(go(a.b, os.path.basename(os.path.dirname(a.b))), a.show)
        return 0
    if not a.rec:
        ap.error("给 --rec 或 --a/--b")
    summarize(go(a.rec, a.label or os.path.basename(a.rec.rstrip("/\\"))), a.show)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
