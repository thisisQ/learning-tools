# -*- coding: utf-8 -*-
"""S0 探针：Pico 鼠标通道 / 绿准星同步 / Raw Input 判定。

这是测谎（lie）方案唯一的硬阻塞项：`input_driver.py` 的鼠标四条命令以前是
猜的（`MR`/`CLICK`/`WHEEL` 固件根本不认），从没实跑过。这个探针要把三件事
钉死，它没结论之前 S1~S4 全部白做。

三个模式：

    python tools/probe_mouse.py                   # 默认 = --selftest，纯离线
    python tools/probe_mouse.py --raw --go        # 连 Pico，真动系统光标
    python tools/probe_mouse.py --crosshair --go  # 连 Pico + 抓游戏窗，验绿准星

**为什么必须显式 --go**：`--raw` 和 `--crosshair` 会真的移动你的鼠标。默认模式
一条串口命令都不发、一个像素都不动，只把要发的报文打印出来。

`--raw` 验四件：
    1  跟随      MM 后系统光标有没有按预期位移
    2  丢步      MM 127 0 ×10 是否累计 1270（背靠背连发会不会被 USB 合并）
    3  加速      快/慢两组同样总位移，比总量 → 判定游戏读的是原始增量还是光标位置
    4  闭环      move_to() 读 GetCursorPos 迭代能不能收敛
    5  时序      60Hz 连发时的实际节拍与单次耗时（这条决定伺服周期够不够）

`--crosshair` 验一件（最关键）：**游戏里那个自绘绿准星跟不跟系统光标一起动**。
    · 两者同步  -> `move_to` 闭环可用，但准星位置仍以屏幕检测为准
    · 只有准星动 -> 系统光标被锁/隐藏，必须走屏幕绿准星闭环（lie 方案的既定路线）
    · 都不动     -> 通道不通，或游戏没在前台
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from core import input_driver as ID  # noqa: E402

FIRMWARE_CMDS = {"ID", "KD", "KU", "PRESS", "MACRO", "RELEASE",
                 "MM", "MC", "MD", "MU", "MW", "PING", "SHOWDISK"}

_OK, _FAIL, _WARN = "[ OK ]", "[FAIL]", "[WARN]"
_n_pass = 0
_n_fail = 0


def _chk(cond, name, detail=""):
    global _n_pass, _n_fail
    if cond:
        _n_pass += 1
        print("%s %s%s" % (_OK, name, ("  " + detail) if detail else ""))
    else:
        _n_fail += 1
        print("%s %s%s" % (_FAIL, name, ("  " + detail) if detail else ""))
    return bool(cond)


# ------------------------------------------------------------------ 离线自检
class _FakeSer:
    """记录 write 调用。**故意不加锁**：这样 `_write` 的锁失效时能看出撕裂。"""

    def __init__(self):
        self.chunks = []
        self.closed = False

    def write(self, b):
        self.chunks.append(bytes(b))
        return len(b)

    def flush(self):
        pass

    def in_waiting(self):
        return 0

    def reset_input_buffer(self):
        pass

    def read(self, n):
        return b""

    def readline(self):
        return b""

    def close(self):
        self.closed = True


def _headless_driver(delay_ms=0):
    """不起串口、不做握手，只装一个假串口。

    不走 `__init__`（它会 `auto_detect()` 去打真板的 ID），字段在这里显式补齐。
    """
    d = ID.InputDriver.__new__(ID.InputDriver)
    d.log = lambda m: None
    d.random_delay_ms = int(delay_ms)
    d.port = "FAKE"
    d.baudrate = 115200
    d.timeout = 0.5
    d.verified = True
    d._ser = _FakeSer()
    d._held = set()
    d._lock = threading.Lock()
    d._rd = None
    d._rd_stop = None
    d._rd_pause = None
    d.watchdog_n = 0
    d.last_msg = ""
    d.paused = False
    return d


def _lines(d):
    return [c.decode("utf-8").strip() for c in d._ser.chunks]


def selftest() -> int:
    print("=" * 72)
    print("probe_mouse --selftest（纯离线：不碰串口、不动光标）")
    print("=" * 72)

    # ---- 1. 协议报文 ----
    print("\n[1] 报文格式（必须与固件 v1.1 一致）")
    d = _headless_driver()
    d.move_by(40, -25)
    d.click(button="left")
    d.click(button="right")
    d.click(button="middle")
    d.mouse_down("left")
    d.mouse_up("left")
    d.wheel(120)
    got = _lines(d)
    want = ["MM 40 -25", "MC 1", "MC 2", "MC 4", "MD 1", "MU 1", "MW 120"]
    _chk(got == want, "全部报文逐字匹配", "%s" % got)
    _chk(all(l.split()[0] in FIRMWARE_CMDS for l in got), "命令名都在固件白名单内")
    _chk(not any(l.split()[0] in ("MR", "CLICK", "WHEEL") for l in got),
         "不再出现固件不认的 MR/CLICK/WHEEL")
    _chk(ID._btn_bits("middle") == 4, "中键位值 = 4（不是 3，3 是左+右）")

    # ---- 2. move_by 拆步 ----
    print("\n[2] move_by 拆步（单包 ±127，超出自动分段）")
    d = _headless_driver()
    d.move_by(300, -300)
    got = _lines(d)
    ok = all(abs(int(p.split()[1])) <= 127 and abs(int(p.split()[2])) <= 127 for p in got)
    _chk(ok, "每包都在 ±127 内", "%s" % got)
    sx = sum(int(p.split()[1]) for p in got)
    sy = sum(int(p.split()[2]) for p in got)
    _chk(sx == 300 and sy == -300, "分段求和还原原位移", "Σ=(%d,%d)" % (sx, sy))

    d = _headless_driver()
    d.move_by(0, 0)
    _chk(_lines(d) == [], "零位移不发包（不浪费伺服周期）")

    # ---- 3. 延时分流 ----
    print("\n[3] 延时分流（键盘拟人 vs 鼠标零延时）")
    d = _headless_driver(delay_ms=8)
    t0 = time.perf_counter()
    for _ in range(30):
        d.key_down("a")
    t_key = (time.perf_counter() - t0) / 30 * 1000
    t0 = time.perf_counter()
    for _ in range(30):
        d.move_by(1, 0)
    t_mouse = (time.perf_counter() - t0) / 30 * 1000
    _chk(t_key > t_mouse, "键盘比鼠标慢（说明 random_delay 只挂在键盘上）",
         "键盘 %.2fms / 鼠标 %.2fms" % (t_key, t_mouse))
    _chk(t_mouse < 0.2, "鼠标单包 <0.2ms（虚拟串口，真板另测）", "%.3fms" % t_mouse)

    # ---- 4. 写锁 ----
    print("\n[4] 串口写锁（多线程并发不能串包）")
    d = _headless_driver()
    errs = []

    def _spam(tag, n=150):
        for i in range(n):
            d._send_raw("MM %d %d" % (i - 75, i % 7))
            d._send_raw("KD %d" % (4 + i % 20))

    ths = [threading.Thread(target=_spam, args=(t,)) for t in range(4)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    chunks = d._ser.chunks
    bad = [c for c in chunks if not c.endswith(b"\n") or c.count(b"\n") != 1]
    if bad:
        errs.append("%d 个包被撕裂，例: %r" % (len(bad), bad[0][:40]))
    _chk(not errs, "无撕裂包", "共 %d 包 / %d 线程并发" % (len(chunks), len(ths)))
    _chk(len(chunks) == 4 * 2 * 150, "包数不多不少", "%d" % len(chunks))

    # ---- 5. move_to 闭环收敛 ----
    print("\n[5] move_to 闭环（模拟指针加速 1.0x / 1.6x）")
    for scale in (1.0, 1.6, 0.7):
        state = {"x": 500.0, "y": 500.0}
        d = _headless_driver()

        def _fake_pos():
            return int(state["x"]), int(state["y"])

        def _fake_move(dx, dy, _s=scale, _st=state):
            # 指针加速的简化模型：实际位移 = 指令 × 比例
            _st["x"] += dx * _s
            _st["y"] += dy * _s

        orig_pos, orig_mb = ID.cursor_pos, d.move_by
        ID.cursor_pos = _fake_pos
        d.move_by = _fake_move
        try:
            d.move_to(900, 300, max_iter=10, tol=2)
        finally:
            ID.cursor_pos = orig_pos
            d.move_by = orig_mb
        ex, ey = abs(state["x"] - 900), abs(state["y"] - 300)
        _chk(ex <= 2 and ey <= 2, "scale=%.1f 收敛到 ±2px" % scale,
             "误差 (%.0f, %.0f)" % (ex, ey))

    # ---- 6. 节流常量一致性 ----
    print("\n[6] 常量 / 配置一致性")
    # 注意：`random_delay_ms` 是 `core/config.py` 的 DEFAULTS，config.json 里通常
    # 不写这一项。所以要比对的是**合并后**的实际生效值，不是原始 json。
    try:
        from core import config as C
        eff = ((C.load().get("input") or {}).get("random_delay_ms"))
        src = "config.py 默认 + config.json 覆盖"
    except Exception as e:
        eff, src = None, "读取失败: %s" % e
    _chk(eff is not None, "生效配置里有 random_delay_ms", "值=%s (%s)" % (eff, src))
    _chk(int(eff or 0) <= 10, "拟人延时 ≤10ms（再大就明显拖慢按键节奏）", "%s ms" % eff)
    _chk(ID.InputDriver.__init__.__defaults__[3] == int(eff or -1),
         "驱动默认值与配置生效值一致",
         "driver=%s / cfg=%s" % (ID.InputDriver.__init__.__defaults__[3], eff))

    # ---- 7. 指针加速开关（只读，不动系统）----
    print("\n[7] 指针加速开关")
    cur = ID.get_mouse_accel()
    _chk(isinstance(cur, tuple) and len(cur) == 3,
         "读到当前指针加速设置", "speed/th1/th2 = %s" % (cur,))
    _chk(callable(ID.disable_mouse_accel) and callable(ID.restore_mouse_accel),
         "disable / restore 两个入口存在", "")
    bak = os.path.exists(ID._ACCEL_BAK)
    _chk(not bak or cur == (0, 0, 0),
         "有备份文件时当前必须是已关状态（否则说明状态错位）",
         "备份=%s 当前=%s" % (bak, cur))
    print("   当前: %s"
          % ("已关（线性，MM 2px 也能响应）" if cur == (0, 0, 0) else "开着（连上 Pico 时自动关）"))
    print("   备份文件 %s %s"
          % (ID._ACCEL_BAK.replace(os.path.dirname(os.path.dirname(
              os.path.abspath(__file__))), "<root>"),
             "存在（上次未还原，下次连上会按它还原）" if bak else "不存在，状态干净"))

    print("\n" + "-" * 72)
    print("离线自检 %d 通过 / %d 失败" % (_n_pass, _n_fail))
    print("-" * 72)
    if _n_fail == 0:
        print("下一步（会真的移动光标，先看好屏幕再执行）：")
        print("    python tools/probe_mouse.py --raw --go")
    return 0 if _n_fail == 0 else 1


# ------------------------------------------------------------------ 硬件
def _connect():
    print("[连接] 扫描 Pico ...")
    d = ID.InputDriver(log=lambda m: print("   " + m))
    if not d.ready:
        print("%s 没找到能握手的 Pico（ID:SingleAutoPico）。先插板子再跑。" % _FAIL)
        print("       已枚举串口: %s" % (ID.list_ports() or "无"))
        return None
    print("[连接] %s 已握手" % d.port)
    return d


def _screen_size():
    import ctypes
    u = ctypes.windll.user32
    return u.GetSystemMetrics(0), u.GetSystemMetrics(1)


def _park(d, x=200, y=400):
    """把光标挪到一个四周都有余量的位置，避免撞屏幕边缘丢步。"""
    d.move_to(x, y, max_iter=10, tol=2)
    time.sleep(0.05)
    return ID.cursor_pos()


def raw(go: bool) -> int:
    if not go:
        print("--raw 会真的移动鼠标。确认后加 --go 重跑：")
        print("    python tools/probe_mouse.py --raw --go")
        print("\n它会把光标挪到 (200,400) 作为起点，测完再挪回原位。")
        return 2

    d = _connect()
    if d is None:
        return 1

    sw, sh = _screen_size()
    home = ID.cursor_pos()
    print("[环境] 屏幕 %dx%d  光标起点 %s" % (sw, sh, home))
    print("[提示] 3 秒后开始动鼠标，Ctrl+C 可取消\n")
    for i in (3, 2, 1):
        print("   %d..." % i)
        time.sleep(1.0)

    try:
        # ---- 1 跟随 ----
        print("\n[1] 跟随：MM 报文有没有真的移动光标")
        p0 = _park(d)
        d.move_by(40, 0)
        time.sleep(0.06)
        p1 = ID.cursor_pos()
        dx = p1[0] - p0[0]
        _chk(dx > 0, "发 MM 40 0 后光标右移", "%s -> %s (Δx=%d)" % (p0, p1, dx))
        return_ratio = dx / 40.0
        print("   实际/指令 = %.2f  (加速已由 InputDriver 关闭，应≈1.00；"
              "偏离说明关闭失败或报文被合并)" % return_ratio)

        # ---- 2 丢步 ----
        print("\n[2] 丢步：背靠背 MM 127 0 ×10")
        _park(d)
        p0 = ID.cursor_pos()
        t0 = time.perf_counter()
        for _ in range(10):
            d.move_by(127, 0)          # 单步，每次一条报文，中间无 sleep
        t_tot = time.perf_counter() - t0
        time.sleep(0.10)
        p1 = ID.cursor_pos()
        dx = p1[0] - p0[0]
        _chk(dx >= 254, "10 包有明显累计位移（没被整体吞掉）", "Δx=%d, 用时 %.1fms" % (dx, t_tot * 1000))
        # 有加速时无法要求精确 1270，只报比例
        print("   累计/指令 = %.2f  (无加速应≈1.00)" % (dx / 1270.0))

        # ---- 3 快慢两组：Raw Input 判定 ----
        print("\n[3] Raw Input 判定：同样 5×MM 20 0，快发 vs 慢发")
        _park(d)
        p0 = ID.cursor_pos()
        for _ in range(5):
            d.move_by(20, 0)            # 快组：无间隔
        time.sleep(0.10)
        fast = ID.cursor_pos()[0] - p0[0]

        _park(d)
        p0 = ID.cursor_pos()
        for _ in range(5):
            d.move_by(20, 0)
            time.sleep(0.05)            # 慢组：50ms 间隔
        time.sleep(0.10)
        slow = ID.cursor_pos()[0] - p0[0]
        diff = abs(fast - slow) / max(1, max(abs(fast), abs(slow)))
        if diff < 0.06:
            verdict = ("快慢一致 → 位移与发送速度无关。**InputDriver 连上时已经把"
                       "「提高指针精确度」关掉了**，这就是预期结果")
        else:
            verdict = ("快慢不一致（快 %d / 慢 %d）→ 指针加速没关掉，"
                       "检查 disable_mouse_accel()" % (fast, slow))
        print("   快组 %d px / 慢组 %d px，差 %.1f%%" % (fast, slow, diff * 100))
        print("   结论: %s" % verdict)
        print("   注意: 这只说明**系统光标**。游戏读 Raw Input 时准星不受加速影响，")
        print("         以 --crosshair 的绿准星位移为准。")

        # ---- 4 闭环 ----
        print("\n[4] 闭环：move_to 迭代收敛")
        tx, ty = int(sw * 0.45), int(sh * 0.5)
        t0 = time.perf_counter()
        d.move_to(tx, ty, max_iter=10, tol=2)
        dt = time.perf_counter() - t0
        fx, fy = ID.cursor_pos()
        err = max(abs(fx - tx), abs(fy - ty))
        _chk(err <= 4, "落点误差 ≤4px", "目标 (%d,%d) 实际 (%d,%d)，%.1fms" % (tx, ty, fx, fy, dt * 1000))

        # ---- 5 60Hz 时序 ----
        print("\n[5] 时序：60Hz 连发 120 拍")
        lat = []
        t_start = time.perf_counter()
        nxt = t_start
        for i in range(120):
            a = time.perf_counter()
            d.move_by(1 if i % 2 == 0 else -1, 0)   # 来回抖 1px，不跑出屏幕
            lat.append((time.perf_counter() - a) * 1000)
            nxt += 1.0 / 60.0
            slp = nxt - time.perf_counter()
            if slp > 0:
                time.sleep(slp)
        real_hz = 120.0 / (time.perf_counter() - t_start)
        lat.sort()
        _chk(real_hz > 55, "实测节拍 >55Hz", "%.1f Hz" % real_hz)
        _chk(lat[int(len(lat) * 0.95)] < 8.0, "单包 P95 <8ms",
             "P50 %.2f / P95 %.2f / max %.2f ms" % (
                 lat[len(lat) // 2], lat[int(len(lat) * 0.95)], lat[-1]))
        print("   伺服预算核对：一拍 16.7ms，写串口占 %.1f%%" %
              (lat[len(lat) // 2] / 16.7 * 100))

    finally:
        try:
            d.move_to(home[0], home[1], max_iter=10)
        except Exception:
            pass
        d.close()
        print("\n[收尾] 光标已归位 %s，串口已关" % (home,))

    print("\n" + "-" * 72)
    print("硬件自检 %d 通过 / %d 失败" % (_n_pass, _n_fail))
    print("-" * 72)
    return 0 if _n_fail == 0 else 1


# ------------------------------------------------------------- 绿准星同步
def green_cands(bgr, scale=1.0, roi=None):
    """列出画面里所有"像准星"的绿色连通块，按形状代价排序。

    判据：`G - max(R,B) > 30` 且 `G > 60`。素材 mean BGR=(18,132,53)；实机渲染是
    **空心圆环**（录屏实测 34×34 / 443 绿像素，填充率 0.38）。

    **不要只取最小代价那一个**：游戏世界/桌面里到处是绿色（树叶、草丛、UI 图标），
    它们的代价能到 0.30~0.48，和准星 0.22 挨得很近。真正可靠的判据是**它会跟着
    鼠标动**，所以调用方要拿候选列表做前后帧位移匹配，而不是赌单帧外观。

    `roi` = (x, y, w, h) 先裁再找，坐标仍返回全帧坐标系。
    """
    import cv2
    ox = oy = 0
    if roi is not None:
        ox, oy = int(roi[0]), int(roi[1])
        bgr = bgr[oy:oy + int(roi[3]), ox:ox + int(roi[2])]
        if bgr.size == 0:
            return []
    b, g, r = cv2.split(bgr)
    b = b.astype(np.int16)
    g = g.astype(np.int16)
    r = r.astype(np.int16)
    mask = (((g - np.maximum(r, b)) > 30) & (g > 60)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _lab, st, cen = cv2.connectedComponentsWithStats(mask, 8)
    exp = 38.0 * float(scale)
    lo, hi = exp * 0.55, exp * 1.45
    out = []
    for i in range(1, n):
        a = int(st[i, cv2.CC_STAT_AREA])
        if a < exp * exp * 0.08:
            continue
        w = int(st[i, cv2.CC_STAT_WIDTH])
        h = int(st[i, cv2.CC_STAT_HEIGHT])
        if not (lo <= w <= hi and lo <= h <= hi):
            continue
        fill = a / float(max(1, w * h))
        cost = (abs(w - exp) + abs(h - exp)) / exp + abs(fill - 0.38) * 2.0
        out.append((round(cost, 3), int(cen[i][0]) + ox, int(cen[i][1]) + oy,
                    a, w, h, round(fill, 2)))
    out.sort()
    return out


def find_crosshair(bgr, scale=1.0, roi=None):
    """单帧只取最像的一个，返回 `(cx, cy, area, w, h)`；没有则 None。

    只用于"有没有"，**不要用它做定位**——静态绿植会抢。定位走 `green_cands`
    + 前后帧位移匹配。
    """
    cs = green_cands(bgr, scale, roi=roi)
    if not cs:
        return None
    _cost, cx, cy, a, w, h, _fill = cs[0]
    return (float(cx), float(cy), a, w, h)


def _match_by_shift(before, after, dx, dy, tol=6.0):
    """在 `after` 里找"相对 `before` 位移 ≈ (dx,dy)"的那一个。

    这是识别准星的唯一可靠办法：静态绿植两帧位置不变，只有光标会跟着指令走。
    """
    best = None
    for b in before:
        for a in after:
            ex = abs((a[1] - b[1]) - dx)
            ey = abs((a[2] - b[2]) - dy)
            if ex <= tol and ey <= tol:
                score = ex + ey + b[0] + a[0]
                if best is None or score < best[0]:
                    best = (score, b, a)
    return best


def _arena_roi(client_w, client_h, pad=40):
    """按 assets_spec 推算石盘在客户区里的位置。

    chrome 768×600 居中、arena 在 chrome 内 (9,32) 处 750×500。UI 比例按客户区
    宽 / 1366 缩放（reference_resolution）。
    """
    s = client_w / 1366.0
    dw, dh = 768.0 * s, 600.0 * s
    left = (client_w - dw) / 2.0 + 9.0 * s
    top = (client_h - dh) / 2.0 + 32.0 * s
    x = max(0, int(left - pad))
    y = max(0, int(top - pad))
    w = min(client_w - x, int(750.0 * s + pad * 2))
    h = min(client_h - y, int(500.0 * s + pad * 2))
    return (x, y, w, h)


def crosshair(go: bool) -> int:
    if not go:
        print("--crosshair 会移动鼠标并抓屏。确认游戏已进测谎石盘后加 --go：")
        print("    python tools/probe_mouse.py --crosshair --go")
        return 2

    import json
    import cv2
    from core import window as win
    from core.capture import ScreenCapture

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = json.load(open(os.path.join(root, "config.json"), encoding="utf-8"))
    hwnd = win.resolve(cfg) or win.find_by_keyword(
        (cfg.get("window") or {}).get("title_keyword", ""))
    if not hwnd:
        print("%s 没找到游戏窗口。先开游戏。" % _FAIL)
        return 1
    print("[窗口] %s  (hwnd=%s)" % (win.title_of(hwnd), hwnd))
    win.bring_to_front(hwnd)
    time.sleep(0.4)

    d = _connect()
    if d is None:
        return 1
    cap = ScreenCapture(hwnd=hwnd)
    home = ID.cursor_pos()

    try:
        # 白图形淡出后（录屏实测 t≈9s 起）石盘里一点绿都没有，绿准星只在
        # 「弹窗刚开 ~ 倒计时节束」这段存在，窗口实测只有 2.2s。所以先等它出现，
        # 一旦出现立刻测，不能慢悠悠准备。
        print("\n[1] 等绿准星出现（最多 %ds）——进石盘小游戏，看到准星就会自动开始" % 120)
        f = cap.grab()
        if f is None:
            print("%s 抓屏失败" % _FAIL)
            return 1
        scale = f.shape[1] / 1366.0
        roi = _arena_roi(f.shape[1], f.shape[0])
        print("   客户区 %dx%d  scale=%.3f  石盘 ROI=%s"
              % (f.shape[1], f.shape[0], scale, roi))

        def _cands():
            fr = cap.grab()
            if fr is None:
                return [], None
            cs = green_cands(fr, scale, roi=roi)
            if not cs:
                cs = green_cands(fr, scale)      # ROI 猜错就全画面
            return cs, fr

        t_wait = time.time()
        cs, fr = [], None
        seen = 0
        while time.time() - t_wait < 120.0:
            cs, fr = _cands()
            ok = bool(cs) and cs[0][0] < 0.40
            seen = seen + 1 if ok else 0
            if seen >= 2:
                break
            time.sleep(0.05)
        if seen < 2:
            print("%s 等了 120s 没见到绿准星。" % _FAIL)
            if fr is not None:
                os.makedirs(os.path.join(root, "logs"), exist_ok=True)
                cv2.imwrite(os.path.join(root, "logs", "probe_crosshair_miss.png"), fr)
                print("   已存 logs/probe_crosshair_miss.png 供核对")
            return 1
        print("   %.1fs 后出现（cost=%.2f @ (%d,%d)）"
              % (time.time() - t_wait, cs[0][0], cs[0][1], cs[0][2]))
        os.makedirs(os.path.join(root, "logs"), exist_ok=True)
        cv2.imwrite(os.path.join(root, "logs", "probe_crosshair.png"), fr)

        t0 = time.perf_counter()
        for _ in range(15):
            _cands()
        per = (time.perf_counter() - t0) / 15 * 1000
        _chk(per < 10.0, "抓屏+检测单次 <10ms", "%.2f ms/帧" % per)

        # ---- 2 同步测试：发位移，看哪个候选跟着走了 ----
        print("\n[2] 发位移（这 2 秒窗口很窄，直接连测）")
        results = []
        for step in (40, -40, 40):
            before, _f0 = _cands()
            p0 = ID.cursor_pos()
            d.move_by(step, 0)
            time.sleep(0.09)
            after, _f1 = _cands()
            p1 = ID.cursor_pos()
            m = _match_by_shift(before, after, step, 0, tol=8.0)
            if m is None:
                if not after:
                    print("   step %+3d：准星已消失（窗口结束），停在这" % step)
                    break
                print("   step %+3d：没有候选按 %+d px 移动（可能被指针加速缩放）" % (step, step))
                # 退化：按"位移方向一致"宽松匹配
                cand = [(a[1] - b[1], a, b) for b in before for a in after
                        if (a[1] - b[1]) * step > 0 and abs(a[1] - b[1]) >= 2]
                if not cand:
                    continue
                cand.sort(key=lambda x: abs(x[0]))
                m = (0, cand[0][2], cand[0][1])
            dcross = m[2][1] - m[1][1]
            dcur = p1[0] - p0[0]
            results.append((step, dcross, dcur))
            print("   step %+3d -> 候选 Δx %+6.1f   系统光标 Δx %+4d" % (step, dcross, dcur))

        if not results:
            print("%s 没有有效样本：准星窗口太短或准星没跟手" % _FAIL)
            return 1

        cross_moved = sum(1 for _s, dc, _c in results if abs(dc) > 4)
        cur_moved = sum(1 for _s, _dc, dcur in results if abs(dcur) > 4)
        print("\n[3] 结论")
        print("   准星动 %d/%d 次，系统光标动 %d/%d 次"
              % (cross_moved, len(results), cur_moved, len(results)))
        if cross_moved and cur_moved:
            print("   → 两者同步：游戏读的是**系统光标**位置，GetCursorPos 闭环成立。")
            print("   → 追踪阶段准星不渲染，但光标位置仍可用作反馈点，方案不变。")
        elif cross_moved and not cur_moved:
            print("   → 准星动而系统光标不动：**光标被锁**，move_to 闭环失效。")
            print("     只能按 MM 指令积分推算准星位置（航位推算）。")
        elif cur_moved and not cross_moved:
            print("   %s 系统光标动、准星不动：游戏没吃这条通道。" % _WARN)
            print("     检查：游戏是否前台 / 是否管理员启动（UIPI 会拦） / 板子插数据口。")
        else:
            print("%s 两者都没动：鼠标通道没通，先跑 --raw。" % _FAIL)

        sens = [abs(dc) / float(abs(s)) for s, dc, _c in results if abs(s) >= 10]
        if sens:
            sens.sort()
            print("   准星位移 / 指令位移 ≈ %.2f  （伺服斜率的标定基准，1.00 最好）"
                  % sens[len(sens) // 2])

    finally:
        try:
            d.move_to(home[0], home[1], max_iter=10)
        except Exception:
            pass
        cap.close()
        d.close()

    print("\n" + "-" * 72)
    print("准星同步 %d 通过 / %d 失败" % (_n_pass, _n_fail))
    print("-" * 72)
    return 0 if _n_fail == 0 else 1


def video(path: str, step: float = 0.5) -> int:
    """离线校验绿准星检测器：整段录屏逐帧找，输出检出率与轨迹。

    用 `chrome_dialog.png` 模板定位弹窗，再按 spec 的 (9,32) 偏移裁出石盘，
    这样不依赖客户区尺寸。scale 固定 1.0（录屏里游戏 1:1 渲染）。
    """
    import cv2
    A = r"D:/BeiDou_Shapes_v4_Release/shapes_sim_assets"
    tpl_path = os.path.join(A, "chrome_dialog.png")
    if not os.path.isfile(path):
        print("%s 视频不存在: %s" % (_FAIL, path))
        return 1
    if not os.path.isfile(tpl_path):
        print("%s 缺 chrome 模板: %s" % (_FAIL, tpl_path))
        return 1

    tpl = cv2.imread(tpl_path, cv2.IMREAD_UNCHANGED)
    tpl_g = cv2.cvtColor(tpl[:, :, :3] if tpl.shape[2] == 4 else tpl, cv2.COLOR_BGR2GRAY)
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    nfr = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("[视频] %s  %.0fx%.0f  %.2ffps  %d 帧"
          % (os.path.basename(path), cap.get(3), cap.get(4), fps, nfr))

    # 用中段一帧定位弹窗（倒计时/追踪阶段弹窗都在）
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(nfr * 0.5))
    ok, f = cap.read()
    if not ok:
        print("%s 读帧失败" % _FAIL)
        return 1
    r = cv2.matchTemplate(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), tpl_g, cv2.TM_CCOEFF_NORMED)
    _mn, mx, _ml, ml = cv2.minMaxLoc(r)
    print("[定位] chrome 匹配 %.3f @ %s -> 石盘 (%d,%d)"
          % (mx, ml, ml[0] + 9, ml[1] + 32))
    if mx < 0.45:
        print("%s chrome 匹配过低，弹窗可能不在画面中段" % _WARN)
    ax, ay = ml[0] + 9, ml[1] + 32

    traces = []
    timeline = []          # (t, chrome_score, cand, arena_green_px)
    lat = []
    t = 0.0
    dur = nfr / max(1.0, fps)
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, f = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        score = float(cv2.matchTemplate(gray, tpl_g, cv2.TM_CCOEFF_NORMED).max())
        arena = f[ay:ay + 500, ax:ax + 750]
        a0 = time.perf_counter()
        cands = green_cands(arena, 1.0)
        lat.append((time.perf_counter() - a0) * 1000)
        b, g, r = cv2.split(arena)
        ex = g.astype(np.int16) - np.maximum(r, b).astype(np.int16)
        ngreen = int((ex > 30).sum())
        timeline.append((t, score, cands, ngreen))
        if cands:
            traces.append((t, cands[0][1], cands[0][2], cands[0][3], cands[0][4], cands[0][5]))
        t += step

    lat.sort()
    _chk(lat[len(lat) // 2] < 3.0, "纯检测耗时 P50 <3ms（不含抓屏）",
         "P50 %.2f / P95 %.2f ms" % (lat[len(lat) // 2], lat[int(len(lat) * 0.95)]))

    # ---- 弹窗开合区间 ----
    open_ts = [p[0] for p in timeline if p[1] > 0.5]
    if not open_ts:
        print("%s 整段没检出弹窗，录屏里可能没有测谎小游戏" % _FAIL)
        return 1
    t_open, t_close = min(open_ts), max(open_ts)
    print("\n[弹窗] chrome>0.5 区间 %.2fs ~ %.2fs（共 %.1fs）"
          % (t_open, t_close, t_close - t_open))

    # ---- 绿准星按相位统计：这才是关键结论 ----
    inside = [p for p in timeline if t_open <= p[0] <= t_close]
    with_green = [p for p in inside if p[3] > 0]
    print("[绿准星] 弹窗期间有绿像素的采样: %d/%d" % (len(with_green), len(inside)))
    if with_green:
        print("   出现区间 %.2fs ~ %.2fs"
              % (min(p[0] for p in with_green), max(p[0] for p in with_green)))
    # 用"石盘内绿像素占比"划相位：有绿 = 预追踪（倒计时），无绿 = 追踪
    phase_a = [p for p in inside if p[3] > 0]
    phase_b = [p for p in inside if p[3] == 0]
    print("   A 段(有绿, 准星可见): %d 个采样" % len(phase_a))
    print("   B 段(全无绿, 准星不可见): %d 个采样" % len(phase_b))
    if phase_a and phase_b:
        print("   >>> 结论: 绿准星只在 **%.2f~%.2fs** 存在，之后整段都不渲染。"
              % (min(p[0] for p in phase_a), max(p[0] for p in phase_a)))
        print("       追踪阶段没有准星反馈 -> L5 不能用屏幕闭环，只能靠系统光标/航位推算。")

    # ---- 逐采样表（只打有变化的，避免刷屏）----
    print("\n[时间线]  t   chrome  绿像素  最佳候选(cost,pos,size,fill)")
    prev = None
    for t_, sc, cands, ng in timeline:
        key = (round(sc, 1), ng > 0, cands[0][1:3] if cands else None)
        if key == prev:
            continue
        prev = key
        c = cands[0] if cands else None
        desc = ("cost=%.2f (%d,%d) %dx%d fill=%.2f" % (c[0], c[1], c[2], c[4], c[5], c[6])
                if c else "-")
        print("   %5.2f  %.3f  %5d  %s" % (t_, sc, ng, desc))

    if traces:
        xs = [p[1] for p in traces]
        ys = [p[2] for p in traces]
        print("\n[候选轨迹] %d 个点  x %d~%d  y %d~%d"
              % (len(traces), min(xs), max(xs), min(ys), max(ys)))
        vis = np.zeros((500, 750, 3), np.uint8)
        vis[:] = (28, 28, 28)
        for p in traces:
            cv2.circle(vis, (int(p[1]), int(p[2])), 3, (60, 220, 60), -1)
        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "logs", "probe_crosshair_trace.png")
        cv2.imwrite(out, vis)
        print("   轨迹图: logs/probe_crosshair_trace.png")

    print("\n" + "-" * 72)
    print("离线准星校验 %d 通过 / %d 失败" % (_n_pass, _n_fail))
    print("-" * 72)
    return 0 if _n_fail == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="S0 鼠标通道探针")
    ap.add_argument("--selftest", action="store_true", help="纯离线自检（默认）")
    ap.add_argument("--raw", action="store_true", help="连 Pico 测光标通道")
    ap.add_argument("--crosshair", action="store_true", help="测游戏绿准星是否跟手")
    ap.add_argument("--video", default="", help="离线校验准星检测器：给一个录屏路径")
    ap.add_argument("--step", type=float, default=0.5, help="--video 采样间隔秒")
    ap.add_argument("--go", action="store_true", help="真的执行（会移动鼠标）")
    a = ap.parse_args()
    if a.video:
        return video(a.video, a.step)
    if a.raw:
        return raw(a.go)
    if a.crosshair:
        return crosshair(a.go)
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
