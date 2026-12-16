# -*- coding: utf-8 -*-
"""底部状态栏 EXP 数值读数（2026-12-14 新增，同日改用具体经验值）。

读的是 `32379[23.35%]` 里**括号前那个经验值**，不是百分比。百分比只有
0.01% 的显示精度，换算回经验还得知道「本级总经验」—— 客户端不给（只给
进度条），只能猜；具体经验值本身就是绝对量，直接做差即可。

## 为什么这里上 OCR，而 `core/hpbar.py` 写着「不要有人回头再加 OCR」

那句结论只针对**血条/蓝条**：它们有现成的填充段，量像素比 OCR 稳一个量级。
EXP 也有黄条，但黄条 1px ≈ 0.62%（槽宽约 162px）：算 5 分钟效率时，
0.9% 的变化量只有 **1.5px**，眨眼就淹在抗锯齿和闪烁里；而文字行里的
经验值是 1 点精度，**相差几十倍**。所以：
EXP 走 OCR，血/蓝继续走像素，两套互不推翻。

## 标定（2026-12-14 09:47 抓 `冒险岛怀旧服` 客户区 1366×768 一帧，逐列扫白字）

    EXP 数值+百分比 `32379[23.35%]`   x 840~906   y 734~740   ← 字高只有 7px
    ROI 留 4px 余量                  x 836~912   y 731~745   ← 76×14
    左边 `EXP` 标签止于 x830，下方黄条起于 y746 —— 两端都不进框

换算成客户区比例（`EXP_ROI`），窗口尺寸/位置变了不会整体错位。

## 预处理实测（同一帧，`rapidocr_onnxruntime 1.2.3`）

    1x 原图                15ms   `32379[23.35%]`   ✓
    2x 原图                21ms   `32379[23.35/]`   % 被认成 /
    2x + 阈值180 + 反相     9ms   `32379[23.35%]`   ✓ 最快且准
    3x 以上                     `...23.354` 或空      ✗ 放大反而把 5 认成 354

2026-12-16 实机复测（沼泽3 挂机中 10 帧）：2x 会把绿色 `[` 认成 `8` 粘到经验
末尾（`'376828 8 87.99%'`，读数变 3768288），3x 同帧干净（`'376828 87.99%'`），
故一度默认改为 `upscale=3.0`。但同日再抓 12 帧发现 3x + 检测模式更糟：检测器把
一行数字切成小块分别识别，3x 下出现首位重复（`11173 → '1 1 1 173'` 读成 111173）
或漏位（`11412 → 14412`），12 帧仅 3 帧全对（2x 反而 6~7 帧对）。
**根治（2026-12-16 11:40）**：这一行是固定位置的单个 ROI，不需要文字检测 ——
改 `engine(img, use_det=False, use_cls=False, use_rec=True)` 只做整行识别，
12 帧 × 6 档（1x/1.5x/2x/2.5x/3x + 阈值 150/180/200）全部 `14832 3.17%` 一类
干净原文、无误读，单帧 6~9ms。默认回 `upscale=2.0` + 阈值 180。
百分比尾巴被认成 `/` 是常态（1x/2x 都出现过），正则因此对 `% / ％` 一视同仁。

## 时序口径（用户 2026-12-14 拍板）

  · 每 `period` 秒（默认 3s）才提交一次，队列 `maxsize=1` 满就丢 —— 绝不拖主循环。
  · **连续 2 拍一致才落账**：OCR 偶发把 `8` 认成 `3` 或吞掉小数点，单拍就记账会永久污染累计。
  · 单拍涨幅 > `jump_max`（默认 50000 经验）先挂起，下一拍仍接近才采纳。
  · 非升级的倒退（`cur < last`）直接丢，不记账（经验是整数，-0.5 的容差
    等价于「只要退就丢」）。
  · 升级：`cur < last * 0.5`（经验条清零）。连续 2 拍确认时还要求两拍
    数值相互接近（±2%，至少 50 点）—— 防 OCR 吞一位也被当成升级。
    升级那一段的增量不可知（分母跨了等级），`delta` 记 0，只 +1 升级计数。
  · `active=False`（暂停/测谎挂起）时**只更新当前值，不累计时长、不累计经验、不进滑窗**
    —— 效率的分母必须是"真的在刷"的时间。
  · 两拍间隔 > `gap_s`（默认 10s）= 断档（测谎挂起期间根本没 submit / 窗口最小化 /
    机器休眠 / worker 卡住）：当前读数当新基线，**分子分母一起丢**。
    只丢时长会让效率虚高（跨断档的增长挤进 3s），只推时间戳则治不了根。
"""
from __future__ import annotations

