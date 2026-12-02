# -*- coding: utf-8 -*-
"""地图配对：当前画面是哪张图。

用法：
    python tools/match_map.py [截图路径]
    （不传路径 = 实时抓屏；传路径 = 用已有整帧 png，不用开着游戏）

换图后先跑这个拿到 mapid，再跑 tools/probe_minimap.py <mapid> 看视口与卷轴。
判据是 Sobel 边缘结构相关（canvas 是灰度示意图，视口是彩色渲染，比像素不可靠）。

只读，不发任何按键。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core import mapdata
from core.capture import ScreenCapture
from core.config import LOGS, load
from core.minimap import MinimapTracker
from core.window import find_by_keyword


def edge_img(g, k=3):
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=k)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=k)
    return cv2.GaussianBlur(cv2.magnitude(gx, gy), (3, 3), 0)


def trim_black(g, thr=10):
    nz = g > thr
    if not nz.any():
        return g
    rows = np.where(nz.any(axis=1))[0]
    cols = np.where(nz.any(axis=0))[0]
    return g[int(rows.min()):int(rows.max()) + 1, int(cols.min()):int(cols.max()) + 1]


def score(canvas_g, viewport_g):
    """canvas 与视口的相似度，返回 (灰度分, 边缘分)。

    新库 canvas 与屏幕 1:1，所以 canvas 比视口大（卷轴）时必须**原尺寸滑窗**取最好位置；
    把整张 canvas 缩到视口尺寸再比，对卷轴图完全是错的（实测三叉路 1:1 滑窗 0.71，
    缩放整图 -0.05）。canvas 比视口小才走缩放。
    """
    core = trim_black(canvas_g)
    h, w = viewport_g.shape
    if core.shape[0] < 8 or core.shape[1] < 8 or h < 8 or w < 8:
        return 0.0, 0.0
    if core.shape[0] >= h and core.shape[1] >= w:
        ref, vp = core, viewport_g
    else:
        ref = cv2.resize(core, (w, h), interpolation=cv2.INTER_LINEAR)
        vp = viewport_g
    a = cv2.matchTemplate(ref.astype(np.float32), vp.astype(np.float32),
                          cv2.TM_CCOEFF_NORMED).max()
    e = cv2.matchTemplate(edge_img(ref).astype(np.float32), edge_img(vp).astype(np.float32),
                          cv2.TM_CCOEFF_NORMED).max()
    return float(np.nan_to_num(a)), float(np.nan_to_num(e))


def grab_frame(cfg):
    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        return None
    cap = ScreenCapture(hw, crop=tuple(cfg["capture"]["crop"]) if cfg["capture"].get("crop") else None)
    frame = None
    for _ in range(4):
        frame = cap.grab()
    cap.close()
    return frame


def main() -> int:
    cfg = load()
    if len(sys.argv) > 1:
        p = sys.argv[1]
        frame = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            print("读不了 %s" % p)
            return 1
        print("来源 %s  %dx%d" % (p, frame.shape[1], frame.shape[0]))
    else:
        frame = grab_frame(cfg)
        if frame is None:
            print("找不到游戏窗口（也可以直接传一张整帧 png 路径）")
            return 1
        print("来源 实时抓屏  %dx%d" % (frame.shape[1], frame.shape[0]))

    tr = MinimapTracker(cfg)
    res = None
    for i in range(4):
        res = tr.update(frame, now=i * 0.02)
        if res.is_detected:
            break
    if res is None or res.inner_box is None:
        print("小地图内框未检出")
        return 1
    bx, by, bw, bh = res.inner_box
    vp = cv2.cvtColor(frame[by:by + bh, bx:bx + bw], cv2.COLOR_BGR2GRAY)
    print("小地图视口 %dx%d  inner_box=%s" % (bw, bh, res.inner_box))

    rows = []
    for mid in mapdata.available_ids():
        md = mapdata.load(mid)
        if md is None or md.canvas is None:
            continue
        a, e = score(md.canvas, vp)
        rows.append((e, a, mid, md.name, md.canvas_w, md.canvas_h, md.world_w, md.world_h))
    rows.sort(reverse=True)

    print("\n%-8s %-8s %-10s %-14s %s" % ("边缘分", "灰度分", "地图ID", "名字", "canvas / 世界"))
    for e, a, mid, name, cw, ch, ww, wh in rows[:6]:
        print("%-8.4f %-8.4f %-10d %-14s %dx%d / %.0fx%.0f"
              % (e, a, mid, name or "-", cw, ch, ww, wh))

    if rows:
        e0, a0, mid0 = rows[0][0], rows[0][1], rows[0][2]
        gap = e0 - (rows[1][0] if len(rows) > 1 else 0.0)
        print("\n最高 %d  边缘 %.4f  与第二名差 %.4f  %s"
              % (mid0, e0, gap, "可信" if e0 >= 0.45 and gap >= 0.10 else "存疑，换一帧或确认是否在库里"))
        cv2.imencode(".png", vp)[1].tofile(os.path.join(LOGS, "match_vp.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
