# -*- coding: utf-8 -*-
"""翻越动作实验：爬到绳顶后，逐个试「到顶之后按什么」才能站上平台。

05 §4.4 原文：「当到达梯子顶部 y1 附近，配合轻点方向键与跳跃键，
将角色翻越并安全落到顶端平台上表面。」

当前实现对不上两点：判据用的是台面 target_y+20（不是绳顶 y1），
动作也只 tap 了跳跃、没点方向键 —— 截图里人就挂在台面下沿没上去。

这个脚本不碰 climb_ladder 的翻越段，爬到绳顶后手动轮流试，
每次读完内存 y 再决定下一个动作。

只读内存、只发按键，结束一定 RELEASE。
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
TOP_Y = -85.0          # P6 台面
ON_TOP_Y = -78.0       # y 低于这里算站上台面
STALL_SEC = 1.2        # y 连续这么久不动 = 到绳顶


def pos():
    r = M.rpc("pos", {}, timeout=3.0)
    if r.get("ok") and r.get("x") is not None:
        return float(r["x"]), float(r["y"])
    return None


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
        W.bring_to_front(hw)
        time.sleep(0.6)
    if W.foreground_hwnd() != hw:
        print("[焦点] 不在前台")
        return 2

    p0 = pos()
    print("[真] 起点 %s" % (p0,))
    if p0 and p0[1] < 100:
        print("人还在平台上（y=%.0f），先手动下到地面再跑" % p0[1])
        return 1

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
    print("[视] 就绪 %s" % ((vis_x(), vis_y()),))

    trials = []
    try:
        # ---- 1) 对齐 + 抓绳（用真实的 _align_ladder / _grab_ladder）
        if not m._align_ladder(LADDER_X, vis_x, None, None):
            print("对齐失败")
            return 1
        drv.release_all()
        time.sleep(0.3)
        print("[1] 对齐后 %s" % (pos(),))

        y0 = pos()[1]
        if not m._grab_ladder(vis_y, y0, None):
            print("[1] 抓绳失败")
            return 1
        print("[1] 抓住绳 %s" % (pos(),))

        # ---- 2) 一直按住 up 爬到绳顶（带续命，模拟产品里的行为）
        drv.key_down("up")
        t_start = time.time()
        last_y = pos()[1]
        last_move = time.time()
        top_y = last_y
        hb = time.time()
        while time.time() - t_start < 8.0:
            time.sleep(0.05)
            if time.time() - hb > 0.45:          # 压住固件 2s 看门狗
                drv.key_down("up")
                hb = time.time()
            y = pos()[1]
            if y < top_y - 1.0:
                top_y = y
                last_move = time.time()
            elif time.time() - last_move > STALL_SEC:
                break
        print("[2] 到顶 y=%.0f（%.2fs）%s" % (top_y, time.time() - t_start, pos()))

        # ---- 3) 逐个试到顶动作。每次都从「holding up」这个状态出发
        tests = [
            ("继续按住 up 2s", [("hold", "up", 2.0)]),
            ("松 up 后 tap 跳", [("release", None, 0), ("sleep", None, 0.12),
                              ("tap", "alt", 0.06)]),
            ("up+跳", [("down", "up", 0), ("tap", "alt", 0.06)]),
            ("up+右 250ms", [("down", "up", 0), ("down", "right", 0),
                          ("sleep", None, 0.25), ("up", "right", 0), ("up", "up", 0)]),
            ("up+左 250ms", [("down", "up", 0), ("down", "left", 0),
                          ("sleep", None, 0.25), ("up", "left", 0), ("up", "up", 0)]),
            ("up+右+跳", [("down", "up", 0), ("down", "right", 0),
                       ("tap", "alt", 0.06), ("sleep", None, 0.25),
                       ("up", "right", 0), ("up", "up", 0)]),
            ("up+左+跳", [("down", "up", 0), ("down", "left", 0),
                       ("tap", "alt", 0.06), ("sleep", None, 0.25),
                       ("up", "left", 0), ("up", "up", 0)]),
        ]

        win = None
        for name, steps in tests:
            p = pos()
            if p is None:
                continue
            if p[1] > 100:
                print("[3] 已经掉回地面 y=%.0f，实验结束" % p[1])
                break
            if p[1] <= ON_TOP_Y:
                win = "按住 up 不动，角色自己上台面"
                print("[3] 已经站上平台 y=%.0f（没做任何翻越动作）" % p[1])
                break
            print("")
            print("[试] %s  (起点 y=%.0f)" % (name, p[1]))
            for kind, key, val in steps:
                try:
                    if kind == "down":
                        drv.key_down(key)
                    elif kind == "up":
                        drv.key_up(key)
                    elif kind == "tap":
                        drv.tap(key, hold=val)
                    elif kind == "hold":
                        drv.key_down(key)
                        time.sleep(val)
                    elif kind == "release":
                        drv.release_all()
                        time.sleep(val or 0.05)
                    elif kind == "sleep":
                        time.sleep(val)
                except Exception as e:
                    print("  按键异常 %s" % e)
            drv.release_all()
            time.sleep(0.9)
            p = pos()
            print("[试] → %s" % (p,))
            if p is not None and p[1] <= ON_TOP_Y:
                win = name
                print("[试] ★ 成功：%s 后 y=%.0f（台面 %.0f）" % (name, p[1], TOP_Y))
                break
            if p is not None and p[1] > 100:
                print("[试] 掉回地面了")
                break
            # 没成功：重新爬到绳顶再来
            print("[试] 没上去，重新爬回绳顶…")
            drv.key_down("up")
            t1 = time.time()
            tt = pos()[1] if pos() else 200
            lm = time.time()
            while time.time() - t1 < 6.0:
                time.sleep(0.05)
                y = pos()[1]
                if y < tt - 1.0:
                    tt = y
                    lm = time.time()
                elif time.time() - lm > STALL_SEC:
                    break
            print("[试] 回到 y=%.0f" % tt)

        trials.append(win)
        print("")
        print("=" * 52)
        print("结论：%s" % ("「%s」能翻上平台" % win if win else "这 7 种动作都没上去"))
    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        vis.stop()
        drv.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
