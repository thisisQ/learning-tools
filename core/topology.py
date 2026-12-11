# -*- coding: utf-8 -*-
"""L3 拓扑图：动作边推导（04 §4）+ 平台级 A*（§5.1）+ 闭环巡航编排（§5.2）。

与 platformgraph.py 的分工
    platformgraph  → 「由 foothold 聚出平台 / 梯绳」+「世界坐标吸附」（04 §3.1 + 01 §6）
    topology       → 「平台之间怎么走过去」（04 §4 + §5）
所以这一层是纯离线几何：只要有 MapData，不抓屏、不开游戏也能跑，可以完整单测。

实现口径与文档的差异（都是被数据逼出来的，写在这里免得以后当 bug 改回去）
1. **A* 启发式用 `pathfind.heuristic_speed`（默认 400px/s）而不是文档的 125px/s**。
   h 必须不高估真实代价才保证最优。下跳边 cost = 1.0 + ΔY/400，也就是垂直方向
   实际有 400px/s 的等效速度；按 125 算 h 会比真实代价还大（ΔY=300 时 h=2.4s，
   真实 1.75s），A* 会退化成贪心，选到次优路径。400 是「任何动作都不会比它快」的
   保守上界，h 恒为低估。想彻底关掉启发式把它设成 0 即可（图只有百来个节点，
   纯 Dijkstra 也是亚毫秒）。
2. **下跳边做「射线切段」而不是整条丢弃**。文档要求射线遮挡时必须截断，但直接丢
   会把「大平台下方被小柱子挡住一半」的可用窗口白白浪费。这里把重叠区间按遮挡
   平台切成若干段，取最长的一段，长度仍须 ≥ overlap_min。
3. **跳跃边落点取目标平台靠近源平台的一侧**（内缩 20px），不是取平台中心 ——
   落点越靠边，跳跃距离越短、越不容易撞到目标平台上方的东西。
4. **攀爬边的 `bottom_tol` 取 80 而不是文档的 35**。实测三叉路（104010000）44 把梯绳，
   绳底端 y2 距下方平台面 39~95px —— 游戏里绳下端本来就悬空一截，玩家是「爬到绳底
   再落下」而不是「站着就能抓」。按 35 判只有 6 把绳能连边，整张图的竖向通行基本瘫掉；
   放到 80 后 38/44 可用，剩 6 把是真的顶或底没有平台（悬空装饰绳），不是漏判。
   注意 `_plat_near` 取偏差绝对值最小的平台，所以放宽只影响「原本吸不到」的那批，
   不会把已经正确吸附的绳改到别的层去。
"""
from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .platformgraph import LadderRopeNode, PlatformGraph, PlatformNode

# 同层判定：|Δy| 小于它说明两个平台其实是一条（聚类没并上，跳过去没意义）
_FLAT_EPS = 8.0

# 平跳的方向容差：dx 是「落点 - 起跳点」的带符号横向距离，跑到目标那一侧
# 必须是正的。原来用 overlap_tol(80) 当负向容差，于是「目标在反方向」的边也能
# 建出来：遗迹之墓4 P5→P6 标成 JUMP_RIGHT，起跳 -125.5、落点 -163（dx=-37.5），
# 执行时向右跳一步就跨出 P5 右缘掉下去 —— 用户 2026-12-10 实跑「总是从 P5 右侧
# 走下去」的另一半原因。留 -5 只是吃掉「落点几乎正对起跳点」的浮点边界。
_DX_BACK = -5.0


