"""把桌面技能表落库成 assets/skills.json。

桌面那份 `_技能待筛清单.csv` 是运行时不能依赖的外部路径，所以这里做一次转换。

口径（用户 2026-12-01 定，别自己改）：
  · 「左右 X」= 前方单侧 X，身后没有  → behind_x = 0
  · 「射程 X」  = 前方单侧 X，同样身后 0
  · 只存原始游戏坐标 (rx, ry)，换算成画面 px 放运行时做
  · 不存「怪物数」（用户明确不要）

用法：
    python tools/build_skills.py                 # 用默认桌面路径
    python tools/build_skills.py --src <csv>
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DEFAULT_SRC = r"C:/Users/43432/Desktop/冒险岛资源/技能数据/_技能待筛清单.csv"
OUT = os.path.join(ROOT, "assets", "skills.json")

# 「矩形 左右 220 / 上下 165」/「射程 130」/「—」
RE_RECT = re.compile(r"左右\s*(\d+)\s*/\s*上下\s*(\d+)")
RE_RANGE = re.compile(r"射程\s*(\d+)")


def parse_range(raw: str):
    """返回 (kind, rx, ry)。ry=None 表示数据里没有纵向。"""
    s = (raw or "").strip()
    m = RE_RECT.search(s)
    if m:
        return "矩形", int(m.group(1)), int(m.group(2))
    m = RE_RANGE.search(s)
    if m:
        return "射程", int(m.group(1)), None
    return "无", None, None


def build(src: str) -> dict:
    with io.open(src, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    skills, bad = {}, []
    for r in rows:
        sid = (r.get("技能ID") or "").strip()
        name = (r.get("技能名") or "").strip()
        if not sid or not name:
            continue
        if (r.get("保留") or "").strip() not in ("是", "1", "True", ""):
            continue
        raw = (r.get("范围") or "").strip()
        kind, rx, ry = parse_range(raw)
        if rx is None:
            bad.append("%s %s 范围=%r" % (sid, name, raw))
            continue
        mp = (r.get("耗MP") or "").strip()
        skills[sid] = {
            "name": name,
            "job": (r.get("职业") or "").strip(),
            "kind": kind,
            "rx": rx,
            "ry": ry,
            "mp": int(mp) if mp.isdigit() else None,
            "raw": raw,
        }

    return {
        "_meta": {
            "src": os.path.basename(src),
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(skills),
            "unit": "游戏逻辑px；换算到画面px 由 core/skills.py 做（scale 写死 1.25）",
            "note": "未选技能时按「射程 130」兜底；不存怪物数",
        },
        "skills": skills,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    if not os.path.exists(a.src):
        print("找不到技能表：%s" % a.src)
        return 2

    data = build(a.src)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with io.open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)

    sk = data["skills"]
    print("落库 %d 个技能 → %s" % (len(sk), a.out))

    by_kind, by_job = {}, {}
    for s in sk.values():
        by_kind[s["kind"]] = by_kind.get(s["kind"], 0) + 1
        by_job[s["job"]] = by_job.get(s["job"], 0) + 1
    print("\n按类型：")
    for k, v in sorted(by_kind.items(), key=lambda t: -t[1]):
        print("  %-4s %d" % (k, v))
    print("\n按职业：")
    for k, v in sorted(by_job.items(), key=lambda t: -t[1]):
        print("  %-10s %d" % (k, v))

    rects = [s for s in sk.values() if s["kind"] == "矩形"]
    if rects:
        print("\n矩形类（纵向取技能数据）：")
        for s in sorted(rects, key=lambda x: (x["job"], x["name"])):
            print("  %-10s %-8s 左右%-4d 上下%-4d" % (s["job"], s["name"], s["rx"], s["ry"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
