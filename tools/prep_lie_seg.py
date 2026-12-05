"""测谎 YOLO 数据集 —— 片段化抽样（按周期顺序抽、按整周期切 train/val）。

为什么要片段化
--------------
单张静态图里，透明折射边和岩石纹理几乎融为一体，人眼很难判定「哪一块是目标」。
但**同一周期内按时间顺序前后翻看**，人眼对「移动和形变」极敏感，原本看不清的
轮廓会立刻跳出来，标注既快又准。

两个必须避开的坑（本脚本都处理了）
----------------------------------
1. **不要全用同一段连续帧训练**：如果 70 张全来自连续 2~3 秒，背景几乎一样，
   模型会死记那块石头纹理。→ 从多个不同周期抽样，背景天然有变化。
2. **按「周期」切 train/val，不能随机打散**：同一周期的相邻帧若分落 train 和 val，
   验证分会虚高（模型见过「旁边那一帧」）。→ 整个周期只进一边。

素材结构（实测）
----------------
每周期 40 张 = 20 个时点 × 2 张（同周期内相隔约 10ms），时点间隔 **0.6s**，
t 覆盖 0.01~11.43s；``t >= 2.4`` 的 TRACK 时点有 **16 个**。
所以「周期内顺序抽 14 帧」= 覆盖 2.43~10.22s、间隔 0.6s（真身位移约 66px/帧）。

用法
----
PYTHONPATH=. python tools/prep_lie_seg.py --cycles 6 --per-cycle 14 --val-cycles 1
PYTHONPATH=. python tools/prep_lie_seg.py --merge-old logs/lie_yolo_try   # 并入已标的旧集
"""
from __future__ import annotations

import argparse
import glob
import os
import random
import re
import shutil

import cv2
import numpy as np


def imread_u(path: str, flags=cv2.IMREAD_COLOR):
    """Unicode 安全读图：素材路径含中文，cv2.imread 在 Windows 走 ANSI 会失败。"""
    try:
        buf = np.fromfile(path, dtype=np.uint8)
        return cv2.imdecode(buf, flags) if buf.size else None
    except OSError:
        return None


def imwrite_u(path: str, img, params=None) -> bool:
    ext = os.path.splitext(path)[1] or ".png"
    ok, buf = cv2.imencode(ext, img, params or [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        return False
    buf.tofile(path)
    return True


FRAME_RE = re.compile(r"^(cycle_\d+)_(\d+)_([\d.]+)s\.bmp$")


def scan_cycles(src: str, track_min_t: float):
    """返回 {cycle: [(t, idx, path)]}，只保留 TRACK 段；同一时点只取第一张。"""
    out: dict[str, dict[float, tuple[int, str]]] = {}
    for p in glob.glob(os.path.join(src, "cycle_*", "*.bmp")):
        m = FRAME_RE.match(os.path.basename(p))
        if not m:
            continue
        cyc, idx, t = m.group(1), int(m.group(2)), float(m.group(3))
        if t < track_min_t:
            continue
        # 同一时点的两张（相隔 10ms）t 略不同，用 round(2) 归并后取 idx 小的
        key = round(t, 1)
        slot = out.setdefault(cyc, {})
        if key not in slot or idx < slot[key][0]:
            slot[key] = (idx, p, t)
    return {c: sorted(v.values(), key=lambda x: x[2]) for c, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1")
    ap.add_argument("--out", default="logs/lie_yolo_seg")
    ap.add_argument("--cycles", type=int, default=6, help="抽几个完整周期（建议 5~8）")
    ap.add_argument("--per-cycle", type=int, default=14, help="每个周期按顺序抽几帧")
    ap.add_argument("--val-cycles", type=int, default=1,
                    help="几个完整周期划进 val（整周期只进一边，防泄漏）")
    ap.add_argument("--track-min-t", type=float, default=2.4)
    ap.add_argument("--seed", type=int, default=23)
    ap.add_argument("--merge-old", default="", help="已标好的旧数据集目录，整批并入 train")
    a = ap.parse_args()

    cycles = scan_cycles(a.src, a.track_min_t)
    usable = sorted([c for c, v in cycles.items() if len(v) >= a.per_cycle],
                    key=lambda c: c)
    print("素材周期 %d 个，其中 TRACK 时点 >= %d 的 %d 个"
          % (len(cycles), a.per_cycle, len(usable)))
    if len(usable) < a.cycles:
        raise SystemExit("可用周期不足（需要 %d）" % a.cycles)

    random.Random(a.seed).shuffle(usable)
    picked = usable[:a.cycles]
    # 按周期名排序后切：最后 val_cycles 个周期整体进 val
    picked.sort()
    val_cycles = set(picked[-a.val_cycles:]) if a.val_cycles else set()

    for kind in ("images", "labels"):
        for sp in ("train", "val"):
            os.makedirs(os.path.join(a.out, kind, sp), exist_ok=True)

    stats = {"train": 0, "val": 0}
    skipped = 0
    print("\n  周期           帧数  划分  时间范围")
    for cyc in picked:
        sp = "val" if cyc in val_cycles else "train"
        frames = cycles[cyc][: a.per_cycle]
        n = 0
        for _idx, path, t in frames:
            img = imread_u(path)
            if img is None:
                skipped += 1
                continue
            stem = "seg_%s_%s_%04d" % (sp, cyc, n)
            if not imwrite_u(os.path.join(a.out, "images", sp, stem + ".png"), img):
                skipped += 1
                continue
            open(os.path.join(a.out, "labels", sp, stem + ".txt"), "w").close()
            n += 1
        stats[sp] += n
        print("  %-14s %4d  %-5s %.2f~%.2fs"
              % (cyc, n, sp, frames[0][2], frames[-1][2]))

    # 旧数据集整批并入 train（它跨 59 个周期，作为背景多样性补充；
    # 不参与 val，所以旧集里的「3 个周期重叠」也就不构成泄漏了）
    merged = 0
    if a.merge_old:
        for kind, sub in (("images", "images"), ("labels", "labels")):
            src_dir = os.path.join(a.merge_old, kind)
            dst_dir = os.path.join(a.out, kind, "train")
            for sp in ("train", "val"):
                for p in glob.glob(os.path.join(src_dir, sp, "*")):
                    ext = os.path.splitext(p)[1]
                    if ext not in (".png", ".jpg", ".txt"):
                        continue
                    name = "old_%s_%s" % (sp, os.path.basename(p))
                    shutil.copyfile(p, os.path.join(dst_dir, name))
                    if ext != ".txt":
                        merged += 1
        print("\n  旧集并入 train：%d 张（标注随同名 txt 一起复制）" % merged)

    with open(os.path.join(a.out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write("path: %s\ntrain: images/train\nval: images/val\nnc: 1\nnames: ['target']\n"
                % os.path.abspath(a.out).replace("\\", "/"))

    print("\n  合计：train %d 张 / val %d 张%s（读图失败 %d）"
          % (stats["train"] + merged, stats["val"], "" if not merged else
             "（其中新片段 %d + 旧集 %d）" % (stats["train"], merged), skipped))
    print("  划分依据：%s 整周期进 val，其余整周期进 train，无同周期泄漏"
          % (", ".join(sorted(val_cycles)) or "无"))
    print("  标注目录：%s/images/{train,val} -> labels/{train,val}" % a.out)
    print("  启动标注：PYTHONPATH=. python tools/label_lie.py --root %s" % a.out)


if __name__ == "__main__":
    main()
