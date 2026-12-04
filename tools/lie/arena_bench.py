"""M3 靶场闭环：在浏览器「滑鼠」页上跑 `[03] -> [04] -> [05]`，验接线不验判据。

为什么不用 `StageManager`
------------------------
`StageManager.update()` 靠 `ArenaLocator` 找 `chrome_dialog.png`（**768x600 带游戏
外框**）。浏览器页里没有这层外框 —— 页是「白卡片 + 750x33 标题条 + 750x500 石盘」，
模板必然 0 命中。所以这里换「**暗区最大连通域 bbox**」定位石盘：页面底色
`#f5f5f7` 很亮、石盘很暗，闭运算填洞后取最像 750x500 的那块连通域，
不用模板、不用手填坐标。阶段机在 M2 已由 `replay_cycles.py` 验过（20/20 锁种 100%），
M3 直接用一个鸭子型 `_BenchStage` 告诉总装"现在是 TRACK"。

为什么 [01] 用 `TruthDetector`
-----------------------------
真身单帧判不出来是物理结论（见 `core/lie/detector.py` 的说明），M3 要验的是
**接线**：坐标换算、增益限幅、COAST 不跳变、点击落点。喂真值才能把 [03][04][05]
单独隔离出来。丢检用 `TruthDetector` 的 callable 返回 `None` 表达，假候选用
`_WithDecoy` 这个 10 行夹具包一层 —— 不另写第二套检测器。

靶场的两个已知限制（实测口径，别拿它当终验）
-------------------------------------------
1. 页面**不画绿十字准心**：`#arena.is-playing canvas{cursor:none}` 只是把系统光标
   藏了，没有自绘准星。所以 `[05]` 在这里走的是 `driver.position()` 兜底分支，
   绿准心分支要用 `--selftest` 的合成图覆盖，真机才算终验。
2. `pointerLock:!1`（配置里关着），`GetCursorPos()` 读数有效 —— 这是靶场能用的前提。

安全
----
默认 `--dry`：只读光标、只算不发，打印坐标与 `last_state`。`--send` 才真动鼠标，
动之前 3 秒倒计时，运行中 **ESC 随时停**。

用法
----
    python tools/lie/arena_bench.py --dry            # 先看坐标换算
    python tools/lie/arena_bench.py --send --sec 12  # 真闭环
    python tools/lie/arena_bench.py --selftest       # 无窗口、无硬件
"""

import argparse
import ctypes
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2
import numpy as np

from core import window as win
from core.capture import ScreenCapture
from core.input_driver import cursor_pos
from core.lie.beam import BeamFilter
from core.lie.detector import TruthDetector
from core.lie.pipeline import LiePipeline
from core.lie.schema import Cand
from core.lie.servo import MouseServo, detect_crosshair_or_glove, load_glove
from core.lie.stabilizer import Stabilizer
from core.lie.stage_seed import StageOut
from core.lie.tracker import DiscTracker2

ARENA_W, ARENA_H = 750, 500
DEFAULT_KEYWORD = "滑鼠"
DEFAULT_ASSET_DIR = os.path.join(ROOT, "assets", "lie_ui")

# 目标轨迹：峰速压在 200px/s 上下（真机 spec `speed=110` 的 2 倍，留足余量）。
TARGET_MARGIN = 90


# ------------------------------------------------------------------ 工具
def esc_pressed() -> bool:
    """ESC 是否按下（异步键态，不吞键）。"""
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)


