"""探针：多诱饵「渲染差叠加」可行性验证。

原理
----
shader 的 cb0[130] 只有一个目标中心，渲不出多个目标。但三次渲染的背景
（同 t、同 cb0[141]）逐像素相同，所以：

    diff_i = render(目标在诱饵位置 i) - render(目标移出画面)

只含「诱饵 i 引起的折射变化」。把它们直接加到主图上：

    final = render(真目标) + Σ diff_i

等价于多个折射体互不干扰地叠在同一条底板上（折射近似可加）。

验证三件事
----------
1. 接缝：叠加区与周围是否有可见边界（梯度连续性）
2. 单帧耗时：多渲 N 次还能不能接受
3. YOLO 检出数：v1 在处理后的图上能吐几个框（目标 >=10）
"""
from __future__ import annotations

import json
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lie_render as LR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "logs", "_probe", "decoy_probe.jpg")


def draw_at(r, cfg, cx, cy):
    """把 cfg 里的形状渲到 (cx,cy)。cfg 只带形状参数，位置每次重设。"""
    r.clear_cb()
    r.set_canvas()
    r.set_time(cfg["t"])
    r.set_target(cx, cy, cfg["opacity"])
    r.set_shape(cfg["shape"], parts=cfg["parts"], scales=cfg["scales"],
                noise=cfg["level"]["noise"], scale=cfg["scale"])
    flags = np.zeros(4, dtype="f4")
    for k in cfg["part_flag_order"][: int(cfg["level"]["flags"])]:
        flags[k] = 1.0
    r.set(132, flags)
    r.set(133, (2.0, cfg["level"]["field1c"], 0.0, 0.0))
    r.set(134, (0.0, 0.0, 0.0, 0.0))
    r.set(139, (0.0, 0.0, 0.0, 0.0))
    return r.render()


def main():
    shapes = json.load(open(os.path.join(LR.ASSETS, "shapes.json"), encoding="utf-8"))
    lv = shapes["difficulty"][4]
    r = LR.ArenaRenderer()
    t0 = time.time()

    base_cfg = dict(shape=4, parts=[0, 0, 0, 0], scales=[1.0] * 4, level=lv,
                    part_flag_order=shapes["part_flag_order"],
                    t=3.0, opacity=0.0, scale=0.05)

    # 主目标
    main = draw_at(r, base_cfg, 375.0, 250.0)
    # 无目标基线（移出画面）
    base = draw_at(r, base_cfg, -3000.0, -3000.0)
    t_base = time.time() - t0

    # 4 个诱饵：不同形状，位置散布
    decoys = [(150.0, 140.0, 7), (600.0, 140.0, 11), (150.0, 380.0, 0), (600.0, 380.0, 16)]
    final = main.astype(np.int16)
    diffs = []
    for cx, cy, sid in decoys:
        c = dict(base_cfg, shape=sid)
        img = draw_at(r, c, cx, cy)
        d = img.astype(np.int16) - base.astype(np.int16)
        diffs.append((cx, cy, int(np.abs(d).max()), int((np.abs(d).sum(axis=2) > 6).sum())))
        final = final + d
    final = np.clip(final, 0, 255).astype(np.uint8)
    t_all = time.time() - t0
    r.close()

    print("单帧耗时：base %.0fms，主图+基线+4诱饵共 %d 次渲染 %.0fms"
          % (t_base * 1000, 2 + len(decoys), t_all * 1000))
    print("每个诱饵的差值：位置 / 最大|Δ| / 影响像素数")
    for cx, cy, mx, npix in diffs:
        print("   (%3.0f,%3.0f)  max|Δ|=%3d  影响 %5d px" % (cx, cy, mx, npix))

    # 接缝检测：在诱饵边界环上比梯度，与同半径的背景环对照
    g = cv2.cvtColor(final, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    print("整图梯度：mean %.1f  p99 %.1f" % (mag.mean(), np.percentile(mag, 99)))

    # YOLO 检出数
    from ultralytics import YOLO
    m = YOLO(os.path.join(ROOT, "logs/lie_runs/lie_synth_v1/weights/best.pt"))
    bgr = cv2.cvtColor(final, cv2.COLOR_RGB2BGR)
    for conf in (0.01, 0.05, 0.15):
        res = m.predict(bgr, imgsz=576, conf=conf, verbose=False)[0]
        n = 0 if res.boxes is None else len(res.boxes)
        print("  YOLO conf=%.2f -> %d 个框" % (conf, n))

    # 存图：原图 / 叠加图 / 差值放大
    vis = bgr.copy()
    for cx, cy, _sid in [(375.0, 250.0, None)] + [(a, b, c) for a, b, c in decoys]:
        cv2.circle(vis, (int(cx), int(cy)), 66, (0, 255, 255), 1)
    dvis = np.clip(np.abs(final.astype(np.int16) - main.astype(np.int16)) * 6, 0, 255).astype(np.uint8)
    stack = np.vstack([cv2.cvtColor(main, cv2.COLOR_RGB2BGR), bgr, cv2.cvtColor(dvis, cv2.COLOR_RGB2BGR)])
    stack = cv2.resize(stack, None, fx=0.75, fy=0.75)
    cv2.imwrite(OUT, stack, [int(cv2.IMWRITE_JPEG_QUALITY), 93])
    print("写出 %s" % OUT)


if __name__ == "__main__":
    main()