import queue
import re
import unicodedata
import threading
import time
from collections import deque
from typing import Optional, Tuple

import numpy as np

# (x0, y0, x1, y1) —— 客户区比例；右边界留足余量以容纳 6~7 位经验 + 百分比
EXP_ROI = (0.61201, 0.95182, 0.68500, 0.97005)

# 括号前的具体经验值：`32379[23.35%]` → 32379。括号只是装饰（绿色，二值化后
# 常常消失），解析靠的是「百分比带小数点且以 % 收尾」这个稳定特征，见
# `parse_exp_detail`。

# 实时效率滑窗长度（秒）：近 1 分钟（2026-12-16 用户要求：近 5 分太钝，
# 改 1 分钟才叫「实时」）。总效率不用滑窗，直接 累计/有效时长（见 snapshot）。
WIN_SEC = 60.0


def _rect_px(rect, w: int, h: int) -> Tuple[int, int, int, int]:
    x0, y0, x1, y1 = rect
    return (int(round(x0 * w)), int(round(y0 * h)),
            int(round(x1 * w)), int(round(y1 * h)))


def roi_px(w: int, h: int, rect=EXP_ROI):
    """返回像素 ROI（x0, y0, x1, y1），给诊断/自检用。"""
    return _rect_px(rect, w, h)


def _prep(roi: np.ndarray, upscale: float, thresh: int) -> np.ndarray:
    """白字黑描边 → 黑字白底（RapidOCR 对这个方向最稳）。"""
    import cv2
    im = roi
    if thresh:
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        _, g = cv2.threshold(g, int(thresh), 255, cv2.THRESH_BINARY)
        im = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    if upscale and abs(float(upscale) - 1.0) > 1e-3:
        im = cv2.resize(im, None, fx=float(upscale), fy=float(upscale),
                        interpolation=cv2.INTER_CUBIC)
    return 255 - im


_RE_TAIL_SEG = re.compile(r"[0-9][0-9.,]*$")


def _split_pct(seg: str) -> Optional[Tuple[str, str, str]]:
    """拆百分比数字段：`80.49` → ("", "80", "49")；粘连 `22397469.08` →
    ("223974", "69", "08")。形态不认识（无小数点 / ≥3 位小数 / 非法数值）→ None。"""
    if seg.count(".") != 1:
        return None
    intpart, frac = seg.split(".")
    if not intpart or not frac or len(frac) > 2:
        return None                      # `80.557`（被多切一位）等：不猜，丢拍
    exp_head = ""
    if len(intpart) > 3 or int(intpart) > 100:
        take = 3 if (len(intpart) > 3 and intpart.endswith("100")) else 2
        exp_head, intpart = intpart[:-take], intpart[-take:]
    pct = float(intpart + "." + frac)
    if not (0.0 <= pct <= 100.0):
        return None
    return exp_head, intpart, frac


def _prep_ocr_text(text: str) -> str:
    """把 OCR 原文规整成「数字 + 小数点 + %」的形态，但不合并数字之间的空格。

    实机默认档（2x + 阈值180 + 反相）原文：
        '1 91 794 44. 78%'   ← 屏幕上 `191794[44.78%]`
    经验 6 位数被 OCR 按视觉间隙拆成 3 段（`1 91 794`），小数点和百分号之间
    也插了空格（`44. 78%`），还见过 `67. .79%`（小数点被拆成两个）。
    这里只收拾「分隔符两侧的空白」和「连续分隔符」，**不动数字之间的空格**
    —— 那是经验值被切段的边界，后面要靠它还原。
    """
    s = unicodedata.normalize("NFKC", str(text))
    s = re.sub(r"\s*([.,])\s*", r"\1", s)
    s = re.sub(r"[.,]{2,}", ".", s)
    return s


