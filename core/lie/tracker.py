"""[03] 候选关联 + 判真打分（局部指派 + 运动学）。

坐标系：**全部在石盘坐标里算**。诱饵随背景刚体运动，进了石盘坐标就是死的；
真身在石盘坐标里以 110px/s 左右自己走。这是"判真"唯一站得住的依据
（单帧外观判不出来，见 detector.py 的说明）。

组件来源（原样搬，不重写）
------------------------
* `hungarian`（自写 Kuhn-Munkres，O(n^3)，不引 scipy）
* `V_MIN=125` / `V_MAX=220` / `TRUE_SPEED=80`（真机 spec `speed=110` 实测包络）
均来自 `core/lie_track.py`。
"""

from typing import List, Optional, Sequence, Tuple

import numpy as np

from core.lie_track import V_MAX, V_MIN, hungarian

from .schema import Cand, TrackState
from .stabilizer import Stabilizer

GATE_MIN = 30.0        # 指派门限下限（px）
GATE_V = 260.0         # 门限随 dt 放宽：真身 110px/s + 余量
MISS_MAX = 2           # 连续丢帧多久后放弃这条轨
VEL_EMA = 0.35         # 速度平滑，压单帧跳动
SEED_RADIUS = 40.0     # 起轨点离 seed 多近算"种子命中"

# 速度先验（软约束）：15 局服务端真值 speed 95~121（均值 109），取 105。
# 单位一律 px/s —— 实机常跑 30fps 而非 60fps，按"px/帧"算会整体错一倍。
V_PRIOR = 105.0        # px/s
V_TOL = 25.0           # px/s，图像 omega 反推 v 的误差量级（6~23%）
W_V = 0.6              # 速度先验权重，0 = 退回纯距离指派（现役行为）


class _Tr:
    __slots__ = ("tid", "qx", "qy", "vx", "vy", "n", "miss", "seed_hit")

    def __init__(self, tid: int, qx: float, qy: float, seed_hit: bool) -> None:
        self.tid = tid
        self.qx = qx
        self.qy = qy
        self.vx = 0.0
        self.vy = 0.0
        self.n = 1
        self.miss = 0
        self.seed_hit = seed_hit


