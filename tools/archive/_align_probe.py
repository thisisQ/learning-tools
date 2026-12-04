# -*- coding: utf-8 -*-
"""对齐精度实测：视觉把 x 对到 675（L4 绳）时，内存真值落在哪。

视觉 x 是 16px 量化，`align_tol=8` 意味着「视觉差 6px」就判定到位，
但真值可能偏十几像素。抓绳失败如果真是 x 偏了，这里会直接量出来。

只读内存、只发方向键，不做任何控制回路（内存只当尺子）。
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
ROUNDS = 6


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

    def mem_x():
        r = M.rpc("pos", {}, timeout=3.0)
        return float(r["x"]) if r.get("ok") and r.get("x") is not None else None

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

    rows = []
    try:
        for i in range(ROUNDS):
            # 先走开 120px，再从远处回来，保证每次都是完整对齐过程
            away = LADDER_X + (120.0 if i % 2 == 0 else -120.0)
            m.walk_to_x(away, vis_x, timeout_sec=6.0)
            drv.release_all()
            time.sleep(0.25)
            ok = m._align_ladder(LADDER_X, vis_x, None, None)
            vx = vis_x()
            drv.release_all()
            time.sleep(0.35)          # 松键后滑行完再读真值
            mx = mem_x()
            rows.append((vx, mx, ok))
            print("第%d次 %s | 视觉 %s | 真值 %s | 差 %s"
                  % (i + 1, "到位" if ok else "失败",
                     "--" if vx is None else "%.0f" % vx,
                     "--" if mx is None else "%.0f" % mx,
                     "--" if (vx is None or mx is None) else "%+.0f" % (mx - vx)))
    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        vis.stop()
        drv.close()

    good = [r for r in rows if r[0] is not None and r[1] is not None]
    print("")
    print("=" * 54)
    if not good:
        print("没有有效数据")
        return 0
    errs = [r[1] - r[0] for r in good]
    errs_sorted = sorted(errs)
    dev = [abs(r[1] - LADDER_X) for r in good]
    print("视觉 → 真值偏差：%s" % "  ".join("%+.0f" % e for e in errs))
    print("  中位 %+.0f px，范围 %+.0f ~ %+.0f" % (errs_sorted[len(errs_sorted) // 2],
                                              errs_sorted[0], errs_sorted[-1]))
    print("真值离绳(675)的距离：%s" % "  ".join("%.0f" % d for d in dev))
    print("  中位 %.0f px，最大 %.0f px" % (sorted(dev)[len(dev) // 2], max(dev)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
