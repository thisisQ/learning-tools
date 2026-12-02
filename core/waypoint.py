# -*- coding: utf-8 -*-
"""04 §7 交互式航点录制器（WaypointManager）。

文档给的只有三句，这里逐条落地：

* **稀疏采样滤波**
      Record Condition = (|Px - Lx| >= 80) or (|Py - Ly| >= 40) or (Action != "WALK")
  P 是当前点、L 是上一个**已记录**点。也就是说静止站着不会产生一个点，
  只有走出 80px（或竖直穿过 40px、或换了动作）才落一个点。
* **动作标记**：支持在指定位置打标 `DOWN_JUMP`、`WAIT`。
  文档只说「交互式」，没给触发方式（按键/菜单/热键都没写），所以本模块
  只提供 `mark()` 这个 API，**不自己发明热键**。谁调用它由上层定
  （GUI 按钮、控制台命令都行），录制逻辑本身与输入设备无关。
* **序列化**：`data/routes/route_map_<MapID>.json`，供快速回放。

设计上刻意做成**纯数据模块**：不碰线程、不碰按键、不读画面。
上层把视觉线程算好的世界坐标 `feed()` 进来就行，因此可以完全离线自测。

一个文档没写、但不做就会丢数据的点
--------------------------------
采样是「够远才记」，所以最后一段常常差 60px 没到门限，直接存盘会**丢掉终点**。
`save()` 前会调 `flush()` 把最后一个已喂点补上（动作标 `END`），保证回放能走到头。
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import config

# 04 §7 的采样门限（世界像素）
SAMPLE_DX = 80.0
SAMPLE_DY = 40.0
WALK = "WALK"
END = "END"
# 文档点名的两个特殊动作
DOWN_JUMP = "DOWN_JUMP"
WAIT = "WAIT"
ACTIONS = (WALK, DOWN_JUMP, WAIT, END)

ROUTE_DIR = os.path.join(config.ROOT, "data", "routes")


def _xy(wpos) -> Optional[Tuple[float, float, Optional[int]]]:
    """吃 WorldPos / (x,y) / (x,y,platform) 三种，统一成 (x, y, platform)。"""
    if wpos is None:
        return None
    pid = getattr(wpos, "platform_id", None)
    if hasattr(wpos, "x") and hasattr(wpos, "y"):
        try:
            return float(wpos.x), float(wpos.y), pid
        except Exception:
            return None
    try:
        x, y = float(wpos[0]), float(wpos[1])
        if pid is None and len(wpos) > 2:
            pid = wpos[2]
        return x, y, pid
    except Exception:
        return None


@dataclass
class Waypoint:
    x: float
    y: float
    action: str = WALK
    t: float = 0.0                  # 相对第一个点的秒数（绝对时钟落盘没意义）
    platform: Optional[int] = None

    def to_dict(self) -> dict:
        d = {"x": round(self.x, 1), "y": round(self.y, 1), "action": self.action,
             "t": round(self.t, 3)}
        if self.platform is not None:
            d["platform"] = int(self.platform)
        return d

    @staticmethod
    def from_dict(d: dict) -> "Waypoint":
        pid = d.get("platform")
        return Waypoint(float(d.get("x", 0.0)), float(d.get("y", 0.0)),
                        str(d.get("action") or WALK), float(d.get("t", 0.0)),
                        int(pid) if pid is not None else None)

    def __repr__(self) -> str:
        return "<WP %s (%.0f,%.0f) %.2fs>" % (self.action, self.x, self.y, self.t)


class WaypointManager:
    """一张地图一条路线。换图要新建一个（map_id 不同，文件也不同）。"""

    def __init__(self, map_id: int, cfg: Optional[dict] = None, log=None):
        self.map_id = int(map_id)
        self.cfg = cfg or config.get()
        self.log = log
        self.points: List[Waypoint] = []
        self._last: Optional[Waypoint] = None     # 上一个已记录点（L）
        self._last_fed: Optional[Tuple[float, float, Optional[int]]] = None
        self._last_now: Optional[float] = None    # 最后一次 feed 的时间戳（flush 沿用）
        self._t0: Optional[float] = None
        self._ended = False

    # ------------------------------------------------------------------ 录制
    def _rel(self, now: Optional[float]) -> float:
        now = time.perf_counter() if now is None else float(now)
        if self._t0 is None:
            self._t0 = now
        return now - self._t0

    def _push(self, x: float, y: float, action: str, now: Optional[float],
              pid: Optional[int]) -> Waypoint:
        wp = Waypoint(x, y, action, self._rel(now), pid)
        self.points.append(wp)
        self._last = wp
        self._ended = False
        return wp

    def feed(self, wpos, action: str = WALK,
             now: Optional[float] = None) -> Optional[Waypoint]:
        """喂一帧世界坐标。满足 04 §7 的条件才落一个点，返回该点（否则 None）。"""
        p = _xy(wpos)
        if p is None:
            return None
        x, y, pid = p
        self._last_fed = (x, y, pid)
        self._last_now = time.perf_counter() if now is None else float(now)
        act = str(action or WALK).upper()
        if self._last is None:
            return self._push(x, y, act, now, pid)
        dx = abs(x - self._last.x)
        dy = abs(y - self._last.y)
        # 动作变了必记；否则按 80 / 40 的稀疏采样
        if act != self._last.action or dx >= SAMPLE_DX or dy >= SAMPLE_DY:
            return self._push(x, y, act, now, pid)
        return None

    def mark(self, action: str, wpos=None,
             now: Optional[float] = None) -> Optional[Waypoint]:
        """强制打标（DOWN_JUMP / WAIT / 自定义）。位置取 wpos，缺省用最后一次喂进来的点。"""
        p = _xy(wpos) or self._last_fed
        if p is None:
            return None
        act = str(action or WAIT).upper()
        self._last_now = time.perf_counter() if now is None else float(now)
        return self._push(p[0], p[1], act, self._last_now, p[2])

    def flush(self) -> Optional[Waypoint]:
        """把最后喂进来的点补记下来（采样没到门限时，否则终点会丢）。

        时间戳沿用最后一次 `feed`/`mark` 的时间，**不取当前时钟** ——
        调用方传的是 perf_counter 还是相对秒都自洽，混用会出现 `span_sec` 变成
        几万秒的假数据（这个坑自测撞到过）。
        """
        if self._last_fed is None or self._ended:
            return None
        x, y, pid = self._last_fed
        if self._last is not None and abs(x - self._last.x) < 1e-6 and abs(y - self._last.y) < 1e-6:
            return None
        return self._push(x, y, END, self._last_now, pid)

    def clear(self) -> None:
        self.points.clear()
        self._last = None
        self._last_fed = None
        self._last_now = None
        self._t0 = None
        self._ended = False

    # ------------------------------------------------------------------ 序列化
    def to_dict(self) -> dict:
        return {
            "map_id": self.map_id,
            "schema": "newtools-route-v1",
            "sample": {"dx": SAMPLE_DX, "dy": SAMPLE_DY},
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(self.points),
            "waypoints": [w.to_dict() for w in self.points],
        }

    def path_of(self, path: str = "") -> str:
        if path:
            return path
        return os.path.join(ROUTE_DIR, "route_map_%d.json" % self.map_id)

    def save(self, path: str = "") -> str:
        """写盘。返回实际路径。空路线不写（避免留下一堆 0 点的文件）。"""
        self.flush()
        if not self.points:
            return ""
        fp = self.path_of(path)
        d = os.path.dirname(fp)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
        self._log("[航点] %d 点 → %s" % (len(self.points), fp))
        return fp

    @classmethod
    def load(cls, path: str, log=None) -> "WaypointManager":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        mgr = cls(int(d.get("map_id") or 0), log=log)
        mgr.points = [Waypoint.from_dict(x) for x in (d.get("waypoints") or [])]
        mgr._last = mgr.points[-1] if mgr.points else None
        mgr._ended = True
        return mgr

    # ------------------------------------------------------------------ 查询
    def stats(self) -> dict:
        by: Dict[str, int] = {}
        for w in self.points:
            by[w.action] = by.get(w.action, 0) + 1
        span = 0.0
        if len(self.points) >= 2:
            span = self.points[-1].t - self.points[0].t
        return {"count": len(self.points), "by_action": by,
                "span_sec": round(span, 2), "map_id": self.map_id}

    def actions(self) -> List[str]:
        """回放用：只取特殊动作序列（WALK 不算）。"""
        return [w.action for w in self.points if w.action != WALK]

    def _log(self, s: str) -> None:
        if self.log:
            try:
                self.log(s)
            except Exception:
                pass


# ---------------------------------------------------------------------- 回放
@dataclass
class PlayResult:
    ok: bool = False
    done: int = 0
    total: int = 0
    reason: str = ""

    def describe(self) -> str:
        if self.ok:
            return "航点回放完成 %d/%d 点" % (self.done, self.total)
        return "航点回放中断 %d/%d 点：%s" % (self.done, self.total, self.reason or "未知原因")


def _bounds_of(pg, pid) -> Optional[Tuple[float, float]]:
    if pg is None or pid is None:
        return None
    for pl in getattr(pg, "platforms", []) or []:
        if int(pl.id) == int(pid):
            return (float(pl.x_min), float(pl.x_max))
    return None


class WaypointPlayer:
    """04 §7「导出为 data/routes/route_map_<MapID>.json，供快速回放」。

    回放只做三件事，与录制打标的动作一一对应：
        WALK      → walk_to_x（同一套走位闭环）
        DOWN_JUMP → down_jump
        WAIT      → 按相邻点的 t 差停表（没有下一个点用配置默认值）
        END       → 到此结束

    **不做跳跃回放**：文档只要求打标 `DOWN_JUMP` / `WAIT`，跳跃点会被稀疏采样记成
    普通 WALK。真走到对面平台靠的是 walk_to_x 能走通；走不通就失败返回，
    不自己发明「跳一下试试」——那是 04 拓扑边的职责，不是回放的。
    """

    def __init__(self, cfg: Optional[dict] = None, log=None):
        self.cfg = cfg or config.get()
        c = dict(self.cfg.get("waypoint") or {})
        self.wait_sec = float(c.get("wait_sec", 1.0))
        self.walk_tol = int(c.get("walk_tolerance", 18))
        self.walk_speed = float((self.cfg.get("pathfind") or {}).get("walk_speed", 125.0))
        self.log = log

    def _log(self, s: str) -> None:
        if self.log:
            try:
                self.log(s)
            except Exception:
                pass

    def play(self, src, motion, get_x, get_y=None, pg=None,
             stop_ev=None, on_step=None) -> PlayResult:
        """按顺序回放。`src` 可以是 WaypointManager 或 Waypoint 列表。"""
        pts: List[Waypoint] = list(getattr(src, "points", src) or [])
        res = PlayResult(total=len(pts))
        if not pts:
            res.reason = "没有航点"
            return res
        if motion is None:
            res.reason = "没有动作执行器"
            return res

        for i, w in enumerate(pts):
            if stop_ev is not None and stop_ev.is_set():
                res.reason = "被停止"
                return res
            act = str(w.action or WALK).upper()
            if act == END:
                res.done = i
                res.ok = True
                return res
            if act == WAIT:
                wait = self.wait_sec
                if i + 1 < len(pts):
                    d = float(pts[i + 1].t) - float(w.t)
                    if d > 0:
                        wait = d
                self._log("[回放] 第%d点 WAIT %.2fs" % (i + 1, wait))
                time.sleep(max(0.0, min(10.0, wait)))
            elif act == DOWN_JUMP:
                self._log("[回放] 第%d点 DOWN_JUMP (%.0f,%.0f)" % (i + 1, w.x, w.y))
                if not motion.down_jump(get_y):
                    res.reason = "第%d点下跳失败" % (i + 1)
                    return res
            else:
                cur = get_x()
                dist = abs(float(w.x) - float(cur)) if cur is not None else 0.0
                to = max(float(motion.c_walk.get("timeout", 3.5)),
                         dist / max(1.0, self.walk_speed) * 1.6)
                ok = motion.walk_to_x(float(w.x), get_x, tolerance=self.walk_tol,
                                      platform_bounds=_bounds_of(pg, w.platform),
                                      stop_event=stop_ev, timeout_sec=to)
                if not ok:
                    res.reason = "第%d点走位没到 x=%.0f" % (i + 1, float(w.x))
                    return res
            res.done = i + 1
            if on_step is not None:
                try:
                    on_step(i, res.done, w)
                except Exception:
                    pass
        res.ok = True
        return res
