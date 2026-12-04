# -*- coding: utf-8 -*-
"""爬绳实机探针：走到指定绳下 → 对齐 → 按上起跳 → 读遥测。

只针对「对齐到 ±8 → 按上 → 跳 → y 落回」这条失败链。日志会打出
`抓绳遥测 起跳y 最低y 落定y 幅度`，用来区分「跳跃没生效」和「跳了没咬住」。
只读内存做真值对照，不参与决策。
"""
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from core.motion import MotionController
from tools import memread as M

# 地图 104040000：绳 4 号 P1(地面 y=215) → P6(y=-85)
LADDER_X = 675.0
TARGET_Y = -85.0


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
    cr = W.client_rect(hw)
    fg = W.foreground_hwnd()
    print("[窗] %r %dx%d  前台=%s" % (W.title_of(hw), cr[2], cr[3], "游戏" if fg == hw else "不是游戏(!!)"))
    if fg != hw:
        print("游戏不在前台，按键会打进别的窗口，先停")
        return 2

    try:
        r = M.rpc("pos", {}, timeout=5.0)
    except Exception as e:
        print("内存服务不可用：%s" % e)
        return 2
    if not r.get("ok"):
        print("读不到内存坐标：%s" % r.get("text"))
        return 2
    print("[真] 起始 (%s, %s)" % (r["x"], r["y"]))

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上，不能按键")
        return 2
    print("[键] Pico 就绪 %s" % drv.port)

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()

    m = MotionController(drv, cfg, log=print)
    try:
        if vis.wc is not None and getattr(vis.wc, "motion", None) is not None:
            m.dir_hook = vis.wc.motion.set_direction
    except Exception:
        pass

    def vis_p():
        return vis.pos()

    def vis_x():
        p = vis_p()
        return None if p is None else float(p[0])

    def vis_y():
        p = vis_p()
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
        print("12 秒没有视觉坐标，放弃")
        vis.stop()
        drv.close()
        return 2
    print("[视] 就绪 视觉=(%.0f, %.0f)" % (vis_x(), vis_y() or 0))

    ok = False
    try:
        print("")
        print("[跑] 先走到 x=%.0f 看脚下到底有没有绳" % LADDER_X)
        m.walk_to_x(LADDER_X, vis_x, tolerance=8, timeout_sec=6.0)
        drv.release_all()
        time.sleep(0.35)
        from PIL import ImageGrab
        cx, cy, cw, ch = W.client_rect(hw)
        try:
            ImageGrab.grab(bbox=(cx, cy, cx + cw, cy + ch)).save("logs/climb_at675.png")
            print("[图] logs/climb_at675.png")
        except Exception as e:
            print("[图] 截图失败 %s" % e)
        mp = mem_p()
        print("[真] 对齐后 (%s, %s) 视觉 x=%s" % (mp[0] if mp else "--", mp[1] if mp else "--", vis_x()))
        print("")
        print("[跑] climb_ladder x=%.0f target_y=%.0f" % (LADDER_X, TARGET_Y))

        # 旁路采样：每 0.15s 读一次内存真值，只为看清轨迹（爬绳时 x 应锁死、
        # y 应单调变小；被撞开会是 x 突变）。不参与任何决策。
        trace = []
        stop_flag = {"v": False}

        def sampler():
            while not stop_flag["v"]:
                p = mem_p()
                if p:
                    trace.append((time.time(), p[0], p[1]))
                time.sleep(0.15)

        th = threading.Thread(target=sampler, daemon=True)
        th.start()
        try:
            ok = m.climb_ladder(LADDER_X, TARGET_Y,
                                get_player_x=vis_x, get_player_y=vis_y,
                                timeout_sec=6.0)
        finally:
            stop_flag["v"] = True
            time.sleep(0.2)
        if trace:
            t0s = trace[0][0]
            print("[迹] 内存轨迹（%d 采样）" % len(trace))
            for t, px, py in trace:
                print("   %5.2fs  x=%7.1f  y=%7.1f" % (t - t0s, px, py))
    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        time.sleep(0.3)
        mp = mem_p()
        try:
            vis.stop()
        except Exception:
            pass
        try:
            drv.close()
        except Exception:
            pass

    print("")
    print("结果 %s | 视觉=(%s, %s) 真值=%s"
          % ("爬上去了" if ok else "失败",
             "--" if vis_x() is None else "%.0f" % vis_x(),
             "--" if vis_y() is None else "%.0f" % vis_y(),
             mp))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
