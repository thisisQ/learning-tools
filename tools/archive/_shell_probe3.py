# -*- coding: utf-8 -*-
"""一次性探针 v3：Pico 硬件发键 + 连抓差分测投射物弹道。

软件合成键（keybd_event）进不了 DirectInput 游戏（实测方向键按住 0.3s 角色不动），
所以必须走 Pico HID。流程：切前台 → 抓背景 → Pico tap → 连抓 → 差分找新增移动物体。

用法：python tools/_shell_probe3.py --key ctrl --px 784 --py 385 [--secs 1.5]
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import sys
import time

import cv2
import numpy as np
from PIL import ImageGrab

sys.path.insert(0, ".")
from core.input_driver import InputDriver  # noqa: E402

u = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u.SetProcessDPIAware()


def client_bbox(hwnd):
    cr = wt.RECT()
    u.GetClientRect(hwnd, ctypes.byref(cr))
    pt = wt.POINT(0, 0)
    u.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, pt.x + cr.right, pt.y + cr.bottom), (cr.right, cr.bottom)


def grab(bbox):
    im = ImageGrab.grab(bbox=bbox, all_screens=False)
    return np.array(im)[:, :, ::-1].copy()


def to_front(hwnd):
    if u.GetForegroundWindow() == hwnd:
        return True
    fg = u.GetForegroundWindow()
    tf = u.GetWindowThreadProcessId(fg, None)
    tm = k32.GetCurrentThreadId()
    u.AttachThreadInput(tm, tf, True)
    u.ShowWindow(hwnd, 9)
    u.BringWindowToTop(hwnd)
    u.SetForegroundWindow(hwnd)
    u.AttachThreadInput(tm, tf, False)
    for _ in range(25):
        if u.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.04)
    return u.GetForegroundWindow() == hwnd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hwnd", type=int, default=1115424)
    ap.add_argument("--key", default="ctrl")
    ap.add_argument("--hold", type=float, default=0.08)
    ap.add_argument("--secs", type=float, default=1.5)
    ap.add_argument("--px", type=float, default=784.0)
    ap.add_argument("--py", type=float, default=385.0)
    ap.add_argument("--outdir", default="logs/_tmp/shell3")
    a = ap.parse_args()

    bbox, size = client_bbox(a.hwnd)
    print("[窗] 客户区 %dx%d" % (size[0], size[1]))
    ok = to_front(a.hwnd)
    print("[窗] 前台:", ok)
    if not ok:
        print("[停] 游戏不在前台")
        return
    time.sleep(0.3)

    drv = InputDriver()
    print("[Pico] 端口 %s 就绪 %s" % (drv.port, getattr(drv, "ready", None)))
    if not getattr(drv, "ready", False) or drv.port == "":
        print("[停] Pico 没连上")
        return

    shutil.rmtree(a.outdir, ignore_errors=True)
    os.makedirs(a.outdir, exist_ok=True)

    bgs = [grab(bbox) for _ in range(3)]
    bg = np.median(np.stack(bgs), axis=0).astype(np.uint8)
    cv2.imwrite(os.path.join(a.outdir, "bg.png"), bg)

    px, py = a.px, a.py
    # 角色本体屏蔽区（宽松一点）
    bx0, bx1 = int(px - 55), int(px + 55)
    by0, by1 = int(py - 65), int(py + 65)

    print("[键] Pico tap %s hold=%.2fs" % (a.key, a.hold))
    drv.tap(a.key, hold=a.hold)
    t0 = time.perf_counter()

    frames = []
    while time.perf_counter() - t0 < a.secs:
        t = time.perf_counter() - t0
        frames.append((t, grab(bbox)))
    print("[抓] %d 帧 %.2fs" % (len(frames), frames[-1][0]))

    rows = []
    for i, (t, fr) in enumerate(frames):
        d = cv2.absdiff(fr, bg).max(axis=2)
        m = (d > 42).astype(np.uint8) * 255
        m[max(0, by0):by1, max(0, bx0):bx1] = 0     # 屏蔽角色
        m[:62, :] = 0                                # 顶部 UI
        m[-190:, :] = 0                              # 底部 UI
        m[:205, :235] = 0                            # 左上小地图
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.dilate(m, np.ones((7, 7), np.uint8))
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        blobs = []
        for k in range(1, n):
            x, y, w, h, ar = stats[k]
            if ar < 200:
                continue
            blobs.append({"cx": round(float(cent[k][0]), 1), "cy": round(float(cent[k][1]), 1),
                          "w": int(w), "h": int(h), "area": int(ar)})
        blobs.sort(key=lambda b: b["cx"])
        rows.append({"i": i, "t": round(t, 3), "blobs": blobs})
        cv2.imwrite(os.path.join(a.outdir, "f%02d_%.3f.png" % (i, t)), fr)
        left = [b for b in blobs if b["cx"] < px - 60]
        if left:
            print("  #%02d t=%.2fs 左侧块: %s" % (i, t, " ".join(
                "(%.0f,%.0f %dx%d)" % (b["cx"], b["cy"], b["w"], b["h"]) for b in left[:4])))

    json.dump({"px": px, "py": py, "rows": rows},
              open(os.path.join(a.outdir, "rows.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    drv.release_all()
    drv.close()
    print("[完]", a.outdir)


if __name__ == "__main__":
    main()