def parse_exp_detail(text: str) -> Tuple[Optional[float], Optional[float]]:
    """同时解析经验数值与百分比（用于交叉校验真升级与 OCR 截断）。

    2026-12-16 用户口径重写：**经验条那一行数字全部读出，去掉后四位
    （百分比 `xx.xx`）剩下的就是经验**。实机原文里经验会被 OCR 按视觉
    间隙切段、小数点两侧插空格（`'1 91 794 44. 78%'`），所以先把所有
    数字按出现顺序拼起来，再按百分比定位切掉尾段：

        `1 91 794 44. 78%`  → 拼 `1917944478`，去尾 `44.78` → 191794
        `219 9 9799 67. .79%` → 去尾 `67.79` → 21999799
        `22397469.08%`      → 粘连：百分比整数取右 2 位 `69` → 223974
        `18501[ 9.20%]`     → 百分比 1 位整数 → 去 3 位 → 18501

    百分比定位：最后一个 `%`（偶发误认成 `/`）前、紧贴它的「尾部非空白
    数字段」；丢了 `%` 时退到串尾数字段且必须带小数点（`56127 32.22`）。
      1. 段里必须有小数点 + 1~2 位小数；无点或 3 位以上（`80.5 57%` 被多
         切一位）→ 一律 None 丢拍。
      2. 整数部分 >100 视为与经验粘在一起：取右 2 位（`100` 才取 3 位）。
      3. 百分比整数 0~100、经验 >0；纯数字（`32379`）不再当经验 —— 新口径
         下它就是「经验+被切碎的百分比」，分不清边界宁可丢拍。
    """
    if not text:
        return None, None
    s = _prep_ocr_text(text)
    term = max(s.rfind("%"), s.rfind("/"))
    if term >= 0:
        head = s[:term]
    else:
        head = s.rstrip().rstrip("]】)］）")
    m = _RE_TAIL_SEG.search(head.rstrip())
    if m is None:
        return None, None
    seg = m.group(0)
    if term < 0 and "." not in seg:
        return None, None                # 没 %、尾段又不是小数：认不出百分比
    parts = _split_pct(seg)
    if parts is None:
        return None, None
    exp_head, pct_int, frac = parts
    pct_val = float(pct_int + "." + frac)
    digits = re.sub(r"\D", "", head[:m.start()]) + exp_head
    if not digits:
        return None, pct_val
    val = float(int(digits))
    return (val if val > 0.0 else None), pct_val


def parse_exp(text: str) -> Optional[float]:
    """从 OCR 文本里抠出经验数值。读不到 一律 None。"""
    val, _ = parse_exp_detail(text)
    return val


def _looks_like_truncated(prev: float, val: float) -> bool:
    """判断 val 是否像 prev 漏读末尾 1~5 位数字（如 231631->231, 313640->31, 264772->265）。"""
    if prev < 100.0 or val <= 0.0 or val >= prev:
        return False
    s_prev = str(int(round(prev)))
    s_val = str(int(round(val)))
    if len(s_val) >= 2 and len(s_prev) > len(s_val) and s_prev.startswith(s_val):
        return True
    for k in (10.0, 100.0, 1000.0, 10000.0, 100000.0):
        scaled = val * k
        # 漏读末尾 k 倍后，scaled 往往落在 prev 的 ±2% 范围内（含进位 264772 -> 265*1000）
        if abs(scaled - prev) <= max(50.0, prev * 0.02):
            return True
    return False


def read_exp(frame, rect=EXP_ROI, *, upscale: float = 2.0, thresh: int = 180,
             engine=None) -> Tuple[Optional[float], str]:
    """读一帧里的 EXP 数值，返回 `(value|None, raw_text)`。

    `engine` 可传入共享的 `RapidOCR` 实例（探针里反复调用时省掉 1~2s 的加载）。
    纯函数，不持有状态；线程与探针共用。
    """
    val, _pct, text = read_exp_detail(frame, rect, upscale=upscale, thresh=thresh, engine=engine)
    return val, text


def _ocr_line_text(engine, img) -> str:
    """整行识别（不跑检测器）并把返回拼成一行原文。

    RapidOCR 仅识别模式：`engine(img, use_det=False, use_cls=False, use_rec=True)`
    返回 `([['14832 3.17%', 0.967], ...], [耗时])`；每项 `[text, score]`。
    兼容检测模式的 `[[box], text, score]` 形态，老版本不认 kwarg 时退回普通调用。
    """
    try:
        res, _ = engine(img, use_det=False, use_cls=False, use_rec=True)
    except TypeError:
        try:
            res, _ = engine(img)
        except Exception:
            return ""
    except Exception:
        return ""
    if not res:
        return ""
    parts = []
    for x in res:
        if not x:
            continue
        if len(x) >= 2 and isinstance(x[0], str) and isinstance(x[1], (int, float)):
            parts.append(x[0])              # 仅识别：[text, score]
        elif len(x) >= 3:
            parts.append(str(x[1]))         # 检测：[[box], text, score]
    return " ".join(parts).strip()


