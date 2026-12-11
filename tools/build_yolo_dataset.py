# -*- coding: utf-8 -*-
"""YOLO 训练集合成器：RGBA 精灵 × 实机背景 → 自动标注数据集。

为什么是合成而不是标注实机帧：
1. 手上有 7 种怪的 WZ 原始帧（RGBA + alpha），贴到实机背景上**标注是真值**，
   不需要人工框，也不会有「漏框 = 假负样本」这种标注噪声；
2. 实机帧做标注要人肉框 1000+ 张，而且现有 `Matcher` 有漏检，会把漏掉的怪标成背景。

背景怎么来（用户 2026-12-10 确认）：
- `logs/hunt_full.png` 等实机整帧 + `logs/_yolo_bg/raw_*.png`；
- 背景里的原怪先用 `Matcher` 检出来再 `inpaint` 抹掉，否则合成图上会留着**未标注的怪**
  —— 那是 YOLO 最怕的假负样本（会让模型学会「这种样子不是怪」）。

落点分布（用户提醒）：70% 贴地面带、20% 浮空、10% 任意；`exclude_rects`（小地图/底栏）
区域内不贴，避免 YOLO 把 UI 图标学成怪。

`die1` 帧已在 `core/mobs.py:KEEP_ACTS` 阶段剔除，本脚本只吃 `assets/mobs/<id>/frames/*.png`。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core import mobs as moblib

# 合成原图尺寸 = 实机抓帧尺寸（训练时再由 ultralytics letterbox）
CANVAS_W, CANVAS_H = 1366, 768

# 与 config.mobdetect.exclude_rects 保持一致：这些区域不贴怪
EXCLUDE = [(0.00, 0.00, 0.10, 0.25), (0.00, 0.90, 1.00, 1.00)]


def _hit_exclude(cx: float, cy: float, w: float, h: float) -> bool:
    for x0, y0, x1, y1 in EXCLUDE:
        if (cx + w / 2 > x0 * CANVAS_W and cx - w / 2 < x1 * CANVAS_W and
                cy + h / 2 > y0 * CANVAS_H and cy - h / 2 < y1 * CANVAS_H):
            return True
    return False


def _imwrite_jpg(path: str, img: np.ndarray, quality: int) -> bool:
    """中文路径必须走 imencode + tofile（cv2.imwrite 读不了中文路径）。"""
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        return False
    buf.tofile(path)
    return True


# --------------------------------------------------------------------- 背景池

def _loose_matcher(mob_ids):
    """宽松档 Matcher：背景清理宁可多抹（抹多只损失纹理），绝不能漏。

    实测默认档 verify 0.42 / fine 0.65 在满屏 20+ 只蓝蜗牛的画面上只检出 13 只
    （小怪露一半、被草叶挡、贴图更暗），漏掉的那些会以「未标注的怪」留在背景里，
    成为 YOLO 最怕的假负样本。
    """
    from core.config import load
    from core.matcher import Matcher
    m = Matcher(load(), only=set(mob_ids))
    m.verify_gate = 0.25
    m.fine_gate = 0.55
    return m


def _boxes_of(m, frame: np.ndarray, pad: int = 24):
    """返回 [(x, y, w, h, mob_id), ...]，pad 用于抹除时外扩。"""
    res = m.detect(frame)
    out = []
    for d in res.detections:
        x, y, w, h = d.box
        out.append((max(0, x - pad), max(0, y - pad), w + 2 * pad, h + 2 * pad, d.mob_id))
    return out


def _free_crop(rng, W: int, H: int, keep: float, boxes):
    """在 [W,H] 里找一个 keep 比例大小、且不与任何怪框相交的裁剪窗。"""
    cw, ch = int(W * keep), int(H * keep)
    for _ in range(160):
        x = rng.randint(0, max(0, W - cw))
        y = rng.randint(0, max(0, H - ch))
        if all(x + cw <= bx or x >= bx + bw or y + ch <= by or y >= by + bh
               for bx, by, bw, bh, _mid in boxes):
            return x, y, cw, ch
    return None


def prepare_backgrounds(bg_out: str, mob_ids, extra_globs=(), n_per_src: int = 6) -> list:
    """提取背景 view，并把 view 里**没裁干净的怪**连同框一起写进 sidecar json。

    走过的弯路（都验证过，别再试）：
    - inpaint 整帧：满屏 20 只怪的帧，宽松 Matcher 只检出 15~17 只，剩下的怪形
      会成为「未标注的怪」= YOLO 最怕的假负样本；
    - 同纹理平移补丁：天空里会露出绿色/棕色矩形块（源块来自别的地形），比残留更糟；
    - 严格丢弃有残留的 view：24 张满屏怪帧一张都挤不出来（覆盖不了背景多样性）。

    所以改成「检出 ≤3 只就留下，并把检出框当**真值标注**写进 sidecar」：
    背景里本来就是真实的怪，标进去既不浪费，也不会让模型学成背景。
    只有检出 >3 只（说明这块根本不干净）才丢弃。
    """
    os.makedirs(bg_out, exist_ok=True)
    cached = sorted(glob.glob(os.path.join(bg_out, "view_*.png")))
    if cached:
        print("[背景] 复用缓存 %d 张 view（删 %s 可重做）" % (len(cached), bg_out))
        return cached

    srcs = []
    for p in ("logs/hunt_full.png", "logs/arrived_full.png", "logs/chk_full.png"):
        if os.path.exists(p):
            srcs.append(p)
    for g in extra_globs:
        srcs.extend(sorted(glob.glob(g)))
    srcs = [p for p in dict.fromkeys(srcs)]
    print("[背景] 源 %d 张" % len(srcs))

    m = _loose_matcher(mob_ids)
    rng = random.Random(20261210)
    out = []
    for i, p in enumerate(srcs):
        im = moblib.imread_any(p)
        if im is None:
            continue
        if im.ndim == 2:
            im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
        im = np.ascontiguousarray(im[:, :, :3])
        if im.shape[:2] != (CANVAS_H, CANVAS_W):
            im = cv2.resize(im, (CANVAS_W, CANVAS_H), interpolation=cv2.INTER_AREA)
        boxes = _boxes_of(m, im, pad=10)
        got = 0
        for _ in range(n_per_src * 12):
            if got >= n_per_src:
                break
            keep = rng.choice([0.85, 0.75, 0.65, 0.55, 0.47])
            win = _free_crop(rng, CANVAS_W, CANVAS_H, keep, boxes)
            if win is None:
                continue
            x, y, cw, ch = win
            view = cv2.resize(im[y:y + ch, x:x + cw], (CANVAS_W, CANVAS_H),
                              interpolation=cv2.INTER_LINEAR)
            left = _boxes_of(m, view, pad=0)
            if len(left) > 3:
                continue
            q = os.path.join(bg_out, "view_%02d_%d.png" % (i, got))
            moblib.imwrite_any(q, view)
            # sidecar：view 坐标系下的真实残怪框，合成时并入 labels
            with open(os.path.join(bg_out, "view_%02d_%d.json" % (i, got)), "w",
                      encoding="utf-8") as f:
                json.dump([[mid, bx, by, bw, bh] for bx, by, bw, bh, mid in left], f)
            out.append(q)
            got += 1
        print("    %s: 检出 %d 只，出 %d 张 view（含残怪侧录）"
              % (os.path.basename(p), len(boxes), got))
    m.close()
    if not out:
        raise SystemExit("没有可用的背景 view")
    print("[背景] view %d 张 -> %s" % (len(out), bg_out))
    return out


def load_sprites(mob_ids) -> dict:
    """{mob_id: [(rgb, alpha), ...]}，只取 KEEP_ACTS（die1 早被 mobs.py 剔掉）。"""
    lib = {}
    for mid in mob_ids:
        root = os.path.join("assets", "mobs", str(mid), "frames")
        items = []
        for p in sorted(glob.glob(os.path.join(root, "*.png"))):
            im = moblib.imread_any(p)
            if im is None or im.ndim != 3 or im.shape[2] != 4:
                continue
            items.append((im[:, :, :3], im[:, :, 3]))
        if items:
            lib[mid] = items
        else:
            print("  !! %d 无帧素材" % mid)
    return lib


# --------------------------------------------------------------------- 合成

def _rand_place(rng: random.Random, w: int, h: int):
    """返回贴图左上角 (x, y)：70% 地面带 / 20% 浮空 / 10% 任意。"""
    for _ in range(24):
        r = rng.random()
        if r < 0.70:
            cy = rng.uniform(0.58, 0.87) * CANVAS_H
        elif r < 0.90:
            cy = rng.uniform(0.30, 0.58) * CANVAS_H
        else:
            cy = rng.uniform(0.18, 0.87) * CANVAS_H
        cx = rng.uniform(0.04, 0.96) * CANVAS_W
        if not _hit_exclude(cx, cy, w, h):
            x = int(cx - w / 2)
            y = int(cy - h / 2)
            if 0 <= x and x + w <= CANVAS_W and 0 <= y and y + h <= CANVAS_H:
                return x, y
    return None


def _paste(canvas: np.ndarray, rgb: np.ndarray, a: np.ndarray, x: int, y: int) -> None:
    h, w = a.shape[:2]
    roi = canvas[y:y + h, x:x + w]
    af = (a.astype(np.float32) / 255.0)[:, :, None]
    roi[:] = (rgb.astype(np.float32) * af + roi.astype(np.float32) * (1.0 - af)).astype(np.uint8)


def _jitter(bg: np.ndarray, rng: random.Random) -> np.ndarray:
    """亮度/对比度/色相轻微抖动，拓宽背景分布。"""
    out = bg.astype(np.float32)
    out *= rng.uniform(0.88, 1.10)                       # 亮度
    mean = float(out.mean())
    out = (out - mean) * rng.uniform(0.92, 1.08) + mean   # 对比度
    out = np.clip(out, 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.int16)
        hsv[:, :, 0] = (hsv[:, :, 0] + rng.randint(-6, 6)) % 180
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * rng.uniform(0.9, 1.1), 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    return out


def build(args) -> None:
    mob_ids = [int(v) for v in args.mob_ids.split(",") if v.strip()]
    names = {t.mob_id: t.name for t in moblib.load_all(os.path.join("assets", "mobs"))
             if t.mob_id in set(mob_ids)}
    print("[类] %d 种：%s" % (len(mob_ids), {i: names.get(i, "?") for i in mob_ids}))

    bgs = prepare_backgrounds(os.path.join(args.out, "_bg"), mob_ids,
                              extra_globs=["logs/_yolo_bg/raw_*.png"])
    if not bgs:
        raise SystemExit("没有可用背景")
    sprites = load_sprites(mob_ids)
    if not sprites:
        raise SystemExit("没有可用精灵")

    rng = random.Random(args.seed)
    n_val = int(args.n * args.val_ratio)
    for split, count in (("train", args.n - n_val), ("val", n_val)):
        os.makedirs(os.path.join(args.out, "images", split), exist_ok=True)
        os.makedirs(os.path.join(args.out, "labels", split), exist_ok=True)

    made = {"train": 0, "val": 0}
    boxes_total = 0
    n_train = args.n - n_val
    val_stride = max(2, round(1.0 / max(1e-6, args.val_ratio)))
    for i in range(args.n):
        # 每 val_stride 张放一张进 val；train 配额用完后剩下的全给 val
        want_val = (i % val_stride == 0 and made["val"] < n_val) or made["train"] >= n_train
        split = "val" if want_val else "train"
        bgp = rng.choice(bgs)
        bg = moblib.imread_any(bgp)
        if bg is None:
            continue
        if bg.shape[1] != CANVAS_W or bg.shape[0] != CANVAS_H:
            bg = cv2.resize(bg, (CANVAS_W, CANVAS_H), interpolation=cv2.INTER_AREA)
        canvas = _jitter(np.ascontiguousarray(bg), rng)
        flip = rng.random() < 0.5
        if flip:
            canvas = np.ascontiguousarray(canvas[:, ::-1])

        # 背景 view 里没裁干净的残怪：sidecar 里带着真值框，一并标进 labels。
        # 不标的话它们就是「未标注的怪」= 假负样本，YOLO 会学成「这种样子不是目标」。
        placed = []
        labels = []
        side = os.path.splitext(bgp)[0] + ".json"
        if os.path.exists(side):
            try:
                with open(side, encoding="utf-8") as f:
                    for mid, bx, by, bw, bh in json.load(f):
                        if mid not in mob_ids:
                            continue
                        if flip:
                            bx = CANVAS_W - bx - bw
                        bx, by = max(0, bx), max(0, by)
                        bw = min(bw, CANVAS_W - bx)
                        bh = min(bh, CANVAS_H - by)
                        if bw < 8 or bh < 8:
                            continue
                        placed.append((int(bx), int(by), int(bw), int(bh)))
                        labels.append("%d %.6f %.6f %.6f %.6f" % (
                            mob_ids.index(mid), (bx + bw / 2) / CANVAS_W,
                            (by + bh / 2) / CANVAS_H, bw / CANVAS_W, bh / CANVAS_H))
            except Exception as e:
                print("  !! sidecar 读取失败 %s（%s）" % (side, e))

        k = rng.randint(args.min_mobs, args.max_mobs)
        for _ in range(k * 3):
            if len(placed) >= k:
                break
            mid = rng.choice([m for m in mob_ids if m in sprites])
            rgb, a = rng.choice(sprites[mid])
            sc = rng.uniform(0.85, 1.15)
            w = max(8, int(round(rgb.shape[1] * sc)))
            h = max(8, int(round(rgb.shape[0] * sc)))
            rgb2 = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_LINEAR)
            a2 = cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)
            if rng.random() < 0.5:
                rgb2 = np.ascontiguousarray(rgb2[:, ::-1])
                a2 = np.ascontiguousarray(a2[:, ::-1])
            pos = _rand_place(rng, w, h)
            if pos is None:
                continue
            x, y = pos
            if any(not (x + w + 6 <= px or x >= px + pw + 6 or
                        y + h + 6 <= py or y >= py + ph + 6)
                   for px, py, pw, ph in placed):
                continue
            _paste(canvas, rgb2, a2, x, y)
            placed.append((x, y, w, h))
            cls = mob_ids.index(mid)
            labels.append("%d %.6f %.6f %.6f %.6f" % (
                cls, (x + w / 2) / CANVAS_W, (y + h / 2) / CANVAS_H,
                w / CANVAS_W, h / CANVAS_H))

        if not labels:
            continue
        stem = "%s_%05d" % (split, made[split])
        _imwrite_jpg(os.path.join(args.out, "images", split, stem + ".jpg"), canvas, args.jpeg)
        with open(os.path.join(args.out, "labels", split, stem + ".txt"), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(labels))
        made[split] += 1
        boxes_total += len(labels)
        if (i + 1) % 200 == 0:
            print("  %d/%d  train %d val %d  框 %d" % (i + 1, args.n, made["train"],
                                                       made["val"], boxes_total))

    with open(os.path.join(args.out, "classes.json"), "w", encoding="utf-8") as f:
        json.dump({"mob_ids": mob_ids,
                   "names": [names.get(i, str(i)) for i in mob_ids]}, f,
                  ensure_ascii=False, indent=2)
    yaml = ("path: %s\n" % os.path.abspath(args.out) +
            "train: images/train\nval: images/val\n" +
            "nc: %d\n" % len(mob_ids) +
            "names: [%s]\n" % ", ".join("'%d'" % i for i in mob_ids))
    with open(os.path.join(args.out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(yaml)
    print("[完] train %d / val %d，框 %d，%s" % (made["train"], made["val"], boxes_total, args.out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/yolo_mobs")
    ap.add_argument("--mob-ids", default="100101,120100,130100,130101,210100,1110100,1210102")
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--val-ratio", type=float, default=0.15)
    ap.add_argument("--min-mobs", type=int, default=2)
    ap.add_argument("--max-mobs", type=int, default=7)
    ap.add_argument("--jpeg", type=int, default=92)
    ap.add_argument("--seed", type=int, default=20261210)
    build(ap.parse_args())


if __name__ == "__main__":
    main()
