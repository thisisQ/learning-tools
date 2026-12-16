# -*- coding: utf-8 -*-
"""L4 战斗状态机 + 平台巡航（05 §2 / §3 / §5 / §6）。

三层结构（文档 §1）：
    CombatFSM       全局战斗生命周期（巡逻 / 逼近 / 攻击 / 拾取 / 脱困）
    PlatformPatrolFSM  单图多平台巡航的边调度与验证
    MotionController   物理微动作（在 core/motion.py，这里只调）

设计约定
1. **这一层不发任何按键**，全部经 `MotionController`；所以拿假驱动就能整条流程单测。
2. **世界状态由外部喂**（`snapshot` 回调返回 `WorldState`）。状态机自己绝不抓屏、
   不做识别，这样视觉线程（10fps）和战斗线程（40Hz）互不阻塞（§8.1）。
3. **所有等待都有上限**：任何一步卡住都必须退回上层，不允许在 tick 里死等。
4. `LOOTING` 只有状态壳。掉落物识别在 02/03 里都没有，硬做会造出一个永远猜错
   坐标的状态；等掉落物检测有了再填。默认 `loot_enabled=False`，永远不进这个状态。
"""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .topology import PlatformEdge, TopologyGraph

# 同平台判定：怪物**脚底**与人物**脚底**的 Y 差在它以内，算同一层（跨层怪不追，04 §8）。
#
# 2026-12-03 从「身体中心 + 70px」改成「脚底 + 40px」。中心口径在相邻平台间会撞车：
# 射手训练场 P1(y=215) / P2(y=150) 落差只有 65，而怪物框高度从 34（蜗牛）到 100+（BOSS）
# 不等 —— 矮怪中心只比脚底高 17，高怪高 50，同一条阈值对两类怪给出相反的结论。
# 脚底口径下同层恒 ≈0、跨层恒等于落差，与怪物体型无关。
_SAME_FLOOR_DY = 40.0

# 人物身体中心到脚底的距离 = 02 的 char_h/2（char_h=55 → 27.5）。
# 注意 `WorldState.player_xy` 是**身体中心**，不是脚底。
_PLAYER_HALF_H = 27.5

# 脱困「背离怪」的最小水平间距（2026-12-12）：怪锚点与人物中心 x 差小于它，
# 说明怪几乎贴脸（或锚点退化到中心重合），左右已经分不出来 —— 这时不猜方向，
# 退回随机一侧（一级脱困后面本来就要随机跳一下换高度）。
_FLEE_MIN_DX = 8.0


# ---- 长按连击（2026-12-12，文档外补丁，用户拍板 4）-----------------------
# 05 §5.2 只写了「瞬时 tap 攻击」。hold 是 2026-12-12 加的路径，**2026-12-14 起
# tap 已整个删除，只剩 hold 一条**（用户拍板：拟人优先 —— 真人打怪就是按住不放）。
#
# 为什么值得做：删掉的那套 tap 要自己猜技能后摇（`attack_delay` 0.35），
# 换武器/攻速变化就失效，而且每 0.35s 敲一下键本身就不像人。hold 把节奏交还
# 客户端，脚本侧 0ms 干预，也不再需要知道任何攻速参数。
#
# **前提已实机验证**（2026-12-12 探针，`tools/probe_hold_attack.py`）：
#   按住 1.9s、只发 1 条 KD → 挥 3 刀（0.63s/刀）
#   按住 3.0s、发 7 条 KD   → 挥 4 刀（0.75s/刀）
# 补键数量几乎不影响节奏 → 客户端确实认「按住」会自己连击，前提成立。
# 已知代价：0.63~0.75s/刀 比 tap 的 0.36~0.44s 慢 40~70%，用户明确接受。

# 续命周期**默认值**（配置项 `combat.hold_refresh_sec`）。固件 `code.py:WATCHDOG = 2.0`，
# 超过 2s 没收到任何命令就对所有按下的键 `release_all()`。**必须与 core/motion.py 的
# `_REFRESH_SEC` 保持一致**（那里走位/爬绳/滑绳三处都用它续命），否则同一个固件两套
# 节奏，改一处忘另一处最难查。
_ATK_REFRESH_SEC = 0.45

# 长按模式下「连续多少拍不在盒里」才允许退态**默认值**（配置项 `combat.hold_miss_frames`）。
# 40Hz → 1 拍 = 25ms。**默认 2 = 兜住单帧抖动**（2026-12-14 用户拍板）。
# 原来是 1（当拍就松，2026-12-12 定的「怪死/盒内无怪立即松开」），但实机 60s 汇总里
# `缺帧退态` 26~45 次/分钟、`出盒` 30~43 次/分钟 —— 攻击态平均活不过 1 秒，全是
# 单帧抖动造成的断按。怪真死也只是多按 50ms，看不出。
_ATK_MISS_N = 2

# 起手保护窗**默认值**（配置项 `combat.hold_protect_sec`）。0 = 不做保护，与
# `_ATK_MISS_N = 2` 的抗抖口径一致；只有把 miss 调大、又想额外防起手首帧锚点
# 微抖时才设 0.10~0.12。
_ATK_PROTECT_SEC = 0.0

# 「值不值得走过去」的平台边界余量（04 §8 同层才追）。
#
# 2026-12-03 删掉原来 `_should_approach` 里 `distance > 420` 的硬上限：那是**画面
# 像素距离**，同一条平台另一头（500~1000px）的怪同层却被判「太远」→ 脚本只追身边
# 420px 内的，远处站着不动。改成用**平台世界坐标范围**卡：怪的世界 x 落在当前平台
# [x_min-余量, x_max+余量] 内才追。
# 余量 60 ≈ 4 格：怪站在平台边缘时检测框中心会略偏出边界，卡死会漏打。
#
# **2026-12-12 改 60 → 0**（用户拍板）：那 60px 放出去的正是「脚不在台面上、半悬空」
# 的怪，脚本追过去就停在台端 —— 而台端现在整段是 `hold_edge_break` 的红区，正好是
# 「追到边缘被撞下去」的那条路。只追脚踩在台面上的怪，从根上少掉一种情形。
# 代价：台外那几只不再主动追（以前能追到也是靠悬空判定位，本来就不稳）。
# 追怪时允许怪中心超出平台边界多少（世界 px）。0 = 中心偏出 1px 就不追，
# 台边怪只要有半个身子探出去就永远够不着。10 覆盖半个身位（身体框 38 宽）。
APPROACH_PLATFORM_MARGIN = 10.0

# 扫屏走位的中断闸门里，「同层有没有可追目标」这一问隔多久重算一次。
#
# `walk_to_x` 每 10ms 轮询一次 interrupt，而 `_should_approach` 要过 fresh_target
# + platform_of + platform_bounds 三道（platform_of 不是纯读字段）。视觉本身只有
# 12fps（80ms 一帧），按这一帧率问已经不落后；40Hz 去问纯属浪费。
_APPROACH_POLL_SEC = 0.08

# 逼近走位让行闸门的内缩量（2026-12-13，用户拍的方案）：
#
# 原来 `_t_approach` 直接挂 `interrupt_check`（= `can_hit` = `in_box_now()`），
# 怪一旦擦到攻击盒外沿就立刻松手进 ATTACKING，人实际停在距怪 ≈94px 处，
# `approach_stop=60` 从来没机会生效。实机指纹（17:26 段 60s 统计）：
# `起手16 / 出盒16` = 100%，`[打击] 出框 溢出 x=0~8`、`[走位] 距怪 p50=94px`、
# 让行中断 125/126 = 99.2% 累计 74.2s。怪往外挪 1~8px 就出框，退出重进循环。
#
# 内缩 9px 让打断点落到 ≈86px（仍留 9px 余量），人离怪再远一点，接触伤害会降。
# 代价要说清：余量从 19px 缩到 9px，怪稍微后撤/晃动就更容易出框，`[打击] 出框`
# 这条数**可能会回升** —— 那是几何必然，不是内缩失效。
_APPROACH_INSET = 9.0

# 扫屏途中「因远目标打断」的冷却（2026-12-13）。
#
# `_walk_interrupt` 第 2 级闸门（同层有可追目标就回头）**不设距离上限** —— 这是
# 用户 2026-12-03 明确要的（远的同平台怪也要追，原来 420px 上限全挡掉了）。
# 但实机 17:40 段出现「扫屏刚起步 20px 就被掐断、3 秒内掉头两次」
# （`[扫] 打断扫屏：同层有可追目标（近391px/316px）`，同时 `[走位] 目标+45 实到+65
# 差-20 | 0.26s 让行中断`）。加距离门槛会把你 12-03 的设定顶掉，所以改成**时间冷却**：
# 同一次扫屏里因远目标打断后 2s 内不再打断，让这一小步 `sweep_step`（150px ≈ 2s）
# 走完再交还状态机。**盒内让行（第 1 级）不过这道冷却**，身边有怪照样立刻停。
_SWEEP_INT_CD = 2.0


class _StopAny:
    """把多个停止源合成一个 `is_set()` 对象。

    用途：走位闭环只认一个 `stop_event`，但这里有两个来源 —— 视觉线程的整体停止
    （05 §8 `stop_ev`）和**运行中改战斗计划**（用户 2026-12-02 要的热切换）。
    后者必须能打断正在走的这一段，否则回位 timeout 最长 20s，点「确定」等于没反应。
    """

    __slots__ = ("evs",)

    def __init__(self, *evs) -> None:
        self.evs = tuple(e for e in evs if e is not None)

    def is_set(self) -> bool:
        return any(bool(e.is_set()) for e in self.evs)

    def wait(self, timeout: Optional[float] = None) -> bool:
        """等任一事件置位，最多 timeout 秒。返回是否已置位。

        为什么要这个方法（2026-12-10）：失焦暂停时 `stop_event` 是置位的，
        `walk_to_x` 会 0.00s 返回 False，而 `goto_platform` 的重试循环原来
        「失败就立刻 continue」→ 1 秒刷 4 次「第1/9段 CLIMB_UP」，日志爆掉、
        CPU 空转。有了 wait() 就能「等 0.3s，但如果期间被要求停止就立刻返回」。
        """
        if timeout is None:
            while not self.is_set():
                time.sleep(0.02)
            return True
        t_end = time.time() + float(timeout)
        while time.time() < t_end:
            if self.is_set():
                return True
            time.sleep(0.02)
        return self.is_set()



def anchor_of(t) -> Tuple[float, float]:
    """怪锚点（判定用的那个点），`(0,0)` 是 tracker 的「没有锚点」哨兵 → 退回中心。

    2026-12-11 抽出来，让 `WorldState.in_box_now()`、`_gap_of()`、`_log_no_reach()`
    三处**同一个取点口径**。之前这三处各写一遍 `getattr(t, "anchor") or center`，
    写法还略有差别（有的判 None、有的判 (0,0)），日志对不上就是这么来的。
    """
    a = getattr(t, "anchor", None)
    if a is None or len(a) < 2 or (int(a[0]) == 0 and int(a[1]) == 0):
        a = getattr(t, "center", (0, 0))
    try:
        return (float(a[0]), float(a[1]))
    except (TypeError, IndexError, ValueError):
        return (0.0, 0.0)


def rect_gap(rect, ax: float, ay: float) -> Tuple[float, float]:
    """锚点相对一个盒子的溢出量 (dx, dy)；盒内是 (0, 0)。"""
    if not rect:
        return (-1.0, -1.0)
    x0, y0, x1, y1 = [float(v) for v in rect]
    return (max(x0 - ax, ax - x1, 0.0), max(y0 - ay, ay - y1, 0.0))


def to_rect(box) -> Optional[Tuple[float, float, float, float]]:
    """`(x, y, w, h)` → `(x0, y0, x1, y1)`。

    02 的 `MainViewResult.attack_box` 是**宽高**格式（实测 `(636,267,280,280)`），
    而 tracker 的 `attack_rect` 要**四角**格式（`x0<=ax<=x1`）。两者混用不会报错，
    只会让判定恒为假 → 永远"视野里没有可打目标"，静默丢掉整条锁敌链。

    这里**不做格式猜测**：拿后两个分量和 x/y 比大小去判断是判不出来的 ——
    人物走到屏幕左侧时 `x0=60 / w=280`，`w > x0`，任何启发式都会误判。
    所以本函数的入参一律当宽高，要给四角就直接传四角、别过这个函数。
    """
    if box is None:
        return None
    x, y, w, h = [float(v) for v in box]
    return (x, y, x + w, y + h)


class BotState(Enum):
    """05 §2.1。"""
    IDLE = "空闲"
    PATROLLING = "巡逻中"
    APPROACHING = "靠近怪物"
    ATTACKING = "攻击歼灭"
    LOOTING = "拾取物品"
    UNSTUCK = "卡死脱困"
    ATTACK_ONLY_WAIT = "仅攻击待命"


class PatrolPhase(Enum):
    """05 §2.2。"""
    OBSERVE = "观察"
    PLAN = "规划"
    EXECUTE = "执行"
    VERIFY = "验证"
    RECOVER = "恢复"
    ARRIVED = "到位"
    POSITIONING = "站位"
    DWELLING = "驻留"


# 换层（跨平台移动）相关阶段：这些阶段里**不允许被同层远怪拉走**（2026-12-13）。
#
# 实机证据：抓绳失败退回 `RECOVER → PLAN` 后，下一拍 `_t_patrol` 的
# `_should_approach` 不限距离（用户 2026-12-03 定的「远的同平台怪也要追」），
# 直接把正在换层的人拉去追同层远怪，换层就此搁置；`_execute` 被让行打断后
# （日志 `重试本段 N/2`）phase 停在 `EXECUTE`，同样被截胡。
#
# **不含 POSITIONING / DWELLING / ARRIVED / OBSERVE**：扫屏和驻留阶段
# 「同层有怪就回头」是 2026-12-03 的明确诉求，必须原样保留。
_TRANSIT_PHASES = (PatrolPhase.PLAN, PatrolPhase.EXECUTE,
                   PatrolPhase.VERIFY, PatrolPhase.RECOVER)

# 全图换层「落地见怪中止」同一目标站的连续次数上限（2026-12-13 用户定）。
# 满 2 次就免疫本趟、直接换走：13h 那轮换台 4 次被中止 4 次，60s 一次，
# 时间窗冷却（5s）抓不到，只能按次数熔断。
_ABORT_MAX = 2


@dataclass
class WorldState:
    """一帧的世界快照。字段全部来自视觉层，状态机只读。"""
    now: float = 0.0
    player_xy: Optional[Tuple[float, float]] = None      # 画面坐标（走位用）
    world_pos: Optional[Tuple[float, float]] = None      # 世界坐标（判卡死/找平台）
    player_found: bool = False
    facing: int = 1                                       # 1 右 / -1 左
    # 视觉**确认过**的朝向（1 右 / -1 左 / 0 视觉还没确认过任何方向）。
    # 与 `facing` 分开的原因：`facing` 初值是 1（右），视觉哑火时会一直停在 1，
    # 拿它当「视觉说人在右边」用，朝左打怪就会被误判成「转身被吞」→ 白断招。
    # 来源是 `FacingEngine.vis_sure`（过了 visual_stable 批才写，None → 0）。
    facing_vis: int = 0
    attack_rect: Optional[Tuple[float, float, float, float]] = None
    # 身后回身盒（02 §6.2）：`needs_turn` 的几何依据。
    # 2026-12-11 加进来是为了让「能不能打」只有一个公式 —— 之前
    # `is_in_attack_range` / `needs_turn` 是视觉线程 0.3s 前算死的 bool，
    # 而 `[打击] 出框` 日志是战斗线程现算溢出，两处口径不同源，日志才会出现
    # 「距 102」和「溢出 275」同屏自相矛盾（打完之后怪早就不在原地了）。
    rear_rect: Optional[Tuple[float, float, float, float]] = None
    target: Optional[object] = None                       # tracker.MonsterTarget
    platform_id: Optional[int] = None                     # 已知当前平台就填
    grounded: bool = True
    # 视觉层已经把这一帧吸附到「绳」上（WorldPos.snap == "ladder"）。
    # 抓绳/爬绳的起手判据要用它，不能只看 x 距离：站在台面上、或者刚走到绳底
    # 还没起跳时，x 也可能落在绳轴附近，那两种情况下按 up/down 都不会动。
    climbing: bool = False
    # 黄点高出脚底的世界像素（WorldCoord.bias_world）。动作层拿它把「台面 y」
    # 折算成黄点口径，否则 climb_ladder 的下绳/翻越验收恒差一个 bias
    # （遗迹之墓4 实测 51，见 2026-12-10 的下绳假失败）。
    bias: float = 0.0
    # 底部状态栏的填充比例 0~1（2026-12-12 新增，自动回血用）。
    # **None = 这一拍读不到**（ROI 失配 / 加载黑屏 / 角色死亡 / 受击闪白），
    # 与 0.0 完全不同：0.0 会让「血空了」成立就去喝药，None 必须不动作。
    # 来源是 `core.hpbar.BarReader`（已做 5 帧中位数滤波，扛得住低血闪烁）。
    hp_pct: Optional[float] = None
    mp_pct: Optional[float] = None

    # ---- 便捷判定
    def fresh_target(self):
        t = self.target
        if t is None:
            return None
        return t if bool(getattr(t, "is_fresh_for_attack", False)) else None

    def in_attack_range(self) -> bool:
        t = self.fresh_target()
        return bool(t is not None and getattr(t, "is_in_attack_range", False))

    def needs_turn(self) -> bool:
        """02 §6.2：不在前盒，但转身就能打到。"""
        t = self.fresh_target()
        if t is None:
            return False
        return bool(getattr(t, "needs_turn", False)
                    and not getattr(t, "is_in_attack_range", False))

    def can_reach(self) -> bool:
        """能打（含「转身就能打」）。状态机的「进入攻击」入口统一用这个。"""
        return self.in_box_now()

    def in_box_now(self, t=None, inset: float = 0.0) -> bool:
        """**当拍**用锚点算它落不落在前盒 / 回身盒里。

        为什么不能用 `target.is_in_attack_range` / `needs_turn` 那两个 bool：
        它们是 `tracker.pick_target()` 在**视觉线程**里算的，检测一批 50~240ms、
        战斗 tick 40Hz —— 一次判定会被同一份冻结的 ws 复读好几拍，而且
        `[打击] 出框` 那条日志是拿当拍锚点现算的，两套口径必然打架。
        现在两边都走这里：`can_reach()` = `in_box_now()`、`_gap_of()` 也按同样
        两个盒取溢出，日志不再出现「距 102 / 溢出 275」。

        **玩家没定位 = 没有真盒子 = 一律打不了**（2026-12-11，实测挖出来的）：
        人物识别丢定位的那一帧，engine 拿不到 `res.player_pos`，`attack_box` 也是
        `None`，于是 `attack_rect/rear_rect` 双双为空 —— 而下面那条「都为空就退回
        冻结 bool」的兜底本来是给离线单测留的，在真机上就变成「人丢了照样挥刀」。
        更糟的是 `tracker.snapshot()` 当时把玩家坐标取成怪自己的中心 → `距0`、
        朝向恒 `right`，日志里就是 `[出手] 距0 无盒 溢出x-1 y-1 朝右`。
        一局 377 刀里这种 40 刀（10.6%），全在人物丢失的那几秒。宁可等定位。

        判据用 `player_xy is None` 而不是 `not player_found`：后者默认 False，
        会拦到「只传 player_xy、没显式传 player_found」的离线老用例。
        `attack_rect` / `rear_rect` 都没给时（离线自测的老用例）退回 bool 字段，
        语义不变。`t` 不传就取 `fresh_target()`。

        `inset`（2026-12-13）：把盒子**只在 X 方向、只从远离玩家中心的那一侧**往里收，
        用于逼近走位的让行闸门（见 `_approach_interrupt`）。**Y 方向一概不收**。

        为什么不能两侧对称缩（原来那版就是错的）：前盒是 `[px, px+95]`，它的
        `r[0]` 正好是玩家中心那一侧，两侧各缩 18 就变成 `[px+18, px+77]` ——
        人脚下 `[px-18, px+18]` 这 36px 成了判 False 的盲区。`walk_to_x` 是阻塞的、
        interrupt 每 10ms 才问一次，盲区里刹不住车就会直接顶到怪身上吃接触伤害。
        现在按 `px` 判哪边是外沿：外沿才缩，靠 px 的那侧原样保留。
        窄盒（回身盒）还要防缩成空盒：单侧最多吃自身宽度的 35%。
        """
        if self.player_xy is None:
            return False
        if t is None:
            t = self.fresh_target()
        if t is None:
            return False
        rects = [r for r in (self.attack_rect, self.rear_rect) if r]
        if not rects:
            return bool(getattr(t, "is_in_attack_range", False)
                        or getattr(t, "needs_turn", False))
        px = float(self.player_xy[0])
        ax, ay = anchor_of(t)
        _ins = float(inset)
        for r in rects:
            x0, y0, x1, y1 = float(r[0]), float(r[1]), float(r[2]), float(r[3])
            if _ins > 0.0:
                _ex = min(_ins, max(0.0, (x1 - x0) * 0.35))
                if x0 < px - 1.0:              # 左外沿（回身盒远端）才缩
                    x0 = min(px, x0 + _ex)
                if x1 > px + 1.0:              # 右外沿（前盒远端）才缩
                    x1 = max(px, x1 - _ex)
            if x0 <= ax <= x1 and y0 <= ay <= y1:
                return True
        return False


