"""探针共用：一个「旧口径」的最小屏幕坐标跟踪器。

`core/lie_track.py` 里的 `RigidVote` 已在 2026-12-04 删除（刚体相对位移方差判据被
实测证伪：框心噪声 10.4px/帧，而真身每帧只走 4px）。但一批历史探针是靠它的
`tracks[].hist` 来复现当时的结论的，所以把**只保留跟踪、不含投票**的那部分
搬到这里，让那些探针继续可跑。它不参与生产逻辑，只服务 tools/probe_lie_*.py。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Sequence

import numpy as np

from core.lie_track import Cand, hungarian

REL_TOL = 5.0        # 旧判据阈值，探针拿它画红线用
MATCH_GATE = 55.0
MAX_MISS = 5
REL_WIN = 26


@dataclass
class ProbeTrack:
    tid: int
    cx: float
    cy: float
    w: float
    h: float
    t0: float
    t_last: float
    n: int = 1
    conf: float = 0.0
    hist: List = field(default_factory=list)
    vx: float = 0.0
    vy: float = 0.0

    def __post_init__(self):
        if not self.hist:
            self.hist = [(self.t_last, self.cx, self.cy)]


class ScreenTracker:
    """屏幕坐标匈牙利跟踪，漏检给 MAX_MISS 帧宽限（与旧 RigidVote 的 _match 一致）。"""

    def __init__(self, dt_hint: float = 0.032, gate: float = MATCH_GATE,
                 max_miss: int = MAX_MISS, **_ignored):
        self.dt = float(dt_hint)
        self.gate = float(gate)
        self.max_miss = int(max_miss)
        self.tracks: List[ProbeTrack] = []
        self.acc_x = 0.0
        self.acc_y = 0.0
        self._next_id = 0

    def update(self, t: float, cands: Sequence[Cand]) -> dict:
        live = [tr for tr in self.tracks if t - tr.t_last <= self.dt * (self.max_miss + 1)]
        hit = set()
        if live and cands:
            C = np.full((len(live), len(cands)), 1e6)
            for i, tr in enumerate(live):
                gap = t - tr.t_last
                px, py = tr.cx + tr.vx * gap, tr.cy + tr.vy * gap
                for j, c in enumerate(cands):
                    d = math.hypot(c.cx - px, c.cy - py)
                    if d <= self.gate:
                        C[i, j] = d
            for i, j in hungarian(C):
                if C[i, j] >= 1e5:
                    continue
                tr, c = live[i], cands[j]
                gap = t - tr.t_last
                if gap > 1e-6:
                    tr.vx = 0.6 * tr.vx + 0.4 * (c.cx - tr.cx) / gap
                    tr.vy = 0.6 * tr.vy + 0.4 * (c.cy - tr.cy) / gap
                tr.cx, tr.cy, tr.w, tr.h = c.cx, c.cy, c.w, c.h
                tr.t_last = t
                tr.n += 1
                tr.conf = 0.7 * tr.conf + 0.3 * c.conf if tr.conf else c.conf
                tr.hist.append((t, c.cx, c.cy))
                if len(tr.hist) > REL_WIN:
                    tr.hist.pop(0)
                hit.add(j)
        keep = list(live)
        for j, c in enumerate(cands):
            if j in hit:
                continue
            tr = ProbeTrack(self._next_id, c.cx, c.cy, c.w, c.h, t, t, 1, c.conf)
            self._next_id += 1
            keep.append(tr)
        self.tracks = keep
        gel = [tr for tr in self.tracks if t - tr.t0 >= 0.4]
        return dict(t=t, tracks=self.tracks, mature=len(gel), group=[], lone=gel,
                    ready=False, shift=(0.0, 0.0), offset=(0.0, 0.0))
