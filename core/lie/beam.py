"""[04] 单真身锁定：有观测就锁，丢帧 COAST 惯性滑行。

为什么不做「防跳变双门限」
-----------------------
曾经有 `jump_gate`（距离）+ `switch_score`（分数）两道门，思路是「已锁定时不
轻易换轨」。但 `[03]` 的 score 是 0~100 量纲，新起的轨第一帧只有 4.4 分
（速度 0 + 轨长 1/8），把 `switch_score` 从 70 一路降到 0 之后，这道门
`d > jump_gate and score < switch_score` 永远不成立 —— 变成死代码。

本轮又把 0/40/55/70 完整扫了一遍（1085 帧）：

    配置      全段    盲区   P..2P   t>=2P   LOCK%
    closed   45.9%   31.6%   35.9%   73.3%    82
    ss0      47.0%   17.0%   55.9%   70.9%    82
    ss40     47.3%   17.0%   56.4%   71.2%    80
    ss55     47.6%   16.8%   57.7%   70.9%    77
    ss70     46.0%   18.1%   55.3%   67.0%    70

最好的一档（55）只值 **+0.6 点**，且 LOCK 率从 82% 掉到 77% —— 换轨被拦直接
变成 COAST，实机更不稳。0.6 点在 548 帧样本上只有 6.5 帧，落在噪声里；而且
40→55 升、55→70 又掉，不单调。判无正收益，整段删除，不再保留死参数。

真身全局只有一个，诱饵随背景刚体运动、在石盘坐标里是死的，到这一层候选已经
被 `[03]` 的分数压成「一条」。这里只负责两件事：
  1. 有观测就锁；
  2. 丢帧按石盘速度惯性滑行，最多 `max_coast_sec`（0.35s）。
输出 `TargetLock`，模式 `LOCK / COAST / LOST`。
"""

from typing import Optional

from .schema import TargetLock, TrackState
from .stabilizer import Stabilizer


class BeamFilter:
    """[04] 单真身锁定：有观测就锁，丢帧 COAST 惯性滑行。"""

    def __init__(self, max_coast_sec: float = 0.35) -> None:
        self.max_coast_sec = max_coast_sec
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
        # qx/qy 还停在几秒前的旧位置，`[03]` 给啥都对不上。
        self.active_tid = None
        self.vx = self.vy = 0.0
        return TargetLock(0.0, 0.0, "LOST", 0.0)
