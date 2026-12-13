# -*- coding: utf-8 -*-
"""L2 地图数据源：只读桌面「冒险岛资源/解包数据」的原始解包格式。

一张图里我们用五样东西（01 §2.1 / 04 §3.1）：
    miniMap      世界跨度 + centerX/centerY + mag
    canvas       小地图 png（游戏内小地图的原始像素）
    foothold     碰撞折线，平台聚类的原料
    ladderRope   梯绳通道
    portal       传送门（pt==2 才是可见双向门）
    life         刷怪表（只用 type=="m" 的怪种 id，坐标一律丢弃）

库结构（config.maplib.root，默认 C:/Users/43432/Desktop/冒险岛资源/解包数据）:
    狩猎地图/<中文名>_<9位ID>_json.json
    狩猎地图/<中文名>_<9位ID>_小地图.png
顶层是 WZ 原始节点，字段是短名：miniMap{mag,width,height,centerX,centerY}、
portal{pn,pt,tm,tn,x,y}、ladderRope{l,x,y1,y2}、foothold{layer{group{id{{x1,y1,x2,y2,next,prev}}}}}。

注意三种尺寸绝不能混（01 §2.1）：
    miniMap.width/height  物理世界跨度
    canvas 实际分辨率       完整缩略图真实像素
    inner_box             当前屏幕上的可视视口

canvas/world 的比例**逐图不同**（实测 0.0625~0.125，不是统一 1/16），
所有像素↔世界换算一律按 `world_w / canvas_w` 现算，不能写死。
"""

from __future__ import annotations

import glob
import json
import os
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

from . import config

_CACHE: "dict[int, MapData]" = {}
_CACHE_MAX = 8
# mapid -> (json_path, minimap_png, 中文名) ；首次使用时建一次
_INDEX: "dict[str, tuple]" = {}
_INDEX_ROOT: Optional[str] = None

_MAP_SUFFIX = "_json.json"
_PNG_SUFFIX = "_小地图.png"


def _read_png(path: str) -> Optional[np.ndarray]:
    """读 png 成灰度。中文路径不能用 cv2.imread，必须走 fromfile。"""
    try:
        import cv2
        buf = np.fromfile(path, dtype=np.uint8)
        if buf.size == 0:
            return None
        img = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
        if img.ndim == 3:
            img = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
        return img
    except Exception:
        return None


def _maplib_root() -> str:
    root = (config.get().get("maplib") or {}).get("root") or ""
    return root if root and os.path.isdir(root) else ""


def _map_dir(root: str) -> str:
    """地图 json/png 所在目录：新库叫「狩猎地图」。"""
    d = os.path.join(root, "狩猎地图")
    return d if os.path.isdir(d) else root


def _index() -> dict:
    """扫「狩猎地图/」建 mapid -> 路径 索引（只扫一次）。

    文件名形如 三叉路_104010000_json.json，中文名顺手就拿到了。
    有 json 没 png 的图照样收录（还能提供怪种），只是 canvas 为空。
    """
    global _INDEX, _INDEX_ROOT
    root = _maplib_root()
    if root == _INDEX_ROOT:
        return _INDEX
    _INDEX, _INDEX_ROOT = {}, root
    if not root:
        return _INDEX
    d = _map_dir(root)
    for jp in glob.glob(os.path.join(d, "*" + _MAP_SUFFIX)):
        base = os.path.basename(jp)[:-len(_MAP_SUFFIX)]
        # 中文名可能自带下划线，从右往左切一次拿到 id
        name, sep, mid = base.rpartition("_")
        if not sep or not mid.isdigit():
            continue
        png = os.path.join(d, name + "_" + mid + _PNG_SUFFIX)
        # 5~6 位老图文件名带前导零（040000），统一按整数登记，load(40000) 才查得到
        try:
            key = str(int(mid))
        except ValueError:
            continue
        _INDEX[key] = (jp, png if os.path.exists(png) else "", name)
    return _INDEX


def _walk_foothold(node, depth: int = 0, layer: int = 0,
                   path: Tuple[str, ...] = ()) -> Iterator[Tuple[int, Tuple[str, ...], dict]]:
    """递归下降找 foothold 叶子。

    新库固定是 layer -> group -> id 三层（332 张实测全一致），但不同版本的
    WZ 可能少一层，所以按「带 x1/y1 的 dict 就是叶子」自适应，不写死层数。
    第一层的 key 是 layer 号，沿途记下来。
    """
    if not isinstance(node, dict):
        return
    if "x1" in node and "y1" in node:
        yield layer, path, node
        return
    for k, v in node.items():
        if not isinstance(v, dict):
            continue
        lay = layer
        if depth == 0:
            try:
                lay = int(k)
            except (TypeError, ValueError):
                lay = layer
        yield from _walk_foothold(v, depth + 1, lay, path + (str(k),))


