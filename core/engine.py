# -*- coding: utf-8 -*-
"""00 §3 双线程引擎：视觉产快照 / 战斗只消费（05 §8.1）。

这个文件存在的原因
------------------
同一套双线程必须同时给两个入口用：

    tools/probe_combat.py --live   命令行实跑
    ui/hud.py                      控制台里点「接管战斗」

以前这两段只能各写一遍，而 05 §8.1 这几条是踩了很多坑才对的：

* `pos_getter` 必须给**视觉线程实时写的坐标**，读 tick 快照会一路走到超时；
* `attack_box` 是 xywh，`attack_rect` 要四角，混用不报错但锁敌恒空；
* 锁敌（tracker.pick_target）有状态，只能在视觉线程算，战斗线程只读；
* 人物坐标没有就返 None，**绝不回落画面中心**。

抽到这里以后两个入口共用一份实现，改一处两边都生效。

两个类
------
`VisionEngine`   抓屏 → 02 人物 → 01 小地图/世界坐标 → 03 怪物追踪 → 04 锁敌 → 快照
`CombatEngine`   VisionEngine + MotionController + CombatFSM，提供 start/tick/stop

线程边界
--------
视觉线程**只写** `cache`（一个 dict）和几个引用型成员；战斗线程**只读**。
`switch_map()` 用 RLock 保护，因为 GUI 主线程也可能调它。
"""

from __future__ import annotations

import math
import os
import threading
import time
from typing import Dict, Optional, Tuple

from .combat import CombatFSM, WorldState, to_rect
from .config import get as _cfg_get
# 底部状态栏血/蓝条读数（2026-12-12）：纯函数 + 中位数滤波，无外部依赖。
# 这一层只负责「每帧算一次写进快照」，要不要喝、喝多少由 combat._maybe_potion 决定。
from .exptracker import ExpTracker
from .hpbar import BarReader
from .matcher import _iou
from .motion import MotionController

# 首帧等待：全库怪物扫描 470ms + 模型加载，6 秒没结果基本就是窗口不对
READY_TIMEOUT = 6.0

# ---- 自身误检过滤（2026-12-11 用户拍板）
# 判据是**双条件**，不是只看 IoU：
#   框中心落在玩家框（外扩 SELF_PAD）内  AND  IoU ≥ SELF_IOU_MIN
# 换白装后 YOLO 会把主角身体认成 蓝蜗牛/花蘑菇/木妖/红蜗牛：连续录 100s /
# 500 帧实测 68 次 IoU≥0.35（最高分 0.939、最大 IoU 0.64），锚点就在脚下，
# pick_target 选最近 → 锁死自己 → 对着空气挥刀（同局 [出手] 距≤10 占 33%）。
# 真怪贴脸时框会**戳出**玩家框、中心也偏出去（实测那批 IoU≤0.30），双条件
# 正好把它们留下；而且丢一帧检测只是让轨迹记一次 miss，不删轨迹。
SELF_IOU_MIN = 0.35
SELF_PAD = 8.0


_LOST_SEC = 0.5     # 人物丢失/恢复的日志去抖窗口（秒）。原来写死 5 帧 ≈ 0.5s@10fps


def _capture_fps_raw(cfg: dict):
    """读 `config.capture.fps` 的原始值；脏值 / 缺配置返回 None。

    不能写 `.get("fps", 60) or 0` —— None 会被 `or 0` 变成 0，然后被当成
    「不限速」，静默吃满一个核。所以这里把「读不出来」和「显式写 0」分开：
    读不出来 → None，显式 0 / 负数 → 原值返回，交给调用方决定含义。
    """
    try:
        return float((cfg.get("capture") or {}).get("fps", 60))
    except (TypeError, ValueError, AttributeError):
        return None


def frame_limiter(cfg: dict):
    """按 `config.capture.fps` 生成抓帧节流器，返回无参的 `wait()`。

    为什么要有这个：视觉循环原来是 `while: cap.grab()` **裸跑**，能跑多快跑多快。
    1366x768 的 BitBlt 单帧 5~10ms，等于白吃一个核；而下序检测链单帧要 8~20ms，
    60fps（16.7ms）本来就追不上 —— 结果是队列里堆的全是滞后帧、fps 统计虚高。
    用户 2026-12-12 把上限定到 30fps：识别/走位更新率 33ms 一帧，CPU 占用减半。

    `fps <= 0` 视为不限速（保留旧行为，方便 A/B 对比）。
    计时基准在 sleep **之后**刷新，所以实际周期 = max(1/fps, 抓帧耗时)，不随时间漂。
    """
    fps = _capture_fps_raw(cfg)
    if fps is None:          # 脏值/缺配置 → 回落默认 60，绝不是「不限速」
        fps = 60.0
    period = (1.0 / fps) if fps > 0 else 0.0
    last = [time.perf_counter()]

    def wait() -> None:
        if period <= 0.0:
            return
        gap = period - (time.perf_counter() - last[0])
        if gap > 0:
            time.sleep(gap)
        last[0] = time.perf_counter()

    return wait


def lost_frames(cfg: dict) -> int:
    """连续丢多少帧算「已丢失」（按 `_LOST_SEC` 换算，至少 3 帧）。

    原来 `engine` 里写死 `miss_run == 5`，本意是「连续约 0.5s 再报一条防刷屏」。
    锁到 30fps 之后 5 帧只有 0.167s，短暂遮挡就会刷密 —— 所以按实际帧率换算。
    不限速（`fps <= 0`）或读不出来时按 60fps 算（= 30 帧）：
    宁可多等一会儿，也不要在高帧率下把日志刷爆。
    """
    fps = _capture_fps_raw(cfg)
    if fps is None or fps <= 0:
        fps = 60.0
    return max(3, int(round(_LOST_SEC * fps)))


def strip_self_dets(dets, player_bbox, iou_min: float = SELF_IOU_MIN,
                    pad: float = SELF_PAD):
    """丢掉「把玩家自己整块包住」的检测，返回 (保留, 丢弃)。

    实战线程和 HUD 预览线程共用这一个口径 —— 两处各写一遍的话，预览里还会
    把主角画成一个怪框，看着像没修好。
    """
    if not dets or not player_bbox:
        return list(dets or ()), []
    try:
        x0, y0, w, h = [float(v) for v in player_bbox]
    except Exception:
        return list(dets or ()), []
    keep, drop = [], []
    for d in dets:
        try:
            bx, by, bw, bh = [float(v) for v in d.box]
        except Exception:
            keep.append(d)
            continue
        cx, cy = bx + bw / 2.0, by + bh / 2.0
        inside = (x0 - pad <= cx <= x0 + w + pad
                  and y0 - pad <= cy <= y0 + h + pad)
        if inside and _iou(d.box, player_bbox) >= iou_min:
            drop.append(d)
        else:
            keep.append(d)
    return keep, drop


def _miss_text(tag: str, frames: int, miss: int, why: dict,
               rescued: int = 0) -> str:
    """一行人物丢失统计的正文（写文件与发日志共用，保证两边数字一致）。

    rescued 是「±24px 局部精检兜底救回」的帧数。丢 0 的时候它是唯一能区分
    「兜底真在工作」和「这轮压根没触发兜底」的数字，所以零丢失也要打出来。
    """
    dist = " ".join("%s:%d" % (k, v) for k, v in
                    sorted(why.items(), key=lambda kv: -kv[1]))
    return "%s 帧 %d 丢 %d (%.1f%%) 兜底%d 原因 {%s}" % (
        tag, frames, miss, 100.0 * miss / max(1, frames), rescued, dist or "无")


def _dump_miss(path: str, tag: str, frames: int, miss: int, why: dict,
               rescued: int = 0) -> None:
    """同步追加一行人物丢失统计。

    不走 log 回调：GUI 的 log 是 `sig_log.emit` → 主线程 on_log 才落盘，
    而 stop_vision() 里主线程正阻塞在 worker.wait(2000)，排队信号在关窗口时
    被丢弃，总账就跟着队列一起消失（2026-12-10 实跑验证）。
    """
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"),
                                 _miss_text(tag, frames, miss, why, rescued)))
    except Exception:
        pass


