# 【探针】S2 判定 1 定量 + 判定 2 对照：真目标 vs 背景浮雕轮廓
#
# 前一步已确认：4x 放大下 F223 的 (670,200) 是一块带细亮描边、内部把底图错开的
# 半透明薄片；而背景岩石本身就是整片「等高线式闭合亮线」，所以「有轮廓」不是区分点。
#
# 本脚本问两个问题：
#   Q1（单帧可检测性，定量）：把 F223 全帧切块，看 (670,200) 的统计量在单帧内是否离群。
#   Q2（假诱饵同型性，视觉）：裁 4 个背景浮雕轮廓块，与真目标块并排放大，看是否同型。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
F_TARGET = 223
CX, CY, HALF = 670, 200, 75
ZOOM = 4

# 从 s2_full_223_grid.png 上挑的背景浮雕轮廓中心（肉眼可辨的闭合亮线区域，远离真目标）
BG_PICKS = [(185, 215), (455, 120), (250, 330), (620, 430)]


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i))


def crop_at(im, cx, cy, half=HALF):
    h, w = im.shape[:2]
    x0 = int(np.clip(cx - half, 0, w - 2 * half))
    y0 = int(np.clip(cy - half, 0, h - 2 * half))
    return im[y0:y0 + 2 * half, x0:x0 + 2 * half].copy(), (x0, y0)


def stats(bgr):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(g, cv2.CV_32F)).mean()
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    jxx, jyy, jxy = (gx * gx).mean(), (gy * gy).mean(), (gx * gy).mean()
    coh = float(np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / max(1e-6, jxx + jyy))
    return dict(mean=float(g.mean()), std=float(g.std()), lap=float(lap),
                grad=float(np.sqrt(jxx + jyy)), coh=coh)


def tag(im, text, color=(0, 255, 255)):
    out = im.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1] - 1, 26), (0, 0, 0), -1)
    cv2.putText(out, text, (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1, cv2.LINE_AA)
    return out


def q2_visual(img):
    """真目标 + 4 个背景块，并排 4x 放大。上排 = 真目标 + 3 背景，下排 = 第 4 背景 + 空。"""
    panels = []
    c, _ = crop_at(img, CX, CY)
    panels.append(tag(cv2.resize(c, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC),
                      "TARGET (%d,%d)" % (CX, CY), (0, 0, 255)))
    for i, (bx, by) in enumerate(BG_PICKS[:3]):
        c, _ = crop_at(img, bx, by)
        panels.append(tag(cv2.resize(c, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC),
                          "BG%d (%d,%d)" % (i + 1, bx, by)))
    top = np.hstack(panels)

    c, _ = crop_at(img, *BG_PICKS[3])
    last = tag(cv2.resize(c, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC),
               "BG4 (%d,%d)" % BG_PICKS[3])
    pad = np.zeros_like(last)
    bottom = np.hstack([last] + [pad] * 3)
    grid = np.vstack([top, bottom])
    p = os.path.join(OUT, "s2_target_vs_bg_grid.png")
    cv2.imwrite(p, grid)
    print("写出 %s  %s" % (p, grid.shape))


def q1_quant(img):
    """全帧切块（150x150，步长 75），算单帧统计量，看真目标块的百分位与邻域 z-score。"""
    h, w = img.shape[:2]
    win, step = 2 * HALF, 75
    rows = []
    for y0 in range(0, h - win + 1, step):
        for x0 in range(0, w - win + 1, step):
            s = stats(img[y0:y0 + win, x0:x0 + win])
            s["cx"], s["cy"] = x0 + HALF, y0 + HALF
            rows.append(s)
    print("全帧块数 %d（%dx%d 窗口，步长 %d）" % (len(rows), win, win, step))

    for key in ("lap", "grad", "coh", "std"):
        v = np.array([r[key] for r in rows])
        tv = stats(crop_at(img, CX, CY)[0])[key]
        pct = 100.0 * (v < tv).mean()
        print("  %-5s 真目标 %.3f   全帧 p50 %.3f p95 %.3f max %.3f   真目标百分位 %.1f%%"
              % (key, tv, np.percentile(v, 50), np.percentile(v, 95), v.max(), pct))

    # 邻域 z-score：只在真目标周围 ±150px 的块里比（消掉全图空间非平稳）
    near = [r for r in rows if abs(r["cx"] - CX) <= 150 and abs(r["cy"] - CY) <= 150]
    tv = stats(crop_at(img, CX, CY)[0])
    print("\n邻域 %d 块（±150px）内的 z-score：" % len(near))
    for key in ("lap", "grad", "coh"):
        v = np.array([r[key] for r in near])
        others = np.array([r[key] for r in near if not (r["cx"] == CX and r["cy"] == CY)])
        mu, sd = others.mean(), others.std() + 1e-6
        print("  %-5s 真目标 %.3f  邻域均值 %.3f sd %.3f  z = %+.2f"
              % (key, tv[key], mu, sd, (tv[key] - mu) / sd))


def main():
    os.makedirs(OUT, exist_ok=True)
    img = load(F_TARGET)
    q2_visual(img)
    print()
    q1_quant(img)


if __name__ == "__main__":
    main()
