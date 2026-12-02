# -*- coding: utf-8 -*-
"""定点打怪的桩位存取（文档外补丁）。

05 §2.1 的 `ATTACK_ONLY_WAIT` 只定义「原地炮台」，不涉及「指定位置」和「被撞开回位」。
用户 2026-12-01 要求的是更强的语义：

    定点 = 走到指定坐标 → 在那里守 → 偏离超过半径就先回去（路上一律不打）

本文档只负责**存这一份坐标**，不碰战斗逻辑。坐标一律是**世界坐标**（小地图黄点口径）：
画面坐标会随镜头滚动失效，存下来毫无意义。

文件按地图分开：`data/routes/hold_map_<MapID>.json`，与 04 §7 的
`route_map_<MapID>.json` 同目录同惯例（数据目录不互相覆盖）。

    {"mapid": 104040000, "x": 1240.0, "y": 332.0, "pid": 32, "k": 1.0}

`y` 存的是**平台面 y**（点击时吸附得到），`x` 是用户点的位置；
`pid` 只是索引（跨平台回位要 A* 用），缺失时由调用方现场反查；
`k` 是定点系数（1.0 = 一个身位），可以随桩位一起存，重新载入时恢复。
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

from . import config

HOLD_DIR = os.path.join(config.ROOT, "data", "routes")


def path_of(mapid, cfg: Optional[dict] = None) -> str:
    """桩位文件路径。`patrol.hold.dir` 可覆盖目录（自测用临时目录）。"""
    c = (cfg or {}) if isinstance(cfg, dict) else {}
    d = ((c.get("patrol") or {}).get("hold") or {}).get("dir") or HOLD_DIR
    return os.path.join(d, "hold_map_%s.json" % mapid)


def load(mapid, cfg: Optional[dict] = None) -> Optional[dict]:
    """读桩位。没有文件 / 解析失败 / 地图对不上 → None。"""
    if not mapid:
        return None
    fp = path_of(mapid, cfg)
    try:
        with open(fp, "r", encoding="utf-8") as f:
            d = json.load(f) or {}
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    if int(d.get("mapid") or 0) not in (0, int(mapid)):
        return None
    try:
        return {
            "mapid": int(mapid),
            "x": float(d["x"]),
            "y": float(d["y"]),
            "pid": (int(d["pid"]) if d.get("pid") is not None else None),
            "k": float(d.get("k") or 1.0),
        }
    except (KeyError, TypeError, ValueError):
        return None


def save(mapid, x: float, y: float, pid=None, k: float = 1.0,
         cfg: Optional[dict] = None) -> str:
    """写盘（覆盖：一张图只保留一个桩位）。返回实际路径。"""
    if not mapid:
        return ""
    fp = path_of(mapid, cfg)
    d = os.path.dirname(fp)
    if d:
        os.makedirs(d, exist_ok=True)
    data = {
        "mapid": int(mapid), "x": float(x), "y": float(y),
        "pid": (int(pid) if pid is not None else None),
        "k": float(k), "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return fp


def clear(mapid, cfg: Optional[dict] = None) -> bool:
    """删掉该图的桩位文件。返回是否真的删了。"""
    if not mapid:
        return False
    try:
        os.remove(path_of(mapid, cfg))
        return True
    except OSError:
        return False


def describe(a: Optional[dict]) -> str:
    """一行话，给界面/日志用。"""
    if not a:
        return "无桩位"
    pid = ("P%d" % a["pid"]) if a.get("pid") is not None else "P?"
    return "%s  x=%.0f  y=%.0f  k=%.2f" % (pid, a["x"], a["y"], a.get("k") or 1.0)
