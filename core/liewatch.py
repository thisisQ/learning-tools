"""测谎提示 / 结束确认框：两个模板判据（只做匹配，不抓屏）。

为什么要它
----------
冒险岛弹测谎时，挂机脚本还在按技能和方向键。键盘会打断测谎操作，鼠标又已经被
测谎程序独占。所以「认出提示图 → 冻结所有按键 → 等测谎结束 → 自动恢复打怪」。

调用方
------
`ui/hud.py::MainWindow._poll_lie`，主线程 5Hz 调一次，帧直接复用
`eng.vision.frame`（视觉线程本来就一直在抓，暂停也不停），**不另开抓屏线程**。
本模块只做纯匹配，不持有任何线程、不碰窗口、不碰按键。

判据来源
--------
- 提示图 `lie_1366.png`（88x89，按 0.5 缩到 44x45 再匹配）：整帧实测「空屏 0.48~0.51 /
  命中 0.94~1.00」，阈值 0.78 两边都留足余量。全分辨率也能用（空屏 0.43 / 命中 0.95），
  但要 11.7ms；半分辨率只要 **3.3ms**，5Hz 下 1.7% 单核，主线程感觉不到。
- 确认按钮 `btn_confirm_normal.png`（39x18）：TM_SQDIFF_NORMED + alpha 掩膜。
  2026-12-10 在**合成图**上实测「有按钮 0.0017 / 抹掉后 0.0992」，据此定过 0.03；
  **2026-12-14 实机复测真值只有 0.0416~0.0568**（同帧次优 0.1400、全图 p5 0.190）。
  合成图与实机的差别是**约 1 像素整体错位**（按钮位置对，分数不对），SQDIFF 对
  错位极敏感，所以 0.03 一直漏判。阈值改 **0.07**：两个实测真值都放行，离噪声
  0.14 还有 2 倍余量。
  **不能用 TM_CCORR_NORMED**：全图 p50 就有 0.89，毫无区分度。

为什么确认按钮只搜中央
----------------------
对话框居中，按钮落在客户区中心偏 (98, 58)。只搜中间一半，既省时间，也避免把
界面上的其它橙色元素错认成按钮。
"""

from __future__ import annotations

import os
from typing import Optional, Tuple

# 仓库根（`core/` 的上一级）。相对路径模板一律按它解析 —— config.json 里写
# `assets/btn_confirm_normal.png` 这种相对写法也能找到，不依赖启动时的 cwd。
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 提示图：用户给的 `lie_1366.png`（桌面原图，不进仓库）。
# 2026-12-15：桌面「冒险岛资源\ms」不在了，原图仍在 `Desktop\ms\images\`；
# 两个位置都认（新的在前），两处都不存在时由 templates_ok() 报出来。
# 缺模板绝不能再让 5Hz 轮询抛异常：它挂在 `_poll_combat` 里，一抛整段状态
# 发布（含世界坐标/黄十字/寻路要读的快照）都会被跳过。
_LIE_TPL_CANDIDATES = (
    r"C:\Users\43432\Desktop\ms\images\lie_1366.png",
    r"C:\Users\43432\Desktop\冒险岛资源\ms\images\lie_1366.png",
)
LIE_TPL = next((_p for _p in _LIE_TPL_CANDIDATES if os.path.exists(_p)),
               _LIE_TPL_CANDIDATES[0])
# 确认按钮：39x18，与 1366x768 客户区 1:1。**已入库**（2026-12-14）。
# 来源硬证据：D:\BeiDou_Shapes_v4_Release\shapes_sim_assets\assets_spec.json 的
# source_provenance 写着 client_dir=…/Maplestory_Classic_Data/…/aa/w、
# prefab_bundle=prefab_92f0a4d0…，即这张图是从**本客户端**解的；
# 它的 button_rect [242,125,39,18] 与 prefab 里 UIButtonConfirm 的
# RectTransform size=(39,18) pos=(242,-125) 分毫不差。
# 以前指向 D 盘只是「没入库」，不是「客户端换了」——别再把这条当成待修 bug。
CONFIRM_TPL = os.path.join(_ROOT, "assets", "btn_confirm_normal.png")

LIE_THR = 0.78          # 半分辨率：空屏 0.48~0.51 / 命中 0.94~1.00
LIE_SCALE = 0.5         # 提示图缩一半再比：11.7ms → 3.3ms，命中分只掉 0.06
CONFIRM_THR = 0.07      # 确认按钮：实机真值 0.0416~0.0568 / 同帧次优 0.140

# 确认按钮搜索范围（占整帧比例）：客户区中央 1/2 × 3/4
ROI = (0.25, 0.20, 0.75, 0.80)

_cache: dict = {}


