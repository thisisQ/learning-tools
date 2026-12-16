"""L3 多目标时序追踪（03 §5）+ 攻击新鲜度硬门控（§6）+ 锁敌保持（§7）。

设计口径与文档的差异都写在注释里，全部是「实测/帧率」逼出来的，不是随手改：

1. **buffer_sec 默认 0.35 而不是文档的 0.12**。文档按 60fps 写，0.12s ≈ 7 帧；
   本机抓屏 + 活跃集检测在 10~20fps，0.12s 只够 1~2 帧，漏一帧就把轨迹删掉，
   下一帧重新建号 → track_id 狂跳、锁敌永远保不住。0.35s ≈ 3~5 帧，
   刚好扛住受击闪白（约 0.2s）+ 一两帧漏检。
2. **关联必须同类（mob_id 相同）**。文档只提距离与 IoU，但同屏两只不同种的怪
   贴着走时，按距离贪心会互相串号，攻击目标一帧换一只。
3. **相机位移补偿 `shift`**：角色走动时整屏怪一起平移，10fps 下走速能到
   40~80px/帧，超过文档 65px 关联门限。上层把「本帧相对上帧的画面位移」传进来，
   关联前先补偿，门限才有意义。
4. `consecutive_full_scan_misses` 只在**完整扫描**（全库/该图活跃集全扫）时累加；
   活跃集只扫 3 只怪的快路径不算，漏检靠 obs_age 兜。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .matcher import Detection, _iou

# 03 §6.2 的常量
ATTACK_OBSERVATION_MAX_AGE_SEC = 0.50
ATTACK_OBSERVATION_MAX_MISSES = 20

# 04 §8「跨层怪不追」的落地口径（2026-12-03）。
#   · 人物 pos 是**中心**（02 §3.1 cy = feet − char_h/2），加半个身位才是脚底；
#   · 怪的 bbox 底边就是脚底（03 §3.2 模板贴外轮廓）；
#   · 60 卡在 P1↔P2 实测落差 65px 之内，挡掉相邻平台的怪。
# 只用来卡**框外候补**：盒内能打的一律放行，免得将来技能纵向判定超过 60 时误杀。
PLAYER_HALF_H = 27.5
OUT_OF_RANGE_MAX_DY = 60.0


def mob_feet(mob, player_feet: Optional[float] = None) -> Optional[float]:
    """怪脚底（画面 y）。取 bbox 底边；没有 bbox 才退回中心 + 半身。"""
    bb = getattr(mob, "bbox", None)
    if bb is not None and len(bb) >= 4:
        return float(bb[1]) + float(bb[3])
    c = getattr(mob, "center", None)
    if c is not None:
        return float(c[1]) + PLAYER_HALF_H
    return None


# --------------------------------------------------------------------------- 数据模型

@dataclass
class TrackedMob:
    """03 §2.1。字段名与文档一致，另加 matcher 需要的 id 与锚点。"""
    track_id: int
    name: str
    bbox: Tuple[int, int, int, int]
    cx: float
    cy: float
    w: float
    h: float
    score: float
    mob_id: int = 0
    corr: float = 0.0
    anchor: Tuple[int, int] = (0, 0)
    block: str = ""
    vx: float = 0.0                       # px/帧（按 60fps 归一，与文档公式一致）
    vy: float = 0.0
    hits: int = 1
    time_since_update_sec: float = 0.0
    last_update_ts: float = field(default_factory=time.perf_counter)
    last_track_ts: float = field(default_factory=time.perf_counter)
    consecutive_full_scan_misses: int = 0
    attack_observation_hard_timeout_sec: float = ATTACK_OBSERVATION_MAX_AGE_SEC
    attack_observation_hard_timeout_enabled: bool = True
    # 滤波系数（来自 config.mot，照 §5 的 0.65/0.75/3.0/0.2 默认值）
    ema_alpha: float = 0.65
    pos_alpha: float = 0.75
    vel_decay: float = 3.0
    vel_floor: float = 0.2
    # ---- 锚点浮点真值（2026-12-10） ----
    # `anchor` 是 Tuple[int,int]，直接 `int(ax + dx)` 会在每帧外推零点几像素时
    # 被反复截断归零（用户点出的坑）。真正参与外推的是这里，`anchor` 只做对外接口。
    anchor_f: Optional[Tuple[float, float]] = None
    # ---- 基准态（最后一次真实观测时刻的状态，2026-12-10） ----
    # 外推如果就地累加，同一时刻会因为「走了几步到达」而算出不同结果（不幂等），
    # 于是 `step()` 拿外推到 now 的位置去关联 300ms 前的 detections 必然放大误差
    # （用户点出的坑 2）。改成：位置一律由「基准态 + 一次解析位移」算出，
    # 于是 extrapolate_to(任意 ts) 幂等，关联前投影回 dr.ts 就天然对齐。
    _base_cx: Optional[float] = None
    _base_cy: Optional[float] = None
    _base_anchor: Optional[Tuple[float, float]] = None
    _base_ts: Optional[float] = None

    # ---------------- 03 §5.1 物理预测外推 ----------------
    def _snap_base(self) -> None:
        """把当前状态记为「基准态」= 本帧真实观测的时刻与位置。"""
        self._base_cx = float(self.cx)
        self._base_cy = float(self.cy)
        self._base_anchor = self.anchor_f
        self._base_ts = float(self.last_update_ts)

    def extrapolate_to(self, ts: float) -> None:
        """把显示/判定坐标投影到 `ts` 时刻（**幂等**：永远从基准态一次算出）。

        为什么不用 `predict()` 就地累加：`step()` 的 `ts` 是检测提交时刻（dr.ts），
        比当前 `now` 早一个检测周期（300ms 上下）。就地累加后拿「外推到 now 的
        位置」去和 dr.ts 的检测关联，等于把 300ms 的位移算进残差里，`assoc_dist`
        一擦线就断联重起号；反过来先回退再推又会让衰减走过不同路径，位置抖动。
        从基准态一次算，谁调、调几次、什么顺序调，结果都一样。

        单位沿用 03 §5.1：vx/vy 是 px/帧（60fps 归一口径）。
        """
        if self._base_cx is None or self._base_ts is None:
            self._snap_base()
        dt = float(ts) - float(self._base_ts)          # type: ignore[arg-type]
        if dt < 0.0:
            dt = 0.0
        decay = max(self.vel_floor, 1.0 - dt * self.vel_decay)
        dx = self.vx * dt * 60.0 * decay
        dy = self.vy * dt * 60.0 * decay
        self.cx = float(self._base_cx) + dx            # type: ignore[arg-type]
        self.cy = float(self._base_cy) + dy            # type: ignore[arg-type]
        self.bbox = (int(self.cx - self.w / 2), int(self.cy - self.h / 2),
                     int(self.w), int(self.h))
        if self._base_anchor is not None:
            # 锚点跟中心吃同一个位移量，且全程 float —— 每帧只推零点几像素也不会被截断
            self.anchor_f = (self._base_anchor[0] + dx, self._base_anchor[1] + dy)
            self.anchor = (int(round(self.anchor_f[0])), int(round(self.anchor_f[1])))
        self.time_since_update_sec = max(0.0, float(ts) - float(self.last_update_ts))
        self.last_track_ts = float(ts)

    def predict(self, dt_sec: float, now: Optional[float] = None) -> None:
        """就地累加外推。**线上已不再使用**（`step()` 改走 `extrapolate_to`），
        保留是因为离线回放/自测脚本直接调它。"""
        if dt_sec <= 0:
            return
        decay = max(self.vel_floor, 1.0 - dt_sec * self.vel_decay)
        self.cx += self.vx * dt_sec * 60.0 * decay
        self.cy += self.vy * dt_sec * 60.0 * decay
        if self.anchor_f is not None:
            self.anchor_f = (self.anchor_f[0] + self.vx * dt_sec * 60.0 * decay,
                             self.anchor_f[1] + self.vy * dt_sec * 60.0 * decay)
            self.anchor = (int(round(self.anchor_f[0])), int(round(self.anchor_f[1])))
        self.bbox = (int(self.cx - self.w / 2), int(self.cy - self.h / 2),
                     int(self.w), int(self.h))
        self.time_since_update_sec += dt_sec
        # now 只在离线回放/自测时用假时钟传进来；线上跑真实 perf_counter
        self.last_track_ts = time.perf_counter() if now is None else float(now)

    # ---------------- 03 §5.2 观测关联与平滑更新 ----------------
    def update(self, det: Detection, current_ts: float) -> None:
        # 中心直接用 Detection.cx/cy —— 那里带上了峰值邻域的亚像素偏移（03 §4）。
        # 从 box 重算会把亚像素丢掉（box 是整数，画框/IoU 用它就够）。
        new_w, new_h = float(det.box[2]), float(det.box[3])
        new_cx = det.cx
        new_cy = det.cy

        # 先把当前位置投影到「本次观测时刻」，保证平滑的两端同刻。
        # 线上这个位置可能已经被 `extrapolate()` 推到 now（比 current_ts 晚），
        # 不投影就把 300ms 的外推量混进 `inst_vx`，速度会被算高、下一拍外推更冲。
        self.extrapolate_to(current_ts)

        dt = max(0.005, current_ts - self.last_update_ts)
        # 速度吃「上次观测 → 本次观测」的真实位移，不含外推（基准态才是真观测）
        from_cx = self._base_cx if self._base_cx is not None else self.cx
        from_cy = self._base_cy if self._base_cy is not None else self.cy
        inst_vx = (new_cx - from_cx) / (dt * 60.0)
        inst_vy = (new_cy - from_cy) / (dt * 60.0)

        self.vx = (1.0 - self.ema_alpha) * self.vx + self.ema_alpha * inst_vx
        self.vy = (1.0 - self.ema_alpha) * self.vy + self.ema_alpha * inst_vy
        self.cx = self.pos_alpha * new_cx + (1.0 - self.pos_alpha) * self.cx
        self.cy = self.pos_alpha * new_cy + (1.0 - self.pos_alpha) * self.cy
        self.w = 0.7 * new_w + 0.3 * self.w
        self.h = 0.7 * new_h + 0.3 * self.h

        self.bbox = (int(self.cx - self.w / 2), int(self.cy - self.h / 2),
                     int(self.w), int(self.h))
        self.score = det.score
        self.corr = det.corr
        self.anchor = det.anchor
        # (0,0) 是「没有锚点」的哨兵，不能当成真坐标参与外推
        self.anchor_f = ((float(det.anchor[0]), float(det.anchor[1]))
                         if tuple(det.anchor) != (0, 0) else None)
        self.block = det.block
        self.mob_id = det.mob_id
        self.name = det.name
        self.hits += 1
        self.time_since_update_sec = 0.0
        self.last_update_ts = current_ts
        self.last_track_ts = current_ts
        self.consecutive_full_scan_misses = 0
        self._snap_base()          # 本次观测成为新的基准态

    def is_fresh_for_attack(self, now: Optional[float] = None) -> bool:
        """03 §6：只看「真实模板命中」的时间，不看外推。"""
        if not self.attack_observation_hard_timeout_enabled:
            return True
        return is_fresh_attack_observation(self, now)


@dataclass
class MonsterTarget:
    """03 §2.2。上层战斗状态机只吃这个快照，不直接碰 TrackedMob。"""
    name: str
    bbox: Tuple[int, int, int, int]
    center: Tuple[int, int]
    score: float
    distance: float
    is_in_attack_range: bool = False
    # 02 §6.2：不在前盒、但在「转身后能打到」的区域里。
    # 有这个标记才允许进 ATTACKING —— 否则身后的怪 pick_target 直接丢掉，
    # 战斗线程连「身后有只怪」都不知道（这正是 2026-12-01 之前的状态）。
    needs_turn: bool = False
    relative_direction: str = "right"
    track_id: Optional[int] = None
    last_update_ts: float = 0.0
    consecutive_full_scan_misses: int = 0
    is_fresh_for_attack: bool = False
    mob_id: int = 0
    anchor: Tuple[int, int] = (0, 0)          # 面部锚点，瞄准用（03 §3.2）
    hits: int = 1
    # 邻域密度：同一批候选里、水平 `density_radius` 内（含自己）有几只。
    # 只由 `pick_target()` 在候选池内填，1 = 落单（默认值就是「没有同伴」）。
    density: int = 1

    def describe(self) -> str:
        return "%s#%s(%d,%d) d=%.0f %s%s" % (
            self.name, self.track_id, self.center[0], self.center[1], self.distance,
            self.relative_direction, " 新鲜" if self.is_fresh_for_attack else " 过期")


# --------------------------------------------------------------------------- §6 硬门控

def is_fresh_attack_observation(target, now: Optional[float] = None) -> bool:
    """03 §6.2 逐条实现。判定「这个目标能不能打」，绝不打空挥、不打尸体。

    怪物死亡后还有约 0.5s 消散动画，速度外推照样能画出框；一旦把外推位置
    当真实观测，脚本就会对空气挥刀。
    """
    current = time.perf_counter() if now is None else float(now)
    last_update = getattr(target, "last_update_ts", None)
    if last_update is None:
        return False
    obs_age = current - float(last_update)
    max_age = float(getattr(target, "attack_observation_hard_timeout_sec",
                            ATTACK_OBSERVATION_MAX_AGE_SEC)
                    or ATTACK_OBSERVATION_MAX_AGE_SEC)

    # 1) 硬超时：超过时限没有真实模板命中 → 直接判死
    if obs_age > max_age:
        return False

    # 2) 光流/外推仍在 300ms 内刷新 → 允许（框还能画，但下面第 3 条仍要过）
    track_age = current - float(getattr(target, "last_track_ts", 0.0) or 0.0)
    if track_age <= 0.30:
        return obs_age <= max_age

    # 3) 扫描漏检次数兜底
    misses = int(getattr(target, "consecutive_full_scan_misses", 0) or 0)
    return misses <= ATTACK_OBSERVATION_MAX_MISSES and obs_age <= max_age


# --------------------------------------------------------------------------- §5 追踪器

class MobTracker:
    """贪心关联的多目标追踪。

    用法（引擎每帧一次）：
        tracks = tracker.step(det_result.detections, ts=det_result.ts,
                              full_scan=did_full_scan, shift=(dx, dy))
        target = tracker.pick_target(tracks, player_pos=(px, py), facing=1)
    """

    def __init__(self, cfg: Optional[dict] = None) -> None:
        c = dict(cfg or {})
        self.assoc_dist = float(c.get("assoc_dist", 65.0))
        self.assoc_iou = float(c.get("assoc_iou", 0.05))
        # 文档 0.12 是 60fps 口径（≈7 帧）；本机 10~20fps，按 3~5 帧取 0.35
        self.buffer_sec = float(c.get("buffer_sec", 0.35))
        # 自适应缓冲：真正用的阈值是 `_buf`（每帧按实测检测间隔算）。
        # 固定模式下 `_buf` 恒等于 buffer_sec，与改动前完全一致。
        self.buffer_adaptive = bool(c.get("buffer_adaptive", True))
        self.buffer_frames = float(c.get("buffer_frames", 3.0))
        self._dt_avg: Optional[float] = None
        self._buf = self.buffer_sec
        self.max_misses = int(c.get("max_misses", 3))
        self.vel_decay = float(c.get("vel_decay", 3.0))
        self.vel_floor = float(c.get("vel_floor", 0.2))
        self.ema_alpha = float(c.get("ema_alpha", 0.65))
        self.pos_alpha = float(c.get("pos_alpha", 0.75))
        # §7.2 锁定保持窗口。0.15 → 0.6（2026-12-03）：
        # 本机视觉 12fps，0.15s 只撑 1~2 帧 —— 刚进 ATTACKING 下一拍就换给框外怪，
        # `can_reach()` 当场 False，日志 6 条全是「出框」一次没打出去。
        # 0.6s ≈ 7 帧，够走完「进状态 → 转身 → 出手」；打死/出盒立刻释放，不空等。
        self.hold_sec = float(c.get("hold_sec", 0.6))
        # ---- 邻域密度加权选怪（2026-12-12 用户拍板）
        #
        # 病根：纯按距离最近选，平台一边 1 只落单、另一边 3 只扎堆时，会先跑去打
        # 落单那 1 只，打完再折回怪堆 —— 清怪效率低，还多跑一趟。
        #
        # 算式（只在**同一 reach 档内**比，`reach` 仍是第一优先）：
        #     eff   = distance + (异侧 ? side_pen : 0)
        #     score = density * density_w - eff
        # 即「同档候选里，每多 1 只同伴等效于近 density_w 像素」。
        #
        # `side_pen` 把原来的**硬优先级** `same_side` 折成软惩罚（2026-12-12 用户
        # 拍板），**只在「已经打得到」（盒内 / 只需转身）时算** —— 框外仍纯就近
        # （2026-12-03 实测口径：给框外加惩罚会「无视身后更近的怪」，不能改回去）。
        #
        # 必须说清的边界：攻击盒只有 ~150px 宽，盒内两端到玩家的距离差最大 ~70px，
        # 所以 **150 在盒内翻不动** —— 现状与原来的「朝向硬优先级」完全等价
        # （probe_track [9c] 那条用例就是这个）。调到 60~80 才会真的「异侧明显更近
        # 就转身」。真正把「往怪堆倾斜」做出来的是下面的密度项，作用域在框外。
        #
        # `density_radius` 用**画面水平像素**（与 `distance` 同口径，不做坐标换算）。
        # `density_switch_margin` 是「提前换目标」的门槛，单位 = 只（× density_w）：
        # 保持锁里的目标只有在被拉开这么多分之后才让位，防两边数量接近时左右横跳。
        self.density_w = max(0.0, float(c.get("density_w", 175.0)))
        self.density_radius = max(0.0, float(c.get("density_radius", 200.0)))
        self.side_pen = max(0.0, float(c.get("side_pen", 150.0)))
        self.density_margin = max(0.0, float(c.get("density_switch_margin", 1.0)))
        self.max_age = float(c.get("attack_max_age", ATTACK_OBSERVATION_MAX_AGE_SEC))
        self.max_misses_for_attack = int(c.get("attack_max_misses",
                                               ATTACK_OBSERVATION_MAX_MISSES))
        self.min_hits = int(c.get("min_hits", 1))   # 起号即用；>1 会漏掉刚进屏的怪

        self.tracks: List[TrackedMob] = []
        self._next_id = 1
        self._last_ts: Optional[float] = None
        self._last_predict: Optional[float] = None   # 上次投影到的时刻（extrapolate 用）
        self._locked_id: Optional[int] = None
        self._locked_until = 0.0
        self.stats: Dict[str, float] = {}

    # ---------------- 主循环 ----------------
    def step(self, detections: Sequence[Detection], ts: Optional[float] = None,
             full_scan: bool = True, shift: Tuple[float, float] = (0.0, 0.0),
             out_ts: Optional[float] = None
             ) -> List[TrackedMob]:
        """喂一批**在 `ts` 时刻**产生的检测。

        `out_ts`（2026-12-10 新增）：这批检测到手时已经是 `out_ts` 了（检测耗时
        300ms 上下），返回的轨迹需要投影到 `out_ts` 才配得上 HUD 正在画的**最新帧**。
        不传就停在 `ts`（离线回放/自测的旧行为）。
        """
        now = time.perf_counter() if ts is None else float(ts)
        dt = 0.0 if self._last_ts is None else max(0.0, now - self._last_ts)
        self._last_ts = now
        # 回收阈值每帧重算（检测耗时浮动时固定值会过时）
        self._buf = self._calc_buffer(dt)
        self._last_predict = now

        # 1) 投影到「检测时刻」。注意是**从基准态一次算**（extrapolate_to），
        #    不是拿上一帧外推到 now 的位置就地累加 —— 那样关联残差里会多出
        #    一个检测周期的位移（用户 2026-12-10 点出的坑 2）。
        for t in self.tracks:
            t.attack_observation_hard_timeout_sec = self.max_age
            t.extrapolate_to(now)
            # 相机位移补偿：写进基准态，否则下一次 extrapolate_to 会把它抹掉。
            # **engine 目前不传**（12px 量化的 wpos 算位移噪声太大），
            # 先用 [怪] 的断联计数看清真实断联率再决定（用户 2026-12-10 拍板）。
            if shift != (0.0, 0.0):
                t._base_cx = (t._base_cx or t.cx) + shift[0]
                t._base_cy = (t._base_cy or t.cy) + shift[1]
                if t._base_anchor is not None:
                    t._base_anchor = (t._base_anchor[0] + shift[0],
                                      t._base_anchor[1] + shift[1])
                t.extrapolate_to(now)

        # 2) 关联：同类 + (中心距 < 门限 或 IoU > 门限)，贪心取最近
        pairs: List[Tuple[float, float, int, int]] = []
        for ti, t in enumerate(self.tracks):
            for di, d in enumerate(detections):
                if d.mob_id and t.mob_id and d.mob_id != t.mob_id:
                    continue
                dist = ((t.cx - d.cx) ** 2 + (t.cy - d.cy) ** 2) ** 0.5
                iou = _iou(t.bbox, d.box)
                if dist > self.assoc_dist and iou < self.assoc_iou:
                    continue
                pairs.append((dist, -iou, ti, di))
        pairs.sort()

        used_t: set = set()
        used_d: set = set()
        matched = 0
        for _dist, _noiu, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            self.tracks[ti].update(detections[di], now)
            matched += 1

        # 3) 未匹配观测 → 新轨迹
        #    刚建号的轨迹下面必须跳过「未匹配」分支：它们本来就不可能在 used_t 里，
        #    不跳的话每只新怪一进屏就白背 1 次漏检（3 次就回收），实测回放能看见「漏1」。
        born_ids: set = set()
        for di, d in enumerate(detections):
            if di in used_d:
                continue
            t = self._spawn(d, now)
            born_ids.add(t.track_id)
            self.tracks.append(t)

        # 4) 未匹配轨迹 → 漏检计数 + 回收（03 §5.3）
        alive: List[TrackedMob] = []
        dropped = 0
        for ti, t in enumerate(self.tracks):
            if ti in used_t or t.track_id in born_ids:
                alive.append(t)
                continue
            if full_scan:
                t.consecutive_full_scan_misses += 1
            if (t.time_since_update_sec > self._buf
                    or t.consecutive_full_scan_misses >= self.max_misses):
                dropped += 1
                continue
            alive.append(t)
        self.tracks = alive

        if self._locked_id is not None and not any(
                t.track_id == self._locked_id for t in self.tracks):
            self._locked_id = None

        # 5) 关联完再把显示/判定坐标推到「当前时刻」。
        #    HUD 画的是最新帧，框停在 dr.ts 就会拖在怪后面 300ms（用户实测「框跟不上」）。
        out_lag = 0.0
        if out_ts is not None and float(out_ts) > now:
            out_ts = float(out_ts)
            out_lag = out_ts - now
            for t in self.tracks:
                t.extrapolate_to(out_ts)

        self.stats = {
            "det": len(detections), "tracks": len(self.tracks),
            "matched": matched, "born": len(born_ids), "dropped": dropped,
            "dt": dt, "buffer": self._buf, "out_lag": out_lag,
        }
        return self.tracks

    def extrapolate(self, now: Optional[float] = None) -> None:
        """**没有新检测的帧**也要把轨迹推到当前时刻（2026-12-10）。

        检测 3Hz、画面 15fps，中间 4 帧如果不动，框就是一格一格跳，视觉上
        「跟不上怪」。这里只做投影（不关联、不动 `last_update_ts`），所以
        `obs_age` / `attack_max_age` 完全不受影响 —— 只是让画出来的位置
        和判定用的 anchor 都是此刻的。
        """
        ts = time.perf_counter() if now is None else float(now)
        if self._last_predict is not None and ts <= self._last_predict:
            return
        self._last_predict = ts
        for t in self.tracks:
            t.extrapolate_to(ts)

    def _calc_buffer(self, dt: float) -> float:
        """本帧的轨迹回收阈值（秒）。

        文档 §5.3 给的是固定 0.12s，那是 60fps 口径（≈7 帧）。本机检测频率一直
        在变：精检提速前 1.5Hz（0.67s/次），提速后 3.7Hz（0.27s/次），固定值
        要么太短（漏 1~2 次就删轨迹、track_id 跳号、锁敌丢目标），要么太长
        （死怪的框在画面上多飘）。所以按实测间隔算：缓冲 = N 个检测周期。
        """
        if not self.buffer_adaptive:
            return self.buffer_sec
        if dt > 0:
            # 用指数平滑而不是当次 dt：检测耗时本身会抖（一次 200ms 一次 400ms），
            # 跟着当次跳会让阈值晃，轨迹时删时留。
            a = 0.2
            self._dt_avg = dt if self._dt_avg is None else (1.0 - a) * self._dt_avg + a * dt
        if self._dt_avg is None:
            return self.buffer_sec
        return max(self.buffer_sec, self.buffer_frames * self._dt_avg)

    def _spawn(self, det: Detection, now: float) -> TrackedMob:
        x, y, w, h = det.box
        t = TrackedMob(
            track_id=self._next_id, name=det.name, mob_id=det.mob_id,
            bbox=(int(x), int(y), int(w), int(h)),
            cx=det.cx, cy=det.cy,          # 带亚像素偏移，和 update() 保持一致
            w=float(w), h=float(h), score=det.score,
            corr=det.corr, anchor=det.anchor, block=det.block,
            last_update_ts=now, last_track_ts=now,
            attack_observation_hard_timeout_sec=self.max_age,
            ema_alpha=self.ema_alpha, pos_alpha=self.pos_alpha,
            vel_decay=self.vel_decay, vel_floor=self.vel_floor,
        )
        # 刚建号的轨迹：基准态 = 这一拍检测本身（速度 0，外推不会把它推开）
        if tuple(det.anchor) != (0, 0):
            t.anchor_f = (float(det.anchor[0]), float(det.anchor[1]))
        t._snap_base()
        self._next_id += 1
        return t

    # ---------------- 快照 ----------------
    def snapshot(self, t: TrackedMob, player_pos: Optional[Tuple[float, float]] = None,
                 attack_rect: Optional[Tuple[float, float, float, float]] = None,
                 facing: int = 1, now: Optional[float] = None,
                 rear_rect: Optional[Tuple[float, float, float, float]] = None
                 ) -> MonsterTarget:
        cur = time.perf_counter() if now is None else float(now)
        if player_pos is not None:
            px, py = float(player_pos[0]), float(player_pos[1])
        else:
            # 玩家没定位：旧写法拿怪**自己的**中心当玩家 → `dist` 恒等于 0，
            # 日志和索敌都会读成「怪就踩在脚下」（2026-12-11 实机一局里
            # `[出手] 距0` 40 刀，全是人物丢定位的那几帧）。给 inf：
            # 排序时自然沉底，日志里由 engine 打成 `近?`，不会再伪装成一个距离。
            px, py = float(t.cx), float(t.cy)
        # 判定一律吃 float 锚点（外推后带亚像素），否则每帧取整会把 <0.5px 的
        # 位移全丢掉，框看着在动、距离和盒内外却纹丝不动（用户 2026-12-10 点出）。
        if t.anchor_f is not None:
            ax, ay = t.anchor_f
        elif t.anchor != (0, 0):
            ax, ay = float(t.anchor[0]), float(t.anchor[1])
        else:
            ax, ay = t.cx, t.cy
        dist = (((ax - px) ** 2 + (ay - py) ** 2) ** 0.5
                if player_pos is not None else float("inf"))
        in_range = True
        needs_turn = False
        if attack_rect is not None:
            x0, y0, x1, y1 = attack_rect
            in_range = (x0 <= ax <= x1) and (y0 <= ay <= y1)
            if not in_range and rear_rect is not None:
                rx0, ry0, rx1, ry1 = rear_rect
                needs_turn = (rx0 <= ax <= rx1) and (ry0 <= ay <= ry1)
        return MonsterTarget(
            name=t.name, bbox=t.bbox, center=(int(t.cx), int(t.cy)),
            score=t.score, distance=dist, is_in_attack_range=in_range,
            needs_turn=needs_turn,
            relative_direction="right" if ax >= px else "left",
            track_id=t.track_id, last_update_ts=t.last_update_ts,
            consecutive_full_scan_misses=t.consecutive_full_scan_misses,
            is_fresh_for_attack=t.is_fresh_for_attack(cur),
            mob_id=t.mob_id, anchor=(int(round(ax)), int(round(ay))), hits=t.hits,
        )

    # ---------------- 03 §7 索敌 + 保持 ----------------
    def pick_target(self, tracks: Optional[Sequence[TrackedMob]] = None,
                    player_pos: Optional[Tuple[float, float]] = None,
                    facing: int = 1,
                    attack_rect: Optional[Tuple[float, float, float, float]] = None,
                    rear_rect: Optional[Tuple[float, float, float, float]] = None,
                    require_fresh: bool = True,
                    prefer_facing: bool = True,
                    include_out_of_range: bool = False,
                    now: Optional[float] = None) -> Optional[MonsterTarget]:
        """技能/普攻要打谁。返回 None = 视野里没有可打的目标。

        优先序（03 §7.1）：攻击盒内 > 只需转身 > 距离近。
        **方位一致只在「已经打得到」时算数**（2026-12-03）：盒外要跑过去打的怪
        纯比距离，否则面朝方向远处的怪会把身后更近的那只压下去。
        保持（§7.2）：0.6s 内锁过、且**仍打得到**就继续打它，防单帧抖动来回换目标。
        怪被打死（漏检变陈旧）或自己走出盒 → 立刻解锁换下一只。

        02 §6.2 补充：身后回身盒（rear_rect）命中的目标也算候选，标记
        `needs_turn=True`，优先级低于前盒。战斗层看到它先转身再打。
        没有这一条，身后的怪会被这里直接丢掉，状态机根本不知道它在。

        `include_out_of_range`（2026-12-03）：把「屏幕里有、但都不在两个盒子里」
        的新鲜怪也返回，排序依旧是 盒内 > 只需转身 > 其它。

        为什么必须有这个开关：engine 恒传 `attack_rect`，上面那段过滤会把框外
        目标全部丢掉 → `WorldState.fresh_target()` 只可能是「已经能打」的 →
        `CombatFSM._should_approach()` 第一行 `can_reach()` 就否掉 → **APPROACHING
        变成死代码**。实测表现是「怪就在屏幕里、脚本站着不动」，而空台秒切又因为
        `n_fresh > 0` 不换台，一直耗到 `dwell_max` 8 秒。

        战斗层（engine）传 True，自己用 `is_in_attack_range / needs_turn` 判断要不要
        打、`_should_approach` 判断要不要走；其它调用方保持默认 False，语义不变。
        """
        cur = time.perf_counter() if now is None else float(now)
        pool = list(self.tracks if tracks is None else tracks)
        player_feet = None
        if player_pos is not None:
            try:
                player_feet = float(player_pos[1]) + PLAYER_HALF_H
            except (TypeError, IndexError, ValueError):
                player_feet = None
        cands: List[MonsterTarget] = []
        # 诊断计数（engine 每 0.5s 打一行）。定位「一只都选不到 → 人站着不动」用：
        # pool=视野里全部轨迹数，box/turn=盒内/只需转身，far_same=框外同层，
        # far_cut=被层过滤或默认口径切掉，stale=不新鲜。
        st = {"pool": 0, "box": 0, "turn": 0, "far_same": 0, "far_cut": 0,
              "stale": 0, "dy_min": None}
        for t in pool:
            st["pool"] += 1
            snap = self.snapshot(t, player_pos, attack_rect, facing, cur, rear_rect)
            hittable = snap.is_in_attack_range or snap.needs_turn
            if attack_rect is not None and not hittable:
                if not include_out_of_range:
                    st["far_cut"] += 1
                    continue
                # 框外候补只捞**同层**的（04 §8 跨层怪不追）。
                # 2026-12-03 实测：上层平台的怪被当成次优候补抢走 target，
                # 状态机每帧「进 ATTACKING → can_reach 失败 → 退出」，6 条记录
                # 全是出框、一次没打出去（y 溢出 187~259）。
                # 注意这条只卡**框外**：已经在盒里的纵向上来多少都放行，
                # 免得将来换纵向判定大的技能（around 类 up 可到 350）被误杀。
                if player_feet is not None:
                    feet = mob_feet(t, player_feet)
                    if feet is not None:
                        dy = abs(feet - player_feet)
                        st["dy_min"] = dy if st["dy_min"] is None else min(st["dy_min"], dy)
                        if dy > OUT_OF_RANGE_MAX_DY:
                            st["far_cut"] += 1
                            continue
                st["far_same"] += 1
            elif hittable:
                if snap.is_in_attack_range:
                    st["box"] += 1
                else:
                    st["turn"] += 1
            if require_fresh and not snap.is_fresh_for_attack:
                st["stale"] += 1
                continue
            cands.append(snap)
        st["got"] = len(cands)
        st["hold"] = 0     # 本次是否吃了保持锁（1=沿用上一拍的目标）
        st["drop"] = 0     # 锁未过期但目标已打不到 / 出现更好档 → 提前释放换人
        st["preempt"] = 0  # 锁被「分数明显更高」的新目标顶掉（密度迟滞让位）
        st["pick_d"] = None    # 选中那只的距离 / 在左还是右（实跑核对排序用）
        st["pick_side"] = ""
        st["pick_density"] = None   # 选中那只的邻域密度（核对「有没有往怪堆倾斜」）

        def mark(c: MonsterTarget) -> None:
            st["pick_d"] = float(c.distance)
            st["pick_side"] = c.relative_direction
            st["pick_density"] = int(c.density)

        self.last_pick_stats = st
        if not cands:
            self._locked_id = None
            return None

        # ---- 邻域密度（2026-12-12 用户拍板）
        #
        # **只在这一批候选里数**：`cands` 已经过 require_fresh + 同层 + 平台过滤，
        # 拿全量 `tracks` 数会把尸体和上层平台的怪算进同伴数，密度虚高。
        # 半径用锚点的**画面水平距离**（与 `distance` 同口径，不做坐标换算）。
        # O(n²) 但 n 是「本帧候选数」（实测十来只），比一次 snapshot 便宜得多。
        if self.density_w > 0.0 and self.density_radius > 0.0 and len(cands) > 1:
            _axes = [float(c.anchor[0]) for c in cands]
            _r = self.density_radius
            for _i, _c in enumerate(cands):
                _ax = _axes[_i]
                _c.density = 1 + sum(1 for _j, _bx in enumerate(_axes)
                                     if _j != _i and abs(_bx - _ax) <= _r)

        def _score(c: MonsterTarget) -> float:
            """档内打分：密度折算成「等效负距离」，越大越好。

            `side_pen` 只在**已经打得到**（盒内 / 只需转身）时算 —— 框外要迈步去追，
            走哪边都是走，纯就近最短（2026-12-03 用户实测口径，不变）。
            """
            eff = float(c.distance)
            if prefer_facing and (c.is_in_attack_range or c.needs_turn):
                if c.relative_direction != ("right" if facing >= 0 else "left"):
                    eff += self.side_pen
            return float(c.density) * self.density_w - eff

        # ---- 盒内选边：身后怪明显更多时优先转身（2026-12-14 用户要求）
        #
        # 原来 `reach` 把「前盒」和「只需转身」拆成 0 / 1 两档且是**硬档位** ——
        # 前盒只要有 1 只，身后回身盒里扎堆好几只也永远轮不到，人只会朝怪少的那边砍。
        # 现在先数两边的数量，身后要**多出 2 只**才把档位对调：
        #   · 差 1 只就翻脸，怪一走位（1:2 → 2:1）就来回转身，每次转身都断一套连招；
        #   · 前盒一只都没有（n_front == 0）时不动档位，原排序自然选回身盒那只 ——
        #     不需要额外兜底分支，`prefer_rear` 恒 False 时 rear 档仍是 1 档。
        # 前盒与回身盒**天然互斥**：`snapshot()` 里 `needs_turn` 只在 `not in_range`
        # 时才计算，所以两边直接数，不会有怪被算两次。
        # 数量只统计**新鲜候选**（`cands` 已过 require_fresh + 同层 + 平台过滤），
        # 拿全量 `tracks` 会把尸体和上层平台的怪算进「对面有多少」。
        n_front = sum(1 for c in cands if c.is_in_attack_range)
        n_rear = sum(1 for c in cands if c.needs_turn)
        prefer_rear = (n_front > 0 and n_rear >= n_front + 2)
        if prefer_rear:
            st["rear_win"] = 1
            st["n_front"] = n_front
            st["n_rear"] = n_rear

        def key(c: MonsterTarget):
            # 02 §6.2：能直接打 > 只需转身 > 其它。**这一档永远是第一优先** ——
            # 密度只在同档候选之间分胜负，否则「远处 3 只扎堆」会压过「前盒里 1 只」，
            # 变成明明能打却转头去追，主动造空挥。
            # 唯一的例外是上面那条「身后多 2 只」：此时把两档对调，让转身分支胜出。
            if c.is_in_attack_range:
                reach = 1 if prefer_rear else 0
            elif c.needs_turn:
                reach = 0 if prefer_rear else 1
            else:
                reach = 2
            return (reach, -_score(c))

        best = min(cands, key=key)

        # Hold Latch（§7.2）：上一拍锁的那只还在、还打得到，就继续打它。
        #
        # 2026-12-12 加了两条让位规则（密度选怪之后必须有，否则会左右横跳）：
        #   · **升级让位**：锁的那只还在框外，而这一拍出现了盒内 / 可转身的目标
        #     → 立刻换（原来是「框外候补一律重排」，现在只在有更好档时才让）。
        #   · **分数让位**：同档内，新目标要拉开 `density_margin × density_w`
        #     才允许顶掉锁 —— 两边数量接近时，怪走两步密度就翻，不加门槛人会在
        #     平台中间改方向；加了门槛，同档候选基本不会互相抢。
        # 死怪/失踪不用管：cands 已滤过 require_fresh，轨迹被回收的上一步就清了
        # `_locked_id`，这里循环进不去，自然落到 `best`。
        margin = self.density_margin * self.density_w
        if self._locked_id is not None and cur < self._locked_until:
            for c in cands:
                if c.track_id != self._locked_id:
                    continue
                if (not (c.is_in_attack_range or c.needs_turn)
                        and (best.is_in_attack_range or best.needs_turn)):
                    st["drop"] = 1
                    break
                # **档位逆转让位**（2026-12-14）：身后怪已经多到把档位对调，
                # 锁着的前盒那只必须让出来。不能指望下面的「分数让位」——
                # `_score()` 里身后目标恒吃 `side_pen +150`，rear 的分数永远
                # 低于前盒，`preempt` 这条路走不通；不加这条，转身要等锁过期
                # （`hold_sec`）才发生，等于改了 key 也没用。
                if prefer_rear and c.is_in_attack_range and best.needs_turn:
                    st["drop"] = 1
                    break
                if (best.track_id != c.track_id
                        and not (c.is_in_attack_range and not best.is_in_attack_range)
                        and _score(best) > _score(c) + margin):
                    st["preempt"] = 1
                    break
                st["hold"] = 1
                mark(c)
                return c

        mark(best)
        if best.track_id != self._locked_id:
            self._locked_id = best.track_id
            self._locked_until = cur + self.hold_sec
        return best

    # ---------------- 其它 ----------------
    def reset(self) -> None:
        self.tracks.clear()
        self._next_id = 1
        self._last_ts = None
        self._locked_id = None
        self._locked_until = 0.0
        self._dt_avg = None
        self._buf = self.buffer_sec

    def fresh_tracks(self, now: Optional[float] = None) -> List[TrackedMob]:
        return [t for t in self.tracks if t.is_fresh_for_attack(now)]

    def describe(self) -> str:
        s = self.stats
        return ("轨迹 %d（关联 %s 新生 %s 回收 %s）| dt %.0fms | 门限 %.0fpx 缓冲 %.2fs%s"
                % (s.get("tracks", len(self.tracks)), s.get("matched", "-"),
                   s.get("born", "-"), s.get("dropped", "-"),
                   s.get("dt", 0.0) * 1000, self.assoc_dist,
                   s.get("buffer", self.buffer_sec),
                   "（自适应）" if self.buffer_adaptive else ""))
