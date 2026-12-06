"""实机跑一局测谎：真游戏窗口 -> `[02a]~[05]` 全链 -> 控制台状态 -> 读服务端回执。

为什么单文件、为什么没有触发逻辑
------------------------------
本脚本只做「看到 COUNT 就跟」。触发测谎由你在后台/GM 指令手动下发
（`!devtest speed=110 spin=-100 duration=18 pass_ratio=0.6 flashes=0`），
不替用户发包、不猜参数。一局一跑，判决去 `server.log` 的 `[测谎]` 拿。

为什么抓「全屏 DC 裁客户区」而不是窗口 DC
----------------------------------------
`tools/lie/rec_game.py` 实测：窗口 DC 不受 DWM 节拍约束，同一画面重复抓、间隔乱跳
（整周期对齐算错过，P=207）；全屏裁客户区被 vsync 锁住，59.9fps / p50 16.70ms。
而且这款游戏走 GPU 合成，窗口 BitBlt 会出纯白。所以固定 `ScreenCapture(0, crop=client)`。

坐标三套（混用必炸，这里一次说清）
---------------------------------
* 帧内 = 客户区内，`ScreenCapture` 的 crop 原点就是客户区，所以帧内 == 客户区坐标；
* 盘内 = 帧内 - `arena_xy`，`[01]~[04]` 全在这套里；
* 屏幕 = 客户区原点 `origin` + 帧内。`driver.position()` 与 `click_at` 用它。
`origin` 必须传 `client_rect()` 的左下角两个值，否则 `servo.py` 里「绿准心丢了就用
系统光标兜底」那条分支会整体偏一个窗口偏移量（窗口不在 (0,0) 时必歪）。

安全
----
默认 `--dry`：只读光标、只算不发。`--send` 才接管鼠标，3 秒倒计时，ESC 随时停。
`--send` 下进 DONE 会自动点「确认」——那是 `LiePipeline` 的正常流程，鼠标自己动别慌。

用法
----
    python tools/lie/run_live.py --selftest          # 无窗口、无硬件
    python tools/lie/run_live.py --dry               # 对坐标（游戏已开、站在测谎区）
    python tools/lie/run_live.py --dry --dump logs/_live
    python tools/lie/run_live.py --send              # 真闭环（板子插好）

`[01]` 默认 YOLO（`--det yolo`），旧链 `--det discmatch` 留作回退开关。
YOLO 的 `lag / min_len / max_gap` 都是**帧数**，按帧率折算——所以开机先做
「带载标定」：拿真实帧跑 20 帧 `阶段机+[02b]+[01]+[03][04]`，量真实吞吐再回写。
空量 20 帧（IDLE 只有 BitBlt，~60fps）会给出假 60，进局实际 30~45fps 就折算错一倍。
标定不符可用 `--fps` 覆盖；结算时会把「标定 fps vs 本局实测」一起打出来。
"""

from __future__ import annotations

import argparse
import ctypes
import os
import queue
import sys
import threading
import time
from collections import Counter
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import cv2
import numpy as np

# `core.window` 必须在任何抓屏之前 import：它模块级调
# `SetProcessDpiAwareness(2)`，晚一步系统就会按 125%/150% 缩放返回客户区矩形，
# `client_rect` / `origin` / crop 三个值一起歪，还查不出来。
from core import window as win
from core.capture import ScreenCapture
from core.input_driver import InputDriver, cursor_pos

from core.lie.beam import BeamFilter
from core.lie.detector import DiscMatchDetector, NullDetector, YoloDetector
from core.lie.pipeline import LiePipeline
from core.lie.servo import MouseServo, load_glove
from core.lie.stabilizer import Stabilizer
from core.lie.stage_seed import StageManager
from core.lie.tracker import DiscTracker2

DEFAULT_KEYWORD = "北斗"
DEFAULT_LOG = "D:/BeiDou_Shapes_v4_Release/Beidou/data/logs/server.log"
FPS = 60.0


# ---------------------------------------------------------------- 驱动替身
class _DryDriver:
    """只记账不发包：`--dry` 时替掉 Pico，用来看"本来会走多少"。"""

    def __init__(self) -> None:
        self.port = ""
        self.moves = 0
        self.px = 0.0

    def position(self):
        return cursor_pos()

    def move_by(self, dx, dy):
        dx, dy = int(dx), int(dy)
        if dx or dy:
            self.moves += 1
            self.px += (dx * dx + dy * dy) ** 0.5

    def click(self, x=None, y=None, **_kw):
        pass


def _esc_pressed() -> bool:
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
    except Exception:
        return False


# ---------------------------------------------------------------- 找窗口
def _enumerate(keyword: str) -> list:
    """列出标题含 keyword 的可见窗口：[(hwnd, title, class, client_rect)]。"""
    u = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                        wintypes.LPARAM)
    def _cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n > 0:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, b, n + 1)
                if keyword in b.value:
                    cls = ctypes.create_unicode_buffer(256)
                    u.GetClassNameW(hwnd, cls, 256)
                    out.append((hwnd, b.value, cls.value, win.client_rect(hwnd)))
        return True

    u.EnumWindows(_cb, 0)
    return out


