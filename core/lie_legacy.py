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
from typing import List, Optional, Sequence, Tuple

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

# --- 白光锁种（2026-12-03 补，对应 S2 第一关「InitialTargetCoverage」）---
# 倒计时阶段全场只有真身是实心纯白，十几个假诱饵都是透明的。所以这一段的
# 高亮质心就是**零误差起点**，不需要任何检测器。
WHITE_ON = 210           # 白像素阈值，沿用 bright_count 的 >210
WHITE_GONE_SEC = 0.50    # 白形消失满这么久 -> white_finished 永久锁死
SEED_EMA = 0.35          # 质心平滑系数（实测 22 帧质心恒定，EMA 只为压单帧毛刺）

# 关于网上教程里的「白占比 white > 0.20」：那是它自己 ROI 的口径，不能直接搬。
# 我们的 ROI 是 750x344（已扣顶部倒计时带），实测倒计时白像素 7835 ->
# ratio = 0.0304；追踪期 392 -> 0.0015。用 0.20 当门槛会永不触发。
# 所以这里沿用已经标定过的**绝对像素数**（BRIGHT_HIT / BRIGHT_MISS），
# 同时把 ratio 一起报出来，方便以后换 ROI 时重新标定。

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


@dataclass
class BrightBlob:
    """倒计时阶段的白形测量。坐标是**帧内**坐标，直接能当 seed 用。"""
    count: int                              # >210 亮像素数（已排顶部带+底部 UI 线）
    ratio: float                            # count / ROI 面积（实测倒计时 0.0304）
    center: Optional[Tuple[float, float]]   # 亮度加权质心；None=这帧没白形
    size: Optional[Tuple[int, int]]         # 最大连通域 bbox 宽高（实测约 130x130）
    count_raw: int = 0                      # 含底部 UI 线的原始计数，等价 bright_count

    def __bool__(self) -> bool:
        return self.center is not None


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

    # ------------------------------------------------------------ 白光锁种
    @staticmethod
    def bright_blob(frame: np.ndarray, hit: ArenaHit) -> "BrightBlob":
        """倒计时阶段的白形：像素数 + 占比 + 加权质心（屏幕坐标）。

        与 `bright_count` 的两处差别，都是必须的：
        1. **排除底部 BOTTOM_EXCLUDE 行** —— 那里是 UI 白线，实测恒有 750 个
           >210 像素，占倒计时总亮度的 9.6%，不排会把质心整体往下拽。
        2. **挖掉绿准星后再取质心** —— 准星常停在白形正中，它自己不白（纯绿
           gray≈117），但会在白形上戳一个洞；填洞后才不会偏。

        质心用亮度加权（`gray - WHITE_ON`），比二值重心更贴图形中心：
        白形内部有明暗渐变，边缘像素权重小，抗毛刺。
        """
        x, y, w, h = hit.arena()
        y0 = y + TOP_EXCLUDE
        x1, y1 = x + w, y + h
        if y0 >= y1 or x1 > frame.shape[1] or y1 > frame.shape[0]:
            return BrightBlob(0, 0.0, None, None, 0)
        sub = frame[y0:y1, x:x1]
        gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY) if sub.ndim == 3 else sub
        white = (gray > WHITE_ON)
        raw = int(white.sum())          # 含底部 UI 线，与 bright_count 等价
        if BOTTOM_EXCLUDE > 0:
            white[-BOTTOM_EXCLUDE:, :] = False

        # 挖绿准星：只挖自己这块 ROI 里的绿像素，避免整帧算一遍
        if sub.ndim == 3:
            b, g, r = cv2.split(sub.astype(np.int16))
            ghost = ((g - np.maximum(r, b) > GREEN_DOM) & (g > GREEN_MIN)).astype(np.uint8)
            if ghost.any():
                k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * CROSS_PAD + 1,) * 2)
                ghost = cv2.dilate(ghost, k, iterations=1)
                white = white & (~ghost.astype(bool))

        n = int(white.sum())
        ratio = n / float(white.size) if white.size else 0.0
        if n < 50:
            return BrightBlob(n, ratio, None, None, raw)

        # 填洞（准星 + 图形自身的深色缝隙）再取最大连通域
        u8 = white.astype(np.uint8)
        u8 = cv2.morphologyEx(u8, cv2.MORPH_CLOSE,
                              cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
        num, lab, stats, _ = cv2.connectedComponentsWithStats(u8, 8)
        if num <= 1:
            return BrightBlob(n, ratio, None, None, raw)
        big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        blob = (lab == big)
        bw, bh = int(stats[big, cv2.CC_STAT_WIDTH]), int(stats[big, cv2.CC_STAT_HEIGHT])

        # 亮度加权质心（只在连通域内、且原本就是白的像素上加权）
        wgt = np.where(blob & white, np.maximum(gray.astype(np.float32) - WHITE_ON, 1.0), 0.0)
        tot = float(wgt.sum())
        if tot <= 0:
            cx = stats[big, cv2.CC_STAT_LEFT] + bw / 2.0
            cy = stats[big, cv2.CC_STAT_TOP] + bh / 2.0
        else:
            ys, xs = np.nonzero(wgt)
            cx = float((xs * wgt[ys, xs]).sum() / tot)
            cy = float((ys * wgt[ys, xs]).sum() / tot)
        return BrightBlob(n, ratio, (x + cx, y0 + cy), (bw, bh), raw)


# ---------------------------------------------------------------- 折射定位
# 追踪段的前提（2026-12-03 三局实测，详见
# `data/fixtures/lie_transparent_findings_20261203.txt`）：
# 真身淡出后是**纯折射体** —— 只扭曲底图、不改亮度，所以亮度 / 模板 / 锐度 /
# 结构张量 / 光流旋度 / 光流残差 六种判据全部被岩石高频纹理淹没（热点每帧乱跳）。
#
# 唯一能显形的路：背景是**正弦摆动**（dx 序列 +9.2→+3.8→−3.7→−9.3→…），
# 周期由 spec `physics_defaults` 给定：bg_omega_rad_s=1.0 -> **T = 2π ≈ 6.283s**，
# x 振幅 bg_ax_uv=0.30 -> 750*0.30 = **225px**（y 是 500*0.20 = 100px）。
# 所以必然存在"净位移≈0"的帧对；那一对直接相减，背景自相消，只剩独立运动的目标。
#
# **2026-12-03 更正**：此前把这个周期报成 10.3s（按 20fps 把 207 帧硬除出来）是错的。
# 那批 `lie_grab_r2` 是 PNG 抓帧，PNG 编码耗时不均，实测只有 ~16.5fps ——
# 207 帧 = 12.55s = 正好 2 个整周期，103 帧 = 6.24s ≈ 1 个周期。
# 教训：**周期只能用时间戳算，不能用帧号推**。抓帧列表里没有时间戳的批次，
# 一律不能拿来做周期标定。
#
# 对齐必须用 **FFT 相位相关**（`cv2.phaseCorrelate`，亚像素）：
# 实测残差 mean 46.3 -> 12.4、分块热点/中位 9.0x。
# LK 光流只有 ~0.5px 精度，在这个尺度的岩石等高线上会被放大成满屏白线，信号全埋。
#
# 已知限制：像素级相消仍是**整周期门**（每 6.28s 一个定位窗口），
# 所以 TRACK 前 6.28s 是盲区。绕开它的路是上游先出框（YOLO），
# 用「phaseCorrelate 测背景位移 + 石盘坐标测速」在坐标域做减法
# （`core/lie_track.py` 的 DiscTracker，2026-12-04 落地），那一步跟周期完全解耦。

BOTTOM_EXCLUDE = 5        # 底部 5 行是 UI 白线（实测恒为 750 个 >210 像素）
GREEN_DOM = 30            # G - max(R,B) > 30 才算准星（实测准星绿度峰值 153）
GREEN_MIN = 100           # 防暗部噪点误判
CROSS_PAD = 16            # 准星豁免半径；实测准星 34x34，外扩 16 足够盖住描边
LOOP_RESP_MIN = 0.45      # 相位相关响应下限（过零实测 0.89~0.90，失配掉到 0.02~0.19）
LOOP_SHIFT_MAX = 2.0      # 净位移上限 px（过零实测 0.99 / 1.6）
BLOB_PCT = 98.5           # 残差图的分位阈值（再低就全是岩石边）
BLOB_MIN_AREA = 800       # 实测真目标残差块 832~1397 px²，取 800 留余量


def _gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def green_mask(frame: np.ndarray) -> np.ndarray:
    """绿准星掩膜（uint8 0/1）。灰帧返回全 0 —— 没有颜色信息就无从判断。

    判据是 `G - max(R,B) > GREEN_DOM` 且 `G > GREEN_MIN`：
    实测准星 464~525 个绿像素、绿度峰值 153，而岩石区 G-max(R,B) 最大值是 −11，
    所以两个门限都有巨大余量，不必调。
    """
    if frame is None or frame.ndim != 3:
        return np.zeros((frame.shape[0], frame.shape[1]) if frame is not None else (0, 0), np.uint8)
    b, g, r = cv2.split(frame.astype(np.int16))
    m = (g - np.maximum(r, b) > GREEN_DOM) & (g > GREEN_MIN)
    return m.astype(np.uint8)


def crosshair_zone(frame: np.ndarray, pad: int = CROSS_PAD) -> np.ndarray:
    """准星豁免区（0/1）。**按绿像素自适应**，不硬编码坐标。

    为什么要自适应：下一局鼠标停的位置会变，开伺服追踪后准星更会满盘跑；
    硬编码一个矩形既会漏挖新位置的准星，又会把固定区域平白挖瞎。
    """
    m = green_mask(frame)
    if m.size == 0 or not m.any():
        return np.zeros_like(m)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pad + 1, 2 * pad + 1))
    return cv2.dilate(m, k, iterations=1)


