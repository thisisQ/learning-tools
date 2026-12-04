# -*- coding: utf-8 -*-
"""闭环回归：把录像按时间喂进真·五步栈，量**真实** hit_40。

和前几个探针的区别
------------------
`probe_ghost_split` 里的 `hist[t-P]` 一直是**绿准心真值**，那是天花板。
这里 `hist` 来自 `[04] BeamFilter` 自己的输出 —— 错一次就会带着错下去。
只有这个数才决定能不能接 `[05]` 实机。

跑的是现役 `core/lie/`，一行不改：
    _ReplayStage(02a) -> Stabilizer(02b) -> DiscMatchDetector(01)
      -> DiscTracker2(03) -> BeamFilter(04)

三层分锅
--------
上一轮闭环 44.3%，但 `[01]` 自己的 top-1 有 73%（oracle hist）。差在中间两层，
必须逐层拆开量，否则改哪层都是猜：

    bypass     吃 [01] 的 top-1，不经过 [03][04]     → 纯 [01] 能力
    full       走完整 [03] + [04]                    → [03]/[04] 净代价
    --jump-gate 只影响 full 的换轨门限
    --hist-gate 只影响 [01] 抹不抹（自洽校验）

为什么用假 stage
----------------
录像已经是 750×500 的石盘裁切图，里面没有 PRE_NOTICE / PASS / FAIL 这些整窗 UI，
`StageManager.update()` 找不到盘会一直 IDLE。所以按帧号直接报 COUNT / TRACK，
把 02a 的 UI 识别绕开 —— 这不是放宽标准，02a 在 M1/M2 已单独验收过。

口径
----
真值 = 绿准心（`find_crosshair`，严格判据），回落 `cursor.csv`（只取 inside=1）。
命中 = `lock` 与真值距离 ≤ `--hit`（默认 40px，与前几轮一致）。COAST 的滑行位置
也计入（它就是实机那一刻会输出给 [05] 的位置），LOST 计 0。

用法
----
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success --sweep
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success --bypass-tracker
python tools/lie/probe_pipeline_closed.py --dir logs/rec_success --hist-gate 0.5
python tools/lie/probe_pipeline_closed.py --selftest
"""

import argparse
import math
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.lie import (BeamFilter, DiscMatchDetector, DiscTracker2,  # noqa: E402
                      LiePipeline, Stabilizer)
from core.lie.schema import TargetLock                                # noqa: E402
from core.lie.stage_seed import StageOut                              # noqa: E402
from tools.lie.judge_true_resid import (auto_seg, find_crosshair,     # noqa: E402
                                        load_cursor)


def load_ts(path):
    """ts.csv -> 每帧相对时间（秒）。"""
    out = []
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split(",")
        it = head.index("t_rel")
        for line in f:
            p = line.strip().split(",")
            if len(p) > it:
                try:
                    out.append(float(p[it]))
                except ValueError:
                    pass
    return out


class _ReplayStage:
    """鸭子型 [02a]：按**外部设定**的帧号报 COUNT / TRACK / DONE，不碰 UI 识别。

    帧号由回归循环显式写 `pos`（不是自增），这样一个解码循环里可以同时跑多套
    配置，各自拿到同一个帧号。
    """

    def __init__(self, lo_seg: int, hi_seg: int, seed=None) -> None:
        self.lo_seg = int(lo_seg)
        self.hi_seg = int(hi_seg)
        self.seed = seed
        self.pos = -1

    def reset(self) -> None:
        self.pos = -1

    def update(self, frame_bgr, t):
        i = self.pos
        if i > self.hi_seg + 30:
            return StageOut("DONE", None, None, self.seed, None)
        if i < self.lo_seg:
            return StageOut("COUNT", (0, 0), frame_bgr, self.seed, None)
        return StageOut("TRACK", (0, 0), frame_bgr, self.seed, None)


