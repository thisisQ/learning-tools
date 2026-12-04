"""原版 UI 素材加载 + 带 Alpha 掩膜的特效匹配。

本地目录（素材不进仓库）
----------------------
`assets/lie_ui/` 被 `.gitignore` 挡在仓库外（原版客户端解包切图，公开仓不放行）。
新机器 clone 下来要自己补这 19 个 PNG，缺哪个 `usable` 就少一路判据：

    chrome_dialog.png                     石盘外框（`ArenaLocator` 用，768x600）
    pre_notice_1~3.png                    开局预警
    cd_1~5.png  cd_start.png              倒计时 3/2/1 与"开始"
    res_pass.png  res_fail.png            结算大字
    confirm_pass.png  confirm_fail.png    确认弹窗
    btn_confirm_normal|hover|pressed.png  确认按钮三态
    crosshair.png  glove.png              准心 / 白手套

来源 `D:/BeiDou_Shapes_v4_Release/shapes_sim_assets/`（`effects/` 子目录里有 `cd_*`），
统一改成本文件名放进 `assets/lie_ui/`。默认目录常量见各工具的 `--asset-dir`。

为什么是 alpha 掩膜 + `TM_CCOEFF_NORMED`（2026-12-04 实测改口）
-------------------------------------------------------------
原计划用 `TM_CCORR_NORMED` + alpha 掩膜，实测**不可用**：在 60fps 录屏上
（`Desktop 2026.12.03 - 09.58.32.01.mp4`，石盘裁切 558,180,748,500）逐帧打分，

    组合                    有特效        无特效      结论
    CCORR + 掩膜            0.95~1.00    0.95~1.00   零区分度（CCORR 不去均值，
                                                     亮背景上恒接近 1）
    CCOEFF + 掩膜(inf→-1)   0.98 / 0.95  0.36~0.66   可用，门槛 0.85
    CCOEFF 无掩膜           0.55~0.84    0.34~0.52   偏弱（背景吃掉）

判据用**第三种**。掩膜必须留：它把"发光的 alpha 字心"和背景隔开，无掩膜时
`fail` 只有 0.52、`cd` 只有 0.69，和噪声分不开。

为什么 CCOEFF 会出现 inf：掩膜区域内**方差为 0**（纯色/全黑）时除零，OpenCV
返回 +inf。这在远离真值的位置很常见，全部归 -1 即可 —— 纯色块本来就不该匹配上
有纹理的字。`np.nan_to_num(posinf=-1)` 已处理。

实测时间线（同一段录屏，倒计时 3→2→1 清晰可读）：
    7.0s → cd3 0.98   8.0s → cd2 0.98   8.8s → cd1 0.98
    9.2s → start 0.98   28.0s → fail 0.95（本局 hitRatio 0%，失败局）
    12.0s / 20.0s / 26.0s（追踪段无特效）→ 全项 ≤0.58

性能
----
1/4 降采样（与 `ArenaLocator` 同一套口径，实测 5.8ms 可行）：
  * 全分辨率 750x500 配 112x207 模板约 4.3e9 次乘加，秒级，不能用；
  * 0.25 降采样后 187x125 配 28x52 模板约 1.7e7，单次 ~2ms。

⚠️ 阈值 `HIT` 是按 ArenaLocator 的 0.25 口径**暂定**的，尚未在 photo1 上实测
标定（旧实现只有 `TM_CCOEFF_NORMED` 的 0.4~0.7 数据，两者不可比）。
`tools/lie/replay_cycles.py` 跑通后应按实测分布重定，属**文档外补丁待确认**。
"""

import os
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

# 字心掩膜：alpha 高于此值才算"实心部分"
ALPHA_ON = 180
# 匹配降采样（与 ArenaLocator 一致）
UI_SCALE = 0.25
# 命中阈值：实测"有特效 0.95~0.98 / 无特效 ≤0.66"，取 0.85 居中
HIT = 0.85

# 逻辑键 -> 文件名（按重构计划落位后的命名）
UI_FILES = {
    "chrome": "chrome_dialog.png",
    "pre1": "pre_notice_1.png",
    "pre2": "pre_notice_2.png",
    "pre3": "pre_notice_3.png",
    "pass": "res_pass.png",
    "fail": "res_fail.png",
    "confirm_pass": "confirm_pass.png",
    "confirm_fail": "confirm_fail.png",
    "btn": "btn_confirm_normal.png",
    "btn_hover": "btn_confirm_hover.png",
    "crosshair": "crosshair.png",
    "glove": "glove.png",
    "start": "cd_start.png",
    "cd1": "cd_1.png",
    "cd2": "cd_2.png",
    "cd3": "cd_3.png",
    "cd4": "cd_4.png",
    "cd5": "cd_5.png",
}


