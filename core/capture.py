# -*- coding: utf-8 -*-
"""L1 屏幕捕获：BitBlt + DIBSection 复用。

为什么不用 ImageGrab：每帧新建 GDI 位图 + 转 PIL 再转 numpy，1366x768 实测 26ms；
复用 DC 和 DIBSection 让 BitBlt 直接写进 numpy 能看到的内存，同样尺寸 11ms。
60FPS 的预算只有 16ms，这一层省下来的时间全部留给视觉。

坐标约定（00 §2）：抓的是**客户区**，返回帧的 (0,0) 就是客户区左上角。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional, Tuple

import numpy as np

from . import window as win

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
DIB_RGB_COLORS = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class ScreenCapture:
    """绑定一个窗口（或全屏），逐帧抓 BGR。"""

    def __init__(self, hwnd: int = 0, fullscreen: bool = False,
                 crop: Optional[Tuple[int, int, int, int]] = None):
        self.hwnd = int(hwnd or 0)
        self.fullscreen = bool(fullscreen) or not self.hwnd
        self.crop = tuple(int(v) for v in crop) if crop else None
        self._hdc_src = None
        self._hdc_mem = None
        self._bmp = None
        self._old = None
        self._bits = None
        self._w = 0
        self._h = 0
        self._last: Optional[np.ndarray] = None

    # ---------------------------------------------------------------- 绑定
    def bind(self, hwnd: int) -> None:
        self.release()
        self.hwnd = int(hwnd or 0)
        self.fullscreen = not self.hwnd

    def _base_region(self) -> Optional[Tuple[int, int, int, int]]:
        if self.fullscreen:
            return (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        # 最小化时客户区是 0x0。以前这里直接把 0x0 交给 region()，被 max(1, ...)
        # 兜成 1x1，于是 grab() 返回一个 1x1 的「有效帧」，上层拿去做 ROI 就空指针
        # （实测 calibrate 直接崩在 cvtColor: !_src.empty()）。这里必须显式判掉。
        if user32.IsIconic(self.hwnd):
            return None
        r = win.client_rect(self.hwnd)
        if not r or r[2] <= 0 or r[3] <= 0:
            return None
        return r

    def region(self) -> Optional[Tuple[int, int, int, int]]:
        """实际抓取区域（屏幕坐标 left, top, w, h），已应用 crop。"""
        base = self._base_region()
        if not base:
            return None
        if base[2] <= 0 or base[3] <= 0:
            return None
        if not self.crop:
            return base
        bx, by, bw, bh = base
        cx, cy, cw, ch = self.crop
        cx = max(0, min(int(cx), bw - 1))
        cy = max(0, min(int(cy), bh - 1))
        cw = max(1, min(int(cw), bw - cx))
        ch = max(1, min(int(ch), bh - cy))
        return (bx + cx, by + cy, cw, ch)

    def set_crop(self, crop: Optional[Tuple[int, int, int, int]]) -> None:
        """换裁剪区要重建位图（尺寸变了）。"""
        self.crop = tuple(int(v) for v in crop) if crop else None
        self._free_bitmap()

    def frame_size(self) -> Tuple[int, int]:
        """(w, h)，没绑定时返回 (0, 0)。"""
        r = self.region()
        return (r[2], r[3]) if r else (0, 0)

    # ---------------------------------------------------------------- GDI
    def _acquire(self) -> bool:
        if self._hdc_src is not None:
            return True
        self._hdc_src = user32.GetDC(0 if self.fullscreen else self.hwnd)
        if not self._hdc_src:
            return False
        self._hdc_mem = gdi32.CreateCompatibleDC(self._hdc_src)
        return bool(self._hdc_mem)

    def _ensure(self, w: int, h: int) -> bool:
        if self._bits is not None and self._w == w and self._h == h:
            return True
        self._free_bitmap()
        bi = BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = w
        bi.bmiHeader.biHeight = -h          # 负数 = 自顶向下，numpy 行序就不用翻转
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0      # BI_RGB
        buf = ctypes.c_void_p()
        self._bmp = gdi32.CreateDIBSection(self._hdc_src, ctypes.byref(bi),
                                           DIB_RGB_COLORS, ctypes.byref(buf), None, 0)
        if not self._bmp:
            return False
        self._old = gdi32.SelectObject(self._hdc_mem, self._bmp)
        self._bits = buf
        self._w, self._h = w, h
        return True

    def _free_bitmap(self) -> None:
        try:
            if self._old and self._hdc_mem:
                gdi32.SelectObject(self._hdc_mem, self._old)
        except Exception:
            pass
        try:
            if self._bmp:
                gdi32.DeleteObject(self._bmp)
        except Exception:
            pass
        self._bmp = self._old = self._bits = None
        self._w = self._h = 0

    def release(self) -> None:
        self._free_bitmap()
        try:
            if self._hdc_mem:
                gdi32.DeleteDC(self._hdc_mem)
        except Exception:
            pass
        try:
            if self._hdc_src:
                user32.ReleaseDC(0 if self.fullscreen else self.hwnd, self._hdc_src)
        except Exception:
            pass
        self._hdc_mem = self._hdc_src = None

    def close(self) -> None:
        self.release()

    def __del__(self):  # pragma: no cover
        try:
            self.release()
        except Exception:
            pass

    # ---------------------------------------------------------------- 抓取
    def grab(self) -> Optional[np.ndarray]:
        """抓一帧 BGR。失败返回 None（窗口最小化 / 句柄失效 / 全屏被独占）。"""
        if not self.fullscreen and not win.is_alive(self.hwnd):
            return None
        r = self.region()
        if not r:
            return None
        left, top, w, h = r
        if w <= 0 or h <= 0:
            return None
        if not self._acquire() or not self._ensure(w, h):
            return None
        # BitBlt 的源坐标是相对**源 DC** 的：GetDC(hwnd) 给的是客户区 DC，
        # 所以绑窗口时必须传客户区相对坐标；只有全屏 DC 才用屏幕绝对坐标。
        # 传错会让整帧偏移一个客户区原点，右下再糊一条抓不到的黑边。
        if self.fullscreen:
            sx, sy = left, top
        else:
            base = self._base_region()
            if not base:
                return None
            sx, sy = left - base[0], top - base[1]
        ok = gdi32.BitBlt(self._hdc_mem, 0, 0, w, h,
                          self._hdc_src, sx, sy, SRCCOPY | CAPTUREBLT)
        if not ok:
            return None
        buf = np.ctypeslib.as_array(ctypes.cast(self._bits, ctypes.POINTER(ctypes.c_ubyte)),
                                    shape=(h * w * 4,))
        # 32bit BGRA -> BGR，第一次 copy 出来，避免上层持有 GDI 内存
        arr = buf.reshape(h, w, 4)[:, :, :3].copy()
        self._last = arr
        return arr

    @property
    def last(self) -> Optional[np.ndarray]:
        return self._last

    # ---------------------------------------------------------------- 坐标
    def to_local(self, sx: float, sy: float) -> Tuple[float, float]:
        """屏幕绝对坐标 -> 帧内坐标。"""
        r = self.region()
        if not r:
            return sx, sy
        return sx - r[0], sy - r[1]

    def to_screen(self, lx: float, ly: float) -> Tuple[int, int]:
        """帧内坐标 -> 屏幕绝对坐标（给 Pico 鼠标用）。"""
        r = self.region()
        if not r:
            return int(lx), int(ly)
        return int(round(r[0] + lx)), int(round(r[1] + ly))
