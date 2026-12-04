# -*- coding: utf-8 -*-
"""停顿归因探针：1000px 走位里那 0.5~0.7s 的停，到底是键掉了还是人卡了。

上一轮 `_walk_long_profile.py` 实测：纯 walk_to_x 走 1000px 停 4~5 次，
每次 0.5~0.7s，间隔约 253px，和 `_HEARTBEAT_SEC=0.6` 高度吻合。

三个假说，这一轮直接取证：
    A. KD 丢包 → 人停下 → 0.6s 后心跳补发才恢复
       证据：停顿期间 `_dir_key` 仍是 left/right（上层以为按着），但 `_held` 与
       串口发送日志里没有新的 KD，恢复时刻恰好有一次 KD。
    B. 上层主动刹车（丢人 / 中断）
       证据：停顿期间 `_dir_key` 变 None，发送日志出现 KU 或 RELEASE。
    C. 键一直在按着，人还是不动（地形/固件）
       证据：`_dir_key` 不变、`_held` 不变、发送日志空白，但内存 x 不动。

同时记录视觉 x：区分「视觉卡住」和「真坐标卡住」。
只读内存、只发方向键，走完一定 RELEASE。
"""
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from core.motion import MotionController
from tools import memread as M

RATE_HZ = 40
DIST = 600.0          # 停 2 次就够定位，不用跑满 1000
TIMEOUT = 12.0
OUT = os.path.join(ROOT, "data", "fixtures", "walk_stall_104040000.jsonl")
X_LO, X_HI = -490.0, 1747.0

V_STILL = 30.0
STILL_SEC = 0.08
SKIP_HEAD = 0.30


class Sampler(threading.Thread):
    def __init__(self, hz=RATE_HZ):
        super().__init__(daemon=True)
        self.per = 1.0 / float(hz)
        self.stop_ev = threading.Event()
        self.rows = []          # (t, memx, visx, dirk, held)
        self.get_vis = None
        self.get_dir = None
        self.get_held = None

    def run(self):
        nxt = time.perf_counter()
        while not self.stop_ev.is_set():
            t = time.perf_counter()
            mx = vx = None
            try:
                r = M.rpc("pos", {}, timeout=1.0)
                if r.get("ok") and r.get("x") is not None:
                    mx = float(r["x"])
            except Exception:
                pass
            try:
                vx = self.get_vis() if self.get_vis else None
            except Exception:
                pass
            dk = self.get_dir() if self.get_dir else None
            hd = self.get_held() if self.get_held else None
            self.rows.append((t, mx, vx, dk, hd))
            nxt += self.per
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)


def _vel(rows, win=0.10):
    out = []
    n = len(rows)
    j = 0
    for i in range(n):
        t = rows[i][0]
        while j < n and rows[j][0] < t - win * 0.5:
            j += 1
        k = i
        while k + 1 < n and rows[k + 1][0] <= t + win * 0.5:
            k += 1
        if k <= j:
            continue
        dt = rows[k][0] - rows[j][0]
        if dt <= 1e-6:
            continue
        out.append((t, (rows[k][1] - rows[j][1]) / dt))
    return out