def find_arena_bbox(frame_bgr, target_w: int = ARENA_W,
                    target_h: int = ARENA_H):
    """暗区里找最像 750x500 的那块连通域，返回 (x, y, w, h) 或 None。

    尺寸窗 `600~900 x 400~600` 是为了滤掉浏览器深色地址栏 / 滚动条 / 标签条
    这类细长暗块（它们宽或高必然出窗）。面积 `>200k` 再挡一层碎块。

    **必须夹边界**：`close(15,15)` 会把石盘上方标题栏那行黑字（"谎言探测仪"）
    和石盘桥接成一个连通域，bbox 往上虚胖 21px（实测 297 vs 真值 318）。

    夹边用**行纹理方差**而不是暗像素占比：标题栏是纯色平条（std≈0），石盘是
    岩石纹理（std 40+），倒计时白光也拉高方差 —— 这个判据跟画面内容无关，
    而"暗像素占比"会被白光/亮场打穿（实测把 500 高夹成 474）。取包含中心的
    那一段连续高方差行就是石盘。
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return None
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    dark = (gray < 140)
    mask = (dark.astype(np.uint8) * 255)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    best, best_err = None, 1e9
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if 600 <= w <= 900 and 400 <= h <= 600 and area > 200_000:
            err = abs(w - target_w) + abs(h - target_h)
            if err < best_err:
                best, best_err = (int(x), int(y), int(w), int(h)), err
    if best is None:
        return None

    x, y, w, h = best
    tex = gray[y:y + h, x:x + w].std(axis=1) > 15.0
    cy = h // 2
    if not tex[cy]:
        return best
    top, bot = cy, cy
    while top - 1 >= 0 and tex[top - 1]:
        top -= 1
    while bot + 1 < h and tex[bot + 1]:
        bot += 1
    if bot - top + 1 < 50:
        return best
    return (x, y + top, w, bot - top + 1)


class _Grabber:
    """抓客户区帧。优先窗口 BitBlt，退回整屏裁客户区。

    浏览器是 GPU 合成，`BitBlt(hwnd)` 在 QQ 浏览器上抓出来**整帧 255**（实测
    mean=255.0 / min=max=255）；同一时刻 `BitBlt(屏幕DC, 客户区)` 完全正常。
    所以先试窗口，发现整帧方差 < 2（纯色）就自动降级到整屏抓取 —— 后者要求
    窗口没被别的窗口盖住，降级时会打一行提示。
    """

    def __init__(self, hwnd: int, rect) -> None:
        self.hwnd = int(hwnd)
        self.rect = tuple(int(v) for v in rect)
        self.cap = ScreenCapture(self.hwnd)
        self.mode = "win"

    def grab(self):
        f = self.cap.grab()
        if f is not None and f.size and float(cv2.cvtColor(
                f, cv2.COLOR_BGR2GRAY).std()) >= 2.0:
            return f
        if self.mode == "win":
            self.cap.close()
            ox, oy, w, h = self.rect
            self.cap = ScreenCapture(0, crop=(ox, oy, w, h))
            self.mode = "screen"
            print("  [抓屏] 窗口 BitBlt 是纯色（浏览器 GPU 合成），"
                  "降级整屏裁客户区（别让别的窗口盖住它）")
        return self.cap.grab()

    def close(self) -> None:
        self.cap.close()


def target_at(t: float, mode: str = "lissajous",
              w: int = ARENA_W, h: int = ARENA_H) -> tuple:
    """靶场目标位置（**盘内坐标**）。三个形状峰速都 < 210px/s。"""
    cx, cy = w / 2.0, h / 2.0
    ax, ay = w / 2.0 - TARGET_MARGIN, h / 2.0 - TARGET_MARGIN
    if mode == "circle":
        r = min(ax, ay) * 0.85
        a = 2 * math.pi * t / 7.0
        return cx + r * math.cos(a), cy + r * math.sin(a)
    if mode == "sine":
        return (cx + ax * 0.92 * math.sin(2 * math.pi * t / 9.0),
                cy + ay * 0.35 * math.sin(2 * math.pi * t / 3.5))
    # lissajous（默认）：两轴周期 9s / 13s，避免 1:1 退化成直线
    return (cx + ax * 0.92 * math.sin(2 * math.pi * t / 9.0),
            cy + ay * 0.88 * math.sin(2 * math.pi * t / 13.0 + math.pi / 3))


class _PathTruth:
    """可调用真值：目标轨迹 + 按概率丢检（模拟 15% 漏检）。"""

    def __init__(self, mode: str = "lissajous", drop: float = 0.0, seed: int = 0):
        self.mode = mode
        self.drop = float(drop)
        self.rng = np.random.default_rng(seed)
        self.n = 0
        self.n_drop = 0

    def __call__(self, t: float):
        self.n += 1
        if self.drop > 0 and self.rng.random() < self.drop:
            self.n_drop += 1
            return None
        return target_at(t, self.mode)

    def reset(self):
        self.n = self.n_drop = 0


class _WithDecoy:
    """在真值候选之外塞一个**慢速**（150px/s，落进 V 带）假候选。

    远处快跑的假候选会被 `[03]` 的速度项直接压到 0 分，测不出 `[04]` 的
    `jump_gate`；这里故意让他"像真的"，逼防跳变门限出手。
    """

    def __init__(self, base, t0: float = 5.0, period: float = 8.4,
                 radius: float = 200.0) -> None:
        self.base = base
        self.t0 = float(t0)
        self.period = float(period)
        self.radius = float(radius)
        self.n = 0

    def detect(self, arena_bgr, t: float):
        cs = list(self.base.detect(arena_bgr, t))
        if t >= self.t0:
            a = 2 * math.pi * (t - self.t0) / self.period
            cs.append(Cand(ARENA_W / 2.0 + self.radius * math.cos(a),
                           ARENA_H / 2.0 + self.radius * math.sin(a),
                           131.0, 131.0, 0.98))
            self.n += 1
        return cs


class _BenchStage:
    """鸭子型阶段机：固定报 TRACK，可选在 `click_t` 报一次 DONE 去点按钮。

    只实现 `LiePipeline` 用到的 `update(frame, t)` / `reset()`，不碰真判定。
    """

    def __init__(self, click_xy=None, click_t: float = 1e9) -> None:
        self.bbox = None
        self.click_xy = click_xy
        self.click_t = float(click_t)
        self._fired = False

    def reset(self) -> None:
        self._fired = False

    def update(self, frame_bgr, t: float) -> StageOut:
        if self.bbox is None or frame_bgr is None:
            return StageOut("IDLE", None, None, None, None)
        ax, ay, aw, ah = self.bbox
        ah = min(ah, frame_bgr.shape[0] - ay)
        aw = min(aw, frame_bgr.shape[1] - ax)
        crop = frame_bgr[ay:ay + ah, ax:ax + aw]
        if self.click_xy is not None and t >= self.click_t:
            return StageOut("DONE", None, None, None, self.click_xy)
        return StageOut("TRACK", (ax, ay), crop, None, None)


class _NullDriver:
    """`--dry` 用：只读真实光标、只记账，一条报文都不发。"""

    def __init__(self) -> None:
        self.n_move = 0
        self.sum_dx = self.sum_dy = 0
        self.last = (0, 0)
        self.clicked = None
        self.agree = 0
        self.total = 0

    def position(self):
        return cursor_pos()

    def move_by(self, dx: int, dy: int) -> None:
        self.n_move += 1
        self.sum_dx += dx
        self.sum_dy += dy
        self.last = (dx, dy)

    def click(self, x=None, y=None, **_kw) -> None:
        self.clicked = (x, y)


def _pct(vals, q):
    return float(np.percentile(vals, q)) if len(vals) else float("nan")


def _fmt(v, nd=1):
    return "n/a" if v != v else ("%.*f" % (nd, v))


# ------------------------------------------------------------------ 主流程
def run(a) -> int:
    hw = win.find_by_keyword(a.keyword)
    if not hw:
        print("找不到标题含 %r 的窗口：先用浏览器打开 tools/lie_ref/滑鼠001.html"
              % a.keyword)
        return 1
    rect = win.client_rect(hw)
    if not rect:
        print("窗口句柄无效（最小化？）")
        return 1
    ox, oy, cw, ch = rect
    print("窗口 %r 客户区 %dx%d @ (%d,%d)" % (win.title_of(hw), cw, ch, ox, oy))

    grab = _Grabber(hw, rect)
    frame = grab.grab()
    if frame is None or frame.size == 0:
        print("抓屏失败（窗口最小化 / 被独占）")
        return 1
    bb = (tuple(a.arena) + (ARENA_W, ARENA_H)) if a.arena else find_arena_bbox(frame)
    if bb is None:
        print("没找到 750x500 暗区：`--arena x,y` 手动指定，或确认页面已渲染石盘")
        if a.dump:
            cv2.imencode(".png", frame)[1].tofile(a.dump)
            print("已把整帧存到 %s" % a.dump)
        return 1
    ax, ay, aw, ah = bb
    print("石盘 bbox = (%d,%d,%d,%d)%s  尺寸误差 %+d x %+d"
          % (ax, ay, aw, ah, "（--arena 指定）" if a.arena else "",
             aw - ARENA_W, ah - ARENA_H))
    if abs(aw - ARENA_W) > 8 or abs(ah - ARENA_H) > 8:
        print("  警告：尺寸偏离 750x500 超过 8px，浏览器可能不是 100% 缩放；"
              "可 Ctrl+0 复位，或用 --arena x,y 手动指定左上角")

    # ---- 驱动
    if a.send:
        from core.input_driver import InputDriver
        driver = InputDriver(log=lambda m: print("  [drv] %s" % m))
        if not driver.port:
            print("`--send` 需要 Pico 板子（没检测到握手通过的串口）。"
                  "先插板子，或改用 `--dry` 只验坐标。")
            return 1
        print("驱动端口 %s" % driver.port)
        for k in (3, 2, 1):
            print("  %d 秒后接管鼠标…（ESC 取消）" % k)
            time.sleep(1.0)
            if esc_pressed():
                print("已取消")
                return 0
    else:
        driver = _NullDriver()

    glove = load_glove(a.asset_dir) if a.asset_dir else None
    servo = MouseServo(driver, alpha=a.alpha, max_step=a.max_step,
                       glove_tpl=glove, origin=(ox, oy))
    truth = _PathTruth(a.path, drop=a.drop, seed=a.seed)
    det = TruthDetector(truth, jitter=a.jitter, seed=a.seed)
    if a.decoy:
        det = _WithDecoy(det, t0=a.decoy_at)
    stage = _BenchStage(click_xy=a.click_xy, click_t=a.click_t)
    stab = Stabilizer()
    tracker = DiscTracker2()
    beam = BeamFilter()
    pipe = LiePipeline(stage, det, tracker, stab, beam=beam, servo=servo)

    print("\n%s：%s 轨迹 %ss，丢检 %.0f%%%s"
          % ("干跑（不发报文）" if not a.send else "实跑（接管鼠标）",
             a.path, a.sec, 100 * a.drop, "，含假候选" if a.decoy else ""))
    print("%5s %9s %9s %8s %9s %7s  %-6s %s"
          % ("t", "目标", "光标", "误差", "锁定", "轨数", "准星", "模式"))
    print("-" * 78)

    errs, coast_jumps, lock_jumps, modes, states = [], [], [], {}, {}
    prev_lock = None
    prev_mode = None
    n_tracks = []
    conv_at = None
    t0 = time.perf_counter()
    period = 1.0 / max(1.0, a.fps)
    nxt = t0
    n_frame = 0
    n_bad_bb = 0

    try:
        while True:
            now = time.perf_counter()
            if now < nxt:
                time.sleep(nxt - now)
            nxt = max(nxt + period, time.perf_counter() - period)
            t = time.perf_counter() - t0
            if t > a.sec or esc_pressed():
                break

            frame = grab.grab()
            if frame is None:
                continue
            # 每 10 帧重定位一次；只有尺寸像 750x500 才采纳，否则沿用上一次
            # （倒计时白光闪一下会让纹理方差判据短暂失效，不能跟着它漂）
            if n_frame % 10 == 0 and not a.arena:
                nb = find_arena_bbox(frame)
                if nb is not None and abs(nb[2] - ARENA_W) <= 8 \
                        and abs(nb[3] - ARENA_H) <= 8:
                    ax, ay, aw, ah = nb
                elif nb is not None:
                    n_bad_bb += 1
            stage.bbox = (ax, ay, aw, ah)
            lock = pipe.tick(frame, t)
            n_frame += 1

            # 真实光标在盘内的位置（**只读**，dry 也能算）
            px, py = driver.position()
            cur = (px - ox - ax, py - oy - ay)
            tx, ty = target_at(t, a.path)
            err = math.hypot(tx - cur[0], ty - cur[1])
            errs.append(err)

            if lock is not None:
                modes[lock.mode] = modes.get(lock.mode, 0) + 1
                # LOST 输出的是 (0,0) 占位，不参与连续性统计（否则恢复那一下
                # 会被记成一次 700px 跳变，把 jump_gate 的账算歪）
                if lock.mode != "LOST":
                    if prev_lock is not None:
                        j = math.hypot(lock.x - prev_lock[0], lock.y - prev_lock[1])
                        if prev_mode == "COAST" or lock.mode == "COAST":
                            coast_jumps.append(j)
                        else:
                            lock_jumps.append(j)
                    prev_lock = (lock.x, lock.y)
                    prev_mode = lock.mode
                else:
                    prev_lock = None
                    prev_mode = "LOST"
            states[servo.last_state] = states.get(servo.last_state, 0) + 1

            live = [tr for tr in tracker.tracks if tr.miss == 0]
            n_tracks.append(len(live))

            if conv_at is None and err <= a.tol and t > 0.6:
                tail = errs[-max(6, int(0.5 * a.fps)):]
                if tail and max(tail) <= a.tol:
                    conv_at = t - len(tail) / a.fps

            if a.verbose and n_frame % 6 == 0:
                print("%5.2f %9s %9s %8.1f %9s %7d  %-6s %s"
                      % (t,
                         "%.0f,%.0f" % (tx, ty),
                         "%.0f,%.0f" % cur,
                         err,
                         "-" if lock is None else "%.0f,%.0f" % (lock.x, lock.y),
                         len(live), servo.last_state,
                         "-" if lock is None else lock.mode))

            # dry：只验"该往哪走"，一条报文都不发
            # 判据是 **伺服想发的方向** 和 **目标-光标** 同号；光标不动时误差恒定，
            # 所以 dry 能验的只有方向，不能验收敛（收敛要 --send）。
            if isinstance(driver, _NullDriver) and servo._fx is not None:
                want_x = servo._fx - cur[0]
                want_y = servo._fy - cur[1]
                err_x, err_y = tx - cur[0], ty - cur[1]
                driver.total += 1
                okx = want_x == 0 or (want_x > 0) == (err_x > 0)
                oky = want_y == 0 or (want_y > 0) == (err_y > 0)
                if okx and oky:
                    driver.agree += 1
    finally:
        grab.close()
        if a.send:
            try:
                driver.close()
            except Exception:
                pass

    dt_all = time.perf_counter() - t0
    if n_bad_bb:
        print("（重定位有 %d 次尺寸不合格被丢弃，沿用上一次 bbox）" % n_bad_bb)
    return _report(a, servo, tracker, driver, truth, errs, coast_jumps,
                   lock_jumps, modes, states, n_tracks, conv_at, dt_all, bb)


def _report(a, servo, tracker, driver, truth, errs, coast_jumps, lock_jumps,
            modes, states, n_tracks, conv_at, dt_all, bb) -> int:
    fps = len(errs) / dt_all if dt_all > 0 else 0.0
    print("-" * 78)
    print("帧数 %d，实测 %.1f fps（目标 %.0f）" % (len(errs), fps, a.fps))

    if a.send:
        settle = [e for e in errs[int(0.6 * a.fps):]]
    else:
        settle = errs[:]
    print("\n[1] 误差（盘内 px）  中位 %s  p95 %s  最大 %s"
          % (_fmt(_pct(errs, 50)), _fmt(_pct(settle, 95)), _fmt(max(errs) if errs else float('nan'))))
    if a.send:
        print("    收敛到 <=%.0fpx 的时刻：%s"
              % (a.tol, "n/a" if conv_at is None else "%.2fs" % conv_at))
    else:
        print("    dry：光标不动，误差恒等于初始距离；看的是「方向一致性」而不是收敛")

    agree = (driver.agree / driver.total) if getattr(driver, "total", 0) else float("nan")
    print("\n[2] 方向一致性 %s（%d/%d 帧 dx,dy 与误差同号）"
          % (_fmt(100 * agree, 0) + "%" if agree == agree else "n/a",
             getattr(driver, "agree", 0), getattr(driver, "total", 0)))
    if not a.send:
        print("    累计记账位移 dx=%+d dy=%+d，共 %d 次 move_by（未发出）"
              % (driver.sum_dx, driver.sum_dy, driver.n_move))

    print("\n[3] LOCK 单帧位移  中位 %s  p95 %s  最大 %s（门限 jump_gate=65）"
          % (_fmt(_pct(lock_jumps, 50)), _fmt(_pct(lock_jumps, 95)),
             _fmt(max(lock_jumps) if lock_jumps else float("nan"))))
    print("    COAST 单帧位移  中位 %s  p95 %s  最大 %s（应 <= v_max*dt）"
          % (_fmt(_pct(coast_jumps, 50)), _fmt(_pct(coast_jumps, 95)),
             _fmt(max(coast_jumps) if coast_jumps else float("nan"))))

    tot = sum(modes.values()) or 1
    print("\n[4] 模式 " + "  ".join("%s %.0f%%" % (k, 100 * v / tot)
                                    for k, v in sorted(modes.items())))
    st = sum(states.values()) or 1
    print("    准星 " + "  ".join("%s %.0f%%" % (k, 100 * v / st)
                                  for k, v in sorted(states.items())))
    print("    活跃轨迹 %d~%d 条（真值单目标，应恒为 1；%s）"
          % (min(n_tracks) if n_tracks else 0, max(n_tracks) if n_tracks else 0,
             "丢检期间可为 0"))
    print("    真值丢检 %d/%d = %.1f%%" % (truth.n_drop, truth.n,
                                          100.0 * truth.n_drop / max(1, truth.n)))

    if a.click_xy is not None:
        exp = (a.click_xy[0], a.click_xy[1])
        # 真实驱动点完就返回、不记账；只有 _NullDriver 会记下点了哪
        got = getattr(driver, "clicked", None)
        print("\n[5] 点击 期望屏幕坐标 (%d,%d)  实际 %s"
              % (exp[0] + servo.origin[0], exp[1] + servo.origin[1],
                 "未记账（真实驱动，请肉眼核对落点）" if got is None
                 else "(%s,%s)" % got))
        if got is not None and got[0] is not None:
            print("    回差 %.1f px" % math.hypot(got[0] - exp[0] - servo.origin[0],
                                                 got[1] - exp[1] - servo.origin[1]))

    ok = True
    if a.send:
        ok &= conv_at is not None
        ok &= bool(lock_jumps) and max(lock_jumps) <= 65
        ok &= bool(coast_jumps) and max(coast_jumps) <= 220 * (1.0 / a.fps) + 8
        ok &= max(n_tracks or [0]) <= 1 + (1 if a.decoy else 0)
    else:
        ok &= agree > 0.95
    print("\n%s" % ("验收通过" if ok else "验收未过"))
    return 0 if ok else 2


# ------------------------------------------------------------------ 自测
def selftest() -> int:
    """无窗口、无硬件。覆盖：找盘 bbox / 绿准心判据 / 轨迹边界 / 总装接线。"""
    fails = []
    total = [0]

    def chk(name, cond, extra=""):
        total[0] += 1
        print("  %s %s%s" % ("[ok  ]" if cond else "[FAIL]", name,
                             ("" if not extra else "  " + extra)))
        if not cond:
            fails.append(name)

    # 1. 找盘：亮底 + 750x500 暗块 + 一条细长暗条（应被尺寸窗滤掉）
    page = np.full((820, 980, 3), 245, np.uint8)
    page[120:620, 140:890] = 40
    page[20:24, 0:980] = 30          # 假地址栏
    bb = find_arena_bbox(page)
    chk("find_arena_bbox 命中 750x500 暗块", bb == (140, 120, 750, 500), str(bb))

    # 2. 绿准心
    dark = np.full((500, 750, 3), 60, np.uint8)
    cv2.line(dark, (300, 190), (300, 210), (80, 235, 90), 3)
    cv2.line(dark, (290, 200), (310, 200), (80, 235, 90), 3)
    st, gx, gy = detect_crosshair_or_glove(dark)
    chk("detect_crosshair_or_glove 认出绿准心", st == "GREEN", "(%s %.0f,%.0f)" % (st, gx, gy))
    chk("绿准心坐标误差 <=2px", abs(gx - 300) <= 2 and abs(gy - 200) <= 2)
    st2, _, _ = detect_crosshair_or_glove(np.full((500, 750, 3), 60, np.uint8))
    chk("无绿准心时回落 UNKNOWN", st2 == "UNKNOWN", st2)

    # 3. 轨迹不出盘
    pts = [target_at(i / 30.0, m) for m in ("lissajous", "circle", "sine")
           for i in range(300)]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    chk("轨迹不出盘（留 90px 边）",
        min(xs) >= TARGET_MARGIN - 1 and max(xs) <= ARENA_W - TARGET_MARGIN + 1
        and min(ys) >= TARGET_MARGIN - 1 and max(ys) <= ARENA_H - TARGET_MARGIN + 1,
        "x[%.0f,%.0f] y[%.0f,%.0f]" % (min(xs), max(xs), min(ys), max(ys)))

    # 4. 总装接线：哑驱动 + 假帧，跑 60 帧看能不能出 LOCK 且速度对得上
    class _Stub:
        def __init__(self):
            self.p = [375.0, 250.0]

        def position(self):
            return (int(self.p[0]), int(self.p[1]))

        def move_by(self, dx, dy):
            self.p[0] += dx
            self.p[1] += dy

        def click(self, x=None, y=None, **_k):
            pass

    frame = np.full((500, 750, 3), 60, np.uint8)
    stage = _BenchStage()
    stage.bbox = (0, 0, ARENA_W, ARENA_H)
    stub = _Stub()
    servo = MouseServo(stub, max_step=40, origin=(0, 0))
    truth = _PathTruth("circle", drop=0.0, seed=1)
    pipe = LiePipeline(stage, TruthDetector(truth), DiscTracker2(),
                       Stabilizer(), beam=BeamFilter(), servo=servo)
    locks = []
    for i in range(90):
        t = i / 60.0
        lock = pipe.tick(frame, t)
        if lock is not None:
            locks.append((t, lock.x, lock.y, lock.mode))
    chk("总装跑 90 帧出 LOCK", bool(locks) and any(x[3] == "LOCK" for x in locks),
        "%d 帧有输出" % len(locks))
    moved = math.hypot(stub.p[0] - 375.0, stub.p[1] - 250.0)
    chk("哑驱动被推动（闭环在动）", moved > 20, "位移 %.1fpx" % moved)
    if locks:
        tail = locks[-30:]
        chk("lock 与光标都非静止",
            max(abs(x[1] - tail[0][1]) for x in tail) > 1
            or max(abs(x[2] - tail[0][2]) for x in tail) > 1,
            "lock 末值 (%.0f,%.0f)" % (tail[-1][1], tail[-1][2]))

    print("\n自测 %d 项，失败 %d 项" % (total[0], len(fails)))
    return 0 if not fails else 2


# ------------------------------------------------------------------ 入口
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只算不发（默认）")
    ap.add_argument("--send", action="store_true", help="真的接管鼠标")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--keyword", default=DEFAULT_KEYWORD)
    ap.add_argument("--arena", default="", help="盘内左上角（帧内坐标）x,y，跳过自动定位")
    ap.add_argument("--asset-dir", default=DEFAULT_ASSET_DIR)
    ap.add_argument("--sec", type=float, default=12.0)
    ap.add_argument("--fps", type=float, default=60.0)
    ap.add_argument("--path", default="lissajous",
                    choices=("lissajous", "circle", "sine"))
    ap.add_argument("--drop", type=float, default=0.0, help="丢检概率 0~1")
    ap.add_argument("--decoy", action="store_true", help="插慢速假候选")
    ap.add_argument("--decoy-at", type=float, default=5.0)
    ap.add_argument("--jitter", type=float, default=0.0, help="真值抖动 sigma(px)")
    ap.add_argument("--alpha", type=float, default=1.0,
                    help="控鼠平滑系数（1.0=直追准心，实测 0.45 会白送 4 个点）")
    ap.add_argument("--max-step", type=int, default=40)
    ap.add_argument("--tol", type=float, default=15.0)
    ap.add_argument("--click-xy", default=None,
                    help="盘内坐标 x,y：到 --click-t 时报 DONE 并点它")
    ap.add_argument("--click-t", type=float, default=1e9)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dump", default="", help="找盘失败时把整帧存这里")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)

    if a.click_xy:
        try:
            a.click_xy = tuple(int(v) for v in a.click_xy.split(","))
            if len(a.click_xy) != 2:
                raise ValueError
        except ValueError:
            print("--click-xy 要写成 x,y")
            return 1
    if a.arena:
        try:
            a.arena = tuple(int(v) for v in a.arena.split(","))
            if len(a.arena) != 2:
                raise ValueError
        except ValueError:
            print("--arena 要写成 x,y")
            return 1
    if a.send and a.dry:
        print("--send 与 --dry 互斥")
        return 1
    if a.selftest:
        return selftest()
    return run(a)


if __name__ == "__main__":
    raise SystemExit(main())