# --------------------------------------------------------------------------- 巡航
class PlatformPatrolFSM:
    """05 §2.2。沿着用户勾选的平台循环走，边走边验证。"""

    def __init__(self, owner: "CombatFSM", topo: Optional[TopologyGraph] = None,
                 cfg: Optional[dict] = None, log=None) -> None:
        c = (cfg or {}) if isinstance(cfg, dict) else {}
        pa = dict(c.get("patrol") or {})
        self.owner = owner
        self.topo = topo
        self.log = log or (lambda m: None)
        self.verify_sec = tuple(pa.get("verify_sec", [0.2, 0.4]))
        # 05 §2.2 原文是「驻留 3~8 秒」。用户 2026-12-02 拆成两条出口：
        #   · 空台秒切：视野连续 empty_sec 无新鲜怪就立刻换站（原来随机停 3~8s，
        #     空台照样罚站，全图清台效率被拖死）；
        #   · 超时兜底：看得见怪 / 判据没稳时最多等到 dwell_max，防一只卡角怪
        #     把整轮巡逻拖住。
        # 0.35 → 0.9（2026-12-12 实机）：0.35s 只有 5 拍，坐标/层判定抖一两拍
        # 把同层怪整批切掉（`[锁]` 里 切0 与 切8 相邻两拍互翻）就够判「本台已空」，
        # 表现是「刚上去打两只又跑了」。全图 24 个台每台多等 0.55s ≈ 一轮 13s，
        # 这个代价换「不误判空台」是值的；真空台仍由 dwell_max 兜底。
        self.empty_sec = float(pa.get("empty_sec", 0.9))
        self.dwell_max = float(pa.get("dwell_max", 8.0))
        # 扫屏：宽台刚上去只看得见半边。先走向「离自己远的那一端」把整条台过一遍，
        # 再回中心驻留（05 §2.2 要求的「中部驻留点」这段实现原来是空的）。
        # 刻意不判「平台是否比屏幕宽」：那需要画面px:世界px 的比例，全项目没有标定值，
        # 加一个猜的常数比不加更危险。一律走向远端，窄台只是多走几十 px。
        self.sweep_min_w = float(pa.get("sweep_min_w", 320.0))
        self.sweep_edge = float(pa.get("sweep_edge", 40.0))
        self.sweep_tol = float(pa.get("sweep_tol", 18.0))
        self.sweep_step = float(pa.get("sweep_step", 150.0))
        # 扫屏范围是否收缩到本台静态刷怪带（2026-12-13，默认关，见 config.py 注释）
        self.sweep_use_spawns = bool(pa.get("sweep_use_spawns", False))
        # 驻留时长按静态刷怪点数分档（2026-12-13 用户拍板 12 / 8 / 6）
        _sd = dict(pa.get("spawn_dwell") or {})
        self.dwell_high_n = int(_sd.get("high_n", 8))
        self.dwell_high = float(_sd.get("high", 12.0))
        self.dwell_low_n = int(_sd.get("low_n", 1))
        self.dwell_low = float(_sd.get("low", 6.0))
        # 中档 = `dwell_max`，不再单独配一个值（避免又一个「双源」：12-13 刚踩过
        # `empty_sec` 那个坑 —— 默认表与模块兜底各写一份，改一处等于没改）
        self.dwell_mid = float(_sd.get("mid", self.dwell_max))
        self.stops: List[int] = [int(v) for v in (pa.get("platforms") or [])]
        # 起点对齐（2026-12-12 用户）：`full` 的站点按 (y, x_min) 排，y 越小越靠上，
        # 所以 stops[0] 恒为**最顶层**。从底层启动时会先跨半张图奔顶层，而
        # `_run_edge` 又刻意锁死不打断（防跨层抽搐），路上怪一只不打 —— 表现是
        # 「启动后闷头跑图，脚下这层的怪全留着」。
        # 改成：第一拍知道自己在哪块台之后，把站点环**旋转**到当前平台，先把脚下
        # 这层清完再按原顺序往下走。只旋转不改顺序，闭环仍是一条完整环。
        self._aligned = False
        # DOWN_JUMP 遇绳改道（2026-12-10 为 P31/L8「绳顶贴着台面」地形加的保护）：
        #   True  = 本台只要有穿下去的绳就改走绳（旧行为）
        #   False = 只有**没有**明确下跳落点区间（tx is None）时才走绳
        # 2026-12-12 用户按 full 实机选了 False：宽台之间能下跳的被强制绕去爬绳，
        # 而爬绳本身还常失败（幅度 73/78 对不上 135~189），绕路比下跳更贵。
        # **代价**：P16→P15、P15→P11 这两条边（绳顶 1888/2007，贴台面 +12/-4）
        # 会从「走绳」变回「下跳」—— 正是旧注释警告的地形。实机若在这两处掉下去
        # 或卡住，把 `patrol.down_rope_always` 设回 true 即可退回去。
        self.down_rope_always = bool(pa.get("down_rope_always", False))
        # 01 §7.1 标准移速 v_max = 125px/s @100%。04 §5.1 的 A* 启发元也用同一个值。
        # 只用于给 walk_to_x 推 timeout（05 §4.1 只给了默认值，没给按距离的算法）。
        self.walk_speed = float(dict(c.get("pathfind") or {}).get("walk_speed", 70.0))

        self.phase = PatrolPhase.OBSERVE
        self.cur: Optional[int] = None           # 当前所在平台
        self.idx = 0                             # 下一站下标
        self.edges: List[PlatformEdge] = []      # 当前这一段的路
        self.ei = 0
        self.fails: Dict[Tuple[int, int, str], int] = {}
        self.dwell_until = 0.0
        self._dwell_cur = self.dwell_max               # 本台实际用的驻留上限（按 sp 分档）
        self._empty_since: Optional[float] = None   # 视野连续无怪的起点（空台秒切）
        self._sweep_leg = 0                          # 0=去远端 1=回中心
        self._sweep_x: Optional[float] = None        # 当前这一段的目标世界 x
        # 单站端到端扫屏的方向（+1 往右端 / -1 往左端）。多站模式不用它。
        # 只在「还没定方向」时算一次，否则人一过中线就翻向，中间来回横跳。
        self._sweep_dir: Optional[int] = None
        # 扫屏走位中断闸门的两个时间戳：下一次允许重算「同层可追」的时刻 / 上次打日志
        self._appr_next = 0.0
        self._appr_log = 0.0
        # 「因远目标打断扫屏」的上次时间（`_SWEEP_INT_CD` 冷却，2026-12-13）
        self._sweep_int_ts = 0.0
        self._last_edge: Optional[PlatformEdge] = None
        self._last_ok = False
        # 本段重试计数（2026-12-13）：走位被让行/暂停打断时不记边失败，回 EXECUTE
        # 重试同一段；但**必须有上限** —— 若每次都「看着到位实则过不了线」，
        # 无上限重试就是死循环。连续超限才落到正常的边失败记账。
        self.edge_retry_max = int(pa.get("edge_retry_max", 4))
        self._retry_n = 0
        # 全图换层「落地见怪中止」的熔断计数（2026-12-13）：同一 target_pid 连续
        # 中止满 2 次就免疫本趟，直接换走。13h 那轮换台 4 次被自己的中止逻辑掐掉
        # 4 次、5 分钟没离开出发层 —— 出发层免疫（见 _abort_transit_for_mob）
        # 是第一道闸，这是第二道：万一出发层判据失效，也不会无限仰卧起坐。
        self._abort_n = 0
        self._abort_tgt: Optional[int] = None
        # 起跳前「还没过线」的单侧容差（世界 px）。24 ≈ 1.5 格的量化误差，
        # 小地图 1px 就是 16px 世界，取 16 会把自己判不出来。
        self.takeoff_land_tol = float(pa.get("takeoff_land_tol", 24.0))
        self.legs_done = 0

    # ---------------------------------------------------------------- 入口
    def reset(self, stops: Optional[Sequence[int]] = None) -> None:
        if stops is not None:
            self.stops = [int(v) for v in stops]
        self.phase = PatrolPhase.OBSERVE
        self.cur = None
        self.idx = 0
        self.edges = []
        self.ei = 0
        self.fails.clear()
        self.dwell_until = 0.0
        self._dwell_cur = self.dwell_max
        self._empty_since = None
        self._sweep_leg = 0
        self._sweep_x = None
        self._sweep_dir = None
        self._aligned = False
        self._retry_n = 0
        self._abort_n = 0
        self._abort_tgt = None

    @property
    def target_pid(self) -> Optional[int]:
        if not self.stops:
            return None
        return self.stops[self.idx % len(self.stops)]

    def tick(self, ws: WorldState) -> PatrolPhase:
        fn = {
            PatrolPhase.OBSERVE: self._observe,
            PatrolPhase.PLAN: self._plan,
            PatrolPhase.EXECUTE: self._execute,
            PatrolPhase.VERIFY: self._verify,
            PatrolPhase.RECOVER: self._recover,
            PatrolPhase.ARRIVED: self._arrived,
            PatrolPhase.POSITIONING: self._positioning,
            PatrolPhase.DWELLING: self._dwelling,
        }[self.phase]
        return fn(ws)

    # ---------------------------------------------------------------- 各相
    def _observe(self, ws: WorldState) -> PatrolPhase:
        pid = self.owner.platform_of(ws)
        if pid is None:
            return PatrolPhase.OBSERVE          # 定不到位，下一 tick 再来
        self.cur = pid
        if not self.stops:
            return PatrolPhase.OBSERVE
        self._align_start(pid)
        if pid == self.target_pid:
            self.phase = PatrolPhase.ARRIVED
        else:
            self.phase = PatrolPhase.PLAN
        return self.phase

    def _align_start(self, pid: int) -> None:
        """启动第一拍把站点环旋转到当前平台（见 `__init__` 的 `_aligned`）。

        只做一次：对齐之后 `idx` 从 0 起沿着**原顺序**往下走，闭环结构不变 ——
        旋转一个环不改变环上的先后关系，只是在当前平台处剪开。
        当前平台不在站点集合里（`pick` 模式勾了别处）时按 y 找最近的站，
        拿不到节点就放弃对齐，退回原来的「直奔 stops[0]」。
        """
        if self._aligned or len(self.stops) < 2:
            self._aligned = True
            return
        self._aligned = True
        k = 0
        if pid in self.stops:
            k = self.stops.index(pid)
        else:
            node = self.owner.platform_node(pid)
            if node is None:
                return
            best = None
            for i, sid in enumerate(self.stops):
                n = self.owner.platform_node(sid)
                if n is None:
                    continue
                d = abs(float(n.y) - float(node.y))
                if best is None or d < best[0]:
                    best = (d, i)
            if best is None:
                return
            k = best[1]
        if k:
            self.stops = self.stops[k:] + self.stops[:k]
            self.idx = 0
            self.log("[巡航] 起点对齐 P%d（原序第 %d 站），先清本层再往下走"
                     % (int(pid), k + 1))

    def _plan(self, ws: WorldState) -> PatrolPhase:
        if self.topo is None or self.cur is None or self.target_pid is None:
            self.phase = PatrolPhase.OBSERVE
            return self.phase
        if self.cur == self.target_pid:
            self.phase = PatrolPhase.ARRIVED
            return self.phase
        path = self.topo.find_path(self.cur, self.target_pid,
                                   extra_cost=self.owner.edge_penalty)
        if not path:
            # 不可达或已在目标上：这一站跳过，否则会原地空转
            self.log("[巡航] P%s → P%s 无路可走，跳过这一站"
                     % (self.cur, self.target_pid))
            self.idx += 1
            self.phase = PatrolPhase.OBSERVE
            return self.phase
        self.edges = list(path)
        self.ei = 0
        # 新路径，上一趟的边立刻作废（2026-12-13）：`_abort_transit_for_mob` 用
        # `_last_edge.from_id` 判「这一段从哪起跳」，不清的话 PLAN 阶段会拿上一趟
        # 的旧 from_id 当出发层，「出发层免疫」直接失效。_recover 已经用过它了
        # （记失败），这里清掉不影响记账。
        self._last_edge = None
        self.phase = PatrolPhase.EXECUTE
        return self.phase

    def _execute(self, ws: WorldState) -> PatrolPhase:
        if self.ei >= len(self.edges):
            self.phase = PatrolPhase.ARRIVED
            return self.phase
        e = self.edges[self.ei]
        self._last_edge = e
        ok = self._run_edge(e, ws)
        if ok is None:
            # 本段**没走成也没动**（让行 / 暂停失焦打断）：与地形无关，不记边失败，
            # 原地重试同一段。
            # 让行中断（2026-12-13）：盒里有怪停下清怪属正常，**不消耗地形重试次数** ——
            # 一条长平台上连着几只怪，每次打断都扣一次 edge_retry_max 会把好边判失败。
            # 其余（被停止 / 没坐标）仍受 edge_retry_max 约束，否则「每次都差几 px
            # 过不了线」会在这个分支里死循环。
            why = self._walk_fail_text()
            if why.startswith("让行中断"):
                self.phase = PatrolPhase.EXECUTE
                return self.phase
            self._retry_n += 1
            if self._retry_n <= self.edge_retry_max:
                self._hold_or_log("edge_retry",
                                  "[巡航] %s P%s→P%s 被打断（%s），重试本段 %d/%d"
                                  % (e.action, e.from_id, e.to_id,
                                     why, self._retry_n,
                                     self.edge_retry_max), 2.0)
                self.phase = PatrolPhase.EXECUTE
                return self.phase
            self.log("[巡航] %s P%s→P%s 连续 retry %d 次仍没到位（%s），按失败记账"
                     % (e.action, e.from_id, e.to_id, self._retry_n, why))
            ok = False
        self._retry_n = 0
        self._last_ok = ok
        self.phase = PatrolPhase.VERIFY
        return self.phase

    def _hold_or_log(self, key: str, msg: str, every: float = 3.0) -> None:
        """本类内的限流日志（owner 的 `_hold_log` 是 CombatFSM 的，这里不硬依赖它）。"""
        fn = getattr(self.owner, "_hold_log", None)
        if callable(fn):
            fn(key, msg, every)
        else:
            self.log(msg)

    def _verify(self, ws: WorldState) -> PatrolPhase:
        """确认落点平台对不对。

        **先立刻判一次**（2026-12-03）：爬绳/跳跃动作自己已经等过落定并验收过，
        原来这里还无条件 `sleep(0.2~0.4s)` 才读平台，白等一段。现在拿当前这拍快照
        直接判，落点已经对就直接过；只有判不出来（平台没识别 / 还不是目标台）才
        给 0.2~0.4s 让落地落稳，再重读一次。
        """
        e = self._last_edge
        if e is None:
            self.phase = PatrolPhase.OBSERVE
            return self.phase
        pid = self.owner.platform_of(ws) if ws is not None else None
        if pid != e.to_id:
            # 落点还没确认：给落地 0.2~0.4s 再重读一次
            time.sleep(random.uniform(*self.verify_sec))
            ws2 = self.owner.snapshot() if self.owner.snapshot else None
            pid = self.owner.platform_of(ws2) if ws2 is not None else None
        # 密集小楼梯防单帧吸错（2026-12-13）：落点既不是目标也不是起跳台时，
        # 隔 50ms 再读一次，两帧一致才信。相邻小台阶层距贴着量化误差（1 格 16px），
        # 单帧吸到中间某一级就立刻写死 cur，下一帧黄点回真台阶时人已经按错台的
        # 起跳点走位，直接踩空。
        if pid is not None and pid != e.to_id and pid != e.from_id:
            time.sleep(0.05)
            ws3 = self.owner.snapshot() if self.owner.snapshot else None
            pid3 = self.owner.platform_of(ws3) if ws3 is not None else None
            if pid3 == e.to_id:
                pid = pid3
            elif pid3 is not None and pid3 != pid:
                # 两帧在相邻台阶间抖动，先按没判清退回 RECOVER，不污染 cur
                self.phase = PatrolPhase.RECOVER
                return self.phase
        if pid is not None:
            if pid == e.to_id:
                self.cur = pid
                self.ei += 1
                self.fails.pop((e.from_id, e.to_id, e.action), None)
                if self.ei >= len(self.edges):
                    # 整条换层路径走完 = 真正换层成功 → 中止熔断计数归零
                    # （2026-12-13）。中间层落地不归零，否则「每段都被中止一次」
                    # 的路径次数永远攒不满，熔断等于没有。
                    self._abort_n = 0
                    self.phase = PatrolPhase.ARRIVED
                else:
                    self.phase = PatrolPhase.EXECUTE
                return self.phase
            # 落地平台既不是目标也不是旧平台 → 动作确实没成。
            # 但人已经落到别的地方了，必须先把 cur 更新成实际落点：
            # 原来这里直接进 RECOVER，_recover 又直接切 PLAN，_plan 拿**旧平台**
            # 继续 find_path，于是原地硬重试同一条边，直到失败次数满、边被加
            # 惩罚才醒 —— 期间白白消耗一整轮（用户 2026-12-12 指出）。
            # 能走到这说明 pid 非 None，platform_of() 读的是真实画面，可信。
            self.cur = pid
            self.phase = PatrolPhase.RECOVER
            return self.phase
        # 没有平台信息：只能信动作自己的返回值
        if self._last_ok:
            self.cur = e.to_id
            self.ei += 1
            if self.ei >= len(self.edges):
                self._abort_n = 0      # 换层路径走完（同上）
                self.phase = PatrolPhase.ARRIVED
            else:
                self.phase = PatrolPhase.EXECUTE
        else:
            self.phase = PatrolPhase.RECOVER
        return self.phase

    def _recover(self, ws: WorldState) -> PatrolPhase:
        e = self._last_edge
        if e is None:
            self.phase = PatrolPhase.OBSERVE
            return self.phase
        k = (e.from_id, e.to_id, e.action)
        n = self.fails.get(k, 0) + 1
        self.fails[k] = n
        if n >= self.owner.edge_fail_max:
            self.owner.penalize_edge(e)
            self.log("[巡航] 边 %s 连续失败 %d 次，加惩罚改走别的路" % (e.action, n))
        self.phase = PatrolPhase.PLAN
        return self.phase

    def _arrived(self, ws: WorldState) -> PatrolPhase:
        self.legs_done += 1
        self._sweep_leg = 0          # 每条新到的台子重新定扫屏方向
        self._sweep_x = None
        self._sweep_dir = None
        self._sweep_int_ts = 0.0     # 新扫屏，打断冷却清零
        self.phase = PatrolPhase.POSITIONING
        return self.phase

    def _edge_now(self) -> float:
        """扫屏/远端的安全边距 = **脚本当前选的技能前向射程**（用户 2026-12-03 定）。

        原来固定 sweep_edge=40，短平台上人一路走到悬崖边；现在留一个「攻击距离」：
        近战 95 就停在离边 95px，远程 260 就停 260px，碎石乱击 330 就停 330px。
        这样平台最边上那只怪刚好还在攻击盒里，既不漏打也不会被挤下悬崖。

        **严格等于射程，不再 max(sweep_edge, 射程)**：技能库里最小的百裂拳也有
        74 > 40，那个下限对任何一条技能都不会生效，留着只是让人以为边距会被抬高。
        只有技能库读不到（射程 0）时才退回 sweep_edge 兜底。

        窄台仍然走各自的 `hi - lo <= sweep_tol` 保护：两端都在射程内就直接驻留。
        """
        try:
            r = float(self.owner.attack_reach_x())
        except Exception:
            r = 0.0
        return r if r > 0.0 else float(self.sweep_edge)

    def _walk_interrupt(self) -> bool:
        """扫屏走位的统一中断闸门：盒内让行 **+ 同层有可追目标也提前回头**。

        用户 2026-12-03 实测「身边有怪不打、反而越走越远」：
        `09:35:20` 那一拍同层刚好没怪 → 状态机进巡逻往 +980 扫屏，`walk_to_x`
        **阻塞走完这 150px（1.52s）**；而它挂的 `owner.interrupt_check`（= `can_hit`）
        只认「已经在攻击盒 / 转身盒」的怪，框外同层怪根本拦不住它。于是
        `09:35:21 [锁] → 选1(近435 在左)` 选中的那只，人物照旧往右闷头走，
        一直拖到 561px 才回头。

        现在闸门有两级：
          1. `owner.interrupt_check()` —— 盒内/转身盒，10ms 一问（纯读 cache，便宜）；
          2. `owner._should_approach()` —— 同层、在平台范围内、但还够不着的怪，
             也就是 `_t_patrol` 下一拍会转 `APPROACHING` 去追的那只。按
             `_APPROACH_POLL_SEC`（80ms ≈ 视觉一帧）重算，不跟着 10ms 轮询空转。

        为什么不会来回抖：闸门返回 True 只让 `walk_to_x` 提前松手，下一拍 `_t_patrol`
        会先判 `can_reach` / `_should_approach` 再决定，判据与这里完全同源；
        目标真消失了就继续扫屏，最多损失一拍（80ms）。

        第 2 级另有一道**时间冷却**（`_SWEEP_INT_CD`，2026-12-13）：同一次扫屏里因
        远目标打断后 2s 内不再打断，防「刚起步 20px 就被 391px 外的怪掐断、3 秒掉头
        两次」。冷却只作用于第 2 级，盒内让行（第 1 级）永远立刻生效。
        """
        try:
            if self.owner.interrupt_check():
                return True
        except Exception:
            pass
        now = time.perf_counter()
        if now < self._appr_next:
            return False
        self._appr_next = now + _APPROACH_POLL_SEC
        snap = getattr(self.owner, "snapshot", None)
        ws = snap() if callable(snap) else None
        if ws is None:
            return False
        try:
            hit = bool(self.owner._should_approach(ws))
        except Exception:
            return False
        if not hit:
            return False
        if (now - self._sweep_int_ts) < _SWEEP_INT_CD:
            return False
        self._sweep_int_ts = now
        if (now - self._appr_log) >= 1.5:
            self._appr_log = now
            t = getattr(ws, "fresh_target", None)
            t = t() if callable(t) else None
            self.owner.log("[扫] 打断扫屏：同层有可追目标%s → 回头去追"
                           % ("" if t is None else "（近%dpx）"
                              % int(getattr(t, "distance", 0.0) or 0.0)))
        return True

    def _positioning(self, ws: WorldState) -> PatrolPhase:
        """宽台先扫远端，再回中心驻留。

        用户 2026-12-02 定的两条：
          1. 宽台刚爬上去只看得见半边 → 走向「离自己远的那一端」，让整条台过一遍屏幕；
          2. 扫完回中部驻留点（05 §2.2 原话：站边缘容易被怪挤下去）。

        与文档的偏离：05 §2.2 只写了「走到平台中部驻留点」，没写扫屏；而这段实现
        原来**是空的**（算出 mid 就扔掉，只 release_dir）。扫屏刻意不判「平台是否
        比屏幕宽」——那要画面px:世界px 的比例，项目里没有这个标定值，一律走向远端，
        窄台只是多走几十 px。

        每个 tick 只走 sweep_step（默认 150px）就返回状态机，避免一次阻塞几秒，
        把「边与边之间打怪绝对优先」拖掉。

        2026-12-03 两处收口（用户实测「没怪也走到平台尽头再折返」）：
          · **只有一站**时不再走多站那套（走到远端后「下一站」还是自己，秒切回来又
            扫，等于两端无限往返），改成 `_sweep_single()` 的端到端往返扫：
            平台长了也不会站在中间干等，视野外的怪会被扫出来。
          · 多站时**远端到了就看视野**：连续 empty_sec 没同层目标就直接换站，不走回
            中心。05 §2.2 的「中部驻留」是防被怪挤下去，没怪时横穿回来纯浪费。
        """
        pid = self.owner.platform_of(ws)
        node = self.owner.platform_node(pid) if pid is not None else None
        x = self.owner.get_player_x()
        if node is None or x is None:
            # 不知道在哪条台 / 坐标解不出：不猜，直接驻留（旧代码在这里把 mid 扔了）
            return self._begin_dwell()
        if len(self.stops) == 1:
            return self._sweep_single(node, x)
        # 扫屏区间：默认就是平台物理边界；`sweep_use_spawns` 打开时收到刷怪带
        x_lo, x_hi = node.x_min, node.x_max
        sp_rng = getattr(node, "spawn_x_range", None)
        if self.sweep_use_spawns and sp_rng is not None:
            x_lo = max(node.x_min, float(sp_rng[0]))
            x_hi = min(node.x_max, float(sp_rng[1]))
            if x_hi <= x_lo:
                x_lo, x_hi = node.x_min, node.x_max
        mid = 0.5 * (x_lo + x_hi)
        edge = self._edge_now()
        lo_e, hi_e = x_lo + edge, x_hi - edge
        # 只在「还没定方向」时算一次远端 —— 每 tick 重算会用当前 x 判左右，
        # 人一过中线方向就反过来，在中间左右横跳永远到不了远端。
        if self._sweep_leg == 0 and self._sweep_x is None:
            self._sweep_int_ts = 0.0        # 新一段扫屏起步，打断冷却清零
            if ((x_hi - x_lo) < self.sweep_min_w
                    or (hi_e - lo_e) <= float(self.sweep_tol)):
                # 窄台 / 射程把可扫段吃掉：不扫，直接回中心驻留
                self._sweep_leg = 1                     # 窄台：不扫，直接回中心
                self._sweep_x = mid
            else:
                # 走向离自己远的那一端，留 edge 边距（04 §5 边缘安全冗余；
                # edge 跟着攻击距离走，见 _edge_now）
                far = hi_e if (x_hi - x) >= (x - x_lo) else lo_e
                self._sweep_x = far
        # 去远端的路上**同步**推进空台计时（2026-12-13 修 bug）。
        # 原来只在「踩到远端那一拍」才调 `_empty_long_now`，而 `_begin_dwell` /
        # `_advance_stop` 早把 `_empty_since` 清成 None → 首次调用必定返回 False →
        # 于是 `扫到远端仍无同层目标` 成了永远走不到的死代码，每块宽台必定
        # 「走到远端 → 走回中心 → 才开始计 0.9s」。用户 12-13 实机看到的
        # 「站在中间明明右边没怪，还走到边缘再回来」就是这条。
        # 现在每 tick 都推进：走到一半就已经连续 empty_sec 没目标 → 立刻收手换台，
        # 连远端都不用走到（0.9s × 走速 70px/s ≈ 63px，比任何距离阈值都更早触发）。
        # 顺序上先判「到没到远端」，到远端用另一条原因（扫到远端），这里只管半路。
        tx = self._sweep_x if self._sweep_x is not None else mid
        if abs(x - tx) <= self.sweep_tol:
            if self._sweep_leg == 0:
                # 到远端了：一路都没见过同层目标就别横穿回中心（05 §2.2 的中部
                # 驻留是防被挤下去，空台走回去没有意义）
                if self._empty_long_now(ws):
                    self._advance_stop("扫到远端仍无同层目标")
                    return self.phase
                self._sweep_leg = 1                     # 有怪 → 回中心（防被挤下去）
                self._sweep_x = mid
                if abs(x - mid) <= self.sweep_tol:
                    return self._begin_dwell()
                return PatrolPhase.POSITIONING          # 下一 tick 回中心
            return self._begin_dwell()
        if self._sweep_leg == 0 and self._empty_long_now(ws):
            self._advance_stop("扫屏途中连续 %.1fs 无同层目标" % self.empty_sec)
            return self.phase
        step = max(-self.sweep_step, min(self.sweep_step, tx - x))
        self.owner.motion.walk_to_x(
            x + step, self.owner.get_player_x, tolerance=int(self.sweep_tol),
            platform_bounds=(node.x_min, node.x_max),
            timeout_sec=self._walk_timeout(x + step),
            stop_event=self.owner.stop_event,
            interrupt=self._walk_interrupt, diag=self.owner._walk_diag)
        self.phase = PatrolPhase.POSITIONING
        return self.phase

    def _sweep_single(self, node, x: float) -> PatrolPhase:
        """单平台端到端往返扫（用户 2026-12-03）。

        只有一站时原来直接 `_begin_dwell()` 死等：屏幕外的怪永远看不见，平台长了
        就自始至终站在中间（实测「平台过长、周围没怪了不会巡逻」）。

        现在在平台两端 [x_min+edge, x_max-edge] 之间**往返扫**（edge 见 `_edge_now`，
        跟着当前技能射程走，2026-12-03）：
          · 方向 `_sweep_dir` 只在没定过时算一次（朝离自己更远的那一端，先把没看过
            的那半边看掉），到端点才掉头，绝不按实时 x 判左右（会中间来回横跳）；
          · 每 tick 只走 sweep_step（150px，约 2s）就交还状态机 —— `_t_patrol`
            每拍先判「能打 / 该追」，所以扫屏只在同层真没得打时推进，不会抢怪；
          · 扫屏的 walk_to_x 挂了 `_walk_interrupt`（盒内让行 **+ 同层有可追目标也
            提前回头**，2026-12-03），视觉 12fps 也不会「怪就在旁边还闷头走」；
          · 平台比 sweep_min_w 还窄就直接驻留：两端都在一屏内，扫了也是原地踏步。
        """
        if (node.x_max - node.x_min) < self.sweep_min_w:
            return self._begin_dwell()
        edge = self._edge_now()
        lo = node.x_min + edge
        hi = node.x_max - edge
        if hi - lo <= float(self.sweep_tol):
            return self._begin_dwell()
        if self._sweep_dir is None:
            self._sweep_dir = (1 if (node.x_max - x) >= (x - node.x_min) else -1)
            self._sweep_int_ts = 0.0        # 新扫屏定方向，打断冷却清零
        tx = hi if self._sweep_dir > 0 else lo
        if abs(x - tx) <= self.sweep_tol:
            self._sweep_dir = -self._sweep_dir      # 到达端点 → 掉头扫另一端
            self.phase = PatrolPhase.POSITIONING
            return self.phase
        step = max(-self.sweep_step, min(self.sweep_step, tx - x))
        self.owner.motion.walk_to_x(
            x + step, self.owner.get_player_x, tolerance=int(self.sweep_tol),
            platform_bounds=(node.x_min, node.x_max),
            timeout_sec=self._walk_timeout(x + step),
            stop_event=self.owner.stop_event,
            interrupt=self._walk_interrupt, diag=self.owner._walk_diag)
        self.phase = PatrolPhase.POSITIONING
        return self.phase

    def _no_same_floor_target(self, ws: WorldState) -> bool:
        """同层还有没有能打/该追的目标（用户 2026-12-03）。

        原来这里和 `_dwelling` 看的是 `ws.n_fresh` —— 那是**全屏所有新鲜轨迹**，
        包含头顶上层平台的怪。上层一直有怪时 `n_fresh > 0`，底层明明打完了也
        不换台、不扫屏，人站着发呆（实测「周围没怪了不会巡逻」的另一半原因）。

        `ws.target` 是 `pick_target(include_out_of_range=True)` 的结果，只包含
        同层（脚底差 ≤ OUT_OF_RANGE_MAX_DY）的怪；None 就是「同层真没得打了」。
        **注意口径（2026-12-13 更正）**：这里原来写的是「且在平台范围内」，
        但 `tracker.pick_target` 的框外候补分支只卡 dy，**不卡平台 x** ——
        隔壁不连通平台的怪同样会进来（实机指纹 `[锁] ... 同层框外1 切5 →
        选1(近815/814/814)` 三拍只动 1px，人在原地干站）。所以下面的判据
        不能只看「有没有 target」，必须再过一道「能不能打到 / 该不该追」。
        走 `fresh_target()` 而不是裸 `target`：刚打死的那只还在 target 里挂着，
        判死（陈旧）就该立刻扫屏/换台，不该继续站着等它。
        """
        fn = getattr(ws, "fresh_target", None)
        t = fn() if callable(fn) else getattr(ws, "target", None)
        if t is None:
            return True
        # 能打（含只需转身）就是有活干。
        try:
            if ws.can_reach():
                return False
        except Exception:
            pass
        # 定位丢了不敢判空：宁可多站到 dwell_max，也不拿一次没坐标的拍去换台。
        if ws.player_xy is None:
            return False
        # 同层 + 够不着（2026-12-12）：`pick_target` 的框外候补**只卡 dy<=60**，
        # 不卡平台 x，于是隔壁不连通平台上的怪也会进 `fresh_target()` ——
        # `_no_same_floor_target` 恒假、空台秒切永不触发，而 `_should_approach`
        # 又被 `APPROACH_PLATFORM_MARGIN` 挡住不追，只能干站到 dwell_max 8s。
        # 实机指纹：`[锁] 同层框外1 切5 → 选1(近815/814/814)` 三拍只动 1px。
        # 判据复用 `_should_approach`（它已经含同平台 + 同层的完整口径），
        # 不在这里另写一套 x 范围，免得两处漂移。
        try:
            return not self.owner._should_approach(ws)
        except Exception:
            return False

    def _empty_long_now(self, ws: WorldState) -> bool:
        """视野里是否已经连续 empty_sec 没有同层目标（与 `_dwelling` 的秒切同一套计时）。

        扫屏途中每 tick 调用一次 —— 这一点是 2026-12-13 修 bug 的关键：
        原来只在「到远端那一拍」调，而计时器刚被清空，首次调用必然 False，
        于是「没怪也要走完全程再横穿回中心」。
        """
        now = time.perf_counter()
        if not self._no_same_floor_target(ws):
            self._empty_since = None
            return False
        if self._empty_since is None:
            self._empty_since = now
            return False
        return (now - self._empty_since) >= self.empty_sec

    def _dwell_secs_for(self, pid: Optional[int]) -> float:
        """按本台静态刷怪点数挑驻留上限（12 / 8 / 6，见 config.patrol.spawn_dwell）。

        只影响「有怪时最多待多久」。空台仍是 `empty_sec`(0.9s) 秒切，
        跟这里无关 —— 所以低产台不会因为 `low=6.0` 就多赖 6 秒。
        """
        node = self.owner.platform_node(pid) if pid is not None else None
        n = int(getattr(node, "spawn_count", 0) or 0)
        # n == 0 保持旧值 `dwell_max`：可能是「这张图根本没有 life/刷怪点信息」
        # （`_bind_spawns` 一条都没挂上），那种情况下把 6 秒当成「低产」是瞎猜。
        # 真正的低产台（1 个点）才用 `low`；0 点的台在 `full_skip_empty=True`
        # 时压根不会被选作站点。
        if n >= self.dwell_high_n:
            return self.dwell_high
        if n <= 0:
            return self.dwell_max
        if n <= self.dwell_low_n:
            return self.dwell_low
        return self.dwell_mid

    def _begin_dwell(self) -> PatrolPhase:
        self.owner.motion.release_dir()
        self._dwell_cur = self._dwell_secs_for(self.cur)
        self.dwell_until = time.perf_counter() + self._dwell_cur
        self._empty_since = None
        # 复测用：本台刷怪点数 + 本轮驻留上限（2s 限流，防「窄台→中心」重复打）
        node = self.owner.platform_node(self.cur) if self.cur is not None else None
        self._hold_or_log("dwell_%s" % self.cur,
                          "[巡航] 驻留 P%s sp=%d → %.1fs（空台 %.1fs 秒切）"
                          % (self.cur, int(getattr(node, "spawn_count", 0) or 0),
                             self._dwell_cur, self.empty_sec),
                          every=2.0)
        self.phase = PatrolPhase.DWELLING
        return self.phase

    def _dwelling(self, ws: WorldState) -> PatrolPhase:
        """空台秒切 + 超时兜底（05 §2.2 的「3~8 秒」被拆开，用户 2026-12-02 定）。"""
        now = time.perf_counter()
        if self._no_same_floor_target(ws):
            if self._empty_since is None:
                self._empty_since = now
            elif now - self._empty_since >= self.empty_sec:
                if len(self.stops) != 1:
                    self._advance_stop("空台 %.1fs 无同层目标" % (now - self._empty_since))
                    return self.phase
                # 只有一站：没有「下一站」可切（idx+1 % 1 恒回自己 → 又扫一遍的死循环），
                # 改成回 POSITIONING 做端到端往返扫（用户 2026-12-03）。
                # 驻留期间同层空了就出去找，不再站在中间等怪刷。
                self._empty_since = None
                self._sweep_dir = None
                self.phase = PatrolPhase.POSITIONING
                return self.phase
        else:
            self._empty_since = None        # 同层看见目标：空台计时作废
        if now >= self.dwell_until:
            if len(self.stops) != 1:
                # 只记录、不续期（2026-12-13 用户拍板）：`dwell_until` 是进入本台时
                # 一次性算的 `now + dwell_max`，中途切去 ATTACKING 再回来不会重置，
                # 于是「打怪打了 8 秒以上」之后再回到 DWELLING 就会立刻换台 —— 哪怕
                # 这一台上还有能打/能追的目标。这一轮（10:24~10:42）3 次换台全是
                # 空台，没有一条「驻留满」，所以先只把证据留下来：
                # 下一轮数「驻留满 8.0s 但同层仍有目标」出现几次，再决定要不要
                # 把 `dwell_until` 顺延（顺延 + 总驻留硬上限一起加，避免卡角怪拖死）。
                if not self._no_same_floor_target(ws):
                    self._hold_or_log("dwell_full_%s" % self.cur,
                                      "[巡航] 驻留满 %.1fs 但同层仍有目标（只记录，不续期）"
                                      % self._dwell_cur, every=3.0)
                self._advance_stop("驻留满 %.1fs" % self._dwell_cur)
            else:
                # 单站驻留到上限还没进展：也去扫另一端（有怪但打不到/追不到的死角）
                self._empty_since = None
                self._sweep_dir = None
                self.phase = PatrolPhase.POSITIONING
        return self.phase

    def _advance_stop(self, why: str = "") -> None:
        """驻留结束（空台秒切或超时兜底）→ 下一站。

        `why` 只是日志用（2026-12-13）：换台这件事原来**一条日志都没有**，
        一轮 `[巡航]` 只剩「起点对齐」和「跳台失败」，于是「本台怪打完了不走」
        或「走了但不知道为什么走」在日志里既不能证实也不能证伪。带上原因和
        站点序号，下一轮就能直接数出真实换台序列，再决定要不要按怪数挑站。
        """
        old = self.stops[self.idx % len(self.stops)] if self.stops else None
        self.idx += 1
        new = self.stops[self.idx % len(self.stops)] if self.stops else None
        if why and self.stops:
            self.log("[巡航] 换台 P%s → P%s（%s，第 %d/%d 站）"
                     % (old, new, why, (self.idx % len(self.stops)) + 1,
                        len(self.stops)))
        self._empty_since = None
        self._sweep_leg = 0
        self._sweep_x = None
        self._sweep_dir = None
        # 换到下一站 → 中止熔断从头算（2026-12-13）：不按目标 pid 比，直接清零，
        # 免得站点列表里重复出现同一个 pid 时旧次数串台。
        self._abort_n = 0
        self.phase = PatrolPhase.OBSERVE

    # ---------------------------------------------------------------- 边执行
    def _walk_timeout(self, tx: Optional[float]) -> float:
        """按距离推导走位超时（文档外的工程补丁，依据全部来自文档常数）。

        05 §4.1 只给了 `timeout_sec: float = 3.5` 这个默认值，**没有说它覆盖
        多长的距离**。而 04 的边只标了平台级起跳线，起点可能在本平台另一端：
        三叉路 P24 实测要从 x=-310 走到起跳线 x=196，横穿 506px。
        按 01 §7.1 的 v_max=125px/s 算需要 4.05s，比默认 3.5s 还长——
        也就是文档默认值本身就覆盖不了这一跳。

        所以按 距离/std_speed × 1.6 给时间，下限仍是文档默认值。
        × 1.6 是给起步加速（a_push=1500px/s²）和坐标量化滞后留的余量。
        取不到当前 x 时直接用默认值，绝不猜。
        """
        base = float(self.owner.motion.c_walk.get("timeout", 3.5))
        if tx is None:
            return base
        try:
            cur = self.owner.get_player_x()
        except Exception:
            cur = None
        if cur is None:
            return base
        dist = abs(float(tx) - float(cur))
        return max(base, dist / max(1.0, self.walk_speed) * 1.6)

    def _rope_under(self, pid: Optional[int], x: Optional[float] = None):
        """这块平台有没有「穿下去」的绳/梯（返回 LadderRopeNode 或 None）。

        判据两条：
          绳顶 y1 与台面基本同高（|Δ| <= 40）—— 绳是从这块台面穿下去的；
          绳的 x 落在台面范围内（两边各留 20px）—— 站在这块板上就能走到它旁边。
        **不按 trigger_x 找**：P31→P1 的 DOWN_JUMP 边 trigger_x 是 None，
        按它找永远查不到；按平台找才发现 P31 上有 L8（x=784、绳顶 -13、台面 -15）。
        x 给了就取离它最近的那根，省得从这头走到那头。
        """
        if self.topo is None or getattr(self.topo, "pg", None) is None:
            return None
        node = self.owner.platform_node(pid) if pid is not None else None
        if node is None:
            return None
        cands = []
        for lad in self.topo.pg.ladders:
            if abs(float(lad.y1) - float(node.y)) > 40.0:
                continue
            if not (float(node.x_min) - 20.0 <= float(lad.x)
                    <= float(node.x_max) + 20.0):
                continue
            cands.append(lad)
        if not cands:
            return None
        if x is None:
            return cands[0]
        return min(cands, key=lambda l: abs(float(l.x) - float(x)))

    def _walk_fail_text(self) -> str:
        """上一次走位失败的中文原因（`motion.last_walk_fail`）。"""
        m = getattr(self.owner, "motion", None)
        return str(getattr(m, "last_walk_fail", "") or "未知")

    def _edge_walk_fail(self, m) -> Optional[bool]:
        """走位没走成时的分流（2026-12-13）。

        返回 **None** = 本段没走成但**不该计边失败**，由 `_execute` 原地重试；
        返回 **False** = 真走不到，按边失败记账（`_recover` 累 fails → 罚边）。

        为什么不能一律 False：`让行中断`（盒内有怪就松手，属正常让行）一轮实机
        能触发 **25 次**，`被停止`（暂停/失焦）也是常见事件。这两种跟地形无关，
        一条好边被路过的怪连挂两次就到 `edge_fail_max`，A* 会把整张图都绕开。
        反过来说，旧代码只判 `last_walk_priority_interrupted`，把 `超时` / `丢人` /
        `被停止` 全当「没打断」直接往下硬跳 —— 实机 `[走位] 目标+1398 实到+1497
        差-99 | 1.46s 被停止` 之后立刻「向左跑跳 → 落定 x=1497 横移 +0」就是它。
        """
        why = str(getattr(m, "last_walk_fail", "") or "")
        if why.startswith("让行中断") or why.startswith("被停止"):
            return None
        return False

    def _run_edge(self, e: PlatformEdge, ws: WorldState,
                  allow_interrupt: bool = True) -> Optional[bool]:
        """执行一条动作边。走位途中遇到贴身怪会让行打掉，不再硬扛着撞过去。

        历史（2026-12-01/02）：那时 `interrupt_check` 会让走位在攻击盒有怪时立刻
        松手，而被打断后走的是 `RECOVER → PLAN` **重新规划**，路径就在 CLIMB_UP /
        JUMP_UP 之间来回换，永远出不了底层。用户当时定「跨层抽搐比漏一只怪亏得多」，
        于是下跳/跳台/上跳一律不给 interrupt（爬绳分支本来就没传）。

        2026-12-13 恢复 `interrupt_check`：抽搐的前提已经不成立了 —— `_edge_walk_fail`
        把 `让行中断` 归成「没走成但不记边失败」返回 None，`_execute` **原地重试同一条
        边**、不重新规划；远怪又已被 `_TRANSIT_PHASES` 拦住。所以现在打断只会变成
        「停手清掉贴身怪 → 继续走同一条边」，不会换边抽搐。
        只有攻击盒/回身盒内的怪能让行（`can_reach` 同源）。`climb_ladder` 分两截：
        **垂直对齐**（`_align_ladder`，几十 px 的短动作）照旧接 interrupt；
        **横扫助跑**（`_diag_grab`，可能几百 px、三四秒的长动作）**不接** ——
        2026-12-13 22:35 实跑：从 x=740 跑向 1048 的绳，助跑 308px 要 4.5s，
        挂 interrupt 后 0.08s 就被「距怪+68」截胡，5 次助跑 4 次白跑。
        长动作被打断的代价远大于挨两下，短动作反之。
        `allow_interrupt` 参数只为兼容 `goto_platform` 的调用签名，内部不再使用。
        """
        m = self.owner.motion
        getx = self.owner.get_player_x
        gety = self.owner.get_player_y
        # 这一拍没有世界坐标（失焦暂停 / 黄点丢失 / 小地图被挡）就别开始这一段：
        # `walk_to_x` 会 0.00s 返回 False，外层把它当「这条边失败了」去累 fails
        # 甚至罚边，切回游戏时路已经被标脏（2026-12-10 用户指出）。
        # 判据用**这一拍的快照 ws**：它就是上层拿来规划的那份坐标，
        # 快照没有坐标 = 现在不该动；不拿 getx() 另判一次，免得两处口径打架。
        if ws is None or (ws.world_pos is None and ws.player_xy is None):
            # 这一拍没坐标 = 失焦暂停 / 黄点丢失 / 小地图被挡，**不是这条边走不通**。
            # 返回 None 让 `_execute` 原地重试，不累 fails、不罚边 ——
            # 原来 `return False` 会把好好的路标脏（注释里已写明这个后果）。
            return None
        bounds = self.owner.platform_bounds(e.from_id)
        # 允许走位途中遇到贴身怪（攻击盒/回身盒内）让行打怪；
        # 远怪已被 _TRANSIT_PHASES 拦住，不会把换层拉跑（2026-12-13）。
        inter = self.owner.interrupt_check
        _ = allow_interrupt

        if e.action == "DOWN_JUMP":
            tx = _mid(e.trigger_x_range) if e.trigger_x_range else e.trigger_x
            # 这块台面上有「穿下去」的绳就先走过去滑下来，不下跳（2026-12-10）。
            # P31 台面 -15、L8 绳顶 -13（贴着台面）、绳长 212px：这种地形下跳是
            # 错的 —— 跳起来在半空抓不到绳，还会横向漂出去；而 down_jump 的判据
            # 只看「y 变大 40px」，抓着绳往下滑也能凑够，日志会谎报成功。
            # 注意**不依赖 trigger_x**：P31→P1 这条 DOWN_JUMP 边的 trigger_x 是
            # None，按它找绳永远查不到，只能按平台找。
            if e.target_y is not None and (self.down_rope_always or tx is None):
                rope = self._rope_under(e.from_id, m._safe_x(getx))
                if rope is not None:
                    if not m.walk_to_x(rope.x, getx, tolerance=18,
                                       platform_bounds=bounds,
                                       interrupt=inter,
                                       timeout_sec=self._walk_timeout(rope.x),
                                       stop_event=self.owner.stop_event):
                        return self._edge_walk_fail(m)
                    self.log("[换图] DOWN_JUMP 改走%s下滑 x=%.0f（绳顶 %.0f，台面 %.0f）"
                             % ("梯" if getattr(rope, "is_ladder", False) else "绳",
                                float(rope.x), float(rope.y1),
                                float(self.owner.platform_node(e.from_id).y)))
                    ok = m.climb_ladder(rope.x, e.target_y, getx, gety,
                                        platform_bounds=bounds,
                                        interrupt=inter,
                                        stop_event=self.owner.stop_event,
                                        direction="down",
                                        on_rope=bool(getattr(ws, "climbing", False)),
                                        bias=float(getattr(ws, "bias", 0.0) or 0.0))
                    if not ok and self._edge_walk_fail(m) is None:
                        return None
                    return ok
            if tx is None:
                return False
            if not m.walk_to_x(tx, getx, tolerance=18, platform_bounds=bounds,
                               interrupt=inter, timeout_sec=self._walk_timeout(tx),
                               stop_event=self.owner.stop_event):
                return self._edge_walk_fail(m)
            # 不走绳了（down_rope_always=False 且有明确落点区间）：打一行便于核对
            # 「这条边到底有没有被绕去爬绳」，否则只能看有没有 [换图] 判断。
            _rg = e.trigger_x_range
            self.log("[换图] DOWN_JUMP 直接下跳 x=%.0f（落点 %s）"
                     % (float(tx),
                        ("%.0f~%.0f" % (float(_rg[0]), float(_rg[1])))
                        if _rg else "单点"))
            # 落差自适应 drop_min（2026-12-13）：全局 40 对落差 33.5px 的边是
            # **构造性必失败** —— P6→P7 实测掉了 28px，日志还是「需 40 失败」，
            # 和「16px 台层距被当成掉层」是同一类拍脑袋阈值。
            # 只降不升：`min(40, max(8, 落差×0.7))`。0.7 留出「掉一半多就算掉」的
            # 余量，下界 8px（半格）防小地图量化误差（1px 质心 ≈ 16px 世界）把
            # 「原地抖一下」判成掉下去。没有落差信息（缺节点）就退回全局 40。
            _dmin: Optional[float] = None
            _dn = self.owner.platform_node(e.from_id)
            _ty = e.target_y if e.target_y is not None else getattr(
                self.owner.platform_node(e.to_id), "y", None)
            if _dn is not None and _ty is not None:
                _gap = float(_ty) - float(_dn.y)      # y 越大越往下
                if _gap > 0:
                    _dmin = min(40.0, max(8.0, _gap * 0.7))
            if m.down_jump(gety, drop_min=_dmin):
                return True
            # 第一次没下去就**别再原地踩同一个点**（2026-12-13 实机）：
            # `x=1402` 连着两次 `下跳 y=1590→1591（1px，需 38）失败`，而同一个
            # 落点区间里 `x=1524`/`x=1571` 都一次成功 —— 说明是脚下 foothold 的死角
            # （Down 被客户端吞掉），不是落差不够。`tx` 是 `_mid(trigger_x_range)`
            # 算出来的固定点，所以两次都会走到同一个 1402。
            #
            # 换到区间另一侧再试；**容差收到 8px**：原来 18px 会把 ±30 的换点吃掉
            # （停在 tx+12 就判定到位，等于没换）。区间宽度不足 16px 就不换（换不动）。
            _rg2 = e.trigger_x_range
            if _rg2:
                _lo2, _hi2 = float(_rg2[0]), float(_rg2[1])
                _tx2 = min(_hi2, max(_lo2, float(tx) + 30.0))
                if abs(_tx2 - float(tx)) < 16.0:
                    _tx2 = max(_lo2, min(_hi2, float(tx) - 30.0))
                if abs(_tx2 - float(tx)) >= 16.0:
                    self.log("[换图] DOWN_JUMP 换点 x=%.0f → x=%.0f（区间 %.0f~%.0f）"
                             % (float(tx), _tx2, _lo2, _hi2))
                    if not m.walk_to_x(_tx2, getx, tolerance=8,
                                       platform_bounds=bounds,
                                       interrupt=inter,
                                       timeout_sec=self._walk_timeout(_tx2),
                                       stop_event=self.owner.stop_event):
                        return self._edge_walk_fail(m)
                    return m.down_jump(gety, drop_min=_dmin)
            return False

        if e.action in ("JUMP_LEFT", "JUMP_RIGHT"):
            line = _mid(e.takeoff_x_range) if e.takeoff_x_range else e.takeoff_x
            direction = "left" if e.action == "JUMP_LEFT" else "right"
            if line is not None:
                if not m.walk_to_x(line, getx, tolerance=18, platform_bounds=bounds,
                                   early_takeoff_x=line, interrupt=inter,
                                   preserve_direction_on_arrival=True,
                                   timeout_sec=self._walk_timeout(line),
                                   stop_event=self.owner.stop_event):
                    return self._edge_walk_fail(m)
                # 起跳前单侧硬校验（2026-12-13）：`walk_to_x` 返回 True 只代表
                # 「判据认为过了线」，人在起跳瞬间的坐标读数还可能差一格
                # （小地图 1px ≈ 16px 世界）。实机 `[动作] 向右跑跳起跳 x=1400
                # （起跳线1412）→ 落定 x=1400 横移 +0` 就是带着不足的速度跳出去。
                # 只查**还没过线**那一侧：过线之后 x 随便超，那才是正常跑跳。
                # 容差 24 ≈ 1.5 格：16 一格刚好在量化误差里，判不出来。
                x_now = None
                try:
                    x_now = m._safe_x(getx)
                except Exception:
                    x_now = None
                if x_now is not None:
                    side = 1.0 if direction == "right" else -1.0
                    d = (float(x_now) - float(line)) * side
                    if d < -self.takeoff_land_tol:
                        m.release_dir()
                        self.log("[换图] %s 起跳前没到线（x=%.0f 线=%.0f 差 %.0f），本段重来"
                                 % (e.action, float(x_now), float(line), -d))
                        return None
            # 助跑时长按边算（2026-12-13）：`need_dist` = 起跳线到落点的水平位移。
            # P4→P2 只有 13px，满额 0.12 的助跑必然冲过头；P5→P8 需 60.5px，得保住
            # 满额。`landing_x` 缺省时传 None，jump_step 退回全局 run_delay。
            _need = (abs(float(e.landing_x) - float(line))
                     if (e.landing_x is not None and line is not None) else None)
            return m.jump_step(direction, get_player_y=gety, hold_after=False,
                               get_player_x=getx, need_dist=_need,
                               tag="P%d→P%d %s(起跳线%.0f 落点%.0f)"
                                   % (e.from_id, e.to_id, e.action,
                                      float(line) if line is not None else 0.0,
                                      float(e.landing_x) if e.landing_x is not None else 0.0))

        if e.action == "JUMP_UP":
            if e.takeoff_x is not None:
                if not m.walk_to_x(e.takeoff_x, getx, tolerance=18, platform_bounds=bounds,
                                   interrupt=inter, timeout_sec=self._walk_timeout(e.takeoff_x),
                                   stop_event=self.owner.stop_event):
                    return self._edge_walk_fail(m)
            return m.jump_step(None, stationary=True, get_player_y=gety,
                               get_player_x=getx,
                               tag="P%d→P%d JUMP_UP" % (e.from_id, e.to_id))

        if e.action in ("CLIMB_UP", "CLIMB_DOWN"):
            if e.trigger_x is None:
                return False
            ok = m.climb_ladder(e.trigger_x, e.target_y, getx, gety,
                                platform_bounds=bounds,
                                interrupt=inter,
                                stop_event=self.owner.stop_event,
                                direction=("down" if e.action == "CLIMB_DOWN" else "up"),
                                on_rope=bool(getattr(ws, "climbing", False)),
                                bias=float(getattr(ws, "bias", 0.0) or 0.0),
                                hang=float(getattr(e, "ladder_hang", 0.0) or 0.0))
            if not ok and self._edge_walk_fail(m) is None:
                return None
            return ok

        self.log("[巡航] 未知动作边 %s" % e.action)
        return False

    def describe(self) -> str:
        e = self._last_edge
        return "巡航 %s 当前P%s 目标P%s 第%d段%s" % (
            self.phase.value, self.cur, self.target_pid,
            max(0, self.ei),
            ("(%s%.2fs)" % (e.action, e.cost)) if e else "")


