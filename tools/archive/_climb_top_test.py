# -*- coding: utf-8 -*-
"""梯顶翻越动作实验：爬上绳 → 卡在顶端 → 依次试不同按键组合 → 读内存判是否上平台。

只回答一个问题：爬到 y=-36 顶住之后，按什么键能站上 P6（y≈-85）。
每次动作后读内存真值，y 落到 -60 以下即算成功并立即停止。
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
TARGET_Y = -85.0          # P6 面
ON_TOP_Y = -60.0          # y 低于这里就算站上平台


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
        print("[焦点] 尝试把游戏切到前台…")
        W.bring_to_front(hw)
        time.sleep(0.6)
    if W.foreground_hwnd() != hw:
        print("[焦点] 还是不在前台，请手动点一下游戏窗口再跑")
        return 2
    print("[焦点] 游戏在前台")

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

    def vis_y():
        p = vis.pos()
        return None if p is None else float(p[1])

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

    p0 = mem_p()
    print("[真] 起点 %s" % (p0,))

    # ---- 1) 走上绳并爬到顶（预计被判脱绳，人会挂在绳顶） ----
    print("")
    print("[1] 爬到绳顶（climb_ladder）")
    try:
        m.climb_ladder(LADDER_X, TARGET_Y, get_player_x=vis_x, get_player_y=vis_y,
                       timeout_sec=6.0)
    except Exception as e:
        print("  异常 %s" % e)
    time.sleep(0.4)
    p = mem_p()
    print("[1] 结果位置 %s" % (p,))
    if p is None or p[1] > -20:
        print("[1] 人不在绳上（y>%d），本轮没法试验翻越" % -20)
        vis.stop()
        drv.close()
        return 1
    print("[1] 人挂在绳上 y=%.0f，开始试翻越" % p[1])

    # ---- 2) 依次试动作 ----
    trials = [
        ("按右 220ms", [("down", "right", 0), ("sleep", 0.22, 0), ("up", "right", 0)]),
        ("按跳", [("tap", "alt", 0.05)]),
        ("按上+右 250ms", [("down", "up", 0), ("down", "right", 0),
                          ("sleep", 0.25, 0), ("up", "right", 0), ("up", "up", 0)]),
        ("按上+跳", [("down", "up", 0), ("tap", "alt", 0.05), ("sleep", 0.1, 0),
                    ("up", "up", 0)]),
        ("按左 220ms", [("down", "left", 0), ("sleep", 0.22, 0), ("up", "left", 0)]),
        ("按上 400ms", [("down", "up", 0), ("sleep", 0.4, 0), ("up", "up", 0)]),
    ]

    win = None
    for name, steps in trials:
        print("")
        print("[试] %s" % name)
        for kind, key, val in steps:
            try:
                if kind == "down":
                    drv.key_down(key)
                elif kind == "up":
                    drv.key_up(key)
                elif kind == "tap":
                    drv.tap(key, hold=val)
                elif kind == "sleep":
                    time.sleep(val)
            except Exception as e:
                print("  按键异常 %s" % e)
        drv.release_all()
        time.sleep(0.9)
        p = mem_p()
        print("[试] → %s" % (p,))
        if p is None:
            continue
        if p[1] <= ON_TOP_Y:
            win = name
            print("[试] ★ 成功：%s 后站上了平台 y=%.0f" % (name, p[1]))
            break
        if p[1] > -20:
            print("[试] 人已经掉下绳（y=%.0f），后面试不了" % p[1])
            break

    print("")
    print("=" * 50)
    print("结论：%s" % ("「%s」能翻上去" % win if win else "这几种按键都没上去"))
    try:
        drv.release_all()
    except Exception:
        pass
    vis.stop()
    drv.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
