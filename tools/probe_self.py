# -*- coding: utf-8 -*-
"""02 主视口人物识别验证工具（名字牌定位 / 朝向 / 攻击盒）。

用法：
  python tools/probe_self.py --info
  python tools/probe_self.py --crop logs/mobtest.png --box 658,434,36,20
  python tools/probe_self.py --crop 截图.png --box x,y,w,h --as facing-left
  python tools/probe_self.py --image logs/mobtest.png
  python tools/probe_self.py --live --frames 40
  python tools/probe_self.py --selftest          # 不开游戏，合成图 + 纯逻辑断言

--crop 只是把「你自己框出来的名字牌」存成模板（02 §3.1 要求模板由人提供，
程序不去猜人在哪）。框的位置就是名字牌本体，不要带太多草地/岩石。
--as facing-left / facing-right 存的是 §4.2 的朝向模板（角色朝左/朝右的脸部局部）。
"""
from __future__ import annotations

import ctypes
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core.config import LOGS, ROOT, load
from core.mainview import (FacingEngine, MainViewDetector, MODE_PLATE,
                           NametagModel, imread_any, foreground_ok)

DEF_TPL = os.path.join(ROOT, "assets", "templates", "player_nametag.png")


# --------------------------------------------------------------------------- 工具

def opt(argv, flag, default=None):
    if flag in argv:
        i = argv.index(flag)
        return argv[i + 1] if i + 1 < len(argv) else default
    return default


def load_frame(path: str) -> np.ndarray:
    img = imread_any(path)
    if img is None:
        raise SystemExit("读不到图：%s" % path)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return img


def draw(res, frame: np.ndarray, debug: bool = False) -> np.ndarray:
    """画框 + 在底部拼一条 ASCII 信息条（中文不进图，避免 OpenCV 渲染成问号）。"""
    vis = frame.copy()
    H, W = vis.shape[:2]
    if res.attack_box:
        x, y, w, h = res.attack_box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (60, 60, 255), 1)
    if res.rear_attack_box:
        x, y, w, h = res.rear_attack_box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (255, 0, 200), 1)
    if res.rear_skirmish_box:
        x, y, w, h = res.rear_skirmish_box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 165, 255), 1)
    if res.front_skirmish_box:
        x, y, w, h = res.front_skirmish_box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 200, 255), 1)
    if res.player_bbox:
        x, y, w, h = res.player_bbox
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 235, 255), 1)
    if res.nametag_box:
        x, y, w, h = res.nametag_box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 255, 0), 2)
    if res.feet_y is not None and res.player_pos:
        px = res.player_pos[0]
        cv2.line(vis, (px - 26, res.feet_y), (px + 26, res.feet_y), (255, 255, 0), 2)
    if res.player_pos:
        px, py = res.player_pos
        cv2.drawMarker(vis, (px, py), (0, 0, 255), cv2.MARKER_CROSS, 14, 2)
        d = 1 if res.facing_direction == "right" else -1
        cv2.arrowedLine(vis, (px, py), (px + d * 34, py), (0, 0, 255), 2, tipLength=0.4)

    lines = []
    if res.player_found:
        lines.append("player (%d,%d)  feet_y=%d  facing=%s  conf=%.2f%s" % (
            res.player_pos[0], res.player_pos[1], res.feet_y,
            res.facing_direction, res.facing_confidence,
            "  LOCKED" if res.is_facing_locked else ""))
        lines.append("tag %s  votes=%d  score=%.2f  color=%.2f  cost=%.2f  %.1fms" % (
            res.nametag_box, res.votes, res.template_score, res.color_ratio,
            res.cost, res.proc_time_ms))
        if debug:
            lines.append("bbox %s  attack %s  rear %s" % (
                res.player_bbox, res.attack_box, res.rear_attack_box))
    else:
        lines.append("player NOT FOUND  facing=%s (kept)  %.1fms" % (
            res.facing_direction, res.proc_time_ms))
    strip = np.zeros((18 * len(lines) + 8, W, 3), np.uint8)
    for i, s in enumerate(lines):
        cv2.putText(strip, s, (8, 16 + i * 18), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 120), 1)
    return np.vstack([vis, strip])


