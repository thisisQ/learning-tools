"""[02a] 阶段状态机 + 石盘定位 + 白光锁种 + 自动结算关窗。

融合三件事，全部复用已实测过的旧实现（`core/lie_legacy.py`），不重写判据：
  * 石盘定位：`ArenaLocator`，1/4 降采样 5.8ms，命中 0.81~0.87 / 未开 0.32；
  * 白光锁种：`>210` 亮像素 + 最大连通域质心，倒计时 7835 / 追踪 392；
  * 原版 UI 特效：`assets_ui`，alpha>180 掩膜 + `TM_CCORR_NORMED`。

切 TRACK 的双保险
-----------------
1. 见到 `cd_start`（"开始"发光字）→ 立刻切；
2. 或亮像素跌破 `BRIGHT_MISS=1500` 连续 `TRACK_SEC=0.10s` → 切。
单靠任一条都会被压缩毛刺/闪白骗到，所以两条取"或"，并用 0.10s 防抖。
"""

from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np

from core.lie_legacy import (
    BOTTOM_EXCLUDE, BRIGHT_MISS, COUNT, DONE, DONE_SEC, ENTER_SEC, EXIT_SEC,
    IDLE, NOTICE, SEED_EMA, TOP_EXCLUDE, TRACK, TRACK_SEC, WHITE_ON,
    ArenaLocator,
)

from .assets_ui import EffectMatcher, LieUIAssets

# arena 裁切把窗口最右一列（x=W-1，整列 339 像素灰度 249）一起切了进来，
# 它恒 > WHITE_ON=210。COUNT 前段白形面积比它大所以没事；TRACK 切换前
# 0.01~0.04s 白形被水波折射打碎、面积掉到 <339，最大连通域就换成这条白边，
# 质心 (749,325) 经 SEED_EMA=0.35 把 seed 从 (374,250) 拖到
# (526,263)/(496,275)/(592,286)（第 22/24/26 局实测，偏 124~220px），
# 盲区兜底随后就锁在这个错点上。右切片不改变 cx 原点，不需要补偿。
EDGE_EX = 3


@dataclass
class StageOut:
    phase: str
    arena_xy: Optional[Tuple[int, int]]          # 石盘左上角（帧内坐标）
    arena_bgr: Optional[np.ndarray]              # 750x500 裁切石盘图
    seed: Optional[Tuple[float, float]]          # COUNT 锁到的真身起点（盘内坐标）
    confirm_btn: Optional[Tuple[int, int]]       # DONE 阶段要点的确认按钮（帧内坐标）


