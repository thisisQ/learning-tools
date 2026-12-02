# -*- coding: utf-8 -*-
"""内存真值状态打印（只读，不按键、不碰窗口）。

    python tools/probe_navstate.py                 # 20Hz，打印 30 秒
    python tools/probe_navstate.py --sec 60        # 打久点
    python tools/probe_navstate.py --map 104040000 --hz 20
    python tools/probe_navstate.py --selftest      # 离线断言，不开游戏

先在游戏里把角色放到要测的位置，再跑本脚本，然后**你自己**站着 → 走两步 →
跳一下 → 抓一下绳。脚本只打印内存读到的状态，不动键盘。

要看的四件事：
  1. `dyR` —— 内存 y 与最近平台面的原始差值（不受 y_tol 限制）。
     站着时应当是个位数（±2 内最好）；如果是恒定的 -30/-55，说明内存 y 不是
     脚底，NavState 的口径要跟着改。
  2. `mode` 在 platform / ladder / none 之间切得干不干净，抓绳瞬间有没有
     先被按成 platform（y_tol=5 就是为了杜绝这个）。
  3. `f3C` —— `+0x3C` 的原始值。末尾统计会给出「f3C==1」与「mode==ladder」
     的四格表，两者一致才能把它当 climbing 标志用。
  4. `v` —— 走起来 vx 应接近 ±125，跳起来 vy 先负后正，站住 0.08s 后归零。

依赖：`tools\\mem_serv_admin.bat` 起的本地服务（127.0.0.1:9500）。
读不到时先跑 `python tools/memread.py state` 确认服务与地址都在。
"""
from __future__ import annotations

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import config, mapdata  # noqa: E402
from core.navstate import MemoryStateProvider, NavState  # noqa: E402
from core.platformgraph import PlatformGraph  # noqa: E402

MAPID = 104040000


def make_read_fn():
    """把 memread 的 state 命令包成 (x, y, climb_cand)。

    服务是旧版本（还没 state）时退回 pos + read 两条命令：多一次往返、慢几毫秒，
    不影响看状态。服务重启一次后自动走单次往返的 state。
    """
    from tools import memread as M

    def read():
        r = M.rpc("state", {}, timeout=3.0)
        if r.get("ok"):
            return float(r["x"]), float(r["y"]), r.get("flag3c")
        if "未知命令" in (r.get("text") or ""):
            p = M.rpc("pos", {}, timeout=3.0)
            pa = M.load_pos() or {}
            if not p.get("ok") or not pa.get("addr"):
                raise IOError(p.get("text") or "pos 读不到")
            f = M.rpc("read", {"addr": "0x%08X" % (pa["addr"] + 0x3C)},
                      timeout=3.0)
            return float(p["x"]), float(p["y"]), f.get("value")
        raise IOError(r.get("text") or "读不到状态")

    return read


def load_pg(mapid: int):
    md = mapdata.load(mapid)
    if md is None:
        return None
    return PlatformGraph.of(md, config.get())


def fmt(s: NavState, pg, flag3c) -> str:
    dy_raw = float("nan")
    lad = None
    if pg is not None:
        p, sy, dy = pg.nearest_platform(s.raw_x, s.raw_y)
        dy_raw = dy if p is not None else float("nan")
        lad = pg.nearest_ladder(s.raw_x, s.raw_y, 24.0)
    return ("(%6.0f,%5.0f) v(%6.0f,%6.0f) %-8s %-4s dy=%+6.1f dyR=%+6.1f "
            "lad=%-4s floor=%d climb=%d f3C=%s"
            % (s.raw_x, s.raw_y, s.vx, s.vy, s.snap_mode,
               ("P%d" % s.platform_id) if s.platform_id is not None else "-",
               s.snap_dy, dy_raw,
               ("L%d" % lad.id) if lad is not None else "-",
               1 if s.on_floor else 0, 1 if s.is_climbing else 0,
               "-" if flag3c is None else flag3c))


def run(mapid: int, hz: float, sec: float) -> int:
    pg = load_pg(mapid)
    if pg is None:
        print("地图 %d 不在库里，吸附全程 none（速度仍可看）。" % mapid)
    else:
        print("地图 %d：%d 个平台 / %d 条绳"
              % (mapid, len(pg.platforms), len(pg.ladders)))

    prov = MemoryStateProvider(pg, make_read_fn())
    period = 1.0 / max(hz, 1.0)
    t_start = time.perf_counter()
    t_end = t_start + sec
    n = miss = 0
    bad = 0
    prev_key = None
    print("每行一帧；状态有变化时行首打 *。Ctrl+C 结束。\n")
    print("  #    t     raw(x,y)        v(x,y)      mode     pid  snap_dy  raw_dy  ladder floor climb  f3C")
    try:
        while time.perf_counter() < t_end:
            t0 = time.perf_counter()
            s = prov.poll(t0)
            if s is None:
                miss += 1
                if miss in (1, 30):
                    print("  ! 读不到内存（连续 %d 次）。检查 mem_serv_admin.bat 与 pos_addr.json。" % miss)
                if miss >= 200:
                    break
                time.sleep(period)
                continue
            n += 1
            fl = prov.last_raw[2]
            key = (s.snap_mode, s.on_floor, s.is_climbing,
                   s.platform_id, s.ladder_id, fl)
            flag = "*" if key != prev_key else " "
            prev_key = key
            if fl not in (None, 0, 1):
                bad += 1
            print("%s%3d %6.2f %s"
                  % (flag, n, time.perf_counter() - t_start, fmt(s, pg, fl)))
            dt = period - (time.perf_counter() - t0)
            if dt > 0:
                time.sleep(dt)
    except KeyboardInterrupt:
        print("\n手动结束。")

    summary(n, miss, bad, prov)
    return 0 if n else 1


