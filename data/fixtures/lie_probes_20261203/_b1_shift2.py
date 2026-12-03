"""背景运动模型定性：全幅范围搜最优平移，看残差能否降到 ~1 以下。

上一版只搜 ±140px，而 spec 的 bg_ax_uv=0.30 -> 振幅 225px、峰峰 450px，
范围严重不足。这一版在 1/4 降采样上全图搜，再全分辨率精修。

判决：
* ncc 能到 0.85+ -> 背景 = 刚体平移，底图可任意平移生成（假诱饵位置也随之随机化）
* ncc 卡在 0.3~0.5 -> 非刚体（水波/非线性），底图只能从真实帧抠
"""
import glob
import os
import sys

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")


def gray(p):
    return cv2.cvtColor(cv2.imread(p, cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)


def full_search(A, B, down=4, margin=0.28):
    """1/4 降采样全图搜平移。margin = 模板相对整幅的留边比例。"""
    h, w = A.shape
    a = cv2.resize(A, (w // down, h // down), interpolation=cv2.INTER_AREA).astype(np.float32)
    b = cv2.resize(B, (w // down, h // down), interpolation=cv2.INTER_AREA).astype(np.float32)
    ph, pw = a.shape
    m = int(pw * margin)
    tpl = a[m:ph - m, m:pw - m]
    res = cv2.matchTemplate(b, tpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    dx = (loc[0] - m) * down
    dy = (loc[1] - m) * down
    return dx, dy, float(mx)


def refine(A, B, dx, dy, rad=6, m2=140):
    h, w = A.shape
    tpl = A[m2:h - m2, m2:w - m2].astype(np.float32)
    tt = tpl - tpl.mean()
    tt2 = (tt * tt).sum()
    best = (-2.0, dx, dy)
    for oy in range(-rad, rad + 1, 2):
        for ox in range(-rad, rad + 1, 2):
            x0, y0 = m2 + dx + ox, m2 + dy + oy
            if x0 < 0 or y0 < 0 or x0 + tpl.shape[1] > w or y0 + tpl.shape[0] > h:
                continue
            c = B[y0:y0 + tpl.shape[0], x0:x0 + tpl.shape[1]].astype(np.float32)
            cc = c - c.mean()
            d = np.sqrt((cc * cc).sum() * tt2)
            v = float((cc * tt).sum() / d) if d > 1e-6 else 0.0
            if v > best[0]:
                best = (v, dx + ox, dy + oy)
    return best


def main():
    A = gray(os.path.join(GRAB, "g0120.png"))
    frames = sorted(glob.glob(os.path.join(GRAB, "g0*.png")))
    print("anchor=g0120  frames=%d" % len(frames))
    print("%-6s %-14s %-8s %-14s %-8s %s" % ("frame", "coarse", "ncc_c", "refined", "ncc_r", "verdict"))
    ok = 0
    tot = 0
    for idx in (105, 110, 115, 130, 140, 150, 160, 175, 190, 205, 240, 260, 280, 300, 320, 340):
        if idx >= len(frames):
            continue
        B = gray(frames[idx])
        cx, cy, nc = full_search(A, B)
        v, rx, ry = refine(A, B, cx, cy)
        tot += 1
        if v > 0.75:
            ok += 1
        print("%-6d (%+5d,%+5d) %-8.3f (%+5d,%+5d) %-8.3f %s"
              % (idx, cx, cy, nc, rx, ry, v, "OK" if v > 0.75 else "-"))
    print("\n刚体平移成立: %d/%d  阈值 ncc>0.75" % (ok, tot))

    B = gray(os.path.join(GRAB, "g0223.png"))
    cx, cy, nc = full_search(A, B)
    v, rx, ry = refine(A, B, cx, cy)
    print("[对照] F223(同相位): (%+d,%+d) ncc=%.3f" % (rx, ry, v))


if __name__ == "__main__":
    main()
