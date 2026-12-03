"""S2: 量真目标内部的折射位移场。

F120 与 F223 背景相位差半个周期，但实测整幅相位相关 shift<=2px，
所以 F120 在 x>=560 区域可当纯背景参考。逐块匹配求 F223 相对 F120 的位移，
目标多边形内部的位移即折射场。
"""
import cv2
import numpy as np

R = "logs/lie_grab_r2"
ref = cv2.imread(R + "/g0120.png", 0).astype(np.float32)
img = cv2.imread(R + "/g0223.png", 0).astype(np.float32)

# 全局对齐
(h, w) = ref.shape
win = cv2.createHanningWindow((w, h), cv2.CV_32F)
(shx, shy), resp = cv2.phaseCorrelate(ref, img, win)
print("global shift F223 vs F120 = (%.2f, %.2f) resp=%.3f" % (shx, shy, resp))
M = np.float32([[1, 0, -shx], [0, 1, -shy]])
img_a = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR)

PS = 22  # patch
SR = 14  # 搜索半径

rows = []
for cy in range(110, 280, 20):
    line = []
    for cx in range(560, 750, 20):
        x0 = cx - PS // 2
        y0 = cy - PS // 2
        if x0 < 0 or y0 < 0 or x0 + PS > w or y0 + PS > h:
            line.append("  ----  ")
            continue
        tpl = img_a[y0:y0 + PS, x0:x0 + PS]
        sx0 = max(0, x0 - SR)
        sy0 = max(0, y0 - SR)
        sx1 = min(w, x0 + PS + SR)
        sy1 = min(h, y0 + PS + SR)
        big = ref[sy0:sy1, sx0:sx1]
        res = cv2.matchTemplate(big, tpl, cv2.TM_CCOEFF_NORMED)
        _, best, _, loc = cv2.minMaxLoc(res)
        # 模板在 F223 的位置是 (x0,y0)；在 F120 的最佳位置是 (sx0+loc)
        dx = (sx0 + loc[0]) - x0
        dy = (sy0 + loc[1]) - y0
        if best < 0.55:
            line.append("  ..%+d/%+d" % (dx, dy))
        else:
            line.append("%+d,%+d(%2d)" % (dx, dy, int(best * 100)))
    rows.append((cy, line))
    print("y=%3d " % cy + " ".join(line))
print("\n列 x =", list(range(560, 750, 20)))
