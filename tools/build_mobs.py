# -*- coding: utf-8 -*-
"""生成怪物模板库（03 §3.1 目录规范）。

素材（config.monsters.frames）：
    <ID>_<名字>/<ID>_<名字>_<动作>_<帧号>.png   逐帧独立 PNG
    → 动作名/帧号来自文件名，只收 stand/move/fly/jump/hit1（config.monsters.keep_acts）

用法：
    python tools/build_mobs.py                     # 全库 120 只 -> assets/mobs/
    python tools/build_mobs.py --only 210100,100101
    python tools/build_mobs.py --limit 20          # 先跑一小批看质量
    python tools/build_mobs.py --sheet 96          # 额外导出总览图 logs/mob_tpl_global.png
    python tools/build_mobs.py --detail 210100     # 导出某只怪的全部帧块
    python tools/build_mobs.py --force             # 强制重建（素材变了才需要）

产物（每只怪一个目录）：
    assets/mobs/<MobID>/mob_global.png   stand_0（粗检就吃这一张）
    assets/mobs/<MobID>/mob.png          面部锚点切片
    assets/mobs/<MobID>/frames/fNN.png   基础组逐帧（精检用全部）
    assets/mobs/<MobID>/meta.json        cn-mob-template-v1
素材里没有的怪登记进 _retired.json（= 没有这个怪），load_all 会跳过。

不写任何说明文档，只产出模板与一张检查图。
"""

from __future__ import annotations

import os
import sys
import time
from typing import List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core import mobs
from core.config import load, LOGS


def _fit(img: np.ndarray, box: int) -> np.ndarray:
    """等比放进 box×box 的方块（RGBA，透明处补深灰由调用方合成）。"""
    h, w = img.shape[:2]
    s = min(box / max(1, w), box / max(1, h))
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_NEAREST
    r = cv2.resize(img, (nw, nh), interpolation=interp)
    tile = np.zeros((box, box, 4), np.uint8)
    x0, y0 = (box - nw) // 2, (box - nh) // 2
    tile[y0:y0 + nh, x0:x0 + nw] = r
    return tile