def pick_sig(st: dict) -> tuple:
    """`[锁]` 日志的去重签名（2026-12-11 精简日志用）。

    只有**决策相关**的量化值进来：间距 dy 按 8px、选中距离按 16px 量化 ——
    视觉本来就有 ±10px 抖动，不量化等于「差 1px 也算变化」，去重就失效了。

    必须挡 inf：玩家未定位时 `pick_d` 是 inf（见 tracker.pick_target 注释），
    `int(inf)` 会直接 OverflowError —— 被外层 except 吃掉就变成每帧
    「[视] 锁敌异常」，日志比原来更糟。
    """
    _dym = st.get("dy_min")
    _pdk = st.get("pick_d")

    def _q(v, step):
        if v is None:
            return None
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return int(v) // step if math.isfinite(v) else None

    return (st["pool"], st["box"], st["turn"], st["far_same"], st["far_cut"],
            st["stale"], _q(_dym, 8), st["got"], bool(st.get("hold")),
            bool(st.get("drop")), _q(_pdk, 16), st.get("pick_side"))


class NoopDriver:
    """只记录不按键的驱动（--live 不带 --send、GUI 未接管时用）。"""

    def __init__(self) -> None:
        self.events = []
        self.held = set()

    def key_down(self, k: str) -> None:
        self.held.add(k)
        self.events.append(("down", k))

    def key_up(self, k: str) -> None:
        self.held.discard(k)
        self.events.append(("up", k))

    def tap(self, k: str, hold: float = 0.05) -> None:
        self.events.append(("tap", k))

    def release_all(self) -> None:
        self.held.clear()

    def close(self) -> None:
        pass

    @property
    def ready(self) -> bool:
        return True