def read_exp_detail(frame, rect=EXP_ROI, *, upscale: float = 2.0, thresh: int = 180,
                    engine=None) -> Tuple[Optional[float], Optional[float], str]:
    """读一帧里的 EXP 数值与百分比，返回 `(value|None, pct|None, raw_text)`。"""
    if frame is None or getattr(frame, "ndim", 0) != 3:
        return None, None, ""
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = _rect_px(rect, w, h)
    x0 = max(0, min(x0, w - 2)); x1 = max(x0 + 2, min(x1, w))
    y0 = max(0, min(y0, h - 2)); y1 = max(y0 + 2, min(y1, h))
    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return None, None, ""
    if engine is None:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
    img = _prep(roi, upscale, thresh)
    text = _ocr_line_text(engine, img)
    if not text:
        return None, None, ""
    val, pct = parse_exp_detail(text)
    return val, pct, text


class ExpTracker:
    """EXP 读数的后台线程 + 防错字统计。所有对外状态经 `snapshot()` 读。"""

    def __init__(self, cfg: Optional[dict] = None, log=None) -> None:
        e = ((cfg or {}).get("exp") or {}) if isinstance(cfg, dict) else {}
        self.roi = tuple(e.get("roi") or EXP_ROI)
        self.period = max(0.5, float(e.get("period", 3.0)))
        self.upscale = float(e.get("upscale", 2.0))
        self.thresh = int(e.get("bin_thresh", 180))
        # 单拍涨幅上限（经验）。经验是整数，5 万点的单拍跳变只可能是升级
        # 或者打死了精英怪，两者都该走「连续 2 拍确认」。
        self.jump_max = max(100.0, float(e.get("jump_max", 50000.0)))
        # 断档阈值（秒）：两次成功读数间隔超过它，就认为中间那段"没在看"
        # （测谎挂起 / 窗口最小化 / 机器休眠 / worker 卡住），重建基线。
        # 正常 period=3s，队列满丢帧最多推迟到 6.4s，10s 留 1.5 倍余量。
        self.gap_s = max(5.0, float(e.get("gap_s", 10.0)))
        self.enabled = bool(e.get("enable", True))
        self.log = log or (lambda *a, **k: None)

        self._q: "queue.Queue" = queue.Queue(maxsize=1)
        self._th: Optional[threading.Thread] = None
        self._engine = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

        self._submitted_t = 0.0       # 上次真正入队的时刻（节流用）
        self._cur: Optional[float] = None
        self._cur_pct: Optional[float] = None
        self._pending: Optional[float] = None
        self._pending_kind = ""          # "jump" / "levelup"
        self._last_t: Optional[float] = None
        self._gain = 0.0              # 累计 +%（跨升级连续累加）
        self._active_s = 0.0          # 有效刷怪时长
        self._levelups = 0
        self._win: deque = deque()    # (t, gain, active_s) —— 滑窗用累计值做差（留 1 小时）
        self._raw = ""
        self._n_ocr = 0
        self._n_miss = 0
        self._n_reject = 0
        self._n_gap = 0               # 断档次数（只做诊断，不进效率）
        self._gap_log_t = 0.0         # 断档日志限流（30s 一条）
        self._warned = ""             # 同一类异常只报一次，避免 3s 一条刷屏
        # 2026-12-16：本级总经验估计 = 经验 / (百分比/100)。同一级内恒定，用来挡
        # OCR 多读/少读一位（比值会差 10 倍）；`_alt_*` 连续 3 拍同向偏离时自愈。
        self._total_ref: Optional[float] = None
        self._alt_ref: Optional[float] = None
        self._alt_n = 0

    # ------------------------------------------------------------------ 对外
    @property
    def value(self) -> Optional[float]:
        return self._cur

    def submit(self, frame, active: bool = True, now: Optional[float] = None) -> bool:
        """非阻塞提交一帧。节流 + 队列满即丢，永远不阻塞调用方。"""
        if not self.enabled or frame is None:
            return False
        now = time.perf_counter() if now is None else float(now)
        if now - self._submitted_t < self.period:
            return False
        try:
            self._q.put_nowait((frame, bool(active), now))
        except queue.Full:
            return False                  # 上一拍还没处理完：直接丢这一拍
        self._submitted_t = now
        self._ensure_thread()
        return True

    def reset(self) -> None:
        """清零累计（换图/换人测效率时用）。当前读数保留，避免下一拍算成暴涨。"""
        with self._lock:
            self._gain = 0.0
            self._active_s = 0.0
            self._levelups = 0
            self._n_gap = 0
            self._pending, self._pending_kind = None, ""
            self._win.clear()
            if self._cur is not None:
                self._win.append((time.perf_counter(), 0.0, 0.0))

    def close(self) -> None:
        self._stop.set()
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
        th = self._th
        if th is not None and th.is_alive():
            th.join(timeout=1.0)

    def snapshot(self) -> dict:
        with self._lock:
            win_rate = self._win_rate_locked()
            # 总效率（2026-12-16 用户要求）：统计的总经验 ÷ 总时间（有效刷怪时长），
            # 不再用 1 小时滑窗 —— 挂机看全程平均，一次断档/测谎不拖歪。
            total_rate = ((self._gain / self._active_s * 3600.0)
                          if self._active_s >= 5.0 else 0.0)
            # ETA 已废（2026-12-14）：算它要知道「本级经验上限」，客户端只给
            # 进度百分比、不给总量 —— 拿百分比和具体经验值硬拼等于编数。
            eta = None
            return {
                # **key 仍叫 pct，语义是「当前经验数值」**（2026-12-14 改口径）。
                # 不改名是为了不动 hud 那边的引用；改动面越小越不容易漏。
                "pct": self._cur,
                "gain": self._gain,
                "win_rate": win_rate,
                "total_rate": total_rate,
                "eta_h": eta,
                "active_s": self._active_s,
                "levelups": self._levelups,
                "raw": self._raw,
                "ocr": self._n_ocr,
                "miss": self._n_miss,
                "reject": self._n_reject,
                "gap": self._n_gap,
            }

    # ------------------------------------------------------------------ 内部
    def _win_rate_locked(self, span: float = WIN_SEC) -> float:
        """尾部 `span` 秒内累计值的增长速率（经验/h）。窗口内数据不够就用实际跨度。

        **分母必须是有效刷怪时长，不是墙钟**（2026-12-14 用户复核）：暂停（F10）
        与测谎挂起期间 `_accept` 直接 return，`_win` 不追加任何点，但墙钟照走。
        原来分母用 `t1 - t0`，挂起 2 分钟就把近 5 分效率稀释成真值的 60%
        （300s 分母里只有 180s 在刷怪），恢复后那一行直接"暴跌"，看着像掉效率。
        现在 `_win` 每点带一份当时的 `_active_s`：**墙钟只负责截窗口，
        分母用两端的 `_active_s` 差** —— 分子（gain）本来就不含暂停段，两边同口径。
        """
        if len(self._win) < 2:
            return 0.0
        t0, g0, a0 = self._win[0]
        t1, g1, a1 = self._win[-1]
        # 取「刚好 >= span 且离边界最近」的那一点：从新往旧找，第一个满足
        # t1 - t >= span 的就是边界点（旧实现从旧往新扫，拿到的是 deque 里
        # 最老的点 → 有断档/暂停时窗口会被拉长，实时速率被旧数据稀释）。
        for t, g, a in reversed(self._win):
            if t1 - t >= span:
                t0, g0, a0 = t, g, a
                break
        dt = a1 - a0
        if dt < 5.0:
            return 0.0
        return (g1 - g0) / dt * 3600.0

    def _ensure_thread(self) -> None:
        if self._th is not None and self._th.is_alive():
            return
        self._th = threading.Thread(target=self._worker, name="exptracker", daemon=True)
        self._th.start()

    @staticmethod
    def _implied_total(val: Optional[float], pct: Optional[float]) -> Optional[float]:
        """由读数反推本级总经验：val / (pct/100)。pct ≤0.5% 时精度太差，不估。"""
        if val is None or pct is None or pct <= 0.5:
            return None
        return val * 100.0 / pct

    def _warn_once(self, key: str, msg: str) -> None:
        if self._warned == key:
            return
        self._warned = key
        self.log(msg)

    def _worker(self) -> None:
        # rapidocr 的 import 放在线程里：和 core/mapresolver.py 同一口径
        # （构造期 import 会把 1~2s 的模型加载压在主线程启动上）。
        while not self._stop.is_set():
            try:
                item = self._q.get(timeout=0.3)
            except queue.Empty:
                continue
            if item is None:
                break
            frame, active, now = item
            try:
                if self._engine is None:
                    from rapidocr_onnxruntime import RapidOCR
                    self._engine = RapidOCR()
                val, pct, raw = read_exp_detail(frame, self.roi, upscale=self.upscale,
                                                thresh=self.thresh, engine=self._engine)
            except Exception as e:      # 模型缺失/图像坏：只报一次，别每 3s 刷屏
                self._warn_once("ocr", "[经验] OCR 不可用：%s" % e)
                continue
            try:
                self._accept(val, raw, active, now, pct=pct)
            except Exception as e:
                self._warn_once("acc", "[经验] 记账异常：%s" % e)

    def _accept(self, val: Optional[float], raw: str, active: bool, now: float,
                pct: Optional[float] = None) -> None:
        with self._lock:
            self._n_ocr += 1
            # 先记原文（2026-12-14 用户要求）：读不到时 tooltip 里的「原始：」
            # 也要能看到 OCR 到底吐了什么，否则「等待读数」根本无从下手。
            if raw:
                self._raw = raw
            if val is None:
                self._n_miss += 1
                return
            if self._cur is None:            # 首拍：只建基线，不记账
                self._cur = val
                self._cur_pct = pct
                self._last_t = now
                tot = self._implied_total(val, pct)
                if tot is not None:
                    self._total_ref = tot
                self._win.append((now, self._gain, self._active_s))
                return

            prev = self._cur
            dt = max(1e-3, now - (self._last_t or now))

            # 断档（2026-12-14 哈基米指出）：测谎挂起期间 `engine._loop` 整段跳过
            # submit，`_last_t` 停在挂起前 —— 恢复后第一拍 dt 会把整段挂起时间
            # 算进 `_active_s`，效率被低估好几倍。
            # **不能只在挂起时补一拍 submit(active=False)**：挂起期间 ROI 里是测谎
            # 小游戏的画面，会把垃圾读数写进 `_cur`；而且只推 `_last_t` 也治不了根
            # —— 分子（跨断档的真实增长）还在，分母却变干净 → 效率虚高。
            # 这里分子分母一起丢：当前读数当新基线，该段既不计经验也不计时长。
            truncated = _looks_like_truncated(prev, val)
            pct_blocks_lvl = (pct is not None and (
                pct >= 25.0 or (self._cur_pct is not None and pct >= self._cur_pct - 5.0)
            ))

            # 2026-12-16 自洽校验：本级总经验 = 经验/(pct/100) 在同一级内恒定
            # （实机 358902@83.80 ↔ 359109@83.85 都 ≈428,280）。OCR 多读一位会
            # 变成 4,282,584（差 10 倍）→ 直接丢拍；不再靠 jump 两拍确认（连续
            # 两拍同错会被误确认）。升级候选（val < prev*0.5）不按旧基准拦。
            implied = self._implied_total(val, pct)
            bad_scale = (implied is not None and self._total_ref is not None
                         and abs(implied - self._total_ref) > 0.15 * self._total_ref)
            if bad_scale and not (val < prev * 0.5 and not pct_blocks_lvl):
                if (self._alt_ref is not None
                        and abs(implied - self._alt_ref) <= 0.02 * self._alt_ref):
                    self._alt_n += 1
                else:
                    self._alt_ref, self._alt_n = implied, 1
                # 放大方向恰好 10/100/1000 倍 = OCR 多读一位的持续噪声，不是基准错
                _ref = self._total_ref or 0.0
                grow10 = (_ref > 0.0 and implied > _ref * 1.5
                          and any(abs(implied - _ref * (10.0 ** k)) <= 0.1 * _ref * (10.0 ** k)
                                  for k in (1, 2, 3)))
                if self._alt_n >= 3 and not grow10:
                    # 连续 3 拍都自洽地指向另一个总量：基准本身错了（首拍噪声/换角色，
                    # 或基准多读了一位 → 新值只有它的 1/10），直接按新值重建 _cur。
                    self._total_ref = implied
                    self._alt_ref, self._alt_n = None, 0
                    self._cur, self._cur_pct, self._last_t = val, pct, now
                    self._pending, self._pending_kind = None, ""
                    self._n_reject += 1
                    self.log("[经验] 读数基准自愈 → %.0f（pct %s）" % (val, pct))
                    return
                self._n_reject += 1
                self._warn_once("scale", "[经验] 读数与百分比不自洽（%.0f @ %s%%），按误读丢弃"
                                % (val, pct))
                return
            if implied is not None and not bad_scale:
                self._alt_ref, self._alt_n = None, 0

            if dt > self.gap_s:
                if truncated or (val < prev * 0.5 and pct_blocks_lvl):
                    self._n_reject += 1
                    return
                # 2026-12-16：断档恢复的第一拍也不许把「OCR 多读一位」直接当
                # 基线 —— 实机 33 万被读成 339191997，HUD「当前」直接爆到
                # 3330.4万。非升级的暴涨不当基线：丢这拍但推 _last_t，下拍
                # dt 正常后走 jump 两拍确认（读数正常就正常落账）。
                wild = (prev > 0 and val > prev * 1.5 + 1000.0
                        and not (pct is not None and self._cur_pct is not None
                                 and pct < self._cur_pct - 5.0))
                if wild:
                    self._n_reject += 1
                    self._last_t = now
                    self._pending, self._pending_kind = None, ""
                    return
                self._n_gap += 1
                self._cur, self._cur_pct, self._last_t = val, pct, now
                self._pending, self._pending_kind = None, ""
                self._total_ref = implied      # pct 太低(升级后)时置 None，后续重取
                self._alt_ref, self._alt_n = None, 0
                self._win.append((now, self._gain, self._active_s))
                if now - self._gap_log_t >= 30.0:
                    self._gap_log_t = now
                    self.log("[经验] 断档 %.0fs，读数重建基线 %.0f（该段不计入效率，"
                             "累计断档 %d 次）" % (dt, val, self._n_gap))
                return

            # 升级：经验条清零 → 这一拍不到上一拍的一半，且必须排除 OCR 漏读末尾数字与百分比未归零的情况。
            levelup = (prev > 0 and val > 0 and val < prev * 0.5
                       and not truncated and not pct_blocks_lvl)
            # 升级那一段的增量不可知（分母跨了等级），记 0 而不是硬凑。
            delta = 0.0 if levelup else (val - prev)

            # 非升级的倒退 = 读错（或换了角色，那要 reset）。
            # 经验是整数，-0.5 的容差等价于「只要倒退就丢」。
            if delta < -0.5 and not levelup:
                self._n_reject += 1
                self._warn_once("back", "[经验] 读数倒退 %.0f→%.0f，按误读丢弃" % (prev, val))
                return
            # 疑似暴涨 / 升级：都要连续 2 拍才落账。
            # **升级的确认不能只看「又减半」**：OCR 吞一位（32379→3237）同样满足
            # 减半，而吞位常常连续几拍都吞。所以再加一道同向约束 —— 两拍候选必须
            # 落在同一个数附近（±2%，至少 50 点）。真升级是「归零后在新等级里重新
            # 涨」，两拍差不过几十点；吞位是随机抖，回不到同一个值上。
            # 暴涨沿用「两拍相差 ≤20%（至少 100 点）」。
            kind = "levelup" if levelup else ("jump" if delta > self.jump_max else "")
            if kind:
                ok = False
                if self._pending is not None and self._pending_kind == kind:
                    if kind == "levelup":
                        ok = (val < prev * 0.5
                              and abs(val - self._pending) <= max(50.0, self._pending * 0.02))
                    else:
                        ok = abs(self._pending - val) <= max(100.0, val * 0.2)
                if not ok:
                    self._pending, self._pending_kind = val, kind
                    self._n_reject += 1
                    return
                self._pending, self._pending_kind = None, ""
            else:
                # 正常一拍必须把候选清掉：留着会让几拍之后的暴涨借旧候选"确认"
                self._pending, self._pending_kind = None, ""

            if kind == "levelup":
                self._levelups += 1
                self._total_ref = implied     # 新等级总量不同：以新读数重取基准
                self.log("[经验] 升级 +1（%.0f → %.0f）" % (prev, val))

            self._cur = val
            if pct is not None:
                self._cur_pct = pct
            if implied is not None:
                self._total_ref = implied
            self._last_t = now
            if not active:
                # 暂停/测谎挂起：只更新当前值，时长与经验都不动
                return
            if delta > 0:
                self._gain += delta
            self._active_s += dt
            self._win.append((now, self._gain, self._active_s))
            while len(self._win) > 2 and now - self._win[0][0] > WIN_SEC * 2.0:
                self._win.popleft()
