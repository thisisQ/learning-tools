# -*- coding: utf-8 -*-
"""04 §6 换图执行层（WorldRoutePlanner 的步骤 2~4）。

`core/worldroute.py` 只算「图上怎么走」（Dijkstra → RoutePlan），不走路不按键。
这个文件负责把 RoutePlan 变成动作：

    步骤 2 图内导航  → `CombatFSM.goto_platform(门所在平台)`（复用巡航的边执行）
    步骤 3 进门交互  → `walk_to_x(portal.x)` 到位后 `press_up()`
    步骤 4 切图确认  → 等 `VisionEngine.mapid` 变成目标图（01 §地图切换重置已在
                       `VisionEngine.switch_map` 里做了缓存清理与拓扑重载）

三条刻意的「不做」
------------------
1. **不自己执行动作边。** 走位/跳跃/下跳/爬绳全在 `PatrolFSM._run_edge` 里，
   重写一份只会跟巡航分叉。这里只调用。
2. **不猜落点。** 落点由 worldroute 的 `tn` 规则给出；这里只按 plan 走。
3. **不在等不到地图时硬闯。** 换了图但 OCR 没认出来（或 OCR 关着）时直接失败返回，
   绝不「假定换图成功继续走」—— 那会让世界坐标全部错位（01 §地图切换重置）。

为什么门所在的平台要单独算
--------------------------
`RouteLeg.out_portal` 只给门的 `x/y`（世界坐标），没说它在哪个平台。
用「同 x 覆盖、|Δy| 最小」定位：实测三叉路 west00(‑1553,332) → P26(‑1749~‑1209, y=335)，
east00(3184,334) → P22(2649~3369, y=335)，top00(‑1547,‑1409) → P92(y=‑1405)，
误差全部 ≤4px。找不到就返回 None，由调用方降级成「不指定平台、直接走过去」。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .worldroute import PortalGraph, RoutePlan

# 门与平台的 y 容差。实测误差 ≤4px，给到 60 仍能唯一命中（平台层间距 ≥300px）
PORTAL_PLATFORM_TOL = 60.0


def portal_platform(pg, portal: dict, tol: float = PORTAL_PLATFORM_TOL) -> Optional[int]:
    """门所在平台 id。`pg` 是当前图的 `PlatformGraph`，`portal` 需含 x/y。"""
    if pg is None or not portal:
        return None
    try:
        x = float(portal.get("x"))
        y = float(portal.get("y"))
    except (TypeError, ValueError):
        return None
    best_pid, best_dy = None, None
    for pl in getattr(pg, "platforms", []) or []:
        if not pl.covers(x, margin=1.0):
            continue
        dy = abs(float(pl.y) - y)
        if dy > tol:
            continue
        if best_dy is None or dy < best_dy:
            best_pid, best_dy = int(pl.id), dy
    return best_pid


@dataclass
class TravelResult:
    ok: bool = False
    reason: str = ""
    src_map: int = 0
    dst_map: int = 0
    legs_done: int = 0
    legs_total: int = 0
    trace: List[str] = field(default_factory=list)

    def describe(self) -> str:
        if self.ok:
            return "换图完成 %d→%d（%d 段）" % (self.src_map, self.dst_map, self.legs_done)
        return "换图失败 %d→%d：%s（已完成 %d/%d 段）" % (
            self.src_map, self.dst_map, self.reason or "未知原因",
            self.legs_done, self.legs_total)


class Traveler:
    """逐段执行 RoutePlan。持有 fsm（动作）与 vision（地图/拓扑/OCR）。"""

    def __init__(self, cfg: Optional[dict] = None, fsm=None, vision=None,
                 graph: Optional[PortalGraph] = None, log=print):
        self.cfg = cfg or config.get()
        self.fsm = fsm
        self.vision = vision
        self.graph = graph
        self.log = log
        tr = dict(self.cfg.get("travel") or {})
        self.wait_map_sec = float(tr.get("wait_map_sec", 8.0))
        self.leg_timeout_sec = float(tr.get("leg_timeout_sec", 60.0))
        self.max_legs = int(tr.get("max_legs", 12))

    # ------------------------------------------------------------------ 工具
    def _log(self, s: str) -> None:
        if self.log:
            try:
                self.log(s)
            except Exception:
                pass

    def _cur_map(self) -> Optional[int]:
        if self.vision is not None:
            try:
                mid = self.vision.mapid
                if mid:
                    return int(mid)
            except Exception:
                pass
        try:
            return int(self.fsm.md.map_id) if self.fsm is not None and self.fsm.md else None
        except Exception:
            return None

    def _wait_map(self, want: int, timeout: float):
        """等 OCR 确认地图变成 `want`。返回 (是否成功, 实际地图)。

        04 §6 步骤 4 的判据就是「小地图 Canvas 尺寸或 OCR 地图名称变化」，
        这里用 OCR 结果（`VisionEngine.mapid` 由 `MapResolver` 驱动）。
        """
        t_end = time.perf_counter() + max(0.5, timeout)
        last = None
        while time.perf_counter() < t_end:
            cur = self._cur_map()
            if cur is not None:
                last = int(cur)
                if last == int(want):
                    return True, last
            time.sleep(0.05)
        return False, (last if last is not None else 0)

    # ------------------------------------------------------------------ 主流程
    def plan(self, dst_map: int) -> RoutePlan:
        src = self._cur_map()
        if src is None:
            p = RoutePlan(src_map=0, dst_map=int(dst_map), ok=False,
                          reason="当前地图未知（OCR 没认出来 / 没指定 --map）")
            return p
        if self.graph is None:
            self.graph = PortalGraph(self.cfg, log=self.log).build()
        return self.graph.plan(int(src), int(dst_map))

    def travel(self, dst_map: int, max_legs: Optional[int] = None) -> TravelResult:
        """走到 `dst_map`。逐段执行，任一段失败即停（不跳过继续，避免越走越偏）。"""
        res = TravelResult(dst_map=int(dst_map))
        if self.fsm is None or self.vision is None:
            res.reason = "没有 fsm/vision，无法执行"
            return res
        plan = self.plan(dst_map)
        res.src_map = plan.src_map
        res.legs_total = len(plan.legs)
        if not plan.ok:
            res.reason = plan.reason
            return res
        if not plan.legs:
            res.ok = True
            return res
        limit = self.max_legs if max_legs is None else int(max_legs)
        self._log("[换图] %s" % plan.describe())

        for i, leg in enumerate(plan.legs[:limit]):
            # ---- 出口门所在平台（图内导航的终点）
            pg = getattr(self.vision, "pg", None)
            pid = portal_platform(pg, leg.out_portal)
            out = leg.out_portal
            self._log("[换图] 第%d段 %d→%d  门 %s x=%.0f y=%.0f 平台 %s"
                      % (i + 1, leg.src_map, leg.dst_map, out.get("name"),
                         float(out.get("x") or 0), float(out.get("y") or 0), pid))
            if pid is None:
                # 门不在任何已知平台区间：不指定平台边界走过去（可能贴边，但不猜平台）
                self._log("[换图] 门不在任何平台区间，取消平台夹紧直接走")

            # ---- 步骤 2+3：走到门 → 发 Up
            ok = self.fsm.goto_portal(float(out.get("x") or 0.0), pid,
                                      timeout_sec=self.leg_timeout_sec)
            if not ok:
                res.reason = "第%d段走不到门 %s（x=%.0f）" % (
                    i + 1, out.get("name"), float(out.get("x") or 0))
                return res

            # ---- 步骤 4：等 OCR 确认换图
            got, actual = self._wait_map(leg.dst_map, self.wait_map_sec)
            if not got:
                if not actual:
                    res.reason = "第%d段等不到地图确认（OCR 关着或未识别）" % (i + 1)
                elif int(actual) == int(leg.src_map):
                    res.reason = "第%d段按 Up 后地图没变（仍是 %d）" % (i + 1, actual)
                else:
                    res.reason = ("第%d段按 Up 后跑到了 %d，不是目标 %d"
                                  % (i + 1, actual, leg.dst_map))
                return res
            res.legs_done += 1
            res.trace.append("%d→%d via %s" % (leg.src_map, leg.dst_map, out.get("name")))

        res.ok = res.legs_done >= len(plan.legs)
        if not res.ok:
            res.reason = "段数超过上限 %d" % limit
        return res
