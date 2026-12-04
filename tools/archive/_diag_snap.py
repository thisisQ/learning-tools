# -*- coding: utf-8 -*-
"""临时：诊断「坐标没吸附上」到底卡在哪一环（只读，不按键）。

链路：抓屏 → 人物 → 小地图 norm → 世界坐标 → canvas 校验 → snap。
逐帧打印每一环的中间量，看是哪一步给了 False/None。
"""
import sys
import time

sys.path.insert(0, ".")

from core import config as C
from core import window as W
from core.engine import VisionEngine
from tools import memread as M

C.load()
cfg = C.get()

hw = W.find_by_keyword((cfg.get("window") or {}).get("title_keyword", "北斗"))
print("窗口", hw)
v = VisionEngine(cfg, hw, mapid=104040000, driver=None, log=print)
v.need_topo = True
if not v.build():
    print("build 失败")
    raise SystemExit(1)

print("wc=%s pg=%s topo=%s" % (type(v.wc).__name__, type(v.pg).__name__, type(v.topo).__name__))
print("verify_min=%s stand_tol=%s ladder_tol=%s" % (
    getattr(v.wc, "verify_min", None), getattr(v.wc, "stand_tol", None),
    getattr(v.wc, "ladder_tol", None)))

try:
    for i in range(15):
        frame = v.cap.grab()
        if frame is None:
            print("%2d 抓屏 None" % i)
            time.sleep(0.15)
            continue
        t = time.perf_counter()
        res = v.mv.detect(frame, now=t)
        mm = v.mm.update(frame, now=t)
        wpos = v.wc.solve(mm, frame=frame, now=t) if mm is not None else None
        try:
            mem = M.rpc("pos", {}, timeout=3.0)
        except Exception:
            mem = {}
        np = getattr(mm, "norm_pos", None)
        ib = getattr(mm, "inner_box", None)
        print("%2d norm=%s box=%s | raw=(%.0f,%.0f) conf=%s score=%.3f | snap=%s pid=%s y=%.0f | 内存=(%s,%s)"
              % (i, ("(%.3f,%.3f)" % np) if np else None, ib,
                 getattr(wpos, "raw_x", 0) or 0, getattr(wpos, "raw_y", 0) or 0,
                 getattr(wpos, "confident", None), getattr(wpos, "canvas_score", 0) or 0,
                 getattr(wpos, "snap", None), getattr(wpos, "platform_id", None),
                 getattr(wpos, "y", 0) or 0,
                 mem.get("x"), mem.get("y")))
        if wpos is not None and getattr(wpos, "platform_id", None) is None:
            test = v.pg.snap(wpos.raw_x, wpos.raw_y + v.wc.bias_world, bias=v.wc.bias_world)
            print("      手动 snap(raw)=%s pid=%s dy=%.1f bias=%.1f"
                  % (test.mode, test.platform_id, test.dy, v.wc.bias_world))
        time.sleep(0.12)
finally:
    v.stop()
