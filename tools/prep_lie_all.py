"""测谎 YOLO 数据集第 1 步：从 bmp 素材抽 250 张种子图、转 jpg、切 8:2、写 data.yaml。

同时输出每张种子图的亮度统计（max / >240 / >210 像素数），用来回答一个前置问题：
**这批 TRACK 帧里到底有没有可标注的目标**。

用法
----
PYTHONPATH=. python tools/prep_lie_all.py --src "C:/Users/43432/Desktop/冒险岛资源/分类/photo1" \
        --out logs/lie_yolo_all --track 200 --count 50
"""
from __future__ import annotations

import argparse
import glob
import os
import random
import re
from collections import defaultdict

import cv2
import numpy as np

RE_T = re.compile(r"_(\d{7})_(\d+\.\d+)s\.bmp$", re.I)


def parse_frame(path: str):
    """文件名 -> (cycle, idx, t)。"""
    m = RE_T.search(os.path.basename(path))
    if not m:
        return None
    cycle = os.path.basename(os.path.dirname(path))
    return cycle, int(m.group(1)), float(m.group(2))


def brightness(img_gray: np.ndarray):
    return int(img_gray.max()), int((img_gray > 240).sum()), int((img_gray > 210).sum())


def imread_u(path: str, flags=cv2.IMREAD_COLOR):
    """Unicode 安全读图：cv2.imread 在 Windows 下走 ANSI，中文路径必然失败。"""
    buf = np.fromfile(path, dtype=np.uint8)
    if buf.size == 0:
        return None
    return cv2.imdecode(buf, flags)


def imwrite_u(path: str, img, params=None) -> bool:
    ext = os.path.splitext(path)[1] or ".jpg"
    ok, buf = cv2.imencode(ext, img, params or [])
    if not ok:
        return False
    buf.tofile(path)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", default="logs/lie_yolo_all")
    ap.add_argument("--track", type=int, default=200, help="纯 TRACK 折射图张数")
    ap.add_argument("--count", type=int, default=50, help="COUNT 白光图张数")
    ap.add_argument("--track-min-t", type=float, default=2.4,
                    help="t>=该值算 TRACK（白光已淡出）")
    ap.add_argument("--count-max-t", type=float, default=1.3,
                    help="t<=该值算 COUNT（白光最强）")
    ap.add_argument("--val-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quality", type=int, default=95)
    ap.add_argument("--ext", default="png", choices=["png", "jpg"],
                    help="png 无损（q95 jpg 实测单通道误差 38~47 灰度，会抹掉 3~6px 细骨架）")
    a = ap.parse_args()

    random.seed(a.seed)
    all_paths = sorted(glob.glob(os.path.join(a.src, "**", "*.bmp"), recursive=True))
    if not all_paths:
        raise SystemExit("源目录没有 bmp：%s" % a.src)

    # ---- 按 t 分类，并按 (cycle, idx) 去重：同一时点两张只留一张 ----
    pool_track, pool_count = [], []
    skipped = 0
    bad_name = 0
    seen = set()
    for p in all_paths:
        info = parse_frame(p)
        if info is None:
            bad_name += 1
            continue
        cycle, idx, t = info
        key = (cycle, idx)
        if key in seen:
            continue
        seen.add(key)
        if t >= a.track_min_t:
            pool_track.append((p, t))
        elif t <= a.count_max_t:
            pool_count.append((p, t))
        else:
            skipped += 1           # 淡出过渡带（1.3~2.4s），两类都不进
    print("源 bmp %d 张（文件名不合规 %d，落在 1.3~2.4s 过渡带 %d）"
          % (len(all_paths), bad_name, skipped))
    print("去重后 TRACK 候选(t>=%.2f) %d 张，COUNT 候选(t<=%.2f) %d 张"
          % (a.track_min_t, len(pool_track), a.count_max_t, len(pool_count)))

    n_tr = min(a.track, len(pool_track))
    n_ct = min(a.count, len(pool_count))
    picked = random.sample(pool_track, n_tr) + random.sample(pool_count, n_ct)
    print("抽中 %d 张（TRACK %d + COUNT %d），seed=%d" % (len(picked), n_tr, n_ct, a.seed))

    n_val = int(round(len(picked) * a.val_ratio))
    splits = {"val": picked[:n_val], "train": picked[n_val:]}

    for split, sub in splits.items():
        for kind in ("images", "labels"):
            os.makedirs(os.path.join(a.out, kind, split), exist_ok=True)

    rows = []
    fail = 0
    for split, sub in splits.items():
        for i, (p, t) in enumerate(sub):
            img = imread_u(p, cv2.IMREAD_COLOR)
            if img is None:
                fail += 1
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            mx, n240, n210 = brightness(gray)
            phase = "COUNT" if t <= a.count_max_t else "TRACK"
            stem = "%s_%s_%05d" % (split, phase.lower(), i)
            ext = "." + a.ext
            params = ([cv2.IMWRITE_JPEG_QUALITY, a.quality] if a.ext == "jpg"
                      else [cv2.IMWRITE_PNG_COMPRESSION, 3])
            imwrite_u(os.path.join(a.out, "images", split, stem + ext), img, params)
            # 预置空标签文件，标注工具直接覆盖写
            open(os.path.join(a.out, "labels", split, stem + ".txt"), "w").close()
            rows.append((split, stem, phase, t, mx, n240, n210, p))

    yaml_path = os.path.join(a.out, "data.yaml")
    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write("path: %s\n" % os.path.abspath(a.out).replace("\\", "/"))
        f.write("train: images/train\nval: images/val\nnc: 1\nnames: ['target']\n")
    print("data.yaml -> %s" % yaml_path)

    # ---- 报告：这批图里有没有可标目标 ----
    print("\n  %-5s %-22s %-6s %6s %4s %7s %7s" %
          ("split", "stem", "phase", "t(s)", "max", ">240", ">210"))
    for r in rows[:8]:
        print("  %-5s %-22s %-6s %6.3f %4d %7d %7d" % r[:7])
    print("  ... 共 %d 张（读图失败 %d）" % (len(rows), fail))

    for phase in ("TRACK", "COUNT"):
        sub = [r for r in rows if r[2] == phase]
        if not sub:
            continue
        mxs = np.array([r[4] for r in sub])
        n240 = np.array([r[5] for r in sub])
        n210 = np.array([r[6] for r in sub])
        print("\n  [%s] %d 张：max 灰度 p0=%d p50=%d p100=%d | >240 像素 p50=%.0f "
              "有>240 的图 %d/%d | >210 像素 p50=%.0f"
              % (phase, len(sub), int(mxs.min()), int(np.median(mxs)), int(mxs.max()),
                 float(np.median(n240)), int((n240 > 0).sum()), len(sub),
                 float(np.median(n210))))

    csv_path = os.path.join(a.out, "seed_stats.csv")
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("split,stem,phase,t,max_ gray,n_gt240,n_gt210,src\n")
        for r in rows:
            f.write("%s,%s,%s,%.3f,%d,%d,%d,%s\n" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]))
    print("\n逐张统计 -> %s" % csv_path)
    print("图片 -> %s/images/{train,val}  标签位 -> %s/labels/{train,val}"
          % (a.out, a.out))


if __name__ == "__main__":
    main()
