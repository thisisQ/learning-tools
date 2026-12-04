# -*- coding: utf-8 -*-
"""视觉 x 与内存真值即时对照：人站着不动，各读 20 次看差多少。

2026-12-02 出现异常：`_align_ladder` 报「对齐停稳 x=669 差 +6」，
紧接着读内存真值是 596 —— 差 73px（4.5 格）。之前 6 次测量都在 ±16px 内。
这个脚本只回答：视觉现在到底报多少。
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from tools import memread as M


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

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()

    t0 = time.time()
    while time.time() - t0 < 12:
        if vis.pos() is not None:
            break
        time.sleep(0.1)
    if vis.pos() is None:
        print("没有视觉坐标")
        vis.stop()
        return 2

    rows = []
    for i in range(20):
        p = vis.pos()
        r = M.rpc("pos", {}, timeout=3.0)
        vx = None if p is None else float(p[0])
        vy = None if p is None else float(p[1])
        mx = float(r["x"]) if r.get("ok") and r.get("x") is not None else None
        my = float(r["y"]) if r.get("ok") and r.get("y") is not None else None
        d = None if (vx is None or mx is None) else (mx - vx)
        print("%2d 视觉(%s, %s)  真值(%s, %s)  dx=%s"
              % (i + 1,
                 "--" if vx is None else "%.0f" % vx,
                 "--" if vy is None else "%.0f" % vy,
                 "--" if mx is None else "%.0f" % mx,
                 "--" if my is None else "%.0f" % my,
                 "--" if d is None else "%+.0f" % d))
        if d is not None:
            rows.append(d)
        time.sleep(0.15)

    vis.stop()
    if rows:
        rows.sort()
        print("")
        print("dx 中位 %+.0f  范围 %+.0f ~ %+.0f（n=%d）"
              % (rows[len(rows) // 2], rows[0], rows[-1], len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
