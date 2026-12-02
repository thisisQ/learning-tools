"""小地图指纹识别：OCR 的第二证据。

为什么需要这一层
----------------
OCR 把「射手训练场Ⅰ」末尾的罗马数字认成全角「！」——1x/2x/3x/4x/6x 六种放大**全部读成
「！」**，置信度 0.83~0.84，属于"自信地读错"，不是看不清。

而字库里 `射手训练场Ⅰ/Ⅱ/Ⅲ` 是三张不同的图（104040000/001/002），归一后只差末尾编号。
文字层面根本分不开：`match('射手训练场')` 的模糊得分与三条候选完全相同（gap=0），
按"不猜"的规矩判 ambig 拒绝回答，表现成界面上永远「未识别地图」。

把「！」硬当「1」是错的：真身若是Ⅱ、Ⅲ 就会认错图。文档 00 §1 B4 说得明白，
**认错图比不认图更糟**——加载了错的 foothold，世界坐标会吸附到不存在的平台面。

所以找第二证据：**小地图画布本身就是这张图的缩略图，形状特征极强**。
旧脚本 `SingleAuto/core/mapident.py` 用的就是这一招，注释原话「训练场Ⅰ/Ⅱ 一眼分开」。

实测（1366×768，解包数据 332 张）
--------------------------------
    建库 323 张有图，48×36 归一化指纹    365ms（一次性，落盘缓存后 ~20ms）
    **屏幕小地图是库图的 1:1 局部裁切**（有卷轴时）：
        射手训练场Ⅰ 整图缩放相关 **0.075** / 1:1 滑窗 **0.651**（第二名 0.18）
    → 选图必须用 1:1 滑窗（`best_slide`），整图归一化比对对局部视口无效。
    → 48×36 向量粗筛也不能用来给候选：局部视口与整图向量差太远，
      实测真实图在全库向量里排第 **185**，粗筛必然筛掉。
    族内 3 张滑窗 4.6ms。（全库 332 张滑窗实测首次 425ms / 缓存后 98ms —— 太慢，不做。）

素材只认 `config.maplib.root`（桌面「冒险岛资源/解包数据」）的
`狩猎地图/<名>_<ID>_小地图.png`，与 mapdata 共用同一个索引。

判据（全部满足才给答案，否则继续"未识别"）
------------------------------------------
    best >= fp_min(0.55)  且  best - second >= fp_gap(0.12)

小地图被 UI 压住时相关性会整体下掉，`fp_occl(0.35)` 是"已认定地图掉到这里 = 被挡"的门限，
只用来触发日志提示，不参与选图。
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence

import cv2
import numpy as np

from . import config, mapdata

# 48×36 足够分开训练场Ⅰ/Ⅱ/Ⅲ 这种同族图；再小会糊，再大只是白费算力。
FP_W, FP_H = 48, 36


def _vec(gray: np.ndarray) -> Optional[np.ndarray]:
    """任意灰度图 -> (FP_W*FP_H,) 去均值、单位方差的浮点指纹。"""
    if gray is None or gray.size == 0:
        return None
    a = cv2.resize(gray, (FP_W, FP_H), interpolation=cv2.INTER_AREA).astype(np.float32)
    m = float(a.mean())
    s = float(a.std())
    if s < 1e-6:                       # 纯色/全黑：没有形状信息，不能当证据
        return None
    return ((a - m) / s).ravel()


def _to_gray(img: np.ndarray) -> Optional[np.ndarray]:
    if img is None:
        return None
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    if img.shape[2] == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return None


def _cache_path() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "assets", "maps", "_minimap_fp.npz")


def build(log=None) -> Dict[str, object]:
    """扫全库建成指纹矩阵。ids[i] 对应 mat[i]。"""
    log = log or (lambda *a, **k: None)
    idx = mapdata._index()
    root = config.get().get("maplib", {}).get("root") or ""
    ids: List[int] = []
    vecs: List[np.ndarray] = []
    for mid, (_geo, png, _name) in idx.items():
        if not png:
            continue
        im = mapdata._read_png(png)
        g = _to_gray(im)
        v = _vec(g) if g is not None else None
        if v is None:
            continue
        try:
            ids.append(int(mid))
        except Exception:
            continue
        vecs.append(v)
    mat = np.stack(vecs).astype(np.float32) if vecs else np.zeros((0, FP_W * FP_H), np.float32)
    return {"ids": np.asarray(ids, dtype=np.int64), "mat": mat, "root": root}


class MapFinger:
    """懒加载 + 盘上缓存。只在 OCR 给不出唯一答案时调用，视觉线程里也不会卡。"""

    def __init__(self, cfg: Optional[dict] = None, log=None):
        c = (cfg or {}).get("ocr") or {}
        self.enabled = bool(c.get("fp_enabled", True))
        self.fp_min = float(c.get("fp_min", 0.55))
        self.fp_gap = float(c.get("fp_gap", 0.12))
        self.fp_occl = float(c.get("fp_occl", 0.35))
        self._log = log or (lambda *a, **k: None)
        self._ids: Optional[np.ndarray] = None
        self._mat: Optional[np.ndarray] = None
        self._pos: Dict[int, int] = {}
        self._bad = False
        self._cvs: Dict[int, np.ndarray] = {}     # 滑窗用的库图灰度，小缓存

    # ------------------------------------------------------------ 建库/加载
    def load(self) -> bool:
        if self._mat is not None:
            return True
        if self._bad or not self.enabled:
            return False
        path = _cache_path()
        root = config.get().get("maplib", {}).get("root") or ""
        n_lib = len(mapdata._index())
        try:
            if os.path.exists(path):
                d = np.load(path)
                if (str(d["root"]) == root and int(d["n"]) == n_lib
                        and d["mat"].shape[1] == FP_W * FP_H):
                    self._ids = d["ids"]
                    self._mat = d["mat"].astype(np.float32)
                    self._pos = {int(m): i for i, m in enumerate(self._ids)}
                    return True
        except Exception:
            pass                       # 缓存坏了就当没有，下面重建
        try:
            d = build(self._log)
            self._ids = d["ids"]
            self._mat = d["mat"]
            self._pos = {int(m): i for i, m in enumerate(self._ids)}
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                np.savez_compressed(path, ids=self._ids, mat=self._mat,
                                    root=np.asarray(str(d["root"])),
                                    n=np.asarray(n_lib, dtype=np.int64))
            except Exception as e:
                self._log("[图] 指纹缓存写入失败（不影响识别）: %s" % e)
            self._log("[图] 地图指纹 %d 张就绪" % len(self._ids))
            return True
        except Exception as e:
            self._bad = True
            self._log("[图] 指纹不可用: %s" % e)
            return False

    # ------------------------------------------------------------ 比对
    def _scores(self, gray: np.ndarray) -> Optional[np.ndarray]:
        r = _vec(_to_gray(gray))
        if r is None:
            return None
        return (self._mat @ r) / float(r.size)

    def score_of(self, gray: np.ndarray, mapid: int) -> Optional[float]:
        """单张图的分数。用来判断"已认定地图的小地图是不是被挡住了"。

        返回 None 表示无法判断（地图不在库内 / 指纹库没建起来）；
        返回 0.0 表示画布**没有任何形状信息**（纯色、全黑），等同"完全对不上"。
        """
        if not self.load() or int(mapid) not in self._pos:
            return None
        g = _to_gray(gray)
        if g is None or g.size == 0 or float(g.std()) < 1e-6:
            return 0.0
        cv_g = self._canvas_gray(int(mapid))
        if cv_g is None:
            return None
        # 与 best_slide 同一把尺子：视口是库图的局部，必须滑窗比
        return float(self._slide(cv_g, g))

    def best(self, gray: np.ndarray, cand_ids: Optional[Sequence[int]] = None) -> Optional[dict]:
        """返回 {"mapid","score","second","gap"}；cand_ids 给了就只在族内比。

        不在这里做门限判断 —— 门限归调用方，方便日志区分"分低"和"分不开"。
        """
        if not self.load():
            return None
        sc = self._scores(gray)
        if sc is None:
            return None
        if cand_ids:
            pos = [self._pos[int(m)] for m in cand_ids if int(m) in self._pos]
            if not pos:
                return None
            sub = sc[pos]
            order = np.argsort(-sub)
            bi = pos[int(order[0])]
            second = float(sub[int(order[1])]) if len(order) > 1 else 0.0
        else:
            order = np.argsort(-sc)
            bi = int(order[0])
            second = float(sc[int(order[1])]) if len(order) > 1 else 0.0
        top = float(sc[bi])
        return {"mapid": int(self._ids[bi]), "score": top,
                "second": second, "gap": top - second}

    # ------------------------------------------------------------ 1:1 滑窗
    def _canvas_gray(self, mid: int) -> Optional[np.ndarray]:
        """取库图灰度，带小缓存（不进 mapdata 的 LRU，免得把当前地图挤出去）。"""
        mid = int(mid)
        if mid in self._cvs:
            return self._cvs[mid]
        hit = mapdata._index().get(str(mid))
        if not hit or not hit[1]:
            return None
        g = _to_gray(mapdata._read_png(hit[1]))
        if g is None:
            return None
        if len(self._cvs) >= 400:          # 全库 332 张灰度约 11MB，一次读全，之后不再碰盘
            self._cvs.pop(next(iter(self._cvs)))
        self._cvs[mid] = g
        return g

    @staticmethod
    def _slide(g_cv: np.ndarray, g_roi: np.ndarray) -> float:
        """库图里找视口，返回最高相关。库图比视口还小时退回整图缩放。"""
        try:
            if g_cv.shape[0] >= g_roi.shape[0] and g_cv.shape[1] >= g_roi.shape[1]:
                r = cv2.matchTemplate(g_cv.astype(np.float32), g_roi.astype(np.float32),
                                      cv2.TM_CCOEFF_NORMED)
                return float(r.max())
            b = cv2.resize(g_cv, (g_roi.shape[1], g_roi.shape[0]), interpolation=cv2.INTER_AREA)
            r = cv2.matchTemplate(g_roi.astype(np.float32), b.astype(np.float32),
                                  cv2.TM_CCOEFF_NORMED)
            return float(r[0, 0])
        except Exception:
            return 0.0

    def best_slide(self, img: np.ndarray, cand_ids: Optional[Sequence[int]] = None) -> Optional[dict]:
        """选图：屏幕小地图是库图的 **1:1 局部裁切**，不是整图。

        实测 1366×768 射手训练场Ⅰ：整图缩放相关 **0.075**，1:1 滑窗 **0.651**
        —— 地图有卷轴时视口只框住库图的一块，归一化整图比对必然失效。
        所以这里逐张 1:1 matchTemplate 取最高分。

        只比 `cand_ids`（OCR 缩到一族的那几张）。**没有候选就不认**：
        全库 332 张滑窗要 98~425ms，且 01 §5.1 的「<2ms」是给单张匹配定的，
        拿它当全库搜索用既超时又超出文档范围，用户明确不要这条路。
        """
        g = _to_gray(img)
        if g is None or g.size == 0 or float(g.std()) < 1e-6:
            return None
        if not cand_ids:
            return None
        ids = [int(m) for m in cand_ids]
        scored = []
        for mid in ids:
            cv_g = self._canvas_gray(mid)
            if cv_g is None:
                continue
            scored.append((self._slide(cv_g, g), mid))
        if not scored:
            return None
        scored.sort(key=lambda x: -x[0])
        top_s, top_m = scored[0]
        second = float(scored[1][0]) if len(scored) > 1 else 0.0
        return {"mapid": int(top_m), "score": float(top_s),
                "second": second, "gap": float(top_s) - second}


def preload(log=None) -> bool:
    """启动时预热：建库/读缓存 + 立刻跑一次，保证视觉循环第一帧就能用。"""
    fk = MapFinger(config.get(), log=log)
    return fk.load()
