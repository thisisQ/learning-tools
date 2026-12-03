# 【探针】S2 方案 A 第四轮（判决用）：修 near 的 bug + 全帧扫描
#
# v3 的两个事实：
#   - F223 正样本最优位置随尺度增大越来越准：err 22 → 19 → 14px；
#   - F120 正样本稳定跑到 (182,211)，与 F223 的负样本同位置 → (182,211) 处有天然模糊地形。
# v3 的 near_min 列全是 9e9，是我自己的 bug（41x41 锚点窗装不下 123 的核，全部 continue）。
#
# v4 做两件事，得到可判决的数据：
#   1) near 直接在 R 标量图上取锚点 ±20 的最小值（不再卷积）；
#   2) 全帧扫描（matchTemplate TM_CCORR，核已归一化为均值算子），
#      回答「(670,200) 在 F223 上是不是全局最优」——若是，方法有效，F120 失败只是锚点问题；
#      若不是，方法从根上无效。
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
    return (d / (base + 1e-6)).astype(np.float32)


def kernels(mask, scale):
    h, w = mask.shape
    m = cv2.resize(mask, (max(3, int(w * scale)), max(3, int(h * scale))),
                   interpolation=cv2.INTER_NEAREST).astype(np.float32)
    out = []
    for a in ANGLES:
        M = cv2.getRotationMatrix2D((m.shape[1] / 2.0, m.shape[0] / 2.0), a, 1.0)
        k = cv2.warpAffine(m, M, (m.shape[1], m.shape[0]), flags=cv2.INTER_NEAREST)
        if k.sum() < 10:
            continue
        out.append((a, k / k.sum()))
    return out


def local_probe(R, kern, cx, cy, rad=140):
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
    ax0, ax1 = max(0, cx - 20), min(w, cx + 21)
    ay0, ay1 = max(0, cy - 20), min(h, cy + 21)
    return best, float(R[ay0:ay1, ax0:ax1].min())


def global_scan(R, kern, topk=6):
    """全帧扫描，返回按响应升序的 topk。核归一化 ⇒ TM_CCORR 即加权均值。"""
    h, w = R.shape
    res = []
    for a, k in kern:
        if k.shape[0] >= h or k.shape[1] >= w:
            continue
        r = cv2.matchTemplate(R, k, cv2.TM_CCORR)
        # 排除边界与底部 UI
        m = k.shape[0] // 2
        r = r[m:r.shape[0] - m, m:r.shape[1] - m]
        r[r.shape[0] - 8:, :] = 9e9
        r[:10, :] = 9e9
        iy, ix = np.unravel_index(np.argmin(r), r.shape)
        res.append((float(r[iy, ix]), ix + m + k.shape[1] // 2, iy + m + k.shape[0] // 2, a))
    res.sort()
    # 去重（相距 <50px 的只留一个）
    out = []
    for v, x, y, a in res:
        if any(abs(x - ox) < 50 and abs(y - oy) < 50 for _, ox, oy, _ in out):
            continue
        out.append((v, x, y, a))
        if len(out) >= topk:
            break
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    mask = extract_shape()
    print("形状 %dx%d 面积 %d" % (mask.shape[1], mask.shape[0], int(mask.sum())))
    grams = {f: cv2.imread(os.path.join(R2, "g%04d.png" % f), 0) for f in (120, 223)}

    for kind in ("hf", "std"):
        maps = {f: ratio_map(g, kind) for f, g in grams.items()}
        print("\n########## 特征 = %s ##########" % kind)

        print("\n-- 局部 ±140 探测（near 已修正）--")
        print("%-20s %5s %8s %8s %6s %14s %5s"
              % ("case", "scale", "win_min", "near_min", "比值", "best_pos", "err"))
        for sc in SCALES:
            kern = kernels(mask, sc)
            for name, f, cx, cy in (("F223 正 (670,200)", 223, 670, 200),
                                    ("F120 正 ( 98,183)", 120, 98, 183),
                                    ("F120 正 ( 88,122)", 120, 88, 122)):
                (v, pos, a), near = local_probe(maps[f], kern, cx, cy)
                if pos is None:
                    print("%-20s %5.2f  核过大" % (name, sc))
                    continue
                print("%-20s %5.2f %8.3f %8.3f %6.3f %14s %5.0f"
                      % (name, sc, v, near, near / max(v, 1e-9), str(pos),
                         float(np.hypot(pos[0] - cx, pos[1] - cy))))

        print("\n-- 全帧扫描 top6（TM_CCORR，响应越小越像目标）--")
        for f in (223, 120):
            print(" F%d:" % f)
            for sc in SCALES:
                top = global_scan(maps[f], kernels(mask, sc))
                line = "   scale %.2f: " % sc
                line += "  ".join("%.3f@(%d,%d)%d°" % x for x in top[:4])
                print(line)


if __name__ == "__main__":
    main()
