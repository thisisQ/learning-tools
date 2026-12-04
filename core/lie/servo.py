"""[05] 控鼠：绿准心视觉闭环 + 白手套出界检测 + Pico `move_by` 硬件报文。

为什么优先读绿准心而不是 `GetCursorPos()`
----------------------------------------
`core/input_driver.py` 的注释里记过：岩石区内游戏画的是**自绘绿十字准心**，
系统光标可能被隐藏或锁死，`GetCursorPos()` 读到的不是盘内真实位置。
而绿准心（`G - max(R,B) > 30`，实测绿度峰值 153）在米黄岩石里几乎不存在，
是干净的视觉锚点。

坐标系注意（重构时留的坑，已在代码里显式处理）
-------------------------------------------
`lock.x/y` 是**盘内坐标**、绿准心也是盘内坐标，但 `driver.position()` 给的是
**屏幕坐标**。三者的换算需要一个窗口客户区原点 `origin`。原骨架直接拿屏幕坐标
减 `arena_xy`（帧内坐标），差一个窗口偏移量 —— 这里加 `origin` 参数显式补上，
默认 `(0, 0)` 只保证"窗口贴左上角"的情形正确。**属文档外补丁，需你确认**
（`win32gui.ClientToScreen` 或 `core/window.client_rect()` 可直接给这个原点）。
"""

from typing import Optional, Tuple

import cv2
import numpy as np

from .schema import TargetLock

GREEN_DOM = 30          # G - max(R,B) > 30 才算准星（core/lie_legacy.py 同口径）
GREEN_MIN = 170         # 亮度下限，防暗部噪点
GREEN_PIXELS = 12       # 至少这么多绿像素才认
GLOVE_HIT = 0.80        # 白手套模板分


def load_glove(asset_dir: str) -> Optional[np.ndarray]:
    """读 assets/lie_ui/glove.png，返回 BGR（无 alpha）。缺失返回 None。"""
    import os
    p = os.path.join(asset_dir, "glove.png")
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if im is None:
        return None
    if im.ndim == 3 and im.shape[2] == 4:
        return im[:, :, :3]
    return im


def detect_crosshair_or_glove(
    arena_bgr: np.ndarray,
    glove_tpl: Optional[np.ndarray] = None,
) -> Tuple[str, float, float]:
    """优先抠绿十字准心；若丢失且命中白手套模板则报出界。"""
    b, g, r = cv2.split(arena_bgr)
    g16 = g.astype(np.int16)
    green_mask = ((g16 > GREEN_MIN) & (g16 - r > GREEN_DOM)
                  & (g16 - b.astype(np.int16) > GREEN_DOM))
    ys, xs = np.where(green_mask)
    if len(xs) >= GREEN_PIXELS:
        return "GREEN", float(np.median(xs)), float(np.median(ys))

    if (glove_tpl is not None
            and arena_bgr.shape[0] >= glove_tpl.shape[0]
            and arena_bgr.shape[1] >= glove_tpl.shape[1]):
        res = cv2.matchTemplate(arena_bgr, glove_tpl, cv2.TM_CCOEFF_NORMED)
        _, sc, _, loc = cv2.minMaxLoc(res)
        if sc >= GLOVE_HIT:
            return "OUT_OF_ARENA", float(loc[0]), float(loc[1])

    return "UNKNOWN", 0.0, 0.0


class MouseServo:
    """[05] 绿准心视觉闭环 + 指数平滑 + Pico move_by 控鼠。

    `alpha` 默认 1.0（直追准心，不做平滑）
    ------------------------------------
    `tools/lie/probe_servo_sim.py` 离线验收（同一批 1085 帧）：`alpha=0.45` 在
    `lag0/lag1` 只有 59.0%/58.5%，**掉在 passRatio 60% 线下面**；`alpha=1.0` 是
    63.0%/62.4%，`t>=2P` 段直接从 63.9% 抬到 79.0%。指数平滑在这里纯属白送滞后
    （锁点本身已经是 [01] 的低频输出，再平滑一次只是把误差积分进下一帧）。
    """

    def __init__(self, driver, alpha: float = 1.0, max_step: int = 40,
                 glove_tpl: Optional[np.ndarray] = None,
                 origin: Tuple[int, int] = (0, 0)) -> None:
        self.driver = driver          # core.input_driver.InputDriver 实例
        self.alpha = alpha
        self.max_step = max_step
        self.glove_tpl = glove_tpl
        self.origin = (int(origin[0]), int(origin[1]))
        self._fx: Optional[float] = None
        self._fy: Optional[float] = None
        self.last_state = "UNKNOWN"

    def reset(self) -> None:
        self._fx = None
        self._fy = None
        self.last_state = "UNKNOWN"

    def step(self, arena_xy: Tuple[int, int], arena_bgr: np.ndarray,
             lock: TargetLock) -> None:
        if lock.mode == "LOST":
            return

        if self._fx is None or self._fy is None:
            self._fx, self._fy = lock.x, lock.y
        else:
            self._fx += self.alpha * (lock.x - self._fx)
            self._fy += self.alpha * (lock.y - self._fy)

        state, gx, gy = detect_crosshair_or_glove(arena_bgr, self.glove_tpl)
        self.last_state = state
        if state == "GREEN":
            cx, cy = gx, gy
        else:
            sx, sy = self.driver.position()
            cx = sx - self.origin[0] - arena_xy[0]
            cy = sy - self.origin[1] - arena_xy[1]

        dx = int(round(self._fx - cx))
        dy = int(round(self._fy - cy))
        dx = max(-self.max_step, min(self.max_step, dx))
        dy = max(-self.max_step, min(self.max_step, dy))
        if dx or dy:
            self.driver.move_by(dx, dy)

    def click_at(self, xy: Tuple[int, int]) -> None:
        """DONE 阶段自动点击结算弹窗确认按钮（坐标是**帧内**）。"""
        self.driver.click(int(xy[0]) + self.origin[0], int(xy[1]) + self.origin[1])
