# -*- coding: utf-8 -*-
"""L2 怪物识别：03 §4 金字塔粗精双级匹配 + §4.1 排除掩膜 + §4.2 NMS。

流水线（全程只读，不发按键）：

    原图帧 ──降采样(0.6x)──> 灰度粗检（全库每只怪一张全身图，多线程，带 Alpha 掩膜）
        │                          │
        │                    每只怪自己的峰（多目标取 top-k）
        │                          ↓
        │                    粗检 NMS(IoU 0.35) 去重
        └──裁 ROI（原分辨率）──> 彩色验证（该怪 3 块代表帧，TM_CCORR_NORMED+掩膜）
                                   ↓ 通过
                              精检三档 0.9/1.0/1.1（该怪所有姿态块）→ NMS(IoU 0.35) → Detection

两级的分工（03 §4 的骨架，判据是本机实测填的）：

1. **粗检只负责「这里可能有东西」**。`TM_CCORR_NORMED` 的分母带整窗能量，同色
   背景（绿水灵站在深绿树丛前）会把分数压到 0.3 以下，正确目标峰值只有 0.27~0.48
   —— 分数绝对值不具判别力，所以门槛只能卡低，误报全靠后面的彩色精检杀。
2. **精检才是判据**：同一位置真怪 CCORR 0.63~0.70，草丛/树影误检 0.31~0.41。
3. **多尺度只在精检层**：03 §4.2 的 NMS 是为「0.9/1.0/1.1 三档产生重叠框」准备的，
   文档没要求粗检遍历三档（粗检遍历会把开销乘 3 而收益极低），所以三档放精检，
   三档框全部产出后统一交 NMS 0.35 合并。
4. **粗检必须带 mask**（03 §8.3）。带与不带差约 2 倍耗时（0.45x 单线程 407ms vs
   205ms），但本图怪种只有几只，代价可接受。

尺度校准：文档 §8.1 说客户端可能放大 1.41 倍 —— 本客户端实测 **1.0**
（官方 sprite 1:1 直接命中，0.6340/0.6235 分），所以全局 scale 用 1.0，不要照抄 1.41。
"""

from __future__ import annotations

import os
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from . import mobs as moblib
from .config import load


# --------------------------------------------------------------------------- 数据结构

@dataclass
class Detection:
    """一次精检确认的怪物。box 是**原图像素**坐标，左上角起点。

    `sub` 是峰值邻域的亚像素偏移（03 §4「计算亚像素几何中心」）：box 保持整数
    （画框 / IoU / 攻击判定都用整数），只有中心点与锚点吃这个浮点偏移。
    """
    mob_id: int
    name: str
    box: Tuple[int, int, int, int]
    score: float
    corr: float = 0.0
    scale: float = 1.0
    block: str = ""
    sub: Tuple[float, float] = (0.0, 0.0)
    # 面部锚点在原图中的绝对位置（03 §3.2 的锚点跟着框走），给上层做「打脸」瞄准
    anchor: Tuple[int, int] = (0, 0)

    @property
    def cx(self) -> float:
        return self.box[0] + self.box[2] / 2.0 + self.sub[0]

    @property
    def cy(self) -> float:
        return self.box[1] + self.box[3] / 2.0 + self.sub[1]

    @property
    def center(self) -> Tuple[float, float]:
        return self.cx, self.cy

    def as_tuple(self) -> Tuple[int, str, Tuple[int, int, int, int], float]:
        return self.mob_id, self.name, self.box, self.score


@dataclass
class DetectResult:
    """一帧的检测输出 + 分段耗时（ms），耗时要能随时看出来卡在哪一级。"""
    detections: List[Detection] = field(default_factory=list)
    # 第 8 类「主角色」的框：**不进 detections**（见 yolo_matcher.detect 注释）。
    # 模板后端不会填这个字段，所以读它的地方一律用 `getattr(dr, "player_dets", ())`。
    player_dets: List[Detection] = field(default_factory=list)
    ts: float = 0.0
    coarse_ms: float = 0.0
    verify_ms: float = 0.0
    fine_ms: float = 0.0
    total_ms: float = 0.0
    coarse_candidates: int = 0      # 粗检出的候选 ROI 数
    coarse_peak: float = 0.0        # 本帧粗检最高响应（对照 gate 用，判断阈值卡得死不死）
    verified: int = 0               # 彩色验证通过的 ROI 数
    raw_boxes: int = 0              # 精检产出的原始框数（三档各一个，NMS 之前）
    scanned_mobs: int = 0           # 本轮粗检扫了几只怪
    lag: int = 0                    # 后台流水线：这批结果比最新提交的帧落后几帧（§8.2）
    error: str = ""                 # 该帧检测异常（不抛给上层，避免整条循环挂掉）
    # ---- 旁路：主角色朝向（2026-12-12，第二路 YOLO，**只读不参与决策**）
    # left / right / center；None = 这一批没跑或没出方向（v7 漏检主角色时必然 None）
    player_dir: Optional[str] = None
    player_dir_score: float = 0.0
    player_dir_ms: float = 0.0

    def by_name(self) -> Dict[str, List[Detection]]:
        out: Dict[str, List[Detection]] = {}
        for d in self.detections:
            out.setdefault(d.name, []).append(d)
        return out

    def summary(self) -> str:
        parts = ["%d 只" % len(self.detections)]
        names: Dict[str, int] = {}
        for d in self.detections:
            names[d.name] = names.get(d.name, 0) + 1
        if names:
            parts.append(" ".join("%s×%d" % (k, v) for k, v in names.items()))
        parts.append("峰值 %.3f" % self.coarse_peak)
        parts.append("%.1fms（粗%.0f 验%.0f 精%.0f）" % (
            self.total_ms, self.coarse_ms, self.verify_ms, self.fine_ms))
        return " | ".join(parts)


