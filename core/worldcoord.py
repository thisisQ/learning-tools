# -*- coding: utf-8 -*-
"""L3 小地图视口 → 物理世界坐标（01 §5 §6 §7）。

三个坐标系必须分清，混了就是几百像素的错：
    norm   (0~1)              黄点在**小地图面板**里的相对位置，来自 TrackerResult
    canvas                    完整缩略图 png（只用于「这张图是不是当前地图」的校验）
    world  (px，可负)         游戏物理坐标，等于 Foothold 那套，centerX/centerY 可负

世界坐标与小地图分辨率无关：
    world_x = norm_x * width - centerX

小地图是**整张地图等比缩放进面板**的（104040000 实测：视口 144x118、图内容
156x128，两向缩放比 0.923/0.922 一致），所以 norm 直接就是整图的归一化位置。
不需要逆解 offset，也不需要跟 canvas 像素较劲。

## 精度是怎么处理的（01 §6 §7，这是本质问题，别绕）

黄点落在整数面板像素上（实测三叉路 6x6、质心恒 x.5），1 面板像素 ≈ 14~16 世界像素，
单帧测量天生带 ±7 世界像素量级的误差。**压不下去，只能绕**：

1. 站立时 Y 轴不用测量值，直接换成脚下平台表面高度（platformgraph.snap）
2. 水平方向交给 HorizontalMotionModel 吃掉量化台阶（01 §7.2）
3. 黄点与脚底之间的固定偏移用多帧中位数自标定（世界像素，实测 ≈109 ≈ 角色身高）

顺序：norm → world → 运动学 → 吸附。
"""

from __future__ import annotations

import statistics
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional, Tuple

import cv2
import numpy as np

from .motionmodel import HorizontalMotionModel
from .platformgraph import PlatformGraph

# canvas 可信度校验失败后多久重试一次（秒）。成功则永久缓存。
# 取 1 秒：一次坏帧（对话框遮住小地图）不该让坐标永久消失，也不该每帧重算 Sobel。
_VERIFY_RETRY_SEC = 1.0


@dataclass
class WorldPos:
    """最终世界坐标。x/y 是「黄点」口径（与文档一致），要脚底就加 bias。"""
    x: float
    y: float
    source: str = "direct"     # direct 直算 / scroll 卷轴逆解 / geom 几何兜底
    confident: bool = True
    offset: Optional[Tuple[float, float]] = None
    canvas_score: float = 1.0  # canvas 与视口的结构相关分，< verify_min 说明数据不可信
    # ---- 以下给校准与日志用，不参与决策 ----
    raw_x: float = 0.0         # 未过运动模型的水平坐标
    raw_y: float = 0.0         # 未吸附的 Y
    snap: str = "none"         # platform / ladder / none
    snap_dy: float = 0.0       # 脚底 - 平台面（世界 px），站立时应接近 0
    platform_id: Optional[int] = None
    bias_canvas: float = 0.0   # 当前使用的黄点抬高偏移（画布像素）
    bias_world: float = 0.0    # 同一偏移的世界像素（脚底 = y + 本值）


def _sobel(gray: np.ndarray) -> np.ndarray:
    """Sobel 梯度幅值 + 轻高斯。用于结构比对，不受亮度极性影响。"""
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.GaussianBlur(cv2.magnitude(gx, gy), (3, 3), 0)


