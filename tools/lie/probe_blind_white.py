"""盲区（t < P）失败归因：假峰到底落在白光余晖上，还是落在别处？

`--sweep wb` 已证明两件事：
  ① 盲区从第 4 帧起就没有任何灰度 >210 的像素（最大 204~209），
     所以 `white_blank + white_thr=210` 一字节不差 —— 不是开关坏了，是没东西可挖；
  ② 阈值降到 180 会把石盘本体一起挖掉（>170 有 5.8 万像素 ≈ 全帧 15%），
     响应直接黑屏（无输出帧 199→746）。

所以白光余晖如果真是病因，它必须落在 180~210 这个窄带里。本探针不改任何判据，
只回答三个问题：
  1. 盲区失败帧的 top-1 假峰，有多少落在「COUNT 帧的白光区（>210 膨胀后）」上？
  2. 真值本身有多少落在那个白光区里？（若真值就在白光下面，遮它必然自伤）
  3. 真值处响应 / 全图最大响应 的比值分布 —— 真身是被压掉了还是根本没峰？

跑法：
    python tools/lie/probe_blind_white.py --dir logs/rec_success
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import deque

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
import probe_pipeline_closed as P            # noqa: E402
from core.lie.detector import DiscMatchDetector   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/rec_success")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--hit", type=float, default=40.0)
    ap.add_argument("--dilate", type=int, default=24)
    ap.add_argument("--white-on", type=int, default=210)
    a = ap.parse_args()

    src = os.path.join(a.dir, "frames.avi")
    ts = P.load_ts(os.path.join(a.dir, "ts.csv"))
    lo, hi = P.auto_seg(src, 0, 0, 750, 500)
    truths, _ng, _nc = P.build_truth(src, 0, 0, 750, 500)
    seed = truths.get(lo - 1) or (376.0, 253.0)
    print("追踪段 %d..%d  盲区 = %d..%d" % (lo, hi, lo, lo + a.period - 1))

    det = DiscMatchDetector(period=a.period, blank_r=110, cursor_r=0)
    cap = cv2.VideoCapture(src)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,
                                  (2 * a.dilate + 1, 2 * a.dilate + 1))

    prev_gray = deque(maxlen=a.period + 1)   # 与 detector 同步的原始帧
    rows = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok or i > lo + a.period + 30:
            break
        t = ts[i] if i < len(ts) else i / 60.0
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        prev_gray.append(g)
        if i < lo:
            det.observe_count(frame, t, seed)
        else:
            cands = det.detect(frame, t)
            det.feed_lock((cands[0].cx, cands[0].cy) if cands else None)
            if lo <= i < lo + a.period and det.last_resp is not None:
                gt = truths.get(i)
                if gt is not None and len(prev_gray) > a.period:
                    pg = prev_gray[0]              # = 对齐用的那张 COUNT 帧
                    disc = pg > a.white_on
                    disc = (cv2.dilate(disc.astype(np.uint8) * 255, k) > 127
                            if disc.any() else np.zeros_like(disc))
                    pk = det.last_peaks[0] if det.last_peaks else None
                    resp = det.last_resp
                    gx, gy = int(round(gt[0])), int(round(gt[1]))
                    # 真值附近（±hit）的最大响应，用来看真身还有没有峰
                    y0, y1 = max(0, gy - 40), min(resp.shape[0], gy + 41)
                    x0, x1 = max(0, gx - 40), min(resp.shape[1], gx + 41)
                    loc = float(resp[y0:y1, x0:x1].max())
                    gmax = float(resp.max())
                    rows.append(dict(
                        i=i, err=(999.0 if pk is None else
                                  float(np.hypot(pk[0] - gt[0], pk[1] - gt[1]))),
                        no_pk=pk is None,
                        pk_in_disc=(pk is not None and disc[int(round(pk[1])),
                                                            int(round(pk[0]))] > 0),
                        pk_in_band=(pk is not None and pk[1] < 156),
                        gt_in_disc=bool(disc[gy, gx] > 0),
                        loc_ratio=(loc / gmax if gmax > 0 else 0.0),
                        dmax_in_disc=float(disc.mean())))
        i += 1
    cap.release()

    if not rows:
        print("没有可分析帧")
        return 1
    err = np.array([r["err"] for r in rows])
    hit = err <= a.hit
    n = len(rows)
    print("\n盲区 %d 帧，命中 %d（%.1f%%）" % (n, hit.sum(), 100.0 * hit.mean()))

    def frac(sel, key):
        sub = [r for r in rows if sel(r)]
        return (100.0 * sum(1 for r in sub if r[key]) / len(sub)) if sub else float("nan")

    print("\n=== 白光区（COUNT 帧 >%d 膨胀 %d，占画面 %.2f%%）==="
          % (a.white_on, a.dilate, 100.0 * np.mean([r["dmax_in_disc"] for r in rows])))
    print("  失败帧 top-1 落在白光区      %5.1f%%"
          % frac(lambda r: r["err"] > a.hit, "pk_in_disc"))
    print("  命中帧 top-1 落在白光区      %5.1f%%"
          % frac(lambda r: r["err"] <= a.hit, "pk_in_disc"))
    print("  真值本身落在白光区            %5.1f%%"
          % frac(lambda r: True, "gt_in_disc"))
    print("  失败帧 top-1 落在顶部数字带  %5.1f%%"
          % frac(lambda r: r["err"] > a.hit, "pk_in_band"))
    print("  命中帧 top-1 落在顶部数字带  %5.1f%%"
          % frac(lambda r: r["err"] <= a.hit, "pk_in_band"))
    fe = np.array([r["err"] for r in rows if r["err"] > a.hit])
    if len(fe):
        print("\n  失败帧 err p50 %.0fpx  p90 %.0fpx  (>P 的说明直接跳到别的峰)"
              % (np.median(fe), np.percentile(fe, 90)))

    print("\n=== 真身还有没有峰（真值±40px 内最大响应 / 全图最大）===")
    for nm, sel in (("命中", lambda r: r["err"] <= a.hit),
                    ("失败", lambda r: r["err"] > a.hit)):
        sub = np.array([r["loc_ratio"] for r in rows if sel(r)])
        if len(sub):
            print("  %-4s n=%3d  p10 %.2f  p50 %.2f  p90 %.2f  >=0.9 占 %4.1f%%"
                  % (nm, len(sub), np.percentile(sub, 10),
                     np.median(sub), np.percentile(sub, 90),
                     100.0 * (sub >= 0.9).mean()))
    print("\n  解读：失败帧若 p50 已经接近 1，说明真身有峰但被别的峰挤到第 2/3 名；")
    print("       若 p50 只有 0.3~0.5，说明真身那里根本没峰，问题在参考帧而不在排序。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
