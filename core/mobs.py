# -*- coding: utf-8 -*-
"""L3 怪物模板库（只读源，只写本项目）。

数据源（config.monsters.frames，默认 解包数据/io下载/GMS83帧）：
    <ID>_<名字>/<ID>_<名字>_<动作>_<帧号>.png    每帧一个独立 PNG
    动作名与帧号直接写在文件名里 → 不需要从紧凑图集猜帧集合，也不需要锚点图反查块。

产物（config.monsters.tpl，默认 assets/mobs）：
    <MobID>/
      mob_global.png    stand_0（没有就退 stand 里最实的一帧，再退 move_0）
      mob.png           mob_global 上的面部高反差切片，03 §3.1 / §3.2
      frames/f00.png…   基础组（stand/move/fly/jump/hit1）逐帧
      meta.json         cn-mob-template-v1

历史（2026-12-01 前）：从「解包数据/怪物」的紧凑图集切 alpha 连通域。那条路有两个
死结：①图集按面积装箱，块顺序与 json 帧顺序无关（全库 126 只里只有 3 只同序），
只能靠「怪物锚点」素材反查块归属；②粘连帧、2px 偏移无法避免。换逐帧素材后两条都
不存在了，锚点回到 03 §3.2 的 Sobel 自动提取。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

SCHEMA = "cn-mob-template-v1"
# 2026-12-01 迁到新解包库：怪物/<名>_<7位ID>_json.json + 同名 _怪物贴图.png
FRAME_JSON = "_json.json"
# 图集文件名有两种（同一批解包数据里混着）：
#   常规怪   <名>_<ID>_怪物贴图.png
#   11 只大 BOSS <名>_<ID>_怪物帧_0.png（旁边的 _怪物帧_1.png 是 25x25 RGB 缩略图，
#   不是第二张图集，不要拼）。按顺序取第一个存在的即可。
ATLAS_PNGS = ("_怪物贴图.png", "_怪物帧_0.png")


def atlas_path(json_path: str) -> Optional[str]:
    """json 路径 -> 图集路径；两种命名都试，都没有就返回 None。"""
    base = json_path[:-len(FRAME_JSON)] if json_path.endswith(FRAME_JSON) else json_path
    for suf in ATLAS_PNGS:
        p = base + suf
        if os.path.isfile(p):
            return p
    return None

# 只把这几类动作切成模板：站立 / 走动 / 飞行 / 跳跃 / 受击。
# 不切 die1（死亡消散）和 regen（出生特效）：死亡帧进模板库等于把尸体当活怪，
# 正是 03 §6「绝不打空挥、不打尸体」要防的。
# hit1 保留：怪挨打会切到受击僵直，站桩输出时画面里一大批怪处于这个姿态，
# 旧库完全没有它（用户 2026-12-01 拍板加进来）。
KEEP_ACTS = ("stand", "move", "fly", "jump", "hit1")


# --------------------------------------------------------------------------- 读写

def imread_any(path: str) -> Optional[np.ndarray]:
    """中文路径必须走 fromfile，cv2.imread 读不了。"""
    try:
        buf = np.fromfile(path, dtype=np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    except Exception:
        return None


def imwrite_any(path: str, img: np.ndarray) -> bool:
    try:
        ok, buf = cv2.imencode(".png", img)
        if not ok:
            return False
        buf.tofile(path)
        return True
    except Exception:
        return False


def parse_atlas_name(fn: str) -> Optional[Tuple[str, int]]:
    """`蓝蜗牛_0100101_json.json` -> ('蓝蜗牛', 100101)。

    新库命名是「名在前、ID 在后」，ID 是 7 位补零串，去前导零才是 MobID
    （模板目录名、life 里的 id、matcher 的 mob_id 全按这个整数对齐）。
    """
    if not fn.endswith(FRAME_JSON):
        return None
    base = fn[:-len(FRAME_JSON)]
    name, sep, tail = base.rpartition("_")
    if not sep or not tail.isdigit() or not name:
        return None
    return name, int(tail)


def scan_source(src: str) -> List[Tuple[int, str, str]]:
    """返回 [(mob_id, name, json路径)]，按 MobID 排序；没有同名贴图的跳过。"""
    out = []
    try:
        names = sorted(os.listdir(src))
    except OSError:
        return out
    for fn in names:
        if not fn.endswith(FRAME_JSON):
            continue
        info = parse_atlas_name(fn)
        if info is None:
            continue
        name, mid = info
        png = atlas_path(os.path.join(src, fn))
        if png is None:
            continue                    # 只有 json 没有图集（17 只只有图标，建不了）
        out.append((mid, name, os.path.join(src, fn)))
    return out


# --------------------------------------------------------------- 逐帧素材（GMS83帧）

FRAME_PNG = ".png"


def parse_frame_name(fn: str) -> Optional[Tuple[str, int]]:
    """`0120100_蘑菇仔_stand_2.png` -> ('stand', 2)。

    帧名固定三段尾巴 `<动作>_<帧号>`，动作里不会出现下划线，所以从右往左切。
    """
    base = fn[:-len(FRAME_PNG)] if fn.endswith(FRAME_PNG) else fn
    head, sep, seq = base.rpartition("_")
    if not sep or not seq.isdigit():
        return None
    act = head.rpartition("_")[2]
    if not act:
        return None
    return act, int(seq)


def scan_frames(root: str, keep_acts: Sequence[str] = KEEP_ACTS
                ) -> List[Tuple[int, str, Dict[Tuple[str, int], str]]]:
    """扫逐帧素材库，返回 [(mob_id, name, {(动作, 帧号): 路径})]，按 MobID 排序。

    目录名 `<ID>_<名字>`；只收 keep_acts 里的动作，其它动作（die1/attack/skill…）
    直接丢掉 —— 建库不需要它们，早丢省得后面反复过滤。
    """
    out = []
    try:
        dirs = sorted(os.listdir(root))
    except OSError:
        return out
    keep = set(keep_acts)
    for d in dirs:
        full = os.path.join(root, d)
        if not os.path.isdir(full):
            continue
        mid_s, sep, name = d.partition("_")
        if not sep or not mid_s.isdigit():
            continue
        mid = int(mid_s)
        frames: Dict[Tuple[str, int], str] = {}
        for fn in sorted(os.listdir(full)):
            if not fn.endswith(FRAME_PNG):
                continue
            info = parse_frame_name(fn)
            if info is None:
                continue
            act, seq = info
            if act not in keep:
                continue
            frames[(act, seq)] = os.path.join(full, fn)
        if frames:                       # 一个可用动作都没有的目录直接不收
            out.append((mid, name, frames))
    return out


# --------------------------------------------------------------------------- 03 §3.2

def auto_extract_anchor_feature(gray: np.ndarray,
                                alpha: Optional[np.ndarray] = None
                                ) -> Tuple[int, int, int, int, float]:
    """03 §3.2 不变锚点特征自动提取。返回 (fx, fy, fw, fh, energy)。

    怪物走路/受击时四肢尾巴摆动剧烈，但面部眼部结构稳定且反差强。做法是
    腐蚀 alpha 排除反走样边缘 → Sobel 梯度幅值 → 只在高度前 75%（上半身）
    用均值卷积求局部能量 → 能量峰即面部。

    加了一步：返回峰处能量，方便上层判断这块模板有没有清晰面部（全糊的
    帧不该拿来当 global 代表图）。
    """
    h, w = gray.shape[:2]
    mask = (alpha > 50).astype(np.float32) if alpha is not None else np.ones((h, w), np.float32)
    eroded = cv2.erode(mask, np.ones((3, 3), np.uint8))
    if float(eroded.sum()) < 9:
        eroded = mask                     # 小块腐蚀会消失，退回原掩膜

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx ** 2 + gy ** 2) * eroded

    fw = max(16, int(w * 0.32))
    fh = max(14, int(h * 0.32))
    fw = min(fw, w)
    fh = min(fh, h)

    valid = grad[:max(1, int(h * 0.75)), :]
    if valid.shape[0] < fh:
        valid = grad                     # 太扁的怪就没有"上半身"可言
    energy_map = cv2.filter2D(valid, -1, np.ones((fh, fw), np.float32),
                              borderType=cv2.BORDER_CONSTANT)
    _mn, mx, _ml, loc = cv2.minMaxLoc(energy_map)
    fx = max(0, min(w - fw, loc[0] - fw // 2))
    fy = max(0, min(h - fh, loc[1] - fh // 2))
    return int(fx), int(fy), int(fw), int(fh), float(mx) / float(fw * fh)


def _gray_of(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if rgb.ndim == 3 else rgb


# --------------------------------------------------------------------------- 切块

@dataclass
class Block:
    x: int
    y: int
    w: int
    h: int
    px: int          # 真实不透明像素数（不是 bbox 面积）

    @property
    def box(self) -> int:
        return self.w * self.h

    @property
    def fill(self) -> float:
        return self.px / float(max(1, self.box))

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0


def _near(s: Block, m: Block, pad: int) -> bool:
    """s 的 bbox 外扩 pad 后是否与 m 相交。"""
    return not (s.x - pad > m.x + m.w or m.x - pad > s.x + s.w or
                s.y - pad > m.y + m.h or m.y - pad > s.y + s.h)


@dataclass
class MobTemplate:
    mob_id: int
    name: str
    root: str
    global_file: str
    face_file: str
    w: int
    h: int
    anchor: Tuple[int, int, int, int] = (0, 0, 0, 0)
    blocks: List[dict] = field(default_factory=list)
    frame_count: int = 0
    src: str = ""
    anchor_src: str = ""        # "atlas" = 锚点来自素材库；"sobel" = 03 §3.2 自动提取

    def frame_paths(self) -> List[str]:
        return [os.path.join(self.root, b["file"]) for b in self.blocks]

    def global_rgba(self) -> Optional[np.ndarray]:
        return imread_any(self.global_file)


def split_blocks(img: np.ndarray, keep_ratio: float = 0.12,
                 min_area: int = 120, min_side: int = 10,
                 merge_pad: int = 6) -> List[Block]:
    """alpha 连通域切块 + 把碎件并回主体 + 滤碎块。

    两个坑，都是实测出来的：
    1. **判据必须是真实像素数，不是 bbox 面积**。绿水灵每只主体都在 1590~1675 px，
       但"只有那根茎"的块 bbox 有 63x84=5292，按 bbox 排会把茎选成最大块 ——
       global 直接选出一张空图（这就是第一版踩的坑）。
    2. **茎和主体是分离的连通域**，茎 205~466 px。不合并的话模板缺一根茎，
       而画面上茎是显著特征，匹配分数会被拉低。做法是：先把 px >= 40% 最大 px
       的当主体，碎件只要 px 还够 min_area 就按「bbox 外扩 merge_pad 相交」并进
       最近的主体；并不上（纯装饰）的直接丢。
    """
    a = (img[:, :, 3] > 0).astype(np.uint8)
    _n, _lab, st, _c = cv2.connectedComponentsWithStats(a, 8)
    raw = [Block(int(x), int(y), int(w), int(h), int(px))
           for x, y, w, h, px in st[1:] if w >= min_side and h >= min_side]
    if not raw:
        return []
    pmax = max(b.px for b in raw)
    main = [b for b in raw if b.px >= 0.40 * pmax]
    if not main:
        main = [max(raw, key=lambda b: b.px)]

    for s in raw:
        if s in main or s.px < min_area:
            continue
        best, bestd = None, 1e18
        for m in main:
            if not _near(s, m, merge_pad):
                continue
            d = (s.cx - m.cx) ** 2 + (s.cy - m.cy) ** 2
            if d < bestd:
                bestd, best = d, m
        if best is None:
            continue                  # 并不上 = 纯装饰，丢
        x1 = max(best.x + best.w, s.x + s.w)
        y1 = max(best.y + best.h, s.y + s.h)
        best.x, best.y = min(best.x, s.x), min(best.y, s.y)
        best.w, best.h = x1 - best.x, y1 - best.y
        best.px += s.px

    return [b for b in main if b.px >= min_area and b.px >= keep_ratio * pmax]


def tighten_block(sub: np.ndarray, min_share: float = 0.5,
                  min_px: int = 20) -> np.ndarray:
    """把块裁到真正的主体，丢掉跨帧落进来的邻帧部件。

    贴图排版很紧（帧间隔只有 1~3px），alpha 连通域常常把一个块的框拉到邻帧身上。
    实测绿水灵：某块 64x105，里面是「主体 57x50 + 下方邻帧的茎 49x54」，两块 y 只
    差 1px —— 用「外扩 pad 再判相交」会把它们焊在一起（pad=2 时 51-2 仍在 50 内）。
    这种块当模板有两个坏处：模板尺寸虚大（粗检按面积变慢）、大片空白让匹配位置漂移。

    判据改成「只并真正重叠、且体量相当（>= 主体一半）的块」：
    邻帧部件通常只有主体的 0.1~0.3 倍，这样能干净排掉，而怪物自己分离的手脚
    （体量接近）仍然保留。

    实测绿水灵 13 块：92x46 → 60x46、64x105 → 57x50，其余 11 块本来就紧致、不变。
    """
    if sub is None or sub.ndim != 3 or sub.shape[2] != 4:
        return sub
    a = (sub[:, :, 3] > 0).astype(np.uint8)
    n, _lab, st, _c = cv2.connectedComponentsWithStats(a, 8)
    if n <= 2:
        return sub                      # 只有一个连通域，没什么可收的
    parts = [(int(x), int(y), int(w), int(h), int(px))
             for x, y, w, h, px in st[1:] if px >= min_px]
    if not parts:
        return sub
    bx, by, bw, bh, bpx = max(parts, key=lambda t: t[4])
    x1, y1, x2, y2 = bx, by, bx + bw, by + bh
    for x, y, w, h, px in parts:
        if px < min_share * bpx:
            continue                    # 邻帧部件：体量远小于主体
        if x >= x2 or x + w <= x1 or y >= y2 or y + h <= y1:
            continue                    # 不重叠就与主体无关
        x1, y1 = min(x1, x), min(y1, y)
        x2, y2 = max(x2, x + w), max(y2, y + h)
    return sub[y1:y2, x1:x2]


def keep_frame_count(meta: dict) -> int:
    """这批动作一共有多少帧（stand/move/fly/jump 之和）。

    新库 json 没有统一的 frame_count 字段，帧数要从动作节点头里数。
    """
    n = 0
    for act in KEEP_ACTS:
        v = meta.get(act)
        if isinstance(v, dict):
            n += sum(1 for k in v if str(k).isdigit())
    return n


# --------------------------------------------------------------------------- 锚点素材
#
# 2026-12-01 起锚点**不再自己算**。桌面「冒险岛资源/怪物锚点」下每帧一张切片：
#     <名>_<ID>/<名>_<ID>_<动作>_<帧号>_锚点.png     例：蘑菇仔_0120100_stand_00_锚点.png
# 它比 03 §3.2 的 Sobel 自动提取更靠得住，还顺带解决了一个更致命的问题：
#
#     图集是「裁到内容包围盒后按行紧贴打包」的，`blocks[:frame_count]` 这个
#     「行优先排序取前 N 块」的假设根本不成立 —— 实测 158 只怪里 156 只把垃圾块
#     （连粘块、受击/死亡姿态）留了进来，104 只把真正的 stand/move 帧丢掉了。
#     蘑菇仔 7 张锚点归属的块是 {0,1,4,5,7,8,9}，而截断留下的是 {0..6}：
#     块 2/3/6 是垃圾（块 3 就是那个"翻滚"姿态），真帧 7/8/9 全被丢。
#
# 所以锚点图现在是**帧身份的真值**：能定位到哪块，哪块才算一帧；定位不到的块一律丢弃。
# 找不到锚点素材的怪直接不建（等于没有这个怪），不退回 Sobel。

ANCHOR_SUFFIX = "_锚点.png"
# 锚点图超过图集面积的这个比例 = 导出时切错了（10 只 BOSS 的 frame_00 是 327x163 整图）
ANCHOR_MAX_AREA = 0.25
# 精确匹配判据（mean sqdiff / 255^2），同一份图集裁出来的必然是 0
ANCHOR_SQDIFF = 1e-6
_ANCHOR_ACT_ORDER = {"stand": 0, "move": 1, "fly": 2, "jump": 3}


def scan_anchors(root: str) -> Dict[int, List[Tuple[str, int, str]]]:
    """扫锚点素材库 -> {mob_id: [(动作, 帧号, 路径)]}，按动作/帧号排好。"""
    out: Dict[int, List[Tuple[str, int, str]]] = {}
    if not root or not os.path.isdir(root):
        return out
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if not os.path.isdir(full):
            continue
        name, sep, tail = d.rpartition("_")
        if not sep or not tail.isdigit():
            continue
        rows = []
        for fn in os.listdir(full):
            if not fn.endswith(ANCHOR_SUFFIX):
                continue
            body = fn[:-len(ANCHOR_SUFFIX)]
            parts = body.rsplit("_", 2)
            if len(parts) < 3 or not parts[2].isdigit():
                continue
            act = parts[1]
            rows.append((_ANCHOR_ACT_ORDER.get(act, 9), int(parts[2]), act, os.path.join(full, fn)))
        if rows:
            rows.sort(key=lambda t: (t[0], t[1]))
            out[int(tail)] = [(a, i, p) for _o, i, a, p in rows]
    return out


def _locate_exact(tpl: np.ndarray, canvas: np.ndarray) -> Optional[Tuple[int, int]]:
    """在 canvas 里精确找 tpl（同一份图集裁出来的应当是逐像素相同）。

    返回左上角坐标；找不到或尺寸不符返回 None。
    """
    if tpl is None or canvas is None or tpl.ndim != 3 or canvas.ndim != 3:
        return None
    if tpl.shape[0] > canvas.shape[0] or tpl.shape[1] > canvas.shape[1]:
        return None
    try:
        r = cv2.matchTemplate(canvas[:, :, :3], tpl[:, :, :3], cv2.TM_SQDIFF)
    except cv2.error:
        return None
    mn, _, loc, _ = cv2.minMaxLoc(r)
    if float(mn) / float(max(1, tpl[:, :, :3].size) * 255.0 * 255.0) > ANCHOR_SQDIFF:
        return None
    return int(loc[0]), int(loc[1])


def place_anchors(atlas: np.ndarray, blocks: Sequence[Block],
                  anchors: Sequence[Tuple[str, int, str]]
                  ) -> Tuple[List[dict], int]:
    """把锚点图贴回块上：返回 ([(块号, 动作, 帧号, fx, fy, fw, fh)], 坏图数)。

    先在整张图集里找锚点图的位置（图集坐标），再看哪个块完整包住它；
    有多个块包住时取面积最小的那个（贴得最紧 = 最可能是它自己的帧）。
    同一块被多张锚点图命中只认第一张（按动作顺序，stand 优先）。
    """
    hits: List[dict] = []
    used: set = set()
    bad = 0
    for act, seq, path in anchors:
        a = imread_any(path)
        if a is None or a.ndim != 3 or a.shape[2] != 4:
            bad += 1
            continue
        if (a.shape[0] * a.shape[1] > ANCHOR_MAX_AREA * atlas.shape[0] * atlas.shape[1]
                or int((a[:, :, 3] > 128).sum()) < 12):
            bad += 1
            continue
        at = _locate_exact(a, atlas)
        if at is None:
            bad += 1
            continue
        ax, ay = at
        aw, ah = a.shape[1], a.shape[0]
        owners = [i for i, b in enumerate(blocks)
                  if b.x <= ax and b.y <= ay and ax + aw <= b.x + b.w and ay + ah <= b.y + b.h]
        if not owners:
            bad += 1
            continue
        bi = min(owners, key=lambda i: blocks[i].box)
        if bi in used:
            continue
        used.add(bi)
        hits.append(dict(block=bi, act=act, seq=seq,
                         fx=ax - blocks[bi].x, fy=ay - blocks[bi].y, fw=aw, fh=ah))
    return hits, bad


def pick_global(img: np.ndarray, blocks: Sequence[Block],
                anchors: Sequence[Tuple[int, int, int, int, float]]) -> int:
    """挑"最完整一帧"当 global。

    三道筛，都是踩出来的：
    1. px >= 55% 最大 px —— 排掉残块（茎、半截）。
    2. 宽高都在中位数的 0.6~1.6 倍之内 —— 排掉"多帧挤在一起被连通域焊成
       一大块"的情况（冰石球 47 帧只切出 4 块，那块 336x206 是 4 只并排，
       拿来当模板永远匹配不上单只）。
    3. 剩下按填充率最高 —— 最紧凑饱满，正好排掉"茎把 bbox 拉得很长"的帧。
    """
    wm = float(np.median([b.w for b in blocks])) or 1.0
    hm = float(np.median([b.h for b in blocks])) or 1.0
    pmax = max(b.px for b in blocks)
    cand = [i for i, b in enumerate(blocks) if b.px >= 0.55 * pmax] or list(range(len(blocks)))
    sane = [i for i in cand if 0.6 <= blocks[i].w / wm <= 1.6
            and 0.6 <= blocks[i].h / hm <= 1.6]
    pool = sane or cand
    return max(pool, key=lambda i: (blocks[i].fill, anchors[i][4]))


def audit(tpl: MobTemplate) -> List[str]:
    """模板体检：返回该怪的问题标签，空列表 = 没问题。

    只判能自动判的：多帧粘连、块数远少于帧数、锚点能量异常低。
    """
    tags = []
    if not tpl.blocks:
        return ["无块"]
    ws = [b["w"] for b in tpl.blocks]
    hs = [b["h"] for b in tpl.blocks]
    wm = float(np.median(ws)) or 1.0
    hm = float(np.median(hs)) or 1.0
    if tpl.w / wm > 1.7 or tpl.h / hm > 1.7:
        tags.append("多帧粘连")
    if tpl.frame_count and len(tpl.blocks) / tpl.frame_count < 0.30:
        tags.append("覆盖低")
    ens = [float(b.get("anchor_energy") or 0) for b in tpl.blocks]
    # 锚点来自素材库时没有 energy 这个量（E=0 是正常的），不能按它判"无锚点"
    if tpl.anchor_src != "atlas" and ens and max(ens) <= 0:
        tags.append("无锚点")
    return tags


# --------------------------------------------------------------------------- 构建

def build_one(mid: int, name: str, json_path: str, out_root: str,
              keep_ratio: float, min_area: int, min_side: int,
              anchor_src: Optional[Sequence[Tuple[str, int, str]]] = None
              ) -> Optional[MobTemplate]:
    png = atlas_path(json_path)
    if png is None:
        return None
    img = imread_any(png)
    if img is None or img.ndim != 3 or img.shape[2] != 4:
        return None
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            meta_src = json.load(f)
    except Exception:
        meta_src = {}
    frame_count = keep_frame_count(meta_src)

    blocks = split_blocks(img, keep_ratio, min_area, min_side)
    if not blocks:
        return None

    acts: List[str] = []
    seqs: List[int] = []
    anc_xy: List[Tuple[int, int, int, int, float]] = []
    if anchor_src:
        # 有锚点素材：由锚点图决定哪几块是真帧，锚点位置也用它，不再跑 Sobel。
        hits, nbad = place_anchors(img, blocks, anchor_src)
        if not hits:
            return None                     # 素材全废 = 这只怪不建（用户 2026-12-01 定）
        hits.sort(key=lambda h: (_ANCHOR_ACT_ORDER.get(h["act"], 9), h["seq"]))
        subs, tight = [], []
        for h in hits:
            b = blocks[h["block"]]
            sub = img[b.y:b.y + b.h, b.x:b.x + b.w]
            if sub.shape[0] < h["fy"] + h["fh"] or sub.shape[1] < h["fx"] + h["fw"]:
                continue                    # 理论上不会发生，保险
            px2 = int((sub[:, :, 3] > 0).sum())
            if px2 < min_area:
                continue
            subs.append(sub)
            tight.append(Block(b.x, b.y, b.w, b.h, px2))
            acts.append(h["act"])
            seqs.append(h["seq"])
            anc_xy.append((h["fx"], h["fy"], h["fw"], h["fh"], 0.0))
        if not tight:
            return None
        blocks = tight
    else:
        # 无锚点素材（调用方没给路径）：退回 03 §3.2 的老路子。
        # 注意老路子里的「行优先取前 frame_count 块」这个假设已被证伪，
        # 只是给自测/离线实验留个入口，正式建库必须带锚点素材。
        if frame_count and len(blocks) > frame_count:
            blocks.sort(key=lambda b: (b.y, b.x))
            blocks = blocks[:frame_count]
        subs = []
        tight = []
        for b in blocks:
            sub = tighten_block(img[b.y:b.y + b.h, b.x:b.x + b.w])
            if sub is None or sub.size == 0:
                continue
            h2, w2 = sub.shape[:2]
            px2 = int((sub[:, :, 3] > 0).sum())
            if px2 < min_area:
                continue
            subs.append(sub)
            tight.append(Block(b.x, b.y, w2, h2, px2))
        if not tight:
            return None
        blocks = tight
        acts = ["?"] * len(subs)
        seqs = list(range(len(subs)))

    root = os.path.join(out_root, str(mid))
    fdir = os.path.join(root, "frames")
    os.makedirs(fdir, exist_ok=True)
    # 不删旧帧：批量删除会撞安全策略，而且 meta.json 才是有效清单 ——
    # 块数变多时同名覆盖，变少时多出来的旧文件没人读，留着无害。

    if anchor_src:
        anchors = anc_xy
        # global 直接取 stand_00：拿锚点图定帧之后动作名是已知的，不用再靠
        # 填充率去猜"哪帧最像一只完整的怪"（那个判据会选中团成一团的翻滚帧）。
        gi = 0
        for i, (a, s) in enumerate(zip(acts, seqs)):
            if a == "stand" and s == 0:
                gi = i
                break
    else:
        anchors = [auto_extract_anchor_feature(_gray_of(sub[:, :, :3]), sub[:, :, 3])
                   for sub in subs]
        gi = pick_global(img, blocks, anchors)
    gsub = subs[gi]
    ganchor = anchors[gi]

    global_file = os.path.join(root, "mob_global.png")
    imwrite_any(global_file, gsub)
    fx, fy, fw, fh, _e = ganchor
    face = gsub[fy:fy + fh, fx:fx + fw]
    face_file = os.path.join(root, "mob.png")
    imwrite_any(face_file, face)

    entries = []
    for i, (b, sub, anc) in enumerate(zip(blocks, subs, anchors)):
        fn = "frames/f%02d.png" % i
        imwrite_any(os.path.join(root, fn), sub)
        entries.append({
            "file": fn, "w": b.w, "h": b.h, "px": b.px,
            "fill": round(b.fill, 3),
            "src_xy": [b.x, b.y],
            "act": acts[i], "seq": seqs[i],
            "anchor": [anc[0], anc[1], anc[2], anc[3]],
            "anchor_energy": round(anc[4], 4),
        })

    tpl = MobTemplate(
        mob_id=mid, name=name, root=root,
        global_file=global_file, face_file=face_file,
        w=blocks[gi].w, h=blocks[gi].h,
        anchor=(fx, fy, fw, fh), blocks=entries,
        frame_count=len(entries), src=png,
        anchor_src="atlas" if anchor_src else "sobel",
    )
    meta = {
        "schema": SCHEMA, "mob_id": mid, "mob_name": name,
        "src": png, "frame_count": len(entries),
        "json_frame_count": frame_count,
        "anchor_src": "atlas" if anchor_src else "sobel",
        "block_count": len(entries),
        "global": {"file": "mob_global.png", "w": tpl.w, "h": tpl.h,
                   "act": acts[gi], "seq": seqs[gi],
                   "anchor": list(tpl.anchor),
                   "anchor_energy": entries[gi]["anchor_energy"]},
        "face": {"file": "mob.png", "w": int(face.shape[1]), "h": int(face.shape[0])},
        "blocks": entries,
    }
    with open(os.path.join(root, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return tpl


RETIRED_FILE = "_retired.json"


def build_one_frames(mid: int, name: str,
                     frames: Dict[Tuple[str, int], str], out_root: str,
                     min_area: int = 120, min_alpha: float = 0.05
                     ) -> Optional[MobTemplate]:
    """逐帧素材（GMS83帧）-> 模板。动作名与帧号直接来自文件名。

    和 build_one 的根本区别：不再从紧凑图集切 alpha 连通域，所以没有「哪一块才是
    真帧」这个问题（旧路子 158 只里只有 2 只帧集合是对的），也没有多帧粘连。
    锚点回到 03 §3.2 的 Sobel 面部提取 —— 逐帧素材没有配锚点图，反查法用不上。

    global 按用户 2026-12-01 的要求取 stand_0；只有它缺失或是废帧（alpha 覆盖率
    过低）时才往后兜底，否则粗检会拿到一张几乎全透明的图：mask 为空 → 该怪永远
    0 候选（旧库的木乃伊犬就是这么废掉的）。
    """
    order = {a: i for i, a in enumerate(KEEP_ACTS)}
    keys = sorted(frames, key=lambda k: (order.get(k[0], 99), k[1]))

    subs: List[np.ndarray] = []
    keys_ok: List[Tuple[str, int]] = []
    empty = 0
    for act, seq in keys:
        im = imread_any(frames[(act, seq)])
        if im is None or im.ndim != 3 or im.shape[2] != 4:
            continue
        a = im[:, :, 3]
        if float((a > 128).mean()) < min_alpha:
            empty += 1                  # 怪消散/隐身的帧，alpha 近全零
            continue
        # 素材号称已裁到内容框，但个别的四周仍留 1~2px 透明边；真有边才裁。
        ys, xs = np.nonzero(a > 0)
        if xs.size:
            x0, y0 = int(xs.min()), int(ys.min())
            x1, y1 = int(xs.max()) + 1, int(ys.max()) + 1
            if x0 or y0 or x1 < im.shape[1] or y1 < im.shape[0]:
                im = im[y0:y1, x0:x1]
        if int((im[:, :, 3] > 0).sum()) < min_area:
            continue
        subs.append(np.ascontiguousarray(im))
        keys_ok.append((act, seq))
    if not subs:
        return None

    anchors = [auto_extract_anchor_feature(_gray_of(s[:, :, :3]), s[:, :, 3])
               for s in subs]

    gi = -1
    for i, (a, s) in enumerate(keys_ok):
        if a == "stand" and s == 0:
            gi = i
            break
    if gi < 0:
        stand = [i for i, (a, _s) in enumerate(keys_ok) if a == "stand"]
        if stand:
            # 没有 stand_0 就用 stand 里最"实"的那帧（alpha>128 占比最高）
            gi = max(stand, key=lambda i: float((subs[i][:, :, 3] > 128).mean()))
        else:
            move0 = [i for i, (a, s) in enumerate(keys_ok) if a == "move" and s == 0]
            gi = move0[0] if move0 else 0

    root = os.path.join(out_root, str(mid))
    os.makedirs(os.path.join(root, "frames"), exist_ok=True)

    gsub = subs[gi]
    global_file = os.path.join(root, "mob_global.png")
    imwrite_any(global_file, gsub)
    fx, fy, fw, fh, _e = anchors[gi]
    face = gsub[fy:fy + fh, fx:fx + fw]
    face_file = os.path.join(root, "mob.png")
    imwrite_any(face_file, face)

    entries = []
    for i, sub in enumerate(subs):
        act, seq = keys_ok[i]
        fn = "frames/f%02d.png" % i
        imwrite_any(os.path.join(root, fn), sub)
        h2, w2 = sub.shape[:2]
        px = int((sub[:, :, 3] > 0).sum())
        anc = anchors[i]
        entries.append({
            "file": fn, "w": w2, "h": h2, "px": px,
            "fill": round(px / float(max(1, w2 * h2)), 3),
            "src_xy": [0, 0],
            "act": act, "seq": seq,
            "anchor": [anc[0], anc[1], anc[2], anc[3]],
            "anchor_energy": round(anc[4], 4),
        })

    gh, gw = gsub.shape[:2]
    tpl = MobTemplate(
        mob_id=mid, name=name, root=root,
        global_file=global_file, face_file=face_file,
        w=gw, h=gh,
        anchor=(fx, fy, fw, fh), blocks=entries,
        frame_count=len(entries), src=os.path.dirname(frames[keys[0]]),
        anchor_src="sobel",
    )
    meta = {
        "schema": SCHEMA, "mob_id": mid, "mob_name": name,
        "src": tpl.src, "frame_src": "gms83",
        "frame_count": len(entries),
        "anchor_src": "sobel",
        "block_count": len(entries),
        "dropped_empty": empty,
        "global": {"file": "mob_global.png", "w": gw, "h": gh,
                   "act": keys_ok[gi][0], "seq": keys_ok[gi][1],
                   "anchor": list(tpl.anchor),
                   "anchor_energy": entries[gi]["anchor_energy"]},
        "face": {"file": "mob.png", "w": int(face.shape[1]), "h": int(face.shape[0])},
        "blocks": entries,
    }
    with open(os.path.join(root, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return tpl


def _built_from_frames(mid: int, out_root: str) -> bool:
    """该怪的 meta 是不是逐帧素材（GMS83帧）建出来的。"""
    mp = os.path.join(out_root, str(mid), "meta.json")
    if not os.path.isfile(mp):
        return False
    try:
        with open(mp, "r", encoding="utf-8") as f:
            return json.load(f).get("frame_src") == "gms83"
    except Exception:
        return False


def _write_retired(out_root: str, ids: Sequence[int], why: str) -> None:
    try:
        with open(os.path.join(out_root, RETIRED_FILE), "w", encoding="utf-8") as f:
            json.dump({"schema": SCHEMA, "ids": sorted(set(ids)), "why": why},
                      f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def build_from_frames(frames_root: str, out_root: str, only: Optional[set] = None,
                      min_area: int = 120, force: bool = False, progress=None,
                      keep_acts: Sequence[str] = KEEP_ACTS) -> Dict[str, object]:
    """用逐帧素材库（GMS83帧）重建模板库。

    这里是**唯一权威来源**：素材里没有的怪一律登记进 `_retired.json`（= 没有这个怪），
    旧 meta 不删但 load_all 会跳过 —— 用户 2026-12-01 拍板「只用新素材，没有的不要了」。
    """
    items = [it for it in scan_frames(frames_root, keep_acts)
             if not only or it[0] in only]
    os.makedirs(out_root, exist_ok=True)
    ok, fail, frames_n = [], [], 0
    skipped = 0
    for i, (mid, name, fmap) in enumerate(items, 1):
        tpl = None
        if not force and _built_from_frames(mid, out_root):
            tpl = load(mid, out_root)
            if tpl is not None:
                skipped += 1
        if tpl is None:
            try:
                tpl = build_one_frames(mid, name, fmap, out_root, min_area=min_area)
            except Exception as exc:                 # 单只坏掉不能中断全库
                fail.append((mid, name, repr(exc)))
                tpl = None
        if tpl is None:
            if not any(f[0] == mid for f in fail):
                fail.append((mid, name, "无可用的基础组帧"))
        else:
            ok.append(tpl)
            frames_n += len(tpl.blocks)
        if progress:
            progress(i, len(items), mid, name, tpl)

    # 磁盘上有 meta、但这次没建起来的，全部视为「没有这个怪」。
    # 只在全量建库时重算名单：--only 只重建几只时若照算，会把其余全部误登记成 retired。
    built = {t.mob_id for t in ok}
    if only is None:
        on_disk = [int(d) for d in os.listdir(out_root)
                   if d.isdigit() and os.path.isfile(os.path.join(out_root, d, "meta.json"))]
        retired = sorted(set(on_disk) - built)
        _write_retired(out_root, retired, "新素材库（GMS83帧）里没有这只怪，视为没有")
    else:
        retired = sorted(retired_ids(out_root))
    return {"total": len(items), "ok": ok, "fail": fail,
            "frames": frames_n, "skipped": skipped, "retired": retired}


def build(src: str, out_root: str, only: Optional[set] = None,
          keep_ratio: float = 0.12, min_area: int = 120, min_side: int = 10,
          force: bool = False, progress=None,
          anchor_root: str = "", frames_root: str = "",
          keep_acts: Sequence[str] = KEEP_ACTS) -> Dict[str, object]:
    """全库（或指定 MobID）生成模板。返回统计 dict。

    默认增量：已有 meta.json 的怪直接读回跳过（素材不变就不用重建，
    2048x1024 这种大图集单只要 0.7s，全量重跑没必要）。force=True 强制重做。

    anchor_root 给定时，帧集合与锚点位置都来自锚点素材；该目录下没有可用锚点的怪
    会被记进 `<out_root>/_retired.json`，`load_all` 之后跳过它们（= 没有这个怪）。
    旧 meta.json 不删（不碰批量删除），靠名单失效。

    frames_root 给定时走逐帧素材（GMS83帧）建库，见 build_from_frames：
    动作名/帧号来自文件名，素材里没有的怪一律登记 retired。
    """
    if frames_root:
        return build_from_frames(frames_root, out_root, only=only, min_area=min_area,
                                 force=force, progress=progress, keep_acts=keep_acts)
    anchor_map = scan_anchors(anchor_root) if anchor_root else {}
    items = [it for it in scan_source(src) if not only or it[0] in only]
    os.makedirs(out_root, exist_ok=True)
    ok, fail, frames = [], [], 0
    skipped = 0
    no_anchor: List[int] = []
    for i, (mid, name, jp) in enumerate(items, 1):
        tpl = None
        # 有锚点库时，锚点素材是硬前提：没素材 = 没有这个怪，直接跳过，
        # 不再退回 Sobel（否则空目录的怪会带着老逻辑的错帧集合混进库里）。
        if anchor_root and mid not in anchor_map:
            no_anchor.append(mid)
            fail.append((mid, name, "无锚点素材"))
            if progress:
                progress(i, len(items), mid, name, None)
            continue
        if not force and os.path.isfile(os.path.join(out_root, str(mid), "meta.json")):
            tpl = load(mid, out_root)
            # 指定了锚点库时，Sobel 时代的旧模板一律不沿用（帧集合是错的），强制重建。
            if tpl is not None and anchor_root and tpl.anchor_src != "atlas":
                tpl = None
            if tpl is not None:
                skipped += 1
        if tpl is None:
            try:
                tpl = build_one(mid, name, jp, out_root, keep_ratio, min_area, min_side,
                                anchor_src=anchor_map.get(mid) if anchor_root else None)
            except Exception as exc:                  # 单只坏掉不能中断全库
                fail.append((mid, name, repr(exc)))
                tpl = None
        if tpl is None:
            if not any(f[0] == mid for f in fail):
                if anchor_root and mid in anchor_map:
                    no_anchor.append(mid)
                    fail.append((mid, name, "锚点素材全废"))
                elif anchor_root:
                    no_anchor.append(mid)
                    fail.append((mid, name, "无锚点素材"))
                else:
                    fail.append((mid, name, "无法切块"))
        else:
            ok.append(tpl)
            frames += len(tpl.blocks)
        if progress:
            progress(i, len(items), mid, name, tpl)
    if anchor_root:
        rp = os.path.join(out_root, RETIRED_FILE)
        try:
            with open(rp, "w", encoding="utf-8") as f:
                json.dump({"schema": SCHEMA, "ids": sorted(no_anchor),
                           "why": "无可用锚点素材，视为没有这个怪"}, f,
                          ensure_ascii=False, indent=1)
        except Exception:
            pass
    return {"total": len(items), "ok": ok, "fail": fail,
            "frames": frames, "skipped": skipped, "retired": no_anchor}


# --------------------------------------------------------------------------- 读回

def load(mob_id: int, tpl_root: str) -> Optional[MobTemplate]:
    root = os.path.join(tpl_root, str(mob_id))
    mp = os.path.join(root, "meta.json")
    if not os.path.isfile(mp):
        return None
    try:
        with open(mp, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception:
        return None
    if meta.get("schema") != SCHEMA:
        return None
    g = meta.get("global") or {}
    return MobTemplate(
        mob_id=int(meta["mob_id"]), name=meta.get("mob_name", ""), root=root,
        global_file=os.path.join(root, g.get("file", "mob_global.png")),
        face_file=os.path.join(root, "mob.png"),
        w=int(g.get("w") or 0), h=int(g.get("h") or 0),
        anchor=tuple(g.get("anchor") or (0, 0, 0, 0)),
        blocks=list(meta.get("blocks") or []),
        frame_count=int(meta.get("frame_count") or 0),
        src=meta.get("src", ""),
        anchor_src=meta.get("anchor_src", ""),
    )


def retired_ids(tpl_root: str) -> set:
    """没有锚点素材、被判定为「没有这个怪」的 MobID 集合。"""
    p = os.path.join(tpl_root, RETIRED_FILE)
    if not os.path.isfile(p):
        return set()
    try:
        with open(p, "r", encoding="utf-8") as f:
            return {int(x) for x in (json.load(f).get("ids") or [])}
    except Exception:
        return set()


def load_all(tpl_root: str) -> List[MobTemplate]:
    out = []
    try:
        names = sorted(os.listdir(tpl_root))
    except OSError:
        return out
    dead = retired_ids(tpl_root)
    for d in names:
        if not d.isdigit():
            continue
        if int(d) in dead:
            continue                      # 旧 meta 还在，但不参与识别
        t = load(int(d), tpl_root)
        if t is not None:
            out.append(t)
    return out


def load_templates(tpl_root: str, only: Optional[set] = None
                   ) -> List[dict]:
    """给匹配用的扁平列表：每块一张 {mob_id, name, rgb, alpha, w, h, file}。"""
    out = []
    for tpl in load_all(tpl_root):
        if only and tpl.mob_id not in only:
            continue
        for b in tpl.blocks:
            p = os.path.join(tpl.root, b["file"])
            img = imread_any(p)
            if img is None or img.ndim != 3 or img.shape[2] != 4:
                continue
            out.append({
                "mob_id": tpl.mob_id, "name": tpl.name, "path": p,
                "rgb": img[:, :, :3].copy(), "alpha": img[:, :, 3].copy(),
                "w": img.shape[1], "h": img.shape[0],
                "anchor": tuple(b.get("anchor") or (0, 0, 0, 0)),
            })
    return out
