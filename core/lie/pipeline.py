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
        self.last_lock = None

    def reset(self) -> None:
        self._clicked_confirm = False
        self.last_lock = None
        if self.beam is not None:
            self.beam.reset()
        if self.servo is not None:
            self.servo.reset()
        if self.stab is not None:
            self.stab.reset()
        if self.tracker is not None:
            self.tracker.reset()
        self.stage.reset()

    def tick(self, frame_bgr, t: float):
        out = self.stage.update(frame_bgr, t)

        if out.phase == "COUNT":
            self._clicked_confirm = False
            if out.seed is not None and self.tracker is not None:
                self.tracker.set_seed(out.seed)
            return None

        if out.phase == "DONE":
            if self.beam is not None:
                self.beam.reset()
            if self.servo is not None:
                self.servo.reset()
            if self.stab is not None:
                self.stab.reset()
            # 结算弹窗出现时自动移动并点击「确认」
            if (out.confirm_btn is not None and not self._clicked_confirm
                    and self.servo is not None):
                self.servo.click_at(out.confirm_btn)
                self._clicked_confirm = True
            return None

        if out.phase != "TRACK" or out.arena_bgr is None:
            return None

        # [02b] 稳像 -> [01] 候选 -> [03] 关联 -> [04] 波束 -> [05] 控鼠
        self.stab.step(out.arena_bgr)
        cands = self.det.detect(out.arena_bgr, t)
        tracks = self.tracker.update(t, out.arena_bgr, cands, self.stab)
        best: Optional[TrackState] = self.scorer(tracks)
        lock = self.beam.update(t, best, self.stab) if self.beam is not None else None
        if lock is not None and self.servo is not None:
            self.servo.step(out.arena_xy, out.arena_bgr, lock)
        self.last_lock = lock
        return lock
