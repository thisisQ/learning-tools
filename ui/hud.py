# -*- coding: utf-8 -*-
"""00 §1 E2 控制台（两段式：启动只认图，「确定」才战斗）。

点「启动」**只起识别**（用户 2026-12-03）：视觉线程产快照、画面/读数/怪物框照常
刷新，但不启 FSM、不发一个键。用户选好战斗模式、点好平台/桩位后按「确定」，才
真正接管键盘开始动作 —— 没认出地图就不开始（没图就没平台可选）。
战斗侧走 `core/engine.CombatEngine`（与 `tools/probe_combat.py --live` 同一份实现），
视觉线程产快照、战斗线程只消费（05 §8.1），GUI 只负责显示与起停。**需要 Pico 板子**，
拿不到就启动失败并说明原因（用户 2026-12-01 定：不降级只读，避免"以为在打其实没打"；
2026-12-03 复确认：没插板子就别启动脚本）。

战斗模式（用户 2026-12-01 定，功能面板里选）：
    定点    走到地图上标注的桩位守点，被撞开先回位（回位途中不打）
    平台    在地图上点平台增删，闭环巡航（04 §5.2，文档原设计）
    全图    把本图所有平台当集合（文档没有这个概念，复用同一条 FSM）

地图页交互（用户 2026-12-02 定）：**左侧缩略图是唯一入口，右侧列表只读**；
选什么由模式决定（定点=桩位 / 平台=点选 / 全图=全平台），按「确定」开始动作 / 热切换。

页签在预览图**上方**横排，只有两页：
    状态    00 §1「调试仪表盘」：识别数值、平台吸附、耗时分解（预览图只在这一页）
    功能面板 三行堆叠：
        地图  04 §5.2：左侧点平台选路 / 标桩位，右侧只读，确定键热应用
        战斗  战斗模式三选一 + 定点系数（文档外补丁）
        模板  02 §3 / §4.2：在游戏画面上框取名字牌与朝向模板，写盘后热重载

00 §3 并发约定：GUI 只读视觉线程产出的快照，**不直接改**视觉/战斗线程的变量。

用法：
    python ui/hud.py                    自动找游戏窗口，地图靠 OCR 自己认
    python ui/hud.py --map 104010000    手工指定地图（跳过 OCR 等图）
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QEvent, QObject, QRect, QPoint
from PySide6.QtGui import (QImage, QPixmap, QFont, QColor, QPainter, QPen,
                           QDoubleValidator, QCursor)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel,
                              QVBoxLayout, QHBoxLayout, QGridLayout, QPlainTextEdit,
                              QPushButton, QCheckBox, QFrame, QSizePolicy,
                              QTabWidget, QListWidget, QListWidgetItem, QComboBox,
                              QLineEdit, QRadioButton, QButtonGroup)

# 2026-12-02：用户解除 720×750 的钉死限制（「整个UI界面大小可以调整一下了」）。
# 屏幕 2560×1440 / 125% 缩放 → 逻辑可用 2048×1100，原尺寸只用了三分之一。
# 放大是为了给首页地图实况腾一行，同时**预览窗高度不缩水**（720 宽时预览是 590×332）。
WIN_W = 780           # 2026-12-14 用户嫌宽：状态页去掉「地图/状态」、经验表改竖排后，980 右半边全是空白
WIN_H = 1010
WIN_MIN_W = 720       # 竖排后需求：动作 382(钉死) + 读数/经验 260 + 间距 12 + 边距 24 = 678
WIN_MIN_H = 860       # 再矮 tabs(272)+地图(250)+日志(72) 就压掉预览窗
VIEW_MIN_W = 320      # 预览最小宽度；实际尺寸随窗口自适应（见 _paint_view）
VIEW_MAX_W = 1280     # 预览缩放上限：再大 QImage 转换就开始吃主线程
TAB_H = 272           # 页签区高度上限（页签在预览图上方）；读数里 state/vote 会折两行，按实测留够
MAP_H = 250           # 首页地图实况行（含地图 + 右侧坐标读数）
LOG_H = 72            # 日志固定高度（省下来的全给预览）
EMIT_FPS = 15.0       # 画面上限刷新率；emit 太勤会压垮主线程
STATE_FPS = 5.0       # 右侧数值刷新率

# 测谎自动暂停（用户 2026-12-10）：认出提示图就冻结按键，测谎结束再恢复打怪。
# 5Hz 够用：提示图在公告段持续 2.6s（实测 g9 帧 0~135），有 13 次机会。
LIE_POLL_DT = 0.1     # 检测间隔（秒）。确认框实测只存在 0.65s（被手动点掉时更短），
                      # 5Hz 只够采 3 次，10Hz 提到 6 次；单次 match 3~4ms，10Hz 占 4% 单核
LIE_HOLD_MAX = 40.0   # 兜底：提示 2.6s + 测谎 18~22s + 结果框，40s 一定够

# 测谎程序（UnifiedMonitor）2026-12-11 起**由用户手动启动**，脚本不再拉起它

# 战斗类日志标签：用户 2026-12-11 要求「先别显示，等我优化战斗模块时再加回来」。
# 只静音**输出**（面板 + run.log），调用点一条都没删 —— 把 config.json 的
# log.battle 改成 true 就全回来，代码不用动一行。
# 判据只看最前面那个 [标签]，所以 `[出手]` 与 `[测谎]` 不会互相误伤。
BATTLE_TAGS = frozenset((
    "锁", "出手", "状态", "走位", "怪", "动作", "打击",
    "定点", "吸附", "逼近", "脱困", "扫", "朝", "巡航",
))


def _is_battle_log(s: str) -> bool:
    """是不是战斗类日志（看第一个 [标签] 是否在 BATTLE_TAGS 里）。"""
    i = s.find("[")
    j = s.find("]", i + 1) if i >= 0 else -1
    return i >= 0 and j > i and s[i + 1:j].strip() in BATTLE_TAGS

# （原来这里有个 DEFAULT_UNIMONITOR 路径 + subprocess.Popen，已删）。
# 脚本只负责在 24910 监听，等它自己连进来；没连上就不许点「启动」。

GREEN = (110, 220, 110)
RED = (90, 90, 235)
AMBER = (60, 160, 245)
WHITE = (240, 240, 240)
GRAY = (150, 150, 150)
CYAN = (240, 220, 60)

# 攻击盒单独一套色/线宽（BGR）。不直接用上面的 RED：
#   ① RED=(90,90,235) 偏粉，跟 AMBER 怪框缩图后容易糊在一起；
#   ② 预览是 1707→约 1000 等比缩（0.586），1px 会被抗锯齿淡掉。
# 纯红 + 3px，缩完约 1.8px，在满屏特效里也能一眼找到。
ATTACK_RED = (0, 0, 255)
ATTACK_THICK = 3


def _rect_of(box: Optional[Tuple[int, int, int, int]]) -> Optional[Tuple[int, int, int, int]]:
    """05 的 attack_box 是 xywh，画框要四角。混用不会报错，只会画到画面外。"""
    if not box:
        return None
    x, y, w, h = [int(v) for v in box]
    if w <= 0 or h <= 0:
        return None
    return x, y, x + w, y + h


def annotate_frame(frame, res, tracks, mmres, wpos):
    """把识别结果画到帧上。两种模式（只读 / 战斗接管）共用同一套标注。"""
    img = frame.copy()
    ab = _rect_of(getattr(res, "attack_box", None))
    if ab is not None:
        cv2.rectangle(img, (ab[0], ab[1]), (ab[2], ab[3]), ATTACK_RED, ATTACK_THICK)
    bb = getattr(res, "player_bbox", None)
    if bb:
        x, y, w, h = [int(v) for v in bb]
        cv2.rectangle(img, (x, y), (x + w, y + h), GREEN, 2)
    if getattr(res, "player_pos", None):
        px, py = res.player_pos
        cv2.drawMarker(img, (int(px), int(py)), GREEN, cv2.MARKER_CROSS, 14, 1)
    for tr in (tracks or []):
        x, y, w, h = [int(v) for v in tr.bbox]
        # 2px：预览是 1707→约 1000 等比缩小，1px 会被抗锯齿淡到几乎看不见
        cv2.rectangle(img, (x, y), (x + w, y + h), AMBER, 2)
        cv2.putText(img, "%.2f" % float(tr.score), (x, max(10, y - 3)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, AMBER, 1, cv2.LINE_AA)
    if mmres is not None and getattr(mmres, "inner_box", None):
        x, y, w, h = mmres.inner_box
        cv2.rectangle(img, (x, y), (x + w, y + h), GRAY, 1)
        if getattr(mmres, "pixel_pos", None):
            mx, my = mmres.pixel_pos
            cv2.circle(img, (int(x + mx), int(y + my)), 3, CYAN, -1)
    return img


# ---------------------------------------------------------------------- 平台缩略图
class MapThumb(QLabel):
    """整张 canvas 缩略图：画平台折线，点一下按当前模式选择（04 §5.2）。

    坐标用平台自身的 x/y 包围盒自动适配，不依赖 ratio —— 实测不同图比例尺
    15.99/16.09 会差一点，且世界坐标可以是负数，硬套 ratio 会画歪。

    三种点击语义（用户 2026-12-01 / 2026-12-02）：
        mode="pick"  点平台 = 加入/移出平台集合（04 §5.2 巡航）
        mode="mark"  点平台 = 标桩位，发 picked_at(pid, 世界x, 世界y)
        mode="full"  不响应（全图 = 整图自动全选）
    """

    picked = Signal(int)
    picked_at = Signal(int, float, float)      # pid, world_x, world_y

    def __init__(self, parent=None, fit: bool = False, readonly: bool = False):
        super().__init__(parent)
        # fit=True  → 等比缩放 + 居中留边（首页实况用：形状不是地图比例时不能拉伸）
        # fit=False → 各自拉伸，维持功能面板的老行为（那里靠 5:4 布局比例让偏差不明显，
        #             改等比会让已保存的点击手感整体位移，不动）
        self.fit = bool(fit)
        self.readonly = bool(readonly)
        self.setMinimumHeight(126)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background:#151515;border:1px solid #333;")
        self.setCursor(Qt.ArrowCursor if self.readonly else Qt.PointingHandCursor)
        self.pg = None
        self.sel = set()
        self.player: Optional[Tuple[float, float]] = None
        self.mark: Optional[Tuple[float, float, float]] = None   # 桩位 (wx, wy, 半径)
        self.mode = "pick"
        self._b: Optional[Tuple[float, float, float, float]] = None

    def set_map(self, md, pg) -> None:
        self.pg = pg
        self.sel = set()
        self.player = None
        self.mark = None
        self._b = self._bounds(pg)
        self.update()

    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in ("mark", "pick", "full") else "pick"
        # 全图模式不需要点选，光标给回箭头，避免「点了没反应」的错觉
        self.setCursor(Qt.ArrowCursor if self.mode == "full" else Qt.PointingHandCursor)
        self.update()

    def set_mark(self, xy: Optional[Tuple[float, float]] = None,
                 radius: float = 0.0) -> None:
        """画桩位：绿十字 + 虚线圆（半径 = 定点半径，世界 px）。"""
        self.mark = ((float(xy[0]), float(xy[1]), float(radius))
                     if xy is not None else None)
        self.update()

    def set_selected(self, ids) -> None:
        self.sel = set(int(v) for v in (ids or []))
        self.update()

    def set_player(self, xy: Optional[Tuple[float, float]]) -> None:
        self.player = xy
        self.update()

    @staticmethod
    def _bounds(pg):
        if pg is None or not pg.platforms:
            return None
        xs: List[float] = []
        ys: List[float] = []
        for p in pg.platforms:
            xs += [float(p.x_min), float(p.x_max)]
            ys.append(float(p.y))
            for ln in p.raw_lines:
                ys += [float(ln["y1"]), float(ln["y2"])]
        if not xs:
            return None
        pad = 40.0
        return (min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad)

    # ---------------------------------------------------------------- 坐标换算
    def _vp(self):
        """等比视口 (scale, ox, oy)；非等比模式返回 None。

        等比的意义：世界坐标 x/y 跨度不同（本图 2317×1892），各自拉伸填满控件时
        纵向会被压扁 —— 控件越扁压得越狠。用来核对「人物在不在平台面上」时，
        拉伸会让人误判成坐标算错了，所以首页那份必须等比。
        """
        if not self.fit or self._b is None:
            return None
        minx, maxx, miny, maxy = self._b
        ww = max(1e-6, maxx - minx)
        wh = max(1e-6, maxy - miny)
        cw = max(1.0, self.width() - 8.0)
        ch = max(1.0, self.height() - 8.0)
        s = min(cw / ww, ch / wh)
        return (s,
                4.0 + (cw - ww * s) * 0.5,
                4.0 + (ch - wh * s) * 0.5)

    def _w2s(self, wx: float, wy: float) -> Tuple[float, float]:
        minx, maxx, miny, maxy = self._b
        vp = self._vp()
        if vp is not None:
            s, ox, oy = vp
            return (ox + (wx - minx) * s, oy + (wy - miny) * s)
        w = max(1.0, self.width() - 8.0)
        h = max(1.0, self.height() - 8.0)
        sx = 4.0 + (wx - minx) / max(1e-6, maxx - minx) * w
        sy = 4.0 + (wy - miny) / max(1e-6, maxy - miny) * h
        return sx, sy

    def _s2w(self, px: float, py: float) -> Tuple[float, float]:
        minx, maxx, miny, maxy = self._b
        vp = self._vp()
        if vp is not None:
            s, ox, oy = vp
            return (minx + (px - ox) / max(1e-6, s),
                    miny + (py - oy) / max(1e-6, s))
        w = max(1.0, self.width() - 8.0)
        h = max(1.0, self.height() - 8.0)
        wx = minx + (px - 4.0) / w * (maxx - minx)
        wy = miny + (py - 4.0) / h * (maxy - miny)
        return wx, wy

    def _lines_of(self, p):
        if p.raw_lines:
            return [(float(ln["x1"]), float(ln["y1"]),
                     float(ln["x2"]), float(ln["y2"])) for ln in p.raw_lines]
        return [(float(p.x_min), float(p.y), float(p.x_max), float(p.y))]

    # ---------------------------------------------------------------- 绘制/点击
    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if self._b is None or self.pg is None:
            p = QPainter(self)
            p.setPen(QPen(QColor(120, 120, 120)))
            p.drawText(self.rect(), Qt.AlignCenter, "换图后显示平台")
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        flat = QPen(QColor(120, 118, 96), 1)
        hot = QPen(QColor(110, 220, 110), 2)
        for pl in self.pg.platforms:
            p.setPen(hot if pl.id in self.sel else flat)
            for (x1, y1, x2, y2) in self._lines_of(pl):
                a = self._w2s(x1, y1)
                b = self._w2s(x2, y2)
                p.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))
        # 绳梯（用户 2026-12-02 要求标出来）：数据是 ladderRope{x,y1,y2,l}，
        # l=0 绳 / l=1 梯。绳画单实线、梯画双线，一眼能分出「能不能爬」。
        for lad in getattr(self.pg, "ladders", ()) or ():
            a = self._w2s(float(lad.x), float(lad.y1))
            b = self._w2s(float(lad.x), float(lad.y2))
            if int(getattr(lad, "l", 0)) == 1:
                p.setPen(QPen(QColor(176, 138, 90), 1))
                p.drawLine(int(a[0]) - 1, int(a[1]), int(b[0]) - 1, int(b[1]))
                p.drawLine(int(a[0]) + 1, int(a[1]), int(b[0]) + 1, int(b[1]))
            else:
                p.setPen(QPen(QColor(127, 200, 221), 1))
                p.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))
        if self.mark is not None:
            mx, my = self._w2s(self.mark[0], self.mark[1])
            r = float(self.mark[2])
            if r > 0:
                # 半径换算必须跟坐标用同一个 scale：非等比模式下按 width 折算，
                # 等比模式下按 _vp 的 s 折算，否则首页那个圈会大得离谱。
                vp = self._vp()
                if vp is not None:
                    rs = int(round(r * vp[0]))
                else:
                    minx, maxx, _my0, _my1 = self._b
                    w = max(1.0, self.width() - 8.0)
                    rs = int(round(r / max(1e-6, maxx - minx) * w))
                p.setPen(QPen(QColor(90, 230, 140), 1, Qt.DashLine))
                p.drawEllipse(int(mx) - rs, int(my) - rs, rs * 2, rs * 2)
            p.setPen(QPen(QColor(90, 230, 140), 2))
            p.drawLine(int(mx) - 5, int(my), int(mx) + 5, int(my))
            p.drawLine(int(mx), int(my) - 5, int(mx), int(my) + 5)
        # 人物点最后画：和桩位重合时（正好站在桩位上）要能看见黄十字，
        # 被绿十字盖住的话会让人以为「人物没识别到」。
        # 2026-12-10 用户要求：从青色实心圆改成黄色小十字，和桩位的绿十字
        # 靠颜色区分（黄 vs 绿），尺寸比桩位十字小一号（±4 vs ±5）。
        if self.player is not None:
            sx, sy = self._w2s(self.player[0], self.player[1])
            p.setPen(QPen(QColor(255, 214, 0), 2))
            p.drawLine(int(sx) - 4, int(sy), int(sx) + 4, int(sy))
            p.drawLine(int(sx), int(sy) - 4, int(sx), int(sy) + 4)

    def _pick(self, wx: float, wy: float) -> Optional[int]:
        best, bestd = None, 1e18
        for pl in self.pg.platforms:
            dx = 0.0
            if wx < pl.x_min:
                dx = pl.x_min - wx
            elif wx > pl.x_max:
                dx = wx - pl.x_max
            dy = abs(wy - pl.y)
            # 高度差权重更高：平台是横条，纵向点偏一点不该选到上下层
            d = (dx * dx + (dy * 1.8) ** 2) ** 0.5
            if d < bestd:
                bestd, best = d, pl.id
        return best if bestd <= 90.0 else None

    def mousePressEvent(self, ev) -> None:
        if self.readonly or self._b is None or self.pg is None:
            return
        wx, wy = self._s2w(float(ev.position().x()), float(ev.position().y()))
        pid = self._pick(wx, wy)
        if pid is None or self.mode == "full":
            return                       # 全图 = 整图自动全选，点击不参与选择
        if self.mode == "mark":
            # 定点：必须落在平台上（用户要求「在平台上标注桩位」），y 稍后吸附平台面
            self.picked_at.emit(int(pid), float(wx), float(wy))
        else:
            self.picked.emit(int(pid))


# ---------------------------------------------------------------------- 首页地图实况
class MapPeek(QWidget):
    """首页的地图实况（用户 2026-12-02）：只读、等比，标人物 / 平台 / 绳梯 / 桩位。

    存在的理由很具体：日志里 `x=544 y=208 层=P1` 只是一串数字，看不出人和平台面
    的关系。要判断「是坐标算错了、还是吸附算错了、还是层判错了」，必须把三者
    画在同一张图上对照。

    **必须等比**：`MapThumb` 默认把 x/y 各自拉伸填满控件，控件一扁纵向就压扁，
    人物点会看起来偏离平台线 —— 拿它核对映射会得出相反的结论。
    """

    changed = Signal(object)          # 平台集合变了（界面同步）
    mark_changed = Signal(object)     # {"x","y","pid"}（世界坐标，y 已吸附平台面）
    applied = Signal()                # 点了「确定」→ 由主窗热应用

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setFixedHeight(MAP_H)
        self.mapid: Optional[int] = None
        self.pg = None
        self.topo = None
        self.mode = "pick"            # mark=标桩位 / pick=选平台 / full=全图
        self._sel: set = set()
        self._mark: Optional[dict] = None
        self._r = 0.0

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # 2026-12-10：功能面板那套缩略图与这张完全重复，用户要求删掉 ——
        # 这张图从「只读」改成**唯一操作入口**（定点=标桩位 / 平台=增删 / 全图=无效）。
        self.thumb = MapThumb(self, fit=True, readonly=False)
        lay.addWidget(self.thumb, 1)

        side = QVBoxLayout()
        side.setSpacing(4)

        head = QLabel("地图实况 · 等比可点")
        head.setStyleSheet("color:#8c8c8c;font-size:11px;")
        side.addWidget(head)

        # 世界坐标用等宽大字：要能一眼看出小数点前的数字在跳
        self.lbl_xy = QLabel("-")
        f = QFont("Consolas")
        f.setPointSize(14)
        f.setBold(True)
        self.lbl_xy.setFont(f)
        self.lbl_xy.setStyleSheet("color:#3adcf0;")
        self.lbl_xy.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        side.addWidget(self.lbl_xy)

        # 只剩两个实时诊断量：平台/吸附（桩位、比例属于静态信息，2026-12-10 删）
        self._v = {}
        for k, name in (("plat", "平台"), ("snap", "吸附")):
            row = QHBoxLayout()
            row.setSpacing(6)
            lab = QLabel(name)
            lab.setStyleSheet("color:#6f6f6f;font-size:11px;")
            lab.setFixedWidth(32)
            val = QLabel("-")
            val.setStyleSheet("color:#c8c8c8;font-size:11px;font-family:Consolas;")
            # Ignored：不让最长的不可断片段反过来把右栏撑宽（QLabel 老毛病）
            val.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            row.addWidget(lab)
            row.addWidget(val, 1)
            side.addLayout(row)
            self._v[k] = val

        hint = QLabel("青点人物 绿十字桩位 灰线平台 青竖绳 黄竖梯")
        hint.setStyleSheet("color:#5c5c5c;font-size:10px;")
        side.addWidget(hint)

        # 战斗模式三选 + 定点系数：原来在功能面板（2026-12-10 用户要求挪到这块空白）
        self.mode_ctl = CombatModePanel(cfg)
        side.addWidget(self.mode_ctl)

        self.lbl_cnt = QLabel("-")
        self.lbl_cnt.setStyleSheet("color:#7a7a7a;font-size:10px;")
        self.lbl_cnt.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        side.addWidget(self.lbl_cnt)

        self.btn_apply = QPushButton("确定")
        self.btn_apply.setMaximumHeight(26)
        self.btn_apply.setStyleSheet(_BLUE_BTN)
        self.btn_apply.setToolTip("按当前模式立即生效（运行中热切换，不用重启）")
        side.addWidget(self.btn_apply)
        side.addStretch(1)

        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(300)
        lay.addWidget(side_w, 0)

        # 连线放在控件建好之后：构造期发信号没有接收方，安全
        self.thumb.picked.connect(self._toggle)
        self.thumb.picked_at.connect(self._on_mark)
        self.btn_apply.clicked.connect(self.applied.emit)

    # ---------------------------------------------------------------- 数据
    def set_map(self, info: dict) -> None:
        """info: {mapid, name, md, pg, topo}（视觉线程 emit 的那份原样传进来）。"""
        self.mapid = info.get("mapid")
        self.pg = info.get("pg")
        self.topo = info.get("topo")
        self.thumb.set_map(info.get("md"), self.pg)
        # 换图后平台 id 全变：平台模式的记忆从 config 读，且只留本图存在的
        self._sel = set()
        if self.pg is not None and self.mode == "pick":
            want = {int(v) for v in ((self.cfg.get("patrol") or {}).get("platforms") or [])}
            self._sel = want & {int(p.id) for p in self.pg.platforms}
        if self.mode == "full":
            self.select_all()
        else:
            self.thumb.set_selected(self._sel)
        # thumb.set_map 会清掉标记，换图后要把桩位重画上去
        self.thumb.set_mark((self._mark["x"], self._mark["y"]) if self._mark else None,
                            self._r)

    def set_mark(self, anchor: Optional[dict], radius: float = 0.0) -> None:
        self._mark = dict(anchor) if anchor else None
        self._r = float(radius)
        self.thumb.set_mark((anchor["x"], anchor["y"]) if anchor else None, self._r)

    def set_player(self, xy) -> None:
        self.thumb.set_player(xy)

    def set_state(self, wpos, pid, snap, snap_dy, bias: float = 0.0) -> None:
        """每帧喂一次。只改文字 + 触发重绘，不做任何换算。

        `bias` = 黄点高出脚底的世界像素（`WorldCoord.bias_world`）。`wpos` 是
        **黄点口径**（`PlatformGraph.snap()` 保持黄点语义），而缩略图上的平台折线
        画的是**脚底面** —— 不补这一下，人物青点会悬在平台线上方一个身位
        （实测这张图 bias≈109px，用户 2026-12-14 看到「人物点悬空」就是它）。
        只影响画点：`lbl_xy` 仍显示黄点原始读数（标定/对账用的是这个口径）。
        """
        if wpos is None:
            self.lbl_xy.setText("-")
            self.thumb.set_player(None)
        else:
            self.lbl_xy.setText("%.0f, %.0f" % (float(wpos[0]), float(wpos[1])))
            # 屏幕 y 向下：脚底 = 黄点 y + bias
            self.thumb.set_player((float(wpos[0]),
                                   float(wpos[1]) + float(bias or 0.0)))
        self._v["plat"].setText("P%s" % pid if pid is not None else "-")
        self._v["snap"].setText(
            "%s%s" % (snap or "-",
                      (" dy=%+.1f" % float(snap_dy)) if snap_dy is not None else ""))
        self.lbl_xy.setToolTip(
            "世界坐标（小地图黄点口径）。青点在图上应贴着平台线；"
            "离平台面超过 40px 说明吸附没成立，此时平台读数应为空。")

    # ------------------------------------------------ 平台/桩位（原 PlatformPanel）
    def set_mode(self, mode: str) -> None:
        """mark=定点标桩位 / pick=点平台入集合 / full=自动全平台（点击无效）。"""
        self.mode = mode if mode in ("mark", "pick", "full") else "pick"
        self.thumb.set_mode(self.mode)

    def clear_sel(self) -> None:
        """切到定点时清空平台集合（用户：坐标选择全由模式控制）。"""
        self._sel.clear()
        self.thumb.set_selected(())

    def select_all(self) -> None:
        """切到全图时界面全选（不写盘：全图每次按当前地图平台现算）。

        `full_skip_empty` 打开时只选「有静态刷怪点」的台：缩略图上这些台亮绿线、
        纯跳板台留灰线，一眼就能看出哪些会停、哪些只借道（2026-12-13）。
        """
        only_sp = bool((self.cfg.get("patrol") or {}).get("full_skip_empty", False))
        self._sel = (set(self.pg.patrol_platform_ids(only_spawns=only_sp))
                     if self.pg is not None else set())
        self.thumb.set_selected(self._sel)

    def sel_ids(self) -> List[int]:
        return list(self._sel)

    def reload_sel(self) -> None:
        """切回平台模式：恢复配置里存的平台集合（只留本图存在的 id）。"""
        want = {int(v) for v in ((self.cfg.get("patrol") or {}).get("platforms") or [])}
        ids = {int(p.id) for p in self.pg.platforms} if self.pg is not None else set()
        self._sel = want & ids
        self.thumb.set_selected(self._sel)

    def selected(self) -> List[int]:
        """按平台顺序返回（不是点击顺序）：闭环路线按 (y, x) 排更稳。"""
        if self.pg is None:
            return sorted(self._sel)
        order = [int(p.id) for p in sorted(self.pg.platforms, key=lambda p: (p.y, p.x_min))]
        return [pid for pid in order if pid in self._sel]

    def save_current(self) -> List[int]:
        """点「确定」时写盘：平台集合只在平台模式落盘，定点/全图写空。

        理由（用户 2026-12-02）：坐标选择完全由模式决定 —— 定点靠桩位、全图靠
        当前地图现算，都不该把「上一次勾的那几个」偷偷留在配置里。
        """
        pids = self.selected() if self.mode == "pick" else []
        from core import config
        data = {}
        try:
            if os.path.exists(config.CONF_FILE):
                with open(config.CONF_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f) or {}
        except Exception:
            return pids
        pa = data.get("patrol")
        if not isinstance(pa, dict):
            pa = {}
        pa["platforms"] = pids
        data["patrol"] = pa
        try:
            with open(config.CONF_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            return pids
        self.cfg.setdefault("patrol", {})["platforms"] = list(pids)
        return pids

    def _toggle(self, pid: int) -> None:
        """点平台：只在平台模式下改集合（定点/全图下点击不参与选择）。"""
        if self.mode != "pick":
            return
        pid = int(pid)
        if pid in self._sel:
            self._sel.discard(pid)
        else:
            self._sel.add(pid)
        self.thumb.set_selected(self._sel)
        self.changed.emit(self.selected())

    def _on_mark(self, pid: int, wx: float, wy: float) -> None:
        """点平台 → 标桩位，y 吸附到平台面（点偏一点不该走过去发现差一层）。"""
        y = float(wy)
        if self.pg is not None:
            for pl in self.pg.platforms:
                if int(pl.id) == int(pid):
                    y = float(pl.y)
                    break
        self.mark_changed.emit({"x": float(wx), "y": y, "pid": int(pid)})


# ---------------------------------------------------------------------- 战斗模式
class CombatModePanel(QWidget):
    """战斗模式三选一 + 定点系数（文档外补丁，用户 2026-12-01 定）。

    文档 05 §2.1 只有「巡逻」和「原地炮台」两种宏观打法；这里把"巡逻"拆成
    平台（点选集合）和全图（全平台集合），另加定点的「桩位 + 半径 + 偏离回位」。
    """

    mode_changed = Signal(str)
    k_changed = Signal(float)

    MODES = (("hold", "定点"), ("platform", "平台"), ("full", "全图"))
    HINTS = {
        "hold": "点图上平台 = 标桩位，被撞开先回位",
        "platform": "点图上平台 = 加入/移出巡逻集合",
        "full": "本图所有平台按层轮走，点图无效",
    }

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        pc = dict(cfg.get("patrol") or {})
        hd = dict(pc.get("hold") or {})

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(5)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.group = QButtonGroup(self)
        self.btns: Dict[str, QRadioButton] = {}
        cur = str(pc.get("mode") or "platform")
        for i, (key, name) in enumerate(self.MODES):
            b = QRadioButton(name)
            b.setChecked(key == cur)
            self.group.addButton(b, i)
            self.btns[key] = b
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        r2 = QHBoxLayout()
        r2.setSpacing(6)
        lab = QLabel("定点系数")
        lab.setStyleSheet("color:#777;font-size:11px;")
        r2.addWidget(lab)
        self.ed_k = QLineEdit("%.2f" % float(hd.get("k", 1.0)))
        self.ed_k.setFixedWidth(50)
        self.ed_k.setValidator(QDoubleValidator(0.2, 50.0, 2, self))
        self.ed_k.setToolTip("1.00 = 一个身位（半径 %dpx）。不设上限。"
                             % int(hd.get("body_w", 38)))
        r2.addWidget(self.ed_k)
        r2.addStretch(1)
        lay.addLayout(r2)

        self.hint = QLabel(self.HINTS.get(cur, ""))
        self.hint.setStyleSheet("color:#6a6a6a;font-size:10px;")
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.hint)
        lay.addStretch(1)

        self.group.buttonClicked.connect(self._on_btn)
        self.ed_k.editingFinished.connect(self._on_k)

    # ---------------------------------------------------------------- 读值
    def mode(self) -> str:
        for key, b in self.btns.items():
            if b.isChecked():
                return key
        return "platform"

    def k(self) -> float:
        try:
            return max(0.2, float(self.ed_k.text()))
        except (TypeError, ValueError):
            return 1.0

    def set_mark(self, anchor: Optional[dict]) -> None:
        """桩位文字已挪到首页地图实况（2026-12-10），这里只留一个空实现，
        免得主窗那几处 set_mark 调用要分对象判空。"""
        return

    # ---------------------------------------------------------------- 事件
    def _on_btn(self, *_a) -> None:
        m = self.mode()
        self.hint.setText(self.HINTS.get(m, ""))
        self.cfg.setdefault("patrol", {})["mode"] = m
        self._persist()
        self.mode_changed.emit(m)

    def _on_k(self) -> None:
        v = self.k()
        self.ed_k.setText("%.2f" % v)
        hd = self.cfg.setdefault("patrol", {}).setdefault("hold", {})
        hd["k"] = v
        self._persist()
        self.k_changed.emit(v)

    def _persist(self) -> None:
        """模式/系数写回 config.json（读-改-写，不碰别的段）。"""
        from core import config as _c
        fp = getattr(_c, "CONF_FILE", "")
        if not fp or not os.path.exists(fp):
            return
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
        except Exception:
            return
        pa = data.get("patrol")
        if not isinstance(pa, dict):
            pa = {}
        pa["mode"] = self.mode()
        hd = pa.get("hold")
        if not isinstance(hd, dict):
            hd = {}
        hd["k"] = self.k()
        pa["hold"] = hd
        data["patrol"] = pa
        try:
            with open(fp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass


def _mark_text(a: dict) -> str:
    pid = ("P%d" % a["pid"]) if a.get("pid") is not None else "P?"
    return "%s  x=%.0f y=%.0f" % (pid, a["x"], a["y"])


def _fmt_eta(h) -> str:
    """ETA 小时数 → 「1h23m」这种短格式（状态页右侧那 200px 放不下长文本）。"""
    if not h or h <= 0:
        return "-"
    m = int(round(float(h) * 60.0))
    if m < 60:
        return "%dm" % m
    if m < 6000:                      # 100 小时以内给 h+m，再长只给小时
        return "%dh%02dm" % (m // 60, m % 60)
    return "%.0fh" % (m / 60.0)


class _ExpPanel(QWidget):
    """经验统计 7 行小表（2026-12-14）。

    原来挤在状态页 2×6 网格的最后一格里，只能显示 `23.35% +3.40% 11.2%/h`，
    近 5 分效率和 ETA 得悬停才看得到。改版后摆在读数栏下方，直接是一张表 ——
    挂机时扫一眼就全在。宽度不钉死，跟着中栏一起伸缩。

    整块双击 = 清零（`reset()`），换图/换人重测效率时不用重启。
    `Ocr / 读不到 / 丢弃 / 断档` 这些细项仍在 tooltip 里，平时不占行。
    """

    double_clicked = Signal()

    # (键, 行名) —— 顺序就是显示顺序
    ROWS = (("pct", "当前"), ("gain", "本次累计"), ("rate", "总效率"),
            ("hour", "每小时"), ("win", "近5分"), ("eta", "预计升级"),
            ("active", "有效时长"))

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)

        head = QHBoxLayout()
        head.setSpacing(6)
        t = QLabel("经验 EXP")
        t.setStyleSheet("color:#9a9a9a;font-size:11px;")
        head.addWidget(t)
        hint = QLabel("双击清零")
        hint.setStyleSheet("color:#6f6f6f;font-size:10px;")
        head.addWidget(hint)
        head.addStretch(1)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(5)
        self.val: Dict[str, QLabel] = {}
        for r, (k, name) in enumerate(self.ROWS):
            lab = QLabel(name)
            lab.setStyleSheet("color:#777;")
            lab.setFixedWidth(56)
            v = QLabel("-")
            v.setFont(QFont("Consolas", 10))
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            grid.addWidget(lab, r, 0, Qt.AlignVCenter)
            grid.addWidget(v, r, 1, Qt.AlignVCenter)
            self.val[k] = v
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        self.setToolTip("双击清零累计（换图测效率用）")

    def mouseDoubleClickEvent(self, ev) -> None:  # noqa: N802 (Qt 命名)
        self.double_clicked.emit()
        super().mouseDoubleClickEvent(ev)

    def set_state(self, e) -> None:
        """把 `ExpTracker.snapshot()` 填进小表。`e` 为 None/未读到都不抛。"""
        if not e:
            for v in self.val.values():
                v.setText("-")
            return
        pct = e.get("pct")
        if pct is None:
            self.val["pct"].setText("等待读数")
        else:
            self.val["pct"].setText("%.2f%%" % pct)
        gain = float(e.get("gain") or 0.0)
        lu = int(e.get("levelups") or 0)
        self.val["gain"].setText("+%.2f%%%s" % (gain, (" ·升%d" % lu) if lu else ""))
        self.val["rate"].setText("%.1f %%/h" % float(e.get("rate") or 0.0))
        # 「每小时」= 尾部 3600s 滑窗的速率（不是全程平均），挂机看这个更抗卡顿
        self.val["hour"].setText("%.1f %%/h" % float(e.get("hour_rate") or 0.0))
        self.val["win"].setText("%.1f %%/h" % float(e.get("win_rate") or 0.0))
        self.val["eta"].setText(_fmt_eta(e.get("eta_h")))
        self.val["active"].setText("%.0f 分" % (float(e.get("active_s") or 0.0) / 60.0))
        self.setToolTip("EXP %.2f%%（累计 +%.2f%%，升级 %d 次）\n"
                        "总效率 %.2f%%/h · 每小时 %.2f%%/h · 近5分 %.2f%%/h\n"
                        "预计升级 %s\n"
                        "有效刷怪 %.0f 分钟\n"
                        "OCR %d 次 / 读不到 %d / 丢弃 %d / 断档 %d\n"
                        "原始：%s\n双击清零累计"
                        % (float(pct or 0.0), gain, lu,
                           float(e.get("rate") or 0.0),
                           float(e.get("hour_rate") or 0.0),
                           float(e.get("win_rate") or 0.0),
                           _fmt_eta(e.get("eta_h")), float(e.get("active_s") or 0.0) / 60.0,
                           int(e.get("ocr") or 0), int(e.get("miss") or 0),
                           int(e.get("reject") or 0), int(e.get("gap") or 0),
                           e.get("raw") or "-"))


class _KeyGuard(QObject):
    """把游戏键从界面手里拿开（用户 2026-12-02）。

    现象：点过「定点」后键盘焦点留在那个单选按钮上，回游戏按 → 会沿单选组
    走到「全图」；点过「启动」再按空格（跳跃键）会把启动重按一遍。

    做法：应用级事件过滤器，方向键 / 空格 / 回车一律吞掉 —— 控件收不到，等于
    这台键盘对界面不存在。输入框放行，否则定点系数打不进去。
    """

    _BLOCK = (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
              Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter)

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.KeyPress and ev.key() in self._BLOCK:
            if isinstance(obj, (QLineEdit, QPlainTextEdit)):
                return False            # 输入框里方向键移光标、空格输入空格
            return True
        return False


# ---------------------------------------------------------------------- 热键
# 只列功能键：字母数字键游戏里基本都绑了东西，注册上去会把游戏按键吃掉。
_HOTKEY_VK = {
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78,
    "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "pause": 0x13, "scrolllock": 0x91,
}


def _hotkey_vk(name: str) -> int:
    return _HOTKEY_VK.get(str(name or "").strip().lower(), 0)


class _HotkeyThread(QThread):
    """系统级热键（用户 2026-12-02：启动后别动我键盘，我得测试）。

    必须走 `RegisterHotKey`：游戏窗口在前台时 Qt 收不到键盘事件，任何窗口内的
    快捷键都按不到。注册在系统层，和前台是谁无关；副作用是这个键被系统吃掉，
    游戏里也收不到 —— 对 F10 这种本来就没绑功能的键正好。

    注册失败（被别的程序占着）就静默退出，由 `inited` 如实告诉界面，不假装可用。
    """

    fired = Signal(str)
    inited = Signal(bool)

    def __init__(self, keys: dict, parent=None):
        super().__init__(parent)
        self._keys = dict(keys)
        self._stop = threading.Event()
        self._tid = 0

    def run(self) -> None:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                     wintypes.UINT, wintypes.UINT]
        u.RegisterHotKey.restype = wintypes.BOOL
        u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                  wintypes.UINT, wintypes.UINT]
        u.GetMessageW.restype = ctypes.c_int
        self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())

        ids = {}
        for i, (name, vk) in enumerate(self._keys.items(), start=1):
            if vk and u.RegisterHotKey(None, i, 0, int(vk)):
                ids[i] = name
        self.inited.emit(bool(ids))
        if not ids:
            return
        msg = wintypes.MSG()
        while not self._stop.is_set():
            r = u.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if r in (0, -1):
                break
            if msg.message == 0x0312:          # WM_HOTKEY
                name = ids.get(int(msg.wParam))
                if name:
                    self.fired.emit(name)
        for i in list(ids):
            try:
                u.UnregisterHotKey(None, i)
            except Exception:
                pass

    def stop(self) -> None:
        self._stop.set()
        if self._tid:
            try:
                import ctypes
                # GetMessageW 阻塞着，PostThreadMessage(WM_QUIT) 才能把它踢醒
                ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)
            except Exception:
                pass


# ---------------------------------------------------------------------- 模板页
_BLUE_BTN = ("QPushButton{background:#3d8ef0;color:#ffffff;border:0;border-radius:4px;"
             "padding:5px 22px;font-size:12px;}"
             "QPushButton:hover{background:#57a1f5;}"
             "QPushButton:disabled{background:#39414e;color:#78818f;}")


# 放大镜（用户 2026-12-02：不放大看不清，36×20 的牌子靠肉眼对不准像素）
# 6 倍是按「放大镜里能装下整块名字牌」定的：200/6 ≈ 33 源像素宽，牌子 36 宽基本装得下。
_MAG_W, _MAG_H, _MAG_ZOOM = 200, 140, 6.0


def _frame_box(sel: QRect, img_rect: QRect,               fw: int, fh: int) -> Optional[Tuple[int, int, int, int]]:
    """遮罩上的选框（控件逻辑坐标）→ 帧内像素矩形 (x, y, w, h)，越界裁掉。

    帧是按物理像素贴的，换算不能写死「1 逻辑像素 = 1 像素」：屏幕放不下时会等比
    缩（`img_rect` 比帧小），125% 缩放下 dpr 也不是 1。所以一律用 `img_rect` 与
    帧宽高的比例算，多小都不出错。
    """
    if sel is None or sel.isNull() or sel.width() <= 0 or sel.height() <= 0:
        return None
    if img_rect.width() <= 0 or img_rect.height() <= 0:
        return None
    sx = fw / float(img_rect.width())
    sy = fh / float(img_rect.height())
    x0 = int(round((sel.left() - img_rect.left()) * sx))
    y0 = int(round((sel.top() - img_rect.top()) * sy))
    x1 = int(round((sel.right() + 1 - img_rect.left()) * sx))
    y1 = int(round((sel.bottom() + 1 - img_rect.top()) * sy))
    x0, x1 = max(0, min(x0, fw)), max(0, min(x1, fw))
    y0, y1 = max(0, min(y0, fh)), max(0, min(y1, fh))
    if x1 - x0 < 1 or y1 - y0 < 1:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


class _SnipOverlay(QWidget):
    """全屏遮罩 + 在真实画面上手动框选（用户 2026-12-02：不要上传，我自己截）。

    为什么不用 HUD 的预览当底图：预览是按 `VIEW_MAX_W` 等比缩过的，在上面框出来
    的坐标除回缩放比必然带小数误差，而模板判据是**真实像素**，差 1~2px 就掉分
    （见 02 §3.4 的代价函数）。这里贴的是 `ScreenCapture` 抓的原始帧 —— 与视觉
    线程同一条抓屏链路，所以框出来的模板天然与运行时同尺。
    """

    picked = Signal(object)         # QRect；取消时发 None

    def __init__(self, frame: np.ndarray, origin: Tuple[int, int],
                 hint: str = "", parent=None):
        super().__init__(parent)
        self._p0 = self._p1 = None
        self._hint = hint
        h, w = frame.shape[:2]
        src = np.ascontiguousarray(frame)
        qimg = QImage(src.data, w, h, src.strides[0], QImage.Format_BGR888).copy()
        self._pix = QPixmap.fromImage(qimg)

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        scr = QApplication.primaryScreen()
        geo = scr.geometry() if scr is not None else QRect(0, 0, 1280, 720)
        dpr = float(scr.devicePixelRatio()) if scr is not None else 1.0
        self.setGeometry(geo)

        # 客户区在屏幕上的位置是**物理像素**（client_rect 走 SetProcessDPIAware），
        # Qt 这里是逻辑坐标：先除 dpr 再减屏幕原点。
        ox = int(round(origin[0] / dpr)) - geo.x()
        oy = int(round(origin[1] / dpr)) - geo.y()
        dw = max(1, int(round(w / dpr)))
        dh = max(1, int(round(h / dpr)))
        if dw > geo.width() or dh > geo.height():      # 屏幕放不下才等比缩
            s = min(geo.width() / float(dw), geo.height() / float(dh))
            dw, dh = max(1, int(dw * s)), max(1, int(dh * s))
            ox = max(0, (geo.width() - dw) // 2)
            oy = max(0, (geo.height() - dh) // 2)
        self.img_rect = QRect(ox, oy, dw, dh)
        # 放大镜起点就用真实光标，不然遮罩刚弹出要等动一下才出现
        self._mouse: Optional[QPoint] = self.mapFromGlobal(QCursor.pos())

    # ---------------------------------------------------------------- 放大镜
    def _mag_rect(self, pos: Optional[QPoint]) -> Optional[QRect]:
        """放大镜的屏幕矩形：默认在光标右下，贴边就翻到另一侧。"""
        if pos is None or not self.img_rect.contains(pos):
            return None
        x, y = pos.x() + 22, pos.y() + 22
        if x + _MAG_W > self.width():
            x = pos.x() - _MAG_W - 22
        if y + _MAG_H > self.height():
            y = pos.y() - _MAG_H - 22
        return QRect(max(0, min(x, self.width() - _MAG_W)),
                     max(0, min(y, self.height() - _MAG_H)), _MAG_W, _MAG_H)

    def _mag_src(self, pos: QPoint) -> QRect:
        """放大镜取的是帧里哪一块（帧像素坐标，居中在光标上）。"""
        fw, fh = self._pix.width(), self._pix.height()
        iw, ih = max(1, self.img_rect.width()), max(1, self.img_rect.height())
        sx, sy = fw / float(iw), fh / float(ih)      # 一个逻辑像素 = 多少帧像素
        sw = max(1, int(round(_MAG_W / _MAG_ZOOM * sx)))
        sh = max(1, int(round(_MAG_H / _MAG_ZOOM * sy)))
        cx = int(round((pos.x() - self.img_rect.left()) * sx))
        cy = int(round((pos.y() - self.img_rect.top()) * sy))
        x = max(0, min(cx - sw // 2, fw - sw))
        y = max(0, min(cy - sh // 2, fh - sh))
        return QRect(x, y, min(sw, fw), min(sh, fh))

    # ---------------------------------------------------------------- 绘制
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 215))
        p.drawPixmap(self.img_rect, self._pix)
        p.fillRect(self.img_rect, QColor(0, 0, 0, 115))     # 整体压暗，选中区再提亮
        sel = self._sel()
        if sel is not None and sel.width() > 0 and sel.height() > 0:
            src = QRect(
                int(round((sel.left() - self.img_rect.left())
                          * self._pix.width() / float(self.img_rect.width()))),
                int(round((sel.top() - self.img_rect.top())
                          * self._pix.height() / float(self.img_rect.height()))),
                max(1, int(round(sel.width() * self._pix.width()
                                 / float(self.img_rect.width())))),
                max(1, int(round(sel.height() * self._pix.height()
                                 / float(self.img_rect.height())))))
            p.drawPixmap(sel, self._pix, src)
            p.setPen(QPen(QColor(61, 142, 240), 2))
            p.drawRect(sel.adjusted(0, 0, -1, -1))
            # 尺寸贴选框上方；贴着屏幕顶就翻到框内，不然字被切掉
            txt = "%d × %d" % (src.width(), src.height())
            f = p.font()
            f.setPointSize(10)
            f.setBold(True)
            p.setFont(f)
            tw = p.fontMetrics().horizontalAdvance(txt) + 10
            th = p.fontMetrics().height() + 2
            ty = sel.top() - th - 4 if sel.top() - th - 4 >= 0 else sel.top() + 2
            tx = min(max(0, sel.left()), max(0, self.width() - tw))
            p.fillRect(QRect(tx, ty, tw, th), QColor(0, 0, 0, 190))
            p.setPen(QColor(255, 255, 255))
            p.drawText(QRect(tx, ty, tw, th), Qt.AlignCenter, txt)
        else:
            p.setPen(QColor(230, 230, 230))
            p.drawText(self.img_rect.adjusted(8, 8, -8, -8),
                       Qt.AlignLeft | Qt.AlignTop,
                       "拖框选中要当模板的那一块 · Esc 取消\n" + self._hint)

        # 放大镜画最后：永远压在画面和选框之上
        mrect = self._mag_rect(self._mouse)
        if mrect is not None:
            msrc = self._mag_src(self._mouse)
            # 最近邻：框模板要看的是像素块边界，插值糊掉反而对不准
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawPixmap(mrect, self._pix, msrc)
            p.setPen(QPen(QColor(61, 142, 240), 1))
            p.drawRect(mrect.adjusted(0, 0, -1, -1))

            iw = max(1, self.img_rect.width())
            ih = max(1, self.img_rect.height())
            sxr = self._pix.width() / float(iw)
            syr = self._pix.height() / float(ih)
            fx = (self._mouse.x() - self.img_rect.left()) * sxr
            fy = (self._mouse.y() - self.img_rect.top()) * syr
            kx = mrect.width() / float(max(1, msrc.width()))
            ky = mrect.height() / float(max(1, msrc.height()))
            cx = int(round(mrect.left() + (fx - msrc.left()) * kx))
            cy = int(round(mrect.top() + (fy - msrc.top()) * ky))
            cell = max(2, int(round(kx)))
            # 准线用高对比白线：暗红叠在草地/天空上根本看不见（实测 2026-12-02）
            p.setPen(QPen(QColor(255, 255, 255, 200), 1))
            p.drawLine(mrect.left() + 1, cy, mrect.right() - 1, cy)
            p.drawLine(cx, mrect.top() + 1, cx, mrect.bottom() - 1)
            p.setPen(QPen(QColor(255, 40, 40), 2))
            p.drawRect(cx - cell // 2, cy - cell // 2, cell, cell)

            bar = QRect(mrect.left() + 1, mrect.bottom() - 17, mrect.width() - 2, 16)
            p.fillRect(bar, QColor(0, 0, 0, 210))
            f2 = p.font()
            f2.setPointSize(9)
            p.setFont(f2)
            p.setPen(QColor(255, 255, 255))
            p.drawText(bar, Qt.AlignCenter,
                       "%d,%d  %dx" % (int(round(fx)), int(round(fy)),
                                       int(_MAG_ZOOM)))

    def _sel(self) -> Optional[QRect]:
        if self._p0 is None or self._p1 is None:
            return None
        return QRect(self._p0, self._p1).normalized()

    # ---------------------------------------------------------------- 鼠标
    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.RightButton:
            self._finish(None)
            return
        if ev.button() == Qt.LeftButton:
            self._mouse = ev.position().toPoint()
            self._p0 = self._p1 = self._mouse
            self.update()

    def mouseMoveEvent(self, ev) -> None:
        old = self._mag_rect(self._mouse)
        self._mouse = ev.position().toPoint()
        if self._p0 is not None:
            self._p1 = self._mouse
        # 只重绘「旧放大镜 ∪ 新放大镜 ∪ 选框」：全屏 2560×1440 每次整幅重绘
        # 要十几毫秒，跟着鼠标走会明显发涩。
        dirty = QRect(self._mag_rect(self._mouse) or QRect())
        if old is not None:
            dirty = dirty.united(old)
        if self._p0 is not None:
            dirty = dirty.united(QRect(self._p0, self._p1).normalized()
                                 .adjusted(-3, -3, 3, 3))
        self.update(dirty if not dirty.isNull() else self.rect())

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() != Qt.LeftButton or self._p0 is None:
            return
        self._mouse = ev.position().toPoint()
        self._p1 = self._mouse
        self._finish(self._sel())

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self._finish(None)
            return
        super().keyPressEvent(ev)

    def leaveEvent(self, _ev) -> None:
        old = self._mag_rect(self._mouse)
        self._mouse = None
        if old is not None:
            self.update(old)

    def _finish(self, rect: Optional[QRect]) -> None:
        self.picked.emit(rect)
        self.hide()
        self.close()


class TemplatePanel(QWidget):
    """02 §3.1 名字牌 / §4.2 朝向模板：一个槽位一行，看得到现有模板，只能换不能删。

    用户 2026-12-02：模板不再靠「上传裁好的图」，改成点一下直接在游戏画面上框 ——
    抓一帧原始画面 → 全屏遮罩 1:1 贴出来 → 拖框 → 裁那一块。校验与写盘规则
    （尺寸闸门 / 纯色挡 / 同族删旧 / 通知热重载）跟原来一个字没动。
    """

    saved = Signal(str)             # 写盘之后的路径，主窗口据此请求热重载

    SLOTS = (
        ("nametag", "名字牌", "assets/templates/player_nametag.png",
         "只框名字横条（宽高比 ≥1.8）。截取即覆盖旧的。", (400, 120)),
    )

    def __init__(self, cfg: dict, log=None, parent=None, hw_getter=None):
        super().__init__(parent)
        self.cfg = cfg
        self.log = log or (lambda s: None)
        # 游戏窗口句柄可能比面板晚确定（允许先开控制台、后开游戏），所以传 getter
        self._hw_getter = hw_getter or (lambda: 0)
        self._thumb = {}
        self._size = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)

        for kind, title, _rel, tip, _lim in self.SLOTS:
            row = QHBoxLayout()
            row.setSpacing(10)

            lab = QLabel(title)
            lab.setFixedWidth(52)
            lab.setStyleSheet("color:#c8c8c8;font-size:12px;")
            row.addWidget(lab)

            th = QLabel("空")
            th.setFixedSize(72, 44)
            th.setAlignment(Qt.AlignCenter)
            th.setStyleSheet("background:#141414;border:1px solid #3a3a3a;"
                             "color:#666;font-size:10px;")
            th.setToolTip(tip)
            row.addWidget(th)

            sz = QLabel("未设置")
            sz.setStyleSheet("color:#8a8a8a;font-size:11px;")
            sz.setMinimumWidth(96)
            row.addWidget(sz)
            row.addStretch(1)

            up = QPushButton("截取")
            up.setStyleSheet(_BLUE_BTN)
            up.setToolTip("抓一帧游戏画面，在全屏遮罩上拖框选中要当模板的那一块"
                          "（与运行分辨率同尺，旧的自动删除）")
            up.clicked.connect(lambda _=False, k=kind: self._snip(k))
            row.addWidget(up)

            self._thumb[kind] = th
            self._size[kind] = sz
            lay.addLayout(row)

        self.note = QLabel(
            "02 §3.1 / §4.2：点「截取」→ 屏幕变暗 → 在游戏画面上拖框，框到的就是模板。"
            "抓的是原始画面，与运行分辨率同尺；截完下一帧自动生效，旧模板自动删除。")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:#7a7a7a;font-size:11px;")
        lay.addWidget(self.note)
        lay.addStretch(1)

        for kind, _t, _r, _tip, _lim in self.SLOTS:
            self._refresh(kind)

    # ---------------------------------------------------------------- 路径
    def _path(self, kind: str) -> str:
        from core import config as cfgmod
        for k, _t, rel, _tip, _lim in self.SLOTS:
            if k == kind:
                return os.path.join(cfgmod.ROOT, rel)
        raise KeyError(kind)

    # ---------------------------------------------------------------- 显示
    def _refresh(self, kind: str) -> None:
        from core.mobs import imread_any
        p = self._path(kind)
        img = imread_any(p) if os.path.exists(p) else None
        th = self._thumb[kind]
        if img is None:
            th.setPixmap(QPixmap())
            th.setText("空")
            self._size[kind].setText("未设置")
        else:
            bgr = img
            if bgr.ndim == 2:
                bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
            elif bgr.shape[2] == 4:
                bgr = bgr[:, :, :3]
            h, w = bgr.shape[:2]
            s = min(68.0 / w, 40.0 / h)
            tw, thh = max(1, int(w * s)), max(1, int(h * s))
            small = cv2.resize(bgr, (tw, thh),
                               interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR)
            src = np.ascontiguousarray(small)
            qimg = QImage(src.data, tw, thh, src.strides[0], QImage.Format_BGR888).copy()
            th.setText("")
            th.setPixmap(QPixmap.fromImage(qimg))
            self._size[kind].setText("%d×%d" % (w, h))

    # ---------------------------------------------------------------- 截取
    def _snip(self, kind: str) -> None:
        """抓一帧游戏画面 → 全屏遮罩拖框 → 裁下来交给 `_accept`。

        抓的是 `ScreenCapture` 的原始帧（视觉线程同一条链路），所以框出来的模板
        与运行时抓屏同尺 —— 这是模板能不能对上的前提（02 §3.1）。
        走 BitBlt 直读窗口 DC，HUD 挡在游戏前面也照样抓得到，不用先切前台。
        """
        from core import window as win
        hw = int(self._hw_getter() or 0)
        if not hw or not win.is_alive(hw):
            # 允许「先开控制台、后开游戏」：主窗口那会儿还没找到窗口，现场补一次
            kw = (self.cfg.get("window") or {}).get("title_keyword", "北斗")
            hw = int(win.find_by_keyword(kw) or 0)
            if hw:
                r = win.client_rect(hw)
                # 「北斗服务管理器」标题也含关键字，客户区只有 704×471，别抓错窗口
                if not r or r[2] < 800 or r[3] < 600:
                    self.log("[模] 找到的窗口 %r 太小（%s），不是游戏画面"
                             % (win.title_of(hw), r))
                    hw = 0
        if not hw:
            self.log("[模] 找不到游戏窗口：先把游戏开起来，再点「截取」")
            return
        from core.capture import ScreenCapture
        cap = ScreenCapture(hw)
        try:
            frame = cap.grab()
        finally:
            cap.close()
        if frame is None or getattr(frame, "size", 0) == 0:
            self.log("[模] 抓屏失败（游戏最小化 / 被独占），截取取消")
            return
        origin = win.client_rect(hw) or (0, 0, 0, 0)
        name = next(x[1] for x in self.SLOTS if x[0] == kind)
        tip = next(x[3] for x in self.SLOTS if x[0] == kind)
        ov = _SnipOverlay(frame, origin, hint="%s：%s" % (name, tip))

        def done(rect):
            if rect is None:
                self.log("[模] 截取已取消")
                return
            box = _frame_box(rect, ov.img_rect, frame.shape[1], frame.shape[0])
            if box is None:
                self.log("[模] 选框落在游戏画面外（或太小），没动模板，重来一次")
                return
            x, y, w, h = box
            self._accept(kind, frame[y:y + h, x:x + w].copy(),
                         how="截取自 %d,%d" % (x, y))

        ov.picked.connect(done)
        ov.show()
        ov.raise_()
        ov.activateWindow()

    # ---------------------------------------------------------------- 校验与写盘
    def _accept(self, kind: str, img: np.ndarray, how: str = "") -> None:
        """校验 + 写盘。规则来自 02 §3.1 / §4.2，与来源无关（截取 / 以后别的入口共用）。"""
        from core.mobs import imwrite_any
        if img.ndim == 3 and img.shape[2] == 4:
            img = img[:, :, :3]
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        h, w = img.shape[:2]
        lim = next(x[4] for x in self.SLOTS if x[0] == kind)
        name = next(x[1] for x in self.SLOTS if x[0] == kind)
        # 尺寸闸门：整屏截图当模板会一路错到底（文档 §3.1 要求模板与分辨率对应）
        if w > lim[0] or h > lim[1]:
            self.log("[模] %d×%d 太大（%s 上限 %d×%d）：框小一点，只框要当模板的那一块"
                     % (w, h, name, lim[0], lim[1]))
            return
        if w < 8 or h < 8:
            self.log("[模] 太小（%d×%d），至少 8×8" % (w, h))
            return
        sd = float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).std())
        if sd < 8.0:
            self.log("[模] 这块几乎是纯色（std=%.1f），没有可匹配的字形/轮廓" % sd)
            return
        if kind == "nametag" and w / float(h) < 1.8:
            self.log("[模] 提示：名字牌宽高比 %.2f < 1.8，02 §3.1 会按「整块」模式算脚底"
                     "（正常应只框名字横条）" % (w / float(h)))
        p = self._path(kind)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not imwrite_any(p, img):
            self.log("[模] 写盘失败：%s" % p)
            return
        self.log("[模] 已覆盖 %s（%d×%d%s）"
                 % (os.path.basename(p), w, h, ("，" + how) if how else ""))
        self._refresh(kind)
        self.saved.emit(p)


# ---------------------------------------------------------------------- 自动动作
# 主页「自动动作」区。**回血/回蓝已接入逻辑层**（2026-12-12，见 core/hpbar.py 与
# CombatFSM._maybe_potion）：勾选、阈值、按键落进 config 的 action 段后，战斗线程每拍
# 按底部血条读数决定要不要喝。四个「连发」仍然只有界面、不接逻辑。
# 注意改动即时生效：_maybe_potion 每拍现读 `cfg["action"]`，这个面板直接改内存里那份
# `self.cfg`，所以拉阈值/换键不用重启 HUD（改本文件才要重启）。
_KEY_LABEL = {
    "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "ralt": "RAlt", "space": "Space",
    "enter": "Enter", "esc": "Esc", "tab": "Tab", "backspace": "Backspace",
    "delete": "Delete", "insert": "Insert", "home": "Home", "end": "End",
    "pageup": "PageUp", "pagedown": "PageDown", "capslock": "CapsLock",
    "left": "←", "right": "→", "up": "↑", "down": "↓",
    "minus": "-", "equal": "=", "leftbracket": "[", "rightbracket": "]",
    "backslash": "\\", "semicolon": ";", "quote": "'", "comma": ",",
    "period": ".", "slash": "/", "grave": "`",
}
# 游戏内按键设置里**能按出反应**的键，按键盘物理顺序排。
# 2026-12-12 用户先后两次要求「菜单要全」「这几个键都没有」：
#   · 第一批 33 个玫红键帽（绑了功能，键帽下有中文名）；
#   · 第二批是他截图里的六个编辑键（Ins Hm Pup / Del End Pdn）—— 白色键帽 + 红字，
#     设置界面**没标功能名**，但用户明确要求进候选，所以照加（fn 留空 → tooltip 不编造）。
# 第三批（同日，用户说「T U D F J V N 加进去」）：这七个是白色键帽、设置界面没印
# 中文功能名，同样 fn 留空。T/U/D/F/J/V/N 是**没绑功能**的字母键，加它们纯粹是因为
# 用户要把这几个键绑到脚本动作上（脚本侧按键与游戏内绑定无关，只要 Pico 发得出去）。
# 仍不列的：6~0、方向键（用户没提；框可手打，任意 HID 键都能发）。
# (HID 键名, 截图上的功能名)。功能名超 3 字会被下拉框裁掉，完整名字看 tooltip。
_GAME_KEYS = (
    ("esc", "目录"),
    ("grave", "商城"),
    ("1", "对所有人"), ("2", "对组员"), ("3", "对好友"),
    ("4", "对家族"), ("5", "对联盟"),
    ("tab", "菜单"),
    ("q", "任务"), ("w", "大地图"), ("e", "装备窗"), ("r", "好友"), ("t", ""),
    ("y", "组队对话"), ("u", ""), ("i", "道具"), ("o", "找组队"), ("p", "组队"),
    ("leftbracket", "界面"), ("rightbracket", "快捷键"), ("backslash", "键盘设定"),
    ("a", "攻击"), ("s", "能力值"), ("d", ""), ("f", ""),
    ("g", "家族"), ("h", "悄悄话"), ("j", ""), ("k", "技能"),
    ("l", "讯息"), ("semicolon", "勋章"), ("quote", "对话框"),
    ("z", "拣取"), ("x", "坐下"), ("c", "聊天"), ("v", ""),
    ("b", "怪物手册"), ("n", ""), ("m", "小地图"),
    ("shift", "道具"), ("alt", "跳跃（左）"), ("ralt", "跳跃（右）"),
    # 编辑键区（2026-12-12 用户第二次要求）：设置界面只印键名、没有中文功能名，
    # 所以 fn 留空，tooltip 直接说「未标功能」，不替用户编一个。
    ("insert", ""), ("home", ""), ("pageup", ""),
    ("delete", ""), ("end", ""), ("pagedown", ""),
)


def _key_label(k: str) -> str:
    if k in _KEY_LABEL:
        return _KEY_LABEL[k]
    return k.upper() if len(k) == 1 else k


def combo_key(cb: QComboBox) -> str:
    """可输入按键框 → 规范键名。

    **不能直接 `currentData() or currentText()`**（2026-12-10 实测的坑）：
    editable 框里手打一个不在列表里的键时，index 仍停在上一项，
    `currentData()` 会顽固返回**旧键** —— 于是「攻击键手打成 shift，存下来还是 ctrl」。
    判据：当前文本就是选中项的显示名 → 用 itemData（规范名，如 ctrl / Ctrl）；
    对不上 → 用户手打的，以文本为准。
    """
    txt = cb.currentText().strip().lower()
    data = str(cb.currentData() or "").lower()
    if not txt:
        return data
    return data if txt == _key_label(data).lower() else txt


def apply_key(cb: QComboBox, key) -> None:
    """把键名灌进可输入按键框（构造时的默认值 和 config 载入 共用这一份）。

    三种情况必须分开处理，少一种就会显示错：
      · 列表里有这个名字  → 选中它（`findData`，itemData 是真正的键名）
      · 有值但不在列表里  → 手打过的键，直接写文本（不能硬塞进列表）
      · 空                → 回到「未选」（index=-1 + placeholder），
                            不能停在列表第一项，那看着像已经配好了
    """
    k = str(key or "").strip().lower()
    i = cb.findData(k) if k else -1
    if i >= 0:
        cb.setCurrentIndex(i)
        return
    if k:
        # 用显示名而不是小写原名：`_key_label` 会把 "ctrl"/"pageup"/"leftbracket"
        # 变成 "Ctrl"/"PageUp"/"["。否则删掉某条候选后，默认值会突然显示成小写
        # "ctrl"，看着像手打坏了。手打进来的键也走这里，显示同样规范化。
        # combo_key 回读不受影响：它对「文本≠选中项显示名」的情况一律按文本取值，
        # "Ctrl".lower() == "ctrl" ✓。
        cb.setCurrentText(_key_label(k))
        return
    cb.setCurrentIndex(-1)
    le = cb.lineEdit()
    if le is not None:
        le.setPlaceholderText("选键")


def patch_config(section: str, value, log=None) -> dict:
    """读-改-写 `config.json` 的一段，**不碰别的段**，返回合并后的这一段。

    为什么不直接 `config.save(cfg)`：那会把 DEFAULTS 里几百个默认值全铺进
    config.json，用户手改的那几行就被埋了（现在文件里只留真正覆盖过的键）。
    所以要读写文件本身，只替换目标段；`section` 内部是 dict 时按 key 合并，
    免得把同一段里别人写的字段抹掉。
    """
    from core import config as _c
    fp = getattr(_c, "CONF_FILE", "")
    data = {}
    if fp and os.path.exists(fp):
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
        except Exception:
            data = {}
    old = data.get(section)
    if isinstance(old, dict) and isinstance(value, dict):
        merged = dict(old)
        merged.update(value)
    else:
        merged = value
    data[section] = merged
    if fp:
        try:
            with open(fp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            if log:
                log("[配置] 写 %s 失败：%s" % (section, e))
    return merged


def make_key_combo(default: str = "") -> QComboBox:
    """可输入 + 下拉的按键框。下拉候选 = `_GAME_KEYS`（游戏按键设置里列出的键，只显示键名）；
    仍允许手打输入其它键 —— 只要在 `core.input_driver.HID` 里，Pico 就发得出去。"""
    from core.input_driver import HID
    cb = QComboBox()
    cb.setEditable(True)
    cb.setInsertPolicy(QComboBox.NoInsert)      # 输入不会自动加一条脏候选
    cb.setFont(QFont("Consolas", 9))
    # 死宽 80：最长的一个键名是「Shift」(60px)，文字区 57 —— 只差 3px，看不出来；
    # 不能只给上限 —— sizeHint 跟着当前选中项变，框宽会自己抖
    cb.setFixedWidth(80)
    # 弹出高度 = 候选总数（Qt 默认只弹 10 项）。踩过两次坑：
    #   · 2026-12-12 第一次：「A＝攻击」排第 20 位，默认 10 项时折在下面，用户点开
    #     看不见就说「A 没加进去」——那是候选里有、藏起来了；
    #   · 同一天第二次：六个编辑键排在 36~41 位，maxVisible=20 时又在第二屏，
    #     用户再报一次「这几个键都没有」。
    # 所以不再猜一个「够用」的数字，直接全展开；真超出屏幕高度时 Qt 会自己截断
    # 并给滚动条 —— 滚动条本身就是「还有内容」的提示，不会再被误判成没加。
    cb.setMaxVisibleItems(len(_GAME_KEYS))
    for k, fn in _GAME_KEYS:
        if k not in HID:                        # 截图里有、Pico 发不出去的键直接跳过
            continue
        cb.addItem(_key_label(k), k)            # 只写键名，功能名不放列表里
        cb.setItemData(cb.count() - 1,
                       ("游戏内：%s" % fn) if fn else "设置界面未标功能（仍可发给游戏）",
                       Qt.ToolTipRole)
    cb.setToolTip("候选＝游戏按键设置里列出的全部键（Esc ` 1~5 Tab QWERTYUIOP[]\\ "
                  "ASDFGHJKL;' ZXCVBNM Shift Alt RAlt Insert Home PageUp Delete End "
                  "PageDown），也可以直接打字输入其它键")
    # 预选和 config 载入走同一份实现（见 apply_key）：默认值不在列表里也能显示，
    # 没给默认就留「选键」占位，不预选第一项免得看着像已配好。
    apply_key(cb, default)
    comp = cb.completer()
    if comp is not None:                        # 「输几个字母就能匹配全键盘」
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
    return cb


def make_skill_combo(cfg: Optional[dict] = None) -> QComboBox:
    """技能框：输入匹配 + 下拉，itemData 存技能ID，列表里只显示技能名。

    列表来自 assets/skills.json（tools/build_skills.py 落库）：
    置顶两条通用项「近战 / 远程」，其余 17 个是解包 `lt/rb` 判定框换算的画面 px。
    选中**只决定攻击盒尺寸**（02 §6.1 的 reach_x / reach_y 真实来源），
    不改变任何按键 —— 按键仍是「攻击」那一栏，你在游戏里把那个键绑成这个技能。
    留空 = 用近战（95/60/20）。
    """
    from core import skills as _sk
    cb = QComboBox()
    cb.setEditable(True)
    cb.setInsertPolicy(QComboBox.NoInsert)      # 手打不会往列表里塞脏项
    cb.setFont(QFont("Microsoft YaHei", 9))
    cb.setFixedWidth(80)                        # 与键框同宽，不撑布局
    try:
        rows = _sk.list_all(cfg)
    except Exception:
        rows = []
    for sid, name, _job, tip in rows:
        cb.addItem(name, sid)
        cb.setItemData(cb.count() - 1, tip, Qt.ToolTipRole)
    cb.setCurrentIndex(-1)
    le = cb.lineEdit()
    if le is not None:
        le.setPlaceholderText("选技能")
    comp = cb.completer()
    if comp is not None:                        # 打「冰」或拼音都能过滤
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
    cb.setToolTip("选中技能只用来算攻击盒大小（前 / 上 / 下 / 后，画面 px），不改变按键；\n"
                  "按键仍是左边「攻击」那一栏。留空 = 近战 95px。\n"
                  "数值来自解包判定框 lt/rb，tools/build_skills.py 生成 assets/skills.json")
    return cb


class AutoActionPanel(QWidget):
    """05 §2 之外的补给/连发动作：回血/回蓝已接逻辑，连发未接。"""

    skill_changed = Signal(str)      # 选中的技能ID（空 = 未选）

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(6)
        t = QLabel("自动动作")
        t.setStyleSheet("color:#9a9a9a;font-size:11px;")
        head.addWidget(t)
        hint = QLabel("回血回蓝已接入 · 连发未接")
        hint.setStyleSheet("color:#6f6f6f;font-size:10px;")
        head.addWidget(hint)
        head.addStretch(1)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        self.chk: Dict[str, QCheckBox] = {}
        self.val: Dict[str, object] = {}
        self.key: Dict[str, QComboBox] = {}
        self.fixed: Dict[str, QComboBox] = {}
        # 载入配置期间要把「控件变动 → 保存」这条线掐掉，否则灌回时会
        # 立刻反手写一次盘（还会把 setCurrentIndex(-1) 的空值写进去）。
        self._loading = False
        self._on_change = None

        # 左列：常驻动作键（不带勾选，一直生效）。默认按游戏里现有绑定给
        for row, (k, name, dkey) in enumerate((("atk", "攻击", "ctrl"),
                                              ("jump", "跳跃", "alt"),
                                              ("dash", "闪现", ""))):
            lab = QLabel(name)
            lab.setStyleSheet("color:#777;")
            lab.setFixedWidth(24)
            grid.addWidget(lab, row, 0)
            cb = make_key_combo(dkey)
            grid.addWidget(cb, row, 1)
            self.fixed[k] = cb
        # 第 4 行：技能。**只用来算攻击盒大小，不改按键** —— 按键仍是「攻击」那一栏，
        # 你在游戏里把那个键绑成这个技能即可。宽度跟键框一致 80px（不撑布局），
        # 5 个字的名字会被截断，靠 tooltip + 输入匹配补。
        lab = QLabel("技能")
        lab.setStyleSheet("color:#777;")
        lab.setFixedWidth(24)
        grid.addWidget(lab, 3, 0)
        self.skill = make_skill_combo()
        # 连 currentTextChanged 而不是 currentIndexChanged：技能框也是 editable，
        # 手打一个技能全名时 index 不动、索引信号不发 → 手打永远不生效（2026-12-10）。
        # 只在ID真的变了才 emit，否则每敲一个字符都会打一行 [技] 日志 + 触发保存。
        self._emitted_sid = ""
        self.skill.currentTextChanged.connect(self._on_skill_text)
        grid.addWidget(self.skill, 3, 1)
        grid.setColumnMinimumWidth(2, 8)        # 左列与右列之间的竖缝

        # (键, 行名, 类型, 默认值, 默认按键)
        # 回血/回蓝 = 10% 步进的下拉（不要 SPinBox 的上下箭头）；
        # 自动按键 = 直接输入秒数（同样不要上下箭头）
        specs = (
            ("hp", "自动回血", "pct", 70, "3"),
            ("mp", "自动回蓝", "pct", 50, "4"),
            ("rapid1", "自动按键1", "sec", 1.0, "ctrl"),
            ("rapid2", "自动按键2", "sec", 1.0, ""),
            ("rapid3", "自动按键3", "sec", 1.0, ""),
            ("rapid4", "自动按键4", "sec", 1.0, ""),
        )
        W_VAL = 66          # 值框统一宽：「70%」下拉的文字区要 36px，62 会裁 2px
        for row, (k, name, kind, dv, dkey) in enumerate(specs):
            chk = QCheckBox(name)
            chk.setMinimumWidth(70)
            grid.addWidget(chk, row, 3)
            self.chk[k] = chk

            if kind == "pct":
                cbv = QComboBox()
                cbv.setEditable(False)
                cbv.setFont(QFont("Consolas", 9))
                for p in range(10, 100, 10):
                    cbv.addItem("%d%%" % p, p)
                cbv.setCurrentIndex(max(0, cbv.findData(dv)))
                cbv.setFixedWidth(W_VAL)
                cbv.setToolTip("阈值：血/蓝低于这个百分比就补，10%~90% 每 10% 一档")
                grid.addWidget(cbv, row, 4)
                self.val[k] = cbv
            else:
                # 直接输入秒数（QLineEdit 没有上下箭头），合法范围 0.1~600 秒
                ed = QLineEdit()
                ed.setFont(QFont("Consolas", 9))
                ed.setFixedWidth(W_VAL - 14)
                ed.setText("%.1f" % dv)
                ed.setValidator(QDoubleValidator(0.1, 600.0, 2, ed))
                ed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                ed.setToolTip("按键间隔（秒）：直接输入，如 0.5 / 1 / 12 / 60")
                grid.addWidget(ed, row, 4)
                u = QLabel("秒")
                u.setStyleSheet("color:#888;")
                u.setFixedWidth(10)
                grid.addWidget(u, row, 5)
                self.val[k] = ed

            cb = make_key_combo(dkey)
            grid.addWidget(cb, row, 6)
            self.key[k] = cb

        grid.setVerticalSpacing(6)
        lay.addLayout(grid)
        lay.addStretch(1)

    def skill_id(self) -> str:
        """当前技能框 → 技能ID。

        按**文本**在列表里反查：下拉点选和手打全名都能命中。不能读 currentData
        （editable 框手打时 index 停在上一项，会把上一个技能报上去）。
        """
        txt = self.skill.currentText().strip()
        for i in range(self.skill.count()):
            if self.skill.itemText(i) == txt:
                return str(self.skill.itemData(i) or "")
        return ""

    def _on_skill_text(self, _txt: str = "") -> None:
        sid = self.skill_id()
        if sid == self._emitted_sid:
            return
        self._emitted_sid = sid
        self.skill_changed.emit(sid)

    def load_state(self, d: Optional[dict] = None, skill_id: str = "") -> None:
        """把 config 里的 `action` 段灌回控件（用户 2026-12-10：每次开脚本都要重填）。

        `skill_id` 单独传：技能是**攻击盒几何**的唯一真值，存在 `skills.active`
        段（不是 action 段），这里只负责把下拉框摆到那一项上，不复制一份。
        **必须在连 skill_changed / wire_change 之前调用**，否则 setCurrentIndex
        会立刻回调出去（构造期 self.log 还没建出来，会 AttributeError）。
        """
        d = d or {}
        self._loading = True
        try:
            fixed = d.get("fixed") or {}
            for k, cb in self.fixed.items():
                apply_key(cb, fixed.get(k))

            if skill_id:
                i = self.skill.findData(str(skill_id))
                if i >= 0:
                    self.skill.setCurrentIndex(i)

            for k in self.chk:
                item = d.get(k) or {}
                self.chk[k].setChecked(bool(item.get("on")))
                v = item.get("value")
                w = self.val[k]
                if isinstance(w, QComboBox):
                    if v is not None:
                        i = w.findData(int(round(float(v))))
                        if i >= 0:
                            w.setCurrentIndex(i)
                elif v is not None:
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        fv = 0.0
                    # 0 是「输入框被清空」的上报值，不是合法间隔（validator 0.1~600），
                    # 载入时跳过，保留构造时的默认值。
                    if fv > 0:
                        w.setText("%.1f" % fv)
                apply_key(self.key[k], item.get("key"))
        finally:
            self._loading = False
        # 载入后的技能就是「已发出」的基准值，否则第一次文本变化会白发一次信号
        self._emitted_sid = self.skill_id()

    def wire_change(self, cb) -> None:
        """任何控件一动就回调 `cb`（由主窗做 400ms 防抖后落盘）。

        可输入按键框必须连 `currentTextChanged` 而不是只连 `currentIndexChanged`：
        `setEditable(True)` 下手打一个不在列表里的键，索引根本不变，
        只连索引的话自定义键永远存不下来（用户 2026-12-10 点出的坑）。
        """
        self._on_change = cb
        for cbx in self.fixed.values():
            cbx.currentTextChanged.connect(self._notify)
        for k in self.chk:
            self.chk[k].toggled.connect(self._notify)
            w = self.val[k]
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(self._notify)
            else:
                w.textChanged.connect(self._notify)
            self.key[k].currentTextChanged.connect(self._notify)

    def _notify(self, *_a) -> None:
        if self._loading or self._on_change is None:
            return
        self._on_change()

    def state(self) -> Dict[str, dict]:
        """给以后接逻辑用：{'hp': {'on': True, 'value': 70.0, 'key': '3'}, ...
        'fixed': {'atk': 'ctrl', 'jump': 'alt', 'dash': ''}}"""
        out = {}
        for k in self.chk:
            w = self.val[k]
            if isinstance(w, QComboBox):
                v = float(w.currentData())
            else:
                try:
                    v = float(w.text().strip())
                except ValueError:
                    v = 0.0                 # 输入框被清空时按 0 上报，接逻辑时必须判掉
            out[k] = {"on": self.chk[k].isChecked(),
                      "value": v,
                      "key": combo_key(self.key[k])}
        out["fixed"] = {k: combo_key(cb) for k, cb in self.fixed.items()}
        out["skill"] = self.skill_id()
        return out


class VisionWorker(QThread):
    """只读视觉线程。产出：标注好的画面 + 一份状态字典 + 换图时的一次地图信息。"""

    frame_ready = Signal(object, object)
    log_line = Signal(str)
    map_ready = Signal(object)

    def __init__(self, cfg: dict, hw: int, mapid: Optional[int] = None,
                 resolver=None, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.hw = hw
        self.init_mapid = mapid
        self.resolver = resolver          # 主线程预热好的 MapResolver（子线程只调用）
        self._stop = False
        self._fps = 0.0
        self.pg = None
        self.topo = None
        self.md = None

    def stop(self) -> None:
        self._stop = True

    def _log(self, s: str) -> None:
        self.log_line.emit(s)

    # ------------------------------------------------------------------ 主循环
    def run(self) -> None:  # noqa: C901
        from core.capture import ScreenCapture
        from core.detectworker import DetectWorker
        from core.mainview import MainViewDetector
        from core.mapdata import load as load_map
        from core.mapresolver import MapResolver
        from core.minimap import MinimapTracker
        from core.platformgraph import PlatformGraph
        from core.topology import TopologyGraph
        from core.tracker import MobTracker
        from core.worldcoord import WorldCoord
        from core.yolo_matcher import YoloMatcher

        cfg = self.cfg
        crop = (cfg.get("capture") or {}).get("crop")
        cap = ScreenCapture(self.hw, crop=tuple(crop) if crop else None)
        self.mv = MainViewDetector(cfg, hwnd=self.hw)   # 挂到 self：模板页保存后要能 request_reload()
        # 预览必须和实战用同一个检测后端，否则「预览里框对得上、实战却框乱」这种偏差查不出来
        try:
            matcher = YoloMatcher(cfg)
            self._log("[启] 预览检测后端 YOLO：%s" % matcher.info())
        except Exception as e:
            self._log("[启] YOLO 后端初始化失败，预览停止：%s" % e)
            return
        worker = DetectWorker(matcher)
        tracker = MobTracker(cfg)
        mm = MinimapTracker(cfg)
        resolver = self.resolver or MapResolver(cfg, log=self._log)
        self._log("[启] 人物 %s" % self.mv.info())

        md = None
        wc = None
        cur_map: Optional[int] = None
        # 本图会刷的怪种（地图数据 life，只读 id）。None = 地图还没认出/数据没有 life。
        map_mobs: Optional[set] = None
        mob_logged = False

        def switch_map(mid: int, why: str) -> None:
            """01 §地图切换重置：换图必须清缓存重载，否则旧图窗口尺寸污染新图。"""
            nonlocal md, wc, cur_map, map_mobs, mob_logged
            try:
                m = load_map(mid)
                if m is None:
                    self._log("[图] 地图 %d 数据缺失，世界坐标停用" % mid)
                    md, wc, cur_map = None, None, None
                    map_mobs = None
                    self.md, self.pg, self.topo = None, None, None
                    self.map_ready.emit({"mapid": None})
                    return
                pg = PlatformGraph(m, cfg)
                wc = WorldCoord(m, cfg)
                md = m
                cur_map = mid
                map_mobs = set(m.mob_ids()) or None
                mob_logged = False
                mm.reset()
                # 03 §8.2：切图前提交、切图后才有结果的检测批次必须丢；
                # 01 §地图切换重置：旧图轨迹（坐标属于旧画面）也一并清掉
                worker.invalidate(why)
                tracker.reset()
                self._log("[图] %s 载入 %d %s：世界 %dx%d 平台 %d 怪种 %d"
                          % (why, mid, m.name, int(m.world_w), int(m.world_h),
                             len(pg.platforms), len(map_mobs or ())))
                # 拓扑在视觉线程建一次（每图一次，不在每帧里做），供平台页检查闭环
                topo = None
                try:
                    t0 = time.perf_counter()
                    topo = TopologyGraph.of(pg, cfg)
                    self._log("[图] 拓扑 %d 边（%.0f ms）"
                              % (len(topo.edges), (time.perf_counter() - t0) * 1000))
                except Exception as e:
                    self._log("[图] 拓扑构建失败（%s），平台页只能勾选不能闭环检查" % e)
                self.md, self.pg, self.topo = m, pg, topo
                self.map_ready.emit({"mapid": mid, "name": m.name, "md": m,
                                     "pg": pg, "topo": topo})
            except Exception as e:
                self._log("[图] %d 载入失败（%s）" % (mid, e))
                md, wc, cur_map = None, None, None
                map_mobs = None
                self.md, self.pg, self.topo = None, None, None
                self.map_ready.emit({"mapid": None})

        if self.init_mapid:
            switch_map(int(self.init_mapid), "手工指定")
            resolver.force(int(self.init_mapid))

        cnt = 0
        t_fps = time.perf_counter()
        last_emit = 0.0
        t_start = time.perf_counter()
        # 预览循环同样受 capture.fps 约束（与实战 VisionEngine._loop 口径一致）
        from core.engine import frame_limiter
        _limit = frame_limiter(cfg)

        while not self._stop:
            _limit()
            frame = cap.grab()
            if frame is None:
                time.sleep(0.05)
                continue
            t = time.perf_counter()

            try:
                res = self.mv.detect(frame, now=t)
            except Exception as e:
                self._log("[视] 人物识别异常: %s" % e)
                time.sleep(0.05)
                continue
            if getattr(self.mv, "last_reload", ""):
                self._log("[模] " + self.mv.last_reload)
                self.mv.last_reload = ""
            for _w in self.mv.pop_warnings():
                self._log(_w)

            mmres = None
            wpos = None
            try:
                mmres = mm.update(frame, now=t)
            except Exception as e:
                self._log("[视] 小地图异常: %s" % e)

            # 地图识别（非阻塞：OCR 在它自己的线程里，200~240ms 一次）
            try:
                resolver.submit(frame, (mmres.inner_box if mmres else None), now=t)
            except Exception as e:
                self._log("[图] 提交异常: %s" % e)
            rid = resolver.mapid
            if rid is not None and rid != cur_map:
                switch_map(rid, "OCR 识别")

            if wc is not None and mmres is not None:
                try:
                    wpos = wc.solve(mmres, frame=frame, now=t)
                except Exception as e:
                    self._log("[视] 世界坐标异常: %s" % e)

            # 怪物：只扫本图会刷的怪种。地图没认出来（刚登录/刚切图）就不扫，
            # 等 OCR 认定后下一帧自动开始。这段空窗现在只有 ~1s（指纹判据修好后），
            # 不值得用全库去兜 —— 全库 120 只 587ms/次会把视觉线程拖死。
            try:
                if cur_map is None:
                    pass
                else:
                    ids = map_mobs        # None = 本图数据没有 life，退回全库
                    worker.submit(frame, t, mob_ids=ids)
                    dr = worker.poll()
                    if dr is not None and not dr.error:
                        # 预览也要滤「玩家自己被检成怪」（2026-12-11）：口径与实战
                        # 线程共用 strip_self_dets，否则预览里还画着一个套在主角
                        # 身上的怪框，看起来像没修好。
                        from core.engine import strip_self_dets
                        _pb = (getattr(res, "player_bbox", None)
                               if getattr(res, "player_found", False) else None)
                        _dets, _ = strip_self_dets(dr.detections, _pb)
                        tracker.step(_dets, ts=dr.ts,
                                     full_scan=(ids is None), out_ts=t)
                        if not mob_logged and _dets:
                            mob_logged = True
                            self._log("[怪] 本图 %d 种%s → 命中 %d 只 / %.0fms"
                                      % (len(ids or ()),
                                         "" if ids else "（无怪种数据，扫全库）",
                                         len(_dets), dr.total_ms))
                    else:
                        # 无新检测的帧也把框推到此刻（同 engine，防框一格一格跳）
                        tracker.extrapolate(t)
            except Exception as e:
                self._log("[视] 怪物检测异常: %s" % e)

            cnt += 1
            if t - t_fps >= 1.0:
                self._fps = cnt / max(1e-3, t - t_fps)
                cnt, t_fps = 0, t

            now = time.perf_counter()
            if now - last_emit >= 1.0 / EMIT_FPS:
                last_emit = now
                img = self._annotate(frame, res, tracker.tracks, mmres, wpos)
                # 原始像素直接送主线程，缩放统一由 _paint_view 按控件实际宽度做
                state = {
                    "fps": self._fps,
                    "uptime": now - t_start,
                    "mapid": cur_map,
                    "mapname": (md.name if md is not None else ""),
                    "maphow": resolver.how,
                    "ocrstat": dict(resolver.stats),
                    "platform": (wpos.platform_id if wpos is not None else None),
                    "wpos": ((wpos.x, wpos.y) if (wpos is not None and wpos.confident) else None),
                    "found": res.player_found,
                    "player": res.player_pos,
                    "facing": res.facing_direction,
                    "score": res.template_score,
                    "votes": res.votes,
                    "color": res.color_ratio,
                    "mobs": len(tracker.tracks),
                    "proc": res.proc_time_ms,
                    "snap": (getattr(wpos, "snap", None) if wpos is not None else None),
                    "snap_dy": (getattr(wpos, "snap_dy", None) if wpos is not None else None),
                    # 黄点高出脚底的世界像素：缩略图画点要补它（见 MapPeek.set_state）
                    "bias": (float(getattr(wpos, "bias_world", 0.0) or 0.0)
                             if wpos is not None else 0.0),
                }
                self.frame_ready.emit(img, state)

        resolver.close()
        try:
            worker.stop()
        except Exception:
            pass
        self._log("[停] 视觉线程结束")

    # ------------------------------------------------------------------ 画标注
    def _annotate(self, frame, res, tracks, mmres, wpos) -> np.ndarray:
        return annotate_frame(frame, res, tracks, mmres, wpos)


# ---------------------------------------------------------------------- 主窗口
class HudWindow(QMainWindow):
    # 引擎日志来自视觉/战斗线程，必须走 Signal 排队回主线程，直接改控件会崩
    sig_log = Signal(str)
    # 落盘路径；自测在构造前覆盖成临时文件，免得污染实跑记录
    RUN_LOG_PATH: Optional[str] = None

    def __init__(self, cfg: dict, hw: int, mapid: Optional[int] = None,
                 resolver=None, win_title: Optional[str] = None):
        super().__init__()
        # 窗口标题由启动器给（随机化的伪装名）；直接跑 hud.py 时退回中性文案，
        # 不再写项目名 —— 标题是进程枚举里最先被看到的东西。
        self._win_title = win_title or "设置"
        self.cfg = cfg
        self.hw = hw
        self.mapid = mapid
        self.worker: Optional[VisionWorker] = None
        self._alive = False                  # False = 没在跑：收尾后不再接受线程回调
        self.eng = None                      # 战斗模式下的 core.engine.CombatEngine
        self._eng_thread: Optional[threading.Thread] = None
        self._eng_stop = threading.Event()
        self._poll: Optional[QTimer] = None
        self._hk: Optional[_HotkeyThread] = None
        # 测谎自动暂停：看到提示图就冻结按键，等测谎结束后自动恢复打怪
        self._lie_hold = False               # True = 正在等测谎结束
        self._lie_manual = False             # 用户手动恢复过 → 本局不再自动暂停
        self._lie_next_t = 0.0               # 下一次检测时刻（5Hz 节流）
        self._lie_deadline = 0.0             # 等测谎结束的兜底时刻
        self._lie_score = 0.0                # 最近一次匹配分，日志里好对账
        # 测谎结束自动存回放（2026-12-14）：Alt+F10 只能发一次。_poll_lie 是 5Hz，
        # 一局如果同时撞上「桥接 END」和「确认框」两条出口，会连发两次把录屏软件的
        # 回放存成两段。这里用进行中标记卡住，定时器到点自己清。
        self._replay_pending = False
        # 进入接管时桥接收到的 end 序号快照（2026-12-13）。Bridge 的 `n_end` 只增
        # 不减，记快照就不会被「上一局的旧 end」骗到 —— 那会让接管刚开始就立刻恢复。
        self._lie_bridge_seq = 0
        self._lie_geom = None                # liebridge.ClientGeometry（判前台用，懒建）
        self._lie_fg_warn = 0.0              # 「框在但没前台」日志节流
        # 内嵌桥接：打开控制台就把测谎链路拉起来（用户 2026-12-10）
        self._driver = None                  # 打怪与测谎共用的 InputDriver（提前打开 COM5）
        self._bridge = None                  # core.liebridge.Bridge 实例
        self._lie_watcher = None             # 桥接的确认框检测（负责按 ESC）
        self._lie_wait: Optional[QTimer] = None    # 盯 UnityMonitor 连没连上（1s/10s）
        self._lie_linked = False             # 上一次看到的连接状态（只在翻转时打日志）
        # 「关了再开」必须能用（用户 2026-12-11）：旧进程 closeEvent 收尾时 24910
        # 还会占 0.3~2s，新进程 200ms 就检查会撞上。所以被占不是放弃、是重试，
        # 上限 5s（10 次 × 0.5s）。_boot_t0=0 表示没在等；_closing 撤销排队中的重试。
        self._boot_t0 = 0.0
        self._closing = False
        self._boot_slow = False              # 5s 后用尽 → 转每 5s 一次的慢速轮询（不放弃）
        self._boot_why = ""                  # 最近一次没收起来的原因（闸门用它，别说笼统话）
        self._probe_port = ""                # auto_detect 扫到的端口，重试时复用（否则每次 1.5s）
        self._view_img = None                # 最近一帧（原始像素），贴图时按控件尺寸缩放
        self._cur_map: Optional[int] = None
        self._combat_map: Optional[int] = None
        self._mark: Optional[dict] = None      # 当前地图的定点桩位（世界坐标）
        self._plan_mapid: int = 0              # 上次生成计划用的 mapid（认图后好补）
        self._auto_pending: Optional[int] = None   # 自动接管的待定 mapid（1.5s 内换图即作废）
        # 界面日志同时落盘：以前只写控件，出问题现场什么都没留下（用户 2026-12-02）
        # RUN_LOG_PATH 可被自测覆盖：probe_ui 跑一次就往真实 run.log 里灌假地图，
        # 排查实跑记录时全是噪声，所以允许在**构造前**改类属性。
        _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._run_log = (type(self).RUN_LOG_PATH
                         or os.path.join(_root, "logs", "run.log"))
        try:
            os.makedirs(os.path.dirname(self._run_log), exist_ok=True)
            if (os.path.exists(self._run_log)
                    and os.path.getsize(self._run_log) > 3 * 1024 * 1024):
                os.replace(self._run_log, self._run_log + ".1")
        except Exception:
            pass
        # 战斗类日志静音开关（用户 2026-12-11）：默认关，config.json 的
        # log.battle 改 true 全回来。静音只挡输出，不影响任何判定。
        self._log_battle = bool((self.cfg.get("log") or {}).get("battle", False))

        self.setWindowTitle(self._win_title)
        # 用户 2026-12-02 解除钉死：原来 720×750 是按截图量的死尺寸，现在给出
        # 最小预算 + 初始尺寸，可以拉大（屏幕逻辑 2048×1100，够用）。
        # 下限卡住的是「tabs 272 + 地图 250 + 日志 72 之后还剩得下预览窗」。
        self.setMinimumSize(WIN_MIN_W, WIN_MIN_H)
        self.resize(WIN_W, WIN_H)

        # 打开控制台就把测谎链路拉起来（用户 2026-12-10：不用等点「启动」）。
        # 延 200ms 是为了让窗口先画出来 —— 开串口 + 握手有 0.2~0.5s 阻塞，
        # 摆在构造函数里会让双击到出窗口之间有一段无响应的空窗。
        QTimer.singleShot(200, self._bootstrap_bridge)

        root = QWidget()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        self.title = QLabel("未启动")
        f = QFont()
        f.setPointSize(11)
        f.setBold(True)
        self.title.setFont(f)
        head.addWidget(self.title)
        head.addStretch(1)
        self.btn_start = QPushButton("启动（未就绪）")
        # 默认灰着：桥接/串口/测谎任一没就绪就不许启动（2026-12-11 用户要求）。
        # 200ms 后 `_bootstrap_bridge` 跑起来会按实测状态重算（`_refresh_start_gate`）。
        self.btn_start.setEnabled(False)
        self.btn_start.setToolTip("正在建立测谎链路…")
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setEnabled(False)
        head.addWidget(self.btn_start)
        head.addWidget(self.btn_stop)
        lay.addLayout(head)

        # 预览图放在页签下方、横跨整个宽度：页签只是「页面选择」，不该占预览的宽度
        self.view = QLabel("等待启动")
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(VIEW_MIN_W, 180)
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.view.setStyleSheet("background:#1b1b1b;color:#888;border:1px solid #333;")

        self.tabs = QTabWidget()
        self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.tabs.setMaximumHeight(TAB_H)

        # --- 状态页（00 §1 调试仪表盘）：三栏 = 动作 / 核心读数 / 经验
        # 2026-12-14 用户拍板改版：原来左边 12 格调试读数只留 6 项核心
        # （地图/平台/朝向/状态/怪物/帧率），动作面板从最右挪到最左，
        # 经验单独抽成右侧 6 行小表 —— 挂机时不用悬停就能看全。
        page_state = QWidget()
        hstate = QHBoxLayout(page_state)
        hstate.setContentsMargins(6, 6, 6, 6)
        hstate.setSpacing(12)

        # 左：自动动作（回血 / 回蓝 已接逻辑；4 个连发仍只有界面）
        self.auto = AutoActionPanel()
        # 灌回配置必须在连信号**之前**：构造期 self.log 还没建出来，
        # setCurrentIndex 会立刻回调 _on_skill_changed → AttributeError。
        # action 段存按键/回血回蓝/连发；技能走 skills.active（只灌下拉，不复制值）。
        self.auto.load_state(self.cfg.get("action") or {},
                             skill_id=str((self.cfg.get("skills") or {}).get("active") or ""))
        self.auto.skill_changed.connect(self._on_skill_changed)
        self.auto.wire_change(self._on_action_changed)
        # 宽度钉死 sizeHint：默认 Preferred 在窗口变窄时会被压缩到 minimumSizeHint
        # （实测 900 宽时只剩 202px，键框全挤在一起），而它里面有 7 列控件，压了就废。
        # 要压就压中间的读数区（值列有 Ignored 策略，可以收）。
        self.auto.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        hstate.addWidget(self.auto, 0)

        # 中：核心读数（2 列 × 2 行）在上，经验 7 行小表在下 —— 同一个竖列。
        # 2026-12-14 用户拍板再砍两项：「地图」「状态」不要了。
        # 地图在首页「地图实况」里本来就有，识别日志在 logs/run.log；
        # 状态（巡逻/观察/回避）是 FSM 内部节拍，挂机时看它没意义。
        # 删掉的其余 5 项（世界坐标/吸附/OCR/耗时/证据）也是同理，翻日志即可。
        # 经验表从右侧横排改到竖列下方（用户要求）：三栏并排要把窗口撑到 960，
        # 竖排后中栏只要 max(读数 260, 经验 260) 一拍宽，窗口能缩回 720。
        col_mid = QVBoxLayout()
        col_mid.setContentsMargins(0, 0, 0, 0)
        col_mid.setSpacing(10)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(9)
        rows = [
            ("platform", "平台"), ("facing", "朝向"),
            ("mobs", "怪物"), ("fps", "帧率"),
        ]
        per_col = 2
        for i, (k, name) in enumerate(rows):
            col = (i // per_col) * 2
            row = i % per_col
            lab = QLabel(name)
            lab.setStyleSheet("color:#777;")
            val = QLabel("-")
            val.setWordWrap(True)
            # 水平 Ignored：列宽只听下面 setColumnMinimumWidth 的，不被 QLabel 的
            # minimumSizeHint（最长的不可断片段）反向撑开
            val.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            grid.addWidget(lab, row, col, Qt.AlignTop)
            grid.addWidget(val, row, col + 1)
            setattr(self, "_lbl_" + k, val)
        for c in range(0, 4, 2):
            grid.setColumnMinimumWidth(c, 40)
            grid.setColumnMinimumWidth(c + 1, 78)
            grid.setColumnStretch(c + 1, 1)
        grid.setHorizontalSpacing(8)
        col_mid.addLayout(grid)

        # 下：经验 7 行小表（整块双击 = 清零，换图测效率时不用重启）。
        # 宽度不钉死，跟着中栏走（值列是 Ignored 策略，能收）；这样窗口宽了它就宽，
        # 不会再反过来把窗口撑宽。
        self.exp_panel = _ExpPanel()
        self.exp_panel.double_clicked.connect(self._exp_reset)
        col_mid.addWidget(self.exp_panel, 0)
        col_mid.addStretch(1)
        hstate.addLayout(col_mid)
        # 中栏只占自己需要的宽（读数 260），多出来的横向空白留右边；
        # 不留 stretch 的话 hstate 会把整列拉伸去填满窗口。
        hstate.addStretch(1)

        self.tabs.addTab(page_state, "状态")

        # --- 功能面板：只剩模板（地图/战斗 2026-12-10 挪到首页，用户要求去重）
        page_tools = QWidget()
        vbox = QVBoxLayout(page_tools)
        vbox.setContentsMargins(8, 6, 8, 6)
        vbox.setSpacing(8)

        self.template = TemplatePanel(cfg, log=self.sig_log.emit,
                                      hw_getter=lambda: self.hw)

        rows = (
            ("模板", "02 §3 名字牌 / §4.2 朝向", self.template, None, 1),
        )
        for title, sub, panel, right, stretch in rows:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(2)
            hd = QHBoxLayout()
            hd.setContentsMargins(0, 0, 0, 0)
            hd.setSpacing(8)
            lab = QLabel(title)
            lab.setStyleSheet("color:#cfcfcf;font-size:11px;font-weight:bold;")
            hd.addWidget(lab)
            hint = QLabel(sub)
            hint.setStyleSheet("color:#6a6a6a;font-size:10px;")
            hd.addWidget(hint)
            hd.addStretch(1)
            if right is not None:
                right.setStyleSheet("color:#7a7a7a;font-size:10px;")
                hd.addWidget(right)
            bl.addLayout(hd)
            bl.addWidget(panel, 1)
            vbox.addWidget(box, stretch)

        # 三行直接放进页签（不套 QScrollArea：滚动区的 maximumViewportSize 会把隐藏的
        # 横向滚动条高度也算进去，整页永远比视口高 26px、右下角挂着滚动条）
        self.tabs.addTab(page_tools, "功能面板")

        lay.addWidget(self.tabs)
        lay.addWidget(self.view, 1)

        # 地图实况放在预览窗**下面**（用户 2026-12-02），高度固定：
        # 预览窗吸余量，所以拉起窗口时多出来的高度全给画面，地图行不跟着变。
        # 2026-12-10：功能面板那套缩略图与这张重复，已删；这张图现在既是实况
        # 也是唯一的地图交互入口（点平台标桩位/选平台），战斗模式三选也挪到这里。
        self.peek = MapPeek(cfg)
        lay.addWidget(self.peek)
        # 别名：状态机/计划生成只认 self.platform / self.combat_mode 两个名字，
        # 合并后它们都指向首页这块，27 处调用点零改动。
        self.platform = self.peek
        self.combat_mode = self.peek.mode_ctl
        self.lbl_plat_cnt = self.peek.lbl_cnt

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        self.log.setPlaceholderText("日志")
        lf = QFont("Consolas")
        lf.setPointSize(8)
        self.log.setFont(lf)
        self.log.setFixedHeight(LOG_H)
        lay.addWidget(self.log)

        self.btn_start.clicked.connect(self.start_vision)
        self.btn_stop.clicked.connect(self.stop_vision)
        self.sig_log.connect(self.on_log)
        self.platform.changed.connect(self._on_platform_changed)
        self.platform.applied.connect(self._on_apply)
        self.combat_mode.mode_changed.connect(self._on_mode_changed)
        self.combat_mode.k_changed.connect(lambda _v: self._refresh_mark())
        self.platform.mark_changed.connect(self._on_mark_picked)
        self.template.saved.connect(self._on_template_saved)
        self.tabs.currentChanged.connect(self._on_tab)
        self._on_tab(self.tabs.currentIndex())      # 初始页也要把页签钉到 TAB_H
        self._on_mode_changed(self.combat_mode.mode(), log=False)

        # 键盘守卫（用户 2026-12-02）：方向键/空格/回车不进 UI，只管显示。
        # 挂在 QApplication 上而不是逐个控件，改一处就全界面生效；parent=self
        # 保证随窗口销毁，不会在进程里留下野对象。
        _app = QApplication.instance()
        if _app is not None and getattr(_app, "_key_guard", None) is None:
            _app._key_guard = _KeyGuard(_app)
            _app.installEventFilter(_app._key_guard)


        # resolver 由 main() 预热好传进来（引擎初始化见 MapResolver.preload）。
        # 没传就在这里现场预热：一次 0.2~0.7s，比"进了视觉线程再 import"可控。
        self.resolver = resolver
        if self.resolver is None:
            from core.mapresolver import MapResolver
            self.resolver = MapResolver(cfg, log=self.on_log)
            ok = self.resolver.preload()
            self.on_log("[启] 地图字库 %d 张，OCR %s（现场预热）"
                        % (self.resolver.known_maps(), "就绪" if ok else "不可用"))
        else:
            self.on_log("[启] 地图字库 %d 张，OCR %s"
                        % (self.resolver.known_maps(),
                           "就绪" if self.resolver._engine is not None else "不可用"))

        self._install_hotkeys()

    # ------------------------------------------------------------------ 热键
    def _install_hotkeys(self) -> None:
        """注册暂停热键（默认 F10，配置项 `hotkey.pause`）。

        窗口开着就注册，不等「启动」—— 但没在跑时按下只提示，不假装暂停成功。
        """
        name = str((self.cfg.get("hotkey") or {}).get("pause", "f10")).lower()
        vk = _hotkey_vk(name)
        if not vk:
            self.on_log("[热键] 配置里的键 %r 不在支持列表（F6~F12/Pause/ScrollLock），未注册"
                        % name)
            return
        t = _HotkeyThread({"pause": vk}, self)
        t.fired.connect(self.on_hotkey)
        t.inited.connect(lambda ok: self.on_log(
            "[热键] %s = 暂停/恢复（系统级，游戏窗口在前台也有效）" % name.upper()
            if ok else "[热键] %s 注册失败：被别的程序占用了" % name.upper()))
        t.start()
        self._hk = t

    def on_hotkey(self, act: str) -> None:
        if act == "pause":
            self.toggle_pause()

    def toggle_pause(self) -> None:
        """暂停 / 恢复所有按键输出。状态机冻结，视觉线程照跑（画面和坐标继续更新）。"""
        running = (self.eng is not None and self._eng_thread is not None
                   and self._eng_thread.is_alive())
        if not running:
            self.on_log("[热键] 没在跑，暂停键无效")
            return
        paused = self.eng.set_paused(not getattr(self.eng, "paused", False))
        if paused:
            self.on_log("[热键] 已暂停：所有按键停发，已按住的键已松开")
            self.title.setText("已暂停 · 再按 %s 恢复"
                               % str((self.cfg.get("hotkey") or {}).get("pause", "f10")).upper())
        else:
            if self._lie_hold:                 # 测谎暂停被你手动放开：本局别再自动抢
                self._lie_hold = False
                self._lie_manual = True
                self.on_log("[测谎] 你手动恢复了：本局不再自动暂停")
            self.on_log("[热键] 已恢复")
            self.title.setText("战斗中（恢复中…）")   # 下一拍 _poll_combat 覆盖成地图信息

    # ------------------------------------------------------------------ 页签联动
    def _on_tab(self, idx: int) -> None:
        # 预览窗和地图实况都只属于主页（状态页）：切到功能面板就藏起来，把高度全给它
        is_home = (idx == 0)
        self.view.setVisible(is_home)
        peek = getattr(self, "peek", None)
        if peek is not None:
            peek.setVisible(is_home)
        if is_home:
            # 主页把页签钉死在 TAB_H：不给下限的话布局按 sizeHint 压到 130 左右，状态页会缺行
            self.tabs.setMinimumHeight(TAB_H)
            self.tabs.setMaximumHeight(TAB_H)
        else:
            self.tabs.setMinimumHeight(0)
            self.tabs.setMaximumHeight(0xFFFFFF)

    def _on_platform_changed(self, pids) -> None:
        self._refresh_count()
        self.on_log("[平台] 已选 %d 个：%s%s"
                    % (len(pids), ",".join(str(v) for v in pids) or "-",
                       "（点「确定」生效）" if self.eng is not None else ""))

    # ------------------------------------------------------------------ 战斗模式 / 定点
    def _on_mode_changed(self, mode: str, log: bool = True) -> None:
        """模式即选择逻辑（用户 2026-12-02）：

        - 定点：清空平台集合，等你在左侧点桩位
        - 平台：恢复上次保存的平台集合，点左侧增删
        - 全图：自动全平台
        - 离开定点 → 桩位作废（用户要求自动清除，不再要「清除桩位」按钮）

        **界面即时变，真正的战斗计划要按「确定」才应用。**
        """
        self.platform.set_mode({"hold": "mark", "full": "full"}.get(mode, "pick"))
        if mode == "hold":
            had = bool(self.platform.selected()) or bool(
                (self.cfg.get("patrol") or {}).get("platforms"))
            self.platform.clear_sel()
            if log and had:                       # 盘上也清：切回平台要重新点
                self.platform.save_current()
        elif mode == "full":
            self.platform.select_all()
        else:
            self.platform.reload_sel()
        if mode != "hold" and self._mark is not None:
            from core import holdpoint
            mid = self._mark_mapid()
            if mid:
                holdpoint.clear(mid, self.cfg)
            self._mark = None
            self.combat_mode.set_mark(None)
            self.platform.set_mark(None)
            if log:
                self.on_log("[定点] 已切走，桩位自动清除")
        if log:
            self.on_log("[模式] %s" % {"hold": "定点守桩（左侧点平台标桩位）",
                                       "platform": "平台巡逻（左侧点平台增删）",
                                       "full": "全图巡逻（所有平台）"}.get(mode, mode))
        self._load_mark()
        self._refresh_count()

    def _mark_mapid(self) -> int:
        return int(self.platform.mapid or self._cur_map or self.mapid or 0)

    def _combat_plan(self, mode: str, v=None, tag: str = "启") -> tuple:
        """生成战斗计划：`(平台序列, 桩位)`。

        两个调用点：启动（engine.start 的 plan_fn，视觉 ready 后才调，v 是视觉引擎）
        和「确定」（运行中热切换，v 为 None，用界面已经认出的图）。
        """
        mid = int(getattr(v, "mapid", 0) or self.platform.mapid or self._cur_map
                  or self.mapid or 0)
        self._plan_mapid = mid          # 记下来：认图/换图后 on_map_ready 好补计划
        if mode == "hold":
            from core import holdpoint
            a = holdpoint.load(mid, self.cfg) if mid else None
            if a is None:
                self.on_log("[%s] 定点模式：这张图（%s）还没有桩位，"
                            "去「地图」里点一下平台" % (tag, mid or "未识别"))
            else:
                a["k"] = self.combat_mode.k()
                self.on_log("[%s] 定点桩位 %s，半径 %.0fpx，回位途中不打"
                            % (tag, _mark_text(a), self.combat_mode.k() * self._body_w()))
            return (None, a)
        if mode == "full":
            pg = getattr(v, "pg", None) or self.platform.pg
            only_sp = bool((self.cfg.get("patrol") or {}).get("full_skip_empty", False))
            ids = (pg.patrol_platform_ids(only_spawns=only_sp)
                   if pg is not None and pg.platforms else None)
            if not ids:
                self.on_log("[%s] 全图模式：地图还没识别出平台" % tag)
            else:
                skip = (len(pg.platforms) - len(ids)) if pg is not None else 0
                self.on_log("[%s] 全图巡逻 %d 个平台（按层 y、层内 x%s）"
                            % (tag, len(ids),
                               "，跳过 %d 个无刷怪点台" % skip if skip else ""))
            return (ids, None)
        st = (self.platform.selected()
              or ((self.cfg.get("patrol") or {}).get("platforms") or None))
        if st:
            self.on_log("[%s] 平台巡逻：%s" % (tag, ",".join(str(x) for x in st)))
        else:
            self.on_log("[%s] 平台模式但没选平台：只会原地站桩打怪" % tag)
        return (st, None)

    def _on_apply(self) -> None:
        """「确定」：写盘 + **开始动作** / 运行中热切换（用户 2026-12-03）。

        两段式流程的第二段：点「启动」只认图，这里才是「开始操作角色」的那一下。
        地图没认出来就不开始 —— 没图就没平台可选，用户也点不出桩位。
        """
        mode = self.combat_mode.mode()
        self.platform.save_current()
        running = (self._eng_thread is not None and self._eng_thread.is_alive())
        if running:
            stops, anchor = self._combat_plan(mode, getattr(self.eng, "vision", None),
                                             tag="应用")
            if self.eng.replan(stops=stops, mode=mode, anchor=anchor):
                self.on_log("[应用] %s · 热切换已投递（下一拍生效）"
                            % dict(CombatModePanel.MODES).get(mode, mode))
                # 点「确定」同样会把焦点留在本界面 —— 不交还的话热切换等于空转
                self._focus_game("热切换")
            else:
                self.on_log("[应用] 引擎状态异常：已保存，但没热切换")
            return
        if self.eng is None:
            self.on_log("[应用] 还没点「启动」：已保存。先启动认图，再点这里开始动作")
            return
        v = getattr(self.eng, "vision", None)
        if v is None or v.mapid is None:
            self.on_log("[应用] 地图还没认出来：不开始。"
                        "等左侧出现平台可点（认图约 1 秒）再点「确定」")
            return
        self._start_combat()

    def _refresh_count(self) -> None:
        """标题右侧读数：按模式显示不同的量。"""
        mode = self.combat_mode.mode()
        if mode == "hold":
            self.lbl_plat_cnt.setText("桩位已设" if self._mark else "无桩位")
        elif mode == "full":
            pg = self.platform.pg
            if pg is None:
                self.lbl_plat_cnt.setText("共 0 个平台")
            else:
                # 直接数「有静态刷怪点的台」，与开关无关 —— 开关只决定要不要跳过它们，
                # 读数本身要能反映这张图的真实分布（101030404 是 6 / 24）。
                n_sp = sum(1 for p in pg.platforms
                           if int(getattr(p, "spawn_count", 0) or 0) > 0)
                self.lbl_plat_cnt.setText("刷怪台 %d / 共 %d" % (n_sp, len(pg.platforms)))
        else:
            n = len(self.platform.selected())
            self.lbl_plat_cnt.setText(("已选 %d 个" % n) if n else "未选平台")

    def _body_w(self) -> float:
        return float(((self.cfg.get("patrol") or {}).get("hold") or {}).get("body_w", 38))

    def _mark_radius(self) -> float:
        return float(self.combat_mode.k()) * self._body_w()

    def _load_mark(self) -> None:
        """从盘上读当前地图的桩位并画到缩略图上（只有定点模式才读）。

        非定点模式下盘上可能还留着上次的桩位，但那时桩位不参与战斗，
        画出来只会让人以为「还生效」—— 所以直接不读。
        """
        from core import holdpoint
        if self.combat_mode.mode() != "hold":
            if self._mark is not None:
                self._mark = None
                self.combat_mode.set_mark(None)
                self.platform.set_mark(None)
                self.peek.set_mark(None)
            return
        mid = self._mark_mapid()
        a = holdpoint.load(mid, self.cfg) if mid else None
        self._mark = a
        self.combat_mode.set_mark(a)
        self.platform.set_mark(a, self._mark_radius())
        self.peek.set_mark(a, self._mark_radius())
        if a is not None:
            self.on_log("[定点] 载入桩位 %s（半径 %.0fpx）"
                        % (_mark_text(a), self._mark_radius()))

    def _refresh_mark(self) -> None:
        """系数改了 → 重画半径圈。"""
        if self._mark:
            self.platform.set_mark(self._mark, self._mark_radius())
            self.peek.set_mark(self._mark, self._mark_radius())

    def _on_mark_picked(self, payload: dict) -> None:
        """在缩略图上点了平台 → 存桩位（一张图只留一个，覆盖）。"""
        from core import holdpoint
        mid = self._mark_mapid()
        if not mid:
            self.on_log("[定点] 地图还没识别，标不了桩位（等 OCR 认出图再来）")
            return
        k = float(self.combat_mode.k())
        fp = holdpoint.save(mid, payload["x"], payload["y"], payload.get("pid"), k, self.cfg)
        self._mark = {"x": float(payload["x"]), "y": float(payload["y"]),
                      "pid": payload.get("pid"), "k": k}
        self.combat_mode.set_mark(self._mark)
        self.platform.set_mark(self._mark, self._mark_radius())   # 与 peek 同一对象
        self.on_log("[定点] 桩位 → %s（半径 %.0fpx）  %s"
                    % (_mark_text(self._mark), self._mark_radius(), fp))
        self._refresh_count()

    # ------------------------------------------------------------------ 地图
    def on_map_ready(self, info: dict) -> None:
        """视觉线程换图后回调（主线程执行）。"""
        if not self._alive:
            return                       # 已停止：队列里残留的旧信号不能再改界面
        mid = info.get("mapid")
        self._cur_map = mid
        # platform 与 peek 是同一个对象（2026-12-10 合并），只喂一次
        self.platform.set_map(info)
        self._load_mark()                # 换图了：桩位按新 mapid 重新读
        self._refresh_count()
        self._maybe_replan_on_map(mid)
        self._maybe_autostart(mid)

    def _maybe_replan_on_map(self, mid) -> None:
        """认图/换图后补一次计划（用户 2026-12-02）。

        启动那一拍 mapid 还是 0，`_combat_plan` 读不到桩位；等 OCR 认出图再补，
        不用让用户「停止 → 启动」一遍。换图同理：桩位和平台序列都按 mapid 存。
        """
        running = (self.eng is not None and self._eng_thread is not None
                   and self._eng_thread.is_alive())
        if not running or not mid:
            return
        if int(mid) == int(self._plan_mapid or 0):
            return
        mode = self.combat_mode.mode()
        stops, anchor = self._combat_plan(mode, None, tag="换图")
        if self.eng.replan(stops=stops, mode=mode, anchor=anchor):
            self.on_log("[应用] 地图 %s 认出后已补计划（热切换）" % mid)

    def _maybe_autostart(self, mid) -> None:
        """认图后自动接管（2026-12-10 用户要求：不想每次重启都手点「确定」）。

        两段式原本是「启动只认图、确定才战斗」，但桩位/模式早就按 mapid 存盘了，
        每次重开都要多点一下纯属浪费。这里延后 1.5s 再动手，期间换图就放弃 ——
        用时间换稳定，比在单帧上判分数可靠。

        任何一道闸不满足就什么都不做，行为退回「安静等你点确定」。
        """
        if not bool((self.cfg.get("patrol") or {}).get("autostart", True)):
            return
        if self.eng is None or not mid or not self._alive:
            return
        if self._eng_thread is not None and self._eng_thread.is_alive():
            return                       # 已经接管了，别重复
        mid = int(mid)
        self._auto_pending = mid
        QTimer.singleShot(1500, lambda: self._fire_autostart(mid))

    def _fire_autostart(self, mid: int) -> None:
        if self._auto_pending != mid:
            return                       # 期间又换图了：以后来的那次为准
        self._auto_pending = None
        if self.eng is None or not self._alive:
            return
        if self._eng_thread is not None and self._eng_thread.is_alive():
            return
        v = getattr(self.eng, "vision", None)
        if v is None or int(v.mapid or 0) != mid:
            return                       # 1.5s 内图又变了：还不稳，不接管
        mode = self.combat_mode.mode()
        if mode == "hold":
            from core import holdpoint
            if holdpoint.load(mid, self.cfg) is None:
                self.on_log("[启] 自动接管跳过：这张图还没标桩位")
                return
        elif mode == "platform" and not self.platform.selected():
            self.on_log("[启] 自动接管跳过：平台模式还没选平台")
            return
        self.on_log("[启] 自动接管（%s）" % dict(CombatModePanel.MODES).get(mode, mode))
        self._start_combat()

    # ------------------------------------------------------------------ 控制
    # -------------------------------------------------------------- 测谎链路
    def _bootstrap_bridge(self) -> None:
        """打开控制台就把测谎链路拉起来：开串口 → 起桥接 → 拉起测谎程序 → 等它连上。

        为什么放在窗口打开时（用户 2026-12-10）：UnityMonitor 光加载模型就要 11s，
        等点「启动」才起的话，测谎弹出来时它可能还没加载完，接管不了。

        为什么必须内嵌（不能起独立进程）：一块 Pico 只有一个 COM5，打怪要写、测谎
        控鼠也要写，两边必须是同一个 InputDriver 实例。代价是**控制台一开就独占
        COM5** —— 刷固件、开串口监视器之前得先把控制台关掉。
        """
        if getattr(self, "_closing", False) or self._bridge is not None:
            return
        lie = dict(self.cfg.get("lie") or {})
        if not lie.get("bridge", True):
            self.on_log("[测谎] 配置里关掉了内嵌桥接（lie.bridge=false）")
            return
        try:
            from core.liebridge import (Bridge, ClientGeometry, ConfirmWatcher,
                                        DEFAULT_ESC_TPL, port_in_use)
        except Exception as e:
            self.on_log("[测谎] 桥接模块载入失败：%s" % e)
            return

        host = lie.get("bridge_host", "127.0.0.1")
        port = int(lie.get("bridge_port", 24910))

        # 「关了再开」必须一定能启动（用户 2026-12-11）：**端口和串口一起等**。
        # 原来只有端口会重试，串口一失败就静默降级 dry-run —— 而 closeEvent 里
        # `driver.close()` 在 stop_vision() 之后，常常比端口晚 1~2s 才松手，
        # 于是新实例「抢到了端口、却丢了串口」，整个会话变成「桥接在、但 driver
        # 是 None」，闸门报「Pico 没握手」，只能再关再开。
        # 现在两者都就绪才建桥接，任一不满足就 0.5s 重试、5s 上限。
        why = ""
        if port_in_use(host, port):
            # 被占不等于「外部程序永久占用」：最常见的是自己刚关掉的实例还在收尾。
            why = ("%s:%d 被占（多半是上一个控制台还没关干净）" % (host, port))
        else:
            try:
                ok, dwhy = self._open_driver(quiet=self._boot_t0 > 0.0)
            except Exception as e:                   # 兜底：不因为串口层异常卡死启动
                ok, dwhy = False, "打开串口异常：%s" % e
            if ok:
                pass                                 # 就绪日志由 _open_driver 自己打
            else:
                why = dwhy

        if why:
            now = time.perf_counter()
            if self._boot_t0 <= 0.0:
                self._boot_t0 = now
                self._boot_slow = False
                self.on_log("[测谎] 还没就绪：%s —— 等它 5s（上一个控制台刚关时这是正常的）"
                            % why)
            elif now - self._boot_t0 >= 5.0:
                # 5s 没就绪**不再永久放弃**（用户 2026-12-11：「只要保证不会因为桥接
                # 不上启动不了」）。原来这里 return 到底，之后板子才插上、测谎才开，
                # 都不会再被看一眼，只能重启控制台 —— 等于「保证能用」变成了「保证
                # 不卡死」。改成降级为每 5s 一次的慢速轮询，一直持续到就绪或关窗口；
                # 日志只在「原因变化」时打一条，不会刷屏。
                self._boot_t0 = now
                if not self._boot_slow or why != self._boot_why:
                    self._boot_slow = True
                    self._boot_why = why
                    self.on_log("[测谎] 仍未就绪：%s —— 之后每 5s 再看一次，"
                                "插上 / 开好会自动就绪" % why)
                    self._refresh_start_gate()
                QTimer.singleShot(5000, self._bootstrap_bridge)
                return
            QTimer.singleShot(5000 if self._boot_slow else 500,
                              self._bootstrap_bridge)
            return
        self._boot_t0 = 0.0              # 端口和串口都拿到了，停表
        self._boot_slow = False
        self._boot_why = ""

        # 走到这里 driver 一定可用（Pico 已握手）。`dry` 恒 False —— 保留变量是因为
        # ConfirmWatcher/Bridge 的签名要求它；「没板子就挂 dry-run」的老路子已按
        # 用户 2026-12-11 的要求删掉：那等于「看起来在跑、测谎弹出来没人控鼠标」。
        dry = self._driver is None

        geom = ClientGeometry(lie.get("window", "北斗"))
        watcher = None
        if not lie.get("no_esc", False):
            watcher = ConfirmWatcher(
                geom, self._driver, lie.get("esc_template") or DEFAULT_ESC_TPL,
                dry, thr=float(lie.get("esc_thr", 0.03)),
                hz=float(lie.get("esc_hz", 5.0)),
                cooldown=float(lie.get("esc_cooldown", 3.0)))
        try:
            br = Bridge(host, port, self._driver, geom, dry,
                        float(lie.get("hz", 120.0)), False,
                        vmax=float(lie.get("vmax", 900.0)),
                        gain=float(lie.get("gain", 40.0)),
                        dead=float(lie.get("dead", 0.5)), watcher=watcher)
        except OSError as e:
            # 端口刚检查过还是被抢（别的进程在那一瞬 bind 上了）：把串口还回去再重试，
            # 否则 driver 泄漏、下一轮又打不开。这是「保证一定能启动」的最后一道缝。
            try:
                if self._driver is not None:
                    self._driver.release_all()
                    self._driver.close()
            except Exception:
                pass
            self._driver = None
            self._boot_why = "桥接监听 %s:%d 失败：%s" % (host, port, e)
            now = time.perf_counter()
            if self._boot_t0 <= 0.0:
                self._boot_t0 = now
                self.on_log("[测谎] 桥接监听失败：%s —— 重试中" % e)
            elif now - self._boot_t0 >= 5.0:
                # 同上：端口被外部程序长期占着时也不放弃，转慢速轮询等它松手。
                self._boot_t0 = now
                if not self._boot_slow:
                    self._boot_slow = True
                    self.on_log("[测谎] 仍监听不上 %s:%d：%s —— 之后每 5s 再看一次"
                                % (host, port, e))
                    self._refresh_start_gate()
                QTimer.singleShot(5000, self._bootstrap_bridge)
                return
            QTimer.singleShot(5000 if self._boot_slow else 500,
                              self._bootstrap_bridge)
            return
        threading.Thread(target=br.run, daemon=True, name="lie-bridge").start()
        self._bridge, self._lie_watcher = br, watcher
        self.on_log("[测谎] 桥接已就绪 %s:%d（窗口 %r，%s）"
                    % (host, port, geom.title,
                       "只记录不动鼠标" if dry
                       else "Pico " + str(getattr(self._driver, "port", "?"))))
        self._lie_wait = QTimer(self)
        self._lie_wait.timeout.connect(self._poll_bridge_link)
        self._lie_wait.start(1000)
        self._refresh_start_gate()       # 桥接已建、但测谎还没连上 → 按钮先灰着并说明原因

    def _open_driver(self, quiet: bool = False) -> Tuple[bool, str]:
        """提前开串口，给打怪和测谎共用。返回 (ok, 原因)。

        **不再静默降级 dry-run**（2026-12-11 用户要求「只要保证不会因为桥接不上
        启动不了」）：串口打不开时调用方必须知道并能重试。最常见的原因不是「没插
        板子」，而是**上一个控制台刚关、串口还没松手**（closeEvent 里 driver.close()
        排在 stop_vision() 之后，常比 24910 晚 1~2s）。降级成 dry-run 的后果是
        「桥接在、driver 是 None」→ 闸门报 Pico 没握手 → 只能再关再开。

        quiet=True：重试期间用，吞掉 `InputDriver` 自己那几行（否则每 0.5s 一条
        `[Pico] 打开串口失败`）；最终失败的那一条由 `_bootstrap_bridge` 统一打。
        """
        if self._driver is not None:
            return True, ""
        inp = dict(self.cfg.get("input") or {})
        # **不能写死 COM5**：换了 USB 身份（VID/PID）之后 Windows 会当成新设备重新
        # 编号，COM5 可能变成 COM6/COM8。config 没指定端口就按握手自动找 ——
        # 扫所有串口发 `ID`，回 `ID:SingleAutoPico` 的那个才是我们的板子。
        # 但 `auto_detect()` 每个端口探 1.5s，重试 10 次就是 15s（冲破 5s 窗口），
        # 所以扫到一次就记在 `_probe_port`，之后只重开这个端口。
        from core.input_driver import InputDriver, auto_detect
        cached = False
        if inp.get("port"):
            port = inp["port"]
        elif self._probe_port:
            port = self._probe_port
            cached = True
        else:
            port = auto_detect()
            if not port:
                return False, "没检测到 Pico 串口（板子没插 / 驱动没装）"
            self._probe_port = port
        log = (lambda m: None) if quiet else self.sig_log.emit
        try:
            d = InputDriver(port=port,
                            baudrate=inp.get("baudrate", 115200),
                            timeout=inp.get("timeout", 0.5),
                            random_delay_ms=inp.get("random_delay_ms", 8),
                            log=log)
        except Exception as e:
            # 缓存的端口打不开 → 丢掉缓存，下一轮重新 auto_detect。板子拔插后
            # Windows 会重新编号（COM6 可能变 COM8），死守旧号等于永远打不开。
            if cached:
                self._probe_port = ""
            return False, "打开串口 %s 失败：%s" % (port, e)
        if not getattr(d, "verified", False):
            # 能打开但不回 ID = 真没握手；压根打不开 = 被别的进程占着（多半是旧实例）。
            opened = getattr(d, "_ser", None) is not None
            try:
                d.close()
            except Exception:
                pass
            if not opened:
                if cached:
                    self._probe_port = ""
                return False, ("串口 %s 被占用（多半是上一个控制台还没关干净）" % port)
            # 能打开但不握手：**不清缓存**。端口是存在的，多半是板子固件还没起来，
            # 下一轮再用同一个口就行；清掉会让慢速轮询每轮都重扫（每口探 1.5s），
            # UI 会明显卡顿。COM 号真变了会走上面「打不开」那条，那里才清。
            return False, "%s 上没有 Pico 握手（没插板子 / 固件没跑）" % port
        self._driver = d
        self.on_log("[测谎] Pico 就绪：%s（打怪与测谎共用这一个串口）" % d.port)
        return True, ""

    @staticmethod
    def _proc_running(name: str) -> bool:
        """按映像名查进程。tasklist 带 CREATE_NO_WINDOW，pythonw 下不会闪黑框。

        2026-12-11 起它只被「启动前闸门」用（原来还被 `_spawn_unimonitor` 用来
        避免重复启动，那套自动拉起已按用户要求删除）。
        """
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq " + name, "/NH"],
                capture_output=True, text=True, timeout=6,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return name.lower() in (out.stdout or "").lower()
        except Exception:
            return False

    def _poll_bridge_link(self) -> None:
        """盯着 UnifiedMonitor 连没连上：`Bridge.alive()` = 8s 内收到过报文。

        2026-12-11 测谎程序改由用户手动启动后，连接时刻不确定 —— 原来「25s 没连上
        就停表 + 写挂机不受影响」已经不成立（现在没连上会被启动闸门拦下）。改成
        **一直盯**：没连上 1s 一次（你可能随时开测谎），连上后降到 10s 一次继续盯
        掉线（测谎程序重启时日志不会永远停在「已连上」骗人）。只在状态翻转时打日志。

        判据是**收包时间**而不是 `n_conn/n_rx`：测谎每秒开一次短连接发 ping，
        累计计数永久单调递增，拿它判活永远是 True（实测 40s 涨 40 次连接，
        测谎从没连上时也在涨不了 —— 那两个数只说明「曾经来过」）。
        """
        br = self._bridge
        if br is None:
            if self._lie_wait is not None:
                self._lie_wait.stop()
            return
        linked = bool(br.alive(8.0))
        if linked and not self._lie_linked:
            self._lie_linked = True
            self.on_log("[测谎] 已连上桥接（rx=%d）：现在可以点「启动」了" % br.n_rx)
            self._refresh_start_gate()
        elif not linked and self._lie_linked:
            self._lie_linked = False
            self.on_log("[测谎] 桥接断开（测谎程序关了或重启了）：点「启动」会被拦")
            self._refresh_start_gate()
        interval = 10000 if linked else 1000
        if self._lie_wait is not None and self._lie_wait.interval() != interval:
            self._lie_wait.setInterval(interval)

    @staticmethod
    def _lie_link_reason(lie: dict, br, driver, proc_alive: bool,
                         br_why: str = "") -> Optional[str]:
        """测谎链路没就绪的原因；返回 None 才允许点「启动」（2026-12-11 用户拍板）。

        用户原话：「测谎不开就别开脚本；测谎没桥接上开发板也不要开」。
        所以四个口径从近到远挨个查，**谁缺说谁**，不要笼统说一句「链路异常」：

          1. 配置关了内嵌桥接 → 脚本根本没有接管能力；
          2. 桥接没建起来（24910 被别的进程占了 / 桥接模块载入失败）；
          3. `driver is None` → **Pico 没握手**（板子没插 / 固件没跑），下游断；
          4. 进程不在 → **测谎软件没开**，上游断；
          5. `br.alive()` 假 → 进程在但**此刻没在连**（8s 内没收到心跳）：
             可能是刚开还没连上，也可能开了又关了/重启了。

        第 5 条**不能**用 `n_conn/n_rx`：那两个是累计计数，只涨不落，测谎关掉以后
        仍然 > 0，闸门会一路放行（2026-12-11 实测：长连接下 `conn` 恒 1、`rx` 每
        2s 涨 1，测谎关掉后两个数一个都不会回落）。

        纯函数（不碰 self、不查进程）：进程存活由调用方传进来，方便自测每个分支。
        """
        if not (lie or {}).get("bridge", True):
            return "配置关了内嵌桥接（lie.bridge=false），测谎没法接管"
        if br is None:
            # br_why 是 `_bootstrap_bridge` 5s 重试耗尽时记下的**具体**原因
            # （端口被占 / 串口被占 / 没握手）。有它就别再说笼统话 —— 用户
            # 最需要知道的是「差在哪一段」，而不是「链路异常」（2026-12-11）。
            if br_why:
                return "%s —— 看上面 [测谎] 那几行日志" % br_why
            return ("桥接没起来（24910 被别的程序占了，或桥接模块载入失败）"
                    "—— 看上面 [测谎] 那几行日志")
        if driver is None:
            return ("Pico 没握手（板子没插 / 固件没跑）—— 插好开发板、"
                    "确认固件在跑之后再开控制台")
        if not proc_alive:
            return "测谎软件没开 —— 先手动打开 UnifiedMonitor，等它加载完"
        if not br.alive(8.0):
            return ("测谎软件开着但没连上桥接（24910）—— 刚开的话等 1~2s 就会出现"
                    "「已连上桥接」；已连过又断的，看它是不是被关掉或重启了")
        return None

    def _refresh_start_gate(self) -> None:
        """让「启动」按钮如实反映「现在能不能启动」（2026-12-11 用户要求）。

        用户原话：「只要保证不会因为桥接不上启动不了就行」。原来按钮永远可点，
        点了才打一句 `[启] 不许启动：…` —— 他这轮点了十几次同一句话。现在没就绪
        就是灰的，悬停能看原因，连好自己亮。

        **只在状态可能翻转时调用**（桥接建成/放弃、测谎连上/断开、识别停掉），
        不挂常驻定时器：`_proc_running` 每次要跑 tasklist（~0.1s），每秒两次会把
        UI 拖卡。
        """
        btn = getattr(self, "btn_start", None)
        if btn is None or getattr(self, "_closing", False):
            return
        if self.eng is not None:
            return                        # 已在识别/战斗中：按钮状态由 start/stop 自己管
        why = self._lie_link_reason(
            dict(self.cfg.get("lie") or {}), self._bridge, self._driver,
            self._proc_running("UnifiedMonitor.exe")
            or self._proc_running("UnifiedMonitorCore.exe"),
            br_why=self._boot_why)
        if why:
            btn.setEnabled(False)
            btn.setText("启动（未就绪）")
            btn.setToolTip(why)
        else:
            btn.setEnabled(True)
            btn.setText("启动")
            btn.setToolTip("")

    def start_vision(self) -> None:
        """点「启动」先只识别地图，**不操作角色**（用户 2026-12-03）。

        两段式：这里只把视觉线程拉起来认图（画面/读数/怪物框照常刷新），
        用户选好战斗模式、点好平台/桩位后按「确定」才真正接管键盘。

        Pico 不可用时**不降级只读**，直接报错停下（用户 2026-12-03 复确认：
        「没插板子那就不要启动脚本」，避免"以为在打其实没打"）。

        启动后才动作（不自动跑）：先确认窗口还在，找不到就当场说清楚 ——
        允许"先开控制台、后开游戏"的顺序。
        """
        # 启动闸门（2026-12-11 用户拍板 1·2）：测谎软件没开、或链路没通到开发板，
        # **一律不许启动**。放在最前面 —— 连窗口都不用找，先把「有没有接管能力」
        # 说清楚，免得人看着画面在跑、测谎弹出时却一动不动。
        lie_why = self._lie_link_reason(
            dict(self.cfg.get("lie") or {}), self._bridge, self._driver,
            self._proc_running("UnifiedMonitor.exe")
            or self._proc_running("UnifiedMonitorCore.exe"),
            br_why=self._boot_why)
        if lie_why:
            self.on_log("[启] 不许启动：%s" % lie_why)
            return
        if not self.hw:
            from core.window import find_by_keyword
            kw = (self.cfg.get("window") or {}).get("title_keyword", "冒险岛")
            hw = find_by_keyword(kw)
            if not hw:
                self.on_log("[启] 找不到游戏窗口（标题含「%s」），"
                            "先把游戏开起来再点「启动」" % kw)
                return
            self.hw = hw
            self.on_log("[启] 找到游戏窗口 %d" % hw)
        self._alive = True
        self._focus_paused = False           # 失焦自动暂停，焦点回来自动恢复
        self._focus_lost_logged = False      # 失焦只在第一次打一条（见 _poll_combat）
        self._start_identify()

    def _focus_game(self, why: str = "") -> None:
        """把前台还给游戏窗口。

        2026-12-02 实跑根因：用户点完 HUD 的「启动 / 确定」，前台留在 HUD 这个
        Qt 窗口上。Pico 是真实 HID 键盘，按键只送给前台窗口 → 冒险岛一帧都收不到 →
        角色一步不动。而抓屏走 `BitBlt(hwnd)` 直读窗口 DC，不受遮挡/前台影响，
        所以坐标照读、日志照打，看着像在走（日志特征：走位 2.5s 实到 = 起点）。
        """
        if not self.hw:
            return
        try:
            from core.window import bring_to_front, foreground_hwnd
            if int(foreground_hwnd()) == int(self.hw):
                return
            ok = bring_to_front(int(self.hw))
        except Exception as e:
            self.on_log("[焦点] 切回游戏失败: %s" % e)
            return
        if ok:
            self.on_log("[焦点] 已把前台还给游戏窗口%s"
                        % (("（%s）" % why) if why else ""))
        else:
            self.on_log("[焦点] 抢前台失败：请手动点一下游戏窗口，"
                        "否则所有按键都会打进本界面")

    def _start_readonly(self) -> None:
        """只读旁路（当前**无界面入口**，保留实现以备以后切回看识别用）。"""
        if self.worker is not None and self.worker.isRunning():
            return
        self.worker = VisionWorker(self.cfg, self.hw, self.mapid, resolver=self.resolver)
        self.worker.frame_ready.connect(self.on_frame)
        self.worker.log_line.connect(self.on_log)
        self.worker.map_ready.connect(self.on_map_ready)
        self.worker.finished.connect(lambda: (self.btn_start.setEnabled(True),
                                               self.btn_stop.setEnabled(False)))
        self.worker.start()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.title.setText("运行中（只读）")

    def _start_identify(self) -> None:
        """建引擎 + 起视觉线程：只认图，不按键（用户 2026-12-03）。

        Pico 不就绪时 `build()` 直接失败 → 不启动（用户明确要求：没板子就别启动）。
        """
        if self.eng is not None:
            return
        from core.engine import CombatEngine

        if not self.hw:
            self.on_log("[启] 没有游戏窗口，无法识别地图")
            self._alive = False
            return
        try:                                 # 攻击盒按所选技能算，启动时打一条让用户核对
            from core import skills as _sk
            self.on_log("[技] " + _sk.describe(self.cfg))
        except Exception as e:
            self.on_log("[技] 技能表读取失败（按兜底 95/60/20）: %s" % e)

        self.eng = CombatEngine(self.cfg, self.hw, mapid=self.mapid or 0,
                                send=True, log=self.sig_log.emit,
                                resolver=self.resolver, driver=self._driver)
        if not self.eng.start_identify():
            self.on_log("[启] 识别启动失败：Pico 未就绪 / 抓屏不可用（没板子不启动）")
            try:
                self.eng.stop()
            except Exception:
                pass
            self.eng = None
            self._alive = False
            self._refresh_start_gate()       # 失败回滚后按链路实况重算按钮（可能仍不可点）
            self.btn_stop.setEnabled(False)
            return
        # 先开控制台、后插板子：引擎在这儿才建出真的 driver，回填给桥接，
        # 否则桥接会一直挂着 dry-run（只记坐标不动鼠标）。
        if self._driver is None:
            d = getattr(self.eng, "driver", None)
            if d is not None and getattr(d, "port", ""):
                self._driver = d
                if self._bridge is not None:
                    self._bridge.driver = d
                    if self._lie_watcher is not None:
                        self._lie_watcher.driver = d
                    self.on_log("[测谎] 桥接已接管后插上的 Pico（%s）" % d.port)
        self._combat_map = None
        self._eng_stop.clear()
        # GUI 只读轮询：直接读 vision.cache，识别阶段没有战斗线程也照样出画面
        if self._poll is None:
            self._poll = QTimer(self)
            self._poll.timeout.connect(self._poll_combat)
        self._poll.start(int(1000 / EMIT_FPS))
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.title.setText("识别中 · 未接管")
        self.on_log("[启] 只识别，不操作角色：选好模式/点位后点「确定」才开始动作")
        self._focus_game("启动")

    def _start_combat(self) -> None:
        """点「确定」后真正接管：启 FSM + 战斗线程（识别阶段已经在跑）。

        两段式（用户 2026-12-03）：地图在识别阶段就认出来了，认不出压根不开始，
        所以计划在这里直接生成，不再等视觉 ready。
        """
        if self.eng is None:
            return
        self._auto_pending = None        # 手动接管了，撤掉待定的自动那一次
        if self._eng_thread is not None and self._eng_thread.is_alive():
            return
        mode = self.combat_mode.mode()
        stops, anchor = self._combat_plan(mode, getattr(self.eng, "vision", None), tag="开始")
        if not self.eng.begin(stops=stops, mode=mode, anchor=anchor):
            self.on_log("[启] 地图还没认出来，先不开始：等画面出现地图后再点「确定」")
            return
        self._eng_stop.clear()
        self._lie_hold = False               # 新一场：清掉上一场的测谎状态
        self._lie_manual = False
        self._lie_next_t = 0.0
        self._eng_thread = threading.Thread(target=self._combat_loop,
                                            daemon=True, name="combat")
        self._eng_thread.start()
        self.title.setText("战斗中（%s）" % dict(
            (k, v) for k, v in CombatModePanel.MODES).get(mode, mode))
        if getattr(self.eng, "paused", False):
            self.on_log("[启] 注意：当前是暂停状态（F10），按键不会下发")
        self._focus_game("开始")

    def _combat_loop(self) -> None:
        """战斗线程：40Hz 驱动状态机。绝不同时驱动 motion。"""
        hz = float((self.cfg.get("combat") or {}).get("tick_hz", 40))
        period = 1.0 / max(1.0, hz)
        while not self._eng_stop.is_set():
            t0 = time.perf_counter()
            try:
                self.eng.tick()
            except Exception as e:
                self.sig_log.emit("[战] tick 异常，已停：%s" % e)
                break
            dt = period - (time.perf_counter() - t0)
            if dt > 0:
                time.sleep(dt)

    def _poll_combat(self) -> None:
        """主线程：取最新一帧 + 快照，标注并刷新界面。不碰引擎内部状态。"""
        if not self._alive:
            return
        # 前台闸门（用户 2026-12-02 提、2026-12-03 改成「只停按键」）。
        # Pico 是真实 HID 键盘，按键只送前台窗口。切到本界面 / 微信后按键全丢，
        # 状态机却照常推进 —— 实测「爬绳到顶翻越后 y 一步没动」就是这么来的。
        # 原实现直接 stop_vision()，切回来必须重新点启动（一轮远程对比要重开四五遍）。
        # 现在复用 F10 那套 paused 闸门：状态机冻结、driver release_all() 松掉正按着的键，
        # 视觉线程照跑，焦点回来自动接上。用户自己按 F10 暂停时不动它（见 _focus_paused）。
        if (self._eng_thread is not None and self._eng_thread.is_alive()
                and self.hw):
            try:
                from core.window import foreground_hwnd, title_of
                fg = int(foreground_hwnd())
                if fg != int(self.hw):
                    # 只在「第一次失焦」时打一条。原来这条挂在 `if not _focus_paused`
                    # 里面：引擎已被 F10 / 测谎暂停时 `_focus_paused` 永远是 False，
                    # 于是每帧（10Hz）都打一次「游戏不在前台」，实测爆了 414 条。
                    if (not getattr(self, "_focus_paused", False)
                            and not getattr(self.eng, "paused", False)):
                        self._focus_paused = True
                        self.eng.set_paused(True)
                    if not getattr(self, "_focus_lost_logged", False):
                        self._focus_lost_logged = True
                        self.on_log("[焦点] 游戏不在前台（当前「%s」）：已暂停按键，"
                                    "切回游戏自动继续" % (title_of(fg) or "?"))
                    return
                if getattr(self, "_focus_lost_logged", False):
                    self._focus_lost_logged = False
                if getattr(self, "_focus_paused", False):
                    # 2026-12-11 修：测谎期间焦点回来**不许**自动放开。
                    # `_lie_hold` 时的暂停是 `_poll_lie` 设的，它要等确认框出现
                    # 才恢复（`_lie_resume`）。这里无条件 `set_paused(False)`
                    # 会把按键放开，人就在测谎界面上乱走、直接把测谎做废。
                    if not getattr(self, "_lie_hold", False):
                        self._focus_paused = False
                        self.eng.set_paused(False)
                        self.on_log("[焦点] 已回到游戏：继续")
            except Exception:
                pass
        v = getattr(self.eng, "vision", None) if self.eng is not None else None
        if v is None:
            return
        # 战斗模式的地图信息不带信号，靠轮询发现换图
        if v.mapid and v.mapid != self._combat_map:
            self._combat_map = v.mapid
            self.on_map_ready({"mapid": v.mapid,
                               "name": (v.md.name if v.md is not None else ""),
                               "md": v.md, "pg": v.pg, "topo": v.topo})
        frame = v.frame
        res = v.result()
        if frame is None or res is None:
            return
        self._poll_lie(frame)
        img = annotate_frame(frame, res, (v.tracker.tracks if v.tracker else []),
                             v.mm_result, v.wpos())
        wp = v.wpos()
        st = {
            "fps": v.fps(),
            "uptime": 0.0,
            "mapid": v.mapid,
            "mapname": (v.md.name if v.md is not None else ""),
            "maphow": (self.resolver.how if self.resolver is not None else ""),
            "ocrstat": dict(getattr(self.resolver, "stats", {}) or {}),
            "platform": (wp.platform_id if wp is not None else None),
            "wpos": ((wp.x, wp.y) if (wp is not None and wp.confident) else None),
            "found": res.player_found,
            "player": res.player_pos,
            "facing": res.facing_direction,
            "score": res.template_score,
            "votes": res.votes,
            "color": res.color_ratio,
            "mobs": len(v.tracker.tracks) if v.tracker else 0,
            "proc": res.proc_time_ms,
            "snap": (getattr(wp, "snap", None) if wp is not None else None),
            "snap_dy": (getattr(wp, "snap_dy", None) if wp is not None else None),
            # 黄点高出脚底的世界像素：缩略图画点要补它（见 MapPeek.set_state）
            "bias": (float(getattr(wp, "bias_world", 0.0) or 0.0)
                     if wp is not None else 0.0),
            "state": (self.eng.fsm.describe() if self.eng.fsm is not None else ""),
            "motion": (self.eng.motion.describe() if self.eng.motion is not None else ""),
            "exp": v.cache.get("exp"),
        }
        self.on_frame(img, st)

    # ------------------------------------------------------------ EXP 经验（2026-12-14）
    # 展示全部交给 `_ExpPanel.set_state()`（右侧 6 行小表 + tooltip 细项）
    def _exp_reset(self) -> None:
        v = getattr(self.eng, "vision", None) if self.eng is not None else None
        e = getattr(v, "exp", None) if v is not None else None
        if e is None:
            return
        try:
            e.reset()
            self.sig_log.emit("[经验] 累计已清零（当前读数保留，避免下一拍算成暴涨）")
        except Exception as ex:
            self.sig_log.emit("[经验] 清零失败：%s" % ex)

    # ------------------------------------------------------------ 测谎自动暂停
    def _poll_lie(self, frame) -> None:
        """5Hz 看一眼：提示图出现就冻结按键，测谎结束（确认框 / 兜底超时）再放开。

        为什么放在这里而不是战斗线程：`eng.tick()` 暂停后直接 return，放里面就
        再也判不出「什么时候结束」。这里由 QTimer 驱动，暂停期间照跑。
        帧复用视觉线程已经抓好的那一张，**不额外抓屏**。
        """
        if self.eng is None:
            return
        if self._eng_thread is None or not self._eng_thread.is_alive():
            return                              # 没在打怪，不用管
        now = time.perf_counter()
        if now < self._lie_next_t:
            return
        self._lie_next_t = now + LIE_POLL_DT
        try:
            from core import liewatch
        except Exception as e:                  # 缺 cv2 也不能让主线程炸
            self._lie_next_t = now + 5.0
            self.on_log("[测谎] 检测不可用：%s" % e)
            return
        if self._lie_hold:
            # 桥接侧的 end 优先于确认框模板（2026-12-13）。`reason=minigame_ended`
            # 一到，这一局就结束了，没必要再等模板命中或 40s 兜底 ——
            # 实机 10:42:02 接管 → 10:42:42 才「兜底 40s 到点」，中间 40 秒里
            # 打怪一直是停的，而 Bridge 早就 END 了。
            # **不在这里补发 ESC**：确认框真出现时 ConfirmWatcher 自己会按
            # （真值 0.002，稳过 0.03 阈值）；盲按 ESC 在冒险岛是开菜单，属误操作。
            _br = self._bridge
            if (_br is not None
                    and int(getattr(_br, "n_end", 0)) > self._lie_bridge_seq
                    and self._lie_is_foreground()):
                self._lie_resume("桥接 END %s"
                                 % (getattr(_br, "last_end_reason", "") or ""))
                return
            hit, sc = liewatch.match_confirm(frame)
            self._lie_score = sc
            if hit:
                # 抓屏抓的是屏幕像素：压在游戏上面的窗口内容也会进画面，
                # 而 liebridge 实测过那个「缩略图给出 0.0017 假阳性」的坑。
                # 不在前台就不恢复 —— 否则键会打到前台那个别的程序上。
                if self._lie_is_foreground():
                    self._lie_resume("确认框 %.3f" % sc)
                elif now - self._lie_fg_warn >= 5.0:
                    self._lie_fg_warn = now
                    self.on_log("[测谎] 看到确认框但游戏不在前台，先不恢复打怪")
            elif now >= self._lie_deadline:
                self._lie_resume("兜底 %.0fs 到点" % LIE_HOLD_MAX)
            return
        if self._lie_manual or getattr(self.eng, "paused", False):
            return                              # 已暂停 / 本局不自动：别抢用户的手
        hit, sc = liewatch.match_lie(frame)
        self._lie_score = sc
        if not hit:
            return
        self._lie_hold = True
        self._lie_deadline = now + LIE_HOLD_MAX
        self._lie_bridge_seq = int(getattr(self._bridge, "n_end", 0))
        # 走 set_lie_override（不是 set_paused）：driver 上挂 `override_active` 闸门，
        # 普通挂机键全拦，但桥接的控鼠 MM / 确认框 ESC 带 override=True 照常放行。
        # 用 set_paused 会把桥接一起拦死 —— 测谎程序拖不动鼠标、确认框关不掉。
        self.eng.set_lie_override(True)
        self.title.setText("测谎中 · 已暂停打怪")
        self.on_log("[测谎] 看到提示图（%.3f）：已暂停按键，等测谎结束" % sc)

    def _lie_is_foreground(self) -> bool:
        """游戏窗口是不是在前台。桥接模块缺失时返回 True（不拦，宁可恢复也别卡死）。"""
        try:
            from core.liebridge import ClientGeometry, game_is_foreground
        except Exception:
            return True
        if self._lie_geom is None:
            win = (self.cfg.get("lie") or {}).get("window", "北斗")
            self._lie_geom = ClientGeometry(win)
        return game_is_foreground(self._lie_geom)

    def _lie_resume(self, why: str) -> None:
        self._lie_hold = False
        if self.eng is None:
            return
        # 测谎结束时焦点早就在游戏上了（确认框分支还专门判过前台），
        # 别让失焦标记卡着，否则下一次真失焦时「是否已暂停」判断会错。
        self._focus_paused = False
        # 与 _poll_lie 的进入路径配对：摘 override 闸门 + 恢复视觉 + 清瞬态。
        # 若用户在这期间按过 F10，状态机保持冻结（急停优先于接管恢复）。
        self.eng.set_lie_override(False)
        self.title.setText("战斗中（恢复中…）")
        self.on_log("[测谎] 结束（%s）：恢复打怪" % why)
        # 结束方式不是「确认框」时留一张证据帧（2026-12-14）。历史日志里
        # esc_min 最低 0.0568、从没落到真值 0.002，而模板/坐标都已核实与客户端
        # 1:1 一致 —— 说不清是「确认框没弹」还是「弹了没认出来」。没有这张图，
        # 下一轮还是只能靠人蹲在屏幕前抓。
        self._lie_keep_frame(why)
        self._maybe_save_replay(why)

    def _lie_keep_frame(self, why: str) -> None:
        """把结束那一刻的整帧存到 logs/，只在「不是确认框结束」时存一份。"""
        if why.startswith("确认框"):
            return
        try:
            vision = getattr(self.eng, "vision", None)
            fr = getattr(vision, "frame", None) if vision is not None else None
            if fr is None:
                return
            import cv2
            path = os.path.join(os.path.dirname(self._run_log), "lie_no_confirm.png")
            cv2.imwrite(path, fr)
            self.on_log("[测谎] 结束帧已存 %s（本局未命中确认框，用于核 ROI/尺寸）"
                        % os.path.basename(path))
        except Exception as e:
            self.on_log("[测谎] 存结束帧失败：%s" % e)

    def _maybe_save_replay(self, why: str) -> None:
        """测谎结束后补按 Alt+F10，让录屏软件保存回放（2026-12-14 用户要求）。

        为什么延迟：确认框被 ESC 消掉要几拍，`_lie_resume` 这一刻画面里还挂着框，
        立刻按会把半截结尾录进去。
        """
        lie = self.cfg.get("lie") or {}
        if not lie.get("save_replay", True):
            return
        if self._replay_pending:
            return
        self._replay_pending = True
        delay = int(lie.get("replay_delay_ms", 500) or 0)
        QTimer.singleShot(max(0, delay), self._trigger_replay_save)

    def _trigger_replay_save(self) -> None:
        """真正发 Alt+F10。判定不过就跳过，绝不盲按。

        为什么单独开线程：`combo` 里 gap+hold 加起来 ~140ms，放主线程会让界面
        卡一下；串口写本身有锁，和打怪/桥接并发不会串包。
        """
        self._replay_pending = False
        if not self._alive or self._driver is None:
            return
        if getattr(self.eng, "paused", False):
            self.sig_log.emit("[回放] 当前已暂停（F10），跳过保存")
            return
        if not self._lie_is_foreground():
            self.sig_log.emit("[回放] 游戏不在前台，跳过保存")
            return
        driver = self._driver

        def _fire() -> None:
            try:
                # hold=0.05：录屏软件的热键判定窗口比游戏宽，20ms 内松开容易被漏
                driver.combo(["alt", "f10"], gap=0.03, override=True, hold=0.05)
                self.sig_log.emit("[回放] 已发 Alt+F10，请确认录屏软件存下了回放")
            except Exception as e:
                self.sig_log.emit("[回放] 发键失败：%s" % e)

        threading.Thread(target=_fire, daemon=True, name="replay-save").start()

    def stop_vision(self) -> None:
        self._alive = False              # 先关门，再收线程：残留信号不会再把标题改回去
        self._lie_hold = False
        self._lie_manual = False
        self._auto_pending = None        # 停掉时撤销待定的自动接管
        self._eng_stop.set()
        if self._poll is not None:
            self._poll.stop()
        if self._eng_thread is not None:
            self._eng_thread.join(timeout=2.0)
            self._eng_thread = None
        if self.eng is not None:
            try:
                self.eng.stop()
            except Exception:
                pass
            self.eng = None
        if self.worker is not None:
            self.worker.stop()
            # wait 返回值 = 是否真的退出了。超时说明视觉线程还挂着 —— 进程不退、
            # 24910 就继续被这个进程占着，下次「关了再开」会撞（2026-12-11）。
            if not self.worker.wait(2000):
                self.on_log("[停] 视觉线程 2s 内没退出：进程可能不会立刻结束，"
                            "下次启动若报「24910 被占」就是这个原因")
        self.btn_stop.setEnabled(False)
        self._refresh_start_gate()       # 停战后按钮回到「能不能启动」的真状态，不是无条件可点
        self.title.setText("已停止")

    def closeEvent(self, ev) -> None:
        # 「关了再开」能用（用户 2026-12-11 实测失败）：顺序反过来。
        # 原来先 stop_vision（最坏 join 2s + wait 2s），最后才放 24910 ——
        # 那 4s 里新进程一检查就判「被占」。现在先置 _closing 撤销排队重试、
        # 再放端口；Bridge.stop() 只是置 flag（实测 0.303s 异步释放），
        # 紧接着的 stop_vision 正好用这段时间等它退干净，零额外等待。
        self._closing = True
        if self._lie_wait is not None:
            self._lie_wait.stop()
            self._lie_wait = None
        if self._bridge is not None:
            try:
                self._bridge.stop()
            except Exception:
                pass
            self._bridge = None
        # 停视觉/引擎（慢的那一步，串口此时还开着，引擎停的时候可能还要发 release）
        self.stop_vision()
        # 测谎链路收尾：停确认框 → 关共享串口（顺着把指针加速还原）。
        # **不杀 UnityMonitor**：它加载模型要 11s，下次开控制台还要用。
        if self._lie_watcher is not None:
            try:
                self._lie_watcher.stop()
            except Exception:
                pass
            self._lie_watcher = None
        if self._driver is not None:
            try:
                self._driver.release_all()
                self._driver.close()
            except Exception:
                pass
            self._driver = None
        if self._hk is not None:
            try:
                self._hk.stop()
                self._hk.wait(500)
            except Exception:
                pass
            self._hk = None
        super().closeEvent(ev)

    def _on_template_saved(self, path: str) -> None:
        """模板页写盘成功 → 让视觉线程在下一帧重建模板。

        detector 归视觉线程所有，这里只置一个标记（request_reload），
        绝不从 UI 线程直接重建模型 —— 那边正在逐帧读模板数组。
        """
        mv = getattr(getattr(self, "worker", None), "mv", None)
        if mv is None and self.eng is not None:
            mv = getattr(getattr(self.eng, "vision", None), "mv", None)
        if mv is None:
            self.on_log("[模] 视觉没在跑：下次点「启动」会直接读新模板")
            return
        try:
            mv.request_reload()
        except Exception as e:
            self.on_log("[模] 热重载请求失败：%s" % e)
            return
        self.on_log("[模] 已请求热重载，下一帧起用新模板")

    # ------------------------------------------------------------------ 刷新
    def _paint_view(self) -> None:
        """按 QLabel 当前尺寸等比缩放后贴图：窗口拉大，预览跟着变大（不预缩到固定宽）。"""
        img = getattr(self, "_view_img", None)
        if img is None:
            return
        h, w = img.shape[:2]
        vw = max(64, self.view.width() - 4)
        vh = max(64, self.view.height() - 4)
        scale = min(vw / float(w), vh / float(h), VIEW_MAX_W / float(w))
        tw = max(1, int(round(w * scale)))
        th = max(1, int(round(h * scale)))
        if (tw, th) != (w, h):
            img = cv2.resize(img, (tw, th),
                             interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)
        src = np.ascontiguousarray(img)
        qimg = QImage(src.data, tw, th, src.strides[0], QImage.Format_BGR888).copy()
        self.view.setPixmap(QPixmap.fromImage(qimg))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._paint_view()

    def on_log(self, s: str) -> None:
        # 战斗类静音（用户 2026-12-11）：面板不显示、run.log 不写。
        # 只挡输出，`[启]`/`[图]`/`[测谎]`/`[焦点]`/`[换图]` 这些功能类照旧。
        if not getattr(self, "_log_battle", False) and _is_battle_log(s):
            return
        lg = getattr(self, "log", None)     # 构造期（还没建完控件）也要能打日志
        if lg is not None:
            lg.appendPlainText(s)
        # 同时写 logs/run.log：只写控件等于现场不存证（2026-12-02 定）
        try:
            with open(self._run_log, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%H:%M:%S"), s))
        except Exception:
            pass

    def _debounce(self, name: str, fn) -> None:
        """按名字共用一个 400ms 单次定时器，到点执行 `fn`。

        防抖是必须的：按键/技能都是**可输入下拉**，手打「ctrl」会一个字触发一次
        textChanged，不合并就会连写四五次 config.json。
        """
        timers = getattr(self, "_cfg_timers", None)
        if timers is None:
            timers = {}
            self._cfg_timers = timers
        t = timers.get(name)
        if t is None:
            t = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(400)
            t.timeout.connect(fn)
            timers[name] = t
        t.start()

    def _on_action_changed(self) -> None:
        """自动动作面板动了 → 400ms 防抖后落盘。"""
        self._debounce("action", self._save_action)

    def _save_action(self) -> None:
        """把「自动动作」整段写回 config.json（读-改-写，不碰别的段）。"""
        try:
            st = self.auto.state()
        except Exception as e:
            self.on_log("[配置] 自动动作读取失败：%s" % e)
            return
        act = {k: v for k, v in st.items() if k not in ("fixed", "skill")}
        act["fixed"] = st["fixed"]
        self.cfg["action"] = patch_config("action", act, log=self.on_log)

    def _save_skill(self) -> None:
        sid = str((self.cfg.get("skills") or {}).get("active") or "")
        self.cfg["skills"] = patch_config("skills", {"active": sid}, log=self.on_log)

    def _on_skill_changed(self, sid: str) -> None:
        """技能只影响攻击盒几何：写进 cfg，视觉层下一帧按 key 变化自动重算
        （mainview.attack_geometry 的 _geo_key），不用重启。"""
        try:
            sk = self.cfg.get("skills")
            if not isinstance(sk, dict):        # config.json 里是 null/缺失时也能写
                sk = {}
                self.cfg["skills"] = sk
            sk["active"] = str(sid or "")
        except Exception:
            return
        # 落盘（2026-12-10）：原来只写内存，重启回「未选」——config.json 里
        # 根本没有 skills 段。落盘走防抖（手打技能名是逐字触发信号的）。
        self._debounce("skill", self._save_skill)
        try:
            from core import skills as _sk
            self.on_log("[技] " + _sk.describe(self.cfg))
        except Exception as e:
            self.on_log("[技] 技能表读取失败: %s" % e)

    def on_frame(self, img, st: dict) -> None:
        if not self._alive:
            return                       # 已停止：别再刷画面/标题（否则标题会被改回"运行中"）
        # 不再在视觉线程里预缩放到固定宽度：保留原始像素，贴图时按控件尺寸等比缩放，
        # 这样"预览图能大一些"才有意义（预缩过再放大只会糊）。
        self._view_img = img
        self._paint_view()

        mid = st.get("mapid")
        name = st.get("mapname") or ""
        # 地图读数 2026-12-14 从状态页删掉（用户要求），但 mid/name 还要喂标题栏
        pl = st.get("platform")
        self._lbl_platform.setText(str(pl) if pl is not None else "-")
        self._lbl_facing.setText("%s%s" % (
            "右" if st.get("facing") == "right" else "左",
            "" if st.get("found") else "（未找到人物）"))
        self._lbl_mobs.setText("%d 只" % int(st.get("mobs") or 0))
        self._lbl_fps.setText("%.1f" % float(st.get("fps") or 0))
        self.exp_panel.set_state(st.get("exp"))
        if mid and name:
            if getattr(self.eng, "paused", False):
                mode = "已暂停"              # 热键状态必须一眼看见
            elif self.eng is None:
                mode = "运行中"
            elif self._eng_thread is not None and self._eng_thread.is_alive():
                mode = "战斗接管"
            else:
                # 两段式（用户 2026-12-03）：认出图了但还没点「确定」，此刻不按键
                mode = "已识别 · 待「确定」"
            self.title.setText("%s · %s %s" % (mode, mid, name))
        # 「状态」读数 2026-12-14 删除（用户要求）：FSM 节拍只进日志，
        # 窗口标题已经写着「战斗接管 / 已识别 · 待确定 / 已暂停」，够看。
        # 首页地图实况是唯一那张图（2026-12-10 合并后 platform 与 peek 同一对象），
        # 人物点由 set_state 内部喂，不再按页签条件补喂。
        self.peek.set_state(st.get("wpos"), st.get("platform"),
                            st.get("snap"), st.get("snap_dy"),
                            float(st.get("bias") or 0.0))


def _ensure_streams() -> None:
    """pythonw.exe 启动时没有控制台，`sys.stdout/stderr` 是 None，任何 print 都会
    AttributeError 当场炸掉（本文件有 print，MapResolver 也拿 print 当 log）。
    这里把它们接到 logs/hud_console.log，顺便把未捕获异常的 traceback 也留在那儿，
    否则双击快捷方式启动出问题时完全看不出原因。"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        os.makedirs(os.path.join(root, "logs"), exist_ok=True)
        fp = open(os.path.join(root, "logs", "hud_console.log"),
                  "a", encoding="utf-8", buffering=1)
    except Exception:
        fp = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = fp
    if sys.stderr is None:
        sys.stderr = fp
    sys.excepthook = lambda t, v, tb: traceback.print_exception(t, v, tb, file=fp)