class _Tpl:
    """一个带 alpha 掩膜的模板（灰度 + 掩膜，已按 scale 预缩放）。"""

    __slots__ = ("gray", "mask", "scale", "w", "h")

    def __init__(self, path: str, scale: float = UI_SCALE) -> None:
        self.gray = None
        self.mask = None
        self.scale = scale
        self.w = self.h = 0
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if im is None:
            return
        if im.ndim == 2:
            g = im
            m = np.full(im.shape, 255, np.uint8)
        elif im.shape[2] == 4:
            g = cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY)
            m = np.where(im[:, :, 3] > ALPHA_ON, 255, 0).astype(np.uint8)
        else:
            g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
            m = np.full(g.shape, 255, np.uint8)
        if m.sum() < 255 * 8:
            return
        if scale < 0.999:
            g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            m = cv2.resize(m, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        self.gray = np.ascontiguousarray(g.astype(np.float32))
        self.mask = np.ascontiguousarray(m)
        self.h, self.w = self.gray.shape[:2]

    @property
    def ok(self) -> bool:
        return self.gray is not None and self.w > 4 and self.h > 4


def _assets_dir(directory: str = "") -> str:
    if directory:
        return directory
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, "assets", "lie_ui")


def _match(img_gray: np.ndarray, tpl: _Tpl) -> Tuple[float, Tuple[int, int]]:
    """掩膜版相关。返回 (score, 左上角)。尺寸不够或模板不可用时 score=-1。

    `TM_CCOEFF_NORMED` + mask：去均值后再相关，亮背景不会虚高。
    掩膜内方差为 0 的窗口会除零出 +inf，一律归 -1（纯色块不该匹配有纹理的字）。
    """
    if not tpl.ok:
        return -1.0, (0, 0)
    H, W = img_gray.shape[:2]
    if H < tpl.h or W < tpl.w:
        return -1.0, (0, 0)
    r = cv2.matchTemplate(img_gray, tpl.gray, cv2.TM_CCOEFF_NORMED, mask=tpl.mask)
    r = np.nan_to_num(r, nan=-1.0, posinf=-1.0, neginf=-1.0)
    r[r > 1.0] = -1.0
    _, mx, _, loc = cv2.minMaxLoc(r)
    return float(mx), (int(loc[0]), int(loc[1]))


class EffectMatcher:
    """石盘区特效匹配（"开始" / 成功 / 失败 / 倒计时数字）。"""

    def __init__(self, asset_dir: str = "", scale: float = UI_SCALE,
                 log=None) -> None:
        self.dir = _assets_dir(asset_dir)
        self.scale = float(scale)
        self.log = log or (lambda m: None)
        self.tpl: Dict[str, _Tpl] = {}
        for key in ("start", "pass", "fail", "cd1", "cd2", "cd3", "cd4", "cd5"):
            p = os.path.join(self.dir, UI_FILES[key])
            t = _Tpl(p, self.scale)
            if t.ok:
                self.tpl[key] = t
        if not self.tpl:
            self.log("[测谎] 特效素材缺失: %s（特效判据不可用）" % self.dir)

    @property
    def usable(self) -> bool:
        return bool(self.tpl)

    def match(self, arena_bgr: np.ndarray, keys=("start",),
              hit: float = HIT) -> Tuple[Optional[str], float]:
        """在石盘区里找 keys 里分数最高的那个。返回 (键名或 None, 分数)。"""
        if not self.tpl or arena_bgr is None or arena_bgr.size == 0:
            return None, -1.0
        g = cv2.cvtColor(arena_bgr, cv2.COLOR_BGR2GRAY)
        if self.scale < 0.999:
            g = cv2.resize(g, None, fx=self.scale, fy=self.scale,
                           interpolation=cv2.INTER_AREA)
        g = np.ascontiguousarray(g.astype(np.float32))
        best_key, best = None, -1.0
        for k in keys:
            t = self.tpl.get(k)
            if t is None:
                continue
            sc, _ = _match(g, t)
            if sc > best:
                best_key, best = k, sc
        return (best_key if best >= hit else None), best