# --------------------------------------------------------------------------- §2.3
@dataclass
class PlatformEdge:
    """04 §2.3 动作转移边。"""
    from_id: int
    to_id: int
    action: str                       # DOWN_JUMP / JUMP_LEFT / JUMP_RIGHT / CLIMB_UP / CLIMB_DOWN
    cost: float                       # 转移代价，单位秒
    trigger_x: Optional[float] = None                # 动作触发基准 X（绳轴）
    trigger_x_range: Optional[Tuple[float, float]] = None   # 可触发区间
    landing_x: Optional[float] = None                # 预估落点 X
    target_y: Optional[float] = None                 # 动作完成后的目标 Y（平台面）
    ladder_id: Optional[int] = None
    is_rope: bool = False
    # 梯底到源平台面的悬空高度（正数 = 梯子悬在台面上方，得跳起来抓）。
    # 抓梯的横扫起跳距按它推（lead ≈ hang*0.44 + 12），2026-12-10 加的。
    ladder_hang: float = 0.0
    description: str = ""
    takeoff_x: Optional[float] = None
    takeoff_x_range: Optional[Tuple[float, float]] = None
    landing_x_range: Optional[Tuple[float, float]] = None

    def __repr__(self) -> str:
        return "<E P%d→P%d %s %.2fs>" % (self.from_id, self.to_id, self.action, self.cost)


@dataclass
class RouteResult:
    """§5.2 闭环巡航：整条边链 + 分段（每段对应一次用户勾选之间的移动）。"""
    stops: List[int]
    edges: List[PlatformEdge]
    legs: List[List[PlatformEdge]] = field(default_factory=list)

    @property
    def total_cost(self) -> float:
        return sum(e.cost for e in self.edges)

    @property
    def ok(self) -> bool:
        return bool(self.edges) and all(self.legs)


