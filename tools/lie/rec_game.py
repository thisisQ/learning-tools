# -*- coding: utf-8 -*-
"""游戏窗口 60fps 录制（采集与编码分线程），用于测谎素材采集。

为什么不用 window BitBlt
------------------------
实测同一窗口两种抓法：`ScreenCapture(hw)`（窗口 DC）257fps、帧间隔 p50 3.6ms；
`ScreenCapture(0, crop=client)`（全屏 DC 裁客户区）**59.9fps、p50 16.70ms、p95 17.36ms**。
前者不受 DWM 节拍约束，同一画面会被重复抓取多次、间隔乱跳——这正是
`logs/lie_grab_r3` 上整周期对齐算错（P=207、resp 0.534）的原因。
后者被 vsync 锁住，才是「真 60fps 稳帧」。所以这里固定走全屏裁客户区。

为什么采集和编码分线程
----------------------
FFV1 750x500 实测 67fps、MJPG q=100 1366x768 实测 103fps，都在 60fps 之上但
余量不大；串行「抓 → 写」会让编码耗时直接挤进 16.7ms 预算。这里生产者只管抓帧
+ 打时间戳，消费者慢慢写，队列积压到上限才丢帧并计数（丢帧数会打出来）。

两种编码怎么选（实测）
----------------------
    FFV1 750x500   67fps   40.8 MB/s   无损，用于整周期相减这类像素级分析
    MJPG 1366x768 103fps   19.3 MB/s   有损，用于「位置未知先全窗保底」

时间戳是硬通货：`ts.csv` 逐帧记 `perf_counter` 相对时间，离线算周期时用它，
不要用「帧号 / 60」——那会掩盖掉帧。

`--log-cursor`（默认开）
-----------------------
逐帧顺手记 `GetCursorPos()`，落到 `cursor.csv`（x/y 是**录制帧内**坐标，已扣
crop 与客户区原点）。它只是**对照值**：真值优先取画面里的绿十字准心
（`servo.detect_crosshair_or_glove`），因为岩石区里游戏会隐藏系统光标、改画
自绘准心，`GetCursorPos()` 可能与画面差 1~2 帧、也可能被锁死。两者都记才能互校。

用法
----
    python tools/lie/rec_game.py --sec 30                    # 全窗 MJPG 30 秒
    python tools/lie/rec_game.py --crop 308,134,750,500 --codec FFV1
    python tools/lie/rec_game.py --stop-file logs/_rec_stop   # 出现该文件即优雅收尾

优雅收尾很重要：VideoWriter 直接被杀进程会丢文件索引（avi 尾部未写完）。
"""

from __future__ import annotations

import argparse
import gc
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

from core import window as win
from core.capture import ScreenCapture

DEFAULT_KEYWORD = "北斗"
DEFAULT_OUT = "logs/rec_game"
CODECS = {"FFV1": "FFV1", "MJPG": "MJPG", "XVID": "XVID", "MP4V": "mp4v"}


def _esc_pressed() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
    except Exception:
        return False


def _parse_crop(s: str):
    if not s or s in ("full", "auto"):
        return None
    vals = [int(v) for v in s.replace(" ", "").split(",")]
    if len(vals) != 4:
        raise ValueError("--crop 要写成 x,y,w,h")
    return tuple(vals)


# --- 光标读取：只做一次结构体复用，热循环里开销 ~2µs -------------------------
try:
    import ctypes
    from ctypes import wintypes as _wt

    class _POINT(ctypes.Structure):
        _fields_ = [("x", _wt.LONG), ("y", _wt.LONG)]

    _user32 = ctypes.windll.user32
    _pt = _POINT()

    def _cursor_pos():
        _user32.GetCursorPos(ctypes.byref(_pt))
        return int(_pt.x), int(_pt.y)
except Exception:          # 非 Windows / 权限受限：退化成不记
    def _cursor_pos():
        return None


