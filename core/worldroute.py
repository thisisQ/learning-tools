# -*- coding: utf-8 -*-
"""04 §6 跨地图传送门图与换图规划（WorldRoutePlanner）。

只做「图上怎么走」，不走路、不按键：

    扫全部配置 json 的 portal 节点 → 地图图 → Dijkstra → RoutePlan

三条硬约束
----------
1. **绝不能用 MapData 建这张图。** `mapdata.load()` 有 LRU 上限 8 张，注释里写着
   「一张 MapData 含整张 canvas，几十张就能吃掉几个 G」。296 张全 load 会当场爆内存。
   这里只读 json 的 portal 节点，实测 296 张 316ms、门 421 条。
2. **落点必须是查得到的门，不许猜。** 从 A 图的 pn 进门，落到 B 图哪里由门的 `tn`
   字段给出（tn = 目标图里那个门的名字）。实测库内 386 条门有 382 条能按 tn 命中。
   命中不了退回目标图的 type=0 出生门，并在 `land_guess` 上标 True；
   连出生门都没有才丢掉这条边。
3. 门坐标 `x/y` 是**世界坐标**（与 foothold 同一套），不是画面坐标（00 §2）。

04 §6 的步骤 2~4（走图内、按 Up、OCR 确认切图）属于执行层，不在这里；
本模块只产出 `RoutePlan`，由调用方按 `legs` 逐段执行。
"""

from __future__ import annotations

import glob
import heapq
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import config

# 出生/回城门的 to_map 标记（WZ 惯例）
_TOMAP_NONE = (0, 999999999)


@dataclass
class RouteLeg:
    """一段换图：从 src 图的 out 门进，落到 dst 图的 land 门。"""
    src_map: int
    dst_map: int
    out_portal: dict                 # 出发门的原始记录（含 pn/x/y）
    land_portal: Optional[dict]      # 落点门（可能 None）
    land_guess: bool = False         # True = 不是 tn 精确命中，而是出生点兜底

    def __repr__(self) -> str:
        return ("<Leg %s %s->%s 落%s%s>"
                % (self.src_map, self.out_portal.get("name"),
                   self.dst_map,
                   (self.land_portal or {}).get("name") or "-",
                   "?" if self.land_guess else ""))


@dataclass
class RoutePlan:
    src_map: int
    dst_map: int
    legs: List[RouteLeg] = field(default_factory=list)
    ok: bool = False
    reason: str = ""
    cost: float = 0.0
    build_ms: float = 0.0

    def maps(self) -> List[int]:
        """经过的地图序列（含起点）。"""
        return [self.src_map] + [lg.dst_map for lg in self.legs]

    def describe(self) -> str:
        if not self.ok:
            return "换图规划失败：%s（%d→%d）" % (self.reason, self.src_map, self.dst_map)
        if not self.legs:
            return "已在地图 %d" % self.src_map
        txt = "→".join(str(m) for m in self.maps())
        guess = sum(1 for lg in self.legs if lg.land_guess)
        return "%s  %d 跳%s" % (txt, len(self.legs), ("，%d 跳落点靠出生点兜底" % guess) if guess else "")


def _norm_portal(p: dict, new_fmt: bool) -> Optional[dict]:
    """新库 pn/pt/tm/tn，旧库 portalName/type/toMap/toName。字段缺一个就丢弃。"""
    try:
        if new_fmt:
            return {"name": str(p.get("pn") or ""), "type": int(p.get("pt") or 0),
                    "to_map": int(p.get("tm") or 0),
                    "x": int(p.get("x") or 0), "y": int(p.get("y") or 0),
                    "to_name": str(p.get("tn") or "")}
        return {"name": str(p.get("portalName") or ""), "type": int(p.get("type") or 0),
                "to_map": int(p.get("toMap") or 0),
                "x": int(p.get("x") or 0), "y": int(p.get("y") or 0),
                "to_name": str(p.get("toName") or "")}
    except Exception:
        return None