def main(argv) -> int:
    _ensure_streams()
    from core import config
    from core.mapresolver import MapResolver
    from core.window import find_by_keyword

    mapid = None
    title = None
    for i, a in enumerate(argv):
        if a == "--map" and i + 1 < len(argv):
            try:
                mapid = int(argv[i + 1])
            except Exception:
                pass
        elif a.startswith("--map="):
            try:
                mapid = int(a.split("=", 1)[1])
            except Exception:
                pass
        elif a == "--title" and i + 1 < len(argv):
            title = argv[i + 1]
        elif a.startswith("--title="):
            title = a.split("=", 1)[1]

    cfg = config.load()

    # OCR 引擎在窗口出现前就初始化好：0.2~0.7s 的一次性开销放在启动时，
    # 视觉循环第一帧就能用；失败也会当场打出来，不会静默卡在视觉线程里。
    t0 = time.perf_counter()
    resolver = MapResolver(cfg, log=print)
    ok = resolver.preload()
    print("[启] 地图字库 %d 张，OCR %s（%.2fs）"
          % (resolver.known_maps(), "就绪" if ok else "不可用", time.perf_counter() - t0))

    kw = (cfg.get("window") or {}).get("title_keyword", "冒险岛")
    hw = find_by_keyword(kw)
    if not hw:
        print("找不到游戏窗口（标题含「%s」）。先把游戏开起来再运行本程序。" % kw)

    app = QApplication(sys.argv[:1])
    win = HudWindow(cfg, hw or 0, mapid, resolver=resolver, win_title=title)
    win.show()
    # 不自动开跑：一点开就是待启动状态，由用户点「启动」才开始抓屏识别。
    if hw:
        win.on_log("[就绪] 已找到游戏窗口。选好战斗模式后点「启动」。")
    else:
        win.on_log("[就绪] 没找到游戏窗口。先把游戏开起来，再点「启动」。")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