def _on_dark(tile: np.ndarray, bg: int = 34) -> np.ndarray:
    a = tile[:, :, 3:4].astype(np.float32) / 255.0
    rgb = (tile[:, :, :3].astype(np.float32) * a + bg * (1 - a)).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def make_sheet(tpls, out_path: str, box: int = 96, cols: int = 16) -> str:
    rows = (len(tpls) + cols - 1) // cols
    pad = 4
    lab = 14
    W = cols * (box + pad) + pad
    H = rows * (box + pad + lab) + pad
    sheet = np.full((H, W, 3), 22, np.uint8)
    for i, t in enumerate(tpls):
        img = mobs.imread_any(t.global_file)
        if img is None:
            continue
        cx = pad + (i % cols) * (box + pad)
        cy = pad + (i // cols) * (box + pad + lab)
        sheet[cy:cy + box, cx:cx + box] = _on_dark(_fit(img, box))
        cv2.putText(sheet, str(t.mob_id), (cx + 1, cy + box + 11),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.33, (170, 200, 210), 1, cv2.LINE_AA)
        # 块数写在左上角，能一眼看出哪些怪只切到 1~2 块
        cv2.putText(sheet, "%d" % len(t.blocks), (cx + 2, cy + 11),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.34, (90, 200, 120), 1, cv2.LINE_AA)
    mobs.imwrite_any(out_path, sheet)
    return out_path


def make_detail(tpl, out_path: str, box: int = 120) -> str:
    """某只怪的全部帧块 + 锚点框，一行 8 个。"""
    n = len(tpl.blocks)
    cols = min(8, max(1, n))
    rows = (n + cols - 1) // cols
    pad, lab = 6, 16
    W = cols * (box + pad) + pad
    H = rows * (box + pad + lab) + pad + 18
    sheet = np.full((H, W, 3), 22, np.uint8)
    cv2.putText(sheet, "Mob %d  blocks=%d  frame_count=%d" % (
        tpl.mob_id, n, tpl.frame_count), (6, 13),
        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200, 220, 230), 1, cv2.LINE_AA)
    for i, b in enumerate(tpl.blocks):
        img = mobs.imread_any(os.path.join(tpl.root, b["file"]))
        if img is None:
            continue
        cx = pad + (i % cols) * (box + pad)
        cy = 20 + (i // cols) * (box + pad + lab)
        tile = _fit(img, box)
        sheet[cy:cy + box, cx:cx + box] = _on_dark(tile)
        # 锚点框按同样缩放比画回去
        s = min(box / max(1, img.shape[1]), box / max(1, img.shape[0]))
        nw, nh = max(1, int(round(img.shape[1] * s))), max(1, int(round(img.shape[0] * s)))
        ox, oy = cx + (box - nw) // 2, cy + (box - nh) // 2
        fx, fy, fw, fh = b["anchor"]
        cv2.rectangle(sheet, (int(ox + fx * s), int(oy + fy * s)),
                      (int(ox + (fx + fw) * s), int(oy + (fy + fh) * s)),
                      (0, 190, 255), 1)
        cv2.putText(sheet, "#%d %dx%d" % (i, b["w"], b["h"]), (cx + 1, cy + box + 11),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.32, (170, 200, 210), 1, cv2.LINE_AA)
    mobs.imwrite_any(out_path, sheet)
    return out_path


def main() -> int:
    argv = sys.argv[1:]

    def opt(flag: str, default=None):
        if flag in argv:
            i = argv.index(flag)
            return argv[i + 1] if i + 1 < len(argv) else default
        return default

    cfg = load()
    mcfg = cfg.get("monsters") or {}
    keep_acts = tuple(mcfg.get("keep_acts") or mobs.KEEP_ACTS)
    frames_root = opt("--frames") or mcfg.get("frames") or ""
    use_frames = bool(frames_root) and os.path.isdir(frames_root)
    src = opt("--src") or (frames_root if use_frames else (mcfg.get("src") or ""))
    out_root = opt("--out") or mcfg.get("tpl") or os.path.join("assets", "mobs")
    only = opt("--only")
    only_set = {int(x) for x in str(only).split(",") if x.strip().isdigit()} if only else None
    limit = int(opt("--limit", 0) or 0)
    sheet_box = int(opt("--sheet", 0) or 0)
    detail = opt("--detail")

    if not src or not os.path.isdir(src):
        print("素材目录不可用:", src)
        return 1
    if use_frames:
        items = [it for it in mobs.scan_frames(src, keep_acts)
                 if not only_set or it[0] in only_set]
    else:
        items = [it for it in mobs.scan_source(src) if not only_set or it[0] in only_set]
    if limit > 0:
        items = items[:limit]
    if not items:
        print("没有可生成的怪物（检查 --only / config.monsters.frames）")
        return 1
    if only_set:
        # build 内部自己扫一遍，这里把 limit 先落成显式集合
        only_set = {it[0] for it in items}

    print("素材 %s%s" % (os.path.normpath(src), "（逐帧）" if use_frames else "（图集）"))
    print("输出 %s" % os.path.normpath(out_root))
    print("怪物 %d 只，动作 %s" % (len(items), "/".join(keep_acts)))

    t0 = time.perf_counter()
    last = [0.0]

    def progress(i, total, mid, name, tpl):
        now = time.perf_counter()
        if tpl is not None:
            print("[%3d/%3d] %-9s %-10s 块%2d  global %dx%d  锚点%d,%d %dx%d" % (
                i, total, mid, name, len(tpl.blocks), tpl.w, tpl.h,
                tpl.anchor[0], tpl.anchor[1], tpl.anchor[2], tpl.anchor[3]))
        else:
            print("[%3d/%3d] %-9s %-10s 切块失败" % (i, total, mid, name))
        last[0] = now

    res = mobs.build(src, out_root, only=only_set,
                     keep_ratio=float(mcfg.get("keep_ratio", 0.12)),
                     min_area=int(mcfg.get("min_area", 120)),
                     min_side=int(mcfg.get("min_side", 10)),
                     force=("--force" in argv),
                     anchor_root=(opt("--anchors") or ""),
                     frames_root=(src if use_frames else ""),
                     keep_acts=keep_acts,
                     progress=progress)
    cost = (time.perf_counter() - t0) * 1000

    ok = res["ok"]
    print()
    print("完成 %d/%d 只（跳过已有 %d），帧块共 %d 张，%.1fs（%.1fms/只）" % (
        len(ok), res["total"], res.get("skipped", 0), res["frames"], cost / 1000.0,
        cost / max(1, len(ok))))
    if res["fail"]:
        print("失败 %d 只：" % len(res["fail"]))
        cnt = {}
        for _m, _n, why in res["fail"]:
            cnt[why] = cnt.get(why, 0) + 1
        print("   " + "，".join("%s %d 只" % (k, v) for k, v in cnt.items()))
        for mid, name, why in res["fail"][:20]:
            print("   %-9s %-10s %s" % (mid, name, why))
    rt = res.get("retired") or []
    if rt:
        print("已登记为「没有这个怪」%d 只（_retired.json，load_all 会跳过）" % len(rt))

    if ok:
        thin = [t for t in ok if len(t.blocks) <= 2]
        if thin:
            print("块数 <=2 的怪 %d 只（姿态覆盖少，多半是图集里帧就少）：%s" % (
                len(thin), ", ".join("%d(%d块)" % (t.mob_id, len(t.blocks)) for t in thin[:12])))
        bad = []
        for t in ok:
            tags = mobs.audit(t)
            if tags:
                bad.append((t, tags))
        if bad:
            print("\n模板体检有问题的 %d 只（不影响生成，但这些图集本身在打包时"
                  "把多帧焊在一起了，模板只能当跛脚用）：" % len(bad))
            for t, tags in sorted(bad, key=lambda p: -p[0].frame_count)[:20]:
                print("   %-9s %-12s 块%2d/帧%-3d %dx%d  %s" % (
                    t.mob_id, t.name, len(t.blocks), t.frame_count, t.w, t.h,
                    "/".join(tags)))
        print("global 尺寸范围：%dx%d ~ %dx%d" % (
            min(t.w for t in ok), min(t.h for t in ok),
            max(t.w for t in ok), max(t.h for t in ok)))

    if sheet_box > 0:
        p = os.path.join(LOGS, "mob_tpl_global.png")
        print("\n总览图 ->", make_sheet(ok, p, box=sheet_box))
    if detail:
        t = mobs.load(int(detail), out_root)
        if t is None:
            print("没有这只怪的模板:", detail)
        else:
            p = os.path.join(LOGS, "mob_tpl_%s.png" % detail)
            print("帧块图 ->", make_detail(t, p))
    return 0 if not res["fail"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
