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
4. **朝向模板缺失时降级**：文档要求 `facing_templates/{left,right}`。没有模板时
   视觉模态不参与，靠硬件按键 + 运动学仲裁，`facing_confidence` 打折并置
   `facing_visual=False`，绝不用画面中心或默认值硬凑。
5. **身体框宽度**按 §3.1 是 `w * 0.45`，本客户端 36px 名牌算出来只有 16px，
   明显窄于实际角色（约 40px）。该框只用于画图与朝向 ROI，不影响人物坐标；
   朝向 ROI 额外按 `roi_pad` 外扩，避免把脸裁掉。
6. **硬件按键旁路**：Pico 是以 HID 键盘身份发键的，`GetAsyncKeyState` 能读到，
   所以 §4.3 的「物理按键介入」可以直接用。副作用是：游戏窗口失焦时它读到的是
   你在别处按的方向键，因此只在窗口前台时才采信（`key_focus_only`）。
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

# --------------------------------------------------------------------------- 常量

MODE_PLATE = "plate"      # 02 §3.1 模式 1：名牌/勋章长条
MODE_FULL = "full"        # 02 §3.1 模式 2：帽子到名牌的全身竖框

# 02 §4.2 的门限（默认值，可被 config.mainview.facing 覆盖）。
# 2026-12-11 视觉降级为「只做诊断」后，瞬时翻转（imm_*）与滞后确认（confirm_frames）
# 这两档不再存在 —— 它们的存在前提是「视觉能改朝向」，而这个前提已经被拿掉了。
FACE_MIN_SCORE = 0.60
FACE_MIN_MARGIN = 0.025
# 通吃（毒）模板拦截（2026-12-10 补丁，判据 2026-12-11 修正）
# 毒模板的特征是「两张模板对同一块像素都给高分」= 方向信息为零（左右对称的正脸、
# 或者干脆是同一张贴图）。判据必须看**低的那一侧**：
#   旧判据 max>=0.995 && min<=0.60 → 把「一侧满分 + 另一侧半血」这种**正常**情况
#   也判成毒（实测左 0.9995 / 右 0.5126，方向信息其实完全够用），整票作废后
#   视觉永久不投票，`facing` 死在默认值上。现在只看 min。
FACE_TRAP_LOW = 0.90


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
    facing_visual: bool = False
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
    """02 §4：朝向仲裁 + §5 攻击动作锁。

    2026-12-11 起职责有变化：**视觉只产诊断值，不改朝向**（用户拍板 1+2）。
    真正决定朝向的是 `lock()` 写入的指令值 —— 也就是 `CombatFSM._strike` 每刀
    下发的 `face(want)`。所以这个类现在管的是「朝向状态 + 视觉观察窗口」。
    """

    def __init__(self, fcfg: Optional[dict] = None, tpl_dir: str = "") -> None:
        c = fcfg or {}
        self.min_score = float(c.get("min_score", FACE_MIN_SCORE))
        self.min_margin = float(c.get("min_margin", FACE_MIN_MARGIN))
        self.lock_sec = float(c.get("lock_sec", 0.45))
        self.key_immediate = bool(c.get("key_immediate", True))
        self.key_bonus = float(c.get("key_bonus", 0.12))
        self.vx_min = float(c.get("vx_min", 12.0))    # px/s，低于它当静止
        self.roi_pad = float(c.get("roi_pad", 1.6))
        # 通吃模板拦截（判据 2026-12-11 修正）：**两侧都 ≥trap_low** 才算无方向信息。
        # 旧判据「一侧高 + 另一侧低」是误杀 —— 那恰恰是有方向信息的正常形态。
        self.trap_low = float(c.get("trap_low", FACE_TRAP_LOW))
        self.trap_hits = 0
        self._trap_log_t = -1e9
        self.warn_msgs: List[str] = []      # 待外部打印（检测器每帧 pop 走）

        self.current_facing = "right"
        self.confidence = 0.0
        # 视觉方向只做诊断（2026-12-11 用户拍板：视觉不参与战斗决策）。
        # 战斗路径读的是 current_facing = 「最后一次下发的 face(want)」，
        # 它幂等且每刀都发，所以一定等于真实朝向；视觉只留个观察窗口。
        self.visual_facing: Optional[str] = None
        self.visual_conf = 0.0
        self.lock_until = 0.0
        self._last_pos: Optional[Tuple[float, float]] = None
        self._last_ts: Optional[float] = None
        self.vx = 0.0

        # 文档说「包含向左和向右两组模板」，所以是列表不是单张：同一朝向可放多张姿态。
        self.tpl_left: List[np.ndarray] = []
        self.tpl_right: List[np.ndarray] = []
        self.has_visual = False
        self.tpl_w = 0          # 最大模板宽，决定 ROI 下限
        self.tpl_h = 0
        self.tpl_warn = ""      # 尺寸不合理时的提示，info() 里打出来
        if tpl_dir:
            self._load_templates(tpl_dir)

    def _load_templates(self, d: str) -> None:
        if not os.path.isdir(d):
            return
        left: List[np.ndarray] = []
        right: List[np.ndarray] = []
        for fn in sorted(os.listdir(d)):
            if not fn.lower().endswith((".png", ".jpg", ".bmp")):
                continue
            name = fn.lower()
            img = imread_any(os.path.join(d, fn))
            if img is None:
                continue
            if img.ndim == 3:
                if img.shape[2] == 4:      # 带 alpha 的裁图：透明像素当背景，别混进灰度
                    a = img[:, :, 3]
                    rgb = img[:, :, :3].astype(np.float32)
                    g0 = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
                    w = (a > 16).astype(np.float32)
                    if w.sum() > 0.2 * w.size:
                        # 用 alpha 内的均值把透明区拉开，避免大片 0 值拉低 CCOEFF 方差
                        g0 = g0 * w + (float(g0[w > 0].mean()) if w.sum() else 0.0) * (1.0 - w)
                    img = g0
                else:
                    img = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
            g = np.ascontiguousarray(np.asarray(img, dtype=np.float32))
            if g.shape[0] < 8 or g.shape[1] < 8:
                continue
            if "left" in name or name.startswith("l_"):
                left.append(g)
            elif "right" in name or name.startswith("r_"):
                right.append(g)
        self.tpl_left, self.tpl_right = left, right
        self.has_visual = bool(left) and bool(right)
        if self.has_visual:
            allt = left + right
            self.tpl_w = max(int(t.shape[1]) for t in allt)
            self.tpl_h = max(int(t.shape[0]) for t in allt)
            # 左右尺寸不一致 → 分数不可比（CCOEFF 的分跟模板尺寸/内容强相关）。
            # 旧的 facing_left_100 是 35x20、facing_right_100 是 34x24，差 4 行灰度，
            # 这种模板哪怕内容对，分数也会天然偏低，后面所有门限都白调。
            sz_l = {(int(t.shape[1]), int(t.shape[0])) for t in left}
            sz_r = {(int(t.shape[1]), int(t.shape[0])) for t in right}
            mixed = sz_l != sz_r
            # 02 §4.2 的模板是「面部/帽子/服饰」局部，不是整个人、也不是整屏
            if self.tpl_w > 160 or self.tpl_h > 200:
                self.tpl_warn = "模板 %dx%d 偏大（应只框脸部/上半身）" % (self.tpl_w, self.tpl_h)
            elif self.tpl_w < 12 or self.tpl_h < 12:
                self.tpl_warn = "模板 %dx%d 太小，特征不够" % (self.tpl_w, self.tpl_h)
            if mixed:
                tail = "左右模板尺寸不一致（左 %s / 右 %s），分数不可比" % (
                    "/".join("%dx%d" % s for s in sorted(sz_l)),
                    "/".join("%dx%d" % s for s in sorted(sz_r)))
                self.tpl_warn = (self.tpl_warn + "；" + tail) if self.tpl_warn else tail
        elif left or right:
            self.tpl_warn = "只有单侧模板（左%d/右%d），视觉模态不启用" % (len(left), len(right))

    # ---------------- §5.2 攻击动作锁
    def lock(self, facing: Optional[str] = None, duration_sec: Optional[float] = None,
             now: Optional[float] = None) -> None:
        """把朝向钉在**指令值**上（2026-12-11 起这是 current_facing 的唯一来源）。

        调用方是 `CombatFSM._strike`：每刀都 `face(want)` 之后再 `lock(want)`，
        所以 current_facing 恒等于最后一次真正发出去的方向键，不存在「视觉猜错」
        或「外推漂移」的空间 —— 战斗路径的 `ws.facing` 因此可以无条件信任。
        """
        t = time.perf_counter() if now is None else float(now)
        dur = self.lock_sec if duration_sec is None else max(0.0, float(duration_sec))
        if facing in ("left", "right"):
            self.current_facing = facing
        self.lock_until = max(self.lock_until, t + dur)

    def is_locked(self, now: Optional[float] = None) -> bool:
        t = time.perf_counter() if now is None else float(now)
        return t < self.lock_until

    # ---------------- 运动学模态：vx 由人物坐标差分得到
    def observe_position(self, pos: Optional[Tuple[float, float]],
                         now: Optional[float] = None) -> float:
        t = time.perf_counter() if now is None else float(now)
        if pos is None:
            return self.vx
        if self._last_pos is not None and self._last_ts is not None:
            dt = t - self._last_ts
            if 1e-4 < dt < 1.0:
                inst = (float(pos[0]) - float(self._last_pos[0])) / dt
                self.vx = 0.60 * self.vx + 0.40 * inst
        self._last_pos = (float(pos[0]), float(pos[1]))
        self._last_ts = t
        return self.vx

    # ---------------- §4.2 仲裁（可单测的纯逻辑）
    def arbitrate(self, s_left: Optional[float], s_right: Optional[float],
                  key_dir: Optional[str] = None, now: Optional[float] = None
                  ) -> Tuple[str, float, bool, bool]:
        """返回 (facing, confidence, locked, visual_used)。

        2026-12-11（用户拍板 1+2）：**视觉票不再改写 current_facing**，
        只更新诊断字段 visual_facing / visual_conf。战斗路径读的 current_facing
        只有一个来源 —— 最后一次 `lock()`，也就是最后一次下发的 `face(want)`。

        为什么敢这么切：`motion.face()` 是 30ms 的 tap 方向键，**幂等** ——
        不管人物此刻朝哪，按一次 want 就一定转过去。所以「最后发出去的方向」
        恒等于真实朝向。而视觉判朝向三轮都失败（对称正脸恒 1.000 / 头部特写
        0.9995 vs 0.5126 —— 冒险岛头部左右共用同一张贴图，裁头永远没有方向信息）。
        一个必然正确的指令，胜过一条猜了会错的视觉。
        """
        t = time.perf_counter() if now is None else float(now)
        if t < self.lock_until:                      # §5.2：锁中一律不翻
            return self.current_facing, self.confidence, True, False

        # §4.3 硬件旁路：方向键明确按下 → 立刻翻转（玩家真按了键，这是真值，保留）
        if (self.key_immediate and key_dir in ("left", "right")
                and key_dir != self.current_facing):
            self.current_facing = key_dir
            self.confidence = 1.0
            return self.current_facing, 1.0, False, False

        visual_used = False
        if s_left is not None and s_right is not None:
            sl_raw, sr_raw = float(s_left), float(s_right)
            # 通吃（毒）模板：**两侧都高** → 方向信息为零。只看低的那一侧，
            # 因为「一侧满分 + 另一侧半血」恰恰是有方向信息的正常形态（实测常态）。
            if min(sl_raw, sr_raw) >= self.trap_low:
                self.trap_hits += 1
                self.visual_facing = None
                self.visual_conf = min(sl_raw, sr_raw)
                if t - self._trap_log_t >= 5.0:
                    self._trap_log_t = t
                    self.warn_msgs.append(
                        "[朝] 模板通吃 左%.2f/右%.2f，两侧都高 → 方向信息为零，仅诊断"
                        % (sl_raw, sr_raw))
                    del self.warn_msgs[:-6]
            else:
                sl, sr = sl_raw, sr_raw
                if key_dir == "left":
                    sl += self.key_bonus
                elif key_dir == "right":
                    sr += self.key_bonus
                best = max(sl, sr)
                diff = abs(sl - sr)
                if best >= self.min_score and diff >= self.min_margin:
                    # 只记诊断：这是「视觉认为」的方向，不参与任何决策
                    self.visual_facing = "left" if sl > sr else "right"
                    self.visual_conf = max(0.3, min(1.0, best))
                    visual_used = True

        # 视觉不可用时的兜底：按键 > 运动学 > 保持。
        # 这两条只在**非战斗**时有意义 —— 每刀都 lock(want)，锁定期直接返回，
        # 战斗期间走不到这里。
        if key_dir in ("left", "right"):
            if key_dir != self.current_facing:
                self.current_facing = key_dir
                self.confidence = 0.7
            return self.current_facing, self.confidence, False, False
        if abs(self.vx) >= self.vx_min:
            cand = "right" if self.vx > 0 else "left"
            if cand != self.current_facing:
                self.current_facing = cand
                self.confidence = 0.5
        return self.current_facing, self.confidence, False, visual_used

    def pop_warnings(self) -> List[str]:
        """取走待打印的告警（通吃模板等）。FacingEngine 本身没有日志通道，
        由视觉线程每帧取一次，避免同一条告警刷屏。"""
        out, self.warn_msgs = self.warn_msgs, []
        return out

    # ---------------- 视觉模态
    def visual_scores(self, gray: np.ndarray,
                      bbox: Sequence[int]) -> Tuple[Optional[float], Optional[float]]:
        """02 §4.2：在身体 ROI 内分别求左/右模板的最大 CCOEFF 分。

        ROI 必须**以身体中心为基准并由模板尺寸兜底**：早先版本按名牌框放大 1.6 倍算，
        用户把整个人框进模板（38×58）时 ROI 只有 58×32，模板比 ROI 大，
        `matchTemplate` 直接返回 None —— 静默降级成按键/运动学，`info()` 还显示「有模板」。
        现在 ROI 取 max(身体框×roi_pad, 模板×1.12)，保证任何合法模板都放得下。
        """
        if not self.has_visual:
            return None, None
        x, y, w, h = [int(v) for v in bbox]
        cx, cy = x + w * 0.5, y + h * 0.5
        roi_w = max(int(w * self.roi_pad), int(self.tpl_w * 1.12) + 8)
        roi_h = max(int(h * self.roi_pad), int(self.tpl_h * 1.12) + 8)
        H, W = gray.shape[:2]
        x0 = int(round(cx - roi_w * 0.5))
        y0 = int(round(cy - roi_h * 0.5))
        x1, y1 = x0 + roi_w, y0 + roi_h
        # 越界靠平移而不是缩小 —— 缩小会让模板又放不下
        if x0 < 0:
            x1 -= x0
            x0 = 0
        if y0 < 0:
            y1 -= y0
            y0 = 0
        if x1 > W:
            x0 -= x1 - W
            x1 = W
        if y1 > H:
            y0 -= y1 - H
            y1 = H
        x0, y0 = max(0, x0), max(0, y0)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None, None
        roi = gray[y0:y1, x0:x1]

        def score(tpls: List[np.ndarray]) -> Optional[float]:
            best: Optional[float] = None
            for tpl in tpls:
                if tpl.shape[0] > roi.shape[0] or tpl.shape[1] > roi.shape[1]:
                    continue
                r = _match_template(roi, tpl)
                _mn, mx, _ml, _loc = cv2.minMaxLoc(r)
                mx = float(mx)
                if np.isfinite(mx) and (best is None or mx > best):
                    best = mx
            return best

        return score(self.tpl_left), score(self.tpl_right)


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
        fcfg.setdefault("roi_pad", mc.get("roi_pad", 1.6))
        fdir = _resolve(mc.get("facing_templates", "assets/templates/facing"),
                        self.assets_root)
        self.facing = FacingEngine(fcfg, fdir)
        # 模板页覆盖写盘后要能重载：把构造参数留一份，别只留实例
        self._mc = mc
        self._tpl_path = tpl_path
        self._fcfg = fcfg
        self._fdir = fdir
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
        cost = dict(mc.get("cost") or {})
        self.w_score = float(cost.get("w_score", 0.50))
        self.w_color = float(cost.get("w_color", 0.35))
        self.w_center = float(cost.get("w_center", 0.15))
        self.cost_max = float(cost.get("max", 0.72))
        # §4.3 方向键只在游戏窗口前台时才采信（key_focus_only）。
        # hwnd 为 0（探针/离线）或 key_focus_only 关掉时，退化成旧行为。
        self.hwnd = int(hwnd or 0)
        self.key_focus_only = bool(mc.get("key_focus_only", True))
        if key_reader is not None:
            self.key_reader = key_reader
        elif self.key_focus_only:
            self.key_reader = (lambda: read_arrow_keys(self.hwnd))
        else:
            self.key_reader = read_arrow_keys
        # 上一帧成功位置（名牌左上角）。只在粗搜失败出口用：紫光脉动那几帧真身
        # 在 0.45x 粗搜里掉到 0.27，候选池里根本没有真身（2026-12-10 实测）。
        self._last_ok: Optional[Tuple[int, int]] = None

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
        self.facing = FacingEngine(self._fcfg, self._fdir)
        self._last_ok = None       # 换了模板，旧坐标不再可信
        n = len(self.facing.tpl_left), len(self.facing.tpl_right)
        if not self.facing.has_visual:
            tail = "；朝向视觉模板只有单侧，视觉模态不启用"
        else:
            tail = ""
        self.last_reload = ("模板已重载：名字牌 %dx%d，朝向 左%d/右%d%s"
                            % (self.nametag.w, self.nametag.h, n[0], n[1], tail))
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

    def _fallback_prev(self, frame: np.ndarray, gray: np.ndarray,
                       cx_screen: float, cy_screen: float,
                       diag: float) -> Optional[dict]:
        """粗搜失败出口的兜底：在上一帧成功位置 ±24px 做 1:1 局部精检。

        为什么必须单独做这一层：紫光脉动的那几帧，真身名字牌在 0.45x 粗搜里
        只有 0.27（part_gate 0.55），一票都拿不到 —— 候选池里根本没有真身，
        调 cost_max 或追加六分区都救不回来（2026-12-10 实测 129/1951 帧丢失，
        87.6% 是假簇凑够 2 票锁到别人的牌子上）。
        §7.3 允许找不到人时沿用上一帧状态，这里把位置也沿用一次；最后照样过
        cost_max，所以不会在旧位置硬凑出误检。
        """
        if self._last_ok is None:
            return None
        nm = self.nametag
        H, W = gray.shape[:2]
        bx = max(0, min(W - nm.w, int(self._last_ok[0])))
        by = max(0, min(H - nm.h, int(self._last_ok[1])))
        # 先整块，不过 single_gate 再依次补半边和六分区。局部 ROI 只有几十像素，
        # 一次 matchTemplate 零点几毫秒，而且只有失败帧才走这条路。
        order = ([nm.full_part] if nm.full_part is not None else [])
        order += [p for p in nm.parts if p is not nm.full_part]
        score, sx, sy = -1.0, bx, by
        for p in order:
            v, gx, gy = self._fine_score(gray, p, bx + p.ox, by + p.oy, pad=24)
            if v > score:
                score, sx, sy = v, gx, gy
            if score >= self.single_gate:
                break
        if score < 0.30:          # 连碎片都算不上，别在旧位置硬认
            return None
        x = max(0, min(W - nm.w, sx))
        y = max(0, min(H - nm.h, sy))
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
        return {"box": (x, y, nm.w, nm.h), "score": score, "ratio": ratio,
                "cost": cost, "votes": 0, "parts": ("prev",), "zone": 1}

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
                    "ts": t, "score": float(best.score)}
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

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

        # backend=yolo：完全不跑名字牌（省掉一次全图模板搜索）。
        # 位置精度会掉到 YOLO 批次频率（CPU 约 5Hz），属于对照实验档，
        # 不是实机默认档 —— 默认 hybrid，理由见 `_yp` 注释与 README 的实测数字。
        if self.backend == "yolo":
            yp = self._yolo_player(t)
            if yp is not None:
                self.facing.observe_position(yp["pos"], t)
                return self._assemble(res, gray, yp["pos"], yp["bbox"], yp["feet"],
                                      t, t0, None, yp["box"])
            return self._miss(res, t, t0, "yolo 无主角色框")

        found = self._find_nametag(frame, gray)
        if found is None:
            # hybrid：名字牌丢了就用最近一批 YOLO 框兜底（这正是「站立偶发丢人 5~7s」
            # 的对症解，YOLO 不看字体抗锯齿，人站着不动也能框住）。
            if self.backend == "hybrid":
                yp = self._yolo_player(t)
                if yp is not None:
                    self.facing.observe_position(yp["pos"], t)
                    return self._assemble(res, gray, yp["pos"], yp["bbox"], yp["feet"],
                                          t, t0, None, yp["box"])
            return self._miss(res, t, t0)

        pos, bbox, feet = self.nametag.geometry(found["box"][0], found["box"][1])
        # 记名牌左上角（不是 player_pos）：兜底精检的坐标口径就是它
        self._last_ok = (int(found["box"][0]), int(found["box"][1]))
        return self._assemble(res, gray, pos, bbox, feet, t, t0, found)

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

    def _assemble(self, res: MainViewResult, gray: np.ndarray,
                  pos, bbox, feet, t: float, t0: float,
                  found: Optional[dict] = None,
                  yolo_box=None) -> MainViewResult:
        """两条定位路径（名字牌 / YOLO）共用的后段：朝向 → 攻击盒 → 结果装配。

        `found` 为 None 表示这帧的定位来自 YOLO：`feature_bbox` / 投票诊断留空，
        但 `player_pos` / `player_bbox` / `feet_y` 的口径与名字牌路径**完全一致**，
        下游（tracker / WorldCoord / FSM）不需要知道是谁给的。
        """
        self.facing.observe_position(pos, t)
        try:
            key_dir = self.key_reader() if self.key_reader else None
        except Exception:
            key_dir = None
        sl, sr = self.facing.visual_scores(gray, bbox)
        facing, conf, locked, visual_used = self.facing.arbitrate(sl, sr, key_dir, t)
        boxes = self.attack_boxes(pos, facing, feet_y=feet)

        res.player_found = True
        res.player_pos = pos
        res.player_bbox = bbox
        res.facing_direction = facing
        res.facing_confidence = conf
        res.is_facing_locked = locked
        res.facing_visual = visual_used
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
            res.source = "yolo"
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
        if f.has_visual:
            fl = "左%d右%d %dx%d（仅诊断，不参与决策）" % (
                len(f.tpl_left), len(f.tpl_right), f.tpl_w, f.tpl_h)
            if f.tpl_warn:
                fl += "（%s）" % f.tpl_warn
        else:
            # 2026-12-11 起没有模板是**正常状态**：朝向由每刀下发的 face(want) 决定
            fl = "无（正常：朝向＝每刀下发的 face(want)，视觉只做观察）"
            if f.tpl_warn:
                fl += " %s" % f.tpl_warn
        return "%s | 朝向模板 %s | 粗搜 %.2fx 门限 %.2f 票≥%d 单块≥%.2f" % (
            self.nametag.info(), fl,
            self.coarse_scale, self.part_gate, self.min_votes, self.single_gate)
