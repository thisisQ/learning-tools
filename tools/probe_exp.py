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

from core.exptracker import EXP_ROI, parse_pct, read_exp, roi_px   # noqa: E402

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
        print("  %-14s %6.1fms  %-24r → %s" % (name, dt, text, parse_pct(text)))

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

    s = step(94.0)
    ck("首拍建基线", s["pct"] == 94.0 and s["gain"] == 0.0)
    s = step(96.0)
    ck("正常小涨记账", abs(s["gain"] - 2.0) < 1e-6 and abs(s["active_s"] - 3.0) < 1e-6)
    s = step(8.05)
    ck("升级跨零首拍挂起", s["levelups"] == 0 and abs(s["gain"] - 2.0) < 1e-6)
    s = step(8.10)
    # 挂起那拍不更新 `_last_t`，这一拍会把 6s 一起补上 —— 那 3s 也是真在刷
    ck("升级二拍确认", s["levelups"] == 1 and abs(s["gain"] - 14.10) < 1e-6
       and abs(s["active_s"] - 9.0) < 1e-6, "delta=(100-96)+8.10，active 补 6s")
    # 断档：隔 20s 才回来（测谎挂起时 engine 整段跳过 submit 就是这个形态）
    s = step(8.12, dt=20.0)
    ck("断档重建基线", s["gap"] == 1 and abs(s["pct"] - 8.12) < 1e-6,
       "pct=%.2f gap=%d" % (s["pct"], s["gap"]))
    ck("断档不记时长", abs(s["active_s"] - 9.0) < 1e-6, "active_s=%.1f 应为 9.0" % s["active_s"])
    ck("断档不记增长", abs(s["gain"] - 14.10) < 1e-6, "gain=%.2f 应仍 14.10" % s["gain"])
    s = step(8.30)
    ck("断档后恢复计时", abs(s["active_s"] - 12.0) < 1e-6 and abs(s["gain"] - 14.28) < 1e-6,
       "active_s=%.1f gain=%.2f" % (s["active_s"], s["gain"]))
    s = step(3.0)
    ck("误读倒退丢弃", s["reject"] == 2 and abs(s["pct"] - 8.30) < 1e-6,
       "reject=%d（含升级挂起那 1 次）" % s["reject"])
    s = step(8.40, active=False)
    ck("暂停不累计", abs(s["gain"] - 14.28) < 1e-6 and abs(s["active_s"] - 12.0) < 1e-6
       and abs(s["pct"] - 8.40) < 1e-6, "读数更新但不计时")
    e.reset()
    s = e.snapshot()
    ck("reset 清零", s["gain"] == 0.0 and s["active_s"] == 0.0 and s["gap"] == 0
       and abs(s["pct"] - 8.40) < 1e-6)
    e.close()
    return out


def cmd_selftest(args) -> int:
    cases = [
        ("32379[23.35%]", 23.35), ("32379[23.35/]", 23.35), ("[23.35%]", 23.35),
        ("(9.05%)", 9.05), ("［３３．３３％］", 33.33), ("[23.354]", None),
        ("", None), ("[]", None), ("[123.45%]", None), ("100.00%", 100.0),
        ("0.02%", 0.02), ("[5,25%]", 5.25), ("[5.2%]", 5.2),
    ]
    bad = 0
    for text, want in cases:
        got = parse_pct(text)
        ok = (abs(got - want) < 1e-6) if (got is not None and want is not None) else (got is want)
        if not ok:
            bad += 1
        print("  %-18r → %-7s 期望 %-7s %s" % (text, got, want, "ok" if ok else "FAIL"))
    print("-- 正则 %d/%d" % (len(cases) - bad, len(cases)))

    acc = _selftest_accept()
    abad = 0
    for name, ok, detail in acc:
        if not ok:
            abad += 1
        print("  %-14s %-5s %s" % (name, "ok" if ok else "FAIL", detail))
    print("-- 记账 %d/%d" % (len(acc) - abad, len(acc)))
    print("selftest %d/%d" % (len(cases) + len(acc) - bad - abad, len(cases) + len(acc)))
    return 0 if (bad + abad) == 0 else 1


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
