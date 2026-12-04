# -*- coding: utf-8 -*-
"""临时：按刷新频率从 23 个副本里挑出「每帧刷新」的那一个。

用户 2026-12-02：客户端重启，坐标地址要重新锁。
第一轮 x=1264/1325 已把候选收到 23 个，其中 4 个结构都是 [x][y][x][y]，
光看结构分不开 —— 用「持续走动时谁每帧都在变」来定。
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
for _ in range(10):
    if hw and W.foreground_hwnd() == hw:
        break
    time.sleep(0.3)
if not hw or W.foreground_hwnd() != hw:
    print("游戏不在前台，放弃")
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


drv = InputDriver(port=(cfg["input"] or {}).get("port", ""),
                  baudrate=int((cfg["input"] or {}).get("baudrate", 115200)),
                  log=print)
if not drv.ready:
    print("Pico 未就绪")
    raise SystemExit(1)

seq = []
try:
    print("[1] 按住右键 2.6s 同时采样")
    drv.key_down("right")
    t0 = time.time()
    while time.time() - t0 < 2.6:
        seq.append(snap())
    drv.key_up("right")
    drv.release_all()
finally:
    try:
        drv.release_all()
        drv.close()
    except Exception:
        pass

addrs = sorted(set().union(*[set(s) for s in seq]))
rows = []
for a in addrs:
    vals = [s.get(a) for s in seq]
    chg = sum(1 for i in range(1, len(vals)) if vals[i] != vals[i - 1])
    uniq = len(set(vals))
    rows.append((chg, uniq, a, vals[0], vals[-1]))

rows.sort(reverse=True)
print("\n采样 %d 次，按「变化次数」排序：" % len(seq))
print("  变化  不同值  地址         首值   末值")
for chg, uniq, a, v0, v1 in rows:
    print("  %4d  %5d  %s  %-6s %-6s" % (chg, uniq, a, v0, v1))

print("\n刷新最勤的前 4 个：%s" % ", ".join(a for _, _, a, _, _ in rows[:4]))