@dataclass
class Residual:
    """一对帧的对齐残差。坐标/位移都是帧内像素。"""
    dx: float
    dy: float
    response: float
    shift: float
    diff: np.ndarray      # float32，准星区与底部 UI 已置零

    def ok(self) -> bool:
        return self.response >= LOOP_RESP_MIN and self.shift <= LOOP_SHIFT_MAX


def align_residual(ref: np.ndarray, img: np.ndarray, pad: int = CROSS_PAD,
                   bottom_exclude: int = BOTTOM_EXCLUDE) -> Residual:
    """相位相关对齐 img 到 ref，返回 absdiff 残差图。

    **两帧的准星位置可能不同**（鼠标在动），所以各自算豁免区再取并集置零；
    否则相减后会同时留下新旧两个准星影子。
    """
    rg = _gray(ref)
    ig = _gray(img)
    if rg.shape != ig.shape:
        raise ValueError("两帧尺寸不一致: %s vs %s" % (rg.shape, ig.shape))
    h = rg.shape[0] - bottom_exclude
    w = rg.shape[1]
    if h <= 8 or w <= 8:
        raise ValueError("帧太小: %dx%d" % (w, h))

    a = rg[:h, :w].astype(np.float32) / 255.0
    b = ig[:h, :w].astype(np.float32) / 255.0
    (dx, dy), resp = cv2.phaseCorrelate(a, b)

    full = ig.astype(np.float32)
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    warped = cv2.warpAffine(full, M, (full.shape[1], full.shape[0]),
                            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                            borderMode=cv2.BORDER_REPLICATE)
    d = np.abs(warped - rg.astype(np.float32))
    d[h:, :] = 0.0

    zone = np.maximum(crosshair_zone(ref, pad), crosshair_zone(img, pad))
    d[zone > 0] = 0.0

    return Residual(float(dx), float(dy), float(resp),
                    float(np.hypot(dx, dy)), d)


