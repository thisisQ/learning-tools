"""[01] 候选生成 —— 统一接口，[01] 判据可插拔。

现状（2026-12-04 定稿）
---------------------
真身单帧**判不出来**，这是物理结论不是训练问题：离屏渲染器零噪声实测，
真身在单帧里的贡献是一条 3~6px 的细亮骨架（max|Δ|=161），和岩石等高线同构；
背景 0.3s 自身变化 mean 45.4 > 真身盘内 33.9，短 lag 相减 SNR 物理上 < 1。

唯一能"看见"真身的量是**整周期残差** F(t) − F(t−P)（P=376 帧 = 6.267s）：
背景在 P 帧后回到原位，真身留在原地不回来，于是残差里只剩它。代价是残差里
有 1~2 个斑块 = 「此刻的真身」和「P 帧前的真身」——两个同速同形的鬼影，
`[03]` 靠运动学挑不出来（实测 36.5% ≈ 抛硬币 33.3%）。

破对称的办法：**P 帧前真身在哪，我们自己知道**（那是我们上一周期的输出）。
把那个位置抹掉（`blank_r=110`），残差里就只剩此刻的真身：

    P..2P 段 43.1% → 67.3%     全段 37.4% → 81.0%（随机挖洞对照 37.9%）

`blank_r` 必须到 110：`boxFilter(ksize=111)` 把强残差块晕染到 ~110px，
只抹 65 会在 65~110px 留一圈亮环，正好压过真身。

但**抹的前提是 hist 自己没错**。闭环里 `hist` 来自 `[04]` 的输出，`[03]` 判真
≈抛硬币，近 1/4 的 hist 是错的；抹错比不抹更差。所以抹之前做**自洽校验**
（`hist_gate`）：取 `hist` 周围 `hist_local_r` 的局部最大，除以全图最大，
低于门限就说明那里根本没有峰 → 放弃抹（退回不抹基线）。

三个实现
--------
  * `NullDetector`      —— 什么都不出（跑阶段机时用）；
  * `TruthDetector`     —— 喂靶场/离屏渲染器的精确坐标（验 03/04/05 用）；
  * `DiscMatchDetector` —— 现役：整周期残差 + 掩膜归一化 + 抹鬼影 + NMS Top-k。

坐标约定
--------
`detect()` 收到的是**盘内裁切图**（`StageOut.arena_bgr`），输出的 `Cand.cx/cy`
也是**盘内坐标**；`[03]` 内部再 `stab.to_disc()` 转石盘坐标。`feed_lock()`
回传的同样是盘内坐标（`TargetLock.x/y` 就是盘内），不用换算。

内存
----
默认只缓存**灰度**历史帧：750×500×1 × 377 帧 ≈ 141MB。`store_bgr=True` 存三通道
（≈424MB，和探针数值严格同源，只用于 A/B 对照）。
"""

import math
import os
from collections import deque
from typing import Deque, Dict, Optional, Sequence, Tuple

import cv2
import numpy as np

from .schema import Cand

DEFAULT_BOX = 131.0     # 真机白光 bbox 实测 126x127 ~ 131x131
DISC_BOX = 110.0        # 目标盘直径实测约 110px（[03] 只看 cx/cy，w/h 只是占位）


# ---------------------------------------------------------------- 空实现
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


