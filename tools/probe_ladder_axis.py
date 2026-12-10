# -*- coding: utf-8 -*-
"""梯子抓取轴标定：在梯前几个横向落点各做一次「原地垂直起跳」，看哪个能抓住。

    python tools/probe_ladder_axis.py 101030108 2 --send
    python tools/probe_ladder_axis.py 101030108 2 --send --dxs 0,-12,-24,12

背景（2026-12-10，遗迹之墓4 梯 #2 x=-264，悬空 26px）：
    同一根梯子，从右横扫 6/6 抓中，原地垂直起跳 0/8，从左横扫 0/1。
    几何左右对称，唯一能解释的是**有效抓取轴不在 WZ 的 x 上**（宽梯子的贴图
    x 可能落在右立柱）。这个探针不带任何假设，逐点试出来：
        dx=0 中  → 轴就在 WZ x 上（不用补）
        dx=-12 中 → 轴心在 x 左边 12px，写进 action_edges.climb.ladder_dx

    只对「梯/绳下端悬空、必须跳起来抓」的那种有效。**先站到该梯前的平台上**，
    并确认游戏窗口在前台（探针要真按键，所以必须显式 --send）。
"""
from __future__ import annotations

import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import config, mapdata                      # noqa: E402
from core.capture import ScreenCapture                # noqa: E402
from core.minimap import MinimapTracker               # noqa: E402
from core.motion import MotionController              # noqa: E402
from core.platformgraph import PlatformGraph          # noqa: E402
from core.topology import TopologyGraph               # noqa: E402
from core.window import find_by_keyword               # noqa: E402
from core.worldcoord import WorldCoord                # noqa: E402

MAPID = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 101030108
LAD_ID = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 2
SEND = "--send" in sys.argv
DXS = [0.0, -12.0, -24.0, 12.0]
for i, a in enumerate(sys.argv):
    if a == "--dxs" and i + 1 < len(sys.argv):
        DXS = [float(t) for t in sys.argv[i + 1].split(",") if t.strip()]


class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad = []

    def __call__(self, cond, title, detail="") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s %s" % (title, detail))
        return bool(cond)


class _FakeDriver:
    def __init__(self) -> None:
        self.calls = []

    def key_down(self, key):
        self.calls.append(("down", key))

    def key_up(self, key):
        self.calls.append(("up", key))

    def tap(self, key, hold=0.05):
        self.calls.append(("tap", key))

    def release_all(self):
        self.calls.append(("release_all", None))

    def close(self):
        pass


class _FakeMotion(MotionController):
    """把会动起来的换成桩：只验「按键顺序」和「起跳距」，不碰硬件。"""

    def __init__(self, cfg, x0, log=None):
        super().__init__(_FakeDriver(), cfg, log=log or (lambda m: None))
        self.calls = []
        self.x = float(x0)
        self.walk_target = None

    # ---- 走位：直接把人挪到目标（不模拟滑行）
    def walk_to_x(self, target_x, get_x, **kw):
        self.walk_target = float(target_x)
        self.calls.append(("walk", float(target_x), bool(kw.get("preserve_direction_on_arrival"))))
        self.x = float(target_x)
        return True

    def _safe_y(self, get_y):
        return 100.0

    def _await_grab(self, get_y, y0, stop_event):
        self.calls.append(("await", None, None))
        return False

    def _down(self, key):
        self.calls.append(("down", key, None))
        super()._down(key)

    def _up(self, key):
        self.calls.append(("up", key, None))
        super()._up(key)

    def _tap_key(self, key, hold):
        self.calls.append(("tap", key, None))

    def _set_dir(self, key, intent=None):
        if self._dir_key != key:
            self.calls.append(("dir", key, intent))
        super()._set_dir(key, intent)


