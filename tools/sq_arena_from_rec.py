"""把整窗实机录像裁成 750x500 arena + 生成游标真值 npy（只读转换，不改现役）。

用途：让 probe_yolo_pick.py / probe_square_arena.py 能直接吃方盘（折纸纹理）
实机录像，口径与圆盘 rec_success 完全一致。

输入
----
整窗录像（如 logs/_gemini_live/real1/frames.avi，1366x768）
arena 左上角（由 ArenaLocator 给出，方盘实测 (309,116)）
游标 pickle：[(frame, x, y, area), ...]，x<0 表示该帧没提出来（盘内绿精灵质心）

输出
----
<out>/arena.avi        无损 FFV1，帧 0 = 源录像的 --start 帧
<out>/gt_cursor.npy    float32 [N,3]，行 i = arena 帧 i，列 = flag,x,y

用法
----
PYTHONPATH=. python tools/sq_arena_from_rec.py \
  --avi logs/_gemini_live/real1/frames.avi --cursor logs/_sq/_cursor.pkl \
  --start 480 --end 1800 --ox 309 --oy 116 --out logs/_sq
"""
from __future__ import annotations

import argparse
import os
import pickle

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--avi", default="logs/_gemini_live/real1/frames.avi")
    ap.add_argument("--cursor", default="logs/_sq/_cursor.pkl")
    ap.add_argument("--start", type=int, default=480)
    ap.add_argument("--end", type=int, default=1800)
    ap.add_argument("--ox", type=int, default=309)
    ap.add_argument("--oy", type=int, default=116)
    ap.add_argument("--w", type=int, default=750)
    ap.add_argument("--h", type=int, default=500)
    ap.add_argument("--fps", type=float, default=60.0)
    ap.add_argument("--out", default="logs/_sq")
    a = ap.parse_args()

    cur = {f: (x, y) for f, x, y, _ in pickle.load(open(a.cursor, "rb")) if x >= 0}
    os.makedirs(a.out, exist_ok=True)
    avi_out = os.path.join(a.out, "arena.avi")
    npy_out = os.path.join(a.out, "gt_cursor.npy")

    cap = cv2.VideoCapture(a.avi)
    # FFV1 无损：YOLO 检测对压缩伪影敏感，jpg 单通道最大误差可到 38~47 灰度
    vw = cv2.VideoWriter(avi_out, cv2.VideoWriter_fourcc(*"FFV1"),
                         a.fps, (a.w, a.h))
    rows = []
    i = k = nfit = 0
    while i < a.end:
        ok, f = cap.read()
        if not ok:
            break
        if i >= a.start:
            vw.write(f[a.oy:a.oy + a.h, a.ox:a.ox + a.w])
            if i in cur:
                rows.append([1.0, cur[i][0], cur[i][1]])
                nfit += 1
            else:
                rows.append([0.0, 0.0, 0.0])
            k += 1
        i += 1
    cap.release()
    vw.release()
    np.save(npy_out, np.array(rows, np.float32))

    print("arena.avi  帧 %d  真值 %d (%.1f%%)  %.1f MB"
          % (k, nfit, 100.0 * nfit / max(1, k),
             os.path.getsize(avi_out) / 1048576.0))
    print("gt_cursor.npy  %d 行 -> %s" % (len(rows), npy_out))
    chk = cv2.VideoCapture(avi_out)
    ok, f0 = chk.read()
    print("回读 %s  总帧 %d"
          % (f0.shape if ok else "FAIL", int(chk.get(cv2.CAP_PROP_FRAME_COUNT))))
    chk.release()


if __name__ == "__main__":
    main()
