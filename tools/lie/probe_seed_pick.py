"""`[02a]` seed 选取的离线复查（只读）。

背景（2026-12-05 第 22/24/26 局，三局全中）：`stage_seed._measure_white` 取
「ROI 内最大白色连通域」的质心当 seed。但 arena 裁切把**窗口最右一列**
（x = W-1，整列 339 像素灰度 249）一起切了进来，它一直 >210。COUNT 前段白形
面积比它大所以没事；TRACK 切换前 ~0.06s，白形被水波折射打碎、面积掉到 289
< 339，最大连通域就换成了这列白边 → 质心 (749, 325) → `SEED_EMA=0.35` 把
seed 从 (374,250) 拖到：

    第 22 局 (526,263)  偏 152px
    第 24 局 (496,275)  偏 122px
    第 26 局 (592,286)  偏 218px

`pipeline` 的盲区兜底（TRACK 开头 0.5P ≈ 3.13s）就直接锁在这个错点上。

输出：
  * 逐帧「白形 vs 贴边列」面积对照（--verbose 才逐帧打）
  * COUNT 段质心分布、末值、EMA 推出的 seed
  * TRACK 段 `[02b]` 累积偏移极差（石盘坐标被整体平移多少）

用法：
  PYTHONPATH=. python tools/lie/probe_seed_pick.py --dir logs/live26/rec_124358 --track-t 52.38
"""

import argparse
import glob
import os
import re

import cv2
import numpy as np

from core.lie.stabilizer import Stabilizer
from core.lie.stage_seed import (BOTTOM_EXCLUDE, EDGE_EX, SEED_EMA,
                                 TOP_EXCLUDE, WHITE_ON)

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
EDGE_W = 3          # 贴边白线判定的列宽


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    out.sort(key=lambda r: r[1])
    return out


def measure_white(gray):
    """照抄 `stage_seed._measure_white`（含 `:-EDGE_EX` 右切片），
    额外返回「未裁时贴边列面积」用来展示污染源本身。"""
    full = gray[TOP_EXCLUDE:-BOTTOM_EXCLUDE, :]
    edge_area = int((full > WHITE_ON).astype(np.uint8)[:, -EDGE_W:].sum())
    roi = full[:, :-EDGE_EX]
    mask = (roi > WHITE_ON).astype(np.uint8)
    cnt = int(mask.sum())
    if cnt < 200:
        return None, cnt, edge_area, 0
    n, _, st, cent = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None, cnt, edge_area, 0
    bi = max(range(1, n), key=lambda i: st[i, cv2.CC_STAT_AREA])
    area = int(st[bi, cv2.CC_STAT_AREA])
    cx = float(cent[bi][0])
    cy = float(cent[bi][1]) + TOP_EXCLUDE
    if area < 150:
        return None, cnt, edge_area, area
    return (cx, cy), cnt, edge_area, area


def run(d, track_t, period_sec, verbose):
    fr = frames(d)
    if not fr:
        return
    stab = Stabilizer()
    pts = []
    ema = None
    edge_max = 0
    area_last = 0
    t_switch = None
    for n, t, p in fr:
        img = cv2.imread(p)
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        c, cnt, edge_area, area = measure_white(gray)
        edge_max = max(edge_max, edge_area)
        if t < track_t:
            if c is not None:
                pts.append((t, c[0], c[1]))
                ema = c if ema is None else (ema[0] + SEED_EMA * (c[0] - ema[0]),
                                             ema[1] + SEED_EMA * (c[1] - ema[1]))
                area_last = area
                if t_switch is None and c[0] > 0.9 * img.shape[1]:
                    t_switch = t
        stab.step(img)
        if verbose:
            print("  n=%5d t=%6.2f 白形=%s 贴边面积=%4d 域面积=%4d 偏移=(%7.1f,%7.1f)"
                  % (n, t, ("(%3.0f,%3.0f)" % c) if c else "  None  ",
                     edge_area, area, stab.ox, stab.oy))

    print("===== %s =====" % d)
    print("  WHITE_ON=%d  TOP_EXCLUDE=%d  EDGE_EX=%d  贴边列宽=%d  SEED_EMA=%.2f"
          % (WHITE_ON, TOP_EXCLUDE, EDGE_EX, EDGE_W, SEED_EMA))
    if pts:
        xs = np.array([x[1] for x in pts])
        ys = np.array([x[2] for x in pts])
        print("  COUNT 质心 %d 帧：x %.1f~%.1f（末 %.1f）  y %.1f~%.1f（末 %.1f）"
              % (len(pts), xs.min(), xs.max(), xs[-1], ys.min(), ys.max(), ys[-1]))
        print("  贴边列最大面积 %d（对标白形末段面积 %d）"
              % (edge_max, area_last))
        if t_switch is not None:
            print("  >>> 实际点 t=%.2f 起质心跳到右边缘（TRACK 起点 %.2f，提前 %.2fs）"
                  % (t_switch, track_t, track_t - t_switch))
        else:
            print("  >>> 质心全程未跳到右边缘（裁掉 EDGE_EX 后污染源已断）")
        tail = pts[-5:]
        print("  COUNT 末 5 帧质心：%s"
              % "  ".join("%.0f,%.0f" % (p[1], p[2]) for p in tail))
        hurt = [p for p in pts if max(abs(p[1] - 375.0), abs(p[2] - 250.0)) > 30.0]
        print("  离盘心 >30px 的 COUNT 帧：%d / %d"
              % (len(hurt), len(pts)))
        if ema is not None:
            print("  EMA 推出的 seed = (%.0f, %.0f)，距盘心 (375,250) %.0fpx"
                  % (ema[0], ema[1], np.hypot(ema[0] - 375.0, ema[1] - 250.0)))
    else:
        print("  COUNT 段没测到白形")
    tr = [o for o in []]
    ox = []
    oy = []
    stab2 = Stabilizer()
    for n, t, p in fr:
        img = cv2.imread(p)
        if img is None or t < track_t:
            continue
        stab2.step(img)
        ox.append(stab2.ox)
        oy.append(stab2.oy)
    if ox:
        ox = np.array(ox)
        oy = np.array(oy)
        print("  TRACK 段累积偏移：ox %.1f~%.1f（极差 %.1f）  oy %.1f~%.1f（极差 %.1f）"
              % (ox.min(), ox.max(), ox.max() - ox.min(),
                 oy.min(), oy.max(), oy.max() - oy.min()))
        print("    → 石盘坐标 = 盘内 - 该偏移，翻这么多就等于整块坐标系平移这么多")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--track-t", type=float, required=True, help="该局 TRACK 起点（日志里的 t）")
    ap.add_argument("--period-sec", type=float, default=6.2667)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    run(a.dir, a.track_t, a.period_sec, a.verbose)


if __name__ == "__main__":
    main()
