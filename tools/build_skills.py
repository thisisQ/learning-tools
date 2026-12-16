"""把解包技能数据落库成 assets/skills.json。

数据源：桌面「解包数据/技能/<职业>_<jobid>_json.json」里的 `lt` / `rb` 判定框
（`skill[<技能ID>]["level"][<满级>]`）。

坐标系（2026-12-03 用 41 个判定框交叉验证，用户确认）：
  · 原点 = **人物脚底**
  · x 负 = **面朝方向**；`rb.x <= 0` 表示右沿仍在身前（贴脸技能，身后无判定）
  · y 负 = **向上**；`rb.y` 多为 0（下沿贴脚底），少数技能向下延伸（快枪手 rb.y=40）
  · 数值单位 = **画面 px**（100% 缩放，抓屏 1366×768 同尺），运行时**不再乘任何系数**。
    2026-12-03 之前 here 有个 game_scale（2.0 → 0.75），是被「蜗牛投掷术弹道 270px」
    误导做的换算；用户给了刀光截图和「中心到刀光最外侧」的口径后确认：数据就是画面 px。

口径（用户 2026-12-03 定，要改先问）：
  · `front`（前向）：只打身前。reach_x = |lt.x|，behind_x = 0。
      - 弓箭手 4 个（烈火箭/箭雨/寒冰箭/升龙弩）数据是 ±X 对称矩形，但用户明确
        「角色在范围正中间，只有角色前面的范围可以打怪」→ 按 front 取单侧。
      - **reach_y_up 一律压到 ≤60**：前向类全是贴脸，原始 lt.y 有 70~140，
        会把 65px 落差的相邻层整只吃进攻击盒 → 站底层朝上挥空（2026-12-03 实测）。
  · `around`（周身）：以自身为中心，前后对称（behind_x = reach_x），纵向保留原值，
    所以末日烈焰 / 冰咆哮 / 龙咆哮可以跨层（用户要求）。
  · 两个通用项没有判定框，手写：
      melee  = 近战，刀光实测 143px（粉紫外沿）/115px（白芯）2026-12-14 取 130，
        2026-12-16 用户拍板收至 120（贴近实测白芯 115）
      ranged = 远程，蜗牛投掷术弹道实测 269/280px 取 260（2026-12-03）→ **2026-12-11
        用户改判 240**（269/280 是旧客户端 750x500 抓帧，换 Unity 1366x768 后没重测；
        一局 49 刀里 >95px 占 41%）。生成器与产物必须同为 240，见下方 GENERIC。

用法：
    python tools/build_skills.py                 # 默认桌面解包路径
    python tools/build_skills.py --src <dir> --out assets/skills.json
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DEFAULT_SRC = r"C:/Users/43432/Desktop/冒险岛资源/解包数据/技能"
OUT = os.path.join(ROOT, "assets", "skills.json")

# 前向类纵向上限（px）。层差实测 65，压到 60 刚好排除相邻层。
FRONT_UP_MAX = 60

# (技能ID, 名字, mode)。mode: front = 只打身前 / around = 周身对称
WHITELIST = [
    ("1311001", "枪连击",   "front"),
    ("2301002", "群体治愈", "around"),
    ("2111002", "末日烈焰", "around"),
    ("2211002", "冰咆哮",   "around"),
    ("2311004", "圣光",     "around"),
    ("3111003", "烈火箭",   "front"),
    ("3111004", "箭雨",     "front"),
    ("3211003", "寒冰箭",   "front"),
    ("3211004", "升龙弩",   "front"),
    ("4211002", "落叶斩",   "front"),
    ("4211004", "分身术",   "around"),
    ("5001002", "半月踢",   "front"),
    ("5001001", "百裂拳",   "front"),
    ("5201001", "快枪手",   "front"),
    ("5111006", "碎石乱击", "front"),
    ("5211004", "烈焰喷射", "front"),
    ("1311006", "龙咆哮",   "around"),
]

# 通用项（无判定框，手写；数值见抬头口径）
GENERIC = {
    "melee": {
        "name": "近战", "mode": "front",
        "reach_x": 120, "reach_y_up": 60, "reach_y_down": 20,
        "raw": "刀光实测 143px（粉紫外沿）/115px（白芯），2026-12-14 取 130 → 2026-12-16 用户拍板收至 120",
        "src": "用户截图实测",
    },
    "ranged": {
        "name": "远程", "mode": "front",
        "reach_x": 240, "reach_y_up": 60, "reach_y_down": 40,
        "raw": "弹道实测 269/280px（2026-12-03，旧客户端 750x500 抓帧），"
               "2026-12-11 换 Unity 1366x768 后用户拍板收到 240",
        "src": "游戏内实测",
    },
}


def _load_src(src: str) -> dict:
    """扫解包目录，返回 {技能ID: (节点, 来源文件)}。"""
    out = {}
    for fp in glob.glob(os.path.join(src, "*_json.json")):
        try:
            with io.open(fp, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        for sid, node in (d.get("skill") or {}).items():
            if isinstance(node, dict):
                out.setdefault(str(sid), (node, os.path.basename(fp)))
    return out


def _max_level(node: dict):
    lv = node.get("level") or {}
    if not lv:
        return None, None
    keys = sorted(lv.keys(), key=lambda k: int(k) if str(k).isdigit() else 0)
    return lv[keys[-1]], len(keys)


def to_geo(mode: str, lt: dict, rb: dict) -> dict:
    lx, ly = int(lt.get("x") or 0), int(lt.get("y") or 0)
    rx_, ry_ = int(rb.get("x") or 0), int(rb.get("y") or 0)
    reach_x = max(abs(lx), rx_)
    up = abs(ly)
    if mode == "around":
        return {"reach_x": reach_x, "reach_y_up": up, "reach_y_down": max(ry_, 0),
                "behind_x": reach_x}
    # front：身后**一律 0**（02 §6.2 的 rear_attack_box 负责「回身能打」，
    # 不是把攻击盒往后延）。弓箭手 4 个数据是 ±X 对称，按前向化后也只能留单侧，
    # 否则会变成「背对怪也判能打」。
    return {"reach_x": reach_x, "reach_y_up": min(up, FRONT_UP_MAX),
            "reach_y_down": max(ry_, 0), "behind_x": 0}


def build(src: str):
    pool = _load_src(src)
    skills, missing, notes = {}, [], {}

    for gid, g in GENERIC.items():
        skills[gid] = {
            "name": g["name"], "job": "通用", "kind": "通用", "mode": g["mode"],
            "reach_x": g["reach_x"], "reach_y_up": g["reach_y_up"],
            "reach_y_down": g["reach_y_down"], "behind_x": 0,
            "mp": None, "levels": None, "raw": g["raw"], "src": g["src"],
            "lt": None, "rb": None,
        }

    for sid, name, mode in WHITELIST:
        item = pool.get(sid)
        if item is None:
            missing.append("%s %s（解包里没有）" % (sid, name))
            continue
        node, fn = item
        last, nlv = _max_level(node)
        lt, rb = (last or {}).get("lt"), (last or {}).get("rb")
        if not lt or not rb:
            missing.append("%s %s（满级没有 lt/rb）" % (sid, name))
            continue
        geo = to_geo(mode, lt, rb)
        raw_up = abs(int(lt.get("y") or 0))
        if mode == "front" and raw_up > FRONT_UP_MAX:
            notes[sid] = "lt.y=%d 压到 %d（卡同层）" % (raw_up, FRONT_UP_MAX)
        mp = (last or {}).get("mpCon")
        skills[sid] = {
            "name": name, "job": fn.split("_")[0], "kind": "前向" if mode == "front" else "周身",
            "mode": mode, **geo,
            "mp": int(mp) if isinstance(mp, int) else None,
            "levels": nlv,
            "raw": "lt(%d,%d) rb(%d,%d)" % (int(lt["x"]), int(lt["y"]), int(rb["x"]), int(rb["y"])),
            "src": fn, "lt": [int(lt["x"]), int(lt["y"])], "rb": [int(rb["x"]), int(rb["y"])],
        }

    return {
        "_meta": {
            "src": os.path.basename(src.rstrip("/\\")),
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(skills),
            "unit": "画面px（100% 缩放，1:1）；运行时不再乘系数",
            "coord": "原点=脚底，x 负=面朝方向，y 负=向上",
            "note": "front 的 reach_y_up 压到 ≤%d 卡同层；around 为周身对称可跨层"
                    % FRONT_UP_MAX,
        },
        "skills": skills,
        "_missing": missing,
        "_notes": notes,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    if not os.path.isdir(a.src):
        print("找不到解包目录：%s" % a.src)
        return 2

    data = build(a.src)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    sk = data["skills"]
    print("落库 %d 条 → %s" % (len(sk), a.out))
    print("%-9s %-8s %-6s %5s %4s %4s %4s  %s" % ("ID", "名字", "模式", "前", "上", "下", "后", "来源"))
    order = list(GENERIC) + [w[0] for w in WHITELIST]
    for sid in order:
        s = sk.get(sid)
        if not s:
            continue
        print("%-9s %-8s %-6s %5d %4d %4d %4d  %s" % (
            sid, s["name"], s["mode"], s["reach_x"], s["reach_y_up"],
            s["reach_y_down"], s["behind_x"], s["raw"]))

    if data["_notes"]:
        print("\n纵向压缩：")
        for k, v in data["_notes"].items():
            print("  %s %s：%s" % (k, sk[k]["name"], v))
    if data["_missing"]:
        print("\n缺失 %d 条：" % len(data["_missing"]))
        for m in data["_missing"]:
            print("  " + m)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
