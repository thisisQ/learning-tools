# -*- coding: utf-8 -*-
"""临时诊断：实机一帧的时间都花在哪（grab / stage 内部三段）。

为什么要有它
------------
`run_live.py --dry` 在真游戏窗口上只有 **29.9fps（p50 33.5ms）**，而同一份代码在
北斗服务管理器（704x471）上是 60.0fps（p50 16.7ms）。测谎的整周期 P=376 帧是按
59.9fps 标定的，掉到 30fps 等于周期变成 12.5s，`[01]` 的 `period=376` 直接失效。
所以先量清楚是抓屏慢还是处理慢，别猜。

只读：不按键、不发包、不写文件。
用法：python tools/lie/_prof_live.py --frames 150
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import numpy as np

from core import window as win
from core.capture import ScreenCapture
from core.lie.stage_seed import StageManager


def _patch(obj, name, box):
    """把 obj.name 包一层计时，累加到 box[name]。"""
    fn = getattr(obj, name)
    key = name

    def wrap(*a, **kw):
        t0 = time.perf_counter()
        try:
            return fn(*a, **kw)
        finally:
            box.setdefault(key, []).append((time.perf_counter() - t0) * 1000.0)

    setattr(obj, name, wrap)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--keyword", default="北斗")
    a = ap.parse_args()

    hw = None
    for h, title, cls, rect in _enum(a.keyword):
        if "maple" in cls.lower():
            hw = h
    if not hw:
        print("没找到 MapleStoryClass 窗口")
        return 1
    rect = win.client_rect(hw)
    ox, oy, cw, ch = rect
    print("窗口 %r 客户区 %dx%d @ (%d,%d)" % (win.title_of(hw), cw, ch, ox, oy))

    grab = ScreenCapture(0, crop=rect)
    stage = StageManager("")
    box = {}
    _patch(stage.ui, "check_ui_state", box)
    _patch(stage.locator, "locate", box)
    _patch(stage.fx, "match", box)

    grab_ms, stage_ms, total = [], [], []
    for i in range(a.frames):
        t_all = time.perf_counter()
        t0 = time.perf_counter()
        frame = grab.grab()
        grab_ms.append((time.perf_counter() - t0) * 1000.0)
        if frame is None or frame.size == 0:
            continue
        t1 = time.perf_counter()
        out = stage.update(frame, i / 60.0)
        stage_ms.append((time.perf_counter() - t1) * 1000.0)
        total.append((time.perf_counter() - t_all) * 1000.0)
    grab.release()

    hit = out.phase if 'out' in dir() else "?"
    print("帧 %d  末帧 phase=%s arena=%s" % (len(total), hit, out.arena_xy))
    print("%-16s %8s %8s %8s" % ("段", "p50", "p95", "max"))
    for name, arr in (("grab", grab_ms), ("stage.update", stage_ms),
                      ("一帧合计", total)):
        if arr:
            v = np.array(arr)
            print("%-16s %8.1f %8.1f %8.1f"
                  % (name, np.percentile(v, 50), np.percentile(v, 95), v.max()))
    print("\nstage 内部（每帧平均调用次数 %d 帧）："
          % max(1, len(total)))
    for k, v in box.items():
        print("  %-16s p50 %6.1fms  调用 %d 次" %
              (k, np.percentile(np.array(v), 50), len(v)))
    return 0


def _enum(keyword):
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n > 0:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if keyword in b.value:
                    cls = ctypes.create_unicode_buffer(256)
                    u.GetClassNameW(h, cls, 256)
                    out.append((h, b.value, cls.value, win.client_rect(h)))
        return True

    u.EnumWindows(cb, 0)
    return out


if __name__ == "__main__":
    sys.exit(main())