# ---------------------------------------------------------------- 现役检测器
class DiscMatchDetector:
    """[01] 整周期残差 + 掩膜归一化盘均值 + 抹 hist[t-P] 鬼影 + NMS Top-k。

    一帧的完整流程
    --------------
    1. 入 ring：当前帧进历史缓冲（COUNT 帧标记 `is_count`，残差/对齐要额外遮遮罩）；
    2. 取 `n - period` 帧，跨 P 帧 `phaseCorrelate` 对齐到当前帧；
    3. 灰度差 → 两帧准心位置各挖一个圆 → 掩膜归一化 `boxFilter(resid*valid)/boxFilter(valid)`；
    4. 抹 `hist[n-period]`（我们自己上一周期的输出）半径 `blank_r`；
    5. NMS 取 Top-k 峰值转 `Cand`。

    `hist` 用**帧号**索引而不是时间戳：`t` 是浮点，376 帧 × 帧间隔抖动会让
    `t-P` 落在两帧之间，查表会漏。
    """

    name = "discmatch"

    def __init__(self, period: int = 376, ksize: int = 111, blank_r: int = 110,
                 nms_r: int = 120, topk: int = 3, min_valid: float = 0.35,
                 resp_min: float = 0.5, box: float = DISC_BOX,
                 cursor_r: int = 26, top_exclude: int = 156,
                 white_on: int = 210, count_dilate: int = 24,
                 hist_gate: float = 0.0, hist_local_r: int = 35,
                 store_bgr: bool = False) -> None:
        self.period = int(period)
        self.ksize = int(ksize)
        self.blank_r = int(blank_r)
        self.nms_r = int(nms_r)
        self.topk = int(topk)
        self.min_valid = float(min_valid)
        self.resp_min = float(resp_min)
        self.box = float(box)
        self.cursor_r = int(cursor_r)
        self.top_exclude = int(top_exclude)
        self.white_on = int(white_on)
        self.count_dilate = int(count_dilate)
        self.hist_gate = float(hist_gate)
        self.hist_local_r = int(hist_local_r)
        self.store_bgr = bool(store_bgr)

        self._frames: Deque[np.ndarray] = deque(maxlen=self.period + 1)
        self._is_count: Deque[bool] = deque(maxlen=self.period + 1)
        self._n = 0                        # 帧号（每 observe_count / detect 各 +1）
        self._hist: Dict[int, Tuple[float, float]] = {}
        self._cursor: Optional[Tuple[float, float]] = None
        self.last_resp: Optional[np.ndarray] = None   # 调试/可视化用
        self.last_peaks: list = []                    # 本帧 Top-k [(x, y, score)]
        self.last_pc = 0.0
        self.n_hist_use = 0                # 抹了鬼影的帧数（有 hist 且通过自洽校验）
        self.n_hist_skip = 0               # 有 hist 但校验不过 → 放弃抹（退回不抹基线）
        self.n_hist_none = 0               # 这一帧根本没有 hist（盲区/上一周期丢帧）

    # ------------------------------------------------------------ 状态
    def reset(self) -> None:
        self._frames.clear()
        self._is_count.clear()
        self._n = 0
        self._hist.clear()
        self._cursor = None
        self.last_resp = None
        self.last_peaks = []
        self.last_pc = 0.0
        self.n_hist_use = self.n_hist_skip = self.n_hist_none = 0

    def set_cursor(self, xy: Optional[Tuple[float, float]]) -> None:
        """告诉检测器绿准心在盘内的位置（实机由 [05] 提供，比模板找快 6.8ms）。"""
        self._cursor = None if xy is None else (float(xy[0]), float(xy[1]))

    def observe_count(self, arena_bgr: np.ndarray, t: float = 0.0,
                      seed_xy: Optional[Tuple[float, float]] = None) -> None:
        """COUNT 阶段喂帧：只攒历史、不出候选。

        COUNT 末段真身静止在 `seed`（白光盘中心），把 `seed` 记进 hist，
        这样 TRACK 前 6.27s（t−P 落在倒计时）也能抹对鬼影 —— 实测这段
        可相减 177/376 帧，遮掉数字带与白光后 top-1 67.2%。
        """
        self._push(arena_bgr, True)
        if seed_xy is not None:
            self._hist[self._n] = (float(seed_xy[0]), float(seed_xy[1]))

    def feed_lock(self, xy: Optional[Tuple[float, float]]) -> None:
        """TRACK 阶段回传本帧 [04] 的输出（盘内坐标），下一周期当鬼影位置抹掉。"""
        if xy is not None:
            self._hist[self._n] = (float(xy[0]), float(xy[1]))

    # ------------------------------------------------------------ 主流程
    def detect(self, arena_bgr: np.ndarray, t: float) -> Sequence[Cand]:
        self._push(arena_bgr, False)
        self.last_resp = None
        self.last_peaks = []
        if len(self._frames) <= self.period:
            return []                       # 盲区：还没有 P 帧前的历史

        cur = self._frames[-1]
        # ring 满时 index 0 就是 n-P 帧（deque 负索引是 O(n)，别用 -1-P）
        prev = self._frames[0]
        prev_is_count = self._is_count[0]

        dx, dy, pc = self._align(cur, prev, prev_is_count)
        self.last_pc = pc
        if pc < self.resp_min:
            return []                       # 背景对不上（石盘还没渲染/被白光糊住）

        h, w = cur.shape[:2]
        M = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
        al = cv2.warpAffine(prev, M, (w, h), flags=cv2.INTER_LINEAR)
        ones = np.full((h, w), 255, np.uint8)
        warp_ok = cv2.warpAffine(ones, M, (w, h),
                                 flags=cv2.INTER_LINEAR) > 250

        bad = self._cursor_penalty(cur, al, prev_is_count, dx, dy)
        valid = (warp_ok & ~bad).astype(np.float32)
        resid = np.abs(cur.astype(np.float32) - al.astype(np.float32))
        if resid.ndim == 3:
            resid = resid.mean(axis=2)

        num = cv2.boxFilter(resid * valid, cv2.CV_32F,
                            (self.ksize, self.ksize), normalize=True,
                            borderType=cv2.BORDER_CONSTANT)
        den = cv2.boxFilter(valid, cv2.CV_32F,
                            (self.ksize, self.ksize), normalize=True,
                            borderType=cv2.BORDER_CONSTANT)
        resp = np.zeros_like(resid, dtype=np.float32)
        ok = den >= self.min_valid
        resp[ok] = num[ok] / den[ok]

        ghost = self._hist.get(self._n - self.period)
        if ghost is None:
            self.n_hist_none += 1
        elif self._ghost_ok(resp, ghost):
            self.n_hist_use += 1
            cv2.circle(resp, (int(round(ghost[0])), int(round(ghost[1]))),
                       self.blank_r, 0.0, -1)
        else:
            self.n_hist_skip += 1
            # 校验不过 → 不抹。抹错比不抹更差（实测 51.7% vs 37.4% 基线）

        self.last_resp = resp
        self.last_peaks = self._peaks(resp)
        return [Cand(float(px), float(py), self.box, self.box, float(sc))
                for px, py, sc in self.last_peaks]

    # ------------------------------------------------------------ 内部
    def _push(self, arena_bgr: np.ndarray, is_count: bool) -> None:
        img = arena_bgr if self.store_bgr else cv2.cvtColor(
            arena_bgr, cv2.COLOR_BGR2GRAY)
        self._n += 1
        self._frames.append(img)
        self._is_count.append(bool(is_count))
        if len(self._hist) > self.period + 64:
            floor = self._n - self.period - 8
            for k in [k for k in self._hist if k < floor]:
                del self._hist[k]

    def _gray(self, img: np.ndarray) -> np.ndarray:
        return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    def _count_valid(self, gray: np.ndarray) -> np.ndarray:
        """COUNT 阶段有效岩石区：去掉顶部倒计时带(y<156)与白光真身(>210)。"""
        ok = np.ones(gray.shape, bool)
        ok[:self.top_exclude, :] = False
        white = gray > self.white_on
        if self.count_dilate > 0 and white.any():
            k = cv2.getStructuringElement(
                cv2.MORPH_ELLIPSE,
                (2 * self.count_dilate + 1, 2 * self.count_dilate + 1))
            white = cv2.dilate(white.astype(np.uint8) * 255, k) > 127
        return ok & ~white

    def _align(self, cur: np.ndarray, prev: np.ndarray,
               prev_is_count: bool) -> Tuple[float, float, float]:
        """跨 P 帧对齐。COUNT 帧的 t−P 那张有白光和数字带，只拿岩石区做相关。"""
        cg = self._gray(cur).astype(np.float32)
        pg = self._gray(prev).astype(np.float32)
        te = self.top_exclude
        try:
            if prev_is_count:
                roi_c, roi_p = cg[te:, :], pg[te:, :]
                mask = self._count_valid(self._gray(prev))[te:, :]
                if not mask.any():
                    return 0.0, 0.0, 0.0
                fill = float(roi_p[mask].mean())
                roi_p = np.where(mask, roi_p, fill)
                h, w = roi_c.shape
                hann = cv2.createHanningWindow((w, h), cv2.CV_32F)
                (dx, dy), pc = cv2.phaseCorrelate(
                    (roi_p - float(roi_p.mean())) * hann,
                    (roi_c - float(roi_c.mean())) * hann)
            else:
                (dx, dy), pc = cv2.phaseCorrelate(cg, pg)
        except cv2.error:
            return 0.0, 0.0, 0.0
        if not np.isfinite(pc) or not np.isfinite(dx) or not np.isfinite(dy):
            return 0.0, 0.0, 0.0
        return float(dx), float(dy), float(pc)

    def _cursor_penalty(self, cur: np.ndarray, prev_aligned: np.ndarray,
                        prev_is_count: bool, dx: float, dy: float) -> np.ndarray:
        """要抠掉的像素：绿准心两帧各一个圆。

        实机准心是我们自己画的，`[05]` 知道它在哪（`set_cursor`，比模板找省 6.8ms）。
        没给就退化成绿色掩膜自检（离线回归 / 靶场用）。
        """
        h, w = cur.shape[:2]
        bad = np.zeros((h, w), np.uint8)
        if self._cursor is not None:
            cx, cy = self._cursor
            cv2.circle(bad, (int(round(cx)), int(round(cy))),
                       self.cursor_r, 1, -1)
            if not prev_is_count:           # COUNT 段没有准心，不用挖
                cv2.circle(bad, (int(round(cx - dx)), int(round(cy - dy))),
                           self.cursor_r, 1, -1)
            return bad > 0
        return self._green_mask(cur) | self._green_mask(prev_aligned)

    def _green_mask(self, img: np.ndarray) -> np.ndarray:
        """绿色像素（准心）膨胀区。img 可以是灰度（退化成无掩膜）。"""
        if img.ndim == 2:
            return np.zeros(img.shape, bool)
        b, g, r = (img[:, :, 0].astype(np.int16), img[:, :, 1].astype(np.int16),
                   img[:, :, 2].astype(np.int16))
        m = (g - np.maximum(r, b) > 60) & (g > 80)
        if not m.any():
            return np.zeros(img.shape[:2], bool)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41))
        return cv2.dilate(m.astype(np.uint8) * 255, k) > 127

    def _ghost_ok(self, resp: np.ndarray, ghost: Tuple[float, float]) -> bool:
        """自洽校验：`hist` 位置上到底有没有鬼影峰？

        鬼影的定义就是「P 帧前真身所在的位置」，那里**必然**有一个峰。响应弱
        说明 `hist` 自己错了（上一周期锁偏了），这时抹掉的就不是鬼影而是随心
        所欲挖一个洞 —— 实测抹错比不抹更差。

        取 `hist` 周围 `hist_local_r` 的**局部最大**，而不是单点：闭环误差本来
        就有 ~21px 抖动，单点会掉到峰腰上，门限会把能抹的也拦掉。
        """
        if self.hist_gate <= 0.0:
            return True                    # 关闭校验：老行为（有 hist 就抹）
        h, w = resp.shape[:2]
        gx, gy = int(round(ghost[0])), int(round(ghost[1]))
        r = self.hist_local_r
        x0, x1 = max(0, gx - r), min(w, gx + r + 1)
        y0, y1 = max(0, gy - r), min(h, gy + r + 1)
        if x1 <= x0 or y1 <= y0:
            return False
        local = float(resp[y0:y1, x0:x1].max())
        gmax = float(resp.max())
        if gmax <= 0.0:
            return False
        return local / gmax >= self.hist_gate

    def _peaks(self, resp: np.ndarray) -> list:
        work = resp.copy()
        out = []
        for _ in range(self.topk):
            _, sc, _, loc = cv2.minMaxLoc(work)
            if not np.isfinite(sc) or sc <= 0.0:
                break
            px, py = int(loc[0]), int(loc[1])
            out.append((px, py, float(sc)))
            cv2.circle(work, (px, py), self.nms_r, -1.0, -1)
        return out