class MapData:
    """单张地图的静态数据（字段名对上层的契约保持不变）。"""

    def __init__(self, mapid: int, raw: dict, minimap_png: str = "", fallback_name: str = ""):
        self.mapid = int(mapid)
        self.raw = raw
        self.schema = "cn-map-raw-v1"
        mini = raw.get("miniMap") or {}
        self.center_x = float(mini.get("centerX") or 0)
        self.center_y = float(mini.get("centerY") or 0)
        self.world_w = float(mini.get("width") or 0)
        self.world_h = float(mini.get("height") or 0)
        self.magnification = float(mini.get("mag") or 4)

        # canvas 永远是独立的 png（新库 miniMap.canvas 为 null）
        self.canvas = _read_png(minimap_png) if minimap_png else None
        self.canvas_src = minimap_png
        self.canvas_w = int(self.canvas.shape[1]) if self.canvas is not None else 0
        self.canvas_h = int(self.canvas.shape[0]) if self.canvas is not None else 0

        # 游戏内小地图就是按这张 png 的原始像素画的 → 与屏幕 1:1，卷轴是纯平移
        self.pixel_1to1 = True
        self.footholds: List[dict] = self._norm_footholds(raw.get("foothold"))
        self.ladders: List[dict] = self._norm_ladders(raw.get("ladderRope"))
        self.portals: List[dict] = self._norm_portals(raw.get("portal"))
        self.name = fallback_name or ""
        self._mob_ids: Optional[List[int]] = None
        self._mob_spawns: Optional[List[dict]] = None

    # ---------------------------------------------------------------- 解析
    @staticmethod
    def _norm_footholds(fh) -> List[dict]:
        """统一成 [{id,x1,y1,x2,y2,next,prev,layer}]。

        id 用 WZ 原始编号（叶子那层的 key）。next/prev 指向同图其它 id，
        顶层 foothold 也可能是 list（少数图），一并吃掉。
        """
        if isinstance(fh, list):
            seq = [(0, (), f) for f in fh if isinstance(f, dict)]
        else:
            seq = list(_walk_foothold(fh))

        out: List[dict] = []
        for layer, path, f in seq:
            try:
                last = path[-1] if path else ""
                fid = int(last) if last.lstrip("-").isdigit() else len(out)
                out.append({
                    "id": fid,
                    "x1": float(f.get("x1", 0)), "y1": float(f.get("y1", 0)),
                    "x2": float(f.get("x2", 0)), "y2": float(f.get("y2", 0)),
                    "next": int(f.get("next", 0) or 0), "prev": int(f.get("prev", 0) or 0),
                    "layer": int(layer),
                })
            except Exception:
                continue
        return out

    @staticmethod
    def _seq(node) -> List[dict]:
        if isinstance(node, list):
            return [x for x in node if isinstance(x, dict)]
        if isinstance(node, dict):
            return [x for x in node.values() if isinstance(x, dict)]
        return []

    @staticmethod
    def _norm_ladders(lr) -> List[dict]:
        """l==1 是梯子，l==0 是绳子。"""
        out = []
        for l in MapData._seq(lr):
            try:
                out.append({"x": int(l.get("x", 0)), "y1": int(l.get("y1", 0)),
                            "y2": int(l.get("y2", 0)),
                            "is_ladder": bool(int(l.get("l", 0) or 0))})
            except Exception:
                continue
        return out

    @staticmethod
    def _norm_portals(ps) -> List[dict]:
        """新库短名 pn/pt/tm/tn。"""
        out = []
        for p in MapData._seq(ps):
            try:
                out.append({"name": str(p.get("pn") or ""), "type": int(p.get("pt") or 0),
                            "to_map": int(p.get("tm") or 0), "x": int(p.get("x") or 0),
                            "y": int(p.get("y") or 0), "to_name": str(p.get("tn") or "")})
            except Exception:
                continue
        return out

    # ---------------------------------------------------------------- 怪种
    def mob_ids(self) -> List[int]:
        """本图会刷的怪种（去重、稳定排序）。

        只取 life 里 type=="m" 的 id，**x/y/rx0/rx1/fh 一律丢弃**——
        刷怪点是静态数据，跟实际刷出来的怪对不上，不参与任何逻辑。
        """
        if self._mob_ids is not None:
            return self._mob_ids
        ids = set()
        for v in self._seq(self.raw.get("life")):
            try:
                if str(v.get("type") or "") != "m":
                    continue
                ids.add(int(str(v.get("id") or "0")))
            except (TypeError, ValueError):
                continue
        ids.discard(0)
        self._mob_ids = sorted(ids)
        return self._mob_ids

    def mob_spawns(self) -> List[dict]:
        """本图静态刷怪点 [{id, fh, x, y, cy, rx0, rx1}]（只取 type=='m' 且未隐藏）。

        **唯一例外**（2026-12-13 用户明确授权，范围钉死）：只给
        `PlatformGraph` 算 `spawn_count` / `spawn_x_range` 用 —— 也就是
        「哪些台值得去停」和「驻留多久」。**不参与找怪、瞄准、A* 寻路**，
        也不作为「这一拍有没有怪」的判据（那只能来自实时画面）。

        为什么要开这个口子：站在下层时**根本看不到上层**，运行时没有任何信号
        能告诉脚本「上层攒了几十只」，静态 `spawn_count` 是唯一可用的先验。
        与 `mob_ids()` 的分工：那个只要**怪种**（检测层过滤用），坐标一律丢弃。
        """
        if self._mob_spawns is not None:
            return self._mob_spawns
        out: List[dict] = []
        for v in self._seq(self.raw.get("life")):
            try:
                if str(v.get("type") or "") != "m":
                    continue
                if int(v.get("hide", 0) or 0) != 0:
                    continue
                mid = int(str(v.get("id") or "0"))
                if mid <= 0:
                    continue
                x = float(v.get("x", 0) or 0)
                y = float(v.get("y", 0) or 0)
                out.append({
                    "id": mid,
                    "fh": int(v.get("fh", 0) or 0),
                    "x": x,
                    "y": y,
                    "cy": float(v.get("cy", y) or y),
                    "rx0": float(v.get("rx0", x) or x),
                    "rx1": float(v.get("rx1", x) or x),
                })
            except (TypeError, ValueError):
                continue
        self._mob_spawns = out
        return self._mob_spawns

    # ---------------------------------------------------------------- 几何
    def bounds(self) -> Tuple[float, float, float, float]:
        """世界坐标包围盒 (x_min, y_min, x_max, y_max)，来自 foothold 跨度。"""
        if not self.footholds:
            return (0.0, 0.0, 0.0, 0.0)
        xs = [f["x1"] for f in self.footholds] + [f["x2"] for f in self.footholds]
        ys = [f["y1"] for f in self.footholds] + [f["y2"] for f in self.footholds]
        return (min(xs), min(ys), max(xs), max(ys))

    def visible_portals(self) -> List[dict]:
        """type==2 的普通可见双向门（04 §6）。"""
        return [p for p in self.portals if p["type"] == 2 and p["to_map"] not in (0, 999999999)]

    def __repr__(self) -> str:
        mobs = "-" if self._mob_ids is None else str(len(self._mob_ids))
        return ("<MapData %d %s canvas=%dx%d footholds=%d ladders=%d portals=%d mobs=%s>"
                % (self.mapid, self.name, self.canvas_w, self.canvas_h,
                   len(self.footholds), len(self.ladders), len(self.portals), mobs))


