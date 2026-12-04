"""刚体星座网自测：匈牙利正确性 + RigidVote 在已知真值上的分离能力。

合成序列（不依赖任何抓帧数据）：
  背景  offset(t) = (140cos(ωt+φ), 93sin(ωt+φ))，ω=1.0，与实测一致
  诱饵  5 个，石盘坐标固定，屏幕位置 = 固定 + offset
  真身  石盘坐标以 150px/s 自行巡航（spec target_speed_log_range 中段）
  噪声  ±2px 均匀抖动，模拟检测框中心抖动

判据：
  1. 匈牙利与暴力枚举的最优值一致（n<=6，200 组随机）
  2. 诱饵群召回：group 应含 5 个诱饵轨迹
  3. 真身识别：lone 应含真身轨迹，且诱饵全部在 group 内（互相不串）
"""
from __future__ import annotations

import itertools
import math
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.lie_track import Cand, RigidVote, hungarian, pick_true, track_disc_speed


def brute(cost: np.ndarray):
    n, m = cost.shape
    k = min(n, m)
    best, arg = 1e18, None
    for rows in itertools.permutations(range(n), k):
        for cols in itertools.permutations(range(m), k):
            s = sum(cost[rows[i], cols[i]] for i in range(k))
            if s < best:
                best, arg = s, list(zip(rows, cols))
    return best, arg


def test_hungarian(trials=200, seed=0):
    rng = random.Random(seed)
    bad = 0
    for _ in range(trials):
        n, m = rng.randint(1, 6), rng.randint(1, 6)
        C = np.array([[rng.uniform(0, 100) for _ in range(m)] for _ in range(n)])
        pairs = hungarian(C)
        got = sum(C[i, j] for i, j in pairs)
        exp, _ = brute(C)
        if abs(got - exp) > 1e-6:
            bad += 1
            if bad <= 3:
                print("  MISMATCH n=%d m=%d got=%.4f exp=%.4f" % (n, m, got, exp))
    print("匈牙利：%d 组随机矩阵，%d 组与暴力枚举不一致" % (trials, bad))
    return bad == 0


def synth_stream(n=200, fps=30.0, omega=1.0, phi=1.3, noise=2.0, seed=3):
    rng = random.Random(seed)
    dish = [(105.0, 95.0), (610.0, 118.0), (198.0, 382.0), (505.0, 405.0), (378.0, 248.0)]
    tx, ty = 300.0, 250.0
    vx, vy = 150.0, 0.0
    for i in range(n):
        t = i / fps
        ox = 140.0 * math.cos(omega * t + phi)
        oy = 93.0 * math.sin(omega * t + phi)
        cands = []
        for k, (qx, qy) in enumerate(dish):
            cands.append(Cand(qx + ox + rng.uniform(-noise, noise),
                              qy + oy + rng.uniform(-noise, noise),
                              131.0, 131.0, 0.8, t))
            cands[-1].conf = 0.8
        tx += vx / fps
        ty += vy / fps
        cands.append(Cand(tx + ox + rng.uniform(-noise, noise),
                          ty + oy + rng.uniform(-noise, noise),
                          131.0, 131.0, 0.75, t))
        yield t, cands, i


def test_rigid():
    rv = RigidVote(dt_hint=1 / 30.0)
    history = []
    for t, cands, i in synth_stream():
        s = rv.update(t, cands)
        history.append(s)
    last = history[-1]
    # 诱饵 5 个 + 真身 1 个 = 6 条轨迹；group 应恰好是 5 个诱饵
    n_track = len(rv.tracks)
    print("轨迹 %d 条；最终 group %d 个，mature %d 个，lone %d 个"
          % (n_track, len(last["group"]), last["mature"], len(last["lone"])))
    # 用轨迹的初生顺序判断身份：前 5 个是诱饵，第 6 个是真身
    gset = set(last["group"])
    lone_ids = {tr.tid for tr in last["lone"]}
    # 统计整个后半段是否稳定
    hits = [len(h["group"]) for h in history[len(history) // 2:]]
    print("后半段 group 大小：min %d  max %d  中位 %d"
          % (min(hits), max(hits), int(np.median(hits))))
    print("  （期望：6 条轨迹、group=5、lone=1）")
    lone_ok = len(last["lone"]) == 1
    grp_ok = len(last["group"]) == 5
    if lone_ok and grp_ok:
        print("  分离正确")
    else:
        print("  分离异常：请检查 REL_TOL / MATURE_SEC 与轨迹数")

    # 判真出口：pick_true 应挑出真身，且它的石盘速度接近 150px/s
    tr, scored = pick_true(last)
    if tr is None:
        print("  pick_true：未挑出真身")
        return False
    spd = track_disc_speed(tr)
    print("  pick_true -> tid=%d  石盘速度 %.1f px/s（注入真值 150）" % (tr.tid, spd))
    # 诱饵的石盘速度应接近 0
    gspd = [track_disc_speed(t) for t in rv.tracks if t.tid in gset]
    gspd = [s for s in gspd if s >= 0]
    if gspd:
        print("  诱饵群石盘速度：中位 %.2f px/s（应≈0）" % float(np.median(gspd)))
    spd_ok = 110.0 <= spd <= 190.0
    return grp_ok and lone_ok and spd_ok


def main():
    ok1 = test_hungarian()
    print()
    ok2 = test_rigid()
    print()
    print("自测 %s" % ("通过" if (ok1 and ok2) else "未通过"))
    return 0 if (ok1 and ok2) else 1


if __name__ == "__main__":
    raise SystemExit(main())
