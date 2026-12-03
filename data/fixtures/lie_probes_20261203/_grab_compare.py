# 【归档副本】本轮一次性判决实验，不属于项目本体。要跑请先拷回 tools/ 再执行。
"""三路抓屏对比：判定"追踪段目标图形"是不是被 BitBlt 漏掉了。

同一时刻抓同一窗口的三张图：
  A  BitBlt 全屏 -> 裁窗口区        （项目现有 ScreenCapture 走的路）
  B  PrintWindow(hwnd, PW_RENDERFULLCONTENT)   （让窗口自己重绘，绕过 DWM 重定向表面）
  C  GDI+ Graphics.CopyFromScreen               （另一条 DC 路径）

只读、不控鼠不按键。用法：
    python tools/_grab_compare.py --wait 180 --every 2 --shots 10

弹窗出现才开始（20Hz 轮询 chrome）。每次存 a/b/c 三张到 logs/cmp/，
结束后自动输出两两差异的统计，差异大的会画出来。

判读方法：
  - 若 B 或 C 里有明显图形、A 里没有        -> BitBlt 漏层，换抓屏方式即可
  - 若三路都只有岩石/只有准星                -> 目标在像素上确实不可见，视觉路线要重设计
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import lie
from core.capture import ScreenCapture
from core.window import find_by_keyword, window_rect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "logs", "cmp")

u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32

PW_RENDERFULLCONTENT = 0x00000002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def grab_printwindow(hwnd, w, h, flags=PW_RENDERFULLCONTENT):
    """让窗口自己把内容画到内存 DC。flags=0 走老 WM_PRINT，2 是 PW_RENDERFULLCONTENT。"""
    hdc = u32.GetWindowDC(hwnd)
    if not hdc:
        return None
    mdc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    old = g32.SelectObject(mdc, bmp)
    ok = u32.PrintWindow(hwnd, mdc, flags)
    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h          # 负数 = 自上而下
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    got = g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    g32.SelectObject(mdc, old)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mdc)
    u32.ReleaseDC(hwnd, hdc)
    if not got:
        return None
    arr = np.frombuffer(buf.raw, np.uint8).reshape(h, w, 4)[:, :, :3].copy()
    return arr if ok else arr     # PrintWindow 可能返回 0 但仍画出内容，照样返回


def grab_copyfromscreen(x, y, w, h):
    """GDI+ CopyFromScreen。底层仍是 BitBlt 但走 .NET 的 DC 路径。"""
    try:
        import clr  # noqa: F401
    except Exception:
        pass
    # 用 System.Drawing 需要 pythonnet，这里退回纯 Win32 BitBlt 但用桌面 DC
    hdc = u32.GetDC(0)
    mdc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    old = g32.SelectObject(mdc, bmp)
    SRCCOPY = 0x00CC0020
    g32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, SRCCOPY)
    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    got = g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    g32.SelectObject(mdc, old)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mdc)
    u32.ReleaseDC(0, hdc)
    if not got:
        return None
    return np.frombuffer(buf.raw, np.uint8).reshape(h, w, 4)[:, :, :3].copy()


def stats(tag, img):
    if img is None:
        print("   %-3s None" % tag)
        return
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    bi = img.astype(np.int16)
    green = int(((bi[..., 1] - np.maximum(bi[..., 0], bi[..., 2])) > 25).sum())
    print("   %-3s %dx%d  mean %5.1f  max %3d  >200:%5d  绿像素:%5d"
          % (tag, img.shape[1], img.shape[0], g.mean(), g.max(), int((g > 200).sum()), green))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=float, default=180.0)
    ap.add_argument("--every", type=float, default=2.0, help="每隔几秒抓一组")
    ap.add_argument("--shots", type=int, default=10, help="抓几组")
    a = ap.parse_args()

    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    lie.config.load()
    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("找不到窗口「%s」" % kw)
        return 1
    wx, wy, ww, wh = window_rect(hwnd)
    print("窗口 hwnd=%d  %dx%d @(%d,%d)" % (hwnd, ww, wh, wx, wy))

    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        if old.endswith(".png"):
            os.remove(os.path.join(OUT, old))

    cap = ScreenCapture(fullscreen=True, crop=(wx, wy, ww, wh))
    loc = lie.ArenaLocator()
    if not loc.usable:
        print("模板不可用")
        cap.close()
        return 1

    print("等待弹窗（最多 %.0fs）……现在可以起局" % a.wait)
    tw = time.perf_counter()
    hit = None
    while time.perf_counter() - tw < a.wait:
        f = cap.grab()
        if f is None:
            time.sleep(0.03)
            continue
        h = loc.locate(f)
        if h is not None and h.score >= 0.78:
            hit = h
            break
        time.sleep(0.05)
    if hit is None:
        print("等不到弹窗，退出")
        cap.close()
        return 1
    print("弹窗出现 chrome=%.2f @%d,%d" % (hit.score, hit.chrome_x, hit.chrome_y))

    for k in range(a.shots):
        t = time.perf_counter()
        fa = cap.grab()
        fb = grab_printwindow(hwnd, ww, wh)
        fc = grab_copyfromscreen(wx, wy, ww, wh)
        print("第 %d 组 (+%.1fs)" % (k + 1, time.perf_counter() - t))
        stats("A", fa)
        stats("B", fb)
        stats("C", fc)
        for tag, im in (("a", fa), ("b", fb), ("c", fc)):
            if im is not None:
                cv2.imwrite(os.path.join(OUT, "s%02d_%s.png" % (k, tag)), im)
        if fb is not None and fa is not None and fb.shape == fa.shape:
            d = np.abs(fb.astype(np.int16) - fa.astype(np.int16)).max(2).astype(np.uint8)
            print("   A vs B 差异: mean %.2f  >20 像素 %d" % (d.mean(), int((d > 20).sum())))
            if k == 0:
                cv2.imwrite(os.path.join(OUT, "diff_ab.png"), d)
        time.sleep(max(0.0, a.every - (time.perf_counter() - t)))

    cap.close()
    print("\n图存在 logs/cmp/  （每组 a=BitBlt b=PrintWindow c=桌面BitBlt）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