def summary(n: int, miss: int, bad: int, prov: MemoryStateProvider) -> None:
    print("\n" + "-" * 68)
    print("样本 %d  读失败 %d  +3C 出现 0/1 以外的值 %d 次" % (n, miss, bad))
    if prov.fails:
        print("read_fn 抛异常 %d 次（已按帧丢弃）" % prov.fails)
    if n and prov.last_raw is not None:
        print("最后一次 raw = (%.0f, %.0f)  f3C=%s" % prov.last_raw)


# ---------------------------------------------------------------- selftest

class _Check:
    def __init__(self):
        self.ok = 0
        self.bad = []

    def __call__(self, cond, title, detail=""):
        if cond:
            self.ok += 1
        else:
            self.bad.append("%s %s" % (title, detail))
        return bool(cond)

    def report(self, name):
        print("%-28s %d 条通过%s"
              % (name, self.ok, "" if not self.bad else "，%d 条失败" % len(self.bad)))
        for b in self.bad:
            print("  x " + b)
        return not self.bad


def selftest() -> int:
    c = _Check()

    # --- 假 read_fn：按脚本喂坐标，验速度差分与 on_floor 门槛
    seq = [(675, 215, 0), (675, 215, 0), (680, 215, 0), (685, 215, 0),
           (685, 215, 0), (685, 215, 0), (675, 100, 1)]
    it = iter(seq)
    prov = MemoryStateProvider(None, lambda: next(it))

    s0 = prov.poll(0.00)
    c(s0 is not None and s0.vx == 0.0, "首帧速度 0", str(s0 and s0.vx))
    s1 = prov.poll(0.04)                       # 坐标没变
    c(s1.vx == 0.0 and s1.vy == 0.0, "同坐标不产生速度")
    s2 = prov.poll(0.08)                       # +5px / 0.08s
    c(abs(s2.vx - 62.5) < 1.0, "差分 5px/0.08s = 62.5", "%.1f" % s2.vx)
    s3 = prov.poll(0.12)                       # +5px / 0.04s
    c(abs(s3.vx - 125.0) < 1.0, "差分 5px/0.04s = 125", "%.1f" % s3.vx)
    s4 = prov.poll(0.14)                       # 静止但还没到 0.08s
    c(abs(s4.vx - 125.0) < 1.0, "静默 0.02s 仍保持速度")
    s5 = prov.poll(0.30)                       # 静默 0.18s > 0.08
    c(s5.vx == 0.0 and s5.vy == 0.0, "静默 >0.08s 归零")

    # 归零后重新起步：分母不能被整段静止时间摊薄
    it2 = iter([(100, 100, 0), (100, 100, 0), (105, 100, 0)])
    prov2 = MemoryStateProvider(None, lambda: next(it2))
    prov2.poll(0.0)
    prov2.poll(0.5)                            # 静止 0.5s → 归零并把基准挪到 0.5
    s6 = prov2.poll(0.54)                      # +5px / 0.04s
    c(abs(s6.vx - 125.0) < 1.0, "归零后起步不被摊薄", "%.1f" % s6.vx)

    # 读失败不抛异常
    it3 = iter([(1, 1, 0)])
    prov3 = MemoryStateProvider(None, lambda: next(it3))
    prov3.poll(0.0)
    c(prov3.poll(0.1) is None and prov3.fails == 1, "读失败返回 None 并计数",
      "fails=%d" % prov3.fails)

    # --- 真地图几何：吸附参数在 104040000 上的实际行为
    pg = load_pg(MAPID)
    if pg is None:
        print("%-28s SKIP（地图 %d 不在库里）" % ("吸附断言", MAPID))
    else:
        def snap(x, y, flag=None):
            return pg.snap(x, y, bias=0.0, climbing=flag,
                           y_tol=5.0, ladder_tol=8.0, ladder_prefer=6.0)

        r = snap(675, 215)
        c(r.mode == "platform" and abs(r.dy) <= 1.5, "站 P1 面 → platform",
          "%s dy=%.1f" % (r.mode, r.dy))
        r = snap(675, 212)
        c(r.mode == "platform", "离地 3px 仍算站立", "%s dy=%.1f" % (r.mode, r.dy))
        r = snap(675, 205)
        c(r.mode != "platform", "离地 10px 立刻释放（y_tol=5）",
          "%s dy=%.1f" % (r.mode, r.dy))
        r = snap(675, 100)
        c(r.mode == "ladder" and r.ladder_id is not None, "绳身中段 → ladder",
          "%s lid=%s" % (r.mode, r.ladder_id))
        r = snap(675, 100, flag=True)
        c(r.mode == "ladder", "flag=1 强制吸绳", r.mode)
        r = snap(675, 400)
        c(r.mode == "none" or r.mode == "platform", "远离地面/绳不出错", r.mode)

    ok = c.report("navstate")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="内存真值状态打印")
    ap.add_argument("--map", type=int, default=MAPID)
    ap.add_argument("--hz", type=float, default=20.0)
    ap.add_argument("--sec", type=float, default=30.0)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    config.load()
    try:
        sys.exit(run(a.map, a.hz, a.sec))
    except OSError as e:
        print("连不上本地服务：%s\n请先以管理员运行 tools\\mem_serv_admin.bat" % e)
        sys.exit(2)


if __name__ == "__main__":
    main()
