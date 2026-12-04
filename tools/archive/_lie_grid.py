"""一次性探针：把录屏按固定间隔抽样拼成网格图，用来人眼找测谎弹窗出现的位置。

不进仓库（.gitignore 里 tools/_*.py 已排除）。
"""
import os
import sys

import cv2
import numpy as np

SRC = r"C:/Users/43432/Videos/NVIDIA/Desktop/Desktop 2026.12.03 - 09.58.32.01.mp4"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "logs", "lie_grid.png")

COLS, ROWS = 8, 6           # 48 格
TW, TH = 320, 180


def main() -> None:
    cap = cv2.VideoCapture(SRC)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 60.0
    step = max(1, n // (COLS * ROWS))
    tiles = []
    for i in range(COLS * ROWS):
        idx = min(n - 1, i * step)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok:
            break
        t = fr.copy()
        cv2.rectangle(t, (0, 0), (150, 26), (0, 0, 0), -1)
        cv2.putText(t, "%.2fs #%d" % (idx / fps, idx), (6, 19),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
        tiles.append(cv2.resize(t, (TW, TH), interpolation=cv2.INTER_AREA))
    cap.release()

    while len(tiles) < COLS * ROWS:
        tiles.append(np.zeros((TH, TW, 3), np.uint8))
    rows = [np.hstack(tiles[r * COLS:(r + 1) * COLS]) for r in range(ROWS)]
    grid = np.vstack(rows)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    cv2.imwrite(OUT, grid)
    print("step=%d frames, grid -> %s  %dx%d" % (step, OUT, grid.shape[1], grid.shape[0]))


if __name__ == "__main__":
    sys.exit(main())
