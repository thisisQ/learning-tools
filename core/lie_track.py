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


# ================================================================ 刚体星座网
# 教程里的第二关：用候选框的**几何关系**判真假，跟外观无关。
# 诱饵钉在石盘上 —— 它们两两之间的相对位移恒定，整群一起公转；
# 真目标脱离底板独立巡航 —— 与任何诱饵的相对位移都会漂。
# 于是「最大刚体子集」= 诱饵群，它的质心位移就是背景 offset。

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
    """一条候选轨迹。"""
    tid: int
    cx: float
    cy: float
    w: float
    h: float
    t0: float                  # 出生时间
    t_last: float              # 上次更新
    n: int = 1
    conf: float = 0.0
    hist: List[Tuple[float, float, float]] = None   # (t, cx, cy)，只留最近 REL_WIN
    dq: List[Tuple[float, float]] = None            # 石盘坐标 (qx, qy)，与 hist 同步
    seed_hit: bool = False                          # 被白光质心绑定过（第一关的种子）
    vx: float = 0.0                                 # 速度，用于下一帧位置预测
    vy: float = 0.0

    def __post_init__(self):
        if self.hist is None:
            self.hist = [(self.t_last, self.cx, self.cy)]
        if self.dq is None:
            self.dq = []


REL_WIN = 26            # 相对位置统计窗口（帧数）
MATCH_GATE = 55.0       # 帧间匹配门限（px）。诱饵 1~4px/帧，真身 <=8px/帧
REL_TOL = 5.0           # 相对位移 std 阈值（px），超过就不算刚体
MATURE_SEC = 0.4        # 新框要稳定跟满这么久才算数（教程的防误杀）
SHIFT_EMA = 0.35        # 背景位移低通（背景是 1rad/s 的慢摆，几帧滞后无损）
MAX_MISS = 5            # 漏检宽限帧数。一帧没配上就杀轨迹的话，实测 mature 恒 <=1


