# -*- coding: utf-8 -*-
"""底部状态栏 EXP 百分比读数（2026-12-14 新增）。

## 为什么这里上 OCR，而 `core/hpbar.py` 写着「不要有人回头再加 OCR」

那句结论只针对**血条/蓝条**：它们有现成的填充段，量像素比 OCR 稳一个量级。
EXP 也有黄条，但黄条 1px = 0.62%（槽宽约 162px）：
算 5 分钟效率时，0.9% 的变化量只有 **1.5px**，眨眼就淹在抗锯齿和闪烁里；
而文字 `[xx.xx%]` 是 0.01% 精度，**相差 62 倍**。所以：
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

所以默认 `upscale=2.0` + 二值反相；**不要往上调放大倍数**。
百分比尾巴被认成 `/` 是常态（1x/2x 都出现过），正则因此对 `% / ％` 一视同仁。

## 时序口径（用户 2026-12-14 拍板）

  · 每 `period` 秒（默认 3s）才提交一次，队列 `maxsize=1` 满就丢 —— 绝不拖主循环。
  · **连续 2 拍一致才落账**：OCR 偶发把 `8` 认成 `3` 或吞掉小数点，单拍就记账会永久污染累计。
  · 单拍涨幅 > `jump_max`（默认 5 个百分点）先挂起，下一拍仍一致才采纳。
  · 非升级的倒退（`cur < last`）直接丢，不记账。
  · 升级跨零：`last > level_hi` 且 `cur < level_lo`，且连续 2 拍确认 →
    `delta = (100 - last) + cur`，并 +1 升级计数。
  · `active=False`（暂停/测谎挂起）时**只更新当前值，不累计时长、不累计 +%、不进滑窗**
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

# (x0, y0, x1, y1) —— 客户区比例，见模块注释里的实测值
EXP_ROI = (0.61201, 0.95182, 0.66764, 0.97005)

# `[23.35%]` / `(23.35%)` / `[23.35/]`（% 被认成 / 是常态）/ 全角
_RE_PCT = re.compile(r"[\[\(（]?\s*(\d{1,3}(?:[.,]\d{1,2})?)\s*[%％/]")

# 滑窗长度（秒）：近 5 分钟效率
WIN_SEC = 300.0
# 「每小时」窗口（秒）。和 WIN_SEC 共用同一个 deque，取尾部不同跨度算两次：
# 挂机时看 1 小时比全程平均抗单次卡顿（一次断档/一局测谎不会把数字拖歪），
# 而 5 分钟窗口反映当下。两个都要，谁也别替谁。
HOUR_SEC = 3600.0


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


def parse_pct(text: str) -> Optional[float]:
    """从 OCR 文本里抠百分比。越界/空 一律 None。

    先做 NFKC：全角 `３３．３３％` 会被 Python 的 `\\d` 直接匹配成 `33`，
    小数点却认不出来 → 静默变成 33.0（差 0.33 个点，够把效率算歪）。
    """
    if not text:
        return None
    text = unicodedata.normalize("NFKC", str(text))
    m = _RE_PCT.search(text.replace("，", ".").replace(",", "."))
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    if not (0.0 <= v <= 100.0):
        return None
    return v


def read_exp(frame, rect=EXP_ROI, *, upscale: float = 2.0, thresh: int = 180,
             engine=None) -> Tuple[Optional[float], str]:
    """读一帧里的 EXP 百分比，返回 `(value|None, raw_text)`。

    `engine` 可传入共享的 `RapidOCR` 实例（探针里反复调用时省掉 1~2s 的加载）。
    纯函数，不持有状态；线程与探针共用。
    """
    if frame is None or getattr(frame, "ndim", 0) != 3:
        return None, ""
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = _rect_px(rect, w, h)
    x0 = max(0, min(x0, w - 2)); x1 = max(x0 + 2, min(x1, w))
    y0 = max(0, min(y0, h - 2)); y1 = max(y0 + 2, min(y1, h))
    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return None, ""
    if engine is None:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
    img = _prep(roi, upscale, thresh)
    try:
        res, _ = engine(img)
    except Exception:
        return None, ""
    if not res:
        return None, ""
    text = " ".join(str(x[1]) for x in res)
    return parse_pct(text), text


class ExpTracker:
    """EXP 读数的后台线程 + 防错字统计。所有对外状态经 `snapshot()` 读。"""

    def __init__(self, cfg: Optional[dict] = None, log=None) -> None:
        e = ((cfg or {}).get("exp") or {}) if isinstance(cfg, dict) else {}
        self.roi = tuple(e.get("roi") or EXP_ROI)
        self.period = max(0.5, float(e.get("period", 3.0)))
        self.upscale = float(e.get("upscale", 2.0))
        self.thresh = int(e.get("bin_thresh", 180))
        self.jump_max = max(0.5, float(e.get("jump_max", 5.0)))
        self.level_hi = float(e.get("level_hi", 90.0))
        self.level_lo = float(e.get("level_lo", 15.0))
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
            rate = (self._gain / self._active_s * 3600.0) if self._active_s > 1.0 else 0.0
            win_rate = self._win_rate_locked()
            hour_rate = self._win_rate_locked(HOUR_SEC)
            eta = ((100.0 - self._cur) / rate) if (self._cur is not None and rate > 0.01) else None
            return {
                "pct": self._cur,
                "gain": self._gain,
                "rate": rate,
                "win_rate": win_rate,
                "hour_rate": hour_rate,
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
        """尾部 `span` 秒内累计值的增长速率（%/h）。窗口内数据不够就用实际跨度。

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
        for t, g, a in self._win:       # 取跨度刚好 >= span 的最早一点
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
                val, raw = read_exp(frame, self.roi, upscale=self.upscale,
                                    thresh=self.thresh, engine=self._engine)
            except Exception as e:      # 模型缺失/图像坏：只报一次，别每 3s 刷屏
                self._warn_once("ocr", "[经验] OCR 不可用：%s" % e)
                continue
            try:
                self._accept(val, raw, active, now)
            except Exception as e:
                self._warn_once("acc", "[经验] 记账异常：%s" % e)

    def _accept(self, val: Optional[float], raw: str, active: bool, now: float) -> None:
        with self._lock:
            self._n_ocr += 1
            if val is None:
                self._n_miss += 1
                return
            self._raw = raw
            if self._cur is None:            # 首拍：只建基线，不记账
                self._cur = val
                self._last_t = now
                self._win.append((now, self._gain, self._active_s))
                return

            prev = self._cur
            dt = max(1e-3, now - (self._last_t or now))

            # 断档（2026-12-14 哈基米指出）：测谎挂起期间 `engine._loop` 整段跳过
            # submit，`_last_t` 停在挂起前 —— 恢复后第一拍 dt 会把整段挂起时间
            # 算进 `_active_s`，总效率被低估好几倍。
            # **不能只在挂起时补一拍 submit(active=False)**：挂起期间 ROI 里是测谎
            # 小游戏的画面，会把垃圾读数写进 `_cur`；而且只推 `_last_t` 也治不了根
            # —— 分子（跨断档的真实增长）还在，分母却变干净 → 效率虚高。
            # 这里分子分母一起丢：当前读数当新基线，该段既不计 +% 也不计时长。
            if dt > self.gap_s:
                self._n_gap += 1
                self._cur, self._last_t = val, now
                self._pending, self._pending_kind = None, ""
                self._win.append((now, self._gain, self._active_s))
                if now - self._gap_log_t >= 30.0:
                    self._gap_log_t = now
                    self.log("[经验] 断档 %.0fs，读数重建基线 %.2f%%（该段不计入效率，"
                             "累计断档 %d 次）" % (dt, val, self._n_gap))
                return

            # 升级跨零：上一拍高位、这一拍低位
            levelup = (prev > self.level_hi and val < self.level_lo)
            delta = (100.0 - prev) + val if levelup else (val - prev)

            # 非升级的倒退 = 读错（或换了角色，那要 reset）
            if delta < -0.005 and not levelup:
                self._n_reject += 1
                self._warn_once("back", "[经验] 读数倒退 %.2f→%.2f，按误读丢弃" % (prev, val))
                return
            # 疑似暴涨 / 升级跨零：都要连续 2 拍才落账。
            # **确认口径不是"两拍数值一样"**：刷怪时 EXP 每 3s 本来就在涨，
            # 真升级 96→8 的下一拍是 8.05、不是 8.00 —— 按相等比会永远确认不了
            # （第一版就是这个错，自测里连挂两拍才显出来）。所以：
            #   · 升级跨零：下一拍仍在低位区（< level_lo）就算确认；
            #   · 疑似暴涨：下一拍与候选相差 ≤ 1.0 个百分点就算确认。
            kind = "levelup" if levelup else ("jump" if delta > self.jump_max else "")
            if kind:
                ok = False
                if self._pending is not None and self._pending_kind == kind:
                    if kind == "levelup":
                        ok = val < self.level_lo
                    else:
                        ok = abs(self._pending - val) <= 1.0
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
                self.log("[经验] 升级 +1（%.2f%% → %.2f%%）" % (prev, val))

            self._cur = val
            self._last_t = now
            if not active:
                # 暂停/测谎挂起：只更新当前值，时长与 +% 都不动
                return
            if delta > 0:
                self._gain += delta
            self._active_s += dt
            self._win.append((now, self._gain, self._active_s))
            while len(self._win) > 2 and now - self._win[0][0] > HOUR_SEC:
                self._win.popleft()
