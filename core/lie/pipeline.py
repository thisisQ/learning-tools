"""总装：抓屏 -> [02] 阶段 -> [01] 候选 -> [03] 关联 -> [04] 波束 -> [05] 控鼠。"""

import math
from typing import Callable, Optional

from .schema import TrackState

BLIND_SEC = 6.3        # 盲区时长 = 整周期 P（秒）。实机只有 19fps，按帧数算会盖满整局
BLIND_FRAMES = 376     # 没有时间戳时（探针直接调 scorer）退回帧数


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

    `seed`：TRACK 开头的盲区（还没有 P 秒自己的历史）里，落在起点上的那个峰恒是
    鬼影（t-P 落在 COUNT 帧，真身还钉在起点），所以先把离 seed 45px 内的轨排掉。
    实测盲区不做这一步只有 1.7%@40px，做了 82.5%。

    盲区按时长判（`blind_sec`）而不是帧数：实机 19fps，376 帧要 19s > 追踪 18s，
    按帧数会把「排掉起点附近」这件事拖满整局，真身回到起点时反而被排掉。
    """

    def __init__(self, blind_sec: float = BLIND_SEC,
                 blind_frames: int = BLIND_FRAMES,
                 seed_r: float = 45.0) -> None:
        self.blind_sec = float(blind_sec)
        self.blind_frames = int(blind_frames)
        self.seed_r = float(seed_r)
        self.seed = None            # 石盘坐标（调用方负责换算）
        self.t0 = None              # seed 那一帧的时间戳
        self._h = []                # 最近几帧锁到的位置（石盘坐标）
        self._n = 0                 # 进过盲区判定的帧数

    # ------------------------------------------------------------------ 状态
    def set_seed(self, seed, t: float = None) -> None:
        """倒计时给的起点（石盘坐标）。新一局的起点必须把历史一起清掉。"""
        self.seed = None if seed is None else (float(seed[0]), float(seed[1]))
        self.t0 = None if t is None else float(t)
        self._h.clear()
        self._n = 0

    def reset(self) -> None:
        self.set_seed(None)

    # ------------------------------------------------------------------ 选轨
    def __call__(self, tracks, t: float = None):
        live = [x for x in tracks if x.miss == 0]
        if not live:
            # 本帧全 miss：历史不清空，COAST 漏一两帧回来还能直接接上外推
            return None
        if self.seed is not None and self._in_blind(t):
            keep = [x for x in live
                    if math.hypot(x.qx - self.seed[0], x.qy - self.seed[1]) > self.seed_r]
            if keep:                # 全被排掉就退回原集合，绝不能返回空
                live = keep
        self._n += 1
        if len(self._h) < 2:
            best = max(live, key=lambda x: (x.score, x.n))
        else:
            px = 2.0 * self._h[-1][0] - self._h[-2][0]
            py = 2.0 * self._h[-1][1] - self._h[-2][1]
            best = min(live, key=lambda x: math.hypot(x.qx - px, x.qy - py))
        self._h.append((best.qx, best.qy))
        if len(self._h) > 4:
            self._h.pop(0)
        return best

    def _in_blind(self, t) -> bool:
        if t is not None and self.t0 is not None:
            return (float(t) - self.t0) < self.blind_sec
        if t is not None and self.t0 is None:
            # 没有起点时间戳但有时刻：以第一次调用为 0 点
            self.t0 = float(t)
            return True
        return self._n < self.blind_frames


class LiePipeline:
    """五重寻真总装编排器。"""

    def __init__(self, stage_mgr, detector, tracker, stab, scorer=None,
                 beam=None, servo=None) -> None:
        self.stage = stage_mgr
        self.det = detector
        self.tracker = tracker
        self.stab = stab
        # 默认装 ContinuityScorer：`max(score)` 每帧重新赌峰，是 78%->47% 的病根
        self.scorer: Callable = scorer or ContinuityScorer()
        self.beam = beam
        self.servo = servo
        self._clicked_confirm = False
        self._in_done = False
        self.last_lock = None

    def reset(self) -> None:
        self._clicked_confirm = False
        self._in_done = False
        self.last_lock = None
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
            if out.seed is not None:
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
        # [05] 先跑：跳变门在 servo 里，它判为毛刺的 lock 不能回灌 hist
        jumped = False
        if lock is not None and self.servo is not None:
            self.servo.step(out.arena_xy, out.arena_bgr, lock, t)
            jumped = bool(getattr(self.servo, "last_jump", False))
        # 闭环回传：[04] 的输出就是「P 秒后该抹掉的鬼影位置」，没有它破不了对称性。
        # 但错锁写进 hist = 下一周期抹错洞，鬼影残留成最强峰 → 自引用连锁。
        # `servo is None`（离线回归不带控鼠）时 jumped 恒 False，行为不变。
        if lock is not None and lock.mode != "LOST" and not jumped:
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
