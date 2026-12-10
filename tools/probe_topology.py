# -*- coding: utf-8 -*-
"""L3 拓扑层验证工具（04 §4 动作边 / §5 寻路 / §5.2 巡航）。

三种用法：
  1. 纯合成自测，不依赖地图库、不开游戏：
        python tools/probe_topology.py --selftest
     逐条验「下跳窗口切段 / 阴影遮挡 / 跳跃射程 / 攀爬边 / A* 最优性 / 闭环编排」。
  2. 真实地图统计（动作边分布、孤立平台）：
        python tools/probe_topology.py --map 104010000
  3. 指定两点看路径、或看一条闭环巡航：
        python tools/probe_topology.py --map 104010000 --path 3 7
        python tools/probe_topology.py --map 104010000 --route 1,4,7,2
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence, Tuple


# --------------------------------------------------------------------------- 工具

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


def make_map(footholds: List[dict], ladders: List[dict], mapid: int = 999999):
    """PlatformGraph 只要求 md 有 mapid / footholds / ladders 三个属性。"""
    return SimpleNamespace(mapid=mapid, footholds=footholds, ladders=ladders)


def fh(i: int, x1: float, y1: float, x2: float, y2: float) -> dict:
    return {"id": i, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "prev": 0, "next": 0}


def lad(i: int, x: float, ytop: float, ybot: float, ladder: bool = True) -> dict:
    return {"x": x, "y1": ytop, "y2": ybot, "is_ladder": ladder}


def build(md, cfg: Optional[dict] = None):
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph
    pg = PlatformGraph(md, cfg)
    return pg, TopologyGraph(pg, cfg)


def plat_by_y(pg, y: float):
    return min(pg.platforms, key=lambda p: abs(p.y - y))


def has_action(tg, a_id: int, b_id: int, action: str):
    for e in tg.out.get(a_id, []):
        if e.to_id == b_id and e.action == action:
            return e
    return None


# --------------------------------------------------------------------------- 自测

def selftest() -> int:
    from core.config import load
    cfg = load()
    ck = Check()
    print("=" * 62)
    print(" 04 拓扑层自测（合成地图，不依赖地图库）")
    print("=" * 62)

    # ---------------- 场景 A：三层 + 两把梯子
    print("\n[A] 三层平台 + 两把梯子")
    md = make_map(
        [fh(1, -500, 400, 500, 400),      # 底层
         fh(2, -300, 200, 100, 200),      # 中层
         fh(3, -200, 100, 0, 100)],       # 顶层
        [lad(1, -250, 200, 400),          # 中层→底层
         lad(2, -150, 100, 200)])         # 顶层→中层
    pg, tg = build(md, cfg)
    ck(len(pg.platforms) == 3, "§3.1 聚出 3 个平台", [p.id for p in pg.platforms])
    bottom = plat_by_y(pg, 400)
    mid = plat_by_y(pg, 200)
    top = plat_by_y(pg, 100)

    e_up1 = has_action(tg, mid.id, bottom.id, "CLIMB_DOWN")
    e_up2 = has_action(tg, top.id, mid.id, "CLIMB_DOWN")
    ck(e_up1 is not None and e_up2 is not None,
       "§4.3 梯子底部/顶部都能吸附出 CLIMB_DOWN", (e_up1, e_up2))
    c_up = has_action(tg, bottom.id, mid.id, "CLIMB_UP")
    ck(c_up is not None and c_up.trigger_x is not None,
       "§4.3 CLIMB_UP 带 trigger_x（绳轴）", c_up)
    if c_up and e_up1:
        ck(c_up.cost > e_up1.cost, "§4.3 爬升比下降贵（同一把梯子）",
           (round(c_up.cost, 2), round(e_up1.cost, 2)))

    d = has_action(tg, mid.id, bottom.id, "DOWN_JUMP")   # 下跳只能由上往下
    ck(d is not None, "§4.1 中→底 生成 DOWN_JUMP", d)
    if d and d.trigger_x_range:
        x0, x1 = d.trigger_x_range
        ck(abs(x0 - (-285)) < 1.5 and abs(x1 - 85) < 1.5,
           "§4.1 下跳窗口 = 重叠区各内缩 15px", (x0, x1))
    ck(has_action(tg, bottom.id, mid.id, "DOWN_JUMP") is None,
       "§4.1 下跳不可反向（底→中 没有 DOWN_JUMP）")

    # ---------------- 场景 B：中间挡板 → 窗口被切掉一段而不是整条丢弃
    print("\n[B] 下跳射线遮挡：小挡板只切窗口，不整条丢弃")
    md2 = make_map(
        [fh(1, -500, 400, 500, 400),
         fh(2, -300, 200, 100, 200),
         fh(3, -100, 300, 100, 300)],     # 挡板：压在重叠区右半
        [])
    pg2, tg2 = build(md2, cfg)
    b2 = plat_by_y(pg2, 400)
    m2 = plat_by_y(pg2, 200)
    d2 = has_action(tg2, m2.id, b2.id, "DOWN_JUMP")
    ck(d2 is not None, "§8.3 有挡板时仍保留被切剩的窗口", d2)
    if d2 and d2.trigger_x_range:
        x0, x1 = d2.trigger_x_range
        ck(x1 <= -100 + 1.5, "§8.3 切剩的窗口不含挡板那段（右端 ≤ -100）", (x0, x1))
        ck(x1 - x0 >= 20, "§4.1 切剩窗口长度仍 ≥ overlap_min", x1 - x0)

    # ---------------- 场景 C：挡板盖满整个重叠区 → 不许下跳
    print("\n[C] 挡板盖满重叠区 → 下跳边必须消失")
    md3 = make_map(
        [fh(1, -500, 400, 500, 400),
         fh(2, -300, 200, 100, 200),
         fh(3, -320, 300, 120, 300)],
        [])
    pg3, tg3 = build(md3, cfg)
    b3 = plat_by_y(pg3, 400)
    m3 = plat_by_y(pg3, 200)
    ck(has_action(tg3, m3.id, b3.id, "DOWN_JUMP") is None,
       "§8.3 全遮挡时不下跳（否则中途落在挡板上）")

    # ---------------- 场景 D：跳跃射程与高度门限
    print("\n[D] 跳跃边：射程 / 高差 / 起跳门控")
    md4 = make_map(
        [fh(1, 0, 300, 200, 300),
         fh(2, 300, 250, 500, 250),        # 右侧 gap=100，高 50：可达
         fh(3, 900, 250, 1100, 250)],      # 右侧 gap=700：超射程
        [])
    pg4, tg4 = build(md4, cfg)
    a4 = plat_by_y(pg4, 300)
    near4 = min(pg4.platforms, key=lambda p: abs(p.x_min - 300))
    far4 = min(pg4.platforms, key=lambda p: abs(p.x_min - 900))
    j = has_action(tg4, a4.id, near4.id, "JUMP_RIGHT")
    ck(j is not None, "§4.2 缝隙 100px 生成 JUMP_RIGHT", j)
    if j:
        ck(j.takeoff_x_range is not None
           and abs(j.takeoff_x_range[0] - (a4.x_max - 35)) < 1e-6
           and abs(j.takeoff_x_range[1] - (a4.x_max - 10)) < 1e-6,
           "§4.2 起跳区间锁在右边缘 [x_max-35, x_max-10]",
           (j.takeoff_x_range, a4.x_max))
        ck(j.landing_x is not None and near4.x_min <= j.landing_x <= near4.x_max,
           "§4.2 落点在目标平台范围内", (j.landing_x, near4.x_min, near4.x_max))
    ck(has_action(tg4, a4.id, far4.id, "JUMP_RIGHT") is None,
       "§4.2 缝隙 700px 超出射程不连边")

    # §4.2b 起跳点人工覆盖（配置级逃生门，2026-12-10）
    # 只改 takeoff_x 是无效的 —— combat._run_edge 读的是
    # `_mid(takeoff_x_range) if takeoff_x_range else takeoff_x`，两者必须一起改。
    cfg_ov = dict(cfg or {})
    ae_ov = dict(cfg_ov.get("action_edges") or {})
    ae_ov["takeoff_override"] = {"%d->%d" % (a4.id, near4.id): 100.0,
                                 "999->888": -10.0}
    cfg_ov["action_edges"] = ae_ov
    _pg4b, tg4b = build(md4, cfg_ov)
    jb = has_action(tg4b, a4.id, near4.id, "JUMP_RIGHT")
    ck(jb is not None and abs(jb.takeoff_x - 100.0) < 1e-6
       and jb.takeoff_x_range == (100.0, 100.0),
       "起跳点人工覆盖：takeoff_x 与 takeoff_x_range 一起改（range 优先被读）",
       (None if jb is None else (jb.takeoff_x, jb.takeoff_x_range)))
    ck(tg4b.unmatched_overrides == ["999->888"],
       "覆盖键指向不存在的边 → 记进 unmatched_overrides（不静默失效）",
       tg4b.unmatched_overrides)

    # §4.2c 平跳方向必须朝目标那一侧（2026-12-10）
    # 旧规则 `-overlap_tol(80) <= dx` 允许「落点比起跳点还靠后」的边：遗迹之墓4
    # P5→P6 被建成 JUMP_RIGHT，起跳 -125.5、落点 -163（dx=-37.5），实跑按右跑
    # 一步就跨出 P5 右缘掉下去 —— 用户看到的「总是从 P5 右侧走下去」。
    md_dx = make_map(
        [fh(1, 0, 300, 300, 300),          # 宽板 x[0,300]
         fh(2, 220, 240, 240, 240)],       # 窄板 x[220,240]，在宽板中段上方 60px
        [])
    _pgdx, tgdx = build(md_dx, cfg)
    adx = plat_by_y(_pgdx, 300)
    bdx = plat_by_y(_pgdx, 240)
    ck(has_action(tgdx, adx.id, bdx.id, "JUMP_RIGHT") is None,
       "落点在起跳点左侧 → 不建 JUMP_RIGHT（dx<0 是反方向，跑过去必掉）",
       has_action(tgdx, adx.id, bdx.id, "JUMP_RIGHT"))
    ck(has_action(tgdx, adx.id, bdx.id, "JUMP_LEFT") is None,
       "落点在起跳点右侧 → 不建 JUMP_LEFT（同一对的反向同理）",
       has_action(tgdx, adx.id, bdx.id, "JUMP_LEFT"))

    # §4.2d 人工禁边（配置级逃生门，2026-12-10）
    cfg_be = dict(cfg or {})
    ae_be = dict(cfg_be.get("action_edges") or {})
    ae_be["bad_edges"] = [[a4.id, near4.id], [999, 888]]
    cfg_be["action_edges"] = ae_be
    _pgbe, tgbe = build(md4, cfg_be)
    ck(has_action(tgbe, a4.id, near4.id, "JUMP_RIGHT") is None,
       "人工禁边：指定平台对的动作边被剔除",
       [(e.action, e.to_id) for e in tgbe.out.get(a4.id, [])])
    ck(tgbe.unmatched_bad_edges == [(999, 888)],
       "禁边编号写错 → 记进 unmatched_bad_edges（不静默无事发生）",
       tgbe.unmatched_bad_edges)
    ck(not any(e.from_id == a4.id and e.to_id == near4.id
               for e in tgbe.out.get(a4.id, [])),
       "禁边后 out 索引同步刷新（不留悬空边）",
       [(e.from_id, e.to_id) for e in tgbe.edges
        if (e.from_id, e.to_id) == (a4.id, near4.id)])

    md5 = make_map(
        [fh(1, 0, 300, 200, 300),
         fh(2, 300, 60, 500, 60)],         # 高 240px，超过 rise_max 115
        [])
    pg5, tg5 = build(md5, cfg)
    a5 = plat_by_y(pg5, 300)
    b5 = plat_by_y(pg5, 60)
    ck(has_action(tg5, a5.id, b5.id, "JUMP_RIGHT") is None,
       "§4.2 上跳 240px 超 rise_max 不连边")

    # ---------------- 场景 E：A*
    print("\n[E] §5.1 A* 寻路")
    p = tg.find_path(bottom.id, top.id)
    ck(p is not None, "底→顶 可达", tg.describe_path(p))
    if p:
        acts = [e.action for e in p]
        ck(any(a.startswith("CLIMB") for a in acts),
           "底→顶 必须经过攀爬（不能凭空向上）", acts)
        h0 = tg.heuristic(bottom.id, top.id)
        ck(h0 <= sum(e.cost for e in p) + 1e-6,
           "A* 启发式不高估（h ≤ 实际代价）", (round(h0, 3), round(sum(e.cost for e in p), 3)))
    ck(tg.find_path(bottom.id, bottom.id) == [], "起点=终点返回空路径")
    ck(tg.find_path(999999, top.id) is None, "不存在的平台返回 None")

    # 不可达：另放一个孤岛平台
    md6 = make_map([fh(1, 0, 300, 200, 300), fh(2, 5000, 3000, 5200, 3000)], [])
    pg6, tg6 = build(md6, cfg)
    i1 = plat_by_y(pg6, 300)
    i2 = plat_by_y(pg6, 3000)
    ck(tg6.find_path(i1.id, i2.id) is None, "孤岛平台不可达返回 None")

    # ---------------- 场景 F：§5.2 闭环巡航
    print("\n[F] §5.2 闭环巡航编排")
    r = tg.build_patrol_route([bottom.id, mid.id, top.id])
    ck(r is not None and r.ok, "三平台闭环编排成功",
       None if r is None else [(a, [e.action for e in leg]) for a, leg in zip(r.stops, r.legs)])
    if r:
        ck(len(r.legs) == 3, "分段数 = 勾选平台数（含收尾回起点）", len(r.legs))
        ck(r.total_cost > 0, "总代价 > 0", round(r.total_cost, 2))
        last = r.edges[-1]
        ck(last.to_id == bottom.id, "最后一段回到起点", last.to_id)
    ck(tg.build_patrol_route([bottom.id]) is None, "只勾一个平台不编排闭环")

    # ---------------- 场景 G：JUMP_UP（04 §4.2 之外的补充边）
    print("\n[G] JUMP_UP 原地跳上头顶平台")
    # 落差 70px：实测最大跳高 76~78（内存真值 9 次），原用例写 100px ——
    # 那是按文档的 rise_max=115 假设出来的，真机跳不上去，config.json 已把
    # rise_max 覆盖成 76，100px 的用例必须跟着改，否则测的是不存在的边。
    md7 = make_map([fh(1, -500, 400, 500, 400),
                    fh(2, -300, 330, 100, 330)], [])
    pg7, tg7 = build(md7, cfg)
    g_bot = plat_by_y(pg7, 400)
    g_top = plat_by_y(pg7, 330)
    ju = has_action(tg7, g_bot.id, g_top.id, "JUMP_UP")
    ck(ju is not None, "头顶完全重叠的平台生成 JUMP_UP", ju)
    if ju:
        ck(ju.takeoff_x is not None and g_top.x_min <= ju.takeoff_x <= g_top.x_max,
           "起跳点落在目标平台横向范围内", (ju.takeoff_x, g_top.x_min, g_top.x_max))
        ck(ju.cost > 1.2, "原地跳比跑跳贵（%0.2fs > 1.2s）" % ju.cost, round(ju.cost, 2))
    ck(has_action(tg7, g_top.id, g_bot.id, "JUMP_UP") is None,
       "JUMP_UP 不反向（顶→底 没有这条边）")

    md8 = make_map([fh(1, -500, 400, 500, 400),
                    fh(2, -300, 160, 100, 160)], [])     # 高差 240px
    pg8, tg8 = build(md8, cfg)
    ck(has_action(tg8, plat_by_y(pg8, 400).id, plat_by_y(pg8, 160).id, "JUMP_UP") is None,
       "高差 240px 超 rise_max，不生成 JUMP_UP")

    md9 = make_map([fh(1, -500, 400, 500, 400),
                    fh(2, -200, 320, 50, 320),
                    fh(3, -300, 250, 100, 250)], [])
    pg9, tg9 = build(md9, cfg)
    ck(has_action(tg9, plat_by_y(pg9, 400).id, plat_by_y(pg9, 250).id, "JUMP_UP") is None,
       "半空夹着挡板时不生成 JUMP_UP（跳上去会撞）")

    md10 = make_map([fh(1, 0, 400, 200, 400),
                     fh(2, 400, 340, 600, 340)], [])
    pg10, tg10 = build(md10, cfg)
    ck(has_action(tg10, plat_by_y(pg10, 400).id, plat_by_y(pg10, 340).id, "JUMP_UP") is None,
       "横向不重叠时走平跳，不生成 JUMP_UP")

    # ---------------- 场景 H：失败边惩罚逼 A* 绕路
    print("\n[H] 05 §6.2 边惩罚逼 A* 绕路")
    md12 = make_map(
        [fh(1, -500, 400, 500, 400),
         fh(2, -300, 300, 100, 300),
         fh(3, 200, 300, 400, 300),
         fh(4, -300, 200, 400, 200)],
        [lad(1, -250, 300, 400), lad(2, 300, 300, 400),
         lad(3, -250, 200, 300), lad(4, 300, 200, 300)])
    pg12, tg12 = build(md12, cfg)
    a12 = plat_by_y(pg12, 400)
    c12 = plat_by_y(pg12, 200)
    p12 = tg12.find_path(a12.id, c12.id)
    ck(p12 is not None and len(p12) == 2, "底→顶 有两条并列路线（各 2 段）",
       None if p12 is None else tg12.describe_path(p12))
    if p12:
        first = p12[0].to_id
        p12b = tg12.find_path(
            a12.id, c12.id,
            extra_cost=lambda e: 50.0 if (e.from_id == a12.id and e.to_id == first) else 0.0)
        ck(p12b is not None and p12b[0].to_id != first,
           "给首选边加 50s 惩罚后改走另一条路",
           (first, None if p12b is None else p12b[0].to_id))

    return ck.report()


# --------------------------------------------------------------------------- 真实地图

def load_map(mapid: int, cfg: dict):
    from core.mapdata import load as load_md
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph
    md = load_md(mapid)
    if md is None:
        print("地图 %d 不存在或无数据" % mapid)
        return None, None, None
    pg = PlatformGraph.of(md, cfg)
    tg = TopologyGraph.of(pg, cfg)
    return md, pg, tg


def show_map(mapid: int, cfg: dict, path: Optional[Sequence[int]] = None,
             route: Optional[Sequence[int]] = None) -> None:
    md, pg, tg = load_map(mapid, cfg)
    if md is None:
        return
    st = tg.stats()
    print("地图 %s  %s" % (mapid, getattr(md, "name", "")))
    print("平台 %d  梯绳 %d  动作边 %d" % (st["platforms"], st["ladders"], st["edges"]))
    for k in ("DOWN_JUMP", "JUMP_LEFT", "JUMP_RIGHT", "CLIMB_UP", "CLIMB_DOWN"):
        print("  %-10s %d" % (k, st["by_action"].get(k, 0)))
    iso = st["no_outgoing"]
    print("无出边平台 %d 个%s" % (len(iso), ("：%s" % iso[:12]) if iso else ""))

    print("\n平台清单（按层，最上层在前）：")
    for p in sorted(pg.platforms, key=lambda q: q.y):
        print("  P%-3d x[%7.0f,%7.0f] y=%-6.0f 跨距%-5.0f 层%d 出边%d" % (
            p.id, p.x_min, p.x_max, p.y, p.length, p.layer, len(tg.out.get(p.id, []))))

    if path and len(path) == 2:
        es = tg.find_path(int(path[0]), int(path[1]))
        print("\nP%s → P%s：%s" % (path[0], path[1], tg.describe_path(es)))
        if es:
            print("总代价 %.2fs" % sum(e.cost for e in es))
    if route:
        r = tg.build_patrol_route([int(v) for v in route])
        if r is None:
            print("\n巡航路线编排失败：存在不可达的相邻平台")
        else:
            print("\n闭环巡航：%s" % " → ".join(str(s) for s in r.stops + [r.stops[0]]))
            for a, leg in zip(r.stops, r.legs):
                b = leg[-1].to_id if leg else a
                print("  P%d → P%d：%s" % (a, b, tg.describe_path(leg)))
            print("总代价 %.1fs" % r.total_cost)


def list_maps(cfg: dict) -> None:
    from core.mapdata import available_ids
    ids = available_ids()
    print("地图库共 %d 张；前 40 张：" % len(ids))
    for i in ids[:40]:
        print(" ", i)


# --------------------------------------------------------------------------- 入口

def opt(argv: List[str], name: str, default: str = "") -> str:
    if name in argv:
        k = argv.index(name)
        if k + 1 < len(argv):
            return argv[k + 1]
    return default


def opt_nums(argv: List[str], name: str) -> Optional[List[int]]:
    """取 --path/--route 后面的所有数字，支持 "88 99" 和 "88,99" 两种写法。"""
    if name not in argv:
        return None
    k = argv.index(name)
    out: List[int] = []
    for v in argv[k + 1:]:
        if v.startswith("--"):
            break
        for piece in v.replace(",", " ").split():
            try:
                out.append(int(piece))
            except ValueError:
                pass
    return out or None


def main() -> int:
    from core.config import load
    cfg = load()
    argv = sys.argv[1:]
    if not argv or "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    if "--selftest" in argv:
        return selftest()
    if "--list" in argv:
        list_maps(cfg)
        return 0
    mid = int(opt(argv, "--map", "0") or 0)
    if not mid:
        print("需要 --map <mapid>，或用 --list 看有哪些图")
        return 2
    show_map(mid, cfg, opt_nums(argv, "--path"), opt_nums(argv, "--route"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
