"""技能范围表 → 攻击盒几何。

**文档外补丁**（02 §6.1 只给了经验值）：
文档写的是 `reach_x=240 / reach_y±140 / behind_x=40`，并注明「例如普通近战 240px，
魔法 400px」——那三个数是折中值，对任何一个具体技能都不准。真实范围来自解包技能
数据的 `lt` / `rb` 判定框，`tools/build_skills.py` 落库到 `assets/skills.json`。

数据口径（2026-12-03 用 41 个判定框验证、用户拍板，要改必须先问）：
  1. 坐标系：原点 = **人物脚底**，x 负 = **面朝方向**，y 负 = **向上**，
     `rb.y≈0` 表示下沿贴脚底。
  2. **数值就是画面 px**（100% 缩放下 1:1），运行时**不乘任何系数**。
     原先有个 `game_scale`（2.0 → 0.75），是被「蜗牛投掷术弹道 270px」误导；
     用户给了刀光截图（最外侧 92~98px）并明确「从人物中心到刀光最外侧」后，
     确认数据即画面 px，系数已删（2026-12-03）。
  3. `front`（前向）：只打身前，`behind_x = 0`。身后有怪是 02 §6.2 的
     `rear_attack_box` 负责（判「是否只需转个身」），不是把攻击盒往后延。
     弓箭手 4 个技能数据是 ±X 对称，但用户要求「角色在正中间、只打前面」→ 也按 front。
  4. `around`（周身）：以自身为中心，前后对称（`behind_x = reach_x`），纵向保留
     原值 —— 所以末日烈焰 / 冰咆哮 / 龙咆哮能跨层。
  5. 前向类纵向上界一律 ≤60px：原始 `lt.y` 有 70~140，会把 65px 落差的相邻层
     整只吃进盒里，站底层朝上挥空（2026-12-03 实测）。
  6. 未选技能 → 用 `melee`（近战，120/60/20，2026-12-14 刀光重测 95→130，
     2026-12-16 用户拍板收至 120）；
     库里连 melee 都没有才用 config 兜底。
"""
from __future__ import annotations

import io
import json
import os
from typing import Optional

from . import config as C

SKILLS_FILE = os.path.join(C.ROOT, "assets", "skills.json")

# 通用项排最前（UI 下拉里「近战 / 远程」在第一屏）
_HEAD = {"melee": 0, "ranged": 1}

_cache_key = None
_cache: dict = {}


def _conf(cfg: Optional[dict]) -> dict:
    c = cfg if isinstance(cfg, dict) else C.get()
    return dict(c.get("skills") or {})


def _num(s: dict, key: str, default: int) -> int:
    """取数值字段；**不能用 `or`**——0 是合法值（如枪连击下沿 0）。"""
    v = s.get(key)
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return int(default)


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


def stamp() -> tuple:
    """(path, mtime)，给上层做「技能表被重建了」的缓存失效判断。"""
    return _cache_key or (None, 0)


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
    """当前选中的技能；没选返回 None（由 geometry 兜到近战）。"""
    return one(_conf(cfg).get("active"), cfg)


def list_all(cfg: Optional[dict] = None) -> list:
    """UI 用：[(id, name, job, tooltip), ...]，近战/远程置顶，其余按职业+名字。"""
    out = []
    for sid, s in table(cfg).items():
        tip = "%s · %s · 前 %s / 上 %s / 下 %s / 后 %s · 耗MP %s" % (
            s.get("job") or "-", s.get("kind") or "-",
            s.get("reach_x"), s.get("reach_y_up"), s.get("reach_y_down"),
            s.get("behind_x"),
            s.get("mp") if s.get("mp") is not None else "-")
        if s.get("raw"):
            tip += "\n" + str(s["raw"])
        out.append((sid, s.get("name") or sid, s.get("job") or "", tip))
    out.sort(key=lambda t: (_HEAD.get(t[0], 9), t[2], t[1]))
    return out


def _inner_gap(s: dict) -> float:
    """前向技能的内沿盲区（px）：解包 `rb.x` 为负时取绝对值（如枪连击 -16）。"""
    rb = s.get("rb")
    if isinstance(rb, (list, tuple)) and rb:
        try:
            x = float(rb[0])
        except (TypeError, ValueError):
            return 0.0
        if x < 0.0:
            return -x
    return 0.0


def geometry(cfg: Optional[dict] = None, char_h: float = 55.0) -> dict:
    """算出攻击盒几何（**画面 px**，直接取表里的值，不做任何换算）。

    返回 dict：sid / name / job / kind / mode / raw / mp / reach_x /
    reach_y_up / reach_y_down / behind_x / inner_x / fallback
    """
    c = _conf(cfg)
    s = active(cfg) or one("melee", cfg)
    if s is None:                       # 连技能库都读不到
        rx, up, dn = (_num({"v": c.get("default_rx")}, "v", 95),
                      _num({"v": c.get("default_up")}, "v", 60),
                      _num({"v": c.get("default_down")}, "v", 20))
        return {
            "sid": "", "name": "", "job": "", "kind": "兜底", "mode": "front",
            "raw": "库缺失", "mp": None,
            "reach_x": rx, "reach_y_up": up, "reach_y_down": dn,
            "behind_x": 0, "inner_x": 0.0, "fallback": True,
        }
    return {
        "sid": s.get("id", ""), "name": s.get("name", ""), "job": s.get("job", ""),
        "kind": s.get("kind", ""), "mode": s.get("mode", "front"),
        "raw": s.get("raw", ""), "mp": s.get("mp"),
        "reach_x": _num(s, "reach_x", 95),
        "reach_y_up": _num(s, "reach_y_up", 60),
        "reach_y_down": _num(s, "reach_y_down", 20),
        "behind_x": _num(s, "behind_x", 0),
        "inner_x": _inner_gap(s),
        "fallback": False,
    }


def describe(cfg: Optional[dict] = None, char_h: float = 55.0) -> str:
    """一行话，给日志和界面用。"""
    g = geometry(cfg, char_h)
    if g["fallback"]:
        return "技能库缺失 → 兜底 前 %dpx / 上 %d / 下 %dpx" % (
            g["reach_x"], g["reach_y_up"], g["reach_y_down"])
    mode = "周身" if g["mode"] == "around" else "前向"
    return "%s（%s·%s）%s → 前 %dpx / 上 %d / 下 %d / 后 %dpx" % (
        g["name"], g["job"] or "-", mode, g["raw"],
        g["reach_x"], g["reach_y_up"], g["reach_y_down"], g["behind_x"])
