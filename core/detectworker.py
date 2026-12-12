"""03 §8.2 后台检测流水线：抓帧不等检测，主循环永远拿最新一批结果。

为什么不是「再起一个线程池」：
`Matcher` 内部已经用 4 线程跑 `matchTemplate`（OpenCV 匹配会释放 GIL），
再叠一层池子只会让 8~16 个任务抢同一批 CPU，帧率反而掉。这里用的是
**单工作线程 + 只保留最新一帧** 的生产者/消费者：

    抓帧线程          工作线程                主循环
    submit(frame) --> 取最新一帧检测 --> poll() 拿结果
      gen=5            (gen=3 检完发现已提交 5 → 丢弃)

这样帧率由抓帧决定，检测慢的时候是「掉检测帧」而不是「堵住画面」，
掉的那几帧正好由 `MobTracker` 的速度外推兜住（03 §5.1）。

**丢弃判据按 03 §8.2 原话「丢弃因切图导致晚到的检测批次」**，只有一种批次作废：
换图（`invalidate()`）之前提交、之后才检完的那批（`epoch` 不匹配）。滞后本身不是
丢弃理由 —— 检测慢时拿到的仍是手上最新的一包，交给 `MobTracker` 外推即可；
一刀切丢滞后帧会让「全库首扫 1 秒」这种正常慢批次永远被丢，活跃集也就永远建不起来。
`lag` 只作为诊断数字留在结果里（差几帧），不参与取舍。
"""
from __future__ import annotations

import inspect
import threading
import time
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

from .matcher import DetectResult, Matcher


@dataclass
class _Job:
    gen: int
    frame: np.ndarray
    ts: float
    mob_ids: Optional[set]
    epoch: int = 0               # 提交时手里的地图代次，换图会 +1
    # 主视口给出的人物中心（画面坐标，None = 本帧没认到人）。只给「第二路朝向」
    # 裁 ROI 用：检测线程看不到主循环的识别结果，必须随帧一起带进来。
    roi_hint: Optional[Tuple[int, int]] = None


