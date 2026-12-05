# -*- coding: utf-8 -*-
"""NMS 半径 / topk 的离线 A/B（只读，不改现役默认值）。

背景
----
第 31 局实机（sid 19）trace 显示：每帧候选数 p50 = p90 = max = **3**（`topk=3`），
同帧候选间距 min = p10 = **120**（`nms_r=120` 硬边），而石盘半径实测约 **107px**。
也就是说单个候选的 NMS 禁区（直径 240px）比整个石盘还大：盘内一冒出比真身分高的
假峰，`cv2.circle(work,(px,py),120,-1.0,-1)` 就把真身抹掉；再叠加 topk 只取全局
前三，盘外三个高分假峰即可把真身永久挤出候选池。

但这套推理有一个前提必须先验：**改 NMS/topk 到底动得到哪一层？**
  · `cands[0]` 永远是全局最大残差峰 —— NMS 只抹「已选峰周围」，topk 只是取前 k 个，
    两者都碰不到第 1 名。所以 `bypass`（吃 top-1 的闭环 `closed c0`）理论上一字节
    不会变，它是**结构上不可能被这刀影响的口径**；
  · 真正会变的是 `full`（[01] -> [03] -> [04]，tracker 用全部候选做指派）。

两种模式：
  closed  `[01]` bypass + hist 自灌 top-1（= diag2 的 closed c0 口径），量 Recall
  full    `[01] -> [03] -> [04]`（现役四层），量这刀真正能改到的位置

口径与 `probe_pipeline_closed --sweep diag2` 完全一致：cursor_r=0、blank_r=110、
prev_white_fill=False、真值 = 绿准心（回退 cursor.csv）、命中 = 距离 ≤ `--hit`（40px）。

用法
----
PYTHONPATH=. python tools/lie/probe_nms_ab.py --dir logs/rec_success --mode closed
PYTHONPATH=. python tools/lie/probe_nms_ab.py --dir logs/rec_success --mode full
PYTHONPATH=. python tools/lie/probe_nms_ab.py --dir logs/rec_success --mode full --cfg 60,8
"""

import argparse
import math
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe_pipeline_closed as PB          # noqa: E402
from core.lie import DiscMatchDetector      # noqa: E402

# (名字, nms_r, topk)。n120/k3 是现役默认，其余只走构造器参数。
DEFAULT_CFGS = [
    ("n120 k3 (现役)", 120, 3),
    ("n40  k3", 40, 3),
    ("n120 k8", 120, 8),
    ("n40  k8", 40, 8),
    ("n60  k8", 60, 8),
]


def collect_closed(cfgs, a, src, ts, truths, lo_seg, hi_seg, seed, base_dir):
    """bypass 口径：只吃 cands[0]，hist 自灌 top-1。"""
    dets = []
    for _nm, nr, tk in cfgs:
        d = DiscMatchDetector(period=a.period, blank_r=a.blank_r, cursor_r=0,
                              nms_r=nr, topk=tk, prev_white_fill=False)
        d.reset()
        dets.append(d)

    cap = cv2.VideoCapture(src)
    curb = PB.load_cursor(os.path.join(base_dir, "cursor.csv"))
    recs = [[] for _ in cfgs]
    t_cost = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok or (a.max_frames and i > a.max_frames) or i > hi_seg + 60:
            break
        t = ts[i] if i < len(ts) else i / 60.0
        cur = curb.get(i)
        is_count = i < lo_seg
        t1 = time.perf_counter()
        got = []
        for d in dets:
            d.set_cursor(cur)
            if is_count:
                d.observe_count(frame, t, seed)
                got.append(None)
            else:
                got.append(d.detect(frame, t))
        t_cost.append(time.perf_counter() - t1)
        if lo_seg <= i <= hi_seg:
            g = truths.get(i)
            for k, d in enumerate(dets):
                cs = got[k] or []
                if g is None:
                    recs[k].append((i, "LOST", 999.0, 0, len(cs), 999.0))
                    continue
                dmin = min((math.hypot(c.cx - g[0], c.cy - g[1]) for c in cs),
                           default=999.0)
                if not cs:
                    recs[k].append((i, "LOST", 999.0, 1, 0, dmin))
                else:
                    c = cs[0]
                    d.feed_lock((c.cx, c.cy))       # 闭环：hist 自灌 top-1
                    recs[k].append((i, "LOCK",
                                    math.hypot(c.cx - g[0], c.cy - g[1]),
                                    1, len(cs), dmin))
        i += 1
    cap.release()
    return recs, t_cost


