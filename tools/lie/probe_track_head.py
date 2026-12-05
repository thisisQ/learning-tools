"""TRACK 头 2 秒差分：白形淡出那一刀有没有拖出一块偏心结构（只读）。

问题：TRACK 前 0.5P（6.27s）整周期残差物理无信息，因为 `t-P` 落在 COUNT 段，
差的只是「不透明白形 -> 透明折射」的渲染切换。那么目标离开盘心那一刻的
方向 θ0 到底有没有物理观测量？

依据：COUNT 末帧（白形淡出前）目标静止在盘心（实测质心离盘心 1.2~1.6px）。
TRACK 开始后若目标真的以 ~100px/s 离开，则「参考帧 vs 当前帧」的差分会同时
出现两处：
  - 盘心：白形消失留下的强差（固定不动，面积 7000+）
  - 目标当前位置：折射出现造成的差（会随时间外移）
与整周期残差相比，参考帧只差 0~1.5s，目标位移 0~150px，背景旋转量也小一个量级。

做法：ref = COUNT 末帧（面积 >4000 的最后一帧）-> phaseCorrelate 把当前帧对齐
      到 ref -> absdiff -> valid 归一化 -> 遮盘心 r<R0 -> 提 top3 峰 -> 逐帧打表
      + montage 热图。

不改 core/，纯只读。
"""
import argparse
import glob
import math
import os
import re

import cv2
import numpy as np

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    out.sort(key=lambda r: r[1])
    return out


def white_area(img):
    b, g, r = cv2.split(img)
    m = ((b > 195) & (g > 195) & (r > 195)).astype(np.uint8)
    m[:150, :] = 0
    return int(cv2.morphologyEx(m, cv2.MORPH_OPEN,
                                np.ones((5, 5), np.uint8)).sum())


def gray(p):
    im = cv2.imread(p)
    if im is None:
        return None
    return cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)


