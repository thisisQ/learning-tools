"""S2: 目标内部到底被做了什么 —— 网格搜索 (dx,dy,blur,scale) 找最佳还原。

若内部只是"整体平移 + 模糊"，则用 F120 的对应块做 (dx,dy,sigma) 搜索能找回高相关。
"""
import cv2
import numpy as np

R = "logs/lie_grab_r2"
ref = cv2.imread(R + "/g0120.png", 0).astype(np.float32)
img = cv2.imread(R + "/g0223.png", 0).astype(np.float32)
(h, w) = ref.shape
win = cv2.createHanningWindow((w, h), cv2.CV_32F)
(shx, shy), resp = cv2.phaseCorrelate(ref, img, win)
img_a = cv2.warpAffine(img, np.float32([[1, 0, -shx], [0, 1, -shy]]), (w, h))

PS = 30


def ncc(a, b):
    a = a - a.mean()
    b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


pts = [(670, 200), (660, 180), (690, 230), (645, 160), (700, 170), (630, 230)]
for (cx, cy) in pts:
    tpl = img_a[cy - PS // 2:cy + PS // 2, cx - PS // 2:cx + PS // 2]
    best = (-2, None)
    for sig in (0.0, 0.6, 1.0, 1.5, 2.0, 3.0, 4.0):
        r2 = cv2.GaussianBlur(ref, (0, 0), sig) if sig > 0 else ref
        for dy in range(-10, 11, 2):
            for dx in range(-10, 11, 2):
                c = r2[cy + dy - PS // 2:cy + dy + PS // 2, cx + dx - PS // 2:cx + dx + PS // 2]
                v = ncc(tpl, c)
                if v > best[0]:
                    best = (v, (dx, dy, sig))
    print("(%3d,%3d)  best ncc=%.3f  at dx=%+d dy=%+d sigma=%.1f" % (cx, cy, best[0], *best[1]))

# 对照：纯背景点
print("\n-- 对照 背景点 --")
for (cx, cy) in [(600, 160), (610, 220), (590, 260)]:
    tpl = img_a[cy - PS // 2:cy + PS // 2, cx - PS // 2:cx + PS // 2]
    best = (-2, None)
    for sig in (0.0, 0.6, 1.0, 2.0):
        r2 = cv2.GaussianBlur(ref, (0, 0), sig) if sig > 0 else ref
        for dy in range(-6, 7, 2):
            for dx in range(-6, 7, 2):
                c = r2[cy + dy - PS // 2:cy + dy + PS // 2, cx + dx - PS // 2:cx + dx + PS // 2]
                v = ncc(tpl, c)
                if v > best[0]:
                    best = (v, (dx, dy, sig))
    print("(%3d,%3d)  best ncc=%.3f  at dx=%+d dy=%+d sigma=%.1f" % (cx, cy, best[0], *best[1]))