class PortalGraph:
    """跨图门图。构造即建图（lazy），之后 plan() 只查内存。

    用法：
        pg = PortalGraph(cfg)
        plan = pg.plan(104010000, 100000000)
        for leg in plan.legs: ...   # 逐段执行 04 §6 步骤 2~4
    """

    def __init__(self, cfg: Optional[dict] = None, log=None):
        self.cfg = cfg or config.get()
        self.log = log
        self.names: Dict[int, str] = {}
        self.portals: Dict[int, List[dict]] = {}   # 全部（含 type=0，找落点要用）
        self.links: Dict[int, List[dict]] = {}     # 只有 type=2 的可见双向门
        self._built = False
        self._build_ms = 0.0

    # ------------------------------------------------------------------ 建图
    def _log(self, s: str) -> None:
        if self.log:
            try:
                self.log(s)
            except Exception:
                pass

    def build(self, force: bool = False) -> "PortalGraph":
        if self._built and not force:
            return self
        t0 = time.perf_counter()
        root = (self.cfg.get("maplib") or {}).get("root") or ""
        d = os.path.join(root, "狩猎地图") if root else ""
        files: List[str] = sorted(glob.glob(os.path.join(d, "*_json.json"))) if d else []
        if not files:
            self._built = True
            self._build_ms = 0.0
            self._log("[换图] 地图库里没有 json（%s），门图为空" % (d or "maplib.root 未配置"))
            return self

        for f in files:
            base = os.path.basename(f)[:-len("_json.json")]
            name, sep, mid_s = base.rpartition("_")
            if not sep or not mid_s.isdigit():
                continue
            mid = int(mid_s)
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    raw = json.load(fp)
            except Exception:
                continue
            po = raw.get("portal") or {}
            seq = po if isinstance(po, list) else list(po.values())
            ps: List[dict] = []
            for p in seq:
                n = _norm_portal(p, True)
                if n is not None:
                    ps.append(n)
            if not ps:
                continue
            self.names[mid] = name
            self.portals[mid] = ps
            vis = [p for p in ps if p["type"] == 2 and p["to_map"] not in _TOMAP_NONE]
            if vis:
                self.links[mid] = vis

        self._built = True
        self._build_ms = (time.perf_counter() - t0) * 1000.0
        self._log("[换图] 门图 %d 张图 / %d 张有跨图门 / %d 条门（%.0fms）"
                  % (len(self.portals), len(self.links),
                     sum(len(v) for v in self.links.values()), self._build_ms))
        return self

    # ------------------------------------------------------------------ 落点
    def land_portal(self, target: int, to_name: str) -> Tuple[Optional[dict], bool]:
        """(落点门, 是否靠出生点兜底)。按 04 §6 的 tn 语义先精确找同名门。"""
        ps = self.portals.get(target) or []
        if to_name:
            for p in ps:
                if p["name"] == to_name:
                    return p, False
        for p in ps:
            if p["type"] == 0:
                return p, True
        return None, True

    # ------------------------------------------------------------------ 规划
    def plan(self, src_map: int, dst_map: int, max_hops: int = 64) -> RoutePlan:
        """04 §6 步骤 1：Dijkstra 求最短跳数序列。"""
        self.build()
        src_map, dst_map = int(src_map), int(dst_map)
        plan = RoutePlan(src_map=src_map, dst_map=dst_map, build_ms=self._build_ms)
        if src_map == dst_map:
            plan.ok = True
            plan.reason = "已在该图"
            return plan
        if src_map not in self.portals:
            plan.reason = "起点图不在库内"
            return plan
        if dst_map not in self.portals:
            plan.reason = "目标图不在库内"
            return plan

        # 权重按「跳数」=1（04 §6 原文「最短跳数序列」）。库外目标图不可作为中转。
        dist: Dict[int, float] = {src_map: 0.0}
        prev: Dict[int, Tuple[int, dict]] = {}
        heap: List[Tuple[float, int]] = [(0.0, src_map)]
        seen = set()
        while heap:
            d, cur = heapq.heappop(heap)
            if cur in seen:
                continue
            seen.add(cur)
            if cur == dst_map:
                break
            if len(seen) > max_hops * 64:      # 防御：图异常大时别把 CPU 吃光
                break
            for p in self.links.get(cur) or []:
                nb = p["to_map"]
                if nb not in self.portals:      # 库外图，没有它的数据，走不了
                    continue
                nd = d + 1.0
                if nd < dist.get(nb, float("inf")):
                    dist[nb] = nd
                    prev[nb] = (cur, p)
                    heapq.heappush(heap, (nd, nb))

        if dst_map not in dist:
            plan.reason = "门图上不连通"
            return plan
        if dist[dst_map] > max_hops:
            plan.reason = "跳数超限 %d" % int(dist[dst_map])
            return plan

        # 回溯
        chain: List[Tuple[int, dict, int]] = []
        cur = dst_map
        while cur != src_map:
            pv, p = prev[cur]
            chain.append((pv, p, cur))
            cur = pv
        chain.reverse()
        for a, p, b in chain:
            land, guess = self.land_portal(b, p.get("to_name") or "")
            plan.legs.append(RouteLeg(src_map=a, dst_map=b, out_portal=p,
                                      land_portal=land, land_guess=guess))
        plan.ok = True
        plan.cost = dist[dst_map]
        plan.reason = "ok"
        return plan

    # ------------------------------------------------------------------ 查询
    def exits(self, map_id: int) -> List[dict]:
        """这张图所有可见双向门（执行层拿去 walk_to_x 用）。"""
        self.build()
        return list(self.links.get(int(map_id)) or [])

    def name_of(self, map_id: int) -> str:
        self.build()
        return self.names.get(int(map_id), "")

    def stats(self) -> dict:
        self.build()
        targets = set()
        for v in self.links.values():
            for p in v:
                targets.add(p["to_map"])
        inside = targets & set(self.portals)
        return {
            "maps": len(self.portals),
            "with_links": len(self.links),
            "links": sum(len(v) for v in self.links.values()),
            "targets": len(targets),
            "targets_in_lib": len(inside),
            "build_ms": round(self._build_ms, 1),
        }


# ---------------------------------------------------------------------- 自测用
def selftest_data() -> dict:
    """给 probe_route 用：返回一份建好的图统计（不打印）。"""
    pg = PortalGraph().build()
    return pg.stats()