def run(a) -> int:
    # --hwnd 优先：同标题下常驻「北斗服务管理器」等辅助窗口，关键词会先命中它们
    if str(getattr(a, "hwnd", "")).strip():
        hw = int(str(a.hwnd), 0)
        if not win.is_alive(hw):
            print("hwnd %s 不是活窗口" % a.hwnd)
            return 1
    else:
        hw = win.find_by_keyword(a.keyword)
        if not hw:
            print("找不到标题含 %r 的窗口" % a.keyword)
            return 1
    cl, ct, cw, ch = win.client_rect(hw)
    print("窗口 0x%X %r  客户区 (%d,%d,%d,%d)" % (hw, win.title_of(hw), cl, ct, cw, ch))

    crop = _parse_crop(a.crop)
    if crop:
        if crop[2] + crop[0] > cw or crop[3] + crop[1] > ch:
            print("crop %s 超出客户区 %dx%d" % (crop, cw, ch))
            return 1
    w = crop[2] if crop else cw
    h = crop[3] if crop else ch
    # MJPG / XVID 要求偶数宽高
    w -= w % 2
    h -= h % 2

    out_dir = a.out
    if os.path.exists(os.path.join(out_dir, "frames.avi")):
        out_dir = "%s_%s" % (a.out, time.strftime("%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    avi = os.path.join(out_dir, "frames.avi")
    tsc = os.path.join(out_dir, "ts.csv")
    logp = os.path.join(out_dir, "run.log")

    fourcc = cv2.VideoWriter_fourcc(*CODECS[a.codec.upper()])
    vw = cv2.VideoWriter(avi, fourcc, float(a.fps), (w, h))
    if not vw.isOpened():
        print("VideoWriter 打不开（codec=%s %dx%d）" % (a.codec, w, h))
        return 1
    if a.codec.upper() == "MJPG":
        vw.set(cv2.VIDEOWRITER_PROP_QUALITY, float(a.quality))

    q: "queue.Queue" = queue.Queue(maxsize=a.queue)
    stop = threading.Event()
    stats = {"grabbed": 0, "written": 0, "dropped": 0, "enc_s": 0.0}
    ts: list = []
    curs: list = []                     # (idx, 屏幕 x, 屏幕 y)

    # 录制帧左上角在屏幕上的绝对坐标（客户区原点 + crop 偏移）
    fx0 = cl + (crop[0] if crop else 0)
    fy0 = ct + (crop[1] if crop else 0)

    cap = ScreenCapture(0, crop=(cl + (crop[0] if crop else 0),
                                 ct + (crop[1] if crop else 0), w, h))

    def _set_prio(p: int):
        """Windows 线程优先级：采集要抢在 DWM 节拍上，编码让路。"""
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadPriority(
                ctypes.windll.kernel32.GetCurrentThread(), int(p))
        except Exception:
            pass

    # 定时器粒度 1ms（默认 15.6ms，是 p95 抖到 19ms 的主因之一）
    try:
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass
    # 采集循环里几乎不产生循环引用，关掉 GC 免得偶发一轮扫描插进 16.7ms 预算
    gc_was = gc.isenabled()
    gc.disable()

    def producer():
        _set_prio(2)    # THREAD_PRIORITY_HIGHEST
        t0 = time.perf_counter()
        idx = 0
        while not stop.is_set():
            f = cap.grab()
            now = time.perf_counter()
            if f is None:
                stop.set()
                break
            stats["grabbed"] += 1
            # 光标与抓帧同一时刻取（差 ~几微秒），后处理再扣原点，热循环只做一次 syscall
            if a.log_cursor:
                p = _cursor_pos()
                if p is not None:
                    curs.append((idx, p[0], p[1]))
            item = (idx, now - t0, f)
            idx += 1
            try:
                q.put(item, timeout=0.5)
            except queue.Full:
                stats["dropped"] += 1
            if a.sec and (now - t0) >= a.sec:
                stop.set()
                break
        q.put(None)

    def consumer():
        _set_prio(-1)   # THREAD_PRIORITY_BELOW_NORMAL
        while True:
            item = q.get()
            if item is None:
                break
            idx, t, f = item
            te = time.perf_counter()
            vw.write(f)
            stats["enc_s"] += time.perf_counter() - te
            stats["written"] += 1
            ts.append((idx, t))

    tp = threading.Thread(target=producer, name="grab", daemon=True)
    tc = threading.Thread(target=consumer, name="enc", daemon=True)
    t_start = time.perf_counter()
    tp.start()
    tc.start()

    lf = open(logp, "w", encoding="utf-8")
    last_report = t_start
    last_n = 0
    print("录制中 → %s  (%dx%d %s %.0ffps)  ESC 停 / touch %s 停"
          % (avi, w, h, a.codec, a.fps, a.stop_file))

    while tp.is_alive() or tc.is_alive():
        time.sleep(0.2)
        if not stop.is_set():
            if _esc_pressed():
                print("ESC → 收尾")
                stop.set()
            elif a.stop_file and os.path.exists(a.stop_file):
                print("发现 %s → 收尾" % a.stop_file)
                stop.set()
            elif a.max_gb and os.path.exists(avi) and \
                    os.path.getsize(avi) / 1073741824.0 >= a.max_gb:
                print("达到 %.1f GB 上限 → 收尾" % a.max_gb)
                stop.set()
        now = time.perf_counter()
        if now - last_report >= 1.0:
            n = stats["written"]
            msg = ("  t=%5.1fs  写入 %5d 帧  %.1ffps  队列 %2d  丢 %d"
                   % (now - t_start, n, (n - last_n) / (now - last_report),
                      q.qsize(), stats["dropped"]))
            print(msg)
            lf.write(msg + "\n")
            lf.flush()
            last_n, last_report = n, now
        if stop.is_set() and not tp.is_alive() and not tc.is_alive():
            break
        if stop.is_set() and not tp.is_alive() and q.empty() and not tc.is_alive():
            break

    tp.join(timeout=3.0)
    tc.join(timeout=10.0)
    cap.close()
    vw.release()
    try:
        import ctypes
        ctypes.windll.winmm.timeEndPeriod(1)
    except Exception:
        pass
    if gc_was:
        gc.enable()
    dt = time.perf_counter() - t_start

    with open(tsc, "w", encoding="utf-8") as f:
        f.write("idx,t_rel,t_gap_ms\n")
        prev = None
        for idx, t in ts:
            gap = "" if prev is None else "%.2f" % ((t - prev) * 1000.0)
            f.write("%d,%.4f,%s\n" % (idx, t, gap))
            prev = t

    # --- 光标落盘（帧内坐标；只是绿准心的对照值） ---
    curp = os.path.join(out_dir, "cursor.csv")
    cur_lines = []
    n_in = 0
    if curs:
        tmap = dict(ts)
        for idx, sx, sy in curs:
            x, y = sx - fx0, sy - fy0
            ok = 1 if (0 <= x < w and 0 <= y < h) else 0
            n_in += ok
            cur_lines.append((idx, tmap.get(idx, 0.0), x, y, ok))
        with open(curp, "w", encoding="utf-8") as f:
            f.write("idx,t_rel,x,y,inside\n")
            for idx, t, x, y, ok in cur_lines:
                f.write("%d,%.4f,%d,%d,%d\n" % (idx, t, x, y, ok))

    gaps = np.array([(ts[i][1] - ts[i - 1][1]) * 1000.0
                     for i in range(1, len(ts))], dtype=np.float64)
    if len(gaps) > 10:
        gaps = gaps[len(gaps) // 5:]
    size_gb = os.path.getsize(avi) / 1073741824.0
    summary = [
        "",
        "=== 录制结束 ===",
        "文件      %s  (%.2f GB, %.1f MB/s)" % (avi, size_gb, size_gb * 1024 / max(dt, 1e-6)),
        "时间戳    %s" % tsc,
        "时长      %.2fs   抓取 %d 帧   写入 %d 帧   丢弃 %d 帧"
        % (dt, stats["grabbed"], stats["written"], stats["dropped"]),
        "实测帧率  %.1f fps" % (stats["written"] / max(dt, 1e-6)),
        "编码耗时  %.2f ms/帧" % (1000.0 * stats["enc_s"] / max(1, stats["written"])),
    ]
    if cur_lines:
        us = {(x, y) for _, _, x, y, ok in cur_lines if ok}
        summary.append("光标      %s   记录 %d 帧，帧内 %d (%.0f%%)"
                       % (curp, len(cur_lines), n_in,
                          100.0 * n_in / max(1, len(cur_lines))))
        if n_in:
            xs = [x for _, _, x, y, ok in cur_lines if ok]
            ys = [y for _, _, x, y, ok in cur_lines if ok]
            summary.append("光标范围  x[%d,%d] y[%d,%d]  不同位置 %d 个%s"
                           % (min(xs), max(xs), min(ys), max(ys), len(us),
                              "   ← 几乎没动，怀疑 GetCursorPos 被锁死，以绿准心为准"
                              if len(us) <= 2 else ""))
    if len(gaps) >= 10:
        summary += [
            "帧间隔    mean %.2f  p50 %.2f  p95 %.2f  p99 %.2f  max %.2f ms"
            % (gaps.mean(), np.percentile(gaps, 50), np.percentile(gaps, 95),
               np.percentile(gaps, 99), gaps.max()),
            "稳定判据  p95 <= 18.0ms %s" % ("通过" if np.percentile(gaps, 95) <= 18.0 else "不通过"),
        ]
    for line in summary:
        print(line)
        lf.write(line + "\n")
    lf.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keyword", default=DEFAULT_KEYWORD)
    ap.add_argument("--hwnd", default="", help="直接指定窗口句柄（0x 十六进制或十进制），优先于 --keyword")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--sec", type=float, default=0.0, help="0 = 一直录，靠 ESC/stop-file 停")
    ap.add_argument("--fps", type=float, default=60.0)
    ap.add_argument("--codec", default="MJPG", choices=list(CODECS))
    ap.add_argument("--quality", type=float, default=100.0, help="MJPG 质量 0~100")
    ap.add_argument("--crop", default="full", help="full 或 x,y,w,h（客户区内）")
    ap.add_argument("--queue", type=int, default=180, help="队列上限帧数（3s@60）")
    ap.add_argument("--max-gb", type=float, default=6.0, help="文件超过该体积自动收尾")
    ap.add_argument("--stop-file", default="logs/_rec_stop")
    ap.add_argument("--log-cursor", dest="log_cursor", action="store_true",
                    default=True, help="逐帧记 GetCursorPos 到 cursor.csv（默认开）")
    ap.add_argument("--no-log-cursor", dest="log_cursor", action="store_false",
                    help="关闭光标记录")
    a = ap.parse_args()
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
