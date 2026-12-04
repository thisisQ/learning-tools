"""验证：DiscTracker（检测初始化 + 局部 NCC 重捕）在真实抓帧上的四项指标。

判据（四项全过才算通过 —— 2026-12-04 修：旧版 ok 只看了 ①③，group 恒空也印"通过"）
----
1. **候选数**：YOLO 每帧框数中位 >= 5（检测器还看得见 5 个诱饵；不达标说明域差太大）
2. **唯一的真身**：每帧成熟轨迹中位 >= 5（凑得够），且速度 >TRUE_SPEED 的成熟轨迹
   数中位 **恰好 1**（0=真身丢了，>1=背景纹理或假框造出了假动）。
   旧方案 708 帧建 591 条轨迹、成熟中位 2，这项会当场判死
3. **真身输出**：pick_true 命中率 >= 80%，且命中的石盘速度落在 125~220 的比例 >= 70%
4. **诱饵残余速度**：未选中轨迹的石盘速度中位 < 30px/s（确认剥离真的在剥）

用法
----
  python tools/lie_net_check.py --weights logs/lie_runs/lie_synth_v3/weights/best.pt
  python tools/lie_net_check.py --src logs/lie_grab_r2 --ext .png --dt 0.062
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.lie_track import (DECOY_SPEED, MATURE_SEC, TRUE_SPEED, V_MAX, V_MIN,
                            Cand, DiscTracker, pick_true, track_disc_speed)


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_synth_v3/weights/best.pt")
    ap.add_argument("--src", default="logs/lie_grab_r3")
    ap.add_argument("--ext", default=".bmp")
    ap.add_argument("--dt", type=float, default=0.032, help="帧间隔秒；r3 实测 0.032，r2 0.062")
    ap.add_argument("--conf", type=float, default=0.08)
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--targets", type=int, default=6, help="本局目标数（1 真身 + 5 诱饵）")
    a = ap.parse_args(argv)

    from ultralytics import YOLO
    m = YOLO(a.weights)
    files = sorted(glob.glob(os.path.join(a.src, "*" + a.ext)))
    if a.limit:
        files = files[:a.limit]
    if not files:
        raise SystemExit("没有图：%s/*%s" % (a.src, a.ext))

    tr = DiscTracker(dt_hint=a.dt)
    nbox, mature, shift_ok, nfast = [], [], [], []
    got = 0
    spd_hit, spd_other = [], []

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
        s = tr.update(t, frame, cands)
        shift_ok.append(1 if s["shift_ok"] else 0)
        mature.append(s["mature"])
        nfast.append(sum(1 for _tk, v in s["cands"] if v >= TRUE_SPEED))
        hit, scored = pick_true(s)
        hit_tid = hit.tid if hit is not None else None
        if hit is not None:
            got += 1
            spd_hit.append(track_disc_speed(hit))
        for tk, v in scored:
            if tk.tid != hit_tid and v >= 0:
                spd_other.append(v)
        if (i + 1) % 100 == 0:
            print("  %4d/%d  框均 %.1f  轨迹 %d  成熟 %d  真身 %s"
                  % (i + 1, len(files), float(np.mean(nbox)), len(tr.tracks),
                     s["mature"], "-" if hit is None else "tid%d" % hit.tid), flush=True)

    nbox = np.array(nbox)
    warm = int(MATURE_SEC / a.dt) + 2
    made = tr._next_id
    r1 = float(np.median(nbox)) >= 5
    nf = float(np.median(nfast[warm:])) if len(nfast) > warm else 0
    r2 = float(np.median(mature[warm:])) >= 5 and nf == 1.0
    hit_rate = got / len(files)
    inwin = float(np.mean([V_MIN <= v <= V_MAX for v in spd_hit])) if spd_hit else 0.0
    r3 = hit_rate >= 0.80 and inwin >= 0.70
    r4 = bool(spd_other) and float(np.median(spd_other)) < DECOY_SPEED

    print()
    print("帧数 %d（前 %d 帧为成熟期，不计入比例）  背景位移可信 %.0f%%"
          % (len(files), warm, 100.0 * np.mean(shift_ok)))
    print("① 候选数：中位 %.1f  均值 %.2f  >=5 的帧占 %.0f%%   %s"
          % (np.median(nbox), nbox.mean(), 100 * np.mean(nbox >= 5),
             "通过" if r1 else "不过"))
    print("② 唯一真身：每帧成熟 中位 %.0f（门槛 >=5）  速度>%.0f 的轨迹数 中位 %.0f"
          "（门槛 恰好 1）  建过 %d 条  %s"
          % (float(np.median(mature[warm:])) if len(mature) > warm else 0,
             TRUE_SPEED, nf, made, "通过" if r2 else "不过"))
    print("③ 真身输出：%d/%d 帧（%.0f%%，门槛 80%%）  落在 125~220 占 %.0f%%（门槛 70%%）   %s"
          % (got, len(files), 100 * hit_rate, 100 * inwin, "通过" if r3 else "不过"))
    print("④ 诱饵残余速度：%d 个样本  中位 %s（门槛 <%.0f）   %s"
          % (len(spd_other),
             "%.1f" % float(np.median(spd_other)) if spd_other else "无",
             DECOY_SPEED, "通过" if r4 else "不过"))
    print()
    ok = r1 and r2 and r3 and r4
    print("结论：%s" % ("通过" if ok else "未达标（红项见上）"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
