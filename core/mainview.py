# -*- coding: utf-8 -*-
"""L2 主视口人物识别与朝向判定（02 §3~§7）。

文档口径与本实现的差异，全部写在这里，都是实测/分辨率逼出来的：

1. **搜索分两级（文档说单帧 <3ms，1:1 做不到）**：1366×768 上单张 36×20 的
   `TM_CCOEFF_NORMED` 是 12.5ms，10 个部件就是 125ms。改成 0.5x 粗搜（每张 3.3ms）
   出候选、再在原图小 ROI 里精检（ROI 只有几十像素，0.1ms 级）。
2. **六分区是兜底，不是每帧都跑**：粗搜先只用 full/left/right/mid 四块，
   一块都没过门才追加 6 个分区（§3.3 的用途本来就是「整块被绳子/剑光盖住」时兜底），
   平时不为它付 20ms。
3. **颜色指纹在近灰底上要关掉色相门**：§3.2 的 `H±18` 假设名牌有明确底色。
   实测这个客户端的名牌是半透明深绿底（S 中位 146 但 H 很散），H 门会把
   「同款名牌 + 不同背景」误杀；`S_dom < 40` 时按灰底处理，只卡 S/V，不卡 H。
4. **朝向信念只认 YOLO**（2026-12-12 档 1，用户拍板「纯视觉」）。`current_facing`
   只由 `note_visual()` 改（YOLO 每批的 `主角色_左/_右/_中`，连 `visual_stable` 批
   同向 + 分数过线 + 非锁期 + 过发键守卫窗）；方向键（`note_dir`/`note_face`/
   `lock`/人手）一律只写 `cmd_facing`；攻击盒在档 2 里直接吃信念（= `current_facing`）。
   已删除的旧通道：视觉模板（左右贴图互为镜像、翻转匹配 0.68~0.80 天然击穿门限）；
   运动学 `vx`（被怪撞退时位移方向与朝向相反）；断检兜底（`visual_fallback_sec`）；
   §4.3 人手方向键旁路（`GetAsyncKeyState` 是全系统的，板子发的键会被读回来）。
   代价：断检 / 背身（`_中`）时信念冻结在旧值，无人纠正 —— 已接受。
5. **身体框宽度**按 §3.1 是 `w * 0.45`，本客户端 36px 名牌算出来只有 16px，
   明显窄于实际角色（约 40px）。该框只用于画图与攻击盒，不影响人物坐标。
6. **硬件按键旁路已下线**（2026-12-12）：`read_arrow_keys` / `foreground_ok`
   仍保留函数（02 §4.3 有定义），但 `MainViewDetector` 不再接线、每帧不再调
   `GetAsyncKeyState`。
"""
from __future__ import annotations

import ctypes
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .matcher import _nan_to_neg1, find_peaks
from . import playerstate, skills
from .camera_prior import ScreenCameraPrior, _normalize_regions

# --------------------------------------------------------------------------- 常量

MODE_PLATE = "plate"      # 02 §3.1 模式 1：名牌/勋章长条
MODE_FULL = "full"        # 02 §3.1 模式 2：帽子到名牌的全身竖框

# 02 §4.2 的视觉门限已随模板视觉通道一起删除（2026-12-11）。保留一行说明位置：
# 原来这里有 FACE_MIN_SCORE / FACE_MIN_MARGIN / FACE_TRAP_LOW 三个常量。
# 2026-12-12 起朝向有第三个来源：合并 YOLO 的 `主角色_左/_右/_中` 类，只在
# 「非攻击锁 + 距发键 > visual_guard_sec + 连续 N 批同向 + 分数过线」时纠偏。

# 合并模型的人物类名后缀 → 引擎口径（left/right/center）。旧 v7 是单类
# 「主角色」（无后缀），查不到 → None，表示「有位置但没有方向」，上层据此
# **不**喂 note_visual（宁可没方向，也不能把别人的方向当成自己的）。
_DIR_OF_NAME = {
    "主角色_左": "left",
    "主角色_右": "right",
    "主角色_中": "center",
}

# 2026-12-12 档 2（彻底版，用户拍板）：攻击盒**直接吃视觉信念**，不再有
# 「近期发过键就信指令」这条口径，所以原来那个 `_BOX_CMD_FAITH_SEC = 1.5`
# 常量已删（它当年与 combat 那个「朝向事实 TTL」对齐，一并作废）。



# --------------------------------------------------------------------------- 数据模型

@dataclass
class MainViewResult:
    """02 §2.1。字段名与文档一致，末尾是诊断字段（不进文档口径）。"""
    player_found: bool = False
    player_pos: Optional[Tuple[int, int]] = None
    player_bbox: Optional[Tuple[int, int, int, int]] = None
    feature_bbox: Optional[Tuple[int, int, int, int]] = None
    facing_direction: str = "right"
    facing_confidence: float = 1.0
    is_facing_locked: bool = False
    attack_box: Optional[Tuple[int, int, int, int]] = None
    rear_attack_box: Optional[Tuple[int, int, int, int]] = None
    front_skirmish_box: Optional[Tuple[int, int, int, int]] = None
    rear_skirmish_box: Optional[Tuple[int, int, int, int]] = None
    monsters: List[object] = field(default_factory=list)
    locked_target: Optional[object] = None
    proc_time_ms: float = 0.0
    timestamp: float = 0.0

    # ---- 诊断字段
    nametag_box: Optional[Tuple[int, int, int, int]] = None
    source: str = "nametag"      # 本帧定位来源：nametag / yolo（诊断 + 验收用）
    votes: int = 0
    template_score: float = 0.0
    color_ratio: float = 0.0
    cost: float = 0.0
    feet_y: Optional[int] = None
    reject: str = ""            # 未找到时的原因（02 §3.4 诊断）
    zone_used: bool = False     # 本帧是否追加过六分区兜底（诊断：区分漏票/锁错）
    cand_parts: str = ""        # 命中簇投票的部件名，如 "left+full"
    rescued: bool = False       # 本帧是由 ±24px 局部精检兜底救回的（票源 prev）

    def describe(self) -> str:
        if not self.player_found:
            tail = "；%s" % self.reject if self.reject else ""
            return "人物：未找到（朝向保持 %s%s%s）" % (
                self.facing_direction, "，锁中" if self.is_facing_locked else "", tail)
        return "人物 (%d,%d) 脚底y=%s 朝向 %s(%.2f) 名牌%s 票%d 分%.2f 色%.2f 代价%.2f %.1fms" % (
            self.player_pos[0] if self.player_pos else -1,
            self.player_pos[1] if self.player_pos else -1,
            self.feet_y, self.facing_direction, self.facing_confidence,
            self.nametag_box, self.votes, self.template_score,
            self.color_ratio, self.cost, self.proc_time_ms)


@dataclass
class AttackBoxes:
    """02 §6。"""
    attack: Tuple[int, int, int, int]
    rear_attack: Tuple[int, int, int, int]
    front_skirmish: Tuple[int, int, int, int]
    rear_skirmish: Tuple[int, int, int, int]


@dataclass
class _Part:
    name: str
    gray: np.ndarray          # float32，1:1
    mask: Optional[np.ndarray]
    ox: int                   # 相对名牌左上角的偏移
    oy: int
    w: int
    h: int
    std: float
    # 缩放缓存：scale -> (gray, mask)，每帧复用，别在热路径里 resize 掩膜
    scaled: Dict[float, Tuple[np.ndarray, Optional[np.ndarray]]] = field(
        default_factory=dict)


# --------------------------------------------------------------------------- 小工具

def _resolve(path: str, assets_root: str = "") -> str:
    """路径解析：绝对路径原样，相对路径依次试 项目根 / assets 根 / 当前目录。"""
    if not path:
        return ""
    if os.path.isabs(path):
        return path
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for base in (here, assets_root, os.getcwd()):
        if not base:
            continue
        p = os.path.join(base, path)
        if os.path.exists(p):
            return p
    return os.path.join(here, path)


def imread_any(path: str) -> Optional[np.ndarray]:
    """读图，支持中文路径与 alpha。"""
    if not path or not os.path.isfile(path):
        return None
    buf = np.fromfile(path, dtype=np.uint8)
    if buf.size == 0:
        return None
    return cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)


def foreground_ok(hwnd: Optional[int]) -> bool:
    """方向键采信的前台校验：`hwnd` 为空 → 不校验（True）；否则要求它是前台窗口，
    或前台是它的根窗口（客户区常是子窗口，直接比子窗口必然 False）。
    查不到前台（无桌面会话）也不拦 —— 宁可退化成旧行为，不要静默失效。"""
    if not hwnd:
        return True
    try:
        u = ctypes.windll.user32
        fg = int(u.GetForegroundWindow() or 0)
        root = int(u.GetAncestor(int(hwnd), 2) or 0)      # GA_ROOT=2
    except Exception:
        return True
    return (not fg) or fg in (int(hwnd), root)


def read_arrow_keys(hwnd: Optional[int] = None) -> Optional[str]:
    """02 §4.3：直接读键盘控制器状态。左右同时按下或无按键返回 None。

    `hwnd` 给了就做**前台校验**（抬头注释里承诺的 `key_focus_only`，原来没实现）：
    用户在别处（浏览器、聊天窗）按左右键时，`GetAsyncKeyState` 一样返回按下，
    于是朝向被带偏、还会立刻翻转。只认「游戏窗口或其根窗口在前台」时的按键。

    `hwnd` 为空（离线自测、未绑定窗口）→ 不做校验，行为与旧版一致，
    不能把无窗口的自测/探针拦死。
    """
    if not foreground_ok(hwnd):
        return None
    try:
        u = ctypes.windll.user32
        left = bool(u.GetAsyncKeyState(0x25) & 0x8000)
        right = bool(u.GetAsyncKeyState(0x27) & 0x8000)
    except Exception:
        return None
    if left and not right:
        return "left"
    if right and not left:
        return "right"
    return None


