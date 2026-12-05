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

抹之前**不做**自洽校验：曾经加过一道 `hist_gate`（先看 hist 附近有没有峰，
没有就跳过这次抹洞），实测**零效果** —— hist 错的位置本来就没有峰，跳过那次
抹洞是空操作：抹洞次数 741→349，命中率一字节没变。所以这里直接抹。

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

from .assign import assign_min_cost, iou_xywh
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
       其中 `prev_is_count` 时先把 COUNT 帧的过亮像素（倒计时数字/白光）在 `al` 上
       填成 `cur`，否则这些像素会造出比真身更强的假峰（盲区 1/3 的失败就落在这里）；
    4. 抹 `hist[n-period]`（我们自己上一周期的输出）半径 `blank_r`；
    5. NMS 取 Top-k 峰值转 `Cand`。

    `period_sec > 0` 时 `hist` / 参考帧按**时间戳**索引（实机必须走这条）：
    帧号索引假设帧间隔恒定，实测实机 28fps 下 p50 34.9ms / p95 56.7ms，
    `period` 帧对应的真实时长漂在 6.0~7.0s，`phaseCorrelate` 从 0.88 掉到 0.07，
    出峰率 76.4% → 10%（`rec_180403` 519 帧实测）。`period_sec <= 0` 退化成
    原来的帧号索引（离线 vsync 录像用，59.9fps 下两者等价）。
    """

    name = "discmatch"

    def __init__(self, period: int = 376, ksize: int = 111, blank_r: int = 110,
                 nms_r: int = 120, topk: int = 3, min_valid: float = 0.35,
                 resp_min: float = 0.5, box: float = DISC_BOX,
                 cursor_r: int = 0, top_exclude: int = 156,
                 white_on: int = 210, count_dilate: int = 24,
                 white_thr: int = 0, white_dilate: int = 24,
                 prev_white_fill: bool = True,
                 store_bgr: bool = False,
                 period_sec: float = 0.0,
                 lag_tol: float = 0.20,
                 edge_margin: int = 55) -> None:
        self.period = int(period)
        self.period_sec = float(period_sec)
        self.lag_tol = float(lag_tol)
        self.edge_margin = int(edge_margin)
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
        self.white_thr = int(white_thr) if int(white_thr) > 0 else int(white_on)
        self.white_dilate = int(white_dilate)
        self.prev_white_fill = bool(prev_white_fill)
        self.store_bgr = bool(store_bgr)

        # 时间索引时 ring 要够长：按 60fps 上限留足 P 秒，否则高帧率下取不到 t-P 帧
        self._max_n = self.period + 1
        if self.period_sec > 0:
            self._max_n = max(self._max_n, int(self.period_sec * 60) + 16)
        self._frames: Deque[np.ndarray] = deque(maxlen=self._max_n)
        self._is_count: Deque[bool] = deque(maxlen=self._max_n)
        self._t: Deque[float] = deque(maxlen=self._max_n)
        self._n = 0                        # 帧号（每 observe_count / detect 各 +1）
        self._hist: Dict[int, Tuple[float, float]] = {}
        self._cursor: Optional[Tuple[float, float]] = None
        self.last_resp: Optional[np.ndarray] = None   # 调试/可视化用
        self.last_peaks: list = []                    # 本帧 Top-k [(x, y, score)]
        self.last_pc = 0.0
        self.n_hist_use = 0                # 抹了鬼影的帧数（有 hist 就抹）
        self.n_hist_none = 0               # 这一帧根本没有 hist（盲区/上一周期丢帧）

    # ------------------------------------------------------------ 状态
    def reset(self) -> None:
        self._frames.clear()
        self._is_count.clear()
        self._t.clear()
        self._n = 0
        self._hist.clear()
        self._cursor = None
        self.last_resp = None
        self.last_peaks = []
        self.last_pc = 0.0
        self.n_hist_use = self.n_hist_none = 0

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
        self._push(arena_bgr, True, t)
        if seed_xy is not None:
            self._hist[self._n] = (float(seed_xy[0]), float(seed_xy[1]))

    def feed_lock(self, xy: Optional[Tuple[float, float]]) -> None:
        """TRACK 阶段回传本帧 [04] 的输出（盘内坐标），下一周期当鬼影位置抹掉。"""
        if xy is not None:
            self._hist[self._n] = (float(xy[0]), float(xy[1]))

    # ------------------------------------------------------------ 主流程
    def detect(self, arena_bgr: np.ndarray, t: float) -> Sequence[Cand]:
        self._push(arena_bgr, False, t)
        self.last_resp = None
        self.last_peaks = []
        if self.period_sec > 0:
            j = self._pick_lag(t)
            if j is None:
                return []                   # 盲区：还没有 t-P 附近的历史帧
            cur = self._frames[-1]
            prev = self._frames[j]
            prev_is_count = self._is_count[j]
            prev_n = (self._n - len(self._frames) + 1) + j
        else:
            if len(self._frames) <= self.period:
                return []                   # 盲区：还没有 P 帧前的历史
            cur = self._frames[-1]
            # ring 满时 index 0 就是 n-P 帧（deque 负索引是 O(n)，别用 -1-P）
            prev = self._frames[0]
            prev_is_count = self._is_count[0]
            prev_n = self._n - self.period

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
        valid = warp_ok & ~bad
        # `al` 那半边若来自 COUNT 帧，倒计时数字/白光的**过亮像素**会漏进残差：
        # 盲区 1/3 的失败 top-1 就落在那里（命中帧 0%、真值 0%）。
        #
        # 做法是**把 al 填成 cur**（该处残差恰为 0），而不是把这些像素踢出
        # `valid`：踢出去会在洞边把 `res/den` 抬起来造新峰，实测比不遮更差
        # （盲区 31.6%→0.0%，和 warp 黑边造峰是同一个坑）。
        if self.prev_white_fill and prev_is_count:
            pw = self._gray(prev) > self.white_thr
            if pw.any():
                if self.white_dilate > 0:
                    k = cv2.getStructuringElement(
                        cv2.MORPH_ELLIPSE,
                        (2 * self.white_dilate + 1, 2 * self.white_dilate + 1))
                    pw = cv2.dilate(pw.astype(np.uint8) * 255, k) > 127
                pw = cv2.warpAffine(pw.astype(np.uint8) * 255, M, (w, h),
                                    flags=cv2.INTER_NEAREST) > 127
                if pw.any():
                    al[pw] = cur[pw]
        valid = valid.astype(np.float32)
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

        ghost = self._hist.get(prev_n)
        if ghost is None:
            self.n_hist_none += 1
        else:
            self.n_hist_use += 1
            # `blank_r=0` = 不抹（"不抹鬼影"基线对照用）
            if self.blank_r > 0:
                # 圆心必须用 `hist[t-P]` 原值，不做任何平滑/snap：
                # boxFilter=111 把鬼影晕成 111px 宽的平顶，任何挪动圆心
                # 都会在洞边留一圈亮月牙（实测 hw2/4/6 与 snap40/60/80 全负）。
                cv2.circle(resp, (int(round(ghost[0])), int(round(ghost[1]))),
                           self.blank_r, 0.0, -1)

        self.last_resp = resp
        self.last_peaks = self._peaks(resp)
        return [Cand(float(px), float(py), self.box, self.box, float(sc))
                for px, py, sc in self.last_peaks]

    # ------------------------------------------------------------ 内部
    def _pick_lag(self, t: float) -> Optional[int]:
        """返回时间戳最接近 `t - period_sec` 那一帧在 ring 里的索引。

        实机抓屏不是 vsync，帧间隔 p50 34.9ms / p95 56.7ms（抖动 60%+），
        用固定帧号取 t-P 会漂 5%~15%，`phaseCorrelate` 直接从 0.88 掉到 0.07。
        偏差超过 `lag_tol` 就当没有历史帧（宁可不判，也不拿错帧去相减）。
        """
        target = float(t) - self.period_sec
        ts = self._t
        n = len(ts)
        if n < 2 or ts[0] > target + self.lag_tol:
            return None                     # 历史还不够长
        best_j, best = None, float("inf")
        for j in range(n - 2, -1, -1):      # n-1 是当前帧自己，不能用
            d = abs(ts[j] - target)
            if d < best:
                best, best_j = d, j
            elif ts[j] < target - self.lag_tol:
                break
        if best_j is None or best > self.lag_tol:
            return None
        return best_j

    def _push(self, arena_bgr: np.ndarray, is_count: bool,
              t: float = 0.0) -> None:
        img = arena_bgr if self.store_bgr else cv2.cvtColor(
            arena_bgr, cv2.COLOR_BGR2GRAY)
        self._n += 1
        self._frames.append(img)
        self._is_count.append(bool(is_count))
        self._t.append(float(t))
        if len(self._hist) > self._max_n + 64:
            floor = self._n - self._max_n - 8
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
            # `cursor_r=0` = 完全不挖。实测挖 r=26 是有害的：鼠标本来就在追真身，
            # 挖圆等于把真身那一块残差一起削掉（闭环 39.6%→45.9%，t>=2P 60.7%→73.3%）。
            if self.cursor_r <= 0:
                return bad > 0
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

    def _peaks(self, resp: np.ndarray) -> list:
        work = resp.copy()
        # 边界禁峰：`boxFilter` 的 BORDER_CONSTANT 让贴边的 `den` 偏小，
        # `res/den` 被抬高成假峰（第 6/10/12 局的首个 lock 全部落在画面边缘，
        # 一旦被选中就靠外推自锁 6s）。真值目标距画面边 <55px 的帧只占 0.6%
        # （x 53..694 / y 80..442，半径 p99 323），禁掉这一圈几乎不丢真身。
        e = self.edge_margin
        if e > 0:
            work[:, :e] = 0.0
            work[:, -e:] = 0.0
            work[:e, :] = 0.0
            work[-e:, :] = 0.0
        out = []
        for _ in range(self.topk):
            _, sc, _, loc = cv2.minMaxLoc(work)
            if not np.isfinite(sc) or sc <= 0.0:
                break
            px, py = int(loc[0]), int(loc[1])
            out.append((px, py, float(sc)))
            cv2.circle(work, (px, py), self.nms_r, -1.0, -1)
        return out


# ---------------------------------------------------------------- YOLO 检测器
class YoloDetector:
    """[01] YOLO 候选池 + IoU 串轨 + 多 lag RANSAC 选真 + 坐标中值平滑。

    和 `DiscMatchDetector` 的区别
    ----------------------------
    旧的是「整周期残差 + 抹 hist[t-P] 鬼影」，hist 来自自己的输出 → 闭环保不住
    （圆盘闭环 47.0%、方盘 12.1%）。这条换掉整个判据：**单帧可检**，不依赖周期。

    一帧流程
    --------
    1. `model.predict` 出框（conf=0.05，最多 20 个，imgsz=640）→ 盘内坐标；
    2. IoU 匈牙利串轨（`iou_track=0.35`，gap 补连门限线性放宽），只维护活跃轨；
    3. 对每个 lag（帧数，按 fps 换算成秒）取 `t - lag` 时刻的轨位置，
       用**全体长轨**做 RANSAC 刚性拟合扣掉背景公共运动（岩石纹理/诱饵随背景平移）；
    4. 候选残差 `|cur - A·pre| / lag`，多 lag 取中位数（真身速度恒定 → 各 lag 一致），
       缺 3 个以上 lag 的候选直接淘汰（闪现框只在小 lag 上有对应）；
    5. top-1 坐标再做 `smooth_win` 帧**因果中值**（压框抖动，滞后 win/2 帧）。

    离线口径（真值=玩家鼠标，`tools/probe_yolo_pick.py`，tol=50px，win=9）
        圆盘 rec_success 1262 帧 **67.9%** / 方盘 logs/_sq 1278 帧 **69.8%**
        零假设（真值错开 300 帧 / 随机点）0.3~4.1%

    坐标
    ----
    `detect()` 收到盘内裁切图，输出 `Cand.cx/cy` 也是盘内坐标，和旧检测器一致；
    `[03]` 内部再 `stab.to_disc()`。本类**没有** `observe_count` / `feed_lock`
    —— 不再需要整周期历史，pipeline 的 `getattr` 会直接跳过。

    帧率
    ----
    `fps` 只用于「帧数 → 秒」换算（lag / 串轨 gap / 最短轨长）。实机 30fps
    必须传 30，否则 lag 20 会被当成 0.67s 而实际是 0.33s。
    30fps 建议 `smooth_win=5`：win9 的 4 帧因果中值在 30fps 下滞后 133ms，
    win5 只有 2 帧 ≈ 67ms（方盘 win5 仍有 69.0%）。
    """

    name = "yolo"

    def __init__(self, weights: str = "logs/lie_runs/lie_try_v1/weights/best.pt",
                 imgsz: int = 640, conf: float = 0.05, iou: float = 0.45,
                 max_boxes: int = 20, iou_track: float = 0.35, max_gap: int = 3,
                 min_len: int = 15, lags: Sequence[int] = (1, 5, 10, 12, 15, 20),
                 need_pairs: int = 3, edge_margin: float = 45.0,
                 smooth_win: int = 9, fps: float = 60.0,
                 period_sec: float = 6.2667, device: str = "cpu",
                 verbose: bool = False) -> None:
        self.weights = weights
        self.imgsz = int(imgsz)
        self.conf = float(conf)
        self.iou = float(iou)
        self.max_boxes = int(max_boxes)
        self.iou_track = float(iou_track)
        self.fps = float(fps) if fps > 0 else 60.0
        # 以 60fps 为基准的原始参数，`set_fps()` 用它重算——开机带载标定拿到真实
        # fps 后回写，否则 lag / min_len / max_gap 还是 60fps 口径（就是那个坑）。
        self._lags60 = tuple(int(v) for v in lags)
        self._min_len60 = int(min_len)
        self._max_gap60 = int(max_gap)
        self._smooth60 = max(1, int(smooth_win))
        # lag 的单位是**帧**，必须按帧率折算。30fps 下 `lag=20` 是 0.67s 而不是 0.33s，
        # 残差窗口直接翻倍（圆盘 30fps 实测 65.1% → 52.9%）。折算后两档语义等价。
        self.lags = tuple(dict.fromkeys(
            max(1, int(round(v * self.fps / 60.0))) for v in self._lags60))
        self.need_pairs = int(need_pairs)
        self.edge_margin = float(edge_margin)
        self.smooth_win = max(1, int(smooth_win))
        self.period_sec = float(period_sec)
        self.device = device
        self.verbose = bool(verbose)
        # 帧数门限按 fps 折算，保证 30fps 下语义等价（15 帧@60 = 7.5 帧@30）
        self._min_len = max(4, int(round(min_len * self.fps / 60.0)))
        self._max_gap = max(1, int(round(max_gap * self.fps / 60.0)))
        # 一律用**整数帧号**索引，不用 `t` 秒。浮点秒会被 `(t-lt)*fps` 的累加误差
        # 算成 4.0000000001 → 提前一帧修剪轨，长轨被截断（实测 65/1284 条轨断开，
        # 离线 67.2% 掉到 62.2%）。`fi = round(t*fps)` 后 gap/lag 全是整数。

        self._model = None
        self._tracks: list = []          # [{"tid": int, "pts": [(fi,x,y,conf,w,h), ...]}]
        self._next_tid = 0
        self._wh = (750, 500)            # 最近一帧盘内图尺寸（贴边过滤用）
        self._win: Deque[Tuple[float, float]] = deque(maxlen=self.smooth_win)
        self.last_peaks: list = []       # [(x, y, score)] 本帧输出（调试/可视化）
        self.last_score: Optional[float] = None
        self.last_n_lag = 0
        self.n_frames = 0

    # ------------------------------------------------------------ 状态
    def set_fps(self, fps: float) -> None:
        """回写实测帧率并重算全部**帧数**派生量（lag / min_len / max_gap / 平滑窗）。

        只有开机带载标定会调它：`run_live.py` 先按 60fps 造检测器（不然 `__init__`
        无从知道真实帧率），跑 20 帧真实负担量出 fps 再回写。不重算就等于把 30fps
        当 60fps 用 —— 那正是圆盘 30fps 从 64.7% 掉到 52.9% 的原因。

        平滑窗也一起折算：`win9` 的因果中值在 60fps 滞后 4 帧≈67ms，30fps 下
        同样的 9 帧要 133ms，所以按 `9*fps/60` 缩到 5。标定时显式给了
        `smooth_win`（非 0）就不动它。
        """
        f = float(fps)
        if f <= 0 or abs(f - self.fps) < 0.05:
            return
        self.fps = f
        self.lags = tuple(dict.fromkeys(
            max(1, int(round(v * f / 60.0))) for v in self._lags60))
        self._min_len = max(4, int(round(self._min_len60 * f / 60.0)))
        self._max_gap = max(1, int(round(self._max_gap60 * f / 60.0)))
        # 平滑窗用 +0.5 进位（不是 Python 的 banker rounding）：9*30/60 必须给 5，
        # 那正是方盘/圆盘 30fps 实测 64.7~75.4% 用的窗口，给 4 就不是验过的配置了。
        self.set_smooth(max(3, int(self._smooth60 * f / 60.0 + 0.5)))

    def set_smooth(self, win: int) -> None:
        """改平滑窗（重建 deque；旧内容不搬，避免长度不一时中值口径跳变）。"""
        w = max(1, int(win))
        if w == self.smooth_win:
            return
        self.smooth_win = w
        self._win = deque(maxlen=w)

    @property
    def blind_sec(self) -> float:
        """TRACK 开局要用 seed 顶多久：攒够一个最短轨 + 2 帧就能出第一次投票。"""
        return (self._min_len + 2) / self.fps

    def reset(self) -> None:
        self._tracks = []
        self._next_tid = 0
        self._win.clear()
        self.last_peaks = []
        self.last_score = None
        self.last_n_lag = 0
        self.n_frames = 0

    def set_cursor(self, _xy: Optional[Tuple[float, float]]) -> None:
        """接口兼容：YOLO 不用绿准心，忽略。"""

    # ------------------------------------------------------------ 主流程
    def detect(self, arena_bgr: np.ndarray, t: float) -> Sequence[Cand]:
        self.n_frames += 1
        self.last_peaks = []
        self.last_score = None
        self.last_n_lag = 0
        self._wh = (int(arena_bgr.shape[1]), int(arena_bgr.shape[0]))
        fi = int(round(float(t) * self.fps))
        boxes = self._infer(arena_bgr)
        self._step(fi, boxes)
        pick = self._pick(fi)
        if pick is None:
            return []
        (x, y), score, n_lag = pick
        self._win.append((x, y))
        if len(self._win) >= 3:
            mx = float(np.median([p[0] for p in self._win]))
            my = float(np.median([p[1] for p in self._win]))
        else:
            mx, my = x, y
        self.last_peaks = [(mx, my, score)]
        self.last_score = score
        self.last_n_lag = n_lag
        return [Cand(mx, my, DISC_BOX, DISC_BOX, 1.0)]

    # ------------------------------------------------------------ YOLO
    def _ensure_model(self):
        if self._model is None:
            from ultralytics import YOLO     # torch 4s 起，只在真用时导入
            self._model = YOLO(self.weights)
        return self._model

    def _infer(self, arena_bgr: np.ndarray) -> list:
        model = self._ensure_model()
        r = model.predict(arena_bgr, imgsz=self.imgsz, conf=self.conf,
                          iou=self.iou, verbose=self.verbose,
                          device=self.device)[0]
        boxes = []
        if r.boxes is not None and len(r.boxes) > 0:
            for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy(),
                                          r.boxes.conf.cpu().numpy()):
                boxes.append(((x1 + x2) * 0.5, (y1 + y2) * 0.5, float(c),
                              float(x2 - x1), float(y2 - y1)))
            boxes.sort(key=lambda b: -b[2])
            boxes = boxes[:self.max_boxes]
        return boxes

    # ------------------------------------------------------------ 串轨
    def _step(self, fi: int, dets: list) -> None:
        """IoU 匈牙利单步；语义与 `probe_yolo_pick.match_tracks` 一致（只维持活跃轨）。"""
        # 修剪：超出 max_gap+1 帧没更新的轨直接丢，列表不会无限涨
        self._tracks = [tr for tr in self._tracks
                        if fi - tr["pts"][-1][0] <= self._max_gap + 1]
        if not dets:
            return
        live = self._tracks
        used = set()
        if live:
            C = np.full((len(live), len(dets)), 1e6, np.float64)
            for r, tr in enumerate(live):
                lt, lx, ly, _c, lw, lh = tr["pts"][-1]
                gap = max(1, fi - lt)
                lim = self.iou_track if gap == 1 else max(0.12, self.iou_track - 0.08 * (gap - 1))
                if lw > 0:
                    for c, d in enumerate(dets):
                        v = iou_xywh((lx, ly, lw, lh), (d[0], d[1], d[3], d[4]))
                        if v >= lim:
                            C[r, c] = 1.0 - v
                else:
                    lim_d = 12.0 * gap
                    for c, d in enumerate(dets):
                        dist = math.hypot(d[0] - lx, d[1] - ly)
                        if dist <= lim_d:
                            C[r, c] = dist
            for r, c in assign_min_cost(C):
                if C[r, c] >= 1e6:
                    continue
                d = dets[c]
                live[r]["pts"].append((fi, d[0], d[1], d[2], d[3], d[4]))
                used.add(c)
        for c, d in enumerate(dets):
            if c in used:
                continue
            self._tracks.append({"tid": self._next_tid,
                                 "pts": [(fi, d[0], d[1], d[2], d[3], d[4])]})
            self._next_tid += 1

    def _point_at(self, tr: dict, fi: int):
        """返回轨在第 `fi` 帧的点（整数精确匹配），没有就 None。"""
        pts = tr["pts"]
        if pts and pts[-1][0] == fi:
            return pts[-1]
        for p in reversed(pts):
            if p[0] == fi:
                return p
            if p[0] < fi:
                return None
        return None

    # ------------------------------------------------------------ 选真
    def _pick(self, fi: int):
        """多 lag 残差投票 → (top1_xy, score, 用了几个 lag)。没票返回 None。"""
        long_tr = [tr for tr in self._tracks
                   if len(tr["pts"]) >= self._min_len
                   and tr["pts"][-1][0] == fi]
        if not long_tr:
            return None
        m = self.edge_margin
        w, h = self._wh
        cand = [tr for tr in long_tr
                if m <= tr["pts"][-1][1] <= w - m and m <= tr["pts"][-1][2] <= h - m]
        if not cand:
            return None

        scores: Dict[int, list] = {}
        xy: Dict[int, Tuple[float, float]] = {}
        n_lag = 0
        for L in self.lags:
            tl = fi - L
            # 拟合背景刚体运动用**全部**活轨，不只长轨（必须与
            # `probe_yolo_pick.evaluate` 一致：它用 track_index 里所有在 pre/cur
            # 两帧都有点的轨）。只用长轨点数少一半，拟合被少数轨带偏，实测离线
            # 65.3% 掉到 52.7%（win1 同口径）。短轨是背景诱饵，正是刚体样本。
            src, dst = [], []
            for tr in self._tracks:
                p_pre = self._point_at(tr, tl)
                if p_pre is None:
                    continue
                p_cur = self._point_at(tr, fi)
                if p_cur is None:
                    continue
                src.append((p_pre[1], p_pre[2]))
                dst.append((p_cur[1], p_cur[2]))
            if len(src) < 4:
                continue
            A = _rigid(src, dst)
            if A is None:
                continue
            n_lag += 1
            cur_pts = np.asarray([(tr["pts"][-1][1], tr["pts"][-1][2]) for tr in cand],
                                 np.float32)
            pre_pts = []
            keep = []
            for k, tr in enumerate(cand):
                p_pre = self._point_at(tr, tl)
                if p_pre is None:
                    continue
                keep.append(k)
                pre_pts.append((p_pre[1], p_pre[2]))
            if not keep:
                continue
            pre_pts = np.asarray(pre_pts, np.float32)
            cur_k = cur_pts[keep]
            al = np.hstack([pre_pts, np.ones((len(pre_pts), 1), np.float32)]) @ A.T
            resid = np.linalg.norm(cur_k - al, axis=1) / max(1, L)
            for j, k in enumerate(keep):
                ti = cand[k]["tid"]
                scores.setdefault(ti, []).append(float(resid[j]))
                xy[ti] = (float(cur_k[j, 0]), float(cur_k[j, 1]))
        if n_lag < self.need_pairs:
            return None
        # 排序口径与 `probe_yolo_pick.evaluate` 一致：`items.sort(reverse=True)`，
        # 即 (score, tid) 同时降序 —— 平局时取 **tid 大的**。只按 score 取「先到先得」
        # 会在大量同分（残差 0.0 的静止诱饵）里赌错，实测离线 67.2% 掉到 63.5%。
        items = [(float(np.median(v)), ti) for ti, v in scores.items()
                 if len(v) >= self.need_pairs]
        if not items:
            return None
        items.sort(reverse=True)
        best_s, best_ti = items[0]
        if best_ti not in xy:
            return None
        return xy[best_ti], best_s, n_lag


def _rigid(src, dst):
    """RANSAC 部分仿射（旋转+平移+等比缩放），返回 2x3 矩阵或 None。"""
    if len(src) < 4:
        return None
    A, _inl = cv2.estimateAffinePartial2D(
        np.asarray(src, np.float32), np.asarray(dst, np.float32),
        method=cv2.RANSAC, ransacReprojThreshold=3.0, maxIters=500,
        confidence=0.995)
    return A