def selftest() -> int:
    """离线回归：起跳距换算 + 退起跳线后方向必须朝梯子 + 建边带 dx/hang。"""
    cfg = config.load()
    c = Check()
    print("[1] 起跳距 lead = clamp(hang*0.44 + 12, 18, 60)")
    m = _FakeMotion(cfg, -264.0)
    c(abs(m._lead_of(None) - float(m.c_climb.get("diag_lead", 45.0))) < 1e-6,
      "没有 hang 时退回 diag_lead")
    c(abs(m._lead_of(76.0) - 45.44) < 0.05, "悬空 76 → 45（= 老常量）", m._lead_of(76.0))
    c(abs(m._lead_of(5.0) - 18.0) < 1e-6, "悬空 5 → 18（下限夹住）", m._lead_of(5.0))
    c(abs(m._lead_of(400.0) - 60.0) < 1e-6, "悬空 400 → 60（上限夹住）", m._lead_of(400.0))

    print("[2] 人已经站在梯口（16:30 死循环现场）：必须退回起跳线、方向朝梯子")
    m = _FakeMotion(cfg, -259.0)          # 对齐停稳在 -259，梯在 -264
    m.calls.clear()
    m._diag_grab(-264.0, -259.0, lambda: m.x, lambda: 100.0, None, None, lead=45.0)
    kinds = [(a, b) for a, b, _ in m.calls]
    c(m.walk_target is not None and abs(m.walk_target - (-219.0)) < 1e-6,
      "往后退到起跳线 -219（= 梯 x + lead）", m.walk_target)
    dirs = [i for i, k in enumerate(m.calls) if k[0] == "dir"]
    ups = [i for i, k in enumerate(m.calls) if k[0] == "down" and k[1] == "up"]
    c(bool(dirs) and bool(ups) and dirs[0] < ups[0],
      "方向键在按 up 之前就切好", kinds[:6])
    c(any(k[0] == "dir" and k[1] == "left" for k in m.calls),
      "方向朝梯子（梯在左边 → 按 left）", [k for k in kinds if k[0] == "dir"])
    c(("await", None) in kinds, "跳过之后仍然去等落定")

    print("[3] 人在起跳线上：不改方向语义（本来就是朝梯子跑）")
    m = _FakeMotion(cfg, -219.0)
    m.calls.clear()
    m._diag_grab(-264.0, -219.0, lambda: m.x, lambda: 100.0, None, None, lead=45.0)
    d = [k for k in m.calls if k[0] == "dir" and k[1] == "left"]
    c(bool(d), "仍然按 left 冲过梯身", [k for k in m.calls if k[0] == "dir"])

    print("[4] 建边：ladder_dx 只改轴，不改几何；hang 按「台面 − 梯底」算")
    md = mapdata.load(101030108)
    if md is None:
        c(False, "地图 101030108 能加载")
    else:
        pg = PlatformGraph(md, cfg)
        tp = TopologyGraph.of(pg, cfg)
        cl = [e for e in tp.edges if e.action == "CLIMB_UP" and e.ladder_id == 2]
        c(len(cl) == 1, "梯 #2 → P1→P4 一条 CLIMB_UP", len(cl))
        if cl:
            e = cl[0]
            c(abs(e.trigger_x - (-264.0)) < 1e-6, "没配 dx 时轴 = WZ x（-264）", e.trigger_x)
            c(abs(e.ladder_hang - 76.0) < 0.5, "悬空 76（台面 225 − 梯底 149）", e.ladder_hang)
        cfg2 = config.load()
        cfg2.setdefault("action_edges", {}).setdefault("climb", {})
        cfg2["action_edges"]["climb"]["ladder_dx"] = {"101030108:2": -12}
        tp2 = TopologyGraph(pg, cfg2)      # 绕开 of() 的按图缓存，用新配置重建
        cl2 = [e for e in tp2.edges if e.action == "CLIMB_UP" and e.ladder_id == 2]
        c(bool(cl2) and abs(cl2[0].trigger_x - (-276.0)) < 1e-6,
          "配 dx=-12 后轴 = -276", cl2[0].trigger_x if cl2 else None)
        c("101030108:2" in tp2.ladder_dx_used, "用到的偏移有记账（便于核对写错没）")
        o1 = [e for e in tp.edges if e.action == "CLIMB_UP" and e.ladder_id == 5]
        c(bool(o1) and abs(o1[0].trigger_x - 113.0) < 1e-6,
          "别的梯子不受影响（#5 还是 113）", o1[0].trigger_x if o1 else None)

    print("\n通过 %d 条，失败 %d 条" % (c.ok, len(c.bad)))
    return 0 if not c.bad else 1


