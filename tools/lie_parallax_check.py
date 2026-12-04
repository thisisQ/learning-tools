"""椭圆公转的正版验收：33fps 相邻帧 -> 位移场 -> 椭圆拟合 -> 剥离。

四步（全部零人工）
------------------
1. **刚性检查**：30 个 48x48 块在相邻帧间的位移 std。刚性平移要求 std≈0。
   必须用相邻帧（33fps 下位移 5px），用 0.6s 间隔的帧会因纹理周期混叠而假阴性。
2. **椭圆拟合**：全段 phaseCorrelate 测瞬时速度 -> 联合拟合
   `vx=−Aω·sin(ωt+φ)`、`vy=Bω·cos(ωt+φ)`，两轴共用 φ/ω（`core.lie_track.EllipseMotion`）。
3. **参数对照**：ω 应该 ≈1.0（spec）、B≈100px（spec bg_ay_uv 0.20）、
   A 落在 140~230（相参只测得到刚性分量，比 spec 的 225 偏小是正常的）。
4. **剥离效果**：把 YOLO 候选框搬到石盘坐标，看速度分布是否出现「一堆≈0 + 少数快」。

用法
----
  python tools/lie_parallax_check.py
  python tools/lie_parallax_check.py --src logs/lie_grab_r3 --ext .bmp
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.lie_track import (Cand, EllipseMotion, ShiftTracker, associate,
                            disc_speed)


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def block_field(ga, gb, s=48, R=40, step=80):
    ds = []
    h, w = ga.shape[:2]
    for y in range(60, h - s - 40, step):
        for x in range(60, w - s - 40, 110):
            tpl = ga[y:y + s, x:x + s]
            x0, y0 = max(0, x - R), max(0, y - R)
            win = gb[y0:y + s + R, x0:x + s + R]
            if win.shape[0] < s + 2 or win.shape[1] < s + 2:
                continue
            r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, ml = cv2.minMaxLoc(r)
            ds.append((ml[0] - (x - x0), ml[1] - (y - y0), mx))
    return ds


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="logs/lie_grab_r3")
    ap.add_argument("--ext", default=".bmp")
    ap.add_argument("--dt", type=float, default=0.0, help="0=自动估")
    ap.add_argument("--cands", default="logs/_probe/r3_cands.json",
                    help="YOLO 候选缓存（可缺省，缺了就只做前 3 步）")
    a = ap.parse_args(argv)

    fs = sorted(f for f in os.listdir(a.src) if f.lower().endswith(a.ext))
    if len(fs) < 30:
        raise SystemExit("帧太少：%d" % len(fs))
    print("数据 %s  %d 帧" % (a.src, len(fs)))

    # --- 1. 刚性检查（相邻帧）---
    print("\n① 相邻帧块位移场（刚性判据）")
    for base in (len(fs) // 8, len(fs) // 2, len(fs) * 7 // 8):
        if base + 1 >= len(fs):
            continue
        ga = cv2.cvtColor(load_any(os.path.join(a.src, fs[base])),
                          cv2.COLOR_BGR2GRAY).astype(np.float32)
        gb = cv2.cvtColor(load_any(os.path.join(a.src, fs[base + 1])),
                          cv2.COLOR_BGR2GRAY).astype(np.float32)
        ds = block_field(ga, gb)
        if not ds:
            continue
        d = np.asarray([(x, y) for x, y, _ in ds], dtype=np.float64)
        m = float(np.median([s for _x, _y, s in ds]))
        print("   %-12s 块%2d  dx %5.1f±%.1f  dy %5.1f±%.1f  峰值中位 %.2f"
              % (fs[base][:10], len(ds), d[:, 0].mean(), d[:, 0].std(),
                 d[:, 1].mean(), d[:, 1].std(), m))

    # --- 2/3. 椭圆拟合 ---
    st = ShiftTracker()
    frames = []
    for f in fs:
        frames.append(load_any(os.path.join(a.src, f)))
    print("\n② 全段位移拟合")
    # 逐帧灌入（dt 未知时先用 0.03，再用拟合出的最佳 dt 复核一遍）
    for dt_hint in ((a.dt,) if a.dt > 0 else (0.03, 0.04, 0.02)):
        st = ShiftTracker()
        em = EllipseMotion(dt_hint=dt_hint)
        vs = []
        st.update(frames[0])
        for i, fr in enumerate(frames[1:], 1):
            (dx, dy), _r, good = st.update(fr)
            if good:
                em.add(i * dt_hint, dx, dy, dt_hint)
                vs.append((dx, dy))
        p = em.fit()
        if p is None:
            continue
        print("   dt=%.3f -> ω=%.3f  A=%.1f px  B=%.1f px  φ=%.2f  rms=%.2f px/帧"
              % (dt_hint, p.omega, p.ax, p.ay, p.phi, p.rms * dt_hint))
        if p.omega > 0.99 and p.omega < 1.01:
            break
    print("   对照 spec：ω≈1.00 / B≈100px；A 实测 140~230 都算正常（相参只测刚性分量）")

    # --- 4. 剥离效果 ---
    if not (a.cands and os.path.exists(a.cands)):
        print("\n④ 跳过：没有候选缓存（先跑 YOLO 落一份 cands.json）")
        return 0
    cands = json.load(open(a.cands, encoding="utf-8"))
    off = len(fs) - len(cands)
    per = [[Cand(x[0], x[1], x[2], x[3], x[4], (off + i) * dt_hint)
            for x in cs] for i, cs in enumerate(cands)]
    chains = associate(per, dts=[dt_hint] * (len(per) - 1), min_len=10, top_k=8)
    print("\n④ 剥离后：链长 / 屏幕速度 / 石盘速度")
    speeds = []
    for ch in chains:
        n = len(ch)
        scr = sum(math.hypot(ch[k].cx - ch[k - 1].cx, ch[k].cy - ch[k - 1].cy)
                  for k in range(1, n)) / ((n - 1) * dt_hint)
        spd = disc_speed(ch, em)
        speeds.append(spd)
        print("   %3d 帧   %6.1f   %6.1f" % (n, scr, spd))
    print("\n注意：链只有 0.3~1s 时无法判断「是否随背景摆」（一个周期要 6.3s），"
          "\n      这一步只能看趋势；真正判真需要稳定长链（先解决检测断续）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
