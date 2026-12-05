"""串轨用的一一分配与 IoU（匈牙利最小代价，O(n^3)，不引 scipy）。

从 `tools/probe_yolo_pick.py` 原样搬出来给 `[01] YoloDetector` 复用：
探针里已验证过的那份实现（`probe_yolo_pick` 68%/70% 就是跑它），
这里只做接口改名，数值路径一字未动。
"""

from __future__ import annotations

import numpy as np


def assign_min_cost(C: np.ndarray):
    """最小代价一一分配（e-maxx 匈牙利），返回 [(row, col)]。"""
    n, m = C.shape
    if n == 0 or m == 0:
        return []
    tr = False
    if n > m:
        C = C.T
        n, m = m, n
        tr = True
    INF = 1e18
    u = np.zeros(n + 1)
    v = np.zeros(m + 1)
    p = np.zeros(m + 1, int)
    way = np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = np.full(m + 1, INF)
        used = np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = C[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = [(p[j] - 1, j - 1) for j in range(1, m + 1) if p[j] != 0]
    return [(c, r) for r, c in out] if tr else out


def iou_xywh(a, b) -> float:
    """a, b = (cx, cy, w, h) -> IoU。任一宽高 <=0 返回 0。"""
    if a[2] <= 0 or a[3] <= 0 or b[2] <= 0 or b[3] <= 0:
        return 0.0
    ax1, ay1 = a[0] - a[2] * 0.5, a[1] - a[3] * 0.5
    ax2, ay2 = a[0] + a[2] * 0.5, a[1] + a[3] * 0.5
    bx1, by1 = b[0] - b[2] * 0.5, b[1] - b[3] * 0.5
    bx2, by2 = b[0] + b[2] * 0.5, b[1] + b[3] * 0.5
    iw = min(ax2, bx2) - max(ax1, bx1)
    ih = min(ay2, by2) - max(ay1, by1)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    ua = a[2] * a[3] + b[2] * b[3] - inter
    return inter / ua if ua > 0 else 0.0
