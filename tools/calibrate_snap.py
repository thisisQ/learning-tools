# -*- coding: utf-8 -*-
"""黄点抬高标定：量出「小地图黄点比脚底高多少」。

用法：
    python tools/calibrate_snap.py [地图ID] [秒数]

    python tools/calibrate_snap.py                # 自动配对当前地图，采 8 秒
    python tools/calibrate_snap.py 104010000 10   # 指定地图，采 10 秒

**站到平台上别动再跑**。脚本只读抓屏，不发任何按键。

为什么要标定：01 §6 把偏移写死成 `- 45` 世界像素，但这是按「身体判定中心 = 半身高」
猜的，跟这版客户端的实际渲染未必一致。常数错几十像素，抓绳/跳台就全偏，所以必须量。

**这里不能复用吸附结果。** 吸附本身要用这个偏移（脚底 = 黄点 + 偏移，再找平台面），
用它反推偏移是循环论证：默认值偏大 → 脚底被算到平台面下方 → 超出容差判 none →
一帧样本都收不到（实跑 1166 帧全 none 就是这么来的）。所以标定走独立路径：
拿「黄点世界 y」直接找脚下最近的平台面，差值就是偏移候选，跟 snap 分支无关。

单帧不可信：黄点落在整数像素网格上（±0.5 画布px = ±8 世界px），offset 峰值也是整数
（再 ±0.5）。所以必须多帧 —— 中位数能把量化噪声压下去，MAD 能告诉你样本纯不纯。

**不写配置文件。**结果打出来，你自己决定要不要把 dot_offset_world 改成推荐值。
"""

from __future__ import annotations

import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core import mapdata
from core.capture import ScreenCapture
from core.config import load
from core.minimap import MinimapTracker
from core.window import find_by_keyword
from core.worldcoord import WorldCoord


def _auto_mapid(cfg, frame) -> int:
    """全库边缘匹配找当前地图。只为了省一次手输 mapid。"""
    from tools.match_map import score  # 复用同一套判据，别写两份

    tr = MinimapTracker(cfg)
    res = None
    for i in range(4):
        res = tr.update(frame, now=i * 0.02)
        if res.is_detected:
            break
    if res is None or res.inner_box is None:
        return 0
    bx, by, bw, bh = res.inner_box
    vp = cv2.cvtColor(frame[by:by + bh, bx:bx + bw], cv2.COLOR_BGR2GRAY)
    ids = mapdata.available_ids()
    best = (0.0, 0)
    for k, mid in enumerate(ids, 1):
        md = mapdata.load(mid)
        if md is None or md.canvas is None:
            continue
        _a, e = score(md.canvas, vp)
        if e > best[0]:
            best = (e, mid)
        if k % 60 == 0:
            print("  配对中 %d/%d  当前最高 %.3f @%d" % (k, len(ids), best[0], best[1]))
    print("  配对完成：最高 %.3f @%d" % best)
    return best[1]