# --------------------------------------------------------------------------- 模式

def do_info() -> int:
    cfg = load()
    try:
        d = MainViewDetector(cfg, key_reader=lambda: None)
    except FileNotFoundError as exc:
        print(exc)
        print("先用 --crop 框一张名字牌出来：")
        print("  python tools/probe_self.py --crop logs/mobtest.png --box x,y,w,h")
        return 1
    print(d.info())
    print("颜色指纹：H=%.0f S=%.0f V=%.0f 容差 H±%d S≥%d V≥%d%s" % (
        d.nametag.fp[0], d.nametag.fp[1], d.nametag.fp[2],
        d.nametag.hue_tol, d.nametag.sat_min, d.nametag.val_min,
        "（近灰底，关掉色相门）" if d.nametag.gray_like else ""))
    for p in d.nametag.parts:
        print("   部件 %-12s %2dx%-2d 偏移(%2d,%2d) std %.1f%s" % (
            p.name, p.w, p.h, p.ox, p.oy, p.std,
            "  [分区兜底]" if p in d.nametag.zone_parts else ""))
    print("攻击盒：前 %d / 上 %d / 下 %d / 身后 %d / 拉扯 %d" % (
        d.reach_x, d.reach_y_up, d.reach_y_down, d.behind_x, d.skirmish))
    return 0


def do_crop(argv) -> int:
    img_path = opt(argv, "--crop")
    box_s = opt(argv, "--box")
    if not img_path or not box_s:
        print("用法：--crop <图> --box x,y,w,h [--out 路径]")
        return 1
    try:
        x, y, w, h = [int(v) for v in box_s.replace(" ", "").split(",")]
    except ValueError:
        print("--box 格式是 x,y,w,h")
        return 1
    frame = load_frame(img_path)
    H, W = frame.shape[:2]
    if x < 0 or y < 0 or w <= 4 or h <= 4 or x + w > W or y + h > H:
        print("框超出画面：图 %dx%d，框 %s" % (W, H, box_s))
        return 1
    tpl = frame[y:y + h, x:x + w].copy()
    kind = (opt(argv, "--as", "") or "").lower()
    out = opt(argv, "--out", "")
    if not out:
        if "left" in kind or "right" in kind:
            side = "left" if "left" in kind else "right"
            out = os.path.join(ROOT, "assets", "templates", "facing", "%s.png" % side)
            print("（朝向模板 %s：截的是角色朝%s时的脸/帽子局部，左右各截一张）" % (side, side))
        else:
            out = DEF_TPL
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ok, buf = cv2.imencode(".png", tpl)
    if not ok:
        print("编码失败")
        return 1
    buf.tofile(out)
    print("模板已保存：%s  %dx%d" % (out, w, h))
    if "left" in kind or "right" in kind:
        print("朝向模板权重很低：只影响 §4.2 视觉模态，没有它也能靠按键/运动学跑。")
        return 0

    # 立刻用同一份配置验一遍：模式判定 + 能不能在原图里找回来
    cfg = load()
    cfg["mainview"]["nametag_template"] = os.path.abspath(out)
    d = MainViewDetector(cfg, key_reader=lambda: None)
    print(d.info())
    res = d.detect(frame)
    print("原图回检：%s" % res.describe())
    if res.nametag_box:
        bx, by, bw, bh = res.nametag_box
        print("  框位偏差 dx=%d dy=%d" % (bx - x, by - y))
    vis = draw(res, frame, debug=True)
    p = os.path.join(LOGS, "self_template_check.png")
    cv2.imencode(".png", vis)[1].tofile(p)
    print("  标注图：%s" % p)
    return 0


