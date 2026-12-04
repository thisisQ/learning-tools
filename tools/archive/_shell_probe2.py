# -*- coding: utf-8 -*-
"""一次性探针 v2：切前台 → 按 shift → 连抓 → 差分找角色左侧新增移动物体。

不依赖颜色（v1 按洋红筛，结果壳没出来/或颜色不是洋红）。
用「帧 i 与开机背景帧的差分」定位角色之外的新增区域，输出逐帧质心轨迹。

用法：python tools/_shell_probe2.py [--hwnd N] [--key shift] [--secs 1.2]
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import glob
import json
import os
import shutil
import time

import cv2
import numpy as np
from PIL import ImageGrab

u = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u.SetProcessDPIAware()

KEYMAP = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12, "space": 0x20}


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
    """尽力把窗口切到前台（Windows 允许附加线程输入后 SetForegroundWindow）。"""
    if u.GetForegroundWindow() == hwnd:
        return True
    fg = u.GetForegroundWindow()
    tid_fg = u.GetWindowThreadProcessId(fg, None)
    tid_me = k32.GetCurrentThreadId()
    u.AttachThreadInput(tid_me, tid_fg, True)
    u.ShowWindow(hwnd, 9)          # SW_RESTORE
    u.BringWindowToTop(hwnd)
    u.SetForegroundWindow(hwnd)
    u.AttachThreadInput(tid_me, tid_fg, False)
    for _ in range(20):
        if u.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.05)
    return u.GetForegroundWindow() == hwnd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hwnd", type=int, default=1115424)
    ap.add_argument("--key", default="shift")
    ap.add_argument("--secs", type=float, default=1.2)
    ap.add_argument("--px", type=float, default=620.0)
    ap.add_argument("--py", type=float, default=300.0)
    ap.add_argument("--outdir", default="logs/_tmp/shell2")
    a = ap.parse_args()

    bbox, size = client_bbox(a.hwnd)
    print("[窗] 客户区 %dx%d @ (%d,%d)" % (size[0], size[1], bbox[0], bbox[1]))
    ok = to_front(a.hwnd)
    print("[窗] 切前台:", ok, "| 当前前台==目标:", u.GetForegroundWindow() == a.hwnd)
    if not ok:
        print("[停] 切不到前台，不按键")
        return
    time.sleep(0.35)

    shutil.rmtree(a.outdir, ignore_errors=True)
    os.makedirs(a.outdir, exist_ok=True)

    # 背景帧（连抓 3 帧取中位，压掉呼吸/云动画）
    bgs = [grab(bbox) for _ in range(3)]
    bg = np.median(np.stack(bgs), axis=0).astype(np.uint8)
    cv2.imwrite(os.path.join(a.outdir, "bg.png"), bg)

    # 角色区域（做差分时屏蔽掉，角色自己会动）
    px, py = a.px, a.py
    body = (int(px - 45), int(py - 55), int(px + 45), int(py + 55))

    vk = KEYMAP.get(a.key.lower(), 0x10)
    print("[键] 发送 %s (vk=0x%02X)" % (a.key, vk))
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    u.keybd_event(vk, 0, 2, 0)
    t0 = time.perf_counter()

    frames = []
    while time.perf_counter() - t0 < a.secs:
        t = time.perf_counter() - t0
        frames.append((t, grab(bbox)))
    print("[抓] %d 帧 跨度 %.2fs" % (len(frames), frames[-1][0]))

    rows = []
    for i, (t, fr) in enumerate(frames):
        d = cv2.absdiff(fr, bg).max(axis=2)
        m = (d > 40).astype(np.uint8) * 255
        # 屏蔽角色本体
        m[max(0, body[1]):body[3], max(0, body[0]):body[2]] = 0
        # 屏蔽 UI：顶部 60px、底部 200px、左上小地图
        m[:62, :] = 0
        m[-205:, :] = 0
        m[:200, :230] = 0
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.dilate(m, np.ones((5, 5), np.uint8))
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        blobs = []
        for k in range(1, n):
            x, y, w, h, ar = stats[k]
            if ar < 120:
                continue
            blobs.append({"cx": round(float(cent[k][0]), 1), "cy": round(float(cent[k][1]), 1),
                          "w": int(w), "h": int(h), "area": int(ar)})
        blobs.sort(key=lambda b: b["cx"])
        rows.append({"i": i, "t": round(t, 3), "blobs": blobs})
        cv2.imwrite(os.path.join(a.outdir, "f%02d_%.3f.png" % (i, t)), fr)
        cv2.imwrite(os.path.join(a.outdir, "d%02d_%.3f.png" % (i, t)), m)
        if blobs:
            print("  #%02d t=%.2fs 块%d: %s" % (i, t, len(blobs),
                  " ".join("(%.0f,%.0f %dx%d)" % (b["cx"], b["cy"], b["w"], b["h"])
                           for b in blobs[:5])))

    json.dump(rows, open(os.path.join(a.outdir, "rows.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("[完] 帧存到", a.outdir)


if __name__ == "__main__":
    main()
