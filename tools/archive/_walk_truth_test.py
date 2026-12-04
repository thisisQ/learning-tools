# -*- coding: utf-8 -*-
"""用真实走位验证「方向不对称」：计划走 D，实际走了多少（内存真值）。

推导结论待验证：
    往右：视觉比真实偏左约 16.8px（滞后 8.6 + 换算偏差 8.2）
          → 判定「到了」时真实只差 1~2px（滞后反而补上了容差的提前停）
    往左：视觉比真实偏右约 0.4px
          → 判定「到了」时真实已超出目标约 17px

如果实测符合，说明「往左走不到位」是机制性的，需要按方向补偿；
如果不符合，说明上面的推导漏了东西（比如松键后还有滑行）。

只读内存、只发方向键，走完一定 RELEASE。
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

ROUNDS = 2
DIST = 300.0
# 地图 104040000 的 x 范围是 -530 ~ 1787，留 40px 余量免得撞墙
X_LO, X_HI = -490.0, 1747.0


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
    print("[窗] %r %dx%d" % (W.title_of(hw), cr[2], cr[3]))

    try:
        r = M.rpc("pos", {}, timeout=5.0)
    except Exception as e:
        print("内存服务不可用：%s" % e)
        return 2
    if not r.get("ok"):
        print("读不到内存坐标：%s" % r.get("text"))
        return 2
    print("[真] 起始坐标 (%s, %s)" % (r["x"], r["y"]))

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上，不能按键")
        return 2
    print("[键] Pico 就绪 %s" % drv.port)

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()

    m = MotionController(drv, cfg, log=print)   # 2026-12-02: 打开 [走位] 日志，否则只有成败没有耗时
    try:
        if vis.wc is not None and getattr(vis.wc, "motion", None) is not None:
            m.dir_hook = vis.wc.motion.set_direction
    except Exception:
        pass

    def vis_x():
        p = vis.pos()
        return None if p is None else float(p[0])

    def mem_x():
        try:
            rr = M.rpc("pos", {}, timeout=3.0)
            return float(rr["x"]) if rr.get("ok") and rr.get("x") is not None else None
        except Exception:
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
    print("[视] 视觉坐标就绪")

    rows = []
    try:
        for k in range(ROUNDS):
            for sign in (-1, 1):
                vx0 = vis_x()
                mx0 = mem_x()
                if vx0 is None or mx0 is None:
                    print("第%d轮 %s：读不到坐标，跳过" % (k + 1, "左" if sign < 0 else "右"))
                    continue
                target = max(X_LO, min(X_HI, vx0 + sign * DIST))
                plan = target - vx0
                name = "左" if sign < 0 else "右"
                print("")
                print("第%d轮 往%s：视觉%.0f → 目标%.0f（计划 %+.0f）"
                      % (k + 1, name, vx0, target, plan))
                ok = m.walk_to_x(target, vis_x, timeout_sec=6.0)
                drv.release_all()
                time.sleep(0.45)
                mx1 = mem_x()
                if mx1 is None:
                    print("  走完读不到真值")
                    continue
                real = mx1 - mx0
                err = real - plan
                rows.append((name, plan, real, err, ok))
                print("  结果 %s | 视觉%.0f 真值%.0f | 实际位移 %+.0f  误差 %+.1f"
                      % ("到达" if ok else "超时", vis_x() or 0, mx1, real, err))
    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        try:
            vis.stop()
        except Exception:
            pass
        try:
            drv.close()
        except Exception:
            pass

    print("")
    print("=" * 52)
    print(" 计划 vs 实际（内存真值）")
    print("=" * 52)
    for name, plan, real, err, ok in rows:
        print("  往%s 计划 %+6.0f  实际 %+6.0f  误差 %+6.1f  %s"
              % (name, plan, real, err, "到达" if ok else "超时"))
    for name in ("左", "右"):
        g = [r for r in rows if r[0] == name]
        if g:
            avg = sum(x[3] for x in g) / len(g)
            print("  往%s 平均误差 %+.1f px（%d 次）" % (name, avg, len(g)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