def collect_full(cfgs, a, src, ts, truths, lo_seg, hi_seg, seed, base_dir):
    """full 口径：现役四层 [01]->[03]->[04]，tracker 吃全部候选。"""
    runners = []
    for nm, nr, tk in cfgs:
        b = dict(period=a.period, blank_r=a.blank_r, cursor_r=0,
                 prev_white_fill=False, nms_r=nr, topk=tk)
        r = PB._FullRunner(b, lo_seg, hi_seg)
        r.reset(seed)
        r.name = nm
        runners.append(r)

    cap = cv2.VideoCapture(src)
    curb = PB.load_cursor(os.path.join(base_dir, "cursor.csv"))
    recs = [[] for _ in cfgs]
    t_cost = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok or (a.max_frames and i > a.max_frames) or i > hi_seg + 60:
            break
        t = ts[i] if i < len(ts) else i / 60.0
        cur = curb.get(i)
        is_count = i < lo_seg
        t1 = time.perf_counter()
        locks = []
        for r in runners:
            locks.append(r.tick(i, frame, t, cur, is_count))
        t_cost.append(time.perf_counter() - t1)
        if lo_seg <= i <= hi_seg:
            g = truths.get(i)
            for k, r in enumerate(runners):
                pk = getattr(r.det, "last_peaks", None) or []
                if g is None:
                    recs[k].append((i, "LOST", 999.0, 0, len(pk), 999.0))
                    continue
                dmin = min((math.hypot(p[0] - g[0], p[1] - g[1]) for p in pk),
                           default=999.0)
                lock = locks[k]
                if lock is None:
                    recs[k].append((i, "LOST", 999.0, 1, len(pk), dmin))
                else:
                    recs[k].append((i, lock.mode,
                                    math.hypot(lock.x - g[0], lock.y - g[1]),
                                    1, len(pk), dmin))
        i += 1
    cap.release()
    return recs, t_cost


