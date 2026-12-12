# -*- coding: utf-8 -*-
"""底部状态栏的血/蓝条读数（2026-12-12 新增）。

**为什么不读条上方那串「1116/1510」数字**：OCR 要处理字体缩放/描边/半透明底，
不稳；而条形填充比例在 164px 的槽上，1px 就是 0.6%，精度已经够用（阈值是几十个百分点
的事情）。这条结论是刻意的取舍，不要有人回头再加 OCR。

**ROI 怎么来的（实测标定，别凭感觉改）**：2026-12-12 17:2x 抓 `冒险岛怀旧服` 客户区
一帧 1366×768，逐行逐列扫颜色，得到两条**互相印证**的数据：

    HP 红条  y 747~762  槽 x 466~629   填充 466~587  ← 真值 1116/1510 = 73.9%
    MP 蓝条  y 747~762  槽 x 634~797   填充 634~698  ← 真值  108/270  = 40.0%

反推槽宽 164 / 163，只差 1px（≈0.6%），所以标定可信。口径换算成**客户区比例**，
窗口尺寸变了不会整体错位。

已知边界（都是实测过的，别当 bug 改）：
  · 条内的竖直刻度纹**不会切碎**红段（实测 122 列连续），所以判据可以很朴素。
  · 低血量时条会闪烁、受击会闪白，**单帧可能整条读不到** → 调用方必须做时序滤波
    （`BarReader`）或连续多拍确认，不能单帧触发喝药。
  · 读不到一律返回 `None`（而不是 0.0）：0.0 会让人以为「血空了」而疯狂喝药，
    而「ROI 失配 / 加载黑屏 / 角色死亡」这三种情况都该是**不动作**。
"""
from __future__ import annotations

from collections import deque
from typing import Dict, Optional

import numpy as np

# (x0, y0, x1, y1) —— 客户区比例，见模块注释里的实测值
HP_BAR = (0.34114, 0.97266, 0.46120, 0.99349)
MP_BAR = (0.46413, 0.97266, 0.58346, 0.99349)

# 一列里至少这个比例的像素是填充色，才算「这一列有填充」。
# 取 0.5 是为了扛上下各 1px 的边框/抗锯齿（16 行 → 需要 8 行）。
_MIN_COL = 0.5

# 填充段允许的断点宽度（px）。实测刻度纹不切碎，但换个 UI 皮肤可能会；
# 桥接 2px 的代价是宽度可能高估 1~2px（0.6~1.2%），换稳健划算。
_GAP = 2


def _rect_px(rect, w: int, h: int):
    x0, y0, x1, y1 = rect
    return (int(round(x0 * w)), int(round(y0 * h)),
            int(round(x1 * w)), int(round(y1 * h)))


def bar_rect(name: str, w: int, h: int):
    """返回像素 ROI（x0, y0, x1, y1），给诊断/自检用。"""
    return _rect_px(HP_BAR if name == "hp" else MP_BAR, w, h)


def read_bar(frame, rect, kind: str = "hp") -> Optional[float]:
    """读一条状态栏的填充比例，返回 0.0~1.0；读不到返回 ``None``。

    `kind` 只决定颜色判据：``"mp"`` 认蓝，其它认红。判据都是从实测像素里取的，
    见 `HP_BAR` 上方那段（红 `r>110 and r-g>45 and r-b>45`，蓝同理换 b 主导）。
    """
    if frame is None:
        return None
    try:
        h, w = frame.shape[:2]
    except AttributeError:
        return None
    if h < 32 or w < 32:
        return None
    x0, y0, x1, y1 = _rect_px(rect, w, h)
    x0, x1 = max(0, x0), min(int(w), x1)
    y0, y1 = max(0, y0), min(int(h), y1)
    if x1 - x0 < 8 or y1 - y0 < 3:
        return None

    sub = frame[y0:y1, x0:x1]
    b = sub[:, :, 0].astype(np.int16)
    g = sub[:, :, 1].astype(np.int16)
    r = sub[:, :, 2].astype(np.int16)
    if kind == "mp":
        fill = (b > 110) & (b - r > 45) & (b - g > 20)
    else:
        fill = (r > 110) & (r - g > 45) & (r - b > 45)

    cols = fill.sum(axis=0)
    need = max(2, int(round(sub.shape[0] * _MIN_COL)))
    filled = cols >= need
    idx = np.flatnonzero(filled)
    if idx.size == 0:
        return None                      # 整条没有填充色 → 不可信（见模块注释）

    # 条是从左往右填的：从左端起找右边缘，允许 _GAP 像素的断点。
    last = int(idx[0])
    for i in idx:
        i = int(i)
        if i - last > _GAP + 1:
            break
        last = i

    span = float(x1 - x0)
    pct = (last + 1) / span
    if pct < 0.0:
        pct = 0.0
    elif pct > 1.0:
        pct = 1.0
    return pct


class BarReader:
    """两条状态栏的时序滤波（中位数）。

    为什么必须有它：低血条闪烁 + 受击闪白会让**单帧**整条读成 `None` 或读成很低，
    直接拿去和阈值比就是「看到一帧 0% 就把整背包药喝光」。5 帧中位数（约 0.17s
    @30fps）能吃掉单帧污染，同时滞后小到可以接受。
    """

    def __init__(self, n: int = 5) -> None:
        self.n = max(1, int(n))
        self._buf: Dict[str, deque] = {"hp": deque(maxlen=self.n),
                                       "mp": deque(maxlen=self.n)}

    def clear(self) -> None:
        for v in self._buf.values():
            v.clear()

    def _one(self, kind: str, rect, frame) -> Optional[float]:
        v = read_bar(frame, rect, kind)
        buf = self._buf[kind]
        buf.append(v)
        vals = [x for x in buf if x is not None]
        # 多数帧都读不到 → 这一拍仍判「不可信」，不要把旧值当现值一直报下去
        if len(vals) * 2 < len(buf):
            return None
        return float(np.median(vals))

    def read(self, frame) -> Dict[str, Optional[float]]:
        return {"hp": self._one("hp", HP_BAR, frame),
                "mp": self._one("mp", MP_BAR, frame)}
