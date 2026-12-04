# -*- coding: utf-8 -*-
"""爬绳实测：验证 climb_ladder 里 `up` 的定时续命能不能压住固件 2s 看门狗。

只回答两件事：
    1. 爬行期间 `up` 的 KD 是不是每 0.45s 续一次（L4 全程 ~2.7s，必然跨过 2.0s）
    2. y 曲线有没有「爬到一半回升」——回升就是被固件松手滑下来了

同时盯着 `drv.watchdog_n`：这个数只要涨，就说明续命漏了。
只读内存、只发按键，结束一定 RELEASE。
"""
import argparse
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

LADDER_X = 675.0
TARGET_Y = -85.0       # P6 面
GROUND_Y = 150.0       # y 回到这以下算落回地面
OUT = os.path.join(ROOT, "data", "fixtures", "climb_ladder_104040000.jsonl")
RATE_HZ = 40

UP_CODE = 0x52         # 82


class Sampler(threading.Thread):
    def __init__(self, hz=RATE_HZ):
        super().__init__(daemon=True)
        self.per = 1.0 / float(hz)
        self.stop_ev = threading.Event()
        self.rows = []           # (t, memx, memy, visy, dirk)
        self.get_vis = None
        self.get_dir = None

    def run(self):
        nxt = time.perf_counter()
        while not self.stop_ev.is_set():
            t = time.perf_counter()
            mx = my = None
            try:
                r = M.rpc("pos", {}, timeout=1.0)
                if r.get("ok"):
                    mx, my = r.get("x"), r.get("y")
                    mx = None if mx is None else float(mx)
                    my = None if my is None else float(my)
            except Exception:
                pass
            vy = None
            try:
                if self.get_vis:
                    p = self.get_vis()
                    vy = None if p is None else float(p[1])
            except Exception:
                pass
            dk = self.get_dir() if self.get_dir else None
            self.rows.append((t, mx, my, vy, dk))
            nxt += self.per
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)


def mem_settle(sec=1.6, need=3, eps=2.0):
    """等内存 y 不再变（下跳 240px 会飘一会儿，立刻读会读到半空）。"""
    t_end = time.time() + sec
    last = None
    stable = 0
    while time.time() < t_end:
        r = M.rpc("pos", {}, timeout=3.0)
        if r.get("ok") and r.get("y") is not None:
            y = float(r["y"])
            if last is not None and abs(y - last) <= eps:
                stable += 1
                if stable >= need:
                    return r
            else:
                stable = 0
            last = y
        time.sleep(0.15)
    return M.rpc("pos", {}, timeout=3.0)


def back_to_ground(m, drv, vis_x, vis_y, ground_y=None):
    """从平台上走回下一层：左右几个偏移各试一次边缘下跳。

    下跳要求站在平台边缘，平台范围没标过，所以只能扫偏移试。
    """
    if ground_y is None:
        ground_y = GROUND_Y
    landed = lambda y: y is not None and y >= ground_y - 8.0

    def mem_y():
        r = M.rpc("pos", {}, timeout=3.0)
        return None if not r.get("ok") else r.get("y")

    for d in (-60, 60, -120, 120, -200, 200, -300, 300, -380, 380):
        x = vis_x()
        if x is None:
            continue
        try:
            m.walk_to_x(x + d, vis_x, timeout_sec=3.0)
        except Exception:
            pass
        drv.release_all()
        time.sleep(0.25)
        if landed(mem_y()):
            return True
        try:
            m.down_jump(get_player_y=vis_y)
        except Exception:
            pass
        time.sleep(0.7)
        y = mem_y()
        print("  [回地面] 偏移 %+d → y=%s" % (d, "--" if y is None else "%.0f" % y))
        if landed(y):
            return True
    return False


