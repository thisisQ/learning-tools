# -*- coding: utf-8 -*-
"""一次性探针：实测蜗牛投掷术弹道水平极限。

流程：抓背景（记下静止的洋红色物体，如红蜗牛）→ 发一次 shift → 连抓 ~1.2s
→ 逐帧找「位置在变」的洋红色壳 → 输出最远水平距离。

不进仓库。用法：python tools/_shell_probe.py [--hwnd N] [--key shift] [--secs 1.2]
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import time

import cv2
import numpy as np
from PIL import ImageGrab

u = ctypes.windll.user32
u.SetProcessDPIAware()

KEYMAP = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12, "space": 0x20,
          "z": 0x5A, "x": 0x58, "c": 0x43, "v": 0x56}


def client_bbox(hwnd):
    cr = wt.RECT()
    u.GetClientRect(hwnd, ctypes.byref(cr))
    pt = wt.POINT(0, 0)
    u.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, pt.x + cr.right, pt.y + cr.bottom), (cr.right, cr.bottom)


def grab(bbox):
    im = ImageGrab.grab(bbox=bbox, all_screens=False)
    return np.array(im)[:, :, ::-1].copy()


def pink_blobs(img, y0, y1, x0, x1):
    """洋红色连通域（蜗牛壳 / 红蜗牛壳同色，靠静止性区分）。"""
    sub = img[int(y0):int(y1), int(x0):int(x1)]
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (125, 95, 55), (179, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if not (55 <= a <= 1200 and 8 <= w <= 36 and 8 <= h <= 36):
            continue
        if not (0.6 <= w / float(h) <= 1.8):
            continue
        out.append({"cx": float(cent[i][0]) + x0, "cy": float(cent[i][1]) + y0,
                    "area": int(a), "w": int(w), "h": int(h)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hwnd", type=int, default=1115424)
    ap.add_argument("--key", default="shift")
    ap.add_argument("--secs", type=float, default=1.2)
    ap.add_argument("--py", type=float, default=305.0, help="角色中心 y（用于限定水平带）")
    ap.add_argument("--band", type=float, default=70.0, help="水平带宽 ±px")
    ap.add_argument("--outdir", default="logs/_tmp/shell")
    a = ap.parse_args()

    bbox, size = client_bbox(a.hwnd)
    print("[窗] 客户区 %dx%d @ (%d,%d)" % (size[0], size[1], bbox[0], bbox[1]))
    fg = u.GetForegroundWindow() == a.hwnd
    print("[窗] 是否前台:", fg)
    if not fg:
        print("[停] 游戏不在前台，不发按键（避免打到你正在用的窗口）")
        return

    os.makedirs(a.outdir, exist_ok=True)
    y0, y1 = a.py - a.band, a.py + a.band

    # 1) 背景：连抓 3 帧，取「三帧都有」的洋红块位置 = 静止物体（红蜗牛）
    print("[背景] 抓 3 帧记录静止洋红块 …")
    bg_frames = [pink_blobs(grab(bbox), y0, y1, 0, size[0]) for _ in range(3)]
    static = []
    for b in bg_frames[0]:
        if all(any(abs(o["cx"] - b["cx"]) < 12 and abs(o["cy"] - b["cy"]) < 12
                   for o in f) for f in bg_frames[1:]):
            static.append(b)
    print("[背景] 静止洋红块 %d 个: %s" % (len(static),
          ["(%.0f,%.0f)" % (s["cx"], s["cy"]) for s in static]))

    def dynamic(fr):
        res = []
        for b in pink_blobs(fr, y0, y1, 0, size[0]):
            if any(abs(b["cx"] - s["cx"]) < 16 and abs(b["cy"] - s["cy"]) < 16 for s in static):
                continue
            res.append(b)
        return res

    # 2) 发一次键
    vk = KEYMAP.get(a.key.lower())
    if vk is None:
        print("[停] 不认识的键:", a.key)
        return
    print("[键] 发送 %s (vk=0x%02X)" % (a.key, vk))
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    u.keybd_event(vk, 0, 2, 0)
    t_shot = time.perf_counter()

    # 3) 连抓
    frames = []
    while time.perf_counter() - t_shot < a.secs:
        t = time.perf_counter() - t_shot
        fr = grab(bbox)
        frames.append((t, fr))
    print("[抓] %d 帧，跨度 %.2fs" % (len(frames), frames[-1][0]))

    rows = []
    best = None
    for idx, (t, fr) in enumerate(frames):
        blobs = dynamic(fr)
        if not blobs:
            continue
        # 取最靠左（面朝左投掷）的那一个
        b = min(blobs, key=lambda o: o["cx"])
        rows.append({"i": idx, "t": round(t, 3), "cx": round(b["cx"], 1),
                     "cy": round(b["cy"], 1), "area": b["area"], "n": len(blobs)})
        if best is None or b["cx"] < best["cx"]:
            best = dict(b, t=t, idx=idx)
        cv2.imwrite(os.path.join(a.outdir, "f%02d_%.2fs.png" % (idx, t)), fr)

    print("\n[帧] 每帧最左动态洋红块：")
    for r in rows:
        print("  #%02d t=%.2fs cx=%7.1f cy=%6.1f area=%3d 同帧块数=%d"
              % (r["i"], r["t"], r["cx"], r["cy"], r["area"], r["n"]))

    if best is None:
        print("\n[结果] 没抓到动态洋红块：可能没投出去（技能键不对 / MP 不足 / 角色朝向），或有东西遮挡")
        return

    print("\n[结果] 最远壳: cx=%.1f cy=%.1f @ t=%.2fs (area=%d)"
          % (best["cx"], best["cy"], best["t"], best["area"]))
    print("[结果] 角色中心 x=%.0f → 水平距离 %.1f px（画面 1366 口径，1:1）"
          % (620.0, 620.0 - best["cx"]))
    if best["cx"] > 20:
        print("[注] 壳还在画面内（cx=%.0f > 20），说明 1.2s 内没飞到边界；若该帧 cy 与角色同高则仍不是极限" % best["cx"])
    json.dump({"frames": rows, "best": best,
               "static": [{"cx": s["cx"], "cy": s["cy"]} for s in static]},
              open(os.path.join(a.outdir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
