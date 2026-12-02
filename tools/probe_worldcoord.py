# -*- coding: utf-8 -*-
"""L3 世界坐标回归：用真实实机截图钉住「小地图 → 世界坐标」的换算。

    python tools/probe_worldcoord.py

数据是 104040000 射手训练场Ⅰ 的三张小地图面板截图（144x118），
配上当时黄点的归一化位置，存在 data/fixtures/ 下。不开游戏、不抓屏。

钉住的三件事：
  1. 三帧都能吸附到平台，且 dy 在 stand_tol 以内 —— 人会站在平台上，
     吸附不上或者 dy 几十像素，就说明坐标算错了；
  2. 世界坐标落在本图 foothold 的范围里（允许一点外扩）；
  3. 换算不经过 canvas 像素：WorldPos.offset 恒为 None，模块里不再有
     scroll_state / solve_offset —— 一旦有人把「1:1 卷轴」那套加回来，
     这里会直接红。

背景（2026-12-02）：小地图是**整张地图等比缩放**进面板的，不是 1:1 局部滚动。
实测 144x118 视口对 156x128 内容，两向缩放比 0.923/0.922 一致；三帧做 1:1
滑窗，最佳位置恒为 (0,10)，纹丝不动。旧代码按卷轴处理，分母取 canvas 全宽
256 而不是内容宽，x 被压到真实值的 55%，这就是「人物坐标和地图对不上」。
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from core import config, mapdata, worldcoord  # noqa: E402
from core.minimap import TrackerResult  # noqa: E402

MAPID = 104040000
FIX = os.path.join(ROOT, "data", "fixtures")

# (文件名, 黄点归一化 x, 黄点归一化 y) —— 取自原截图跑 MinimapTracker 的输出
CASES = [
    ("mm_104040000_a.png", 0.7814, 0.6994),
    ("mm_104040000_b.png", 0.6007, 0.7669),
    ("mm_104040000_c.png", 0.7328, 0.6741),
]


class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad = []

    def __call__(self, cond, title, detail="") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s   %s" % (title, detail))
        return bool(cond)


def read_bgr(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def main() -> int:
    ck = Check()
    cfg = config.get()
    md = mapdata.load(MAPID)
    if md is None:
        print("地图 %d 不在库里，跳过" % MAPID)
        return 0

    x_min, y_min, x_max, y_max = md.bounds()
    print("地图 %d %s  世界 %dx%d  center (%.0f, %.0f)"
          % (md.mapid, md.name, md.world_w, md.world_h, md.center_x, md.center_y))
    print("foothold x %.0f~%.0f  y %.0f~%.0f\n" % (x_min, x_max, y_min, y_max))

    print("--- 1. 没了卷轴逆解（删掉的东西不许加回来）---")
    ck(not hasattr(worldcoord, "scroll_state"), "模块里没有 scroll_state")
    ck(not hasattr(worldcoord.WorldCoord, "solve_offset"), "WorldCoord 没有 solve_offset")
    ck(not hasattr(worldcoord.WorldCoord, "_geom_fallback"), "WorldCoord 没有 _geom_fallback")

    print("\n--- 2. 三帧真实截图：吸附 + 范围 + 不走 canvas ---")
    bias = float((cfg.get("snap") or {}).get("dot_offset_world", 109.0))
    stand_tol = float((cfg.get("snap") or {}).get("stand_tol_world", 40.0))

    for name, nx, ny in CASES:
        path = os.path.join(FIX, name)
        img = read_bgr(path)
        if img is None:
            ck(False, "%s 读不到" % name, path)
            continue
        h, w = img.shape[:2]
        res = TrackerResult(is_detected=True, norm_pos=(nx, ny),
                            inner_box=(0, 0, w, h), timestamp=1.0)
        wc = worldcoord.WorldCoord(md, cfg)
        wp = wc.solve(res, frame=img, now=1.0)

        if wp is None:
            ck(False, "%s 解不出世界坐标" % name)
            continue
        print("  %s  x=%7.1f y=%7.1f  source=%s conf=%s snap=%s pid=%s dy=%+.1f"
              % (name, wp.x, wp.y, wp.source, wp.confident,
                 wp.snap, wp.platform_id, wp.snap_dy))

        ck(wp.source == "direct", "%s 走的是 direct 公式" % name, wp.source)
        ck(wp.offset is None, "%s 没有 offset（不经过 canvas 像素）" % name, wp.offset)
        ck(wp.confident, "%s canvas 校验通过" % name, wp.canvas_score)
        ck(wp.snap == "platform", "%s 吸附到平台" % name, wp.snap)
        ck(wp.platform_id is not None, "%s 层判定非空" % name, wp.platform_id)
        ck(abs(wp.snap_dy) <= stand_tol,
           "%s 吸附残差在 stand_tol 内（%.0f）" % (name, stand_tol), wp.snap_dy)
        ck(x_min - 100 <= wp.x <= x_max + 100 and y_min - 100 <= wp.y <= y_max + 100,
           "%s 坐标落在本图 foothold 范围" % name, (wp.x, wp.y))

    print("\n--- 3. 旧口径会偏出多少（说明它为什么必须删）---")
    img = read_bgr(os.path.join(FIX, CASES[0][0]))
    if img is not None:
        nx = CASES[0][1]
        good = nx * md.world_w - md.center_x
        # 旧实现：把视口像素位置（144 宽）当成 canvas 坐标，再乘 canvas 全宽推出来的
        # 比例尺 9.05。这就是日志里 x=488、真实 x=1280 的来源。
        old = (nx * 144.0) * (md.world_w / md.canvas_w) - md.center_x
        print("  正确 x=%.1f   旧口径 x=%.1f   偏差 %+.0f" % (good, old, old - good))
        ck(abs(old - good) > 300,
           "旧口径偏差 >300 世界px（这就是「对不上」的量级）", round(old - good))
        ck(abs(good - md.center_x) > 1,
           "正确口径不是常数（跟着 norm 动）", good)

    print("\n--- 4. 观测量化步长按视口算（抖动/回退的根因）---")
    # 黄点是一格一格跳的，一格 = 视口 1 像素 = world_w/视口宽 世界px。
    # 以前 quantum 取 world_w/canvas_w（canvas 含右侧黑边，偏小 44%），
    # 观测每跨一格都被判「跳变」→ x 硬跳 + 速度清零 → 走位时读数往回退。
    VW, VH = 144, 118
    q_expect = md.world_w / float(VW)
    res0 = TrackerResult(is_detected=True, norm_pos=(0.5, 0.5),
                         inner_box=(0, 0, VW, VH), timestamp=1.0)
    wc0 = worldcoord.WorldCoord(md, cfg)
    wc0.solve(res0, frame=None, now=1.0)
    q_got = getattr(wc0.motion, "quantum", 0.0) if wc0.motion else 0.0
    print("  quantum 期望 %.2f  实际 %.2f  (world_w %d / 视口 %d)"
          % (q_expect, q_got, md.world_w, VW))
    ck(wc0.motion is not None and abs(q_got - q_expect) < 0.01,
       "quantum 按视口宽算，不再用 canvas 宽", (q_got, q_expect))
    ck(abs(q_got - md.world_w / md.canvas_w) > 5,
       "quantum 明显不同于旧口径 world_w/canvas_w",
       (q_got, md.world_w / md.canvas_w))

    # 模拟：以实测 70px/s 右移，30fps，观测量化到一格
    DT, SPEED, N = 1.0 / 30.0, 70.0, 40
    wc1 = worldcoord.WorldCoord(md, cfg)
    if wc1.motion is not None:
        wc1.motion.set_direction(1)
    true_x, t = 600.0, 0.0
    xs = []
    for _ in range(N):
        t += DT
        true_x += SPEED * DT
        obs = round(true_x / q_expect) * q_expect
        nx = (obs + md.center_x) / md.world_w
        rr = TrackerResult(is_detected=True, norm_pos=(nx, 0.5),
                           inner_box=(0, 0, VW, VH), timestamp=t)
        wp = wc1.solve(rr, frame=None, now=t)
        xs.append(wp.x if wp is not None else float("nan"))

    backs = [i for i in range(1, len(xs)) if xs[i] - xs[i - 1] < -2.0]
    jumps = max(abs(xs[i] - xs[i - 1]) for i in range(1, len(xs)))
    print("  序列前 14：" + " ".join("%.0f" % v for v in xs[:14]))
    print("  回退 %d 次 / 单帧最大跳 %.1f / 一格 %.1f" % (len(backs), jumps, q_expect))
    ck(not backs, "匀速移动 40 帧零回退（不再「走一格退半格」）", backs)
    ck(jumps <= q_expect, "单帧位移不超过一格（没有硬跳）", (jumps, q_expect))

    # 真跳变（击退/坠落/传送）仍要重置，别把安全分支关掉
    if wc1.motion is not None:
        before = wc1.motion.x
        wc1.solve(TrackerResult(is_detected=True,
                                norm_pos=((before + 500.0 + md.center_x) / md.world_w, 0.5),
                                inner_box=(0, 0, VW, VH), timestamp=t + DT),
                  frame=None, now=t + DT)
        ck(abs(wc1.motion.x - (before + 500.0)) < 5 and abs(wc1.motion.vx) < 1.0,
           "真跳变（+500）仍然重置并清零速度",
           (wc1.motion.x - before, wc1.motion.vx))

    print("\n--- 5. 可信度缓存：成功永久、失败 1 秒后重试 ---")
    # 原先失败也永久缓存，首帧一旦低于门槛（小地图被对话框挡住等），
    # confident 就永远 False，engine 的 cache["pos"] 永远 None ——
    # 日志里「[走位] 全程没读到坐标」每秒 5 次就是这么来的。
    img_a = read_bgr(os.path.join(FIX, CASES[0][0]))
    if img_a is not None:
        res_a = TrackerResult(is_detected=True, norm_pos=(CASES[0][1], CASES[0][2]),
                              inner_box=(0, 0, VW, VH), timestamp=1.0)
        wcv = worldcoord.WorldCoord(md, cfg)

        wcv._verified, wcv._verify_score = True, 0.9
        s_hold = wcv._canvas_verified(res_a, np.zeros((VH, VW, 3), np.uint8))
        ck(s_hold == 0.9, "成功一次后永久缓存（不喂帧也不重算）", s_hold)

        wcv._verified, wcv._verify_score = False, 0.1
        wcv._verify_t = time.monotonic()
        s_fresh = wcv._canvas_verified(res_a, img_a)
        ck(s_fresh == 0.1,
           "刚失败不到 1 秒：不重算（不每帧跑 Sobel）", s_fresh)

        wcv._verify_t = time.monotonic() - 5.0
        s_retry = wcv._canvas_verified(res_a, img_a)
        ck(s_retry > wcv.verify_min and wcv._verified is True,
           "超过 1 秒重新校验，画面正常就恢复可信", (round(s_retry, 3), wcv._verified))

    print("\n" + "=" * 60)
    print("世界坐标自测 %d/%d 通过" % (ck.ok, ck.ok + len(ck.bad)))
    if ck.bad:
        for b in ck.bad:
            print("  × %s" % b)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
