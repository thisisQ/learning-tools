"""验收 A：真实「倒计时段」的误检——模型到底框的是白形还是数字。

为什么单拎出一段
----------------
v1 在真实 COUNT 帧上把倒计时数字（浅蓝发光 "2"/"开始"，49x78 @ (348,81)）
框成目标，白光剪影反而没框。训练集里从没见过数字，所以这不是训练不够，
是数据缺口。v2 把 1056 张真机倒计时帧按白光剪影自动出框混进去了，
这一支脚本就是看缺口补上没有。

判据（零人工，白光连通域是真值）
------------------------------
* 有白光的帧（th=240 最大连通域，面积 >= 3000）：
    - HIT   最高分框中心落在白光框内（容差 0.6 x 长边）
    - DIGIT 最高分框在白光框外，且明显偏上（屏幕 y < 180）—— 数字/文字区
    - MISS  其它
* 无白光的帧（追踪段）：只报检出率，不做真假判断（真值只有 2 个点）。

用法
----
  python tools/eval_lie_count.py --weights logs/lie_runs/lie_synth_v2/weights/best.pt
  python tools/eval_lie_count.py --src logs/lie_grab_r3 --ext .bmp
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

WHITE_TH = 240
WHITE_MIN_AREA = 3000
DIGIT_Y = 180          # 数字/「开始」文字的垂直范围（实测 y 40~175）


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def white_box(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = (g > WHITE_TH).astype(np.uint8)
    n, _l, st, _c = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4]))
    if st[k, 4] < WHITE_MIN_AREA:
        return None
    return tuple(int(v) for v in st[k][:4])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="logs/lie_runs/lie_synth_v2/weights/best.pt")
    ap.add_argument("--src", default="logs/lie_grab_r2")
    ap.add_argument("--ext", default=".png")
    ap.add_argument("--conf", type=float, default=0.15)
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)

    if not os.path.exists(a.weights):
        raise SystemExit("权重不存在：%s" % a.weights)
    from ultralytics import YOLO
    m = YOLO(a.weights)

    fs = sorted(f for f in os.listdir(a.src) if f.lower().endswith(a.ext))
    if a.limit:
        fs = fs[:a.limit]
    print("权重 %s\n帧 %d 张  conf %.2f" % (a.weights, len(fs), a.conf))

    n_white = hit = digit = miss = n_none = det_none = 0
    digit_conf, hit_conf = [], []
    for f in fs:
        img = load_any(os.path.join(a.src, f))
        if img is None:
            continue
        wb = white_box(img)
        r = m.predict(img, imgsz=a.imgsz, conf=a.conf, verbose=False)[0]
        boxes = r.boxes
        top = None
        if boxes is not None and len(boxes):
            j = int(boxes.conf.argmax())
            x0, y0, x1, y1 = (float(v) for v in boxes.xyxy[j])
            top = ((x0 + x1) / 2, (y0 + y1) / 2, float(boxes.conf[j]))
        if wb is None:
            n_none += 1
            det_none += 0 if top is None else 1
            continue
        n_white += 1
        if top is None:
            miss += 1
            continue
        cx, cy, cf = top
        wx, wy, ww, wh = wb
        tol = 0.6 * max(ww, wh)
        d = np.hypot(cx - (wx + ww / 2), cy - (wy + wh / 2))
        if d <= tol:
            hit += 1
            hit_conf.append(cf)
        elif cy < DIGIT_Y:
            digit += 1
            digit_conf.append(cf)
        else:
            miss += 1

    print("\n[有白光] %d 帧" % n_white)
    if n_white:
        print("  框到白形(HIT)  : %4d  %5.1f%%   平均 conf %.2f"
              % (hit, 100.0 * hit / n_white, np.mean(hit_conf) if hit_conf else 0))
        print("  框到数字(DIGIT): %4d  %5.1f%%   平均 conf %.2f"
              % (digit, 100.0 * digit / n_white, np.mean(digit_conf) if digit_conf else 0))
        print("  没框准(MISS)   : %4d  %5.1f%%" % (miss, 100.0 * miss / n_white))
    print("\n[无白光/追踪段] %d 帧，有检出 %d (%.1f%%)"
          % (n_none, det_none, 100.0 * det_none / max(n_none, 1)))
    if n_white:
        print("\n判定：%s" % ("PASS —— 数字误检基本消除"
                            if 100.0 * digit / n_white <= 8.0 else
                            "FAIL —— 还在框数字，继续补真机帧或加数字负样本"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
