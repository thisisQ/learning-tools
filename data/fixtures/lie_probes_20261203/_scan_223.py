# 【归档副本】三周期背景基准法全盘扫描。要跑请先拷回 tools/ 并作为模块导入。
"""全盘扫描：找"背景在 120/327 完美重合、但 223 离群"的位置。

帧 120 与 327 相隔 207 帧 = 两个摆动周期，背景回到原位（实测 140x140 patch NCC=1.000）。
任何满足  s13 = ncc(120,327) 很高  而  s12 = ncc(120,223) 明显低  的位置，
都只能解释为「帧 223 那里多了/少了一个不属于背景的东西」= 独立运动的目标。

score = s13 - s12，正值越大越可疑。

窗口 65x65（覆盖一个折射体的半径），网格步长 13px，全画面 750x500。
"""
import os
import sys

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
F_A, F_B, F_C = 327, 223, 120      # A vs C 作背景基准，B 是被检验的帧
HALF = 32
STEP = 13


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i), 0).astype(np.float32)


def band(g):
    return g - cv2.GaussianBlur(g, (0, 0), 9.0)


def ncc(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).sum() / max(1e-6, np.sqrt((a * a).sum() * (b * b).sum())))


def main():
    A, B, C = band(load(F_A)), band(load(F_B)), band(load(F_C))
    H, W = A.shape
    ys = list(range(HALF, H - 60 - HALF, STEP))     # 下方 60 行是 UI
    xs = list(range(HALF, W - HALF, STEP))
    S13 = np.zeros((len(ys), len(xs)), np.float32)
    S12 = np.zeros((len(ys), len(xs)), np.float32)
    S32 = np.zeros((len(ys), len(xs)), np.float32)
    print("扫描 %d x %d = %d 个位置，窗口 %dx%d"
          % (len(xs), len(ys), len(xs) * len(ys), 2 * HALF, 2 * HALF))
    for iy, cy in enumerate(ys):
        for ix, cx in enumerate(xs):
            pa = A[cy - HALF:cy + HALF, cx - HALF:cx + HALF]
            pb = B[cy - HALF:cy + HALF, cx - HALF:cx + HALF]
            pc = C[cy - HALF:cy + HALF, cx - HALF:cx + HALF]
            S13[iy, ix] = ncc(pa, pc)
            S12[iy, ix] = ncc(pa, pb)
            S32[iy, ix] = ncc(pc, pb)

    # 只在"背景确实回到原位"的位置上评估
    good = S13 > 0.85
    print("\n背景回归良好的位置：%d / %d (%.0f%%)  s13 分布 p50 %.3f p90 %.3f max %.3f"
          % (good.sum(), good.size, 100 * good.mean(),
             np.percentile(S13, 50), np.percentile(S13, 90), S13.max()))

    score = np.where(good, S13 - S12, -9.0)
    print("score = s13 - s12 : p50 %+.3f p95 %+.3f p99 %+.3f max %+.3f"
          % (np.percentile(score[good], 50), np.percentile(score[good], 95),
             np.percentile(score[good], 99), score.max()))

    flat = score.ravel()
    order = np.argsort(flat)[::-1][:20]
    print("\n最可疑的 20 个位置 (score, cx, cy, s13=帧327vs120, s12=帧223vs120, s32):")
    for o in order:
        iy, ix = o // len(xs), o % len(xs)
        if flat[o] < -8:
            continue
        print("  %+.3f  (%3d,%3d)  s13=%+.3f  s12=%+.3f  s32=%+.3f"
              % (flat[o], xs[ix], ys[iy], S13[iy, ix], S12[iy, ix], S32[iy, ix]))

    # 热力图
    hm = np.clip((score + 0.2) / 1.2, 0, 1)
    hm[~good] = 0
    img = cv2.applyColorMap((hm * 255).astype(np.uint8), cv2.COLORMAP_JET)
    img[~good] = (30, 30, 30)
    big = cv2.resize(img, (W, int(round(len(ys) * (H / len(ys))))), interpolation=cv2.INTER_NEAREST)
    canvas = cv2.resize(cv2.cvtColor(load(F_B).astype(np.uint8), cv2.COLOR_GRAY2BGR), (W, H))
    canvas = cv2.addWeighted(canvas, 0.55, cv2.resize(big, (W, H), interpolation=cv2.INTER_NEAREST), 0.45, 0)
    for o in order[:6]:
        iy, ix = o // len(xs), o % len(xs)
        if flat[o] < -8:
            continue
        cv2.circle(canvas, (xs[ix], ys[iy]), 22, (0, 255, 255), 2)
    cv2.imwrite("logs/lie_scan_223.png", canvas)
    print("\n已存 logs/lie_scan_223.png（黄圈=前 6 个最可疑位置，叠在帧 223 上）")


if __name__ == "__main__":
    main()
