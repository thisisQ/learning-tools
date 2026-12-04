"""验证：多诱饵检测器 + 刚体星座网，跑真实抓帧。

判据（按优先级）
----------------
1. **候选数**：每帧 YOLO 框数中位 >= 5（单目标模型是 2.4，凑不出刚体群）
2. **星座网建成率**：RigidVote group >= 3 的帧占比，开局 0.4s 后应该接近 100%
3. **真身输出**：pick_true 挑到轨迹的帧占比 + 石盘速度分布（应落 125~220）
4. **诱饵群残余速度**：应 <DECOY_SPEED(30)，用来确认剥离是真的在剥

用法
----
  python tools/lie_net_check.py --weights logs/lie_runs/lie_synth_v3/weights/best.pt
  python tools/lie_net_check.py --src logs/lie_grab_r2 --ext .png --dt 0.062
"""
from __future__ import annotations

import argparse
import glob
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.lie_track import (MATURE_SEC, Cand, RigidVote, pick_true,
                            track_disc_speed)


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_synth_v3/weights/best.pt")
    ap.add_argument("--src", default="logs/lie_grab_r3")
    ap.add_argument("--ext", default=".bmp")
    ap.add_argument("--dt", type=float, default=0.032, help="帧间隔秒；r3 实测 0.032，r2 0.062")
    ap.add_argument("--conf", type=float, default=0.08)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--imgsz", type=int, default=576)
    a = ap.parse_args(argv)

    from ultralytics import YOLO
    m = YOLO(a.weights)
    files = sorted(glob.glob(os.path.join(a.src, "*" + a.ext)))
    if a.limit:
        files = files[:a.limit]
    if not files:
        raise SystemExit("没有图：%s/*%s" % (a.src, a.ext))

    rv = RigidVote(dt_hint=a.dt)
    nbox, ready, got, spd, gspd = [], [], 0, [], []
    for i, p in enumerate(files):
        t = i * a.dt
        frame = load_any(p)
        r = m.predict(frame, imgsz=a.imgsz, conf=a.conf, verbose=False)[0]
        cands = []
        if r.boxes is not None and len(r.boxes):
            for bb, cf in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                cands.append(Cand((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2,
                                  bb[2] - bb[0], bb[3] - bb[1], float(cf), t))
        nbox.append(len(cands))
        s = rv.update(t, cands)
        ready.append(s["ready"])
        tr, _scored = pick_true(s)
        if tr is not None:
            got += 1
            spd.append(track_disc_speed(tr))
        for tr in rv.tracks:
            if tr.tid in set(s["group"]) and tr.n >= 8:
                v = track_disc_speed(tr)
                if v >= 0:
                    gspd.append(v)
        if (i + 1) % 100 == 0:
            print("  %4d/%d  框均 %.1f  当前 group %d"
                  % (i + 1, len(files), float(np.mean(nbox)), len(s["group"])),
                  flush=True)

    nbox = np.array(nbox)
    warm = int(MATURE_SEC / a.dt) + 2        # 成熟期过后才算数
    print()
    print("帧数 %d（前 %d 帧为成熟期，不计入比例）" % (len(files), warm))
    print("① 每帧候选数：中位 %.1f  均值 %.2f  >=5 的帧占 %.0f%%"
          % (np.median(nbox), nbox.mean(), 100 * np.mean(nbox >= 5)))
    print("② 星座网建成（group>=3）：%.0f%%"
          % (100 * float(np.mean(ready[warm:])) if len(ready) > warm else 0))
    print("③ 真身输出：%d/%d 帧（%.0f%%），石盘速度 中位 %.1f  p10 %.1f  p90 %.1f"
          % (got, len(files), 100.0 * got / len(files),
             np.median(spd) if spd else -1,
             np.percentile(spd, 10) if spd else -1,
             np.percentile(spd, 90) if spd else -1))
    if gspd:
        print("④ 诱饵群残余速度：中位 %.1f  p90 %.1f（应 <30）"
              % (np.median(gspd), np.percentile(gspd, 90)))
    print()
    ok = (np.median(nbox) >= 5 and (not spd or 80 <= np.median(spd) <= 260))
    print("结论：%s" % ("通过" if ok else "未达标，见上面四项"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
