# 【探针】S2 方案 A 最小验证：F20~F41 白形状模板 + 局部窗口匹配
#
# 前提（已实测）：
#   F20~F41 目标以纯白二值形状出现，质心恒定 (374,248)，面积 8329~8367，bbox 113~135。
#   追踪段目标 = 被 band_bilinear=0.85 抹平的折射体（局部 hf 下降 ~51%）。
#
# 本脚本只回答一个问题：把「形状」当先验，在锚点 ±100px 里能不能把目标挑出来。
#   响应 R = mean(hf_inside) / mean(hf_ring)  —— 越小 = 内部比周围越模糊
#   若 R 的最小值落在真目标上（且明显低于阴性对照），方案 A 成立；
#   否则 A 直接判死，不浪费时间跑全程跟踪。
#
# 三个对照：
#   正样本 F223 @ (670,200) ±100
#   正样本 F120 @ ( 98,183) ±100
#   负样本 F223 @ (200,350) ±100（无目标处，R 的最小值应显著更高）
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
SIG_HF, SIG_MF, BOX = 1.2, 6.0, 41
ANGLES = range(0, 360, 10)


def extract_shape():
    """从倒计时帧提取白形状 mask（去掉底部 UI 横线），返回 (mask, (x0,y0))。"""
    masks = []
    for t in range(20, 42):
        im = cv2.imread(os.path.join(R2, "g%04d.png" % t))
        if im is None:
            continue
        b, g, r = im[:, :, 0], im[:, :, 1], im[:, :, 2]
        m = ((b > 228) & (g > 228) & (r > 228)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        best, ba = -1, 0
        for i in range(1, n):
            a = stats[i, cv2.CC_STAT_AREA]
            hh = stats[i, cv2.CC_STAT_HEIGHT]
            if hh < 8:            # 排除 750x1 的 UI 横线
                continue
            if a > ba:
                ba, best = a, i
        if best < 0:
            continue
        mm = (lab == best).astype(np.uint8)
        x, y, w, h = stats[best, cv2.CC_STAT_LEFT], stats[best, cv2.CC_STAT_TOP], \
            stats[best, cv2.CC_STAT_WIDTH], stats[best, cv2.CC_STAT_HEIGHT]
        masks.append((mm[y:y + h, x:x + w], (x, y, w, h)))

    # 取 bbox 尺寸中位数附近的那一帧，避免取到旋转到极值的帧
    ws = np.array([m[1][2] for m in masks])
    target_w = int(np.median(ws))
    pick = min(masks, key=lambda m: abs(m[1][2] - target_w))
    print("倒计时帧提取到 %d 个 mask；bbox 宽 %.0f~%.0f（中位 %d），选用 %dx%d"
          % (len(masks), ws.min(), ws.max(), target_w, pick[1][2], pick[1][3]))
    return pick[0], pick[1]


def hf_map(g):
    f = g.astype(np.float32)
    lo1 = cv2.GaussianBlur(f, (0, 0), SIG_HF)
    lo2 = cv2.GaussianBlur(f, (0, 0), SIG_MF)
    hf_e = cv2.boxFilter((f - lo1) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    mf_e = cv2.boxFilter((lo1 - lo2) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    return hf_e / (mf_e + 1e-6)


def make_kernels(mask):
    """每个角度一对 (K_in, K_ring)，均归一化为均值算子。"""
    h, w = mask.shape
    pad = int(max(h, w) * 0.35)
    K0 = np.zeros((h + 2 * pad, w + 2 * pad), np.float32)
    K0[pad:pad + h, pad:pad + w] = mask.astype(np.float32)
    ys, xs = np.mgrid[0:K0.shape[0], 0:K0.shape[1]]
    cy, cx = K0.shape[0] / 2.0, K0.shape[1] / 2.0
    r = np.hypot(ys - cy, xs - cx)
    out = []
    rmax = np.sqrt(max(1, (K0 > 0).sum()) / np.pi)
    half = int(rmax * 1.60) + 1
    for a in ANGLES:
        M = cv2.getRotationMatrix2D((cx, cy), a, 1.0)
        kin = cv2.warpAffine(K0, M, (K0.shape[1], K0.shape[0]), flags=cv2.INTER_NEAREST)
        # 外环：1.05~1.55 倍等效半径
        ring = ((r > rmax * 1.05) & (r < rmax * 1.55)).astype(np.float32)
        # 显式裁到 half 半径，否则核比搜索窗还大，卷积边界会吃掉全部有效区
        ky, kx = int(cy), int(cx)
        kin = kin[ky - half:ky + half + 1, kx - half:kx + half + 1]
        ring = ring[ky - half:ky + half + 1, kx - half:kx + half + 1]
        if kin.sum() < 10 or ring.sum() < 10:
            continue
        out.append((a, kin / kin.sum(), ring / ring.sum()))
    print("核尺寸 %dx%d（half=%d, rmax=%.1f）"
          % (2 * half + 1, 2 * half + 1, half, rmax))
    return out


def search(hf, kern, cx, cy, rad=140, step=2):
    h, w = hf.shape
    x0, x1 = max(0, cx - rad), min(w, cx + rad)
    y0, y1 = max(0, cy - rad), min(h, cy + rad)
    sub = hf[y0:y1, x0:x1]
    best = (9e9, None, None, None)
    for a, kin, kring in kern:
        ki = cv2.filter2D(sub, -1, kin, borderType=cv2.BORDER_REFLECT)
        ko = cv2.filter2D(sub, -1, kring, borderType=cv2.BORDER_REFLECT)
        R = ki / (ko + 1e-6)
        # 只在离窗口边缘足够远的地方取值（避免卷积边界）
        m = int(max(kin.shape) // 2)
        if R.shape[0] <= 2 * m or R.shape[1] <= 2 * m:
            continue
        inner = R[m:R.shape[0] - m, m:R.shape[1] - m]
        iy, ix = np.unravel_index(np.argmin(inner), inner.shape)
        v = float(inner[iy, ix])
        if v < best[0]:
            best = (v, (x0 + ix + m, y0 + iy + m), a, (float(np.percentile(inner, 50)),
                                                         float(np.percentile(inner, 5))))
    return best


def main():
    os.makedirs(OUT, exist_ok=True)
    mask, box = extract_shape()
    print("形状 bbox = %s，面积 %d" % (str(box[2:]), int(mask.sum())))
    cv2.imwrite(os.path.join(OUT, "s2_shape_mask.png"),
                cv2.resize(mask * 255, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST))
    kern = make_kernels(mask)
    print("旋转核 %d 个（10° 步长）" % len(kern))

    cases = [
        ("F223 正样本", 223, 670, 200),
        ("F120 正样本", 120, 98, 183),
        ("F223 负样本(无目标)", 223, 200, 350),
        ("F120 负样本(无目标)", 120, 600, 120),
    ]
    print("\n%-22s %8s %10s %6s %8s %8s" % ("case", "R_min", "best_pos", "角度", "窗口p50", "窗口p5"))
    for name, f, cx, cy in cases:
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        hf = hf_map(g)
        v, pos, a, (p50, p5) = search(hf, kern, cx, cy)
        d = np.hypot(pos[0] - cx, pos[1] - cy) if pos else -1
        print("%-22s %8.3f %10s %5s° %8.3f %8.3f   (距锚点 %.0fpx)"
              % (name, v, str(pos), a, p50, p5, d))


if __name__ == "__main__":
    main()
