# 【探针】S2 判定 5：局部频谱判「模糊度」—— 有 spec 依据的单帧判据
#
# spec: edge_filter.base_bilinear=0.1（背景） / band_bilinear=0.85（真目标层）
#       即目标区域整体被更重的双线性采样 = 更模糊。
# 观测：F223 目标内核 std 42.5→26.3（-38%），但这既可解释为「模糊」也可解释为「低对比地形」。
# 只有频谱能区分：模糊会优先衰减高频，低对比地形只是整体乘一个系数（频谱形状不变）。
#
# 量：hf_ratio = 高频环带能量 / 中频环带能量（径向功率谱），窗口 40x40。
#     若目标处 hf_ratio 显著低于全图分布 → 单帧可检测。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
CX, CY = 670, 200
WIN = 40
STEP = 8


def band_ratios(patch):
    p = patch.astype(np.float32)
    p = p - p.mean()
    win = np.outer(np.hanning(p.shape[0]), np.hanning(p.shape[1]))
    F = np.abs(np.fft.fftshift(np.fft.fft2(p * win))) ** 2
    h, w = p.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(yy - h / 2, xx - w / 2) / (min(h, w) / 2.0)   # 0..1 归一化半径
    mid = F[(r > 0.06) & (r <= 0.20)].sum()
    hi = F[(r > 0.30) & (r <= 0.50)].sum()
    vhi = F[(r > 0.50)].sum()
    return float(hi / max(mid, 1e-6)), float(vhi / max(mid, 1e-6))


def patch_at(g, cx, cy, win=WIN):
    h, w = g.shape
    x0, y0 = int(np.clip(cx - win // 2, 0, w - win)), int(np.clip(cy - win // 2, 0, h - win))
    return g[y0:y0 + win, x0:x0 + win]


def main():
    os.makedirs(OUT, exist_ok=True)
    print("局部频谱 hf_ratio（高频/中频能量，越大越锐）")
    for f in (120, 223, 327):
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        hf, vhf = band_ratios(patch_at(g, CX, CY))
        print("  F%d @(%d,%d)  hf %.3f   vhf %.3f" % (f, CX, CY, hf, vhf))

    for f in (120, 223):
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        h, w = g.shape
        rows = []
        for y in range(WIN // 2, h - WIN // 2, STEP):
            for x in range(WIN // 2, w - WIN // 2, STEP):
                hf, vhf = band_ratios(patch_at(g, x, y))
                rows.append((hf, vhf, x, y))
        v = np.array([r[0] for r in rows])
        vr = np.array([r[1] for r in rows])
        tgt = [r for r in rows if abs(r[2] - CX) <= STEP and abs(r[3] - CY) <= STEP]
        tv = tgt[0][0] if tgt else float("nan")
        pct = 100.0 * (v < tv).mean()
        print("\n F%d 滑窗 %d 个" % (f, len(rows)))
        print("   hf  p1 %.3f p10 %.3f p50 %.3f p90 %.3f max %.3f"
              % tuple(list(np.percentile(v, [1, 10, 50, 90, 100]))))
        print("   真目标 hf %.3f  百分位 %.1f%%（越小=越模糊）" % (tv, pct))
        print("   vhf p1 %.3f p10 %.3f p50 %.3f" % tuple(np.percentile(vr, [1, 10, 50])))
        low = sorted(rows)[:6]
        print("   hf 最低 6 处: " + ", ".join("%.3f@(%d,%d)" % (r[0], r[2], r[3]) for r in low))

    # 出图：hf 图（d=目标可见帧）
    g = cv2.imread(os.path.join(R2, "g0223.png"), 0)
    h, w = g.shape
    heat = np.zeros(((h - WIN) // STEP + 1, (w - WIN) // STEP + 1), np.float32)
    for iy, y in enumerate(range(WIN // 2, h - WIN // 2, STEP)):
        for ix, x in enumerate(range(WIN // 2, w - WIN // 2, STEP)):
            heat[iy, ix] = band_ratios(patch_at(g, x, y))[0]
    hn = np.clip((heat - np.percentile(heat, 2)) / (np.percentile(heat, 98) - np.percentile(heat, 2) + 1e-6), 0, 1)
    vis = cv2.applyColorMap((255 * (1 - hn)).astype(np.uint8), cv2.COLORMAP_JET)
    vis = cv2.resize(vis, (w, h), interpolation=cv2.INTER_NEAREST)
    cv2.rectangle(vis, (CX - 40, CY - 28), (CX + 40, CY + 28), (255, 255, 255), 1)
    p = os.path.join(OUT, "s2_hf_map_223.png")
    cv2.imwrite(p, vis)
    print("\n写出 %s（红=模糊/低频，蓝=锐）" % p)


if __name__ == "__main__":
    main()