class LieUIAssets:
    """整帧级 UI 状态：预警提示 / 结算结果 / 结算确认按钮。"""

    def __init__(self, asset_dir: str = "", scale: float = UI_SCALE,
                 log=None) -> None:
        self.dir = _assets_dir(asset_dir)
        self.scale = float(scale)
        self.log = log or (lambda m: None)
        self.tpl: Dict[str, _Tpl] = {}
        for key in ("pre1", "pre2", "pre3", "pass", "fail",
                    "confirm_pass", "confirm_fail"):
            p = os.path.join(self.dir, UI_FILES[key])
            t = _Tpl(p, self.scale)
            if t.ok:
                self.tpl[key] = t
        # 按钮在全分辨率下找：0.25 降采样后只剩 10x5，不可靠
        self.btn = _Tpl(os.path.join(self.dir, UI_FILES["btn"]), 1.0)
        self.btn_hover = _Tpl(os.path.join(self.dir, UI_FILES["btn_hover"]), 1.0)
        if not self.tpl:
            self.log("[测谎] UI 素材缺失: %s（阶段识别降级为只靠石盘定位）" % self.dir)

    @property
    def usable(self) -> bool:
        return bool(self.tpl)

    def _small(self, frame_bgr: np.ndarray) -> np.ndarray:
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        if self.scale < 0.999:
            g = cv2.resize(g, None, fx=self.scale, fy=self.scale,
                           interpolation=cv2.INTER_AREA)
        return np.ascontiguousarray(g.astype(np.float32))

    def _find_btn(self, frame_bgr: np.ndarray, dialog_key: str,
                  hit: float) -> Optional[Tuple[int, int]]:
        """在确认弹窗范围内找橙色按钮，返回**整帧坐标**的按钮中心。"""
        if not (self.btn.ok or self.btn_hover.ok):
            return None
        sc = self.scale
        # 先在降采样图上定位弹窗，再回到全分辨率在该范围内找按钮
        g = self._small(frame_bgr)
        t = self.tpl.get(dialog_key)
        if t is None:
            return None
        _, (x, y) = _match(g, t)
        x0 = int(x / sc) - 8
        y0 = int(y / sc) - 8
        x1 = int((x + t.w) / sc) + 8
        y1 = int((y + t.h) / sc) + 8
        H, W = frame_bgr.shape[:2]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(W, x1), min(H, y1)
        if x1 - x0 < 20 or y1 - y0 < 20:
            return None
        roi = cv2.cvtColor(frame_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        roi = np.ascontiguousarray(roi.astype(np.float32))
        best = -1.0
        cx = cy = 0
        for tpl in (self.btn, self.btn_hover):
            if not tpl.ok:
                continue
            s, loc = _match(roi, tpl)
            if s > best:
                best = s
                cx = x0 + loc[0] + tpl.w // 2
                cy = y0 + loc[1] + tpl.h // 2
        return (cx, cy) if best >= hit else None

    def check_ui_state(self, frame_bgr: np.ndarray,
                       hit: float = HIT) -> Tuple[str, Optional[Tuple[int, int]]]:
        """返回 (状态, 确认按钮坐标)。

        状态取值："NONE" / "PRE_NOTICE" / "PASS" / "FAIL" /
        "CONFIRM_PASS" / "CONFIRM_FAIL"。确认弹窗优先级最高。
        """
        if not self.tpl or frame_bgr is None or frame_bgr.size == 0:
            return "NONE", None
        g = self._small(frame_bgr)
        scores: Dict[str, float] = {}
        for k, t in self.tpl.items():
            scores[k], _ = _match(g, t)
        for key, dial in (("CONFIRM_PASS", "confirm_pass"),
                          ("CONFIRM_FAIL", "confirm_fail")):
            if scores.get(dial, -1.0) >= hit:
                return key, self._find_btn(frame_bgr, dial, hit)
        for key, k in (("PASS", "pass"), ("FAIL", "fail")):
            if scores.get(k, -1.0) >= hit:
                return key, None
        pre = max(scores.get("pre1", -1.0), scores.get("pre2", -1.0),
                  scores.get("pre3", -1.0))
        if pre >= hit:
            return "PRE_NOTICE", None
        return "NONE", None
