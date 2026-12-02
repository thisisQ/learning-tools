# -*- coding: utf-8 -*-
"""用官方解包怪物帧做模板匹配探测 —— 只读，不发任何按键。

用法：
    python tools/probe_mobs.py                     # 实时抓屏，全库扫一遍
    python tools/probe_mobs.py --top 15            # 多列几个候选
    python tools/probe_mobs.py --frames stand,move # 每只怪多取几帧
    python tools/probe_mobs.py --image logs/xxx.png  # 用已有截图，不抓屏
    python tools/probe_mobs.py --only 130101       # 只测指定 MobID

为什么用它：03 文档走「多尺度模板 + 锚点 + NMS + MOT」，模板来源是官方 WZ Sprite
（带 Alpha）。它先验证两件最基础的事：
  1. 官方帧在这版客户端的画面上，1:1 能不能直接命中
  2. 命中不了差多少倍 —— 也就是 03 §8.1 那个 `scale` 到底是多少

匹配用 TM_CCORR_NORMED + alpha 掩膜（03 §8.3 明确要求）。不带掩膜时模板四周的
透明区被当成纯黑参与运算，复杂背景下置信度会掉得一塌糊涂。

**这版只做单尺度**，不做金字塔、不做锚点、不做 NMS —— 那是下一步。目的是先拿到
「有没有」「多大」「分数多少」这三个数，其它都是在这个基础上加。
"""

from __future__ import annotations

import os
import sys
import time
from typing import List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core.config import load, LOGS
from core import mobs as moblib

# 素材唯一来源：桌面解包数据的怪物帧（图集 + 帧清单）。
# 老库 `冒险岛资源/怪物` 是上一版解包（切好单帧），已弃用 —— 用户 2026-11-30 定：
# 「以后素材都用解包数据」。
DEFAULT_ROOT = r"C:/Users/43432/Desktop/冒险岛资源/解包数据/怪物帧"

# 要排除的固定 UI 区域（相对画面比例），避免图标被当怪物。
# 小地图在左上角（实测面板 ~ x0-280 y0-260），底部血条/快捷栏 ~ y700+。
EXCLUDE = [
    (0.00, 0.00, 0.22, 0.36),    # 小地图面板
    (0.00, 0.90, 1.00, 1.00),    # 底部 UI
]


