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
import math

import numpy as np

from core.lie_track import V_MAX

from .schema import TargetLock

GREEN_DOM = 30          # G - max(R,B) > 30 才算准星（core/lie_legacy.py 同口径）
GREEN_MIN = 170         # 亮度下限，防暗部噪点
GREEN_PIXELS = 12       # 至少这么多绿像素才认
GLOVE_HIT = 0.80        # 白手套模板分

JUMP_MULT = 3.0         # 允许位移 = JUMP_MULT * V_MAX * dt
JUMP_MIN = 40.0         # 下限：dt≈0 时也要能跟住正常步长（真身 110px/s）
JUMP_MAX = 120.0        # 上限：掉帧时别把门开成没门（0.5s 真身也只走 55px）
JUMP_REANCHOR = 0.30    # 连续拦截超过这么久 -> 强制重锚，只拦"单帧毛刺"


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
                 origin: Tuple[int, int] = (0, 0),
                 jump_gate: bool = True,
                 jump_min: float = JUMP_MIN,
                 jump_max: float = JUMP_MAX,
                 jump_reanchor: float = JUMP_REANCHOR) -> None:
        self.driver = driver          # core.input_driver.InputDriver 实例
        self.alpha = alpha
        self.max_step = max_step
        self.glove_tpl = glove_tpl
        self.origin = (int(origin[0]), int(origin[1]))
        self.jump_gate = bool(jump_gate)
        self.jump_min = float(jump_min)
        self.jump_max = float(jump_max)
        self.jump_reanchor = float(jump_reanchor)
        self._fx: Optional[float] = None
        self._fy: Optional[float] = None
        self._lx: Optional[float] = None   # 上一次**接受**的 lock（盘内）
        self._ly: Optional[float] = None
        self._lt: Optional[float] = None
        self._rej_sec = 0.0                # 连续拦截累计时长（s）
        self.last_jump = False             # 本帧 lock 是否被判为跳变毛刺
        self.last_state = "UNKNOWN"
        # 纯诊断（第 5 局要拆「锁↔绿准心 78px」）：本帧实际发给固件的相对位移，
        # 以及系统光标换算到盘内的坐标。`step()` 开头清零，没走到发包就是 0/None。
        # 注意 `driver.position()` 是**系统光标**，游戏开 Raw Input 时可能与盘内准星
        # 脱钩 —— 所以这两列只用来做「发出位移 vs 下一帧绿准心实际位移」的对比，
        # 不能直接当盘内鼠标位置用。
        self.last_dx = 0
        self.last_dy = 0
        self.last_cursor: Optional[Tuple[float, float]] = None

    def reset(self) -> None:
        self._fx = None
        self._fy = None
        self._lx = None
        self._ly = None
        self._lt = None
        self._rej_sec = 0.0
        self.last_jump = False
        self.last_state = "UNKNOWN"
        self.last_dx = 0
        self.last_dy = 0
        self.last_cursor = None

    def step(self, arena_xy: Tuple[int, int], arena_bgr: np.ndarray,
             lock: TargetLock, t: float = 0.0) -> None:
        self.last_dx = 0
        self.last_dy = 0
        self.last_cursor = None
        if lock.mode == "LOST":
            self.last_jump = False
            return

        # ---------------------------------------------------------- 跳变门
        # 实测（session 8）：18.4s 的 TRACK 里，t<7s 的 lock 速度 p50 是
        # **1057px/s**，而真身只有 110px/s（每帧 5.5px @20fps）——差 100 倍。
        # 不拦的话 `max_step=40` 追不上 400px 的跳变，鼠标会停在噪声峰和真身
        # 中间，两边都不算命中。
        #
        # 只拦「单帧毛刺」：连续拦截超过 `jump_reanchor` 就强制重锚。否则盲区
        # 里第一帧锚在假峰上，等 t>=P 真身在几百像素外出现时会被永远拦死。
        accepted = True
        if self.jump_gate and self._lx is not None:
            dt = 0.0 if self._lt is None else max(0.0, float(t) - self._lt)
            limit = min(self.jump_max, max(JUMP_MULT * V_MAX * dt, self.jump_min))
            d = math.hypot(float(lock.x) - self._lx, float(lock.y) - self._ly)
            if d > limit:
                self._rej_sec += dt
                accepted = self._rej_sec >= self.jump_reanchor
                if accepted:
                    self._rej_sec = 0.0     # 重锚：认这个新位置
            else:
                self._rej_sec = 0.0
        self.last_jump = not accepted
        self._lt = float(t)

        if accepted:
            self._lx, self._ly = float(lock.x), float(lock.y)
            if self._fx is None or self._fy is None:
                self._fx, self._fy = lock.x, lock.y
            else:
                self._fx += self.alpha * (lock.x - self._fx)
                self._fy += self.alpha * (lock.y - self._fy)
        elif self._fx is None:
            return                          # 从没有过有效目标，无处可去

        state, gx, gy = detect_crosshair_or_glove(arena_bgr, self.glove_tpl)
        self.last_state = state
        # 系统光标只读一次：诊断列要它，非 GREEN 分支的控制也要它。
        try:
            sx, sy = self.driver.position()
            self.last_cursor = (sx - self.origin[0] - arena_xy[0],
                                sy - self.origin[1] - arena_xy[1])
        except Exception:
            sx = sy = None
            self.last_cursor = None
        if state == "GREEN":
            cx, cy = gx, gy
        else:
            if sx is None:
                return                      # 读不到光标又没准心，这帧不动
            cx = sx - self.origin[0] - arena_xy[0]
            cy = sy - self.origin[1] - arena_xy[1]

        dx = int(round(self._fx - cx))
        dy = int(round(self._fy - cy))
        dx = max(-self.max_step, min(self.max_step, dx))
        dy = max(-self.max_step, min(self.max_step, dy))
        if dx or dy:
            self.driver.move_by(dx, dy)
        self.last_dx, self.last_dy = dx, dy

    def click_at(self, xy: Tuple[int, int]) -> None:
        """DONE 阶段自动点击结算弹窗确认按钮（坐标是**帧内**）。"""
        self.driver.click(int(xy[0]) + self.origin[0], int(xy[1]) + self.origin[1])
