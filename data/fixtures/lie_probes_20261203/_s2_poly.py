# 【探针】S2 判定 2 收尾：边界「直 vs 曲」—— 真目标是多边形折线，背景是圆滑等高线？
#
# 观察：4x 对照图里 TARGET 的外轮廓由直线段+尖角构成（几何多边形），
#       BG1~BG4 都是圆滑弧线（岩石等高线）。若这条成立，单帧就能出候选 → 路线 2 盘活。
#
# 本脚本只做可复现的量测，不落地任何判据：
#   每块 150x150 → Canny → 保留大轮廓 → approxPolyDP 三档 epsilon
#   → 输出「顶点数 / 周长 / 圆度 / 直线段长占比」，并排 8x 原图 + 边缘叠加图。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
F = 223
CX, CY, HALF = 670, 200, 75
BG_PICKS = [(185, 215), (455, 120), (250, 330), (620, 430)]
ZOOM = 8


def crop_at(im, cx, cy, half=HALF):
    h, w = im.shape[:2]
    x0 = int(np.clip(cx - half, 0, w - 2 * half))
    y0 = int(np.clip(cy - half, 0, h - 2 * half))
    return im[y0:y0 + 2 * half, x0:x0 + 2 * half].copy()


def analyze(bgr, name):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (3, 3), 0)
    e = cv2.Canny(g, 40, 110)
    e = cv2.morphologyEx(e, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cnts, _ = cv2.findContours(e, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cnts = [c for c in cnts if cv2.contourArea(c) >= 500]
    if not cnts:
        print("  %-8s 无 >=500 面积轮廓" % name)
        return None, e
    c = max(cnts, key=cv2.contourArea)
    area = cv2.contourArea(c)
    peri = cv2.arcLength(c, True)
    circ = 4 * np.pi * area / max(1e-6, peri * peri)
    verts = {}
    for eps_pct in (1.0, 2.0, 4.0):
        ap = cv2.approxPolyDP(c, eps_pct / 100.0 * peri, True)
        verts[eps_pct] = len(ap)
    # 直线段长占比：eps=2% 逼近后，每条边若长度 > 12px 视为直段
    ap2 = cv2.approxPolyDP(c, 0.02 * peri, True).reshape(-1, 2)
    segs = np.linalg.norm(np.diff(np.vstack([ap2, ap2[:1]]), axis=0), axis=1)
    straight_ratio = float(segs[segs > 12].sum() / max(1e-6, segs.sum()))
    print("  %-8s 轮廓数 %d  面积 %.0f  周长 %.0f  圆度 %.3f  "
          "顶点@1%%/2%%/4%% = %d/%d/%d  直段长占比 %.2f"
          % (name, len(cnts), area, peri, circ,
             verts[1.0], verts[2.0], verts[4.0], straight_ratio))
    vis = bgr.copy()
    cv2.drawContours(vis, [c], -1, (0, 0, 255), 1)
    cv2.polylines(vis, [cv2.approxPolyDP(c, 0.02 * peri, True)], True, (0, 255, 0), 1)
    for p in cv2.approxPolyDP(c, 0.02 * peri, True).reshape(-1, 2):
        cv2.circle(vis, tuple(p), 2, (255, 0, 255), -1)
    return vis, e


def tag(im, text, color=(0, 255, 255)):
    out = im.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1] - 1, 24), (0, 0, 0), -1)
    cv2.putText(out, text, (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    img = cv2.imread(os.path.join(R2, "g%04d.png" % F))
    items = [("TARGET", CX, CY)] + [("BG%d" % (i + 1), x, y) for i, (x, y) in enumerate(BG_PICKS)]
    print("边界几何量测（面积>=500 的最大轮廓）：")
    orig_row, edge_row, poly_row = [], [], []
    for name, x, y in items:
        c = crop_at(img, x, y)
        vis, e = analyze(c, name)
        z = lambda m: cv2.resize(m, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_NEAREST if m.ndim == 2 and m.dtype == np.uint8 and m.shape[:2] == c.shape[:2] and m is e else cv2.INTER_CUBIC)
        orig_row.append(tag(z(c), name, (0, 0, 255) if name == "TARGET" else (0, 255, 255)))
        edge_row.append(tag(cv2.resize(cv2.cvtColor(e, cv2.COLOR_GRAY2BGR), None, fx=ZOOM, fy=ZOOM,
                                       interpolation=cv2.INTER_NEAREST), "EDGE " + name))
        poly_row.append(tag(z(vis if vis is not None else c), "POLY " + name))
    for nm, row in (("s2_zoom_orig.png", orig_row), ("s2_zoom_edge.png", edge_row), ("s2_zoom_poly.png", poly_row)):
        p = os.path.join(OUT, nm)
        cv2.imwrite(p, np.hstack(row))
        print("写出 %s" % p)


if __name__ == "__main__":
    main()
