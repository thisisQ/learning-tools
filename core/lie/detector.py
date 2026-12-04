"""[01] 候选生成 —— 统一接口，[01] 判据可插拔。

现状（2026-12-04）
-----------------
真身单帧**判不出来**，这是物理结论不是训练问题：离屏渲染器零噪声实测，
真身在单帧里的贡献是一条 3~6px 的细亮骨架（max|Δ|=161），和岩石等高线同构；
背景 0.3s 自身变化 mean 45.4 > 真身盘内 33.9，短 lag 相减 SNR 物理上 < 1。
详见 `tools/archive/probe_lie_signal_budget.py`。

所以 [01] 目前是**空位**，先用两个确定性实现把 03→04→05 闭环打通：
  * `NullDetector`  —— 什么都不出（跑阶段机时用）；
  * `TruthDetector` —— 喂靶场/离屏渲染器的精确坐标（验 03/04/05 用）。
以后找到新判据（例如 `shapes_sdf.bin` 的 SDF 先验），只替换这一个文件，
下游一行不用改。
"""

from typing import Callable, Dict, Optional, Sequence, Tuple

import numpy as np

from .schema import Cand

DEFAULT_BOX = 131.0     # 真机白光 bbox 实测 126x127 ~ 131x131


class NullDetector:
    """不出任何候选。"""

    name = "null"

    def detect(self, arena_bgr: np.ndarray, t: float) -> Sequence[Cand]:
        return []


class TruthDetector:
    """把精确真值当候选（靶场 / 离屏渲染器 / 离线真值回归用）。

    truth 支持两种形态：
      * dict：{帧号或时间戳: (cx, cy)}，按 `t` 直接取；
      * callable：`truth(t) -> (cx, cy) | None`。
    """

    name = "truth"

    def __init__(self, truth, box: float = DEFAULT_BOX,
                 jitter: float = 0.0, seed: int = 0) -> None:
        self.truth = truth
        self.box = float(box)
        self.jitter = float(jitter)
        self._rng = np.random.default_rng(seed)

    def _at(self, t: float) -> Optional[Tuple[float, float]]:
        if callable(self.truth):
            return self.truth(t)
        if isinstance(self.truth, dict):
            return self.truth.get(t) or self.truth.get(round(t, 3))
        return None

    def detect(self, arena_bgr: np.ndarray, t: float) -> Sequence[Cand]:
        p = self._at(t)
        if p is None:
            return []
        x, y = float(p[0]), float(p[1])
        if self.jitter > 0:
            x += float(self._rng.normal(0, self.jitter))
            y += float(self._rng.normal(0, self.jitter))
        return [Cand(x, y, self.box, self.box, 1.0)]
