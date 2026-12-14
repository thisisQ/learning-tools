# -*- coding: utf-8 -*-
"""主角色位置快照：视觉线程写、HUD 预览线程读。

为什么需要这一层：
主角色由 YOLO 第 8 类产出，而 YOLO 只活在 `VisionEngine._loop` 的
`DetectWorker` 里。HUD 主线程只读引擎快照、不再自己起抓屏循环（2026-12-14 把
`ui/hud.py` 里那条独立的 `VisionWorker` 删了），拿不到 `DetectResult` 本体。
不加共享快照的话，把 `mainview.backend` 切成 yolo 后 HUD 预览会永久显示「人物未找到」。

为什么不做成「谁都能算一份」：
两份 YOLO 会话意味着双倍内存 + 两个线程抢同一块 GPU/CPU。
这里只传**结果**（几个整数），代价是一次加锁赋值。

时限：`max_age` 默认 0.6s。YOLO 批次在 CPU 上约 5Hz，0.6s 能容忍丢一批；
再长就说明线程停了，宁可报「未找到」也不要拿过期坐标去走位。
"""
from __future__ import annotations

import threading
import time
from typing import Optional, Tuple

_LOCK = threading.Lock()
_LATEST: dict = {}


def publish(pos: Optional[Tuple[int, int]] = None,
            bbox: Optional[Tuple[int, int, int, int]] = None,
            feet_y: Optional[int] = None,
            score: float = 0.0,
            src: str = "yolo",
            now: Optional[float] = None) -> None:
    """写一份快照（视觉线程每帧调一次）。pos 为 None 表示本帧没认到人。"""
    global _LATEST
    t = time.perf_counter() if now is None else float(now)
    with _LOCK:
        _LATEST = {"pos": pos, "bbox": bbox, "feet_y": feet_y,
                   "score": float(score), "src": src, "ts": t}


def snapshot(max_age: float = 0.6,
             now: Optional[float] = None) -> Optional[dict]:
    """读快照；过期、未找到人或从未写过都返回 None。"""
    t = time.perf_counter() if now is None else float(now)
    with _LOCK:
        d = dict(_LATEST)
    if not d or d.get("pos") is None:
        return None
    if max_age > 0 and (t - float(d.get("ts", 0.0))) > max_age:
        return None
    return d


def clear() -> None:
    global _LATEST
    with _LOCK:
        _LATEST = {}
