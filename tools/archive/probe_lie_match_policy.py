"""诊断 6：591 条轨迹 / 708 帧，怀疑「宽限期残留轨迹抢走候选」导致全盘抖动。

对照三种匹配策略（全部在同一个 YOLO 输出流上跑，不碰 core）：
  V1 现状      ：live = 6 帧内更新过的轨迹，全部参与匈牙利（stale 的速度外推可能抢框）
  V2 新鲜优先  ：只有「上一帧刚更新」的轨迹参与匹配，stale 完全不竞争
  V3 丢帧即删  ：miss 一次就删（最保守）

指标：创建轨迹数 / 每帧存活数 / 平均寿命 / 成熟数 / 全局位移补偿后的石盘速度分布。
"""
from __future__ import annotations

import glob
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from core.lie import align_residual
from core.lie_track import MATURE_SEC, Cand
from probe_lie_common import REL_TOL, ScreenTracker as RigidVote


def load_any(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


class T:
    __slots__ = ("tid", "cx", "cy", "w", "h", "t0", "tl", "n", "hist")

    def __init__(self, tid, c, t):
        self.tid, self.cx, self.cy, self.w, self.h = tid, c.cx, c.cy, c.w, c.h
        self.t0 = self.tl = t
        self.n = 1
        self.hist = [(t, c.cx, c.cy)]


class Tracker:
    def __init__(self, dt=0.032, gate=55.0, mode="stale", max_miss=5):
        self.dt, self.gate, self.mode, self.max_miss = dt, gate, mode, max_miss
        self.tracks, self.nid = [], 0

    def update(self, t, cands):
        if self.mode == "drop":
            live = [tr for tr in self.tracks if abs(tr.tl - t + self.dt) < 1e-6]
        elif self.mode == "fresh":
            live = [tr for tr in self.tracks if t - tr.tl <= self.dt * (self.max_miss + 1)]
            live = [tr for tr in live]
        else:
            live = [tr for tr in self.tracks if t - tr.tl <= self.dt * (self.max_miss + 1)]
        if not cands:
            self.tracks = live
            return
        if not live:
            self.tracks = [self._new(t, c) for c in cands]
            return
        fresh = [tr for tr in live if abs(tr.tl - (t - self.dt)) < 1e-6]
        # V2：只有 fresh 参与竞争；stale 先留着，等本帧没被认领的候选去当新轨迹
        pool = fresh if (self.mode == "fresh" and fresh) else live
        C = np.full((len(pool), len(cands)), 1e6)
        for i, tr in enumerate(pool):
            gap = t - tr.tl
            px, py = tr.cx + (tr.hist[-1][1] - tr.hist[-2][1]) / self.dt * gap if len(tr.hist) >= 2 else tr.cx, tr.cy
            if len(tr.hist) >= 2:
                py = tr.cy + (tr.hist[-1][2] - tr.hist[-2][2]) / self.dt * gap
            for j, c in enumerate(cands):
                d = math.hypot(c.cx - px, c.cy - py)
                if d <= self.gate:
                    C[i, j] = d
        hit_j = set()
        for i, j in hungarian(C):
            if C[i, j] >= 1e5:
                continue
            tr = pool[i]
            tr.cx, tr.cy, tr.w, tr.h = cands[j].cx, cands[j].cy, cands[j].w, cands[j].h
            tr.tl = t
            tr.n += 1
            tr.hist.append((t, tr.cx, tr.cy))
            if len(tr.hist) > 26:
                tr.hist.pop(0)
            hit_j.add(j)
        keep = list(live)
        for j, c in enumerate(cands):
            if j not in hit_j:
                keep.append(self._new(t, c))
        # 清掉超龄
        self.tracks = [tr for tr in keep if t - tr.tl <= self.dt * (self.max_miss + 1)]

    def _new(self, t, c):
        tr = T(self.nid, c, t)
        self.nid += 1
        return tr


def main():
    from ultralytics import YOLO

    wp = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_runs/lie_synth_v3/weights/best.pt"
    src = sys.argv[2] if len(sys.argv) > 2 else "logs/lie_grab_r3"
    dt, imgsz, conf = 0.032, 576, 0.08
    m = YOLO(wp)
    files = sorted(glob.glob(os.path.join(src, "*.bmp")))

    trs = {k: Tracker(dt=dt, mode=k) for k in ("stale", "fresh", "drop")}
    acc_x = acc_y = 0.0
    ACC = []
    prev = None
    alive = {k: [] for k in trs}
    mature = {k: [] for k in trs}

    for i, p in enumerate(files):
        t = i * dt
        frame = load_any(p)
        if prev is not None:
            r = align_residual(prev, frame, bottom_exclude=0)
            acc_x += r.dx
            acc_y += r.dy
        prev = frame
        ACC.append((acc_x, acc_y))
        r0 = m.predict(frame, imgsz=imgsz, conf=conf, verbose=False)[0]
        cands = []
        if r0.boxes is not None and len(r0.boxes):
            for bb, cf in zip(r0.boxes.xyxy.tolist(), r0.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
        for k, tk in trs.items():
            tk.update(t, cands)
            if i > 42 and i % 20 == 0:
                alive[k].append(len(tk.tracks))
                mature[k].append(sum(1 for tr in tk.tracks if t - tr.t0 >= MATURE_SEC))

    print("帧 %d，同时 5 个框/帧左右" % len(files))
    print()
    for k in ("stale", "fresh", "drop"):
        tk = trs[k]
        # 用最终存活轨迹算石盘速度（减全局位移）
        sp = []
        for tr in tk.tracks:
            if len(tr.hist) < 12:
                continue
            h = tr.hist
            idx = [int(round(pt[0] / dt)) for pt in h]
            x = np.array([pt[1] for pt in h]) - np.array([ACC[j][0] for j in idx])
            y = np.array([pt[2] for pt in h]) - np.array([ACC[j][1] for j in idx])
            tt = np.array([pt[0] for pt in h])
            A = np.stack([tt, np.ones(len(tt))], 1)
            vx = np.linalg.lstsq(A, x, rcond=None)[0][0]
            vy = np.linalg.lstsq(A, y, rcond=None)[0][0]
            sp.append(math.hypot(vx, vy))
        sp = sorted(sp, reverse=True)
        print("%-6s 建过 %4d 条  每帧存活 中位 %2.0f  成熟 中位 %.1f  末帧存活 %2d"
              % (k, tk.nid, np.median(alive[k]) if alive[k] else 0,
                 np.median(mature[k]) if mature[k] else 0, len(tk.tracks)))
        print("       石盘速度(>12帧的轨迹) %s" % (["%.0f" % v for v in sp[:8]] or "无"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
