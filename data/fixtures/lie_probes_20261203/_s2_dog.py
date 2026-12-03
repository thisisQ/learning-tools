# 【探针】S2 判定 5b：单帧「模糊斑块」检测 —— 全分辨率 hf 图 + DoG 尺度选择
#
# 5a 的结论：目标内核 hf（高频/中频比）0.137 → 0.067，降 51%，同位置 F327 恢复 0.137。
#            但绝对阈值不可用（地形本身有 hf=0.011 的平滑区，全图 p1）。
# 5b 思路：地形平滑区是「大片缓变」，目标是被模糊的「80x55 局部凹陷」→ 用 DoG 做尺度选择，
#          只看「比周围一圈都更模糊」的位置，不看绝对 hf。
#
# 输出：F223（有目标）与 F120（无目标，同一位置目标已离开）的 DoG 响应 top10 + 响应图。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
CX, CY = 670, 200
SIG_HF, SIG_MF = 1.2, 6.0        # 高频/中频分离尺度
BOX = 41                          # 能量统计窗口
DOG1, DOG2 = 18, 45               # 尺度选择：目标 bbox 约 83x55


def hf_map(g):
    f = g.astype(np.float32)
    lo1 = cv2.GaussianBlur(f, (0, 0), SIG_HF)
    lo2 = cv2.GaussianBlur(f, (0, 0), SIG_MF)
    hi_band = f - lo1                       # 高频细节
    mid_band = lo1 - lo2                    # 中频结构
    hf_e = cv2.boxFilter(hi_band * hi_band, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    mf_e = cv2.boxFilter(mid_band * mid_band, -1, (BOX, BOX), borderType=cv2.BORDER_REFLECT)
    return hf_e / (mf_e + 1e-6)


def dog(hm):
    a = cv2.GaussianBlur(hm, (0, 0), DOG1)
    b = cv2.GaussianBlur(hm, (0, 0), DOG2)
    return b - a          # 正值 = 中心比周围更模糊


def report(f, hm, resp):
    h, w = resp.shape
    r = resp.copy()
    r[h - 6:, :] = 0                      # 底部 UI
    r[:12, :] = 0
    flat = r.ravel()
    order = np.argsort(flat)[::-1]
    print("\nF%d  DoG 响应 p50 %+.4f p95 %+.4f p99 %+.4f max %+.4f"
          % (f, np.percentile(flat, 50), np.percentile(flat, 95),
             np.percentile(flat, 99), flat.max()))
    tv = resp[CY, CX]
    pct = 100.0 * (flat < tv).mean()
    print("     目标处 (%d,%d) 响应 %+.4f  百分位 %.2f%%" % (CX, CY, tv, pct))
    print("     top10:")
    seen = []
    for o in order[:400]:
        y, x = o // w, o % w
        if any(abs(x - sx) < 60 and abs(y - sy) < 60 for sx, sy in seen):
            continue
        seen.append((x, y))
        print("       %+.4f @ (%d,%d)" % (flat[o], x, y))
        if len(seen) >= 10:
            break
    vis = np.clip(resp / max(1e-6, np.percentile(resp, 99.5)) * 255, 0, 255)
    vis = cv2.applyColorMap(vis.astype(np.uint8), cv2.COLORMAP_JET)
    cv2.rectangle(vis, (CX - 42, CY - 30), (CX + 42, CY + 30), (255, 255, 255), 1)
    p = os.path.join(OUT, "s2_dog_F%d.png" % f)
    cv2.imwrite(p, vis)
    print("     写出 %s" % p)


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in (223, 120, 327):
        g = cv2.imread(os.path.join(R2, "g%04d.png" % f), 0)
        hm = hf_map(g)
        resp = dog(hm)
        report(f, hm, resp)


if __name__ == "__main__":
    main()