def build_truth(src, ax, ay, aw, ah):
    """逐帧绿准心（严格判据），回落 cursor.csv。返回 (truths, n_green, n_cursor)。

    两个来源的分工：绿准心只在鼠标压在岩石上时才会被游戏画出来（实测整段只有
    357/2100 帧可测），所以大部分帧必须靠 `cursor.csv` 补 —— 那是鼠标的真实位置，
    绿准心就画在那，只是判定阈值（12~400 像素、外接框 ≤40）拿不到。
    """
    curb = load_cursor(os.path.join(os.path.dirname(src), "cursor.csv"))
    cap = cv2.VideoCapture(src)
    truths, n_green, n_cur = {}, 0, 0
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        sub = frame[ay:ay + ah, ax:ax + aw] if aw > 0 else frame
        pos, _why = find_crosshair(sub)
        if pos is not None:
            truths[i] = (float(pos[0]), float(pos[1]))
            n_green += 1
        c = curb.get(i)
        if c is not None:
            n_cur += 1
            truths.setdefault(i, c)
        i += 1
    cap.release()
    return truths, n_green, n_cur


def pct(arr, q):
    return float(np.percentile(arr, q)) if len(arr) else float("nan")


# ---------------------------------------------------------------- 三套 runner
class _BypassRunner:
    """只吃 [01] 的 top-1，完全绕开 [03]/[04]（纯 [01] 能力）。

    `hist` 回灌的是自己的 top-1 —— 这才是「阶梯四」里 79.3% 的口径，
    比 oracle hist 更接近实机，但比走 [03]/[04] 更宽松。
    """

    kind = "bypass"

    def __init__(self, base: dict, hist_gate: float) -> None:
        kw = dict(base)
        kw["hist_gate"] = hist_gate
        self.det = DiscMatchDetector(**kw)
        self.seed = None
        self.cfg = {}

    def reset(self, seed) -> None:
        self.det.reset()
        self.seed = seed

    def tick(self, i, frame, t, cursor, is_count):
        self.det.set_cursor(cursor)
        if is_count:
            self.det.observe_count(frame, t, self.seed)
            return None
        cands = self.det.detect(frame, t)
        if not cands:
            return None
        c = cands[0]
        if not self.cfg.get("seed_hist"):
            # seed_hist=True：永远只抹 COUNT 段的固定 seed，不自我回灌。
            # 用来量「自引用到底有没有净收益」，是闭环能不能成立的前提。
            self.det.feed_lock((c.cx, c.cy))
        return TargetLock(c.cx, c.cy, "LOCK", float(c.conf))


class _FullRunner:
    """现役四层：[01] -> [03] -> [04]（[02b] 稳像在内）。"""

    kind = "full"

    def __init__(self, base: dict, hist_gate: float, jump_gate: float,
                 lo_seg: int, hi_seg: int) -> None:
        kw = dict(base)
        kw["hist_gate"] = hist_gate
        self.det = DiscMatchDetector(**kw)
        self.stage = _ReplayStage(lo_seg, hi_seg, None)
        self.pipe = LiePipeline(self.stage, self.det, DiscTracker2(),
                                Stabilizer(),
                                beam=BeamFilter(jump_gate=jump_gate))

    def reset(self, seed) -> None:
        self.pipe.reset()
        self.stage.seed = seed

    def tick(self, i, frame, t, cursor, is_count):
        self.det.set_cursor(cursor)
        self.stage.pos = i
        return self.pipe.tick(frame, t)


def make_runner(cfg, base, lo_seg, hi_seg):
    b = dict(base)
    if "cursor_r" in cfg:
        b["cursor_r"] = cfg["cursor_r"]
    if cfg["bypass"]:
        return _BypassRunner(b, cfg["hist_gate"])
    return _FullRunner(b, cfg["hist_gate"], cfg["jump_gate"],
                       lo_seg, hi_seg)


