"""量 [01] 峰位精度与容差曲线（离线，带真值）。

为什么要重做一版：`probe_pipeline_closed` 只报 `hit<=40px` 一个点，
没法反推「服务端判定半径到底多大」，也没法看「argmax 抖动」在
不同容差下的代价。本探针在 rec_success 上跑**闭环**（feed_lock 回灌
hist，与实机同源），输出：

  1. 容差曲线 40/55/70/90/110/130px 的通过率 —— 与实机 hitRatio 对照，
     可以反推服务端真实判定半径（实机 38% 落在哪一格）。
  2. argmax vs 局部质心（r40/r55，阈值 .70/.85/.90）的定位精度对比。
     现役 `boxFilter(ksize=111)` 会把残差晕成 111px 平顶，argmax 在平顶上
     抖 20~40px；如果质心能把 err 压下来，它就是纯精度收益、不动判据。

用法：
  python tools/lie/probe_peak_prec.py                 # 闭环 + oracle 两路
  python tools/lie/probe_peak_prec.py --oracle        # 只跑天花板
"""

import argparse
import os
import sys

import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from core.lie.detector import DiscMatchDetector          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
D = os.path.join(ROOT, "logs", "rec_success")
LO_SEG, HI_SEG = 376, 1460   # 数组下标（judge_gray 从 rec 帧 1544 起）
TOLS = (40.0, 55.0, 70.0, 90.0, 110.0, 130.0)


def _centroid(resp, cx, cy, r, k):
    h, w = resp.shape
    x0, x1 = max(0, int(cx) - r), min(w, int(cx) + r + 1)
    y0, y1 = max(0, int(cy) - r), min(h, int(cy) + r + 1)
    sub = resp[y0:y1, x0:x1]
    pk = float(resp[int(cy), int(cx)])
    if pk <= 0:
        return float(cx), float(cy)
    wt = np.where(sub >= pk * k, sub - pk * k, 0.0).astype(np.float64)
    s = wt.sum()
    if s <= 0:
        return float(cx), float(cy)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    return float((wt * xx).sum() / s), float((wt * yy).sum() / s)


def run(oracle_only=False, ksize=111):
    cross = np.load(os.path.join(D, "judge_cross_1544_3004.npy"))
    gray = np.load(os.path.join(D, "judge_gray_1544_3004.npy"))
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    cfgs = [("oracle", True)] if oracle_only else [("closed", False), ("oracle", True)]
    print("场次 rec_success  判定段 %d..%d  真值可用 %d 帧  ksize=%d"
          % (LO_SEG, HI_SEG, has.sum(), ksize))

    stats = {}
    for name, oracle in cfgs:
        det = DiscMatchDetector(period=376, ksize=ksize, resp_min=0.5)
        rows = []                       # (i, has_peak, [x,y] 各定位方式)
        for i in range(len(gray)):
            bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
            cands = det.detect(bgr, i / 59.9)
            resp = det.last_resp
            item = (i, False, None)
            if LO_SEG <= i <= HI_SEG and cands and resp is not None:
                c = cands[0]
                cx = max(0, min(resp.shape[1] - 1, int(round(c.cx))))
                cy = max(0, min(resp.shape[0] - 1, int(round(c.cy))))
                pos = {"argmax": (c.cx, c.cy)}
                for tag, r, k in (("cen40/.90", 40, 0.90),
                                  ("cen55/.85", 55, 0.85),
                                  ("cen55/.70", 55, 0.70)):
                    pos[tag] = _centroid(resp, cx, cy, r, k)
                item = (i, True, pos)
                if oracle:
                    # 天花板：[04] 回灌真值，下一周期抹的位置正确
                    det.feed_lock((tx[i], ty[i]))
                else:
                    det.feed_lock(pos["argmax"])
            rows.append(item)
        stats[name] = rows
        print("  %-7s 出峰 %d 帧" % (name, sum(1 for r in rows if r[1])))

    print("\n%-9s %-10s %6s %7s %7s %7s %7s %7s %7s"
          % ("配置", "定位", "覆盖", "err50", "40px", "55px", "70px",
             "90px", "110px"))
    for name, rows in stats.items():
        idx = [i for i, hp, p in rows if hp and has[i]]
        if not idx:
            continue
        cov = len(idx) / float(max(1, int(has[LO_SEG:HI_SEG + 1].sum())))
        for tag in ("argmax", "cen40/.90", "cen55/.85", "cen55/.70"):
            e = np.array([np.hypot(rows[i][2][tag][0] - tx[i],
                                   rows[i][2][tag][1] - ty[i]) for i in idx])
            line = "%-9s %-10s %5.1f%% %7.1f" % (name, tag, 100 * cov,
                                                 np.median(e))
            for t in TOLS:
                line += " %6.1f%%" % (100.0 * (e <= t).mean())
            print(line)

    print("\n注：真值 = 绿准心 / cursor（用户手动跟出来的鼠标位置，p50 1.6px 贴近真身）。")
    print("    覆盖 = 有峰且真值可用的帧 / 判定段真值可用帧。")
    print("    实机第 4 局 hitRatio=38.0%，把 38% 落在哪一列，就能反推服务端判定半径。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", action="store_true")
    ap.add_argument("--ksize", type=int, default=111)
    a = ap.parse_args()
    run(a.oracle, a.ksize)


if __name__ == "__main__":
    main()