class _GrayLazy:
    """整帧 float32 灰度的**按需**提供者：谁要哪块就只把那一块转成灰度。

    为什么（2026-12-14 用户拍板）：`detect` 原来每帧无条件
    `cvtColor(整帧)+astype(float32)`（1366×768 实测 36~75ms/s 单核），可最常见
    的一帧走的是 `_find_nametag` 的局部快路径 —— 只碰名牌周围十几到几十像素见方，
    外加 `frame[...]` 的 BGR 小片算颜色占比，**根本不用整帧灰度**。

    接口伪装成 ndarray 的只读子集：`shape`、二维切片（`_fine_score` / `_local_hit`
    只做这一件事）。切片就地把 BGR 小块转 float32 灰度，逐位等价于整帧转完再切
    （cvtColor 是逐像素变换），`tools/probe_self.py --selftest` 有等价断言。

    真要全帧时调 `full()`：只转一次，之后缓存复用。
    """

    def __init__(self, frame: np.ndarray):
        self.frame = frame
        self.shape = frame.shape[:2]
        self._full: Optional[np.ndarray] = None

    def full(self) -> np.ndarray:
        if self._full is None:
            self._full = cv2.cvtColor(self.frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
        return self._full

    def __getitem__(self, key):
        if not isinstance(key, tuple) or len(key) != 2:
            return self.full()[key]
        ys, xs = key
        if not isinstance(ys, slice) or not isinstance(xs, slice):
            return self.full()[key]
        y0, y1, sy = ys.indices(self.shape[0])
        x0, x1, sx = xs.indices(self.shape[1])
        if sy != 1 or sx != 1:               # 带步长的切片没人用，交给整帧
            return self.full()[key]
        blk = np.ascontiguousarray(self.frame[y0:y1, x0:x1])
        return cv2.cvtColor(blk, cv2.COLOR_BGR2GRAY).astype(np.float32)


def _match_template(img: np.ndarray, tpl: np.ndarray,
                    mask: Optional[np.ndarray] = None) -> np.ndarray:
    """统一入口：有掩膜走 CCORR（CCOEFF 不支持 mask），无掩膜走 CCOEFF。

    **dtype 必须一致**：`FacingEngine._load_templates` 为了 alpha 加权把模板统一成
    float32，而调用方传的 gray 是 uint8。OpenCV 会直接抛
    `(depth == CV_8U || depth == CV_32F) && type == _templ.type()`，
    这个异常被 detect 的 try 吞掉，表现出来就是「朝向 confidence 恒 0.00」，
    日志里还显示「朝向模板 左1右1」，看着一切正常。
    """
    t = np.ascontiguousarray(tpl)
    if t.dtype != img.dtype:
        img = np.ascontiguousarray(img.astype(np.float32))
        t = t.astype(np.float32)
    if mask is None:
        r = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
    else:
        # CCORR 不归一化均值，得手动去均值；mask 固定 uint8（OpenCV 只认 8U/32F）
        m = np.ascontiguousarray(mask if mask.dtype == np.uint8
                                 else mask.astype(np.uint8))
        img = img.astype(np.float32)
        t = np.ascontiguousarray((t.astype(np.float32)
                                  - float(t[m > 0].mean())) * (m > 0))
        r = cv2.matchTemplate(img, t, cv2.TM_CCORR_NORMED, mask=m)
    return _nan_to_neg1(np.asarray(r, dtype=np.float32))


def _iou(a: Sequence[int], b: Sequence[int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    iw, ih = x2 - x1, y2 - y1
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    return inter / float(aw * ah + bw * bh - inter)


# --------------------------------------------------------------------------- 名字牌模型

class NametagModel:
    """02 §3.1~§3.3：一张模板切片 → 模式 / 几何 / 颜色指纹 / 多部件。"""

    def __init__(self, path: str, mcfg: dict) -> None:
        img = imread_any(path)
        if img is None:
            raise FileNotFoundError("名字牌模板读不到：%s" % path)
        self.path = path
        if img.ndim == 2:
            bgr = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            alpha = None
        elif img.shape[2] == 4:
            bgr = img[:, :, :3].copy()
            alpha = img[:, :, 3]
            if int(alpha.min()) == 255:
                alpha = None
        else:
            bgr = img.copy()
            alpha = None

        h, w = bgr.shape[:2]
        self.w, self.h = w, h
        # §3.1 的模式判据
        self.mode = MODE_PLATE if (w / float(max(1, h)) >= 1.8 or h <= 50) else MODE_FULL
        if self.mode == MODE_PLATE:
            self.feet_offset_y = 0            # 脚底 = 名牌顶边
            self.char_h = 55
            # §3.1 写的是 w*0.45，但那假设「名牌比身体宽」。短名字（本例 36px）算出来
            # 只有 16px，框会切在脸中间，朝向 ROI 也跟着窄。加下限 char_h*0.7（≈38px）
            # 兜住；人物坐标只用 player_pos，不受这个框影响。
            self.char_w = max(int(round(w * float(mcfg.get("char_w_ratio", 0.45)))),
                              int(round(self.char_h * 0.7)))
            self.feet_inset = 0
        else:
            self.feet_offset_y = 45           # 脚底 = 名牌底边向上 45px
            self.char_h = max(8, h - 45)
            self.char_w = w
            self.feet_inset = 45

        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        self.gray = gray
        self.mask = (alpha > 128).astype(np.uint8) * 255 if alpha is not None else None
        self._build_color_fp(bgr, mcfg.get("color_fp") or {})
        self._build_parts(gray, mcfg)

    # ---------------- §3.2 动态自适应颜色指纹
    def _build_color_fp(self, bgr: np.ndarray, c: dict) -> None:
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        self.val_shadow = int(c.get("val_min", 35))
        # 去纯黑描边 + 去白色文字笔画，剩下的就是底色
        valid = (V >= self.val_shadow) & ~((S < 30) & (V > 200))
        if int(valid.sum()) < 16:
            valid = np.ones_like(V, dtype=bool)
        h_dom = float(np.median(H[valid]))
        s_dom = float(np.median(S[valid]))
        v_dom = float(np.median(V[valid]))
        self.hue_tol = int(c.get("hue_tol", 18))
        self.sat_min = int(max(25, s_dom - int(c.get("sat_drop", 75))))
        self.val_min = int(max(35, v_dom - int(c.get("val_drop", 75))))
        self.hue_dom = h_dom
        # 近灰底：色相没意义（S_dom 太小，H 是噪声），只卡 S/V
        self.gray_like = s_dom < 40.0
        self.fp = (h_dom, s_dom, v_dom)

    def color_ratio(self, bgr_patch: np.ndarray) -> float:
        """名牌底色占比：命中区间像素 / 有效像素。"""
        if bgr_patch.size == 0:
            return 0.0
        hsv = cv2.cvtColor(bgr_patch, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        valid = (V >= self.val_shadow) & ~((S < 30) & (V > 200))
        tot = int(valid.sum())
        if tot < 8:
            return 0.0
        ok = valid & (S >= self.sat_min) & (V >= self.val_min)
        if not self.gray_like:
            d = np.abs(H.astype(np.int16) - int(self.hue_dom))
            d = np.minimum(d, 180 - d)
            ok &= d <= self.hue_tol
        return float(ok.sum()) / float(tot)

    # ---------------- §3.3 六分区重叠部件
    def _build_parts(self, gray: np.ndarray, mcfg: dict) -> None:
        w, h = self.w, self.h
        min_side = int(mcfg.get("part_min_side", 6))
        min_std = float(mcfg.get("part_min_std", 8.0))
        half = max(1, h // 2)

        def box(name: str, x: int, y: int, pw: int, ph: int) -> None:
            x = max(0, min(x, w - 1))
            y = max(0, min(y, h - 1))
            pw = max(1, min(pw, w - x))
            ph = max(1, min(ph, h - y))
            sub = gray[y:y + ph, x:x + pw]
            if sub.size == 0:
                return
            std = float(sub.std())
            sm = None
            if self.mask is not None:
                sm = self.mask[y:y + ph, x:x + pw]
                if int(sm.max()) == 0:
                    return
            # 部件太小或太平（方差不足）时 CCOEFF 无意义，直接不做
            if pw < min_side or ph < min_side or std < min_std:
                return
            self.parts.append(_Part(name=name, gray=np.ascontiguousarray(sub),
                                    mask=sm, ox=x, oy=y, w=pw, h=ph, std=std))

        self.parts: List[_Part] = []
        box("full", 0, 0, w, h)
        box("left", 0, 0, int(round(w * 0.40)), h)
        box("right", int(w * 0.55), 0, w - int(w * 0.55), h)
        box("mid", int(round(w * 0.30)), 0, int(round(w * 0.40)), h)
        self.full_part: Optional[_Part] = next(
            (p for p in self.parts if p.name == "full"), None)
        # 六个重叠小分区（上/下半 × 左/中/右），§3.3 的兜底部件
        n_main = len(self.parts)
        for name, y, ph in (("top", 0, half), ("bottom", half, h - half)):
            box("%s_left" % name, 0, y, int(round(w * 0.40)), ph)
            box("%s_mid" % name, int(round(w * 0.30)), y, int(round(w * 0.40)), ph)
            box("%s_right" % name, int(w * 0.55), y, w - int(w * 0.55), ph)
        self.zone_parts: List[_Part] = self.parts[n_main:]

    def part_at_scale(self, p: _Part, scale: float) -> Tuple[np.ndarray, Optional[np.ndarray]]:
        """按缩放取部件（缓存 gray 与 mask，热路径里不重复 resize）。"""
        if scale in p.scaled:
            return p.scaled[scale]
        if abs(scale - 1.0) < 1e-6:
            out = (p.gray, p.mask)
        else:
            nw = max(3, int(round(p.w * scale)))
            nh = max(3, int(round(p.h * scale)))
            g = np.ascontiguousarray(cv2.resize(p.gray, (nw, nh),
                                               interpolation=cv2.INTER_AREA))
            m = None
            if p.mask is not None:
                m = cv2.resize(p.mask, (nw, nh), interpolation=cv2.INTER_NEAREST)
                m = np.ascontiguousarray(m)
            out = (g, m)
        p.scaled[scale] = out
        return out

    def geometry(self, x: int, y: int) -> Tuple[Tuple[int, int], Tuple[int, int, int, int], int]:
        """名牌左上角 (x,y) → (人物中心, 身体框, 脚底 y)。"""
        cx = x + self.w // 2
        if self.mode == MODE_PLATE:
            feet = y + self.feet_offset_y
            # §3.1 说「身体中心在名牌中心上方 27px」，那个 27 其实就是 char_h/2。
            # 直接用 feet - char_h/2 才和下面的 bbox 自洽：名牌中心比脚底低 10px，
            # 按名牌中心推会整体偏低 17px（实测过）。
            cy = feet - self.char_h // 2
            bbox = (int(cx - self.char_w / 2), int(feet - self.char_h),
                    int(self.char_w), int(self.char_h))
        else:
            feet = y + self.h - 45
            cy = feet - self.char_h // 2
            bbox = (x, y, self.w, self.char_h)
        return (int(cx), int(cy)), bbox, int(feet)

    def info(self) -> str:
        return ("名字牌 %dx%d 模式=%s 脚底偏移=%d 身体框 %dx%d 底色HSV(%.0f,%.0f,%.0f)%s "
                "部件 %d + 分区 %d" % (
                    self.w, self.h, self.mode, self.feet_offset_y,
                    self.char_w, self.char_h, self.fp[0], self.fp[1], self.fp[2],
                    " 灰底" if self.gray_like else "",
                    len(self.parts) - len(self.zone_parts), len(self.zone_parts)))


# --------------------------------------------------------------------------- 朝向引擎

class FacingEngine:
    """02 §4：朝向状态 + §5 攻击动作锁。

    2026-12-12 档 2（彻底版，用户拍板）——**全听 YOLO，攻击盒与信念完全对齐**：

      · `current_facing`（信念）：**只由 `note_visual()` 改**，也就是只认 YOLO
        每批给的 `主角色_左/_右/_中`（连续 `visual_stable` 批同向、分数 ≥
        `visual_min_score`、非锁期、过发键守卫窗）。方向键一个字都不碰它。
      · `box_facing()`：直接返回信念。删掉了档 1 的「锁期/发键后 1.5s 信
        `cmd_facing`」口径 —— 键发得再早也不许抢先翻框。
      · `cmd_facing`：仍是「最后真发出去的方向键」，但**已无消费者**，只留作
        观测 / 回滚锚点（要退回档 1，把 `box_facing()` 恢复成读它即可）。

    为什么盒子跟信念不会打空：`WorldState.in_box_now()` 是**前盒 ∪ 回身盒**的
    并集，`behind_x=0` 时回身盒正是另一侧的前盒 —— 朝向判反只把怪从「前盒」挪到
    「回身盒」，不会判成出框（不会触发 `hold_miss_frames` 松键）；出手方向来自
    `_dir_of()`（怪锚 vs 人物 x 的几何量），转身判据是 `_faced` 因果链，都不读朝向。
    代价只是判反时怪被标 `needs_turn` → 每刀多付一次 `face()`（30ms tap + 70ms 等）。

    `ws.facing` 现在不参与打怪：转身走 `_faced` 因果链（那条 TTL 2026-12-14 已删），
    脱困走 `_flee_dir()`，两个都不读它。它只影响 HUD / `[打击] 出框` 日志 /
    `pick_target` 的 `same_side` 第二关键字。
    """

    def __init__(self, fcfg: Optional[dict] = None, tpl_dir: str = "") -> None:
        c = fcfg or {}
        self.lock_sec = float(c.get("lock_sec", 0.45))
        self.warn_msgs: List[str] = []      # 待外部打印（检测器每帧 pop 走；当前已无来源）

        self.current_facing = "right"
        # `cmd_facing` 是「我们最后真发出去的方向键」，只由 lock / note_dir / note_face 写。
        # 2026-12-12 档 2 起它**没有消费者**了（攻击盒改成直接吃信念），只留作
        # 观测与回滚锚点：要退回「盒子不信视觉」的档 1，把 box_facing() 恢复成读它即可。
        self.cmd_facing = "right"
        self.confidence = 0.0
        self.lock_until = 0.0
        self._cmd_ts = 0.0                  # 最近一次「发键回执」的时刻

        # ---- 视觉朝向（2026-12-12 档 1：唯一能写信念的来源）---------------
        self.visual_enable = bool(c.get("visual_enable", True))
        # 2026-12-12 档 1/2（用户拍板「纯视觉」→「彻底版」）：`current_facing`
        # 100% 只由 `note_visual()` 改。`lock()` / `note_dir()` / `note_face()` /
        # 人手方向键四条**一律只写 `cmd_facing`**，一个字节都不再碰信念。
        # 断检兜底（`visual_fallback_sec`）随之下线：断检时信念就冻结在最后一个
        # 过线方向，等下一批过线方向来翻，不再回落到方向键。
        # `visual_primary` 仍是总闸，但语义变了：True = 视觉不受攻击锁约束
        # （hold 每拍续锁会把视觉永久关在门外）；False = 视觉也听 `lock_until`。
        self.visual_primary = bool(c.get("visual_primary", True))
        self.visual_stable = max(1, int(c.get("visual_stable", 2)))
        self.visual_min_score = float(c.get("visual_min_score", 0.60))
        self.visual_guard_sec = float(c.get("visual_guard_sec", 0.15))
        self._vs_dir: Optional[str] = None   # 连击中的方向
        self._vs_n = 0                       # 连了几批
        self.vis_n = 0
        # 视觉**确认过**的方向（凑够 `visual_stable` 批同向才写），None = 一次都还没有。
        # 供 05 层 combat 判「转身键是不是被硬直吞了」——它必须能区分
        # 「视觉说人在左边」和「视觉哑火、current_facing 还是启动默认的 right」，
        # 否则朝左打怪会被误纠成每刀断两次按。
        self.vis_sure: Optional[str] = None
        # 2026-12-16：`vis_sure` 的刷新时刻与有效期 —— 超过 ttl 没再收到非「中」
        # 确认就归零，避免旧方向把吞键纠偏门堵死（`0` = 永不过期）。
        self.vis_sure_ttl = max(0.0, float(c.get("visual_sure_ttl", 1.0)))
        self._vis_sure_ts = 0.0
        self.vis_agree = 0                   # 批到手时与当时朝向相同（诊断口径）
        self.vis_flip = 0                    # 视觉真的改判了几次
        self.vis_split = 0                   # 盒子方向与信念方向不一致的帧数（诊断）
        self.vis_cnt = {"left": 0, "right": 0, "center": 0}
        self.vis_ms_sum = 0.0
        self.vis_ms_n = 0

        # `tpl_dir` 只为不破坏构造函数签名而保留：模板视觉已删除（2026-12-11）。
        _ = tpl_dir

    # ---------------- §5.2 攻击动作锁
    def lock(self, facing: Optional[str] = None, duration_sec: Optional[float] = None,
             now: Optional[float] = None) -> None:
        """把**指令朝向**钉在 `facing` 上，并把攻击动作锁续到 `t+dur`。

        2026-12-12 档 1（用户拍板「纯视觉」）起这里**只写 `cmd_facing`**：
        `current_facing`（信念）100% 由 `note_visual()` 决定，攻击锁不再改它。
        原来那句「视觉断检时才跟写」的兜底已随 `visual_fallback_sec` 一起删除 ——
        断检时信念冻结，等下一批过线方向来翻，不回落方向键。

        2026-12-12 档 2 修正：**这里不再刷 `_cmd_ts`**。`_hold_tick` 每拍都调
        `lock()` 续锁，原来每次都把 `_cmd_ts` 刷成当前时间 → `note_visual()` 的
        `visual_guard_sec=0.15` 守卫窗在长按期间**永远过不去** → 打怪全程视觉被
        挡在门外（实测：每 25ms 续锁一次 + YOLO 连续 30 批报同向，改判 0 次）。
        守卫窗的语义是「刚真发出去方向键」，只有 `note_dir()` / `note_face()`
        才配开它；续锁只是状态标记，不该有副作用。
        """
        t = time.perf_counter() if now is None else float(now)
        dur = self.lock_sec if duration_sec is None else max(0.0, float(duration_sec))
        if facing in ("left", "right"):
            self.cmd_facing = facing
        self.lock_until = max(self.lock_until, t + dur)

    def is_locked(self, now: Optional[float] = None) -> bool:
        t = time.perf_counter() if now is None else float(now)
        return t < self.lock_until

    # ---------------- §4.2 朝向读取
    def arbitrate(self, key_dir: Optional[str] = None, now: Optional[float] = None
                  ) -> Tuple[str, float, bool]:
        """返回 (facing, confidence, locked) —— 信念的只读出口。

        2026-12-12 档 1/2：**这里没有仲裁了**。信念只由视觉写（`note_visual`），
        发键回执只写 `cmd_facing`（档 2 起连消费者都没有了，是纯观测字段）。
        所以读取路径只剩「锁标志 + 信念 + 置信度」三件事，不存在谁覆盖谁。

        `key_dir` 参数只为不破坏调用签名而保留：§4.3 人手按键旁路已按用户
        拍板删除 —— `read_arrow_keys` 是 `GetAsyncKeyState`（**全系统**，不是
        窗口级），板子发的方向键一旦进系统键盘队列就会被读回来，那是条
        自证回路，不是朝向来源。
        """
        t = time.perf_counter() if now is None else float(now)
        _ = key_dir
        return self.current_facing, self.confidence, t < self.lock_until

    # ---------------- 发键回执：只写 cmd_facing（档 2 起已无消费者）
    def note_dir(self, intent: int) -> None:
        """走位方向意图：+1 右 / -1 左 / 0 松键。

        松键（0）**不改朝向** —— 人物停下时朝向保持，这是游戏里的真实行为。
        2026-12-12 档 1/2：只写 `cmd_facing` + 开守卫窗（走位发键是 100% 真值，
        但它是「我们发了什么键」，不是「人在朝哪边」）。`current_facing` 不动。
        2026-12-12 档 3（用户拍板）：**同方向去重**。
        链路是 `walk_to_x` 的点按占空比 → `_set_dir(key, intent)`；`_set_dir` 在
        方向没变时**不重发串口**，但仍然会 `_notify_dir(intent)`（因为点按占空比里
        「键抬起但人还在走」也要喂运动学模型）→ 于是这里每 10ms 被调一次，
        `_cmd_ts` 每 10ms 刷新一次 → `visual_guard_sec=0.15` 的守卫窗在**整个走路
        过程**里永远过不去，视觉批次再好也改不了信念，攻击框自然不翻。
        实测（1.2s、每 10ms 同向重下、每 70ms 一批 left）：改前 **改判 0 次**。
        所以只在**真正换向**时才刷新窗口、重置视觉连击；松键（0）不碰。
        """
        d = "right" if intent > 0 else ("left" if intent < 0 else None)
        if d is None or d == self.cmd_facing:
            return
        t = time.perf_counter()
        self.cmd_facing = d
        self._cmd_ts, self._vs_dir, self._vs_n = t, None, 0
        # 2026-12-16：真换了方向键 → 之前的视觉确认作废，必须等新批次 YOLO 重认。
        self.vis_sure = None
        self._vis_sure_ts = 0.0

    def note_face(self, key: str, hold_sec: float = 0.03) -> None:
        """转身 tap 已经真发出去 → `cmd_facing` 立刻等于该方向，并锁住 tap 生效窗口。

        锁时长取 tap 时长 + 50ms：tap 没走完时不让别的东西插手，走完即过期，
        交给下一次发键回执。
        2026-12-12 档 1：只写 `cmd_facing`，**信念不动** —— 转身后真正的朝向由
        客户端播完动作后的 YOLO 批次来报。
        2026-12-12 档 2：`lock()` 不再刷 `_cmd_ts`，所以**必须在这里自己刷** ——
        转身 tap 是真发键，它后面那 1~3 批滞后旧帧正是守卫窗要拦的东西。
        """
        if key in ("left", "right"):
            self._cmd_ts = time.perf_counter()
            self._vs_dir, self._vs_n = None, 0
            # 2026-12-16：发了转身键，旧视觉确认立刻作废（防旧方向当铁证堵纠偏）。
            self.vis_sure = None
            self._vis_sure_ts = 0.0
            self.lock(key, float(hold_sec) + 0.05)

    # ---------------- 攻击盒朝向（2026-12-12 档 2：与信念完全对齐）
    def box_facing(self, now: Optional[float] = None) -> str:
        """攻击盒朝向 = 视觉信念，**恒等**于 `current_facing`。

        2026-12-12 档 2（彻底版，用户拍板）：删掉「锁期/发键后信 `cmd_facing`」
        那条口径，盒子 100% 跟画面里人物的实际朝向，键发得再早也不许抢先翻框。

        为什么现在敢这么改（半平面炸盒的风险已经不在盒子上了）：
          · `WorldState.in_box_now()` 是**前盒 ∪ 回身盒**的并集（`behind_x=0` 时
            回身盒正是另一侧的前盒）。朝向判反只让怪从「前盒」挪到「回身盒」，
            不会判成出框 → 不触发 `hold_miss_frames` 松键。
          · 出手方向来自 `_dir_of()`（怪锚 vs 人物 x，纯几何），不读朝向；
            转身判据是 `_faced` 因果链，也不读朝向。
        代价：朝向判反时怪被标成 `needs_turn` → 每刀多付一次 `face()` 转身
        （`turn_tap` 30ms + `turn_wait` 70ms），不是打空。

        `now` 只为签名兼容保留。
        """
        _ = now
        return self.current_facing

    # ---------------- 视觉朝向（2026-12-12 起参与仲裁，优先级最低）
    def note_visual(self, d: Optional[str], score: float = 0.0,
                    now: Optional[float] = None) -> None:
        """合并 YOLO 判出的主角色朝向（`left/right/center`），每批一次。

        **这是 `current_facing` 唯一的写入者**（2026-12-12 档 1 起）。

        仲裁规则（优先级从高到低）：
          0. 视觉总闸（`visual_primary`）：**跳过下面的 1（攻击锁）** —— hold 长按
             每拍 `lock()` 续锁，锁一旦拦视觉就变成「视觉永久插不上手」，那是
             「朝向只认发键」的根因。档 2 起盒子完全跟信念，放开更没有副作用。
             但**守卫窗 2 保留**：它是发键后的一次性 150ms，跳过只会让滞后 1~3 批的
             旧帧把刚发出去的朝向打回来，纯属自找来回翻。
          1. `t < lock_until`（攻击锁）→ 不动，连击清零；
          2. 距上次发键 < `visual_guard_sec` → 不动（检测批次慢 1~3 帧，这窗口里
             报的必然是转身前的旧朝向）；
          3. `center`（背面视角）→ 冻结不改，只压低置信度；
          4. 分数 < `visual_min_score` → 不动；
          5. `left/right` 连续 `visual_stable` 批同向 → 改判 `current_facing`。

        2026-12-12 档 1 删掉的两条：断检兜底（超 `visual_fallback_sec` 无过线方向
        → 发键回执接管）与 §4.3 人手方向键旁路。加上 `lock`/`note_dir` 也不再写
        信念，所以 `current_facing` 现在真的只认 YOLO。代价是断检/背身时会冻结在
        旧值，没人纠正 —— 这是用户拍板接受的。
        """
        if d not in ("left", "right", "center"):
            return
        t = time.perf_counter() if now is None else float(now)
        # 2026-12-16：超时没刷新 → 旧确认归零；连击计数也一起清（防隔很久的
        # 同一方向只用一批就凑满 stable）。
        if (self.vis_sure is not None and self.vis_sure_ttl > 0.0
                and (t - self._vis_sure_ts) > self.vis_sure_ttl):
            self.vis_sure = None
            self._vis_sure_ts = 0.0
            self._vs_dir, self._vs_n = None, 0
        self.vis_n += 1
        self.vis_cnt[d] = self.vis_cnt.get(d, 0) + 1
        if d != "center" and d == self.current_facing:
            self.vis_agree += 1

        if not self.visual_enable:
            return                                   # 退回 2026-12-11 口径：只统计
        if t < self.lock_until and not self.visual_primary:
            self._vs_dir, self._vs_n = None, 0
            return
        if t - self._cmd_ts < self.visual_guard_sec:
            self._vs_dir, self._vs_n = None, 0
            return
        if d == "center":
            self._vs_dir, self._vs_n = None, 0
            if score >= self.visual_min_score:       # 背面视角：冻结但不给高置信
                self.confidence = min(self.confidence, 0.5)
            return
        if score < self.visual_min_score:
            self._vs_dir, self._vs_n = None, 0
            return
        if d == self._vs_dir:
            self._vs_n += 1
        else:
            self._vs_dir, self._vs_n = d, 1
        if self._vs_n < self.visual_stable:
            return
        self.vis_sure = d                            # 视觉确认了这个方向（给 05 层纠偏用）
        self._vis_sure_ts = t
        if d != self.current_facing:
            self.vis_flip += 1
            self.current_facing = d
        self.confidence = max(self.confidence * 0.5, min(1.0, score))

    def vis_sure_at(self, now: Optional[float] = None) -> Optional[str]:
        """取视觉确认方向；距上次确认超过 `visual_sure_ttl` 视为过期归 None。"""
        t = time.perf_counter() if now is None else float(now)
        if (self.vis_sure is not None and self.vis_sure_ttl > 0.0
                and (t - self._vis_sure_ts) > self.vis_sure_ttl):
            self.vis_sure = None
            self._vis_sure_ts = 0.0
            self._vs_dir, self._vs_n = None, 0
        return self.vis_sure

    def visual_stats(self, reset: bool = True) -> dict:
        """取走视觉朝向统计（默认清零，供 60s 汇总一行）。"""
        n, ag = self.vis_n, self.vis_agree
        ctr = self.vis_cnt.get("center", 0)
        out = {"n": n, "agree": ag, "cnt": dict(self.vis_cnt),
               "cmp": max(0, n - ctr),        # 可对照的批数（去掉 center）
               "center": ctr, "flip": self.vis_flip,
               "split": self.vis_split,       # 信念与攻击盒方向分歧的帧数
               "primary": self.visual_primary,
               "enable": self.visual_enable,
               "ms": (self.vis_ms_sum / self.vis_ms_n) if self.vis_ms_n else 0.0}
        if reset:
            self.vis_n = 0
            self.vis_agree = 0
            self.vis_flip = 0
            self.vis_split = 0
            self.vis_cnt = {"left": 0, "right": 0, "center": 0}
            self.vis_ms_sum = 0.0
            self.vis_ms_n = 0
        return out

    def pop_warnings(self) -> List[str]:
        """取走待打印的告警（通吃模板等）。FacingEngine 本身没有日志通道，
        由视觉线程每帧取一次，避免同一条告警刷屏。"""
        out, self.warn_msgs = self.warn_msgs, []
        return out

    # ---------------- 视觉模态已删除（2026-12-11）
    # `visual_scores()` / `_load_templates()` / `observe_position()` 三条通道
    # 全部移除。理由见 arbitrate() 的 docstring：两份模板互为镜像、阈值天然击穿；
    # vx 被撞退反向。朝向改由发键回执（note_dir / note_face）唯一决定。


# --------------------------------------------------------------------------- 主检测器

class MainViewDetector:
    """02 主视口检测器：名字牌 → 坐标 → 朝向 → 攻击盒。"""

    def __init__(self, cfg: dict, key_reader=None, hwnd: int = 0) -> None:
        mc = dict(cfg.get("mainview") or {})
        self.cfg = mc
        self.full_cfg = cfg            # 攻击盒要读 cfg["skills"]（跨节）
        self.assets_root = cfg.get("assets", "") or ""
        tpl_path = _resolve(mc.get("nametag_template",
                                   "assets/templates/player_nametag.png"),
                            self.assets_root)
        self.nametag = NametagModel(tpl_path, mc)

        fcfg = dict(mc.get("facing") or {})
        fcfg.setdefault("lock_sec", mc.get("attack_lock_sec", 0.45))
        self.facing = FacingEngine(fcfg)
        # 模板页覆盖写盘后要能重载：把构造参数留一份，别只留实例
        self._mc = mc
        self._tpl_path = tpl_path
        self._fcfg = fcfg
        self._reload_pending = False
        self.last_reload = ""

        # ---- 定位后端（2026-12-11）
        # nametag 只走名字牌；hybrid 名字牌为主 + YOLO 兜底（默认）；yolo 纯 YOLO。
        # 为什么默认不是 yolo：YOLO 批次在 CPU 上约 5Hz，而主循环 15fps，
        # 位置基准的频率一降，走位就在 16px 格子上抖；名字牌每帧都给，且 x 更准
        # （实测框中心 x 与身体中心差 p95 = 15.9px，名字牌口径差 <3px）。
        # YOLO 在 hybrid 里负责三件它更擅长的事：确认「这是主角色」、名字牌丢时兜底、
        # 以及 feet 用实测框底而不是 char_h/2 反推。
        self.backend = str(mc.get("backend", "hybrid") or "hybrid").lower()
        self.yolo_max_age = float(mc.get("yolo_max_age", 0.6))
        self.yolo_jump_max = float(mc.get("yolo_jump_max", 180.0))
        self._yp: Optional[dict] = None

        self.part_gate = float(mc.get("part_gate", 0.55))
        self.min_votes = int(mc.get("min_votes", 2))
        self.single_gate = float(mc.get("single_gate", 0.80))
        self.vote_radius = float(mc.get("vote_radius", 6))
        self.color_min = float(mc.get("color_min", 0.30))
        self.coarse_scale = float(mc.get("coarse_scale", 0.45))
        self.fine_pad = int(mc.get("fine_pad", 8))
        # 局部优先快路径的搜索半径（0 = 关，回到每帧全帧粗搜）。见 config.py 注释。
        self.local_first_pad = int(mc.get("local_first_pad", 80))
        cost = dict(mc.get("cost") or {})
        self.w_score = float(cost.get("w_score", 0.50))
        self.w_color = float(cost.get("w_color", 0.35))
        self.w_center = float(cost.get("w_center", 0.15))
        self.cost_max = float(cost.get("max", 0.72))
        # §4.3 方向键采信已删（2026-12-12 档 1，用户拍板）：`key_reader` 参数只为
        # 不破坏探针/调用签名而保留，**构造后从不调用**。原因不只是「方向键不该
        # 改朝向」，还因为 `read_arrow_keys` 是 `GetAsyncKeyState`（全系统，不看
        # 窗口）—— 板子发的键一旦进系统键盘队列就会被读回来，是条自证回路。
        self.hwnd = int(hwnd or 0)
        self.key_focus_only = bool(mc.get("key_focus_only", True))
        _ = key_reader                          # 保留签名兼容，不再接线
        # 上一帧成功位置（名牌左上角）。只在粗搜失败出口用：紫光脉动那几帧真身
        # 在 0.45x 粗搜里掉到 0.27，候选池里根本没有真身（2026-12-10 实测）。
        self._last_ok: Optional[Tuple[int, int]] = None

        # ---- 移植自 player_localization_standalone：UI 排除区 + 镜头先验兜底
        self.exclusion_regions = _normalize_regions(mc.get("exclusion_regions", ()))
        self.prior_fallback = bool(mc.get("prior_fallback", True))
        self.camera_prior = ScreenCameraPrior(max_anchor_age=float(mc.get("prior_max_age", 3.0)))
        self._world_hint: Optional[dict] = None
        self._prior_pkt: Optional[dict] = None

        ab = dict(mc.get("attack_box") or {})
        self.reach_x = int(ab.get("reach_x", 240))
        self.reach_y_up = int(ab.get("reach_y_up", 140))
        self.reach_y_down = int(ab.get("reach_y_down", 140))
        self.behind_x = int(ab.get("behind_x", 40))
        self.skirmish = int(ab.get("skirmish", 60))
        # 技能驱动的几何（02 §6.1 真实来源，文档外补丁）：首次调用时算一次
        self.skill_geo: dict = {}
        self._geo_key = None

        self.last: Optional[MainViewResult] = None
        # 没找到人时的诊断（02 §3.4 代价超限 / 无候选），供日志与界面显示
        self.last_reject: Optional[dict] = None
        self.attack_geometry()          # 先把技能几何算出来，info()/probe 打印才是新值

    # ---------------- 模板热重载（模板页覆盖写盘后生效）
    def request_reload(self) -> None:
        """线程安全地打个标记：真正重载放在下一次 detect() 里做。

        detector 活在视觉线程，UI 在主线程 —— 不能直接在这里重建模型
        （FacingEngine 的模板数组正在被 detect 读）。
        """
        self._reload_pending = True

    def _do_reload(self) -> str:
        try:
            self.nametag = NametagModel(self._tpl_path, self._mc)
        except Exception as e:
            self.last_reload = "名字牌重载失败：%s" % e
            return self.last_reload
        self.facing = FacingEngine(self._fcfg)
        self._last_ok = None       # 换了模板，旧坐标不再可信
        self.last_reload = ("模板已重载：名字牌 %dx%d（朝向走发键回执，无模板）"
                            % (self.nametag.w, self.nametag.h))
        return self.last_reload

    # ---------------- §6 攻击盒
    def attack_geometry(self, refresh: bool = False) -> dict:
        """攻击盒几何：**以所选技能为准**（文档外补丁，见 core/skills.py 抬头）。

        02 §6.1 的 240/140/40 是折中值，对具体技能不准，所以这里改成按技能算。
        只有 skills 段整个缺失时才回落到 config.mainview.attack_box 的老值。
        切换技能后无需重启：next 帧 key 变了就重算。
        """
        try:
            scfg = dict(self.full_cfg.get("skills") or {})
            char_h = float(getattr(self.nametag, "char_h", 55) or 55)
            # 表被重建（mtime 变）也要重算，否则改了 skills.json 得重启进程
            key = (scfg.get("active"), skills.stamp(),
                   scfg.get("default_rx"), scfg.get("default_up"),
                   scfg.get("default_down"), int(char_h))
            if refresh or key != self._geo_key or not self.skill_geo:
                g = skills.geometry(self.full_cfg, char_h)
                # 同步回属性，probe_self / 老画图代码还在读它们
                self.reach_x = int(g["reach_x"])
                self.reach_y_up = int(g["reach_y_up"])
                self.reach_y_down = int(g["reach_y_down"])
                self.behind_x = int(g["behind_x"])
                self.skill_geo = g
                self._geo_key = key
        except Exception:
            pass
        return self.skill_geo or {
            "reach_x": self.reach_x, "reach_y_up": self.reach_y_up,
            "reach_y_down": self.reach_y_down, "behind_x": self.behind_x,
            "sid": "", "name": "", "fallback": True,
        }

    def attack_boxes(self, pos: Tuple[int, int], facing: str,
                     feet_y: Optional[int] = None) -> AttackBoxes:
        px, py = int(pos[0]), int(pos[1])
        g = self.attack_geometry()
        rx = int(g["reach_x"])
        up, down = int(g["reach_y_up"]), int(g["reach_y_down"])
        bx = int(g["behind_x"])
        hgt = up + down
        # 纵向基准 = **脚底**，不是 pos 里的中心（2026-12-03 改）。
        #
        # pos 是人物中心（02 §3.1：cy = feet − char_h/2），而怪物用的是脚底 anchor
        # （03 §3.2 模板贴外轮廓，bbox 底边即脚底）。两边混用会让整条盒上移半个
        # 身位：旧口径盒上界 = cy − up = 脚底 − (up + 27.5)，up=82 时就是脚底上方
        # 109.5px，而 P1/P2 只差 65px → 站在底层时上层的怪整只都在盒里，状态机
        # 判「能打」，转身朝上挥空（实测日志一秒 12 对「巡逻↔攻击」就是这个）。
        # 改到脚底后 up/down 的语义变成「脚底上下各 N px」，同层怪差 0、相邻层差
        # 65 全部落在 40px 之外，和 _SAME_FLOOR_DY=40 的口径自洽。
        #
        # 2026-12-11：`feet_y` 允许显式传入。YOLO 主角色框的底边实测就是脚底
        # （与名字牌口径差 p50 = -0.3px、p95 = +6.8px），比「cy + char_h/2」反推更实测，
        # 跳跃/下落时不靠固定 55px 假设。
        if feet_y is not None:
            feet = int(feet_y)
        else:
            try:
                feet = py + int(getattr(self.nametag, "char_h", 55)) // 2
            except Exception:
                feet = py + 27
        if facing == "right":
            atk = (px - bx, feet - up, rx + bx, hgt)
            # 02 §6.2：身后回身盒 = 「转身之后能打到的区域」，即朝左时的 atk
            rear = (px - rx, feet - up, rx + bx, hgt)
            front_sk = (px, feet - up, self.skirmish, hgt)
            rear_sk = (px - self.skirmish, feet - up, self.skirmish, hgt)
        else:
            atk = (px - rx, feet - up, rx + bx, hgt)
            rear = (px - bx, feet - up, rx + bx, hgt)
            front_sk = (px - self.skirmish, feet - up, self.skirmish, hgt)
            rear_sk = (px, feet - up, self.skirmish, hgt)
        return AttackBoxes(attack=atk, rear_attack=rear,
                           front_skirmish=front_sk, rear_skirmish=rear_sk)

    def lock_facing_during_attack(self, facing: Optional[str] = None,
                                  duration_sec: Optional[float] = None,
                                  now: Optional[float] = None) -> None:
        """05 的战斗层发攻击键时调用（§5.2）。"""
        self.facing.lock(facing, duration_sec, now)

    # ---------------- 名字牌搜索
    def _coarse_votes(self, gray_small: np.ndarray, parts: List[_Part],
                      scale: float) -> List[Tuple[float, float, float, str, int, int]]:
        """返回 [(origin_x, origin_y, score, part_name, pw, ph)]，坐标是原图口径。"""
        votes: List[Tuple[float, float, float, str, int, int]] = []
        H, W = gray_small.shape[:2]
        for p in parts:
            tpl, mask = self.nametag.part_at_scale(p, scale)
            ph, pw = tpl.shape[:2]
            if pw >= W or ph >= H:
                continue
            res = _match_template(gray_small, tpl, mask)
            for v, px, py in find_peaks(res, self.part_gate, 3,
                                        max(4, int(min(pw, ph) * 0.5))):
                # 缩放坐标 → 原图坐标
                ox = (px - p.ox * scale) / scale
                oy = (py - p.oy * scale) / scale
                if self._in_exclusion(ox, oy, p.w, p.h):
                    continue
                votes.append((ox, oy, float(v), p.name,
                              int(round(p.w)), int(round(p.h))))
        return votes

    @staticmethod
    def _cluster(votes: List[Tuple[float, float, float, str, int, int]],
                 radius: float) -> List[dict]:
        """按预测中心距离聚类（§3.3 的一致性投票），返回按票数/分数排序的簇。"""
        clusters: List[dict] = []
        for ox, oy, v, name, pw, ph in sorted(votes, key=lambda t: -t[2]):
            hit = None
            for c in clusters:
                if (abs(ox - c["x"]) <= radius and abs(oy - c["y"]) <= radius):
                    hit = c
                    break
            if hit is None:
                clusters.append({"x": ox, "y": oy, "score": v, "votes": 1,
                                 "parts": {name}, "names": [name]})
            else:
                n = hit["votes"] + 1
                hit["x"] = (hit["x"] * hit["votes"] + ox) / n
                hit["y"] = (hit["y"] * hit["votes"] + oy) / n
                hit["score"] = max(hit["score"], v)
                hit["votes"] = n
                hit["parts"].add(name)
                hit["names"].append(name)
        clusters.sort(key=lambda c: (-c["votes"], -c["score"]))
        return clusters

    def _fine_score(self, gray: np.ndarray, p: _Part,
                    x: int, y: int, pad: Optional[int] = None) -> Tuple[float, int, int]:
        """在原图小 ROI 里精检一块部件，返回 (score, 名牌左上角 x, y)。

        `pad` 默认走 `self.fine_pad`（8px，纠正粗搜量化误差）；
        上一帧位置兜底要覆盖 ±24px 的位移，调用方显式传 24。
        """
        _pad = self.fine_pad if pad is None else int(pad)
        H, W = gray.shape[:2]
        x0 = max(0, x - _pad)
        y0 = max(0, y - _pad)
        x1 = min(W, x + p.w + _pad)
        y1 = min(H, y + p.h + _pad)
        if x1 - x0 < p.w or y1 - y0 < p.h:
            return -1.0, x, y
        roi = gray[y0:y1, x0:x1]
        res = _match_template(roi, p.gray, p.mask)
        _mn, mx, _ml, loc = cv2.minMaxLoc(res)
        if not np.isfinite(mx):
            return -1.0, x, y
        return float(mx), x0 + int(loc[0]) - p.ox, y0 + int(loc[1]) - p.oy

    def _find_nametag(self, frame: np.ndarray, gray: Optional[np.ndarray] = None) -> Optional[dict]:
        nm = self.nametag
        H, W = frame.shape[:2]
        if nm.w >= W or nm.h >= H:
            return None
        if gray is None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

        # ---- 局部优先快路径（2026-12-12）--------------------------------------
        # 全帧 0.45x 粗搜每帧要约 6 次 matchTemplate（实测 11.8ms/帧，占 detect 64%），
        # 而 30fps 下人物每帧只移动 2~3px —— 每帧重跑全帧是纯浪费。所以先在上一帧
        # 成功位置 ±local_first_pad 做**一次 1:1 整块精检**，过线就直接交差。
        # 判据一字未改：还是 full 块、single_gate、cost_max 这三道，只缩小搜索起点。
        # 失败（遮挡/传送/大步位移/首次运行）原样回落下面的全帧粗搜，不会丢人。
        # parts 记 "local" 而不是 "prev"：这是人真的在那儿被认到，不是 §7.3 的
        # 「沿用上一帧状态」，rescued 必须保持 False，否则诊断字段会误导排查。
        if self.local_first_pad > 0:
            hit = self._local_hit(frame, gray, W / 2.0, H / 2.0,
                                  float(np.hypot(W, H)),
                                  pad=self.local_first_pad, tag="local",
                                  full_only=True)
            if hit is not None:
                return hit
            if self._prior_pkt and self._prior_pkt.get("usable"):
                px, py = self._prior_pkt["screen"]
                feet_off = (nm.feet_offset_y if nm.mode == MODE_PLATE else nm.h - 45)
                pred_ox = int(round(px - nm.w / 2.0))
                pred_oy = int(round(py - feet_off))
                if (self._last_ok is None
                        or abs(pred_ox - self._last_ok[0]) > 16
                        or abs(pred_oy - self._last_ok[1]) > 16):
                    hit = self._local_hit(frame, gray, W / 2.0, H / 2.0,
                                          float(np.hypot(W, H)),
                                          pad=self.local_first_pad, tag="local",
                                          full_only=True, origin=(pred_ox, pred_oy))
                    if hit is not None:
                        return hit

        # 到这里才真正需要整帧灰度（粗搜要 resize 全图）：视图就地落成数组
        gray = gray.full() if isinstance(gray, _GrayLazy) else gray
        s = self.coarse_scale
        small = (cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                 if s < 0.999 else gray)
        small = np.ascontiguousarray(small)

        main_parts = [p for p in nm.parts if p.name in ("full", "left", "right", "mid")]
        votes = self._coarse_votes(small, main_parts, s)
        clusters = self._cluster(votes, self.vote_radius * s)
        # 主部件全被遮挡时才追加六分区（§3.3 的兜底用途）
        zone_used = False
        if not clusters or clusters[0]["votes"] < self.min_votes:
            votes += self._coarse_votes(small, nm.zone_parts, s)
            clusters = self._cluster(votes, self.vote_radius * s)
            zone_used = True
        if not clusters:
            # 诊断：连簇都没有时也要记下走没走过 zone 兜底
            self.last_reject = {"why": "无候选", "votes": 0, "score": 0.0,
                                "ratio": 0.0, "cost": 0.0, "zone": int(zone_used),
                                "parts": ""}
            return None

        cx_screen, cy_screen = W / 2.0, H / 2.0
        diag = float(np.hypot(W, H))
        best = None
        for c in clusters[:3]:
            if c["votes"] < self.min_votes and not (
                    c["votes"] == 1 and "full" in c["parts"]
                    and c["score"] >= self.single_gate):
                continue
            x, y = int(round(c["x"])), int(round(c["y"]))
            # 用 full 部件在原图精检一次，纠正粗搜的 ±2px 量化误差
            fs, fx, fy = -1.0, x, y
            if nm.full_part is not None:
                fs, fx, fy = self._fine_score(gray, nm.full_part, x, y)
            if fs > 0.30:
                x, y = fx, fy
            x = max(0, min(W - nm.w, x))
            y = max(0, min(H - nm.h, y))

            # TemplateScore 一律取**精检分**：粗搜票只负责找位置。§3.3 的分区票原本是
            # 「主部件全被遮挡」的兜底，但实测碎片边缘粗搜能到 0.85、精检只有 0.17~0.31；
            # 早先取 max(粗, 精) 会把碎片抬成高分（颜色项一撤就误检）。所以整块读不出来时，
            # 改用「投过票的部件各自精检一次取最大」——真被绳子挡住半边时左右半边仍能认账。
            score, sx, sy = max(0.0, fs), fx, fy
            if fs < self.single_gate:
                # 最多补检 2 块，且先检主部件 —— 每个部件一次 matchTemplate，
                # 不加帽时遮挡帧会从 16ms 涨到 33ms。
                order = {n: i for i, n in enumerate(
                    ("left", "right", "mid", "top_left", "top_mid", "top_right",
                     "bottom_left", "bottom_mid", "bottom_right"))}
                cand = sorted((p for p in nm.parts
                               if p is not nm.full_part and p.name in c["parts"]),
                              key=lambda p: order.get(p.name, 99))[:2]
                for p in cand:
                    v2, gx, gy = self._fine_score(gray, p, x + p.ox, y + p.oy)
                    if v2 > score:
                        score, sx, sy = v2, gx, gy
            if sx != x or sy != y:
                x = max(0, min(W - nm.w, sx))
                y = max(0, min(H - nm.h, sy))

            patch = frame[y:y + nm.h, x:x + nm.w]
            ratio = nm.color_ratio(patch) if patch.size else 0.0
            # 02 §3.4：颜色失配是代价函数里的一项（λ2 加权），**不是一票否决**。
            # 早先这里有一条 `ratio < color_min: continue` 的硬否决，是文档外补丁；
            # 本客户端名字牌是半透明的，底色跟着身后场景走（木屋里色相 H20 vs 模板 H45），
            # 牌子分 0.90 也会被它毙掉，表现为「站着不动连报人物未找到」。已按文档删除。
            (pcx, pcy), _bbox, _feet = nm.geometry(x, y)
            dist = float(np.hypot(pcx - cx_screen, pcy - cy_screen)) / max(1.0, diag)
            cost = (self.w_score * (1.0 - min(1.0, max(0.0, score)))
                    + self.w_color * (1.0 - ratio)
                    + self.w_center * dist)
            item = {"box": (x, y, nm.w, nm.h), "score": score, "ratio": ratio,
                    "cost": cost, "votes": int(c["votes"]), "parts": c["names"],
                    "zone": int(zone_used)}
            if best is None or cost < best["cost"]:
                best = item
        if best is None:
            self.last_reject = {"why": "无候选", "votes": 0, "score": 0.0,
                                "ratio": 0.0, "cost": 0.0, "zone": int(zone_used),
                                "parts": ""}
            return self._fallback_prev(frame, gray, cx_screen, cy_screen, diag)
        if best["cost"] > self.cost_max:
            # 02 §3.4 的判据就是这一条：总代价超门限才判否。留诊断给人看，
            # 以后不用再靠猜「为什么找不到人」。
            self.last_reject = {"why": "代价超限", "votes": best["votes"],
                                "score": best["score"], "ratio": best["ratio"],
                                "cost": best["cost"], "zone": int(zone_used),
                                "parts": "+".join(best["parts"])}
            return self._fallback_prev(frame, gray, cx_screen, cy_screen, diag)
        self.last_reject = None
        return best

    def _local_hit(self, frame: np.ndarray, gray: np.ndarray,
                   cx_screen: float, cy_screen: float, diag: float,
                   pad: int, tag: str, full_only: bool = False,
                   origin: Optional[Tuple[int, int]] = None) -> Optional[dict]:
        """在上一帧成功位置（或指定起点）±pad 做 1:1 局部精检，返回名牌条目或 None。

        两个调用方共用这一份几何/代价代码，只有搜索半径和部件策略不同：

        · `tag="prev"`（`_fallback_prev`，§7.3 兜底，±24）：
          全帧粗搜失败时沿用上一帧位置。先整块，不过 single_gate 再依次补半边和六分区
          —— 紫光脉动那几帧真身名牌在 0.45x 里只有 0.27，候选池里根本没有真身，
          调 cost_max 或追加六分区都救不回来（2026-12-10 实测 129/1951 帧丢失，
          87.6% 是假簇凑够 2 票锁到别人的牌子上）。这里把位置也沿用一次，
          最后照样过 cost_max，所以不会在旧位置硬凑出误检。

        · `tag="local"`（`_find_nametag` 开头的快路径，±80）：
          只跑 full 一块 —— 整块都读不出来说明真被挡住了，那种帧本来就该交给
          全帧粗搜走分区投票；在这条路上逐块补检等于把刚省下的 CPU 又烧回去。
          它的意义是「人还在这儿，省掉每帧全帧粗搜」，不是救命，所以不救。
        """
        base = origin if origin is not None else self._last_ok
        if base is None:
            return None
        nm = self.nametag
        H, W = gray.shape[:2]
        bx = max(0, min(W - nm.w, int(base[0])))
        by = max(0, min(H - nm.h, int(base[1])))
        order = ([nm.full_part] if nm.full_part is not None else [])
        if not full_only:
            order += [p for p in nm.parts if p is not nm.full_part]
        score, sx, sy = -1.0, bx, by
        for p in order:
            v, gx, gy = self._fine_score(gray, p, bx + p.ox, by + p.oy, pad=pad)
            if v > score:
                score, sx, sy = v, gx, gy
            if score >= self.single_gate:
                break
        if score < 0.30:          # 连碎片都算不上，别在旧位置硬认
            return None
        x = max(0, min(W - nm.w, sx))
        y = max(0, min(H - nm.h, sy))
        if self._in_exclusion(x, y, nm.w, nm.h):
            return None
        patch = frame[y:y + nm.h, x:x + nm.w]
        ratio = nm.color_ratio(patch) if patch.size else 0.0
        (pcx, pcy), _bbox, _feet = nm.geometry(x, y)
        dist = float(np.hypot(pcx - cx_screen, pcy - cy_screen)) / max(1.0, diag)
        cost = (self.w_score * (1.0 - min(1.0, max(0.0, score)))
                + self.w_color * (1.0 - ratio)
                + self.w_center * dist)
        if cost > self.cost_max:
            return None
        self.last_reject = None
        # votes / zone 按调用方区分：prev 是「沿用上一帧、零票」，local 是真认到
        # 单块 full（等价于全帧路径里「只剩 full 一块且过 single_gate」那一支）。
        return {"box": (x, y, nm.w, nm.h), "score": score, "ratio": ratio,
                "cost": cost, "votes": (0 if tag == "prev" else 1),
                "parts": (tag,), "zone": (1 if tag == "prev" else 0)}

    def _fallback_prev(self, frame: np.ndarray, gray: np.ndarray,
                       cx_screen: float, cy_screen: float,
                       diag: float) -> Optional[dict]:
        """粗搜失败出口的兜底：在上一帧成功位置 ±24px 做 1:1 局部精检（§7.3）。"""
        return self._local_hit(frame, gray, cx_screen, cy_screen, diag,
                               pad=24, tag="prev")

    # ---------------- YOLO 主角色（2026-12-11）
    def update_player_from_yolo(self, dets, now: Optional[float] = None) -> Optional[dict]:
        """YOLO 每出一批就给一次「主角色候选框」，这里挑一个当主身并缓存。

        为什么不直接取最高分：同屏常有穿同款白衣的路人（实机录像里就有），
        换个镜头最高分可能换人 → 位置基准跳到别人身上。所以**优先位置连续性**：
        有上一帧就选离它最近的（限定 yolo_jump_max 内），没有才回落最高分。

        为什么不清空：单批漏检不该丢定位。旧框留着自然过期（max_age），
        过期后 `_yolo_player()` 自己会判 None。
        """
        t = time.perf_counter() if now is None else float(now)
        cands = [d for d in (dets or ()) if getattr(d, "box", None)]
        if not cands:
            return self._yp
        prev = self._yp
        best = None
        if prev is not None:
            scored = []
            for d in cands:
                bx, by, bw, bh = d.box
                cx, feet = bx + bw / 2.0, by + bh
                jump = abs(cx - prev["cx"]) + abs(feet - prev["feet"])
                if jump <= self.yolo_jump_max:
                    scored.append((jump, -float(d.score), d))
            if scored:
                scored.sort(key=lambda x: (x[0], x[1]))
                best = scored[0][2]
        if best is None:
            best = max(cands, key=lambda d: float(d.score))
        bx, by, bw, bh = best.box
        feet = int(round(by + bh))            # 实测框底就是脚底（p50 -0.3px）
        cx = int(round(bx + bw / 2.0))
        self._yp = {"cx": cx, "feet": feet, "box": (int(bx), int(by), int(bw), int(bh)),
                    "ts": t, "score": float(best.score),
                    # 朝向与位置**同源**：方向取自已选中的这个框的类名后缀。
                    # 不能再用整帧最高分框的方向（DetectResult.player_dir）——
                    # 同屏有路人/雪犬时两套规则各挑一个人，会出现「位置在自己身上、
                    # 方向来自别人」（2026-12-12 修）。
                    "dir": _DIR_OF_NAME.get(getattr(best, "name", ""), None),
                    "dir_score": float(best.score)}
        # 一帧一批：给 HUD 旁路留一份（它拿不到这里的 DetectResult）
        try:
            pos, bbox, f2 = self._body_from_yolo(cx, feet)
            playerstate.publish(pos=pos, bbox=bbox, feet_y=f2, score=best.score, now=t)
        except Exception:
            pass
        return self._yp

    def _body_from_yolo(self, cx: int, feet: int):
        """把 YOLO 的宽框收敛成和名字牌口径一致的「身体框 + 中心 + 脚底」。

        为什么不用 YOLO 框本身当 player_bbox：那个框把名字牌也包进去了（实机实测
        框宽 p50 80px，身体只有 38px），而 `strip_self_dets` 用它做几何判据 ——
        框越宽，越容易把角色旁边的真怪一起剔掉。
        """
        ch = int(getattr(self.nametag, "char_h", 55) or 55)
        cw = int(getattr(self.nametag, "char_w", 38) or 38)
        bbox = (cx - cw // 2, feet - ch, cw, ch)
        pos = (cx, feet - ch // 2)
        return pos, bbox, feet

    def _yolo_player(self, now: float) -> Optional[dict]:
        """取当前可用的 YOLO 主角色：先本实例缓存，再全局快照（HUD 旁路用）。"""
        yp = self._yp
        if yp is not None and (now - float(yp.get("ts", 0.0))) <= self.yolo_max_age:
            pos, bbox, feet = self._body_from_yolo(yp["cx"], yp["feet"])
            return {"pos": pos, "bbox": bbox, "feet": feet, "score": yp.get("score", 0.0),
                    "box": yp.get("box")}
        snap = playerstate.snapshot(max_age=self.yolo_max_age, now=now)
        if snap:
            return {"pos": snap["pos"], "bbox": snap["bbox"], "feet": snap["feet_y"],
                    "score": snap.get("score", 0.0), "box": None}
        return None

    def player_dir_from_yp(self, now: Optional[float] = None) -> Tuple[Optional[str], float]:
        """取**位置选中的那个人**的朝向，与 `_yp` 同源。

        返回值 `(dir, score)`；`dir is None` 有四种情况：没有 `_yp`、`_yp` 过期
        （超过 `yolo_max_age`）、那个框是旧 v7 的无方向类、或模型没给方向。
        上层拿到 None 就别调 `note_visual` —— 「没有方向」比「别人的方向」安全得多。

        为什么不在 `detect()` 里就按框距匹配 `player_dets`：位置连续性判据
        （`jump <= yolo_jump_max`，且带上一帧记忆）比一次性最近邻更稳，
        重复实现一遍等于让两处判据漂移。记在 `_yp` 上只有一个真相。
        """
        yp = self._yp
        if not yp:
            return None, 0.0
        t = time.perf_counter() if now is None else float(now)
        if (t - float(yp.get("ts", 0.0))) > self.yolo_max_age:
            return None, 0.0                    # 过期帧的方向不可信，宁可不给
        d = yp.get("dir")
        if not d:
            return None, 0.0                    # 旧 v7 无方向类也走这条：没方向就没分数
        return d, float(yp.get("dir_score", 0.0))

    def _in_exclusion(self, x: float, y: float, w: int, h: int) -> bool:
        """判断候选框中心是否落在配置的 UI/组队排除区内。"""
        if not self.exclusion_regions:
            return False
        cx = x + w * 0.5
        cy = y + h * 0.5
        for rx, ry, rw, rh in self.exclusion_regions:
            if rx <= cx <= rx + rw and ry <= cy <= ry + rh:
                return True
        return False

    def update_world_hint(self, world_pos: Optional[Tuple[float, float]], now: float,
                          frame_shape: Optional[Tuple[int, ...]] = None,
                          steps: Tuple[float, float] = (16.0, 16.0),
                          map_id: Optional[int] = None,
                          horizontal_moving: bool = False,
                          player_result: Optional[MainViewResult] = None) -> None:
        """由引擎在 WorldCoord.solve 后喂入本帧世界坐标，校准或准备下一帧镜头先验。"""
        self._world_hint = {
            "world": world_pos,
            "ts": float(now),
            "steps": tuple(steps),
            "map_id": map_id,
            "horizontal_moving": bool(horizontal_moving),
        }
        if (player_result is not None and player_result.player_found
                and player_result.player_pos is not None
                and player_result.feet_y is not None
                and getattr(player_result, "source", "nametag") in ("nametag", "yolo")
                and frame_shape is not None):
            self.camera_prior.confirm_visual(
                (player_result.player_pos[0], player_result.feet_y),
                now,
                frame_shape,
                world_pos=world_pos,
                steps=steps,
            )

    def _prior_player(self, shape: Tuple[int, ...], now: float) -> Optional[dict]:
        """视觉匹配全部丢失时，尝试使用镜头先验推算的脚底位置兜底。"""
        pkt = self._prior_pkt
        if not pkt or not pkt.get("usable"):
            return None
        px, py = pkt["screen"]
        fh, fw = int(shape[0]), int(shape[1])
        cx = max(0, min(fw - 1, int(round(px))))
        feet = max(0, min(fh - 1, int(round(py))))
        pos, bbox, f2 = self._body_from_yolo(cx, feet)
        return {"pos": pos, "bbox": bbox, "feet": f2, "score": 0.0,
                "box": None, "prior": pkt}

    def _update_prior_on_frame(self, frame: np.ndarray, frame_shape: Tuple[int, ...], now: float) -> None:
        if not self.prior_fallback:
            self._prior_pkt = None
            return
        if self.camera_prior.visual_at is None:
            self._prior_pkt = None
            return
        pbox = self.last.player_bbox if (self.last and self.last.player_found) else None
        # 按需兜底路径：直接拿原图缩到工作分辨率再转灰度，不走 `_GrayLazy.full()`
        # 的整帧 float32 转换（正常认出人时本函数根本不会被调用）。
        s = self.camera_prior.flow_est.scale
        fh, fw = int(frame_shape[0]), int(frame_shape[1])
        sw, sh = max(32, int(round(fw * s))), max(32, int(round(fh * s)))
        small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
        if small.ndim == 3:
            small = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        f_valid, f_delta, f_qual = self.camera_prior.observe_frame(
            small, now, player_box=pbox, exclusion_regions=self.exclusion_regions,
            prescaled=True, full_shape=frame_shape,
        )
        hint = self._world_hint
        wpos = None
        steps = (16.0, 16.0)
        map_id = None
        h_moving = False
        if hint is not None and (now - float(hint.get("ts", 0.0))) <= 0.25:
            wpos = hint.get("world")
            steps = hint.get("steps", (16.0, 16.0))
            map_id = hint.get("map_id")
            h_moving = bool(hint.get("horizontal_moving", False))
        self._prior_pkt = self.camera_prior.predict(
            now, frame_shape, world_pos=wpos, steps=steps,
            flow_delta=f_delta, flow_valid=f_valid, flow_quality=f_qual,
            map_id=map_id, horizontal_moving=h_moving,
        )

    # ---------------- 主入口
    def detect(self, frame: np.ndarray, now: Optional[float] = None) -> MainViewResult:
        t0 = time.perf_counter()
        t = time.perf_counter() if now is None else float(now)
        if self._reload_pending:
            self._reload_pending = False
            self._do_reload()          # 结果留在 last_reload，由视觉线程打日志
        res = MainViewResult(timestamp=t)

        if frame is None or frame.size == 0:
            res.facing_direction = self.facing.current_facing
            res.proc_time_ms = (time.perf_counter() - t0) * 1000
            self.last = res
            return res

        # 2026-12-14：整帧 cvtColor 改成按需（`_GrayLazy`）。局部快路径只碰名牌
        # 周围一小片，走全帧粗搜时 `_find_nametag` 里才 `full()` 付这一次。
        gray = _GrayLazy(frame)

        # backend=yolo：完全不跑名字牌（省掉一次全图模板搜索）。
        # 位置精度会掉到 YOLO 批次频率（CPU 约 5Hz），属于对照实验档，
        # 不是实机默认档 —— 默认 hybrid，理由见 `_yp` 注释与 README 的实测数字。
        if self.backend == "yolo":
            yp = self._yolo_player(t)
            if yp is not None:
                return self._assemble(res, yp["pos"], yp["bbox"], yp["feet"],
                                      t, t0, None, yp["box"])
            if self.prior_fallback:
                # 只有名牌/ YOLO 都认不出人时才喂光流（正常识别零开销）；
                # 连续丢人第 1 帧先记帧，第 2 帧起光流才接上。
                self._update_prior_on_frame(frame, frame.shape, t)
                pr = self._prior_player(frame.shape, t)
                if pr is not None:
                    return self._assemble(res, pr["pos"], pr["bbox"], pr["feet"],
                                          t, t0, None, None, source_override="prior")
            return self._miss(res, t, t0, "yolo 无主角色框")

        found = self._find_nametag(frame, gray)
        if found is None:
            # hybrid：名字牌丢了就用最近一批 YOLO 框兜底（这正是「站立偶发丢人 5~7s」
            # 的对症解，YOLO 不看字体抗锯齿，人站着不动也能框住）。
            if self.backend == "hybrid":
                yp = self._yolo_player(t)
                if yp is not None:
                    return self._assemble(res, yp["pos"], yp["bbox"], yp["feet"],
                                          t, t0, None, yp["box"])
            if self.prior_fallback:
                self._update_prior_on_frame(frame, frame.shape, t)
                pr = self._prior_player(frame.shape, t)
                if pr is not None:
                    return self._assemble(res, pr["pos"], pr["bbox"], pr["feet"],
                                          t, t0, None, None, source_override="prior")
            return self._miss(res, t, t0)

        pos, bbox, feet = self.nametag.geometry(found["box"][0], found["box"][1])
        # 记名牌左上角（不是 player_pos）：兜底精检的坐标口径就是它
        self._last_ok = (int(found["box"][0]), int(found["box"][1]))
        return self._assemble(res, pos, bbox, feet, t, t0, found)

    def _miss(self, res: MainViewResult, t: float, t0: float,
              why_extra: str = "") -> MainViewResult:
        """本帧认不到人：player_pos 置 None，但朝向沿用上一帧（02 §7.3）。"""
        res.facing_direction = self.facing.current_facing
        res.facing_confidence = min(self.facing.confidence, 0.5)
        res.is_facing_locked = self.facing.is_locked(t)
        rj = self.last_reject or {}
        if rj:
            res.reject = "%s 分%.2f 色%.2f 代价%.2f/%.2f zone=%d 票源 %s" % (
                rj.get("why", ""), rj.get("score", 0.0), rj.get("ratio", 0.0),
                rj.get("cost", 0.0), self.cost_max,
                rj.get("zone", 0), rj.get("parts") or "无")
        if why_extra:
            res.reject = (res.reject + " " + why_extra).strip()
        res.proc_time_ms = (time.perf_counter() - t0) * 1000
        self.last = res
        return res

    def _assemble(self, res: MainViewResult,
                  pos, bbox, feet, t: float, t0: float,
                  found: Optional[dict] = None,
                  yolo_box=None,
                  source_override: Optional[str] = None) -> MainViewResult:
        """两条定位路径（名字牌 / YOLO）共用的后段：朝向 → 攻击盒 → 结果装配。

        `found` 为 None 表示这帧的定位来自 YOLO：`feature_bbox` / 投票诊断留空，
        但 `player_pos` / `player_bbox` / `feet_y` 的口径与名字牌路径**完全一致**，
        下游（tracker / WorldCoord / FSM）不需要知道是谁给的。
        """
        facing, conf, locked = self.facing.arbitrate(now=t)
        # 2026-12-12 档 2：攻击盒与信念**完全对齐**，`box_facing()` 已是恒等函数。
        # 仍绕一层调用而不是直接传 facing，是为了把「盒子口径」这个决定留在
        # FacingEngine 里 —— 要退回档 1（盒子吃 cmd_facing）只改那一处就够。
        box_face = self.facing.box_facing(t)
        if box_face != facing:
            self.facing.vis_split += 1     # 档 2 下恒为 0，留着当不变量哨兵
        boxes = self.attack_boxes(pos, box_face, feet_y=feet)

        res.player_found = True
        res.player_pos = pos
        res.player_bbox = bbox
        res.facing_direction = facing
        res.facing_confidence = conf
        res.is_facing_locked = locked
        res.attack_box = boxes.attack
        res.rear_attack_box = boxes.rear_attack
        res.front_skirmish_box = boxes.front_skirmish
        res.rear_skirmish_box = boxes.rear_skirmish
        res.feet_y = feet
        if found is not None:
            res.feature_bbox = found["box"]
            res.nametag_box = found["box"]
            res.votes = found["votes"]
            res.template_score = found["score"]
            res.color_ratio = found["ratio"]
            res.cost = found["cost"]
            res.zone_used = bool(found.get("zone", 0))
            res.cand_parts = "+".join(found["parts"])
            res.rescued = found["parts"] == ("prev",)
        else:
            res.source = source_override or "yolo"
            if res.source == "prior":
                res.rescued = True
                res.template_score = 0.0
            else:
                res.template_score = 1.0
                if yolo_box:
                    res.nametag_box = tuple(yolo_box)
        res.proc_time_ms = (time.perf_counter() - t0) * 1000
        self.last = res
        return res

    def pop_warnings(self) -> List[str]:
        """取走朝向/模板类告警（视觉线程每帧调一次并打日志）。"""
        try:
            return self.facing.pop_warnings()
        except Exception:
            return []

    def info(self) -> str:
        f = self.facing
        # 2026-12-12 档 2：信念只认 YOLO，攻击盒与信念完全对齐。
        fl = "YOLO 模型方向（信念 = 攻击盒口径）"
        _ = f
        return "%s | 朝向 %s | 粗搜 %.2fx 门限 %.2f 票≥%d 单块≥%.2f 局部优先 ±%d" % (
            self.nametag.info(), fl, self.coarse_scale, self.part_gate,
            self.min_votes, self.single_gate, self.local_first_pad)