@dataclass
class LoopPair:
    idx: int          # 相对 frames 下标
    dx: float
    dy: float
    response: float
    shift: float


def find_loop_pairs(frames: Sequence[np.ndarray], ref_idx: int = 0, span: int = 120,
                    resp_min: float = LOOP_RESP_MIN,
                    shift_max: float = LOOP_SHIFT_MAX,
                    bottom_exclude: int = BOTTOM_EXCLUDE) -> List[LoopPair]:
    """从 ref_idx 往后扫 span 帧，挑出"背景自己转回原位"的帧对。

    span=0 表示扫完整个序列。只做平移估计，不生成残差图（省内存）。
    返回按 shift 升序 —— 第一个就是最佳帧对。
    """
    if not frames:
        return []
    n = len(frames)
    ref_idx = max(0, min(ref_idx, n - 1))
    stop = n if span <= 0 else min(n, ref_idx + 1 + span)
    ref = _gray(frames[ref_idx])
    h = ref.shape[0] - bottom_exclude
    w = ref.shape[1]
    if h <= 8 or w <= 8:
        return []
    a = ref[:h, :w].astype(np.float32) / 255.0

    out: List[LoopPair] = []
    for j in range(ref_idx + 1, stop):
        g = _gray(frames[j])
        if g.shape[0] < ref.shape[0] or g.shape[1] < ref.shape[1]:
            continue
        b = g[:h, :w].astype(np.float32) / 255.0
        (dx, dy), resp = cv2.phaseCorrelate(a, b)
        sh = float(np.hypot(dx, dy))
        if resp >= resp_min and sh <= shift_max:
            out.append(LoopPair(j, float(dx), float(dy), float(resp), sh))
    # 净位移优先，同位移时响应高的更可信（半周期与全周期都能归零，两者都可相消）
    out.sort(key=lambda p: (round(p.shift, 2), -p.response))
    return out


