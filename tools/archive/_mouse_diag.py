# -*- coding: utf-8 -*-
"""鼠标通道最小诊断：先看光标会不会自己动，再单步测倍率。

区别于 probe_mouse 的批量测试，这里每条命令之间留足 300ms，
并把「静默观察」单独拉出来——用来判断是否存在外部程序抢光标。
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.input_driver import InputDriver, cursor_pos  # noqa: E402


def watch(sec: float = 3.0, step: float = 0.15) -> int:
    """不发任何命令，只读光标。返回漂移次数。"""
    print("[0] 静默观察 %.1fs（不发任何命令）" % sec)
    base = cursor_pos()
    print("    起点 %s" % (base,))
    moved = 0
    prev = base
    t0 = time.time()
    while time.time() - t0 < sec:
        time.sleep(step)
        p = cursor_pos()
        if p != prev:
            moved += 1
            print("    %5.2fs  %s  (Δ %+d,%+d)" % (time.time() - t0, p, p[0] - prev[0], p[1] - prev[1]))
            prev = p
    if moved == 0:
        print("    3 秒内光标完全没动 -> 没有外部程序抢光标")
    else:
        print("    光标自己动了 %d 次 -> 有外部程序在移动/锁定光标" % moved)
    return moved


def step_test(d: InputDriver, n: int = 8, cmd: int = 10, axis: str = "x") -> None:
    print("\n[1] 单步 MM %s，每条间隔 300ms" % (("%d 0" % cmd) if axis == "x" else ("0 %d" % cmd)))
    ratios = []
    for i in range(n):
        p0 = cursor_pos()
        if axis == "x":
            d.move_by(cmd, 0)
        else:
            d.move_by(0, cmd)
        time.sleep(0.30)
        p1 = cursor_pos()
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        got = dx if axis == "x" else dy
        ratios.append(got / float(cmd))
        print("    %d: %s -> %s   Δ=(%+d,%+d)  倍率=%.2f" % (i + 1, p0, p1, dx, dy, got / float(cmd)))
    if ratios:
        s = sorted(ratios)
        print("    倍率 中位 %.2f  范围 %.2f~%.2f" % (s[len(s) // 2], s[0], s[-1]))


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    cmd = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    d = InputDriver(log=lambda m: print("   " + m))
    if not d.ready:
        print("没找到能握手的 Pico。已枚举串口: %s" % (InputDriver.list_ports() or "无"))
        return 1
    print("[连接] %s 已握手" % d.port)
    try:
        home = cursor_pos()
        moved = watch()
        if moved == 0:
            step_test(d, n=n, cmd=cmd, axis="x")
            step_test(d, n=max(2, n // 2), cmd=cmd, axis="y")
        else:
            print("\n有外部干扰，跳过单步测试（测出来也没意义）。")
            print("请先关掉 BeiDou 客户端（或让它退出全屏/释放鼠标）再跑。")
        # 归位
        print("\n[收尾] 光标 %s" % (cursor_pos(),))
    finally:
        d.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
