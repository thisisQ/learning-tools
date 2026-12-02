# -*- coding: utf-8 -*-
"""L2 小地图视觉：自适应内框检测 + 角色黄点/红点/传送门提取（01 §3 §4）。

只做「看图」，不做坐标换算。世界坐标在 worldcoord.py，滤波在 motionmodel.py。

三个必须记住的点：
1. inner_box 是**深色画布**，不含标题文字和金银外边框。差 2px 就会让
   归一化坐标整体偏移，进而把世界坐标推偏几十像素。
2. 黄点选点必须**连续性优先**，不是取最亮。小地图上黄色平台线、怪物点、
   掉落物都会进 yellow mask，抢错一次锚点就帧帧错下去。
3. 卷轴地图的 inner_box 只是「窗口」，不是全图。归一化坐标必须配合
   worldcoord 的 offset 才有意义。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

# HSV 黄点阈值（01 §4.1），涵盖抗锯齿产生的低饱和边缘与核心亮黄
YELLOW_LO = np.array([22, 80, 185], dtype=np.uint8)
YELLOW_HI = np.array([32, 255, 255], dtype=np.uint8)

# 标准黄点尺寸集合：4x4 ~ 7x7
DOT_SIZES = {(4, 4), (4, 5), (5, 4), (5, 5), (6, 5), (5, 6), (6, 6), (6, 7), (7, 6), (7, 7)}


@dataclass
class Dot:
    """一个黄色候选点。"""
    cx: float
    cy: float
    w: int
    h: int
    score: float
    area: int


@dataclass
class TrackerResult:
    """01 §2.2 结构，字段含义与文档一致。"""
    is_detected: bool = False
    pixel_pos: Optional[Tuple[int, int]] = None
    subpixel_pos: Optional[Tuple[float, float]] = None
    norm_pos: Optional[Tuple[float, float]] = None
    velocity: Tuple[float, float] = (0.0, 0.0)
    speed: float = 0.0
    other_players: List[Tuple[int, int]] = field(default_factory=list)
    portals: List[Tuple[int, int]] = field(default_factory=list)
    inner_box: Optional[Tuple[int, int, int, int]] = None
    timestamp: float = 0.0


def _edge_inset(gray: np.ndarray, line, max_scan: int,
                bright_frac: float = 0.40, bright: float = 230.0,
                line_std: float = 5.0, line_mean_max: float = 160.0,
                allow_line: int = 2) -> int:
    """从一侧向内数「该剥掉多少条边」。

    两条判据，缺一个就会削错：
    1. **纯白边框**：整行/整列里 >=230 的像素占比 >= 0.40。实测白边是 0.79~0.80，
       而画布里的天空行只有 0.01、地形行 0.04，区分度很大。
       不能用「平均亮度 >= 90」——小地图上部是天空，平均亮度 168 会被当成边框削掉 12 行，
       内框高度凭空少 7.6%，世界坐标直接偏出去几十像素。
    2. **外圈细线**：1~2px 的纯色灰线（std≈0 且平均 <160）。白边外面还有一道这种线，
       不跳过的话第 0 条线就卡住扫描，白边永远剥不到。
    """
    n = 0
    lines = 0
    while n < max_scan:
        v = line(n)
        if v.size == 0:
            break
        if float((v >= bright).mean()) >= bright_frac:
            n += 1
            lines = 0
            continue
        if lines < allow_line and float(np.std(v)) < line_std and float(np.mean(v)) < line_mean_max:
            n += 1
            lines += 1
            continue
        break
    return n


def refine_pure_dark_client_rect(roi: np.ndarray, outer: Tuple[int, int, int, int],
                                 scan_max: int = 12) -> Tuple[int, int, int, int]:
    """沿四边向内剥掉浅色描边与标题分割线（01 §3.3）。

    与文档实现的差别只在判据（见 _edge_inset 注释）；对没有白边的地图四边都是 0，
    不会误削内容。
    """
    x, y, w, h = outer
    H, W = roi.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    g = cv2.cvtColor(roi[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    sh, sw = g.shape[:2]
    if sh < 8 or sw < 8:
        return outer

    sy = int(min(scan_max, max(2, sh // 10)))
    sx = int(min(scan_max, max(2, sw // 15)))

    top_in = _edge_inset(g, lambda i: g[i, :], sy)
    bot_in = _edge_inset(g, lambda i: g[sh - 1 - i, :], sy)
    rows = g[top_in:max(top_in + 5, sh - bot_in), :]
    if rows.size == 0:
        rows = g
    left_in = _edge_inset(rows, lambda i: rows[:, i], sx)
    right_in = _edge_inset(rows, lambda i: rows[:, rows.shape[1] - 1 - i], sx)

    return (x0 + left_in, y0 + top_in,
            max(10, sw - left_in - right_in), max(10, sh - top_in - bot_in))


class MinimapTracker:
    """小地图内框 + 黄点跟踪。

    内框找到后缓存，每帧只在缓存框附近 ±pad 内微调；连续 miss 到上限才全 ROI 重找。
    全 ROI 的 Canny 约 1.5ms，微调约 0.3ms，缓存能把常态开销压到可忽略。
    """

    def __init__(self, cfg: dict):
        mm = (cfg or {}).get("minimap", {}) if isinstance(cfg, dict) else {}
        self.roi_frac = tuple(mm.get("roi", (0.40, 0.35)))
        self.canny = tuple(mm.get("canny", (30, 100)))
        geo = mm.get("geom", {}) or {}
        # 位置约束按实测放宽：文档的 3<=x<=18 / 60<=y<=120 针对 3 行标题的地图，
        # 实际 1~2 行标题时内框在 y≈42，照抄会把正确答案排除掉。
        self.x_range = tuple(geo.get("x", (0, 26)))
        self.y_range = tuple(geo.get("y", (16, 150)))
        # 尺寸门槛必须按「画布」而不是「面板」定：视口实测 144x118 / 210x90 /
        # 210x70 / 269x124，新库 canvas 宽 48~326、高 50~420。min 100/80 会漏掉
        # 一半以上的图，实测射手村那张 210x70 就是被 min_h=80 判死的。
        self.min_w = int(geo.get("min_w", 36))
        self.min_h = int(geo.get("min_h", 36))
        self.aspect = tuple(geo.get("aspect", (0.12, 6.0)))
        dark = mm.get("dark", {}) or {}
        self.dark_lt = int(dark.get("bgr_lt", 85))
        self.dark_ratio = float(dark.get("ratio_gt", 0.55))
        self.dark_fill = float(dark.get("fill_gt", 0.60))
        self.dark_mean = float(dark.get("mean_lt", 140))

        self._box: Optional[Tuple[int, int, int, int]] = None
        self._miss = 0
        self._miss_max = int(mm.get("miss_max", 5))
        self._recheck = int(mm.get("recheck", 90))   # 每 N 帧强制全 ROI 复核一次
        self._frames = 0

        # 黄点锚点（连续性优先）
        self._dot_prev: Optional[Tuple[float, float]] = None
        self._dot_miss = 0
        self._dot_miss_max = int(mm.get("dot_miss_max", 5))
        # 质心细化：黄点是硬边 sprite，落在整数像素网格上（实测 6x6、质心恒 x.5），
        # 所以「亚像素」拿不到真正的亚像素，只能把抗锯齿那点亮度差用上，并且限幅。
        # 限幅 0.5 是硬要求：粘连到黄色平台线时质心会被拖走，不限幅就偏几像素。
        self.dot_refine = bool(mm.get("dot_refine", True))
        self.dot_refine_limit = float(mm.get("dot_refine_limit", 0.5))
        # 上一帧速度（EMA 只喂 velocity，绝不喂坐标）
        self._vel = (0.0, 0.0)
        self._last_t = 0.0

    # ------------------------------------------------------------ 内框检测
    def reset(self) -> None:
        """换图必须调（01 §8.1）：旧图的窗口尺寸会污染新图。"""
        self._box = None
        self._miss = 0
        self._frames = 0
        self._dot_prev = None
        self._dot_miss = 0
        self._vel = (0.0, 0.0)
        self._last_t = 0.0

    def _score_box(self, frame: np.ndarray, x: int, y: int, w: int, h: int) -> Optional[Tuple[float, int, float]]:
        sub = frame[y:y + h, x:x + w]
        if sub.size == 0:
            return None
        dark = ((sub[:, :, 0] < self.dark_lt) &
                (sub[:, :, 1] < self.dark_lt) &
                (sub[:, :, 2] < self.dark_lt)).mean()
        mean = float(sub.mean())
        if mean >= self.dark_mean:
            return None
        return (float(dark), int(w * h), mean)

    def _canvas_in_panel(self, frame: np.ndarray, panel: Tuple[int, int, int, int]) -> Optional[Tuple[int, int, int, int]]:
        """从面板框里切出真正的深色画布。

        为什么必须多这一步：Canny 的闭合轮廓框到的是**整个小地图面板**（标题栏 + 画布），
        实测面板 (2,42,152,157) 里，前 34 行是白底标题「金银岛 / 射手训练场Ⅰ」，
        画布只占 34~147。直接拿面板当画布，归一化坐标会整体下压 22%，
        换算到世界坐标就是几百像素的偏差——比任何滤波误差都大。

        判据用「整行深色像素占比」而不是亮度均值：画布顶是深色洞顶/岩石（dark 0.95），
        标题是白底黑字（dark 0.03），中间没有过渡带，区分度极高。
        """
        px, py, pw, ph = panel
        H, W = frame.shape[:2]
        x0, y0 = max(0, px), max(0, py)
        x1, y1 = min(W, px + pw), min(H, py + ph)
        sub = frame[y0:y1, x0:x1]
        if sub.size == 0:
            return None
        dark = ((sub[:, :, 0] < self.dark_lt) &
                (sub[:, :, 1] < self.dark_lt) &
                (sub[:, :, 2] < self.dark_lt))
        rowd = dark.mean(axis=1)
        sh = rowd.shape[0]

        top = None
        for i in range(sh):
            if rowd[i] > 0.50:
                top = i
                break
        if top is None:
            return None
        bot = None
        for i in range(sh - 1, -1, -1):
            if rowd[i] > 0.50:
                bot = i
                break
        if bot is None or bot - top < self.min_h * 0.6:
            return None

        # 左右：在画布行区间内用「白边占比」剥，画布内容本身不纯白
        g = cv2.cvtColor(sub[top:bot + 1, :], cv2.COLOR_BGR2GRAY)
        sw = g.shape[1]
        left_in = _edge_inset(g, lambda i: g[:, i], int(min(12, max(2, sw // 15))))
        right_in = _edge_inset(g, lambda i: g[:, sw - 1 - i], int(min(12, max(2, sw // 15))))

        bw = sw - left_in - right_in
        bh = bot - top + 1
        if bw < self.min_w * 0.6 or bh < self.min_h * 0.6:
            return None
        return (x0 + left_in, y0 + top, bw, bh)

    def _scan_dark_cc(self, frame: np.ndarray, roi: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
        """深色连通域直取画布——第一判据。

        画布的物理特征就是「面板内最大的一片连续深色矩形」，不需要先找面板再往里切。
        四张不同地图实测：填充率 0.66/0.74/0.92/0.97、原始暗度 0.60/0.67/0.81/0.79、
        原点恒为 (6,72)；而所有干扰项（面板外轮廓、地形、UI）填充率 <= 0.45。
        分界极干净，所以「矩形度」比「面积」更该当主判据。

        为什么把 Canny 降成兜底：Canny 的外轮廓框到的是**整个面板**（含白底标题栏），
        必须靠 _canvas_in_panel 二次切分，而标题行数一变（1 行 / 2 行 / 3 行）切分位置就错。
        实测射手村(210x70)和新图(269x124)两张都是 Canny 给出 283x312 的面板框、
        暗度 0.43 不达标 → 直接判失败，而连通域一枪命中。
        """
        if roi.size == 0:
            return None
        m = ((roi[:, :, 0] < self.dark_lt) &
             (roi[:, :, 1] < self.dark_lt) &
             (roi[:, :, 2] < self.dark_lt)).astype(np.uint8) * 255
        # 闭运算只补 1px 级断续（黄点、传送门图标会把画布戳出小洞）
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, _lab, st, _cen = cv2.connectedComponentsWithStats(m, 8)

        best = None
        best_score = -1.0
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in st[i][:5])
            if w < self.min_w or h < self.min_h:
                continue
            if not (self.x_range[0] <= x <= self.x_range[1]):
                continue
            if not (self.y_range[0] <= y <= self.y_range[1]):
                continue
            ar = w / float(h)
            if not (self.aspect[0] <= ar <= self.aspect[1]):
                continue
            fill = area / float(w * h)
            if fill < self.dark_fill:
                continue
            info = self._score_box(frame, x, y, w, h)
            if info is None:
                continue
            dark, _area, _mean = info
            if dark < self.dark_ratio:
                continue
            s = area * dark * dark * fill
            if s > best_score:
                best_score = s
                best = (x, y, w, h)
        return best

    def _scan_roi(self, frame: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
        """全 ROI 扫描，返回最像深色画布的矩形。"""
        H, W = frame.shape[:2]
        rw, rh = int(W * self.roi_frac[0]), int(H * self.roi_frac[1])
        roi = frame[:rh, :rw]

        # 第一判据：深色连通域直接就是画布，不需要再切面板
        cc = self._scan_dark_cc(frame, roi)
        if cc is not None:
            return cc

        # 兜底：Canny 面板轮廓 → 面板内逐行切画布
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, self.canny[0], self.canny[1])
        cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best = None
        best_score = -1.0
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if w < self.min_w or h < self.min_h:
                continue
            if not (self.x_range[0] <= x <= self.x_range[1]):
                continue
            if not (self.y_range[0] <= y <= self.y_range[1]):
                continue
            ar = w / float(h)
            if not (self.aspect[0] <= ar <= self.aspect[1]):
                continue
            info = self._score_box(frame, x, y, w, h)
            if info is None:
                continue
            dark, area, _mean = info
            if dark < self.dark_ratio:
                continue
            # 面积优先但用 dark^2 加权：否则会把「整个面板（含标题亮条）」
            # 选成内框——面板面积更大但 dark 只有 0.38。
            s = area * dark * dark
            if s > best_score:
                best_score = s
                best = (x, y, w, h)

        if best is None:
            best = self._scan_mask(frame, roi)
        if best is None:
            return None
        # 候选是「面板」，再往里切一刀拿画布；切不出来才退回面板+剥边
        canvas = self._canvas_in_panel(frame, best)
        if canvas is not None:
            return canvas
        return refine_pure_dark_client_rect(frame, best)

    def _scan_mask(self, frame: np.ndarray, roi: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
        """兜底：深色掩码形态学闭运算（01 §3.1 的备选路径）。"""
        m = ((roi[:, :, 0] < self.dark_lt) &
             (roi[:, :, 1] < self.dark_lt) &
             (roi[:, :, 2] < self.dark_lt)).astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        n, _lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        best = None
        best_score = -1.0
        for i in range(1, n):
            x = int(st[i, cv2.CC_STAT_LEFT]); y = int(st[i, cv2.CC_STAT_TOP])
            w = int(st[i, cv2.CC_STAT_WIDTH]); h = int(st[i, cv2.CC_STAT_HEIGHT])
            if w < self.min_w or h < self.min_h:
                continue
            if not (self.x_range[0] <= x <= self.x_range[1] + 40):
                continue
            ar = w / float(h)
            if ar > 3.0:
                continue
            info = self._score_box(frame, x, y, w, h)
            if info is None:
                continue
            dark, area, _ = info
            s = area * dark
            if s > best_score:
                best_score = s
                best = (x, y, w, h)
        if best is None:
            return None
        return refine_pure_dark_client_rect(frame, best)

    def _refine_cached(self, frame: np.ndarray, box: Tuple[int, int, int, int],
                       pad: int = 3) -> Tuple[Optional[Tuple[int, int, int, int]], float]:
        """在缓存框附近微调，返回 (最优框, 匹配分数)。用积分图算暗色比例，很快。"""
        x, y, w, h = box
        H, W = frame.shape[:2]
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # 用 TM_CCOEFF_NORMED 在 ±pad 内找缓存框内容的落点
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
        search = g[y0:y1, x0:x1]
        tpl = g[y:y + h, x:x + w]
        if tpl.shape[0] < 8 or tpl.shape[1] < 8 or search.shape[0] < tpl.shape[0] or search.shape[1] < tpl.shape[1]:
            return None, 0.0
        r = cv2.matchTemplate(search, tpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, ml = cv2.minMaxLoc(r)
        if mx < 0.55:
            return None, float(mx)
        return (x0 + ml[0], y0 + ml[1], w, h), float(mx)

    def find_box(self, frame: np.ndarray, force: bool = False) -> Optional[Tuple[int, int, int, int]]:
        self._frames += 1
        if self._box is not None and not force:
            if self._recheck and self._frames % self._recheck == 0:
                fresh = self._scan_roi(frame)
                if fresh is not None:
                    self._box = fresh
                    self._miss = 0
                    return fresh
            nb, sc = self._refine_cached(frame, self._box)
            if nb is not None:
                info = self._score_box(frame, *nb)
                if info is not None and info[0] >= self.dark_ratio * 0.8:
                    self._box = nb
                    self._miss = 0
                    return nb
            self._miss += 1
            if self._miss < self._miss_max:
                return self._box
        box = self._scan_roi(frame)
        if box is None:
            self._box = None
            return None
        self._box = box
        self._miss = 0
        return box

    # ------------------------------------------------------------ 黄点提取
    @staticmethod
    def _dot_features(bgr: np.ndarray) -> float:
        """01 §4.1(3) 六项评分。bgr 为已裁好的小图。"""
        h, w = bgr.shape[:2]
        if h < 3 or w < 3:
            return -1.0
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        core = float((g >= 235).mean())                       # CoreRatio
        std = float(bgr.reshape(-1, 3).std(axis=0).mean())     # 通道标准差
        area = w * h
        # AreaFit：5~60 之外快速降权
        af = 1.0 if 5 <= area <= 60 else max(0.0, 1.0 - abs(area - 32) / 60.0)
        sf = 1.0 if (w, h) in DOT_SIZES else 0.6               # SquareFit
        dens = float((g >= 120).mean())                        # DensityFit
        # Symmetry：上下/左右镜像一致度
        gb = g.astype(np.float32)
        sy = 1.0 - float(np.abs(gb - cv2.flip(gb, 0)).mean()) / 255.0
        sx = 1.0 - float(np.abs(gb - cv2.flip(gb, 1)).mean()) / 255.0
        sym = max(0.0, (sy + sx) * 0.5)
        return (1.35 * core + 1.00 * max(0.0, 1.0 - std / 28.0) + 0.55 * af +
                0.35 * sf + 0.45 * dens + 0.55 * sym)

    def _yellow_candidates(self, sub: np.ndarray) -> List[Dot]:
        hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, YELLOW_LO, YELLOW_HI)
        n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
        out: List[Dot] = []
        for i in range(1, n):
            x = int(st[i, cv2.CC_STAT_LEFT]); y = int(st[i, cv2.CC_STAT_TOP])
            w = int(st[i, cv2.CC_STAT_WIDTH]); h = int(st[i, cv2.CC_STAT_HEIGHT])
            area = int(st[i, cv2.CC_STAT_AREA])
            if area < 3 or area > 400:
                continue
            # 标准尺寸直接评
            if (w, h) in DOT_SIZES and 5 <= area <= 60:
                sc = self._dot_features(sub[y:y + h, x:x + w])
                if sc > 0:
                    out.append(Dot(x + w / 2.0, y + h / 2.0, w, h, sc, area))
                continue
            # 粘连块（和黄平台线融合）：内部滑窗切 5x5/6x6 候选
            if w > 7 or h > 7:
                if w * h > 4000:                     # 太大是整条平台线，跳过
                    continue
                for ws in (5, 6):
                    if w < ws or h < ws:
                        continue
                    stride = 2 if max(w, h) > 16 else 1
                    for yy in range(y, y + h - ws + 1, stride):
                        for xx in range(x, x + w - ws + 1, stride):
                            sc = self._dot_features(sub[yy:yy + ws, xx:xx + ws])
                            if sc > 0:
                                out.append(Dot(xx + ws / 2.0, yy + ws / 2.0, ws, ws, sc, ws * ws))
        out.sort(key=lambda d: -d.score)
        return out

    def find_dot(self, frame: np.ndarray, box: Tuple[int, int, int, int]) -> Optional[Dot]:
        """连续性优先选点：有锚点就选最近、且距离在 0.22 倍画布宽以内的候选。"""
        x, y, w, h = box
        H, W = frame.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        sub = frame[y0:y1, x0:x1]
        if sub.size == 0:
            return None
        cands = self._yellow_candidates(sub)
        if not cands:
            self._dot_miss += 1
            if self._dot_miss >= self._dot_miss_max:
                self._dot_prev = None
            return None

        if self._dot_prev is None:
            # 初始帧才按评分挑（此时没有锚点可依）
            best = cands[0]
        else:
            px, py = self._dot_prev
            lim = 0.22 * w
            near = [d for d in cands if ((d.cx - px) ** 2 + (d.cy - py) ** 2) ** 0.5 <= lim]
            if not near:
                # 一个都不近：宁缺勿错，先不信这一帧
                self._dot_miss += 1
                if self._dot_miss >= self._dot_miss_max:
                    self._dot_prev = None
                return None
            # 多个都近时，取评分最高的（不再单纯取最近，避免被相邻噪声拽走）
            best = max(near, key=lambda d: d.score)

        self._dot_miss = 0
        best = self._refine_centroid(sub, best)
        self._dot_prev = (best.cx, best.cy)
        return best

    def _refine_centroid(self, sub: np.ndarray, dot: Dot) -> Dot:
        """窗口内亮度加权质心，位移限幅 ±dot_refine_limit。

        期望值别太高：黄点是硬边 sprite，对称性好，质心本来就在 bbox 中心
        （实测 104.50, 65.50），细化带来的位移通常 < 0.1px。
        它真正的用处是**粘连**场景 —— 黄点压在黄色平台线上时 bbox 被拉长，
        bbox 中心会偏，加权质心能往亮点那一侧收回一点。限幅保证不会越收越远。
        """
        if not self.dot_refine:
            return dot
        h, w = sub.shape[:2]
        x0 = int(round(dot.cx - dot.w / 2.0)) - 1
        y0 = int(round(dot.cy - dot.h / 2.0)) - 1
        x1, y1 = x0 + dot.w + 2, y0 + dot.h + 2
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w, x1), min(h, y1)
        if x1 - x0 < 3 or y1 - y0 < 3:
            return dot
        win = sub[y0:y1, x0:x1]
        hsv = cv2.cvtColor(win, cv2.COLOR_BGR2HSV)
        m = cv2.inRange(hsv, YELLOW_LO, YELLOW_HI) > 0
        if not m.any():
            return dot
        # 权重用「亮度超出阈值多少」：核心 255 权重高，抗锯齿边 187 权重低，
        # 这样边缘像素只贡献一点点，不会被当成实体把质心拽走。
        wgt = np.where(m, np.maximum(hsv[:, :, 2].astype(np.float32) - 185.0, 1.0), 0.0)
        tot = float(wgt.sum())
        if tot <= 0:
            return dot
        ys, xs = np.nonzero(wgt)
        cx = float((wgt[ys, xs] * xs).sum() / tot) + x0
        cy = float((wgt[ys, xs] * ys).sum() / tot) + y0
        lim = self.dot_refine_limit
        cx = dot.cx + max(-lim, min(lim, cx - dot.cx))
        cy = dot.cy + max(-lim, min(lim, cy - dot.cy))
        return Dot(cx, cy, dot.w, dot.h, dot.score, dot.area)

    # ------------------------------------------------------------ 红点 / 传送门
    @staticmethod
    def find_red(frame: np.ndarray, box: Tuple[int, int, int, int]) -> List[Tuple[int, int]]:
        """其他玩家红点（01 §4.2）：R>180 且 G<75 且 B<75，面积 2~60。"""
        x, y, w, h = box
        H, W = frame.shape[:2]
        sub = frame[max(0, y):min(H, y + h), max(0, x):min(W, x + w)]
        if sub.size == 0:
            return []
        m = ((sub[:, :, 2] > 180) & (sub[:, :, 1] < 75) & (sub[:, :, 0] < 75)).astype(np.uint8) * 255
        n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        out = []
        for i in range(1, n):
            a = int(st[i, cv2.CC_STAT_AREA])
            if 2 <= a <= 60:
                out.append((int(cen[i][0]), int(cen[i][1])))
        return out

    @staticmethod
    def find_portals(frame: np.ndarray, box: Tuple[int, int, int, int],
                     merge_px: float = 10.0) -> List[Tuple[int, int]]:
        """传送门蓝圈（01 §4.2）：B>180 且 G>130 且 R<100，面积 4~120。

        必须做邻近合并：一个圆环传送门在抗锯齿下会碎成 2~3 个连通域
        （实测同一门检出 3 个点，两个门变 6 个），不合并会让上层以为到处是门。
        """
        x, y, w, h = box
        H, W = frame.shape[:2]
        sub = frame[max(0, y):min(H, y + h), max(0, x):min(W, x + w)]
        if sub.size == 0:
            return []
        m = ((sub[:, :, 0] > 180) & (sub[:, :, 1] > 130) & (sub[:, :, 2] < 100)).astype(np.uint8) * 255
        n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        pts = []
        for i in range(1, n):
            a = int(st[i, cv2.CC_STAT_AREA])
            if 4 <= a <= 120:
                pts.append((float(cen[i][0]), float(cen[i][1]), a))
        if not pts:
            return []
        pts.sort(key=lambda t: -t[2])
        merged: List[List[float]] = []
        for px_, py_, a in pts:
            for g in merged:
                if ((g[0] - px_) ** 2 + (g[1] - py_) ** 2) ** 0.5 <= merge_px:
                    tot = g[2] + a
                    g[0] = (g[0] * g[2] + px_ * a) / tot
                    g[1] = (g[1] * g[2] + py_ * a) / tot
                    g[2] = tot
                    break
            else:
                merged.append([px_, py_, float(a)])
        return [(int(round(g[0])), int(round(g[1]))) for g in merged]

    # ------------------------------------------------------------ 主入口
    def update(self, frame: np.ndarray, now: float = 0.0) -> TrackerResult:
        res = TrackerResult(timestamp=now)
        box = self.find_box(frame)
        if box is None:
            return res
        res.inner_box = box
        # 先存上一帧锚点再调 find_dot：find_dot 内部会把 _dot_prev 更新成本帧值，
        # 更新后拿来算速度会恒等于 0。
        prev = self._dot_prev
        dot = self.find_dot(frame, box)
        if dot is None:
            return res

        bx, by, bw, bh = box
        res.is_detected = True
        res.subpixel_pos = (dot.cx, dot.cy)
        res.pixel_pos = (int(round(dot.cx)), int(round(dot.cy)))
        # norm 用原始亚像素值，绝不做 EMA（01 §8.3）
        res.norm_pos = (min(1.0, max(0.0, dot.cx / bw)), min(1.0, max(0.0, dot.cy / bh)))
        res.other_players = self.find_red(frame, box)
        res.portals = self.find_portals(frame, box)

        if self._last_t > 0 and now > self._last_t and prev is not None:
            dt = now - self._last_t
            if dt > 1e-6:
                vx = (dot.cx - prev[0]) / bw / dt
                vy = (dot.cy - prev[1]) / bh / dt
                a = 0.35
                self._vel = (self._vel[0] * (1 - a) + vx * a, self._vel[1] * (1 - a) + vy * a)
                res.velocity = self._vel
                res.speed = float((self._vel[0] ** 2 + self._vel[1] ** 2) ** 0.5)
        self._last_t = now
        return res