# --------------------------------------------------------------------------- 图
class TopologyGraph:
    """平台级有向图。按 mapid 缓存，和 PlatformGraph 生命周期一致。"""

    _CACHE: Dict[int, "TopologyGraph"] = {}
    _CACHE_MAX = 6

    def __init__(self, pg: PlatformGraph, cfg: Optional[dict] = None) -> None:
        c = (cfg or {}) if isinstance(cfg, dict) else {}
        ae = dict(c.get("action_edges") or {})
        self.c_down = {"overlap_trim": 15, "overlap_min": 20, "dy": [50, 600],
                       "cost_base": 1.0, "cost_dy": 400.0}
        self.c_down.update(ae.get("down") or {})
        self.c_jump = {"run_max": 280, "rise_max": 115, "fall_max": 400,
                       "takeoff_right": [35, 10], "takeoff_left": [10, 35],
                       "land_inset": 20, "overlap_tol": 80,
                       "cost_base": 1.2, "cost_dist": 0.8, "cost_rise": 0.3}
        self.c_jump.update(ae.get("jump") or {})
        self.c_climb = {"bottom_tol": 80, "top_tol": [-20, 40],
                        "up_base": 2.0, "up_len": 80.0,
                        "down_base": 1.5, "down_len": 100.0}
        self.c_climb.update(ae.get("climb") or {})
        # 梯子抓取轴偏移：键 "mapid:ladder_id" → 像素（负 = 轴心在 WZ x 左边）。
        # 见 config.py 同名键的说明：宽梯子的 WZ x 可能落在右立柱，轴心得补半个梯宽。
        # 逐根标定，没标到的按 0 处理 —— 不许拿一个全局常数糊所有梯子
        # （104040000 x=1280 那根垂直抓 差 0~1px 就中，说明不是所有梯子都偏）。
        self.ladder_dx: Dict[str, float] = {}
        for k, v in (self.c_climb.get("ladder_dx") or {}).items():
            try:
                self.ladder_dx[str(k)] = float(v)
            except (TypeError, ValueError):
                continue
        self.ladder_dx_used: List[str] = []
        self.c_up = {"enable": True, "overlap_min": 30,
                     "cost_base": 1.4, "cost_rise": 0.4}
        self.c_up.update(ae.get("jump_up") or {})

        pf = dict(c.get("pathfind") or {})
        self.walk_speed = float(pf.get("walk_speed", 70.0))
        hs = float(pf.get("heuristic_speed", 400.0))
        self.heuristic_speed = hs if hs > 1e-6 else 0.0   # 0 = 关掉启发式，退化成 Dijkstra

        # 起跳点人工覆盖（配置级逃生门，默认空）：键 "from->to"，值 = 起跳 x。
        # 只改 takeoff_x 是无效的 —— combat._run_edge 优先读 takeoff_x_range
        # （`_mid(range) if range else takeoff_x`），所以两者必须一起改。
        self.takeoff_override: Dict[str, float] = {}
        for k, v in (ae.get("takeoff_override") or {}).items():
            try:
                self.takeoff_override[str(k)] = float(v)
            except (TypeError, ValueError):
                continue
        self.unmatched_overrides: List[str] = []

        # 人工禁边（配置级逃生门，默认空）：[[from_id, to_id], ...]，建图后剔除。
        # 用于「几何上确实建出来了、但物理上过不去」的边 —— 例如遗迹之墓4
        # P5→P27（+64px）横向只有 48.5px 的滞空余量，落点差 5px 必空。
        # 不写死特判：编号进入 config.json，换图/换规则后还能核对是不是写错了。
        self.bad_edges: List[Tuple[int, int]] = []
        for pair in (ae.get("bad_edges") or []):
            try:
                self.bad_edges.append((int(pair[0]), int(pair[1])))
            except (TypeError, ValueError, IndexError):
                continue
        self.unmatched_bad_edges: List[Tuple[int, int]] = []

        self.pg = pg
        self.edges: List[PlatformEdge] = []
        self.out: Dict[int, List[PlatformEdge]] = defaultdict(list)
        # 穿绳下滑代价（平台 id → 秒），build() 里重算；先给空表，
        # 免得将来有人直接调 _build_down 撞 AttributeError
        self._rope_down_cost: Dict[int, float] = {}
        self._by_id: Dict[int, PlatformNode] = {p.id: p for p in pg.platforms}
        self.build()
        self._apply_takeoff_override()
        self._apply_bad_edges()

    @classmethod
    def of(cls, pg: PlatformGraph, cfg: Optional[dict] = None) -> "TopologyGraph":
        key = getattr(getattr(pg, "md", None), "mapid", 0)
        hit = cls._CACHE.get(key)
        if hit is not None and hit.pg is pg:
            return hit
        g = cls(pg, cfg)
        cls._CACHE[key] = g
        if len(cls._CACHE) > cls._CACHE_MAX:
            cls._CACHE.pop(next(iter(cls._CACHE)))
        return g

    @classmethod
    def clear_cache(cls) -> None:
        cls._CACHE.clear()

    # ---------------------------------------------------------------- 构建
    def build(self) -> None:
        self.edges = []
        self.out = defaultdict(list)
        ps = self.pg.platforms
        # 穿绳代价表要在 _build_down 之前算好（它给 DOWN_JUMP 抬 cost 用）。
        self._rope_down_cost = self._through_rope_cost()
        self._build_down(ps)
        self._build_jump(ps)
        self._build_jump_up(ps)
        self._build_climb()
        # 同一 (源, 目标, 动作) 只留一条，代价最低的
        uniq: Dict[Tuple[int, int, str], PlatformEdge] = {}
        for e in self.edges:
            k = (e.from_id, e.to_id, e.action)
            old = uniq.get(k)
            if old is None or e.cost < old.cost:
                uniq[k] = e
        self.edges = list(uniq.values())
        self._reindex()

    def _reindex(self) -> None:
        """按 edges 重建 out 索引（出边按 cost 升序）。"""
        self.out = defaultdict(list)
        for e in self.edges:
            self.out[e.from_id].append(e)
        for lst in self.out.values():
            lst.sort(key=lambda x: x.cost)

    def _add(self, e: PlatformEdge) -> None:
        if e.from_id == e.to_id:
            return
        self.edges.append(e)

    def _apply_takeoff_override(self) -> None:
        """按配置改写指定边的起跳点（takeoff_x 与 takeoff_x_range 一起改）。

        为什么需要这个逃生门：起跳点由 `a.x_max - 22.5` 这种**纯几何**规则算出，
        对「目标比源平台高、落点又窄」的情形会算得偏右 —— 起跳点越靠目标，
        落到目标高度时横向已经飞过目标右缘。实测（遗迹之墓4 P4→P5，+72px）：
        几何起跳点 -212.5 被 safe_margin 夹到 -215，落到 P5 高度时 x≈-166，
        落地后方向键还在按，108px 内滑过 P5 右缘 -103 掉回 P1，历史 1 成 32 败；
        人工挪到 -265 后实测落 P5 -210.7、脚底 -4.0、pid=5，稳站 0.56s。

        不改进建边算法而是做逐边覆盖，是因为这条几何规则对大部分边是好的
        （宽平台上早就验证过），一处失败就改规则会连带改坏全库 332 张图的路径。
        命中不了的键记进 `unmatched_overrides`，方便探针核对是不是写错了编号。
        """
        if not self.takeoff_override:
            return
        for k, vx in self.takeoff_override.items():
            try:
                a_s, b_s = k.split("->")
                a_id, b_id = int(a_s.strip()), int(b_s.strip())
            except ValueError:
                self.unmatched_overrides.append(k)
                continue
            hits = [e for e in self.out.get(a_id, [])
                    if e.to_id == b_id and e.action in ("JUMP_LEFT", "JUMP_RIGHT")]
            if not hits:
                self.unmatched_overrides.append(k)
                continue
            for e in hits:
                old = e.takeoff_x
                e.takeoff_x = vx
                e.takeoff_x_range = (vx, vx)
                e.description += "（起跳点人工覆盖 %+.0f→%+.0f）" % (
                    float(old) if old is not None else 0.0, vx)

    def _apply_bad_edges(self) -> None:
        """按配置剔除指定边（配置级逃生门，默认空）。

        `action_edges.bad_edges = [[5, 27]]` 表示建图后删掉 P5→P27 的所有动作边
        （同编号不同动作一起删，因为几何不过去是平台对的问题，不是动作选错）。
        命中不了的编号记进 `unmatched_bad_edges`，避免编号写错后静默无事发生。
        """
        if not self.bad_edges:
            return
        dead = set(self.bad_edges)
        present = {(e.from_id, e.to_id) for e in self.edges}
        for k in self.bad_edges:
            if k not in present:
                self.unmatched_bad_edges.append(k)
        self.edges = [e for e in self.edges
                      if (e.from_id, e.to_id) not in dead]
        self._reindex()

    # ---------------------------------------------------------------- §4.1 下跳
    def _through_rope_cost(self) -> Dict[int, float]:
        """平台上「穿下去」的绳，滑到底的真实代价（同一平台多根取最快那根）。

        执行层遇到 DOWN_JUMP 会**无条件改走滑绳**：`combat.py` 的 `_rope_under`
        只看源平台 `e.from_id` 与当前 x，判据是「绳顶与台面 |Δy| <= 40 且绳 x 落在
        台面 ±20px」，不看目标 `to_id`。而建图这边 DOWN_JUMP 只按
        `cost_base + Δy/cost_dy`（默认 1.0 + Δy/400）计价 —— A* 于是把「先跑到
        台子中间下跳、结果又滑绳下去」当成便宜路，实跑白跑一趟（三图实测命中
        14/35、10/29、16/36 条下跳边）。

        所以把这块台子「实际滑下去要多久」提前算出来，供 `_build_down` 抬 cost。
        代价公式与 CLIMB_DOWN 边严格一致（down_base + 绳长/down_len），判据与
        `_rope_under` 严格一致 —— 规划和执行必须是同一个口径。

        **只抬 cost，不删边**：绳够不着的目标平台仍然能下跳过去，只是不再冒充
        便宜路。绳底所在平台未必就是这条下跳边的目标，故这是个**下界**而不是
        精确值 —— 宁可低估一点也不误删可达性。
        """
        c = self.c_climb
        base = float(c["down_base"])
        per = max(1.0, float(c["down_len"]))
        out: Dict[int, float] = {}
        for lad in self.pg.ladders:
            length = max(1.0, float(lad.y2 - lad.y1))
            cost = base + length / per
            for p in self.pg.platforms:
                if abs(float(lad.y1) - float(p.y)) > 40.0:
                    continue
                if not (float(p.x_min) - 20.0 <= float(lad.x)
                        <= float(p.x_max) + 20.0):
                    continue
                if cost < out.get(p.id, 1e18):
                    out[p.id] = cost
        return out

    def _build_down(self, ps: Sequence[PlatformNode]) -> None:
        c = self.c_down
        dy_min, dy_max = float(c["dy"][0]), float(c["dy"][1])
        trim = float(c["overlap_trim"])
        omin = float(c["overlap_min"])
        for a in ps:
            for b in ps:
                if a.id == b.id:
                    continue
                dy = b.y - a.y
                if dy < dy_min or dy > dy_max:
                    continue
                xs = max(a.x_min, b.x_min) + trim
                xe = min(a.x_max, b.x_max) - trim
                if xe - xs < omin:
                    continue
                span = self._clear_span(a, b, xs, xe)
                if span is None or span[1] - span[0] < omin:
                    continue
                x0, x1 = span
                cost = float(c["cost_base"]) + dy / float(c["cost_dy"])
                # 台面上有穿绳 → 执行必然改走滑绳（combat._run_edge），
                # 代价按滑绳算，别让 A* 把这条当成便宜路。
                cost = max(cost, self._rope_down_cost.get(a.id, 0.0))
                self._add(PlatformEdge(
                    from_id=a.id, to_id=b.id, action="DOWN_JUMP", cost=cost,
                    trigger_x_range=(x0, x1), landing_x=(x0 + x1) * 0.5,
                    target_y=b.y,
                    description="从 x%.0f~%.0f 下跳到 P%d（ΔY=%.0f）" % (x0, x1, b.id, dy)))

    def _clear_span(self, a: PlatformNode, b: PlatformNode,
                    xs: float, xe: float) -> Optional[Tuple[float, float]]:
        """把 [xs,xe] 里被「中间平台」挡住的部分切掉，返回剩下的最长一段。"""
        spans: List[Tuple[float, float]] = [(xs, xe)]
        for p in self.pg.platforms:
            if p.id in (a.id, b.id):
                continue
            if not (a.y + _FLAT_EPS < p.y < b.y - _FLAT_EPS):
                continue
            px0, px1 = p.x_min, p.x_max
            if px1 <= xs or px0 >= xe:
                continue
            nxt: List[Tuple[float, float]] = []
            for s, e in spans:
                if px1 <= s or px0 >= e:
                    nxt.append((s, e))
                    continue
                if s < px0:
                    nxt.append((s, min(e, px0)))
                if e > px1:
                    nxt.append((max(s, px1), e))
            spans = nxt
            if not spans:
                return None
        if not spans:
            return None
        return max(spans, key=lambda t: t[1] - t[0])

    # ---------------------------------------------------------------- §4.2 跳跃
    def _build_jump(self, ps: Sequence[PlatformNode]) -> None:
        c = self.c_jump
        run = float(c["run_max"])
        rise = float(c["rise_max"])
        fall = float(c["fall_max"])
        inset = float(c["land_inset"])
        tol = float(c["overlap_tol"])
        g_r = (float(c["takeoff_right"][0]), float(c["takeoff_right"][1]))   # (35,10)
        g_l = (float(c["takeoff_left"][0]), float(c["takeoff_left"][1]))     # (10,35)

        for a in ps:
            for b in ps:
                if a.id == b.id:
                    continue
                dy = b.y - a.y                    # 正 = 目标更低
                if dy < -rise or dy > fall:
                    continue
                if abs(dy) < _FLAT_EPS:
                    continue                      # 同层，已经是一条了
                # --- 目标在右侧：起跳区间锁在 a 的右边缘
                if b.x_min - a.x_max < run + tol:
                    takeoff_r = a.x_max - (g_r[0] + g_r[1]) * 0.5
                    land = max(b.x_min + inset, b.x_min + 5.0)
                    land = min(land, b.x_max - 5.0)
                    dx = land - takeoff_r
                    if _DX_BACK <= dx <= run and land >= a.x_max - tol:
                        cost = (float(c["cost_base"])
                                + max(0.0, dx) / run * float(c["cost_dist"])
                                + max(0.0, -dy) / rise * float(c["cost_rise"]))
                        self._add(PlatformEdge(
                            from_id=a.id, to_id=b.id, action="JUMP_RIGHT", cost=cost,
                            takeoff_x=takeoff_r,
                            takeoff_x_range=(a.x_max - g_r[0], a.x_max - g_r[1]),
                            landing_x=land, landing_x_range=(b.x_min + 5.0, b.x_max - 5.0),
                            target_y=b.y,
                            description="向右跳 %.0fpx 落到 P%d（左右跳，ΔY=%.0f）" % (dx, b.id, dy)))
                # --- 目标在左侧：起跳区间锁在 a 的左边缘
                if a.x_min - b.x_max < run + tol:
                    takeoff_l = a.x_min + (g_l[0] + g_l[1]) * 0.5
                    land = min(b.x_max - inset, b.x_max - 5.0)
                    land = max(land, b.x_min + 5.0)
                    dx = takeoff_l - land
                    if _DX_BACK <= dx <= run and land <= a.x_min + tol:
                        cost = (float(c["cost_base"])
                                + max(0.0, dx) / run * float(c["cost_dist"])
                                + max(0.0, -dy) / rise * float(c["cost_rise"]))
                        self._add(PlatformEdge(
                            from_id=a.id, to_id=b.id, action="JUMP_LEFT", cost=cost,
                            takeoff_x=takeoff_l,
                            takeoff_x_range=(a.x_min + g_l[0], a.x_min + g_l[1]),
                            landing_x=land, landing_x_range=(b.x_min + 5.0, b.x_max - 5.0),
                            target_y=b.y,
                            description="向左跳 %.0fpx 落到 P%d（左右跳，ΔY=%.0f）" % (dx, b.id, dy)))

    # ---------------------------------------------------------------- §4.2 补：原地跳上台
    def _build_jump_up(self, ps: Sequence[PlatformNode]) -> None:
        """**文档外补充边**：目标平台就在源平台正上方、横向重叠时，原地跳上去。

        04 §4.2 的左右平跳把起跳点锁死在平台边缘，所以「就在头顶、但边缘门外没有
        接应」的小平台永远没有入边（三叉路 P97 就是），整块上去不了。这条边补它。
        与平跳的区分：必须横向重叠 ≥ overlap_min，且起跳点正上方没有第三个平台挡路。
        """
        c = self.c_up
        if not c.get("enable", True):
            return
        rise = float(self.c_jump["rise_max"])
        ov_min = float(c["overlap_min"])
        for a in ps:
            for b in ps:
                if a.id == b.id:
                    continue
                dy = b.y - a.y
                if dy >= -_FLAT_EPS or dy < -rise:
                    continue                       # b 必须更高，且在跳跃高度内
                ov = min(a.x_max, b.x_max) - max(a.x_min, b.x_min)
                if ov < ov_min:
                    continue                       # 横向不重叠 → 不是头顶平台，走平跳
                land = 0.5 * (max(a.x_min, b.x_min) + min(a.x_max, b.x_max))
                land = min(max(land, b.x_min + 5.0), b.x_max - 5.0)
                if self._blocked_between(land, b.y, a.y):
                    continue                       # 半空有挡板，跳上去会撞
                cost = (float(c["cost_base"])
                        + max(0.0, -dy) / max(1.0, rise) * float(c["cost_rise"]))
                self._add(PlatformEdge(
                    from_id=a.id, to_id=b.id, action="JUMP_UP", cost=cost,
                    takeoff_x=land, takeoff_x_range=(land, land),
                    landing_x=land, landing_x_range=(b.x_min + 5.0, b.x_max - 5.0),
                    target_y=b.y,
                    description="原地跳上 %.0fpx 到 P%d（头顶平台，重叠 %.0fpx）"
                                % (-dy, b.id, ov)))

    def _blocked_between(self, x: float, y_a: float, y_b: float) -> bool:
        """x 处、两平台面之间是否夹着别的平台（跳上去会撞在半空）。"""
        lo, hi = min(y_a, y_b), max(y_a, y_b)
        for p in self.pg.platforms:
            if not p.covers(x):
                continue
            sy = p.surface_y_at(x)
            if lo + 6.0 < sy < hi - 6.0:
                return True
        return False

    # ---------------------------------------------------------------- §4.3 攀爬
    def _build_climb(self) -> None:
        c = self.c_climb
        btol = float(c["bottom_tol"])
        tlo, thi = float(c["top_tol"][0]), float(c["top_tol"][1])
        for lad in self.pg.ladders:
            bot = self._plat_near(lad.x, lad.y2, -btol, btol)
            top = self._plat_near(lad.x, lad.y1, tlo, thi)
            if bot is None or top is None or bot[0].id == top[0].id:
                continue
            length = max(1.0, float(lad.y2 - lad.y1))
            kind = "梯子" if lad.is_ladder else "绳索"
            up_cost = float(c["up_base"]) + length / float(c["up_len"])
            dn_cost = float(c["down_base"]) + length / float(c["down_len"])
            # 抓取轴修正（默认 0）：按 "mapid:ladder_id" 查，命中才偏。
            # trigger_x/landing_x 用修正后的轴，建边的几何判定（_plat_near）仍用原始 x
            # —— 那是梯子真实所在的位置，不能被偏移带跑。
            axis_x = self._ladder_axis(lad)
            # 悬空 = 源平台面 − 梯底 y2（y 向下为正）。梯子从台面穿下去时是负数，
            # 夹到 0；真正悬空几十像素的才是「必须跳起来抓」的那种。
            hang = max(0.0, float(bot[2]) - float(lad.y2))
            self._add(PlatformEdge(
                from_id=bot[0].id, to_id=top[0].id, action="CLIMB_UP", cost=up_cost,
                trigger_x=axis_x, landing_x=axis_x, target_y=top[0].y,
                ladder_id=lad.id, is_rope=not lad.is_ladder, ladder_hang=hang,
                description="沿%s爬升 %.0fpx → P%d" % (kind, length, top[0].id)))
            self._add(PlatformEdge(
                from_id=top[0].id, to_id=bot[0].id, action="CLIMB_DOWN", cost=dn_cost,
                trigger_x=axis_x, landing_x=axis_x, target_y=bot[0].y,
                ladder_id=lad.id, is_rope=not lad.is_ladder, ladder_hang=hang,
                description="沿%s下降 %.0fpx → P%d" % (kind, length, bot[0].id)))

    def _ladder_axis(self, lad) -> float:
        """梯/绳的抓取轴：默认就是 WZ x，配置里标过的才补偏移。"""
        key = "%d:%d" % (int(getattr(self.pg.md, "mapid", 0) or 0), int(getattr(lad, "id", 0)))
        dx = float(self.ladder_dx.get(key, 0.0) or 0.0)
        if dx:
            self.ladder_dx_used.append(key)
        return float(lad.x) + dx

    def _plat_near(self, x: float, y: float, lo: float, hi: float
                   ) -> Optional[Tuple[PlatformNode, float, float]]:
        """x 落在平台范围内、且平台面相对 y 的偏差在 [lo,hi] 内，取偏差最小的。"""
        best: Optional[Tuple[PlatformNode, float, float]] = None
        for p in self.pg.platforms:
            if not p.covers(x):
                continue
            sy = p.surface_y_at(x)
            d = sy - y
            if not (lo <= d <= hi):
                continue
            if best is None or abs(d) < abs(best[1]):
                best = (p, d, sy)
        return best

    # ---------------------------------------------------------------- §5.1 A*
    def heuristic(self, pid: int, target_pid: int) -> float:
        if self.heuristic_speed <= 0.0:
            return 0.0
        a = self._by_id.get(pid)
        b = self._by_id.get(target_pid)
        if a is None or b is None:
            return 0.0
        dx = max(0.0, max(a.x_min, b.x_min) - min(a.x_max, b.x_max))
        dy = abs(a.y - b.y)
        return (dx * dx + dy * dy) ** 0.5 / self.heuristic_speed

    def find_path(self, start_pid: int, target_pid: int,
                  extra_cost=None) -> Optional[List[PlatformEdge]]:
        """04 §5.1。返回边序列，不可达返回 None，起点=终点返回 []。

        `extra_cost(edge) -> float` 给 05 §6.2 用：卡死时对失败边额外加惩罚代价
        （+50s）逼 A* 绕路。默认 None 时与原行为完全一致。
        """
        if start_pid == target_pid:
            return []
        if start_pid not in self._by_id or target_pid not in self._by_id:
            return None
        # 堆元素：(f, g, pid, 路径元组)。路径用元组，避免每次复制整个 list
        heap: List[Tuple[float, float, int, Tuple[PlatformEdge, ...]]] = []
        heapq.heappush(heap, (self.heuristic(start_pid, target_pid), 0.0, start_pid, ()))
        best: Dict[int, float] = {start_pid: 0.0}
        closed = set()
        while heap:
            _f, g, pid, path = heapq.heappop(heap)
            if pid == target_pid:
                return list(path)
            if pid in closed:
                continue
            closed.add(pid)
            for e in self.out.get(pid, ()):  # type: ignore[arg-type]
                nid = e.to_id
                if nid in closed:
                    continue
                ng = g + e.cost + (float(extra_cost(e)) if extra_cost else 0.0)
                old = best.get(nid)
                if old is not None and ng >= old - 1e-9:
                    continue
                best[nid] = ng
                heapq.heappush(heap, (ng + self.heuristic(nid, target_pid), ng, nid, path + (e,)))
        return None

    def reachable(self, start_pid: int) -> Dict[int, float]:
        """从某平台出发的单源最短代价表（Dijkstra）。诊断孤立平台用。"""
        if start_pid not in self._by_id:
            return {}
        dist: Dict[int, float] = {start_pid: 0.0}
        heap = [(0.0, start_pid)]
        done = set()
        while heap:
            g, pid = heapq.heappop(heap)
            if pid in done:
                continue
            done.add(pid)
            for e in self.out.get(pid, ()):  # type: ignore[arg-type]
                ng = g + e.cost
                if ng < dist.get(e.to_id, 1e18):
                    dist[e.to_id] = ng
                    heapq.heappush(heap, (ng, e.to_id))
        return dist

    # ---------------------------------------------------------------- §5.2 巡航
    def build_patrol_route(self, pids: Sequence[int]) -> Optional[RouteResult]:
        """把用户勾选的平台串成闭环：1→4→7→2→1。任一段不可达就整体返回 None。"""
        seq = [int(p) for p in pids]
        if len(seq) < 2:
            return None
        edges: List[PlatformEdge] = []
        legs: List[List[PlatformEdge]] = []
        for i in range(len(seq)):
            a, b = seq[i], seq[(i + 1) % len(seq)]
            leg = self.find_path(a, b)
            if leg is None:
                return None
            legs.append(leg)
            edges.extend(leg)
        return RouteResult(stops=seq, edges=edges, legs=legs)

    # ---------------------------------------------------------------- 诊断/展示
    def primary_platform(self) -> Optional[PlatformNode]:
        """面积最大的平台，当默认巡逻起点。"""
        if not self.pg.platforms:
            return None
        return max(self.pg.platforms, key=lambda p: p.length)

    def stats(self) -> dict:
        by_action: Dict[str, int] = defaultdict(int)
        for e in self.edges:
            by_action[e.action] += 1
        isolated = [p.id for p in self.pg.platforms if not self.out.get(p.id)]
        return {
            "platforms": len(self.pg.platforms),
            "ladders": len(self.pg.ladders),
            "edges": len(self.edges),
            "by_action": dict(by_action),
            "no_outgoing": isolated,
        }

    def describe_path(self, edges: Optional[Sequence[PlatformEdge]]) -> str:
        if edges is None:
            return "不可达"
        if not edges:
            return "已在目标平台"
        parts = []
        cur = edges[0].from_id
        for e in edges:
            parts.append("P%d -[%s %.1fs]-> P%d" % (cur, e.action, e.cost, e.to_id))
            cur = e.to_id
        return "  ".join(parts)

    def __repr__(self) -> str:
        return "<TopologyGraph %s P=%d E=%d>" % (
            getattr(getattr(self.pg, "md", None), "mapid", "?"),
            len(self.pg.platforms), len(self.edges))
