# -*- coding: utf-8 -*-
"""L3 水平运动学模型（01 §7）。

存在意义：小地图 1 个像素对应世界 15~40px，黄点是量子化的。直接把量化坐标喂给
控制器，人会像踩台阶一样一顿一顿。这里用「按键推力积分 + 阻力衰减」的预测值兜住
两次观测之间的空档，再用观测软校准。

铁律：
1. **EMA 只喂速度，不喂坐标**（01 §8.3）。坐标一旦被平滑，换向时会产生相位滞后，
   抓绳要对准时那几十毫秒的滞后就是抓空。
2. 偏差超过一个量化步长就**强制重置**，不要慢慢拉 —— 那是被击退/坠落/传送，
   不是量化误差，硬拉回来会让模型持续输出错误速度。
"""

from __future__ import annotations

from typing import Optional


class HorizontalMotionModel:
    def __init__(self, cfg: dict = None):
        c = (cfg or {}).get("motion_model", {}) if isinstance(cfg, dict) else {}
        self.speed_percent = float(c.get("speed_percent", 100.0))
        self.v_max = float(c.get("v_max", 70.0)) * self.speed_percent / 100.0
        self.push_accel = float(c.get("push_accel", 1500.0))
        self.drag_accel = float(c.get("drag_accel", 900.0))
        self.quantum = float(c.get("quantum", 40.0))
        self.soft = float(c.get("soft_weight", 0.3))      # 观测占比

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
        """用观测校准预测值。返回校准后的 x。"""
        if self.x is None:
            self.x = float(raw_x)
            self.vx = 0.0
            self.last_t = now or self.last_t
            return self.x
        diff = float(raw_x) - self.x
        if abs(diff) <= self.quantum:
            # 量化误差范围内：软拉齐，保留速度
            self.x = self.x * (1.0 - self.soft) + float(raw_x) * self.soft
        else:
            # 跳变（击退/坠落/传送）：直接重置，速度清零
            self.x = float(raw_x)
            self.vx = 0.0
        if now:
            self.last_t = now
        return self.x

    def value(self, now: Optional[float] = None) -> Optional[float]:
        if now is not None:
            return self.predict(now)
        return self.x