def main():
    global LADDER_X, TARGET_Y, GROUND_Y
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--descend", action="store_true", help="先下到地面再开始")
    ap.add_argument("--runway", type=float, default=160.0,
                    help="每趟先跑到绳前这么远再冲，左右交替来向（0=不跑）")
    ap.add_argument("--ladder", type=float, default=LADDER_X, help="绳的 x")
    ap.add_argument("--target", type=float, default=TARGET_Y, help="目标台面 y")
    ap.add_argument("--ground", type=float, default=GROUND_Y,
                    help="下一层地面的 y（判有没有下来）")
    ap.add_argument("--side", choices=("alt", "right", "left"), default="alt",
                    help="助跑来向：alt 左右交替 / right 固定从右 / left 固定从左")
    args = ap.parse_args()

    LADDER_X, TARGET_Y, GROUND_Y = args.ladder, args.target, args.ground

    C.load()
    cfg = C.get()
    kw = (cfg.get("window") or {}).get("title_keyword", "北斗")
    hw = W.find_by_keyword(kw)
    if not hw or not W.is_alive(hw):
        print("找不到游戏窗口")
        return 2
    if W.foreground_hwnd() != hw:
        print("[焦点] 切前台…")
        W.bring_to_front(hw)
        time.sleep(0.6)
    if W.foreground_hwnd() != hw:
        print("[焦点] 不在前台，请手动点一下游戏")
        return 2

    r = M.rpc("pos", {}, timeout=5.0)
    if not r.get("ok"):
        print("读不到内存坐标")
        return 2
    print("[真] 起始坐标 (%s, %s)" % (r["x"], r["y"]))

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上")
        return 2
    print("[键] Pico 就绪 %s | watchdog_n=%d" % (drv.port, drv.watchdog_n))

    sends = []
    _orig = drv._send

    def _spy(line):
        ok = _orig(line)
        sends.append((time.perf_counter(), line, bool(ok)))
        return ok

    drv._send = _spy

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

    def vis_pos():
        return vis.pos()

    def vis_x():
        p = vis_pos()
        return None if p is None else float(p[0])

    def vis_y():
        p = vis_pos()
        return None if p is None else float(p[1])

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
    print("[视] 视觉坐标就绪 (%.0f, %.0f)" % (vis_x(), vis_y() or 0))

    results = []
    try:
        if args.descend:
            print("")
            print("[回地面] 先下到地面…")
            if not back_to_ground(m, drv, vis_x, vis_y):
                print("[回地面] 没下来，放弃")
                return 2
        for rd in range(args.rounds):
            print("")
            print("=" * 56)
            print("第 %d 趟：爬绳（x=%.0f）→ 台面 %.0f" % (rd + 1, LADDER_X, TARGET_Y))
            print("=" * 56)
            wd0 = drv.watchdog_n
            n0 = len(sends)
            y_start = M.rpc("pos", {}, timeout=3.0).get("y")

            # 助跑：斜跳分支要「离绳 > lead+10」才启用，站着起不来。左右交替来向。
            if args.runway > 0:
                side = 1.0 if rd % 2 == 0 else -1.0
                if args.side == "right":
                    side = 1.0
                elif args.side == "left":
                    side = -1.0
                start_x = LADDER_X + side * args.runway
                print("[助跑] 先走到 x=%.0f（%s侧），再冲向 x=%.0f"
                      % (start_x, "右" if side > 0 else "左", LADDER_X))
                try:
                    m.walk_to_x(start_x, vis_x, timeout_sec=10.0)
                except Exception as e:
                    print("[助跑] 走位异常 %s" % e)
                drv.release_all()
                time.sleep(0.3)
                r0 = mem_settle()
                print("[助跑] 到位 真值(%s, %s)" % (r0.get("x"), r0.get("y")))
                if r0.get("y") is None or abs(float(r0["y"]) - GROUND_Y) > 10.0:
                    print("[助跑] 不在 %.0f 那层了（y=%s），停" % (GROUND_Y, r0.get("y")))
                    break
                n0 = len(sends)
                y_start = r0.get("y")

            sp = Sampler()
            sp.get_vis = vis_pos
            sp.get_dir = lambda: m._dir_key
            sp.start()
            time.sleep(0.2)
            t_send = time.perf_counter()
            ok = m.climb_ladder(LADDER_X, target_y=TARGET_Y,
                                get_player_x=vis_x, get_player_y=vis_y,
                                timeout_sec=12.0)
            t_end = time.perf_counter()
            time.sleep(0.5)
            sp.stop_ev.set()
            sp.join(timeout=2.0)
            drv.release_all()

            rows = sp.rows
            mine = [(t - t_send, l) for t, l, _o in sends[n0:]]
            ups = [(t, l) for t, l in mine if l.startswith("KD %d" % UP_CODE)]
            kus = [(t, l) for t, l in mine if l.startswith("KU %d" % UP_CODE)]
            y_series = [(t - t_send, y) for t, _x, y, _vy, _dk in rows if y is not None]

            print("")
            print("结果 %s | 用时 %.2fs | 采样 %d 点" % ("成功" if ok else "失败",
                                                  t_end - t_send, len(rows)))
            print("y: 起点 %s → 终点 %s（变化 %s）"
                  % (("%.0f" % y_start) if y_start is not None else "--",
                     ("%.0f" % y_series[-1][1]) if y_series else "--",
                     ("%+.0f" % (y_series[-1][1] - y_start))
                     if y_series and y_start is not None else "--"))

            print("")
            print("up 的 KD 共 %d 次，KU 共 %d 次" % (len(ups), len(kus)))
            gaps = []
            for i in range(1, len(ups)):
                gaps.append(ups[i][0] - ups[i - 1][0])
            if gaps:
                print("  续命间隔：%s" % "  ".join("%.2fs" % g for g in gaps))
                print("  最大间隔 %.2fs（看门狗 2.00s，必须远小于它）" % max(gaps))
            if ups:
                print("  首次 KD up @%.2fs，末次 @%.2fs" % (ups[0][0], ups[-1][0]))

            # y 是否单调下降（允许 2px 抖动，允许到顶后停住）
            regress = []
            peak = None
            for t, y in y_series:
                if peak is None or y < peak:
                    peak = y
                elif y > peak + 2.0:
                    regress.append((round(t, 2), round(y, 1), round(peak, 1)))
                    peak = y
            print("")
            if regress:
                print("  ✗ y 出现回升 %d 次（被松开滑下来了）：" % len(regress))
                for t, y, p in regress[:8]:
                    print("     t=%.2fs  y=%.1f（此前最低 %.1f）" % (t, y, p))
            else:
                print("  ✓ y 全程单调下降，没有中途回升")
            print("  watchdog_n: %d → %d%s"
                  % (wd0, drv.watchdog_n,
                     "" if drv.watchdog_n == wd0 else "  ✗ 固件松过手！"))

            results.append({
                "round": rd + 1, "ok": ok,
                "dur": round(t_end - t_send, 3),
                "y_start": y_start,
                "y_end": round(y_series[-1][1], 1) if y_series else None,
                "up_kd": len(ups), "up_ku": len(kus),
                "gaps": [round(g, 3) for g in gaps],
                "regress": regress[:10],
                "watchdog": drv.watchdog_n - wd0,
                "sends": [[round(t, 4), l] for t, l in mine],
                "samples": [[round(t, 4), mx, my, vy, dk] for t, mx, my, vy, dk in rows],
            })

            if rd + 1 < args.rounds:
                print("")
                print("[回地面] 找边缘…")
                if not back_to_ground(m, drv, vis_x, vis_y):
                    print("[回地面] 没下来，后面几趟跳过")
                    break

    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        try:
            vis.stop()
        except Exception:
            pass
        try:
            drv.close()
        except Exception:
            pass

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    mode = "a" if os.path.exists(OUT) else "w"
    with open(OUT, mode, encoding="utf-8") as f:
        for rr in results:
            f.write(json.dumps(rr, ensure_ascii=False) + "\n")
    print("")
    print("明细写入 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