class DetectWorker:
    """把 `Matcher.detect` 挪到常驻线程，只保留最新一帧待检。

    用法：
        w = DetectWorker(matcher)
        w.submit(frame, ts)                 # 每抓到一帧就丢进来，非阻塞
        res = w.poll()                      # 主循环每帧问一次，可能返回 None
        if res: tracker.step(res.detections, ts=res.ts, full_scan=...)
    """

    def __init__(self, matcher: Matcher, autostart: bool = True,
                 max_lag: int = 1) -> None:
        self.m = matcher
        # `roi_hint` 只有 YoloMatcher 认（第二路朝向的 ROI 中心）。模板后端没有这个
        # 参数，直接传会 TypeError —— 所以先看签名，一次性决定带不带。
        try:
            self._hint_ok = "roi_hint" in inspect.signature(matcher.detect).parameters
        except (TypeError, ValueError):
            self._hint_ok = False
        # max_lag 只为兼容老调用保留，**不再用于丢弃**：03 §8.2 的丢弃依据是
        # 「因切图导致晚到」（epoch 不匹配），滞后帧数只进 lag 诊断。
        self.max_lag = max(0, int(max_lag))
        self._cv = threading.Condition()
        self._job: Optional[_Job] = None
        self._res: Optional[Tuple[_Job, DetectResult]] = None
        self._submitted = 0
        self._consumed = 0
        self._dropped = 0            # 检完发现已被新帧顶掉的批次数（只统计，不影响使用）
        self._superseded = 0         # 还没开检就被新帧顶掉的帧数
        self._epoch = 0              # 地图代次：invalidate() 时 +1
        self._stale = 0              # 换图后作废的晚到批次数
        self._busy = False
        self._stop = False
        self._cost_ms = 0.0
        self._last_lag = 0
        self._th = threading.Thread(target=self._loop, name="DetectWorker", daemon=True)
        if autostart:
            self._th.start()

    # ---------------- 生产端 ----------------
    def submit(self, frame: np.ndarray, ts: Optional[float] = None,
               mob_ids: Optional[Sequence[int]] = None,
               roi_hint: Optional[Tuple[int, int]] = None) -> int:
        """丢一帧进来，立刻返回。frame 必须已经 copy 过（抓屏缓冲会被复用）。

        `roi_hint` = 主视口当帧给出的人物中心（画面坐标）。只用于第二路朝向裁 ROI；
        不带也完全正常，只是那一批少了方向（第二路会退回用 YOLO 主角色框当锚）。
        """
        now = time.perf_counter() if ts is None else float(ts)
        with self._cv:
            self._submitted += 1
            if self._job is not None:
                self._superseded += 1        # 上一帧还没开检，直接被顶掉
            self._job = _Job(self._submitted, frame, now,
                             None if mob_ids is None else set(mob_ids),
                             self._epoch,
                             roi_hint if self._hint_ok else None)
            self._cv.notify()
            return self._submitted

    def invalidate(self, why: str = "") -> None:
        """换图：作废「切图前提交、切图后才有结果」的批次（03 §8.2 的丢弃依据）。

        换图后画面坐标系全变了（01 §地图切换重置），上一张图的检测框落到新图上
        是纯噪声，必须丢；这跟「检测慢了两帧」是两回事，后者仍然可用。
        """
        with self._cv:
            self._epoch += 1
            self._job = None                 # 待检的那帧属于旧图，直接扔
            self._res = None                 # 手上待用的那批也作废
            self._cv.notify_all()

    # ---------------- 消费端 ----------------
    def poll(self, strict: bool = True) -> Optional[DetectResult]:
        """取结果：返回手上最新一批，`None` 表示这轮还没检完。

        只有两种情况不给结果：① 这一批已经消费过；② 它是换图前的旧批次（epoch 不符）。
        **滞后多少帧不是丢弃理由**（文档只要求丢切图晚到的批次）—— 拿最新一包交给
        tracker 外推，比空手等下一批好。`strict` 参数仅为老调用兼容保留。
        """
        with self._cv:
            if self._res is None:
                return None
            job, res = self._res
            self._res = None
            if job.gen <= self._consumed:      # 已经消费过同一批
                return None
            if job.epoch != self._epoch:       # 换图前的那批
                self._stale += 1
                return None
            lag = self._submitted - job.gen
            self._consumed = job.gen
            self._last_lag = lag
            res.lag = lag
            return res

    def wait(self, timeout: float = 0.5) -> Optional[DetectResult]:
        """等一批结果（含超时），给离线回放/单帧调试用。"""
        end = time.perf_counter() + timeout
        with self._cv:
            while self._res is None:
                left = end - time.perf_counter()
                if left <= 0 or self._stop:
                    return None
                self._cv.wait(left)
        return self.poll()

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def lag(self) -> int:
        """最近一次消费的结果落后最新提交帧几帧。>1 说明检测跟不上抓帧。"""
        with self._cv:
            return self._last_lag

    def stats(self) -> dict:
        with self._cv:
            return {"submitted": self._submitted, "consumed": self._consumed,
                    "dropped": self._dropped, "superseded": self._superseded,
                    "stale": self._stale, "busy": self._busy,
                    "cost_ms": self._cost_ms, "lag": self._last_lag}

    def describe(self) -> str:
        s = self.stats()
        return ("提交 %d / 消费 %d / 顶掉 %d / 换图作废 %d | 单批 %.0fms | 滞后 %d 帧"
                % (s["submitted"], s["consumed"], s["superseded"], s["stale"],
                   s["cost_ms"], s["lag"]))

    # ---------------- 工作线程 ----------------
    def _loop(self) -> None:
        while True:
            with self._cv:
                while self._job is None and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                job = self._job
                self._job = None
                self._busy = True
            t0 = time.perf_counter()
            try:
                if job.roi_hint is not None:
                    res = self.m.detect(job.frame, ts=job.ts, mob_ids=job.mob_ids,
                                        roi_hint=job.roi_hint)
                else:
                    res = self.m.detect(job.frame, ts=job.ts, mob_ids=job.mob_ids)
            except Exception as exc:                      # 单帧失败不能把线程带走
                res = DetectResult(ts=job.ts)
                res.error = repr(exc)
            cost = (time.perf_counter() - t0) * 1000.0
            with self._cv:
                self._busy = False
                self._cost_ms = cost
                if job.gen < self._submitted:
                    # 期间又提交了新帧：这批仍是最新完成的一包，照常存着；
                    # 下一批完成会覆盖它，主循环拿到的永远是最近一包（03 §8.2）。
                    self._dropped += 1
                if job.epoch != self._epoch:
                    self._stale += 1        # 换图了，这批落点已不属于当前地图
                elif self._res is None or job.gen > self._res[0].gen:
                    self._res = (job, res)
                self._cv.notify_all()

    def stop(self, join: bool = True) -> None:
        with self._cv:
            self._stop = True
            self._job = None
            self._cv.notify_all()
        if join and self._th.is_alive():
            self._th.join(timeout=2.0)

    def close(self) -> None:
        self.stop()
        self.m.close()
