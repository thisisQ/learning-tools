# -*- coding: utf-8 -*-
"""04 §6 跨图门图 / §7 航点录制与回放 验证工具。

四种用法（自测/查图全部离线，不需要开游戏）：
  1. 自测：
        python tools/probe_route.py --selftest
  2. 看某张图的出口门：
        python tools/probe_route.py --doors 104010000
  3. 看两份地图之间的换图规划：
        python tools/probe_route.py --plan 104010000 100000000
  4. 回放一份录制好的航点（默认干跑，不按键）：
        python tools/probe_route.py --replay data/routes/route_map_104010000.json
        python tools/probe_route.py --replay data/routes/route_map_104010000.json --send
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Optional


class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad: List[str] = []

    def __call__(self, cond: bool, title: str, detail="") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s   %s" % (title, detail))
        return bool(cond)

    def report(self) -> int:
        print("\n通过 %d 条，失败 %d 条" % (self.ok, len(self.bad)))
        for t in self.bad:
            print("  ×", t)
        return 0 if not self.bad else 1


# ================================================================== §6 跨图门图
def test_portal_graph(ck: Check) -> None:
    from core import config
    from core.worldroute import PortalGraph

    print("\n=== 04 §6 跨图传送门图 ===")
    cfg = config.load()
    pg = PortalGraph(cfg, log=print).build()
    st = pg.stats()
    print("  统计：%s" % st)

    ck(st["maps"] > 200, "建图覆盖地图库（%d 张）" % st["maps"])
    ck(st["links"] > 300, "可见双向门数量合理（%d 条）" % st["links"])
    ck(st["build_ms"] < 3000, "建图耗时 %.0fms 可接受" % st["build_ms"])

    # ---- 门数据本身
    doors = pg.exits(104010000)
    ck(len(doors) == 3, "三叉路有 3 条可见双向门", "实际 %d" % len(doors))
    names = {d["name"] for d in doors}
    ck(names == {"west00", "east00", "top00"}, "门名与库一致", str(sorted(names)))
    west = next((d for d in doors if d["name"] == "west00"), None)
    ck(west is not None and west["to_map"] == 104000400, "west00 → 104000400")
    ck(west is not None and west["to_name"] == "east00", "west00 的 tn = east00")
    ck(west is not None and (west["x"], west["y"]) == (-1553, 332),
       "门坐标是世界坐标 (-1553,332)", str(west))

    # ---- 落点解析：tn 精确命中
    land, guess = pg.land_portal(104000400, "east00")
    ck(land is not None and land["name"] == "east00" and not guess,
       "落点按 tn 精确命中", str(land))
    ck(land is not None and (land["x"], land["y"]) == (998, 337),
       "落点坐标 (998,337)", str(land))
    back = next((p for p in pg.portals[104000400]
                 if p["name"] == "east00"), None)
    ck(back is not None and back["to_map"] == 104010000 and back["to_name"] == "west00",
       "门成对：104000400 的 east00 反向回 104010000 west00", str(back))

    # ---- 兜底：tn 查不到时用出生门，并标 guess
    land2, guess2 = pg.land_portal(100010000, "st000")
    ck(guess2 and land2 is not None and land2["type"] == 0,
       "tn 查不到时退回 type=0 出生门并标记 guess", str(land2))

    # ---- 全库落点命中率
    tot = hit = guess_n = lost = 0
    for mid, vs in pg.links.items():
        for p in vs:
            if p["to_map"] not in pg.portals:
                continue
            tot += 1
            ld, gs = pg.land_portal(p["to_map"], p.get("to_name") or "")
            if ld is None:
                lost += 1
            elif gs:
                guess_n += 1
            else:
                hit += 1
    print("  库内门 %d：tn 命中 %d / 出生点兜底 %d / 无落点 %d"
          % (tot, hit, guess_n, lost))
    ck(tot > 350, "库内门数量合理（%d）" % tot)
    ck(hit / max(1, tot) > 0.95, "tn 精确命中率 >95%%（%.1f%%）" % (100.0 * hit / max(1, tot)))

    # ---- 规划
    p0 = pg.plan(104010000, 104010000)
    ck(p0.ok and not p0.legs, "同图规划：0 跳")

    p1 = pg.plan(104010000, 104000400)
    ck(p1.ok and len(p1.legs) == 1, "相邻图 1 跳", p1.describe())
    ck(p1.ok and p1.legs[0].out_portal["name"] == "west00", "走 west00 出门")
    ck(p1.ok and not p1.legs[0].land_guess, "落点不是猜的")

    # ---- 多跳（目标必须挑**库内**的图：这份解包库是筛过的子集，
    #      射手村 100000000 这类主城图不在里面，拿它当目标一定是"不在库内"）
    p2 = pg.plan(104010000, 104000100)
    print("  104010000 → 104000100（明珠港郊外）：%s" % p2.describe())
    ck(p2.ok and len(p2.legs) >= 3, "远距离多跳可达（>=3 跳）", p2.describe())
    if p2.ok:
        seq = p2.maps()
        ck(seq[0] == 104010000 and seq[-1] == 104000100, "路径首尾正确")
        ck(all(seq[i] != seq[i + 1] for i in range(len(seq) - 1)), "路径无自环")
        ck(all(lg.src_map == seq[i] and lg.dst_map == seq[i + 1]
               for i, lg in enumerate(p2.legs)), "每段 src/dst 与序列一致")
        ck(len(set(seq)) == len(seq), "路径不重复经过同一张图")

    # ---- 反向也通（门是双向的）
    p3 = pg.plan(104000400, 104010000)
    ck(p3.ok and len(p3.legs) == 1 and p3.legs[0].out_portal["name"] == "east00",
       "反向 1 跳且走 east00", p3.describe())

    # ---- 库外图
    p4 = pg.plan(104010000, 1)
    ck(not p4.ok and "不在库内" in p4.reason, "库外目标图拒绝规划", p4.reason)
    p5 = pg.plan(1, 104010000)
    ck(not p5.ok, "库外起点图拒绝规划", p5.reason)

    # ---- 不连通：挑一张没有出边的图，从它出发哪都去不了
    iso = [m for m in pg.portals if m not in pg.links]
    if iso:
        p6 = pg.plan(iso[0], 104000100)
        print("  无出边图 %d：%s" % (iso[0], p6.describe()))
        ck(not p6.ok, "无出边的图规划失败并给原因", p6.reason)
    ck(pg.plan(iso[0], iso[0]).ok and not pg.plan(iso[0], iso[0]).legs,
       "无出边图对自身仍是 0 跳（不算失败）")

    # ---- 连通性体检：这份解包库是**筛过的子集**，跨图门大量指向库外，
    #      所以整库是一堆小连通块。这里只统计并打印，不做断言 —— 它反映素材覆盖，
    #      不是代码问题（换完整库就会变）。
    def _comp(start: int) -> set:
        seen = {start}
        stack = [start]
        while stack:
            m = stack.pop()
            for p in pg.links.get(m) or []:
                nb = p["to_map"]
                if nb in pg.portals and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        return seen

    seen, sizes = set(), []
    for m in pg.portals:
        if m in seen:
            continue
        c = _comp(m)
        seen |= c
        sizes.append(len(c))
    sizes.sort(reverse=True)
    cc = _comp(104010000)
    print("  全库连通分量 %d 个，最大 %d 张；三叉路所在块 %d 张"
          % (len(sizes), sizes[0], len(cc)))
    print("  孤岛（整块只有自己）%d 个" % sum(1 for s in sizes if s == 1))
    ck(len(cc) >= 10, "三叉路所在连通块 >=10 张（%d）" % len(cc))
    ck(sizes[0] >= 15, "存在一个 >=15 张的连通块（最大 %d）" % sizes[0])


# ================================================================== §7 航点录制
def test_waypoint(ck: Check) -> None:
    from core.waypoint import (WaypointManager, SAMPLE_DX, SAMPLE_DY,
                               DOWN_JUMP, WAIT, END, WALK)

    print("\n=== 04 §7 航点录制 ===")

    # ---- 采样门限
    m = WaypointManager(104010000)
    w0 = m.feed((0.0, 0.0, 24), now=0.0)
    ck(w0 is not None and w0.action == WALK, "首点无条件记录")
    ck(m.feed((79.0, 0.0, 24), now=0.1) is None, "横向 79px 不记（<80）")
    ck(m.feed((80.0, 0.0, 24), now=0.2) is not None, "横向 80px 记录（>=80）")
    ck(m.feed((80.0, 39.0, 24), now=0.3) is None, "竖直 39px 不记（<40）")
    ck(m.feed((80.0, 40.0, 24), now=0.4) is not None, "竖直 40px 记录（>=40）")
    ck(m.feed((81.0, 40.0, 24), now=0.5) is None, "同动作小幅移动不记")
    w = m.feed((81.0, 40.0, 24), action=DOWN_JUMP, now=0.6)
    ck(w is not None and w.action == DOWN_JUMP, "动作从 WALK 变 DOWN_JUMP 必记")
    ck(m.feed((81.0, 40.0, 24), action=DOWN_JUMP, now=0.7) is None,
       "同动作重复喂不重复记")

    # ---- 打标
    n_before = len(m.points)
    wm = m.mark(WAIT)
    ck(wm is not None and wm.action == WAIT and len(m.points) == n_before + 1,
       "mark(WAIT) 强制落点")
    ck(wm is not None and (wm.x, wm.y) == (81.0, 40.0),
       "mark 用最后一次喂进来的坐标", str(wm))
    ck(m.mark(WAIT, wpos=(500.0, -20.0, 3)) is not None
       and m.points[-1].x == 500.0, "mark 可指定坐标")
    ck(m.mark("weird_action") is not None and m.points[-1].action == "WEIRD_ACTION",
       "自定义动作名大写化")

    # ---- flush 补终点
    m2 = WaypointManager(104010000)
    m2.feed((0.0, 0.0, 1), now=0.0)
    m2.feed((30.0, 0.0, 1), now=1.0)          # 差 30px，不够门限
    ck(len(m2.points) == 1, "未到门限不记")
    tail = m2.flush()
    ck(tail is not None and tail.action == END and len(m2.points) == 2,
       "flush 补终点（动作标 END）", str(tail))
    ck(m2.flush() is None, "重复 flush 不重复补")

    # ---- 序列化往返
    m3 = WaypointManager(104010000)
    for i, x in enumerate((0, 120, 240, 360)):
        m3.feed((float(x), 100.0 + i * 5, 24), now=float(i))
    m3.mark(DOWN_JUMP, wpos=(400.0, 130.0, 24), now=9.0)
    d = m3.to_dict()
    ck(d["map_id"] == 104010000 and d["schema"] == "newtools-route-v1",
       "序列化含 map_id 与 schema")
    ck(len(d["waypoints"]) == len(m3.points), "点数一致")
    ck(d["sample"] == {"dx": SAMPLE_DX, "dy": SAMPLE_DY},
       "采样门限写进文件（%s/%s）" % (SAMPLE_DX, SAMPLE_DY))

    tmp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "logs", "_test_route.json")
    try:
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        fp = m3.save(tmp)
        ck(fp == tmp and os.path.exists(tmp), "save 写出文件")
        with open(fp, "r", encoding="utf-8") as f:
            back = json.load(f)
        ck(back["count"] == len(m3.points), "文件里的 count 正确")
        m4 = WaypointManager.load(tmp)
        ck(len(m4.points) == len(m3.points), "载入点数与原一致")
        same = all(abs(a.x - b.x) < 0.05 and abs(a.y - b.y) < 0.05
                   and a.action == b.action for a, b in zip(m3.points, m4.points))
        ck(same, "坐标/动作往返无损")
        ck(abs(m4.points[-1].t - m3.points[-1].t) < 0.005, "相对时间往返一致")
        # 路径命名
        ck(m3.path_of().endswith(os.path.join("data", "routes",
                                              "route_map_104010000.json")),
           "默认路径 data/routes/route_map_<id>.json", m3.path_of())
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass

    # ---- 空路线不写盘
    m5 = WaypointManager(104010000)
    ck(m5.save(os.path.join(os.path.dirname(tmp), "_empty_route.json")) == "",
       "空路线不写文件")
    ck(not os.path.exists(os.path.join(os.path.dirname(tmp), "_empty_route.json")),
       "确认没有残留空文件")

    # ---- stats / actions / clear
    s = m3.stats()
    ck(s["count"] == len(m3.points) and s["map_id"] == 104010000, "stats 结构正确")
    ck(s["span_sec"] > 0, "span_sec 为正（%.2fs）" % s["span_sec"])
    acts = m3.actions()
    ck(WALK not in acts, "actions() 过滤掉 WALK", str(acts))
    m3.clear()
    ck(not m3.points and m3._last is None, "clear 清空")

    # ---- 吃 WorldPos 对象（上层直接喂 wc.solve 的结果）
    from types import SimpleNamespace
    m6 = WaypointManager(104010000)
    wp = SimpleNamespace(x=12.0, y=-34.0, platform_id=7, confident=True)
    got = m6.feed(wp)
    ck(got is not None and got.platform == 7, "支持直接喂 WorldPos 对象（带 platform）")
    ck(m6.feed(None) is None, "None 输入安全忽略")


def test_travel(ck: Check) -> None:
    """04 §6 步骤 2~4 的执行层 + 04 §7 回放。全部用空驱动，不按键。"""
    import copy
    import threading

    from core import config
    from core.combat import CombatFSM
    from core.engine import NoopDriver
    from core.mapdata import load
    from core.motion import MotionController
    from core.platformgraph import PlatformGraph
    from core.travel import Traveler, portal_platform
    from core.waypoint import (DOWN_JUMP, END, WAIT, WALK, Waypoint,
                               WaypointPlayer)
    from core.worldroute import PortalGraph, RouteLeg, RoutePlan

    print("\n=== 04 §6 换图执行层 ===")
    cfg = config.load()
    md = load(104010000)
    pg = PlatformGraph(md, cfg)

    # ---- 门 → 平台定位（实测三叉路误差 ≤4px，见 core/travel.py 头注释）
    portals = {p["name"]: p for p in md.visible_portals()}
    for name, want in (("west00", 26), ("east00", 22), ("top00", 92)):
        got = portal_platform(pg, portals.get(name))
        ck(got == want, "门 %s 定位到 P%d（得到 %s）" % (name, want, got))
    far = dict(portals["west00"])
    far["y"] = 900.0
    ck(portal_platform(pg, far) is None, "y 偏离 560px 时不认平台（不猜）")
    ck(portal_platform(pg, None) is None, "portal 为空返回 None")
    ck(portal_platform(None, portals["west00"]) is None, "pg 为空返回 None")

    # ---- 步骤 3：到位即发瞬时 Up
    drv = NoopDriver()
    mt = MotionController(drv, cfg)
    fsm = CombatFSM(drv, mt, None, cfg, log=None,
                    pos_getter=lambda: (0.0, 100.0))
    ok = fsm.goto_portal(0.0, None, tolerance=18, timeout_sec=3.0)
    ck(ok, "已在门口时 goto_portal 返回 True")
    ups = [e for e in drv.events if e[1] == "up"]
    ck(("tap", "up") in ups, "Up 是瞬时 tap（不是按住）", ups[-3:])
    ck("up" not in drv.held, "发完 Up 没有残留按住")

    # ---- 读不到坐标就拒绝，绝不用画面坐标凑
    drv_x = NoopDriver()
    fsm_x = CombatFSM(drv_x, MotionController(drv_x, cfg), None, cfg,
                      log=None, pos_getter=lambda: None)
    ck(not fsm_x.goto_portal(500.0, None, timeout_sec=1.0),
       "读不到世界坐标时拒绝走门（不猜）")
    ck(not [e for e in drv_x.events if e[1] == "up"], "拒绝时一个 Up 都没发")

    # ---- 没有拓扑时 goto_platform 直接失败（图内导航必须靠 04 拓扑）
    ck(not fsm.goto_platform(26, deadline=0.0), "没有拓扑时图内导航失败")

    # ---- Traveler：同图 0 跳视为已到达
    class FakeVision:
        def __init__(self, mid, pg_):
            self.mapid = mid
            self.pg = pg_

    c2 = copy.deepcopy(cfg)
    c2["travel"]["wait_map_sec"] = 0.3
    tr = Traveler(c2, fsm=fsm, vision=FakeVision(104010000, pg), log=None)
    tr.graph = PortalGraph(c2, log=None).build()
    r0 = tr.travel(104010000)
    ck(r0.ok and r0.legs_total == 0, "起点=终点时 0 段即完成", r0.describe())

    # ---- Traveler：按 Up 后地图没变 → 失败并说清原因（不假定换图成功）
    from core.travel import TravelResult
    fake = RoutePlan(src_map=104010000, dst_map=104000400, ok=True,
                     legs=[RouteLeg(104010000, 104000400,
                                    {"name": "fake", "x": 0.0, "y": 100.0,
                                     "to_map": 104000400, "to_name": "east00"},
                                    None)])
    tr.plan = lambda dst: fake
    r1 = tr.travel(104000400)
    ck(not r1.ok, "地图没变时 travel 失败", r1.describe())
    ck("地图没变" in r1.reason, "失败原因点明地图没变", r1.reason)
    ck(r1.legs_done == 0, "失败段不计入已完成")

    # ---- Traveler：缺 fsm/vision 时给出明确原因
    r2 = Traveler(c2, fsm=None, vision=None, log=None).travel(104010000)
    ck(not r2.ok and "fsm" in r2.reason, "缺执行器时失败原因明确", r2.reason)
    ck(isinstance(TravelResult(), TravelResult), "TravelResult 可空构造")

    print("\n=== 04 §7 航点回放 ===")
    c3 = copy.deepcopy(cfg)
    c3["waypoint"]["wait_sec"] = 0.01
    player = WaypointPlayer(c3, log=None)
    drv_w = NoopDriver()
    mt_w = MotionController(drv_w, c3)
    pts = [Waypoint(0.0, 0.0, WALK, 0.0),
           Waypoint(0.0, 0.0, WAIT, 0.5),
           Waypoint(0.0, 0.0, DOWN_JUMP, 1.0),
           Waypoint(0.0, 0.0, END, 1.0)]
    rw = player.play(pts, mt_w, lambda: 0.0, None)
    # END 只是终点标记，不算一个「执行过的动作点」，所以 3/4
    ck(rw.ok and rw.done == 3, "WALK→WAIT→DOWN_JUMP 全走完，END 收尾（3/4）", rw.describe())
    ck(any(e[0] == "down" and e[1] == "down" for e in drv_w.events),
       "DOWN_JUMP 点确实按了 Down", [e for e in drv_w.events if e[1] == "down"])

    # ---- 空航点 / 首点 END / 停止闸门
    ck(not player.play([], mt_w, lambda: 0.0).ok, "空航点列表直接失败")
    r3 = player.play([Waypoint(0.0, 0.0, END, 0.0)], mt_w, lambda: 0.0)
    ck(r3.ok and r3.done == 0, "首点就是 END 视为已完成")
    ev = threading.Event()
    ev.set()
    r4 = player.play(pts, mt_w, lambda: 0.0, stop_ev=ev)
    ck(not r4.ok and "停止" in r4.reason, "停止闸门置位立刻中断", r4.reason)
    ck(not player.play(pts, None, lambda: 0.0).ok, "没有动作执行器时失败")


def replay(path: str, send: bool = False) -> int:
    """04 §7「供快速回放」的入口。默认干跑（不按键），加 --send 才真动。"""
    from core import config
    from core.engine import NoopDriver, VisionEngine
    from core.motion import MotionController
    from core.waypoint import WaypointManager, WaypointPlayer
    from core.window import find_by_keyword

    cfg = config.load()
    try:
        mgr = WaypointManager.load(path, log=print)
    except Exception as e:
        print("读不了 %s：%s" % (path, e))
        return 1
    st = mgr.stats()
    print("[回放] 文件 %s" % path)
    print("[回放] 地图 %s  %d 点  %s  跨度 %.2fs"
          % (st["map_id"], st["count"], st["by_action"], st["span_sec"]))
    if not mgr.points:
        print("[回放] 文件里没有点")
        return 1

    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        return 1

    if send:
        from core.input_driver import InputDriver
        drv = InputDriver(port=(cfg["input"] or {}).get("port", ""),
                          baudrate=(cfg["input"] or {}).get("baudrate", 115200),
                          timeout=(cfg["input"] or {}).get("timeout", 0.5),
                          random_delay_ms=(cfg["input"] or {}).get("random_delay_ms", 8),
                          log=print)
        if not getattr(drv, "ready", False):
            print("Pico 未就绪，--send 无法工作")
            return 1
        print("Pico 就绪：%s（角色会动）" % getattr(drv, "port", "?"))
    else:
        drv = NoopDriver()
        print("干跑：只打印要做什么，一个键都不发（要真按键加 --send）")

    v = VisionEngine(cfg, hw, mgr.map_id, driver=drv, log=print)
    v.need_topo = True
    if not v.build():
        print("视觉组件构建失败")
        return 1
    m = MotionController(drv, cfg, log=print)
    if v.wc is not None and getattr(v.wc, "motion", None) is not None:
        m.dir_hook = v.wc.motion.set_direction
    v.motion = m

    def gx():
        p = v.pos()
        return p[0] if p else None

    def gy():
        p = v.pos()
        return p[1] if p else None

    try:
        if not v.start() or not v.wait_ready():
            print("视觉没就绪（窗口被遮挡 / 人物模板找不到）")
            return 1
        print("[回放] 世界坐标 %s 平台 %s"
              % (("%.0f,%.0f" % (gx(), gy())) if gx() is not None else "None",
                 v.wpos().platform_id if v.wpos() else None))
        res = WaypointPlayer(cfg, log=print).play(
            mgr, m, gx, gy, pg=v.pg, stop_ev=v.stop_ev,
            on_step=lambda i, n, w: print("[回放] %d/%d %s (%.0f,%.0f)"
                                          % (n, len(mgr.points), w.action, w.x, w.y)))
        print("\n%s" % res.describe())
        return 0 if res.ok else 1
    except KeyboardInterrupt:
        print("\n用户中断")
        return 1
    finally:
        m.close()
        v.stop()
        if hasattr(drv, "close") and not isinstance(drv, NoopDriver):
            drv.close()


# ================================================================== 命令行
def show_doors(mapid: int) -> int:
    from core.worldroute import PortalGraph
    pg = PortalGraph(log=print).build()
    ds = pg.exits(mapid)
    print("地图 %d %s：%d 条可见双向门" % (mapid, pg.name_of(mapid), len(ds)))
    for d in ds:
        land, guess = pg.land_portal(d["to_map"], d["to_name"])
        print("  %-8s → %d %-16s 落点 %s%s  门坐标(%d,%d)"
              % (d["name"], d["to_map"], pg.name_of(d["to_map"]),
                 (land or {}).get("name") or "-", "?" if guess else "",
                 d["x"], d["y"]))
    return 0


def show_plan(a: int, b: int) -> int:
    from core.worldroute import PortalGraph
    pg = PortalGraph(log=print).build()
    plan = pg.plan(a, b)
    print(plan.describe())
    for i, lg in enumerate(plan.legs):
        print("  %d) %d %s → %d %s  出门 %s(%d,%d)  落点 %s%s"
              % (i + 1, lg.src_map, pg.name_of(lg.src_map),
                 lg.dst_map, pg.name_of(lg.dst_map),
                 lg.out_portal["name"], lg.out_portal["x"], lg.out_portal["y"],
                 (lg.land_portal or {}).get("name") or "-",
                 "（猜）" if lg.land_guess else ""))
    return 0 if plan.ok else 1


def selftest() -> int:
    ck = Check()
    test_portal_graph(ck)
    test_waypoint(ck)
    test_travel(ck)
    return ck.report()


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if "--doors" in argv:
        k = argv.index("--doors")
        return show_doors(int(argv[k + 1]))
    if "--plan" in argv:
        k = argv.index("--plan")
        return show_plan(int(argv[k + 1]), int(argv[k + 2]))
    if "--replay" in argv:
        k = argv.index("--replay")
        if k + 1 >= len(argv):
            print("用法：--replay data/routes/route_map_104010000.json [--send]")
            return 2
        return replay(argv[k + 1], send=("--send" in argv))
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
