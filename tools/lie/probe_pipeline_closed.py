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

    def __init__(self, base: dict) -> None:
        self.det = DiscMatchDetector(**base)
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

    def __init__(self, base: dict, lo_seg: int, hi_seg: int) -> None:
        self.det = DiscMatchDetector(**base)
        self.stage = _ReplayStage(lo_seg, hi_seg, None)
        self.pipe = LiePipeline(self.stage, self.det, DiscTracker2(),
                                Stabilizer(), beam=BeamFilter())

    def reset(self, seed) -> None:
        self.pipe.reset()
        self.stage.seed = seed

    def tick(self, i, frame, t, cursor, is_count):
        self.det.set_cursor(cursor)
        self.stage.pos = i
        return self.pipe.tick(frame, t)


def make_runner(cfg, base, lo_seg, hi_seg):
    b = dict(base)
    for key in ("cursor_r", "blank_r", "nms_r", "white_thr",
                "white_dilate", "prev_white_fill", "hist_win"):
        if key in cfg:
            b[key] = cfg[key]
    if cfg["bypass"]:
        return _BypassRunner(b)
    return _FullRunner(b, lo_seg, hi_seg)


def sweep_configs(kind: str):
    """一次解码跑完，多套配置并排。顺序 = 先摸底([01]) 再上闭环。

    `oracle`：该套配置的 `hist` 换成真值（天花板，只用于分锅）。
    `cursor_r`：挖绿准心的半径，0 = 不挖（默认）。
    `blank_r`：抹鬼影半径，0 = 不抹（量「闭环自引用值多少分」的对照）。
    """
    if kind == "diag":
        # 四格：天花板/闭环 × 挖/不挖 cursor。把「[01] 实现损失」和
        # 「闭环 hist 损失」拆开。
        out = []
        for orc in (True, False):
            for cr in (26, 0):
                out.append({
                    "name": "%s c%d" % ("oracle" if orc else "closed", cr),
                    "bypass": True, "cursor_r": cr, "oracle": orc})
        return out
    if kind == "diag2":
        # 决定性五格：完全不抹 / 只抹固定 seed（不自我回灌）/ 闭环 /
        # 闭环+[03][04] / 天花板。五者的差决定「抹鬼影」「自引用」「[03][04]」
        # 各自值多少分，是每次改 [01] 之后必须重跑的回归基线。
        return [
            {"name": "noblank c0", "bypass": True, "blank_r": 0,
             "cursor_r": 0, "oracle": False, "prev_white_fill": False},
            {"name": "seedonly c0", "bypass": True, "blank_r": 110,
             "cursor_r": 0, "oracle": False, "seed_hist": True,
             "prev_white_fill": False},
            # 历史基线（白光填洞关）—— 与 73ad6f3 那版逐位可比
            {"name": "closed c0", "bypass": True, "blank_r": 110,
             "cursor_r": 0, "oracle": False, "prev_white_fill": False},
            {"name": "full c0", "bypass": False, "cursor_r": 0, "oracle": False,
             "prev_white_fill": False},
            # 新基线（默认行为）
            {"name": "closed fill", "bypass": True, "blank_r": 110,
             "cursor_r": 0, "oracle": False, "prev_white_fill": True},
            {"name": "oracle c0", "bypass": True,
             "cursor_r": 0, "oracle": True, "prev_white_fill": False},
        ]
    if kind in ("wb", "wborc"):
        # 白光残留判决实验。前两轮已经判掉两档（别复活）：
        #   · 遮当前帧 >210：盲区从第 4 帧起最大灰度只有 204~209，一字节不差；
        #   · 遮 COUNT 帧整条 y<156 + 白光：盲区 31.6%→14.9%，把真身一起切了。
        # 剩下唯一没验的：只处理 COUNT 帧的**过亮像素**（倒计时数字，5.3k px）。
        # 归因探针 probe_blind_white 已量出：盲区 1/3 的失败 top-1 落在那里，
        # 命中帧 0%、真值 0% —— 处理它理论上是纯收益。
        # 注意不能「踢出 valid」（洞边造峰，盲区归零），要把 al 填成 cur。
        base = {"bypass": True, "cursor_r": 0, "blank_r": 110,
                "oracle": (kind == "wborc")}
        variants = [
            ("closed", {"prev_white_fill": False}),
            ("fill d24", {"prev_white_fill": True, "white_thr": 210,
                          "white_dilate": 24}),
            ("fill d40", {"prev_white_fill": True, "white_thr": 210,
                          "white_dilate": 40}),
            ("fill d0", {"prev_white_fill": True, "white_thr": 210,
                         "white_dilate": 0}),
        ]
        out = []
        for nm, kw in variants:
            d = dict(base)
            d.update(kw)
            d["name"] = (("orc " if kind == "wborc" else "") + nm)
            out.append(d)
        return out
    if kind == "hw":
        # 抹洞圆心改进：hist[t-P] 单点 → 邻域窗口中位数 + LOCK 优先 + 离群剔除。
        # 判据：full > 54.7% 且 t>=2P > 71.5%。
        return [{"name": "hw%d" % w, "bypass": False, "cursor_r": 0,
                 "blank_r": 110, "hist_win": w, "prev_white_fill": True}
                for w in (0, 2, 4, 6)]
    if kind in ("br", "brn"):
        # 抹鬼影半径 × NMS 半径锁甜蜜点。盲区从 31.6 提到 42.6 后 hist 位置更准，
        # 110 这个半径是按「boxFilter=111 把强残差晕染到 110px」定的，可能要跟着松。
        # 只跑现役 full 栈（判据看 full 能否越过 54.7%），分两批跑避免 OOM。
        nms = 120 if kind == "br" else 100
        return [{"name": "br%d n%d" % (br, nms), "bypass": False, "cursor_r": 0,
                 "blank_r": br, "nms_r": nms, "prev_white_fill": True}
                for br in (90, 100, 110, 130)]
    # main：走不走 [03][04] × 挖不挖 cursor
    return [
        {"name": "bypass c0", "bypass": True, "cursor_r": 0, "oracle": False},
        {"name": "bypass c26", "bypass": True, "cursor_r": 26, "oracle": False},
        {"name": "full c0", "bypass": False, "cursor_r": 0, "oracle": False},
        {"name": "full c26", "bypass": False, "cursor_r": 26, "oracle": False},
    ]