class VisionEngine:
    """视觉线程。所有识别结果通过 `cache` 暴露，战斗线程与 GUI 都只读。"""

    def __init__(self, cfg: dict, hw: int, mapid: int = 0, driver=None,
                 log=print, resolver=None):
        self.cfg = cfg if cfg is not None else _cfg_get()
        self.hw = int(hw or 0)
        self.mapid0 = int(mapid or 0)
        self.driver = driver
        self.log = log
        self.resolver = resolver          # 可选：B4 地图识别，给了就自动换图

        # 组件（build 后可用）
        self.cap = None
        self.mv = None
        self.matcher = None
        self.worker = None
        # 2026-12-16：模型热切换请求 (weights, classes)，由主循环线程在帧间落地
        self._pending_model = None
        self.tracker = None
        self.mm = None
        self.md = None
        self.wc = None
        self.pg = None
        self.topo = None
        # 底部血/蓝条读数（2026-12-12）。不依赖任何其它组件，构造即可用；
        # `_bar` 是最近一帧的结果，`cache` 里的 hp/mp 供 GUI/诊断读。
        self.bar = BarReader()
        self._bar: Dict[str, Optional[float]] = {"hp": None, "mp": None}
        # 底部 EXP 百分比（2026-12-14）。自己一个 3s 节流的守护线程跑 OCR，
        # 主循环只做 put_nowait —— 队满即丢，不拖帧。`snapshot()` 也是纯读。
        self.exp = ExpTracker(self.cfg, log=self.log)
        # EXP 计时开关（2026-12-14）：False = 这一段时间不算"真的在刷"，
        # 只更新读数、不累计效率。由 CombatEngine._freeze() 统一翻（暂停/急停/
        # 测谎接管都走它），视觉线程自己不改这个值。
        self.exp_active = True

        # 快照与状态
        self.cache: Dict[str, object] = {"ws": None, "pos": None, "res": None,
                                         "wpos": None, "fps": 0.0,
                                         "hp": None, "mp": None, "exp": None}
        self.stop_ev = threading.Event()
        # 测谎接管挂起（2026-12-12 用户拍板）：置位后只保留 5Hz 抓帧更新
        # `self.frame`，跳过 detect / YOLO / tracker —— 单机下这三样才是跟测谎
        # 抢 CPU/GPU 的大头（YOLO 8ms/帧 ≈ 24% 单核 + 显存）。
        # **不能完全停抓帧**：`ui/hud.py:_poll_lie()` 复用的就是 `self.frame`，
        # 停掉就永远看不见测谎确认框，只能等 LIE_HOLD_MAX 兜底干等。
        self.suspend_ev = threading.Event()
        self._suspend_dt = 0.2            # 挂起期间的抓帧间隔（5Hz）
        self._suspend_t = 0.0             # 上次挂起抓帧的时刻
        self._suspend_log_t = 0.0         # 「已挂起」日志限流
        self.active: Dict[str, object] = {"ids": None}
        # 本图会刷的怪种（来自地图数据 life，只读 id）。None = 地图还没认出/数据没有。
        # 扫描范围恒等于它，不再做二次收缩：本图通常只有几只到十几只，
        # 再多缩一层只省几毫秒，却会因为"这帧没看见"而永久漏掉一个怪种。
        self.map_mobs: Optional[set] = None
        self._mob_logged = False        # 「本图怪种」那条日志每次换图只打一次
        self._diag_mob_t = 0.0          # 「[诊断] 怪管线」心跳的限流时间戳（5s）
        self._yp_n = 0                    # 最近一批 YOLO 认出几个主角色框（诊断）
        self.frame = None                 # 最新原始帧（GUI 拿去标注）
        self.mm_result = None
        self.mapid: Optional[int] = None
        self._th: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._built = False

    # ------------------------------------------------------------------ 构建
    def _scan_override(self) -> Optional[set]:
        """`config.mot.scan_ids`：测试期临时覆盖「本图会刷的怪种」。

        默认空 → 返回 None，`map_mobs` 仍按地图 life 取，行为与改动前完全一致。
        填了就用它（**不分图**，全局生效）：正式客户端 / 换到别的图一定要清空，
        否则那张图刷的怪只要不在这个列表里就永远扫不到。
        """
        raw = (self.cfg.get("mot") or {}).get("scan_ids") or []
        try:
            ids = {int(x) for x in raw if int(x) > 0}
        except Exception:
            self.log("[怪] mot.scan_ids 格式不对（要正整数列表），按本图 life 处理")
            return None
        return ids or None

    def _wire_dir(self, wc, mv, motion=None) -> None:
        """方向键意图**双播**：01 §7.1 运动学模型 + 02 朝向引擎。

        原来只喂运动学模型，走位发键后 `FacingEngine.current_facing` 不更新，
        于是 `CombatFSM._escape_micro` 读 `ws.facing` 拿到旧值、往反方向脱困。
        2026-12-11 起朝向只认发键回执，这条必须接上 —— 走位是发键，发键就是真值。
        """
        m = motion if motion is not None else self.motion
        if m is None:
            return
        wm = getattr(wc, "motion", None) if wc is not None else None
        set_dir = getattr(wm, "set_direction", None) if wm is not None else None
        fe = getattr(mv, "facing", None) if mv is not None else None

        def _hook(intent: int) -> None:
            if set_dir is not None:
                try:
                    set_dir(intent)
                except Exception:
                    pass
            if fe is not None:
                try:
                    fe.note_dir(intent)
                except Exception:
                    pass

        m.dir_hook = _hook

    def switch_map(self, mid: int, why: str = "") -> bool:
        """01 §地图切换重置：换图必须清缓存重载，否则旧图窗口尺寸污染新图。"""
        with self._lock:
            try:
                from .mapdata import load as load_map
                from .platformgraph import PlatformGraph
                from .topology import TopologyGraph
                from .worldcoord import WorldCoord

                m = load_map(int(mid))
                if m is None:
                    self.log("[图] 地图 %d 数据缺失，世界坐标停用" % mid)
                    self.md = self.wc = self.pg = self.topo = None
                    self.mapid = None
                    self.map_mobs = None
                    return False
                pg = PlatformGraph(m, self.cfg)
                wc = WorldCoord(m, self.cfg)
                wc.log = self.log          # 偏移失配兜底要留一行现场
                topo = TopologyGraph(pg, self.cfg) if self.need_topo else None
                self.md, self.wc, self.pg, self.topo = m, wc, pg, topo
                self.mapid = int(mid)
                # 本图怪种：地图数据 life 里 type=="m" 的 id（坐标逐个丢弃）
                life = set(m.mob_ids()) or None
                ov = self._scan_override()
                if ov:
                    # 用户 2026-12-03：测试客户端的刷怪和地图数据不一致（本图 life
                    # 7 种里只刷 3 种，还多一只猪猪 1210100 根本不在 life 里）。
                    # 不覆盖的话那只怪永远不会被扫到，还会被当成空台换层。
                    # 覆盖值来自 config.mot.scan_ids，空 = 按 life（默认，行为不变）。
                    self.map_mobs = ov
                    self.log("[怪] 扫描集被 config 覆盖：%d 种 %s（本图 life %d 种）"
                             % (len(ov), sorted(ov), len(life or ())))
                else:
                    self.map_mobs = life
                # 素材缺口的可见化（用户 2026-12-10）：地图库 life 去重 163 只怪，
                # 逐帧素材只有 120 只 —— 58 张图至少有一种怪没有模板。那种怪扫不到
                # 不会有任何报错，现象和「扫描集配错」一模一样：画面上一个框都没有。
                # 必须放在 switch_map 里，不能放 _loop：_loop 里的统计卡在
                # `if not self._mob_logged and dr.detections:` 内部，只有缺素材怪的图
                # 永远命中 0，提示永远不出来。
                try:
                    have = ({tp.mob_id for tp in self.matcher.templates}
                            if self.matcher is not None else set())
                    missing = sorted(set(self.map_mobs or ()) - have)
                    if missing:
                        self.log("[怪] 本图 %d 种中有 %d 种无素材 %s，会漏检"
                                 % (len(self.map_mobs), len(missing), missing))
                except Exception as e:
                    self.log("[怪] 素材缺口检查失败（%s）" % e)
                if self.mm is not None:
                    self.mm.reset()
                # 03 §8.2：切图前提交、切图后才有结果的检测批次必须丢；
                # 01 §地图切换重置：旧图轨迹（坐标属于旧画面）也一并清掉
                if self.worker is not None:
                    self.worker.invalidate(why)
                if self.tracker is not None:
                    self.tracker.reset()
                self.active["ids"] = None
                self._mob_logged = False
                # 01 §7.1：换图后比例尺变了，运动学模型要重新对齐
                if self.motion is not None and getattr(wc, "motion", None) is not None:
                    self._wire_dir(wc, self.mv)
                if topo is not None:
                    st = topo.stats()
                    self.log("[图] %s 载入 %d %s：世界 %dx%d 平台 %d 边 %d 怪种 %d"
                             % (why, mid, m.name, int(m.world_w), int(m.world_h),
                                st["platforms"], st["edges"], len(self.map_mobs or ())))
                else:
                    self.log("[图] %s 载入 %d %s：世界 %dx%d 平台 %d 怪种 %d"
                             % (why, mid, m.name, int(m.world_w), int(m.world_h),
                                len(pg.platforms), len(self.map_mobs or ())))
                return True
            except Exception as e:
                self.log("[图] %d 载入失败（%s）" % (mid, e))
                self.md = self.wc = self.pg = self.topo = None
                self.mapid = None
                self.map_mobs = None
                return False

    # 由 CombatEngine 在 build 时置 True（战斗需要拓扑，纯视觉不需要）
    need_topo = True
    motion = None

    def build(self) -> bool:
        """建全部组件。失败返回 False（窗口不存在 / 抓屏不可用）。"""
        if self._built:
            return True
        from .capture import ScreenCapture
        from .detectworker import DetectWorker
        from .mainview import MainViewDetector
        from .minimap import MinimapTracker
        from .tracker import MobTracker

        crop = (self.cfg.get("capture") or {}).get("crop")
        self.cap = ScreenCapture(self.hw, crop=tuple(crop) if crop else None)
        self.mv = MainViewDetector(self.cfg, hwnd=self.hw)
        # 检测后端只有 YOLO（core/yolo_matcher.py）。模板金字塔已被替换：
        # 它的粗精双级在实机要 250ms+ 一批，YOLO 同一批 40ms 且 mAP50 0.994。
        # 不再保留「YOLO 起不来就退回模板」的兜底 —— 兜底会让模型缺失/配置漂移
        # 静默降级成慢后端，实机表现为「框变慢变少」却没有任何报错线索。
        from .yolo_matcher import YoloMatcher
        self.matcher = YoloMatcher(self.cfg)
        self.log("[启] 检测后端 YOLO：%s" % self.matcher.info())
        for w in getattr(self.matcher, "warnings", lambda: [])():
            self.log("[启] YOLO 警告：%s" % w)
        self.worker = DetectWorker(self.matcher)
        self.tracker = MobTracker(self.cfg.get("mot", {}))
        self.mm = MinimapTracker(self.cfg)
        self.log("[启] 人物 %s" % self.mv.info())

        if self.mapid0:
            self.switch_map(self.mapid0, "指定")
        self._built = True
        return True

    # ------------------------------------------------------------------ 线程
    def start(self) -> bool:
        if not self._built and not self.build():
            return False
        if self._th is not None and self._th.is_alive():
            return True
        self.stop_ev.clear()
        self._th = threading.Thread(target=self._loop, daemon=True, name="vision")
        self._th.start()
        return True

    def wait_ready(self, timeout: float = READY_TIMEOUT) -> bool:
        t0 = time.perf_counter()
        while self.cache["ws"] is None and time.perf_counter() - t0 < timeout:
            if self._th is None or not self._th.is_alive():
                break
            time.sleep(0.05)
        return self.cache["ws"] is not None

    def stop(self) -> None:
        with self._lock:
            self.stop_ev.set()
        if self._th is not None:
            self._th.join(timeout=2.0)
            self._th = None
        try:
            if self.worker is not None:
                self.worker.stop()
        except Exception:
            pass
        try:
            self.exp.close()
        except Exception:
            pass
        try:
            if self.cap is not None:
                self.cap.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ 模型热切换
    def request_model(self, weights: str, classes: str) -> bool:
        """请求换检测模型（HUD 模型下拉）。在主循环线程换，避开 detect 竞争。

        cfg 里 yolo.weights/classes 由调用方先写；这里只排一个待办，帧间落地。
        还没 build 出 worker 时返回 False（下次启动按 cfg 新建）。
        """
        if self.worker is None:
            return False
        yc = self.cfg.setdefault("yolo", {})
        yc["weights"] = str(weights)
        yc["classes"] = str(classes)
        self._pending_model = (str(weights), str(classes))
        return True

    def _apply_pending_model(self) -> None:
        pm = self._pending_model
        self._pending_model = None
        if pm is None:
            return
        w, c = pm
        try:
            from .yolo_matcher import YoloMatcher
            new_m = YoloMatcher(self.cfg)
        except Exception as e:
            self.log("[模型] 切换失败，保留原模型：%s" % e)
            return
        old_w = self.worker
        from .detectworker import DetectWorker
        self.matcher = new_m
        self.worker = DetectWorker(new_m)
        self.worker.invalidate("换模型")
        if old_w is not None:
            try:
                old_w.close()
            except Exception:
                pass
        if self.tracker is not None:
            self.tracker.reset()
        self.log("[模型] 已切换 → %s" % new_m.info())

    # ------------------------------------------------------------------ 只读接口
    def snapshot(self):
        return self.cache.get("ws")

    def pos(self) -> Optional[Tuple[float, float]]:
        """走位用的世界坐标。没有就是 None —— 绝不回落画面坐标。"""
        return self.cache.get("pos")

    def result(self):
        return self.cache.get("res")

    def wpos(self):
        return self.cache.get("wpos")

    def rope_off(self, sec: float = 1.8) -> None:
        """接下来 sec 秒先别判绳（2026-12-10）。

        给 combat 用的窄接口：它不该知道 WorldCoord 在哪、换图后是哪个对象，
        只负责在「按 Down 人不动」时说一句「这不是绳」。`self.wc` 每次换图重建，
        这里现取，所以换图后自动指向新对象。详见 WorldCoord.suppress_ladder()。
        """
        wc = self.wc
        if wc is not None:
            wc.suppress_ladder(sec)

    def fps(self) -> float:
        try:
            return float(self.cache.get("fps") or 0.0)
        except Exception:
            return 0.0

    # ---- 自身误检过滤：口径见模块级 `strip_self_dets`
    SELF_IOU_MIN = SELF_IOU_MIN
    SELF_PAD = SELF_PAD

    def _strip_self_dets(self, dets, player_bbox):
        """丢掉「把玩家自己整块包住」的检测，返回 (保留, 丢弃)。"""
        return strip_self_dets(dets, player_bbox, self.SELF_IOU_MIN, self.SELF_PAD)

    def _diag_mob(self, t: float, ids, dr) -> None:
        """怪物管线心跳（2026-12-12，只读诊断，5s 一条）。

        15:46~16:13 那 27 分钟里 `[怪] 2s` / `[锁]` 一条都没有，而 `[向]` 显示
        YOLO 批在跑、`[图]` 也把地图认出来了 —— 只靠现有日志分不清是
        「mapid 掉了不扫怪」「YOLO 没吐结果」「吐了但一只没命中」，还是
        「下面那段统计压根没执行」。这里把四个判据并排打一次，不用再猜。
        """
        now = time.perf_counter()
        if now - self._diag_mob_t < 5.0:
            return
        self._diag_mob_t = now
        try:
            nplat = self.topo.stats().get("platforms") if self.topo is not None else None
        except Exception:
            nplat = "?"
        ndet = len(getattr(dr, "detections", ()) or ()) if dr is not None else -1
        ntrk = len(getattr(getattr(self, "tracker", None), "tracks", ()) or ())
        self.log("[诊断] 怪管线 mapid=%s 扫描集=%d 平台=%s | 新批=%s err=%s 检测=%s 轨迹=%d"
                 % (self.mapid, len(ids or ()), nplat,
                    "有" if dr is not None else "无", getattr(dr, "error", None),
                    ndet, ntrk))

    def _mob_stat(self, dr, now: float, player_bbox=None, dropped=()) -> None:
        """`[怪]` 节流统计（2s 一条）。

        原来只有「换图首条」那行（`_mob_logged` 一次性），平时命中几只、检测
        延迟多少、轨迹被回收多少**全都没有记录** —— 用户问「是不是识别不到怪」时
        只能靠推理（2026-12-10）。这里补上连续观测量：
          · 命中/批   检测到的怪数（掉到 0 就是真漏检）
          · 延迟      从抓帧到结果到手的时间（框滞后的主因）
          · 回收      轨迹被回收次数（断联重起号的量）
          · 新号      新建轨迹数（正常进屏也会有，和回收一起看）
          · 滤自身N   被 `_strip_self_dets` 挡掉的「主角被检成怪」个数（最高分）
          · 主角色N   本批 YOLO 认出类 7 的批次数

        「滤自身」这条原来是只统计不拦截（2026-12-11 上午 8 帧对拍 0 命中，
        以为现象不存在）。同日下午连续录 100s / 500 帧后**证伪**：与玩家框
        IoU≥0.35 共 68 次，最高分 0.939、最大 IoU 0.64，看图确认框住的正是
        用户自己的白衣服身体 —— 于是改成真过滤，这里只留计数做回归观察。

        2026-12-11 晚：类 7「主角色」上线后，「自己」在 `yolo_matcher.detect`
        里就被分流进 `player_dets`，压根不进 `detections`。所以「滤自身」这个
        计数器现在只反映**几何兜底**还剩多少活干（贴脸/残影），跟主角色框数
        分开记，否则看不出是哪一层在起作用。
        """
        st = getattr(self, "_mob_acc", None)
        if st is None:
            st = self._mob_acc = {"hit": 0, "n": 0, "drop": 0, "born": 0, "lat": [],
                                  "self": 0, "selfmax": 0.0, "player": 0}
            self._mob_stat_t = now
        dets = getattr(dr, "detections", ()) or ()
        st["hit"] += len(dets)
        st["n"] += 1
        if getattr(dr, "player_dets", None):
            st["player"] += 1
        for _d in dropped or ():
            try:
                st["self"] += 1
                st["selfmax"] = max(st["selfmax"], float(_d.score))
            except Exception:
                pass
        try:
            st["lat"].append((now - float(dr.ts)) * 1000.0)
        except Exception:
            pass
        tr = self.tracker.stats or {}
        st["drop"] += int(tr.get("dropped") or 0)
        st["born"] += int(tr.get("born") or 0)
        t0 = getattr(self, "_mob_stat_t", now)
        if now - t0 < 2.0:
            return
        self._mob_stat_t = now
        lat = sorted(st["lat"])
        med = lat[len(lat) // 2] if lat else 0.0
        self.log("[怪] 2s %d批 命中%.1f/批 池%d 延迟中位%.0fms(最大%.0f) 回收%d 新号%d "
                 "主角色%d 几何剔%d(最高%.2f)"
                 % (st["n"], st["hit"] / max(1, st["n"]), len(self.tracker.tracks),
                    med, (lat[-1] if lat else 0.0), st["drop"], st["born"],
                    st["player"], st["self"], st["selfmax"]))
        self._mob_acc = None

    def can_hit(self) -> bool:
        """走位中断闸门：只读最近一帧的结果，不重算锁敌。

        口径必须和 `WorldState.can_reach()` 一致（前盒 OR 回身盒）。原来只判
        `is_in_attack_range`，于是「怪落在身后盒」时走位不打断 → 人继续按着方向键
        朝怪走过去，走到脸上被撞才停（2026-12-03 用户实测）。走位目标是怪的位置，
        一旦越过怪就必然掉进身后的后盒，这条分支恰恰是贴脸的主因。

        2026-12-11 起直接调 `ws.in_box_now(t)`：战斗线程的出手判定、`[打击] 出框`
        日志、这里的走位打断**共用同一个公式**。之前它读的是视觉线程算好的 bool，
        和战斗线程现算的溢出量对不上，才会出现「距 102 / 溢出 275」同屏打架。
        """
        ws = self.cache.get("ws")
        if ws is None or not getattr(ws, "player_found", False):
            return False
        t = getattr(ws, "target", None)
        if t is None or not getattr(t, "is_fresh_for_attack", False):
            return False
        return bool(ws.in_box_now(t))

    # ------------------------------------------------------------------ 主循环
    def _loop(self) -> None:  # noqa: C901
        cnt = 0
        t_fps = time.perf_counter()
        # 帧率上限（config.capture.fps）。原来这个配置项定义了但**没有任何地方读**，
        # 循环是裸跑——降到 30fps 是用户 2026-12-12 的要求。
        _limit = frame_limiter(self.cfg)
        # 丢失/恢复的日志去抖窗口按**实际帧率**换算，不再是写死的 5 帧：
        # 锁 30fps 后 5 帧只有 0.167s，短暂遮挡就会把日志刷密。
        _lost_n = lost_frames(self.cfg)
        # 人物丢失统计（纯观测，不改 mainview 判据）。
        # 这里就是唯一在跑的视觉循环：ui/hud.py 那条只读旁路（VisionWorker）2026-12-14
        # 已按用户要求删干净，点「启动」走的只有本类的 _loop。
        miss_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "logs", "human_miss.log")
        miss_run = 0        # 连续未找到帧数
        miss_total = 0      # 未找到总帧数
        frame_total = 0     # 出图总帧数，丢失率的分母
        miss_why: dict = {}  # 拒检原因（含 zone 标志）→ 帧数
        prev_rescued = 0    # ±24px 兜底救回的帧数（验证这层代码到底有没有用）
        t_report = time.perf_counter()
        try:
            os.makedirs(os.path.dirname(miss_path), exist_ok=True)
            with open(miss_path, "a", encoding="utf-8") as _f:
                _f.write("%s === 启动 ===\n" % time.strftime("%H:%M:%S"))
            _miss_state = "ok"
        except Exception as _e:
            _miss_state = "失败(%s)" % _e
        self.log("[人] 统计 %s → %s" % (_miss_state, miss_path))

        while not self.stop_ev.is_set():
            _limit()
            if self._pending_model is not None:
                self._apply_pending_model()
            if self.suspend_ev.is_set():
                # 测谎接管：只抓帧、不识别。抓帧是给 HUD 判确认框/提示图用的，
                # 必须继续（否则测谎结束检测不到）；识别/推理/追踪全跳。
                now_s = time.perf_counter()
                if now_s - self._suspend_t >= self._suspend_dt:
                    self._suspend_t = now_s
                    f = self.cap.grab()
                    if f is not None:
                        self.frame = f
                    if now_s - self._suspend_log_t >= 10.0:
                        self._suspend_log_t = now_s
                        self.log("[视] 测谎接管中：只留 5Hz 抓帧，识别/推理已挂起")
                else:
                    time.sleep(0.02)
                continue
            frame = self.cap.grab()
            if frame is None:
                time.sleep(0.05)
                continue
            t = time.perf_counter()
            # 血/蓝条读数（2026-12-12）：ROI 164×16，一次约 0.05ms，每帧都算。
            # 放在 `detect` **之前**：人物识别抛异常 continue 时，血条也不能跟着断供
            # —— 人物丢失的几秒正好是最该回血的时候。
            self._bar = self.bar.read(frame)
            try:
                res = self.mv.detect(frame, now=t)
            except Exception as e:
                self.log("[视] 人物识别异常: %s" % e)
                time.sleep(0.05)
                continue
            # 人物丢失：连续约 0.5s（帧数按 fps 换算，见 lost_frames）才报一条，
            # 避免单帧刷屏。丢失与恢复共用同一个 _lost_n —— 只改一处的话，
            # 丢 5~14 帧会出现「没报丢失、却突然报一条恢复」的悬空日志。
            # 原因键带上 zone 兜底标志：zone=0 = 粗搜票数已凑够、跳过了六分区
            # 兜底 → 「假簇凑 2 票锁错位置」；zone=1 = 真跑过兜底。两类修法不同。
            frame_total += 1
            if not res.player_found:
                miss_run += 1
                miss_total += 1
                _rj = res.reject or "无诊断"
                _why = _rj.split()[0]
                _zp = _rj.split("zone=")
                _key = ("%s(zone=%s)" % (_why, _zp[1][:1])) if len(_zp) > 1 else _why
                miss_why[_key] = miss_why.get(_key, 0) + 1
                if miss_run == _lost_n:
                    self.log("[人] 连续 %d 帧未找到：%s" % (miss_run, _rj))
            else:
                if miss_run >= _lost_n:
                    self.log("[人] 恢复，本次连续丢失 %d 帧" % miss_run)
                miss_run = 0
                if getattr(res, "rescued", False):
                    prev_rescued += 1
            # 每 60 秒落一次快照（文件 + 日志双写），不管丢没丢都写：
            # 否则「零丢失」和「视觉线程没跑」在文件里长得一样。
            # 2026-12-11 用户要求精简：10s → 60s。10 秒一条「零丢失」在 191 分钟的
            # 实测里就是 1146 行；真出问题时先爆的是「[人] 连续 N 帧未找到 / 恢复」，
            # 快照只是留底，不需要这么密。
            if t - t_report >= 60.0:
                t_report = t
                _dump_miss(miss_path, "快照", frame_total, miss_total, miss_why,
                           prev_rescued)
                self.log("[人] " + _miss_text("快照", frame_total, miss_total,
                                              miss_why, prev_rescued))
                # 朝向来源统计（2026-12-12 起模型方向已接管 current_facing）。
                # 一致率 = agree / cmp 是「批到时模型与当时朝向相同」的比例，
                # 接管后它会自然升高；改判次数才是这条路真正干活的量。
                try:
                    vs = self.mv.facing.visual_stats()
                    if vs["n"]:
                        _c = vs["cnt"]
                        _pct = (100.0 * vs["agree"] / vs["cmp"]) if vs["cmp"] else 0.0
                        self.log("[向] 模型方向 左%d 右%d 中%d | 批到时一致 %d/%d = %.0f%%"
                                 " | 改判 %d 次 | 盒/信念分歧 %d 帧%s"
                                 % (_c.get("left", 0), _c.get("right", 0),
                                    _c.get("center", 0), vs["agree"], vs["cmp"],
                                    _pct, vs.get("flip", 0), vs.get("split", 0),
                                    "" if vs.get("primary") else "（发键为主）"))
                except Exception as e:
                    self.log("[向] 汇总异常: %s" % e)
            if getattr(self.mv, "last_reload", ""):
                self.log("[模] " + self.mv.last_reload)
                self.mv.last_reload = ""
            # 朝向/模板告警（通吃模板等）：引擎是唯一往 run.log 写字的地方，
            # FacingEngine 只负责攒、这里每帧取一次（内部 5s 限流）。
            for _w in self.mv.pop_warnings():
                self.log(_w)

            mmres = None
            wpos = None
            try:
                mmres = self.mm.update(frame, now=t) if self.mm is not None else None
            except Exception as e:
                self.log("[视] 小地图异常: %s" % e)

            # ---- B4 地图识别（可选）：OCR 在自己线程里跑，这里只提交
            if self.resolver is not None:
                try:
                    self.resolver.submit(frame, (mmres.inner_box if mmres else None), now=t)
                except Exception as e:
                    self.log("[图] 提交异常: %s" % e)
                rid = self.resolver.mapid
                if rid is not None and rid != self.mapid:
                    self.switch_map(rid, "OCR 识别")

            # ---- EXP 百分比（2026-12-14）：同样只提交，OCR 在 exptracker 线程里跑。
            # 节流/丢帧都在 submit 内部，这里每帧调一次没有成本。
            # `active`：暂停（F10）或测谎挂起都不算刷怪时间 —— 效率的分母必须是
            # 真的在打的时间。挂起另外在 `suspend_ev` 分支里整段跳过（不抢测谎 CPU）。
            try:
                self.exp.submit(frame, active=self.exp_active, now=t)
                self.cache["exp"] = self.exp.snapshot()
            except Exception as e:
                self.log("[经验] 提交异常: %s" % e)

            # ---- 01 §5~§7：视口 → 卷轴逆解 → 世界坐标 → 运动学 → 拓扑吸附
            wc = self.wc
            if wc is not None and mmres is not None:
                try:
                    wpos = wc.solve(mmres, frame=frame, now=t)
                except Exception as e:
                    self.log("[视] 世界坐标异常: %s" % e)
            self.cache["wpos"] = wpos
            self.cache["res"] = res
            self.mm_result = mmres
            # confident=False 时给 None：混用坐标不会报错，只会朝错误方向走到墙边
            self.cache["pos"] = ((wpos.x, wpos.y)
                                if (wpos is not None and getattr(wpos, "confident", False))
                                else None)
            try:
                _w_hint = ((float(wpos.x), float(wpos.y))
                           if (wpos is not None and getattr(wpos, "confident", False))
                           else None)
                self.mv.update_world_hint(
                    _w_hint, t, frame.shape,
                    map_id=self.mapid,
                    player_result=res,
                )
            except Exception:
                pass

            # ---- 03 怪物：只扫本图会刷的怪种
            # 地图没认出来（刚登录/刚切图）就不扫，等 OCR 认定后下一帧自动开始。
            # 这段空窗现在只有 ~1s（指纹判据修好后），不值得用全库去兜 ——
            # 全库 120 只实测 587ms/次，每帧扫会把视觉线程拖死（用户 2026-12-02 定）。
            try:
                # 2026-12-11：提交移出 `mapid is None` 门控。
                # 没认出地图时 `mob_ids` 传**空集合**（不是 None！None = 不过滤 = 一次
                # 吐出全库 120 类），这样这一批只收「主角色」类，一只怪都不建轨；
                # 不这么做的话，开局到认图那 1s 内没有人物定位，
                # `CombatEngine.start()` 的 `wait_ready()` 会一直等第一帧 WorldState。
                ids = self.map_mobs if self.mapid is not None else set()
                self.active["ids"] = ids
                self.worker.submit(frame, t, mob_ids=ids)
                dr = self.worker.poll()
                self._diag_mob(t, ids, dr)
                if dr is not None and not dr.error:
                    # YOLO 第 8 类「主角色」：每批交给 MainViewDetector 更新基准/兜底。
                    # 它已经在 yolo_matcher 里被分流走，不在 dr.detections 里，
                    # 所以下面的 `_strip_self_dets` 不需要再关心「自己」。
                    pdets = getattr(dr, "player_dets", None) or ()
                    self._yp_n = len(pdets)
                    if pdets:
                        try:
                            self.mv.update_player_from_yolo(pdets, t)
                        except Exception as e:
                            self.log("[视] 主角色(YOLO)异常: %s" % e)
                        # 合并模型同批给出的人物朝向（2026-12-12 接管）：锁窗内不动，
                        # 锁外连续两批一致且分数够才改 current_facing。挂在这里天然按批
                        # 计数 —— 只有「有新批次且无错」才会走到，extrapolate 补帧不重复刷。
                        # 朝向必须与**位置选中的那个框**同源。dr.player_dir 是整帧
                        # 最高分人物框的方向，同屏路人 / 雪犬贴身时会挑到别人身上
                        # （位置在 update_player_from_yolo 里已按连续性核对过，
                        #  方向直接复用它的结论 → 两处不可能再各挑一个人）。
                        # **必须收在 if pdets 里面**（2026-12-12 修）：本批漏检时
                        # `player_dir_from_yp` 会在 yolo_max_age(0.6s) 内把上一批缓存
                        # 方向再吐一次 → 一批误判 + 一批「假漏检」就能凑满
                        # visual_stable=2 翻错，而视觉主力档下没人再拦它。
                        pdir, psc = self.mv.player_dir_from_yp(t)
                        if pdir:
                            try:
                                self.mv.facing.note_visual(pdir, psc)
                            except Exception as e:
                                self.log("[向] 视觉朝向异常: %s" % e)
                    if self.mapid is not None:
                        # 先滤掉「玩家自己被检成怪」的框再用（2026-12-11）：
                        # 不滤的话它会成为最近目标，走位/出手全对着自己脚下。
                        # 类 7 已分流，这里只剩几何兜底（贴脸/残影仍可能被框成怪）。
                        pb = (getattr(res, "player_bbox", None)
                              if getattr(res, "player_found", False) else None)
                        dets, self_drop = self._strip_self_dets(dr.detections, pb)
                        # out_ts=t：这批检测是 dr.ts 时刻的，到手时已经过了 300ms，
                        # 返回的轨迹必须投影到「此刻」才配得上 HUD 正在画的最新帧
                        # （否则框永远拖在怪后面，用户 2026-12-10 实测）。
                        #
                        # **不传 `full_scan`**（2026-12-14 用户复核）：原来传的是
                        # `(ids is None)`，而这行的 `ids` 在认出图之后恒为非空集合
                        # （`map_mobs = set(m.mob_ids())`，全库 332 张图 life 无一为空），
                        # 于是恒为 False —— 轨迹的漏检计数永远不涨，`max_misses` 回收
                        # 和 `is_fresh_attack_observation()` 的漏检兜底全成死代码。
                        # 现在的后端是「整帧一次 YOLO 推理 + 输出端按 `ids` 过滤」，
                        # 扫描范围与 `ids` 无关，任何一批无错结果都是全量扫描 → 走默认 True。
                        self.tracker.step(dets, ts=dr.ts, out_ts=t)
                        if not self._mob_logged and dets:
                            self._mob_logged = True
                            n_have = len((ids or ()) & {tp.mob_id for tp in self.matcher.templates})
                            self.log("[怪] 本图 %d 种%s → 命中 %d 只 / %s"
                                     % (len(ids or ()),
                                        ("（有模板 %d）" % n_have) if ids else "（无怪种数据，扫全库）",
                                        len(dets),
                                        "%.0fms" % dr.total_ms))
                        self._mob_stat(dr, t, pb, self_drop)
                    else:
                        # 认图前：只推进轨迹外推，不建轨（否则新图的怪会落到旧轨迹上）
                        self.tracker.extrapolate(t)
                else:
                    # 没有新检测的帧也要把框推到此刻：检测 3Hz、画面 15fps，
                    # 中间那 4 帧不动就是一格一格跳（视觉上「跟不上」）。
                    # 只投影不关联，不动 last_update_ts，observation 门控不受影响。
                    self.tracker.extrapolate(t)
            except Exception as e:
                self.log("[视] 怪物检测异常: %s" % e)

            # ---- 锁敌：有状态，只在视觉线程算
            tgt = None
            try:
                if self.tracker.tracks:
                    tgt = self.tracker.pick_target(
                        player_pos=res.player_pos,
                        facing=1 if res.facing_direction == "right" else -1,
                        attack_rect=to_rect(res.attack_box),
                        rear_rect=to_rect(res.rear_attack_box),
                        # 必须带上框外目标，否则 APPROACHING 永远进不去：
                        # 战斗层要「屏幕里有怪但还打不到」这件事，自己去判要不要走。
                        include_out_of_range=True, now=t)
                    # 诊断：为什么「一只都选不到」（人站着不打怪）。
                    # 2026-12-11 用户要求精简：只在**结果有变化**时打（0.5s 下限），
                    # 平稳时每 30s 一条心跳。原来固定 0.5s 一条 → 实测一局 8453 条，
                    # 其中绝大多数是同一签名反复刷（池12 盒2 转身1 … → 选1），
                    # 对排查零贡献，只是把 run.log 冲成 132 行/分。
                    # dy_min 按 8px、pick_d 按 16px 量化：视觉本来就有 ±10px 抖动，
                    # 不量化的话「差 1px」也算变化，等于没去重。
                    _st = getattr(self.tracker, "last_pick_stats", None)
                    if _st:
                        _sig = pick_sig(_st)
                        _since = t - getattr(self, "_pool_log_at", 0.0)
                        if ((_sig != getattr(self, "_pool_sig", None) and _since >= 0.5)
                                or _since >= 30.0):
                            self._pool_sig = _sig
                            self._pool_log_at = t
                            self.log("[锁] 池%d 盒%d 转身%d 同层框外%d 切%d 陈旧%d "
                                     "dy最小%s → 选%d%s%s" % (
                                         _st["pool"], _st["box"], _st["turn"],
                                         _st["far_same"], _st["far_cut"], _st["stale"],
                                         "-" if _st["dy_min"] is None
                                         else "%.0f" % _st["dy_min"], _st["got"],
                                         # 选中那只的距离 + 在左/右侧：核对「够不够近、
                                         # 有没有明明更近却先去追面朝方向那只」（2026-12-03）
                                         # 玩家没定位时 distance 是 inf（2026-12-11），
                                         # 直接 %.0f 会打出「近inf」，这里显式打成 `?`。
                                         "" if not (
                                             _st.get("pick_d") is not None
                                             and math.isfinite(float(_st["pick_d"])))
                                         else
                                         # 密度（2026-12-12）：>1 说明这只身边有同伴，
                                         # 「近」和「密度」两个数一起看，才能核对
                                         # 「有没有为了怪堆舍近求远」。
                                         "(近%.0f 在%s 密度%s)" % (
                                             _st["pick_d"],
                                             "右" if _st.get("pick_side") == "right" else "左",
                                             _st.get("pick_density") or "-"),
                                         " 持锁" if _st.get("hold")
                                         else (" 让位" if _st.get("preempt")
                                               else (" 解锁" if _st.get("drop") else ""))))
            except Exception as e:
                self.log("[视] 锁敌异常: %s" % e)

            # 2026-12-16：`vis_sure` 带 TTL（visual_sure_ttl），每帧按当前时刻取，
            # 过期自动归 None；旧方向不再能把吞键纠偏门永久堵死。
            _fe = getattr(self.mv, "facing", None)
            try:
                _vsure = (_fe.vis_sure_at(t)
                          if _fe is not None and hasattr(_fe, "vis_sure_at")
                          else getattr(_fe, "vis_sure", None))
            except Exception:
                _vsure = None
            self.cache["ws"] = WorldState(
                now=t, player_xy=res.player_pos,
                world_pos=((wpos.x, wpos.y) if (wpos is not None and getattr(wpos, "confident", False)) else None),
                platform_id=(wpos.platform_id if wpos is not None else None),
                player_found=res.player_found,
                climbing=(wpos is not None and getattr(wpos, "snap", "") == "ladder"),
                # 腾空/挂绳标志（2026-12-13 晚，`grounded` 原来从未赋值、恒为 True）。
                # `_abort_transit_for_mob` 靠它防「跳到一半中止换层」。只按吸附结果
                # 判：`snap` 的取值只有 platform / ladder / none（SnapResult.mode），
                # `none` = 没吸到平台面（刚起跳、空中、丢吸附）→ 不算着地。
                # 注意：这条只影响「中止换层的时机」，**不是换层死循环的解** ——
                # 出发层站在地上时 grounded 仍为 True，中止照样触发。
                grounded=(wpos is not None and getattr(wpos, "snap", "") == "platform"),
                bias=(float(getattr(wpos, "bias_world", 0.0) or 0.0)
                      if wpos is not None else 0.0),
                facing=1 if res.facing_direction == "right" else -1,
                # 「视觉**确认过**的方向」单独给一格（0 = 一次都没确认过）。
                # `res.facing_confidence` 不能用：它在锁期/背身时会被压到 0.5，
                # 与「视觉有没有数据」无关。combat 的吞键纠偏只能用这一格，
                # 否则朝左打怪时会把启动默认的 facing=1 当成「视觉说人在右边」。
                facing_vis=(1 if _vsure == "right"
                            else (-1 if _vsure == "left" else 0)),
                # 回身盒一起进 WorldState：战斗线程的 `in_box_now()` 要用它算
                # 「转身就能打到」，否则身后那只会被当成出框（2026-12-11）。
                attack_rect=to_rect(res.attack_box),
                rear_rect=to_rect(res.rear_attack_box), target=tgt,
                # 血/蓝条（2026-12-12）：None = 这一拍读不到（加载黑屏/死亡/闪白）。
                # 战斗层的 `_maybe_potion` 只在非 None 时才可能出手。
                hp_pct=self._bar.get("hp"), mp_pct=self._bar.get("mp"))
            self.cache["hp"] = self._bar.get("hp")
            self.cache["mp"] = self._bar.get("mp")
            self.frame = frame

            cnt += 1
            if t - t_fps >= 1.0:
                self.cache["fps"] = cnt / max(1e-3, t - t_fps)
                cnt, t_fps = 0, t

        if frame_total:
            _dump_miss(miss_path, "总账", frame_total, miss_total, miss_why,
                       prev_rescued)
            self.log("[人] " + _miss_text("总账", frame_total, miss_total,
                                          miss_why, prev_rescued))


