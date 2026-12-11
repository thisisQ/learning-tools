# -*- coding: utf-8 -*-
"""按客户端 pivot 锚点把宠物本体 + 宠物装备合成成贴片 PNG。

用法：
    python tools/pet/render_pet.py --pet 5000006 --equip 01802032 --out data/pet_sprite
产出：out/<帧名>.png（move_0.png / prone_1.png ...）+ index.json
"""
import os
import json
import argparse

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PET_DIR = os.path.join(ROOT, "data", "unpack_pet")
META_PATH = os.path.join(PET_DIR, "meta.json")
MANIFEST = os.path.join(PET_DIR, "manifest.json")

# 训练需要的姿态（跟随宠物以走路为主，兼顾趴/跳/睡）
DEFAULT_FRAMES = ["move/0", "move/1", "move/2", "prone/1", "nap/1", "jump/0",
                  "stand1/0", "eat/0", "hand/0", "hungry/0", "rise/1", "fly/1"]


def load_meta():
    with open(META_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_images():
    """key -> PIL Image"""
    with open(MANIFEST, encoding="utf-8") as f:
        man = json.load(f)
    imgs = {}
    for e in man:
        key = e["key"].split(":")[0]
        if key not in imgs and os.path.exists(e["png"]):
            imgs[key] = Image.open(e["png"]).convert("RGBA")
    return imgs


def find_key(meta, needle):
    for k in meta:
        if needle in k:
            return k
    return None


def sprite_of(meta, key, frame):
    """返回 (rect, pivot) 或 None。支持 '5000006/move/0' 形式的引用映射。"""
    data = meta[key]
    ref = data["refs"].get(frame)
    if ref is None:
        return None
    sp = data["sprites"][ref]
    return sp["rect"], sp["pivot"]


def crop_sprite(img, rect):
    x, y, w, h = rect
    top = img.height - (y + h)      # Unity rect 的 y 从左下算
    return img.crop((int(round(x)), int(round(top)),
                     int(round(x + w)), int(round(top + h))))


def compose_frame(meta, imgs, pet_key, equip_keys, frame):
    """所有层按 pivot 对齐到同一脚底锚点，返回裁紧的 RGBA 图。"""
    layers = []
    ps = sprite_of(meta, pet_key, frame)
    if ps is None:
        return None
    rect, pivot = ps
    piece = crop_sprite(imgs[pet_key], rect)
    layers.append((piece, -pivot[0] * piece.width, -(1.0 - pivot[1]) * piece.height))

    for ek in equip_keys:
        es = sprite_of(meta, ek, f"{pet_key.split('/')[-1]}/{frame}")
        if es is None:
            continue
        erect, epivot = es
        epiece = crop_sprite(imgs[ek], erect)
        layers.append((epiece, -epivot[0] * epiece.width, -(1.0 - epivot[1]) * epiece.height))

    lefts = [int(round(l)) for _, l, _ in layers]
    tops = [int(round(t)) for _, _, t in layers]
    rights = [int(round(l)) + p.width for p, l, _ in layers]
    bottoms = [int(round(t)) + p.height for p, _, t in layers]
    x0, y0 = min(lefts), min(tops)
    canvas = Image.new("RGBA", (max(rights) - x0, max(bottoms) - y0), (0, 0, 0, 0))
    for piece, l, t in layers:
        canvas.alpha_composite(piece, (int(round(l)) - x0, int(round(t)) - y0))
    # 记录锚点在裁紧图内的位置，贴片时用得到
    return canvas, (-x0, -y0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pet", default="5000006")
    ap.add_argument("--equip", nargs="*", default=["01802032"])
    ap.add_argument("--frames", nargs="*", default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "pet_sprite"))
    args = ap.parse_args()

    meta = load_meta()
    imgs = load_images()
    pet_key = find_key(meta, args.pet)
    if not pet_key:
        raise SystemExit(f"meta 里没有宠物 {args.pet}")
    equip_keys = [k for k in (find_key(meta, e) for e in args.equip) if k]

    frames = args.frames or DEFAULT_FRAMES
    os.makedirs(args.out, exist_ok=True)
    index = {}
    for fr in frames:
        res = compose_frame(meta, imgs, pet_key, equip_keys, fr)
        if res is None:
            print(f"  [跳过] {fr}（无此帧）")
            continue
        img, anchor = res
        name = fr.replace("/", "_")
        path = os.path.join(args.out, f"{name}.png")
        img.save(path)
        index[name] = {"file": f"{name}.png", "w": img.width, "h": img.height,
                       "anchor": [anchor[0], anchor[1]], "frame": fr}
        print(f"  {name:14s} {img.width}x{img.height}  anchor={anchor}")

    with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"pet": pet_key, "equip": equip_keys, "frames": index},
                  f, ensure_ascii=False, indent=1)
    print(f"共 {len(index)} 帧 → {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
