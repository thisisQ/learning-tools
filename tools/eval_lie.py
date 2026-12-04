"""用真实抓帧评估测谎目标检测器。

【已冻结 2026-12-04】单帧检测真身这条路已被物理量级证伪，本文件不再维护。
真身在单帧里的贡献是一条 3~6px 细亮骨架（max|Δ|=161），和岩石等高线同构；
正样本与负样本同类，数据集怎么加都救不了。见
`tools/probes/probe_lie_signal_budget.py` 的实测数字（子命令 shape）。
后续主线是整周期相减 + 白光起点，本文件仅作历史存档。


为什么必须做这一步
------------------
合成验证集只能证明"在合成域里学得动"。B-0 已实测合成与真实存在域差距
（边界反差仅真图 ~1/3，已按 +5/-10 剖面反标定过一轮），所以真正的判据只有真实帧。

本脚本输出三组量
----------------
1. **定位正确性**：F120 目标在 (98,183)、F223 在 (670,200)，这两帧有确定真值；
2. **检测稳定性**：每帧检出数、置信度分布 —— 掉到 0 的比例就是追踪链路的盲区率；
3. **框抖动**：相邻采样帧的框中心位移分布。目标真实速度 125~220px/s、
   20fps 下每帧 6~11px，所以 >25px 的帧间跳变就是锯齿尖峰
   （教程说 YOLO 框有 45px 单帧锯齿，这里就是要验它是常态还是偶发）。
"""
from __future__ import annotations

import argparse
import glob
import json
import os

import cv2
import numpy as np

