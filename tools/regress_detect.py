# -*- coding: utf-8 -*-
"""03 §4 精检加速的回归对比工具（改 matcher 前存基线，改完对比）。

为什么需要它：性能优化最容易出的错是「快了但瞎了」—— 少识别一只怪不会报错、
不会崩，只会表现成挂机时人物对着空气站着。唯一的发现方式就是拿改之前的答案
当标准答案，改完再考同一张图。

用法：
    python tools/regress_detect.py --save logs/regress_before.json
    python tools/regress_detect.py --compare logs/regress_before.json

合格线（--compare 自动判）：
    1. NMS 后框数不能少
    2. 同一只怪的最高分差 < 0.03
    3. 整帧耗时下降（本次优化的目的）

两帧的作用：
    mapgrab_live3.png  1707x960 实跑帧，本图 7 种怪全在，带右侧黑边
    diag_now2.png      1366x768 实跑帧，花蘑菇主场景
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

from core import config as C
from core.matcher import Matcher

FRAMES = (("logs/mapgrab_live3.png", 104040000),
          ("logs/diag_now2.png", 104040000))
RUNS = 3
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _mob_ids(mapid: int):
    """本图怪种（引擎实跑口径）。地图数据缺失就退回全库。"""
    try:
        from core.mapdata import load as load_map
        md = load_map(mapid)
        if md is not None:
            ids = set(md.mob_ids())
            if ids:
                return ids
    except Exception as e:
        print("  [warn] 地图 %d 读不到：%s，改跑全库" % (mapid, e))
    return None


def measure(m: Matcher, frame, ids, runs: int = RUNS) -> dict:
    """跑 runs 次取最后一次（第一次要吃 _fine_items 的磁盘缓存）。"""
    calls = [0]
    orig = Matcher._match_roi

    def wrap(self, *a, **kw):
        calls[0] += 1
        return orig(self, *a, **kw)

    Matcher._match_roi = wrap
    try:
        for _ in range(max(1, runs)):
            calls[0] = 0
            r = m.detect(frame, mob_ids=ids)
    finally:
        Matcher._match_roi = orig

    per = collections.defaultdict(lambda: [0, 0.0])
    for d in r.detections:
        per[str(d.mob_id)][0] += 1
        per[str(d.mob_id)][1] = max(per[str(d.mob_id)][1], round(float(d.score), 4))
    return {
        "coarse_candidates": int(r.coarse_candidates),
        "verified": int(r.verified),
        "raw_boxes": int(r.raw_boxes),
        "nms": len(r.detections),
        "roi_calls": int(calls[0]),
        "coarse_ms": round(float(r.coarse_ms), 1),
        "verify_ms": round(float(r.verify_ms), 1),
        "fine_ms": round(float(r.fine_ms), 1),
        "total_ms": round(float(r.total_ms), 1),
        "per_mob": {k: v for k, v in sorted(per.items())},
    }


def collect() -> dict:
    cfg = C.get()
    m = Matcher(cfg)
    print(m.info())
    print()
    out = {}
    for rel, mapid in FRAMES:
        path = os.path.join(ROOT, rel)
        f = cv2.imread(path, cv2.IMREAD_COLOR)          # BGR，实跑链路零转换
        if f is None:
            print("[skip] 读不到 %s" % rel)
            continue
        ids = _mob_ids(mapid)
        print("[帧] %s %dx%d  怪种 %s" % (rel, f.shape[1], f.shape[0],
                                         sorted(ids) if ids else "全库"))
        rec = measure(m, f, ids)
        rec["mapid"] = mapid
        out[rel] = rec
        print("     候选 %d → 验证 %d → 原始框 %d → NMS %d | ROI 调用 %d"
              % (rec["coarse_candidates"], rec["verified"], rec["raw_boxes"],
                 rec["nms"], rec["roi_calls"]))
        print("     粗检 %.1f  验证 %.1f  精检 %.1f  总 %.1f ms"
              % (rec["coarse_ms"], rec["verify_ms"], rec["fine_ms"], rec["total_ms"]))
        print("     逐只 %s" % rec["per_mob"])
        print()
    return out


def compare(base: dict, now: dict) -> int:
    print("=" * 74)
    print("回归对比（基线 → 现在）")
    print("=" * 74)
    bad = 0
    for rel, b in base.items():
        n = now.get(rel)
        if n is None:
            print("[失败] %s 这次没跑到" % rel)
            bad += 1
            continue
        print("\n%s" % rel)
        # 1) 框数
        ok_cnt = n["nms"] >= b["nms"]
        print("  框数      %3d → %3d   %s" % (b["nms"], n["nms"], "OK" if ok_cnt else "少了！"))
        if not ok_cnt:
            bad += 1
        # 2) 逐只分数
        drops = []
        lost = []
        for mid, (cnt, sc) in b["per_mob"].items():
            cur = n["per_mob"].get(mid)
            if cur is None:
                lost.append(mid)
                continue
            if sc - cur[1] > 0.03:
                drops.append((mid, sc, cur[1]))
            elif cur[0] < cnt:
                drops.append((mid, "%d只" % cnt, "%d只" % cur[0]))
        if lost:
            print("  丢怪      %s   ← 整只消失" % ", ".join(lost))
            bad += 1
        if drops:
            print("  退步      %s   ← 分数掉/框变少" % drops)
            bad += 1
        if not lost and not drops:
            print("  逐只      %d 只分数与框数均无退步   OK" % len(b["per_mob"]))
        # 3) 耗时
        d = b["total_ms"] - n["total_ms"]
        flag = "OK" if d > 0 else "没快"
        print("  耗时      %.1f → %.1f ms  (%+.1f, %+.0f%%)   %s"
              % (b["total_ms"], n["total_ms"], -d,
                 -d / max(1e-6, b["total_ms"]) * 100, flag))
        print("  精检      %.1f → %.1f ms | ROI 调用 %d → %d"
              % (b["fine_ms"], n["fine_ms"], b["roi_calls"], n["roi_calls"]))
    print()
    print("=" * 74)
    print("结论：%s" % ("全部通过" if bad == 0 else "%d 项未过" % bad))
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", metavar="PATH", help="存基线 JSON")
    ap.add_argument("--compare", metavar="PATH", help="对比基线 JSON")
    a = ap.parse_args()
    now = collect()
    if a.save:
        os.makedirs(os.path.dirname(os.path.join(ROOT, a.save)) or ".", exist_ok=True)
        with open(os.path.join(ROOT, a.save), "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False, indent=2)
        print("已存基线 → %s" % a.save)
    if a.compare:
        with open(os.path.join(ROOT, a.compare), encoding="utf-8") as f:
            base = json.load(f)
        return 1 if compare(base, now) else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
