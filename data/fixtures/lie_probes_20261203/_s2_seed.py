# -*- coding: utf-8 -*-
"""白形锁种自检：用 lie_grab_r2 的 F20~F41（已知质心 374,248）当真值。

验四件事：
1. 质心是否稳定落在 (374,248) 附近；
2. 加权质心 / bbox 中心 的差距；
3. 挖绿准星前后质心差多少（用户提的第 2 点）；
4. 完整状态机：F42 白形消失后 white_finished 是否按 0.5s 置位，
   且 seed 在淡出残留帧（F43~F46）上不被拖偏。
"""
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

import cv2
import numpy as np

import core.lie as L
from core.lie import ArenaHit

FRAMES = "logs/lie_grab_r2"
HIT = ArenaHit(0, 0, 1.0, 0, 0, 750, 500)   # 这批帧已经是 arena 尺寸
TRUTH = (374.0, 248.0)


def naive_center(frame):
    """不挖绿准星的加权质心（帧内坐标），用来量化挖绿的影响。"""
    x, y, w, h = HIT.arena()
    y0, y1 = y + L.TOP_EXCLUDE, y + h - L.BOTTOM_EXCLUDE
    sub = frame[y0:y1, x:x + w]
    gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
    white = gray > L.WHITE_ON
    if white.sum() < 50:
        return None
    u8 = cv2.morphologyEx(white.astype(np.uint8), cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    num, lab, _, _ = cv2.connectedComponentsWithStats(u8, 8)
    if num <= 1:
        return None
    big = 1 + int(np.argmax(cv2.connectedComponentsWithStats(u8, 8)[2][1:, 4]))
    wgt = np.where((lab == big) & white,
                   np.maximum(gray.astype(np.float32) - L.WHITE_ON, 1.0), 0.0)
    ys, xs = np.nonzero(wgt)
    tot = float(wgt.sum())
    return (x + float((xs * wgt[ys, xs]).sum() / tot),
            y0 + float((ys * wgt[ys, xs]).sum() / tot))


class _FakeLoc:
    """把 locate 固定成 arena 命中，其余走真实现。"""
    dir = "."

    def locate(self, frame):
        return HIT

    bright_blob = staticmethod(L.ArenaLocator.bright_blob)
    bright_count = staticmethod(L.ArenaLocator.bright_count)


def part12():
    print("== 1/2. 逐帧质心（F15~F50）==")
    print(" 帧   count  ratio   size      seed(挖绿)        naive(不挖)      差值       偏真值")
    rows = []
    for f in range(15, 51):
        im = cv2.imread(os.path.join(FRAMES, "g%04d.png" % f))
        if im is None:
            continue
        b = L.ArenaLocator.bright_blob(im, HIT)
        nv = naive_center(im)
        if b:
            d = "%+.1f,%+.1f" % (nv[0] - b.center[0], nv[1] - b.center[1]) if nv else "    -    "
            err = "%+.2f,%+.2f" % (b.center[0] - TRUTH[0], b.center[1] - TRUTH[1])
            print("%4d %6d %.4f  %s  (%6.1f,%6.1f)  (%6.1f,%6.1f) %s  %s"
                  % (f, b.count, b.ratio, b.size, b.center[0], b.center[1],
                     nv[0] if nv else -1, nv[1] if nv else -1, d, err))
            if 20 <= f <= 41:
                rows.append(b.center)
        else:
            print("%4d %6d %.4f  %-9s  (   - 白形   )  %s"
                  % (f, b.count, b.ratio, "-",
                     "(%6.1f,%6.1f)" % nv if nv else "(   none   )"))

    if rows:
        a = np.array(rows)
        print("\n== F20~F41 稳定性（n=%d）==" % len(a))
        print("  x: mean %.2f  std %.3f  range [%.1f, %.1f]"
              % (a[:, 0].mean(), a[:, 0].std(), a[:, 0].min(), a[:, 0].max()))
        print("  y: mean %.2f  std %.3f  range [%.1f, %.1f]"
              % (a[:, 1].mean(), a[:, 1].std(), a[:, 1].min(), a[:, 1].max()))
        print("  相对真值 (374,248): dx=%+.2f dy=%+.2f  最大单帧抖动 %.2fpx"
              % (a[:, 0].mean() - TRUTH[0], a[:, 1].mean() - TRUTH[1],
                 np.abs(a - a.mean(0)).max()))


def part4():
    print("\n== 4. 完整状态机（F38~F62，每帧真实 sleep 0.06s ≈ 16.5fps）==")
    s = L.LieSession(locator=_FakeLoc())
    s._set(L.COUNT)          # 跳过入局，直接从倒计时开始
    prev = None
    for f in range(38, 63):
        p = os.path.join(FRAMES, "g%04d.png" % f)
        im = cv2.imread(p)
        if im is None:
            continue
        info = s.update(im)
        key = (info.phase, info.white_finished, None if info.seed is None else
               (round(info.seed[0], 1), round(info.seed[1], 1)))
        if key != prev:
            print("  F%-3d phase=%-5s white_gone=%-5s seed=%s"
                  % (f, info.phase, info.white_finished,
                     "None" if info.seed is None else "(%.1f, %.1f)" % info.seed))
            prev = key
        time.sleep(0.06)
    print("  终态: phase=%s white_gone=%s seed=%s"
          % (s.phase, s.white_finished,
             "None" if s.seed is None else "(%.1f, %.1f)" % s.seed))


if __name__ == "__main__":
    part12()
    part4()