# 已知真值（data/fixtures/lie_s2_singleframe_findings_20261203.txt）
TRUTH = {120: (98, 183), 223: (670, 200)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_s2/weights/best.pt")
    ap.add_argument("--src", default="logs/lie_grab_r2")
    ap.add_argument("--step", type=int, default=2, help="采样步长（帧）")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--start", type=int, default=120, help="只评追踪段（帧 120 起）")
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--dump", default="logs/lie_eval.json")
    ap.add_argument("--vis", type=int, default=6, help="导出几张可视化")
    a = ap.parse_args()

    if not os.path.exists(a.weights):
        raise SystemExit("权重不存在：%s（先跑 tools/train_lie.py）" % a.weights)

    from ultralytics import YOLO
    model = YOLO(a.weights)

    frames = sorted(glob.glob(os.path.join(a.src, "g0*.png")))
    idxs = [i for i in range(a.start, len(frames), a.step)]
    print("权重 %s\n帧 %d 张（步长 %d，从 %d 起）" % (a.weights, len(idxs), a.step, a.start))

    rec = []
    vis = []
    for i in idxs:
        img = cv2.imread(frames[i], cv2.IMREAD_COLOR)
        r = model.predict(img, imgsz=a.imgsz, conf=a.conf, verbose=False)[0]
        boxes = r.boxes
        n = 0 if boxes is None else len(boxes)
        if n:
            xyxy = boxes.xyxy.cpu().numpy()
            cf = boxes.conf.cpu().numpy()
            k = int(np.argmax(cf))
            x0, y0, x1, y1 = xyxy[k]
            # 全部候选（不只 argmax）：真值点检要用它算"最近框"，
            # 否则假诱饵分数稍高一点就被误判成"没框到"
            allb = [(float((b[0] + b[2]) / 2), float((b[1] + b[3]) / 2),
                     float(b[2] - b[0]), float(b[3] - b[1]), float(c)) 
                    for b, c in zip(xyxy, cf)]
            rec.append(dict(f=i, n=n, conf=float(cf[k]),
                            cx=float((x0 + x1) / 2), cy=float((y0 + y1) / 2),
                            w=float(x1 - x0), h=float(y1 - y0), all=allb))
            if len(vis) < a.vis:
                vis.append((i, img.copy(), xyxy, cf))
        else:
            rec.append(dict(f=i, n=0, conf=0.0, cx=None, cy=None, w=None, h=None))

    hit = [r for r in rec if r["n"] > 0]
    print("\n[1] 检出率：%d/%d = %.1f%%" % (len(hit), len(rec), 100.0 * len(hit) / max(len(rec), 1)))
    if not hit:
        print("一个框都没出 —— 直接判死，别往下看了")
        return
    ns = [r["n"] for r in rec if r["n"] > 0]
    print("    每帧检出数：p50 %d  p90 %d  max %d（目标只有 1 个，多出来的就是假诱饵）"
          % (np.median(ns), np.percentile(ns, 90), max(ns)))
    cfs = [r["conf"] for r in hit]
    print("    置信度：p10 %.2f  p50 %.2f  p90 %.2f" %
          (np.percentile(cfs, 10), np.median(cfs), np.percentile(cfs, 90)))

    print("\n[2] 已知真值点检（argmax 是「最自信」，不等于真目标）")
    n_in = 0
    for tf, (tx, ty) in TRUTH.items():
        cand = [r for r in hit if abs(r["f"] - tf) <= a.step]
        if not cand:
            print("    F%-4d 真值(%d,%d) -> 无框" % (tf, tx, ty))
            continue
        c = min(cand, key=lambda r: abs(r["f"] - tf))
        err = np.hypot(c["cx"] - tx, c["cy"] - ty)
        # 最近的候选框：决定"第一关有没有漏"，与置信度无关
        near = min(c["all"], key=lambda b: np.hypot(b[0] - tx, b[1] - ty))
        e_near = np.hypot(near[0] - tx, near[1] - ty)
        # 真值点是否落在任一框内（检测意义上算命中）
        inside = [b for b in c["all"]
                  if abs(tx - b[0]) <= b[2] / 2 and abs(ty - b[1]) <= b[3] / 2]
        n_in += 1 if inside else 0
        print("    F%-4d 真值(%3d,%3d)  argmax(%3.0f,%3.0f) 误差 %5.1fpx conf %.2f"
              % (c["f"], tx, ty, c["cx"], c["cy"], err, c["conf"]))
        print("          最近候选(%3.0f,%3.0f) 误差 %5.1fpx conf %.2f  %d 个框  %s"
              % (near[0], near[1], e_near, near[4], c["n"],
                 ("真值落在 %d 个框内" % len(inside)) if inside else "真值不在任何框内"))
    print("    => 真值点被任一框覆盖：%d/%d" % (n_in, len(TRUTH)))

    # 框尺寸
    ws = [r["w"] for r in hit]
    hs = [r["h"] for r in hit]
    print("\n[3] 框尺寸：宽 p50 %.0f (p10 %.0f p90 %.0f)  高 p50 %.0f (p10 %.0f p90 %.0f)"
          % (np.median(ws), np.percentile(ws, 10), np.percentile(ws, 90),
             np.median(hs), np.percentile(hs, 10), np.percentile(hs, 90)))

    # 帧间跳变：只算相邻两个都有框的采样点
    jumps = []
    for p, q in zip(hit, hit[1:]):
        if q["f"] - p["f"] != a.step:
            continue
        d = float(np.hypot(q["cx"] - p["cx"], q["cy"] - p["cy"]))
        jumps.append(d)
    if jumps:
        j = np.array(jumps)
        print("\n[4] 框中心帧间位移（px/2帧，目标理论值 12~22px）")
        print("    p50 %.1f  p75 %.1f  p90 %.1f  p95 %.1f  p99 %.1f  max %.1f"
              % (np.median(j), np.percentile(j, 75), np.percentile(j, 90),
                 np.percentile(j, 95), np.percentile(j, 99), j.max()))
        for thr in (25, 40, 60, 100):
            print("    >%3dpx 占 %.1f%% (%d/%d)" % (thr, 100.0 * (j > thr).mean(), (j > thr).sum(), len(j)))
        print("    => 教程所说 45px 锯齿：" +
              ("是常态，必须上滤波" if np.percentile(j, 90) > 40 else
               "属偶发尖峰，p90 仅 %.0fpx" % np.percentile(j, 90)))

    with open(a.dump, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
    print("\n明细 ->", a.dump)

    # 可视化
    outdir = os.path.join(os.path.dirname(a.dump) or ".", "lie_eval_vis")
    os.makedirs(outdir, exist_ok=True)
    tiles = []
    for (i, img, xyxy, cf) in vis:
        for k in range(len(xyxy)):
            x0, y0, x1, y1 = xyxy[k].astype(int)
            col = (0, 0, 255) if cf[k] == cf.max() else (0, 200, 255)
            cv2.rectangle(img, (x0, y0), (x1, y1), col, 2)
            cv2.putText(img, "%.2f" % cf[k], (x0 + 2, y0 - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
        cv2.putText(img, "F%d n=%d" % (i, len(xyxy)), (6, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(img)
    if tiles:
        g = np.full((tiles[0].shape[0], 6, 3), 255, np.uint8)
        row = []
        for t in tiles[:3]:
            row.append(t)
        for t in tiles[3:6]:
            row.append(t)
        while len(row) < 6:
            row.append(np.zeros_like(tiles[0]))
        r1 = np.hstack([row[0], g, row[1], g, row[2]])
        r2 = np.hstack([row[3], g, row[4], g, row[5]])
        gp = np.full((6, r1.shape[1], 3), 255, np.uint8)
        cv2.imwrite(os.path.join(outdir, "eval_grid.jpg"), np.vstack([r1, gp, r2]),
                    [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        print("可视 ->", os.path.join(outdir, "eval_grid.jpg"))


if __name__ == "__main__":
    main()
