# -*- coding: utf-8 -*-
"""内存真值状态（只读，不进控制回路）。

内存给的是整数脚底坐标，既不受小地图量化（144 视口摊 2317 世界宽 → 1px=16）
也不受遮挡影响，适合拿来做三类事：

  * 标定视觉链路偏多少（raw 对 raw，两边同一套口径）；
  * 验证 PlatformGraph.snap 的参数（y_tol 要收到 5 才敢判「离地」）；
  * 定性 `+0x3C` 是不是 climbing 标志、给 on_floor 的 vy 门槛找阈值。

**不接 FSM**：00~05 文档要求最终脚本只靠图像，内存只做真值对照。任何把
NavState 喂进 motion/combat 的改动都算违规，改之前先看文档。

为什么 y_tol 从 40 收到 5
------------------------
40 是给视觉坐标留的抖动余量（小地图 1px 就是 16 世界px）。内存没有这个误差，
留 40 的后果是「起跳离地 38px 仍被判成站在平台上」→ 抓绳被按回地面，
2026-12-02 那次「吸附全灭」就是这么来的。5px 只吃整数取整和平台面插值的零头。

为什么速度要「0.08s 没动才归零」
--------------------------------
游戏逻辑帧可能比轮询慢，同一坐标会被读到两三次。每帧无条件差分的话速度会在
「0 / 真实值」之间抽，on_floor 的 vy 门槛跟着乱跳；所以坐标没变时沿用上一次
非零速度，静默够久才清零。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

# 内存真值专用的吸附参数（跟视觉那条路互不影响）
Y_TOL = 5.0
LADDER_TOL = 8.0
LADDER_PREFER = 6.0

VY_FLOOR = 40.0     # |vy| 超过它就不算踩实（防跳穿平台的那一帧）
ZERO_HOLD = 0.08    # 坐标静默多久后把速度归零（秒）


@dataclass
class NavState:
    """一次采样的真值状态。字段口径见类注释，y 全是世界坐标、向下为正。"""
    t: float
    raw_x: float                        # 脚底世界 X（内存 int32 x）
    raw_y: float                        # 脚底世界 Y（内存 int32 y）
    vx: float = 0.0                     # 水平速度 (px/s)，时间戳差分
    vy: float = 0.0                     # 垂直速度 (px/s)，时间戳差分
    on_floor: bool = False              # 是否踩实平台
    is_climbing: bool = False           # 是否挂在绳/梯上
    platform_id: Optional[int] = None   # on_floor=True 时有效
    ladder_id: Optional[int] = None     # is_climbing=True 时有效
    snap_mode: str = "none"             # "platform" | "ladder" | "none"
    snap_dy: float = 0.0                # raw_y - surface，对账用


ReadFn = Callable[[], Tuple[float, float, Optional[int]]]


class MemoryStateProvider:
    """把「读内存」变成 NavState。read_fn 返回 (x, y, climb_cand)。

    read_fn 抛异常（游戏没开、地址失效）时 poll 返回 None，不往外抛 ——
    调用方按帧丢弃即可，别让一条诊断链把主循环带崩。
    """

    def __init__(self, pg=None, read_fn: Optional[ReadFn] = None, *,
                 y_tol: float = Y_TOL, ladder_tol: float = LADDER_TOL,
                 ladder_prefer: float = LADDER_PREFER,
                 vy_floor: float = VY_FLOOR, zero_hold: float = ZERO_HOLD,
                 use_climb_flag: bool = False):
        self.pg = pg
        self.read_fn = read_fn
        self.y_tol = float(y_tol)
        self.ladder_tol = float(ladder_tol)
        self.ladder_prefer = float(ladder_prefer)
        self.vy_floor = float(vy_floor)
        self.zero_hold = float(zero_hold)
        # +0x3C 实测站立时也恒为 1（2026-12-02，1182 帧无一帧为 0），不是 climbing
        # 标志。强行按它吸绳会把「站在平台上」判成 none —— 默认关掉，只用几何证据。
        self.use_climb_flag = bool(use_climb_flag)

        self.last_raw: Optional[Tuple[float, float, Optional[int]]] = None
        self.fails = 0
        self._xy: Optional[Tuple[float, float]] = None
        self._t = 0.0          # 上次「坐标真的变了」的时刻，算速度的分母
        self._vx = 0.0
        self._vy = 0.0

    # ------------------------------------------------------------ 速度差分
    def _velocity(self, x: float, y: float, t: float) -> None:
        if self._xy is None:
            self._xy = (x, y)
            self._t = t
            return
        dx = x - self._xy[0]
        dy = y - self._xy[1]
        if dx != 0 or dy != 0:
            dt = t - self._t
            if dt > 1e-4:
                self._vx = dx / dt
                self._vy = dy / dt
                self._xy = (x, y)
                self._t = t
            return
        if t - self._t > self.zero_hold:
            # 静默够久：速度清零，同时把基准挪到「现在」。不挪的话下一次起步的
            # 分母会是「归零时刻 → 起步时刻」的整段静止时间，速度被摊成 0。
            self._vx = 0.0
            self._vy = 0.0
            self._t = t

    # ---------------------------------------------------------------- 采样
    def poll(self, t: Optional[float] = None) -> Optional[NavState]:
        if t is None:
            t = time.perf_counter()
        if self.read_fn is None:
            return None
        try:
            x, y, climb_cand = self.read_fn()
        except Exception:
            self.fails += 1
            return None
        x = float(x)
        y = float(y)
        self.last_raw = (x, y, climb_cand)

        self._velocity(x, y, t)

        mode = "none"
        dy = 0.0
        pid = None
        lid = None
        if self.pg is not None:
            flag = True if (self.use_climb_flag and climb_cand == 1) else None
            res = self.pg.snap(x, y, bias=0.0, climbing=flag,
                               y_tol=self.y_tol, ladder_tol=self.ladder_tol,
                               ladder_prefer=self.ladder_prefer)
            mode = res.mode
            dy = res.dy
            pid = res.platform_id
            lid = res.ladder_id

        is_climbing = (mode == "ladder")
        on_floor = (mode == "platform") and (abs(self._vy) < self.vy_floor)

        return NavState(
            t=t,
            raw_x=x,
            raw_y=y,
            vx=self._vx,
            vy=self._vy,
            on_floor=on_floor,
            is_climbing=is_climbing,
            platform_id=pid if on_floor else None,
            ladder_id=lid if is_climbing else None,
            snap_mode=mode,
            snap_dy=dy,
        )

    def reset(self) -> None:
        """换图 / 重连后清一次，别拿旧坐标算差分。"""
        self._xy = None
        self._t = 0.0
        self._vx = 0.0
        self._vy = 0.0
