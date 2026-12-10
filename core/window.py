# -*- coding: utf-8 -*-
"""L1 窗口管理：找游戏窗口、取客户区、置前。

坐标第一原则（00 §2）：主视口坐标以**客户区左上角**为 (0,0)。
用整窗 rect 会让 (0,0) 落在标题栏上，之后所有点击和 bbox 都会偏一条标题栏的高度。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional, Tuple

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# 高 DPI 不声明的话，GetClientRect 返回的是缩放后逻辑坐标，截图却是物理像素，
# 两者在 125%/150% 缩放下差 1.25~1.5 倍 —— 这是"坐标对不上"的经典来源。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


# 直接用 wintypes 的结构体，**不要自己再定义一份 RECT/POINT**。
# ctypes 的 argtypes 是挂在全局 user32 对象上的：`core/liebridge.py` 里把
# `GetClientRect.argtypes` 设成了 `POINTER(wintypes.RECT)`，本地自定义的
# `RECT` 是另一个类型，byref 过去会抛
#   ArgumentError: expected LP_RECT instance instead of pointer to RECT
# 导入顺序一变就炸（2026-12-10 实测：视觉线程 grab() 直接死在 client_rect）。
RECT = wintypes.RECT
POINT = wintypes.POINT


def find_by_keyword(keyword: str) -> Optional[int]:
    """按标题关键字找可见窗口，返回最靠前的那个 hwnd。"""
    if not keyword:
        return None
    hits = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if keyword in buf.value:
            hits.append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    return hits[0] if hits else None


def is_alive(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def client_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """客户区在屏幕上的 (left, top, w, h)。left/top 已换算成屏幕绝对坐标。"""
    r = RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(r)):
        return None
    pt = POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(pt)):
        return None
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def title_of(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def foreground_hwnd() -> int:
    """当前前台窗口。0 = 取不到。用于判断按键会不会打进游戏。"""
    try:
        return int(user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def bring_to_front(hwnd: int, force: bool = True) -> bool:
    """把窗口提到最前并拿焦点。

    只调 `SetForegroundWindow` 在真机上经常失败：Windows 的「前台锁」只允许
    **当前已经拥有前台权的进程**改前台，否则函数返回 FALSE 且什么都不做。
    HUD 是个 PySide 窗口，用户点完按钮后前台权还在 HUD 手上 —— 这时候
    直接调 SetForegroundWindow 有一半概率被静默拒绝。
    所以失败后再走 `AttachThreadInput`：临时把本线程挂到当前前台线程的输入
    队列上，抢完立刻解挂（不这么写，抢完不解挂会连带影响对方的输入处理）。
    """
    if not is_alive(hwnd):
        return False
    hwnd = int(hwnd)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if foreground_hwnd() == hwnd:
        return True
    try:
        if user32.SetForegroundWindow(hwnd) and foreground_hwnd() == hwnd:
            return True
    except Exception:
        pass
    if not force:
        return False
    return _force_foreground(hwnd)


def _force_foreground(hwnd: int) -> bool:
    """AttachThreadInput 兜底。任何一步异常都退回 False，不炸调用方。"""
    tid_cur = kernel32.GetCurrentThreadId()
    tid_fg = tid_tgt = 0
    attached = []
    try:
        fg = foreground_hwnd()
        if fg:
            tid_fg = user32.GetWindowThreadProcessId(int(fg), None)
        tid_tgt = user32.GetWindowThreadProcessId(int(hwnd), None)
        for tid in (tid_fg, tid_tgt):
            if tid and tid != tid_cur and user32.AttachThreadInput(tid_cur, tid, True):
                attached.append(tid)
        user32.BringWindowToTop(int(hwnd))
        ok = bool(user32.SetForegroundWindow(int(hwnd)))
    except Exception:
        ok = False
    finally:
        for tid in attached:
            try:
                user32.AttachThreadInput(tid_cur, tid, False)
            except Exception:
                pass
    return ok and foreground_hwnd() == int(hwnd)


def resolve(cfg: dict) -> Optional[int]:
    """优先用配置里记的 hwnd，失效了再按关键字找。"""
    w = cfg.get("window", {})
    hwnd = int(w.get("hwnd") or 0)
    if hwnd and is_alive(hwnd):
        return hwnd
    return find_by_keyword(w.get("title_keyword") or "")
