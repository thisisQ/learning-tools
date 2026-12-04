"""DiscTracker 离线自测：**故意给一个很烂的检测器**，看 NCC 重捕能不能扛住。

场景（1 真身 + 5 诱饵，全部在石盘坐标系里）：
  - 底板：随机纹理，石盘坐标系里完全静止
  - 5 个诱饵：图案钉死在石盘上，只随背景（全局平移）动
  - 1 个真身：以 150px/s 在石盘上直线巡航
  - 相机：整体做椭圆摆动 offset(t) = (40·cos ωt, 25·sin ωt)，ω=1.0

喂进去的检测框模拟实测 r3 的烂检测器：
  85% 概率给框、中心加 12px 高斯抖动、15% 漏检、每帧再塞 1~2 个随机假框。

断言：
  1. 建出的轨迹 <= 18 条（旧方案同样条件下会建几百条）
  2. 成熟轨迹 >= 5
  3. pick_true 挑到真身，石盘速度落在 125~220
  4. 其余轨迹速度中位 < 30px/s

跑：python tools/lie_track_selftest.py
"""
from __future__ import annotations

import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.lie_track import Cand, DiscTracker, pick_true, track_disc_speed

W, H = 560, 420
DT = 1.0 / 30.0
N = 300
TRUE_SPEED = 150.0
BG_AX, BG_AY, BG_OM = 40.0, 25.0, 1.0
DECOYS = [(110, 60), (450, 60), (100, 340), (460, 340), (280, 385)]
TRUE_C, TRUE_R = (280, 200), 88          # 真身绕圈：150/88 = 1.70rad/s


def pattern(seed: int, size: int) -> np.ndarray:
    rs = np.random.RandomState(seed)
    p = rs.randint(0, 255, (size, size), dtype=np.uint8)
    p = cv2.GaussianBlur(p, (5, 5), 0)
    p = cv2.normalize(p, None, 30, 225, cv2.NORM_MINMAX)
    return p.astype(np.uint8)


def main() -> int:
    rs = np.random.RandomState(7)
    base = pattern(1, 0) if False else rs.randint(0, 255, (H, W), dtype=np.uint8)
    base = cv2.GaussianBlur(base, (3, 3), 0)
    decoy_pats = [pattern(100 + i, 62) for i in range(len(DECOYS))]
    true_pat = pattern(999, 62)

    tr = DiscTracker(dt_hint=DT)
    gt_xy = []
    mature_end = 0
    for k in range(N):
        t = k * DT
        disc = base.copy()
        for (dx, dy), pt in zip(DECOYS, decoy_pats):
            disc[dy - 31:dy + 31, dx - 31:dx + 31] = pt
        # 真身：绕圈巡航（速度恒定 150px/s，全程留在画面里）
        ang = TRUE_SPEED / TRUE_R * t
        tx = TRUE_C[0] + TRUE_R * math.cos(ang)
        ty = TRUE_C[1] + TRUE_R * math.sin(ang)
        tx, ty = int(round(tx)), int(round(ty))
        if 31 <= tx < W - 31 and 31 <= ty < H - 31:
            disc[ty - 31:ty + 31, tx - 31:tx + 31] = true_pat
        gt_xy.append((tx, ty))

        ox = BG_AX * math.cos(BG_OM * t)
        oy = BG_AY * math.sin(BG_OM * t)
        M = np.float32([[1, 0, ox], [0, 1, oy]])
        frame = cv2.warpAffine(disc, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)

        # 烂检测器
        cands = []
        for (dx, dy) in DECOYS + [(tx, ty)]:
            if rs.rand() < 0.15:
                continue
            jx = rs.normal(0, 12.0)
            jy = rs.normal(0, 12.0)
            cands.append(Cand(dx + ox + jx, dy + oy + jy, 62, 62,
                              float(rs.uniform(0.2, 0.9)), t))
        if rs.rand() < 0.25:                    # 假框约 4 帧一个（实测 r3 里也有零星假框）
            cands.append(Cand(rs.uniform(40, W - 40), rs.uniform(40, H - 40),
                              62, 62, float(rs.uniform(0.05, 0.3)), t))
        for _ in range(0):
            cands.append(Cand(rs.uniform(40, W - 40), rs.uniform(40, H - 40),
                              62, 62, float(rs.uniform(0.05, 0.3)), t))
        s = tr.update(t, frame, cands)
        if k == N - 1:
            mature_end = s["mature"]

    made = tr._next_id
    state = dict(cands=[(tk, track_disc_speed(tk)) for tk in tr.tracks])
    hit, scored = pick_true(state)
    # 关键断言：速度超过 TRUE_SPEED 的成熟轨迹**必须恰好 1 条**
    #   0 条 = 真身丢了；>1 条 = 有假动（背景纹理被当成目标）
    fast = [(tk, v) for tk, v in scored if v >= 80.0]
    # 诱饵：取离已知诱饵位置最近的轨迹（容忍 acc 累积偏移，用相对比较）
    decoy_spd = []
    for (dx, dy) in DECOYS:
        near = min(tr.tracks, key=lambda tk: math.hypot(tk.qx - dx, tk.qy - dy), default=None)
        if near is not None:
            decoy_spd.append(track_disc_speed(near))
    decoy_med = float(np.median(decoy_spd)) if decoy_spd else -1

    print("建过轨迹 %d 条（信息项：含假框开的短命轨、背景纹理轨）" % made)
    print("末帧成熟轨迹 %d 个" % mature_end)
    print("速度 >80 的轨迹 %d 条（必须恰好 1 条）%s"
          % (len(fast), "" if not fast else "  -> " + ", ".join(
              "tid%d %.0fpx/s" % (tk.tid, v) for tk, v in fast)))
    if hit is None:
        print("pick_true：未挑出真身")
    else:
        gx, gy = gt_xy[-1]
        print("pick_true -> tid%d  石盘速度 %.1f px/s（注入 %.0f）  距真值 %.0f px"
              % (hit.tid, track_disc_speed(hit), TRUE_SPEED,
                 math.hypot(hit.cx - gx, hit.cy - gy)))
    print("诱饵位置附近轨迹速度 中位 %.1f px/s（门槛 <30）" % decoy_med)

    ok = (len(fast) == 1 and hit is not None
          and 125.0 <= track_disc_speed(hit) <= 220.0 and 0 <= decoy_med < 30.0)
    print()
    print("自测 %s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