def report(cfgs, recs, t_cost, a, lo_seg, mode):
    segs = (("盲区 t<P", lambda k: k < lo_seg + a.period),
            ("P..2P", lambda k: lo_seg + a.period <= k < lo_seg + 2 * a.period),
            ("t>=2P", lambda k: k >= lo_seg + 2 * a.period))

    print("\n=== 候选 Recall：真值进 cands/peaks（<=%.0fpx，TRACK 段）===" % a.recall_r)
    h = "%-14s %6s %8s %8s %8s %8s %8s"
    print(h % ("配置", "帧数", "无候选%", "Recall@%.0f" % a.recall_r,
               "Recall@40", "候选p50", "最近距p50"))
    for k, (nm, _nr, _tk) in enumerate(cfgs):
        rr = [x for x in recs[k] if x[3]]
        if not rr:
            continue
        ncan = np.array([x[4] for x in rr])
        dm = np.array([x[5] for x in rr])
        print(h % (nm, len(rr), "%.1f%%" % (100.0 * np.mean(ncan == 0)),
                   "%.1f%%" % (100.0 * np.mean(dm <= a.recall_r)),
                   "%.1f%%" % (100.0 * np.mean(dm <= a.hit)),
                   "%.0f" % float(np.median(ncan)),
                   "%.0f" % float(np.median(dm))))

    print("\n=== 候选 Recall 分段 ===")
    print(h % ("配置", "", "", "盲区", "P..2P", "t>=2P", "全段"))
    for k, (nm, _nr, _tk) in enumerate(cfgs):
        rr = [x for x in recs[k] if x[3]]
        if not rr:
            continue
        cells = []
        for _n, fn in segs:
            sub = [x[5] for x in rr if fn(x[0])]
            cells.append(100.0 * np.mean([d <= a.recall_r for d in sub])
                         if sub else float("nan"))
        print(h % (nm, "", "", "%.1f%%" % cells[0], "%.1f%%" % cells[1],
                   "%.1f%%" % cells[2],
                   "%.1f%%" % (100.0 * np.mean([x[5] <= a.recall_r for x in rr]))))

    tag = "closed c0（bypass，吃 top-1）" if mode == "closed" else "full（[01]->[03]->[04]）"
    print("\n=== %s 命中（hit<=%.0fpx）===" % (tag, a.hit))
    print(h % ("配置", "全段", "盲区", "P..2P", "t>=2P", "err50", "LOCK%"))
    for k, (nm, _nr, _tk) in enumerate(cfgs):
        rr = [x for x in recs[k] if x[3]]
        if not rr:
            continue
        cells = []
        for _n, fn in segs:
            sub = [x for x in rr if fn(x[0])]
            cells.append(100.0 * np.mean([x[2] <= a.hit for x in sub])
                         if sub else float("nan"))
        e = np.array([x[2] for x in rr])
        print(h % (nm, "%.1f%%" % (100.0 * (e <= a.hit).mean()),
                   "%.1f%%" % cells[0], "%.1f%%" % cells[1],
                   "%.1f%%" % cells[2], "%.1f" % float(np.median(e)),
                   "%.0f" % (100.0 * np.mean([x[1] == "LOCK" for x in recs[k]]))))

    tc = np.array(t_cost)
    print("\n=== 性能（%d 套合计/帧）===\n  单帧 p50 %.1fms  单套折算 p50 %.1fms"
          % (len(cfgs), 1000 * float(np.median(tc)),
             1000 * float(np.median(tc)) / len(cfgs)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/rec_success")
    ap.add_argument("--src", default="")
    ap.add_argument("--seg", default="")
    ap.add_argument("--mode", choices=("closed", "full"), default="closed")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--hit", type=float, default=40.0)
    ap.add_argument("--blank-r", type=int, default=110)
    ap.add_argument("--recall-r", type=float, default=50.0,
                    help="候选算命中真身的距离门限（默认 50px）")
    ap.add_argument("--cfg", action="append", default=[],
                    help="nms_r,topk；可重复。不给则跑 DEFAULT_CFGS")
    ap.add_argument("--max-frames", type=int, default=0)
    a = ap.parse_args()

    src = a.src or os.path.join(a.dir, "frames.avi")
    if not os.path.exists(src):
        print("找不到录像 %s" % src)
        return 1
    base_dir = os.path.dirname(src)
    ts = PB.load_ts(os.path.join(base_dir, "ts.csv"))

    cap0 = cv2.VideoCapture(src)
    if not cap0.isOpened():
        print("打不开 %s" % src)
        return 1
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

    t0 = time.perf_counter()
    truths, n_green, n_cur = PB.build_truth(src, 0, 0, fw, fh)
    print("追踪段 %d..%d（%.1fs）  真值 %d 帧（绿准心 %d + cursor %d）  加载 %.1fs"
          % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0, len(truths),
             n_green, n_cur, time.perf_counter() - t0))
    seed = truths.get(lo_seg - 1) or (376.0, 253.0)

    cfgs = DEFAULT_CFGS
    if a.cfg:
        cfgs = [("n%d k%d" % (int(v.split(",")[0]), int(v.split(",")[1])),
                 int(v.split(",")[0]), int(v.split(",")[1])) for v in a.cfg]
    print("模式 %s   配置 %d 套：%s"
          % (a.mode, len(cfgs), " | ".join(nm for nm, _, _ in cfgs)))

    fn = collect_closed if a.mode == "closed" else collect_full
    recs, t_cost = fn(cfgs, a, src, ts, truths, lo_seg, hi_seg, seed, base_dir)
    if not any(recs):
        print("没录到有效帧")
        return 1
    report(cfgs, recs, t_cost, a, lo_seg, a.mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
