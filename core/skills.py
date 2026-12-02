"""技能范围表 → 攻击盒几何。

**文档外补丁**（02 §6.1 只给了经验值）：
文档写的是 `reach_x=240 / reach_y=±140 / behind_x=40`，并注明「例如普通近战 240px，
魔法 400px」——那三个数是折中值，对任何一个具体技能都不准。真实范围来自客户端
技能数据（桌面 `_技能待筛清单.csv`），由 `tools/build_skills.py` 落库到
`assets/skills.json`。

口径（用户 2026-12-01 拍板，要改必须先问）：
  1. 「射程 130」= **前方单侧** 130，**身后没有** → `behind_x = 0`。
     身后有怪是 02 §6.2 的 `rear_attack_box` 负责（判「是否只需转个身」），
     不是把攻击盒往后延。
  2. 「矩形 左右 220 / 上下 165」（范围技能）= **以人物自身为中心**，
     前后各 220 → `behind_x = reach_x`。用户明确要求范围技围绕自身。
  3. 射程类没有纵向数据 → `reach_y = ry_factor × 人物高度`，默认 1.5 身位。
  4. 矩形类纵向用技能数据自带的「上下 X」（按单侧解，与「左右」同口径）。
  5. 单位：技能数据的数值是**内部单位**，乘 `game_scale` 才是画面 px。
     实测标定（2026-12-01）：蜗牛投掷术数据 130 → 弹道飞 270 画面px，
     故 `game_scale = 2.0`（130×2=260，与实测差 4%）。
     早前按「1366×768 × 1.25 = 1707×960 抓屏」推的 1.25 已被实测推翻：
     抓屏多出来的是黑边、已被 crop 裁掉，画面本身 1:1。
  6. 未选技能 → 按「射程 130」兜底（56 个技能里 49 个就是这个值）。
"""
from __future__ import annotations

import io
import json
import os
from typing import Optional

from . import config as C

SKILLS_FILE = os.path.join(C.ROOT, "assets", "skills.json")

_cache_key = None
_cache: dict = {}


def _conf(cfg: Optional[dict]) -> dict:
    c = cfg if isinstance(cfg, dict) else C.get()
    return dict(c.get("skills") or {})


def table(cfg: Optional[dict] = None) -> dict:
    """读 assets/skills.json（按 mtime 缓存，重建后无需重启进程）。"""
    global _cache_key, _cache
    path = _conf(cfg).get("path") or SKILLS_FILE
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return {}
    if _cache_key == (path, mt):
        return _cache
    try:
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f) or {}
    except Exception:
        return _cache or {}
    _cache = dict(data.get("skills") or {})
    _cache_key = (path, mt)
    return _cache


def one(sid, cfg: Optional[dict] = None) -> Optional[dict]:
    if sid in (None, "", 0):
        return None
    s = table(cfg).get(str(sid))
    if s is None:
        return None
    d = dict(s)
    d["id"] = str(sid)
    return d


def active(cfg: Optional[dict] = None) -> Optional[dict]:
    """当前选中的技能；没选或 ID 不在库里返回 None。"""
    return one(_conf(cfg).get("active"), cfg)


def list_all(cfg: Optional[dict] = None) -> list:
    """UI 用：[(id, name, job, tooltip), ...]，按职业再按名字排。"""
    out = []
    for sid, s in table(cfg).items():
        tip = "%s · %s · 耗MP %s" % (
            s.get("job") or "-", s.get("raw") or "-", s.get("mp") if s.get("mp") is not None else "-")
        out.append((sid, s.get("name") or sid, s.get("job") or "", tip))
    out.sort(key=lambda t: (t[2], t[1]))
    return out


def geometry(cfg: Optional[dict] = None, char_h: float = 55.0) -> dict:
    """算出攻击盒几何（**画面 px**）。

    返回 dict：sid / name / job / kind / raw / mp / reach_x / reach_y_up /
    reach_y_down / behind_x / fallback
    """
    c = _conf(cfg)
    scale = float(c.get("game_scale", 2.0) or 2.0)
    ry_factor = float(c.get("ry_factor", 1.5) or 1.5)
    behind = float(c.get("behind_x", 0.0) or 0.0)
    default_rx = float(c.get("default_rx", 130) or 130)
    char_h = float(char_h or 55.0)

    s = active(cfg)
    if s is None:
        rx = default_rx * scale
        ry = ry_factor * char_h
        return {
            "sid": "", "name": "", "job": "", "kind": "默认", "raw": "射程 %g" % default_rx,
            "mp": None, "reach_x": int(round(rx)),
            "reach_y_up": int(round(ry)), "reach_y_down": int(round(ry)),
            "behind_x": int(round(behind)), "fallback": True,
        }

    rx = float(s.get("rx") or default_rx) * scale
    ry_raw = s.get("ry")
    if ry_raw:                       # 矩形类自带纵向
        ry = float(ry_raw) * scale
        behind = rx                  # 范围技能以自身为中心：前后各 rx
    else:                            # 射程类：按身位补
        ry = ry_factor * char_h
    return {
        "sid": s.get("id", ""), "name": s.get("name", ""), "job": s.get("job", ""),
        "kind": s.get("kind", ""), "raw": s.get("raw", ""), "mp": s.get("mp"),
        "reach_x": int(round(rx)),
        "reach_y_up": int(round(ry)), "reach_y_down": int(round(ry)),
        "behind_x": int(round(behind)), "fallback": False,
    }


def describe(cfg: Optional[dict] = None, char_h: float = 55.0) -> str:
    """一行话，给日志和界面用。"""
    g = geometry(cfg, char_h)
    if g["fallback"]:
        return "未选技能 → 默认射程 %d：前 %dpx / 上下 %dpx / 身后 %dpx" % (
            int(_conf(cfg).get("default_rx", 130)), g["reach_x"],
            g["reach_y_up"], g["behind_x"])
    return "%s（%s）%s → 前 %dpx / 上下 %dpx / 身后 %dpx" % (
        g["name"], g["job"] or "-", g["raw"], g["reach_x"], g["reach_y_up"], g["behind_x"])