def main():
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    C.load()
    cfg = C.get()
    kw = (cfg.get("window") or {}).get("title_keyword", "北斗")
    hw = W.find_by_keyword(kw)
    if not hw or not W.is_alive(hw):
        print("找不到游戏窗口")
        return 2
    cr = W.client_rect(hw)
    print("[窗] %r %dx%d" % (W.title_of(hw), cr[2], cr[3]))

    r = M.rpc("pos", {}, timeout=5.0)
    if not r.get("ok"):
        print("读不到内存坐标")
        return 2
    print("[真] 起始坐标 (%s, %s)" % (r["x"], r["y"]))

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上")
        return 2
    print("[键] Pico 就绪 %s" % drv.port)

    # ---- 串口发送时间线：包一层 _send，记下每一行发的什么、什么时候
    sends = []
    _orig_send = drv._send

    def _send_spy(line):
        ok = _orig_send(line)
        sends.append((time.perf_counter(), line, bool(ok)))
        return ok

    drv._send = _send_spy

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()

    m = MotionController(drv, cfg, log=print)
    try:
        if vis.wc is not None and getattr(vis.wc, "motion", None) is not None:
            m.dir_hook = vis.wc.motion.set_direction
    except Exception:
        pass

    def vis_x():
        p = vis.pos()
        return None if p is None else float(p[0])

    print("[视] 等首帧…")
    t0 = time.time()
    while time.time() - t0 < 12:
        if vis_x() is not None:
            break
        time.sleep(0.1)
    if vis_x() is None:
        print("12 秒没有视觉坐标，放弃")
        vis.stop()
        drv.close()
        return 2
    print("[视] 视觉坐标就绪")

    vx0 = vis_x()
    mx0 = M.rpc("pos", {}, timeout=3.0)
    target = max(X_LO, min(X_HI, vx0 - DIST))
    print("往左 %.0fpx：视觉%.0f → 目标%.0f" % (DIST, vx0, target))

    sp = Sampler()
    sp.get_vis = vis_x
    sp.get_dir = lambda: m._dir_key
    sp.get_held = lambda: sorted(drv._held)
    sp.start()
    time.sleep(0.25)
    t_send = time.perf_counter()
    ok = m.walk_to_x(target, vis_x, timeout_sec=TIMEOUT)
    t_end = time.perf_counter()
    time.sleep(0.35)
    sp.stop_ev.set()
    sp.join(timeout=2.0)
    try:
        drv.release_all()
        vis.stop()
        drv.close()
    except Exception:
        pass

    rows = sp.rows
    print("")
    print("结果 %s | 用时 %.2fs | 采样 %d 点 | 串口发送 %d 行"
          % ("到达" if ok else "超时", t_end - t_send, len(rows), len(sends)))

    # ---- 停顿段 + 该段内的键状态
    vs = [(t - t_send, v) for t, v in _vel(rows)]
    segs, cur = [], None
    for t, v in vs:
        if abs(v) < V_STILL and t >= SKIP_HEAD:
            cur = [t, t] if cur is None else [cur[0], t]
        else:
            if cur and cur[1] - cur[0] >= STILL_SEC:
                segs.append(tuple(cur))
            cur = None
    if cur and cur[1] - cur[0] >= STILL_SEC:
        segs.append(tuple(cur))

    def _at(rt):
        best, bd = None, 1e9
        for row in rows:
            d = abs((row[0] - t_send) - rt)
            if d < bd:
                bd, best = d, row
        return best

    print("")
    print("停顿 %d 段：" % len(segs))
    verdicts = []
    for a, b in segs:
        ra, rb = _at(a), _at(b)
        # 段内 + 段前 0.05s 到段后 0.25s 的串口发送
        win = [s for s in sends if a - 0.05 <= (s[0] - t_send) <= b + 0.30]
        keys = set()
        helds = set()
        for row in rows:
            rt = row[0] - t_send
            if a - 0.02 <= rt <= b + 0.02:
                keys.add(row[3])
                helds.add(str(row[4]))
        vx_moved = None
        if ra and rb and ra[2] is not None and rb[2] is not None:
            vx_moved = round(rb[2] - ra[2], 1)
        mx_moved = round(rb[1] - ra[1], 1) if ra and rb else None
        print("  t=%5.2f~%5.2f (%.3fs) 内存位移 %+.1f 视觉位移 %s"
              % (a, b, b - a, mx_moved or 0,
                 "n/a" if vx_moved is None else "%+.1f" % vx_moved))
        print("    段内 _dir_key=%s  _held=%s" % (sorted(x for x in keys if x), sorted(helds)))
        if win:
            for st, line, okk in win:
                print("    串口 %7.3fs  %-14s %s" % (st - t_send, line, "" if okk else "FAIL"))
        else:
            print("    串口 段内无任何发送")

        # 判决
        alive = any(k in ("left", "right") for k in keys)
        if not alive:
            v = "B 上层刹车（_dir_key 变 None）"
        elif not win:
            v = "C 键按着、串口没发、人不动（地形/固件没响应）"
        else:
            has_kd = any(l.startswith("KD") for _t, l, _o in win)
            v = "A 疑似 KD 补发（段内出现 KD）" if has_kd else "? 段内有发送但不是 KD"
        verdicts.append(v)
        print("    → %s" % v)

    # ---- 发送节奏总览：KD 之间隔多久
    kds = [(t, l) for t, l, o in sends if l.startswith("KD")]
    print("")
    print("KD 共 %d 次" % len(kds))
    prev = None
    gaps = []
    for t, l in kds:
        if prev is not None:
            gaps.append((t - prev, l))
        prev = t
    if gaps:
        print("  KD 间隔：%s" % "  ".join("%.2fs" % g for g, _l in gaps[:20]))
    print("  KU/RELEASE：%s"
          % ("  ".join("%.2fs %s" % (t - t_send, l)
                       for t, l, o in sends if l.startswith(("KU", "RELEASE")))))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "dist": DIST, "ok": ok, "dur": round(t_end - t_send, 3),
            "segments": [{"t0": a, "t1": b} for a, b in segs],
            "verdicts": verdicts,
            "sends": [[round(t - t_send, 4), l] for t, l, o in sends],
            "samples": [[round(t - t_send, 4), mx, vx, dk, hd]
                        for t, mx, vx, dk, hd in rows],
        }, ensure_ascii=False))
    print("")
    print("明细写入 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
