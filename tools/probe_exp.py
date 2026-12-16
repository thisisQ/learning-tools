# -*- coding: utf-8 -*-
"""EXP 读数探针：标定 ROI / 验预处理 / 批量对拍（2026-12-14）。

用法：

    # 1) 现场标定：抓一帧、画 ROI 框、存图（不按键、不动窗口内容）
    python tools/probe_exp.py --calib

    # 2) 验一帧：三种预处理都跑一遍，打印原文 + 抠出的百分比
    python tools/probe_exp.py --frame logs/exp_calib_frame.png

    # 3) 批量：整个目录跑一遍，统计能读出/读不出的比例
    python tools/probe_exp.py --dir logs/exp_frames

    # 4) 只验正则（不碰 OCR，毫秒级）
    python tools/probe_exp.py --selftest
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2                                     # noqa: E402
import numpy as np                             # noqa: E402

from core.exptracker import (EXP_ROI, parse_exp, parse_exp_detail, read_exp,   # noqa: E402
                               roi_px)

# 预处理档位：(名字, upscale, thresh, 反相)
VARIANTS = [
    ("1x raw", 1.0, 0, False),
    ("2x raw", 2.0, 0, False),
    ("2x thr180 inv", 2.0, 180, True),
    ("3x thr180 inv", 3.0, 180, True),
]


def _prep(roi, upscale, thresh, invert):
    im = roi
    if thresh:
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        _, g = cv2.threshold(g, thresh, 255, cv2.THRESH_BINARY)
        im = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    if upscale and abs(upscale - 1.0) > 1e-3:
        im = cv2.resize(im, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC)
    if invert:
        im = 255 - im
    return im


def _grab_client_frame():
    """抓一帧游戏客户区。窗口 BitBlt 对 Unity 合成为纯白，所以走整屏裁客户区。"""
    from core import config as C
    from core import window as W
    from core.capture import ScreenCapture

    try:
        cfg = C.load()
    except Exception:
        cfg = {}
    hwnd = W.resolve(cfg)
    if not hwnd:
        raise SystemExit("找不到游戏窗口（先把游戏开起来）")
    x, y, w, h = W.client_rect(hwnd)
    cap = ScreenCapture(fullscreen=True, crop=(x, y, w, h))
    frame = cap.grab()
    cap.close()
    if frame is None:
        raise SystemExit("抓屏失败（最小化/被独占？）")
    print("窗口 0x%X %r  客户区 %dx%d @(%d,%d)  前景=%s"
          % (hwnd, W.title_of(hwnd), w, h, x, y, W.foreground_hwnd() == hwnd))
    return frame


def cmd_calib(args) -> int:
    frame = _grab_client_frame()
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = roi_px(w, h, EXP_ROI)
    print("ROI 比例 %s → 像素 %s（%dx%d）"
          % (tuple(round(v, 5) for v in EXP_ROI), (x0, y0, x1, y1), x1 - x0, y1 - y0))

    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    raw = os.path.join(ROOT, "logs", "exp_calib_frame.png")
    cv2.imwrite(raw, frame)

    # 只放大底部一带画框，方便肉眼确认有没有吃进 "EXP" 标签或黄条
    top = max(0, y0 - 34)
    vis = frame.copy()
    crop = vis[top:h, max(0, x0 - 420):min(w, x1 + 320)]
    big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    ox, oy = max(0, x0 - 420), top
    cv2.rectangle(big, ((x0 - 2 - ox) * 3, (y0 - 2 - oy) * 3),
                  ((x1 + 2 - ox) * 3, (y1 + 2 - oy) * 3), (0, 0, 255), 2)
    cv2.putText(big, "EXP ROI", ((x0 - 2 - ox) * 3, max(12, (y0 - 8 - oy) * 3)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1, cv2.LINE_AA)
    out = os.path.join(ROOT, "logs", "exp_roi_check.png")
    cv2.imwrite(out, big)
    print("原帧 → %s\n标注 → %s" % (raw, out))
    return 0


def cmd_frame(args) -> int:
    frame = cv2.imread(args.frame)
    if frame is None:
        raise SystemExit("读不到图：%s" % args.frame)
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = roi_px(w, h, EXP_ROI)
    roi = frame[y0:y1, x0:x1]
    print("帧 %dx%d  ROI %s" % (w, h, (x0, y0, x1, y1)))

    from rapidocr_onnxruntime import RapidOCR
    ocr = RapidOCR()
    for name, up, th, inv in VARIANTS:
        img = _prep(roi, up, th, inv)
        t0 = time.perf_counter()
        res, _ = ocr(img)
        dt = (time.perf_counter() - t0) * 1000
        text = " ".join(str(x[1]) for x in res) if res else ""
        print("  %-14s %6.1fms  %-24r → %s" % (name, dt, text, parse_exp(text)))

    v, raw = read_exp(frame)
    print("  read_exp（默认档）    %r → %s" % (raw, v))
    return 0 if v is not None else 1


def cmd_dir(args) -> int:
    files = sorted(glob.glob(os.path.join(args.dir, "*.png"))
                   + glob.glob(os.path.join(args.dir, "*.jpg")))
    if not files:
        raise SystemExit("目录里没有图：%s" % args.dir)
    ok = 0
    from rapidocr_onnxruntime import RapidOCR
    ocr = RapidOCR()
    for f in files:
        frame = cv2.imread(f)
        if frame is None:
            print("  [跳过] %s" % os.path.basename(f))
            continue
        v, raw = read_exp(frame, engine=ocr)
        ok += 1 if v is not None else 0
        print("  %-32s %s  %r" % (os.path.basename(f), v, raw))
    print("可读 %d / %d" % (ok, len(files)))
    return 0


def _selftest_accept() -> list:
    """记账状态机自测（2026-12-14 从临时 heredoc 移进来，防回归）。

    直接灌 `_accept()`，不碰 OCR / 线程 —— 这里验的是"该不该记账"，
    与能不能读对是两个独立的失败面。
    """
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.exptracker import ExpTracker

    e = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t = [1000.0]
    out = []

    def step(v, dt=3.0, active=True):
        t[0] += dt
        e._accept(v, str(v), active, t[0])
        return e.snapshot()

    def ck(name, cond, detail=""):
        out.append((name, bool(cond), detail))

    s = step(32379.0)
    ck("首拍建基线", s["pct"] == 32379.0 and s["gain"] == 0.0)
    s = step(34379.0)
    ck("正常小涨记账", abs(s["gain"] - 2000.0) < 1e-6 and abs(s["active_s"] - 3.0) < 1e-6)

    # 升级：经验条清零 → 不到上一拍一半。旧口径靠百分比 90/15 那条线。
    s = step(1500.0)
    ck("升级首拍挂起", s["levelups"] == 0 and abs(s["gain"] - 2000.0) < 1e-6)
    s = step(1520.0)
    # 挂起那拍不更新 `_last_t`，这一拍会把 6s 一起补上 —— 那 3s 也是真在刷
    ck("升级二拍确认（两拍数值相近）",
       s["levelups"] == 1 and abs(s["gain"] - 2000.0) < 1e-6
       and abs(s["active_s"] - 9.0) < 1e-6, "delta 记 0，active 补 6s")

    # 断档：隔 20s 才回来（测谎挂起时 engine 整段跳过 submit 就是这个形态）
    s = step(1540.0, dt=20.0)
    ck("断档重建基线", s["gap"] == 1 and abs(s["pct"] - 1540.0) < 1e-6,
       "pct=%.0f gap=%d" % (s["pct"], s["gap"]))
    ck("断档不记时长", abs(s["active_s"] - 9.0) < 1e-6,
       "active_s=%.1f 应为 9.0" % s["active_s"])
    ck("断档不记增长", abs(s["gain"] - 2000.0) < 1e-6,
       "gain=%.0f 应仍 2000" % s["gain"])
    s = step(1740.0)
    ck("断档后恢复计时", abs(s["active_s"] - 12.0) < 1e-6 and abs(s["gain"] - 2200.0) < 1e-6,
       "active_s=%.1f gain=%.0f" % (s["active_s"], s["gain"]))

    # 误读倒退：经验是整数，-0.5 的容差 = 只要退就丢
    s = step(1000.0)
    ck("误读倒退丢弃", s["reject"] == 2 and abs(s["pct"] - 1740.0) < 1e-6,
       "reject=%d（含升级挂起那 1 次）" % s["reject"])

    # OCR 吞一位：34379 → 3437 也满足「减半」。单拍被下面这一拍的倒退丢掉，
    # 所以同向约束必须两拍都成立才确认 —— 这里验证单个吞位不会记成升级。
    e2 = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t2 = [2000.0]

    def step2(v, dt=3.0):
        t2[0] += dt
        e2._accept(v, str(v), True, t2[0])
        return e2.snapshot()

    step2(34379.0)
    s2 = step2(3437.0)                     # 吞一位 → 恒满足减半，挂成候选
    ck("吞位首拍挂起不落账", s2["levelups"] == 0 and abs(s2["gain"]) < 1e-6)
    s2 = step2(3512.0)                     # 回到正常量级 → 大负数 → 按倒退丢弃
    ck("吞位第二拍按倒退丢弃", s2["levelups"] == 0 and abs(s2["gain"]) < 1e-6,
       "levelups=%d reject=%d" % (s2["levelups"], s2["reject"]))
    e2.close()

    # 2026-12-16：断档恢复第一拍遇到「OCR 多读一位」的暴值不许直接当新基线
    e3 = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t3 = [4000.0]

    def step3(v, dt=3.0, active=True):
        t3[0] += dt
        e3._accept(v, str(v), active, t3[0])
        return e3.snapshot()

    step3(330000.0)
    s3 = step3(33004141.0, dt=20.0)
    ck("断档暴值不当基线", abs(s3["pct"] - 330000.0) < 1e-6, "pct=%.0f" % s3["pct"])
    s3 = step3(345351.0)
    ck("断档暴值后正常拍落账", abs(s3["pct"] - 345351.0) < 1e-6 and s3["gap"] == 0,
       "pct=%.0f gap=%d" % (s3["pct"], s3["gap"]))
    e3.close()

    # 2026-12-16：本级总经验 = 经验/(pct/100) 恒定，挡 OCR 多读一位
    e4 = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t4 = [5000.0]

    def step4(v, pc, dt=3.0):
        t4[0] += dt
        e4._accept(v, "x", True, t4[0], pct=pc)
        return e4.snapshot()

    step4(358902.0, 83.80)
    s4 = step4(3590144.0, 83.83)
    ck("多读一位被百分比不自洽拦截", abs(s4["pct"] - 358902.0) < 1e-6,
       "pct=%.0f" % s4["pct"])
    s4 = step4(359109.0, 83.85)
    ck("自洽读数正常落账", abs(s4["pct"] - 359109.0) < 1e-6, "pct=%.0f" % s4["pct"])
    e4.close()

    # 首拍就被多读一位带歪基准：连续 3 拍自洽真值 → 自愈
    e6 = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t6 = [6000.0]

    def step6(v, pc, dt=3.0):
        t6[0] += dt
        e6._accept(v, "x", True, t6[0], pct=pc)
        return e6.snapshot()

    step6(3590144.0, 83.83)
    step6(359109.0, 83.85)
    step6(359109.0, 83.85)
    s6 = step6(359109.0, 83.85)
    ck("首拍错基准 3 拍自愈", abs(s6["pct"] - 359109.0) < 1e-6, "pct=%.0f" % s6["pct"])
    s6 = step6(359201.0, 83.87)
    ck("自愈后恢复记账", abs(s6["gain"] - 92.0) < 1e-6, "gain=%.0f" % s6["gain"])
    e6.close()

    # 连续多拍「多读一位」（10 倍）是 OCR 噪声，不许把基准扶正（2026-12-16 实抓）
    e7 = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t7 = [7000.0]

    def step7(v, pc, dt=3.0):
        t7[0] += dt
        e7._accept(v, "x", True, t7[0], pct=pc)
        return e7.snapshot()

    step7(371317.0, 86.70)
    for _ in range(4):
        s7 = step7(37181888.0, 86.83)
    ck("连续多读一位不自愈", abs(s7["pct"] - 371317.0) < 1e-6, "pct=%.0f" % s7["pct"])
    s7 = step7(371490.0, 86.73)
    ck("多读段之后正常拍恢复", abs(s7["pct"] - 371490.0) < 1e-6, "pct=%.0f" % s7["pct"])
    e7.close()

    s = step(1800.0, active=False)
    ck("暂停不累计", abs(s["gain"] - 2200.0) < 1e-6 and abs(s["active_s"] - 12.0) < 1e-6
       and abs(s["pct"] - 1800.0) < 1e-6, "读数更新但不计时")
    e.reset()
    s = e.snapshot()
    ck("reset 清零", s["gain"] == 0.0 and s["active_s"] == 0.0 and s["gap"] == 0
       and abs(s["pct"] - 1800.0) < 1e-6)
    return out


def _selftest_window() -> list:
    """滑窗分母自测（2026-12-14 用户复核）：暂停 / 测谎挂起不许稀释 5 分钟、1 小时速率。

    造一段「60s 刷怪 → 120s 暂停 → 60s 刷怪」：墙钟跨度 240s，有效只有 120s。
    暂停段 engine 仍按 3s 一次 submit，只是 `active=False` —— 这正是实机形态
    （`_accept` 在 `if not active: return` 之前已更新过 `_cur/_last_t`，
    所以走的是暂停分支，不是 `gap_s` 断档分支）。
    旧口径分母取墙钟 `t1 - t0` = 240s → 4.00% 被算成 60%/h（真值 120%/h）。
    """
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.exptracker import ExpTracker

    e = ExpTracker({"exp": {"period": 3.0}}, log=None)
    t = [1000.0]
    out = []

    def feed(v, dt=3.0, active=True):
        t[0] += dt
        e._accept(v, str(v), active, t[0])
        return e.snapshot()

    def ck(name, cond, detail=""):
        out.append((name, bool(cond), detail))

    feed(10000.0)                     # 基线
    for _ in range(20):               # 60s 真刷怪：每拍 +1000 经验
        feed(e.value + 1000.0)
    s = e.snapshot()
    ck("刷 60s 累计 20000", abs(s["gain"] - 20000.0) < 1e-6
       and abs(s["active_s"] - 60.0) < 1e-6,
       "gain=%.0f active=%.0fs" % (s["gain"], s["active_s"]))

    for _ in range(40):               # 120s 暂停：读数不动，照常 submit(active=False)
        feed(e.value, active=False)
    s = e.snapshot()
    ck("暂停 120s 不计时长、不算断档", abs(s["active_s"] - 60.0) < 1e-6 and s["gap"] == 0,
       "active=%.0fs gap=%d" % (s["active_s"], s["gap"]))

    for _ in range(20):               # 再刷 60s
        feed(e.value + 1000.0)
    s = e.snapshot()
    ck("实时(1分钟)速率按有效时长算", 1180000.0 <= s["win_rate"] <= 1220000.0,
       "win_rate=%.0f 经验/h（旧口径会算成 600000）" % s["win_rate"])
    ck("总效率=累计/有效时长", 1180000.0 <= s["total_rate"] <= 1220000.0,
       "total_rate=%.0f 经验/h" % s["total_rate"])
    # 再来 60s 提速到 240万/h：总效率被前 2 分钟摊平(160万)，实时只看最近 1 分钟(240万)
    for _ in range(20):
        feed(e.value + 2000.0)
    s = e.snapshot()
    ck("总效率摊平全程", 1580000.0 <= s["total_rate"] <= 1620000.0,
       "total_rate=%.0f 经验/h（应 1600000）" % s["total_rate"])
    ck("实时只看近 1 分钟", 2380000.0 <= s["win_rate"] <= 2420000.0,
       "win_rate=%.0f 经验/h（应 2400000）" % s["win_rate"])
    e.close()
    return out


def _selftest_ocrline() -> list:
    """2026-12-16：整行仅识别（不跑检测器）的调用方式与返回解析。"""
    from core.exptracker import _ocr_line_text
    out = []

    def ck(name, cond, detail=""):
        out.append((name, bool(cond), detail))

    seen = {}

    def rec_engine(img, **kw):
        seen.update(kw)
        return ([["14832 3.17%", 0.97]], [0.009])

    txt = _ocr_line_text(rec_engine, None)
    ck("仅识别参数", seen == {"use_det": False, "use_cls": False, "use_rec": True}, seen)
    ck("仅识别原文", txt == "14832 3.17%" and parse_exp(txt) == 14832.0, txt)

    def det_engine(img):
        return ([[[[0, 0], [1, 0], [1, 1], [0, 1]], "14835 3.17%", 0.93]], [0.02])

    ck("检测格式兼容", _ocr_line_text(det_engine, None) == "14835 3.17%",
       _ocr_line_text(det_engine, None))

    def old_engine(img, **kw):                 # 老版本不认 use_rec 等 kwarg
        raise TypeError("unexpected keyword")

    ck("旧签名退回普通调用", _ocr_line_text(old_engine, None) == "",
       _ocr_line_text(old_engine, None))
    ck("空结果", _ocr_line_text(lambda img, **kw: ([], [0.0]), None) == "")
    return out


def cmd_selftest(args) -> int:
    # 解析只认「括号前的经验值」。百分比那半边有 0.01% 的显示精度，
    # 换算回经验要猜本级总量，而具体经验值本身就是绝对量。
    # **2026-12-14**：`[` `]` 是绿色、数字是白色，`_prep()` 的亮度二值化会把括号
    # 洗掉，实机 OCR 实际吐出的是 `56127 32.22%`。所以括号缺失必须照样能读。
    cases = [
        ("32379[23.35%]", 32379.0), ("32379[23.35/]", 32379.0),
        ("32379 [23.35%]", 32379.0), ("1,234,567[52.33%]", 1234567.0),
        ("1.234.567[52.33%]", 1234567.0),      # OCR 用点当千分位
        ("\uff11\uff12\uff13\uff14\uff15\uff3b\uff15\uff12\uff0e\uff13\uff13\uff05\uff3d", 12345.0),
        ("EXP 88273[78.10%]", 88273.0),
        ("56127 32.22%", 56127.0),   # 实机真实产出（括号被二值化洗掉）
        ("56127|32.22%", 56127.0),   # 括号被认成竖线
        ("56127\u301032.22%\u3011", 56127.0),   # 半角方括号认成全角「【」
        ("56127 32.22", 56127.0),    # 连 % 也没读到
        # 2026-12-16 用户口径：数字全读出、去尾百分比（4 位）；纯数字分不清边界丢拍
        ("32379", None),             # 只剩数字（可能是经验+被切碎的百分比）
        ("345266 80.62%", 345266.0),
        ("34531 7 80.63%", 345317.0),     # 经验被切两段：拼回去
        ("345351 80.64%", 345351.0),
        ("345062 80.5 57%", None),        # 百分比被多切一位 → 丢拍
        ("344 4728 80.49%", 3444728.0),   # 经验多读一位：按口径仍拼 7 位，交记账跳变丢
        ("0[0.00%]", None),          # 0 只可能是杂点
        ("[23.35%]", None),          # 没有前置数字
        ("", None), ("[]", None),
        # 2026-12-16 实机默认档原文：经验 6 位数被 OCR 按视觉间隙切成多段，
        # 小数点和 % 之间也插空格；旧版取「第一个数字」会拿到 1、9、13 这类残片。
        ("1 91 794 44. 78%", 191794.0),
        ("18501[ 43.20%]", 18501.0), ("18501[43.2%]", 18501.0),
        ("18501[ 9.20%]", 18501.0),          # 单位数百分比紧贴经验
        ("219 19891 67.82%", 21919891.0),
        ("224 4131 69.13%", 2244131.0),
        ("219 9 9799 67. .79%", 21999799.0),  # 小数点被拆成两个
        ("22397469.08%", 223974.0),          # 经验与百分比粘成一坨
        ("9 1 794 4 4 78%]", None),          # 小数点丢了：不猜，丢这一拍
        ("1 91 794 44 78%", None),
        ("XP 223985 %8069", None),           # % 跑到前面去了
        ("1 91 794", None),                  # 多段数字且没百分比痕迹：分不清边界
    ]
    bad = 0
    for text, want in cases:
        got = parse_exp(text)
        ok = (abs(got - want) < 1e-6) if (got is not None and want is not None) else (got is want)
        if not ok:
            bad += 1
        print("  %-18r → %-7s 期望 %-7s %s" % (text, got, want, "ok" if ok else "FAIL"))
    print("-- 正则 %d/%d" % (len(cases) - bad, len(cases)))

    # 百分比也跟着核一遍（升级判定靠它区分「真升级」和「吞位/错读」）
    pct_cases = [
        ("1 91 794 44. 78%", 44.78), ("18501[ 9.20%]", 9.2),
        ("219 9 9799 67. .79%", 67.79), ("22397469.08%", 69.08),
        ("0[0.00%]", 0.0), ("9 1 794 4 4 78%]", None),
        ("1 91 794 44 78%", None), ("32379", None),
        ("345266 80.62%", 80.62), ("344 4728 80.49%", 80.49),
        ("345062 80.5 57%", None), ("18501[ 100.00%]", 100.0),
    ]
    pbad = 0
    for text, want in pct_cases:
        got = parse_exp_detail(text)[1]
        ok = (abs(got - want) < 1e-6) if (got is not None and want is not None) else (got is want)
        if not ok:
            pbad += 1
        print("  %-18r → %-7s 期望 %-7s %s" % (text, got, want, "ok" if ok else "FAIL"))
    print("-- 百分比 %d/%d" % (len(pct_cases) - pbad, len(pct_cases)))

    acc = _selftest_accept()
    abad = 0
    for name, ok, detail in acc:
        if not ok:
            abad += 1
        print("  %-14s %-5s %s" % (name, "ok" if ok else "FAIL", detail))
    print("-- 记账 %d/%d" % (len(acc) - abad, len(acc)))

    win = _selftest_window()
    wbad = 0
    for name, ok, detail in win:
        if not ok:
            wbad += 1
        print("  %-22s %-5s %s" % (name, "ok" if ok else "FAIL", detail))
    print("-- 滑窗 %d/%d" % (len(win) - wbad, len(win)))

    ol = _selftest_ocrline()
    obad = 0
    for name, ok, detail in ol:
        if not ok:
            obad += 1
        print("  %-22s %-5s %s" % (name, "ok" if ok else "FAIL", detail))
    print("-- 仅识别 %d/%d" % (len(ol) - obad, len(ol)))

    tot = len(cases) + len(pct_cases) + len(acc) + len(win) + len(ol)
    bad_tot = bad + pbad + abad + wbad + obad
    print("selftest %d/%d" % (tot - bad_tot, tot))
    return 0 if bad_tot == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calib", action="store_true", help="抓一帧并画 ROI")
    ap.add_argument("--frame", default="", help="验一帧 png")
    ap.add_argument("--dir", default="", help="批量验一个目录")
    ap.add_argument("--selftest", action="store_true", help="只验正则")
    a = ap.parse_args()
    if a.selftest:
        return cmd_selftest(a)
    if a.calib:
        return cmd_calib(a)
    if a.frame:
        return cmd_frame(a)
    if a.dir:
        return cmd_dir(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