class RigidVote:
    """刚体星座网：匈牙利跟踪 + 相对位移方差 + 最大刚体子集。

    用法::

        rv = RigidVote(dt_hint=0.032)
        for t, cands in stream:
            s = rv.update(t, cands)
            s.group     # 诱饵群成员 tid（>=3 才算建成）
            s.shift     # 诱饵群质心相对上一帧的位移 (dx,dy) = 背景 offset 增量
            s.lone      # 不在群里、且已成熟（>=0.4s）的轨迹 = 真身候选
    """

    def __init__(self, dt_hint: float = 0.032, gate: float = MATCH_GATE,
                 rel_tol: float = REL_TOL, mature_sec: float = MATURE_SEC,
                 min_group: int = 3):
        self.dt = float(dt_hint)
        self.gate = float(gate)
        self.rel_tol = float(rel_tol)
        self.mature_sec = float(mature_sec)
        self.min_group = int(min_group)
        self.tracks: List[Track] = []
        self._next_id = 0
        self.acc_x = 0.0        # 组质心累积位移（石盘坐标系原点用）
        self.acc_y = 0.0
        self.sx = 0.0           # 低通后的单帧位移
        self.sy = 0.0

    # -------------------------------------------------- 一帧
    def update(self, t: float, cands: Sequence[Cand]) -> dict:
        self._match(t, cands)
        group, shift = self._vote(t)
        # 检测框中心有 ±(数 px) 抖动，单帧位移直接积分会把噪声全灌进石盘坐标，
        # 表现为诱饵「原地冻结」检验不过（自测里残速 44px/s）。低通一下。
        self.sx = SHIFT_EMA * shift[0] + (1.0 - SHIFT_EMA) * self.sx
        self.sy = SHIFT_EMA * shift[1] + (1.0 - SHIFT_EMA) * self.sy
        self.acc_x += self.sx
        self.acc_y += self.sy
        # 剥离背景后，每条轨迹在石盘坐标系里的位置历史。
        # 只给「本帧真的更新过」的轨迹追加 —— 漏检帧 hist 不增，dq 也不能增，
        # 否则两者长度错位，speed 会用错位的点算出假的残余速度。
        for tr in self.tracks:
            if abs(tr.t_last - t) < 1e-9:
                tr.dq.append((tr.cx - self.acc_x, tr.cy - self.acc_y))
                if len(tr.dq) > REL_WIN:
                    tr.dq.pop(0)
        mature = [tr for tr in self.tracks if t - tr.t0 >= self.mature_sec]
        gset = set(group)
        return dict(t=t, group=group, shift=shift,
                    offset=(self.acc_x, self.acc_y),
                    mature=len(mature),
                    lone=[tr for tr in mature if tr.tid not in gset],
                    ready=len(group) >= self.min_group)

    def _match(self, t: float, cands: Sequence[Cand]):
        """匈牙利把本帧候选指到已有轨迹上。

        关键：**漏检不杀轨迹**。旧实现只保留「本帧匹配上」的，等于一次 YOLO 漏检
        就断一条链 —— 实测 r3 上 mature 恒为 0~1（要求活 13 帧），星座网永远建不起来。
        现在给 MAX_MISS 帧宽限，超时未更新才删。
        """
        live = [tr for tr in self.tracks if t - tr.t_last <= self.dt * (MAX_MISS + 1)]
        if not cands:
            self.tracks = live
            return
        if not live:
            self.tracks = [self._new(t, c) for c in cands]
            return
        C = np.full((len(live), len(cands)), 1e6, dtype=np.float64)
        for i, tr in enumerate(live):
            # 用速度外推的预测位置做代价 —— 漏检重捕时旧位置可能已经差出几十 px，
            # 直接拿旧位置匹配会让候选被「宽限期轨迹」抢走，实测 hist 中位只有 1~4。
            gap = t - tr.t_last
            px = tr.cx + tr.vx * gap
            py = tr.cy + tr.vy * gap
            for j, c in enumerate(cands):
                d = math.hypot(c.cx - px, c.cy - py)
                if d <= self.gate:
                    # 尺寸差也进代价：同一条轨迹的框大小不该突变
                    C[i, j] = d + 0.5 * abs(max(c.w, c.h) - max(tr.w, tr.h))
        pairs = hungarian(C)
        hit_j = set()
        hit_i = set()
        for i, j in pairs:
            if C[i, j] >= 1e5:
                continue
            tr, c = live[i], cands[j]
            gap = t - tr.t_last
            if gap > 1e-6:
                tr.vx = 0.6 * tr.vx + 0.4 * (c.cx - tr.cx) / gap
                tr.vy = 0.6 * tr.vy + 0.4 * (c.cy - tr.cy) / gap
            tr.cx, tr.cy, tr.w, tr.h = c.cx, c.cy, c.w, c.h
            tr.t_last = t
            tr.n += 1
            tr.conf = 0.7 * tr.conf + 0.3 * c.conf if tr.conf else c.conf
            tr.hist.append((t, c.cx, c.cy))
            if len(tr.hist) > REL_WIN:
                tr.hist.pop(0)
            hit_i.add(i)
            hit_j.add(j)
        # 匹配上的已就地更新；没匹配上的原样保留，等最多 MAX_MISS 帧重捕
        keep = list(live)
        for j, c in enumerate(cands):
            if j not in hit_j:
                keep.append(self._new(t, c))
        self.tracks = keep

    def _new(self, t: float, c: Cand) -> Track:
        tr = Track(self._next_id, c.cx, c.cy, c.w, c.h, t, t, 1, c.conf)
        self._next_id += 1
        return tr

    def _vote(self, t: float):
        """找最大刚体子集并算质心位移。"""
        cand = [tr for tr in self.tracks
                if t - tr.t0 >= self.mature_sec and len(tr.hist) >= 8]
        if len(cand) < self.min_group:
            return [], (0.0, 0.0)

        # 两两相对位移 std（用共同时间窗内的样本）
        n = len(cand)
        ok = np.zeros((n, n), dtype=bool)
        for i in range(n):
            for j in range(i + 1, n):
                a = {round(h[0], 4): (h[1], h[2]) for h in cand[i].hist}
                b = {round(h[0], 4): (h[1], h[2]) for h in cand[j].hist}
                common = sorted(set(a) & set(b))
                if len(common) < 6:
                    continue
                rel = np.array([[a[k][0] - b[k][0], a[k][1] - b[k][1]] for k in common])
                sd = float(np.hypot(rel[:, 0].std(), rel[:, 1].std()))
                ok[i, j] = ok[j, i] = sd <= self.rel_tol

        # 贪心最大团（轨迹数 <20，够用）：度数大的先来，逐个检查与现有成员全连
        deg = ok.sum(axis=1)
        order = list(np.argsort(-deg))
        best: List[int] = []
        for i in order:
            if deg[i] + 1 <= len(best):
                break
            grp = [i]
            for j in order:
                if j == i:
                    continue
                if all(ok[j, k] for k in grp):
                    grp.append(j)
            if len(grp) > len(best):
                best = grp
        if len(best) < self.min_group:
            return [], (0.0, 0.0)

        # 质心：用成员上一帧/本帧位置差
        dx = dy = 0.0
        cnt = 0
        for i in best:
            h = cand[i].hist
            if len(h) >= 2:
                dx += h[-1][1] - h[-2][1]
                dy += h[-1][2] - h[-2][2]
                cnt += 1
        if cnt == 0:
            return [cand[i].tid for i in best], (0.0, 0.0)
        return [cand[i].tid for i in best], (dx / cnt, dy / cnt)

    # -------------------------------------------------- 辅助
    def to_disc(self, box: Sequence[float]) -> Tuple[float, float, float, float]:
        """屏幕 -> 石盘坐标（用累积背景位移）。"""
        return (box[0] - self.acc_x, box[1] - self.acc_y, box[2], box[3])

    def group_center(self) -> Optional[Tuple[float, float]]:
        g = [tr for tr in self.tracks]
        if not g:
            return None
        return (float(np.mean([tr.cx for tr in g])),
                float(np.mean([tr.cy for tr in g])))



