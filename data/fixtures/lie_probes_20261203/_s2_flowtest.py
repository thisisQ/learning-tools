"""S2: 用「实测光流」当位移场重放一次，检验「真目标 = 纯位移折射」这个模型对不对。

若把底图按实测绘出的位移场 remap，就能复现真图的「细亮双线」，说明模型成立，
合成器只需要把位移场换成参数化生成即可；若复现不出来，说明还有别的渲染项（如描边）。
"""
import sys
import os

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "tools"))
from synth_lie import load_sdf, sdf_to_frame  # noqa: E402

R = "logs/lie_grab_r2"
base = cv2.imread(R + "/g0120.png")
real = cv2.imread(R + "/g0223.png")
g0 = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
g1 = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY)
win = cv2.createHanningWindow((g0.shape[1], g0.shape[0]), cv2.CV_32F)
(sx, sy), _ = cv2.phaseCorrelate(g0.astype(np.float32), g1.astype(np.float32), win)
real_a = cv2.warpAffine(real, np.float32([[1, 0, -sx], [0, 1, -sy]]), (g0.shape[1], g0.shape[0]))
g1a = cv2.cvtColor(real_a, cv2.COLOR_BGR2GRAY)

flow = cv2.calcOpticalFlowFarneback(cv2.GaussianBlur(g0, (5, 5), 1.2),
                                    cv2.GaussianBlur(g1a, (5, 5), 1.2),
                                    None, 0.5, 4, 25, 5, 7, 1.5, 0)
flow = cv2.GaussianBlur(flow, (0, 0), 3.0)
fx, fy = flow[..., 0], flow[..., 1]

s = load_sdf(13) * 500.0
h, w = g0.shape


def render(grow_px, feather=0):
    f = sdf_to_frame(s, (h, w), (670, 200), 1.0, 0.0)
    inside = (f < grow_px).astype(np.float32)
    if feather:
        inside = cv2.GaussianBlur(inside, (0, 0), feather)
    dx = fx * inside
    dy = fy * inside
    xs, ys = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    out = cv2.remap(base, xs + dx, ys + dy, interpolation=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT)
    a = inside[..., None]
    return (out.astype(np.float32) * a + base.astype(np.float32) * (1 - a)).astype(np.uint8)


cx, cy, S = 670, 200, 110


def cut(img):
    return img[cy - S:cy + S, cx - S:cx + S]


def zoom(img, k=4, label=""):
    z = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
    cv2.rectangle(z, (0, 0), (z.shape[1] - 1, 18), (0, 0, 0), -1)
    cv2.putText(z, label, (4, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
    return z


panels = [zoom(cut(base), 4, "BASE"), zoom(cut(real_a), 4, "REAL")]
for grow in (0, 6):
    panels.append(zoom(cut(render(grow)), 4, "FLOW grow=%d" % grow))
gap = np.full((panels[0].shape[0], 6, 3), 255, np.uint8)
out = []
for i, p in enumerate(panels):
    if i:
        out.append(gap)
    out.append(p)
cv2.imwrite("logs/lie_s2/flow_replay.png", np.hstack(out))
print("saved logs/lie_s2/flow_replay.png", np.hstack(out).shape)

# 量化：三种重建 vs 真图（目标区内）
f = sdf_to_frame(s, (h, w), (670, 200), 1.0, 0.0)
for name, img in (("base", base), ("flow grow0", render(0)), ("flow grow6", render(6))):
    a = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    b = g1a.astype(np.float32)
    sel = np.abs(f) < 60
    print("%-12s MAE(in)=%5.2f  NCC(in)=%.3f" % (
        name, np.abs(a - b)[sel].mean(),
        np.corrcoef(a[sel], b[sel])[0, 1]))
