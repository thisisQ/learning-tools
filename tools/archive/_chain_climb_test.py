# -*- coding: utf-8 -*-
"""跨层连爬实机验证：P1 → P6 → P12 → P18（104040000）。

只回答三件事：
    1. 不同悬空高度（L4 悬空 72px / L3、L7 悬空 42px）+ 左右不同来向，
       `diag_lead=45` 是不是都能一把扫中（真值起跳距绳落在 18~32px）
    2. 斜跳失败时「退回垂直抓绳兜底」滑不滑（日志 + 用时）
    3. 高层（P12/P18）翻越落定后，翻越验收会不会因为视觉 y 死区误判失败

只读内存真值、只发按键；每段结束一定 RELEASE。
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from core.motion import MotionController
from tools import memread as M
from tools._climb_ladder_verify import Sampler, mem_settle

# 段名, 绳 x, 目标台面 y, 起点层 y
LEGS = [
    ("P1-P6", 675.0, -85.0, 215.0),
    ("P6-P12", 336.0, -325.0, -85.0),
    ("P12-P18", 708.0, -565.0, -325.0),
]
OUT = os.path.join(ROOT, "data", "fixtures", "chain_climb_104040000.jsonl")
UP_CODE = 0x52


def pos():
    r = M.rpc("pos", {}, timeout=3.0)
    if not r.get("ok"):
        return None
    return (r.get("x"), r.get("y"))


def on_layer(target_y, tol=15.0):
    p = pos()
    if p is None or p[1] is None:
        return False
    return abs(float(p[1]) - float(target_y)) <= tol


def walk_steps(m, drv, vis_x, dx_step, tries, want_y, tol=15.0):
    """朝一个方向走若干小步，每步后看真值 y 有没有落到 want_y（用于下到某一层）。"""
    for i in range(tries):
        x = vis_x()
        if x is None:
            time.sleep(0.2)
            continue
        try:
            m.walk_to_x(x + dx_step, vis_x, timeout_sec=4.0)
        except Exception as e:
            print("  [走位] 异常 %s" % e)
        drv.release_all()
        time.sleep(0.4)
        p = mem_settle()
        print("  [下地] 第%d步 → 真值(%s, %s)" % (i + 1, p.get("x"), p.get("y")))
        if p.get("y") is not None and abs(float(p["y"]) - want_y) <= tol:
            return True
    return False


def main():
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    ap = argparse.ArgumentParser()
    ap.add_argument("--runway", type=float, default=160.0)
    ap.add_argument("--side", choices=("alt", "right", "left"), default="alt",
                    help="助跑来向：alt 按段左右交替（验左右泛化）")
    ap.add_argument("--only", default="", help="只跑某几段，比如 1,3")
    ap.add_argument("--timeout", type=float, default=14.0)
    args = ap.parse_args()

    only = set()
    if args.only:
        only = {int(t) for t in args.only.split(",") if t.strip()}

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

    p0 = pos()
    if p0 is None:
        print("读不到内存坐标")
        return 2
    print("[真] 起始坐标 (%s, %s)" % p0)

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

    res_ = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res_)
    vis.build()
    vis.start()

    logs = []
    mlog = []

    def _log(s):
        logs.append(s)
        mlog.append(s)
        print("  " + s)

    m = MotionController(drv, cfg, log=_log)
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
        # 起点不在 P1 就先往左走，一路掉到最下面一层
        if not on_layer(LEGS[0][3]):
            print("")
            print("[下地] 起点不在 P1（y=%.0f），先往左走回地面" % LEGS[0][3])
            if not walk_steps(m, drv, vis_x, -120.0, 6, LEGS[0][3]):
                print("[下地] 没回到 P1，放弃")
                return 2

        for idx, (name, lx, ty, gy) in enumerate(LEGS):
            if only and (idx + 1) not in only:
                continue
            print("")
            print("=" * 58)
            print("第 %d 段 %s：绳 x=%.0f → 台面 %.0f（起点层 %.0f）"
                  % (idx + 1, name, lx, ty, gy))
            print("=" * 58)

            if not on_layer(gy):
                print("[层] 不在起点层，真值 (%s, %s)，跳过" % pos())
                results.append({"leg": idx + 1, "name": name, "ok": False,
                                "reason": "不在起点层", "pos": pos()})
                break

            side = 1.0 if idx % 2 == 0 else -1.0
            if args.side == "right":
                side = 1.0
            elif args.side == "left":
                side = -1.0
            start_x = lx + side * args.runway
            print("[助跑] 走到 x=%.0f（%s侧），再冲向 x=%.0f"
                  % (start_x, "右" if side > 0 else "左", lx))
            try:
                m.walk_to_x(start_x, vis_x, timeout_sec=12.0)
            except Exception as e:
                print("[助跑] 走位异常 %s" % e)
            drv.release_all()
            time.sleep(0.35)
            r0 = mem_settle()
            print("[助跑] 到位 真值(%s, %s)" % (r0.get("x"), r0.get("y")))
            if r0.get("y") is None or abs(float(r0["y"]) - gy) > 15.0:
                print("[助跑] 掉层了（y=%s），本段失败" % r0.get("y"))
                results.append({"leg": idx + 1, "name": name, "ok": False,
                                "reason": "助跑掉层", "pos": (r0.get("x"), r0.get("y"))})
                break

            wd0 = drv.watchdog_n
            n0 = len(sends)
            mlog.clear()
            sp = Sampler()
            sp.get_vis = vis_pos
            sp.get_dir = lambda: m._dir_key
            sp.start()
            time.sleep(0.2)
            t_send = time.perf_counter()
            ok = m.climb_ladder(lx, target_y=ty, get_player_x=vis_x,
                                get_player_y=vis_y, timeout_sec=args.timeout)
            t_end = time.perf_counter()
            time.sleep(0.4)
            sp.stop_ev.set()
            sp.join(timeout=2.0)
            drv.release_all()
            r1 = mem_settle()
            landed = (r1.get("y") is not None
                      and abs(float(r1["y"]) - ty) <= 15.0)

            rows = sp.rows
            mine = [(t - t_send, l) for t, l, _o in sends[n0:]]
            ups = [(t, l) for t, l in mine if l.startswith("KD %d" % UP_CODE)]
            gaps = [ups[i][0] - ups[i - 1][0] for i in range(1, len(ups))]

            # 真值起跳点：第一个「y 明显低于起点层」的采样
            take = None
            for t, mx, my, _vy, _dk in rows:
                if my is not None and float(my) < gy - 3.0:
                    take = (t - t_send, mx, my)
                    break
            real_lead = (abs(float(take[1]) - lx)
                         if take and take[1] is not None else None)

            # y 回升（被松手滑下来 / 抽搐）
            regress = []
            peak = None
            for t, _x, y, _vy, _dk in rows:
                if y is None:
                    continue
                if peak is None or y < peak:
                    peak = y
                elif y > peak + 2.0:
                    regress.append((round(t - t_send, 2), round(y, 1), round(peak, 1)))
                    peak = y

            fallback = any("退回垂直抓绳兜底" in s for s in mlog)
            unalign = any("未收敛" in s for s in mlog)
            no_grab = any("没抓住" in s for s in mlog)
            lead_lines = [s for s in mlog if "起跳x=" in s]
            verify = [s for s in mlog if "翻越" in s]
            notch = [s for s in mlog if "到顶" in s or "脱绳" in s or "停滞" in s]

            print("")
            print("结果 %s | 判定 %s | 用时 %.2fs | 真值终态 (%s, %s)"
                  % ("成功" if ok else "失败", "落台面" if landed else "没落台面",
                     t_end - t_send, r1.get("x"), r1.get("y")))
            print("  抓绳方式：%s%s"
                  % ("斜跳" if not fallback else "斜跳失败→垂直兜底",
                     "（含未收敛硬跳）" if unalign else ""))
            print("  真值起跳距绳：%s px（视觉 lead=%.0f）"
                  % ("--" if real_lead is None else "%.0f" % real_lead,
                     float(m.c_climb.get("diag_lead", 0))))
            if lead_lines:
                for s in lead_lines:
                    print("  " + s)
            for s in notch + verify:
                print("  " + s)
            if gaps:
                print("  up 续命 %d 次，最大间隔 %.2fs" % (len(ups), max(gaps)))
            print("  watchdog_n: %d → %d%s"
                  % (wd0, drv.watchdog_n,
                     "" if drv.watchdog_n == wd0 else "  ✗ 固件松过手"))
            if regress:
                print("  y 回升 %d 次：%s" % (len(regress), regress[:4]))

            results.append({
                "leg": idx + 1, "name": name, "ok": bool(ok), "landed": bool(landed),
                "dur": round(t_end - t_send, 3),
                "side": "right" if side > 0 else "left",
                "real_lead": None if real_lead is None else round(real_lead, 1),
                "fallback": fallback, "unalign": unalign, "no_grab": no_grab,
                "pos_end": (r1.get("x"), r1.get("y")),
                "watchdog": drv.watchdog_n - wd0,
                "up_kd": len(ups), "gaps": [round(g, 3) for g in gaps],
                "regress": regress[:10], "logs": mlog[:80],
                "sends": [[round(t, 4), l] for t, l in mine],
                "samples": [[round(t, 4), mx, my, vy, dk]
                            for t, mx, my, vy, dk in rows],
            })

            if not landed:
                print("  ✗ 没到目标层，链路中断")
                break

    finally:
        for fn in (lambda: drv.release_all(), lambda: vis.stop(), lambda: drv.close()):
            try:
                fn()
            except Exception:
                pass

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    mode = "a" if os.path.exists(OUT) else "w"
    with open(OUT, mode, encoding="utf-8") as f:
        for rr in results:
            f.write(json.dumps(rr, ensure_ascii=False) + "\n")

    print("")
    print("=" * 58)
    print("汇总：%d/%d 段成功" % (sum(1 for r in results if r.get("ok")), len(results)))
    for r in results:
        print("  第%d段 %-8s %s  用时 %-6s 起跳距绳 %-5s 兜底 %s"
              % (r["leg"], r["name"], "成功" if r.get("ok") else "失败",
                 "%.2fs" % r["dur"] if r.get("dur") else "--",
                 r.get("real_lead"), "是" if r.get("fallback") else "否"))
    print("明细写入 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
