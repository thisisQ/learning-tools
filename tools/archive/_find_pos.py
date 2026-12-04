# -*- coding: utf-8 -*-
"""临时诊断：游戏重启后重新定位角色坐标。

角色坐标是结构里相邻的两个 float32（x @ addr, y @ addr+4）。全私有堆扫一遍，
按「两个都是非整数的合理值」筛。只读，不改任何东西。

    python tools/_find_pos.py            # 列候选
    python tools/_find_pos.py --after    # 走完一步再跑，自动和上次取交集

第一次跑完会存 logs/_find_pos.json；让角色走一步后加 --after 重跑，剩下的就是。
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np
from tools import memread as M

CACHE = os.path.join(ROOT, "logs", "_find_pos.json")
X_LIM = 2500.0
Y_LO, Y_HI = -900.0, 400.0


def scan_all(h):
    hits = []
    total = 0
    for base, size, state, protect, mtype in M.regions(h):
        if state != M.MEM_COMMIT or (protect & 0xFF) not in M.READABLE:
            continue
        if mtype != M.MEM_PRIVATE:      # 只扫私有堆（角色结构在这儿）
            continue
        off = 0
        while off < size:
            want = min(1 << 20, size - off)
            for rel, buf in M.read_segments(h, base + off, want):
                usable = (len(buf) // 4) * 4
                if usable >= 8:
                    a = np.frombuffer(buf[:usable], dtype=np.float32)
                    x, y = a[:-1], a[1:]
                    ok = (np.abs(x) < X_LIM) & (y > Y_LO) & (y < Y_HI)
                    ok &= (np.abs(x - np.rint(x)) > 0.05)
                    ok &= (np.abs(y - np.rint(y)) > 0.05)
                    for i in np.nonzero(ok)[0]:
                        hits.append([base + off + rel + int(i) * 4,
                                     float(x[i]), float(y[i])])
                    total += usable
            off += want
    return hits, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--after", action="store_true", help="走了一步之后再跑，取交集")
    ap.add_argument("--show", type=int, default=40)
    args = ap.parse_args()

    procs = M.find_pid()
    if not procs:
        print("没找到游戏进程")
        return
    pid, nm = procs[0]
    h, rights = M.open_proc(pid)
    if not h:
        print("OpenProcess 失败 err=%s —— 本机服务要用管理员启动" % rights)
        return
    try:
        hits, total = scan_all(h)
        print("扫描 %.1f MB，命中 %d 个候选" % (total / 1048576.0, len(hits)))
        prev = None
        if args.after and os.path.exists(CACHE):
            prev = {int(a): (x, y) for a, x, y in json.load(open(CACHE, encoding="utf-8"))}
            kept = [h_ for h_ in hits if int(h_[0]) in prev]
            print("和上次取交集：%d 个" % len(kept))
            hits = kept
        if not args.after:
            with open(CACHE, "w", encoding="utf-8") as f:
                json.dump(hits, f)
        for a, x, y in hits[:args.show]:
            old = ""
            if prev and int(a) in prev:
                ox, oy = prev[int(a)]
                old = "  上次 (%.2f, %.2f)" % (ox, oy)
            print("  0x%08X  x=%10.3f  y=%9.3f%s" % (a, x, y, old))
        if len(hits) > args.show:
            print("  ... 还有 %d 个" % (len(hits) - args.show))
    finally:
        M.k32.CloseHandle(h)


if __name__ == "__main__":
    main()
