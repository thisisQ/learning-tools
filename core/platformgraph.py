# -*- coding: utf-8 -*-
"""L3 平台/梯绳拓扑（04 §2 §3）+ 世界坐标吸附（01 §6）。

为什么单独一层：小地图换算出来的 raw_world_pos 天生带量化误差，压不下去。
实测三叉路（104010000）黄点是**硬边 sprite**，6x6、质心恒落在 x.5 上，落在整数
画布像素网格里；而 1 画布像素 = 16 世界像素。所以不管像素算法怎么调，单帧 Y 轴
都有 ±8 世界像素的抖动，叠加 offset 的整数峰值就是 ±16。

01 §6 的答案不是「测得更准」，是「Y 轴别用测量值」：
    站立时 snapped_y = platform.surface_y_at(x) - 偏移
    爬绳时 snapped_x = ladder.x，Y clamp 在绳区间
**误差不能消除，只能绕过。**

偏移量按**世界像素**存：实测三叉路 ≈109，刚好接近角色身高（屏幕上角色约 100px），
说明这个黄点画在角色头顶而不是身体中心。角色身高是世界常量，所以偏移也是世界常量。
01 §6 写的 `- 45` 口径对（它按「身体判定中心 = 半个身高」算），但数值错 64px。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# 同层合并后最多保留多少个平台（防止把整张图并成一条）
_MAX_MERGE_ROUNDS = 8


@dataclass
class PlatformNode:
    """04 §2.1。x 范围 + 原始线段，表面高度按局部线段插值，绝不平均成水平线。"""
    id: int
    x_min: float
    x_max: float
    y: float
    layer: int = 0
    foothold_ids: List[int] = field(default_factory=list)
    raw_lines: List[dict] = field(default_factory=list)
    # 静态刷怪点（2026-12-13，见 `MapData.mob_spawns` 的授权说明）：
    #   spawn_count   本台静态刷怪点个数 —— 只用于「值不值得停」与驻留时长分档；
    #   spawn_x_range 这些点的 rx0~rx1 并集（夹到台面内）—— 仅当 `sweep_use_spawns`
    #                 打开时用于收缩扫屏区间。**都不是「此刻有没有怪」的判据。**
    spawn_count: int = 0
    spawn_x_range: Optional[Tuple[float, float]] = None

    @property
    def length(self) -> float:
        return self.x_max - self.x_min

    def covers(self, x: float, margin: float = 0.0) -> bool:
        return self.x_min - margin <= x <= self.x_max + margin

    def surface_y_at(self, x: float) -> float:
        """04 §2.1 原样：在所有覆盖 x 的线段里取最接近平台基准高度的那条做插值。"""
        cand: List[float] = []
        for ln in self.raw_lines:
            x1, y1 = float(ln["x1"]), float(ln["y1"])
            x2, y2 = float(ln["x2"]), float(ln["y2"])
            dx = x2 - x1
            if abs(dx) < 1e-9:
                continue
            if min(x1, x2) <= x <= max(x1, x2):
                cand.append(y1 + (x - x1) / dx * (y2 - y1))
        if not cand:
            return float(self.y)
        return float(min(cand, key=lambda v: abs(v - self.y)))

    def __repr__(self) -> str:
        return "<P%d x[%.0f,%.0f] y=%.0f L%d segs=%d>" % (
            self.id, self.x_min, self.x_max, self.y, self.layer, len(self.raw_lines))


@dataclass
class LadderRopeNode:
    """04 §2.2。y1 < y2（y 向下为正）。"""
    id: int
    x: float
    y1: float
    y2: float
    is_ladder: bool = False

    def covers_y(self, y: float, tol: float = 0.0) -> bool:
        return self.y1 - tol <= y <= self.y2 + tol

    def clamp_y(self, y: float) -> float:
        return float(min(max(y, self.y1), self.y2))


@dataclass
class SnapResult:
    """吸附结果。dy 是「脚底 - 平台面」，正数=人在平台上方（世界 px）。"""
    x: float
    y: float
    mode: str = "none"            # platform / ladder / none
    surface: Optional[float] = None
    dy: float = 0.0
    platform_id: Optional[int] = None
    ladder_id: Optional[int] = None

    @property
    def snapped(self) -> bool:
        return self.mode != "none"


class PlatformGraph:
    """从 MapData 的 footholds 聚类出平台，并提供吸附查询。

    构建规则（04 §3.1）：
      1. 剔除垂直墙体 |x2-x1| < vertical_eps —— 那是侧墙，站不上去
      2. 按 next/prev 串成链条（同一段连续地形）
      3. 同层合并：|Δy| <= merge_dy 且 水平缝隙 <= merge_gap
      4. 原始线段全部保留，供 surface_y_at 做斜坡插值
    """

    _CACHE: Dict[int, "PlatformGraph"] = {}
    _CACHE_MAX = 6

    def __init__(self, md, cfg: dict = None):
        self.md = md
        c = (cfg or {}).get("platform", {}) if isinstance(cfg, dict) else {}
        self.vertical_eps = float(c.get("vertical_eps", 2))
        self.merge_dy = float(c.get("merge_dy", 12))
        self.merge_gap = float(c.get("merge_gap", 20))
        self.platforms: List[PlatformNode] = []
        self.ladders: List[LadderRopeNode] = []
        self.walls: List[dict] = []
        self._by_id: Dict[int, PlatformNode] = {}
        if md is not None:
            self.build()

    @classmethod
    def of(cls, md, cfg: dict = None) -> "PlatformGraph":
        """按 mapid 缓存。换图不用手动清，LRU 自己滚。"""
        key = getattr(md, "mapid", 0)
        hit = cls._CACHE.get(key)
        if hit is not None and hit.md is md:
            return hit
        g = cls(md, cfg)
        cls._CACHE[key] = g
        if len(cls._CACHE) > cls._CACHE_MAX:
            cls._CACHE.pop(next(iter(cls._CACHE)))
        return g

    @classmethod
    def clear_cache(cls) -> None:
        cls._CACHE.clear()

    # ---------------------------------------------------------------- 构建
    def build(self) -> None:
        fhs = list(getattr(self.md, "footholds", []) or [])
        # 1. 剔侧墙
        floor = []
        for f in fhs:
            if abs(f["x2"] - f["x1"]) < self.vertical_eps:
                self.walls.append(f)
            else:
                floor.append(f)
        # 2. 串链
        chains = self._chain(floor)
        # 3. 同层合并
        groups = self._merge(chains)
        # 4. 出节点
        self.platforms = []
        for i, segs in enumerate(groups, 1):
            xs1 = [s["x1"] for s in segs]
            xs2 = [s["x2"] for s in segs]
            ys = [(s["y1"] + s["y2"]) * 0.5 for s in segs]
            self.platforms.append(PlatformNode(
                id=i,
                x_min=float(min(min(xs1), min(xs2))),
                x_max=float(max(max(xs1), max(xs2))),
                y=float(sum(ys) / len(ys)),
                foothold_ids=[s["id"] for s in segs],
                raw_lines=[{"x1": s["x1"], "y1": s["y1"], "x2": s["x2"], "y2": s["y2"]}
                           for s in segs],
            ))
        # 5. 分层：自底向上 1..N（y 越大越靠下）
        order = sorted(self.platforms, key=lambda p: -p.y)
        for rank, p in enumerate(order, 1):
            p.layer = rank

        self.ladders = [LadderRopeNode(id=i, x=float(l["x"]), y1=float(l["y1"]),
                                       y2=float(l["y2"]), is_ladder=bool(l.get("is_ladder")))
                        for i, l in enumerate(getattr(self.md, "ladders", []) or [], 1)]
        # 粘滞要按 id 反查平台，每帧一次，别在 snap 里线性扫 35 个节点
        self._by_id = {p.id: p for p in self.platforms}
        self._gap = self._compute_gaps()
        # 6. 挂静态刷怪点（必须在 _by_id 建好之后）
        self._bind_spawns()

    def _bind_spawns(self) -> None:
        """把 `MapData.mob_spawns()` 挂到平台节点：先按 fh 精确匹配，未命中再用 (x, cy) 兜底。

        101030404 实测 fh 命中 33/33，(x,cy) 兜底一次都没用上；兜底留着是为了
        `fh=0` 或落在被剔除线段上的图（`merge` 可能吃掉原始线段，但 `foothold_ids`
        保留了合并前的全部 id，所以正常情况下不会漏）。
        """
        fn = getattr(self.md, "mob_spawns", None)
        spawns = fn() if callable(fn) else []
        if not spawns or not self.platforms:
            return
        fh_to_pid: Dict[int, int] = {}
        for p in self.platforms:
            for fid in p.foothold_ids:
                fh_to_pid[int(fid)] = p.id

        ranges: Dict[int, List[float]] = {}
        for sp in spawns:
            pid = fh_to_pid.get(int(sp.get("fh", 0)))
            if pid is None:
                x, cy = float(sp.get("x", 0.0)), float(sp.get("cy", 0.0))
                cands = [p for p in self.platforms
                         if p.covers(x, margin=8.0)
                         and abs(cy - p.surface_y_at(x)) <= 40.0]
                if cands:
                    pid = min(cands, key=lambda p: abs(cy - p.surface_y_at(x))).id
            if pid is None or pid not in self._by_id:
                continue
            p = self._by_id[pid]
            p.spawn_count += 1
            # rx0/rx1 再并上 x 本身：个别图 rx 缺项会被填成 x，保证区间不退化
            lo = max(p.x_min, min(float(sp["rx0"]), float(sp["rx1"]), float(sp["x"])))
            hi = min(p.x_max, max(float(sp["rx0"]), float(sp["rx1"]), float(sp["x"])))
            if pid not in ranges:
                ranges[pid] = [lo, hi]
            else:
                ranges[pid][0] = min(ranges[pid][0], lo)
                ranges[pid][1] = max(ranges[pid][1], hi)

        for pid, (lo, hi) in ranges.items():
            if hi > lo:
                self._by_id[pid].spawn_x_range = (float(lo), float(hi))

    def patrol_platform_ids(self, only_spawns: bool = False) -> List[int]:
        """按 (y, x_min) 返回巡航平台 id；only_spawns 时滤掉无刷怪点平台。

        全空回退全平台（`if sp:`）：`life` 缺失或整张图一个都没匹配上的图，
        过滤后会变成空集合 —— 那比多停几个跳板台糟得多（人站着不动）。
        """
        ordered = sorted(self.platforms, key=lambda p: (p.y, p.x_min))
        if only_spawns:
            sp = [int(p.id) for p in ordered if p.spawn_count > 0]
            if sp:
                return sp
        return [int(p.id) for p in ordered]

    def _compute_gaps(self) -> Dict[int, float]:
        """每块板到「水平有重叠的最近一层」的垂直间距。粘滞窗口用它封顶。

        只算水平方向真的叠在一起的（含 8px 容差），因为有水平错位就谈不上串层 ——
        `nearest_platform` 也只在 x 覆盖到的板里挑。同一层被 merge 拆成的残片
        垂直差 < 1px，直接跳过，否则「最近邻」会算出 0.3px，粘滞窗口等于关闭。

        **间距按水平重叠区间中点的真实坡面高度算**（2026-12-13）：原来 `q.y - p.y`
        拿两块板的基准高度相减，斜坡台阶的端头高度和基准差一截，密集小楼梯上算出
        的间距偏大，`0.8 * gap` 粘滞窗口跟着放宽，人就粘在错的那一级上。
        """
        gaps: Dict[int, float] = {}
        for p in self.platforms:
            best = 1e18
            for q in self.platforms:
                if q.id == p.id:
                    continue
                ov_lo = max(p.x_min, q.x_min)
                ov_hi = min(p.x_max, q.x_max)
                if ov_hi + 8.0 < ov_lo:
                    continue
                # 用**水平重叠区间中点**的真实坡面高度算间距（2026-12-13）：
                # 原来拿平台基准高度 y 相减，斜坡板端头高度和平均高度差一截，
                # 密集小楼梯上算出的间距偏大 → 粘滞窗口 0.8*gap 被放宽 → 吸附串层。
                mx = 0.5 * (ov_lo + ov_hi)
                d = abs(q.surface_y_at(mx) - p.surface_y_at(mx))
                if 1.0 < d < best:
                    best = d
            gaps[p.id] = best
        return gaps

    def _chain(self, floor: List[dict]) -> List[List[dict]]:
        """按 next/prev 串链。next 指向缺失 id 就断链，不要瞎接。"""
        by_id = {f["id"]: f for f in floor}
        seen = set()
        chains: List[List[dict]] = []
        for f in floor:
            if f["id"] in seen:
                continue
            # 回溯到链头
            head = f
            guard = 0
            while head.get("prev") and head["prev"] in by_id and head["prev"] not in seen:
                head = by_id[head["prev"]]
                guard += 1
                if guard > len(floor):
                    break
            chain = []
            cur = head
            while cur is not None and cur["id"] not in seen:
                seen.add(cur["id"])
                chain.append(cur)
                nxt = cur.get("next")
                cur = by_id.get(nxt) if nxt else None
            if chain:
                chains.append(chain)
        return chains

    def _merge(self, chains: List[List[dict]]) -> List[List[dict]]:
        """同层合并：高度接近 + 水平投影重合或缝隙小。

        用并查集，但每轮只合并「当前簇」之间满足条件的对，且限制轮数 ——
        否则一张阶梯图会顺着 12px 的高差一路并成一条，surface_y_at 就乱了。
        """
        n = len(chains)
        if n <= 1:
            return chains
        info = []
        for segs in chains:
            xs = [s["x1"] for s in segs] + [s["x2"] for s in segs]
            ys = [(s["y1"] + s["y2"]) * 0.5 for s in segs]
            info.append([min(xs), max(xs), sum(ys) / len(ys), list(segs)])

        parent = list(range(n))

        def find(a: int) -> int:
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for _ in range(_MAX_MERGE_ROUNDS):
            changed = False
            for i in range(n):
                ri = find(i)
                for j in range(i + 1, n):
                    rj = find(j)
                    if ri == rj:
                        continue
                    a, b = info[ri], info[rj]
                    if abs(a[2] - b[2]) > self.merge_dy:
                        continue
                    gap = max(a[0], b[0]) - min(a[1], b[1])
                    if gap > self.merge_gap:
                        continue
                    # 合并：范围取并，高度按跨度加权
                    la, lb = a[1] - a[0], b[1] - b[0]
                    tot = max(1e-6, la + lb)
                    info[ri] = [min(a[0], b[0]), max(a[1], b[1]),
                                (a[2] * la + b[2] * lb) / tot, a[3] + b[3]]
                    parent[rj] = ri
                    changed = True
            if not changed:
                break

        out: Dict[int, List[dict]] = {}
        for i in range(n):
            out.setdefault(find(i), []).extend(info[i][3])
        return list(out.values())

    # ---------------------------------------------------------------- 查询
    def platforms_at(self, x: float, margin: float = 0.0) -> List[PlatformNode]:
        return [p for p in self.platforms if p.covers(x, margin)]

    def nearest_platform(self, x: float, y: float, margin: float = 8.0
                         ) -> Tuple[Optional[PlatformNode], float, float]:
        """返回 (平台, 平台面高度, 脚底到该面的 dy)。dy 正=人在面上方。"""
        best: Tuple[Optional[PlatformNode], float, float] = (None, 0.0, 0.0)
        best_d = 1e18
        for p in self.platforms_at(x, margin):
            sy = p.surface_y_at(x)
            d = abs(y - sy)
            if d < best_d:
                best_d, best = d, (p, sy, y - sy)
        return best

    def ladders_at(self, x: float, tol: float = 20.0) -> List[LadderRopeNode]:
        return [l for l in self.ladders if abs(l.x - x) <= tol]

    def nearest_ladder(self, x: float, y: float, tol: float = 20.0
                       ) -> Optional[LadderRopeNode]:
        cand = [l for l in self.ladders_at(x, tol) if l.covers_y(y, tol)]
        if not cand:
            return None
        return min(cand, key=lambda l: abs(l.x - x))

    # ---------------------------------------------------------------- 吸附
    def snap(self, x: float, y: float, bias: float = 0.0, climbing: Optional[bool] = None,
             y_tol: float = 40.0, ladder_tol: float = 24.0,
             ladder_prefer: float = 24.0,
             hold_pid: Optional[int] = None, hold_gain: float = 20.0) -> SnapResult:
        """01 §6。y 是「脚底」世界坐标（黄点偏移由调用方补上，数学上等价）。

        bias：黄点中心高出脚底的世界像素（= 画布偏移 × 比例尺）。返回值的 y 保持
        「黄点」语义，所以吸附后要减去它，跟 raw 同一套口径，上层不用换脑子。

        climbing 三态：
          True  → 强制按爬绳处理（X 锁绳，Y clamp）
          False → 只走平台吸附
          None  → 用证据判，顺序是「先绳后平台」，但带两道闸：
                  1. 离平台面 <= y_tol（默认 40 世界px）→ 当站立，**即使绳子穿过平台**
                     （绳穿过平台是常见地形，站在平台边缘时绳的 y 区间也覆盖你）
                  2. 离平台面超过 ladder_prefer、且人确实在绳身中段
                     （y < y2 - ladder_tol，即离绳底还有一段）→ 判爬绳
                  两道闸的意义：抓绳时人离下面平台 30~100px，按「先平台」会被生按回地面。

        hold_pid / hold_gain：同层粘滞（2026-12-10，文档外补丁）。
            遗迹之墓4 的 P4/P5/P6 是阶梯短木板，P5(-4) 与 P6(-29) 只差 25px，
            而小地图黄点一格就是 16.09px。只按 |y - sy| 取最近，黄点抖一格就必然串层；
            串层后 combat 拿到的是假平台的 bounds，往错方向走一步就踩出短板边缘掉下去，
            形成「吸错 → 走下来 → 再吸错」。这里给上一帧的平台一个额外窗口：
            只要人还在它的 x 覆盖内、离它的平台面不超过 y_tol + hold_gain，就继续认它。
            放行条件刻意不用「x 出没出平台边界」—— P6 有 80px 落在 P5 的 x 区间里，
            出边界这条判据根本触发不了；改看 y 距离，真掉一层 25px 一次就越过 hold_gain=20。
            比的是**平台表面 sy**（跟当前 y 同口径），不是锁定时那一帧的 y ——
            锁定时黄点若刚好偏了 8px，拿它当基准会让真正掉 25px 的差值只剩 17，反而不放行。
        """
        if climbing is True:
            lad = self.nearest_ladder(x, y, ladder_tol * 2)
            return self._snap_ladder(lad, x, y, bias) if lad else SnapResult(x, y, "none")

        if climbing is not True and hold_pid is not None:
            hp = self._by_id.get(int(hold_pid))
            if hp is not None and hp.covers(x, 8):
                hsy = hp.surface_y_at(x)
                # 窗口必须被「这块板到上下最近邻层的间距」封顶。
                # 只用 y_tol + hold_gain = 42 的话，P5 真掉到 P6（25px）也被锁住，
                # 人会一直判在 P5，直到掉两层（50px）才放行 —— 那已经不是「防抖」，
                # 是把掉层一起藏掉了。0.8 倍间距 = P5 的 20px：抖一格 16 粘住、
                # 真掉一层 25 放行，两头都留 4~5px 余量。
                gap = self._gap.get(hp.id, 1e18)
                win = min(y_tol + hold_gain, 0.8 * gap)
                if abs(y - hsy) <= win:
                    return SnapResult(x, hsy - bias, "platform", hsy, y - hsy, hp.id)

        p, sy, dy = self.nearest_platform(x, y)
        resid = abs(dy) if p is not None else 1e18
        lad = self.nearest_ladder(x, y, ladder_tol)

        if climbing is None:
            if lad is not None and resid > ladder_prefer and y < lad.y2 - ladder_tol:
                return self._snap_ladder(lad, x, y, bias)
            if p is not None and resid <= y_tol:
                return SnapResult(x, sy - bias, "platform", sy, dy, p.id)
            if lad is not None:
                return self._snap_ladder(lad, x, y, bias)
            return SnapResult(x, y, "none")

        if p is None or resid > y_tol:
            return SnapResult(x, y, "none")
        return SnapResult(x, sy - bias, "platform", sy, dy, p.id)

    def _snap_ladder(self, lad: Optional[LadderRopeNode], x: float, y: float,
                     bias: float = 0.0) -> SnapResult:
        """绳上：X 锁到绳轴，Y 夹在绳区间内。y/bias 口径同 snap()。

        注意返回值的 y 要减 bias 还回「黄点」口径，surface 留的是脚底（clamp 后），
        否则上层拿到的坐标会凭空高出一个黄点抬高，跟平台分支不一个口径。
        """
        if lad is None:
            return SnapResult(x, y, "none")
        cy = lad.clamp_y(y)
        return SnapResult(lad.x, cy - bias, "ladder", surface=cy,
                          dy=y - cy, ladder_id=lad.id)

    def __repr__(self) -> str:
        return "<PlatformGraph %s platforms=%d ladders=%d walls=%d>" % (
            getattr(self.md, "mapid", "?"), len(self.platforms),
            len(self.ladders), len(self.walls))
