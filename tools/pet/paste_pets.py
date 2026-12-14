# -*- coding: utf-8 -*-
"""把带装备的宠物贴片贴进 YOLO 数据集（只贴图，不写标注）。

宠物在实机里跟随角色，所以优先贴在主角色脚边；贴片尺度 1:1（客户端原始像素），
不缩放、不画框，让模型学会"脚边这只不是人也不是怪"。

用法：
    python tools/pet/paste_pets.py --src data/wz_yolo/wz_v5_152404 --dst data/wz_yolo/wz_v6_auto
"""
import os
import json
import shutil
import random
import argparse

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPRITE_DIR = os.path.join(ROOT, "data", "pet_sprite")

MIN_IOU_BLOCK = 0.10      # 与已有标注框重叠超过这个比例就换位置
CANDIDATES = 12


def person_class(dataset_dir):
    """主角色类号跟着 label 名走 —— 类顺序变了也不会静默贴错位置。

    生成器（WZ_YOLO_Suite）只产 data.yaml，没有 classes.json；两者都认，
    都找不到才退回 ["7"]（历史 v6 类表的位置），并明确报出来。

    **返回列表**：v1.6.1 起主角色被拆成「主角色_左 / 主角色_右 / 主角色_中」
    三个方向类，原来按 "主角色" 精确匹配会一个都找不到（退回 7，贴片数恒为 0）。
    这里按前缀取全部，三个方向的框都算同一个人。
    """
    import yaml
    names = None
    p = os.path.join(dataset_dir, "classes.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            names = json.load(f).get("names")
    if not names:
        y = os.path.join(dataset_dir, "data.yaml")
        if os.path.exists(y):
            with open(y, encoding="utf-8") as f:
                names = yaml.safe_load(f).get("names")
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names, key=lambda v: int(v))]
    if names:
        picked = [str(i) for i, n in enumerate(names) if str(n).startswith("主角色")]
        if picked:
            return picked
    print("[warn] 找不到「主角色*」类号，退回 7 —— 若类表不是 v6 顺序，雪犬会贴错位置")
    return ["7"]


def load_sprites():
    import json
    with open(os.path.join(SPRITE_DIR, "index.json"), encoding="utf-8") as f:
        idx = json.load(f)
    out = {}
    for name, meta in idx["frames"].items():
        img = Image.open(os.path.join(SPRITE_DIR, meta["file"])).convert("RGBA")
        out[name] = (img, meta["anchor"])
    return out


def read_labels(path):
    """-> [(cls, cx, cy, w, h)] 归一化"""
    if not os.path.exists(path):
        return []
    rows = []
    for line in open(path, encoding="utf-8"):
        p = line.split()
        if len(p) >= 5:
            rows.append((p[0], *map(float, p[1:5])))
    return rows


def overlap_ratio(box, boxes):
    """贴片框与已有框的最大交叠占贴片面积的比例。"""
    x0, y0, x1, y1 = box
    area = max(1, (x1 - x0) * (y1 - y0))
    worst = 0.0
    for _, cx, cy, w, h in boxes:
        bx0, by0 = cx - w / 2, cy - h / 2
        bx1, by1 = cx + w / 2, cy + h / 2
        ix = max(0.0, min(x1, bx1) - max(x0, bx0))
        iy = max(0.0, min(y1, by1) - max(y0, by0))
        worst = max(worst, ix * iy / area)
    return worst


def paste_one(canvas, sprite, anchor, ax, ay):
    img, (ox, oy) = sprite
    left = int(round(ax - ox))
    top = int(round(ay - oy))
    canvas.alpha_composite(img, (left, top))
    return (left, top, left + img.width, top + img.height)


def process(src, dst, limit=None):
    spr = load_sprites()
    names = list(spr)
    person_cls = person_class(src)
    print("[person] 主角色类号 = %s" % person_cls)
    log = []
    for split in ("train", "val"):
        os.makedirs(os.path.join(dst, "images", split), exist_ok=True)
        os.makedirs(os.path.join(dst, "labels", split), exist_ok=True)
        img_dir = os.path.join(src, "images", split)
        lbl_dir = os.path.join(src, "labels", split)
        files = sorted(os.listdir(img_dir))
        if limit:
            files = files[:limit]
        stat = {"total": 0, "pasted": 0, "skip_no_person": 0, "skip_conflict": 0}
        for fn in files:
            stat["total"] += 1
            src_img = os.path.join(img_dir, fn)
            stem = os.path.splitext(fn)[0]
            lbl = os.path.join(lbl_dir, stem + ".txt")
            boxes = read_labels(lbl)
            out_img = os.path.join(dst, "images", split, fn)
            out_lbl = os.path.join(dst, "labels", split, stem + ".txt")
            shutil.copyfile(lbl, out_lbl) if os.path.exists(lbl) else None

            persons = [b for b in boxes if b[0] in person_cls]
            if not persons:
                shutil.copyfile(src_img, out_img)
                stat["skip_no_person"] += 1
                continue

            im = Image.open(src_img)
            W, H = im.size
            canvas = im.convert("RGBA")
            person = persons[0]
            pcx, pcy, pw, ph = person[1], person[2], person[3], person[4]
            ax0, ay0 = pcx * W, (pcy + ph / 2) * H      # 脚底中点

            best = None
            for _ in range(CANDIDATES):
                name = random.choice(names)
                img, (ox, oy) = spr[name]
                dx = random.choice([-1, 1]) * random.uniform(26, 105)
                dy = random.uniform(-4, 8)
                ax = ax0 + dx
                ay = ay0 + dy
                box = (int(ax - ox), int(ay - oy), int(ax - ox + img.width), int(ay - oy + img.height))
                if box[0] < 0 or box[1] < 0 or box[2] > W or box[3] > H:
                    continue
                ov = overlap_ratio(box, boxes)
                if best is None or ov < best[0]:
                    best = (ov, name, ax, ay)
                if ov <= MIN_IOU_BLOCK:
                    break

            if best is None or best[0] > 0.35:
                canvas.convert("RGB").save(out_img, quality=95)
                stat["skip_conflict"] += 1
                continue

            _, name, ax, ay = best
            paste_one(canvas, spr[name], spr[name][1], ax, ay)
            canvas.convert("RGB").save(out_img, quality=95)
            stat["pasted"] += 1
            log.append({"img": os.path.join("images", split, fn), "sprite": name,
                        "anchor": [round(ax, 1), round(ay, 1)],
                        "box": [int(best[2] - spr[name][1][0]), int(best[3] - spr[name][1][1]),
                                int(best[2] - spr[name][1][0] + spr[name][0].width),
                                int(best[3] - spr[name][1][1] + spr[name][0].height)]})

        print(f"[{split}] {stat}")
    # 复制配置
    for extra in ("classes.json", "data.yaml"):
        p = os.path.join(src, extra)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(dst, extra))
    with open(os.path.join(dst, "paste_log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False)
    print(f"贴片记录 {len(log)} 条 → {os.path.join(dst, 'paste_log.json')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "data/wz_yolo/wz_v5_152404"))
    ap.add_argument("--dst", default=os.path.join(ROOT, "data/wz_yolo/wz_v6_auto"))
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    random.seed(args.seed)
    os.makedirs(args.dst, exist_ok=True)
    process(args.src, args.dst, args.limit or None)
    print("完成 →", args.dst)


if __name__ == "__main__":
    main()
