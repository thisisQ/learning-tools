# 【探针】S2 方案 A 第三轮：大窗口基线 + 只比「锚点处是否就是最优」
#
# v2 的 ring 方案有实现缺陷（ring=3x 半径让核比搜索窗还大），且 v1 已证明 ring 基线无效。
# v3 换成更干净的做法：
#   R = hf_detail(小窗口 25) / box_mean(hf, 121x121)      ← 大范围基线，抗背景大尺度起伏
#   匹配只用形状掩膜做均值：R_in(x,y,θ) = filter2D(R, K_shape)  ← 取最小值
#   核尺寸 = 形状本身（约 123px），搜索窗 280px，不可能越界。
#
# 判据改成「相对量」（因为绝对 R 受背景影响）：
#   正样本：锚点 ±20px 内的 R_min 应该 ≈ 窗口全局 R_min（比值 ≈1.0）
#   负样本：同一坐标在无目标帧上，比值应明显 >1（说明最低点在别处 = 锚点不是目标）
#
# 预先定的判决阈值：正样本比值 ≤1.10 且 位置误差 <40px，两个负样本比值 ≥1.15。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
SIG_HF, SIG_MF, BOX = 1.2, 6.0, 25
BASE_WIN = 121
ANGLES = range(0, 360, 10)
SCALES = (0.75, 0.90, 1.05)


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
    return min(masks, key=lambda m: abs(m[1] - np.median(ws)))[0]


def ratio_map(g, kind="hf"):
    f = g.astype(np.float32)
    lo1 = cv2.GaussianBlur(f, (0, 0), SIG_HF)
    lo2 = cv2.GaussianBlur(f, (0, 0), SIG_MF)
    if kind == "hf":
        e = cv2.boxFilter((f - lo1) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        b = cv2.boxFilter((lo1 - lo2) ** 2, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        d = e / (b + 1e-6)
    else:
        m = cv2.boxFilter(f, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        m2 = cv2.boxFilter(f * f, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
        d = np.sqrt(np.maximum(0, m2 - m * m))
    base = cv2.boxFilter(d, -1, (BASE_WIN, BASE_WIN), borderType=cv2.BORDER_REFLECT)
    return d / (base + 1e-6)


def kernels(mask, scale):
    h, w = mask.shape
    m = cv2.resize(mask, (max(3, int(w * scale)), max(3, int(h * scale))),
                   interpolation=cv2.INTER_NEAREST)
    out = []
    for a in ANGLES:
        M = cv2.getRotationMatrix2D((m.shape[1] / 2, m.shape[0] / 2), a, 1.0)
        k = cv2.warpAffine(m.astype(np.float32), M, (m.shape[1], m.shape[0]),
                           flags=cv2.INTER_NEAREST)
        if k.sum() < 10:
            continue
        out.append((a, k / k.sum()))
    return out


def probe(R, kern, cx, cy, rad=140):
    h, w = R.shape
    x0, x1 = max(0, cx - rad), min(w, cx + rad)
    y0, y1 = max(0, cy - rad), min(h, cy + rad)
    sub = R[y0:y1, x0:x1]
    best = (9e9, None, None)
    for a, k in kern:
        m = k.shape[0] // 2
        if sub.shape[0] <= 2 * m + 2 or sub.shape[1] <= 2 * m + 2:
            continue
        resp = cv2.filter2D(sub, -1, k, borderType=cv2.BORDER_REFLECT)
        inner = resp[m:resp.shape[0] - m, m:resp.shape[1] - m]
        iy, ix = np.unravel_index(np.argmin(inner), inner.shape)
        v = float(inner[iy, ix])
        if v < best[0]:
            best = (v, (x0 + ix + m, y0 + iy + m), a)
    if best[1] is None:
        return best, None
    # 锚点 ±20 内的最小值
    gx, gy = best[1]
    ax0, ax1 = max(0, cx - 20), min(w, cx + 21)
    ay0, ay1 = max(0, cy - 20), min(h, cy + 21)
    sub2 = R[ay0:ay1, ax0:ax1]
    near = 9e9
    for a, k in kern:
        m = k.shape[0] // 2
        if sub2.shape[0] <= 2 * m + 2 or sub2.shape[1] <= 2 * m + 2:
            continue
        r2 = cv2.filter2D(sub2, -1, k, borderType=cv2.BORDER_REFLECT)
        i2 = r2[m:r2.shape[0] - m, m:r2.shape[1] - m]
        near = min(near, float(i2.min()))
    return best, near


def main():
    os.makedirs(OUT, exist_ok=True)
    mask = extract_shape()
    print("形状 %dx%d 面积 %d" % (mask.shape[1], mask.shape[0], int(mask.sum())))
    grams = {f: cv2.imread(os.path.join(R2, "g%04d.png" % f), 0) for f in (120, 223)}
    maps = {(f, k): ratio_map(g, k) for f, g in grams.items() for k in ("hf", "std")}

    cases = [
        ("F223 正 (670,200)", 223, 670, 200, "pos"),
        ("F223 负 ( 98,183)", 223, 98, 183, "neg"),
        ("F120 正 ( 98,183)", 120, 98, 183, "pos"),
        ("F120 负 (670,200)", 120, 670, 200, "neg"),
    ]
    print("\n%-20s %5s %-4s %8s %8s %6s %14s %5s %6s"
          % ("case", "scale", "kind", "win_min", "near_min", "比值", "best_pos", "err", "verdict"))
    rows = []
    for kind in ("hf", "std"):
        for sc in SCALES:
            kern = kernels(mask, sc)
            for name, f, cx, cy, tag in cases:
                (v, pos, a), near = probe(maps[(f, kind)], kern, cx, cy)
                if pos is None or near is None:
                    print("%-20s %5.2f %-4s   核/窗口尺寸不匹配" % (name, sc, kind))
                    continue
                ratio = near / max(v, 1e-9)
                err = float(np.hypot(pos[0] - cx, pos[1] - cy))
                if tag == "pos":
                    vd = "PASS" if (ratio <= 1.10 and err < 40) else "fail"
                else:
                    vd = "PASS" if ratio >= 1.15 else "fail"
                rows.append((kind, sc, tag, ratio, err, vd))
                print("%-20s %5.2f %-4s %8.3f %8.3f %6.3f %14s %5.0f %6s"
                      % (name, sc, kind, v, near, ratio, str(pos), err, vd))

    print("\n=== 汇总 ===")
    allpass = False
    for kind in ("hf", "std"):
        for sc in SCALES:
            g = [r for r in rows if r[0] == kind and r[1] == sc]
            if len(g) < 4:
                continue
            ok = all(r[5] == "PASS" for r in g)
            print("  %-4s scale %.2f  %s" % (kind, sc, "全部通过" if ok else "有 fail"))
            allpass = allpass or ok
    print("\n总判决: %s" % ("方案 A 成立" if allpass else "方案 A 判死，转 B（合成数据）"))


if __name__ == "__main__":
    main()