def imread_any(path: str) -> Optional[np.ndarray]:
    """中文路径必须走 fromfile，cv2.imread 在这里读不了。"""
    try:
        buf = np.fromfile(path, dtype=np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    except Exception:
        return None


def parse_mob_dir(name: str) -> Optional[Tuple[str, int]]:
    """`红蜗牛_Red Snail_130101` -> ('红蜗牛', 130101)。"""
    parts = name.rsplit("_", 1)
    if len(parts) != 2:
        return None
    tail = parts[1].strip()
    if not tail.isdigit():
        return None
    return parts[0], int(tail)


def pick_frames(frames_dir: str, which: List[str], limit_per_tpl: int = 1) -> List[str]:
    """按动作前缀挑帧。which=['stand','move'] 时每类最多取 limit_per_tpl 张。"""
    try:
        files = sorted(f for f in os.listdir(frames_dir) if f.lower().endswith(".png"))
    except OSError:
        return []
    out = []
    for act in which:
        hit = [f for f in files if f.startswith(act)]
        out.extend(hit[:limit_per_tpl])
    if not out:                      # 兜底：拿第一张
        out = files[:1]
    return [os.path.join(frames_dir, f) for f in out]


def build_templates(root: str, which: List[str], only: Optional[set],
                    per_tpl: int, keep: Optional[Tuple[float, int, int]] = None
                    ) -> List[dict]:
    """自动识别两种素材目录，返回 [{mob_id, name, path, rgb, alpha, w, h}]。

    A) 解包数据图集（唯一来源，默认）
       `<MobID>_<名>_帧清单.json` + `<MobID>_<名>_图集_0.png`
       图集是「按行紧凑打包」的 sprite sheet，**帧清单里没有每帧的矩形**，
       而且帧与帧之间只隔 1~3px 透明带 —— 试过按行/按列找全透明间隙来分帧，
       结果整行粘成一整条（蓝蜗牛 3 列只切成 1 块）。所以不猜帧边界，直接拿
       **每个 alpha 连通域当一张模板**：怪物是单个连通体，切出来就是一只完整的怪，
       裁紧透明边只会让掩膜更干净。全库 159 只统计：切块数/帧数 中位 0.81，
       蓝蜗牛 8/9、绿水灵 14/16，够覆盖姿态。

    B) 旧单帧目录（`<名>_<英文>_<MobID>/frames/*.png`）
       保留只为对照，`--root` 指过去才走这条路。
    """
    if any(f.endswith("_帧清单.json") for f in _listdir(root)):
        return _from_atlas(root, only, keep)
    return _from_frames(root, which, only, per_tpl)


def _listdir(p: str) -> List[str]:
    try:
        return os.listdir(p)
    except OSError:
        return []


def parse_atlas_name(fn: str) -> Optional[Tuple[str, int]]:
    """`100101_蓝蜗牛_帧清单.json` -> ('蓝蜗牛', 100101)。"""
    base = fn.replace("_帧清单.json", "")
    head, sep, name = base.partition("_")
    if not sep or not head.isdigit() or not name:
        return None
    return name, int(head)


def _from_atlas(root: str, only: Optional[set],
                keep: Optional[Tuple[float, int, int]] = None) -> List[dict]:
    ratio, min_area, min_side = keep or (0.25, 200, 10)
    tpls = []
    for fn in sorted(_listdir(root)):
        if not fn.endswith("_帧清单.json"):
            continue
        info = parse_atlas_name(fn)
        if info is None:
            continue
        name, mid = info
        if only and mid not in only:
            continue
        png = os.path.join(root, fn.replace("_帧清单.json", "_图集_0.png"))
        img = imread_any(png)
        if img is None or img.ndim != 3 or img.shape[2] != 4:
            continue
        a = (img[:, :, 3] > 0).astype(np.uint8)
        if int(a.sum()) == 0:
            continue
        n, _lab, st, _c = cv2.connectedComponentsWithStats(a, 8)
        cand = [(int(x), int(y), int(w), int(h)) for x, y, w, h, ar in st[1:]
                if w >= min_side and h >= min_side]
        if not cand:
            continue
        amax = max(w * h for _, _, w, h in cand)
        for i, (x, y, w, h) in enumerate(cand):
            # 过滤碎块：眼睛/高光这类分离小件单独当模板只会误报
            if w * h < min_area or w * h < ratio * amax:
                continue
            sub_a = img[y:y + h, x:x + w, 3]
            if int(sub_a.max()) < 60:
                continue
            tpls.append({
                "mob_id": mid, "name": name, "path": "%s#blk%d" % (png, i),
                "rgb": img[y:y + h, x:x + w, :3].copy(),
                "alpha": sub_a.copy(),
                "w": w, "h": h,
            })
    return tpls


def _from_frames(root: str, which: List[str], only: Optional[set],
                 per_tpl: int) -> List[dict]:
    """旧单帧目录（每帧一个 png）。"""
    tpls = []
    if not os.path.isdir(root):
        return tpls
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if not os.path.isdir(full):
            continue
        info = parse_mob_dir(d)
        if info is None:
            continue
        name, mid = info
        if only and mid not in only:
            continue
        for p in pick_frames(os.path.join(full, "frames"), which,
                             per_tpl if per_tpl > 0 else 999):
            img = imread_any(p)
            if img is None or img.ndim != 3 or img.shape[2] != 4:
                continue
            # 全透明的帧（有些 die 帧 alpha 全是 0）没有匹配价值
            if int(img[:, :, 3].max()) < 60:
                continue
            tpls.append({
                "mob_id": mid, "name": name, "path": p,
                "rgb": img[:, :, :3].copy(),
                "alpha": img[:, :, 3].copy(),
                "w": img.shape[1], "h": img.shape[0],
            })
    return tpls


def exclude_mask(shape: Tuple[int, int]) -> np.ndarray:
    """可搜索区域掩膜，UI 区置 0。"""
    h, w = shape
    m = np.ones((h, w), np.uint8)
    for x0, y0, x1, y1 in EXCLUDE:
        m[int(h * y0):int(h * y1), int(w * x0):int(w * x1)] = 0
    return m


def match_one(chans, tpl: dict, scale: float, search: np.ndarray):
    """单模板单尺度匹配。返回 (score, (x, y, w, h), res) 或 None。

    **必须用彩色（三通道分别匹配后取均值），不能用灰度。** 实测同一帧：
        绿水灵 move_2 @正确位置   灰度 0.5255  彩色 0.6986
        蓝蜗牛 stand_0 @正确位置  灰度 0.6171  彩色 0.6235
        蓝蜗牛模板 在绿水灵位置   灰度 0.08~-0.09  彩色 -0.03~-0.13
    灰度把「绿水灵 / 蓝蜗牛」这两个同形状小圆怪混成一片（NMS 后蓝蜗牛模板被
    钉在绿水灵身上报 0.61）；彩色直接把交叉响应压到负数。代价是 3.4 倍耗时
    （34ms vs 10ms/次），所以实时链路要配合局部 ROI 或粗筛，不能全图彩扫。

    OpenCV 5 的 matchTemplate 只接受 2D（`_img.dims() <= 2`），多通道会直接报错，
    所以只能逐通道跑再合并。

    **掩膜内零均值化**是另一半关键：`TM_CCORR_NORMED` 直接用原始灰度做内积时，
    画面里任何亮背景都能跟模板「长得像」——实测 113 个模板全挤在 0.90~0.94，
    完全不可分。掩膜内减去均值（掩膜外清零）后只剩形状/明暗结构，才有区分度。
    """
    t_rgb, t_a = tpl["rgb"], tpl["alpha"]
    if abs(scale - 1.0) > 1e-3:
        nw = max(4, int(round(tpl["w"] * scale)))
        nh = max(4, int(round(tpl["h"] * scale)))
        t_rgb = cv2.resize(t_rgb, (nw, nh),
                           interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        t_a = cv2.resize(t_a, (nw, nh),
                         interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    th, tw = t_rgb.shape[:2]
    if th > chans[0].shape[0] or tw > chans[0].shape[1]:
        return None
    m = (t_a > 128).astype(np.uint8)          # 128 而不是 50：这批 sprite 的 alpha 是二值的
    if int(m.sum()) < 12:
        return None

    acc = None
    for c in range(3):
        ch = t_rgb[:, :, c].astype(np.float32)
        t = (ch - float(ch[m > 0].mean())) * m    # 掩膜内零均值，掩膜外清零
        if int((t * t).sum()) < 1.0:
            continue                          # 这个通道是纯色，没信息
        try:
            r = cv2.matchTemplate(chans[c], t, cv2.TM_CCORR_NORMED, mask=m * 255)
        except cv2.error:
            return None
        r = np.nan_to_num(r, nan=-1.0, posinf=-1.0, neginf=-1.0)
        acc = r if acc is None else acc + r
    if acc is None:
        return None
    res = (acc / 3.0).astype(np.float32)
    res[search[:res.shape[0], :res.shape[1]] == 0] = -1.0   # 屏蔽 UI 区
    _min, mx, _ml, loc = cv2.minMaxLoc(res)
    if not np.isfinite(mx):
        return None
    return float(mx), (int(loc[0]), int(loc[1]), int(tw), int(th)), res


def find_peaks(res: np.ndarray, thr: float, min_dist: int = 6):
    """取所有局部极大值（不只是全局最大），用于多目标。

    不做这一步就只能一帧报一只怪 —— 场景里有三只绿水灵时会漏两只。
    min_dist 给 6 是因为怪物最小约 30px，相隔 6px 以内的峰必是同一只。
    """
    k = min_dist * 2 + 1
    dil = cv2.dilate(res, np.ones((k, k), np.float32))
    ys, xs = np.where((res >= dil) & (res > thr))
    return [(float(res[y, x]), int(x), int(y)) for y, x in zip(ys, xs)]


def _iou(a, b) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    iw, ih = max(0, x2 - x1), max(0, y2 - y1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    return inter / float(aw * ah + bw * bh - inter)


def nms(dets: List[tuple], thr: float = 0.35) -> List[tuple]:
    """标准 IoU 抑制（03 §4.2）。同一只怪会被多帧/多尺度重复命中，必须合并。"""
    dets = sorted(dets, key=lambda d: -d[0])
    keep = []
    for d in dets:
        if all(_iou(d[2], k[2]) < thr for k in keep):
            keep.append(d)
    return keep


def grab_live(cfg: dict) -> Optional[np.ndarray]:
    from core.capture import ScreenCapture
    from core.window import find_by_keyword

    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        return None
    cap = ScreenCapture(hw, crop=tuple(cfg["capture"]["crop"]) if cfg["capture"].get("crop") else None)
    frame = None
    for _ in range(4):
        frame = cap.grab()
        if frame is not None:
            break
        time.sleep(0.05)
    cap.close()
    if frame is None:
        print("抓帧失败：游戏窗口最小化了？把它恢复正常大小再跑。")
    return frame


def main() -> int:
    argv = sys.argv[1:]

    def opt(flag: str, default=None):
        if flag in argv:
            i = argv.index(flag)
            return argv[i + 1] if i + 1 < len(argv) else default
        return default

    cfg = load()
    mcfg = cfg.get("monsters") or {}
    # 素材来源统一走 config.monsters.src（解包数据/怪物帧），--root 只用于临时对照
    root = opt("--root") or mcfg.get("src") or DEFAULT_ROOT
    keep = (float(mcfg.get("keep_ratio", 0.25)), int(mcfg.get("min_area", 200)),
            int(mcfg.get("min_side", 10)))
    top_n = int(opt("--top", 10))
    image = opt("--image")
    only = opt("--only")
    only = {int(x) for x in str(only).split(",") if x.strip().isdigit()} if only else None
    which = [a.strip() for a in (opt("--frames", "stand") or "stand").split(",") if a.strip()]
    per_tpl = int(opt("--per-tpl", 1))
    scales = [float(x) for x in (opt("--scales", "1.0") or "1.0").split(",")]
    nms_thr = float(opt("--nms", 0) or 0)
    peak_thr = float(opt("--thr", 0.42) or 0.42)

    if image:
        frame = imread_any(image)
        if frame is None:
            print("读不了这张图:", image)
            return 1
    else:
        frame = grab_live(cfg)
        if frame is None:
            return 1
    print("画面 %dx%d" % (frame.shape[1], frame.shape[0]))

    t0 = time.perf_counter()
    # 优先用模板库（tools/build_mobs.py 的产物，03 §3.1 目录规范，茎已并回主体）；
    # 模板库不存在才退回直接切图集。
    tpl_root = mcfg.get("tpl") or ""
    use_tpl = bool(tpl_root) and os.path.isdir(tpl_root) and any(
        d.isdigit() for d in _listdir(tpl_root))
    if use_tpl:
        tpls = moblib.load_templates(tpl_root, only)
        print("素材 %s  [模板库]" % os.path.normpath(tpl_root))
    else:
        tpls = build_templates(root, which, only, per_tpl, keep)
        atlas = any(f.endswith("_帧清单.json") for f in _listdir(root))
        print("素材 %s  [%s]" % (os.path.normpath(root),
                                 "解包数据图集" if atlas else "旧单帧目录"))
    if use_tpl:
        print("模板 %d 张（模板库里的帧块） 载入 %.0fms" % (
            len(tpls), (time.perf_counter() - t0) * 1000))
    else:
        print("模板 %d 张 载入 %.0fms" % (len(tpls), (time.perf_counter() - t0) * 1000))
    if not tpls:
        print("没找到可用模板，检查 --root:", root)
        return 1

    search = exclude_mask(frame.shape[:2])
    # 三通道各转一次 float32 连续数组（matchTemplate 只吃 2D，多通道传进去会报
    # `_img.dims() <= 2`）。彩色是硬要求，见 match_one 的注释。
    chans = [np.ascontiguousarray(frame[:, :, c]).astype(np.float32) for c in range(3)]
    rows = []
    dets = []
    t0 = time.perf_counter()
    for tpl in tpls:
        for sc in scales:
            r = match_one(chans, tpl, sc, search)
            if r is None:
                continue
            score, box, res = r
            if nms_thr > 0:
                tw, th = box[2], box[3]
                for pk, px, py in find_peaks(res, peak_thr):
                    dets.append((pk, tpl["name"], (px, py, tw, th), tpl["mob_id"]))
            rows.append((score, tpl["mob_id"], tpl["name"], sc, box,
                         os.path.basename(tpl["path"]), tpl["w"], tpl["h"]))
    cost = (time.perf_counter() - t0) * 1000
    rows.sort(reverse=True, key=lambda r: r[0])

    print("匹配 %d 次  %.1fms  (%.2fms/次)" % (len(tpls) * len(scales), cost,
                                              cost / max(1, len(tpls) * len(scales))))

    if nms_thr > 0:
        kept = nms(dets, nms_thr)
        print("峰值 %d 个 -> NMS(IoU %.2f) 后 %d 个  峰值阈值 %.2f" % (
            len(dets), nms_thr, len(kept), peak_thr))
        print()
        print("%-4s %-8s %-14s %-22s" % ("rank", "score", "name", "box(x,y,w,h)"))
        for i, (score, name, box, mid) in enumerate(kept[:20], 1):
            print("%-4d %-8.4f %-14s %-22s" % (i, score, "%s(%d)" % (name, mid), box))
        vis = frame.copy()
        for i, (score, name, box, mid) in enumerate(kept[:20]):
            x, y, w, h = box
            col = (0, 255, 255) if i == 0 else (0, 220, 0)
            cv2.rectangle(vis, (x, y), (x + w, y + h), col, 2)
            cv2.putText(vis, "%.3f %d" % (score, mid), (x, max(12, y - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
        out = os.path.join(LOGS, "mob_probe_nms.png")
        cv2.imencode(".png", vis)[1].tofile(out)
        print("\n标注图 -> %s" % out)
        return 0

    print()
    print("%-4s %-8s %-14s %-5s %-22s %-12s %s" % (
        "rank", "score", "name", "scale", "box(x,y,w,h)", "frame", "sprite"))
    for i, (score, mid, name, sc, box, fn, sw, sh) in enumerate(rows[:top_n], 1):
        print("%-4d %-8.4f %-14s %-5.2f %-22s %-12s %dx%d" % (
            i, score, "%s(%d)" % (name, mid), sc, box, fn, sw, sh))

    if rows:
        print()
        print("说明：TM_CCORR_NORMED + alpha 掩膜，分数受背景影响，绝对值不能直接当阈值。")
        print("      判断依据是「第一名是否明显领先第二名」，以及框是否真的套在怪身上。")

    # 标注 top 3
    vis = frame.copy()
    colors = [(0, 255, 255), (0, 200, 0), (0, 128, 255)]
    for i, (score, mid, name, sc, box, fn, sw, sh) in enumerate(rows[:3]):
        x, y, w, h = box
        cv2.rectangle(vis, (x, y), (x + w, y + h), colors[i % 3], 2)
        cv2.putText(vis, "#%d %.3f id=%d" % (i + 1, score, mid), (x, max(12, y - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, colors[i % 3], 1, cv2.LINE_AA)
    out = os.path.join(LOGS, "mob_probe.png")
    cv2.imencode(".png", vis)[1].tofile(out)
    print("\n标注图 -> %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
