# -*- coding: utf-8 -*-
"""临时：重新锁定坐标地址（第二轮采样）。

用户 2026-12-02：客户端重启后 0x287F2030 失效，需重新扫。
第一轮已用真值 x=1264 y=150 扫出 23 个候选（服务里还挂着）。

流程：按右键走一小段 → 看哪个候选跟着变 → 在游戏里打 !pos 读真值 → 两者核对。
"""
import sys
import time

sys.path.insert(0, ".")

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from tools import memread as M

C.load()
cfg = C.get()

hw = W.find_by_keyword((cfg.get("window") or {}).get("title_keyword", "北斗"))
fg = W.foreground_hwnd()
print("游戏 hwnd=%s 前台=%s %s" % (hw, fg, "✓在前台" if hw and fg == hw else "✗不在前台"))
if not hw or fg != hw:
    print("游戏不在前台，按下键会打进别的窗口，放弃")
    raise SystemExit(1)


def snap():
    r = M.rpc("show", {}, timeout=30.0)
    out = {}
    for ln in (r.get("lines") or []):
        s = ln.strip()
        if "=" not in s:
            continue
        a, v = s.split("=")
        try:
            out[a.strip()] = int(float(v.strip()))
        except ValueError:
            pass
    return out


before = snap()
print("采样前：%d 个候选" % len(before))

drv = InputDriver(port=(cfg["input"] or {}).get("port", ""),
                  baudrate=int((cfg["input"] or {}).get("baudrate", 115200)),
                  log=print)
if not drv.ready:
    print("Pico 未就绪：port=%r verified=%s" % (drv.port, drv.verified))
    raise SystemExit(1)

try:
    print("\n[1] 按右 0.45s 走一小段")
    drv.key_down("right")
    time.sleep(0.45)
    drv.key_up("right")
    drv.release_all()
    time.sleep(0.6)               # 落定，让「上一帧位置」也跟上

    after = snap()
    moved = {a: (before.get(a), after.get(a)) for a in after
             if before.get(a) != after.get(a)}
    print("[2] 变了的候选 %d 个：" % len(moved))
    for a, (b, c) in sorted(moved.items()):
        print("      %s  %s → %s" % (a, b, c))

    print("\n[3] 在游戏里打 !pos")
    drv.tap("enter", 0.05)
    time.sleep(0.25)
    drv.key_down("shift")
    drv.tap("1", 0.05)
    drv.key_up("shift")
    time.sleep(0.08)
    for ch in "pos":
        drv.tap(ch, 0.05)
        time.sleep(0.06)
    drv.tap("enter", 0.05)
    time.sleep(0.8)
    drv.release_all()

    x, y, w, h = W.client_rect(hw)
    from PIL import ImageGrab
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    img.save("logs/relock_pos.png")
    print("[4] 截图已存 logs/relock_pos.png %s" % (img.size,))
finally:
    try:
        drv.release_all()
        drv.close()
    except Exception:
        pass