class Sampler:
    """后台按 ~35Hz 刷新世界坐标，get_x/get_y 只读最新值。"""

    def __init__(self, cfg, md, hwnd):
        self.cap = ScreenCapture(hwnd)
        self.tr = MinimapTracker(cfg)
        self.wc = WorldCoord(md, cfg)
        self.x = None
        self.y = None
        self.ok = 0
        self.frames = 0
        self._stop = False
        self._th = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._th.start()

    def _loop(self):
        t0 = time.perf_counter()
        while not self._stop:
            fr = self.cap.grab()
            if fr is None:
                time.sleep(0.01)
                continue
            now = time.perf_counter() - t0
            r = self.tr.update(fr, now)
            self.frames += 1
            if not getattr(r, "is_detected", False):
                time.sleep(0.01)
                continue
            w = self.wc.solve(r, frame=fr, now=now)
            if w is not None:
                self.x, self.y = float(w.x), float(w.y)
                self.ok += 1
            time.sleep(0.005)

    def close(self):
        self._stop = True
        try:
            self.cap.close()
        except Exception:
            pass


def main() -> int:
    cfg = config.load()
    md = mapdata.load(MAPID)
    if md is None:
        print("地图 %d 加载失败" % MAPID)
        return 1
    pg = PlatformGraph(md, cfg)
    topo = TopologyGraph.of(pg, cfg)
    lads = list(pg.ladders or [])
    if not (1 <= LAD_ID <= len(lads)):
        print("梯子编号 %d 不存在（本图 %d 根）" % (LAD_ID, len(lads)))
        return 1
    lad = lads[LAD_ID - 1]
    key = "%d:%d" % (MAPID, int(lad.id))
    dx_now = float(topo.ladder_dx.get(key, 0.0) or 0.0)
    edges = [e for e in topo.edges if e.ladder_id == lad.id]
    hang = edges[0].ladder_hang if edges else 0.0
    axis = float(lad.x) + dx_now

    print("地图 %d %s" % (MAPID, md.name))
    print("梯 #%d  x=%d y1=%d y2=%d  %s"
          % (lad.id, int(lad.x), int(lad.y1), int(lad.y2),
             "梯子" if lad.is_ladder else "绳索"))
    print("悬空 hang=%.0f（梯底到源台面）  配置里的 ladder_dx[%s]=%.0f → 当前轴 x=%.0f"
          % (hang, key, dx_now, axis))
    print("建出来的边：%s" % ([str(e) for e in edges] or "无（没连上上下平台）"))
    if not edges:
        print("没有 CLIMB 边，先确认这台梯子确实连着上下两个平台。")
        return 1

    # 源平台的水平范围：走位不能冲出平台
    bounds = None
    for e in edges:
        if e.action == "CLIMB_UP":
            p = topo._by_id.get(e.from_id)
            if p is not None:
                bounds = (float(p.x_min), float(p.x_max))
            break

    title = (cfg.get("window") or {}).get("title_keyword", "冒险岛怀旧服")
    hwnd = find_by_keyword(title)
    if not hwnd:
        print("没找到游戏窗口：%s" % title)
        return 1

    smp = Sampler(cfg, md, hwnd)
    smp.start()
    t_wait = time.time()
    while smp.ok < 5 and time.time() - t_wait < 5.0:
        time.sleep(0.1)
    if smp.ok < 5:
        print("世界坐标读不到（小地图没识别出来？）。先确认人站在平台上、小地图可见。")
        smp.close()
        return 1
    print("世界坐标就绪：x=%.0f y=%.0f（共 %d 帧有效）" % (smp.x, smp.y, smp.ok))

    getx = lambda: smp.x          # noqa: E731
    gety = lambda: smp.y          # noqa: E731

    driver = None
    if SEND:
        from core.input_driver import InputDriver
        port = (cfg.get("input") or {}).get("port", "")
        driver = InputDriver(port=port,
                             baudrate=(cfg.get("input") or {}).get("baudrate", 115200),
                             timeout=(cfg.get("input") or {}).get("timeout", 0.5),
                             log=lambda m: print("  [pico] %s" % m))
        if not getattr(driver, "ready", False):
            print("Pico 没就绪，探针无法按键。")
            smp.close()
            return 1
        print("Pico 就绪：%s" % getattr(driver, "port", "?"))
    else:
        print("（只读模式：不发按键。要真标定请加 --send）")
        smp.close()
        return 0

    m = MotionController(driver, cfg, log=lambda s: print("  " + s))
    m.dir_hook = smp.wc.motion.set_direction

    print("\n=== %d 个落点，每个：走位对齐 → 按上 → 原地跳 → 看有没有被拉住 ===" % len(DXS))
    print("（世界 x 是 12px 一格的量化值，所以「实到」只会跳格，看结果不看数值）\n")
    hits = []
    for dx in DXS:
        target = axis + dx
        print("--- dx=%+.0f → 落点 x=%.0f" % (dx, target))
        m.walk_to_x(target, getx, tolerance=6, timeout_sec=6.0,
                    platform_bounds=bounds, stop_event=None)
        time.sleep(0.35)
        x_now, y0 = getx(), gety()
        print("    停稳 x=%.0f（差 %+.0f） y=%.0f" % (x_now, target - x_now, y0))
        ok = m._grab_ladder(gety, y0, None)
        y1 = gety()
        print("    → %s（y %.0f → %.0f）"
              % ("抓住 ✓" if ok else "没抓住 ✗", y0, y1 if y1 is not None else float("nan")))
        if ok:
            hits.append((dx, x_now))
            # 下梯：按住 Down 滑到停稳；还挂着就朝平台中心横跳脱绳
            m.slide_down_rope(gety)
            time.sleep(0.6)
            y2 = gety()
            if y2 is not None and y1 is not None and not (y2 > y1 + 10):
                d = "right" if (target < 0.5 * (bounds[0] + bounds[1])) else "left"
                print("    还挂着（y=%.0f），朝%s横跳脱绳" % (y2, "右" if d == "right" else "左"))
                m.jump_step(d, get_player_y=gety, get_player_x=getx, hold_after=False)
                time.sleep(0.8)
        time.sleep(0.5)

    print("\n=== 结果 ===")
    if not hits:
        print("四个落点全没抓住 —— 说明不是横向偏一点的问题：")
        print("  · 确认这台梯子下端悬空、需要跳起来抓（站着按上够不着）")
        print("  · 确认跳的抬升够到梯底（今天实测原地跳 92~96px）")
        print("  · 把 dxs 拉宽再试一轮：--dxs 0,-24,-48,24,48")
    else:
        for dx, x in hits:
            print("  dx=%+.0f 抓住（实到 x=%.0f）" % (dx, x))
        best = hits[0][0]
        print("\n建议写入 config.json：")
        print('  "action_edges": {"climb": {"ladder_dx": {"%s": %+.0f}}}' % (key, best))
        if len(hits) > 1:
            print("  （多个点都能抓 → 判定窗口比较宽，取命中最靠中间的那个）")

    try:
        driver.close()
    except Exception:
        pass
    smp.close()
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    raise SystemExit(main())
