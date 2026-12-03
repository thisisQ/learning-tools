# 【探针】S2 零成本判定 1/2：单帧可检测性 + 假诱饵外观同型性
#
# 背景：三周期基准法已确定 r2 局 g0223 的真目标在 (670,200) 附近（80x55px），
#       并确认有 1306/1537 位置的背景在两周期后 NCC=1.000（= 假诱饵随背景刚体运动）。
#
# 本脚本只做两件事，不做任何判据设计：
#   判定 1：把 (670,200) 在帧 120(净背景) / 223(含目标) / 327(背景回归) 的同一块裁出来放大，
#           人眼/视觉模型直接判断「单帧里那圈折射折线到底能不能认出来」。
#   判定 2：全帧出图 + 网格 + 标出真目标，让视觉模型列出画面里所有「长得像」的轮廓，
#           若假诱饵与真目标单帧同型 → 路线 2（单帧 YOLO 直接出真身）死心。
#
# 用法：python data/fixtures/lie_probes_20261203/_s2_single_frame.py
import os
import sys

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
F_CLEAN, F_TARGET, F_BACK = 120, 223, 327
CX, CY, HALF = 670, 200, 75      # 真目标中心（r2/g0223 实测）
ZOOM = 4


def load(i):
    p = os.path.join(R2, "g%04d.png" % i)
    im = cv2.imread(p)
    if im is None:
        sys.exit("缺帧: %s" % p)
    return im


def crop(im, cx=CX, cy=CY, half=HALF):
    h, w = im.shape[:2]
    x0 = max(0, min(w - 2 * half, cx - half))
    y0 = max(0, min(h - 2 * half, cy - half))
    return im[y0:y0 + 2 * half, x0:x0 + 2 * half].copy(), (x0, y0)


def zoom_up(im):
    return cv2.resize(im, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC)


def label(im, text):
    out = im.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1] - 1, 28), (0, 0, 0), -1)
    cv2.putText(out, text, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.62,
                (0, 255, 255), 1, cv2.LINE_AA)
    return out


def crosshair(im, color=(0, 0, 255)):
    """在放大图上标出目标中心（用于确认 crop 是否真的对准）。"""
    out = im.copy()
    h, w = out.shape[:2]
    cx, cy = w // 2, h // 2
    for d in (-1, 1):
        cv2.line(out, (cx + d * 26, cy), (cx + d * 10, cy), color, 1, cv2.LINE_AA)
        cv2.line(out, (cx, cy + d * 26), (cx, cy + d * 10), color, 1, cv2.LINE_AA)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    clean, tgt, back = load(F_CLEAN), load(F_TARGET), load(F_BACK)

    panels = []
    for name, im, tag in (("120", clean, "F120 CLEAN BG"),
                          ("223", tgt, "F223 WITH TARGET"),
                          ("327", back, "F327 BG RETURN")):
        c, (x0, y0) = crop(im)
        z = zoom_up(c)
        cv2.imwrite(os.path.join(OUT, "s2_crop_%s.png" % name), z)
        panels.append(label(z, "%s  crop(%d,%d) %dx%d  x%d" % (tag, x0, y0, 2 * HALF, 2 * HALF, ZOOM)))

    tri = np.hstack(panels)
    cv2.imwrite(os.path.join(OUT, "s2_crop_triptych.png"), tri)
    print("写出 %s/s2_crop_triptych.png  %s" % (OUT, tri.shape))

    # 十字标记版（单张，方便确认中心是否落在轮廓里）
    c, _ = crop(tgt)
    cv2.imwrite(os.path.join(OUT, "s2_crop_223_cross.png"), crosshair(zoom_up(c)))
    print("写出 %s/s2_crop_223_cross.png" % OUT)

    # 全帧 + 网格 + 真目标框，供视觉模型列候选
    full = tgt.copy()
    h, w = full.shape[:2]
    for x in range(0, w, 50):
        cv2.line(full, (x, 0), (x, h), (0, 120, 0), 1)
        if x % 100 == 0:
            cv2.putText(full, str(x), (x + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (0, 255, 0), 1)
    for y in range(0, h, 50):
        cv2.line(full, (0, y), (w, y), (0, 120, 0), 1)
        if y % 100 == 0:
            cv2.putText(full, str(y), (2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (0, 255, 0), 1)
    cv2.rectangle(full, (CX - 42, CY - 30), (CX + 42, CY + 30), (0, 0, 255), 2)
    cv2.imwrite(os.path.join(OUT, "s2_full_223_grid.png"), full)
    print("写出 %s/s2_full_223_grid.png  %s" % (OUT, full.shape))

    # 同一位置三帧的像素统计（只做描述，不做判据）
    print("\n同一 crop 三帧的描述性统计：")
    for name, im in (("F120", clean), ("F223", tgt), ("F327", back)):
        c, _ = crop(im)
        g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).astype(np.float32)
        lap = cv2.Laplacian(g, cv2.CV_32F)
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
        jxx, jyy, jxy = (gx * gx).mean(), (gy * gy).mean(), (gx * gy).mean()
        coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / max(1e-6, jxx + jyy)
        print("  %s  mean %.1f  std %.2f  |lap| %.2f  grad %.2f  coherence %.3f"
              % (name, g.mean(), g.std(), np.abs(lap).mean(),
                 np.sqrt(jxx + jyy), coh))


if __name__ == "__main__":
    main()
