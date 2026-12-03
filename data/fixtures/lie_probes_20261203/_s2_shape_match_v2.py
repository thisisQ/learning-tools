# 【探针】S2 方案 A 第二轮：尺度 + 基线环扩大 + 干净负样本设计
#
# v1 结论：R = hf_in/hf_ring 的 R_min 排序里负样本反而更低（判别力 0）。
#   但正样本位置误差仅 19px → 信号在，度量不对。
#
# v2 三处改动：
#   1) 负样本改成「同一对坐标在两帧互换」：
#      F223 时目标在 (670,200)、(98,183) 是纯背景；F120 时反之（实测差分证实）。
#      这样正负样本共用同一对坐标，排除了"位置本身纹理不同"的干扰。
#   2) 尺度搜索 0.75 / 0.90 / 1.05（白形状 bbox 123 比追踪段 eff_radius*2 略大）；
#   3) 基线环从 1.05~1.55 倍放宽到 1.5~3.0 倍，抵抗大范围背景起伏。
#
# 判决阈值（预先定好，避免事后找理由）：
#   正样本 R_min 必须比两个负样本低 ≥10%，且位置误差 <40px。否则 A 判死。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
SIG_HF, SIG_MF, BOX = 1.2, 6.0, 25
ANGLES = range(0, 360, 10)
SCALES = (0.75, 0.90, 1.05)
RING_IN, RING_OUT = 1.50, 3.00


def extract_shape():
    masks = []
    for t in range(20, 42):
        im = cv2.imread(os.path.join(R2, "g%04d.png" % t))
        if im is None:
            continue
        b, g, r = im[:, :, 0], im[:, :, 1], im[:, :, 2]
        m = ((b > 228) & (g > 228) & (r > 228)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
        best, ba = -1, 0
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_HEIGHT] < 8:
                continue
            if stats[i, cv2.CC_STAT_AREA] > ba:
                ba, best = stats[i, cv2.CC_STAT_AREA], i
        if best < 0:
            continue
        x, y = stats[best, cv2.CC_STAT_LEFT], stats[best, cv2.CC_STAT_TOP]
        w, h = stats[best, cv2.CC_STAT_WIDTH], stats[best, cv2.CC_STAT_HEIGHT]
        masks.append(((lab == best).astype(np.uint8)[y:y + h, x:x + w], w))
    ws = np.array([m[1] for m in masks])
    pick = min(masks, key=lambda m: abs(m[1] - np.median(ws)))
    return pick[0]


