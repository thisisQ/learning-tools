# -*- coding: utf-8 -*-
"""小地图探针：验证「面板是整图等比缩放还是 1:1 卷轴」，并打印世界坐标链路。

用法：
    python tools/probe_minimap.py [地图ID]

不传 ID 时按 104030000 处理。只读抓屏，不发任何按键。

回答两个问题：
  1. 视口与 canvas 内容区的两向缩放比是否一致？（一致 = 整图等比缩放，
     norm 直接是整图归一化位置，不需要 offset 逆解）
  2. 缩放整图匹配与 1:1 滑窗匹配的分数各是多少？（解释当初为什么误判）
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
from core.worldcoord import WorldCoord


def edge_img(g: np.ndarray, k: int = 3) -> np.ndarray:
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=k)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=k)
    return cv2.GaussianBlur(cv2.magnitude(gx, gy), (3, 3), 0)


def trim_black(g: np.ndarray, thr: int = 10):
    """canvas 四边有纯黑 padding，必须裁掉才是真实内容区。"""
    nz = g > thr
    if not nz.any():
        return g, (0, 0, g.shape[1], g.shape[0])
    rows = np.where(nz.any(axis=1))[0]
    cols = np.where(nz.any(axis=0))[0]
    y0, y1 = int(rows.min()), int(rows.max()) + 1
    x0, x1 = int(cols.min()), int(cols.max()) + 1
    return g[y0:y1, x0:x1], (x0, y0, x1 - x0, y1 - y0)


def main() -> int:
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else 104030000
    cfg = load()
    md = mapdata.load(mid)
    if md is None:
        print("地图 %d 加载失败" % mid)
        return 1

    hw = find_by_keyword("冒险岛")
    if not hw:
        print("找不到游戏窗口")
        return 1
    cap = ScreenCapture(hw, crop=tuple(cfg["capture"]["crop"]))
    for _ in range(4):
        cap.grab()

    tr = MinimapTracker(cfg)
    res = None
    for i in range(6):
        f = cap.grab()
        if f is None:
            continue
        res = tr.update(f, now=i * 0.02)
        if res.is_detected:
            break
    cap.close()

    if res is None or res.inner_box is None:
        print("小地图内框未检出")
        return 1

    bx, by, bw, bh = res.inner_box
    frame = None
    cap2 = ScreenCapture(hw, crop=tuple(cfg["capture"]["crop"]))
    for _ in range(3):
        frame = cap2.grab()
    cap2.close()
    if frame is None:
        print("抓帧失败")
        return 1

    vp = frame[by:by + bh, bx:bx + bw]
    vp_g = cv2.cvtColor(vp, cv2.COLOR_BGR2GRAY)

    print("=" * 62)
    print("地图 %d  世界 %.0fx%.0f  center(%.0f,%.0f)" % (
        mid, md.world_w, md.world_h, md.center_x, md.center_y))
    print("canvas    %d x %d   宽高比 %.3f" % (
        md.canvas_w, md.canvas_h, md.canvas_w / max(1, md.canvas_h)))
    print("视口实测  %d x %d   宽高比 %.3f   inner_box=%s" % (
        bw, bh, bw / max(1, bh), res.inner_box))
    print("黄点      pixel=%s norm=%s" % (
        res.pixel_pos,
        None if not res.norm_pos else tuple(round(v, 4) for v in res.norm_pos)))

    print("\n--- 1. 视口与 canvas 的关系（决定用哪种换算）---")
    cv_g = md.canvas if md.canvas.ndim == 2 else cv2.cvtColor(md.canvas, cv2.COLOR_BGR2GRAY)
    core, _box = trim_black(cv_g)
    print("  canvas        %dx%d" % (md.canvas_w, md.canvas_h))
    print("  非黑内容区    %dx%d" % (core.shape[1], core.shape[0]))
    zw = bw / max(1, core.shape[1])
    zh = bh / max(1, core.shape[0])
    print("  视口 %dx%d -> 缩放比 横 %.4f / 纵 %.4f（相差 %.1f%%）"
          % (bw, bh, zw, zh, abs(zw - zh) / max(1e-6, max(zw, zh)) * 100))
    if abs(zw - zh) <= 0.03 * max(1e-6, max(zw, zh)):
        print("  => 两向一致：整图等比缩放进面板，norm 直接就是整图归一化位置")
    else:
        print("  => 两向不一致：面板可能在裁剪，或内容区没裁准（右下角装饰/文字）")
    print("  换算 world = norm * (width, height) - center，**不经过 canvas 像素**")

    print("\n--- 2. 匹配分数（历史证据：当初为什么误判成 1:1 卷轴）---")
    ev, ec = edge_img(vp_g), edge_img(core)
    big = core.shape[0] >= bh and core.shape[1] >= bw
    for tag, src, tgt in (("像素灰度", core, vp_g), ("Sobel 边缘", ec, ev)):
        rs = cv2.resize(src, (bw, bh), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        sc = float(cv2.matchTemplate(rs, tgt.astype(np.float32), cv2.TM_CCOEFF_NORMED)[0, 0])
        line = "  %-10s 缩放整图 = %.4f" % (tag, sc)
        if big:
            r = cv2.matchTemplate(src.astype(np.float32), tgt.astype(np.float32),
                                  cv2.TM_CCOEFF_NORMED)
            _, mx, _, ml = cv2.minMaxLoc(r)
            line += "   1:1 滑窗 = %.4f @%s" % (mx, ml)
        print(line)
    print("  两者都低、且不同帧的滑窗位置恒等于同一处 → 滑窗无意义（整图已在面板里）")

    print("\n--- 4. 世界坐标（raw → 运动学 → 吸附） ---")
    wc = WorldCoord(md, cfg)
    pos = wc.solve(res, frame=frame)
    if pos:
        print("  offset      = %s  (画布像素，含抛物线插值)" % (
            "无" if not pos.offset else "(%.2f, %.2f)" % pos.offset,))
        print("  raw         = (%.1f, %.1f)   source=%s confident=%s score=%.3f" % (
            pos.raw_x, pos.raw_y, pos.source, pos.confident, pos.canvas_score))
        print("  量化步长     = %.2f 世界px  (world_w %d / 视口宽 %d；运动模型 quantum)"
              % (wc.motion.quantum if wc.motion else 0.0, md.world_w, bw))
        print("  黄点抬高     = %.1f 世界px = %.2f 画布px  (站立容差 %.0f 世界px)" % (
            wc.bias_world, wc.bias_canvas, wc.stand_tol))
        print("  吸附        = %s  platform=%s  dy=%.1f 世界px" % (
            pos.snap, pos.platform_id, pos.snap_dy))
        print("  final       = (%.1f, %.1f)" % (pos.x, pos.y))
        if pos.snap == "platform" and wc.ratio_y > 0:
            # dy = 脚底 - 平台面，而 脚底 = 黄点 + 抬高，所以 平台面 - 黄点 = 抬高 - dy
            print("  => 本帧实测抬高 = (平台面 - 黄点) = %.1f 世界px  "
                  "（配置值 %.1f，差值就是吸附残差）" % (
                      wc.bias_world - pos.snap_dy, wc.bias_world))
    else:
        print("  解算失败")

    print("\n--- 5. 平台拓扑（04 §3，吸附的数据基础） ---")
    pg = wc.graph
    if pg is not None:
        print("  平台 %d 个 / 梯绳 %d 条 / 剔掉的侧墙 %d 条" % (
            len(pg.platforms), len(pg.ladders), len(pg.walls)))
        if pos:
            near = pg.platforms_at(pos.raw_x, margin=8)
            print("  脚下同列的候选平台 %d 个:" % len(near))
            for p in sorted(near, key=lambda q: abs(q.surface_y_at(pos.raw_x) - pos.raw_y))[:3]:
                print("     %s  surface_y_at(%.0f)=%.1f  dy=%+.1f" % (
                    p, pos.raw_x, p.surface_y_at(pos.raw_x),
                    pos.raw_y + wc.bias_world - p.surface_y_at(pos.raw_x)))
            lad = pg.nearest_ladder(pos.raw_x, pos.raw_y, wc.ladder_tol)
            print("  最近梯绳        %s" % (lad if lad else "无（不在梯绳范围内）"))

    # --- 6. 把 foothold 投影回视口：红线贴合平台顶面才说明 offset 是对的 ---
    if pos and pos.offset and md.footholds:
        ox, oy = pos.offset
        sxw = md.canvas_w / max(1.0, md.world_w)
        syw = md.canvas_h / max(1.0, md.world_h)
        overlay = vp.copy()
        n_hit = 0
        for fh in md.footholds:
            ax = (fh["x1"] + md.center_x) * sxw - ox
            ay = (fh["y1"] + md.center_y) * syw - oy
            bx2 = (fh["x2"] + md.center_x) * sxw - ox
            by2 = (fh["y2"] + md.center_y) * syw - oy
            if max(abs(ax), abs(bx2)) > bw * 2 or max(abs(ay), abs(by2)) > bh * 2:
                continue
            cv2.line(overlay, (int(ax), int(ay)), (int(bx2), int(by2)), (0, 0, 255), 1)
            n_hit += 1
        for l in md.ladders:
            lx = (l["x"] + md.center_x) * sxw - ox
            cv2.line(overlay, (int(lx), int((l["y1"] + md.center_y) * syw - oy)),
                     (int(lx), int((l["y2"] + md.center_y) * syw - oy)), (255, 120, 0), 1)
        big = cv2.resize(overlay, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        op = os.path.join(LOGS, "probe_overlay_%d.png" % mid)
        cv2.imencode(".png", big)[1].tofile(op)
        print("\n--- 6. foothold 投影校验（红线应贴合平台顶面） ---")
        print("  画出 %d 条 foothold -> %s" % (n_hit, op))

    vis = frame.copy()
    cv2.rectangle(vis, (bx, by), (bx + bw, by + bh), (0, 255, 0), 1)
    if res.subpixel_pos:
        cx, cy = res.subpixel_pos
        cv2.drawMarker(vis, (int(bx + cx), int(by + cy)), (0, 0, 255), cv2.MARKER_CROSS, 9, 1)
    K = 4
    left = cv2.resize(cv2.cvtColor(cv_g, cv2.COLOR_GRAY2BGR), None, fx=K, fy=K,
                      interpolation=cv2.INTER_NEAREST)
    right = cv2.resize(vp, None, fx=K, fy=K, interpolation=cv2.INTER_NEAREST)
    H = max(left.shape[0], right.shape[0])

    def pad(x):
        o = np.full((H, x.shape[1], 3), 40, np.uint8)
        o[:x.shape[0]] = x
        return o

    gap = np.full((H, 14, 3), 255, np.uint8)
    out = np.hstack([pad(left), gap, pad(right)])
    cv2.putText(out, "CANVAS %dx%d" % (cv_g.shape[1], cv_g.shape[0]), (6, 22), 0, 0.7, (0, 255, 0), 2)
    cv2.putText(out, "VIEWPORT %dx%d" % (bw, bh), (pad(left).shape[1] + 20, 22), 0, 0.7, (0, 255, 255), 2)
    path = os.path.join(LOGS, "probe_map_%d.png" % mid)
    cv2.imencode(".png", out)[1].tofile(path)
    print("\n对比图 -> %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