# --------------------------------------------------------------------------- 工具

# CCORR_NORMED 的合法值域是 -1~1，所以「被排除/无效」的哨兵不能用 -1（会和
# 真实的负相关混淆），单独取一个域外的值。
_SENTINEL = -9.0

# 姿态优先级：画面上站着/走着的怪远多于飞行/跳跃，验证轮优先拿 stand 帧去比。
_ACT_RANK = {"stand": 0, "move": 1, "fly": 2, "jump": 3, "hit1": 4}


def _nan_to_neg1(a: np.ndarray) -> np.ndarray:
    return np.nan_to_num(a, nan=_SENTINEL, posinf=_SENTINEL, neginf=_SENTINEL)


def _iou(a: Sequence[int], b: Sequence[int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    iw, ih = x2 - x1, y2 - y1
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    return inter / float(aw * ah + bw * bh - inter)


def nms(dets: List[Detection], thr: float = 0.35,
        same_class_only: bool = False) -> List[Detection]:
    """标准 IoU 抑制（03 §4.2）。

    §4.2 原文讲的是「同一只怪物身上……0.9/1.0/1.1 三个重叠框」，语义是同目标
    去重。跨类（不同 mob_id）要不要互压，文档没写，这里由 `same_class_only` 决定，
    默认 False 保持通用，`Matcher` 走配置里的 `nms_same_class`。

    为什么类里默认会传 True：实测红蜗牛 0.621 / 蓝蜗牛 0.619 只差 0.002，跨类按分
    排序等于抛硬币，蓝蜗牛必丢；而它们在精检层其实分得开（蓝蜗牛自己 0.633，红模板
    测同一位置只有 0.519）。同一只怪被 0.9/1.0/1.1 各套一次的重复框仍然会合并，
    因为那是同一个 mob_id。
    """
    order = sorted(dets, key=lambda d: -d.score)
    keep: List[Detection] = []
    for d in order:
        if any(_iou(d.box, k.box) >= thr and
               (not same_class_only or k.mob_id == d.mob_id) for k in keep):
            continue
        keep.append(d)
    return keep


def find_peaks(res: np.ndarray, thr: float, k: int,
               min_dist: int = 8) -> List[Tuple[float, int, int]]:
    """取 res 上最多 k 个互不相邻的局部峰（同一只怪只能出一个）。

    直接 np.nonzero + 排序比 159 次 dilate 便宜得多，而且我们本来就只要 top-k。
    min_dist 是 res 上的像素距离（粗检图口径）。
    """
    ys, xs = np.nonzero(res > thr)
    if ys.size == 0:
        return []
    vals = res[ys, xs]
    order = np.argsort(-vals)[:max(24, k * 6)]
    peaks: List[Tuple[float, int, int]] = []
    for i in order:
        x, y, v = int(xs[i]), int(ys[i]), float(vals[i])
        if any((x - px) ** 2 + (y - py) ** 2 < min_dist ** 2 for _v, px, py in peaks):
            continue
        peaks.append((v, x, y))
        if len(peaks) >= k:
            break
    return peaks


# --------------------------------------------------------------------------- 主类

class Matcher:
    """03 §4 的粗精双级匹配器。

    模板来源是 `core/mobs.py` 生成的模板库（config.monsters.tpl）：
    `<MobID>/mob_global.png` 当粗检代表图，`<MobID>/frames/fNN.png` 当姿态覆盖。

    只读、无状态副作用，可以放在后台线程里按自己的节奏跑（03 §8.2）；
    `detect()` 是同步的，一帧一次全库扫描。
    """

    def __init__(self, cfg: Optional[dict] = None, tpl_root: Optional[str] = None,
                 only: Optional[set] = None):
        self.cfg = cfg or load()
        mc = self.cfg.get("monsters") or {}
        dc = self.cfg.get("mobdetect") or {}

        self.tpl_root = tpl_root or mc.get("tpl") or ""
        self.coarse_scale = float(dc.get("coarse_scale", 0.6))
        self.coarse_gate = float(dc.get("coarse_gate", 0.55))
        self.coarse_mask = bool(dc.get("coarse_mask", True))
        self.coarse_topk = max(1, int(dc.get("coarse_topk", 3)))
        self.peak_dist = max(2, int(dc.get("peak_min_dist", 10)))
        # 兜底值跟 config.py 的 mobdetect.verify_gate 保持一致（单一真值），
        # 两边不一致时「dc 缺字段」的行为会静默退回旧门槛，很难查。
        self.verify_gate = float(dc.get("verify_gate", 0.42))
        self.verify_blocks = max(1, int(dc.get("verify_blocks", 3)))
        # 精检只认 CCORR（03 §4 的判据就是它），分数足够高才放行。
        self.fine_gate = float(dc.get("fine_gate", 0.75))
        self.score_floor = float(dc.get("score_floor", 0.15))
        self.score_min = self.score_floor      # 兼容旧字段名
        self.scales = [float(s) for s in (dc.get("scales") or [1.0])]
        # 缩放档只补「大小差一档」的边缘情况，没必要每档都跑全帧（见 config 注释）
        self.fine_probe_blocks = max(1, int(dc.get("fine_probe_blocks", 4)))
        # 主档 = 最接近 1.0 的那一档，精检先跑它，全帧
        self.main_scale = min(self.scales, key=lambda s: abs(s - 1.0))
        self.nms_iou = float(dc.get("nms_iou", 0.35))
        # 03 §4.2 的 NMS 是同目标去重，只在同类内抑制；跨类压制会让同形状换色的
        # 怪（红/蓝蜗牛，实测只差 0.002）互相挤掉。
        self.nms_same_class = bool(dc.get("nms_same_class", True))
        self.subpixel = bool(dc.get("subpixel", True))
        # 镜像增广：WZ 每个动作只存一个朝向，游戏渲染另一侧靠像素翻转，所以镜像
        # 出来的是真实存在的姿态。粗检和精检共用这个开关（用户 2026-12-01 定）。
        self.mirror_blocks = bool(dc.get("mirror_blocks", True))
        self.workers = max(1, int(dc.get("workers", 4)))
        self.exclude_ui = bool(dc.get("exclude_ui", True))
        self.exclude_rects = dc.get("exclude_rects") or [
            [0.00, 0.00, 0.10, 0.25],     # 小地图面板（实测只到 x<0.10W、y<0.25H）
            [0.00, 0.90, 1.00, 1.00],     # 底部血条 / 快捷栏
        ]
        self.max_tpl_ratio = float(dc.get("max_tpl_ratio", 0.5))
        self.roi_pad = float(dc.get("roi_pad", 0.30))
        self.last_black_border = None      # 最近一帧检出的有效画面区（日志/调试用）

        if not self.tpl_root or not os.path.isdir(self.tpl_root):
            raise FileNotFoundError("模板库不存在：%s（先跑 tools/build_mobs.py）" % self.tpl_root)

        self.templates = [t for t in moblib.load_all(self.tpl_root)
                          if not only or t.mob_id in only]
        if not self.templates:
            raise RuntimeError("模板库为空：%s" % self.tpl_root)

        self._build_coarse()

        # 精检模板预处理缓存：(mob_id, scale) -> [item...]
        # 只缓存「最近用过」的怪 —— 活跃怪一般就几只，缓存 24 只约 10MB。
        self._fine_cache: "OrderedDict[Tuple[int, float], List[dict]]" = OrderedDict()
        self._cache_cap = 24
        self._pool: Optional[ThreadPoolExecutor] = None
        self.last: Optional[DetectResult] = None

    # ---------------------------------------------------------------- 预处理

    def _build_coarse(self) -> None:
        """预生成粗检模板：只取每只怪的 mob_global，灰度 + 掩膜内零均值。"""
        self._coarse: List[dict] = []
        for t in self.templates:
            im = moblib.imread_any(t.global_file)
            if im is None or im.ndim != 3 or im.shape[2] != 4:
                continue
            nw = max(3, int(round(im.shape[1] * self.coarse_scale)))
            nh = max(3, int(round(im.shape[0] * self.coarse_scale)))
            rgb = cv2.resize(im[:, :, :3], (nw, nh), interpolation=cv2.INTER_AREA)
            a = cv2.resize(im[:, :, 3], (nw, nh), interpolation=cv2.INTER_AREA)
            m = (a > 128).astype(np.uint8)
            if int(m.sum()) < 8:
                continue
            g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
            # 掩膜内零均值 + 掩膜外清零：不做这一步，亮背景会把所有模板推到 0.9 以上
            tz = np.ascontiguousarray((g - float(g[m > 0].mean())) * m)
            if float((tz * tz).sum()) < 1.0:
                continue
            base = {
                "mob_id": t.mob_id, "name": t.name,
                "w": nw, "h": nh, "full_w": im.shape[1], "full_h": im.shape[0],
            }
            # 镜像条目和原条目同 mob_id、同尺寸、同 full_w/full_h，所以两者在同一个
            # 位置的框 IoU=1.0，粗检 NMS 会把重复的那一份压掉，不会双报。
            for mir in ((False, True) if self.mirror_blocks else (False,)):
                self._coarse.append(dict(
                    base,
                    tpl=tz if not mir else np.ascontiguousarray(tz[:, ::-1]),
                    # 03 §8.3：粗检也必须带 Alpha 掩膜，否则透明区当纯黑参与匹配
                    m=(m * 255).astype(np.uint8) if not mir
                    else np.ascontiguousarray((m[:, ::-1] * 255).astype(np.uint8)),
                    mir=mir,
                ))

    def _fine_items(self, mob: moblib.MobTemplate, scale: float) -> List[dict]:
        """该怪在给定尺度下所有姿态块的预处理结果（零均值 + 掩膜），带缓存。"""
        key = (mob.mob_id, round(scale, 3))
        hit = self._fine_cache.get(key)
        if hit is not None:
            self._fine_cache.move_to_end(key)
            return hit

        items: List[dict] = []
        for b in mob.blocks:
            im = moblib.imread_any(os.path.join(mob.root, b["file"]))
            if im is None or im.ndim != 3 or im.shape[2] != 4:
                continue
            if abs(scale - 1.0) > 1e-3:
                nw = max(4, int(round(im.shape[1] * scale)))
                nh = max(4, int(round(im.shape[0] * scale)))
                interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
                im = cv2.resize(im, (nw, nh), interpolation=interp)
            # 镜像块：WZ 每个动作只存一个朝向，游戏渲染另一侧靠像素翻转，
            # 所以这不是伪造姿态。锚点跟着翻：fx' = w - fx - fw（否则面部位置会翻到另一边）。
            variants = [(False, im)]
            if self.mirror_blocks:
                variants.append((True, np.ascontiguousarray(im[:, ::-1])))
            anc = tuple(b.get("anchor") or (0, 0, 0, 0))
            for mir, j in variants:
                m01 = (j[:, :, 3] > 128).astype(np.uint8)
                if int(m01.sum()) < 12:
                    continue
                chans = []
                for c in range(3):
                    ch = j[:, :, c].astype(np.float32)
                    chans.append(np.ascontiguousarray((ch - float(ch[m01 > 0].mean())) * m01))
                anc_m = anc
                if mir and len(anc) >= 4:
                    anc_m = (j.shape[1] - anc[0] - anc[2], anc[1], anc[2], anc[3])
                items.append({
                    "ch": chans, "m": (m01 * 255).astype(np.uint8),
                    "m01": m01 > 0,
                    "w": j.shape[1], "h": j.shape[0],
                    "file": b["file"] + ("(mir)" if mir else ""), "anchor": anc_m,
                    "fill": float(b.get("fill") or 0.0),
                    "energy": float(b.get("anchor_energy") or 0.0),
                    "act_rank": _ACT_RANK.get(b.get("act"), 9),
                })

        # 验证轮用哪几块：先按动作排（stand 最常出现在画面上），同动作再比填充率。
        # 锚点改由素材库给之后 anchor_energy 恒为 0，不能再拿它当主判据。
        items.sort(key=lambda it: (it["act_rank"], -it["fill"], -it["energy"]))
        self._fine_cache[key] = items
        self._fine_cache.move_to_end(key)
        while len(self._fine_cache) > self._cache_cap:
            self._fine_cache.popitem(last=False)
        return items

    def _pool_get(self) -> ThreadPoolExecutor:
        if self._pool is None:
            # 模板匹配在 OpenCV 里会释放 GIL，所以线程真能并行（实测 159 只 616ms → 4 线程 195ms）
            self._pool = ThreadPoolExecutor(max_workers=self.workers)
        return self._pool

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False)
            self._pool = None

    # ---------------------------------------------------------------- 掩膜

    def _exclude_mask(self, h: int, w: int) -> np.ndarray:
        """03 §4.1：固定 UI 区域（小地图/血条/快捷栏/聊天框）置零，避免图标被当怪。"""
        m = np.ones((h, w), np.uint8)
        for r in self.exclude_rects:
            x0, y0, x1, y1 = [float(v) for v in r]
            m[int(h * y0):int(h * y1), int(w * x0):int(w * x1)] = 0
        return m

    @staticmethod
    def _black_border(frame: np.ndarray, pad: int = 3
                      ) -> Optional[Tuple[int, int, int, int]]:
        """窗口未渲染的纯黑边，从四条边向内扫连续的近黑行/列。

        返回有效画面区域 (x0, y0, x1, y1)；四边都没黑边时返回 None。

        为什么必须逐帧量而不能写进 exclude_rects：黑边宽度随窗口缩放/分辨率变化。
        实测 1707x960 抓帧里右侧 x>=1374（19.5% 宽）、下方 y>=776（19% 高）是纯黑，
        而 matchTemplate 在「模板一半压在黑边上」时归一化分母骤减，会爆出
        0.44~0.49 的伪峰——分数比真怪还高，还挤占 topk 名额。

        pad 是向画面内收的余量：0.6x 用 INTER_AREA 缩小时黑边交界会混出
        1~2px 的灰阶过渡，纯黑判定漏掉它们，伪峰就落在这一条上。
        """
        if frame is None or frame.ndim != 3:
            return None
        # 两次 cv2.reduce 比 frame.max(axis=2) 快 10 倍（19.5ms → 1.7ms）
        colmax = cv2.reduce(frame, 0, cv2.REDUCE_MAX).reshape(-1, frame.shape[2]).max(axis=1)
        rowmax = cv2.reduce(frame, 1, cv2.REDUCE_MAX).reshape(-1, frame.shape[2]).max(axis=1)
        h, w = frame.shape[:2]
        thr = 8
        x0 = 0
        while x0 < w and colmax[x0] < thr:
            x0 += 1
        x1 = w
        while x1 > x0 and colmax[x1 - 1] < thr:
            x1 -= 1
        y0 = 0
        while y0 < h and rowmax[y0] < thr:
            y0 += 1
        y1 = h
        while y1 > y0 and rowmax[y1 - 1] < thr:
            y1 -= 1
        if x0 == 0 and y0 == 0 and x1 == w and y1 == h:
            return None                        # 没有黑边，别动
        # 保护：整图偏暗（夜景/黑屏淡入）时不要把画面自己抹掉
        if (x1 - x0) * (y1 - y0) < 0.35 * w * h:
            return None
        return (min(x0 + pad, w - 1), min(y0 + pad, h - 1),
                max(x1 - pad, 1), max(y1 - pad, 1))

    # ---------------------------------------------------------------- 粗检

    def _coarse_scan(self, gray: np.ndarray, excl: Optional[np.ndarray],
                     mob_ids: Optional[set] = None
                     ) -> Tuple[List[Tuple[int, float, float, float, int, int]], float]:
        """全库灰度粗检。返回 ([(mob_id, score, cx, cy, w, h)], 本帧最高响应)。

        坐标是**原图像素**。每只怪各自出峰，不做跨怪比较 —— 分数绝对值不可比
        （背景依赖），所以门槛只能按「每只怪自己有没有明显响应」来卡。
        `mob_ids` 给定时只扫这些怪（本图怪种），这是性能的关键：
        全库 151 只 51ms（8 线程），只扫 7 只 3ms。

        返回的 w/h 是**原图口径**的框尺寸（full_w/full_h），供 NMS 算 IoU：
        粗检 NMS 的作用就是把「同一片草丛被几十只怪抢」的重复框压掉。
        第二个返回值是本帧所有模板里最高的响应（被 gate 挡掉之前），
        编排层拿它对照 gate 判断阈值卡得死不死。
        """
        H, W = gray.shape[:2]
        s = self.coarse_scale
        max_w = int(W * self.max_tpl_ratio)
        max_h = int(H * self.max_tpl_ratio)

        jobs = [c for c in self._coarse
                if c["w"] <= max_w and c["h"] <= max_h
                and (mob_ids is None or c["mob_id"] in mob_ids)]

        # 图像侧必须和模板侧一样做零均值。模板在 _build_coarse 里已经减掉掩膜内均值，
        # 而 TM_CCORR_NORMED 的分母是 sqrt(ΣT²·ΣI²)：图像不减均值时 ΣI² 里含背景
        # 直流，模板块内背景占比越高分数被稀释得越狠 —— 实测同一帧真怪位，花蘑菇
        # 63x58 只有 0.40、绿水灵 63x84 只有 0.29，而怪基本占满的蓝蜗牛 35x34 有 0.63。
        # 用同尺寸 box 均值减一次（局部高通），两边进同一空间，等价于带掩膜的 NCC。
        # 按模板尺寸缓存：本图 7 只怪只有几种尺寸，整帧只算几次。
        hps: dict = {}

        def hp_of(w: int, h: int) -> np.ndarray:
            g = hps.get((w, h))
            if g is None:
                g = gray - cv2.boxFilter(gray, -1, (w, h), normalize=True)
                hps[(w, h)] = g
            return g

        def work(c: dict):
            try:
                g = hp_of(c["w"], c["h"])
                if self.coarse_mask:
                    res = cv2.matchTemplate(g, c["tpl"], cv2.TM_CCORR_NORMED,
                                            mask=c["m"])
                else:
                    res = cv2.matchTemplate(g, c["tpl"], cv2.TM_CCORR_NORMED)
            except cv2.error:
                return None
            res = _nan_to_neg1(res)
            if excl is not None:
                # excl 是「中心坐标」语义（1=可搜），res 的索引却是模板**左上角**。
                # 之前直接 res[excl] 等于错位半只怪：实测右侧黑边已置零，伪峰仍
                # 停在 x=1372，因为它对应的 excl 索引落在 1352（还在画面里）。
                # 用 erode 把「框覆盖范围内碰到排除区」的位置也排掉。
                # anchor 必须是 (0,0)：默认中心锚点会让腐蚀窗向左上偏半个模板，
                # 于是 e[y,x] 判的是 [x-w/2, x+w/2] 而不是模板真实覆盖的 [x, x+w)，
                # 边界那一圈就漏排（实测 y=772 的残峰就是这么留下的）。
                k = np.ones((c["h"], c["w"]), np.uint8)
                e = cv2.erode(excl, k, anchor=(0, 0),
                              borderType=cv2.BORDER_CONSTANT, borderValue=0)
                e = e[:res.shape[0], :res.shape[1]]
                if e.shape == res.shape:
                    res[e == 0] = _SENTINEL
            # 不管过不过 gate 都记一下这一帧的最高响应，编排层要拿它判断阈值卡得死不死
            fmax = float(res.max()) if res.size else 0.0
            peaks = find_peaks(res, self.coarse_gate, self.coarse_topk, self.peak_dist)
            if not peaks:
                return (None, fmax)
            out = []
            for v, x, y in peaks:
                # 峰值是模板左上角，换算成原图中心
                cx = (x + c["w"] / 2.0) / s
                cy = (y + c["h"] / 2.0) / s
                out.append((c["mob_id"], float(v), cx, cy,
                            int(c["full_w"]), int(c["full_h"])))
            return (out, fmax)

        found: List[Tuple[int, float, float, float, int, int]] = []
        peak = 0.0
        if len(jobs) >= 8 and self.workers > 1:
            # 注意：不能 `with ThreadPoolExecutor()` —— 退出会 shutdown 掉池子，
            # 下一次 detect 又得重建线程，10fps 下这个开销不能接受。
            ex = self._pool_get()
            results = list(ex.map(work, jobs))
        else:
            results = [work(c) for c in jobs]
        for r in results:
            if not r:
                continue
            out, fmax = r
            if fmax > peak:
                peak = fmax
            if out:
                found.extend(out)
        # 镜像让每只怪有两个条目（原 + 镜像），各自出 topk 个峰，同一只怪会被报两份。
        # 先在 mob_id 内按峰距合并并截断到 topk，保住「一只怪最多出 topk 个候选」的
        # 原语义，再统一交给跨条目的 IoU NMS 压掉同位置重复。
        return self._coarse_nms(self._limit_per_mob(found)), max(0.0, peak)

    def _limit_per_mob(self, cands: List[Tuple[int, float, float, float, int, int]]
                       ) -> List[Tuple[int, float, float, float, int, int]]:
        """同一 mob_id 的候选按分数降序，峰距 < peak_min_dist(换算回原图) 视为同一只。

        限额是 `topk × 朝向数`：镜像后同一只怪有两个模板条目，若仍按 topk 截断，
        镜像捞到的新位置会把原来能命中的位置挤出名额（实测红蜗牛 (635,448) 就是这样
        被 (565,448) 挤掉的）。同位置的重复框由后面的 IoU NMS 负责压。
        """
        if not cands:
            return cands
        limit = self.coarse_topk * (2 if self.mirror_blocks else 1)
        min_d = max(1.0, self.peak_dist / self.coarse_scale)
        groups: dict = {}
        for c in sorted(cands, key=lambda x: -x[1]):
            groups.setdefault(c[0], []).append(c)
        out: List[Tuple[int, float, float, float, int, int]] = []
        for rows in groups.values():
            keep: List[Tuple[int, float, float, float, int, int]] = []
            for c in rows:
                if any((c[2] - k[2]) ** 2 + (c[3] - k[3]) ** 2 < min_d ** 2 for k in keep):
                    continue
                keep.append(c)
                if len(keep) >= limit:
                    break
            out.extend(keep)
        return out

    def _coarse_nms(self, cands: List[Tuple[int, float, float, float, int, int]]
                    ) -> List[Tuple[int, float, float, float, int, int]]:
        """03 §4.2 的 NMS 用在粗检层：按置信度降序，IoU>0.35 的冗余框抑制掉。

        实测（本帧 0.45x / gate 0.20）：156 个候选 → 49 个；原有的位置聚类只
        压到 86 个，所以 NMS 比聚类更狠，没必要两套都留。
        注意粗检分不可跨怪比较，但 NMS 只比「同一个位置长得像不像」，不跨位置
        比大小，所以这里用粗检分排序是安全的。
        """
        if not cands:
            return cands
        thr = self.nms_iou
        same = self.nms_same_class
        order = sorted(cands, key=lambda c: -c[1])
        keep: List[Tuple[int, float, float, float, int, int]] = []
        for mid, score, cx, cy, bw, bh in order:
            box = (cx - bw / 2.0, cy - bh / 2.0, bw, bh)
            dup = False
            for _m, _s, kx, ky, kw, kh in keep:
                if same and _m != mid:
                    continue
                if _iou(box, (kx - kw / 2.0, ky - kh / 2.0, kw, kh)) >= thr:
                    dup = True
                    break
            if not dup:
                keep.append((mid, score, cx, cy, bw, bh))
        return keep

    # ---------------------------------------------------------------- 精检

    @staticmethod
    def _subpix(res: np.ndarray, x: int, y: int) -> Tuple[float, float]:
        """03 §4「计算亚像素几何中心」：峰值邻域 3x3 抛物线拟合。

        res[i,j] 是模板左上角放在 (j,i) 时的响应，峰一定是局部极大，所以用
        上/下/左/右四点各做一次一维抛物线拟合即可：
            dx = 0.5 * (f(-1) - f(+1)) / (f(-1) - 2f(0) + f(+1))
        分母趋零（平坦峰）或邻域被排除掩膜置成 -1 的哨兵时直接退化到整数峰。
        偏移钳在 ±0.5：超过半像素说明邻域不是单峰，拟合不可信。
        """
        h, w = res.shape[:2]
        if x <= 0 or y <= 0 or x >= w - 1 or y >= h - 1:
            return 0.0, 0.0
        c = float(res[y, x])
        lf, rt = float(res[y, x - 1]), float(res[y, x + 1])
        up, dn = float(res[y - 1, x]), float(res[y + 1, x])
        if min(lf, rt, up, dn) < _SENTINEL + 0.5:      # 邻域踩到排除区哨兵
            return 0.0, 0.0
        dx = dy = 0.0
        den = lf + rt - 2.0 * c
        if abs(den) > 1e-6:
            dx = 0.5 * (lf - rt) / den
        den = up + dn - 2.0 * c
        if abs(den) > 1e-6:
            dy = 0.5 * (up - dn) / den
        return (max(-0.5, min(0.5, dx)), max(-0.5, min(0.5, dy)))

    def _match_roi(self, chans, x0: int, y0: int, x1: int, y1: int,
                   items: List[dict], limit: int,
                   excl: Optional[np.ndarray] = None
                   ) -> Optional[Tuple[float, tuple, dict, float, Tuple[float, float]]]:
        """在 ROI 里用一组预处理模板做彩色匹配。

        返回 (ccorr, box, item, corr, (dx, dy))。**挑选与门控都用 ccorr**
        （03 §8.3 的 TM_CCORR_NORMED 是唯一判据）；corr 只作为日志参考，
        tracker / HUD 拿它显示匹配质量，不参与任何判定。

        `excl` 给定时，ROI 里落在 UI 排除区的响应点全部压成 -1（03 §4.1 要求
        粗检和精检的响应图都乘掩膜）。只有 ROI 真的碰到排除区才付出这次 erode。
        """
        best: Optional[Tuple[float, tuple, dict, float, Tuple[float, float]]] = None
        for it in items[:limit]:
            tw, th = it["w"], it["h"]
            if th > (y1 - y0) or tw > (x1 - x0):
                continue
            acc = None
            nch = 0
            # 与粗检同一个理由：模板 ch 是掩膜内零均值，图像 ROI 也要减掉同尺寸
            # 局部均值，否则 CCORR 分母里的背景直流会把分数稀释（精检层实测
            # 花蘑菇真怪位 0.35 → 0.84、蓝蜗牛 0.63 → 0.98）。
            roi_hp = []
            for c in range(3):
                roi = chans[c][y0:y1, x0:x1]
                roi_hp.append(roi - cv2.boxFilter(roi, -1, (tw, th), normalize=True))
            for c in range(3):
                try:
                    r = cv2.matchTemplate(roi_hp[c], it["ch"][c],
                                          cv2.TM_CCORR_NORMED, mask=it["m"])
                except cv2.error:
                    acc = None
                    break
                r = _nan_to_neg1(r)
                acc = r if acc is None else acc + r
                nch += 1
            if acc is None or nch == 0:
                continue
            res = acc / nch

            # 03 §4.1：精检响应图也要乘排除掩膜。
            # res[i,j] 合法 ⟺ 模板覆盖的 [i:i+th, j:j+tw] 整块都在掩膜内，
            # 等价于对掩膜做 th×tw 的腐蚀（窗口里有一个 0 就作废）。
            if excl is not None:
                es = excl[y0:y1, x0:x1]
                if es.min() == 0:
                    k = np.ones((th, tw), np.uint8)
                    es_p = np.pad(es.astype(np.uint8), ((0, th - 1), (0, tw - 1)),
                                  constant_values=0)
                    er = cv2.erode(es_p, k, anchor=(0, 0),
                                   borderType=cv2.BORDER_CONSTANT, borderValue=0)
                    hh, ww = res.shape[:2]
                    res[er[:hh, :ww] == 0] = _SENTINEL

            _mn, mx, _ml, loc = cv2.minMaxLoc(res)
            if not np.isfinite(mx):
                continue
            bx, by = x0 + int(loc[0]), y0 + int(loc[1])
            corr = self._corr_at(chans, it, bx, by)
            sub = self._subpix(res, int(loc[0]), int(loc[1])) if self.subpixel else (0.0, 0.0)
            if best is None or float(mx) > best[0]:
                best = (float(mx), (bx, by, tw, th), it, corr, sub)
        return best

    def _corr_at(self, chans, it: dict, x: int, y: int) -> float:
        """掩膜内逐通道 Pearson 相关（-1~1），取三通道均值。

        模板侧 already 零均值；画面侧在掩膜内再减一次均值。纯色通道（方差≈0）
        跳过，避免除零放大噪声。
        """
        th, tw = it["h"], it["w"]
        mv = it["m01"]
        total, n = 0.0, 0
        for c in range(3):
            sub = chans[c][y:y + th, x:x + tw]
            if sub.shape[0] != th or sub.shape[1] != tw:
                return -1.0
            tv = it["ch"][c][mv]
            sv = sub[mv]
            sv = sv - sv.mean()
            den = float(np.linalg.norm(tv) * np.linalg.norm(sv))
            if den < 1e-6:
                continue
            total += float(np.dot(tv, sv) / den)
            n += 1
        return total / n if n else -1.0

    def _roi_of(self, cx: float, cy: float, w: float, h: float,
                H: int, W: int) -> Tuple[int, int, int, int]:
        """按模板尺寸 + roi_pad 裁 ROI，保证不越界、且不小于模板本身。"""
        pad = self.roi_pad
        hw = max(4.0, w * (0.5 + pad))
        hh = max(4.0, h * (0.5 + pad))
        x0 = max(0, int(cx - hw))
        y0 = max(0, int(cy - hh))
        x1 = min(W, int(cx + hw))
        y1 = min(H, int(cy + hh))
        if x1 - x0 < w or y1 - y0 < h:
            return 0, 0, 0, 0
        return x0, y0, x1, y1

    # ---------------------------------------------------------------- 主流程

    def detect(self, frame: np.ndarray, ts: Optional[float] = None,
               mob_ids: Optional[set] = None) -> DetectResult:
        """一帧完整检测。`mob_ids` 给定时只扫这些怪（引擎的活跃集合，省时间）。"""
        t_start = time.perf_counter()
        res = DetectResult(ts=time.perf_counter() if ts is None else float(ts))
        if frame is None or frame.ndim != 3:
            return res
        H, W = frame.shape[:2]

        s = self.coarse_scale
        small = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        gray = np.ascontiguousarray(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)).astype(np.float32)
        excl_gray = excl_full = None
        if self.exclude_ui:
            # 两层各自独立判黑边：粗检响应图的坐标系是 0.6x，用全分辨率的黑边
            # 掩膜 NEAREST 缩下来会差 1px（1371*0.6=822.6 → 落在 822），
            # 那 1px 就够伪峰活下来（实测 x=1371 的蘑菇仔假峰正是这样漏的）。
            excl_full = self._exclude_mask(H, W)
            bb = self._black_border(frame)
            self.last_black_border = bb
            if bb is not None:
                x0, y0, x1, y1 = bb
                keep = np.zeros_like(excl_full)
                keep[y0:y1, x0:x1] = excl_full[y0:y1, x0:x1]
                excl_full = keep
            excl_full = np.ascontiguousarray(excl_full)

            excl_gray = self._exclude_mask(gray.shape[0], gray.shape[1])
            bb_s = self._black_border(small)
            if bb_s is not None:
                x0, y0, x1, y1 = bb_s
                keep = np.zeros_like(excl_gray)
                keep[y0:y1, x0:x1] = excl_gray[y0:y1, x0:x1]
                excl_gray = keep
            excl_gray = np.ascontiguousarray(excl_gray)

        # 1) 粗检（0.6x 灰度 + Alpha 掩膜 + 每只怪各自出峰 + NMS 去重）
        t0 = time.perf_counter()
        by_id = {t.mob_id: t for t in self.templates}
        cands, peak = self._coarse_scan(gray, excl_gray, mob_ids)
        res.coarse_ms = (time.perf_counter() - t0) * 1000
        res.scanned_mobs = len(by_id) if mob_ids is None else len(mob_ids & set(by_id))
        res.coarse_candidates = len(cands)
        res.coarse_peak = peak
        if not cands:
            res.total_ms = (time.perf_counter() - t_start) * 1000
            self.last = res
            return res

        chans = tuple(np.ascontiguousarray(frame[:, :, c]).astype(np.float32) for c in range(3))

        # 2) 彩色验证：只在 ROI 里跑，每只怪若干块代表帧（只有 CCORR 一个判据）
        t0 = time.perf_counter()
        passed: List[Tuple[int, float, float]] = []
        for mid, score, cx, cy, _bw, _bh in sorted(cands, key=lambda c: -c[1]):
            mob = by_id.get(mid)
            if mob is None:
                continue
            items = self._fine_items(mob, 1.0)
            if not items:
                continue
            x0, y0, x1, y1 = self._roi_of(cx, cy, items[0]["w"], items[0]["h"], H, W)
            if x1 <= x0:
                continue
            r = self._match_roi(chans, x0, y0, x1, y1, items, self.verify_blocks,
                                excl_full)
            if r is None or r[0] < self.verify_gate:
                continue
            passed.append((mid, cx, cy))
        res.verify_ms = (time.perf_counter() - t0) * 1000
        res.verified = len(passed)
        if not passed:
            res.total_ms = (time.perf_counter() - t_start) * 1000
            self.last = res
            return res

        # 3) 精检：多尺度三档 0.9/1.0/1.1 全部产出，三档重叠框交给 NMS 0.35 合并
        #    （03 §4.2 的硬性要求就是这一步，不是粗检层）
        #    分档：主档跑全帧；缩放档只跑前 fine_probe_blocks 块，且主档没过 gate
        #    就整只放弃。理由见 config.mobdetect.fine_probe_blocks 的注释。
        t0 = time.perf_counter()
        raw: List[Detection] = []
        order = sorted(self.scales, key=lambda s: (abs(s - self.main_scale), s))

        def fine_work(job) -> List[Detection]:
            """一个候选的精检（主档全帧 + 缩放档探针）。按候选并行，见调用处。"""
            mid, cx, cy = job
            mob = by_id.get(mid)
            if mob is None:
                return []
            out: List[Detection] = []
            main_ok = False
            for sc in order:
                is_main = abs(sc - self.main_scale) < 1e-6
                if not is_main and not main_ok:
                    continue
                items = self._fine_items(mob, sc)
                if not items:
                    continue
                # 用最大那块定 ROI 尺寸，保证所有姿态都放得下
                mw = max(it["w"] for it in items)
                mh = max(it["h"] for it in items)
                x0, y0, x1, y1 = self._roi_of(cx, cy, mw, mh, H, W)
                if x1 <= x0:
                    continue
                k = len(items) if is_main else min(len(items), self.fine_probe_blocks)
                r = self._match_roi(chans, x0, y0, x1, y1, items, k, excl_full)
                if r is None:
                    continue
                score, box, it, corr, sub = r
                if is_main:
                    main_ok = score >= self.fine_gate and score >= self.score_floor
                if score < self.fine_gate or score < self.score_floor:
                    continue
                ax, ay, aw, ah = it["anchor"]
                out.append(Detection(
                    mob_id=mid, name=mob.name, box=box, score=score, scale=sc,
                    block=it["file"], corr=corr, sub=sub,
                    anchor=(int(box[0] + ax + aw / 2.0 + sub[0]),
                            int(box[1] + ay + ah / 2.0 + sub[1])),
                ))
            return out

        # `_fine_items` 内部会写 OrderedDict 缓存（move_to_end），多线程同时 miss
        # 会踩它，所以在主线程先把所有 (怪, 尺度) 跑热，work 里只读。
        for mid, cx, cy in passed:
            mob = by_id.get(mid)
            if mob is not None:
                for sc in order:
                    self._fine_items(mob, sc)

        # 03 §4「4~8 线程并发」：ROI 之间零依赖，_match_roi 里只有 numpy/cv2 的
        # 只读操作和局部变量，线程安全。按候选并行（候选内部三档有先后依赖）。
        if len(passed) >= 4 and self.workers > 1:
            raw = [d for chunk in self._pool_get().map(fine_work, passed)
                   for d in chunk]
        else:
            raw = [d for job in passed for d in fine_work(job)]
        res.fine_ms = (time.perf_counter() - t0) * 1000
        res.raw_boxes = len(raw)

        res.detections = nms(raw, self.nms_iou, same_class_only=self.nms_same_class)
        res.total_ms = (time.perf_counter() - t_start) * 1000
        self.last = res
        return res

    def detect_mobs(self, frame: np.ndarray, mob_ids, **kw) -> DetectResult:
        """只扫指定怪（引擎里把「本图怪种」作为扫描范围，帧率能省一大截）。"""
        return self.detect(frame, mob_ids=set(mob_ids), **kw)

    # ---------------------------------------------------------------- 自检

    def info(self) -> str:
        return ("粗检 %d 只/%d 模板（scale %.2f, gate %.2f, mask %s, top-k %d, %d 线程%s）| "
                "精检三档 %s, gate %.2f, 亚像素 %s | NMS IoU %.2f %s" % (
                    len({c["mob_id"] for c in self._coarse}), len(self._coarse),
                    self.coarse_scale, self.coarse_gate,
                    "on" if self.coarse_mask else "off", self.coarse_topk,
                    self.workers, ", 镜像" if self.mirror_blocks else "",
                    self.scales, self.fine_gate,
                    "on" if self.subpixel else "off", self.nms_iou,
                    "同类内" if self.nms_same_class else "跨类"))