def hf_map(g, kind="hf"):
    f = g.astype(np.float32)
    lo1 = cv2.GaussianBlur(f, (0, 0), SIG_HF)
    lo2 = cv2.GaussianBlur(f, (0, 0), SIG_MF)
    if kind == "hf":
        e = cv2.boxFilter((f - lo1) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        b = cv2.boxFilter((lo1 - lo2) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        return e / (b + 1e-6)
    m = cv2.boxFilter(f, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    m2 = cv2.boxFilter(f * f, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    return np.sqrt(np.maximum(0, m2 - m * m))


def make_kernels(mask, scale):
    h, w = mask.shape
    m = cv2.resize(mask, (max(3, int(w * scale)), max(3, int(h * scale))),
                   interpolation=cv2.INTER_NEAREST)
    hh, ww = m.shape
    rmax = np.sqrt(max(1, (m > 0).sum()) / np.pi)
    half = int(rmax * RING_OUT) + 1
    side = 2 * half + 1
    K0 = np.zeros((side, side), np.float32)
    cy, cx = side // 2, side // 2
    K0[cy - hh // 2:cy - hh // 2 + hh, cx - ww // 2:cx - ww // 2 + ww] = m.astype(np.float32)
    ys, xs = np.mgrid[0:side, 0:side]
    r = np.hypot(ys - cy, xs - cx)
    ring = ((r > rmax * RING_IN) & (r < rmax * RING_OUT)).astype(np.float32)
    out = []
    for a in ANGLES:
        M = cv2.getRotationMatrix2D((cx, cy), a, 1.0)
        kin = cv2.warpAffine(K0, M, (side, side), flags=cv2.INTER_NEAREST)
        if kin.sum() < 10:
            continue
        out.append((a, kin / kin.sum(), ring / ring.sum()))
    return out, side


def search(hf, kern, cx, cy, rad=140):
    h, w = hf.shape
    x0, x1 = max(0, cx - rad), min(w, cx + rad)
    y0, y1 = max(0, cy - rad), min(h, cy + rad)
    sub = hf[y0:y1, x0:x1]
    best = (9e9, None, None, 0, 0)
    for a, kin, kring in kern:
        m = kin.shape[0] // 2
        if sub.shape[0] <= 2 * m + 2 or sub.shape[1] <= 2 * m + 2:
            continue
        ki = cv2.filter2D(sub, -1, kin, borderType=cv2.BORDER_REFLECT)
        ko = cv2.filter2D(sub, -1, kring, borderType=cv2.BORDER_REFLECT)
        R = ki / (ko + 1e-6)
        inner = R[m:R.shape[0] - m, m:R.shape[1] - m]
        iy, ix = np.unravel_index(np.argmin(inner), inner.shape)
        v = float(inner[iy, ix])
        if v < best[0]:
            best = (v, (x0 + ix + m, y0 + iy + m), a, float(np.percentile(inner, 5)),
                    float(np.percentile(inner, 50)))
    return best


def main():
    os.makedirs(OUT, exist_ok=True)
    mask = extract_shape()
    print("形状 bbox %dx%d 面积 %d" % (mask.shape[1], mask.shape[0], int(mask.sum())))
    grams = {f: cv2.imread(os.path.join(R2, "g%04d.png" % f), 0) for f in (120, 223)}
    maps = {(f, k): hf_map(g, k) for f, g in grams.items() for k in ("hf", "std")}

    cases = [
        ("F223 正 (670,200)", 223, 670, 200, "pos"),
        ("F223 负 ( 98,183)", 223, 98, 183, "neg"),
        ("F120 正 ( 98,183)", 120, 98, 183, "pos"),
        ("F120 负 (670,200)", 120, 670, 200, "neg"),
    ]
    print("\n%-20s %5s %-6s %8s %5s %7s %10s %6s"
          % ("case", "scale", "kind", "R_min", "p5", "p50", "best_pos", "err"))
    rows = []
    for kind in ("hf", "std"):
        for scale in SCALES:
            kern, side = make_kernels(mask, scale)
            for name, f, cx, cy, tag in cases:
                v, pos, a, p5, p50 = search(maps[(f, kind)], kern, cx, cy)
                err = float(np.hypot(pos[0] - cx, pos[1] - cy)) if pos else -1
                rows.append((kind, scale, tag, v, err))
                print("%-20s %5.2f %-6s %8.3f %5.3f %7.3f %10s %5.0f"
                      % (name, scale, kind, v, p5, p50, str(pos), err))

    print("\n=== 判决（正样本 R_min 需低于两个负样本 ≥10%，且误差 <40px）===")
    ok = False
    for kind in ("hf", "std"):
        for scale in SCALES:
            pos = [r for r in rows if r[0] == kind and r[1] == scale and r[2] == "pos"]
            neg = [r for r in rows if r[0] == kind and r[1] == scale and r[2] == "neg"]
            if not pos or not neg:
                continue
            pmax = max(r[3] for r in pos)
            nmin = min(r[3] for r in neg)
            errs = [r[4] for r in pos]
            passed = pmax < nmin * 0.90 and max(errs) < 40
            print("  %-4s scale %.2f  正 R_max %.3f vs 负 R_min %.3f  分离 %+.1f%%  "
                  "误差 %s  → %s"
                  % (kind, scale, pmax, nmin, 100 * (nmin - pmax) / nmin,
                     "/".join("%.0f" % e for e in errs), "PASS" if passed else "fail"))
            ok = ok or passed
    print("\n总判决: %s" % ("方案 A 成立，继续做全程跟踪" if ok else "方案 A 判死，转 B"))


if __name__ == "__main__":
    main()