class FootBiasCalibrator:
    """黄点高出脚底多少 —— 多帧中位数自标定（01 §6 里那个常数）。

    为什么必须标定：01 §6 写死 `- 45` 世界像素，但这版客户端实测 ≈109（接近角色身高，
    即黄点画在角色头顶而不是身体中心）。常数错了会把人生按到地面以下几十像素。

    为什么用中位数不用均值：单帧残差被整数网格量化，是 ±8 世界像素的均匀分布，
    中位数无偏且不怕个别「站错层」的离群样本。MAD 超过门槛就判样本不纯，不采纳。

    **只写内存，绝不写回 config.json。**
    """

    def __init__(self, cfg: dict = None):
        c = (cfg or {}).get("snap", {}) if isinstance(cfg, dict) else {}
        self.enabled = bool(c.get("auto_bias", True))
        self.min_samples = int(c.get("auto_min_samples", 24))
        self.max_spread = float(c.get("auto_max_spread_world", 13.0))
        self.max_dev = float(c.get("auto_max_dev_world", 48.0))
        self.samples: Deque[float] = deque(maxlen=240)   # 世界残差
        self.adopted: Optional[float] = None             # 已采纳的偏移（世界像素）
        self.rejects = 0

    def feed(self, residual_world: float, current: float, ratio: float = 0.0) -> Optional[float]:
        """喂一帧「平台面 - 黄点」（世界px）。返回新采纳的偏移，没变就 None。"""
        if not self.enabled or not np.isfinite(residual_world):
            return None
        if abs(residual_world - current) > self.max_dev:
            self.rejects += 1          # 站错层 / 空中 / 数据缺平台，不收
            return None
        self.samples.append(float(residual_world))
        if len(self.samples) < self.min_samples:
            return None
        med = statistics.median(self.samples)
        mad = statistics.median([abs(v - med) for v in self.samples])
        if mad > self.max_spread:
            return None
        if self.adopted is not None and abs(med - self.adopted) < 1.0:
            return None
        self.adopted = round(float(med), 1)
        return self.adopted

    def reseed(self, value: float) -> None:
        """整段偏移被外部纠正（兜底候选中了）：旧样本全部作废。

        为什么必须清：旧样本是在**错的基准**下收的（比如按 bias=8 探针却吸附到了
        50.8 那一层），留着会把中位数拉回错误值，而且 MAD 直接超门槛永久拒收。
        """
        self.samples.clear()
        self.adopted = round(float(value), 1)
        self.rejects = 0

    def report(self, ratio: float = 0.0) -> str:
        if not self.samples:
            return "样本 0"
        med = statistics.median(self.samples)
        mad = statistics.median([abs(v - med) for v in self.samples])
        s = "样本 %d  MAD %.1f 世界px | 中位数 %.1f 世界px" % (len(self.samples), mad, med)
        if ratio > 0:
            s += " (= %.2f 画布px)" % (med / ratio)
        return s + "  范围 %.0f~%.0f" % (min(self.samples), max(self.samples))