def _pick_window(keyword: str, min_w: int, min_h: int):
    """挑游戏窗口，别挑到「北斗服务管理器」。

    标题含「北斗」的窗口至少有 2 个（管理器 704x471 + 游戏 1334x797），
    `win.find_by_keyword` 只返回枚举到的第一个，实测抓到管理器上——阶段机
    于是找不到石盘，一路 IDLE，还以为是判据坏了。这里按「客户区够大」+
    「类名带 Maple」两条打分，并把落选原因打出来。
    """
    cands = _enumerate(keyword)
    if not cands:
        return None, []
    scored = []
    for hwnd, title, cls, rect in cands:
        w, h = (rect[2], rect[3]) if rect else (0, 0)
        big = w >= min_w and h >= min_h
        maple = "maple" in cls.lower()
        scored.append(((2 if maple else 0) + (1 if big else 0), hwnd, title, cls, rect))
    scored.sort(key=lambda r: -r[0])
    best = scored[0]
    if best[0] and best[4]:
        return best[1], scored
    return None, scored


# ---------------------------------------------------------------- 服务端回执
def _read_receipt(path: str, offset: int = 0) -> list:
    """读 `server.log` 从 offset 起新增的 `[测谎]` 行。返回去掉时间戳的行。"""
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "rb") as f:
            f.seek(min(offset, os.path.getsize(path)))
            raw = f.read()
    except OSError:
        return []
    txt = raw.decode("utf-8", errors="replace")
    out = []
    for ln in txt.splitlines():
        if "[测谎]" in ln:
            out.append(ln.split("[测谎]", 1)[1].strip())
    return out


# ---------------------------------------------------------------- 帧率/日志
class _Tee:
    """同时写控制台和日志文件（收尾复盘要看全程，不能只有最后几行）。"""

    def __init__(self, *fs) -> None:
        self.fs = fs

    def write(self, s):
        for f in self.fs:
            f.write(s)
        return len(s)

    def flush(self):
        for f in self.fs:
            try:
                f.flush()
            except Exception:
                pass


def _wall():
    """墙钟 `HH:MM:SS.mmm`，与 server.log 的时间戳同精度（毫秒）。"""
    now = time.time()
    return "%s.%03d" % (time.strftime("%H:%M:%S", time.localtime(now)),
                        int(now * 1000) % 1000)


def _arena_rect(stage, frame):
    """当前石盘裁切框；定位器没命中就用帧心 750x500。

    标定只需要「喂给 YOLO 的图尺寸对得上」，所以定位器空手时用帧心近似即可，
    不必等它命中（IDLE 段本来就没有石盘）。
    """
    hit = getattr(getattr(stage, "locator", None), "_last", None)
    h, w = frame.shape[:2]
    if hit is not None:
        try:
            ax, ay, aw, ah = hit.arena()
            ax, ay = max(0, min(int(ax), w - 1)), max(0, min(int(ay), h - 1))
            aw, ah = max(1, min(int(aw), w - ax)), max(1, min(int(ah), h - ay))
            return ax, ay, aw, ah
        except Exception:
            pass
    aw, ah = min(750, w), min(500, h)
    return (w - aw) // 2, (h - ah) // 2, aw, ah


def _measure_loaded(pipe, q, stop, n_frames, include_servo):
    """带载标定：拿真实帧跑「阶段机 + [02b] + [01] + [03] + [04]（+[05]）」一整条
    TRACK 路径，量帧间 dt 折算成真实 fps。

    为什么不能空量（开工量 20 帧那个坑）
    ------------------------------------
    开机 IDLE 段只跑 BitBlt，跟着 vsync 是 ~60fps；一进 TRACK 叠上 YOLO 立刻
    涨到 20~24ms/帧 → 30~45fps。空量出来的 60 传进 `YoloDetector(fps=60)`，等于
    `lag / min_len / max_gap` 全按 60 折算，进局实际 30fps 就错一倍 —— 就是圆盘
    30fps 从 64.7% 掉回 52.9% 那个坑。所以这里**必须带载**量，顺便把 YOLO 权重
    也预热了（首帧含模型加载，单独记下来不参与统计）。

    返回 (fps_p50, fps_p90, dt_ms 数组, 首帧耗时ms)；样本不足返回 (None, None, ..)。
    """
    det, stage, stab = pipe.det, pipe.stage, pipe.stab
    starts, first_ms, tries = [], None, 0
    while len(starts) < n_frames and not stop.is_set() and tries < n_frames * 4:
        tries += 1
        try:
            t_g, frame = q.get(timeout=2.0)
        except queue.Empty:
            break
        if frame is None or min(frame.shape[:2]) < 100:
            continue
        t_s = time.perf_counter()
        stage.update(frame, t_g)              # 阶段机每帧成本也算进去
        ax, ay, aw, ah = _arena_rect(stage, frame)
        arena = frame[ay:ay + ah, ax:ax + aw]
        if arena.size:
            stab.step(arena)
            cands = det.detect(arena, t_g)
            if cands:
                trks = pipe.tracker.update(t_g, arena, cands, stab)
                best = pipe.scorer(trks, t_g)
                if pipe.beam is not None:
                    lk = pipe.beam.update(t_g, best, stab)
                    if lk is not None and include_servo and pipe.servo is not None:
                        pipe.servo.step((ax, ay), arena, lk, t_g)
        t_e = time.perf_counter()
        if first_ms is None:
            first_ms = (t_e - t_s) * 1e3
        starts.append(t_s)
    # 丢掉前两个间隔：第一个含模型加载，第二个含首次 JIT/内存分配
    dts = [starts[i] - starts[i - 1] for i in range(2, len(starts))]
    pipe.reset()                              # 标定期的轨/偏移不进正式局
    if len(dts) < 4:
        return None, None, np.zeros(0), first_ms
    v = np.asarray(dts) * 1e3
    return (1000.0 / float(np.percentile(v, 50)),
            1000.0 / float(np.percentile(v, 90)), v, first_ms)