# ---------------------------------------------------------------- selftest
def selftest() -> int:
    """删掉 hist_gate 之后的两条结构检查：计数器自洽、blank_r 开关真的生效。"""
    ok = True

    def show(tag, cond, msg):
        nonlocal ok
        ok &= bool(cond)
        print("%-40s  %s" % (tag, "OK" if cond else "FAIL  " + msg))

    rng = np.random.default_rng(0)
    tex = cv2.GaussianBlur((rng.random((70, 100)) * 255).astype(np.uint8),
                           (5, 5), 0)

    def fr(k):                       # 同一张纹理缓慢平移
        M = np.float32([[1, 0, 0.3 * k], [0, 1, 0.2 * k]])
        g = cv2.warpAffine(tex, M, (100, 70), flags=cv2.INTER_LINEAR)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    def run(blank_r):
        d = DiscMatchDetector(period=2, ksize=5, blank_r=blank_r)
        d.observe_count(fr(0), 0.0, (50.0, 35.0))
        n_reach = 0
        for k in range(1, 40):
            d.detect(fr(k), k / 60.0)
            d.feed_lock((50.0, 35.0))
            if d.last_resp is not None:
                n_reach += 1
        return d, n_reach

    d_on, n1 = run(40)
    d_off, _n2 = run(0)
    # ① 两个计数器互斥且覆盖所有出图帧
    show("[1] use+none = 出图帧数",
         n1 > 0 and d_on.n_hist_use + d_on.n_hist_none == n1, "reach %d" % n1)
    # ② blank_r=0 必须真的不抹：响应图要和 r=40 不同，否则开关是假的
    same = (d_on.last_resp is not None and d_off.last_resp is not None
            and np.array_equal(d_on.last_resp, d_off.last_resp))
    show("[2] blank_r=0 与 r=40 结果不同", not same, "两者相同=开关失效")
    # ③ blank_r=0 只是不挖洞，不该改变「有 hist」的计数语义
    show("[3] blank_r=0 仍记 n_hist_use", d_off.n_hist_use > 0,
         "use=%d" % d_off.n_hist_use)

    # ④ prev_white_fill：COUNT 帧的过亮区必须被填掉（残差归零），而不是挖洞
    def run_fill(on):
        d = DiscMatchDetector(period=1, ksize=5, blank_r=0, cursor_r=0,
                              top_exclude=0, prev_white_fill=on, resp_min=0.2,
                              white_thr=210, white_dilate=0)
        g0 = fr(0).copy()
        g0[28:44, 66:82] = 255               # 参考帧那块过亮（倒计时数字）
        d.observe_count(g0, 0.0, (50.0, 35.0))
        d.detect(fr(1), 1.0 / 60.0)          # 当前帧没有这块 → 不填就是一个大残差
        return d.last_resp

    r_off, r_on = run_fill(False), run_fill(True)
    # 判据用「相对下降」：合成纹理本身有 20~40 的高频残差，
    # 填掉之后该块应落回背景量级（<40% 未填时的值）。
    ok_wb = (r_off is not None and r_on is not None
             and r_off[28:44, 66:82].max() > 5.0
             and r_on[28:44, 66:82].max() < 0.4 * r_off[28:44, 66:82].max())
    show("[4] prev_white_fill 清掉过亮区响应", ok_wb,
         "off=%.1f on=%.3f" % (0.0 if r_off is None else r_off[28:44, 66:82].max(),
                               0.0 if r_on is None else r_on[28:44, 66:82].max()))

    # ⑤ hist 邻域圆心：单点跳飞要被中位数压掉，连续 COAST 要输给 LOCK
    d5 = DiscMatchDetector(hist_win=4, blank_r=0)
    base_hist = {10: (300.0, 250.0, True), 11: (302.0, 251.0, True),
                 12: (301.0, 249.0, True), 13: (300.0, 252.0, False),
                 14: (700.0, 60.0, False)}          # 最后一帧是跳飞的假点
    d5._hist.update(base_hist)
    gx, gy = d5._ghost_point(12)
    show("[5] 邻域中位数压掉跳飞点", abs(gx - 301.0) < 5 and abs(gy - 250.0) < 5,
         "得到 (%.1f, %.1f)" % (gx, gy))
    # 窗口里 LOCK 只剩一条、其余全是 COAST 时，必须只用那条 LOCK
    d5._hist.clear()
    d5._hist.update({8: (100.0, 100.0, False), 9: (105.0, 102.0, False),
                     10: (108.0, 104.0, False), 11: (400.0, 300.0, True),
                     12: (110.0, 106.0, False)})
    gx, gy = d5._ghost_point(10)
    show("[6] LOCK 优先于多数 COAST", abs(gx - 400.0) < 5 and abs(gy - 300.0) < 5,
         "得到 (%.1f, %.1f)" % (gx, gy))
    # hist_win=0 必须退回单点，且只返回二元组
    d5.hist_win = 0
    d5._hist.clear()
    d5._hist.update({7: (11.0, 22.0, False), 8: (55.0, 66.0, True)})
    p0 = d5._ghost_point(8)
    show("[7] hist_win=0 退回单点 (x, y)", p0 == (55.0, 66.0), "得到 %r" % (p0,))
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
    ap.add_argument("--bypass-tracker", action="store_true",
                    help="直接吃 [01] top-1，绕过 [03][04]")
    ap.add_argument("--sweep", nargs="?", const="main", default="",
                    choices=["main", "diag", "diag2", "wb", "wborc", "br", "brn", "hw"],
                    help="一次解码跑多套配置：main=bypass/full × 挖/不挖 cursor；"
                         "diag=天花板/闭环 × 挖/不挖 cursor 四格；"
                         "diag2=不抹/seedonly/闭环/full/天花板五格（回归基线）；"
                         "wb=白光残留判决（闭环）；wborc=同一批配置配 oracle hist；"
                         "br/brn=full 栈扫 blank_r × nms_r(120/100)，分两批避免 OOM；"
                         "hw=full 栈扫 hist_win 0/2/4/6（抹洞圆心邻域中位数）")
    ap.add_argument("--bgr", action="store_true",
                    help="三通道残差（和探针严格同源，但要多 280MB 内存）")
    ap.add_argument("--cursor-r", type=int, default=0,
                    help="挖绿准心半径，默认 0=不挖（实测挖 26 反而削真身）")
    ap.add_argument("--white-thr", type=int, default=0,
                    help="过亮门限，0=沿用 white_on(210)")
    ap.add_argument("--white-dilate", type=int, default=24,
                    help="过亮掩膜膨胀半径，0=不膨胀")
    ap.add_argument("--hist-win", type=int, default=0,
                    help="抹洞圆心取 hist 邻域窗口半宽，0=只信 hist[t-P] 单点")
    ap.add_argument("--prev-white-fill", default=None,
                    action=argparse.BooleanOptionalAction,
                    help="prev 是 COUNT 帧时，把它过亮像素处 al 填成 cur（残差归零）。"
                         "默认沿用 detector 的 True，--no-prev-white-fill 关掉做消融")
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
                store_bgr=a.bgr, white_thr=a.white_thr,
                white_dilate=a.white_dilate)
    if a.prev_white_fill is not None:          # None = 用 detector 自己的默认
        base["prev_white_fill"] = a.prev_white_fill
    if a.hist_win:
        base["hist_win"] = a.hist_win

    if a.sweep:
        cfgs = sweep_configs(a.sweep)
    else:
        cfgs = [{"name": "%s c%d" % ("bypass" if a.bypass_tracker else "full",
                                    a.cursor_r),
                 "bypass": a.bypass_tracker, "cursor_r": a.cursor_r,
                 "oracle": a.oracle_hist}]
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
    none_tot = [0] * len(runners)
    prev_cnt = [(0, 0)] * len(runners)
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
            now = (r.det.n_hist_use, r.det.n_hist_none)
            if now[0] >= prev_cnt[k][0]:       # 没被 reset 才累加
                use_tot[k] += now[0] - prev_cnt[k][0]
                none_tot[k] += now[1] - prev_cnt[k][1]
            prev_cnt[k] = now

        if lo_seg <= i <= hi_seg:
            g = truths.get(i)
            # [01] 原始 top-1 只用第一条 bypass 配置的检测器取（同源就够）
            pk = getattr(runners[0].det, "last_peaks", None)
            if g is not None:
                # 出峰了吗？必须单独记：`[01]` 没峰时这一帧根本没给 [03] 任何东西，
                # 只统计"有峰帧"的命中率会虚高（盲区 67.2% vs 折算全段 31.6% 就是这个差）。
                if pk:
                    d1.append((i, math.hypot(pk[0][0] - g[0], pk[0][1] - g[1]), True))
                else:
                    d1.append((i, 999.0, False))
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
        # 两列必须分开看：`有峰命中` 是条件概率（[01] 给了候选时挑对的比例），
        # `折算` 是 有峰命中 × 出峰率 —— 后者才是 [01] 对这一帧的真实贡献。
        print("\n=== [01] 原始 top-1（条件命中 + 出峰率，与第一套配置同源）===")
        print("  %-10s %6s %8s %8s %7s"
              % ("段", "帧数", "出峰率", "有峰命中", "折算"))
        for nm, fn in list(segs) + [("全段", lambda k: True)]:
            sub = [(e, had) for (k, e, had) in d1 if fn(k)]
            if not sub:
                continue
            v = np.array([e for e, _ in sub])
            had = np.array([h for _, h in sub])
            cond = v[had] if had.any() else np.array([999.0])
            print("  %-10s %6d %7.1f%% %7.1f%% %6.1f%%"
                  % (nm, len(v), 100.0 * had.mean(),
                     100.0 * (cond <= a.hit).mean(),
                     100.0 * (v <= a.hit).mean()))

    print("\n=== [01] 抹鬼影计数（按帧累加，避开 DONE 复位）===")
    print("  %-14s %8s %8s" % ("配置", "抹了", "无hist"))
    for k, r in enumerate(runners):
        print("  %-14s %8d %8d" % (r.name, use_tot[k], none_tot[k]))

    tc = np.array(t_cost)
    print("\n=== 性能（%d 套配置合计/帧）===\n  单帧 p50 %.1fms  p90 %.1fms"
          % (len(runners), 1000 * float(np.median(tc)), 1000 * pct(tc, 90)))
    print("  单套折算 p50 %.1fms（预算 16.7ms）"
          % (1000 * float(np.median(tc)) / len(runners)))
    print("\n  判据：hit_40 >= 70%% 且 err_p50 <= 25px → 可接 [05] 实机")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
