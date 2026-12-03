"""测谎小游戏阶段识别（S1：只识别，不控鼠、不发按键）。

判据全部来自 2026-12-03 对 `Desktop 2026.12.03 - 09.58.32.01.mp4` 的实测
（`data/fixtures/lie_phase_findings.txt`）：

| 量 | 弹窗未开 | 弹窗开启 | 用途 |
|---|---|---|---|
| chrome 模板分（1/4 降采样） | 0.32 | 0.81~0.87 | 入局 / 退场 |
| pre_notice 模板分 | 0.26 | 0.99 | 预警段 |
| 石盘下方亮像素（>210） | — | 7835（倒计时）→ 392（追踪） | 倒计时 / 追踪边界 |

**已删的三条判据**（实测失效，不要再加回来）：
- `cd_1`~`cd_5` 倒计时数字：0.4~0.7 全程持平。这些 PNG 是带 alpha 的独立图层，
  实机叠在岩石上，`CCOEFF` 被背景吃掉。
- `result_success/fail`、`confirm_pass/fail`：0.45~0.57 全程持平，同理。
- `chrome.thin_progress_rect`（736×3）进度条：填充量恒 0~8px，不随时间变化，
  它不是进度条。

结果阶段（RESULT）也因此删掉：没有可靠判据，追踪直接接到 DONE，
终点只有“弹窗消失”一个。代价是局末那 0.93s 结果横幅会被算进 TRACK，
但那一秒本来也不该继续控鼠 —— 由上层按 `phase != TRACK` 处理。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np

from core import config

# ---------------------------------------------------------------- 阶段
IDLE = "IDLE"       # 不在小游戏里
NOTICE = "NOTICE"   # 预警提示已出，弹窗还没开
COUNT = "COUNT"     # 弹窗已开，倒计时中，真身是实心纯白
TRACK = "TRACK"     # 倒计时结束，真身淡出，需要控鼠
DONE = "DONE"       # 弹窗已关，收尾

PHASES = (IDLE, NOTICE, COUNT, TRACK, DONE)

# ---------------------------------------------------------------- 判据常量
# 全部带实测依据，改之前先看 data/fixtures/lie_phase_findings.txt
CHROME_HIT = 0.60        # 实测命中 0.81~0.87 / 未开 0.32
CHROME_MISS = 0.50       # 迟滞下沿，防抖
PRENOTICE_HIT = 0.85     # 1/4 降采样实测 0.897 / 0.345（全分辨率是 0.993 / 0.26）
BRIGHT_HIT = 3000        # 实测倒计时 7835 / 追踪 392
BRIGHT_MISS = 1500       # 迟滞：噪声上沿留足余量

# **用秒不用帧**：帧数阈值会隐式依赖调用频率。第一版写成 ENTER_FRAMES=3 /
# EXIT_FRAMES=8，在 4fps 的离线采样下就变成 0.75s / 2.0s，DONE 迟了 1.7 秒；
# 在 30fps 下又变成 0.1s / 0.27s，抖一下就该退场。改成秒后与采样率无关。
ENTER_SEC = 0.30         # 连续命中这么久才入局（chrome 判据 gap 0.85/0.32，不需要长过滤）
EXIT_SEC = 0.30          # 连续丢失这么久才退场
TRACK_SEC = 0.10         # 亮像素连续低于门限这么久才判追踪开始（防闪白/压缩毛刺）
DONE_SEC = 0.50          # DONE 停留这么久再回 IDLE，给上层一个明确的收尾窗口

# 石盘内要排除的顶部带宽：倒计时数字锚点 (375,86)、高 112，
# spec 的 countdown_max_bottom_y = 155。取 156 完全避开。
TOP_EXCLUDE = 156

# chrome 与 arena 的固定关系（assets_spec.json → chrome.arena_cutout）
ARENA_CUT = (9, 32, 750, 500)

DEFAULT_ASSETS = r"D:/BeiDou_Shapes_v4_Release/shapes_sim_assets"


def assets_dir() -> str:
    """模板目录。config 的 lie.assets_dir 优先，其次 spec 里的默认路径。"""
    d = ((config.get().get("lie") or {}).get("assets_dir") or "").strip()
    return d or DEFAULT_ASSETS


# ---------------------------------------------------------------- 模板
def _load_gray(path: str) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None:
        return None
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    g = cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY)
    a = im[:, :, 3] if im.shape[2] == 4 else np.full(g.shape, 255, np.uint8)
    return g, a


@dataclass
class ArenaHit:
    """一次定位结果，坐标全部是**帧内**坐标（不是屏幕坐标）。"""
    chrome_x: int
    chrome_y: int
    score: float
    arena_x: int
    arena_y: int
    arena_w: int
    arena_h: int

    def arena(self) -> Tuple[int, int, int, int]:
        return (self.arena_x, self.arena_y, self.arena_w, self.arena_h)


class ArenaLocator:
    """在整帧里找测谎弹窗外框，返回石盘区域。

    全屏精搜 768x600 模板要 153ms（2560x1440），不可用；**1/4 降采样 5.8ms**，
    位置误差 ≤4px（实测落在 (552,168)，与精搜一致）。

    命中后位置基本不动，所以下一帧先在上一帧位置附近 ±24px 小窗里找，
    省掉一次全屏扫描；连续两次小窗落空才回到全屏。
    """

    TPL = "chrome_dialog.png"

    def __init__(self, directory: str = "", downscale: float = 0.25,
                 log=None):
        self.dir = directory or assets_dir()
        self.scale = float(downscale)
        self.log = log or (lambda m: None)
        self.usable = False
        self._g: Optional[np.ndarray] = None
        self._a: Optional[np.ndarray] = None
        self._sg: Optional[np.ndarray] = None
        self._sa: Optional[np.ndarray] = None
        self._miss = 0
        self._last: Optional[ArenaHit] = None
        self._prepare()

    def _prepare(self) -> None:
        p = os.path.join(self.dir, self.TPL)
        got = _load_gray(p)
        if got is None:
            self.log("[测谎] 模板缺失: %s（阶段识别不可用）" % p)
            return
        self._g, self._a = got
        s = self.scale
        self._sg = cv2.resize(self._g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        self._sa = cv2.resize(self._a, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        self.usable = True

    # ------------------------------------------------------------ 定位
    def _match(self, gray: np.ndarray, origin: Tuple[int, int]):
        """在 gray 里找 chrome，返回 (score, 帧内左上角 x, y)。origin 是 gray 在图里的偏移。"""
        s = self.scale
        small = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        r = cv2.matchTemplate(small, self._sg, cv2.TM_CCOEFF_NORMED, mask=self._sa)
        r = np.nan_to_num(r, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, mx, _, mxl = cv2.minMaxLoc(r)
        return float(mx), origin[0] + int(round(mxl[0] / s)), origin[1] + int(round(mxl[1] / s))

    def locate(self, frame: np.ndarray) -> Optional[ArenaHit]:
        if not self.usable or frame is None:
            return None
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        h, w = g.shape[:2]
        th, tw = self._g.shape[:2]

        best = None
        # 先在上一帧位置附近找（±PAD），省一次全屏扫描
        pad = 24
        if self._last is not None and self._miss == 0:
            x0 = max(0, self._last.chrome_x - pad)
            y0 = max(0, self._last.chrome_y - pad)
            x1 = min(w, self._last.chrome_x + tw + pad)
            y1 = min(h, self._last.chrome_y + th + pad)
            if x1 - x0 >= tw and y1 - y0 >= th:
                sc, cx, cy = self._match(g[y0:y1, x0:x1], (x0, y0))
                if sc >= CHROME_MISS:
                    best = (sc, cx, cy)

        if best is None:
            if w < tw or h < th:
                return None
            sc, cx, cy = self._match(g, (0, 0))
            best = (sc, cx, cy)

        sc, cx, cy = best
        if sc < CHROME_MISS:
            self._miss += 1
            self._last = None
            return None
        self._miss = 0
        ax, ay, aw, ah = ARENA_CUT
        hit = ArenaHit(cx, cy, sc, cx + ax, cy + ay, aw, ah)
        self._last = hit
        return hit

    # ------------------------------------------------------------ 亮度
    @staticmethod
    def bright_count(frame: np.ndarray, hit: ArenaHit) -> int:
        """石盘内、排除顶部倒计时带之后的 >210 亮像素数。

        实测：倒计时 7835（真身实心纯白）/ 追踪 392（只剩底部边线）。
        """
        x, y, w, h = hit.arena()
        y0 = y + TOP_EXCLUDE
        y1 = y + h
        if y0 >= y1 or x + w > frame.shape[1] or y1 > frame.shape[0]:
            return 0
        sub = frame[y0:y1, x:x + w]
        if sub.ndim == 3:
            sub = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        return int((sub > 210).sum())


class PhaseInfo:
    """一帧的判定结果。上层只看这几个字段，不碰内部状态。"""

    __slots__ = ("phase", "changed", "chrome", "bright", "hit", "since")

    def __init__(self, phase, changed, chrome, bright, hit, since):
        self.phase = phase
        self.changed = changed
        self.chrome = chrome
        self.bright = bright
        self.hit = hit
        self.since = since

    def __repr__(self):
        return "Phase(%s chrome=%.2f bright=%d changed=%s)" % (
            self.phase, self.chrome, self.bright, self.changed)


class LieSession:
    """五态阶段机。**纯只读**：不控鼠、不发按键、不改任何全局状态。

    用法：
        s = LieSession(log=print)
        info = s.update(frame)          # 每帧一次
        if info.phase == TRACK: ...
    """

    def __init__(self, locator: Optional[ArenaLocator] = None, log=None):
        self.locator = locator or ArenaLocator(log=log)
        self.log = log or (lambda m: None)
        self.phase = IDLE
        self._since = time.time()
        self._hit_since: Optional[float] = None    # 连续命中的起点
        self._miss_since: Optional[float] = None   # 连续丢失的起点
        self._low_since: Optional[float] = None    # 亮像素连续偏低的起点
        self._notice_tpl = self._load_notice()

    def _load_notice(self):
        """预警提示模板。缺失不影响主流程（只是少一个 NOTICE 判据）。

        降采样后的模板在这里算好缓存，`_notice_score` 每帧就不用重复 resize。
        """
        s = 0.25
        got = []
        for n in ("pre_notice_1.png", "pre_notice_2.png", "pre_notice_3.png"):
            g = _load_gray(os.path.join(self.locator.dir, n))
            if g is None:
                continue
            tg, ta = g
            got.append((cv2.resize(tg, None, fx=s, fy=s, interpolation=cv2.INTER_AREA),
                        cv2.resize(ta, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)))
        return got

    def _notice_score(self, frame: np.ndarray) -> float:
        """预警提示只在屏幕中间，整帧搜 448x396 太慢，用 1/4 降采样。

        实测（2026-12-03）：命中 0.897 / 未命中 0.345，所以阈值 0.85 有 0.55 余量。
        第一版阈值定 0.90 差 0.003 永不触发 —— 那是照全分辨率的 0.993 拍的脑袋。
        """
        if not self._notice_tpl:
            return 0.0
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        s = 0.25
        small = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        best = 0.0
        for ts, aa in self._notice_tpl:
            if small.shape[0] < ts.shape[0] or small.shape[1] < ts.shape[1]:
                continue
            r = cv2.matchTemplate(small, ts, cv2.TM_CCOEFF_NORMED, mask=aa)
            r = np.nan_to_num(r, nan=-1.0, posinf=-1.0, neginf=-1.0)
            best = max(best, float(r.max()))
        return best

    # ------------------------------------------------------------ 主循环
    def _set(self, phase: str) -> bool:
        if phase == self.phase:
            return False
        self.log("[测谎] %s -> %s" % (self.phase, phase))
        self.phase = phase
        self._since = time.time()
        return True

    def update(self, frame: np.ndarray) -> PhaseInfo:
        now = time.time()
        if frame is None:
            return PhaseInfo(self.phase, False, 0.0, 0, None, 0.0)

        hit = self.locator.locate(frame)
        chrome = hit.score if hit else 0.0

        # --- 连续命中 / 连续丢失，都以秒计 ---
        if hit is not None and chrome >= CHROME_HIT:
            self._miss_since = None
            if self._hit_since is None:
                self._hit_since = now
        else:
            self._hit_since = None
            if self._miss_since is None:
                self._miss_since = now
        hit_span = (now - self._hit_since) if self._hit_since else 0.0
        miss_span = (now - self._miss_since) if self._miss_since else 0.0

        changed = False

        # --- 入局（DONE 也在内：连着开下一局时不回 IDLE 直接接上）---
        if self.phase in (IDLE, NOTICE, DONE):
            if hit_span >= ENTER_SEC:
                self._low_since = None
                changed = self._set(COUNT)
            elif self.phase != DONE and self._notice_score(frame) >= PRENOTICE_HIT:
                changed = self._set(NOTICE)
            elif self.phase == DONE and (now - self._since) >= DONE_SEC:
                changed = self._set(IDLE)

        # --- 退场 ---
        elif self.phase in (COUNT, TRACK) and miss_span >= EXIT_SEC:
            self._low_since = None
            changed = self._set(DONE)

        # --- 倒计时 / 追踪 ---
        bright = 0
        if hit is not None:
            bright = self.locator.bright_count(frame, hit)
        if self.phase == COUNT and hit is not None:
            if bright < BRIGHT_MISS:
                if self._low_since is None:
                    self._low_since = now
                elif (now - self._low_since) >= TRACK_SEC:
                    self._low_since = None
                    changed = self._set(TRACK) or changed
            else:
                self._low_since = None
        # TRACK 不回头：真身淡出后不会重新变亮，回退只会让状态抖动。

        return PhaseInfo(self.phase, changed, chrome, bright, hit, now - self._since)

    # ------------------------------------------------------------ 生命周期
    def reset(self) -> None:
        self.phase = IDLE
        self._since = time.time()
        self._hit_since = self._miss_since = self._low_since = None
        self.locator._last = None
        self.locator._miss = 0