class DiscTracker2:
    """[03] 局部指派 + 运动学打分。"""

    def __init__(self, gate: float = GATE_MIN, seed: Optional[Tuple[float, float]] = None) -> None:
        self.gate = float(gate)
        self.tracks: List[_Tr] = []
        self._next = 0
        self._last_t: Optional[float] = None
        self.seed = seed
        self._seed_q: Optional[Tuple[float, float]] = None

    # ------------------------------------------------------------------ seed
    def set_seed(self, seed: Optional[Tuple[float, float]]) -> None:
        """倒计时白光给的起点（**盘内坐标**）。下一帧起一条确定性轨。"""
        self.seed = seed
        self._seed_q = None

    def reset(self) -> None:
        self.tracks.clear()
        self._last_t = None
        self._seed_q = None

    # ------------------------------------------------------------------ 更新
    def update(self, t: float, arena_bgr: np.ndarray,
               cands: Sequence[Cand], stab: Stabilizer) -> List[TrackState]:
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t

        # 种子轨：盘内 -> 石盘坐标，只建一次
        if self.seed is not None and self._seed_q is None:
            self._seed_q = stab.to_disc(float(self.seed[0]), float(self.seed[1]))
            self.tracks.append(_Tr(self._next, self._seed_q[0], self._seed_q[1], True))
            self._next += 1

        # 候选转到石盘坐标
        cs = [stab.to_disc(c.cx, c.cy) for c in cands]

        # 预测位置
        pred = []
        for tr in self.tracks:
            pred.append((tr.qx + tr.vx * dt, tr.qy + tr.vy * dt))

        gate = max(self.gate, GATE_V * max(dt, 1e-3))
        nt, nc = len(self.tracks), len(cs)
        pairs: List[Tuple[int, int]] = []
        if nt and nc:
            cost = np.full((nt, nc), 1e6, np.float64)
            for i, (px, py) in enumerate(pred):
                tr = self.tracks[i]
                for j, (cx, cy) in enumerate(cs):
                    d = float(np.hypot(px - cx, py - cy))
                    if d > gate:
                        continue
                    # 用"上一帧实测位置 -> 本帧候选"的真实位移算速度，
                    # 不是到预测点的残差：漏帧时 qx/qy 已被预测推进，dt 仍是
                    # 单帧间隔，两者同尺度，不会把 v_obs 除歪。
                    if dt > 1e-6:
                        v_obs = float(np.hypot(cx - tr.qx, cy - tr.qy)) / dt
                        dev = min(abs(v_obs - V_PRIOR) / V_TOL, 3.0)
                    else:
                        dev = 0.0
                    cost[i, j] = d + W_V * V_TOL * dev
            pairs = [(i, j) for i, j in hungarian(cost)]

        used_t = {i for i, _ in pairs}
        used_c = {j for _, j in pairs}

        for i, j in pairs:
            tr = self.tracks[i]
            cx, cy = cs[j]
            if dt > 1e-6:
                vx = (cx - tr.qx) / dt
                vy = (cy - tr.qy) / dt
                tr.vx += VEL_EMA * (vx - tr.vx)
                tr.vy += VEL_EMA * (vy - tr.vy)
            tr.qx, tr.qy = cx, cy
            tr.n += 1
            tr.miss = 0

        for i, tr in enumerate(self.tracks):
            if i in used_t:
                continue
            tr.miss += 1
            tr.qx, tr.qy = pred[i]
            tr.vx *= 0.85
            tr.vy *= 0.85

        for j, (cx, cy) in enumerate(cs):
            if j in used_c:
                continue
            near_seed = (self._seed_q is not None
                         and np.hypot(cx - self._seed_q[0], cy - self._seed_q[1]) <= SEED_RADIUS)
            self.tracks.append(_Tr(self._next, cx, cy, near_seed))
            self._next += 1

        self.tracks = [tr for tr in self.tracks if tr.miss <= MISS_MAX]

        out: List[TrackState] = []
        for tr in self.tracks:
            out.append(TrackState(
                tid=tr.tid, qx=tr.qx, qy=tr.qy, vx=tr.vx, vy=tr.vy,
                n=tr.n, miss=tr.miss, seed_hit=tr.seed_hit,
                score=self.score(tr)))
        return out

    # ------------------------------------------------------------------ 打分
    @staticmethod
    def score(tr: _Tr) -> float:
        """0~100。够长 + 速度落在 125~220 + 起点对得上 → 高分。

        实测真身净速度 110~136px/s（spec `speed=110`），所以 V_MIN=125 那条
        其实偏严（真身 110 会被压分），这里用**软斜坡**：低于 V_MIN 按比例给分，
        不做一刀切 —— 硬门槛会把真身误杀，这是旧实现踩过的坑。
        """
        spd = float(np.hypot(tr.vx, tr.vy))
        if spd >= V_MIN:
            s_spd = 1.0 if spd <= V_MAX else max(0.0, 1.0 - (spd - V_MAX) / V_MAX)
        else:
            s_spd = spd / V_MIN
        s_len = min(1.0, tr.n / 8.0)
        s_seed = 1.0 if tr.seed_hit else 0.0
        return 100.0 * (0.45 * s_spd + 0.35 * s_len + 0.20 * s_seed)


def pick_best(tracks: Sequence[TrackState]) -> Optional[TrackState]:
    """选一条给 [04]：只考虑这一帧有观测的（miss==0）。"""
    live = [t for t in tracks if t.miss == 0]
    if not live:
        return None
    return max(live, key=lambda x: (x.score, x.n))
