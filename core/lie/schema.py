"""公共数据结构（Cand / TrackState / TargetLock）。"""

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class Cand:
    cx: float
    cy: float
    w: float
    h: float
    conf: float = 1.0


@dataclass
class TrackState:
    tid: int
    qx: float                  # 石盘坐标系 x
    qy: float                  # 石盘坐标系 y
    vx: float = 0.0            # 石盘净速度 px/s
    vy: float = 0.0
    n: int = 1
    miss: int = 0
    seed_hit: bool = False
    score: float = 0.0         # [03] 综合判真分
    hist: List[Tuple[float, float, float]] = field(default_factory=list)


@dataclass
class TargetLock:
    x: float                   # 最终输出给 [05] 的盘内坐标
    y: float
    mode: str                  # "LOCK" | "COAST" | "LOST"
    conf: float = 0.0
