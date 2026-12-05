"""总装：抓屏 -> [02] 阶段 -> [01] 候选 -> [03] 关联 -> [04] 波束 -> [05] 控鼠。"""

import math
from typing import Callable, Optional

from .schema import TargetLock, TrackState


def _default_scorer(tracks, *_args, **_kw):
    """旧打分：只在这一帧有观测的轨里取最高分。

    保留给探针做对照，**不再装进总装**：真身与鬼影亮度相同、分数几乎并列，
    取 `max(score)` 等于每帧重新赌一次峰，赌错就自锁到鬼影上。
    """
    live = [t for t in tracks if t.miss == 0]
    return max(live, key=lambda x: (x.score, x.n)) if live else None


class ContinuityScorer:
    """离「上一帧 + 上一帧位移」最近的那条轨（历史不足时退回分数最高）。

    病根：`_default_scorer` 每帧独立赌峰。真身和鬼影（= P 秒前的真身）亮度一样、
    [03] 分数几乎并列；鬼影也在平滑移动，所以**只有运动连续性**能分开。用
    `2*prev - prev2` 外推下一帧位置，挑离它最近的轨 —— 石盘坐标里这两条才是直线
    运动，背景漂移已经被 [02b] 扣掉，不会被带歪。

    实测（judge_cross 真值，rec_success 判定段 1085 帧，`probe_scorer_cont`）：
        @40px 全段 34.8% -> 66.4%，@55px 36.2% -> 78.7%
        分段 t>=2P：90.7% / 99.7%（P..2P：75.3% / 95.5%）

    盲区排除已删（2026-12-05）：旧版在 TRACK 开头 P 秒里「排掉离 seed 45px 内的轨」，
    理由是起点上的峰是 COUNT 遗留的鬼影。`probe_scorer_cont` 在 rec_success 1085 帧上
    重测（边界禁峰 55 已生效的现役基线）：
        cont（排 45px）     全段@55 54.2%  err50 29.2px
        cont-noseed（不排） 全段@55 80.0%  err50 20.7px
    这条规则把「起步还贴着起点慢走」的真身一起排掉了。旧注释里的 1.7% 是边界禁峰
    之前的旧基线，已失效。
    """

    def __init__(self) -> None:
        self.seed = None            # 石盘坐标（只用来清历史）
        self.t0 = None              # seed 那一帧的时间戳
        self._h = []                # 最近几帧锁到的位置（石盘坐标）

    # ------------------------------------------------------------------ 状态
    def set_seed(self, seed, t: float = None) -> None:
        """新一局起点只用来清历史（盲区排除已删），签名留给 `_seed_if_can`。"""
        self.seed = None if seed is None else (float(seed[0]), float(seed[1]))
        self.t0 = None if t is None else float(t)
        self._h.clear()

    def reset(self) -> None:
        self.set_seed(None)

    # ------------------------------------------------------------------ 选轨
    def __call__(self, tracks, t: float = None):
        live = [x for x in tracks if x.miss == 0]
        if not live:
            # 本帧全 miss：历史不清空，COAST 漏一两帧回来还能直接接上外推
            return None
        if len(self._h) < 2:
            best = max(live, key=lambda x: (x.score, x.n))
        else:
            px = 2.0 * self._h[-1][0] - self._h[-2][0]
            py = 2.0 * self._h[-1][1] - self._h[-2][1]
            best = min(live, key=lambda x: math.hypot(x.qx - px, x.qy - py))
        # 跳变重置已撤回（2026-12-05）：R=120 离线逐位等价基线（80.0%），但第 19 局
        # 实机 >120px 跳了 18 次（第 18 局 6 次），hitRatio 36.0% vs 36.6% 没有改善。
        # 机制上 clear() 之后下一帧退回 max(score) 裸赌峰，跳得越多赌得越多。
        # 一次假峰污染外推这条链确实存在（probe_jump_reset 注释），但目前没有既
        # 不伤离线又能打断它的改法 —— 选轨判据到此封顶，别再往这里加机制。
        self._h.append((best.qx, best.qy))
        if len(self._h) > 4:
            self._h.pop(0)
        return best


