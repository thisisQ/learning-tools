# -*- coding: utf-8 -*-
"""L3 水平运动学模型（01 §7）。

存在意义：小地图 1 个像素对应世界 15~40px，黄点是量子化的。两次观测之间是空档，
这里用「按键推力积分 + 阻力衰减」把 x 往前推（`predict`），观测到了就直接对齐
（`correct`），不留任何平滑。

2026-12-02 用内存真值实测后砍掉了原来的 EMA 软拉齐（`soft_weight=0.3`）：
- 静止时 raw 零抖动：1740 帧里视觉 x 只出现过 2 个取值，每个静止点内部 sd=0.000，
  平滑没有任何防抖可做；
- 走动时台阶恒为一格（15/16/17px，中位 16.09），恰好等于 quantum，
  `abs(diff) <= quantum` 恒成立 → 60 秒里**重置分支执行 0 次**，369 帧全走 EMA；
- 代价是 x 稳定落后 raw 平均 1.8px、最大 11.26px（123px/s 下约 15~90ms）。
  这正是「走位判没到 → 再走 → 过冲 → 回摆」的输入侧成因。
去偏移拟合的结论是：视觉链路真滞后 ≤3ms，之前报的 86ms/166ms 是量化残差
被当成时延折算出来的假象。

保留的唯一判据：**跨多格跳变就清速度**（`JUMP_RESET_PX`）。那是击退/坠落/传送，
不是量化，velocity 若留着会让 `predict()` 带着旧速度继续往外冲。
"""

from __future__ import annotations

from typing import Optional

# 跳变门限（世界px）：实测被怪撞 0.45s 内瞬跳 70~80px，正常台阶最大 17px。
# 取 48 是两者的中间地带，且不依赖 quantum（各图 quantum 9~16，乘 3 会摇摆）。
JUMP_RESET_PX = 48.0


class HorizontalMotionModel:
    def __init__(self, cfg: dict = None):
        c = (cfg or {}).get("motion_model", {}) if isinstance(cfg, dict) else {}
        self.speed_percent = float(c.get("speed_percent", 100.0))
        self.v_max = float(c.get("v_max", 70.0)) * self.speed_percent / 100.0
        self.push_accel = float(c.get("push_accel", 1500.0))
        self.drag_accel = float(c.get("drag_accel", 900.0))
        self.quantum = float(c.get("quantum", 40.0))

        self.x: Optional[float] = None
        self.vx = 0.0
        self.last_t = 0.0
        self.direction = 0          # -1 左 / 0 停 / +1 右
        self.blocked = False        # 撞墙/被挡，推力无效

    # ------------------------------------------------------------ 外部驱动
    def reset(self, x: Optional[float] = None) -> None:
        self.x = x
        self.vx = 0.0
        self.last_t = 0.0
        self.direction = 0
        self.blocked = False

    def set_direction(self, direction: int, blocked: bool = False) -> None:
        """上层按键决策完必须调一次，否则模型不知道该往哪推。"""
        self.direction = 0 if direction == 0 else (1 if direction > 0 else -1)
        self.blocked = bool(blocked)

    # ------------------------------------------------------------ 推进
    def predict(self, now: float) -> Optional[float]:
        """按当前按键状态把 x 往前推 dt。"""
        if self.x is None:
            self.last_t = now
            return None
        if self.last_t <= 0:
            self.last_t = now
            return self.x
        dt = min(0.25, max(0.0, now - self.last_t))
        self.last_t = now
        if dt <= 0:
            return self.x

        if self.direction != 0 and not self.blocked:
            self.vx += self.direction * self.push_accel * dt
        else:
            if self.vx > 0:
                self.vx = max(0.0, self.vx - self.drag_accel * dt)
            elif self.vx < 0:
                self.vx = min(0.0, self.vx + self.drag_accel * dt)
        if self.vx > self.v_max:
            self.vx = self.v_max
        elif self.vx < -self.v_max:
            self.vx = -self.v_max
        self.x += self.vx * dt
        return self.x

    # ------------------------------------------------------------ 校准
    def correct(self, raw_x: float, now: float = 0.0) -> float:
        """用观测校准预测值。返回校准后的 x。

        观测即坐标：不做任何平滑（理由见模块 docstring）。只在跨多格跳变时
        清速度，防 `predict()` 带着被击退前的旧速度继续往外推。
        """
        if self.x is None:
            self.x = float(raw_x)
            self.vx = 0.0
            self.last_t = now or self.last_t
            return self.x
        diff = float(raw_x) - self.x
        self.x = float(raw_x)
        if abs(diff) > JUMP_RESET_PX:
            # 击退/坠落/传送：速度作废
            self.vx = 0.0
        if now:
            self.last_t = now
        return self.x

    def value(self, now: Optional[float] = None) -> Optional[float]:
        if now is not None:
            return self.predict(now)
        return self.x