class CombatEngine:
    """视觉 + 动作 + 战斗状态机。`start()` 之后靠主循环反复 `tick()` 推进。"""

    def __init__(self, cfg: dict, hw: int, mapid: int = 0, send: bool = False,
                 log=print, resolver=None, driver=None):
        self.cfg = cfg if cfg is not None else _cfg_get()
        self.hw = int(hw or 0)
        self.mapid = int(mapid or 0)
        self.send = bool(send)
        self.log = log
        self.resolver = resolver
        self._driver_in = driver
        self.driver = None
        self.vision: Optional[VisionEngine] = None
        self.motion: Optional[MotionController] = None
        self.fsm: Optional[CombatFSM] = None
        self._built = False
        self._started = False
        self.stops = None
        # 暂停：tick() 直接不推进，状态机时间冻结，视觉线程照跑（还能看画面/对坐标）
        self.paused = False
        # 测谎接管标记（2026-12-12）：True = driver 挂的是 override 闸门（不是 paused），
        # 普通挂机键全拦、桥接的 MM/ESC 放行。与 `paused` 是两套，别混。
        self._lie_ovr = False

    # ------------------------------------------------------------------ 构建
    def _make_driver(self):
        if self._driver_in is not None:
            return self._driver_in
        if not self.send:
            self.log("只读演练：不按任何键（要真按键加 --send）")
            return NoopDriver()
        from .input_driver import InputDriver
        d = InputDriver(port=(self.cfg["input"] or {}).get("port", ""),
                        baudrate=(self.cfg["input"] or {}).get("baudrate", 115200),
                        timeout=(self.cfg["input"] or {}).get("timeout", 0.5),
                        random_delay_ms=(self.cfg["input"] or {}).get("random_delay_ms", 8),
                        log=self.log)
        if not getattr(d, "ready", False):
            self.log("Pico 未就绪（没插板子 / 固件没握手），--send 无法工作")
            try:
                d.close()
            except Exception:
                pass
            return None
        self.log("Pico 就绪：%s" % getattr(d, "port", "?"))
        return d

    def build(self) -> bool:
        if self._built:
            return True
        self.driver = self._make_driver()
        if self.driver is None:
            return False
        if self.paused:                   # 先暂停后启动：闸门要跟着新 driver 一起落
            self.driver.set_paused(True)
        v = VisionEngine(self.cfg, self.hw, self.mapid, driver=self.driver,
                         log=self.log, resolver=self.resolver)
        v.need_topo = True
        m = MotionController(self.driver, self.cfg, log=self.log)
        v.motion = m
        if not v.build():
            return False
        if v.wc is not None and getattr(v.wc, "motion", None) is not None:
            self._wire_dir(v.wc, v.mv, motion=m)
        if getattr(v.mv, "facing", None) is not None:
            m.face_hook = v.mv.facing.note_face
        self.vision, self.motion = v, m
        self.fsm = CombatFSM(self.driver, m, v.topo, self.cfg, log=self.log,
                             snapshot=v.snapshot,
                             pos_getter=v.pos,
                             interrupt_check=v.can_hit,
                             lock_facing=(lambda d, s=0.45: v.mv.lock_facing_during_attack(d, s)),
                             stop_event=v.stop_ev, hwnd=self.hw,
                             rope_off=v.rope_off)
        self._built = True
        return True

    def _wait_mapid(self, timeout: float = 3.0) -> bool:
        """等地图认出来再生成战斗计划。

        用户 2026-12-02：定点桩位按 mapid 存盘，而 `wait_ready()` 只等「第一帧
        WorldState」—— 那一拍 OCR 通常还没出结果，`plan_fn` 拿着 mapid=0 去读
        桩位，读到的就是空，于是守桩退化成原地炮台（现象：完全不走）。
        """
        v = self.vision
        if v is None or getattr(v, "mapid", 0) is not None:
            return True
        t0 = time.perf_counter()
        while getattr(v, "mapid", 0) is None:
            if time.perf_counter() - t0 > timeout:
                self.log("[启] %.1fs 没认出地图：桩位/平台序列按空处理" % timeout)
                return False
            time.sleep(0.05)
        self.log("[启] 地图 %s（%.2fs）" % (v.mapid, time.perf_counter() - t0))
        return True

    # ------------------------------------------------------------------ 生命周期
    def start_identify(self) -> bool:
        """只起识别：建组件 + 起视觉线程，**不启 FSM、不按键**。

        用户 2026-12-03：点「启动」先只把地图认出来，等他选好模式、点好平台/桩位
        按「确定」才开始操作角色。识别阶段画面、读数、怪物框照常刷新 ——
        GUI 的 `_poll_combat` 直接读 `vision.cache`，不依赖战斗线程。
        """
        if not self.build():
            return False
        return self.vision.start()

    def begin(self, stops: Optional[list] = None, mode: Optional[str] = None,
              anchor: Optional[dict] = None) -> bool:
        """识别完成后真正开始动作：只启 FSM，不重启视觉、不重新认图。

        地图没认出来（`vision.mapid is None`）直接返回 False —— 没图就没平台
        可选，用户也点不出桩位，宁可不开始。**这里不等待**：GUI 点「确定」是在
        主线程，阻塞等图会把界面冻住。
        """
        v = self.vision
        if self.fsm is None or v is None:
            return False
        if self._started:
            return self.replan(stops=stops, mode=mode, anchor=anchor)
        if v.mapid is None:
            self.log("[启] 地图还没认出来：先不开始动作")
            return False
        # build 那一拍还没认图，FSM 拿到的 topo 是 None；不补的话平台/全图模式
        # 会退进 ATTACK_ONLY_WAIT，巡逻永远不启动（与 tick 里的回填同一件事，
        # 但那次回填发生在第一拍，赶不上 `start` 里的状态选择）。
        if v.topo is not None and self.fsm.topo is not v.topo:
            self.fsm.set_topo(v.topo)
        self.stops = list(stops) if stops else None
        self.fsm.start(self.stops, mode=mode, anchor=anchor)
        self._started = True
        self.log("[启] 已接管动作：模式 %s%s" % (mode or self.fsm.mode,
                                               " · 有桩位" if anchor else ""))
        return True

    def start(self, stops: Optional[list] = None, wait: bool = True,
              mode: Optional[str] = None, anchor: Optional[dict] = None,
              plan_fn=None) -> bool:
        """起视觉 + 战斗。

        `plan_fn(vision) -> (stops, anchor)`：**视觉就绪之后**才调用，用来生成
        依赖地图的战斗计划（全图平台序列、按 mapid 存的定点桩位）。启动瞬间
        地图还没识别出来，所以这两件事只能等 ready。
        """
        if not self.build():
            return False
        self.stops = stops
        if not self.vision.start():
            return False
        if wait and not self.vision.wait_ready():
            self.log("视觉线程 %.0f 秒没出结果：窗口最小化 / 被遮挡 / 人物模板找不到"
                     % READY_TIMEOUT)
            self.stop()
            return False
        if plan_fn is not None:
            self._wait_mapid()          # 桩位/平台序列都按 mapid 取，等认图
            try:
                stops, anchor = plan_fn(self.vision)
            except Exception as e:
                self.log("战斗计划生成失败：%s" % e)
                self.stop()
                return False
            self.stops = stops
        self.fsm.start(list(stops) if stops else None, mode=mode, anchor=anchor)
        if (not stops and self.fsm.mode not in ("hold", "full")
                and self.vision.topo is not None):
            # 05 §5 的路线是"指定的"：没有目标平台，_observe 会永远停在原位
            self.log("提示：没指定巡逻平台（--stops 24,17），只会原地站桩打怪，不会换层。")
        self._started = True
        return True

    def tick(self) -> None:
        if self.fsm is None:
            return
        # 暂停就直接不推进：状态机内部全是 perf_counter() 算的截止时间，冻结期间
        # 不 tick 等于时间没走。恢复后若这一步已超时，走已有的 RECOVER 重规划，
        # 不再为此新增一套计时顺延逻辑。
        if self.paused:
            return
        # 拓扑是「认图之后」才建出来的，而 FSM 在 build() 那一拍拿到的是 None
        # （启动瞬间还没认图）。不回填的后果：platform_of / goto_platform /
        # 平台巡逻 / 脱困二级全部永久失效 —— 实测 2026-12-02 定点走不到桩位。
        # 换图时 vision.topo 会指向新图，这里 `is not` 比较顺带把换图也处理了。
        v = self.vision
        if v is not None and self.fsm.topo is not v.topo and self.fsm.set_topo(v.topo):
            self.log("[拓扑] 接管本图：平台 %d 个 / 边 %d 条 / 梯绳 %d 条"
                     % (len(v.topo.pg.platforms), len(v.topo.edges),
                        len(v.topo.pg.ladders)))
        self.fsm.tick()

    def _freeze(self, paused: bool) -> None:
        """只冻结状态机（含长按状态），不碰 driver 的任何闸门。"""
        self.paused = bool(paused)
        v = self.vision
        if v is not None:
            v.exp_active = not self.paused      # EXP 只累加"真的在刷"的时间
        # 状态机也要知道（2026-12-12）：长按模式下 driver 的 `release_all()` 会把攻击键
        # 松掉，而 FSM 的 `_atk_down` 还停在 True —— 恢复后它会认为「还按着」→ 一条 `KD`
        # 都不补 → 人站着不动，日志却全是正常起手。这条静默失效只有 hold 才有。
        f = self.fsm
        if f is not None and hasattr(f, "on_pause"):
            try:
                f.on_pause(self.paused)
            except Exception as e:
                self.log("[战] 通知状态机暂停失败：%s" % e)

    def set_paused(self, paused: bool) -> bool:
        """暂停 / 恢复动作输出（F10 人工急停 / 失焦）。返回生效后的状态。

        两层一起切：`self.paused` 冻结状态机，driver 的闸门兜住所有按键出口
        （含 tick 之外的路径，例如以后加的测试按钮）。

        **这是最强的一层**：driver 的 `paused` 连测谎桥接的 override 通道一起拦
        （人工急停优先，见 `InputDriver._write`）。
        """
        # 测谎接管还没结束时，解除急停不许把状态机放开（接管期间 tick 一跑，
        # 会在原地判怪/走位，恢复后位置全乱）。driver 的急停照常解除。
        self._freeze(bool(paused) or bool(self._lie_ovr))
        d = self.driver
        if d is not None and hasattr(d, "set_paused"):
            d.set_paused(bool(paused))
        return self.paused

    def set_lie_override(self, active: bool) -> bool:
        """测谎接管：暂停挂机 + 让出算力 + 只放开桥接通道（2026-12-12 用户拍板）。

        与 `set_paused` 的分工（必须分清，否则闸门互相覆盖）：
          · `set_paused` 动 driver 的 `paused` —— 拦一切，含桥接。急停 / 失焦用它。
          · 这里动 driver 的 `override_active` —— 只拦普通挂机键，
            Bridge 的控鼠 MM 与确认框 ESC 带 `override=True` 照走。
        **不能复用 `set_paused` 去设 driver**：`paused` 优先于 override，
        两条一起设等于把测谎的鼠标和 ESC 一起拦死。

        进入：先挂 override（顺带 `release_all()` 松键）→ 再挂起视觉 → 冻状态机。
        退出：清瞬态 → 放开视觉 → 摘 override → 按「是否还在人工急停」决定
        状态机冻不冻（急停优先于接管恢复）。
        """
        act = bool(active)
        if act == bool(getattr(self, "_lie_ovr", False)):
            return self.paused
        self._lie_ovr = act
        d, v = self.driver, self.vision
        if act:
            if d is not None and hasattr(d, "set_override"):
                d.set_override(True)
            if v is not None:
                v.suspend_ev.set()
            self._freeze(True)
        else:
            self._clear_lie_transient()
            if v is not None:
                v.suspend_ev.clear()
            if d is not None and hasattr(d, "set_override"):
                d.set_override(False)
            # 测谎期间用户按了 F10 就保持冻结：急停的意图不该被「测谎结束」解掉。
            self._freeze(bool(getattr(d, "paused", False)))
        return self.paused

    def _clear_lie_transient(self) -> None:
        """测谎结束后清一次瞬态：测谎那一分钟画面/坐标跟挂机完全无关。

        · tracker：轨迹和锁定目标全清（怪早就换了一批，留着会让第一拍去追幽灵）；
        · worldcoord.motion：速度估计清零（测谎的拖动/瞬移会被当成「人在高速移动」，
          不清的话恢复后头几拍会带着假速度预测，走位过冲）。

        不动 `wc.reset()`：那会连 canvas 可信度与 bias 结论一起清（重进图才该做的事），
        恢复后要多花一轮重新验证，不值得。
        """
        v = self.vision
        if v is None:
            return
        try:
            tr = getattr(v, "tracker", None)
            if tr is not None:
                tr.tracks.clear()
                tr._locked_id = None
                tr._locked_until = 0.0
        except Exception as e:
            self.log("[测谎] 清轨迹失败：%s" % e)
        try:
            wc = getattr(v, "wc", None)
            if wc is not None and getattr(wc, "motion", None) is not None:
                wc.motion.reset()
        except Exception as e:
            self.log("[测谎] 清速度估计失败：%s" % e)

    def replan(self, stops: Optional[list] = None, mode: Optional[str] = None,
               anchor: Optional[dict] = None) -> bool:
        """运行中改战斗计划（用户 2026-12-02：改模式/桩位不用重启程序）。

        只投递，不阻塞：战斗线程下一拍应用。未 start 过返回 False，界面据此
        提示「已保存，启动时生效」，不假装已经生效。
        """
        if not self._started or self.fsm is None:
            return False
        if stops is not None:
            self.stops = list(stops)
        self.fsm.request_replan(stops=stops, mode=mode, anchor=anchor)
        return True

    def stop(self) -> None:
        try:
            if self.fsm is not None:
                self.fsm.stop()
        except Exception:
            pass
        try:
            if self.motion is not None:
                self.motion.close()
        except Exception:
            pass
        if self.vision is not None:
            self.vision.stop()
        try:
            if self.driver is not None and self.driver is not self._driver_in:
                self.driver.close()
        except Exception:
            pass
        self._started = False

    # ------------------------------------------------------------------ 查询
    @property
    def topo(self):
        return self.vision.topo if self.vision is not None else None

    @property
    def md(self):
        return self.vision.md if self.vision is not None else None

    @property
    def cache(self):
        return self.vision.cache if self.vision is not None else {}

    # ------------------------------------------------------------------ 换图
    def travel_to(self, dst_map: int, max_legs: Optional[int] = None):
        """04 §6 步骤 2~4：走到 `dst_map`。返回 `TravelResult`（.ok / .reason）。

        只有 `start()` 之后才可用 —— 图内导航要 `fsm`，切图确认要 `vision.mapid`。
        """
        from .travel import Traveler

        if self.vision is None or self.fsm is None:
            raise RuntimeError("travel_to 需要先 start()")
        tr = Traveler(self.cfg, fsm=self.fsm, vision=self.vision, log=self.log)
        return tr.travel(int(dst_map), max_legs=max_legs)

    def describe(self) -> str:
        parts = ["视 %.1ffps" % (self.vision.fps() if self.vision else 0.0)]
        if self.fsm is not None:
            parts.append(self.fsm.describe())
        if self.motion is not None:
            parts.append(self.motion.describe())
        return " | ".join(parts)