class LiePipeline:
    """五重寻真总装编排器。"""

    # 盘内中心：750x500 arena 的正中。实测 live13 COUNT 段白形质心
    # 在 (373.5~374.2, 249.4~250.4)，与它差 1.2~1.6px。
    CENTER_PX = (375.0, 250.0)

    def __init__(self, stage_mgr, detector, tracker, stab, scorer=None,
                 beam=None, servo=None, lock_mode="track") -> None:
        self.stage = stage_mgr
        self.det = detector
        self.tracker = tracker
        self.stab = stab
        # "track" = 现役（[03]/[04] 选出来的 lock）
        # "center" / "seed" = B 类实验，绕开选轨直接锁死落点，只用于量底数
        self.lock_mode = lock_mode
        # 默认装 ContinuityScorer：`max(score)` 每帧重新赌峰，是 78%->47% 的病根
        self.scorer: Callable = scorer or ContinuityScorer()
        self.beam = beam
        self.servo = servo
        self._clicked_confirm = False
        self._in_done = False
        self.last_lock = None
        self._trk_t0 = None       # 进 TRACK 的时刻（盲区兜底的计时起点）
        self._seed_px = None      # COUNT 段白光质心（盘内坐标）

    def reset(self) -> None:
        self._clicked_confirm = False
        self._in_done = False
        self.last_lock = None
        self._trk_t0 = None
        self._seed_px = None
        if self.beam is not None:
            self.beam.reset()
        if self.servo is not None:
            self.servo.reset()
        if self.stab is not None:
            self.stab.reset()
        if self.tracker is not None:
            self.tracker.reset()
        _reset_if_can(self.scorer)      # 带历史的选轨器不清，下一局第一帧会用上局结尾外推
        _reset_if_can(self.det)
        self.stage.reset()

    def _disc_seed(self, seed):
        """盘内坐标 -> 石盘坐标。`[02b]` 没接时原样返回（盘内尺度和石盘差一个累积平移）。"""
        st = self.stab
        if st is None or not hasattr(st, "to_disc"):
            return seed
        return st.to_disc(float(seed[0]), float(seed[1]))

    def tick(self, frame_bgr, t: float):
        out = self.stage.update(frame_bgr, t)

        if out.phase == "COUNT":
            self._in_done = False
            self._clicked_confirm = False
            self._trk_t0 = None      # 跳过 DONE 直接重开的局也不串上局计时
            if out.seed is not None:
                self._seed_px = out.seed
                if self.tracker is not None:
                    self.tracker.set_seed(out.seed)
                # 选轨器的历史在石盘坐标里，种子给的是盘内坐标，先换到同一套
                _seed_if_can(self.scorer, self._disc_seed(out.seed), t)
            # [01] 的整周期相减要 P 帧前的参考帧；COUNT 段是唯一"没有移动鬼影"的历史，
            # 不攒就等于把追踪段前 6.27s 全判成盲区（实测可救回 177/376 帧）。
            if out.arena_bgr is not None:
                obs = getattr(self.det, "observe_count", None)
                if obs is not None:
                    obs(out.arena_bgr, t, out.seed)
            return None

        if out.phase == "DONE":
            # 复位只在「刚进 DONE」做一次：DONE 会持续到 stage 自己 reset，
            # 每帧全量 reset 会把结算期间的 det 历史反复清空。
            if not self._in_done:
                self._in_done = True
                self._trk_t0 = None
                self._seed_px = None
                if self.beam is not None:
                    self.beam.reset()
                if self.servo is not None:
                    self.servo.reset()
                if self.stab is not None:
                    self.stab.reset()
                if self.tracker is not None:
                    self.tracker.reset()
                _reset_if_can(self.scorer)
                # 漏了这行，下一局 TRACK 会拿上一局的 hist 去抹鬼影 → 连锁抹偏
                _reset_if_can(self.det)
            # 结算弹窗出现时自动移动并点击「确认」
            if (out.confirm_btn is not None and not self._clicked_confirm
                    and self.servo is not None):
                self.servo.click_at(out.confirm_btn)
                self._clicked_confirm = True
            return None

        self._in_done = False
        if out.phase != "TRACK" or out.arena_bgr is None:
            return None

        # [02b] 稳像 -> [01] 候选 -> [03] 关联 -> [04] 波束 -> [05] 控鼠
        self.stab.step(out.arena_bgr)
        cands = self.det.detect(out.arena_bgr, t)
        tracks = self.tracker.update(t, out.arena_bgr, cands, self.stab)
        best: Optional[TrackState] = self.scorer(tracks, t)
        lock = self.beam.update(t, best, self.stab) if self.beam is not None else None

        # 盲区兜底：`hist` 要攒满整周期 P 才出残差，TRACK 开头这半个周期物理上没输出。
        # 真身从盘心 seed 起步、3s 内不出 40px（rec_success 1085 帧实测 @40 22.9%，
        # 0.5P 之后 0%），所以只补前 0.5P，锁死起点就是这段唯一能拿分的动作。
        if self._trk_t0 is None:
            self._trk_t0 = t
        blind_fill = False
        if (lock is None or lock.mode == "LOST") and self._seed_px is not None:
            per = float(getattr(self.det, "period_sec", 6.2667) or 6.2667)
            if (t - self._trk_t0) < 0.5 * per:
                lock = TargetLock(float(self._seed_px[0]), float(self._seed_px[1]),
                                  "LOCK", 0.5)
                blind_fill = True

        # B 类实验：把 [03]/[04] 的选轨结果短路成固定落点。
        # 目的不是上线，是量出「纯锁盘心」的 meanErrorPx 底数，判断整条追踪链
        # 到底是正贡献还是负贡献（马斯克第 2 步：该删的东西别优化）。
        # 位置刻意放在 blind_fill 之后、servo.step 之前：前面的 [01]~[04] 照常
        # 全跑，帧率与时序跟现役完全对齐，单变量只差"控鼠落点"。
        forced = False
        if self.lock_mode in ("center", "seed"):
            if self.lock_mode == "seed" and self._seed_px is not None:
                fx, fy = float(self._seed_px[0]), float(self._seed_px[1])
            else:
                # B2 兜底：某局没采到 COUNT 白形质心就退回盘心，别在解包处炸
                fx, fy = self.CENTER_PX
            lock = TargetLock(fx, fy, "LOCK", 1.0)
            forced = True

        # [05] 先跑：跳变门在 servo 里，它判为毛刺的 lock 不能回灌 hist
        jumped = False
        if lock is not None and self.servo is not None:
            self.servo.step(out.arena_xy, out.arena_bgr, lock, t)
            jumped = bool(getattr(self.servo, "last_jump", False))
        # 闭环回传：[04] 的输出就是「P 秒后该抹掉的鬼影位置」，没有它破不了对称性。
        # 但错锁写进 hist = 下一周期抹错洞，鬼影残留成最强峰 → 自引用连锁。
        # `servo is None`（离线回归不带控鼠）时 jumped 恒 False，行为不变。
        # `blind_fill` 是补出来的起点，不是 [01] 看到的东西，回灌会把错位置
        # 当成「P 秒前真身」写进抹洞表，下一周期连锁抹偏。
        # `forced`（B 类实验）同理：固定落点不是 [01] 的观测，回灌等于自己
        # 在盘心钉一个洞，那就不止一个变量了。
        if (lock is not None and lock.mode != "LOST" and not jumped
                and not blind_fill and not forced):
            feed = getattr(self.det, "feed_lock", None)
            if feed is not None:
                feed((lock.x, lock.y))
        self.last_lock = lock
        return lock


def _reset_if_can(det) -> None:
    """检测器是可插拔的，NullDetector/TruthDetector 没有状态，能 reset 才 reset。"""
    if det is None:
        return
    fn = getattr(det, "reset", None)
    if fn is not None:
        fn()


def _seed_if_can(scorer, seed, t) -> None:
    """只有 ContinuityScorer 吃 seed；外部传进来的纯函数 scorer 没有这个方法。"""
    fn = getattr(scorer, "set_seed", None)
    if fn is not None:
        try:
            fn(seed, t)
        except TypeError:               # 只收一个参数的老式实现
            fn(seed)