def sweep_configs(kind: str):
    """一次解码跑完，多套配置并排。顺序 = 先摸底([01]) 再上闭环。

    `oracle`：该套配置的 `hist` 换成真值（天花板，只用于分锅）。
    `cursor_r`：挖绿准心的半径，0 = 完全不挖（验它是不是在削真身）。
    """
    if kind == "diag":
        # 四格：天花板/闭环 × 挖/不挖 cursor。用来把「[01] 实现损失」和
        # 「闭环 hist 损失」彻底分开 —— 上一轮 73% vs 48.5% 一直没拆干净。
        out = []
        for orc in (True, False):
            for cr in (26, 0):
                out.append({
                    "name": "%s c%d" % ("oracle" if orc else "closed", cr),
                    "bypass": True, "hist_gate": 0.0, "jump_gate": 0.0,
                    "cursor_r": cr, "oracle": orc})
        return out
    if kind == "diag2":
        # 决定性四格：完全不抹 / 只抹固定 seed（不自我回灌）/ 闭环 / 闭环+[03][04]
        # 三者的差决定「抹鬼影」和「自引用」各自到底值多少分。
        return [
            {"name": "noblank c0", "bypass": True, "hist_gate": 2.0,
             "jump_gate": 0.0, "cursor_r": 0, "oracle": False},
            {"name": "seedonly c0", "bypass": True, "hist_gate": 0.0,
             "jump_gate": 0.0, "cursor_r": 0, "oracle": False,
             "seed_hist": True},
            {"name": "closed c0", "bypass": True, "hist_gate": 0.0,
             "jump_gate": 0.0, "cursor_r": 0, "oracle": False},
            {"name": "full jg0 c0", "bypass": False, "hist_gate": 0.0,
             "jump_gate": 0.0, "cursor_r": 0, "oracle": False},
            {"name": "oracle c0", "bypass": True, "hist_gate": 0.0,
             "jump_gate": 0.0, "cursor_r": 0, "oracle": True},
        ]
    return [
        # 纯 [01]：抹不抹的自洽门限扫描
        {"name": "bypass g0", "bypass": True, "hist_gate": 0.0, "jump_gate": 0.0,
         "oracle": False},
        {"name": "bypass g.3", "bypass": True, "hist_gate": 0.3, "jump_gate": 0.0,
         "oracle": False},
        {"name": "bypass g.5", "bypass": True, "hist_gate": 0.5, "jump_gate": 0.0,
         "oracle": False},
        {"name": "bypass g.7", "bypass": True, "hist_gate": 0.7, "jump_gate": 0.0,
         "oracle": False},
        {"name": "bypass g1.0", "bypass": True, "hist_gate": 1.0, "jump_gate": 0.0,
         "oracle": False},
        # 完整栈：jump_gate 拆开看（65 老值 / 0 等于关掉）
        {"name": "full jg65 g0", "bypass": False, "hist_gate": 0.0,
         "jump_gate": 65.0, "oracle": False},
        {"name": "full jg0 g0", "bypass": False, "hist_gate": 0.0,
         "jump_gate": 0.0, "oracle": False},
        {"name": "full jg0 g.5", "bypass": False, "hist_gate": 0.5,
         "jump_gate": 0.0, "oracle": False},
    ]