# ================================================================ 判真（第二关出口）
def track_disc_speed(tr: Track, win: int = 10) -> float:
    """轨迹在**石盘坐标系**里的平均速度（px/s）。诱饵≈0，真身 125~220。

    必须用「首末净位移 / 总时长」，不能逐步取模再平均：检测框中心抖动是零均值
    噪声，逐步取模后恒为正、平均不抵消，会把静止的诱饵算出 ~49px/s 的假速度
    （win=10、±2px 抖动实测就是这个量级）。
    """
    q = tr.dq[-win:] if tr.dq else []
    h = tr.hist[-win:]
    if len(q) < 3 or len(h) < 3:
        return -1.0
    dt = h[-1][0] - h[0][0]
    if dt <= 1e-6:
        return -1.0
    return math.hypot(q[-1][0] - q[0][0], q[-1][1] - q[0][1]) / dt


def bind_seed(rv: "RigidVote", point, radius: float = 90.0) -> Optional[Track]:
    """把第一关的白光质心绑到最近的轨迹上，标记为真身种子。

    倒计时结束那一刻真身就在白光位置，之后的轨迹是它的延续。绑不上返回 None
    （比如 YOLO 那帧漏检了）—— 不影响后续用速度判据兜底。
    """
    best, bd = None, 1e9
    for tr in rv.tracks:
        d = math.hypot(tr.cx - point[0], tr.cy - point[1])
        if d < bd and d <= radius:
            best, bd = tr, d
    if best is not None:
        best.seed_hit = True
    return best


def pick_true(state: dict) -> Tuple[Optional[Track], List[Tuple[Track, float]]]:
    """从刚体网输出里挑真身。

    条件三条：已成熟（>=MATURE_SEC）、不在刚体群里、剥离背景后速度 >= TRUE_SPEED。
    命中多条时按「速度 + 轨迹长度 + 是否被白光种子绑定」综合排序 —— 单帧噪点
    偶尔会算出很大的瞬时速度，光看速度会选错。
    """
    scored = []
    for tr in state.get("lone", []):
        s = track_disc_speed(tr)
        if s >= TRUE_SPEED:
            scored.append((tr, s))
    if not scored:
        return None, []
    scored.sort(key=lambda ts: (ts[1] + 40.0 * min(ts[0].n, 15) / 15.0
                                + (25.0 if ts[0].seed_hit else 0.0)), reverse=True)
    return scored[0][0], scored