def peaks_of(z, topk, nms, vmin):
    out = []
    w = z.copy()
    for _ in range(topk):
        idx = np.unravel_index(int(np.argmax(w)), w.shape)
        v = float(w[idx])
        if v < vmin:
            break
        y, x = int(idx[0]), int(idx[1])
        out.append((x, y, v))
        cv2.circle(w, (x, y), nms, -1e9, -1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", action="append", required=True)
    ap.add_argument("--head", type=float, default=2.0, help="看 TRACK 头几秒")
    ap.add_argument("--blank-r", type=int, default=70, help="遮掉盘心半径（白形消失差）")
    ap.add_argument("--ksize", type=int, default=27)
    ap.add_argument("--nms", type=int, default=80)
    ap.add_argument("--center", default="375,250")
    ap.add_argument("--outdir", default="logs/head")
    ap.add_argument("--dump", type=int, default=0, help="montage 列数，0=不出图")
    a = ap.parse_args()

    cx, cy = [float(v) for v in a.center.split(",")]
    os.makedirs(a.outdir, exist_ok=True)

    for d in a.dir:
        fr = frames(d)
        if not fr:
            continue
        # ref = 白形面积 >4000 的最后一帧（淡出前）
        ref_i, ref_area = None, 0
        for i, (n, t, p) in enumerate(fr):
            g = gray(p)
            if g is None:
                continue
            ar = white_area(fr[i][2] and cv2.imread(p, cv2.IMREAD_COLOR))
            if ar > 4000:
                ref_i = i
            elif ref_i is not None and i - ref_i > 3:
                break
        if ref_i is None:
            print("%s 找不到 COUNT 白形参考帧" % d)
            continue

        ref = gray(fr[ref_i][2])
        t_ref = fr[ref_i][1]
        print("=== %s ===" % d)
        print("  参考帧 %s（白形面积 %d）" % (os.path.basename(fr[ref_i][2]),
                                        white_area(cv2.imread(fr[ref_i][2]))))
        print("  %7s %8s %9s %9s %8s  %s"
              % ("t-trk", "dx,dy", "块1(离盘心)", "块2(离盘心)", "max", "块3"))
        rows, panels = [], []
        trk = [(n, t, p) for n, t, p in fr[ref_i + 4:]
               if t - t_ref <= a.head + 0.2]
        for n, t, p in trk:
            cur = gray(p)
            if cur is None:
                continue
            (dx, dy), resp = cv2.phaseCorrelate(ref, cur)
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            rw = cv2.warpAffine(ref, M, (ref.shape[1], ref.shape[0]),
                                flags=cv2.INTER_LINEAR, borderValue=0)
            vd = cv2.warpAffine(np.ones_like(ref), M,
                                (ref.shape[1], ref.shape[0]),
                                flags=cv2.INTER_NEAREST, borderValue=0)
            D = np.abs(cur - rw) * vd
            S = cv2.boxFilter(D, -1, (a.ksize, a.ksize))
            S = S / np.maximum(cv2.boxFilter(vd, -1, (a.ksize, a.ksize)), 1e-3)
            S[vd < 0.99] = 0
            # 遮盘心：白形消失差全都堆在这里，不遮会盖住一切
            yy, xx = np.mgrid[0:S.shape[0], 0:S.shape[1]]
            S[np.hypot(xx - cx, yy - cy) < a.blank_r] = 0
            pk = peaks_of(S, 3, a.nms, vmin=1.0)
            if not pk:
                continue
            r1 = math.hypot(pk[0][0] - cx, pk[0][1] - cy)
            s2 = "-"
            r2 = float("nan")
            if len(pk) > 1:
                r2 = math.hypot(pk[1][0] - cx, pk[1][1] - cy)
                s2 = "(%3d,%3d) r=%5.1f v=%5.1f" % (pk[1][0], pk[1][1], r2, pk[1][2])
            s3 = ""
            if len(pk) > 2:
                s3 = "(%3d,%3d) r=%5.1f v=%5.1f" % (
                    pk[2][0], pk[2][1],
                    math.hypot(pk[2][0] - cx, pk[2][1] - cy), pk[2][2])
            rows.append(dict(t=t - t_ref, x=pk[0][0], y=pk[0][1], r=r1,
                             r2=r2, max=float(S.max()),
                             x2=pk[1][0] if len(pk) > 1 else None,
                             y2=pk[1][1] if len(pk) > 1 else None))
            print("  %7.2f %8s %9s %9s %8.1f  %s"
                  % (t - t_ref, "%.1f,%.1f" % (dx, dy),
                     "(%3d,%3d) r=%5.1f" % (pk[0][0], pk[0][1], r1),
                     s2, S.max(), s3))
            if a.dump and len(panels) < a.dump * 3:
                v = (S / max(S.max(), 1e-6) * 255).clip(0, 255).astype(np.uint8)
                img = cv2.applyColorMap(v, cv2.COLORMAP_TURBO)
                cv2.putText(img, "%.2fs" % (t - t_ref), (8, 22),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
                panels.append(img)
        if rows:
            r1 = np.array([r["r"] for r in rows if not math.isnan(r["r"])])
            r2 = np.array([r["r2"] for r in rows if not math.isnan(r["r2"])])
            print("  块1 离盘心: %s" % " ".join("%.0f" % v for v in r1))
            if len(r2):
                print("  块2 离盘心: %s" % " ".join("%.0f" % v for v in r2))
                print("  块2 存在率 %.0f%%，块2 r 范围 %.0f~%.0f"
                      % (100 * len(r2) / len(rows), r2.min(), r2.max()))
        if panels:
            cols = a.dump
            while len(panels) % cols:
                panels.append(np.zeros_like(panels[0]))
            grid = np.vstack([np.hstack(panels[i:i + cols])
                              for i in range(0, len(panels), cols)])
            op = os.path.join(a.outdir, "head_%s.png" % os.path.basename(d))
            cv2.imwrite(op, grid)
            print("  图 -> %s" % op)
        print()


if __name__ == "__main__":
    main()