class WorldCoord:
    """把一帧 TrackerResult 解成世界坐标，并做完 01 那条完整流水线。"""

    _STABLE_WIN = 0.8    # 稳定性窗口（秒）
    _STABLE_TOL = 6.0    # 窗口内 x / y 各自允许的极差（世界像素）

    def __init__(self, md, cfg: dict = None):
        self.md = md
        c = (cfg or {}).get("worldcoord", {}) if isinstance(cfg, dict) else {}
        s = (cfg or {}).get("snap", {}) if isinstance(cfg, dict) else {}
        self.verify_min = float(c.get("verify_min", 0.45))  # canvas 可信度门槛

        self._verified: Optional[bool] = None
        self._verify_score = 1.0
        self._verify_t = 0.0
        self.log = None                    # 可选：引擎注入，只在偏移兜底时打一行
        # ---- 失配帧守卫 / 跳变诊断（2026-12-12 实机逼出来的）----
        # 101030404 实测 `[位置] 疑似掉层 P2→P11 y 1267→2095`，而这张图 world_h=1738、
        # center_y≈869 —— y=2095 要求 norm_y≈1.7，黄点已经跑到内框外 70%，是彻底的
        # 失配帧。它一路喂给 snap→platform_id→层过滤，表现为「掉层」+ 同层怪整批被
        # 切掉（`[锁]` 的 切0 与 切8 在相邻两拍互翻，空台秒切跟着误判）。
        self.bad_norm = 0                  # 累计丢弃的越界帧（run.log 只打限流摘要）
        self._bad_log = -99.0               # 上次打越界日志的时间戳
        self._jit = None                    # 上一帧 raw 世界坐标（跳变诊断用）
        self._jit_t = -99.0                 # 上次打跳变日志的时间戳

        # ---- 「最近 0.8 秒真的没动」判据（2026-12-10 第二轮重写）----
        # 只在明确站定时才允许改 bias。原因：bias 是常量（黄点相对脚底的偏移），
        # 但单帧上它与平台高度不可分离 —— stand_tol=40、候选窗口 160，好几个
        # 相邻平台都能「解释」同一个黄点位置。用单帧反推，必然在几个解之间来回跳。
        #
        # 第一版用的是「连续 3 帧 x/y 都不动」，实测**无效**：原地跳的间隙人是
        # 完全静止的（Δ=0.00），门限照样放行，然后一跳失配又改。26 秒自动跑跳里
        # 17 次改写全部落在这种「静止帧」上，bias 极差 130。
        #
        # 改成时间窗：最近 0.8 秒内 raw_x 与 raw_y 的**极差都 < 6px** 才算站着。
        # 跳跃时黄点上下摆 16/32/48，走动时 raw_x 每帧 2px（0.8s 走 56px），
        # 两种都过不了；真站着才过。代价是启动后要站 0.8 秒才自校正一次。
        self._trace: deque = deque(maxlen=120)   # (t, raw_x, raw_y)
        self._stable_ok = False

        # ---- 吸附与偏移 ----
        self.bias_world = float(s.get("dot_offset_world", 109.0))
        # stand_tol 40 → 22（2026-12-10）。遗迹之墓4 的阶梯短木板 P5(-4)/P6(-29)
        # 只差 25px，而黄点一格 16.09px —— 40 的容差比层距还大，取最近必然串层。
        # 22 是 (16.09, 25) 这个窗口里唯一能同时做到「挡得住一格抖动」和
        # 「分得开 25px 的邻居」的值，配合 snap 的 hold_pid 粘滞一起用。
        self.stand_tol = float(s.get("stand_tol_world", 22.0))
        # 同层粘滞：上一帧吸附到的平台 id。由 solve() 每帧回写，reset() 清掉。
        # 不放 PlatformGraph 上 —— 那张图按 mapid 缓存、跨图和跨 reset 都会残留，
        # 而且 solve() 的候选偏移兜底也调 snap()，状态挂图上会互相污染。
        self._hold_pid: Optional[int] = None
        # bias 在本图「确认」了没有。确认 = FootBiasCalibrator 攒够样本、MAD 达标、
        # 真正采纳过一次中位数（不是 reseed 那种外部猜的值）。
        # 确认前：允许大跨度修正（换图后 bias=0 / 图常量不对，得靠兜底救）；
        # 确认后：只收「一格以内」的精修样本，并且**禁止兜底再改 bias**
        # （见 solve() 里那条 else if）。2026-12-10 14:33:31 就是兜底把 53 改成 85。
        self._bias_ok = False
        self.bias_locked_tol = float(s.get("bias_locked_tol_world", 22.0))
        # 偏移的物理下限：offset = 黄点高出脚底的距离，角色身高 55 起，
        # 小于 30 的候选只可能是读数错了。射手训练场Ⅰ（实测 8）要单独配 0。
        # 它同时是「bias 已知」的判据：bias_world < dot_offset_min 就说明这张图的
        # bias 还没标定出来，此后的 snap 结果一概不可信（见 solve）。
        self.dot_offset_min = float(s.get("dot_offset_min_world", 30.0))
        self.max_offset = float(s.get("max_offset_world", 130.0))
        self._bias_logged = False
        # 连续失配计时（_bias_ok 之后给兜底开逃生门用）
        self._miss_t0: Optional[float] = None
        self.bias_rescue_sec = float(s.get("bias_rescue_sec", 1.5))
        self.ladder_prefer = float(s.get("ladder_prefer_world", 24.0))
        self.ladder_tol = float(s.get("ladder_tol_world", 24.0))
        # 绳判定的抑制期（墙钟，2026-12-10）。见 suppress_ladder()。
        self._sup_lad_until = 0.0
        self.calibrator = FootBiasCalibrator(cfg)
        self.graph: Optional[PlatformGraph] = PlatformGraph.of(md, cfg) if md is not None else None

        # ---- 运动学 ----
        mm_cfg = (cfg or {}).get("motion_model", {}) if isinstance(cfg, dict) else {}
        self.motion: Optional[HorizontalMotionModel] = None
        if mm_cfg.get("enabled", True):
            self.motion = HorizontalMotionModel(cfg)
            # quantum（观测量化步长）不在这里定 —— 它由**视口宽度**决定，
            # 每帧都不一样，见 solve()。以前拿 world_w/canvas_w，那个分母含
            # canvas 右侧黑边，算出来偏小 44%，观测每跨一格都被当成「跳变」。

    # ------------------------------------------------------------ 比例尺
    @property
    def ratio_x(self) -> float:
        md = self.md
        if md is None or md.canvas_w <= 0:
            return 0.0
        return md.world_w / md.canvas_w

    @property
    def ratio_y(self) -> float:
        md = self.md
        if md is None or md.canvas_h <= 0:
            return 0.0
        return md.world_h / md.canvas_h

    @property
    def bias_canvas(self) -> float:
        """只给显示用：偏移换算成画布像素。"""
        r = self.ratio_y
        return self.bias_world / r if r > 0 else 0.0

    # ------------------------------------------------------------ canvas 可信度
    def verify_canvas(self, inner_bgr: np.ndarray, canvas: np.ndarray = None) -> float:
        """校验 canvas 与视口是不是同一张图，返回结构相关分（约 0~1）。

        为什么必须校验：地图数据并非全部可信，旧 io_json 库就是残次品——射手村西部
        树林(104020000) 的 canvas 159x168 跟游戏视口 269x124 形状都不对（边缘分 0.21），
        换成新解包库后同一张图 canvas 270x124、边缘分 0.64。数据错了还走 direct 公式，
        会算出几十到几百像素偏差的世界坐标，并且照样报 confident=True ——
        这种「静默错误」比直接失败危险。

        用 Sobel 边缘而不是像素灰度：canvas 是灰度示意图、视口是彩色渲染，
        亮度与配色都不同。新库实测同一张图灰度 0.58 / 边缘 0.64，边缘对
        亮度和色偏不敏感，换图不会忽高忽低，所以一律用边缘。
        """
        md = self.md
        cv_img = canvas if canvas is not None else getattr(md, "canvas", None)
        if cv_img is None or inner_bgr is None or inner_bgr.size == 0:
            return 0.0
        g = cv_img if cv_img.ndim == 2 else cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        # canvas 顶部/底部常有纯黑 padding，留着会把缩放比例带偏
        nz = g > 10
        if nz.any():
            rs = np.where(nz.any(axis=1))[0]
            cs = np.where(nz.any(axis=0))[0]
            g = g[rs.min():rs.max() + 1, cs.min():cs.max() + 1]
        if g.shape[0] < 8 or g.shape[1] < 8:
            return 0.0
        hv = inner_bgr if inner_bgr.ndim == 2 else cv2.cvtColor(inner_bgr, cv2.COLOR_BGR2GRAY)
        h, w = hv.shape[:2]
        if h < 8 or w < 8:
            return 0.0
        try:
            sg = _sobel(g)
            sv = _sobel(hv).astype(np.float32)
            if g.shape[0] >= h and g.shape[1] >= w:
                # 新库 1:1：canvas 可能比视口大（卷轴），直接在原尺寸上滑窗取最好位置。
                # 实测三叉路 1:1 滑窗 0.69，缩放整图只有 0.008。
                r = cv2.matchTemplate(sg.astype(np.float32), sv, cv2.TM_CCOEFF_NORMED)
                return float(np.nan_to_num(r.max(), nan=0.0))
            a = cv2.resize(sg, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
            r = cv2.matchTemplate(a, sv, cv2.TM_CCOEFF_NORMED)
            return float(np.nan_to_num(r[0, 0], nan=0.0))
        except cv2.error:
            return 0.0

    def _canvas_verified(self, res, frame: Optional[np.ndarray]) -> float:
        """懒校验并缓存分数。没有帧可校验时返回 1.0（不误判成不可信）。

        **成功一次永久缓存，失败每 `_VERIFY_RETRY_SEC` 重试一次。**
        原先不管成功失败都永久缓存，于是首帧一旦低于门槛（那一帧可能小地图被
        对话框挡住、或抓屏刚切过图），confident 就永久为 False，`cache["pos"]`
        永远是 None —— 日志里每秒 5 次「[走位] 全程没读到坐标」就是这么来的。
        画面本身没问题（同一画面新建实例测到 0.56），坏的是这个一次性的缓存。
        """
        if self._verified is True:
            return self._verify_score
        now = time.monotonic()
        if self._verified is False and (now - self._verify_t) < _VERIFY_RETRY_SEC:
            return self._verify_score
        if frame is None or res.inner_box is None:
            return 1.0
        bx, by, bw, bh = res.inner_box
        H, W = frame.shape[:2]
        img = frame[max(0, by):min(H, by + bh), max(0, bx):min(W, bx + bw)]
        self._verify_score = self.verify_canvas(img)
        self._verified = self._verify_score >= self.verify_min
        self._verify_t = now
        return self._verify_score

    def reset(self) -> None:
        """换图必须调：清可信度缓存与运动模型。

        自标定的样本**保留**：同一张图内错过的样本仍然有效。但注意偏移量
        **不是世界常量**（同客户端实测 8 / 50.8 / 109），换图后若吸附不上，
        由 solve() 的候选兜底重算并 reseed，不需要在这里清。
        """
        self._verified = None
        self._verify_score = 1.0
        self._verify_t = 0.0
        # 切图/重置时一并清掉稳定性轨迹，否则刚换图那 0.8 秒窗口里混着旧图的
        # raw，会把「换图造成的跳变」当成「人在动」，白等一个窗口。
        self._trace.clear()
        self._stable_ok = False
        # 粘滞的 last_pid 属于「这张图的这个位置」，换图后必须清：
        # 新图的 P5 可能是完全另一块地形，留着旧 id 会把人锁在天知道哪一层。
        self._hold_pid = None
        # 「bias 已确认」属于这张图。非重建式的切图（旧图重进、临时丢图）
        # 走的是 reset()，不清就会带着上一张图的结论把兜底永久关死。
        self._bias_ok = False
        self._miss_t0 = None
        # 换图后 raw 是另一套坐标系，旧的上一帧留着必然报一次假跳变
        self._jit = None
        self._jit_t = -99.0
        if self.motion is not None:
            self.motion.reset()

    # ------------------------------------------------------------ 主入口
    def suppress_ladder(self, sec: float = 1.8) -> None:
        """接下来 sec 秒内**不许判绳**（2026-12-10，文档外补丁）。

        为什么需要：绳吸附的 y 区间判据是**脚底口径**，而起手 bias 还是 0 时
        脚底被少算一整个 bias，人会凭空「沉」进绳区间里，于是永远判成爬绳。
        15:45 那轮实测（遗迹之墓4，bias 未标定）：
            绳 L8 x=784 y=-13~199；人已站上 P1（面 225），黄点 raw_y=174
            snap 收到的 y = 174+0 = 174
            残差 |174-225| = 51 > ladder_prefer 24      → 该判「不在平台上」
            y < y2-ladder_tol → 174 < 175               → **刚好落进绳身中段**
            ⇒ 判 ladder，且 unknown_bias 的「绳例外」还放行了它
        死锁：判绳 ⇒ 平台吸附永不成立 ⇒ 站立样本永不喂标定 ⇒ bias 永远 0
        ⇒ 永远判绳。按 Down 人已经在地面，当然不动，日志刷「174→174 没下滑」。

        解法不靠几何阈值（174 与 175 只差 1px，调阈值就是把问题挪给下一张图），
        靠**物理证据**：按 Down 人一动不动 ⇒ 已经踩实了，不是悬在绳上。
        实战里由 combat._t_hold 调 `slide_down_rope` 拿返回值判定，返回 False 就来
        这里关掉绳判定一小段，让平台吸附 + bias 反推兜底（0→51）重新跑起来。

        实现上不改 platformgraph：`snap(climbing=False)` 本来就是「只走平台吸附」，
        直接把传给 snap 的 climbing 置 False 即可，零侵入。
        """
        self._sup_lad_until = max(self._sup_lad_until,
                                  time.time() + float(sec))

    def solve(self, res, frame: Optional[np.ndarray] = None,
              now: Optional[float] = None, climbing: Optional[bool] = None) -> Optional[WorldPos]:
        """res 是 TrackerResult。frame 只用于 canvas 可信度校验。

        流水线：norm → world → 运动学 → 吸附。
        now 不传就用 res.timestamp（运动模型必须有时间轴，否则推不动）。
        """
        raw = self._raw_world(res, frame)
        if raw is None:
            return None
        raw_x, raw_y, source, confident, off, score = raw
        t = float(now if now is not None else getattr(res, "timestamp", 0.0) or 0.0)
        md_w = float(getattr(self.md, "world_w", 0.0) or 0.0)

        # ---- 「最近 0.8 秒真的没动」判据 ----
        # 维护一个按时间裁的轨迹，只有窗口内 x 与 y 的极差都 < 6px 才算站着。
        # 为什么不是逐帧比较：原地跳的间隙人是完全静止的（Δ=0.00），逐帧判据
        # 会放行，下一跳失配又改 bias —— 实测 26 秒自动跑跳里 17 次改写全中。
        self._trace.append((t, raw_x, raw_y))
        while len(self._trace) > 1 and t - self._trace[0][0] > self._STABLE_WIN:
            self._trace.popleft()
        self._stable_ok = False
        if len(self._trace) >= 8 and (t - self._trace[0][0]) >= self._STABLE_WIN * 0.9:
            xs = [p[1] for p in self._trace]
            ys = [p[2] for p in self._trace]
            self._stable_ok = (max(xs) - min(xs) < self._STABLE_TOL
                               and max(ys) - min(ys) < self._STABLE_TOL)

        # ---- 5. 运动学（只做水平；Y 交给吸附，绝不平滑）----
        # 01 §7.1 的顺序是「先按推力积分推进，再有观测时软校准」。只做 correct
        # 等于把模型降级成 0.3 系数的滞后平滑：人走一格（16px）读数只挪 4.8px，
        # 走位永远判「还没到」，实机表现为走过头再来回摆。
        x = raw_x
        if self.motion is not None:
            # quantum = 黄点动一个视口像素对应的世界像素，也就是观测的量化步长。
            # 必须用**视口宽**算：这张图 2317 世界px 摊在 144 视口像素上 → 16.09。
            # 用 world_w/canvas_w=9.05（canvas 宽 256 含右侧黑边）会偏小 44%，
            # 观测每跨一格都超过门槛 → correct() 判「跳变」→ x 硬跳 + 速度清零，
            # 实机表现就是每走 16px 顿一下、读数往回退 4~6px。
            box = getattr(res, "inner_box", None)
            if box and box[2] > 0 and md_w > 0:
                self.motion.quantum = md_w / float(box[2])
            self.motion.predict(t)
            x = self.motion.correct(raw_x, t)

        # ---- 5.5 绳判定抑制期（2026-12-10）----
        # 只有「外部没指定 climbing」时才让抑制生效：调用方明确说 True/False
        # （比如 combat 正在爬绳）就尊重它，别越权改别人的判断。
        if climbing is None and time.time() < self._sup_lad_until:
            climbing = False

        # ---- 6. 拓扑吸附 ----
        # 数据不可信时不许吸附：错的 foothold 比不吸附更坑，会把人生按到别层去。
        snap_mode, snap_dy, pid, y = "none", 0.0, None, raw_y
        if self.graph is not None and confident:
            bias = self.bias_world
            # 起手 bias 必须留一行：14:42 那轮整段日志里从来没出现过这个数，
            # 靠反推平台几何（P4 面 68 / P2 面 25.6）才定位到「起手是 0」。
            if not self._bias_logged and self.log is not None:
                self._bias_logged = True
                self.log("[吸附] 起始 bias=%.1f（%s，物理下限 %.0f）"
                         % (bias,
                            "已给定" if bias >= self.dot_offset_min else "未知→等兜底反推",
                            self.dot_offset_min))
            sr = self.graph.snap(x, raw_y + bias, bias=bias,
                                 climbing=climbing,
                                 y_tol=self.stand_tol,
                                 ladder_tol=self.ladder_tol,
                                 ladder_prefer=self.ladder_prefer,
                                 hold_pid=self._hold_pid)
            # ---- 偏移失配兜底（文档外补丁，2026-12-02；2026-12-10 重写）----
            # `dot_offset_world` 是按单张图标出来的常数。同一客户端实测差得很远：
            # 射手训练场Ⅰ **8** / 遗迹之墓4 **50.8** / 三叉路 **109** —— 它不是世界常量，
            # 按一张图标的数换图必翻车（差 42.8 刚好越过 stand_tol=40）。
            # 一旦偏出去就是死锁：吸附失败 → 标定收不到样本 → bias 永远改不回来，
            # 实机表现是日志刷「[定点] 解不出当前平台」，层判定关闭、永远不换层。
            # 兜底：按「人站在这个平台上」反推候选（平台面 - 黄点 = 候选偏移）。
            # 只取 x 覆盖当前站位、且离 raw_y 不超过 160 的平台。
            #
            # 候选**只**来自「平台面 - 黄点」，没有 0 这个候选。
            # 旧写法 `cands = [(0.0, "按0")]` 让 0 永远能吸附、把 bias 直接拉成 0：
            # 实测 t=143.08 出现 50.90→0.00→51.20 的三点振荡。而且 offset 是黄点
            # 高出脚底的距离、角色身高 55 起，物理上不可能小于 dot_offset_min。
            #
            # 什么时候允许走这里（三个入口，见下面的 or 链）：
            #  1) bias 还没标定（bias_world < dot_offset_min，起手 0）：普通 snap 会
            #     把 P4(raw_y=15) 吸到 P2(面 25.6)，|0+15-25.6|=10.6 < stand_tol 28，
            #     **吸附成功**，兜底根本没机会跑，人一直被判成层=P2。所以这种时候
            #     先把 snap 结果整体作废（sr=None），强制走兜底从平台反推真 bias。
            #  2) 普通 snap 失败、_bias_ok 还没锁 —— 正常自校正路径。
            #  3) 普通 snap 失败、_bias_ok 已锁，但**站稳且连续失配**超过
            #     bias_rescue_sec —— 逃生门。14:42 那轮 bias 被锁死在 9（错的，
            #     它来自 P2 那个假吸附），人掉到 P1 差 42，兜底一次都不跑，
            #     20 次「解不出当前平台」。瞬时读偏 2 格只持续一两帧，过不了这道门。
            unknown_bias = bias < self.dot_offset_min - 1e-6
            if unknown_bias and not (sr is not None and sr.mode == "ladder"):
                # bias 不可信时宁可不判层，也不要把人按到错层上（错的层会带着
                # A* 从错起点规划、往假平台的边界走、一脚踩空掉下去）。
                # 绳吸附例外：它给的是「x 锁绳轴 + 人在绳上」，这两个判断不依赖
                # bias（y 会差一个 bias，但那是原来就有的问题，不比整个丢掉更差）。
                sr = None
            # 连续失配计时：只统计「站稳 + 没吸上」，走动/跳跃/吸附成功都清零。
            if self._stable_ok and (sr is None or not sr.snapped):
                if self._miss_t0 is None:
                    self._miss_t0 = t
            else:
                self._miss_t0 = None
            miss_long = (self._miss_t0 is not None
                         and (t - self._miss_t0) >= self.bias_rescue_sec)
            if (climbing is not True and self._stable_ok
                    and (sr is None or not sr.snapped)
                    and (unknown_bias or not self._bias_ok or miss_long)):
                cands = []
                for p in self.graph.platforms:
                    if abs(p.y - raw_y) > 160 or not p.covers(x, 16):
                        continue
                    cand = round(p.y - raw_y, 1)
                    # 黄点画在角色身上，偏移有物理上限（≈角色身高）。
                    # 超出这个范围只可能是「人在空中/正在坠落」时脚底根本不贴
                    # 平台面，这种候选不能采纳 —— 否则会把人按到随便哪一层去。
                    if not (self.dot_offset_min <= cand <= self.max_offset):
                        continue
                    cands.append((cand, "平台%d" % p.id, abs(p.y - raw_y)))
                # 主键：离当前 bias 的距离（保守优先）；次键：平台离黄点的高度差
                cands.sort(key=lambda kv: (abs(kv[0] - bias), kv[2]))
                for cand, how, _d in cands:
                    if abs(cand - bias) < 1.0:
                        continue        # 跟当前估计一样就不重复试
                    alt = self.graph.snap(x, raw_y + cand, bias=cand,
                                          climbing=climbing,
                                          y_tol=self.stand_tol,
                                          ladder_tol=self.ladder_tol,
                                          ladder_prefer=self.ladder_prefer,
                                          # 探测候选偏移时禁用粘滞：锁是拿旧 bias
                                          # 建起来的，用它去试新候选会让兜底永远试不出来
                                          # （旧的锁总能吸附成功，候选全被跳过）。
                                          hold_pid=None)
                    if not alt.snapped:
                        continue
                    if self.log is not None:
                        # 带现场：raw_y 和排序后的前三个候选。2026-12-10 那次
                        # 「53→85」日志只有结论没有依据，靠反推平台几何才定位到
                        # 「黄点读偏 2 格 = 32px」，下次直接看数。
                        self.log("[吸附] 偏移 %.0f→%.0f（%s）raw_y=%+.0f 候选=%s"
                                 % (bias, cand, how, raw_y,
                                    ",".join("%.0f@%s" % (c, h) for c, h, _ in cands[:3])))
                    self.bias_world = cand
                    self.calibrator.reseed(cand)   # 旧样本是错基准收的，作废
                    sr = alt
                    break
            if sr is not None and sr.snapped:
                snap_mode, snap_dy, pid, y = sr.mode, sr.dy, sr.platform_id, sr.y
                # 回写粘滞锚点：平台给 id，绳上给 None（爬绳时人不该被锁在某块板上，
                # 否则刚翻越落地那几帧会被锁回绳下方的平台，判「没上去」）。
                self._hold_pid = sr.platform_id if sr.mode == "platform" else None
                if sr.mode == "ladder":
                    # 爬绳时横向物理上不可能移动，X 直接锁到绳轴，并把运动模型一起
                    # 重置 —— 不重置的话下一帧模型还按旧速度往外推，人会在绳上左右飘。
                    x = sr.x
                    if self.motion is not None:
                        self.motion.reset(sr.x)
            # 站立样本喂标定：只有「平台吸附成立 + 0.8 秒内真的没动」才是有效观测。
            # 用逐帧判据的话，走一格停一瞬、跳跃落地那一瞬都会被当成站立样本：
            # 实测 45 秒基线里 13 次 bias 平滑全部来自这种瞬间。
            if (sr is not None and sr.mode == "platform" and sr.surface is not None
                    and self._stable_ok):
                res = sr.surface - raw_y
                # 样本先过物理下限：offset 小于 dot_offset_min 只可能是读数错了
                # （14:42 那轮就是这样被锁进 9 的）。再确认之后只收「一格以内」
                # 的精修样本：22 落在 (16.09, 25) 窗口里 —— 16.09 是黄点一格的
                # 量化步长，门限写 16 会把正常的一格样本（16.09 > 16）误拒；
                # 25 是遗迹之墓4 阶梯木板的最小层距，吸错一层的残差必须拦在门外。
                # calibrator 自己的 max_dev 是 48，比 32（污染值）还宽，光靠它挡不住。
                if not (self.dot_offset_min <= res <= self.max_offset):
                    pass
                elif self._bias_ok and abs(res - self.bias_world) > self.bias_locked_tol:
                    pass
                else:
                    newb = self.calibrator.feed(res, self.bias_world, self.ratio_y)
                    if newb is not None:
                        self.bias_world = newb
                        # 只有「标定器真正采纳了中位数」才算确认。
                        # reseed() 那种外部猜的值不算 —— 进图第一脚要是站在
                        # 平台边缘猜错了，还得留出自救的路，不能一猜就锁死。
                        self._bias_ok = True

        return WorldPos(x=x, y=y, source=source, confident=confident, offset=off,
                        canvas_score=score, raw_x=raw_x, raw_y=raw_y,
                        snap=snap_mode, snap_dy=snap_dy, platform_id=pid,
                        bias_canvas=self.bias_canvas,
                        bias_world=self.bias_world)

    # ------------------------------------------------------------ 解 raw
    def _raw_world(self, res, frame: Optional[np.ndarray]):
        """算未吸附的世界坐标。返回 (x, y, source, confident, offset, score) 或 None。

        小地图是**整张地图等比缩放进面板**，不是 1:1 局部滚动。实测 104040000：
        视口 144x118、图内容 156x128，两个方向的缩放比 0.923 / 0.922 完全一致；
        三个不同时刻的截图做 1:1 滑窗，匹配位置全落在 (0,10)，纹丝不动 —— 整图都在
        面板里，不存在「滚到哪」的问题。

        所以 norm_pos 就是**整张地图**的归一化位置，直接线性换算即可，不需要
        offset 逆解、不需要几何兜底，也不依赖 canvas 的分辨率。
        （早期按 pixel_1to1 当成卷轴处理，分母取 canvas 全宽 256 而不是内容宽，
         算出来的 x 被压到真实值的 55%，这正是「人物坐标和地图对不上」的根因。）
        """
        if res is None or not res.is_detected or res.norm_pos is None:
            return None
        md = self.md
        if md is None or md.world_w <= 0 or md.world_h <= 0:
            return None

        nx, ny = res.norm_pos
        # ---- 越界守卫（2026-12-12）----
        # 只在 **norm** 上拦，拦掉就整帧作废，**不做 clamp**：
        # clamp 会把失配帧伪装成「贴边站立」——坐标看着合法、其实错了一整屏，
        # 比丢一帧更坏（上一版就是因为没有这条守卫，y=2095 被当真事记进了掉层日志）。
        # 容差 2%：贴边站立时 norm 会擦到 0/1，留一点余量免得把正常帧也拒了。
        if not (-0.02 <= nx <= 1.02 and -0.02 <= ny <= 1.02):
            self.bad_norm += 1
            t_bad = float(getattr(res, "timestamp", 0.0) or 0.0)
            if self.log is not None and t_bad - self._bad_log >= 2.0:
                self._bad_log = t_bad
                self.log("[坐标] 越界帧丢弃 norm=(%.2f,%.2f) box=%s dot=%s（累计 %d）"
                         % (nx, ny, res.inner_box, res.subpixel_pos, self.bad_norm))
            return None
        nx = 0.0 if nx < 0.0 else (1.0 if nx > 1.0 else nx)
        ny = 0.0 if ny < 0.0 else (1.0 if ny > 1.0 else ny)
        # 数据不可信时不许吸附：错的 foothold 比不吸附更坑。canvas 校验保留，
        # 它在这里的职责只是「这张 canvas 和当前画面是不是同一张图」。
        sc = self._canvas_verified(res, frame)
        wx = nx * md.world_w - md.center_x
        wy = ny * md.world_h - md.center_y
        self._note_jitter(wx, wy, res)
        return (wx, wy, "direct", sc >= self.verify_min, None, sc)

    def _note_jitter(self, wx: float, wy: float, res) -> None:
        """raw 坐标跳变诊断（2026-12-12，只读）。

        为什么要有：同一轮里 `[动作]` 原地起跳横移恒为 **-31px**（= 2 × 16.09 一格），
        而 `[锁]` 的 dy 在相邻两拍从 24 跳到 122 —— 三处症状同源，但光看结果分不清
        是 **内框（inner_box）漂了 2px** 还是 **黄点质心被黄地形线拽了 2px**。
        这两个修法完全不同，所以先把两个候选连同 norm 一起打出来。

        24px ≈ 1.5 格：人走路最快 70px/s、15Hz 下一帧 4.7px，追不上这个门限；
        跳跃/掉落/失配才会撞上，正是要抓的场景。1s 限流，正常挂机不吵。
        """
        dot = getattr(res, "subpixel_pos", None)
        prev = self._jit
        self._jit = (wx, wy, dot)
        if prev is None or self.log is None:
            return
        dx, dy = wx - prev[0], wy - prev[1]
        if abs(dx) < 24.0 and abs(dy) < 24.0:
            return
        t = float(getattr(res, "timestamp", 0.0) or 0.0)
        if t - self._jit_t < 1.0:
            return
        self._jit_t = t
        # 上一帧黄点质心与它的增量（2026-12-13）。只打当前 dot 时，两次跳变
        # 隔了几十秒就分不清「质心持续漂移」和「一帧跳完又回来」；补上 prev_dot
        # 与 Δdot 后，同一行就能看出世界坐标那 32px 是 1px 质心跳出来的还是 2px。
        pdot = prev[2] if len(prev) > 2 else None
        ddot = "-"
        try:
            if dot is not None and pdot is not None:
                ddot = "(%.2f,%.2f)" % (float(dot[0]) - float(pdot[0]),
                                        float(dot[1]) - float(pdot[1]))
        except Exception:
            ddot = "-"
        self.log("[坐标] 跳变 Δ(%.0f,%.0f) → (%.0f,%.0f) box=%s dot=%s prev_dot=%s"
                 " Δdot=%s norm=(%.3f,%.3f)"
                 % (dx, dy, wx, wy, res.inner_box, dot, pdot, ddot,
                    float(res.norm_pos[0]), float(res.norm_pos[1])))