def run(a) -> int:
    fh = None
    if a.log:
        os.makedirs(a.log, exist_ok=True)
        p = os.path.join(a.log, "live_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))
        fh = open(p, "w", encoding="utf-8")
        sys.stdout = _Tee(sys.stdout, fh)
        print("日志 %s" % p)

    hw = int(a.hwnd) if a.hwnd else 0
    if not hw:
        hw, cands = _pick_window(a.keyword, a.min_size[0], a.min_size[1])
        for sc, h_, t_, cls_, r_ in cands:
            print("  候选 %-8s %-32s %-28s %s" %
                  ("%d 分" % sc, t_[:32], cls_[:28], r_))
        if not hw:
            print("找不到游戏窗口（标题含 %r 且客户区 >= %dx%d）。"
                  % (a.keyword, a.min_size[0], a.min_size[1]))
            print("游戏客户端没开？或者用 --hwnd 直接给句柄。")
            return 1
    rect = win.client_rect(hw)
    if not rect:
        print("窗口句柄无效（最小化？）")
        return 1
    ox, oy, cw, ch = rect
    print("窗口 %r" % win.title_of(hw))
    print("客户区 %dx%d @ (%d,%d)   屏幕 %dx%d"
          % (cw, ch, ox, oy, ctypes.windll.user32.GetSystemMetrics(0),
             ctypes.windll.user32.GetSystemMetrics(1)))
    print("光标 %s   帧内坐标 = 屏幕 - (%d,%d)" % (cursor_pos(), ox, oy))

    grab = ScreenCapture(0, crop=(ox, oy, cw, ch))

    # 抓屏双线程：主线程串行跑「抓屏 16.7ms + tick 27.3ms」= 44ms -> 20.2fps；
    # 拆开后上限 max(16.7, 27.3) ≈ 27ms -> 约 36fps。
    # 依据（probe_fps_drop，离线同批帧降采样）：20fps 下「有输出帧」的准度还有
    # 79.7%、err50 24px，真正崩掉的是覆盖率 81.7% -> 27.2% —— 大量帧根本没输出。
    #
    # 三条线程纪律（capture.py 的 GDI 句柄是懒加载到首次 grab 的线程里的）：
    # 1) `grab()` 只在 _grabber 里调，主线程一次都不碰（首帧也从队列取）；
    # 2) 时间戳在 grab() 返回那一刻记 —— 放主循环里记会被「队列空等待」或
    #    「帧在队列里压过」两头带偏；
    # 3) 退出先 stop.set() + join()，再 release()。
    t0 = time.perf_counter()
    q = queue.Queue(maxsize=1)
    stop = threading.Event()

    def _grabber(g, q, stop, t0):
        while not stop.is_set():
            f = g.grab()
            t_grab = time.perf_counter() - t0
            if q.full():
                try:
                    q.get_nowait()      # 丢旧帧：主线程永远拿最新画面
                except queue.Empty:
                    pass
            q.put((t_grab, f))

    th = threading.Thread(target=_grabber, args=(grab, q, stop, t0), daemon=True)
    th.start()
    try:
        _t, frame = q.get(timeout=2.0)
    except queue.Empty:
        frame = None
    if frame is None or frame.size == 0 or min(frame.shape[:2]) < 100:
        stop.set()
        th.join(timeout=1.0)
        grab.release()
        print("抓屏失败（被独占 / 最小化 / 分辨率变了）")
        return 1
    print("首帧 %dx%d  区域 %s" % (frame.shape[1], frame.shape[0], grab.region()))

    glove = load_glove(a.asset_dir) if a.asset_dir else None
    stage = StageManager(a.asset_dir)
    print("素材目录 %s\n石盘定位 %s   UI 特效 %s"
          % (stage.ui.dir, "可用" if stage.locator.usable else "不可用",
             "可用" if stage.fx.usable else "不可用"))
    if not stage.locator.usable:
        print("警告：石盘定位不可用 -> 阶段机会一直 IDLE，检查 assets_dir")

    if a.send:
        driver = InputDriver(port=a.port, log=print)
        if not driver.ready:
            print("Pico 没握手成功（端口 %r）。先插板子，或先用 --dry。" % driver.port)
            return 1
        print("驱动端口 %s" % driver.port)
        for k in (3, 2, 1):
            print("  %d 秒后接管鼠标…（ESC 取消）" % k)
            time.sleep(1.0)
            if _esc_pressed():
                print("已取消")
                return 0
    else:
        driver = _DryDriver()
        print("干跑：只算不发（--send 才真动鼠标）")

    servo = MouseServo(driver, alpha=a.alpha, max_step=a.max_step,
                       glove_tpl=glove, origin=(ox, oy))

    # 不再把「秒」折算成「帧」：实机帧间隔抖动 60%+，任何折算都会让 t-P 漂掉。
    # 检测器按时间戳取 t-period_sec 那一帧（见 detector._pick_lag）。
    print("整周期 %.3fs（按时间戳取参考帧，不依赖帧率）" % a.period_sec)

    if a.det != "yolo" and a.lock_mode == "direct":
        print("--lock-mode direct 只对 yolo 有意义（旧链一次吐多个候选）")
        return 1
    fps_hint = float(a.fps) if a.fps > 0 else 60.0
    if a.det == "yolo":
        det = YoloDetector(weights=a.weights, imgsz=a.imgsz, fps=fps_hint,
                           device="cpu")
        if a.smooth_win > 0:
            det.set_smooth(a.smooth_win)
        blind = None                 # 问检测器要：(min_len+2)/fps ≈ 0.28s
        print("[01] YOLO  %s  imgsz=%d" % (a.weights, a.imgsz))
    else:
        det = DiscMatchDetector(period_sec=a.period_sec, resp_min=a.resp_min)
        blind = 0.5 * a.period_sec   # 旧链要攒整周期 hist，开头半个周期物理无输出
        print("[01] DiscMatch（旧链，回退开关）")

    pipe = LiePipeline(stage, det, DiscTracker2(), Stabilizer(),
                       beam=BeamFilter(), servo=servo,
                       lock_mode=a.lock_mode, blind_sec=blind)

    calib_fps = 0.0
    if a.det == "yolo":
        # 预热**永远**要跑，不只是要测速时才跑：YOLO 的模型加载（实测 1.6s）+ 首次推理
        # （实测 1.5s，之后每帧 13ms）是一次性成本，`_measure_loaded` 顺手就把它付掉了。
        # 第三局用 `--fps 20` 跳过了这一段，代价是那 3 秒多全砸在 TRACK 第一帧上
        # —— trace 里 n=4004(t=72.130) → n=4005(t=77.298) 一帧跨 5.17s，
        # 服务端 18s 判定窗口因此有 5.17s 鼠标停在 seed 上。
        print("带载预热：%d 帧真实负担（阶段机+[02b]+[01]+[03][04]%s）…"
              % (a.calib_frames, "" if a.send else "+[05]"))
        f50, f90, ms, first_ms = _measure_loaded(
            pipe, q, stop, int(a.calib_frames), include_servo=not a.send)
        if a.fps > 0:
            calib_fps = float(a.fps)
            print("  预热完成（首帧含预热 %.0fms）；帧率按 --fps 指定 %.1f，不采纳测速"
                  % (first_ms or 0.0, calib_fps))
        elif f50 is None:
            calib_fps = 30.0
            print("  样本不足（%d 帧）→ 退回 30fps；可用 --fps 手动覆盖" % len(ms))
        else:
            calib_fps = f50
            print("  dt p50 %.1fms p90 %.1fms  → %.1ffps（保守口径 %.1ffps）"
                  "  首帧含预热 %.0fms"
                  % (np.median(ms), np.percentile(ms, 90), f50, f90,
                     first_ms or 0.0))
            if a.send:
                print("  注：--send 下标定不含串口写入（约 +1~2ms），实跑略低正常")
            if not (20.0 <= calib_fps <= 62.0):
                # 标定值会被折算进 lag/min_len/max_gap，离谱的值等于把判据调坏；
                # 只告警不封顶（机器更慢是真的），留给 --fps 人工兜。
                print("  警告：标定 %.1ffps 超出常见区间 20~62，"
                      "下一局建议 --fps 手动指定" % calib_fps)
        det.set_fps(calib_fps)
        if a.smooth_win > 0:
            det.set_smooth(a.smooth_win)
    if a.det == "yolo":
        print("  YOLO 折算：lags %s  min_len %d  max_gap %d  smooth_win %d"
              "  blind %.2fs"
              % (list(det.lags), det._min_len, det._max_gap,
                 det.smooth_win, det.blind_sec))

    log_off = os.path.getsize(a.server_log) if os.path.isfile(a.server_log) else 0
    dump = a.dump
    if dump:
        os.makedirs(dump, exist_ok=True)

    # t0 在启抓屏线程时就已经定下（_grabber 用它打时间戳），这里不能重置
    n = 0
    dts = []
    modes = Counter()
    states = Counter()
    saved = set()
    seen_track = False
    seen_count = False
    first_lock = False
    trk = []
    trk_t0 = None
    lock_seq = []     # (t, x, y) 只在 LOCK 帧追加，结算时算速度
    done_t = None
    rec_dir = ""
    rec_n = 0
    min_warned = False
    if a.rec:
        rec_dir = os.path.join(a.rec, "rec_%s" % time.strftime("%H%M%S"))
        os.makedirs(rec_dir, exist_ok=True)

    # 逐帧 trace：rec 每 3 帧抽 1（10fps），离线候选与实机 30fps 根本不是一批，
    # 第 27 局就是这样对不上（离线 6.38s 三候选含真身并选对，实机同刻锁到 244px 外）。
    # csv 只有几十字节/行，64KB 缓冲、退出才 close，主循环不做任何 flush。
    trace_fh = None
    if a.trace:
        trace_fh = open(a.trace, "w", encoding="utf-8", buffering=1 << 16)
        trace_fh.write("n,t,phase,ox,oy,seed_x,seed_y,ax,ay,cands,tracks,"
                       "best_tid,lock_x,lock_y,lock_mode,"
                       "mdx,mdy,cur_x,cur_y,st\n")

        def _trace(t_, cs, trks, best, lock, ox_, oy_, seed_px, arena_xy):
            # `Cand` 只有 conf（没有 score）；[03] 的判真分挂在 track 上。
            # 所以 cands 列写 `x y conf`、tracks 列写 `tid qx qy score n miss`：
            # 「真身压根没进 cands」和「进了 cands 但被起轨/选轨放跑」是两种病，
            # 这两列分开看才判得出来。
            # seed/arena 四列是第 28 局逼出来的：那局种子轨落在 (252,297)，
            # 而同一批 COUNT 帧离线复算 seed 是 (384,225)，(252,297) 处连一个
            # >210 的白像素都没有 —— 到底是 stage 给了别的值，还是坐标换算错，
            # 只有把 seed 与 arena 原点同时记下来才能二分。
            # mdx/mdy/cur_x/cur_y/st 是第 5 局要拆「锁↔绿准心 78px」加的：
            # 本帧实际发给固件的相对位移 + 系统光标换算到盘内 + servo 判到的状态。
            # 光标这列**可能与盘内准星脱钩**（游戏开 Raw Input），只用来对比
            # 「发出位移 vs 下一帧绿准心实际位移」，别当盘内鼠标位置直接用。
            sx = seed_px[0] if seed_px is not None else -1.0
            sy = seed_px[1] if seed_px is not None else -1.0
            ax_, ay_ = (arena_xy if arena_xy is not None else (-1, -1))
            cur = getattr(servo, "last_cursor", None)
            trace_fh.write(
                "%d,%.3f,TRACK,%.1f,%.1f,%.0f,%.0f,%d,%d,%s,%s,%d,"
                "%.1f,%.1f,%s,%d,%d,%.1f,%.1f,%s\n" % (
                    n + 1, t_, ox_, oy_, sx, sy, ax_, ay_,
                    "|".join("%.0f %.0f %.2f" % (c.cx, c.cy, c.conf) for c in cs),
                    "|".join("%d %.0f %.0f %.2f %d %d"
                             % (x.tid, x.qx, x.qy, x.score, x.n, x.miss)
                             for x in trks),
                    best.tid if best is not None else -1,
                    lock.x if lock is not None else -1.0,
                    lock.y if lock is not None else -1.0,
                    lock.mode if lock is not None else "NONE",
                    getattr(servo, "last_dx", 0), getattr(servo, "last_dy", 0),
                    cur[0] if cur is not None else -1.0,
                    cur[1] if cur is not None else -1.0,
                    getattr(servo, "last_state", "UNKNOWN")))

        pipe.on_tick = _trace
        print("逐帧 trace -> %s" % a.trace)
    print("\n>>> 就绪，可以输入 !devtest 了（现在开始盯屏）")
    print("%5s %7s %-6s %-15s %-22s %-9s %6s" %
          ("帧", "t(s)", "phase", "arena", "lock", "state", "rec"))
    last = 0.0
    try:
        while True:
            now = time.perf_counter()
            if now - t0 > a.sec:
                print("到 --sec %.0fs，收尾" % a.sec)
                break
            if _esc_pressed():
                print("ESC 停止")
                break

            try:
                t_grab, frame = q.get(timeout=1.0)
            except queue.Empty:
                continue
            # 窗口最小化时 client_rect 变成 (-32000,-32000,0,0)，grab 只拿到 1x1，
            # 后面 cv2.resize 会抛 `!dsize.empty()` 把整局崩掉（第 17 局第一次就崩在这）。
            # 这里先拦住，等窗口恢复后自动接着跑。
            if frame is None or frame.size == 0 or min(frame.shape[:2]) < 100:
                if not min_warned:
                    sh = frame.shape[:2] if frame is not None else (0, 0)
                    print("  窗口最小化/尺寸异常（帧 %dx%d），恢复窗口后自动继续" % sh)
                    min_warned = True
                time.sleep(0.2)
                continue
            min_warned = False
            # 时间戳用抓屏那一刻（_grabber 记的），不用在这里补算：
            # 排队的帧等待时间各不相同，用 now-t0 会把间隔统计和 hist 取样一起带偏。
            t = t_grab
            out = pipe.tick(frame, t)
            n += 1
            dtf = t - last
            last = t
            dts.append(dtf)

            phase = stage.phase
            # 墙钟对齐：server.log 只有「封包 / 回执」两个时刻 + elapsed=18.01s，
            # 第三局靠 24.955s 与 18.01s 的差值反推「服务端 18s 窗口起点 ≈ 我们进 COUNT」，
            # 差 0.1s 结论就可能翻。这三行把 COUNT / TRACK / 首个 LOCK 的绝对时刻打出来，
            # 下一局直接和 server.log 对，不用再反推。
            if phase == "COUNT" and not seen_count:
                seen_count = True
                print("  >>> 进 COUNT  墙钟 %s（t=%.2fs）" % (_wall(), t))
            if phase == "TRACK":
                trk.append(dtf)
                if not seen_track:
                    seen_track = True
                    trk_t0 = t
                    print("  >>> 进 TRACK（t=%.2fs）开始跟  墙钟 %s" % (t, _wall()))

            # COUNT 全录（[01] 的 hist 源头，没有它复算不了）；TRACK 每 3 帧 1 张。
            # 第 14 局是「逐帧写盘 + servo 大步阻塞」叠加才把 TRACK 拖到 17.2fps；
            # 现在抓屏已拆到独立线程，1/3 频率写盘只掉几 fps，换来实机可离线复算。
            # 顺带一个便宜处：TRACK 前 0.5P~1P 要对齐的 t-P 参考帧全在 COUNT 段里，
            # 所以「盲区交棒后那 2.9 秒」这 1/3 抽存复算几乎无损；t>=P 之后参考帧
            # 间距变成 ~100ms（实机当时 ~33ms），那边只拿来看峰位分布，别当精度口径。
            if rec_dir and (phase == "COUNT" or (phase == "TRACK" and n % 3 == 0)):
                hit = getattr(stage.locator, "_last", None)
                if hit is not None:
                    ax, ay, aw, ah = hit.arena()
                    sub = frame[ay:ay + ah, ax:ax + aw]
                    if sub.size:
                        cv2.imwrite(os.path.join(rec_dir, "%05d_%07.3f.jpg" % (n, t)),
                                    sub, [cv2.IMWRITE_JPEG_QUALITY, 95])
                        rec_n += 1

            if phase == "DONE" and done_t is None:
                done_t = t
                print("  >>> 进 DONE（t=%.2fs）结算" % t)
                if trk:
                    v = np.array(trk) * 1000.0
                    p50 = float(np.percentile(v, 50))
                    fps_t = 1000.0 / p50 if p50 > 0 else 0.0
                    print("  TRACK 段 %d 帧 / %.1fs，帧间隔 p50 %.1fms（%.1ffps）p95 %.1fms"
                          % (len(trk), t - (trk_t0 or t), p50, fps_t,
                             np.percentile(v, 95)))
                    if calib_fps > 0:
                        dev = fps_t / calib_fps - 1.0
                        print("    标定 %.1ffps vs 本局 %.1ffps（%+.0f%%）%s"
                              % (calib_fps, fps_t, dev * 100,
                                 "" if abs(dev) < 0.2 else
                                 "  → 偏差大，下一局可 --fps %.0f" % fps_t))
                if a.send:
                    print("  （--send 下会自动点「确认」，鼠标自己动是正常流程）")
                if len(lock_seq) > 4:
                    # lock 速度是最早暴露「锁飞」的指标：真身是走走停停的
                    # （rec_success 真值 0.5s 分箱 p50 14 / p90 144 px/s、52% 帧 <20），
                    # 锁飞时会稳定在 150+ px/s —— 说明咬的是匀速漂移的水波纹理。
                    L = np.array(lock_seq)
                    lt, lx, ly = L[:, 0], L[:, 1], L[:, 2]
                    dv = []
                    for b in np.arange(lt[0], lt[-1] - 0.5, 0.5):
                        m0 = (lt >= b) & (lt < b + 0.5)
                        m1 = (lt >= b + 0.5) & (lt < b + 1.0)
                        if m0.sum() < 2 or m1.sum() < 2:
                            continue
                        dv.append(float(np.hypot(lx[m1].mean() - lx[m0].mean(),
                                                 ly[m1].mean() - ly[m0].mean())) / 0.5)
                    if dv:
                        dv = np.array(dv)
                        fr = (np.hypot(np.diff(lx), np.diff(ly)) /
                              np.maximum(np.diff(lt), 1e-6))
                        print("  lock 速度 0.5s分箱 p50 %.0f p90 %.0f px/s"
                              "（逐帧 p50 %.0f）  [真身参考 14/144，超 150 = 咬水波]"
                              % (np.median(dv), np.percentile(dv, 90),
                                 np.median(fr)))
                        # 步长比速度更早暴露「锁飞」：第 17 局（64.7%）p90 47.6，
                        # 第 18 局（36.6%）p90 118.0、>150px 大跳 6 次 —— 一次假峰
                        # 清不掉就会连飞几秒。没有录制帧也能一眼看出这局稳不稳。
                        step = np.hypot(np.diff(lx), np.diff(ly))
                        print("  lock 步长 p50 %.1f p90 %.1f max %.0f px（>120px %d 次）"
                              "  [步长 p90<50 才叫稳：17 局 47.6 / 18 局 118.0]"
                              % (np.median(step), np.percentile(step, 90),
                                 step.max(), int((step > 120).sum())))
            # 一局一跑：DONE 之后不管阶段机又漂到哪，settle 到点就收
            if done_t is not None and t - done_t > a.settle:
                print("结算 %.1fs，收尾" % (t - done_t))
                break

            if out is not None:
                modes[out.mode] += 1
                states[servo.last_state] += 1
                if out.mode == "LOCK":
                    lock_seq.append((t, out.x, out.y))
                    if not first_lock:
                        first_lock = True
                        print("  >>> 首个 LOCK（t=%.2fs）墙钟 %s" % (t, _wall()))

            if dump and phase in ("COUNT", "TRACK", "DONE") and phase not in saved:
                saved.add(phase)
                p = os.path.join(dump, "live_%s_%04d.png" % (phase, n))
                cv2.imwrite(p, frame)
                print("  dump %s" % p)

            if n % a.log_every == 0 or (out is not None and out.mode == "LOCK" and n % 6 == 0):
                # arena 列打真实值（原来硬编码 "-"）：第二局就是靠 dump 帧才发现
                # 「arena 定位失败」是误判 —— 实际 score 0.829~0.843、arena 正常，
                # 只是这列没打出来，白白怀疑了一轮定位器。
                hit = getattr(stage.locator, "_last", None)
                ar = ("%d,%d,%dx%d" % hit.arena()) if hit is not None else "-"
                if out is not None:
                    print("%5d %7.2f %-6s %-15s (%.0f,%.0f,%-5s) %-9s %6d"
                          % (n, t, phase, ar, out.x, out.y, out.mode,
                             servo.last_state, rec_n))
                else:
                    print("%5d %7.2f %-6s %-15s %-22s %-9s %6d"
                          % (n, t, phase, ar, "-", servo.last_state, rec_n))

            # 不再按 60fps 节拍 sleep：现在循环由队列驱动，主线程处理完就取最新帧，
            # 帧率 = min(抓屏, tick) 的瓶颈。加 sleep 只会让帧在队列里白等一轮。
    except KeyboardInterrupt:
        print("Ctrl-C 停止")
    finally:
        stop.set()              # 先停抓屏线程，再放 GDI 句柄（否则 release 后它还在 BitBlt）
        th.join(timeout=1.0)
        grab.release()
        if trace_fh is not None:
            trace_fh.close()    # 全程不 flush，退出时一次落盘

    if dts:
        arr = np.array(dts) * 1000.0
        print("\n共 %d 帧 / %.1fs  帧间隔 p50 %.1fms p95 %.1fms  有效 %.1ffps"
              % (n, time.perf_counter() - t0, np.percentile(arr, 50),
                 np.percentile(arr, 95), 1000.0 / max(1e-6, np.median(arr))))
    print("lock %s   last_state %s" % (dict(modes), dict(states)))
    if rec_dir:
        with open(os.path.join(rec_dir, "meta.txt"), "w", encoding="utf-8") as f:
            f.write("period_sec=%.4f\nrec=%d\nt0=%.3f\n"
                    "arena=%s\nwin=%dx%d@(%d,%d)\n"
                    % (a.period_sec, rec_n, t0,
                       stage.locator._last.arena() if getattr(stage.locator, "_last", None) else None,
                       cw, ch, ox, oy))
        print("录制 %d 帧 -> %s" % (rec_n, rec_dir))

    time.sleep(1.2)   # 等回执落盘
    lines = _read_receipt(a.server_log, log_off)
    if lines:
        print("\n--- 服务端回执 ---")
        for ln in lines:
            print("  " + ln)
    else:
        print("\n服务端没有新的 [测谎] 行（日志路径 %s；这局是手动触发的吗？）"
              % a.server_log)
    if fh:
        fh.flush()
    return 0


# ---------------------------------------------------------------- 自测
def selftest() -> int:
    """无窗口、无硬件。验：替身驱动 / origin 换算 / 回执解析 / 总装接线。"""
    fails = []

    def chk(name, ok, extra=""):
        print("  [%s] %s  %s" % ("ok  " if ok else "FAIL", name, extra))
        if not ok:
            fails.append(name)

    print("run_live selftest")

    # 1. 替身驱动只记账
    d = _DryDriver()
    d.move_by(3, 4)
    d.move_by(0, 0)
    chk("替身驱动只记账不发包", d.moves == 1 and abs(d.px - 5.0) < 1e-6,
        "moves=%d px=%.1f" % (d.moves, d.px))

    # 2. origin 换算：屏幕 -> 帧内 -> 盘内。lock 比准心右 10、下 20 就该 move(10,20)
    frame = np.full((500, 750, 3), 60, np.uint8)     # 全灰 -> 无绿准心 -> 走兜底分支
    origin, arena_xy = (100, 50), (308, 134)
    real_pos = (origin[0] + arena_xy[0] + 40, origin[1] + arena_xy[1] + 60)
    d2 = _DryDriver()
    d2.position = lambda: real_pos                   # 假装系统光标停在那里
    srv = MouseServo(d2, alpha=1.0, max_step=40, origin=origin)
    from core.lie.schema import TargetLock
    srv.step(arena_xy, frame, TargetLock(50.0, 80.0, "LOCK", 0.9))
    chk("origin 兜底换算 (10,20)", (d2.moves == 1 and abs(d2.px - 22.36) < 0.01),
        "px=%.2f" % d2.px)

    # 3. alpha=1.0 直追：lock 跳一下，位移应等于全差（不平滑）
    d3 = _DryDriver()
    d3.position = lambda: (origin[0] + arena_xy[0], origin[1] + arena_xy[1])
    srv3 = MouseServo(d3, alpha=1.0, max_step=40, origin=origin)
    srv3.step(arena_xy, frame, TargetLock(0.0, 0.0, "LOCK", 0.9))
    srv3.step(arena_xy, frame, TargetLock(40.0, 0.0, "LOCK", 0.9))
    chk("alpha=1.0 单帧追上 40px", abs(d3.px - 40.0) < 1e-6, "px=%.1f" % d3.px)

    # 4. 回执解析
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_selftest_server.log")
    with open(p, "w", encoding="utf-8") as f:
        f.write("2026-12-04 12:00:00.000 [ INFO] ==> [测谎] 已下发原生封包 sessionId=9\n")
        f.write("noise\n")
        f.write("2026-12-04 12:00:25.000 [ INFO] ==> [测谎] 收到回执 sessionId=9 "
                "status=PASSED hitRatio=100.0% passRatio=60%\n")
    got = _read_receipt(p, 0)
    os.remove(p)
    chk("回执解析出 2 行且含 status", len(got) == 2 and "status=PASSED" in got[1],
        str(got[-1][:40]))

    # 5. 总装接线：NullDetector 无候选，30 帧不抛异常
    class _FakeStage:
        phase = "TRACK"

        def update(self, frame_bgr, t):
            from core.lie.stage_seed import StageOut
            return StageOut("TRACK", (0, 0), frame_bgr, None, None)

        def reset(self):
            pass

    d4 = _DryDriver()
    pipe = LiePipeline(_FakeStage(), NullDetector(), DiscTracker2(), Stabilizer(),
                       beam=BeamFilter(), servo=MouseServo(d4, origin=(0, 0)))
    ok = True
    try:
        for i in range(30):
            pipe.tick(frame, i / 60.0)
    except Exception as e:                      # noqa: BLE001
        ok = False
        print("    异常：%r" % (e,))
    chk("总装 30 帧无异常", ok)

    # 6. ready 是 property，别写成 driver.ready()（实机踩过，3 秒就退出）
    chk("InputDriver.ready 是属性", isinstance(InputDriver.ready, property))

    print("\n自测 %d 项，失败 %d 项" % (6, len(fails)))
    return 1 if fails else 0


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--send", action="store_true", help="真接管鼠标（默认干跑）")
    ap.add_argument("--dry", action="store_true", help="显式干跑（本来就是默认）")
    ap.add_argument("--keyword", default=DEFAULT_KEYWORD)
    ap.add_argument("--hwnd", type=int, default=0)
    ap.add_argument("--min-size", type=int, nargs=2, default=(1000, 700),
                    metavar=("W", "H"), help="客户区下限，用于把服务管理器筛掉")
    ap.add_argument("--sec", type=float, default=45.0, help="最长运行秒数")
    ap.add_argument("--settle", type=float, default=4.0, help="进 DONE 后再等几秒收尾")
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--max-step", type=int, default=40)
    ap.add_argument("--period-sec", type=float, default=6.2667,
                    help="整周期物理时长（秒）= 376 帧 @60fps。按时间戳取参考帧。"
                         "别用 6.277（=376/59.9）：实测 376 帧跨度 6.2673s，"
                         "取帧判据边界在 6.2757，超 1.3ms 就有 67%% 的帧取早一帧，"
                         "P..2P 从 75.3%% 掉到 18.9%%")
    ap.add_argument("--resp-min", type=float, default=0.5,
                    help="跨周期对齐响应门限。实机按时间戳取到正确参考帧后 "
                         "phaseCorrelate 实测 p50 0.88（原先 0.07 是参考帧错位造成的）")
    ap.add_argument("--port", default="", help="Pico 串口，空=自动找")
    ap.add_argument("--asset-dir", default="")
    ap.add_argument("--dump", default="", help="存 COUNT/TRACK/DONE 首帧的目录")
    ap.add_argument("--rec", default="",
                    help="把 COUNT+TRACK 段每帧石盘裁切存盘（JPEG），供离线复算")
    ap.add_argument("--trace", default="",
                    help="逐帧候选/选轨 csv（诊断实机 30fps 现场用，约每帧 1 行）。"
                         "rec 每 3 帧抽 1 张＝10fps，离线候选与实机 30fps 对不上；"
                         "这份 trace 才是实机真实现场。")
    ap.add_argument("--log", default="logs", help="整局日志目录，空=不写")
    ap.add_argument("--server-log", default=DEFAULT_LOG)
    ap.add_argument("--log-every", type=int, default=20)
    ap.add_argument("--det", default="yolo", choices=("yolo", "discmatch"),
                    help="[01] 检测器：yolo=单帧可检（默认）/ discmatch=旧链（回退开关，"
                         "旧代码一行没删）")
    ap.add_argument("--weights", default="logs/lie_runs/lie_try_v1/weights/best.pt",
                    help="YOLO 权重（相对 cwd）")
    ap.add_argument("--imgsz", type=int, default=640,
                    help="YOLO 输入尺寸。640 是已验精度的默认；512/448 只省算力、精度未验")
    ap.add_argument("--fps", type=float, default=0.0,
                    help="YOLO 帧率。0=开机带载标定（默认，真跑一段量真实吞吐）；"
                         ">0 直接覆盖，跳过标定")
    ap.add_argument("--calib-frames", type=int, default=20,
                    help="带载标定的帧数（默认 20）")
    ap.add_argument("--smooth-win", type=int, default=0,
                    help="平滑窗。0=按实测 fps 折算（60fps→9 / 30fps→5，滞后~67ms）")
    ap.add_argument("--lock-mode", default="track",
                    choices=("track", "direct", "center", "seed"),
                    help="B 类实验：center=死锁盘心(375,250)、"
                         "seed=死锁 COUNT 末白形质心；默认 track 为现役")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.dry and a.send:
        print("--dry 与 --send 二选一")
        return 1
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
