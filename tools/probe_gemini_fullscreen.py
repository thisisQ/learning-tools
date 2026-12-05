"""只读探针：把实测录像还原成"真实整屏输入"再喂第三方 tracker。

之前直接在 750x500 的 arena 裁剪图上跑，会走它 `w<1000` 的硬编码分支
（ROI=(15,50,720,450)），白白绕过它的全屏白形状初检与多分辨率 ROI 推导。
这里按实机真实位置贴回两张画布：
  A) 1372x797 —— 真实游戏窗口尺寸，arena 位于 (309,147)，与抓屏口径一致
  B) 1920x1080 —— README 主打的 1080p，arena 等比放大 1.4x 后位于 (433,206)
真值同步平移/缩放，误差口径与前面几版保持一致。
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import cv2
import numpy as np

DEFAULT_ROOT = r"C:/Users/43432/Downloads/liedetect_gemini_0908_ROI蓝框标注/liedetect_gemini"


def build(frame, mode):
    """返回 (画布, 偏移x, 偏移y, 缩放)"""
    if mode == "win":
        canvas = np.zeros((797, 1372, 3), np.uint8)
        canvas[147:647, 309:1059] = frame
        return canvas, 309.0, 147.0, 1.0
    if mode == "hd":
        s = 1.4
        big = cv2.resize(frame, (int(750 * s), int(500 * s)), interpolation=cv2.INTER_LINEAR)
        canvas = np.zeros((1080, 1920, 3), np.uint8)
        canvas[206:206 + big.shape[0], 433:433 + big.shape[1]] = big
        return canvas, 433.0, 206.0, s
    raise ValueError(mode)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gemini-root", default=DEFAULT_ROOT)
    ap.add_argument("--avi", default="logs/rec_success/frames.avi")
    ap.add_argument("--gt", default="logs/rec_success/judge_cross_1544_3004.npy")
    ap.add_argument("--offset", type=int, default=1544)
    ap.add_argument("--modes", default="win,hd")
    ap.add_argument("--dump", default="logs/_gemini_viz")
    a = ap.parse_args()

    sys.path.insert(0, str(Path(a.gemini_root)))
    from tracker.realtime_tracker import CausalShapeTracker  # noqa: E402

    gt = np.load(a.gt)
    flags = gt[:, 0] > 0

    for mode in a.modes.split(","):
        cap = cv2.VideoCapture(a.avi)
        cap.set(cv2.CAP_PROP_POS_FRAMES, a.offset)
        trk = CausalShapeTracker()
        errs, rois, inits, confs, costs, frames_dump = [], [], [], [], [], []
        first_roi = None
        v = a.offset
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            gi = v - a.offset
            if gi >= len(gt):
                break
            canvas, ox, oy, s = build(frame, mode)
            t0 = cv2.getTickCount()
            r = trk.update(canvas)
            costs.append((cv2.getTickCount() - t0) / cv2.getTickFrequency() * 1000.0)
            if first_roi is None and trk.dialog_roi is not None:
                first_roi = trk.dialog_roi
            if flags[gi]:
                gx = float(gt[gi, 1]) * s + ox
                gy = float(gt[gi, 2]) * s + oy
                if a.dump and len(errs) in (0, 300, 700, 1261):
                    vis = canvas.copy()
                    if trk.dialog_roi:
                        x0, y0, w0, h0 = trk.dialog_roi
                        cv2.rectangle(vis, (x0, y0), (x0 + w0, y0 + h0), (255, 140, 0), 2)
                    cv2.drawMarker(vis, (int(gx), int(gy)), (0, 255, 255), cv2.MARKER_CROSS, 30, 2)
                    cv2.circle(vis, (int(gx), int(gy)), int(50 * s), (0, 255, 255), 1)
                    cv2.circle(vis, (int(r.x), int(r.y)), int(22 * s), (0, 0, 255), 2)
                    cv2.drawMarker(vis, (int(r.x), int(r.y)), (0, 0, 255), cv2.MARKER_CROSS, 20, 2)
                    err_now = math.hypot(r.x - gx, r.y - gy) / s
                    cv2.putText(vis, "err %.1fpx  conf %.2f  f%d" % (err_now, r.confidence, v),
                                (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                                (0, 0, 255) if err_now > 50 else (0, 200, 0), 2)
                    Path(a.dump).mkdir(parents=True, exist_ok=True)
                    out = Path(a.dump) / ("full_%s_%03d.png" % (mode, len(errs)))
                    cv2.imwrite(str(out), vis)
                    frames_dump.append(str(out))
                errs.append(math.hypot(r.x - gx, r.y - gy) / s)   # 折回 750x500 口径
                inits.append(r.initialized)
                confs.append(r.confidence)
                rois.append(trk.dialog_roi)
            v += 1
        cap.release()

        e = np.asarray(errs, np.float64)
        print("\n=== mode=%s 输入 %s | ROI 首帧 %s | n=%d"
              % (mode, canvas.shape[1::-1], first_roi, len(e)))
        print("    within50 %.1f%% | within80 %.1f%% | median %.1fpx | mean %.1f | max %.1f"
              % (100.0 * (e <= 50).mean(), 100.0 * (e <= 80).mean(),
                 np.median(e), e.mean(), e.max()))
        print("    initialized %.1f%% | conf median %.3f | 耗时 median %.2fms p95 %.2fms"
              % (100.0 * np.mean(inits), float(np.median(confs)),
                 float(np.median(costs)), float(np.percentile(costs, 95))))
        # ROI 是否全程稳定
        uniq = {}
        for rr in rois:
            uniq[str(rr)] = uniq.get(str(rr), 0) + 1
        print("    ROI 变化 %d 种：%s" % (len(uniq), sorted(uniq.items(), key=lambda kv: -kv[1])[:3]))

        # 误差模长直方图（自检：是否被某几何常量限死）
        hist, edges = np.histogram(e, bins=[0, 10, 20, 30, 40, 50, 60, 80, 120, 200, 400])
        print("    模长直方图: " + "  ".join("%d-%d:%d" % (edges[i], edges[i + 1], hist[i])
                                            for i in range(len(hist)) if hist[i]))


if __name__ == "__main__":
    main()
