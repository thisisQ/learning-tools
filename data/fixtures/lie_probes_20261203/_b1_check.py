"""检查 batch 产物：框是否贴合、目标是否像、准星/增强有没有把目标毁了。"""
import glob
import os
import sys

import cv2
import numpy as np

OUT = sys.argv[1] if len(sys.argv) > 1 else "logs/lie_yolo_dbg"


def load(split="train"):
    imgs = sorted(glob.glob(os.path.join(OUT, "images", split, "*.jpg")))
    rows = []
    for p in imgs:
        lb = os.path.join(OUT, "labels", split,
                          os.path.basename(p)[:-4] + ".txt")
        boxes = []
        if os.path.exists(lb):
            for ln in open(lb, encoding="utf-8"):
                v = ln.split()
                if len(v) == 5:
                    boxes.append(tuple(float(x) for x in v[1:]))
        rows.append((p, boxes))
    return rows


def main():
    rows = load()
    im = cv2.imread(rows[0][0])
    H, W = im.shape[:2]
    print("样本 %d  尺寸 %dx%d" % (len(rows), W, H))

    pos = [r for r in rows if r[1]]
    neg = [r for r in rows if not r[1]]
    print("正 %d  负 %d" % (len(pos), len(neg)))

    # 框尺寸统计（转回像素）
    ws, hs = [], []
    for _, bs in pos:
        for (_, _, bw, bh) in bs:
            ws.append(bw * W)
            hs.append(bh * H)
    if ws:
        print("框宽 px: min %.0f  p50 %.0f  max %.0f" % (min(ws), np.median(ws), max(ws)))
        print("框高 px: min %.0f  p50 %.0f  max %.0f" % (min(hs), np.median(hs), max(hs)))

    # 拼图：6 个正样本画框 + 3 个负样本
    tiles = []
    for p, bs in pos[:6]:
        a = cv2.imread(p).copy()
        for (cx, cy, bw, bh) in bs:
            x0 = int((cx - bw / 2) * W)
            y0 = int((cy - bh / 2) * H)
            cv2.rectangle(a, (x0, y0), (x0 + int(bw * W), y0 + int(bh * H)), (0, 0, 255), 2)
        tiles.append(a)
    for p, _ in neg[:3]:
        tiles.append(cv2.imread(p).copy())
    while len(tiles) < 9:
        tiles.append(np.zeros((H, W, 3), np.uint8))
    sc = 0.62
    small = [cv2.resize(t, None, fx=sc, fy=sc) for t in tiles]
    g = np.full((small[0].shape[0], 6, 3), 255, np.uint8)
    r1 = np.hstack([small[0], g, small[1], g, small[2]])
    r2 = np.hstack([small[3], g, small[4], g, small[5]])
    r3 = np.hstack([small[6], g, small[7], g, small[8]])
    gp = np.full((6, r1.shape[1], 3), 255, np.uint8)
    grid = np.vstack([r1, gp, r2, gp, r3])
    out = os.path.join(OUT, "check_grid.jpg")
    cv2.imwrite(out, grid, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    print("saved:", out, grid.shape)


if __name__ == "__main__":
    main()