def path_of(mapid: int) -> str:
    """实际会被加载的文件路径。给报错信息用，不做 IO。"""
    hit = _index().get(str(int(mapid)))
    return hit[0] if hit else ""


def exists(mapid: int) -> bool:
    p = path_of(mapid)
    return bool(p) and os.path.exists(p)


def available_ids() -> List[int]:
    """索引里的全部地图 ID（升序）。"""
    return sorted(int(k) for k in _index())


def load(mapid: int) -> Optional[MapData]:
    """带 LRU 缓存：一张 MapData 含整张 canvas，几十张就能吃掉几个 G。"""
    mid = int(mapid)
    if mid in _CACHE:
        return _CACHE[mid]

    hit = _index().get(str(mid))
    if not hit:
        return None
    jp, png, name = hit
    try:
        with open(jp, "r", encoding="utf-8") as f:
            raw = json.load(f)
        md = MapData(mid, raw, minimap_png=png, fallback_name=name)
    except Exception:
        return None

    _CACHE[mid] = md
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    return md


def load_mobs(mapid: int) -> List[int]:
    """轻量取怪种：只解析一张 json 的 life，不建 MapData、不读 png。"""
    idx = _index()
    hit = idx.get(str(int(mapid)))
    if not hit:
        return []
    cached = _CACHE.get(int(mapid))
    if cached is not None:
        return cached.mob_ids()
    try:
        with open(hit[0], "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return []
    ids = set()
    for v in MapData._seq(raw.get("life")):
        try:
            if str(v.get("type") or "") == "m":
                ids.add(int(str(v.get("id") or "0")))
        except (TypeError, ValueError):
            continue
    ids.discard(0)
    return sorted(ids)


def clear_cache() -> None:
    _CACHE.clear()
    global _INDEX, _INDEX_ROOT
    _INDEX, _INDEX_ROOT = {}, None
