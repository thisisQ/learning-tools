# 【归档副本】本轮一次性判决实验，不属于项目本体。要跑请先拷回 tools/ 再执行。
"""游戏栏截图对照：每 1 秒存一张完整游戏窗口的 BitBlt 图，带时间戳。

用途：和 Windows 游戏栏（Win+Alt+PrnScrn，走 DXGI）截图对比同一时刻的画面，
判定追踪段的透明目标是不是被 BitBlt 漏掉了。

    python tools/_gw_snap.py --secs 150

只读、不控鼠不按键、不检测弹窗（你随时起局都行）。
"""
import argparse
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import lie
from core.capture import ScreenCapture
from core.window import find_by_keyword, window_rect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "logs", "gw")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=150.0)
    ap.add_argument("--every", type=float, default=1.0)
    a = ap.parse_args()

    lie.config.load()
    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("找不到窗口「%s」" % kw)
        return 1
    wx, wy, ww, wh = window_rect(hwnd)
    print("窗口 hwnd=%d %dx%d @(%d,%d)" % (hwnd, ww, wh, wx, wy))

    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        if old.endswith(".png"):
            os.remove(os.path.join(OUT, old))

    cap = ScreenCapture(fullscreen=True, crop=(wx, wy, ww, wh))
    t0 = time.perf_counter()
    n = 0
    print("开始抓 %0.0fs，每 %0.1fs 一张完整窗口图。现在起局，追踪段按 Win+Alt+PrnScrn" % (a.secs, a.every))
    while time.perf_counter() - t0 < a.secs:
        el = time.perf_counter() - t0
        f = cap.grab()
        if f is not None:
            stamp = time.strftime("%H%M%S", time.localtime())
            cv2.imwrite(os.path.join(OUT, "t%05.1f_%s.png" % (el, stamp)), f)
            n += 1
            if n % 10 == 0:
                print("   %.0f/%0.0fs  %d 张" % (el, a.secs, n))
        time.sleep(max(0.0, a.every - (time.perf_counter() - t0 - el)))
    cap.close()
    print("\n共 %d 张，存在 logs/gw/  文件名前缀 t<秒数>_<时分秒>" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