def _mid(rng) -> Optional[float]:
    if not rng:
        return None
    return 0.5 * (float(rng[0]) + float(rng[1]))


# --------------------------------------------------------------------------- 主状态机
class CombatFSM:
    """05 §2 全局战斗状态机。

    依赖注入（都能在自测里换成假的）：
        driver                 按键出口：InputDriver
        motion                 MotionController
        topo                   TopologyGraph（巡逻用；None = 纯站桩打法）
        snapshot()             -> WorldState
        interrupt_check()      -> bool（攻击盒内有怪就返回 True，走位让行）
        lock_facing(dir, sec)  锁朝向（02 的 detector）
    """

    def __init__(self, driver, motion, topo: Optional[TopologyGraph] = None,
                 cfg: Optional[dict] = None, log=None,
                 snapshot: Optional[Callable[[], WorldState]] = None,
                 interrupt_check: Optional[Callable[[], bool]] = None,
                 lock_facing: Optional[Callable[..., None]] = None,
                 pos_getter: Optional[Callable[[], Optional[Tuple[float, float]]]] = None,
                 stop_event=None, hwnd: int = 0,
                 rope_off: Optional[Callable[[float], None]] = None) -> None:
        c = (cfg or {}) if isinstance(cfg, dict) else {}
        cb = dict(c.get("combat") or {})
        # 保留配置引用：巡逻的扫屏安全边距要按**当前技能射程**算（attack_reach_x）。
        # UI 换技能直接改这个 dict，所以每拍读到的都是最新的那条技能。
        self._cfg = c
        self._reach_key = None                   # (技能ID, 技能表 mtime) → 缓存键
        self._reach_val = 0.0
        self._inner_key = None                   # 同缓存键：当前技能内沿盲区 inner_x
        self._inner_val = 0.0
        self.driver = driver
        self.motion = motion
        self.topo = topo
        self.log = log or (lambda m: None)
        self.snapshot = snapshot
        # 暂停也走这条中断通道（2026-12-02 F10 热键）：`walk_to_x` 是阻塞的，
        # 不给它一个中断理由，按了暂停它还会等一个永远到不了的坐标，最长要空转到
        # walk timeout 才松手 —— 用户看到的就是"暂停了但还在走"。
        _raw_interrupt = interrupt_check
        self.interrupt_check = (lambda d=driver: (
            bool(getattr(d, "paused", False))
            or (_raw_interrupt() if _raw_interrupt else False)))
        self.lock_facing = lock_facing
        # 游戏窗口句柄：只用于「前台自检」，不碰抓屏（抓屏在 core/capture）。
        self.hwnd = int(hwnd or 0)
        # 走位闭环要「随时能读到最新 X」，不能读 tick 快照 —— tick 一拍才更新一次，
        # 而 walk_to_x 每 10ms 读一次，读到的是同一个值 → 判定"还没到"→ 一路走到超时。
        # 这个回调由视觉线程每帧写一个纯元组，读它没有任何副作用（不像 pick_target）。
        self.pos_getter = pos_getter
        # 热重排打断事件：主线程 set → walk_to_x/_run_edge 立刻松键返回
        self._halt = threading.Event()
        # 暂停 / 测谎接管的走位中断事件（2026-12-13）。
        # 为什么并进 `stop_event` 而不是逐个调用点加 `interrupt`：全仓 9 处
        # `walk_to_x` / `climb_ladder` 调用里有 8 处已经在传 `self.stop_event`，
        # 只有 `_t_approach` 漏传（已单独补）。把暂停并进来，这 8 处**一行不改**
        # 就获得「暂停 → 10ms 内松键」，而且以后新加的走位只要按惯例传
        # `self.stop_event` 就自动受控 —— 少一个需要记住的形参。
        # 不复用 `_halt`：它的语义是「热重排，下一拍就换计划」，`_apply_pending`
        # 会 clear 它；暂停期间若恰好重排，两件事会互相抹掉状态。
        self._pause_ev = threading.Event()
        self._pending: Optional[tuple] = None
        self.stop_event = _StopAny(stop_event, self._halt, self._pause_ev)
        # 「接下来几秒别判绳」（2026-12-10）：按 Down 人一动不动 = 已经踩实，
        # 不是悬在绳上。交点交回 WorldCoord，由它让 snap 走纯平台分支。见
        # WorldCoord.suppress_ladder() 里那串「174 < 175」的死锁推演。
        self.rope_off = rope_off

        self.lock_sec = float(cb.get("facing_lock_sec", 0.45))
        # 转身后等多久再按攻击键（2026-12-10）。原来写死 0.04s：`face()` 只是
        # `tap(方向键, hold=turn_tap)`，客户端还要播转身动作，40ms 经常没翻完
        # 就吃到了攻击键 —— 表现是「明明转了却没转」「背对着怪打」。0.07 给足
        # 两帧 @30fps 的余量，代价是每刀多 30ms（只在需要转身时）。
        # 2026-12-12：**只有真需要转身的那一刀才付这 70ms**。同向连击（占一场
        # 85%+ 的刀数）走 `_faced` 那条因果链，直接出手。
        self.turn_wait = float(cb.get("turn_wait", 0.07))
        # ---- 补刀驻留（attack_hold_sec / _atk_alive_until）**已删**（2026-12-11）
        # 那是为 3Hz 慢批兜「打一下就走开」写的：窗口内目标断档/贴边出盒也继续挥。
        # 实测一局 882 刀里只命中 27 刀（3%），而「怪已死、锚点外推贴边」正是
        # 空挥的来源之一。检测现在 20Hz，抖动前提消失；后摇内也不再重判（见
        # `_t_attack` 第 0 步），所以不再需要它兜断档。真复发再加回。
        self._strikes = 0               # 出手计数（[出手] 汇总用）
        # 同向连击（2026-12-12）：`(want, ts)` = 上一刀**确认转身后**的朝向事实。
        #
        # 谁写：`_hold_tick` 起手时 —— 发了转身键就记「发键 + turn_wait 之后」，
        #       视觉已确认同向、跳过转身时直接记出手那一刻（2026-12-14）。
        # 谁清：`enter()` 在「离开 ATTACKING」时清 —— 那一刻起可能走位/跳/爬，
        #       朝向不再可推。这条清理比记一条「走位事件」更省：走位只发生在
        #       非攻击态，状态边界天然覆盖全部路径（含脱困、暂停、换目标）。
        # 为什么不用 `ws.facing`：那个值是「我们刚发的键」的回显，判同向是自证循环。
        self._faced: Optional[Tuple[str, float]] = None
        # ---- 长按连击状态（2026-12-12）。2026-12-14 删掉 tap 后这里就是唯一路径，
        # `_release_attack()` 是状态机的总出口（怪已死 / 出盒 / 退态都走它）。
        # 三个 hold 旋钮（默认值见模块常量，两处数字必须同源）：
        #   · hold_refresh_sec  —— 看门狗续命周期
        #   · hold_miss_frames  —— 连续几拍盒内无怪才松（1 = 当拍就松）
        #   · hold_protect_sec  —— 起手保护窗（0 = 不保护）
        self.hold_refresh = float(cb.get("hold_refresh_sec", _ATK_REFRESH_SEC))
        if not (0.05 <= self.hold_refresh < 2.0):
            # 固件 2.0s 看门狗：>= 2.0 等于不续命，<= 0.05 等于刷串口。只告警不改值 ——
            # 这是用户手里的旋钮，救急时可能真要用一个"不合理"的数。
            self.log("[出手] hold_refresh_sec=%.2f 不在 0.05~2.0 之间（看门狗 2.0s）"
                     % self.hold_refresh)
        try:
            self.hold_miss_n = max(1, int(cb.get("hold_miss_frames", _ATK_MISS_N)))
        except (TypeError, ValueError):
            self.hold_miss_n = _ATK_MISS_N
            self.log("[出手] hold_miss_frames 不是整数，按 %d 处理" % _ATK_MISS_N)
        try:
            self.hold_protect = max(0.0, float(cb.get("hold_protect_sec",
                                                       _ATK_PROTECT_SEC)))
        except (TypeError, ValueError):
            self.hold_protect = _ATK_PROTECT_SEC
        # 转身被吞纠偏（2026-12-12 用户拍板）：按住超过 grace 后视觉仍报反方向
        # → 认定 face 键被收招硬直吞了，松键重转。0 = 关闭。
        try:
            self.hold_turn_grace = max(0.0, float(cb.get("hold_turn_grace", 0.30)))
        except (TypeError, ValueError):
            self.hold_turn_grace = 0.30
        try:
            self.hold_turn_retry = max(0, int(cb.get("hold_turn_retry_max", 2)))
        except (TypeError, ValueError):
            self.hold_turn_retry = 2
        # 一刀的动画长度（秒），只用于「松键后等这一刀播完再发方向键」。
        # 用户 2026-12-12 实测长按下一刀 0.63~0.75s，取中间值。0 = 关闭等待
        # （退回「松键后下一拍立刻重按」的老行为）。
        try:
            self.hold_swing_sec = max(0.0, float(cb.get("hold_swing_sec", 0.75)))
        except (TypeError, ValueError):
            self.hold_swing_sec = 0.75
        # 贴脸/重叠拉距（2026-12-16 用户拍板）：前向技能内沿有近身盲区
        #（枪连击 rb.x=-16、百裂拳 -20），且重叠时 |ax-px|≈0 左右锚点乱跳。
        # 水平间距 < min_attack_gap() 时松键往背离怪一侧退到 min_attack_pull
        #（35~45px）再打；平台边退无可退（夹进安全区后仍够不到 min_attack_dist）
        # 时照常原地打，不硬退进红区。两次拉距至少间隔 min_attack_cd（0.8s）。
        self.min_attack_dist = max(0.0, float(cb.get("min_attack_dist", 22.0)))
        self.min_attack_pull = max(0.0, float(cb.get("min_attack_pull", 40.0)))
        if self.min_attack_pull < self.min_attack_dist + 10.0:
            self.min_attack_pull = self.min_attack_dist + 10.0
        self.min_attack_cd = max(0.0, float(cb.get("min_attack_cd", 0.8)))
        self._pull_cd_until = 0.0
        # 换向死区（2026-12-16）：按住攻击时怪跨过 px 但仍在 ±turn_deadzone 内
        # 不换向 —— 重叠时锚点抖 1~2px 会导致左右反复翻、原地背身空挥。
        self.turn_deadzone = max(0.0, float(cb.get("turn_deadzone", 12.0)))
        # 位置安全门（2026-12-12 用户要求）：越界先松手走位，别当木桩。
        # 成对阈值 = 滞回，单阈值会在边界线上「松手→走回 1px→又按住」鬼畜。
        self.drift_break = float(cb.get("hold_drift_break", 120.0))
        self.drift_resume = float(cb.get("hold_drift_resume", 60.0))
        self.edge_break = float(cb.get("hold_edge_break", 150.0))
        self.edge_resume = float(cb.get("hold_edge_resume", 200.0))
        # 红区基准 = 当前技能射程 × 这个系数（2026-12-16 用户拍板 1.0：安全距离
        # 与攻击范围一样，否则边缘怪物够不着）。原来 1.1 = 射程 +10%，130 射程下
        # 红区 143，人最近只能站到离边 143 → 锚点落在台边 13px 内的怪永远在盒外。
        # 改成 1.0 后红区 = 130 = attack_rect 外沿，边缘怪进盒；被击退 / 走位超调
        # 进红区由 `_pos_blocked` 的 resume 滞回 + 回撤兜住，不靠这个系数留余量。
        # 改成跟着射程走之后，`edge_break` 退化成「取不到射程时的兜底值」。
        self.edge_reach_k = float(cb.get("hold_edge_reach_k", 1.0))
        # 解除回撤距离 = 红区 × 这个系数（2026-12-14 用户拍板 1.3）。
        # 写死 200 是 95 射程时代（brk 83）留下的值：那时间隔 117px，现在 brk 143
        # 时间隔只有 57px，多退的 60px 全变成白走的路。1.3 → 143×1.3 = 186，
        # 间隔 43px，比坐标实测抖动（卷轴模式 2~4px）宽一个量级，够防抖。
        self.edge_resume_k = float(cb.get("hold_edge_resume_k", 1.3))
        # 解除线至少比红区多留这么多 px（2026-12-16）：给一次 60~80px 的击退留缓冲，
        # 不会再出现「回到安全区(186) 距红区(143) 只隔 43px、一撞又进红区」。
        self.edge_resume_gap = float(cb.get("hold_edge_resume_gap", 80.0))
        if self.drift_resume >= self.drift_break:
            self.drift_resume = self.drift_break * 0.5
            self.log("[位置] hold_drift_resume(%.0f) ≥ break(%.0f)，无滞回，按 ½ 处理"
                     % (float(cb.get("hold_drift_resume", 60.0)), self.drift_break))
        if self.edge_resume <= self.edge_break:
            self.edge_resume = self.edge_break * 2.0
            self.log("[位置] hold_edge_resume(%.0f) ≤ break(%.0f)，无滞回，按 2× 处理"
                     % (float(cb.get("hold_edge_resume", 200.0)), self.edge_break))
        self._pos_guard = False         # 位置安全门：True = 正在撤退，禁止再进攻击态
        self._retreat_n = 0             # plat_edge 主动回撤次数（60s 汇总用）
        self._retreat_ms = 0.0          # 回撤耗时累计（秒）
        # 掉层遥测（2026-12-14）：上面那个「计划内走位不记掉层」的提前 return，
        # 会把「被撞进红区 → 退态 → 掉下去」整条路径一起吞掉（状态正好是
        # PATROLLING）。用这两个量判断「这一拍到底是不是在撤退」，见 `_watch_floor`。
        self._retreat_t = -1e9          # 最后一次回撤的时刻（perf_counter）
        self._last_margin = None        # 最近一次算出的「距平台边」px
        # 回撤富余量与到位宽容（2026-12-12 死锁修复，为什么是这两个数见
        # `_retreat_from_edge` / `_pos_blocked` 的注释）：
        #   富余量 = 目标点比「安全线 resume」再往里站多少
        #   宽容   = 与 `walk_to_x(tolerance=...)` 同一个量
        # 2026-12-14：富余量从 32 降到 12（= 宽容）。`_pos_blocked` 的解除条件
        # 后来补上了 `- retreat_tol` 容差，32 就是纯多走的 20px —— 212px 的回撤
        # 里有 10% 是白走的。
        self.retreat_pad = 12.0
        self.retreat_tol = 12.0
        # 上一拍回撤没到位时记下目标（2026-12-14）。下一拍遇到同一目标就先跳一步：
        # 被怪顶着走实测只有 43px/s（1.5s 只走 65px），纯走路两拍都追不上。
        self._retreat_miss_target = None
        # 上一次回撤跳脱身的时刻（2026-12-16）：从「一圈只许跳一次」改成 1.5s 冷却。
        # 被怪一路顶着连续超时还能再跳，不再被单次锁死；回到安全区清零。
        self._hop_ts = -1e9
        self._floor_last = None         # 掉层观测：(platform_id, y) 上一拍
        # 掉层日志的落差门限（2026-12-12）：原来是 16px（一格），可 101030404 这张图
        # **相邻台层距就是 32px**（实测 P1→P2 34、P2→P3 35、P5→P6 32）—— 也就是每次
        # 正常往下走一台都会被记成「疑似掉层」，这是构造性误报，跟坐标飘没飘无关。
        # 55 明显大于单级台阶，又不至于漏掉真掉层（真掉层至少跨两层）。
        self.drop_log_dy = 55.0
        # ---- 自动回血/回蓝（2026-12-12 新增，见 `_maybe_potion`）
        # 参数不放进 config 的 `action` 段：那一段由 HUD 整段 read-modify-write 落盘，
        # 写进去的字段下次点一下界面就被抹掉了。代码常量更可靠。
        self.potion_cd = 0.8            # 两次喝药的最小间隔（秒）
        self.potion_max_fail = 8        # 连喝这么多次血还不涨 → 判「没药了」停手
        self.potion_none_limit = 60     # 连续这么多拍读不到血条 → 判 ROI 失配停手
        # 失败计数的复位迟滞（2026-12-12 实机逼出来的）：原来 `pct >= th` 就清零
        # `_pot_fail`，而血条读数在阈值上本来就会抖（实测 29.6 ↔ 30.4，`%.0f` 全显示
        # 成 30%）—— 一抖上去就清零，于是 4 次喝药全打「本轮第 1 次」，
        # `potion_max_fail=8` 那条「连喝不涨就停手」的兜底**永远不会触发**。
        # 现在必须真回到「阈值 + 5%」才算回来；阈值~阈值+5% 之间是死区：
        # 不喝、也不清零，让失败次数老实累加。
        self.potion_reset_margin = 0.05
        self._pot_ts = {}               # name → 上次喝的时刻
        self._pot_last = {}             # name → 上次喝时的血量（判「这口有没有效」）
        self._pot_fail = {}             # name → 连喝未生效次数
        self._pot_none = {}             # name → 连续「读不到」拍数
        self._pot_stop = {}             # name → True = 已停手（不再尝试）
        # ---- 自动按键 1~4（2026-12-16 接入，见 `_maybe_rapid`）
        # 用户设定秒数（整数）基础上，后台每次加 ±rapid_jitter_ms 均匀随机延迟。
        # 下限 clamp 到 rapid_min_ms：设定 1s 时 ±10s 会把一半样本拉成负数，
        # 不夹会连按。
        self.rapid_jitter_ms = 10000.0
        self.rapid_min_ms = 1000.0
        self._rapid_due = {}            # name → 下一次该按的时刻（perf_counter）
        self._rapid_warn = set()        # 已提示过修饰键不接的 name
        self._atk_down = False          # hold：攻击键是否正按着（软件侧相信的事实）
        self._atk_dir = ""              # hold：按住时的朝向
        self._atk_kd_t = 0.0            # hold：上次发 KD 的时刻（续命计时）
        self._atk_t0 = 0.0              # hold：本次起手时刻（保护窗 + 按住时长统计）
        self._atk_miss = 0              # hold：连续「不在盒里」的拍数（退态去抖）
        self._atk_starts = 0            # hold：起手次数
        self._atk_breaks = 0            # hold：换向断按次数
        self._atk_turn_fix = 0          # hold：转身被吞后主动重转的次数（观测）
        # hold：重转额度用尽后「松键退态」的次数（2026-12-12）。它 > 0 就说明
        # 那段时间的背身光靠重转救不回来，只能一轮一轮重试 —— 实机最该盯的数。
        self._atk_abandon = 0
        # 本次按住期间已纠正几次。只由「视觉确认同向」或 `enter()` 清零 ——
        # 不能在 `_release_attack()` 里清，否则重转后清零 = 无限重试。
        self._atk_turn_retry = 0
        self._atk_miss_exit = 0         # hold：缺帧退态次数（判 _ATK_MISS_N 够不够）
        self._swing_busy_until = 0.0    # 上一刀客户端动作预计播完时刻，防止硬直尾期发 face 被吞
        self._atk_held_sum = 0.0        # hold：累计按住时长（秒）
        # 放键原因计数（2026-12-12 用户要求「区分 box_empty / out_of_anchor / plat_edge」）。
        # 统一在 `_release_attack(reason)` 里累加，不散在各出口 —— 否则迟早漏一处。
        self._rel_cnt: dict = {}
        # 出手日志（2026-12-11 用户要求精简）：正常刀**不逐刀打**，只累计，
        # 每 60s 汇总一条。原来每刀一行（一局 4802 条，占 run.log 第二大头），
        # 而 99% 的刀几何完全正常，逐条打等于把真正异常（转身键发失败）埋掉。
        # `_hit_last` 留最近一刀的原文：真需要看「当拍锚点/溢出/观测年龄」时，
        # 汇总行会把它带出来；probe_combat 也直接断言这个字段（不靠日志）。
        self._hit_last = ""
        self._hit_n = 0                 # 自上次汇总以来的刀数
        self._hit_dsum = 0              # 距离总和（算均距）
        self._hit_side = [0, 0]         # [朝右, 朝左]
        self._hit_report_t = time.perf_counter()
        # 状态迁移日志去重（2026-12-11）：同一对迁移 5s 内只打一行，窗口内
        # 攒的重复次数补在行尾。抖动次数本身是关键指标（直接决定空挥），
        # 不能简单丢掉，所以「去重」= 合并，不是删数。
        self._st_t: Dict[tuple, float] = {}
        self._st_dup: Dict[tuple, int] = {}
        # 上一刀真正打中的轨迹号（2026-12-11）。只为一件事：`_log_no_reach` 打「出框」
        # 时如果当前锁定的目标已经不是刚打的那个，那这条「出框」是被换目标伪造的
        # 假象（实测两局里的出框全是这种），必须标出来而不是混进空挥统计。
        # 用 None 判断而不是 truthy —— track_id 理论上可以是 0（用户 2026-12-11 提醒）。
        self._last_hit_track: Optional[int] = None
        # 逼近的「到位」容差。原来是 80 世界 px（5 格）——走到离怪还有 80px 就判定
        # 到位返回 True，下一拍又从当前位置重新算一遍，于是每拍只挪一点、永远不靠近，
        # 直到 3s 超时。真正的停止条件是 `interrupt_check`（怪进攻击框就打断），
        # 这个容差只负责「别踩到怪身上」，12 ≈ 大半格，够容忍视觉量化台阶。
        self.approach_tol = int(cb.get("approach_tolerance", 12))
        # 逼近时停在怪前方多少 px（2026-12-03；2026-12-13 提到 72）。
        # **真正的停止条件仍是 interrupt**（`_approach_interrupt` 的内缩盒），
        # 内缩 9px → 打断点 = reach-9 = 86px（近战 95）。86 > 72，所以这个数在
        # 近战下**仍不会先触发**，它只是「interrupt 晚一拍时的安全目标点」。
        # 提它是为了贴近实际停留距离，别再出现「参数写 60、人停 86」的错位感。
        self.approach_stop = float(cb.get("approach_stop", 72.0))
        self.loot_enabled = bool(cb.get("loot_enabled", False))

        st = dict(cb.get("stuck") or {})
        self.stuck_dx = float(st.get("dx", 12))
        self.stuck_dy = float(st.get("dy", 12))
        self.stuck_sec = float(st.get("sec", 3.5))
        self.climb_stuck_sec = float(st.get("climb_sec", 2.0))
        self.edge_fail_max = int(st.get("edge_fail", 2))

        self.penalty_sec = 50.0
        self.penalty_ttl = 60.0

        # ---- 战斗模式（用户 2026-12-01）：hold 定点 / platform 勾选平台 / full 全图
        pa = dict(c.get("patrol") or {})
        hd = dict(pa.get("hold") or {})
        self.mode = str(pa.get("mode") or "platform").strip().lower()
        self.hold_body_w = float(hd.get("body_w", 38) or 38)
        self.hold_k = float(hd.get("k", 1.0) or 1.0)
        self.hold_tol_ratio = float(hd.get("tol_ratio", 0.3) or 0.3)
        self.hold_min_tol = int(hd.get("min_tol", 16) or 16)
        self.hold_timeout = float(hd.get("timeout_sec", 3.5) or 3.5)
        self.anchor: Optional[dict] = None      # {x,y,pid,k}
        self.hold_returns = 0                   # 回位次数（诊断用）
        self._hold_log_t: Dict[str, float] = {}  # 定点静默分支的限流时间戳
        self._reach_log_t = 0.0                  # 「出框退出」诊断日志的限流时间戳

        self.state = BotState.IDLE
        self.state_since = time.perf_counter()
        self.ws: Optional[WorldState] = None
        self.attack_cd_until = 0.0
        self.patrol = PlatformPatrolFSM(self, topo, cfg, log)

        self._stuck_ref: Optional[Tuple[float, float, float]] = None
        self._edge_pen: Dict[Tuple[int, int, str], float] = {}
        self._escape_stage = 0
        self._ws_cache: Optional[WorldState] = None
        self.counters = {"attacks": 0, "approaches": 0, "unstuck": 0, "state_changes": 0}
        # `[走位]` 归因（2026-12-13，只读诊断）：上一段走位锁的是哪只怪、
        # 到它身上已经是被同一只打断的第几次。用来证「锁 250~570px 外的远怪 →
        # 走两步就被近怪打断 → 再锁远怪」这个循环，先拿分布再决定要不要加黏性。
        self._walk_tid: Optional[int] = None
        self._walk_n = 0

    # ---------------------------------------------------------------- 生命周期
    def start(self, stops: Optional[Sequence[int]] = None,
              mode: Optional[str] = None, anchor: Optional[dict] = None) -> None:
        if mode:
            self.mode = str(mode).strip().lower()
        self.anchor = (dict(anchor) if anchor else None)
        if self.anchor and self.anchor.get("k"):
            self.hold_k = float(self.anchor["k"])
        self.hold_returns = 0
        self.patrol.reset(stops if stops is not None else self.patrol.stops)
        self._stuck_ref = None
        self._escape_stage = 0
        # 换计划/换模式后位置判据变了（桩位可能换了）：守卫状态必须清，
        # 否则上一轮留下的「撤退中」会一直挡住新的攻击入口（2026-12-12）。
        self._pos_guard = False
        # 定点守桩不依赖拓扑：没有 topo 也要进 PATROLLING，否则 tick 落到
        # ATTACK_ONLY_WAIT、_t_hold 永远不会被调用（守桩就退化成原地炮台）。
        self.enter(BotState.PATROLLING
                   if (self.topo is not None or self.mode == "hold")
                   else BotState.ATTACK_ONLY_WAIT)

    def request_replan(self, stops: Optional[Sequence[int]] = None,
                       mode: Optional[str] = None,
                       anchor: Optional[dict] = None) -> None:
        """运行中改计划（用户 2026-12-02：不用重启程序）。

        **主线程只投递**，真正的应用放在 `tick()` 开头：FSM/motion/driver 全在
        战斗线程，跨线程直接 `start()` 会把走位停在半格上、甚至并发写 driver。
        `_halt` 先 set 一次，让正在走的这一段立刻松键返回，下一拍就换计划。
        """
        self._pending = (list(stops) if stops is not None else None,
                         (str(mode).strip().lower() if mode else None),
                         (dict(anchor) if anchor else None))
        self._halt.set()

    def _apply_pending(self) -> None:
        p, self._pending = self._pending, None
        self._halt.clear()
        if p is None:
            return
        stops, mode, anchor = p
        self.start(stops=stops, mode=mode, anchor=anchor)
        self.log("[重排] 已切到 %s%s" % (self.mode,
                                        "" if anchor else "（无桩位）"))

    @property
    def hold_radius(self) -> float:
        """定点半径（世界 px）= k × 一个身位宽。用户定了不设上限。"""
        return max(8.0, float(self.hold_k) * float(self.hold_body_w))

    def attack_reach_x(self) -> float:
        """当前技能的前向射程（画面 px，100% 缩放下 = 世界 px）。

        只给巡逻算安全边距用（`PlatformPatrolFSM._edge_now`）：站在平台边上的怪
        要打得着，人就得停在离悬崖一个「攻击距离」的地方。用户 2026-12-03：
        「短平台打怪巡逻会走到平台边缘，安全距离留一个攻击距离的空间」。

        每拍都要取，所以按 (技能ID, 技能表 mtime) 缓存 —— `skills.table()` 内部
        会 `getmtime` 一次，40Hz 白白多做 syscall。换技能 / 重建技能表会自动失效。
        读不到就返回 0（巡逻那边退回固定的 sweep_edge）。
        """
        try:
            from . import skills as _sk
            sid = str((self._cfg.get("skills") or {}).get("active") or "")
            key = (sid, _sk.stamp())
            if self._reach_key != key:
                self._reach_key = key
                self._reach_val = float(_sk.geometry(self._cfg).get("reach_x") or 0.0)
            return self._reach_val
        except Exception:
            return 0.0

    def attack_inner_x(self) -> float:
        """当前技能内沿盲区（px，解包 rb.x<0 取绝对值；拿不到 0）。"""
        try:
            from . import skills as _sk
            sid = str((self._cfg.get("skills") or {}).get("active") or "")
            key = (sid, _sk.stamp())
            if self._inner_key != key:
                self._inner_key = key
                self._inner_val = float(_sk.geometry(self._cfg).get("inner_x") or 0.0)
            return self._inner_val
        except Exception:
            return 0.0

    def min_attack_gap(self) -> float:
        """贴脸拉距的触发间距：配置下限与「技能内沿盲区+4px」取大者。"""
        inner = self.attack_inner_x()
        return max(self.min_attack_dist, inner + 4.0) if inner > 0.0 else self.min_attack_dist

    def _within_turn_deadzone(self, ws: WorldState, t) -> bool:
        """怪锚点距人物 x 是否仍在换向死区 `turn_deadzone` 内（缺坐标 → False）。"""
        if self.turn_deadzone <= 0.0 or ws.player_xy is None or t is None:
            return False
        try:
            ax, _ay = anchor_of(t)
            return abs(float(ax) - float(ws.player_xy[0])) <= self.turn_deadzone
        except (TypeError, ValueError):
            return False

    def _try_pull_close(self, ws: WorldState, t, now: float) -> bool:
        """贴脸/重叠时松键后撤半步拉开距离（2026-12-16 用户拍板）。

        返回 True = 这一拍已经处理（已松键并后撤 / 冷却中让出这一拍）；
        False = 不需要拉，或贴台边退无可退 → 照常原地打。
        """
        gap_limit = self.min_attack_gap()
        if gap_limit <= 0.0 or t is None:
            return False
        if ws.player_xy is None or ws.world_pos is None:
            return False
        ax, _ay = anchor_of(t)
        px_s = float(ws.player_xy[0])
        dx = float(ax) - px_s
        gap = abs(dx)
        if gap >= gap_limit:
            return False
        node = self.platform_node(self.platform_of(ws))
        if node is None:
            return False
        brk, _rsm = self._edge_limits(node)
        x_min, x_max = float(node.x_min), float(node.x_max)
        safe = brk + 4.0                 # 只要求不踩进 `_edge_guard` 红区
        lo, hi = x_min + safe, x_max - safe
        if hi <= lo:
            return False
        px_w = float(ws.world_pos[0])
        mob_w = px_w + dx
        away = -1.0 if dx >= 0.0 else 1.0
        target = mob_w + away * self.min_attack_pull
        target = min(max(target, lo), hi)
        new_gap = abs(target - mob_w)
        # 夹进安全区后必须真的把距离拉开到触发线以上；否则算「退无可退」→ 原地打
        if new_gap < max(gap + 8.0, gap_limit):
            return False
        if now < self._pull_cd_until:
            # 冷却中：已按住维持连招（不打断）；尚未出手则让出这一拍，
            # 避免刚后撤视觉还没刷新又贴脸起手空挥。
            return not self._atk_down
        self._pull_cd_until = now + self.min_attack_cd
        if self._atk_down:
            self._release_attack("太近拉距")
        self._faced = None               # 马上要走动，旧的朝向事实作废
        self._hold_log("pull_close",
                       "[位置] 太近拉距：距怪 %.0fpx < %.0f → 后撤到 %.0fpx（目标x=%.0f）"
                       % (gap, gap_limit, new_gap, target), every=0.5)
        try:
            self.motion.walk_to_x(
                target, self.get_player_x,
                tolerance=self.retreat_tol,
                platform_bounds=(x_min, x_max),
                timeout_sec=0.6,
                stop_event=self.stop_event,
                interrupt=None)
        except Exception:
            pass
        return True

    def stop(self) -> None:
        try:
            self.motion.stop()
        except Exception:
            pass
        self.state = BotState.IDLE
        # stop 不经 `enter()`，这里补清一次：停手后可能手动走位，朝向事实不再可信。
        self._faced = None
        self._release_attack("停止")

    def on_pause(self, paused: bool) -> None:
        """暂停 / 恢复的通知（2026-12-12，长按模式的必需项）。

        为什么需要专门一条：`engine.set_paused()` 只让 driver 发 `release_all()`，
        **FSM 自己不知道**，`_atk_down` 会留在 True。恢复后 `_hold_tick` 认为还按着
        → 一条 `KD` 都不补 → 硬件早被松开、人物站着不动，而日志里全是「正常起手」。
        这条静默失效在 tap 模式不存在（tap 每刀原子），只有 hold 才有。

        暂停时无条件放键并清标记；恢复**不**主动重按 —— 下一拍 tick 自然会起手，
        而重按需要先 face + 等 turn_wait，提前做等于在暂停期间偷偷动人物。

        同时置/清 `_pause_ev`（2026-12-13）：`stop_event` 里含它，所以暂停那一刻
        正在阻塞的走位（`walk_to_x` / `climb_ladder`）会在一个轮询周期内松键返回，
        不再空转到超时。实机指纹：10:42:02 测谎接管，10:42:10 才 `[走位] 8.65s 超时8.6s`
        —— 那 8 秒里按键全被闸门拦下，人一步没动。
        """
        if paused:
            self._pause_ev.set()
            self._release_attack("暂停")
        else:
            self._pause_ev.clear()

    def _release_attack(self, reason: str = "") -> None:
        """放掉攻击键。**所有退出路径的唯一出口**。

        两模式都无条件发一次 `KU`：
          · hold 下按着不放，不发就是永久卡键；
          · tap 下 `driver.tap()` 走的是固件端 `PRESS`（按下抬起都由板子做），
            PC 侧本就无需 `KU`；但「串口丢一条命令」的概率远高于 1ms 的空发代价，
            而 `release_dir()` 的教训（2026-12-10）就是「软件以为松了就跳过」导致
            键永久按着。所以这里照抄那条规矩：不看状态，直接发。
        """
        # 原因计数只在**真有键按着**时才 +1（2026-12-14 用户复核）。
        # 原来无条件累加，而同一段路径经常松两次：`_pos_blocked` 记一次
        # `plat_edge`、紧接着 `enter(PATROLLING)` 记一次 `离开攻击态`；
        # 「出盒」分支同样（先 `_release_attack("出盒")`，`enter` 再松一次）。
        # 60s 汇总里的 `松手` 因此长期虚高，两类原因各多记一份，看不出真实占比。
        was_down = self._atk_down
        now_rel = time.perf_counter()
        if was_down and self._atk_t0 > 0.0:
            self._atk_held_sum += max(0.0, now_rel - self._atk_t0)
            # 2026-12-16：取完整剩余硬直，不再截断到 0.20s。截断时这一刀还剩
            # 0.5s 就发下一次 face()，客户端还在收招 → 方向键被吞 → 背身空挥。
            left = self._swing_left(now_rel)
            if left > 0.0:
                self._swing_busy_until = max(self._swing_busy_until, now_rel + left)
        if reason and was_down:
            # 原因计数（2026-12-12 用户要求）：跑一轮就能看出角色是因为怪死光了
            # 松手，还是被撞到边界才优先走位。
            self._rel_cnt[reason] = self._rel_cnt.get(reason, 0) + 1
        try:
            self.motion.release_attack()
        except Exception:
            pass
        self._atk_down = False
        self._atk_dir = ""
        self._atk_miss = 0
        self._atk_t0 = 0.0

    def enter(self, st: BotState) -> None:
        if st is not self.state:
            self.counters["state_changes"] += 1
            # 换状态 = 新一轮战斗：转身被吞的纠偏额度复位（否则上一轮用完的
            # 额度会带到下一只怪身上，一次都不纠）。放在 `if st is not self.state`
            # 内，与 `_faced` 等「一轮攻击内的事实」同口径。
            self._atk_turn_retry = 0
            # 2026-12-11 用户要求精简：同一对迁移 5s 内只打一行。实测一局
            # `攻击歼灭→巡逻中` 361 次、`攻击歼灭→靠近怪物` 235 次，每抖一次
            # 都写一行 → 状态日志成第一噪音源。但抖动次数本身是决定空挥的
            # 关键指标，所以是**合并**不是丢弃：窗口内攒的次数挂到下一行尾巴。
            _prev = self.state.value
            _key = (_prev, st.value)
            _now = time.perf_counter()
            _n = self._st_dup.get(_key, 0) + 1
            if _now - self._st_t.get(_key, -1e9) >= 5.0:
                self._st_t[_key] = _now
                self._st_dup[_key] = 0
                self.log("[状态] %s → %s%s"
                         % (_prev, st.value,
                            ("（5s 内 %d 次）" % _n) if _n > 1 else ""))
            else:
                self._st_dup[_key] = _n
        # 「上一刀打的是谁」只在**一次连续攻击**里有效（2026-12-11）。
        # 进/出 ATTACKING 的边界必须清空，否则两种情况会撒谎：
        #   · 刚进攻击态还没出手就出框 → 拿上一轮战斗的旧轨迹号，误报「换目标」；
        #   · 出了攻击态去走位，下一轮再进来 → 同上。
        # 注意只在**状态真的变化时**清，别写成「每次调用 enter(ATTACKING) 都清」——
        # `_t_attack` 的多个分支都会调 enter(ATTACKING)，中途清掉会让换目标检测失效。
        if st is not self.state and (st is BotState.ATTACKING
                                    or self.state is BotState.ATTACKING):
            self._last_hit_track = None
            # 出了攻击态就可能走位/跳/爬（这些动作都会改朝向），朝向事实立即作废。
            # 只在这一处清，别写进 `_hold_tick`：同一段 ATTACKING 内的连续刀必须能续上。
            self._faced = None
            # 离开攻击态必须放掉攻击键（2026-12-12）。这里是 hold 模式的主要出口：
            # 怪死了 `t is None`、出框改追 APPROACHING、进 UNSTUCK 全都经由本函数。
            if self.state is BotState.ATTACKING:
                self._release_attack("离开攻击态")
        self.state = st
        self.state_since = time.perf_counter()

    def tick(self) -> BotState:
        if self._pending is not None:
            self._apply_pending()
        ws = self._read()
        if ws is None:
            return self.state
        self.ws = ws
        self._watch_floor(ws)
        if self.state is BotState.IDLE:
            return self.state
        # 自动补给在**状态机之前**判（2026-12-12）：回血跟当前在打/在走/在脱困无关，
        # 挂进某个状态分支里就会出现「PATROLLING 时不喝」这种坑。IDLE 是「未接管」，
        # 那时不出手，用户自己玩的时候不该被脚本抢按键。
        self._maybe_potion(ws, ws.now or time.perf_counter())
        # 自动按键跟状态机无关（哪一态都要按），同样在分支之前判；IDLE 已提前
        # return 不抢按键。用 perf_counter 而不是 ws.now，免得血条/世界快照的
        # 时间口径变化把周期带歪。
        self._maybe_rapid(time.perf_counter())
        if self.state is BotState.PATROLLING:
            if self.mode == "hold":
                self._t_hold(ws)
            else:
                self._t_patrol(ws)
        elif self.state is BotState.ATTACKING:
            self._t_attack(ws)
        elif self.state is BotState.APPROACHING:
            self._t_approach(ws)
        elif self.state is BotState.UNSTUCK:
            self._t_unstuck(ws)
        elif self.state is BotState.ATTACK_ONLY_WAIT:
            self._t_attack_only(ws)
        elif self.state is BotState.LOOTING:
            self.enter(BotState.PATROLLING)
        return self.state

    # ---------------------------------------------------------------- 自动补给
    @staticmethod
    def _is_modifier(key: str) -> bool:
        """0xE0~0xE7 是 HID 修饰键，端侧对它们走 modifier 位图。

        `tap()` 发的是端侧原子 `PRESS`，它**不会**碰 `_held`（所以按着攻击键时插一个
        普通键是安全的）；但修饰键不同——走位图覆盖，会把正按着的攻击键一起冲掉。
        喝药键被设成这类键就不接，宁可不回血也不乱松攻击键。
        """
        try:
            from core.input_driver import hid_of
            return 0xE0 <= int(hid_of(key)) <= 0xE7
        except Exception:
            return False

    def _maybe_potion(self, ws: WorldState, now: float) -> None:
        """自动回血 / 回蓝（2026-12-12 用户拍板新增，**文档外补丁**）。

        03 §4.1 只要求把底部血条在掩码里置零（防图标被当怪），从没规定「读血条」；
        05 也没有补给章。所以这块是从零加的能力，边界逐条经用户确认：

          · **只用条形填充比例，不做数字 OCR**：条上方「1116/1510」看着准，但字体/
            描边/缩放一变就废；164px 的槽上 1px = 0.6%，对「几十个百分点」的阈值
            完全够用。见 `core/hpbar.py` 顶部的实测标定。
          · **`None` 绝不喝**：死亡 / 换图 / 加载黑屏 / 受击闪白都会读不到，当成 0%
            会把整背包药喝光。读数已过 `BarReader` 的 5 帧中位数，单帧污染进不来。
          · **有效性的判据是「喝完之后涨了没有」**，不是「有没有超过阈值」：
            被怪连续压血时，药确实在生效但永远超不过阈值，按「超阈值才算有效」
            会把这种情况误判成「没药了」而提前停手。
          · **一拍最多喝一种**（HP 优先）：`tap` 默认 hold 50ms，两种连着喝会把这一拍
            拖长一倍，战斗状态机本来就按 25ms 节拍跑。
          · 三条停手条件（用户拍板：「停手 + 打一条日志」而不是继续硬按）。
        """
        if not isinstance(self._cfg, dict):
            return
        a = self._cfg.get("action")
        if not isinstance(a, dict) or not a:
            return
        if getattr(self.driver, "paused", False):
            return
        for name, pct in (("hp", ws.hp_pct), ("mp", ws.mp_pct)):
            c = a.get(name)
            if not isinstance(c, dict) or not c.get("on"):
                continue
            key = str(c.get("key") or "").strip()
            if not key:
                continue
            if self._pot_stop.get(name):
                continue
            try:
                th = float(c.get("value", 0.0))
            except (TypeError, ValueError):
                continue
            if th > 1.0:
                th = th / 100.0
            if th <= 0.0:
                continue

            label = "回血" if name == "hp" else "回蓝"
            if pct is None:
                n = self._pot_none.get(name, 0) + 1
                self._pot_none[name] = n
                if n >= self.potion_none_limit:
                    self._pot_stop[name] = True
                    self.log("[药] %s(%s) 连续 %d 拍读不到血条 → 停手"
                             "（ROI 可能失配，标定值见 core/hpbar.py）"
                             % (label, name.upper(), n))
                continue
            self._pot_none[name] = 0
            if pct >= th + self.potion_reset_margin:
                self._pot_fail[name] = 0        # 真回到安全区（阈值 + 5%）才复位
                continue
            if pct >= th:
                continue                        # 死区：没安全到能复位，也没低到该喝
            if now - self._pot_ts.get(name, 0.0) < self.potion_cd:
                continue

            last = self._pot_last.get(name)
            if last is not None and pct > last + 0.02:
                self._pot_fail[name] = 0        # 上次那口确实回了 2% 以上 → 有效
                last = None
            fail = self._pot_fail.get(name, 0)
            if fail >= self.potion_max_fail:
                self._pot_stop[name] = True
                self.log("[药] %s(%s) 连喝 %d 次不涨（现 %.0f%%，阈值 %.0f%%）→ 停手"
                         "（背包没药 / 键设错了？）"
                         % (label, name.upper(), fail, pct * 100.0, th * 100.0))
                continue
            if self._is_modifier(key):
                # `_pot_stop` 设了就再也不会进这个分支，日志天然只打一次，
                # 不需要额外的 `_pot_warned` 去重（少一个状态就少一处对不齐）。
                self._pot_stop[name] = True
                self.log("[药] %s 键 %r 是修饰键（Shift/Ctrl/Alt 一类），"
                         "端侧 PRESS 会覆盖 modifier 位图、把按着的攻击键冲掉 → 不接"
                         % (label, key))
                continue

            self._pot_fail[name] = fail + 1
            self._pot_ts[name] = now
            self._pot_last[name] = pct
            self.log("[药] %s %.1f%% < %.1f%% → 按 %s（本轮第 %d 次）"
                     % (label, pct * 100.0, th * 100.0, key, fail + 1))
            try:
                self.driver.tap(key)
            except Exception as e:
                self.log("[药] %s 按键失败: %s" % (label, e))
            # 喝药会打断客户端正在播的持续攻击动作（硬直），而 hold 模式下攻击键
            # 靠 `hold_refresh`（默认 0.45s）续命才补一次 `KD` —— 被硬直吃掉的那一刀
            # 要等最多 0.45s 才重按，观感就是「喝口药站一下」（2026-12-13 用户观察）。
            # 清零续命计时，让**下一拍（25ms）**立刻补一次幂等 `KD`。
            # 只清计时，不改 `_atk_down`：键本来就没松（松了会被 `_release_attack` 记）。
            if self._atk_down:
                self._atk_kd_t = 0.0
            return                              # 一拍最多喝一种，HP 已优先

    # ---------------------------------------------------------------- 自动按键
    def _rapid_delay(self, base_sec: float) -> float:
        """一次自动按键的实际间隔（秒）= 设定整数秒 + 均匀随机 ±rapid_jitter_ms。

        2026-12-16 用户口径：「在用户设置的时间基础之上在后台给予设置时间的
        正负 10000 毫秒的随机延迟」。每次重新抽，不是固定相位；结果夹到
        >= rapid_min_ms（默认 1s），设定小于 10s 时负半区不会把间隔压成 0 连按。
        """
        ms = float(base_sec) * 1000.0 + random.uniform(-self.rapid_jitter_ms,
                                                       self.rapid_jitter_ms)
        return max(self.rapid_min_ms, ms) / 1000.0

    def _maybe_rapid(self, now: float) -> None:
        """自动按键 1~4（`action.rapid1~4` = {on, value(整数秒), key}）。

        跟 `_maybe_potion` 同一原则：每拍现读 `cfg["action"]`，HUD 改完即生效
        （不用重启）。`tap()` 走端侧原子 PRESS，不碰 `_held`，按住攻击键时
        插一个普通键是安全的；修饰键不行（会冲 modifier 位图），同回血键一样
        拒绝并打一行日志。

        首次见到勾选（`_rapid_due` 没记录）**当拍先按一次**，方便确认键设对了；
        之后每次按完重抽 `_rapid_delay(base)` 排下一拍。
        """
        if not isinstance(self._cfg, dict):
            return
        a = self._cfg.get("action")
        if not isinstance(a, dict) or not a:
            return
        if getattr(self.driver, "paused", False):
            return
        for i in (1, 2, 3, 4):
            name = "rapid%d" % i
            c = a.get(name)
            if not isinstance(c, dict) or not c.get("on"):
                self._rapid_due.pop(name, None)
                continue
            key = str(c.get("key") or "").strip()
            if not key:
                continue
            if self._is_modifier(key):
                if name not in self._rapid_warn:
                    self._rapid_warn.add(name)
                    self.log("[连发] %s 键 %r 是修饰键（Shift/Ctrl/Alt 一类），"
                             "端侧 PRESS 会覆盖 modifier 位图 → 不接" % (name, key))
                continue
            try:
                base = float(c.get("value") or 0.0)
            except (TypeError, ValueError):
                continue
            if base <= 0.0:
                continue
            due = self._rapid_due.get(name)
            if due is None:
                due = now                       # 首次勾选：当拍按一次
            if now < due:
                continue
            delay = 0.0
            try:
                self.driver.tap(key)
            except Exception as e:
                self.log("[连发] %s 按键失败: %s" % (name, e))
            delay = self._rapid_delay(base)
            self._rapid_due[name] = now + delay
            self.log("[连发] %s 按 %s，下次 %.1fs 后（设定 %gs ± %gs 随机）"
                     % (name, key, delay, base, self.rapid_jitter_ms / 1000.0))

    def _watch_floor(self, ws: WorldState) -> None:
        """掉层观测（2026-12-12）：用户亲眼看到人被顶下平台，但日志里一点痕迹都没有。

        只**记录**，不反应（反应是 `_pos_blocked` + `_retreat_from_edge` 的事）：
        `platform_id` 换了且 y 比上一拍下沉超过 `drop_log_dy` 就写一行，带前后
        平台 id 与落差。爬绳/跳跃那几帧 `platform_id` 本来就是空的，置空不算掉层
        （只在「上一拍和新拍都有值」时比较）。

        **两个收紧（2026-12-12 第二轮，实机日志逼出来的）**：
          1. 门限 16px → 55px。这张图相邻台只差 32px，16 的门限等于「正常下台必误报」，
             7 条里 6 条是假的，真掉层反而被噪声埋掉。
          2. 主动走位/换层时根本不记：`PATROLLING` 里 A* 就是要带人跨台，落差是计划内的。
             不排除的话全图模式每跳一次台就多一条假掉层。
        """
        pid = ws.platform_id
        y = float(ws.world_pos[1]) if ws.world_pos is not None else None
        if pid is None or y is None:
            return
        last = self._floor_last
        self._floor_last = (int(pid), y)
        if last is None:
            return
        if (self.state in (BotState.PATROLLING, BotState.APPROACHING, BotState.UNSTUCK)
                and not self._pos_guard
                and time.perf_counter() - self._retreat_t > 3.0):
            return                              # 计划内走位，落差是计划内的
        lpid, ly = last
        if int(pid) != lpid and (y - ly) > self.drop_log_dy:
            # 「正在撤退 / 刚撤退过」时不吞（2026-12-14）：被怪撞下平台的路径是
            # `_t_attack` 判到临边 → `enter(PATROLLING)` → 掉层，状态正好落在上面
            # 那个 return 里 —— 结果撞下去的每一局都是零日志，事后分不清「没被撞」
            # 和「被撞了但没记」。宁可多几条撤退中的真记录，也不留这个盲区。
            margin = self._last_margin
            self._hold_log("floor_%d_%d" % (lpid, int(pid)),
                           "[位置] 疑似掉层：P%d → P%d，y %.0f → %.0f（下沉 %.0fpx）"
                           "| 撤退中 guard=%d 回撤%d次 最近距边%s"
                           % (lpid, int(pid), ly, y, y - ly,
                              1 if self._pos_guard else 0, self._retreat_n,
                              "-" if margin is None else "%.0fpx" % margin),
                           every=5.0)

    def _read(self) -> Optional[WorldState]:
        if self.snapshot is None:
            return self._ws_cache
        try:
            ws = self.snapshot()
        except Exception as e:
            self.log("[状态] 快照失败: %s" % e)
            return None
        if ws is not None and not ws.now:
            ws.now = time.perf_counter()
        self._ws_cache = ws
        return ws

    # ---------------------------------------------------------------- §5 状态分发
    def _edge_guard(self, ws: WorldState, strict: bool = False) -> bool:
        """临边/偏桩守卫的统一入口（2026-12-14）。返回 True = 调用方必须 return。

        `strict` 由**攻击态**传 True（2026-12-14）：站在红区里、但恰好解不出平台
        （`node is None`，掉层瞬间 / 坐标坏帧）时，攻击态必须先松手退出，哪怕退不
        了 —— 否则会继续在台边挥刀。而 `_t_patrol`/`_t_approach` 必须放行，否则
        每拍被拦在门口，既不回撤也不巡逻、也不打怪，一直愣到 stuck 3.5s。

        原来这套判断只在 `_t_patrol` / `_t_approach` 的**盒里有怪**分支、以及
        `_t_attack` 里各写一遍，盒里没怪时一处都不判。实战掉层路径正是这样：
        在 `ATTACKING` 挨一撞进红区 → `_t_attack` 判到 → `enter(PATROLLING)` →
        下一拍怪已经出盒（被打死或被撞开），`_t_patrol` 直接跳过去追怪 / 原地
        `DWELLING`，人就一直站在红区里，再挨一下必掉。用户 2026-12-14 复核指出。
        `_t_approach` 同样有洞：`can_reach()` 为 False 时它直接 `walk_to_x` 追怪，
        全程不看 `_pos_guard`，等于带着「我在危险区」的标记往更边上走。

        **换层阶段不判**（`_TRANSIT_PHASES`）：此时人在跳跃/爬绳中途，
        `walk_to_x` 会把换层动作打断；跳跃的落点本来就在台边。
        **tap 模式放行**：那套打法不靠按住键，`_pos_blocked` 自己也直接返回 False。
        """
        if self.patrol.phase in _TRANSIT_PHASES:
            return False
        node = self.platform_node(self.platform_of(ws))
        if not self._pos_blocked(ws, node):
            return False
        # 透传回撤结果（2026-12-14）：原来无条件 `return True`，而
        # `_retreat_from_edge` 在 `node is None`（掉层瞬间 / 坐标解不出平台）时
        # 什么都不做直接返回 False —— 于是 `_t_patrol` 第一行就被拦下，
        # 既不回撤、也不打怪、也不巡逻，一直愣到 stuck 3.5s 才脱困。
        if self._retreat_from_edge(ws, node):
            return True
        # 只要 platform_node 有效（node 非 None）：回撤 1.5s 超时也死死拦在门外、继续下一拍回撤，
        # 不让状态机跌回 ATTACKING 原地挨顶（2026-12-16）。只有 node is None（解不出平台）才
        # 按 strict 放行，防卡死。
        return bool(strict) or (node is not None)

    def _t_patrol(self, ws: WorldState) -> None:
        # 位置安全门先行（2026-12-14）：**不管盒里有没有怪**都要判。
        # 怪出盒那一刻正是最危险的一拍（刚被打死 / 被撞开，人还在红区里）。
        if self._edge_guard(ws):
            return
        if ws.can_reach():
            self.counters["attacks"] += 1
            self.enter(BotState.ATTACKING)
            return
        # 换层阶段不许被同层远怪拉走（2026-12-13）：此时人在过边/重试/恢复，
        # 半路切 APPROACHING 会把换层搁置。贴身怪仍由上面的 `can_reach` 接手。
        if ((self.patrol.phase not in _TRANSIT_PHASES
             or self._abort_transit_for_mob(ws))
                and self._should_approach(ws)):
            self.counters["approaches"] += 1
            self.enter(BotState.APPROACHING)
            return
        # 诊断（2026-12-12，只读）：把「战斗层这一拍到底有没有怪」说出来。
        # 15:46~16:13 那段 27 分钟 `[锁]`/`[怪]`/`[打击]` 一条没有，事后分不清是
        # 检测层没喂怪、还是喂了但状态机卡在别的门里。5s 限流，正常挂机不吵。
        if ws.fresh_target() is None:
            self._hold_log("diag_notgt",
                           "[诊断] 无目标：战斗层这一拍没收到怪（平台=%s）"
                           " → 对照 [诊断] 怪管线" % (ws.platform_id,),
                           every=5.0)
        if self.topo is None:
            # 文档外补丁的哨兵（2026-12-12）：topo 没注入时平台/巡逻两维全瘫，
            # 表现为「站着不动、一刀不出」，以前一句话都不说。
            self._hold_log("diag_topo",
                           "[诊断] topo 为空：本图拓扑没注入 → 巡逻与平台判定全瘫",
                           every=5.0)
            return
        self.patrol.tick(ws)
        self._watch_stuck(ws, want_move=self.patrol.phase is PatrolPhase.EXECUTE)

    # ---------------------------------------------------------------- 定点守桩（文档外）
    # ------------------------------------------------------------------ 拓扑注入
    def set_topo(self, topo: Optional[TopologyGraph]) -> bool:
        """认图之后把拓扑补进来（工程补丁，2026-12-02，不改文档任何规则）。

        `CombatEngine.build()` 在点「启动」那一刻就构造了 FSM，而那一拍视觉还
        没认出地图 —— `vision.topo` 是 None，FSM 与 patrol 各拿一份 None 的副本，
        之后再没人更新过。后果是四件事同时瘫：
          · `platform_of()` 恒 None → `_t_hold` 的「层」这一维整条失效，
            退化成只比 x（人站在底层、x 恰好压在桩位上就判定"到了"）
          · `goto_platform()` 第一行 `if self.topo is None: return False` → 永不上层
          · `patrol._observe` 拿不到 pid → 永远停在 OBSERVE（平台/全图巡逻原地不动）
          · `_t_unstuck` 二级「给失败边加惩罚换路」没有边可罚

        只换引用并丢掉按旧图算的路径，不动 state / phase，避免打断正在走的动作。
        """
        if topo is None or topo is self.topo:
            return False
        self.topo = topo
        self.patrol.topo = topo
        self.patrol.edges = []
        self.patrol.ei = 0
        self.patrol._last_edge = None
        self.patrol.cur = None
        self.patrol.phase = PatrolPhase.OBSERVE
        if self.state is BotState.ATTACK_ONLY_WAIT:
            # 启动那拍没有拓扑，`start()` 只能落到「仅攻击待命」（05 §2.1 里
            # 那是没路线可走时的兜底态）。现在图有了，得回巡逻态，否则
            # 平台/全图模式会一直原地炮台，永远不迈第一步。
            self.enter(BotState.PATROLLING)
        return True

    def _hold_log(self, key: str, msg: str, every: float = 3.0) -> None:
        """定点里「什么都不做」的分支要说话，但每 3 秒最多一句。

        用户 2026-12-02：走不到桩位却一声不响，现场没有任何证据。
        """
        now = time.perf_counter()
        if now - self._hold_log_t.get(key, -1e9) < every:
            return
        self._hold_log_t[key] = now
        self.log(msg)

    def _t_hold(self, ws: WorldState) -> None:
        """定点守桩：偏离先回位（**路上一律不打**），圈内只打不追。

        用户 2026-12-01 定的三条：
          1. 回位途中不打，优先归位；
          2. 追怪不超出攻击距离 → 这里根本不追（不调 _should_approach）；
          3. 桩位是一个区域不是一个点 → 半径 = k × 一个身位宽。

        2026-12-02 补：**桩位是「平台 + x」两维**。这张图 P1/P6/P12/P18 的 x 区间
        互相重叠，只比 x 会让站在底层的角色判定「已到桩位」，永远不往绳子走。
        """
        a = self.anchor
        if a is None:
            # 没有桩位就退回文档原本的「原地炮台」，不自己发明行为
            self._hold_log("anchor", "[定点] 没有桩位（地图没认出 / 没标），先原地打")
            self._t_attack_only(ws)
            return
        if ws.world_pos is None:
            # 地图没认出 / 黄点丢了：不拿旧坐标乱走（会走过去发现全错），能打就打
            self._hold_log("wpos", "[定点] 世界坐标没解出（黄点/卷轴），先不动")
            if ws.can_reach():
                self.counters["attacks"] += 1
                self.enter(BotState.ATTACKING)
            return
        ax = float(a["x"])
        pid = a.get("pid")
        cur = self.platform_of(ws)
        # 人在绳上：左右键在客户端里无效，`_hold_return` 的横走必然超时。
        # 2026-12-10 实跑就是这条：开场挂在 L8 绳顶（x=784），定点要横走到
        # x=622，3 次「走位 目标+622 实到+784 | 3.71s 超时」→ 卡死脱困随机跳
        # → 人从绳顶直接摔到 P1（y 225），一步跨完整张图，后面才被迫去硬刚
        # P4→P5 那 21 次连跳。所以先脱绳，落地后下一拍再正常判层。
        if getattr(ws, "climbing", False):
            # 脱绳手法（2026-12-10 用户实测改定）：**按住方向键再按跳**才能松绳。
            # 单独按方向键在绳上既不移动也不脱绳（15:27 实跑连按左 11 秒 x 一直是
            # 784），所以老办法「按 Down 滑到底」虽然有效（15:45 实测 y=31→174），
            # 但要等 1.2s 以上，而且人挂在绳顶时白滑一段。横跳一次 0.6s 就离开，
            # 还能朝桩位方向落。
            #
            # 顺序很关键：**先关绳判定再跳**。落地那一两帧人还在绳轴 ±24 的吸附
            # 区里，不先关就是「跳一下 → 又判回绳上 → 再跳」的无限连跳。反过来，
            # 万一是 bias 未标定在地面上被误判（174 < 175 那次），这一脚跳完
            # 也就结束了，站稳 0.8s 就能把 bias 标出来。
            self._hold_log("rope", "[定点] 人在绳上 → 朝桩位方向横跳脱绳", every=1.0)
            if self.rope_off is not None:
                self.rope_off(1.8)
            x_now = float(ws.world_pos[0])
            direction = "right" if ax >= x_now else "left"
            if not self.motion.jump_step(direction, get_player_y=self.get_player_y):
                # 没等到落地（撞墙 / 又挂回去）：退回已验证有效的顺绳下滑
                self._hold_log("rope_down", "[定点] 横跳没落定 → 退回按 Down 顺绳下滑",
                               every=3.0)
                self.motion.slide_down_rope(self.get_player_y,
                                            stop_event=self.stop_event)
            return
        # cur 读不到时不拿它否定桩位（吸附失败会让人永远在走位里打转）
        wrong_floor = (pid is not None and cur is not None and int(cur) != int(pid))
        if pid is not None and cur is None:
            # 桩位有层、但人现在在哪一层不知道 —— 这时候「层」这一维等于关闭，
            # 退化成只比 x。用户实测的「没走到桩位就开打」就是这个状态，
            # 必须说出来，否则日志会骗人（看着像正常工作）。
            if self.topo is None:
                self._hold_log("notopo2", "[定点] 没有拓扑：无法判断层，只能按 x 判到位"
                               "（可能停在别层就开打）", every=10.0)
            else:
                self._hold_log("nocur", "[定点] 解不出当前平台（坐标没吸附上），"
                               "层判定暂不可用", every=10.0)
        if wrong_floor or abs(float(ws.world_pos[0]) - ax) > self.hold_radius:
            # 只有「该回位却没回位」时才留现场：这是走不到桩位唯一能一眼看出
            # 原因的读数（层判定靠 cur/pid，坐标靠 x/y，拓扑在不在也得知道）。
            self._hold_log(
                "where", "[定点] 未到位：x=%.0f y=%.0f 层=P%s 桩位=P%s(x=%.0f) 拓扑=%s"
                % (float(ws.world_pos[0]), float(ws.world_pos[1]),
                   cur if cur is not None else "?", pid if pid is not None else "?",
                   ax, "有" if self.topo is not None else "无"), every=5.0)
            if wrong_floor:
                if self.topo is None:
                    # 没有拓扑就只能在本层横向走，永远上不去 —— 必须说出来
                    self._hold_log("notopo", "[定点] 在 P%s，桩位在 P%s，但本图没有"
                                   "拓扑，换不了层" % (cur, pid), every=10.0)
                else:
                    self._hold_log("floor", "[定点] 在 P%s，桩位在 P%s → 先换层"
                                   % (cur, pid), every=8.0)
            # 层判定不出来时**不许横走**（2026-12-10）：
            # 吸附没恢复就按 x 走，人可能正悬空/在绳上（snap 掉了一两帧），
            # 迈一步就是掉层。这里和下面「x 到位但层未知 → 先等吸附恢复」
            # 是同一条规矩的另一半。
            # **topo 为 None 要留口子**：那种图 cur 永远是 None，堵掉横走等于
            # 让人原地站桩，永远回不到桩位。
            if cur is None and self.topo is not None and pid is not None:
                self._hold_log("nocur_walk",
                               "[定点] 层未知（吸附没恢复）→ 不横走，等判定",
                               every=5.0)
                return
            self._hold_return(ws, ax, pid)
            return
        if pid is not None and cur is None:
            # x 到位了，但人在哪一层不知道 —— 不判到达、也不横走。
            # 横走可能走到错层再掉下来（这就是「同层回位被换层挡住」的反面），
            # 而判到达就是用户报的「还没走到桩位就开打」。
            # 爬绳 / 跳跃那几帧 platform_id 本来就是空的，等吸附恢复即可。
            self._hold_log("nocur_at", "[定点] x 已到位但解不出当前平台 → 先等吸附恢复",
                           every=5.0)
            return
        if ws.can_reach():
            self.counters["attacks"] += 1
            self.enter(BotState.ATTACKING)

    def _check_focus(self, key: str = "focus", every: float = 5.0) -> bool:
        """走位前确认前台是不是游戏窗口（返回 False 时本拍动作跳过）。

        2026-12-02 实跑根因：点完 HUD 的「启动 / 确定」，前台留在 HUD 上，
        Pico 发出的 HID 按键全被 HUD 吃掉。抓屏走 `BitBlt(hwnd)` 直读窗口 DC，
        不受前台影响 —— 于是坐标照读、日志照打，看起来像在走，实际角色
        一步没动（日志特征：「走位 2.5s 实到 = 起点」）。

        用户 2026-12-02 改口径：**不在前台就停脚本，不自动切前台**。
        `ui/hud.py::_poll_combat` 每 60ms 查一次、真停（停视觉 + 停状态机）；
        这里只负责让本拍动作先跳过并留下现场证据。
        """
        if not self.hwnd:
            return True
        try:
            from .window import foreground_hwnd, title_of
            fg = foreground_hwnd()
        except Exception:
            return True
        if fg == self.hwnd:
            return True
        try:
            name = title_of(fg) or "?"
        except Exception:
            name = "?"
        self._hold_log(key, "[焦点] 游戏不在前台（当前「%s」），按键大概率无效" % name,
                       every=every)
        return False

    def _hold_return(self, ws: WorldState, ax: float, pid) -> None:
        """走回桩位。被撞离本层就先 goto_platform，再用世界坐标走 x。"""
        self.hold_returns += 1
        self._check_focus("focus_hold")
        cur = self.platform_of(ws)
        if (pid is not None and cur is not None and int(cur) != int(pid)
                and self.topo is not None):
            self.log("[定点] 被挤离 P%s → 先回 P%s" % (cur, pid))
            ok = self.goto_platform(int(pid), deadline=time.perf_counter() + 20.0)
            if self.state is not BotState.PATROLLING:
                return                         # goto 途中被判卡死，交给 UNSTUCK
            if not ok:
                # goto 超时/无路可走时**不能**继续在本层横走：本层的 x 范围与桩位
                # 层重叠，走两步就会「到达」一个假的桩位坐标，下一拍又层不对、
                # 又去换层 —— 实跑里就是这个死循环（2026-12-02 日志
                # 「走到 P12 超时」紧接着「目标+489 到达」）。原地收工，下一拍重试。
                self._hold_log("goto_fail",
                               "[定点] 换层没成功（P%s → P%s），本拍不横走，下一拍再试"
                               % (cur, pid), every=5.0)
                return
        # 容差下限 16px：0.3R 在 k=1.0 时只有 11px，走位闭环会左右摆动
        tol = max(int(self.hold_min_tol),
                  int(round(self.hold_radius * self.hold_tol_ratio)))
        # goto 之后人已经换了层，边界要按**新**平台取，否则会被旧平台的 x 范围卡住
        ws_now = self._read() or ws
        # 超时按距离给：05 §4.1 的 3.5s 是「走一小段」的默认值，定点回位动辄
        # 几百 px（实测 P1 内 517px，117px/s 要 4.4s），固定 3.5s 必然中途断，
        # 于是每 3.5 秒松一次键重走 —— 人看起来走走停停、半天挪不动。
        # 直接复用巡逻那套「距离/标准速度×1.6，下限取默认值」的算法。
        to = max(float(self.hold_timeout), float(self.patrol._walk_timeout(ax)))
        # interrupt=None → 按用户要求「回位途中不打」；但停止/重排事件照样要认，
        # 否则点了「确定」或停止，人还会把这段回位走完再理你。
        self.motion.walk_to_x(
            ax, self.get_player_x, tolerance=tol,
            platform_bounds=self.platform_bounds(self.platform_of(ws_now)),
            interrupt=None, timeout_sec=to, stop_event=self.stop_event)
        self._watch_stuck(ws, want_move=True)

    @staticmethod
    def _gap_of(ws: WorldState, t) -> Tuple[float, float]:
        """怪锚点相对**两个盒子中更近的那个**的溢出量 (dx, dy)，盒内就是 (0, 0)。

        2026-12-11 起和 `WorldState.in_box_now()` 用同一份口径（`anchor_of` +
        `rect_gap`）：判定说「打不到」时，这里必须能打出同一组数，否则日志和闸门
        各算各的。原来只算前盒 —— 身后回身盒里的目标（`needs_turn`）明明是合法的，
        日志却写「溢出 260」，被误读成空挥。
        两个盒都没有（离线用例）才退回 (-1, -1)，调用方据此判「没盒可判」。
        """
        ax, ay = anchor_of(t)
        cands = [rect_gap(r, ax, ay) for r in (ws.attack_rect, ws.rear_rect) if r]
        if not cands:
            return (-1.0, -1.0)
        return min(cands, key=lambda g: g[0] + g[1])

    @staticmethod
    def _box_side(ws: WorldState, t) -> Tuple[str, float, float]:
        """怪此刻落在**前盒 / 后盒 / 两盒外**的哪一个，返回 (侧, 溢出x, 溢出y)。

        出手日志要的就是这一刻的答案（2026-12-11 用户要求）：判定发生在 `_t_attack`，
        而 `motion.attack()` 在 `turn_wait`（0.07s）之后才按下去 —— 这 70ms 里人可能
        已经走过、怪已经跑出盒，`[出手]` 若只写「前盒」就成了事后美化。
        所以这里在**按攻击键之前**现算，溢出 >0 就说明这一刀是擦着盒边挥出去的，
        和退出时的 `[打击] 出框` 是两个时刻，不能混着读。
        """
        ax, ay = anchor_of(t)
        front = rect_gap(ws.attack_rect, ax, ay) if ws.attack_rect else (-1.0, -1.0)
        rear = rect_gap(ws.rear_rect, ax, ay) if ws.rear_rect else (-1.0, -1.0)
        f_ok = front == (0.0, 0.0)
        r_ok = rear == (0.0, 0.0)
        if f_ok and r_ok:
            # 两盒重叠（射程小于半格时理论可能）→ 报前盒，转身与否不影响这一刀
            return ("前", 0.0, 0.0)
        if f_ok:
            return ("前", 0.0, 0.0)
        if r_ok:
            return ("后", 0.0, 0.0)
        # 都不在 → 取更近的那个写方向 + 真实溢出（这才是「框外」的铁证）
        cands = [("前", front), ("后", rear)]
        cands = [c for c in cands if c[1][0] >= 0.0]
        if not cands:
            return ("无盒", -1.0, -1.0)
        side, gap = min(cands, key=lambda c: c[1][0] + c[1][1])
        return (side + "盒外", gap[0], gap[1])

    def _log_no_reach(self, ws: WorldState, t) -> None:
        """攻击态因「两个盒子里都没有它」退出时说话（2026-12-03）。

        用户实测「空挥」，但日志里只有 `巡逻↔攻击` 的高频进出，分不清是
        「打死了（正常）」还是「框抖了」。这行把怪锚点、玩家位置、距、
        两盒溢出**一次打全**（2026-12-11 加玩家坐标与距）：

          · `溢出 y 大、x 很小` → 相邻层的怪（纵向盒没排干净）
          · `溢出 x 大、y 很小` → 距离开外了（射程设太大 / 怪被击退）
          · `观测 0.50s 前` → 已经没有真实观测，纯靠速度外推在补刀
          · `距 x` 和 `溢出 x` 差得离谱 → 两次判定不是同一拍（那才是 bug）

        0.4s 限流：一场混战每秒最多两三行，不会把日志淹掉。

        **先判是不是「换目标」**（2026-12-11）：本行是**退出那一拍**才写的，
        最多比出刀晚 0.4s，且用的是**当前锁定目标**。实测一局两条「出框」，
        一条是刚打完 8px 的怪、锁换上 579px 外的新目标（打出「距591 溢出331」），
        一条是走位把盒子推走 41px —— 都是换目标的假象，会被当成空挥统计。
        所以当前目标 != 上一刀真打中的那个时，只写一行「换目标」并 return，
        不产出 `出框`，让「出框」重新只表示「这一刀的目标真出盒了」。
        """
        now = time.perf_counter()
        if now - self._reach_log_t < 0.4:
            return
        self._reach_log_t = now
        tid = getattr(t, "track_id", None)
        if self._last_hit_track is not None and tid != self._last_hit_track:
            self.log("[打击] 换目标（不是这一刀的目标）刚打 轨迹%s → 现锁 轨迹%s"
                     % (self._last_hit_track, tid))
            return
        ax, ay = anchor_of(t)
        ox, oy = self._gap_of(ws, t)
        rect = ws.attack_rect
        box = ("前盒(%d,%d,%d,%d)" % tuple(rect)) if rect else "无盒"
        px, py = (ws.player_xy if ws.player_xy else (0.0, 0.0))
        dist = ((ax - float(px)) ** 2 + (ay - float(py)) ** 2) ** 0.5
        age = now - float(getattr(t, "last_update_ts", now))
        self.log("[打击] 出框 | 怪锚(%d,%d) 玩家(%d,%d) 距%.0f %s 溢出 x%.0f y%.0f"
                 " | 观测%.2fs前 朝%s"
                 % (ax, ay, px, py, dist, box, ox, oy, age,
                    "右" if ws.facing >= 0 else "左"))

    def _dir_of(self, t) -> str:
        return "right" if getattr(t, "relative_direction", "right") == "right" else "left"

    def _report_hits(self, now: float) -> None:
        """60s 出手汇总（2026-12-14 删掉 tap 后只剩 hold 一套口径）。

        hold：`起手%d` = 按住动作的次数（一次按住可能管客户端连砍十几刀），
              `断按%d` = 由于换向而松手重按的次数，`缺帧退态%d` = 因「连续 N 拍
              不在盒里」而退态的次数（判 `_ATK_MISS_N` 够不够），
              `按住%.1fs` = 本窗口内攻击键真正按着的累计时长 —— **这条最能证明
              长按生效**：它应该接近窗口时长 × 站着打怪的时间占比。
        """
        if now - self._hit_report_t < 60.0:
            return
        self._hit_report_t = now
        held = self._atk_held_sum + (
            max(0.0, now - self._atk_t0) if self._atk_down else 0.0)
        self._atk_held_sum = 0.0
        if self._atk_down:
            # 正在按着：窗口从这里重新起算，否则下一窗口会把同一段重复累加。
            self._atk_t0 = now
        # 「按住占比」是 hold 的命脉：它接近 100% 说明一直按着让客户端连砍；
        # 掉到 50% 以下说明一直在断按（锚点抖 / 位置守卫在反复触发）。
        # 放键原因单列（2026-12-12 用户要求）：`怪已死` 高 = 正常打完了；
        # `out_of_anchor` / `plat_edge` 高 = 一直被撞出安全区，攻击时间被走位吃掉。
        _rel = " ".join("%s%d" % (k, v)
                        for k, v in sorted(self._rel_cnt.items(), key=lambda x: -x[1])
                        if v)
        self.log("[出手] 60s hold 起手%d 断按%d 缺帧退态%d 按住%.1fs 均距%d"
                 " | 吞键重转%d 背身放弃%d | 松手 %s | 回撤 %d 次 均%.2fs | 最近 %s"
                 % (self._atk_starts, self._atk_breaks, self._atk_miss_exit, held,
                    int(self._hit_dsum / max(1, self._hit_n)), self._atk_turn_fix,
                    self._atk_abandon,
                    _rel or "-",
                    self._retreat_n,
                    self._retreat_ms / max(1, self._retreat_n), self._hit_last))
        self._atk_starts = 0
        self._atk_breaks = 0
        self._atk_miss_exit = 0
        self._atk_turn_fix = 0
        self._atk_abandon = 0
        self._rel_cnt = {}
        self._retreat_n = 0
        self._retreat_ms = 0.0
        self._hit_n = 0
        self._hit_dsum = 0
        self._hit_side = [0, 0]

    @staticmethod
    def _rear_only(ws: WorldState, t) -> bool:
        """怪**只落在回身盒里、不在前盒里** —— 视觉哑火时「转身被吞」的几何证据。

        （2026-12-12 用户拍板补的判据，缺的正是 `facing_vis == 0` 那段盲区。）

        盒子口径见 `mainview.attack_boxes()`：朝右时前盒 `[px-bx, px+rx]`、回身盒
        `[px-rx, px+bx]` —— 回身盒**就是转身之后的前盒**。所以「怪只在回身盒」的
        含义是「转身就能打到，而盒子的朝向（=视觉信念）还停在反侧」，即当前实际
        朝向与 `_atk_dir` 相反。前提由调用方保证：走到这里时 `_atk_dir == want`，
        而 `want` 是 `relative_direction`（纯几何 `ax >= px`）—— 两个方向加起来只有
        「发的键没生效」这一种解释。

        两盒在 `[px-bx, px+bx]` 重叠，重叠区**一律按前盒算**（与 `_box_side()` 的
        处理同口径）：怪贴脸落在交叠区时转身与否都能打到，不构成吞键证据，误判
        只会白断一次连击。

        边界：`behind_x=0` 时回身盒恰好是另一侧前盒、与前盒只在 `x=px` 相接，判据
        照旧成立；`attack_rect`/`rear_rect` 缺失（离线老用例）时没有几何可比 → 不判。
        """
        if t is None or not ws.attack_rect or not ws.rear_rect:
            return False
        try:
            ax, ay = anchor_of(t)
            if rect_gap(ws.attack_rect, ax, ay) == (0.0, 0.0):
                return False                   # 前盒里（含重叠区）→ 不是吞键
            return rect_gap(ws.rear_rect, ax, ay) == (0.0, 0.0)
        except (TypeError, ValueError):
            return False

    def _turn_wrong(self, ws: WorldState, now: float, t=None) -> bool:
        """**纯证据**：这一刀的朝向事实还错着（不判纠偏额度）。

        与 `_turn_swallowed()` 的分工（2026-12-12 拆分）：那个回答「该不该再重转
        一次」，这个回答「事实是不是还错着」。额度用尽后 `_turn_swallowed()` 恒
        False，但「背身」这件事并没好 —— `_hold_tick` 的「背身放弃」分支要的正是
        这条**不会被额度掐断**的证据，否则只能把判据抄一遍。

        三个条件必须同时成立：
          ① `hold_turn_grace > 0`（= 整套纠偏的总开关）且 `_atk_dir` 有效；
          ② 距那记 `face()` 已超过 `hold_turn_grace`；
          ③ **视觉确认过**的方向与 `_atk_dir` **相反**；视觉一次都没确认过时
            （`facing_vis == 0`）退回 `_rear_only()` 的几何证据。

        为什么 ③ 必须用 `facing_vis` 而不是 `facing`：`facing` 初值是 1（右），
        视觉哑火时它一直停在 1。拿它当「视觉说人在右边」，朝左打怪就会被判成
        「转身被吞」，每进一次 ATTACKING 白断两次按。`facing_vis` 只有凑够
        `visual_stable` 批同向才从 0 变成 ±1，正好就是「视觉可信」那道门。

        ③ 的盲区（2026-12-12 补）：`facing_vis == 0` 不是「方向对」，而是「没有
        证据」。这时不纠偏的话，转身被吞就一直没人管 —— 而承接了「怪在不在盒里」
        这件事的盒子本身就是那次的证据：`_rear_only()` 成立即证明键没生效。
        代价只有「松一次键重转」，上限 `hold_turn_retry` 兜住，风险比放任背身
        空挥小得多。

        为什么计时用 `_faced` 而不是 `_atk_t0`：`_atk_t0` 会被 60s 汇总窗口重设
        （`_report_hits` 里 `_atk_t0 = now`），拿它计时会让纠偏在窗口边界被推迟。
        `_faced[1]` 记的正是那记转身键发出去的时刻，语义干净。

        已知边界：`_faced` 被 `enter()` 清成 None 时不判 —— 那说明手里没有可信
        事实，宁可维持现状也不重转（重转是主动断招，宁可不做）。
        """
        if self.hold_turn_grace <= 0.0:
            return False
        d = self._atk_dir
        if d not in ("left", "right"):
            return False
        f = self._faced
        if f is None or f[0] != d:
            return False
        if (now - float(f[1])) < self.hold_turn_grace:
            return False
        vis = int(getattr(ws, "facing_vis", 0) or 0)
        if vis:
            return vis != (1 if d == "right" else -1)
        return self._rear_only(ws, t)          # 视觉哑火 → 只剩几何证据

    def _turn_swallowed(self, ws: WorldState, now: float, t=None) -> bool:
        """额度**内**的「转身被吞」：`_turn_wrong()` 成立且纠偏次数还没用完。

        额度（`hold_turn_retry`，默认 2）是止损：重转要主动松一次键、断一招，不能
        无限断下去。额度用尽后不在这里继续死磕，交给 `_hold_tick` 的「背身放弃」
        分支退态重进（`enter()` 会把额度复位）。
        """
        if not self._atk_down:
            return False
        if self._atk_turn_retry >= self.hold_turn_retry:
            return False
        return self._turn_wrong(ws, now, t)

    def _swing_left(self, now: float) -> float:
        """离当前这一刀播完还剩多久（秒）；`hold_swing_sec = 0` 返回 0 = 不等。

        **必须按相位取余**：hold 是「按住让客户端自己连砍」，`_atk_t0` 只是按下
        那一刻，之后的刀一刀接一刀循环。直接写 `_atk_t0 + hold_swing_sec - now`
        只在第一刀准，第二刀起就偏掉整整一个周期。

        取 `hold_swing_sec`（用户实测 0.63~0.75，默认 0.70）：宁可在刀尾多等
        50ms，也别把方向键卡在硬直尾巴上。
        """
        if self.hold_swing_sec <= 0.0 or self._atk_t0 <= 0.0:
            return 0.0
        return self.hold_swing_sec - (now - self._atk_t0) % self.hold_swing_sec

    def _hold_tick(self, ws: WorldState, t, want: str) -> None:
        """长按模式的一拍：起手 / 维持续命 / 换向（等这一刀播完再重按）。

        2026-12-14 删掉 tap 的 `_strike` 之后这是唯一出手路径：按住，让客户端
        自己连砍。所以这里**没有任何后摇等待** —— 脚本侧 0ms，节奏
        全归客户端；唯一的周期性动作是每 `hold_refresh`（默认 0.45s）补一枪 `KD`
        压看门狗。

        三类「断一招」的动作（换向 / 转身被吞 / 背身放弃）都**不在当拍重按**：
        `KU` 不打断客户端正在播的挥刀，0ms 后发出去的方向键会被吞。统一压
        `attack_cd_until`，由 `_t_attack` 开头的冷却门挡到这一刀播完。
        """
        now = time.perf_counter()
        # 纠偏额度复位：视觉确认了 `_atk_dir` → 前面那次「被吞」已经修好了。
        if self._atk_down and self._atk_turn_retry and self._atk_dir in ("left", "right"):
            _v = int(getattr(ws, "facing_vis", 0) or 0)
            if _v == (1 if self._atk_dir == "right" else -1):
                self._atk_turn_retry = 0
        # ---- 换向：必须先松 → **等这一刀播完** → 再转 → 再按
        #
        # 按着攻击键时客户端正在播攻击动作（实测 0.63~0.75s），`KU` 并不会打断它。
        # 同拍发出去的 `face()` 会被客户端吞掉 → 人实际没转 → 以为转了照样砍 →
        # 背身。原来这里只是「松键后同拍立刻重按」，所以每次换向都白吃一次
        # 「转身被吞」（grace 0.40 < swing 0.63，时序上必撞）。2026-12-12 用户
        # 拍板：松键后把 `attack_cd_until` 压到「这一刀播完 + turn_wait」，下一拍
        # 由 `_t_attack` 开头的冷却门挡住，cd 到期再从起手分支发 face —— 一次
        # 干净必中的转身，比「先被吞 → 过 grace → 再重转」更快也更省额度。
        #
        # `hold_swing_sec = 0`（关掉等待）时 `wait` 为 0，退回老行为。
        if (self._atk_down and self._atk_dir != want
                and not self._within_turn_deadzone(ws, t)):
            wait = self._swing_left(now)
            _from = self._atk_dir
            self._release_attack("换向")
            self._atk_breaks += 1
            if wait > 0.0:
                self.log("[出手] 换向 %s→%s，等 %.2fs（这一刀播完）后重转"
                         % ("右" if _from == "right" else "左",
                            "右" if want == "right" else "左", wait))
                self.attack_cd_until = now + wait + self.turn_wait
                self._report_hits(now)
                return
        elif self._atk_down and self._turn_swallowed(ws, now, t):
            # ---- 转身被吞纠偏（2026-12-12 用户拍板）
            #
            # 换向那记 `face()` 撞在上一刀的收招硬直里会被客户端吞掉，而硬件回执
            # 照样成功 → `_atk_dir` 记成新方向 → 之后每拍都认为「已经朝对了」，
            # 一直背身空挥到那只怪出盒。判据见 `_turn_swallowed()`。
            #
            # 动作仍是「主动松一次键」，但**不在同拍重按**（同上一条：0ms 后发
            # 方向键还在硬直里）。松完压 `attack_cd_until`，下一拍照常走起手
            # 分支重走 face → attack_down，不需要新的转身控制流。
            #
            # 日志的「视觉=」三态（2026-12-12 用户要求）：`facing_vis == 0` 表示
            # 视觉一次都没确认过，这一刀是**靠后盒几何**判出来的 —— 打成「左」会
            # 误导排查（看着像视觉说人朝左，其实是没读数）。
            _vis = int(getattr(ws, "facing_vis", 0) or 0)
            self._atk_turn_retry += 1
            self._atk_turn_fix += 1
            wait = self._swing_left(now)
            self.log("[出手] 转身被吞（视觉=%s 指令=%s），等 %.2fs 后重转 %d/%d"
                     % ("右" if _vis > 0 else ("左" if _vis < 0 else "未知/后盒"),
                        "右" if self._atk_dir == "right" else "左",
                        wait, self._atk_turn_retry, self.hold_turn_retry))
            self._release_attack("转身被吞")
            self.attack_cd_until = now + wait + self.turn_wait
            self._report_hits(now)
            return
        elif self._atk_down and self._turn_wrong(ws, now, t):
            # ---- 额度用尽还在背身：不再死磕（2026-12-12 用户要求）
            #
            # 走到这里 = 「怪还在盒里（`in_box_now` 并集，含回身盒）× 视觉/几何
            # 证明朝向仍反 × 重转额度已用完」。原来这一路让 `_turn_swallowed()`
            # 永久 False：既不重转也不退态，按住空挥到怪自己走出回身盒 —— 正是
            # 用户看到的「前框没怪还一直空挥」。
            # 现在松键退态，`enter()` 复位额度，下一拍 `_t_patrol` 重新进
            # ATTACKING 再试一轮：把「永久空挥」换成「一轮一轮的重试」，而且
            # 每一轮都看得见日志。同样要等这一刀播完，否则重进的起手 face 照样被吞。
            wait = self._swing_left(now)
            self._atk_abandon += 1
            self.log("[出手] 背身放弃：重转额度 %d/%d 用尽，等 %.2fs 后松键退态（第 %d 次）"
                     % (self._atk_turn_retry, self.hold_turn_retry, wait,
                        self._atk_abandon))
            self._release_attack("背身放弃")
            self.attack_cd_until = now + wait + self.turn_wait
            self._report_hits(now)
            self.enter(BotState.PATROLLING)
            return
        if not self._atk_down:
            # ---- 起手
            # 同向不再空按方向键（2026-12-14 用户实测「起手往前微幅移动」）：`face()`
            # 就是点一下方向键，客户端收到必然往那边走 1~3px —— 明明已经朝对，还要
            # 为这记转身付一次微位移（外加拿满 `turn_wait` 70ms）。
            # `facing_vis` 是视觉**连续确认**后才写的（FacingEngine.visual_note 的
            # `visual_stable` 帧数门），不是「我们刚发的键的回显」，可以当事实用。
            # 只有方向相反、或视觉一次都没确认过（0）时才发转身键兜底。
            # 只有「本轮攻击内已经面对 want 且视觉也确认一致」时才跳过转身键；
            # 刚进入 ATTACKING（_faced is None）时必须发一次 face(want)，防止陈旧/冻结的
            # facing_vis（如大量「中」背面帧）导致跳过转身并无限背身空挥。
            want_dir = 1 if want == "right" else -1
            vis = int(getattr(ws, "facing_vis", 0) or 0)
            already_faced = (self._faced is not None and self._faced[0] == want and vis == want_dir)
            if not already_faced:
                if now < self._swing_busy_until:
                    self.attack_cd_until = max(self.attack_cd_until,
                                               self._swing_busy_until + self.turn_wait)
                    return
                if not self.motion.face(want):
                    self._faced = None
                    self._strikes += 1
                    self.log("[出手] #%d 轨迹%s 长按起手失败：转身键没发出去"
                             % (self._strikes, getattr(t, "track_id", "-") or "-"))
                    self.attack_cd_until = time.perf_counter() + 0.05
                    return
                time.sleep(self.turn_wait)
            # `_faced` 两种情况都记：它是「这一刀起手时的朝向事实」，`_turn_wrong()`
            # 拿它的时刻判「转身被吞」。跳过转身时不记会拿上一次的旧时刻去判。
            self._faced = (want, time.perf_counter())
            if not self.motion.attack_down():
                self.log("[出手] 按住攻击键失败，本拍放弃")
                self.attack_cd_until = time.perf_counter() + 0.05
                return
            self._atk_down = True
            self._atk_dir = want
            self._atk_t0 = self._atk_kd_t = time.perf_counter()
            self._atk_miss = 0
            self._strikes += 1
            self._atk_starts += 1
            # 换目标检测（`_log_no_reach` 第 2377 行那段）靠这个轨迹号：
            # 原来只在 `_strike` 里写，2026-12-14 删 tap 时漏搬过来 ——
            # 不补的话「出框」永远是真空挥统计，换目标的假出框会全算进去。
            self._last_hit_track = getattr(t, "track_id", None)
            # 观测：hold 的「一刀」= 一次起手，几何只在这里记一次。按住期间锚点
            # 漂移是常态，逐拍记会让 60s 汇总的「最近」永远是抖动值。
            side, ox, oy = self._box_side(ws, t)
            _dist = int(float(getattr(t, "distance", 0.0) or 0.0))
            age = ("-" if t is None else
                   "%.2fs前" % max(0.0, now - float(getattr(t, "last_update_ts", now))))
            self._hit_last = ("#%d 轨迹%s 距%d %s 锚(%d,%d) 溢出x%.0f y%.0f 观测%s 朝%s"
                              % (self._strikes, getattr(t, "track_id", "-") or "-",
                                 _dist, side, anchor_of(t)[0], anchor_of(t)[1], ox, oy, age,
                                 "右" if want == "right" else "左"))
            self._hit_n += 1
            self._hit_dsum += _dist
            self._hit_side[0 if want == "right" else 1] += 1
        elif now - self._atk_kd_t >= self.hold_refresh:
            # ---- 续命：固件 2.0s 收不到任何命令就对按下的键 `release_all()`。
            # `KD` 幂等，重发只是刷新固件的 last_cmd，不会造成重复按键或抖动。
            self.motion.attack_down()
            self._atk_kd_t = time.perf_counter()
        # ---- 每拍刷锁，**不是只在续命时刷**
        #
        # `lock_sec`(0.30) < `hold_refresh`(0.45)：只在续命时刷会留 0.15s 真空期，
        # 那段 `ws.facing` 交给视觉（毒模板恒 left）→ `in_box_now()` 用错朝向算前盒/
        # 回身盒 → 判成「怪出盒」→ 白断一次按。每拍刷的成本只是两句内存赋值。
        _lock_want = (self._atk_dir
                      if (self._atk_down and self._atk_dir in ("left", "right"))
                      else want)
        if self.lock_facing is not None:
            try:
                self.lock_facing(_lock_want, self.lock_sec)
            except Exception:
                pass
        self._report_hits(now)

    def _pos_blocked(self, ws: WorldState, node=None) -> bool:
        """位置安全门（hold 专用）：人被顶出安全区就先松手走位，别当木桩。

        2026-12-12 用户提出：一直按住攻击键时，被怪撞出定点范围、或被顶到平台
        边缘掉下去，脚本还站在原地挥刀 —— 那就成木桩了。优先级**高于「盒里有怪」**：
        打得着也得先站对地方。

        成对阈值（`*_break` 触发 / `*_resume` 解除）不是冗余：单阈值会在边界线上
        鬼畜（被顶出 1px → 松手 → 走回 1px → 又按住）。回位途中必须走到 `resume`
        内圈才允许重新开打。

        **解除条件要留 `retreat_tol` 的宽容**（2026-12-12 死锁修复）：回撤由
        `walk_to_x` 执行，它在离目标 `tolerance` 内就判到位返回 —— 若解除仍要求
        `margin >= resume`，回撤就永远差那 12px 解除不了。实测后果是 27 分钟
        747 条「回撤 → 0.02s 到位」却一条攻击都没有（16:19 那次）。

        **只用世界坐标**：`anchor.x` 与平台 `x_min/x_max` 都是世界口径，拿画面 x
        去比会差一整个相机偏移（`_escape_micro` 收过这个教训）。没有世界坐标就
        不判 —— 与 `_t_hold`「世界坐标没解出就先不动」同口径，宁可维持现状。

        只在**跳变那一刻**松键并记日志；已经是 guard 状态时不再重复刷屏。

        `node` 可由调用方传入（2026-12-12）：同一拍里 `_pos_blocked` 与
        `_retreat_from_edge` 必须拿**同一张平台**算阈值。各算一遍时实测会打架
        （16:19:53 按 91 宽台判临边，16:19:56 回撤却按 1187 宽台算目标）。
        """
        if ws.world_pos is None:
            return self._pos_guard
        px = float(ws.world_pos[0])
        a = self.anchor
        if a is not None and a.get("x") is not None:
            d = abs(px - float(a["x"]))
            out, back = d > self.drift_break, d <= self.drift_resume
            reason, detail = "out_of_anchor", "偏离桩位 %.0fpx" % d
            brk, rsm = self.drift_break, self.drift_resume
        elif self.mode in ("platform", "full"):
            # 2026-12-14：`full` 模式原来落到下面的 `else: return False` —— 全图模式
            # 等于完全关掉了临边保护，宽台上照样会被怪顶出平台掉下去。全图模式本来
            # 就是逐平台巡逻，`platform_of()` / `platform_node()` 与平台模式同源，
            # 下游 `_retreat_from_edge()` 也不卡 `mode`，这里放开即可共用同一套保护。
            node = node if node is not None else self.platform_node(self.platform_of(ws))
            if node is None:
                # 这里原来是完全静默的：坐标解不出平台时日志一条都没有，排查
                # 「回撤 0 次」只能靠反推 bias 兜底有没有跑过。加限流日志（5s）。
                _t = float(getattr(ws, "t", 0.0) or 0.0)
                if _t - getattr(self, "_node_miss_t", -99.0) >= 5.0:
                    self._node_miss_t = _t
                    wp = getattr(ws, "world_pos", None)
                    self.log("[位置] 临边判定跳过：解不出当前平台"
                             "（pid=%s pos=%s 吸附=%s）"
                             % (None if ws is None else ws.platform_id,
                                "无" if wp is None else "(%.0f,%.0f)" % (wp[0], wp[1]),
                                "-" if ws is None else str(getattr(ws, "snap", "-"))))
                return self._pos_guard
            brk, rsm = self._edge_limits(node)
            margin = min(px - float(node.x_min), float(node.x_max) - px)
            self._last_margin = margin    # 掉层遥测用（见 `_watch_floor`）
            out = margin < brk
            back = margin >= rsm - self.retreat_tol
            reason = "plat_edge"
            detail = "距平台边 %.0fpx（宽 %.0f → %.0f/%.0f）" % (
                margin, float(node.x_max) - float(node.x_min), brk, rsm)
        else:
            return False
        if self._pos_guard:
            if back:
                self._pos_guard = False
                # 退出危险区后重置跳脱身冷却（2026-12-16）
                self._hop_ts = -1e9
                self.log("[位置] 回到安全区（%s），可以重新开打" % detail)
        elif out:
            self._pos_guard = True
            self._release_attack(reason)      # 唯一放键出口，同时累加原因计数
            self.log("[位置] %s：%s（break %.0f / resume %.0f）→ 先松手走位"
                     % (reason, detail, brk, rsm))
        return self._pos_guard

    def _edge_limits(self, node) -> Tuple[float, float]:
        """平台临边阈值：**跟着当前技能射程走**，再按平台宽收缩。

        红区基准 = `reach_x × edge_reach_k`（默认 1.0）。2026-12-14 先按
        「攻击范围 +10%」(1.1) 落定，2026-12-16 用户实机拍板改回 **1.0 =
        安全距离与攻击范围一样**：1.1 时射程 130 → 红区 143，人最近只能站到
        离边 143，而攻击盒外沿只有 130 —— 锚点落在台边 13px 内的怪永远在盒外
        （「边缘怪物达不到」）。

        为什么必须解耦：红区和射程是同一个物理量的两面 —— 人要站在「刚好够得着
        台边怪」的位置。射程变了它必须跟着变，写死任何一个值都会在下一次改射程
        后失效。历史上的 `min(brk, reach - retreat_tol)` 就是为补这个错位打的
        第二道补丁（把 150 压成 83 治抽搐），本次一并删掉 —— 只留一条源头公式，
        不再互相追着改。

        为什么 1.0 也不会踩红线：`_approach_margin = brk + retreat_tol(12)`，
        `walk_to_x` 容差 12 正好抵消，人停在离边 ≈ brk（130）处，攻击盒外沿
        px+130 刚好盖住台边；被怪击退 60~80px / 走位超调真正进红区时由
        `_pos_blocked` 触发回撤到 resume（brk×1.3 / brk+80 兜底）管，滞回在。

        为什么还要 `min(..., 0.30 × w)`：156px 窄台 0.30w = 47 < 143，不收缩的话
        整台永远是红区、永远不攻击（本图 24 个平台里 20 个窄于 300px）。
        0.30 / 0.45 保证「平台中心一定算安全」。

        `rsm` 一起跟随（`brk × edge_resume_k`，默认 1.3）：只抬 brk 不抬 rsm 时，
        远程技能（reach 260 → brk 286）会出现 rsm 200 < brk，滞回被下面的兜底
        压成 2px，回撤一触发就反复重置、原地鬼畜。

        **`edge_resume` 现在是兜底值，不再参与正常路径**（2026-12-14）：写死 200
        是 brk 83 时代的值，brk 涨到 143 后间隔仍有 57px，但那 17px 富余全是白走
        的路（回撤距离 212px 里 8%）。跟着 brk 走之后，射程再变也不会错位。
        """
        w = max(1.0, float(node.x_max) - float(node.x_min))
        try:
            reach = float(self.attack_reach_x())
        except Exception:
            reach = 0.0
        # 取不到射程（技能库缺失）才退回写死的 edge_break，正常路径不走这里
        base = reach * self.edge_reach_k if reach > 0.0 else self.edge_break
        brk = min(base, 0.30 * w)
        want_rsm = max(brk * self.edge_resume_k, brk + self.edge_resume_gap)
        if reach > 0.0:
            rsm = min(want_rsm, 0.45 * w)
        else:
            rsm = min(max(self.edge_resume, want_rsm), 0.45 * w)
        if rsm <= brk + 2.0:          # 极窄台（<20px）兜底，别让 break ≥ resume
            rsm = brk + 2.0
        return max(4.0, brk), rsm

    def _retreat_from_edge(self, ws: WorldState, node=None) -> bool:
        """`plat_edge` 触发后往平台内侧真走一段（2026-12-12 用户要求）。

        原来 `_t_patrol` / `_t_approach` 在 blocked 时直接 `return`：攻击键是松了，
        但人还站在悬崖边上等 —— 怪只要再撞一下就直接掉下去（用户亲眼看到过）。
        现在取离得近的那一边，退到该边内侧 `eff_resume`，退到位后 `_pos_blocked`
        自然解除（滞回在那边判）。

        **目标点要比安全线再往里 `retreat_pad`**（2026-12-12 死锁修复）：
        `walk_to_x` 离目标 12px 就判到位返回，目标正好压在 `resume` 上时，人会停在
        `resume - 12` 而解除条件要求 `resume` —— 于是每一拍「回撤 0.02s 到位」、
        守卫永不解除、`_t_attack`/`_t_approach` 全被挡在门外，27 分钟一刀不出。
        窄台把富余量夹掉：`resume` 已吃到 0.45×宽，再往里会顶到另一侧（`max(0,…)`
        是防极端窄台 `resume > 半宽` 时算出负数、反而往危险边沿缩）。

        **`interrupt=None` 是硬要求**：回撤途中盒里有怪也不许让行，否则
        `walk_to_x` 第一步就被 `interrupt_check` 截断、return，下一拍仍 blocked，
        再退一次又被截 —— 人永远退不回去。

        `node` 由调用方传入（与 `_pos_blocked` 同一张台，理由见那边注释）。
        """
        node = node if node is not None else self.platform_node(self.platform_of(ws))
        if ws.world_pos is None or (node is None and (self.anchor or {}).get("x") is None):
            return False
        px = float(ws.world_pos[0])
        bounds = (float(node.x_min), float(node.x_max)) if node is not None else None
        a = self.anchor or {}
        if a.get("x") is not None:
            # 定点模式：blocked 的原因是「偏离桩位」，回撤目标就是桩位本身
            target = float(a["x"])
            tag = "回桩位"
            brk, rsm = self.drift_break, self.drift_resume
        else:
            brk, rsm = self._edge_limits(node)
            half = 0.5 * max(1.0, float(node.x_max) - float(node.x_min))
            pad = max(0.0, min(self.retreat_pad, half - rsm))
            d_lo, d_hi = px - float(node.x_min), float(node.x_max) - px
            if d_lo <= d_hi:
                target, tag = float(node.x_min) + rsm + pad, "往左内侧"
            else:
                target, tag = float(node.x_max) - rsm - pad, "往右内侧"
            target = min(max(target, float(node.x_min) + 1.0), float(node.x_max) - 1.0)
            # 上一拍没到位 → 这一拍起手先跑跳一步（2026-12-14 用户拍板）。
            #
            # 为什么不是单纯拉长超时：被怪顶着走实测只有 43px/s（日志 12:25:28
            # 1.5s 只走 65px），把超时拉到 3.2s 等于原地多挨三四下撞；跑跳一次
            # 横移 56~70px，还能躲开贴脸怪的一次冲撞。
            #
            # 三个前置条件都要满足：
            #   ① 同一目标（±24px）—— 换了平台 / 换了边就别跳，方向可能是反的；
            #   ② 还差 60px 以上 —— 快到了就老实走，别冲过头；
            #   ③ 内侧还有 80px 富余 —— 跳完会再往前飞 60，另一侧边缘撞不得。
            ti = round(target)
            prev = self._retreat_miss_target
            margin_now = min(d_lo, d_hi)
            need_hop = (
                (prev is not None and abs(ti - prev) <= 24.0
                 and abs(target - px) >= 60.0)
                or (margin_now < 80.0 and abs(target - px) >= 40.0)
            )
            if need_hop:
                far = float(node.x_max) if target > px else float(node.x_min)
                room = abs(far - target)
                now_t = time.perf_counter()
                if room >= 80.0 and (now_t - self._hop_ts) >= 1.5:
                    self._hop_ts = now_t
                    self.log("[位置] 回撤跳脱身（距边 %.0fpx，还差 %.0fpx）"
                             % (margin_now, abs(target - px)))
                    self.motion.jump_step(
                        "right" if target > px else "left",
                        get_player_y=self.get_player_y,
                        get_player_x=self.get_player_x)
                    nx = self.get_player_x()
                    if nx is not None:
                        px = float(nx)
        t0 = time.perf_counter()
        ok = self.motion.walk_to_x(
            target, self.get_player_x,
            tolerance=self.retreat_tol,
            platform_bounds=bounds,
            timeout_sec=1.5,
            stop_event=self.stop_event,
            interrupt=None)
        dt = time.perf_counter() - t0
        self._retreat_n += 1
        self._retreat_ms += dt
        self._retreat_t = time.perf_counter()   # 掉层遥测：3s 内算「撤退中」
        # 1s 限流（2026-12-12）：这一行原来每拍一条，卡死那 27 分钟里 747 条全被它
        # 占满，`[锁]`/`[打击]`/`[走位]` 一条都没留下，事后根本看不出现场。
        self._hold_log("retreat",
                       "[位置] 回撤 → 目标 x=%.0f（现 %.0f，%s，%.0f/%.0f，%.2fs%s）"
                       % (target, px, tag, brk, rsm, dt, "" if ok else " 未到位"),
                       every=1.0)
        self._watch_stuck(ws, want_move=True)
        # 记下这一拍是否走到位，供下一拍决定要不要起手跳（见上面注释）。
        # 跳出一次后就清标记，避免每拍都跳、一路弹跳出门。
        self._retreat_miss_target = None if ok else round(target)
        return ok

    def _t_attack(self, ws: WorldState) -> None:
        now = time.perf_counter()
        # 0) **位置安全门提到冷却门之前**（2026-12-14 用户复核）：hold 下收招后摇有
        #      ~0.77s，原来冷却判断在最前面，人被撞进红区的这一拍先被 `return` 吃掉，
        #      **必须等收招结束才回撤** —— 而击退 60~80px 早够把人推出平台了。
        #     现在判到就松手（`_pos_blocked` 是唯一放键出口）+ 当拍回撤 + 退态。
        #     共用 `_edge_guard`：它把 `node` 只算一次，`_pos_blocked` 与
        #     `_retreat_from_edge` 拿的是同一张台（那边注释要的硬要求，原来各算一遍）；
        #     并且它带 `_TRANSIT_PHASES` 放行 —— 原来这块没判换层，跳台/爬绳中途被撞
        #     会调 `walk_to_x` 把换层动作打断。
        #     实测不会误判卡死：回撤单次上限 1.5s，而 `_watch_stuck` 的 `stuck_sec` 是 3.5s。
        if self._edge_guard(ws, strict=True):
            self.enter(BotState.PATROLLING)
            return
        # 0.5) **后摇里不做任何决策**（2026-12-11 用户拍板 2，删「刚出刀就退态」）。
        #
        # 原来每一拍（40Hz）都重新判 `can_reach()`：这一刀刚发出去，下一批检测
        # 一到、锚点稍漂，就立刻 `enter(APPROACHING/PATROLLING)` 走开或去追，
        # 后摇还没结束人已经在动。实测一局 `攻击歼灭→巡逻中` 361 次、
        # `攻击歼灭→靠近怪物` 235 次，平均每 1.5 刀抖一次 —— 每一轮抖完再回来
        # 都要重新转身挥一刀，空挥就是这么滚出来的。
        # 冷却期只等，不改状态、不发键、不写日志；后摇一过再判。
        if now < self.attack_cd_until:
            return
        # 0.6) **玩家没定位就不做决策**（2026-12-11）：没有玩家坐标就没有攻击盒，
        #      `in_box_now()` 会直接否掉，但这里要**主动**说话 —— 否则日志上只看到
        #      「站着不动」，分不清是「怪都没了」还是「人物识别丢了」。
        #      状态保持不变（不是退巡逻）：定位一回来这一刀就接上。
        if ws.player_xy is None:
            # hold 下没有攻击盒就没有「维持」的理由：先松手。按着键却不知道按的是
            # 哪个方向，等定位一回来方向可能已经错了（2026-12-12）。
            if self._atk_down:
                self._release_attack("玩家未定位")
            if getattr(ws, "target", None) is not None:
                self._hold_log("atk_noplayer", "[打击] 跳过：玩家未定位（无攻击盒）")
            return
        t = ws.fresh_target()
        # 1) 当拍真的在盒里 → 出手（与 can_reach 统一用 inset=0.0，避免进出攻击态来回抖动）。
        if t is not None and ws.in_box_now(t):
            # 贴脸/重叠先拉距再打（2026-12-16）；退无可退 / 冷却中返回 False 照常打
            if self._try_pull_close(ws, t, now):
                return
            self._atk_miss = 0          # 回到盒里：缺帧计数清零（hold 去抖用）
            want = self._dir_of(t)
            self._hold_tick(ws, t, want)
            return
        # 2) 怪已死 / 目标消失 → 立即松键退态，不留余帧续出下一刀空挥。
        if t is None:
            if self._atk_down:
                self._atk_miss_exit += 1
                self._release_attack("怪已死")
            self.enter(BotState.PATROLLING)
            return
        # 3) 不在盒里 → 按 hold_miss_n 决定几拍退态
        self._atk_miss += 1
        if self._atk_miss < self.hold_miss_n:
            return
        # 起手保护窗（默认 0 = 不保护，与「立即松」一致）
        if (self.hold_protect > 0.0 and self._atk_down
                and now - self._atk_t0 < self.hold_protect):
            return
        if self._atk_down:
            self._atk_miss_exit += 1
            # **先松键再退态**（2026-12-12）：`enter()` 里也会松，但那是通用出口，
            # 而这里要的是「怪死的那一刻就松」，不能等 enter() 前面那堆日志/统计
            # 走完，更不能因为某个分支提前 return 就把键留在按下状态。
            self._release_attack("出盒" if t is not None else "怪已死")
        if t is None:
            self.enter(BotState.PATROLLING)
            return
        self._log_no_reach(ws, t)
        # 换层阶段不切追怪（2026-12-13）：清完绳底贴身怪 / 怪被击退出盒时，
        # 原来会顺手进 APPROACHING 把人拉走，换层同样被搁置。
        can_appr = ((self.patrol.phase not in _TRANSIT_PHASES
                     or self._abort_transit_for_mob(ws))
                    and self._should_approach(ws))
        self.enter(BotState.APPROACHING if can_appr else BotState.PATROLLING)

    def _walk_diag(self, why: str) -> str:
        """`[走位]` 行尾归因（**只读**，2026-12-13）：距当前目标怪多远 + 同一目标第几次被打断。

        为什么需要：实机 `[走位]` 99/100 是「让行中断」、p50 只有 0.39s，而
        `[打击] 出框` 的 p50 是 **213px** —— 一直在锁同层的远怪，走两步就被近怪截住、
        再锁远怪。可原来的日志只有「目标/实到/差/耗时」，看不出「在追谁、多远、
        第几次被打断」，于是没法判断该加目标黏性还是压打断灵敏度。

        **不改任何决策**：追怪距离没有上限是用户 2026-12-03 定的
        （「远处有怪不过去」是 bug），这里只把已有的量记下来。
        """
        ws = None
        snap = getattr(self, "snapshot", None)
        if callable(snap):
            try:
                ws = snap()
            except Exception:
                ws = None
        t = None
        if ws is not None:
            fn = getattr(ws, "fresh_target", None)
            t = (fn() if callable(fn) else getattr(ws, "target", None))
        tid = getattr(t, "track_id", None) if t is not None else None
        crossed = "让行" in (why or "")
        if crossed:
            if tid is not None and tid == self._walk_tid:
                self._walk_n += 1
            else:
                self._walk_n = 1 if tid is not None else 0
            self._walk_tid = tid
        parts = []
        if t is not None:
            d = getattr(t, "distance", None)
            if d is not None:
                parts.append("距怪+%.0f" % float(d))
        if crossed and self._walk_n > 1:
            parts.append("同一目标第%d次" % self._walk_n)
        return ("  " + " ".join(parts)) if parts else ""

    def _approach_interrupt(self) -> bool:
        """逼近走位的让行闸门：暂停/热重排 **或**「只缩远端 9px 的盒」里有怪。

        为什么不直接用 `interrupt_check`：它内部的 `can_hit` 在距怪 ≈94px 就成立
        （攻击盒外沿），于是人刚擦到边缘就被打断进 ATTACKING，`approach_stop`
        形同虚设 —— 实机 60s 统计「起手16 / 出盒16 = 100%」，出框时溢出 x 只有 0~8px。
        内缩 9px（`_APPROACH_INSET`）后打断点 ≈86px，人离怪远一点，接触伤害会降；
        **代价是距刀光只剩 9px 余量，出框数可能回升**（几何必然，不是内缩失效）。

        `in_box_now(inset=...)` 只缩**远离玩家中心**的那一侧：前盒 `[px, px+95]`
        的近端 `px` 保持不动，脚下不会出现「贴身却判盒外」的盲区（旧版两侧对称缩
        留了 36px 盲区，走位阻塞期间会直接顶到怪身上）。

        **人物/锚点为空的情形照旧返回 False**：`in_box_now` 自己会在
        `player_xy is None` / 没目标时返回 False，与原来行为一致（宁可多走一步，也不会
        因为定位丢了就停在半路）。暂停那一路必须自己判，`in_box_now` 不知道暂停。
        """
        try:
            if bool(getattr(self.driver, "paused", False)) or self._halt.is_set():
                return True
        except Exception:
            pass
        try:
            ws = self._read()
        except Exception:
            ws = None
        if ws is None:
            return False
        try:
            return bool(ws.in_box_now(inset=_APPROACH_INSET))
        except Exception:
            return False

    def _t_approach(self, ws: WorldState) -> None:
        # 临边守卫放到最前（2026-12-14）：`can_reach()` 为 False 时这一段会直接
        # `walk_to_x` 追怪，原来全程不看 `_pos_guard` —— 红区里追怪等于往边上走。
        if self._edge_guard(ws):
            return
        t = ws.fresh_target()
        if t is None:
            self.enter(BotState.PATROLLING)
            return
        if ws.can_reach():
            self.counters["attacks"] += 1
            self.enter(BotState.ATTACKING)
            return
        center = getattr(t, "center", None)
        if center is None or ws.player_xy is None or ws.world_pos is None:
            # 没有世界坐标就绝不瞎走：混用坐标不报错，只会朝错误方向走到墙边 / 掉层
            self._hold_log("approach_nowpos", "[逼近] 缺世界坐标，先不走", every=5.0)
            self.enter(BotState.PATROLLING)
            return
        # 画面 px → 世界 px：运行环境固定 100% 缩放（用户 2026-12-03 定），抓屏像素
        # 与世界坐标 1:1，所以「人物的世界 x + 怪在画面上的水平差」就是怪的世界 x。
        # **绝不能把 center[0] 直接当世界 x** —— 两者差一整个相机偏移，方向都会反。
        mob_wx = self._mob_world_x(ws, center)
        if mob_wx is None:
            self._hold_log("approach_nowpos", "[逼近] 缺世界坐标，先不走", every=5.0)
            self.enter(BotState.PATROLLING)
            return
        # 别瞄准怪中心（2026-12-03）。原来直接瞄 center，停止只靠 interrupt；检测是
        # 异步的（实测 ~12fps / 80ms 一帧），相向而行一帧就差 20~40px，interrupt 晚
        # 一拍就是「走到怪脸上被撞才打」。留一个 approach_stop 的空档，自己停在刀光
        # 边缘，怪再挪一拍也已经进盒。
        sign = 1.0 if float(center[0]) >= float(ws.player_xy[0]) else -1.0
        target_wx = mob_wx - sign * float(self.approach_stop)
        # 走位超时按距离给（用户 2026-12-03）。原来写死 3.0s，配上 420px 上限刚好够；
        # 上限删掉后同平台另一头（600~900px）要走 5~7s，3s 到点就会中途退回
        # PATROLLING 再重进 APPROACHING，表现为「走到一半停一下再走」。
        # `_walk_timeout` 自带 3.5s 下限（05 §4.1 的默认值），比写死的 3.0 更宽松。
        ok = self.motion.walk_to_x(
            target_wx, self.get_player_x,
            tolerance=self.approach_tol,
            platform_bounds=self.platform_bounds(self.platform_of(ws)),
            safe_margin=self._approach_margin(ws),
            # 内缩 18px 的盒才算到位（2026-12-13）：直接用 interrupt_check 会在
            # 距怪 94px 就松手，`approach_stop=60` 从未生效。
            interrupt=self._approach_interrupt,
            timeout_sec=self.patrol._walk_timeout(target_wx),
            stop_event=self.stop_event,
            diag=self._walk_diag)
        if self.motion.last_walk_fail == "被停止":
            # 暂停 / 测谎接管 / 停止：不是卡死，直接交还控制权（2026-12-13）。
            # 这里原来**漏传 `stop_event`**（全仓 9 处走位里唯一一处），于是接管后
            # 这段走位仍然空转到距离推导的超时才退：实机 10:42:02 接管 →
            # 10:42:10 才 `[走位] 8.65s 超时8.6s`，而按键早被闸门全拦，人没动过。
            # 不记卡死、不累失败、不换台 —— 暂停不是这台平台的错。
            return
        if self.motion.last_walk_priority_interrupted:
            # 打断 ≠ 现在能打（2026-12-10，实跑日志挖出来的竞态）。
            # `interrupt_check`(=can_hit) 是 walk_to_x 每 10ms 轮询的，它读的是
            # `cache["ws"]`；返回 True 用的是**视觉帧 A**（盒里有怪）。等走位真的
            # return、下一拍 `_read()` 拿到的可能已经是**帧 B** —— tracker 重排后
            # 目标换成 600px 外那只。原来这里无条件 `enter(ATTACKING)`，于是
            # 「进攻击 → `[打击] 出框 溢出 x639` → 退出」空转一整轮。
            # 用**当拍** ws 再确认一次：真能打才进，否则本拍原地结束（下拍重来）。
            ws2 = self._read() or ws
            if ws2 is not None and ws2.can_reach():
                self.enter(BotState.ATTACKING)
            else:
                self._hold_log("approach_race",
                               "[逼近] 打断与当拍目标不一致（跨帧换人），本拍不进攻击态",
                               every=3.0)
            return
        self._watch_stuck(ws, want_move=True)
        # 走完一律回巡逻（2026-12-14）。原来只在 `not ok` 时退，`ok=True` 时留在
        # APPROACHING —— 而目标点被 `_approach_margin` 夹在离台边 `brk+tol` 处，
        # 怪要是站在台边（够不着），下一拍 `walk_to_x` 发现「已到位」立刻返回
        # ok=True，于是每拍 0.00s 空转、一刀不出，直到 stuck 3.5s。
        # 退出去让 `_t_patrol`/`_should_approach` 重新判，比死等在 APPROACHING 强。
        if self.state is BotState.APPROACHING:
            self.enter(BotState.PATROLLING)

    def _approach_margin(self, ws: WorldState) -> int:
        """逼近时留给平台边的安全边距（世界 px，交给 `walk_to_x` 夹目标点）。

        跟着 `_edge_limits` 的 break 走、最多 60：原来不传，吃全局
        `walk.safe_margin=25` —— 目标点可以停在离边 25px 处，正好落在临边红区里，
        追过去的落点本身就是危险点。
        **不动全局 `walk.safe_margin`**：`motion.climb_ladder` 读全局值夹起跳线，
        全局改大会把窄台斜跳夹死（P4 110px 台踩过这个坑）。

        **hold 模式取消 60 封顶**（2026-12-14）：红区已被射程压到 `brk`（见
        `_edge_limits`），这里若还封顶 60，落点 60 < brk → 每追一次就撞一次红区，
        正是「追怪↔回撤」抽搐的那一半原因。改成 `brk + retreat_tol`：
        `walk_to_x` 离目标 12px 就算到位，目标压在 `brk` 上时会停到 `brk-12`
        又越界，加一个容差正好抵消。tap 模式不按 hold 打，保持原封顶。
        """
        node = self.platform_node(self.platform_of(ws))
        if node is None:
            return 25
        brk = self._edge_limits(node)[0]
        return int(brk + self.retreat_tol)

    def _t_attack_only(self, ws: WorldState) -> None:
        """原地炮台：不巡逻，只打贴脸的怪。"""
        if ws.can_reach():
            self.enter(BotState.ATTACKING)
        # 攻击后回到这里继续待命
        elif self.state is not BotState.ATTACK_ONLY_WAIT:
            self.enter(BotState.ATTACK_ONLY_WAIT)

    def _t_unstuck(self, ws: WorldState) -> None:
        """§6.2 三级逃逸。同步执行，每一级都有上限。"""
        self.counters["unstuck"] += 1
        self._escape_stage += 1
        stage = self._escape_stage
        if stage == 1:
            self.log("[脱困] 一级：反向微动作 + 随机跳")
            self._escape_micro(ws)
        elif stage == 2:
            self.log("[脱困] 二级：给失败边加惩罚，重新寻路")
            e = self.patrol._last_edge
            if e is not None:
                self.penalize_edge(e)
            self.patrol.phase = PatrolPhase.PLAN
        else:
            self.log("[脱困] 三级：强制下跳重置")
            self.motion.down_jump(self.get_player_y, timeout_sec=1.2)
            self._escape_stage = 0
        self._stuck_ref = None
        self.enter(BotState.PATROLLING)

    def _flee_dir(self, ws: WorldState) -> Optional[int]:
        """脱困方向：**背离视野里那只怪** → +1 右 / -1 左 / None（分不出方向）。

        2026-12-12 替换掉原来的 `ws.facing` 来源。三条理由：
          · 原实现的**符号与注释相反**：写的是 `pos[0] + (140 if facing >= 0 else -140)`，
            注释却写「往反方向走」—— 朝右时它往右走，等于卡死时继续朝怪的/朝前的
            方向顶，越是卡住越往那边顶；
          · `ws.facing` 是**发键回执**，它回答的是「我们最后发了哪个方向键」，
            不回答「怪在哪边」。卡死这一拍它可能刚被一次没走动的走位写成旧值；
          · 这是一级脱困，目标只有一个：先离开卡住的那块地方。几何上要知道的
            只有「威胁在哪边」。

        **只取画面坐标的符号**：`player_xy` 与怪锚点都是画面口径，算出来的是
        「左/右」这一个 bit；真正的目标 x 仍由调用方用世界坐标算，两套坐标不混用。

        用 `ws.target` 而不是 `fresh_target()`：0.5s 前的怪定个左右也够用，
        比「没有方向」强；怪贴脸（`|dx| < _FLEE_MIN_DX`）才认为判不出。
        """
        t = ws.target
        if t is None or ws.player_xy is None:
            return None
        try:
            ax = float(anchor_of(t)[0])
            px = float(ws.player_xy[0])
        except (TypeError, ValueError, IndexError):
            return None
        dx = ax - px
        if abs(dx) < _FLEE_MIN_DX:
            return None
        return -1 if dx > 0 else 1

    def _escape_micro(self, ws: WorldState) -> None:
        pos = ws.world_pos or ws.player_xy
        if pos is None:
            self.motion.jump_step(None, stationary=True, get_player_y=self.get_player_y)
            return
        # 背离怪退 0.4s（走位函数自己闭环，这里只借它的按键时序）。
        # 优先用世界坐标：`walk_to_x` / `get_player_x` 全是世界口径，拿画面 x 加
        # 140 只是"碰巧方向对"，相机偏移一大就会朝反方向走。
        #
        # 方向来自 `_flee_dir()`，**不看 `ws.facing`**（2026-12-12，用户拍板）：
        # 原来那行 `140 if ws.facing >= 0 else -140` 的符号和「往反方向」的注释
        # 是反的，朝右时会顺着朝向顶出去 —— 卡死在怪身上时等于自己往怪身上走。
        # 视野里没怪 / 怪贴脸 → 随机一侧：一级脱困后面本来就要随机跳一次换高度，
        # 左右谁先谁后不影响结果。
        d = self._flee_dir(ws)
        if d is None:
            d = 1 if random.random() < 0.5 else -1
        back = float(pos[0]) + 140.0 * d
        self.motion.walk_to_x(back, self.get_player_x, tolerance=10,
                              timeout_sec=0.4, platform_bounds=None,
                              stop_event=self.stop_event)
        self.motion.jump_step(random.choice(["left", "right"]),
                              get_player_y=self.get_player_y)

    # ---------------------------------------------------------------- §6.1 卡死
    def _watch_stuck(self, ws: WorldState, want_move: bool) -> None:
        pos = ws.world_pos or ws.player_xy
        if not want_move or pos is None:
            self._stuck_ref = None
            return
        now = time.perf_counter()
        if self._stuck_ref is None:
            self._stuck_ref = (float(pos[0]), float(pos[1]), now)
            return
        x0, y0, t0 = self._stuck_ref
        if abs(float(pos[0]) - x0) > self.stuck_dx or abs(float(pos[1]) - y0) > self.stuck_dy:
            self._stuck_ref = (float(pos[0]), float(pos[1]), now)
            return
        if now - t0 >= self.stuck_sec:
            self._escape_stage = 0
            self.enter(BotState.UNSTUCK)

    # ---------------------------------------------------------------- 04 §6 换图
    def goto_platform(self, pid: int, deadline: Optional[float] = None,
                      verify_sec: float = 0.25) -> bool:
        """04 §6 步骤 2「图内导航」：从当前平台逐边走到 `pid`。

        完全复用巡航那套边执行（`patrol._run_edge` + 落点校验），不重写动作。
        与巡航的区别只有一个：**到了就返回**，不进入 DWELLING 继续下一个目标。
        """
        if self.topo is None:
            return False
        # 暂停 / 失焦期间根本不进换层（2026-12-10 用户指出）。
        # 原来只查 `self._halt`（热重排），没查 `stop_event`：一旦失焦暂停，
        # `walk_to_x` 会 0.00s 报「被停止」返回 False，这一层却把它当成真失败
        # —— 累 fails、给正常边打 penalize_edge、烧 plans 次数，切回游戏时
        # 计划已经脏了，还会 1 秒刷 4 次「第1/9段」把日志冲掉。
        if self.stop_event.is_set():
            return False
        if deadline is None:
            deadline = time.perf_counter() + 25.0
        path: List[PlatformEdge] = []
        ei = 0
        fails = 0
        # 规划次数（首次 + 惩罚后的每次重规划）。deadline 会按路 cost 续期，
        # 光靠时间兜不住「一直在换路但每段都失败」的情况，次数上限收一口。
        plans = 0
        # 单次换层导航的时间硬顶。deadline 会按「这条路要多久」自动续期，
        # 但续期不能没有上限：一次爬绳最坏 20s，无限续等于永远不返回。
        hard = time.perf_counter() + 90.0
        while time.perf_counter() < deadline:
            # 热重排（用户点「确定」）要能打断换层：不查这个的话，一次爬绳
            # 最坏 20s，点完等于没反应。返回后下一拍 `_apply_pending` 会按新计划走。
            if self._halt.is_set():
                self.log("[换图] 收到重排请求，中止换层")
                return False
            if self.stop_event.is_set():
                # 暂停 / 失焦：不记 fails、不惩罚边、不重规划，原样交回下一拍
                return False
            self._check_focus("focus_goto", every=8.0)
            ws = self._read()
            if ws is None:
                time.sleep(0.05)
                continue
            cur = self.platform_of(ws)
            if cur is None:
                time.sleep(0.05)
                continue
            if cur == pid:
                return True
            if not path or ei >= len(path):
                path = self.topo.find_path(cur, pid, extra_cost=self.edge_penalty)
                ei = 0
                if not path:
                    self.log("[换图] P%s → P%s 无路可走" % (cur, pid))
                    return False
                plans += 1
                if plans > 4:
                    # 连续换路还是到不了：多半这张图的路都走不通（或桩位本身
                    # 不可达），别在 90s 里空耗，交回定点下一拍再说。
                    self.log("[换图] 重规划 %d 次仍未到 P%s，本轮放弃"
                             % (plans - 1, pid))
                    return False
                # deadline 按这条路重估（2026-12-10 实跑）：原来 20/25s 是死值，
                # 而遗迹之墓4 从 P1 到 P22 是 10 段、cost 合计 23.2s —— 换向
                # P4→P5 以外的好路也一定在中途超时，白跑一趟还判「换层没成功」。
                # ×2.5 是给走位/爬绳的实际耗时与抖动留的余量（同 _walk_timeout 口径）。
                need = sum(x.cost for x in path) * 2.5 + 3.0
                deadline = min(max(deadline, time.perf_counter() + need), hard)
            e = path[ei]
            self.log("[换图] 第%d/%d段 %s P%s→P%s"
                     % (ei + 1, len(path), e.action, e.from_id, e.to_id))
            self.patrol._last_edge = e
            self.patrol._run_edge(e, ws, allow_interrupt=False)
            if self.stop_event.is_set():
                # 这一段被暂停打断：人还在半路，落点没意义。不能按失败记账
                # （否则一条好好的边会被白罚一次），直接交回下一拍重来。
                return False
            time.sleep(verify_sec)
            # 落点验证必须**等落地**再判。verify_sec 只有 0.25s，而跳跃滞空
            # 加坠落要 0.6~0.9s（P4 掉回 P1 是 157px，约 0.6s），0.25s 时
            # platform_of 基本必然是 None。2026-12-10 实跑就是死在这里：
            # None 走「读不到平台」分支只清路不惩罚 → penalize_edge 永远记不上
            # → A* 每拍都选回同一条 P4→P5，26 秒跳了 5 次全掉回 P1，
            # 直到 plans 上限放弃（日志里 5 次「第2/9段」后面紧跟「第1/9段」）。
            # 现在轮询到落地（platform_of 非空）或 1.2s 超时为止，再按真实落点判。
            t_v = time.perf_counter()
            ws2 = self._read()
            pid2 = self.platform_of(ws2) if ws2 is not None else None
            while pid2 is None and time.perf_counter() - t_v < 1.2:
                time.sleep(0.08)
                ws2 = self._read()
                pid2 = self.platform_of(ws2) if ws2 is not None else None
            if pid2 == e.to_id:
                ei += 1
                fails = 0
            elif pid2 == cur:
                # 原地没动：同一段再试一次，连败就惩罚换路（同 05 §6.2 二级）
                fails += 1
                # 退避一下再重试（2026-12-10）：走位若因为读不到坐标在 0.00s
                # 就返回，这里会 1 秒重试 4 次——既刷屏又把 CPU 空转掉。
                # wait() 在被要求停止时会立刻返回，不影响暂停响应。
                self.stop_event.wait(0.3)
                if fails >= self.edge_fail_max:
                    self.penalize_edge(e)
                    fails = 0
                    path = []
            elif pid2 is None:
                # 读不到平台：多半是人还在空中（verify_sec 只有 0.25s，跳跃滞空
                # 比它长），或者吸附还没恢复。这不是这条边的错 —— 惩罚它会把
                # 正常的跳跃边标脏。只清路，让下一拍按落地后的真实位置重规划。
                path = []
            else:
                # 落到第三个平台 = 这条边把人带偏了（不是成功，也不是原地没动）。
                # 原来只 `path = []` 重规划，什么代价都不记 → A* 每一拍都选出
                # 同一条最短路，于是死循环：2026-12-10 实跑在 P4→P5（ΔY=-72，
                # P5 是 P4 右上方悬挑、重叠 25px，起跳线就在悬挑正下方）连跳
                # 4 次，每次都撞 P5 底面被方向键推出 P4 边缘坠回 P1，26 秒白跑，
                # 直到 goto 的 deadline 到点报「走到 P22 超时」。
                # 记一次惩罚后，下一拍 find_path 会把这条边的代价抬高，
                # 换 P4→P2→P6→… 那条路（10 段，最大上跳只 -55）。
                # 换路之后旧边的连败计数不能带到新路径上，否则第一条边
                # 败两次就直接被标脏（fails 是跨路径累积的）。
                self.penalize_edge(e)
                fails = 0
                path = []
        self.log("[换图] 走到 P%s 超时" % pid)
        return False

    def goto_portal(self, portal_x: float, platform_id: Optional[int] = None,
                    tolerance: int = 18, timeout_sec: float = 25.0) -> bool:
        """04 §6 步骤 2+3：走到出口门所在 Foothold → 精确走到门 x → 发瞬时 Up。

        文档原文：
            2. 图内导航：使用 PlatformGraph 规划走到当前地图出口传送门所在的 Foothold
            3. 进门交互：`MotionController.walk_to_x(portal.x)` 精准到位后，发送瞬时 Up
        步骤 4（切图确认）不在这里 —— 由调用方等 OCR 换图，见 `core/travel.py`。

        返回 True 表示 Up 已发出；**不代表换图成功**（那要靠 OCR 确认）。
        """
        m = self.motion
        deadline = time.perf_counter() + max(5.0, timeout_sec)
        if platform_id is not None and self.topo is not None:
            if not self.goto_platform(int(platform_id), deadline=deadline):
                self.log("[换图] 到不了门所在平台 P%s" % platform_id)
                return False
        pid = platform_id
        if pid is None:
            ws = self._read()
            pid = self.platform_of(ws) if ws is not None else None
        x = self.get_player_x()
        if x is None:
            self.log("[换图] 读不到坐标，不能精走到门 x=%.0f" % portal_x)
            return False
        dist = abs(float(portal_x) - float(x))
        to = max(float(m.c_walk.get("timeout", 3.5)),
                 dist / max(1.0, self.patrol.walk_speed) * 1.6)
        ok = m.walk_to_x(float(portal_x), self.get_player_x, tolerance=tolerance,
                         stop_event=self.stop_event,
                         platform_bounds=self.platform_bounds(pid), timeout_sec=to)
        if m.last_walk_priority_interrupted:
            self.log("[换图] 走门途中被怪打断")
            return False
        if not ok:
            self.log("[换图] 没走到门口 x=%.0f（还差 %.0fpx）"
                     % (portal_x, abs(float(portal_x) - float(self.get_player_x() or portal_x))))
            return False
        m.release_dir()
        time.sleep(0.06)
        self.log("[换图] 已在门 x=%.0f，发 Up" % portal_x)
        return m.press_up()


    # ---------------------------------------------------------------- 失败边惩罚
    def penalize_edge(self, e: PlatformEdge) -> None:
        self._edge_pen[(e.from_id, e.to_id, e.action)] = time.perf_counter() + self.penalty_ttl

    def edge_penalty(self, e: PlatformEdge) -> float:
        until = self._edge_pen.get((e.from_id, e.to_id, e.action))
        return self.penalty_sec if (until and time.perf_counter() < until) else 0.0

    # ---------------------------------------------------------------- 坐标/平台
    def _pos(self) -> Optional[Tuple[float, float]]:
        if self.pos_getter is not None:
            try:
                p = self.pos_getter()
            except Exception:
                p = None
            # 注入实时读取器之后就不再回落快照：快照 player_xy 是画面坐标，
            # 而 05 §4 的 target_x / platform_bounds 都是世界坐标。混用不报错，
            # 只会让 walk_to_x 朝错误方向一路走到墙边 —— 宁可返回 None 让它超时。
            return (float(p[0]), float(p[1])) if p is not None else None
        ws = self._ws_cache
        return ws.player_xy if ws is not None else None

    def get_player_x(self) -> Optional[float]:
        p = self._pos()
        return float(p[0]) if p is not None else None

    def get_player_y(self) -> Optional[float]:
        p = self._pos()
        return float(p[1]) if p is not None else None

    def platform_of(self, ws: Optional[WorldState]) -> Optional[int]:
        """当前所在平台。只认 WorldCoord 吸附出来的结果。

        这里原来有个兜底：platform_id 为空时调 topo.platform_at() 再猜一次。
        那个函数底层是 nearest_platform()，只按 x 筛选、y 没有任何门限，永远返回
        一个平台 —— 人悬在半空（实测 y=45，而 P6 面在 y=-85）也会被塞给 P6，
        于是「明明在楼下两层却判定到位、原地开打」。
        而 WorldCoord.solve() 本来就用带 y_tol 的 snap() 算过一遍，这里再猜一次
        零信息增益，只注入错误。解不出就返回 None，让上层按「不知道在哪层」处理。
        """
        if ws is None or ws.platform_id is None:
            return None
        return int(ws.platform_id)

    def platform_node(self, pid: Optional[int]):
        if self.topo is None or pid is None:
            return None
        return self.topo._by_id.get(int(pid))

    def platform_bounds(self, pid: Optional[int]) -> Optional[Tuple[float, float]]:
        n = self.platform_node(pid)
        if n is None:
            return None
        # 2026-12-10 撤销过「窄平台两端内缩 20px」：本意是防踩空，实测反而有害。
        # P4 只有 110px 宽，内缩后 bounds=[-280,-210]，walk_to_x 内部还有一套
        # safe_margin=25 会再缩一次 → 可走区只剩 [-255,-235]，起跳线 -212.5 被
        # clamp 到 -235。实跑日志是「走位 目标-235 实到-211 差-24 | 0.60s 到达」：
        # 人根本没到 -235，停在 -211，离右边缘只剩 21px，比不内缩时更靠边 ——
        # 防踩空的目的完全没达到，还把起跳点推到了够不着的位置。
        # walk_to_x 的 safe_margin 已经承担了同一件事，不该叠第二层。
        return (n.x_min, n.x_max)

    def _mob_feet(self, t) -> Optional[float]:
        """怪物脚底（画面 y）。03 模板框贴外轮廓，底边就是脚底。"""
        bb = getattr(t, "bbox", None)
        if bb is None or len(bb) < 4:
            return None
        return float(bb[1]) + float(bb[3])

    def _mob_world_x(self, ws: WorldState, center) -> Optional[float]:
        """怪的世界 x（画面 px → 世界 px）。

        运行环境固定 100% 缩放（用户 2026-12-03 定），抓屏像素与世界坐标 1:1，
        所以「人物的世界 x + 怪在画面上的水平差」就是怪的世界 x。
        **绝不能把 center[0] 直接当世界 x** —— 两者差一整个相机偏移，方向都会反。
        """
        if center is None or ws.world_pos is None or ws.player_xy is None:
            return None
        try:
            return (float(ws.world_pos[0])
                    + (float(center[0]) - float(ws.player_xy[0])))
        except (TypeError, IndexError, ValueError):
            return None

    def _abort_transit_for_mob(self, ws: WorldState) -> bool:
        """全图模式下：换层途中一旦双脚踩在平地上且本层有可追怪，直接作废旧路径、先清本层。

        为什么只限 `full`（2026-12-13 用户定）：勾选平台 / 定点模式的路线是用户
        指定的，半路把路径作废等于不听指令；全图模式的路线是 A* 现算的，落脚层
        有怪就该就地清完再走，否则「跳到下层却把上层残怪全留着」。

        `grounded=False`（腾空跳）与 `climbing=True`（挂绳）时一律不动 —— 换层
        动作做到一半被中止，落点不可控。`_hold_log` 限流 2s，防每次 tick 刷屏。

        两道闸（2026-12-13 用户方案，13h 换台 4 次被中止 4 次后加）：
          1. **出发层免疫**：当前这一段还没离开起跳层（`_last_edge.from_id`，
             拿不到就退回 `p.cur`）时不中止 —— 都决定换层了，至少先离开出发层。
             13h 的死循环就是在这里：全图模式本来就是「扫屏 0.9s 无目标」才换层，
             脚下那张图的怪刷不完，一上来就中止等于永远起不来。
             口径是**当前这一段**的起跳层而不是整趟起点：多段路径在中间层落地
             确实该顺手清（用户 2026-12-13 定）。
          2. **熔断**：同一 `target_pid` 连续中止满 `_ABORT_MAX` 次 → 本次免疫
             直接换走，打一条 `[巡航] ... 免疫` 日志。按次数不按时间窗 ——
             13h 那 4 次间隔 60s，5 秒冷却根本抓不到。代价是「偶尔放过一次余怪」
        换「彻底不死循环」，用户 2026-12-13 明确接受。
        """
        if self.mode != "full":
            return False
        if self.patrol.phase not in _TRANSIT_PHASES:
            return False
        if not getattr(ws, "grounded", True) or getattr(ws, "climbing", False):
            return False
        if not self._should_approach(ws):
            return False
        pid = self.platform_of(ws)
        if pid is None:
            return False
        p = self.patrol
        # 熔断计数按目标站分桶：换站了就从 0 开始（_advance_stop / reset 也会清）
        tgt = p.target_pid
        if p._abort_tgt != tgt:
            p._abort_tgt = tgt
            p._abort_n = 0
        origin = getattr(p._last_edge, "from_id", None)
        if origin is None:
            origin = p.cur
        if pid == origin:
            return False            # 还在出发层，不许中止
        if p._abort_n >= _ABORT_MAX:
            self._hold_log("full_abort_immune",
                           "[巡航] 全图模式：P%s 连续中止 %d 次，本次免疫直接换走"
                           % (tgt, p._abort_n), every=2.0)
            return False
        p._abort_n += 1
        p.edges = []
        p.ei = 0
        p._last_edge = None
        p._retry_n = 0
        p.cur = pid
        if pid in p.stops:
            p.idx = p.stops.index(pid)
            p.phase = PatrolPhase.ARRIVED
        else:
            p.phase = PatrolPhase.OBSERVE
        self._hold_log("full_abort_transit",
                       "[巡航] 全图模式：落地层 P%d 有怪（出发 P%s），中止换层先清本层"
                       % (pid, origin), every=2.0)
        return True

    def _should_approach(self, ws: WorldState) -> bool:
        t = ws.fresh_target()
        # 能打到（含只需转身）就不用走过去
        if t is None or ws.can_reach():
            return False
        # 世界坐标缺失时不要进 APPROACHING：_t_approach 会在 3210 行立刻
        # 「缺世界坐标，先不走」退回 PATROLLING，下一拍 _should_approach 又判 True ——
        # 实测每秒互切 92~97 次，patrol.tick 一次都跑不到，连巡逻走位都被饿死。
        # 挡在门口后状态停在 PATROLLING，日志噪音也跟着消掉。
        if ws.player_xy is None or ws.world_pos is None:
            return False
        center = getattr(t, "center", None)
        if center is None:
            return False
        # 跨层怪不追（04 §8）：脚底口径，拿不到 bbox 才退回中心比较
        player_feet = float(ws.player_xy[1]) + _PLAYER_HALF_H
        mob_feet = self._mob_feet(t)
        if mob_feet is None:
            mob_feet = float(center[1]) + _PLAYER_HALF_H
        if abs(mob_feet - player_feet) > _SAME_FLOOR_DY:
            return False
        # 距离不设上限（用户 2026-12-03）。原来是 `distance > 420` —— 画面像素距离，
        # 把同平台另一头的怪全挡掉了，只追身边 420px 以内的（实测「远处有怪不过去」）。
        # 换成同平台判定：怪的世界 x 必须落在当前平台范围内。同层但被墙/断层隔开的
        # 另一块平台上的怪不追（追了走位也会被 platform_bounds 卡住、白耗一个超时），
        # 同平台的怪不管多远都走过去。拿不到世界坐标 / 平台边界时不卡，退回放开。
        wx = self._mob_world_x(ws, center)
        bounds = self.platform_bounds(self.platform_of(ws))
        if wx is not None and bounds is not None:
            if not (bounds[0] - APPROACH_PLATFORM_MARGIN
                    <= wx <= bounds[1] + APPROACH_PLATFORM_MARGIN):
                return False
        return True

    # ---------------------------------------------------------------- 诊断
    def describe(self) -> str:
        return "%s %.1fs | %s | 攻击%d 逼近%d 脱困%d 换态%d" % (
            self.state.value, time.perf_counter() - self.state_since,
            self.patrol.describe(), self.counters["attacks"],
            self.counters["approaches"], self.counters["unstuck"],
            self.counters["state_changes"])