@dataclass
class Blob:
    area: int
    cx: int
    cy: int
    w: int
    h: int

    def box(self) -> Tuple[int, int, int, int]:
        return (self.cx - self.w // 2, self.cy - self.h // 2, self.w, self.h)


def residual_blobs(diff: np.ndarray, pct: float = BLOB_PCT,
                   min_area: int = BLOB_MIN_AREA, blur: float = 2.0) -> List[Blob]:
    """残差图 -> 候选块列表（按面积降序）。

    先高斯（sigma=2）压掉单像素岩石边，再按分位阈值二值化 —— 不用绝对值阈值，
    因为残差量级会随背景速度变化，分位阈值自动跟着走。
    """
    if diff is None or diff.size == 0:
        return []
    dd = cv2.GaussianBlur(diff.astype(np.float32), (0, 0), blur)
    thr = float(np.percentile(dd, pct))
    m = (dd > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _, st, cent = cv2.connectedComponentsWithStats(m, 8)
    out: List[Blob] = []
    for k in range(1, n):
        area = int(st[k, 4])
        if area < min_area:
            continue
        out.append(Blob(area, int(cent[k][0]), int(cent[k][1]),
                        int(st[k, 2]), int(st[k, 3])))
    out.sort(key=lambda b: b.area, reverse=True)
    return out


class PhaseInfo:
    """一帧的判定结果。上层只看这几个字段，不碰内部状态。"""

    __slots__ = ("phase", "changed", "chrome", "bright", "hit", "since",
                 "seed", "white_finished")

    def __init__(self, phase, changed, chrome, bright, hit, since,
                 seed=None, white_finished=False):
        self.phase = phase
        self.changed = changed
        self.chrome = chrome
        self.bright = bright
        self.hit = hit
        self.since = since
        self.seed = seed                    # 倒计时白形的质心（帧内坐标）
        self.white_finished = white_finished  # 白形已永久关停

    def __repr__(self):
        s = "Phase(%s chrome=%.2f bright=%d changed=%s" % (
            self.phase, self.chrome, self.bright, self.changed)
        if self.seed is not None:
            s += " seed=(%.1f,%.1f)" % self.seed
        if self.white_finished:
            s += " white_gone"
        return s + ")"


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
        # --- 白光锁种 ---
        self.seed: Optional[Tuple[float, float]] = None   # 白形质心（EMA 平滑后）
        self.white_finished = False                       # 白形已永久关停
        self._white_gone_since: Optional[float] = None    # 白形连续消失的起点
        self._seed_peak = 0                               # 本局白形像素峰值（门控用）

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
        if phase == COUNT:
            # 新一局开倒计时：白形窗口重置（上一局的 finished 不能带过来）
            self.seed = None
            self.white_finished = False
            self._white_gone_since = None
            self._seed_peak = 0
        return True

    def update(self, frame: np.ndarray) -> PhaseInfo:
        now = time.time()
        if frame is None:
            return PhaseInfo(self.phase, False, 0.0, 0, None, 0.0,
                             seed=self.seed, white_finished=self.white_finished)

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
        # 白形监视要覆盖 COUNT **和** TRACK：COUNT 在 bright<BRIGHT_MISS 后 0.1s
        # 就切 TRACK，比 0.5s 的关停门限早得多，只看 COUNT 会让 white_finished
        # 永远没机会置位。置位后自动停止计算（每帧省一次 750x344 灰度）。
        bright = 0
        want_blob = (self.phase in (COUNT, TRACK) and hit is not None
                     and not self.white_finished)
        if want_blob:
            blob = self.locator.bright_blob(frame, hit)
            bright = blob.count_raw
            if blob:
                # 淡出残留帧必须挡在门外：实测 F43~F46 还剩 5178/2915/2091/1165 个
                # 白像素（bright_count 判据认为"还亮"），但质心已被拖到 (329,237)，
                # 吃进 EMA 会把起点拉偏十几像素。
                # 门限 = max(BRIGHT_HIT, 0.85 * 本局峰值)：实心白形 6169~6216，
                # F43 的 5178 正好被挡住，F42 的 6182 通过。
                self._seed_peak = max(self._seed_peak, blob.count)
                solid = blob.count >= max(BRIGHT_HIT, int(0.85 * self._seed_peak))
                if solid:
                    if self.seed is None:
                        self.seed = blob.center
                    else:
                        a = SEED_EMA
                        self.seed = (self.seed[0] + a * (blob.center[0] - self.seed[0]),
                                     self.seed[1] + a * (blob.center[1] - self.seed[1]))
                self._white_gone_since = None
            else:
                # 白形消失按秒计（同 ENTER_SEC 的规范），满 0.5s 永久关停。
                # 不关停的话，局末的过关白字横幅会被当成新白形吸走准星。
                if self._white_gone_since is None:
                    self._white_gone_since = now
                elif (now - self._white_gone_since) >= WHITE_GONE_SEC:
                    self.white_finished = True
                    self._white_gone_since = None
                    self.log("[测谎] 白形消失满 %.2fs -> 永久关停" % WHITE_GONE_SEC)
        elif hit is not None:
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

        return PhaseInfo(self.phase, changed, chrome, bright, hit, now - self._since,
                         seed=self.seed, white_finished=self.white_finished)

    # ------------------------------------------------------------ 生命周期
    def reset(self) -> None:
        self.phase = IDLE
        self._since = time.time()
        self._hit_since = self._miss_since = self._low_since = None
        self.locator._last = None
        self.locator._miss = 0
        self.seed = None
        self.white_finished = False
        self._white_gone_since = None
        self._seed_peak = 0