def do_image(argv) -> int:
    img_path = opt(argv, "--image")
    frame = load_frame(img_path)
    cfg = load()
    if opt(argv, "--scale"):
        cfg["mainview"]["coarse_scale"] = float(opt(argv, "--scale"))
    if opt(argv, "--gate"):
        cfg["mainview"]["part_gate"] = float(opt(argv, "--gate"))
    if opt(argv, "--votes"):
        cfg["mainview"]["min_votes"] = int(opt(argv, "--votes"))
    if opt(argv, "--tpl"):
        cfg["mainview"]["nametag_template"] = os.path.abspath(opt(argv, "--tpl"))
    try:
        d = MainViewDetector(cfg, key_reader=lambda: None)
    except FileNotFoundError as exc:
        print(exc)
        print("先用 --crop 框一张名字牌出来。")
        return 1
    print(d.info())
    ts = []
    res = None
    for _ in range(6):
        t = time.perf_counter()
        res = d.detect(frame)
        ts.append((time.perf_counter() - t) * 1000)
    ts.sort()
    print()
    print(res.describe())
    print("耗时 中位 %.1fms  p95 %.1fms（连跑 6 次）" % (ts[3], ts[-1]))
    if res.player_found:
        print("人物框 %s  脚底 y=%s  名牌 %s" % (
            res.player_bbox, res.feet_y, res.nametag_box))
        print("攻击盒 %s" % (res.attack_box,))
        print("回身盒 %s  前拉扯盒 %s" % (res.rear_attack_box, res.front_skirmish_box))
    out = opt(argv, "--out", os.path.join(LOGS, "self_detect.png"))
    vis = draw(res, frame, debug="--debug" in argv)
    cv2.imencode(".png", vis)[1].tofile(out)
    print("标注图：%s" % out)
    return 0


