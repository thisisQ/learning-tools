"""测谎 S2 第二关 —— 背景椭圆公转剥离 + 石盘坐标判真。

实测结论（2026-12-03，logs/lie_grab_r3，33fps 相邻帧 707 帧）
------------------------------------------------------------
背景（石盘底板）在屏幕上做**刚性椭圆公转**：

    全段瞬时速度拟合  dt=0.03s (33fps)  ω=1.00 rad/s  残差 rms 1.44 px/帧
    x: 速度振幅 141.2 px/s -> 位移振幅 141px   相位 130.4°
    y: 速度振幅  93.4 px/s -> 位移振幅  93px   相位 -143.4°
    两轴相位差 ≈ 90°  -> 椭圆，不是直线摆动
    30 个 48x48 块的位移场 std 0.5~1.3px、峰值相关 0.95 -> 刚性平移，不是形变

对照 spec `physics_defaults`：ω=1.0 ✓、bg_ay_uv=0.20 -> 100px（实测 93）✓、
bg_ax_uv=0.30 -> 225px（实测 141 偏小：相参只测得到刚性分量）。

判真就靠这个
------------
诱饵是**钉在底板上的刚体方阵**：屏幕位置 = 石盘坐标 + offset(t)，减掉 offset 就原地冻结。
真身**脱离底板独立巡航**（速度 125~220px/s，见 spec `target_speed_log_range`），
减掉 offset 后照样在跑。

    q = screen − offset(t)
    诱饵 |Δq/Δt| ≈ 0      真身 |Δq/Δt| ≈ 125~220 px/s

这是坐标域的判据，跟外观无关 —— 也因为真身是纯折射体（表面看不见），
坐标域几乎是唯一稳的判据。`core/lie.py` 的周期相减是**像素域**的另一路，两者互补。

检测只做初始化，跟踪靠 NCC 重捕（2026-12-04 改）
----------------------------------------------
实测 r3 708 帧：YOLO 每帧确有 4.75 个框、框宽 123px（人工标 133），但
**一次运行建出 591 条轨迹**（应 ≈6），相邻帧 34% 的框在 55px 内找不到对应，
把 conf 从 0.05 提到 0.55 这个比例纹丝不动（30~36%）——说明模型每帧在
"石盘上挑 5 个像凸起的地方"，挑的不是同一批。这是域差，不是阈值问题。

所以旧方案「匈牙利跟踪 + 刚体相对位移方差 ≤5px 判群」被证伪：
框心直线拟合残差实测 10.4px，而真身每帧只走 4px，信噪比 0.4，
任何位置差分判据都不可能在 5px 容差下成立。

改法（教程里的 a 方案）：
  1. 用 `ShiftTracker`（相位相关）逐帧测整幅平移，把画面**扳回石盘坐标系**；
  2. 已有轨迹在预测位置 ±SEARCH_R 内做 `TM_CCOEFF_NORMED` 局部重捕 —— 位移来自像素，
     不来自检测器；诱饵在稳定帧里完全静止，真身以 4px/帧 平滑推进；
  3. YOLO 框只用来**开新轨迹**和**救回 NCC 丢失的轨迹**，且距任何轨迹中心
     <INIT_SEP 的框一律忽略 —— 这是把 591 条轨迹压回 6 条的关键。

一条踩过的坑（别再犯）
----------------------
判"背景是不是刚性平移"**必须用相邻帧**（33fps 下位移 5px）。
用 0.6s 间隔的抓帧去测，位移可达 150px ≈ 一个纹理周期（150x100），
块匹配会落到邻近周期峰上，得到「std 22px、均值 0」的假象，
进而误判"没有公转"。详见 `data/fixtures/_WRONG_lie_no_parallax_20261203.txt`。

用法
----
    em = EllipseMotion()
    st = ShiftTracker()
    for t, frame in stream:
        (dx, dy), ok = st.update(frame)
        if ok:
            em.add(t, dx, dy)
        if em.ready:
            q = em.to_disc(box, t)      # 石盘坐标
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

# ---------------------------------------------------------------- spec / 实测
OMEGA = 1.0            # rad/s（spec bg_omega_rad_s，实测 1.00）
AX_SPEC = 225.0        # spec bg_ax_uv 0.30 x 750
AY_SPEC = 100.0        # spec bg_ay_uv 0.20 x 500（实测 93）
AX_MEAS = 141.0        # 实测刚性分量
AY_MEAS = 93.0
V_MAX = 220.0          # px/s 目标跑速上界（spec target_speed_log_range）
V_MIN = 125.0
TARGET_R = 65.0

# 判真门限：石盘坐标下的残余速度
DECOY_SPEED = 30.0     # < 这个值当诱饵（原地冻结）
TRUE_SPEED = 80.0      # > 这个值当候选真身（留出 125 的下界余量）

# 相位相关
PC_MIN_RESP = 0.35     # 低于这个响应认为背景被遮挡，这一帧不给拟合用
GREEN_G_MIN = 150      # 绿准心判定（掩掉，否则它拉着相参跑偏）


# ---------------------------------------------------------------- 位移测量
def crosshair_mask(frame: np.ndarray, pad: int = 26) -> Optional[np.ndarray]:
    """绿准心的外接框 (x,y,w,h)；没找到返回 None。"""
    b, g, r = cv2.split(frame)
    m = ((g.astype(np.int16) - np.maximum(r, b).astype(np.int16)) > 40) & (g > GREEN_G_MIN)
    m = m.astype(np.uint8)
    if m.sum() < 30:
        return None
    ys, xs = np.nonzero(m)
    return (int(xs.min()) - pad, int(ys.min()) - pad,
            int(xs.max() - xs.min()) + 2 * pad, int(ys.max() - ys.min()) + 2 * pad)


class ShiftTracker:
    """相邻帧整幅平移量（px）。相位相关，绿准心区域抹平。"""

    def __init__(self, use_window: bool = True):
        self.prev: Optional[np.ndarray] = None
        self.use_window = use_window

    def reset(self):
        self.prev = None

    def update(self, frame: np.ndarray) -> Tuple[Tuple[float, float], float, bool]:
        """-> ((dx,dy), resp, 是否可信)。frame 为 BGR 或灰度。"""
        g = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        g = g.astype(np.float32)
        if frame.ndim == 3:
            hm = crosshair_mask(frame)
            if hm:
                x, y, w, h = hm
                x0, y0 = max(0, x), max(0, y)
                x1, y1 = min(g.shape[1], x + w), min(g.shape[0], y + h)
                if x1 > x0 and y1 > y0:
                    g[y0:y1, x0:x1] = float(g.mean())
        win = cv2.createHanningWindow(g.shape[::-1], cv2.CV_32F) if self.use_window else None
        if self.prev is None or self.prev.shape != g.shape:
            self.prev = g
            return (0.0, 0.0), 1.0, False
        (dx, dy), resp = cv2.phaseCorrelate(self.prev, g, win)
        self.prev = g
        return (float(dx), float(dy)), float(resp), resp >= PC_MIN_RESP


# ---------------------------------------------------------------- 椭圆模型
@dataclass
class EllipseParams:
    omega: float
    ax: float
    ay: float
    phi: float
    rms: float

    def offset(self, t: float) -> Tuple[float, float]:
        p = self.omega * t + self.phi
        return (self.ax * math.cos(p), self.ay * math.sin(p))


class EllipseMotion:
    """在线拟合 offset(t) = (A·cos(ωt+φ), B·sin(ωt+φ))。

    输入是**每帧速度**（相邻帧位移 / dt），不是累积位移 ——
    累积会漂（每帧 0.5px 误差 x 700 帧 = 350px），
    速度拟合没有这个病，实测残差 1.44px/帧。
    """

    MIN_SAMPLES = 24        # 至少这么多帧才认为可靠（0.8s @30fps，覆盖 1/8 周期）
    MAX_SAMPLES = 900

    def __init__(self, omega: float = OMEGA, dt_hint: float = 0.03):
        self.omega = float(omega)
        self.dt = float(dt_hint)
        self.t: List[float] = []
        self.vx: List[float] = []
        self.vy: List[float] = []
        self.p: Optional[EllipseParams] = None

    # --- 采集 ---
    def add(self, t: float, dx: float, dy: float, dt: Optional[float] = None):
        d = dt or self.dt
        if d <= 1e-6:
            return
        self.t.append(float(t))
        self.vx.append(float(dx) / d)
        self.vy.append(float(dy) / d)
        if len(self.t) > self.MAX_SAMPLES:
            self.t.pop(0)
            self.vx.pop(0)
            self.vy.pop(0)

    @property
    def ready(self) -> bool:
        return self.p is not None and len(self.t) >= self.MIN_SAMPLES

    # --- 拟合 ---
    def fit(self) -> Optional[EllipseParams]:
        """联合拟合：vx = −Aω·sin(ωt+φ)，vy = Bω·cos(ωt+φ)，两轴共用 φ、ω。

        早期是先把两轴各自拟合成 `p·sin+q·cos`，再从系数反解 φ ——
        两轴解出的 φ 会打架（实测差 33.8°，该是 90°），因为 y 轴振幅小、信噪比低，
        它把 φ 拽跑了。改成 φ、ω 网格共享、振幅闭式求解，两轴互相约束。
        """
        n = len(self.t)
        if n < 8:
            return None
        t = np.asarray(self.t)
        vx = np.asarray(self.vx)
        vy = np.asarray(self.vy)
        vxm, vym = vx.mean(), vy.mean()
        vxc, vyc = vx - vxm, vy - vym

        best = None
        for om in np.arange(self.omega * 0.93, self.omega * 1.08, 0.004):
            for k in range(180):
                phi = k * math.pi / 90.0
                p = om * t + phi
                sx = -np.sin(p)
                cy = np.cos(p)
                sxc = sx - sx.mean()
                cyc = cy - cy.mean()
                denx = float((sxc * sxc).sum())
                deny = float((cyc * cyc).sum())
                if denx < 1e-9 or deny < 1e-9:
                    continue
                axv = float((sxc * vxc).sum()) / denx      # = Aω
                ayv = float((cyc * vyc).sum()) / deny      # = Bω
                rx = vxc - axv * sxc
                ry = vyc - ayv * cyc
                rms = math.sqrt((float((rx * rx).sum()) + float((ry * ry).sum())) / (2 * n))
                if best is None or rms < best[0]:
                    best = (rms, om, abs(axv) / om, abs(ayv) / om,
                            phi + (math.pi if axv < 0 else 0.0))
                    if axv < 0:
                        pass
        if best is None:
            return None
        rms, om, ax, ay, phi = best
        self.p = EllipseParams(om, ax, ay, phi % (2 * math.pi), rms)
        return self.p

    # --- 使用 ---
    def offset(self, t: float) -> Tuple[float, float]:
        if self.p is None:
            return (0.0, 0.0)
        return self.p.offset(t)

    def to_disc(self, box: Sequence[float], t: float):
        """(cx,cy,w,h) 屏幕 -> 石盘坐标。"""
        dx, dy = self.offset(t)
        return (box[0] - dx, box[1] - dy, box[2], box[3])

    def __str__(self) -> str:
        if self.p is None:
            return "EllipseMotion(未拟合, %d 帧)" % len(self.t)
        return ("EllipseMotion(ω=%.2f A=%.1f B=%.1f φ=%.2f rad "
                "rms=%.2f px/帧, %d 帧)"
                % (self.p.omega, self.p.ax, self.p.ay, self.p.phi,
                   self.p.rms, len(self.t)))


# ---------------------------------------------------------------- 轨迹
@dataclass
class Cand:
    """一个候选框（屏幕坐标）。"""
    cx: float
    cy: float
    w: float
    h: float
    conf: float
    t: float = 0.0

    @property
    def r(self) -> float:
        return 0.5 * max(self.w, self.h)


REACH_K = 1.6
REACH_PAD = 12.0
DIST_W = 1.0
TURN_W = 0.6
CONF_W = 1.0
DISC_W = 2.0           # 剥离后残余运动这一项的权重（判真主力）


def reach(dt: float, v_max: float = V_MAX) -> float:
    """两帧之间目标最远能跑多远（px）。

    注意：教程给的是 `Reach = 1.5R + v_max·Δt`，1.5R = 97px 在 30fps 下
    等于 3200px/s 的容差，DP 会把不相干的框串起来（实测出过 2543px/s 的假链）。
    这里拆成 `v_max·Δt·1.6 + 12px 抖动容差`，量级才和真实位移对得上。
    """
    return v_max * dt * REACH_K + REACH_PAD


def associate(per_frame: Sequence[Sequence[Cand]],
              dts: Optional[Sequence[float]] = None,
              v_max: float = V_MAX,
              min_len: int = 3,
              top_k: int = 5) -> List[List[Cand]]:
    """逐帧动态规划串联候选（波束 K=top_k 的确定性版本）。

    per_frame 按时间顺序；dts 为相邻帧秒数，None 则用 Cand.t 之差。
    """
    if not per_frame:
        return []
    if dts is None:
        dts = []
        for i in range(1, len(per_frame)):
            a = per_frame[i - 1][0].t if per_frame[i - 1] else 0.0
            b = per_frame[i][0].t if per_frame[i] else 0.0
            dts.append(max(b - a, 1e-3))
    dts = list(dts) + [0.0] * max(0, len(per_frame) - 1 - len(dts))

    score: List[List[float]] = [[CONF_W * c.conf for c in per_frame[0]]]
    prev: List[List[Optional[int]]] = [[None] * len(per_frame[0])]

    for i in range(1, len(per_frame)):
        cur = per_frame[i]
        dt = dts[i - 1]
        lim = reach(dt, v_max)
        sc, pv = [], []
        for c in cur:
            best_s, best_j = -1e9, None
            for j, p in enumerate(per_frame[i - 1]):
                d = math.hypot(c.cx - p.cx, c.cy - p.cy)
                if d > lim:
                    continue
                penalty = DIST_W * (d / max(lim, 1e-6))
                if i >= 2 and prev[i - 1][j] is not None:
                    gp = per_frame[i - 2][prev[i - 1][j]]
                    v1 = (p.cx - gp.cx, p.cy - gp.cy)
                    v2 = (c.cx - p.cx, c.cy - p.cy)
                    n1, n2 = math.hypot(*v1), math.hypot(*v2)
                    if n1 > 1e-6 and n2 > 1e-6:
                        cs = (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)
                        penalty += TURN_W * max(0.0, (1.0 - cs) * 0.5)
                s = score[i - 1][j] - penalty + CONF_W * c.conf
                if s > best_s:
                    best_s, best_j = s, j
            if best_j is None:
                best_s, best_j = CONF_W * c.conf, None
            sc.append(best_s)
            pv.append(best_j)
        score.append(sc)
        prev.append(pv)

    ends: List[Tuple[float, int, int]] = []
    for i in range(len(per_frame)):
        for k, s in enumerate(score[i]):
            ends.append((s, i, k))
    ends.sort(reverse=True)

    out: List[List[Cand]] = []
    used: set = set()
    for _s, i, k in ends:
        chain: List[Cand] = []
        while i >= 0 and k is not None and (i, k) not in used:
            chain.append(per_frame[i][k])
            used.add((i, k))
            k = prev[i][k]
            i -= 1
        chain.reverse()
        if len(chain) >= min_len:
            out.append(chain)
        if len(out) >= top_k:
            break
    return out


# ---------------------------------------------------------------- 判真
def disc_speed(chain: Sequence[Cand], em: EllipseMotion) -> float:
    """把一条链搬到石盘坐标，返回平均速度（px/s）。诱饵≈0，真身 125~220。"""
    if len(chain) < 3 or em.p is None:
        return -1.0
    q = [em.to_disc((c.cx, c.cy, c.w, c.h), c.t) for c in chain]
    tot, n = 0.0, 0
    for a, b, ca, cb in zip(q, q[1:], chain, chain[1:]):
        dt = cb.t - ca.t
        if dt <= 1e-6:
            continue
        tot += math.hypot(b[0] - a[0], b[1] - a[1]) / dt
        n += 1
    return tot / n if n else -1.0


def classify(chains: Sequence[Sequence[Cand]], em: EllipseMotion):
    """-> (真身候选链 or None, 每条链的 (链, 石盘速度))。

    剥掉公转之后：诱饵原地冻结（<DECOY_SPEED），真身继续跑（>TRUE_SPEED）。
    真身优先取「速度够快 + 得分高 + 链长」的综合分，而不是单纯最高速度
    —— 单帧闪烁噪点偶尔会算出很大的瞬时速度。
    """
    scored = []
    for ch in chains:
        spd = disc_speed(ch, em)
        scored.append((ch, spd))
    cands = [(ch, s) for ch, s in scored if s >= TRUE_SPEED]
    if not cands:
        return None, scored
    cands.sort(key=lambda cs: len(cs[0]) * 0.5 + cs[1] / V_MAX, reverse=True)
    return cands[0][0], scored


# ================================================================ 指派
def hungarian(cost: np.ndarray) -> List[Tuple[int, int]]:
    """Kuhn-Munkres 最优指派，O(n^3)。自写而不引 scipy（pip 索引不通，装不上）。

    cost: (rows, cols) 非负代价（inf 表示禁止）。
    返回 [(row, col), ...]，按行号升序，行数/列数不等时只返回匹配上的对。
    """
    n, m = int(cost.shape[0]), int(cost.shape[1])
    if n == 0 or m == 0:
        return []
    T = n > m
    if T:
        cost = cost.T
        n, m = m, n
    INF = float("inf")
    u = [0.0] * (n + 1)
    v = [0.0] * (m + 1)
    p = [0] * (m + 1)          # p[j] = 占着列 j 的行号（1-based，0=空）
    way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta, j1 = INF, -1
            for j in range(1, m + 1):
                if used[j]:
                    continue
                cur = cost[i0 - 1, j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta, j1 = minv[j], j
            if j1 < 0:
                break
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    out = []
    for j in range(1, m + 1):
        if p[j] > 0:
            i, jj = p[j] - 1, j - 1
            out.append((jj, i) if T else (i, jj))
    out.sort()
    return out


@dataclass
class Track:
    """一条轨迹。位置同时记屏幕坐标（cx,cy）与石盘坐标（qx,qy）。"""
    tid: int
    cx: float
    cy: float
    w: float
    h: float
    t0: float                      # 出生时间
    t_last: float                  # 上次成功定位
    n: int = 1
    conf: float = 0.0
    qx: float = 0.0                # 石盘坐标（减掉累积背景位移）
    qy: float = 0.0
    qhist: List[Tuple[float, float, float]] = None   # (t, qx, qy)，只留最近 SPEED_WIN
    patch: Optional[np.ndarray] = None               # 石盘坐标系里的模板（灰度）
    seed_hit: bool = False                           # 被白光质心绑定过
    miss: int = 0                                    # 连续 NCC 丢失帧数
    vqx: float = 0.0                                 # 石盘坐标系速度（预测用）
    vqy: float = 0.0

    def __post_init__(self):
        if self.qhist is None:
            self.qhist = []


SEARCH_R = 26.0        # 预测位置 ±这个半径内找（真身 4px/帧，留 6 倍余量）
NCC_MIN = 0.55         # 模板匹配得分下限，低于它算本帧丢失
NCC_UPDATE = 0.75      # 得分高于它才允许换模板（防模板被底下的岩石纹理粘住）
INIT_SEP = 55.0        # 新轨迹与已有轨迹的最小间距，小于它一律当重复框忽略
MATURE_SEC = 0.4       # 跟满这么久才算数（教程的防误杀）
MAX_MISS = 8           # NCC 连续丢失这么多帧才删（约 0.26s）
SPEED_WIN = 12         # 测速窗口（帧）
PATCH_MIN = 40
PATCH_MAX = 168
RESCUE_K = 1.8         # 用检测框救回 NCC 丢失轨迹时的门限倍率（×SEARCH_R）


def _gray(frame: np.ndarray) -> np.ndarray:
    return frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


class DiscTracker:
    """检测初始化 + 局部 NCC 重捕 + 石盘坐标测速。

    用法::

        tr = DiscTracker(dt_hint=0.032)
        for t, frame, cands in stream:          # cands 来自 YOLO，可为空
            s = tr.update(t, frame, cands)
            s["cands"]     # [(Track, 石盘速度px/s)]
            s["ready"]     # 成熟轨迹 >= 3 且背景位移可信
        got, scored = pick_true(s)
    """

    def __init__(self, dt_hint: float = 0.032, search_r: float = SEARCH_R,
                 ncc_min: float = NCC_MIN, mature_sec: float = MATURE_SEC,
                 max_miss: int = MAX_MISS, init_sep: float = INIT_SEP):
        self.dt = float(dt_hint)
        self.search_r = float(search_r)
        self.ncc_min = float(ncc_min)
        self.mature_sec = float(mature_sec)
        self.max_miss = int(max_miss)
        self.init_sep = float(init_sep)
        self.st = ShiftTracker()
        self.tracks: List[Track] = []
        self.acc_x = 0.0
        self.acc_y = 0.0
        self.resp = 1.0
        self.shift_ok = True
        self.stab: Optional[np.ndarray] = None      # 本帧的稳定帧（灰度，石盘坐标）
        self._next_id = 0

    # -------------------------------------------------- 坐标
    def to_disc(self, x: float, y: float) -> Tuple[float, float]:
        return (x - self.acc_x, y - self.acc_y)

    def to_screen(self, qx: float, qy: float) -> Tuple[float, float]:
        return (qx + self.acc_x, qy + self.acc_y)

    # -------------------------------------------------- 一帧
    def update(self, t: float, frame: np.ndarray,
               cands: Optional[Sequence[Cand]] = None) -> dict:
        (dx, dy), resp, ok = self.st.update(frame)
        self.resp, self.shift_ok = resp, ok
        if ok:                      # 响应太低 = 背景被遮挡，这一帧不累加，免得把噪声积分进去
            self.acc_x += dx
            self.acc_y += dy
        g = _gray(frame)
        M = np.float32([[1, 0, -self.acc_x], [0, 1, -self.acc_y]])
        self.stab = cv2.warpAffine(g, M, (g.shape[1], g.shape[0]),
                                   flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE)

        self._ncc_step(t)
        self._rescue_or_init(t, cands or [])
        self._speed_step(t)

        mature = [tr for tr in self.tracks if t - tr.t0 >= self.mature_sec]
        scored = [(tr, track_disc_speed(tr)) for tr in mature]
        return dict(t=t, shift=(dx, dy), resp=resp, shift_ok=ok,
                    offset=(self.acc_x, self.acc_y),
                    tracks=self.tracks, mature=len(mature),
                    cands=scored,
                    lone=[tr for tr, s in scored if s >= TRUE_SPEED],
                    ready=bool(ok and len(mature) >= 3))

    # -------------------------------------------------- NCC
    def _ncc_step(self, t: float):
        """每条轨迹在自己的预测位置附近做模板匹配。位移来自像素，不来自检测器。"""
        H, W = self.stab.shape[:2]
        for tr in self.tracks:
            if tr.patch is None:            # 理论上不会发生；真出现就当丢失
                tr.miss += 1
                continue
            gap = max(t - tr.t_last, self.dt)
            px = tr.qx + tr.vqx * gap
            py = tr.qy + tr.vqy * gap
            ph, pw = tr.patch.shape[:2]
            r = int(self.search_r)
            x0 = int(round(px - pw / 2)) - r
            y0 = int(round(py - ph / 2)) - r
            x1, y1 = x0 + pw + 2 * r, y0 + ph + 2 * r
            # ROI 必须整块在图里，否则放弃该轨迹
            if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                tr.miss += 1
                tr.qx, tr.qy = px, py        # 越界等于看不见，只能按预测滑行
                continue
            roi = self.stab[y0:y1, x0:x1]
            res = cv2.matchTemplate(roi, tr.patch, cv2.TM_CCOEFF_NORMED)
            _mn, mx, _ml, ml = cv2.minMaxLoc(res)
            if mx >= self.ncc_min:
                tr.qx = x0 + ml[0] + pw / 2.0
                tr.qy = y0 + ml[1] + ph / 2.0
                tr.miss = 0
                tr.t_last = t
                tr.n += 1
                tr.cx, tr.cy = self.to_screen(tr.qx, tr.qy)
                if mx >= NCC_UPDATE:        # 只在高分时换模板，避免被底下的岩石粘住
                    nx0 = int(round(tr.qx - pw / 2))
                    ny0 = int(round(tr.qy - ph / 2))
                    if (nx0 >= 0 and ny0 >= 0 and nx0 + pw <= W and ny0 + ph <= H):
                        tr.patch = self.stab[ny0:ny0 + ph, nx0:nx0 + pw].copy()
                tr.qhist.append((t, tr.qx, tr.qy))
                if len(tr.qhist) > SPEED_WIN:
                    tr.qhist.pop(0)
            else:
                # 丢掉这一帧的观测：位置按预测滑行（COAST），速度不清零
                tr.miss += 1
                tr.qx, tr.qy = px, py
                tr.t_last = t
                tr.cx, tr.cy = self.to_screen(px, py)
        self.tracks = [tr for tr in self.tracks if tr.miss <= self.max_miss]

    # -------------------------------------------------- 检测：救回 / 开新
    def _rescue_or_init(self, t: float, cands: Sequence[Cand]):
        """YOLO 框只做两件事：救回 NCC 丢了的轨迹、开新轨迹。

        与任何已有轨迹中心距离 <INIT_SEP 的框一律忽略 —— 这是把 591 条轨迹
        压回 6 条的关键：检测器在同一目标上抖出十来个重复框时不再各开一条。
        """
        H, W = self.stab.shape[:2]
        used = set()
        # 1) 救回
        for tr in self.tracks:
            if tr.miss == 0:
                continue
            gate = self.search_r * RESCUE_K
            bd, bj = 1e9, None
            for j, c in enumerate(cands):
                if j in used:
                    continue
                qx, qy = self.to_disc(c.cx, c.cy)
                d = math.hypot(qx - tr.qx, qy - tr.qy)
                if d < bd and d <= gate:
                    bd, bj = d, j
            if bj is None:
                continue
            c = cands[bj]
            used.add(bj)
            qx, qy = self.to_disc(c.cx, c.cy)
            # 救回也得先看一眼模板对不对得上：否则每帧两个随机假框就能把轨迹拖走
            sc = self._ncc_at(qx, qy, tr.patch)
            if sc < self.ncc_min:
                used.discard(bj)
                continue
            tr.qx, tr.qy = qx, qy
            tr.cx, tr.cy = c.cx, c.cy
            tr.w, tr.h = c.w, c.h
            tr.t_last = t
            tr.miss = 0
            tr.n += 1
            tr.conf = 0.7 * tr.conf + 0.3 * c.conf if tr.conf else c.conf
            p = self._patch_at(tr.qx, tr.qy, c.w, c.h)
            if p is not None:            # 越界的救回没有模板，沿用旧的
                tr.patch = p
            tr.qhist.append((t, tr.qx, tr.qy))
            if len(tr.qhist) > SPEED_WIN:
                tr.qhist.pop(0)
        # 2) 开新
        for j, c in enumerate(cands):
            if j in used:
                continue
            qx, qy = self.to_disc(c.cx, c.cy)
            if any(math.hypot(qx - tr.qx, qy - tr.qy) < self.init_sep
                   for tr in self.tracks):
                continue
            p = self._patch_at(qx, qy, c.w, c.h)
            if p is None:
                continue
            tr = Track(self._next_id, c.cx, c.cy, c.w, c.h, t, t, 1, c.conf,
                       qx, qy, [(t, qx, qy)], p)
            self._next_id += 1
            self.tracks.append(tr)

    def _ncc_at(self, qx: float, qy: float, patch: np.ndarray) -> float:
        """在石盘坐标 (qx,qy) 附近 ±SEARCH_R 里找 patch，返回最高分。"""
        if self.stab is None or patch is None:
            return -1.0
        H, W = self.stab.shape[:2]
        ph, pw = patch.shape[:2]
        r = int(self.search_r)
        x0 = int(round(qx - pw / 2)) - r
        y0 = int(round(qy - ph / 2)) - r
        x1, y1 = x0 + pw + 2 * r, y0 + ph + 2 * r
        if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
            return -1.0
        res = cv2.matchTemplate(self.stab[y0:y1, x0:x1], patch, cv2.TM_CCOEFF_NORMED)
        return float(res.max())

    def _patch_at(self, qx: float, qy: float, w: float, h: float) -> Optional[np.ndarray]:
        if self.stab is None:
            return None
        H, W = self.stab.shape[:2]
        pw = int(max(PATCH_MIN, min(PATCH_MAX, round(w))))
        ph = int(max(PATCH_MIN, min(PATCH_MAX, round(h))))
        x0 = int(round(qx - pw / 2))
        y0 = int(round(qy - ph / 2))
        if x0 < 0 or y0 < 0 or x0 + pw > W or y0 + ph > H:
            return None
        return self.stab[y0:y0 + ph, x0:x0 + pw].copy()

    # -------------------------------------------------- 测速
    def _speed_step(self, t: float):
        for tr in self.tracks:
            h = tr.qhist
            if len(h) < 3:
                continue
            dt = h[-1][0] - h[0][0]
            if dt <= 1e-6:
                continue
            tr.vqx = (h[-1][1] - h[0][1]) / dt
            tr.vqy = (h[-1][2] - h[0][2]) / dt


# ================================================================ 判真（第二关出口）
def track_disc_speed(tr: Track, win: int = SPEED_WIN) -> float:
    """轨迹在**石盘坐标系**里的平均速度（px/s）。诱饵≈0，真身 125~220。

    必须用「首末净位移 / 总时长」：逐步取模再平均会被零均值抖动抬高成假速度。
    """
    h = tr.qhist[-win:] if tr.qhist else []
    if len(h) < 3:
        return -1.0
    dt = h[-1][0] - h[0][0]
    if dt <= 1e-6:
        return -1.0
    return math.hypot(h[-1][1] - h[0][1], h[-1][2] - h[0][2]) / dt


def bind_seed(tr: "DiscTracker", point, radius: float = 90.0) -> Optional[Track]:
    """把第一关的白光质心绑到最近的轨迹上，标记为真身种子。

    倒计时结束那一刻真身就在白光位置，之后的轨迹是它的延续。绑不上返回 None
    （比如 YOLO 那帧漏检了）—— 不影响后续用速度判据兜底。
    """
    best, bd = None, 1e9
    for tk in tr.tracks:
        d = math.hypot(tk.cx - point[0], tk.cy - point[1])
        if d < bd and d <= radius:
            best, bd = tk, d
    if best is not None:
        best.seed_hit = True
    return best


def pick_true(state: dict) -> Tuple[Optional[Track], List[Tuple[Track, float]]]:
    """从轨迹集合里挑真身。

    条件：已成熟、石盘速度 >= TRUE_SPEED。命中多条时按
    「速度是否落在 spec 窗口内 + 轨迹长度 + 是否被白光种子绑定」排序 ——
    单帧噪点偶尔会算出很大的瞬时速度，光看速度会选错。
    """
    scored = []
    for tr, s in state.get("cands", []):
        if s >= TRUE_SPEED:
            scored.append((tr, s))
    if not scored:
        return None, []
    mid = 0.5 * (V_MIN + V_MAX)

    def rank(ts):
        tr, s = ts
        inwin = 30.0 if V_MIN <= s <= V_MAX else 0.0
        return (inwin + 40.0 * min(tr.n, 15) / 15.0
                + (25.0 if tr.seed_hit else 0.0)
                - abs(s - mid) / 50.0)

    scored.sort(key=rank, reverse=True)
    return scored[0][0], scored
