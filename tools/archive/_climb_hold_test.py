# -*- coding: utf-8 -*-
"""验证「Up 松早了」：走到绳下 → 按上+跳 → Up 一直按住 5 秒不松，
看角色会不会自己翻上平台（y 到 -85 附近）。

不改任何逻辑，只按键 + 采内存。
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from core.motion import MotionController
from tools import memread as M

LADDER_X = 675.0
HOLD_SEC = 5.0


def main():
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    C.load()
    cfg = C.get()
    kw = (cfg.get("window") or {}).get("title_keyword", "北斗")
    hw = W.find_by_keyword(kw)
    if not hw or not W.is_alive(hw):
        print("找不到游戏窗口")
        return 2
    if W.foreground_hwnd() != hw:
        print("[焦点] 切前台…")
        W.bring_to_front(hw)
        time.sleep(0.6)
    if W.foreground_hwnd() != hw:
        print("[焦点] 不在前台，请手动点一下游戏")
        return 2

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上")
        return 2

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()
    m = MotionController(drv, cfg, log=print)

    def vis_x():
        p = vis.pos()
        return None if p is None else float(p[0])

    def mem_p():
        try:
            rr = M.rpc("pos", {}, timeout=3.0)
            if rr.get("ok") and rr.get("x") is not None:
                return float(rr["x"]), float(rr["y"])
        except Exception:
            pass
        return None

    print("[视] 等首帧…")
    t0 = time.time()
    while time.time() - t0 < 12:
        if vis_x() is not None:
            break
        time.sleep(0.1)
    if vis_x() is None:
        print("没有视觉坐标")
        vis.stop()
        drv.close()
        return 2

    print("[真] 起点 %s" % (mem_p(),))

    print("")
    print("[1] 走到 x=%.0f 并精确对齐（抓绳对 X 很敏感，差 13px 就抓不住）" % LADDER_X)
    m.walk_to_x(LADDER_X, vis_x, tolerance=10, timeout_sec=10.0)
    drv.release_all()
    time.sleep(0.3)
    for i in range(4):
        vx = vis_x()
        if vx is None:
            break
        if abs(vx - LADDER_X) <= 5:
            print("[1] 第%d次微调后视觉 x=%.1f 已够准" % (i, vx))
            break
        print("[1] 第%d次微调：视觉 x=%.1f 差 %+.1f" % (i, vx, LADDER_X - vx))
        m._align_ladder(LADDER_X, vis_x, None, None)
        drv.release_all()
        time.sleep(0.25)
    print("[1] 对齐后 视觉 x=%s 真值 %s" % (vis_x(), mem_p()))

    print("")
    print("[2] 按上 + 跳，然后 Up 按住 %.0f 秒不松" % HOLD_SEC)
    drv.release_all()
    time.sleep(0.05)
    drv.key_down("up")
    time.sleep(0.06)
    drv.tap("alt", 0.05)

    t0 = time.time()
    best = None
    right_fired = False
    while time.time() - t0 < HOLD_SEC:
        p = mem_p()
        if p:
            if best is None or p[1] < best:
                best = p[1]
            print("   %4.2fs  x=%7.1f  y=%7.1f" % (time.time() - t0, p[0], p[1]))
            # 一到绳顶（-30 以上）：先松 Up 再起跳（按住 Up 时跳键可能被吃掉）
            if not right_fired and p[1] <= -30:
                right_fired = True
                print("   [试] 松 Up → 按跳")
                drv.key_up("up")
                time.sleep(0.08)
                drv.tap("alt", 0.06)
                time.sleep(0.08)
                drv.key_down("up")
        time.sleep(0.25)

    drv.release_all()
    time.sleep(0.8)
    end = mem_p()
    print("")
    print("结束 %s | 全程最高 y=%s" % (end, best))
    if end and end[1] <= -60:
        print("★ 上去了（Up 没松开就站上平台）")
    elif best is not None and best <= -60:
        print("★ 爬到了 y=%.0f，但松手后又掉下来 / 没站稳" % best)
    else:
        print("没上去")

    vis.stop()
    drv.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