def main() -> int:
    cfg = load()
    secs = 8.0
    mapid = 0
    args = [a for a in sys.argv[1:]]
    if args:
        try:
            mapid = int(args[0])
        except ValueError:
            print("第一个参数要是地图 ID 或省略")
            return 1
    if len(args) > 1:
        secs = float(args[1])

    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        return 1
    cap = ScreenCapture(hw, crop=tuple(cfg["capture"]["crop"]) if cfg["capture"].get("crop") else None)
    frame = None
    for _ in range(4):
        frame = cap.grab()
    if frame is None:
        print("抓帧失败：游戏窗口可能被最小化了（最小化时客户区是 0x0，抓不到图）。")
        print("       把游戏窗口恢复正常大小再跑一次。")
        cap.close()
        return 1

    if mapid <= 0:
        print("没给地图 ID，先配对（这一步要扫全库，约十几秒）")
        mapid = _auto_mapid(cfg, frame)
        if mapid <= 0:
            print("配对失败，直接给 ID：python tools/calibrate_snap.py <mapid>")
            cap.close()
            return 1

    md = mapdata.load(mapid)
    if md is None:
        print("地图 %d 加载失败" % mapid)
        cap.close()
        return 1
    wc = WorldCoord(md, cfg)
    tr = MinimapTracker(cfg)
    print("=" * 62)
    print("地图 %d %s   canvas %dx%d   比例尺 %.2f 世界px/画布px" % (
        mapid, md.name, md.canvas_w, md.canvas_h, wc.ratio_y))
    print("站到平坦地面上（左右走也行，别跳别爬），开始采样 %.0f 秒……" % secs)

    t0 = time.perf_counter()
    samples = []      # (世界抬高, platform_id)
    anchor = None
    last_ui = 0.0
    frames = 0
    moving = 0
    no_dot = 0
    no_below = 0
    last_diag = ""
    # 人的身高范围：脚底到黄点的世界距离。低于 30 说明平台在头顶（读数错层），
    # 高于 160 说明最近那条平台其实在下一层（人悬在缺 foothold 的装饰地形上）。
    LO, HI = 30.0, 160.0
    bad_grab = 0
    while time.perf_counter() - t0 < secs:
        f = cap.grab()
        if f is None:
            bad_grab += 1
            if bad_grab > 40:
                print("连续抓不到画面：游戏窗口被最小化/关闭了，先恢复窗口再跑。")
                cap.close()
                return 1
            continue
        now = time.perf_counter() - t0
        frames += 1
        res = tr.update(f, now=now)
        if not res.is_detected or res.subpixel_pos is None:
            no_dot += 1
            continue
        if anchor is None:
            anchor = res.subpixel_pos
        # 只判**纵向静止**，横向不管。标定的是 Y 轴关系，人在平地上左右走时 y 是稳的，
        # 那几帧照样是有效样本（横着走反而能多采几个不同 x 的位置，更有说服力）。
        if abs(res.subpixel_pos[1] - anchor[1]) > 1.0:
            anchor = res.subpixel_pos
            moving += 1
            continue
        pos = wc.solve(res, frame=f, now=now)
        if pos is None or wc.ratio_y <= 0 or wc.graph is None:
            no_below += 1
            continue
        # ---- 独立反推：黄点世界 y → 脚下最近平台面，差就是偏移候选 ----
        cands = []
        for p in wc.graph.platforms_at(pos.raw_x, 0):
            d = p.surface_y_at(pos.raw_x) - pos.raw_y    # >0 = 平台在黄点下方
            if LO <= d <= HI:
                cands.append((d, p.id))
        last_diag = "x=%.0f y=%.0f 候选%d" % (pos.raw_x, pos.raw_y, len(cands))
        if not cands:
            no_below += 1
            continue
        cands.sort()
        d, pid = cands[0]                 # 取最近的（脚底那层），不是取最远的
        samples.append((d, pid))
        if now - last_ui > 1.0:
            last_ui = now
            med = statistics.median([s[0] for s in samples])
            print("  %4.1fs  帧 %-5d 有效 %-4d 当前中位数 %.1f 世界px (%.2f 画布)  [P%s %s]" % (
                now, frames, len(samples), med, med / wc.ratio_y, pid, last_diag))
    cap.close()

    print("\n" + "=" * 62)
    if not samples:
        print("一帧有效样本都没有。分类统计：")
        print("  没检出黄点     %d 帧" % no_dot)
        print("  y 在变         %d 帧（跳/爬绳/斜坡，纵向不稳定就不收）" % moving)
        print("  脚下没候选平台 %d 帧（最后一帧 %s）" % (no_below, last_diag or "-"))
        if no_below > frames * 0.5:
            print("  => 主要卡在「脚下没平台」。可能站的是没有 foothold 的装饰地形，")
            print("     或者小地图数据不是这张图（先跑 tools/match_map.py 确认）。")
        elif moving > frames * 0.5:
            print("  => 主要卡在「y 在变」：松手别按键，等人物完全停住。")
        return 1

    vals = [s[0] for s in samples]
    pids = {s[1] for s in samples}
    med = statistics.median(vals)
    mad = statistics.median([abs(v - med) for v in vals])
    print("有效样本 %d / 总帧 %d   y 不稳定剔除 %d 帧" % (len(vals), frames, moving))
    print("落在平台 %s（多于 1 个说明期间换过层）" % sorted(pids))
    print("抬高  中位数 %.1f 世界px (%.2f 画布px)   均值 %.1f   范围 %.0f ~ %.0f   MAD %.1f" % (
        med, med / wc.ratio_y, sum(vals) / len(vals), min(vals), max(vals), mad))
    print()

    # 换算到画布口径：如果这个值在不同比例尺的图上都不变，说明按画布存才对
    if mad <= 13.0 and len(pids) == 1:
        print("=> 样本干净。建议 config.json 里 snap.dot_offset_world 用 %.0f" % med)
        print("   （当前值 %.0f，差 %+.0f 世界px = %+.2f 画布px）" % (
            wc.bias_world, med - wc.bias_world, (med - wc.bias_world) / wc.ratio_y))
    else:
        print("=> 样本不纯（MAD %.1f / 平台 %d 个），别用这个数。" % (mad, len(pids)))
        print("   先站定、确认脚下平台在数据里，再跑一次。")
    print()
    print("对照 01 §6 的 45 世界像素：差 %+.0f px；本图 1 画布px = %.1f 世界px。"
          % (med - 45.0, wc.ratio_y))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
