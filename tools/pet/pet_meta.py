# -*- coding: utf-8 -*-
"""从客户端 sprite bundle 读出宠物 / 宠物装备的每帧 rect + pivot。

客户端把每个精灵的元数据存在 MonoBehaviour 的原始字节里（typetree 缺失），
布局： [头部 ~108B] [帧记录...]
帧记录 = int32 长度 + UTF8 帧名 + 4 字节对齐 + 7 个 float:
        (index, rect.x, rect.y, rect.w, rect.h, pivot.x, pivot.y)
rect 的 y 从贴图左下角算；pivot 是归一化锚点，(x, y) 指到 sprite 内部。
部分帧只带 int32 ref，指向本文件里"带 rect 的帧"的第 ref 个（0-based）。

用法：
    python tools/pet/pet_meta.py            # 导出雪犬 + 滑雪套装 meta 到 data/unpack_pet/meta.json
"""
import os
import re
import json
import struct
import sys

import UnityPy

BUNDLE_DIR = r"D:\冒险岛online\mxdclassic\MapleStory_Classic_Data\StreamingAssets\aa\w"
OUT_JSON = os.path.join(os.path.dirname(__file__), "..", "..", "data", "unpack_pet", "meta.json")

# 需要导出的目标：key 片段 -> bundle 文件名
TARGETS = {
    "5000006": "spritesheet_7c8b1482ddd3557d622d300e924453a5.bundle",       # 雪犬本体
    "01802032": "spritesheet_20e010fab3671bb1376e25716a42edd6.bundle",      # 滑雪套装
}

KEYPAT = re.compile(rb"((?:Item|Character)/[A-Za-z]+/\d{6,9})")
FRAME_NAME = re.compile(r"^[0-9A-Za-z]+(?:/[0-9A-Za-z]+)*$")


def _aligned(p):
    return p + (4 - p % 4) % 4


def _is_frame_name(text):
    if not text or not text.isascii() or "/" not in text:
        return False
    return bool(FRAME_NAME.match(text))


def _read_frame_at(raw, q):
    """尝试在 q 处读一个帧记录，读不出返回 None。"""
    if q + 8 > len(raw):
        return None
    n = struct.unpack_from("<i", raw, q)[0]
    if not (3 <= n <= 30) or q + 4 + n > len(raw):
        return None
    try:
        name = raw[q + 4:q + 4 + n].decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not _is_frame_name(name):
        return None
    return name, _aligned(q + 4 + n)


def parse_mono(raw):
    """解析一个 MonoBehaviour，返回 (key, records)。records 保持原始顺序。"""
    m = KEYPAT.search(raw[:220])
    if not m:
        return None
    key = m.group(1).decode()
    records = []
    q = 88
    while q < len(raw) - 8:
        got = _read_frame_at(raw, q)
        if got is None:
            q += 1
            continue
        name, body = got
        # 找下一条帧记录的起点（最多向后 300 字节）
        nxt = None
        for r in range(body, min(body + 300, len(raw) - 8)):
            if _read_frame_at(raw, r) is not None:
                nxt = r
                break
        end = nxt if nxt is not None else len(raw)
        seg = raw[body:end]

        rec = {"frame": name}
        if len(seg) >= 28:
            v = struct.unpack_from("<7f", seg, 0)
            rec.update({
                "idx": int(v[0]),
                "rect": [round(x, 1) for x in v[1:5]],
                "pivot": [round(v[5], 4), round(v[6], 4)],
            })
        elif len(seg) >= 4:
            rec["ref"] = struct.unpack_from("<i", seg, 0)[0]
        else:
            rec["ref"] = None
        records.append(rec)
        q = nxt if nxt is not None else len(raw)
    return key, records


def build(mono_raw_by_key):
    """把 records 拆成 sprites（带 rect）+ refs（帧名 -> sprite 序号）。"""
    out = {}
    for key, records in mono_raw_by_key.items():
        sprites = []
        pos = {}
        for i, r in enumerate(records):
            if "rect" in r:
                pos[i] = len(sprites)
                sprites.append(r)
        refs = {}
        for i, r in enumerate(records):
            if "rect" in r:
                refs[r["frame"]] = pos[i]
            elif r.get("ref") is not None and 0 <= r["ref"] < len(sprites):
                refs[r["frame"]] = r["ref"]
        out[key] = {"sprites": sprites, "refs": refs}
    return out


def load_bundle(bundle_name, key_substr):
    env = UnityPy.load(os.path.join(BUNDLE_DIR, bundle_name))
    found = {}
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        parsed = parse_mono(obj.get_raw_data())
        if not parsed:
            continue
        key, records = parsed
        if key_substr in key:
            found[key] = records
    return found


def main():
    all_meta = {}
    for needle, bundle in TARGETS.items():
        print(f"[读取] {needle} ← {bundle}")
        raw_map = load_bundle(bundle, needle)
        if not raw_map:
            print("  未命中")
            continue
        meta = build(raw_map)
        for key, data in meta.items():
            print(f"  {key}: sprites={len(data['sprites'])} refs={len(data['refs'])}")
        all_meta.update(meta)

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(all_meta, f, ensure_ascii=False, indent=1)
    print("saved →", os.path.abspath(OUT_JSON))


if __name__ == "__main__":
    sys.exit(main())
