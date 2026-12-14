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

# (文件名, 黄点归一化 x, 黄点归一化 y) —— 取自原截图跑 MinimapTracker 的输出。
#
# ny 已按 **118→114** 换算过一遍（2026-12-02）：这三张图录的时候小地图内框是
# 144x118，现在抓屏 100% 缩放下 `find_box` 稳定给 144x114（画面亮度扫描实测
# 内容区 y=72..184）。norm 的分母就是内框高，分母一变同一个人算出来的 y 就差
# 40~50 世界px —— 差值全被 `dot_offset_world` 吃掉了，于是出现「三叉路要 56、
# 这张图要 8」的假矛盾。换算方式：保持「黄点距内框顶部的像素行数」不变，
# ny' = ny × 118/114。换算后三个点分别落在 P3(95) / P1(215) / P4(39) 上。
CASES = [
    ("mm_104040000_a.png", 0.7814, 0.72395),
    ("mm_104040000_b.png", 0.6007, 0.79382),
    ("mm_104040000_c.png", 0.7328, 0.69776),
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

    print("\n--- 2b. 黄点偏移失配时不许死锁（2026-12-02）---")
    # 实机现场：dot_offset_world=56 是按 125% 缩放的旧图标出来的，换到 100% 后
    # 真实偏移只有 8。56 让 y 超出 stand_tol(40) → 吸附永远失败 → 标定永远收不到
    # 样本 → 偏移永远改不回来（死锁）。表现是日志刷「解不出当前平台」，从此不换层、
    # 不爬绳。兜底：偏了就按「黄点≈脚底」再试，成功即把偏移归零重新标定。
    img_b = read_bgr(os.path.join(FIX, CASES[1][0]))
    if img_b is not None:
        cfg_bad = dict(cfg)
        cfg_bad["snap"] = dict(cfg.get("snap") or {})
        cfg_bad["snap"]["dot_offset_world"] = 200.0     # 离谱到必然吸不上
        wc_b = worldcoord.WorldCoord(md, cfg_bad)
        logs = []
        wc_b.log = logs.append
        res_b = TrackerResult(is_detected=True,
                              norm_pos=(CASES[1][1], CASES[1][2]),
                              inner_box=(0, 0, 144, 114), timestamp=1.0)
        wp_b = wc_b.solve(res_b, frame=img_b, now=1.0)
        print("  偏移 200 时 snap=%s pid=%s bias→%.0f 日志=%s"
              % (getattr(wp_b, "snap", None), getattr(wp_b, "platform_id", None),
                 wc_b.bias_world, logs[:1]))
        ck(wp_b is not None and wp_b.snap == "platform" and wp_b.platform_id is not None,
           "偏移失配仍能吸附（不再死锁）", getattr(wp_b, "snap", None))
        ck(abs(wc_b.bias_world) < 1.0, "偏移失配后归零、重新开始标定", wc_b.bias_world)
        ck(bool(logs), "偏移失配时留一行日志（不许静默）", logs[:1])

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
    # 容差 1e-6：correct() 删掉 EMA 后 x 直接等于量化观测，单帧位移恰好等于一格，
    # 浮点乘除会给出 16.090277777778056 vs 16.09027777777778 这种 2.7e-13 的差。
    ck(jumps <= q_expect + 1e-6, "单帧位移不超过一格（没有硬跳）", (jumps, q_expect))

    # 删 EMA 的直接判据：小于跳变门限的观测也必须全额采纳（旧 0.3 权重只走 30%）
    mm = worldcoord.HorizontalMotionModel(cfg)
    mm.correct(1000.0, 0.0)
    got = mm.correct(1011.0, 0.1)
    ck(abs(got - 1011.0) < 1e-9,
       "观测即坐标：correct 不再软拉齐（旧 EMA 会停在 1003.3）", got)
    mm.vx = 120.0
    mm.correct(1071.0, 0.2)      # 偏 60px > JUMP_RESET_PX(48)
    ck(abs(mm.vx) < 1e-9, "跨多格跳变（>48px）清速度", mm.vx)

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

    print("\n--- 4b. 绳判定抑制期：bias 未标定时别死锁在假绳上（2026-12-10）---")
    # 15:45 实跑现场（遗迹之墓4）：人已经站上 P1（平台面 225），黄点 raw_y=174，
    # bias 还是 0（起手没标定）→ snap 收到的脚底是 174，残差 51 > ladder_prefer 24
    # 说明"不在平台上"，可 174 < 199-24=175 又落进「绳身中段」里 —— 就差 1px，
    # 于是永远判 ladder。死锁链：判绳 → 平台吸附永不成立 → 站立样本永不喂标定 →
    # bias 永远 0 → 永远判绳。实机表现是每帧按 Down 但人不动（已经在地面），
    # 日志刷「脱绳下滑 y=174→174 没下滑」，回位永远开不了头。
    # 修法不调阈值（174 与 175 差 1px，调了只是把坑挪给下一张图），靠物理证据：
    # 按 Down 不动 = 已踩实 → suppress_ladder() 关掉绳判定一小段，让平台吸附接手。
    if md is not None:
        md_s = mapdata.load(101030108)      # 现场那张图，别用本文件的 MAPID
        nx_s = (784.0 + md_s.center_x) / float(md_s.world_w)
        ny_s = (174.0 + md_s.center_y) / float(md_s.world_h)
        wcs = worldcoord.WorldCoord(md_s, cfg)
        t_s = 1.0

        def _feed(n):
            nonlocal t_s
            wp = None
            for _ in range(n):
                t_s += 0.02
                wp = wcs.solve(TrackerResult(is_detected=True,
                                             norm_pos=(nx_s, ny_s),
                                             inner_box=(0, 0, VW, VH),
                                             timestamp=t_s),
                               frame=None, now=t_s)
            return wp

        wp_s = _feed(60)
        ck(wp_s is not None and wp_s.snap == "ladder",
           "抑制前：bias 未标定 + 人站在 P1 → 被误判成绳上（复现死锁）",
           None if wp_s is None else (wp_s.snap, round(wcs.bias_world, 1)))

        wcs.suppress_ladder(2.0)
        wp_s = _feed(60)
        ck(wp_s is not None and wp_s.snap == "platform"
           and wp_s.platform_id == 1 and abs(wcs.bias_world - 51.0) < 2.0,
           "抑制后：平台吸附接手，人吸回 P1 且 bias 反推成 51",
           None if wp_s is None else (wp_s.snap, wp_s.platform_id,
                                      round(wcs.bias_world, 1)))

        wcs._sup_lad_until = 0.0          # 手动让抑制过期，模拟 1.8s 之后
        wp_s = _feed(30)
        ck(wp_s is not None and wp_s.snap == "platform",
           "抑制过期后不会又判回绳上（bias 正确了，脚底就落在台面上）",
           None if wp_s is None else wp_s.snap)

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

    print("\n--- 4c. 零 bias 图：标定锁上后走路不再丢 platform_id（2026-12-14）---")
    # 森林迷宫III 现场：黄点直接画在脚底，bias_world≈0（标定后 -2.4），恒小于
    # dot_offset_min=30。旧写法 `unknown_bias = bias < 30` 让它**永远**成立 ——
    # 人一站定走动，_stable_ok 变 False → zero_bias_ok 不成立 → 下面那条 elif
    # 就把已经吸上的 sr 抹成 None → platform_id 恒 None → 临边回撤/层判定全废。
    # 修法：unknown_bias 加 `not _bias_ok`（标定自证过就不再当未知）。
    # 实测同一段走位：旧判据命中 1/30（第一帧后全丢），新判据 30/30。
    md_z = mapdata.load(105040303)
    if md_z is not None:
        wcz = worldcoord.WorldCoord(md_z, cfg)
        wcz.bias_world = 0.0              # 零 bias 图起手
        t_z, wx_z = [1.0], [0.0]

        def _feed_z(n, dx=0.0):
            wp = None
            for _ in range(n):
                t_z[0] += 1.0 / 15.0
                wx_z[0] += dx
                wp = wcz.solve(TrackerResult(
                    is_detected=True,
                    norm_pos=((wx_z[0] + md_z.center_x) / md_z.world_w,
                              (375.0 + md_z.center_y) / md_z.world_h),
                    inner_box=(0, 0, VW, VH), timestamp=t_z[0]),
                    frame=None, now=t_z[0])
            return wp

        wp_z = _feed_z(45)               # 站定 3 秒 > calibrator min_samples 24
        ck(wcz._bias_ok, "站定 3s 后 bias 自证锁上", round(wcz.bias_world, 2))
        ck(wp_z is not None and wp_z.platform_id == 4, "站定时吸附到 P4",
           None if wp_z is None else (wp_z.snap, wp_z.platform_id))

        pids_z = []
        for _ in range(30):
            wp_z = _feed_z(1, dx=4.0)    # 每帧 4px：0.8s 走 48px，破掉 stable
            pids_z.append(None if wp_z is None else wp_z.platform_id)
        hit_z = sum(1 for p in pids_z if p == 4)
        ck(hit_z >= 28, "走路 2s 全程保留 platform_id", "%d/30" % hit_z)
        ck(wcz._stable_ok is False, "确实在走动（不是靠站着蒙对）", wcz._stable_ok)

    print("\n--- 5. 越界守卫 + 跳变诊断（2026-12-12 实机逼出来的）---")
    # 101030404 实测 `[位置] 疑似掉层 P2→P11 y 1267→2095`，而 world_h=1738、
    # center_y≈869 —— y=2095 对应的 norm_y≈1.70，黄点已经跑到内框外 70%，
    # 是彻底失配帧。这种帧必须整帧作废，不许喂给 snap→platform_id→层过滤。
    img5 = read_bgr(os.path.join(FIX, "mm_104040000_a.png"))
    h5, w5 = img5.shape[:2]
    wcg = worldcoord.WorldCoord(md, cfg)
    glog: List[str] = []
    wcg.log = glog.append

    bad = TrackerResult(is_detected=True, norm_pos=(0.65, 1.70),
                        inner_box=(0, 0, w5, h5), timestamp=1.0)
    ck(wcg.solve(bad, frame=img5, now=1.0) is None, "norm_y=1.70 的越界帧整帧作废")
    ck(wcg.bad_norm == 1, "越界计数 +1", wcg.bad_norm)
    ck(any("越界帧丢弃" in s for s in glog), "越界时打一行现场", glog)

    bad2 = TrackerResult(is_detected=True, norm_pos=(-0.10, 0.50),
                         inner_box=(0, 0, w5, h5), timestamp=1.1)
    ck(wcg.solve(bad2, frame=img5, now=1.1) is None, "norm_x=-0.10 同样作废")

    # 贴边不误杀：norm=0.0 是合法位置（人站在地图最左端），只 clamp 不丢弃
    edge = TrackerResult(is_detected=True, norm_pos=(0.0, 0.0),
                         inner_box=(0, 0, w5, h5), timestamp=1.2)
    wp_e = wcg.solve(edge, frame=img5, now=1.2)
    ck(wp_e is not None, "贴边 norm=0.0 仍然出坐标（clamp 不丢弃）",
       None if wp_e is None else (round(wp_e.x, 1), round(wp_e.y, 1)))

    # 跳变诊断：相邻帧 raw 差 30px 世界坐标 → 必须留一行带 box/dot/norm
    wcj = worldcoord.WorldCoord(md, cfg)
    jlog: List[str] = []
    wcj.log = jlog.append
    a = TrackerResult(is_detected=True, norm_pos=(0.50, 0.50),
                      inner_box=(0, 0, w5, h5), timestamp=10.0,
                      subpixel_pos=(70.0, 60.0))
    b = TrackerResult(is_detected=True, norm_pos=(0.52, 0.50),
                      inner_box=(0, 0, w5, h5), timestamp=11.2,
                      subpixel_pos=(72.0, 60.0))
    wcj.solve(a, frame=img5, now=10.0)
    ck(not any("跳变" in s for s in jlog), "首帧没有前一帧，不打跳变", jlog)
    wcj.solve(b, frame=img5, now=11.2)
    ck(any("跳变" in s for s in jlog), "相邻帧跳 2 个 norm 像素 → 打跳变（附 box/dot）",
       jlog)
    ck(any("dot=" in s for s in jlog), "跳变行里带黄点坐标（分清 box 漂还是 dot 漂）", jlog)

    print("\n" + "=" * 60)
    print("世界坐标自测 %d/%d 通过" % (ck.ok, ck.ok + len(ck.bad)))
    if ck.bad:
        for b in ck.bad:
            print("  × %s" % b)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
