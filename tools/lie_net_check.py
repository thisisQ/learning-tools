"""验证：DiscTracker（检测初始化 + 局部 NCC 重捕）在真实抓帧上的唯一硬指标。

**硬指标只有一条**（2026-12-04 收口）
------------------------------------
③ **真身输出率**：`pick_true` 命中帧占比 >= 80%，且命中的石盘速度落在 125~220 的比例
>= 70%。其余三项降级为日志，不再参与通过判定 —— 它们要么是在验已经冻结的 YOLO 路径
（①候选数、②成熟轨迹数），要么是在验诱饵剥离（④），都不是"能不能用"的决定因素。

若给了 `--ref`（`lie_autobox.py` 产出的 boxes.csv），额外打印**报到点误差**：
逐帧比对本工具的报点与整周期相减给出的离线参考点，统计 <=26px 的帧占比。这只打印
不判定，因为参考轨迹本身是 81% 覆盖率的近似。

原始四项（保留作日志）
----------------------
1. **候选数**：YOLO 每帧框数中位 >= 5（检测器还看得见 5 个诱饵；不达标说明域差太大）
2. **唯一的真身**：每帧成熟轨迹中位 >= 5（凑得够），且速度 >TRUE_SPEED 的成熟轨迹
   数中位 **恰好 1**（0=真身丢了，>1=背景纹理或假框造出了假动）。
3. **真身输出**：见上，唯一的硬指标。
4. **诱饵残余速度**：未选中轨迹的石盘速度中位 < 30px/s（确认剥离真的在剥）

用法
----
  python tools/lie_net_check.py --weights logs/lie_runs/lie_synth_v3/weights/best.pt
  python tools/lie_net_check.py --src logs/lie_grab_r2 --ext .png --dt 0.062
  python tools/lie_net_check.py --ref logs/lie_box_r2/boxes.csv
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.lie_track import (MATURE_SEC, TRUE_SPEED, V_MAX, V_MIN,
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
    ap.add_argument("--ref", default="", help="lie_autobox 的 boxes.csv（只打印报到点误差）")
    a = ap.parse_args(argv)

    ref = {}
    if a.ref and os.path.exists(a.ref):
        with open(a.ref, encoding="utf-8") as f:
            next(f)
            for ln in f:
                c = ln.strip().split(",")
                if len(c) >= 4:
                    ref[int(c[1])] = (float(c[2]), float(c[3]))
        print("参考轨迹 %d 帧（来自 %s）" % (len(ref), a.ref))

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
    errs = []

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
            if i in ref:
                errs.append(float(np.hypot(hit.cx - ref[i][0],
                                           hit.cy - ref[i][1])))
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
    nf = float(np.median(nfast[warm:])) if len(nfast) > warm else 0
    hit_rate = got / len(files)
    inwin = float(np.mean([V_MIN <= v <= V_MAX for v in spd_hit])) if spd_hit else 0.0
    r3 = hit_rate >= 0.80 and inwin >= 0.70

    print()
    print("帧数 %d（前 %d 帧为成熟期，不计入比例）  背景位移可信 %.0f%%"
          % (len(files), warm, 100.0 * np.mean(shift_ok)))
    print("① 候选数：中位 %.1f  均值 %.2f  >=5 的帧占 %.0f%%   （日志）"
          % (np.median(nbox), nbox.mean(), 100 * np.mean(nbox >= 5)))
    print("② 唯一真身：每帧成熟 中位 %.0f  速度>%.0f 的轨迹数 中位 %.0f"
          "  建过 %d 条   （日志）"
          % (float(np.median(mature[warm:])) if len(mature) > warm else 0,
             TRUE_SPEED, nf, made))
    print("③ 真身输出：%d/%d 帧（%.0f%%，门槛 80%%）  落在 125~220 占 %.0f%%（门槛 70%%）   %s  <-- 唯一硬指标"
          % (got, len(files), 100 * hit_rate, 100 * inwin, "通过" if r3 else "不过"))
    print("④ 诱饵残余速度：%d 个样本  中位 %s   （日志）"
          % (len(spd_other),
             "%.1f" % float(np.median(spd_other)) if spd_other else "无"))
    if errs:
        e = np.array(errs)
        print("⑤ 报到点误差：%d 帧  中位 %.1fpx  <=26px 占 %.0f%%   （日志，参考为离线整周期轨迹）"
              % (len(e), float(np.median(e)), 100 * float(np.mean(e <= 26.0))))
    elif a.ref:
        print("⑤ 报到点误差：无可比帧（参考帧号与本序列不对齐）   （日志）")
    print()
    ok = r3
    print("结论：%s" % ("通过" if ok else "未达标（看 ③）"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
