"""[02b] 背景运动补偿：相邻帧稳像 + 盘内/石盘坐标互转。

`ShiftTracker` 从 `core/lie_track.py` 原样搬来，不重写：自带 `crosshair_mask`
把绿色准心抹平（准心不跟着背景走，会把相位相关拉偏），`phaseCorrelate` 出
亚像素位移，实测背景补偿 3.59px/帧 ≈ 112px/s。

坐标约定（三套，混用必炸）
-------------------------
* **帧内坐标**：整帧左上角为原点（`ArenaHit.arena()` 给的就是这个）。
* **盘内坐标**：石盘裁切图左上角为原点，等于 `帧内 - (ax, ay)`。
* **石盘坐标**：扣掉背景累积平移后的坐标，`to_disc = 盘内 - 累积位移`。
  真身在石盘坐标里才是"自己动"，诱饵在石盘坐标里是死的 —— 这是 [03] 判真的地基。
"""

from typing import Tuple

import numpy as np

from core.lie_track import ShiftTracker


class Stabilizer:
    """[02b] 背景运动补偿 + 坐标转换（盘内屏幕坐标 <-> 石盘坐标）。"""

    def __init__(self, shift_tracker: "ShiftTracker | None" = None) -> None:
        self.st = shift_tracker or ShiftTracker()
        self.ox = 0.0
        self.oy = 0.0

    def reset(self) -> None:
        self.st.reset()
        self.ox = 0.0
        self.oy = 0.0

    def step(self, arena_bgr: np.ndarray) -> Tuple[float, float, bool]:
        (dx, dy), _resp, ok = self.st.update(arena_bgr)
        if ok:
            self.ox += dx
            self.oy += dy
        return self.ox, self.oy, ok

    def to_disc(self, sx: float, sy: float) -> Tuple[float, float]:
        return sx - self.ox, sy - self.oy

    def to_screen(self, qx: float, qy: float) -> Tuple[float, float]:
        return qx + self.ox, qy + self.oy
