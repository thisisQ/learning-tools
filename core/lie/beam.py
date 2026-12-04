"""[04] 单真身波束滤波：防跳变双门限 + 丢帧 COAST 惯性滑行。

为什么不是"多目标波束"
--------------------
真身全局只有一个，诱饵随背景刚体运动、在石盘坐标里是死的，所以到这一层
候选已经被 [03] 的分数压缩成"一条"。这里只负责三件事：
  1. 已锁定时不轻易换轨（换轨要过 `jump_gate` 距离 + 高分双门限）；
  2. 丢帧时按石盘速度惯性滑行，最多 `max_coast_sec`（0.35s）；
  3. 输出 `TargetLock`，模式 `LOCK / COAST / LOST`。
"""

import math
from typing import Optional

from .schema import TargetLock, TrackState
from .stabilizer import Stabilizer


class BeamFilter:
    """[04] 单真身波束滤波：防跳变双门限 + 丢帧 COAST 惯性滑行。"""

    def __init__(self, max_coast_sec: float = 0.35, jump_gate: float = 65.0,
                 switch_score: float = 0.0) -> None:
        self.max_coast_sec = max_coast_sec
        self.jump_gate = jump_gate
        # 换轨只要过 jump_gate 就放行。原先默认 70 分是硬门，但 [03] 的 score 是
        # `分/95` 量纲，正常轨都在 60~95 之间抖动，70 分这条门在有候选时几乎必然
        # 把真轨换轨拦死（--seed-oracle 消融里首锁 131px 掉到 30.7% 就是这个原因）。
        self.switch_score = switch_score
        self.active_tid: Optional[int] = None
        self.qx = 0.0
        self.qy = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.lost_sec = 0.0
        self.last_t: Optional[float] = None

    def reset(self) -> None:
        self.active_tid = None
        self.qx = self.qy = 0.0
        self.vx = self.vy = 0.0
        self.lost_sec = 0.0
        self.last_t = None

    def update(self, t: float, best: Optional[TrackState],
               stab: Stabilizer) -> TargetLock:
        dt = 0.0 if self.last_t is None else max(0.0, t - self.last_t)
        self.last_t = t

        # 双门限防跳变：已锁定时突然换轨且距离超 jump_gate，要更高分才允许
        if (best is not None and best.miss == 0
                and self.active_tid is not None and best.tid != self.active_tid):
            d = math.hypot(best.qx - self.qx, best.qy - self.qy)
            if d > self.jump_gate and best.score < self.switch_score:
                best = None

        if best is not None and best.miss == 0:
            self.active_tid = best.tid
            self.qx, self.qy = best.qx, best.qy
            self.vx, self.vy = best.vx, best.vy
            self.lost_sec = 0.0
            sx, sy = stab.to_screen(self.qx, self.qy)
            return TargetLock(sx, sy, "LOCK", min(1.0, best.score / 95.0))

        # 丢帧：按石盘速度惯性滑行（COAST）
        if self.active_tid is not None and self.lost_sec < self.max_coast_sec:
            self.lost_sec += dt
            self.qx += self.vx * dt
            self.qy += self.vy * dt
            sx, sy = stab.to_screen(self.qx, self.qy)
            return TargetLock(sx, sy, "COAST", 0.4)

        # COAST 也超时 -> 真丢。必须清 active_tid：不清的话真轨回来时
        # `best.tid != active_tid` 会走 jump_gate 分支，而此刻 qx/qy 还停在
        # 几秒前的旧位置，距离必然 > gate 且分数不够 → 永远重新锁不上。
        self.active_tid = None
        self.vx = self.vy = 0.0
        return TargetLock(0.0, 0.0, "LOST", 0.0)