def _cv2():
    import cv2
    return cv2


def _tpl(path: str):
    """读模板并缓存，返回 (灰度图, 掩膜 or None)。相对路径按仓库根解析。"""
    if path and not os.path.isabs(path):
        path = os.path.join(_ROOT, path)
    hit = _cache.get(path)
    if hit is not None:
        return hit
    cv2 = _cv2()
    import numpy as np

    raw = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if raw is None:
        raise FileNotFoundError(path)
    if raw.ndim == 2:
        g, mask = raw, None
    elif raw.shape[2] == 3:
        g, mask = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY), None
    else:
        # alpha 用来抠掉圆角透明区：不抠的话那圈 RGB=0 会把分数带偏
        g = cv2.cvtColor(raw[:, :, :3], cv2.COLOR_BGR2GRAY)
        mask = (raw[:, :, 3] >= 128).astype(np.uint8) * 255
    _cache[path] = (g, mask)
    return g, mask


def _gray(frame):
    import numpy as np

    cv2 = _cv2()
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    return np.ascontiguousarray(g)


def _scaled(tpl_path: str, scale: float):
    """按比例缩小模板并缓存（缩过的别再每次 resize）。"""
    key = ("scaled", tpl_path, scale)
    got = _cache.get(key)
    if got is not None:
        return got
    cv2 = _cv2()
    tg, _ = _tpl(tpl_path)
    if scale != 1.0:
        tg = cv2.resize(tg, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    _cache[key] = tg
    return tg


def match_lie(frame, thr: float = LIE_THR, tpl_path: Optional[str] = None,
              scale: float = LIE_SCALE) -> Tuple[bool, float]:
    """整帧找测谎提示图。返回 (是否命中, 最高相关分)。"""
    cv2 = _cv2()
    g = _gray(frame)
    if scale != 1.0:
        g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    tg = _scaled(tpl_path or LIE_TPL, scale)
    if tg.shape[0] > g.shape[0] or tg.shape[1] > g.shape[1]:
        return False, 0.0
    r = cv2.matchTemplate(g, tg, cv2.TM_CCOEFF_NORMED)
    _mn, mx, _mnl, _mxl = cv2.minMaxLoc(r)
    return bool(mx >= thr), float(mx)


def match_button(roi, thr: float = CONFIRM_THR, tpl_path: Optional[str] = None):
    """在**给定区域**里找确认按钮，不再二次裁比例 ROI。

    返回 (是否命中, 最小差异分, 左上角坐标)。
    `match_confirm()`（主线程，整帧 → 比例 ROI）和 `liebridge.ConfirmWatcher`
    （桥接线程，抓屏时已经裁成 400x240）都走这一个判据，避免两处口径走偏。
    """
    cv2 = _cv2()
    g = _gray(roi)
    tg, mask = _tpl(tpl_path or CONFIRM_TPL)
    if g.shape[0] < tg.shape[0] or g.shape[1] < tg.shape[1]:
        return False, 9.9, (0, 0)
    if mask is None:
        r = cv2.matchTemplate(g, tg, cv2.TM_SQDIFF_NORMED)
    else:
        r = cv2.matchTemplate(g, tg, cv2.TM_SQDIFF_NORMED, mask=mask)
    mn, _mx, mnl, _mxl = cv2.minMaxLoc(r)
    return bool(mn <= thr), float(mn), mnl


def match_confirm(frame, thr: float = CONFIRM_THR,
                  tpl_path: Optional[str] = None) -> Tuple[bool, float]:
    """中央区域找「确认」按钮。返回 (是否命中, 最小差异分；越小越像)。"""
    g = _gray(frame)
    h, w = g.shape[:2]
    roi = g[int(h * ROI[1]):int(h * ROI[3]), int(w * ROI[0]):int(w * ROI[2])]
    hit, sc, _loc = match_button(roi, thr=thr, tpl_path=tpl_path)
    return hit, sc


def templates_ok() -> Tuple[bool, str]:
    """启动时自检：两张模板都在、都能读。返回 (是否可用, 说明文字)。"""
    bad = []
    for p, name in ((LIE_TPL, "提示图"), (CONFIRM_TPL, "确认按钮")):
        if not os.path.exists(p):
            bad.append("%s 不存在：%s" % (name, p))
            continue
        try:
            _tpl(p)
        except Exception as e:
            bad.append("%s 读不了（%s）：%s" % (name, e, p))
    if bad:
        return False, "；".join(bad)
    lt, _ = _tpl(LIE_TPL)
    ct, _ = _tpl(CONFIRM_TPL)
    return True, "提示图 %dx%d / 确认按钮 %dx%d" % (
        lt.shape[1], lt.shape[0], ct.shape[1], ct.shape[0])
