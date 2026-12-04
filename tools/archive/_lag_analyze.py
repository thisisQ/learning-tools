# -*- coding: utf-8 -*-
"""离线分离「真实滞后」与「系统性坐标偏差」。

上一版有个致命缺陷：只允许「视觉落后于内存」，把超前样本丢掉了。
而视觉坐标本身有一个负的系统性偏差（偏左 4~12px），这个偏差在
    向右走 → 伪装成滞后
    向左走 → 伪装成超前（被丢掉）
于是统计只留下正的一半，滞后被系统性高估。

这里改成允许负滞后、按方向分组：
    若 |向右的滞后| ≈ |向左的滞后| 且符号相反 → 主要是坐标偏差，不是延迟
    若两方向同号 → 才是真实的处理延迟

更干净的办法是「阶跃响应」：不测连续行走的轨迹匹配（精度不够），
只测「内存开始动」到「视觉开始动」的时间差。这个不受绝对坐标精度影响。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "logs", "truth_walk.jsonl")
rows = [json.loads(l) for l in open(src, encoding="utf-8")]
print("样本 %d 行  %s" % (len(rows), os.path.basename(src)))
print("")

MIN_LEN, MIN_SPAN, MAX_LAG = 8, 40, 400


def split_segments(rows):
    segs, cur = [], []
    for r in rows:
        if r.get("mx") is None:
            continue
        if not cur:
            cur = [r]
            continue
        step = r["mx"] - cur[-1]["mx"]
        if step == 0:
            continue
        if len(cur) >= 2:
            d0 = cur[-1]["mx"] - cur[0]["mx"]
            s0 = 1 if d0 > 0 else -1
            if step * s0 < 0:
                segs.append(cur)
                cur = [r]
                continue
        cur.append(r)
    if cur:
        segs.append(cur)
    out = []
    for s in segs:
        span = s[-1]["mx"] - s[0]["mx"]
        if len(s) >= MIN_LEN and abs(span) >= MIN_SPAN and s[-1]["t"] > s[0]["t"]:
            out.append(s)
    return out


def percentile(vals, q):
    s = sorted(vals)
    return s[max(0, min(len(s) - 1, int(round(q * (len(s) - 1)))))]


segs = split_segments(rows)
right, left = [], []
for s in segs:
    going_right = (s[-1]["mx"] - s[0]["mx"]) > 0
    bucket = right if going_right else left
    for r in s:
        vx = r.get("vx")
        if vx is None:
            continue
        best = None
        for q in s:
            dt = q["t"] - r["t"]
            if abs(dt) > MAX_LAG / 1000.0:
                continue
            d = abs(q["mx"] - vx)
            if best is None or d < best[0]:
                best = (d, dt)
        if best is not None and best[0] <= 8.0:
            # dt = 内存时刻 - 视觉帧时刻。视觉值落在较早的内存位置时 dt<0，
            # 那正是「视觉落后」，所以滞后取 -dt。
            bucket.append(-best[1] * 1000.0)     # 正 = 视觉落后，负 = 视觉超前

print("-- 分段统计（含超前）--")
for name, b in (("向右走", right), ("向左走", left)):
    if not b:
        print("  %s：无样本" % name)
        continue
    print("  %s n=%-4d 中位 %+6.0fms  P25 %+5.0f  P75 %+5.0f"
          % (name, len(b), percentile(b, 0.5), percentile(b, 0.25), percentile(b, 0.75)))

if right and left:
    mr, ml = percentile(right, 0.5), percentile(left, 0.5)
    print("")
    print("  两方向差 %+.0fms（%+.0f vs %+.0f）" % (mr - ml, mr, ml))
    if abs(mr + ml) < 40 and abs(mr - ml) > 60:
        print("  => 两方向符号相反、量级相当：主要是**系统性坐标偏差**伪装的，不是延迟")
        print("     平均 %+.0fms 才是真正的滞后" % ((mr + ml) / 2.0))
    elif mr > 40 and ml > 40:
        print("  => 两个方向都是正滞后：这才是真实的处理延迟")
    else:
        print("  => 方向性不明显，需要更多样本")

# ------------------------------------------------------------ 阶跃响应
print("")
print("-- 阶跃响应（内存开始动 → 视觉开始动）--")
# 找「内存连续静止 ≥6 帧，随后开始移动」的时刻；再看视觉 x 何时开始动
STILL_N = 6


def find_motion_onset(rows, key):
    """返回视觉/内存从静止转入移动的时刻列表。"""
    onset = []
    i = 0
    n = len(rows)
    while i < n:
        if rows[i].get(key) is None:
            i += 1
            continue
        # 往后累计多久不变
        j = i
        while j + 1 < n and rows[j + 1].get(key) == rows[i].get(key):
            j += 1
        if j - i + 1 >= STILL_N and j + 1 < n:
            onset.append((rows[j]["t"], rows[j + 1]["t"], rows[i][key],
                          rows[j + 1][key] - rows[i][key]))
        i = j + 1
    return onset


on_m = find_motion_onset(rows, "mx")
on_v = find_motion_onset(rows, "vx")
print("  内存启动 %d 次，视觉启动 %d 次" % (len(on_m), len(on_v)))
deltas = []
for (t_start, t_move, x0, dx) in on_m:
    # 找最近的一次「视觉 x 也开始变」的时刻
    cand = [vm for (vs, vm, vx0, vdx) in on_v if -0.05 <= (vm - t_move) <= 0.5]
    if cand:
        deltas.append((min(cand) - t_move) * 1000.0)
if deltas:
    print("  匹配 %d 次  中位 %+.0fms  P25 %+.0f  P75 %+.0f"
          % (len(deltas), percentile(deltas, 0.5),
             percentile(deltas, 0.25), percentile(deltas, 0.75)))
    print("  注：视觉 x 有 1 格 16px 量化，起跳阈值本身带来 ±65ms 抖动")
else:
    print("  没有匹配到成对的启动时刻（停顿段太短或视觉量化台阶太大）")

# ------------------------------------------------------------ 静止偏差 vs 位置
still = [r for r in rows if r.get("still") and r.get("dx") is not None]
print("")
print("-- 静止偏差 vs 位置（%d 帧）--" % len(still))
if still:
    xs = [r["mx"] for r in still]
    print("   真值 x 覆盖 %.0f ~ %.0f" % (min(xs), max(xs)))
    n = len(still)
    smx = sum(xs) / n
    sdx = sum(r["dx"] for r in still) / n
    cov = sum((r["mx"] - smx) * (r["dx"] - sdx) for r in still)
    var = sum((r["mx"] - smx) ** 2 for r in still)
    if var > 1e-6:
        a = cov / var
        b = sdx - a * smx
        resid = [r["dx"] - (a * r["mx"] + b) for r in still]
        sd = (sum(x * x for x in resid) / n) ** 0.5
        print("   拟合 dx = %.6f*x %+.2f   比例误差 %.3f%%   残差 sd %.2f px"
              % (a, b, abs(a) * 100.0, sd))