class StageManager:
    """[02a] 原版 UI 模板 + Alpha 特效匹配 + >210 亮像素白光锁种。"""

    def __init__(self, asset_dir: str = "", log=None) -> None:
        self.log = log or (lambda m: None)
        # ArenaLocator 需要 directory 关键字；asset_dir 为空时它自己回落到
        # core.lie_legacy.assets_dir()（默认 D:/BeiDou_Shapes_v4_Release/shapes_sim_assets）
        self.locator = ArenaLocator(directory=asset_dir, downscale=0.25, log=self.log) \
            if asset_dir else ArenaLocator(downscale=0.25, log=self.log)
        self.ui = LieUIAssets(asset_dir, log=self.log)
        self.fx = EffectMatcher(asset_dir, log=self.log)
        self.reset()

    def reset(self) -> None:
        self.phase = IDLE
        self.seed: Optional[Tuple[float, float]] = None
        self._last_t: Optional[float] = None
        self._hit_sec = 0.0
        self._miss_sec = 0.0
        self._dark_sec = 0.0
        self._done_sec = 0.0

    # ---------------------------------------------------------------- 白光
    def _measure_white(self, arena_bgr: np.ndarray):
        """扣掉顶部倒计时带(156px)、底部 UI 线(5px)、右侧窗口白边(EDGE_EX)，
        提取实心纯白真身质心。

        返回 (质心或 None, 亮像素总数)。质心是**盘内坐标**。
        """
        gray = cv2.cvtColor(arena_bgr, cv2.COLOR_BGR2GRAY)
        roi = gray[TOP_EXCLUDE:-BOTTOM_EXCLUDE, :-EDGE_EX]
        mask = (roi > WHITE_ON).astype(np.uint8)
        cnt = int(mask.sum())
        if cnt < 200:
            return None, cnt
        n, _, st, cent = cv2.connectedComponentsWithStats(mask)
        if n <= 1:
            return None, cnt
        best_i = max(range(1, n), key=lambda i: st[i, cv2.CC_STAT_AREA])
        if st[best_i, cv2.CC_STAT_AREA] < 150:
            return None, cnt
        cx = float(cent[best_i][0])
        cy = float(cent[best_i][1]) + TOP_EXCLUDE
        return (cx, cy), cnt

    # ---------------------------------------------------------------- 主循环
    def update(self, frame_bgr: np.ndarray, t: float) -> StageOut:
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t

        # 1. 整帧 UI：预警提示 & 结算
        ui_state, btn_xy = self.ui.check_ui_state(frame_bgr)
        if ui_state == "PRE_NOTICE" and self.phase == IDLE:
            self.phase = NOTICE
        if ui_state in ("PASS", "FAIL") and self.phase != DONE:
            self.phase = DONE
            self._done_sec = 0.0
            return StageOut(DONE, None, None, self.seed, btn_xy)
        if ui_state in ("CONFIRM_PASS", "CONFIRM_FAIL"):
            # 结算弹窗还在（可能上一帧没来得及点）→ 继续报 DONE 并把按钮交出去
            self.phase = DONE
            return StageOut(DONE, None, None, self.seed, btn_xy)

        # 2. 定位石盘
        hit = self.locator.locate(frame_bgr)
        if hit is None:
            self._miss_sec += dt
            self._hit_sec = 0.0
            if self.phase in (COUNT, TRACK) and self._miss_sec >= EXIT_SEC:
                self.phase = DONE
                self._done_sec = 0.0
            elif self.phase == DONE:
                self._done_sec += dt
                if self._done_sec >= DONE_SEC:
                    self.reset()
            return StageOut(self.phase, None, None, self.seed, None)

        self._miss_sec = 0.0
        self._hit_sec += dt
        ax, ay, aw, ah = hit.arena()
        arena_bgr = frame_bgr[ay:ay + ah, ax:ax + aw]
        if arena_bgr.size == 0:
            return StageOut(self.phase, None, None, self.seed, None)

        # 3. 入局
        if self.phase in (IDLE, NOTICE) and self._hit_sec >= ENTER_SEC:
            self.phase = COUNT
            self.seed = None
            self._dark_sec = 0.0

        if self.phase == COUNT:
            center, cnt = self._measure_white(arena_bgr)
            if center is not None:
                if self.seed is None:
                    self.seed = center
                else:
                    self.seed = (self.seed[0] + SEED_EMA * (center[0] - self.seed[0]),
                                 self.seed[1] + SEED_EMA * (center[1] - self.seed[1]))
            fx_key, _ = self.fx.match(arena_bgr, keys=("start",))
            self._dark_sec = self._dark_sec + dt if cnt < BRIGHT_MISS else 0.0
            if fx_key == "start" or self._dark_sec >= TRACK_SEC:
                self.phase = TRACK

        elif self.phase == TRACK:
            fx_key, _ = self.fx.match(arena_bgr, keys=("pass", "fail"))
            if fx_key in ("pass", "fail"):
                self.phase = DONE
                self._done_sec = 0.0

        return StageOut(self.phase, (ax, ay), arena_bgr, self.seed, None)

    # ---------------------------------------------------------------- 离线入口
    def update_arena(self, arena_bgr: np.ndarray, t: float) -> StageOut:
        """给离线 `cycle_*` 切片回归用（跳过外围找盘，直接喂 750x500 石盘图）。"""
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        if self.phase == IDLE:
            self.phase = COUNT
            self.seed = None
            self._dark_sec = 0.0
        if self.phase == COUNT:
            center, cnt = self._measure_white(arena_bgr)
            if center is not None:
                if self.seed is None:
                    self.seed = center
                else:
                    self.seed = (self.seed[0] + SEED_EMA * (center[0] - self.seed[0]),
                                 self.seed[1] + SEED_EMA * (center[1] - self.seed[1]))
            fx_key, _ = self.fx.match(arena_bgr, keys=("start",))
            self._dark_sec = self._dark_sec + dt if cnt < BRIGHT_MISS else 0.0
            if fx_key == "start" or self._dark_sec >= TRACK_SEC:
                self.phase = TRACK
        elif self.phase == TRACK:
            fx_key, _ = self.fx.match(arena_bgr, keys=("pass", "fail"))
            if fx_key in ("pass", "fail"):
                self.phase = DONE
        return StageOut(self.phase, (0, 0), arena_bgr, self.seed, None)