def do_live(argv) -> int:
    from core.capture import ScreenCapture
    from core.window import find_by_keyword

    frames = int(opt(argv, "--frames", "40"))
    cfg = load()
    kw = (cfg.get("window") or {}).get("title_keyword", "冒险岛")
    hw = find_by_keyword(kw)
    if not hw:
        print("找不到游戏窗口（关键词 %s）" % kw)
        return 1
    crop = cfg["capture"].get("crop")
    cap = ScreenCapture(hw, crop=tuple(crop) if crop else None)
    try:
        d = MainViewDetector(cfg)
    except FileNotFoundError as exc:
        print(exc)
        cap.close()
        return 1
    print(d.info())
    print("实机跑 %d 帧（约 %.1fs，10fps 口径）\n" % (frames, frames * 0.1))

    last_frame, last_res = None, None
    lost = 0
    times = []
    facings = []
    for i in range(frames):
        t = time.perf_counter()
        frame = cap.grab()
        if frame is None:
            print("抓帧失败：窗口最小化 / 被别的窗口全屏遮挡。")
            break
        res = d.detect(frame)
        times.append((time.perf_counter() - t) * 1000)
        if not res.player_found:
            lost += 1
        facings.append(res.facing_direction[:1])
        last_frame, last_res = frame, res
        print("帧%-3d %-72s  %.1fms" % (i, res.describe(), res.proc_time_ms))
        # 尽量贴 10fps；抓屏本身有开销，剩多少睡多少
        dt = 0.1 - (time.perf_counter() - t)
        if dt > 0:
            time.sleep(dt)
    cap.close()

    if times:
        times.sort()
        print()
        print("中位 %.1fms  p95 %.1fms  丢人 %d/%d 帧  朝向序列 %s" % (
            times[len(times) // 2], times[-1], lost, len(times),
            "".join(facings)))
    if last_frame is not None and last_res is not None:
        p = os.path.join(LOGS, "self_live.png")
        cv2.imencode(".png", draw(last_res, last_frame, debug=True))[1].tofile(p)
        print("末帧标注图：%s" % p)
    return 0


# --------------------------------------------------------------------------- 自测

def selftest() -> int:
    cfg = load()
    ok = 0
    bad = []

    def ck(cond, name, detail=""):
        nonlocal ok
        if cond:
            ok += 1
            print("  ✓ %s" % name)
        else:
            bad.append(name)
            print("  ✗ %s  %s" % (name, detail))

    # 目标模板：优先用项目里那张，没有就从截图裁
    tpl_path = DEF_TPL
    if not os.path.isfile(tpl_path):
        shot = os.path.join(LOGS, "mobtest.png")
        if not os.path.isfile(shot):
            print("缺模板且没有 logs/mobtest.png，跳过检测类断言")
            return 1
        f = load_frame(shot)
        tpl_path = os.path.join(LOGS, "_selftest_tag.png")
        cv2.imencode(".png", f[434:454, 658:694])[1].tofile(tpl_path)
    tpl = imread_any(tpl_path)
    print("模板 %s %s" % (tpl_path, tpl.shape))

    # 1) 模式判定与几何
    nm = NametagModel(tpl_path, cfg["mainview"])
    ck(nm.mode == MODE_PLATE, "§3.1 长条名牌判为 plate 模式", nm.mode)
    ck(nm.feet_offset_y == 0, "plate 模式脚底 = 名牌顶边", nm.feet_offset_y)
    ck(len(nm.parts) >= 2, "§3.3 至少切出 2 个部件", len(nm.parts))
    (px, py), bbox, feet = nm.geometry(100, 200)
    ck(abs(px - (100 + nm.w // 2)) <= 1 and feet == 200,
       "几何：中心 x 认名牌中点、脚底 y 认名牌顶边", (px, feet))

    # 2) 合成画布上检测（不依赖游戏窗口）
    H, W = 600, 900
    rng = np.random.default_rng(7)
    canvas = np.zeros((H, W, 3), np.uint8)
    canvas[:, :] = (150, 180, 210)                       # 天空底色
    for _ in range(120):                                  # 草地/岩石斑块当干扰
        cx, cy = int(rng.integers(0, W)), int(rng.integers(280, H))
        cv2.circle(canvas, (cx, cy), int(rng.integers(6, 26)),
                   tuple(int(v) for v in rng.integers(30, 120, 3)), -1)
    tag = tpl[:, :, :3] if tpl.ndim == 3 else cv2.cvtColor(tpl, cv2.COLOR_GRAY2BGR)
    th, tw = tag.shape[:2]
    canvas[300:300 + th, 400:400 + tw] = tag

    cfg2 = load()
    cfg2["mainview"]["nametag_template"] = tpl_path
    det = MainViewDetector(cfg2, key_reader=lambda: None)
    r = det.detect(canvas)
    ck(r.player_found, "合成画布：找到人物", r.describe())
    if r.player_found:
        dx = abs(r.nametag_box[0] - 400)
        dy = abs(r.nametag_box[1] - 300)
        ck(dx <= 3 and dy <= 3, "合成画布：名牌定位误差 ≤3px", (dx, dy))
        ck(r.votes >= 2, "§3.3 投票数 ≥2", r.votes)

    # 3) 抹掉名牌 → 不许硬凑
    blank = canvas.copy()
    blank[300:300 + th, 400:400 + tw] = (150, 180, 210)
    r2 = det.detect(blank)
    ck(not r2.player_found, "抹掉名牌后 player_found=False", r2.nametag_box)

    # 3.5) §3.4 多玩家防误认：来一个「换了底色」的假名牌
    fake = tag.copy()
    hsv = cv2.cvtColor(fake, cv2.COLOR_BGR2HSV)
    hsv[:, :, 0] = (hsv[:, :, 0].astype(np.int16) + 60) % 180
    fake = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    both = canvas.copy()
    both[300:300 + th, 700:700 + tw] = fake
    r3 = det.detect(both)
    ck(r3.player_found and abs(r3.nametag_box[0] - 400) <= 3,
       "§3.4 同屏两个名牌时选底色一致的那个", r3.nametag_box)
    only_fake = blank.copy()
    only_fake[300:300 + th, 700:700 + tw] = fake
    r4 = det.detect(only_fake)
    # 【已知限制】本客户端名字牌是半透明的，底色 = 身后场景，颜色指纹实测只有 0.02，
    # 与假候选（0.00~0.06）分不开。02 §3.4 那句「颜色指纹完全匹配」在这里失效，
    # 所以「同字形、只换底色」的候选按 §3.4 的分数项会被接受 —— 不再断言它被否，
    # 改为记录这个事实，防止有人以为颜色还在起筛除作用。
    ck(r4.player_found,
       "§3.4 已知限制：同字形换底色时颜色项无区分度（靠字形分 + 票数兜底）",
       r4.describe())

    # 3.6) 颜色项失效后的真正回归：真牌子放在「色相完全不同」的背景上必须仍能找到。
    #      这就是真机上「站在木屋里连报人物未找到」的那条。
    brown = canvas.copy()
    brown[300:300 + th, 400:400 + tw] = (150, 180, 210)
    roi_bg = brown[max(0, 300 - 14):300 + th + 14, max(0, 400 - 14):400 + tw + 14]
    tint = np.full_like(roi_bg, (28, 62, 120))          # BGR 棕（HSV H≈20）
    mixed = cv2.addWeighted(roi_bg, 0.55, tint, 0.45, 0)
    brown[max(0, 300 - 14):300 + th + 14, max(0, 400 - 14):400 + tw + 14] = mixed
    tag2 = cv2.addWeighted(tag, 0.72, np.full_like(tag, (28, 62, 120)), 0.28, 0)
    brown[300:300 + th, 400:400 + tw] = tag2
    r5 = det.detect(brown)
    ck(r5.player_found, "§3.4 牌子落在异色背景上仍能找到（本轮真机 bug 回归）",
       r5.describe())

    # 3.7) 代价门限真的在起作用：把 max 压到 0，真牌子也必须被判否
    saved = det.cost_max
    det.cost_max = 0.0
    r6 = det.detect(canvas)
    ok_reject = (not r6.player_found) and ("代价" in r6.reject)
    det.cost_max = saved
    ck(ok_reject, "§3.4 代价超门限必须判否（门限收到 0 时真牌子也拒）", r6.describe())

    # 3.75) 局部优先快路径（2026-12-12）
    #       30fps 下人物每帧只走 2~3px，没必要每帧重跑全帧 0.45x 粗搜（≈11.8ms/帧）。
    #       这里验三件事：默认窗口是 80、小位移帧真的走 local、大跨位移必须回落全帧。
    ck(det.local_first_pad == 80, "局部优先：默认窗口 ±80px", det.local_first_pad)
    shift = canvas.copy()
    shift[300:300 + th, 400:400 + tw] = (150, 180, 210)   # 抹掉旧位置，只留移动后的
    shift[332:332 + th, 437:437 + tw] = tag               # 相对 (300,400) 位移 (37,32)
    rs = det.detect(shift)
    ck(rs.player_found and rs.cand_parts == "local",
       "局部优先：±80 内的小位移走 local 快路径", rs.cand_parts)
    ck(not rs.rescued,
       "局部优先：local 命中不许冒充 rescued（那不是 §7.3 的沿用上一帧）",
       rs.rescued)
    ck(abs(rs.nametag_box[0] - 437) <= 3 and abs(rs.nametag_box[1] - 332) <= 3,
       "局部优先：命中后定位误差 ≤3px", rs.nametag_box)

    jump = shift.copy()                                   # 从 shift 复制：别把 (400,300) 带回来
    jump[332:332 + th, 437:437 + tw] = (150, 180, 210)
    jump[120:120 + th, 100:100 + tw] = tag                # 跳 337px，远超 ±80
    rj = det.detect(jump)
    ck(rj.player_found and "local" not in (rj.cand_parts or ""),
       "局部优先：大跨位移回落全帧粗搜（不靠旧位置硬凑）", rj.cand_parts)

    # 3.77) 灰度按需转换（2026-12-14）：局部快路径不许付整帧 cvtColor。
    #       `detect` 原来每帧无条件整帧转 float32 灰度（1366×768 实测 36~75ms/s 单核），
    #       而最常见的一帧只碰名牌周围一小片。这里验两条：分块转与整帧转**逐位一致**，
    #       且局部命中时整帧真的没被转过（`_full` 仍未分配）。
    from core.mainview import _GrayLazy
    lazy = _GrayLazy(shift)
    py0, px0 = max(0, 332 - 4), max(0, 437 - 4)
    py1, px1 = py0 + th + 8, px0 + tw + 8
    blk = lazy[py0:py1, px0:px1]
    ref = cv2.cvtColor(np.ascontiguousarray(shift[py0:py1, px0:px1]),
                       cv2.COLOR_BGR2GRAY).astype(np.float32)
    ck(blk.shape == ref.shape and np.array_equal(blk, ref),
       "灰度按需：分块转灰度与整帧转逐位一致", (blk.shape, ref.shape))
    det._last_ok = (437, 332)                    # 局部快路径的起点
    hit_lazy = det._find_nametag(shift, lazy)
    ck(hit_lazy is not None and lazy._full is None,
       "灰度按需：局部命中不付整帧 cvtColor（_full 仍未分配）",
       (hit_lazy is not None, lazy._full is None))
    ck(np.array_equal(lazy.full(),
                      cv2.cvtColor(shift, cv2.COLOR_BGR2GRAY).astype(np.float32)),
       "灰度按需：懒分配的整帧灰度与直转逐位一致")

    # 3.76) 攻击盒与信念**对齐**（2026-12-12 档 2 彻底版）
    #       视觉说朝左、刚真发了右键 → 显示与盒子都必须报信念（left），盒子左伸。
    #       这条是接线回归：`_assemble` 里两个朝向来源一旦接错，长按会镜像打空。
    det.facing.current_facing = "left"
    det.facing.cmd_facing = "right"                  # 已无消费者的观测字段
    det.facing._cmd_ts = time.perf_counter()
    rs2 = det.detect(canvas)
    _ab = rs2.attack_box
    ck(rs2.player_found and rs2.facing_direction == "left",
       "档 2：facing_direction 报视觉信念（left）", rs2.facing_direction)
    ck(_ab[2] <= rs2.player_pos[0] + 2,
       "档 2：attack_box 跟信念（朝左伸出），不再是发键的右",
       (rs2.player_pos[0], tuple(_ab)))

    # 3.8) 真机帧回归：整块精检必须认出（**颜色占比不作门限**）。
    #      旧模板是半透明牌子、底色随身后来，实测 0.00~0.02，当年按 <0.10 写。
    #      100% 下重截的 41×17 模板底色固定，实测升到 0.79 —— 但 02 §3.4 的颜色项
    #      权重已经是 0.0（用户 2026-11-30 确认），比值高低不影响判定，所以只记录不卡。
    live = os.path.join(LOGS, "live_now.png")
    if os.path.isfile(live):
        rf = det.detect(load_frame(live))
        ck(rf.player_found,
           "§3.4 真机帧：整块精检认出人（底色占比 %.2f，颜色项权重已归零）"
           % rf.color_ratio, rf.describe())

    # 4) §7.3 找不到人时朝向保持（用当前帧重跑，别拿前面缓存的 r2 —— 中间几次检测会翻朝向）
    keep = det.facing.current_facing
    r2 = det.detect(blank)
    ck(r2.player_pos is None and r2.facing_direction == keep,
       "§7.3 丢人时 player_pos=None 且朝向沿用上一帧", r2.facing_direction)

    # 5) §4.2 朝向信念 —— 2026-12-12 档 1（用户拍板「纯视觉」）：
    #    `current_facing` **只由 note_visual() 改**。走位 note_dir / 转身 note_face /
    #    攻击 lock / 人手方向键四条一律只写 `cmd_facing`（攻击盒口径），不碰信念。
    #    （视觉模板与运动学 vx 两条旧通道 2026-12-11 已删。）
    fe = FacingEngine(dict(cfg["mainview"]["facing"]))
    f, _c, locked = fe.arbitrate(now=0.0)
    ck(f == "right" and not locked, "无发键、无锁 → 保持默认朝向", f)

    fe.note_dir(1)
    ck(fe.current_facing == "right" and fe.cmd_facing == "right",
       "走位发 right → 只写 cmd_facing，信念不动",
       (fe.current_facing, fe.cmd_facing))
    fe.note_dir(-1)
    ck(fe.current_facing == "right" and fe.cmd_facing == "left",
       "走位换 left → 信念仍不动（纯视觉：方向键不改朝向）",
       (fe.current_facing, fe.cmd_facing))
    fe.note_dir(0)
    ck(fe.cmd_facing == "left", "松键（intent=0）不改任何朝向", fe.cmd_facing)

    fe = FacingEngine(dict(cfg["mainview"]["facing"]))
    fe.note_face("left", 0.03)
    f, _c, locked = fe.arbitrate(now=0.01)
    ck(locked and f == "right" and fe.cmd_facing == "left",
       "转身 tap 回执 → 只写 cmd_facing + 开锁窗，信念不动",
       (f, locked, fe.cmd_facing))

    fe = FacingEngine(dict(cfg["mainview"]["facing"]))
    fe.lock("right", 0.45, now=0.0)
    f, _c, locked = fe.arbitrate(now=0.10)
    ck(locked and f == "right", "§5.2 攻击锁期间不翻", (f, locked))

    # §4.3 人手方向键旁路**已按用户拍板删除**：`key_dir` 只为签名兼容保留，
    # 传什么都不许改信念（`GetAsyncKeyState` 是全系统的，板子发的键会被读回来）。
    fe = FacingEngine(dict(cfg["mainview"]["facing"]))
    ck(fe.arbitrate("left", 0.0)[0] == "right",
       "§4.3 已删：人手方向键不再改信念", fe.current_facing)

    # 5.4) 方向键前台过滤：hwnd 为空不拦（自测/探针），给了窗口就要求它在前后台
    ck(foreground_ok(None) and foreground_ok(0), "hwnd 为空 → 不校验（不拦离线自测）")
    try:
        _fg = int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        _fg = 0
    if _fg:
        ck(not foreground_ok(0x00DEAD01),
           "窗口不在前台 → 方向键不采信（防止在别处按方向键带偏朝向）")
        ck(foreground_ok(_fg), "前台窗口自己 → 采信")

    # 6) §6 攻击盒镜像
    b_r = det.attack_boxes((500, 300), "right")
    b_l = det.attack_boxes((500, 300), "left")
    ck(b_r.attack[0] == 500 - det.behind_x and b_l.attack[0] == 500 - det.reach_x,
       "§6 左右攻击盒镜像", (b_r.attack, b_l.attack))
    ck(b_r.attack[2] == b_l.attack[2] and b_r.attack[3] == b_l.attack[3],
       "§6 盒宽/盒高与朝向无关", (b_r.attack[2:], b_l.attack[2:]))

    # 6b) §6.2 身后回身盒：必须是「转身之后能打到的区域」。
    # 攻击盒改成前方单侧、身后 0 之后，身后的怪只有靠这个盒子才进得来
    # （否则 pick_target 直接丢掉，状态机连「身后有只怪」都不知道）。
    ck(b_r.rear_attack[0] == 500 - det.reach_x and b_r.rear_attack[2] == det.reach_x,
       "§6.2 朝右时后盒在左侧、宽度＝前方射程", (b_r.rear_attack, det.reach_x))
    ck(b_l.rear_attack[0] == 500 and b_l.rear_attack[2] == det.reach_x,
       "§6.2 朝左时后盒在右侧", b_l.rear_attack)
    ck(b_r.rear_attack == b_l.attack and b_l.rear_attack == b_r.attack,
       "§6.2 后盒＝另一朝向的前盒（转身后正好接上，不会漏）",
       (b_r.rear_attack, b_l.attack, b_l.rear_attack, b_r.attack))

    # 6c) 纵向基准＝脚底（2026-12-03 用户实测）。
    #     pos 是人物**中心**，怪用**脚底** anchor 判框；旧口径盒上界落在脚底上方
    #     (up+char_h/2)=109px，而 P1/P2 只差 65px → 站在底层时上层的怪整只都在
    #     盒里，状态机判「能打」朝上挥空（实测一秒 12 对 巡逻↔攻击）。
    _px, py = 500, 300
    feet = py + int(det.nametag.char_h) // 2
    ay0 = b_r.attack[1]
    ck(ay0 == feet - det.reach_y_up,
       "§6 攻击盒纵向基准是脚底，不是人物中心", (ay0, feet, det.reach_y_up))
    ck(feet - 65 < ay0,
       "§6 相邻层（落差 65）的怪落在攻击盒外，不会被判「能打」", (feet - 65, ay0))

    # 6d) 技能库（19 条 = 17 个解包技能 + 近战/远程两个通用项）
    #     数值口径见 core/skills.py 抬头：画面 px、原点脚底、前向身后 0。
    from core import skills as SK
    tb = SK.table(cfg2)
    ck(len(tb) == 19, "技能库 19 条（17 技能 + 近战/远程）", len(tb))
    m = tb.get("melee") or {}
    # 2026-12-15：原来这里把通用项**钉死**成 [95,60,20,0]（12-03 刀光实测 92~98）。
    # 12-14 用户按新实测改成 130（143 外沿 / 115 白芯）后断言没跟上 → 一直假红。
    # 假红比没断言更糟：它会淹掉真红的信号 —— `build_skills.py` 的 ranged 还写死
    # 260、产物却是 240，谁重跑一次生成器就把用户 12-11 拍板的 240 悄悄覆盖回去，
    # 而当时那条红的在场只会让人以为「又是那个老账」。
    # 所以改成跟生成器 `GENERIC` **对账**：守的是「产物没被手改、生成器没掉队」。
    # 真正的设计约束（前向 behind_x=0、reach_y_up<=60）下面已有全表断言覆盖，
    # 标定参数（reach_x）不该被单测钉死。
    try:
        from tools.build_skills import GENERIC as _GEN
    except ImportError:                          # 直接 `python tools/probe_self.py` 时
        try:
            from build_skills import GENERIC as _GEN
        except ImportError:
            _GEN = None
    if _GEN is None:
        ck(False, "通用项与生成器对账：无法导入 build_skills.GENERIC", "导入失败")
    else:
        for _k in ("melee", "ranged"):
            _got = tb.get(_k) or {}
            _want = _GEN.get(_k) or {}
            _diff = {_f: (_got.get(_f), _want.get(_f))
                     for _f in ("reach_x", "reach_y_up", "reach_y_down")
                     if _got.get(_f) != _want.get(_f)}
            ck(not _diff,
               "通用项 %s 与生成器一致（%s/%s/%s）—— 产物被手改或生成器掉队"
               % (_k, _want.get("reach_x"), _want.get("reach_y_up"),
                  _want.get("reach_y_down")),
               _diff or "一致")
    r = tb.get("ranged") or {}
    _bf = [(k, v.get("name")) for k, v in tb.items()
           if v.get("mode") == "front" and (v.get("behind_x") or 0) != 0]
    ck(not _bf, "前向类身后一律 0（回身交给 rear_attack_box）", _bf)
    _tall = [(k, v.get("name"), v.get("reach_y_up")) for k, v in tb.items()
             if v.get("mode") == "front" and (v.get("reach_y_up") or 0) > 60]
    ck(not _tall, "前向类纵向上 ≤60（不追 65px 落差的相邻平台）", _tall)
    _asym = [(k, v.get("name")) for k, v in tb.items()
             if v.get("mode") == "around" and v.get("behind_x") != v.get("reach_x")]
    ck(not _asym, "周身类前后对称（身后＝前方，可跨层）", _asym)
    ck(tb["4211002"]["reach_x"] == 250 and tb["4211002"]["reach_y_down"] == 0,
       "落叶斩 前250 / 下0（rb(0,0) 贴脚底）", tb.get("4211002"))
    ck(tb["5201001"]["reach_y_down"] == 40,
       "快枪手 下沿 40（rb.y=40，唯一向下延伸的前向技能）", tb.get("5201001"))
    ck(tb["1311006"]["reach_x"] == 400 and tb["1311006"]["reach_y_up"] == 350,
       "龙咆哮 400/350 周身跨层", tb.get("1311006"))
    g0 = SK.geometry(cfg2)
    ck(g0.get("sid") == "melee" and not g0.get("fallback"),
       "未指定技能时默认走近战（不再回落旧 130）", g0)

    # 7) 真实截图（有就跑，不判失败）
    shot = os.path.join(LOGS, "mobtest.png")
    if os.path.isfile(shot):
        fr = load_frame(shot)
        det2 = MainViewDetector(cfg2, key_reader=lambda: None)
        rr = det2.detect(fr)
        print("  · 真机截图回放：%s" % rr.describe())

    print()
    print("通过 %d 条，失败 %d 条%s" % (
        ok, len(bad), "" if not bad else "：" + "、".join(bad)))
    return 0 if not bad else 1


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv or not argv:
        return selftest()
    if "--info" in argv:
        return do_info()
    if "--crop" in argv:
        return do_crop(argv)
    if "--image" in argv:
        return do_image(argv)
    if "--live" in argv:
        return do_live(argv)
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
