"""总装：抓屏 -> [02] 阶段 -> [01] 候选 -> [03] 关联 -> [04] 波束 -> [05] 控鼠。"""

from typing import Callable, Optional

from .schema import TrackState


def _default_scorer(tracks):
    """默认打分：只在这一帧有观测的轨里取最高分。"""
    live = [t for t in tracks if t.miss == 0]
    return max(live, key=lambda x: (x.score, x.n)) if live else None


class LiePipeline:
    """五重寻真总装编排器。"""

    def __init__(self, stage_mgr, detector, tracker, stab, scorer=None,
                 beam=None, servo=None) -> None:
        self.stage = stage_mgr
        self.det = detector
        self.tracker = tracker
        self.stab = stab
        self.scorer: Callable = scorer or _default_scorer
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
        _reset_if_can(self.det)
        self.stage.reset()

    def tick(self, frame_bgr, t: float):
        out = self.stage.update(frame_bgr, t)

        if out.phase == "COUNT":
            self._in_done = False
            self._clicked_confirm = False
            if out.seed is not None and self.tracker is not None:
                self.tracker.set_seed(out.seed)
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
        best: Optional[TrackState] = self.scorer(tracks)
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