# ---------------------------------------------------------------- selftest
def selftest() -> int:
    """hist 自洽校验的几何：门限不能反、不能只查单点、hist 缺失要分开计数。"""
    ok = True

    def show(tag, cond, msg):
        nonlocal ok
        ok &= bool(cond)
        print("%-34s  %s" % (tag, "OK" if cond else "FAIL  " + msg))

    resp = np.zeros((500, 750), np.float32)
    cv2.circle(resp, (300, 250), 40, 0.9, -1)      # 真身峰
    cv2.circle(resp, (150, 120), 40, 0.30, -1)     # 弱背景峰

    d = DiscMatchDetector(hist_gate=0.5)
    # ① hist 正压在强峰上 → 必须抹
    show("[1] hist 在强峰上 → 抹", d._ghost_ok(resp, (300.0, 250.0)), "应通过")
    # ② hist 落在弱峰上（0.30/0.9=0.33 < 0.5）→ 不抹
    show("[2] hist 在弱峰上 → 不抹", not d._ghost_ok(resp, (150.0, 120.0)),
         "0.33 应低于 0.5")
    # ③ hist 偏 65px（单点已是空地）仍能抹：证明查的是邻域最大而不是单点
    show("[3] hist 偏 65px 仍抹", DiscMatchDetector(hist_gate=0.5)._ghost_ok(
        resp, (365.0, 250.0)), "单点=0，邻域 r=35 应吃到 0.9")
    # ④ hist 偏到空地上（0.0）→ 不抹
    show("[4] hist 在空地 → 不抹", not d._ghost_ok(resp, (600.0, 400.0)), "应为 0")
    # ⑤ gate=0 等于关掉校验（老行为）
    show("[5] gate=0 → 一律抹", DiscMatchDetector(hist_gate=0.0)._ghost_ok(
        resp, (600.0, 400.0)), "关校验就该无条件通过")
    # ⑥ 三个计数器互斥，且总数 = 真正跑到响应图那一步的帧数
    d2 = DiscMatchDetector(period=2, ksize=5, blank_r=40, hist_gate=0.5)
    rng = np.random.default_rng(0)
    tex = cv2.GaussianBlur((rng.random((70, 100)) * 255).astype(np.uint8),
                           (5, 5), 0)

    def fr(k):                       # 同一张纹理缓慢平移：对齐 pc 必须接近 1
        M = np.float32([[1, 0, 0.3 * k], [0, 1, 0.2 * k]])
        g = cv2.warpAffine(tex, M, (100, 70), flags=cv2.INTER_LINEAR)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    d2.observe_count(fr(0), 0.0, (50.0, 35.0))
    n_reach = 0
    for k in range(1, 40):
        d2.detect(fr(k), k / 60.0)
        d2.feed_lock((50.0, 35.0))
        if d2.last_resp is not None:
            n_reach += 1
    tot = d2.n_hist_use + d2.n_hist_skip + d2.n_hist_none
    show("[6] 三计数器总数 = 出图帧数", n_reach > 0 and tot == n_reach,
         "reach %d / 计数 %d" % (n_reach, tot))
    print("\nselftest %s" % ("全过" if ok else "有 FAIL"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="")
    ap.add_argument("--src", default="")
    ap.add_argument("--seg", default="")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--hit", type=float, default=40.0)
    ap.add_argument("--blank-r", type=int, default=110)
    ap.add_argument("--gate", type=float, default=0.0, help="[03] 的 gate，0=默认")
    ap.add_argument("--jump-gate", type=float, default=65.0,
                    help="[04] 换轨门限。实测 switch_score=0 后这条门已失效，"
                         "设 0 可确认它不再起作用")
    ap.add_argument("--hist-gate", type=float, default=0.0,
                    help="[01] 抹鬼影前的自洽校验门限，0=不校验（老行为）。"
                         "建议 0.3 / 0.5 / 0.7 扫一遍")
    ap.add_argument("--bypass-tracker", action="store_true",
                    help="直接吃 [01] top-1，绕过 [03][04]")
    ap.add_argument("--sweep", nargs="?", const="main", default="",
                    choices=["main", "diag", "diag2"],
                    help="一次解码跑多套配置：main=bypass×hist_gate + full×jump_gate；"
                         "diag=天花板/闭环 × 挖/不挖 cursor 四格")
    ap.add_argument("--bgr", action="store_true",
                    help="三通道残差（和探针严格同源，但要多 280MB 内存）")
    ap.add_argument("--cursor-r", type=int, default=26)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--oracle-hist", action="store_true",
                    help="hist 换成真值（分锅用：判 [01] 实现有没有 bug，不代表实机）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if a.dir:
        a.src = a.src or os.path.join(a.dir, "frames.avi")
    if not a.src:
        print("要 --dir 或 --src")
        return 1
    ts = load_ts(os.path.join(os.path.dirname(a.src), "ts.csv"))
    cap0 = cv2.VideoCapture(a.src)
    if not cap0.isOpened():
        print("打不开 %s" % a.src)
        return 1
    fw = int(cap0.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap0.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap0.release()
    ax = ay = 0
    aw, ah = fw, fh          # 录像本身就是石盘裁切图，整帧即 arena
    if a.seg:
        lo_seg, hi_seg = (int(v) for v in a.seg.split(","))
    else:
        seg = auto_seg(a.src, ax, ay, aw, ah)
        if seg is None:
            print("自动分段失败，用 --seg lo,hi 指定")
            return 1
        lo_seg, hi_seg = seg
    print("追踪段 %d..%d（%.1fs）  周期 %d 帧  hit<=%.0fpx  残差=%s"
          % (lo_seg, hi_seg, (hi_seg - lo_seg) / 60.0, a.period, a.hit,
             "BGR" if a.bgr else "灰度"))

    t0 = time.perf_counter()
    truths, n_green, n_cur = build_truth(a.src, ax, ay, aw, ah)
    print("真值 %d 帧（绿准心 %d + cursor 补齐 %d），加载 %.1fs"
          % (len(truths), n_green, n_cur, time.perf_counter() - t0))

    seed = truths.get(lo_seg - 1) or (376.0, 253.0)
    base = dict(period=a.period, blank_r=a.blank_r, cursor_r=a.cursor_r,
                store_bgr=a.bgr)

    if a.sweep:
        cfgs = sweep_configs(a.sweep)
    else:
        cfgs = [{"name": "%s hg%.1f jg%.0f" % (
            "bypass" if a.bypass_tracker else "full", a.hist_gate, a.jump_gate),
            "bypass": a.bypass_tracker, "hist_gate": a.hist_gate,
            "jump_gate": a.jump_gate, "oracle": a.oracle_hist}]
    if a.oracle_hist:
        for c in cfgs:
            c["oracle"] = True
    runners = []
    for cfg in cfgs:
        r = make_runner(cfg, base, lo_seg, hi_seg)
        r.reset(seed)
        r.name = cfg["name"]
        r.cfg = cfg
        runners.append(r)
    print("配置 %d 套：%s" % (len(runners), " | ".join(r.name for r in runners)))

    cap = cv2.VideoCapture(a.src)
    curb = load_cursor(os.path.join(os.path.dirname(a.src), "cursor.csv"))
    recs = [[] for _ in runners]       # [(i, mode, err, has_truth)]
    d1 = []                            # (i, err) [01] top-1（取第一套 bypass 的检测器）
    t_cost = []
    # DONE 分支会 det.reset() 把计数器清零，所以按帧累加增量而不是最后读
    use_tot = [0] * len(runners)
    skip_tot = [0] * len(runners)
    none_tot = [0] * len(runners)
    prev_cnt = [(0, 0, 0)] * len(runners)
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if a.max_frames and i > a.max_frames:
            break
        if i > hi_seg + 60:            # 结算后再跑 1s 只为验证 DONE 复位
            break
        t = ts[i] if i < len(ts) else i / 60.0
        cur = curb.get(i)
        is_count = i < lo_seg
        t1 = time.perf_counter()
        locks = [r.tick(i, frame, t, cur, is_count) for r in runners]
        for k, r in enumerate(runners):
            if r.cfg.get("oracle"):
                # 覆盖 [04] 回传的 hist，让下一周期抹的位置是"真值"而不是自己的输出。
                # 只用来分离「[01] 实现错」和「闭环误差连锁」，不是实机口径。
                r.det.feed_lock(truths.get(i))
        t_cost.append(time.perf_counter() - t1)
        for k, r in enumerate(runners):
            now = (r.det.n_hist_use, r.det.n_hist_skip, r.det.n_hist_none)
            if now[0] >= prev_cnt[k][0]:       # 没被 reset 才累加
                use_tot[k] += now[0] - prev_cnt[k][0]
                skip_tot[k] += now[1] - prev_cnt[k][1]
                none_tot[k] += now[2] - prev_cnt[k][2]
            prev_cnt[k] = now

        if lo_seg <= i <= hi_seg:
            g = truths.get(i)
            # [01] 原始 top-1 只用第一条 bypass 配置的检测器取（同源就够）
            pk = getattr(runners[0].det, "last_peaks", None)
            if g is not None and pk:
                d1.append((i, math.hypot(pk[0][0] - g[0], pk[0][1] - g[1])))
            for k, r in enumerate(runners):
                lock = locks[k]
                if g is None:
                    recs[k].append((i, "LOST" if lock is None else lock.mode,
                                    999.0, 0))
                elif lock is None:
                    recs[k].append((i, "LOST", 999.0, 1))
                else:
                    recs[k].append((i, lock.mode,
                                    math.hypot(lock.x - g[0], lock.y - g[1]), 1))
        i += 1
    cap.release()

    if not any(recs):
        print("没录到有效帧")
        return 1

    segs = (("盲区 t<P", lambda k: k < lo_seg + a.period),
            ("P..2P", lambda k: lo_seg + a.period <= k < lo_seg + 2 * a.period),
            ("t>=2P", lambda k: k >= lo_seg + 2 * a.period))

    print("\n=== 命中（hit<=%.0fpx，%d 帧）===" % (a.hit, len(recs[0])))
    head = "%-14s %7s %7s %7s %7s %6s %6s"
    print(head % ("配置", "全段", "盲区", "P..2P", "t>=2P", "err50", "LOCK%"))
    for k, r in enumerate(runners):
        rr = [x for x in recs[k] if x[3]]
        cells = []
        for _nm, fn in segs:
            sub = [x for x in rr if fn(x[0])]
            cells.append(100.0 * np.mean([x[2] <= a.hit for x in sub])
                         if sub else float("nan"))
        e = np.array([x[2] for x in rr])
        lockp = 100.0 * np.mean([x[1] == "LOCK" for x in recs[k]])
        print(head % (r.name, "%.1f%%" % (100.0 * (e <= a.hit).mean()),
                      "%.1f%%" % cells[0], "%.1f%%" % cells[1],
                      "%.1f%%" % cells[2], "%.1f" % float(np.median(e)),
                      "%.0f" % lockp))

    if d1:
        print("\n=== [01] 原始 top-1（绕过 [03][04]，与第一套配置同源）===")
        for nm, fn in segs:
            sub = [e for (k, e) in d1 if fn(k)]
            if sub:
                v = np.array(sub)
                print("  %-10s %6d %7.1f%%   err p50 %5.1f  p90 %6.1f"
                      % (nm, len(v), 100.0 * (v <= a.hit).mean(),
                         float(np.median(v)), pct(v, 90)))
        v = np.array([e for (_k, e) in d1])
        print("  %-10s %6d %7.1f%%   err p50 %5.1f  p90 %6.1f"
              % ("全段", len(v), 100.0 * (v <= a.hit).mean(),
                 float(np.median(v)), pct(v, 90)))

    print("\n=== [01] 抹鬼影计数（按帧累加，避开 DONE 复位）===")
    print("  %-14s %8s %8s %8s" % ("配置", "抹了", "校验拦", "无hist"))
    for k, r in enumerate(runners):
        print("  %-14s %8d %8d %8d"
              % (r.name, use_tot[k], skip_tot[k], none_tot[k]))

    tc = np.array(t_cost)
    print("\n=== 性能（%d 套配置合计/帧）===\n  单帧 p50 %.1fms  p90 %.1fms"
          % (len(runners), 1000 * float(np.median(tc)), 1000 * pct(tc, 90)))
    print("  单套折算 p50 %.1fms（预算 16.7ms）"
          % (1000 * float(np.median(tc)) / len(runners)))
    print("\n  判据：hit_40 >= 70%% 且 err_p50 <= 25px → 可接 [05] 实机")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
