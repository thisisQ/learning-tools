# -*- coding: utf-8 -*-
"""UnifiedMonitor → Pico 桥接：[识别] 出来的绝对坐标，用开发板真实 HID 打出去。

链路
----
    UnifiedMonitorCore.exe (TCP 客户端, 127.0.0.1:24910)
        │  NDJSON, 每行一条
        ▼
    Bridge (本文件, TCP 服务端)
        │  move_px(x, y, width, height) → 客户区坐标 → 屏幕坐标
        ▼
    core.input_driver.InputDriver('COM5').move_to(sx, sy)
        │  闭环读 GetCursorPos 补差，单包 ≤127
        ▼
    Pico 固件 MM dx dy → USB HID 鼠标报告

实测协议（2026-12-10 抓包，logs/bridge_raw.log）
------------------------------------------------
    {"op":"ping","id":N}                                   ← 每 2s 一条，必须回 pong
    {"op":"start","game_type":"shapes","phase":"WARNING|ACTIVE",
     "ttl_ms":2000,"mouse_mode":"absolute","release_all":true,"id":N}
    {"op":"move_px","x":711,"y":365,"width":1366,"height":768,"noreply":true}
    {"op":"heartbeat","ttl_ms":2000,"phase":"ACTIVE|RESULT","noreply":true}
    {"op":"end","game_type":"shapes","phase":"IDLE","reason":"minigame_ended","id":N}

    ping 必须回 {"id":N,"op":"pong","ok":true,"hid_connected":true,"rtt_ms":1}
    start 必须回 ok —— 不回它就在 ttl_ms 后放弃接管，之后一条坐标都不发。
    move_px / heartbeat 带 noreply:true，不用回。

两个必须知道的坑
----------------
1. **坐标是客户区像素，不是屏幕像素**。`width/height` 报的就是当前采集画面尺寸
   （实测 1366×768 = 游戏客户区）。屏幕坐标 = ClientToScreen(客户区原点) + (x, y)。
2. **DPI**：UnifiedMonitor 采的是物理像素，本进程必须先 SetProcessDPIAware 再去读
   窗口矩形，否则在 125%/150% 缩放下 client 矩形是逻辑像素，坐标会整体按缩放比偏掉。

为什么只跟「最新一条」，而且不能直接 move_to
--------------------------------------------
抓包看到同一毫秒挤进来 26 条 move_px（它把整条贝塞尔轨迹一次性灌下来）。`move_to`
每轮要串口往返 10~20ms，逐条执行会积压成几秒滞后 —— 而绝对坐标下旧点本来就过期了。
所以只保留最后一条目标，中间的直接丢（计数里能看到 drop）。

但**不能**对这条目标直接 `move_to()`：`move_to` 是「读光标→补差→再补差」的闭环，
它会一直补到目标为止。2026-12-10 实跑第一局，开局 2 秒光标就已经落在客户区中心
(1661,670) —— 从鼠标原位置到石盘那一大段是**一帧跳过去**的，肉眼就是瞬移。

改成连续速度剖面（2026-12-10 第三版，`--vmax / --gain / --dead`）：

    v = min(vmax, dist * gain)        # 远处封顶、近处线性减速，全程连续
    step = v * period                 # 每拍该走多远（浮点）
    残差累积 → int() 向零截断 → 发 MM

- **删掉了 approach 分段**：第二版在 `dist ≤ 60` 时走「1:1 一步到点」，`dist` 从 61 跨到 59
  那一下步长会从 9px 突跳到 40px（4.4 倍），这就是肉眼看到的「顿挫」，和「平滑滑过去」正好相反。
- **删掉了 jump**：`vmax*period` 最多 7.5px，永远不会触发 40px 的限制，是死参数。
- **亚像素残差**：中速 111px/s ÷ 100Hz = 1.11px/步，`round` 会丢成 1,1,1,2 的抖动，
  改成累加余量后输出是连续整数序列。
- **代价**：位置环比 1:1 跟随留一点滞后，≈ `目标速度 / gain`（111/40 ≈ 2.8px）。
  要更紧就把 `--gain` 提到 60（1.9px），上限必须 < hz（`gain*period < 1` 才不震荡）。

节拍是绝对时刻累加 + 末 1ms 自旋（`_worker`）：`time.sleep(period)` 会漂移，
实测平均只有 54Hz；120Hz 下步长减半（中速 1px、甩盘 3.8px），阶梯感基本消失。

位移比（`ratio`）= 光标实际走的路程 / 我们发出的路程，正常应为 1.00；明显小于 1
说明 CDC 缓冲把 MM 合并丢位移了，要把 `--hz` 往回调。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import socket
import sys
import threading
import time
from ctypes import wintypes
from typing import Optional, Tuple

# 必须在任何窗口 API 之前设，见文件头「坑 2」
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # PER_MONITOR_AWARE
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

# 测谎结束确认框里的「确认」按钮素材。放在 BeiDou 资源目录里，不复制进仓库，
# 避免以后素材更新了两处不同步。找不到就自动关闭该功能，不影响桥接本身。
DEFAULT_ESC_TPL = r"D:/BeiDou_Shapes_v4_Release/shapes_sim_assets/btn_confirm_normal.png"


class ClientGeometry:
    """游戏客户区在屏幕上的位置与大小（物理像素）。窗口挪动了会自动重读。"""

    def __init__(self, title: str = "北斗") -> None:
        self.title = title
        self._hwnd: Optional[int] = None
        self._last: Tuple[int, int, int, int] = (0, 0, 0, 0)

    def _find(self) -> Optional[int]:
        h = user32.FindWindowW(None, self.title)
        self._hwnd = h or None
        return self._hwnd

    def get(self) -> Tuple[int, int, int, int]:
        """返回 (ox, oy, cw, ch)。找不到窗口时返回上一次的值（可能全 0）。"""
        h = self._hwnd
        if not h or not user32.IsWindow(h):
            h = self._find()
            if not h:
                return self._last
        pt = wintypes.POINT(0, 0)
        if not user32.ClientToScreen(h, ctypes.byref(pt)):
            return self._last
        rc = wintypes.RECT()
        if not user32.GetClientRect(h, ctypes.byref(rc)):
            return self._last
        if rc.right > 0 and rc.bottom > 0:
            self._last = (int(pt.x), int(pt.y), int(rc.right), int(rc.bottom))
        return self._last

    @property
    def hwnd(self) -> int:
        """上次解析到的窗口句柄（0 = 没找到）。用于判断游戏是否在前台。"""
        return self._hwnd or 0


class ConfirmWatcher:
    """测谎结束的确认框：画面里出现「确认」按钮，就发一次 ESC 把它关掉。

    判据来源（2026-12-10 实测）
    --------------------------
    `shapes_sim_assets/assets_spec.json` 给了 confirm_dialog 289x152、
    button_rect [242,125,39,18]，按钮单独存为 btn_confirm_normal.png(39x18)。
    把对话框按 spec 合成到真实客户区中央后实测：

        有按钮： (780,433)  TM_SQDIFF_NORMED = 0.0017
        抹掉后： 全图最低   = 0.0992

    58 倍间距，阈值 0.03 很安全（真值留 17 倍余量，噪声留 3.3 倍）。
    注意不能用 TM_CCORR_NORMED：全图 p50 就有 0.89、max 0.9992，毫无区分度。

    **不分成败**：confirm_pass.png 和 confirm_fail.png 用的是同一个按钮素材，
    用户口径是「只要看到确认键就说明出框了，测谎已结束」，所以不做成败判断。

    为什么只搜中央 400x240
    ----------------------
    对话框居中，按钮在框内右下角，落点固定在客户区中心偏 (98, 58)。
    只抓这一小块：实测 ROI grab 3.85ms + match 1.40ms = 5.25ms，跑 5Hz 才 2.6% 单核。

    抓屏必须整屏再裁（`ScreenCapture(fullscreen=True)` + crop）：这个游戏是 GPU
    合成，窗口 BitBlt 抓到的是纯白（rec_game.py 已踩过这个坑）。

    一个必须防的误判
    ----------------
    整屏抓会把**压住游戏的其他窗口**一起抓进来。实测 WorkBuddy 盖住游戏右侧时，
    它文件列表里的 confirm_pass.png 缩略图在 (1187,720) 给出了 0.0017 的完美假阳性。
    所以命中后要再查一次「游戏是否在前台」，不在前台就不按 —— 否则这条 ESC 会发给
    别的程序。
    """

    def __init__(self, geom: "ClientGeometry", driver, tpl_path: str,
                 dry_run: bool = False, thr: float = 0.03,
                 hz: float = 5.0, cooldown: float = 3.0,
                 peek: bool = False, verbose: bool = False) -> None:
        self.geom = geom
        self.driver = driver
        self.dry_run = dry_run
        self.thr = float(thr)
        self.hz = max(0.5, float(hz))
        self.cooldown = max(0.5, float(cooldown))
        self.peek = peek            # 只看不按
        self.verbose = verbose

        self._stop = threading.Event()
        self._cv2 = None
        self._tpl = None
        self._mask = None
        self._roi_key = None
        self._cap = None

        self.n_hit = 0              # 检出次数（含冷却内被拦下的）
        self.n_press = 0            # 实际发出 ESC 的次数
        self.n_skip_fg = 0          # 因为不在前台而没按的次数
        self.last_score = 9.9
        self.last_xy: Optional[Tuple[int, int]] = None
        self.enabled = False

        self._load(tpl_path)

    # ------------------------------------------------------------ 模板
    def _load(self, tpl_path: str) -> None:
        try:
            import cv2
            import numpy as np
        except Exception as e:      # 没装 cv2 就整体禁用，不要让桥接挂掉
            print("[esc] 没有 cv2/numpy，确认框检测关闭：%r" % (e,), flush=True)
            return
        try:
            raw = cv2.imdecode(np.fromfile(tpl_path, dtype=np.uint8),
                               cv2.IMREAD_UNCHANGED)
        except Exception as e:
            print("[esc] 读模板失败 %r: %r" % (tpl_path, e), flush=True)
            return
        if raw is None:
            print("[esc] 模板不存在或读不了：%r —— 确认框检测关闭" % (tpl_path,), flush=True)
            return
        if raw.ndim == 2:
            raw = cv2.cvtColor(raw, cv2.COLOR_GRAY2BGRA)
        elif raw.shape[2] == 3:
            raw = cv2.cvtColor(raw, cv2.COLOR_BGR2BGRA)
        self._cv2 = cv2
        self._tpl = cv2.cvtColor(raw[:, :, :3], cv2.COLOR_BGR2GRAY)
        # alpha 用来抠掉圆角透明区：不抠的话那圈 RGB=0 会把分数带偏
        self._mask = (raw[:, :, 3] >= 128).astype(np.uint8) * 255
        self.enabled = True
        print("[esc] 确认框模板 %dx%d 已载入  阈值=%.3f  %.0fHz  冷却=%.1fs%s"
              % (self._tpl.shape[1], self._tpl.shape[0], self.thr, self.hz,
                 self.cooldown,
                 "  [PEEK 只看不按]" if self.peek else ""), flush=True)

    # ------------------------------------------------------------ 判据
    def _match(self, frame):
        g = (self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2GRAY)
             if frame.ndim == 3 else frame)
        r = self._cv2.matchTemplate(g, self._tpl,
                                    self._cv2.TM_SQDIFF_NORMED, mask=self._mask)
        mn, _, mnl, _ = self._cv2.minMaxLoc(r)
        return float(mn), mnl

    def _game_is_foreground(self) -> bool:
        fg = user32.GetForegroundWindow()
        if not fg:
            return False
        h = self.geom.hwnd
        if h and fg == h:
            return True
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(fg, buf, 256)
        t = buf.value or ""
        return bool(t) and self.geom.title in t and "服务" not in t

    # ------------------------------------------------------------ 线程
    def run(self) -> None:
        if not self.enabled:
            return
        try:
            sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
            from core.capture import ScreenCapture
        except Exception as e:
            print("[esc] 导入 ScreenCapture 失败，关闭：%r" % (e,), flush=True)
            return

        period = 1.0 / self.hz
        last_press = 0.0
        last_warn = 0.0
        seen = False
        cap = None
        try:
            while not self._stop.is_set():
                t0 = time.perf_counter()
                ox, oy, cw, ch = self.geom.get()
                if cw <= 0 or ch <= 0:
                    time.sleep(period)
                    continue
                # 对话框居中，按钮落点在中心偏右下 (约 +98, +58)，400x240 够覆盖
                rw = min(400, cw)
                rh = min(240, ch)
                rx = max(0, cw // 2 - rw // 2)
                ry = max(0, ch // 2 - rh // 2)
                box = (ox + rx, oy + ry, rw, rh)
                key = (ox, oy, cw, ch)
                if cap is None:
                    cap = ScreenCapture(fullscreen=True, crop=box)
                    self._roi_key = key
                elif self._roi_key != key:
                    cap.set_crop(box)          # 只有窗口挪动/改大小才重建位图
                    self._roi_key = key

                frame = cap.grab()
                if frame is not None:
                    score, loc = self._match(frame)
                    self.last_score = score
                    self.last_xy = (box[0] + int(loc[0]), box[1] + int(loc[1]))
                    if score < self.thr:
                        self.n_hit += 1
                        if not seen:
                            print("[esc] 检出确认框 score=%.4f at %s"
                                  % (score, self.last_xy), flush=True)
                        elif self.verbose:
                            print("[esc] 确认框仍在画面 score=%.4f" % score, flush=True)
                        seen = True
                        now = time.perf_counter()
                        if now - last_press >= self.cooldown:
                            if self.peek:
                                last_press = now
                                print("[esc] PEEK 命中但不按（实跑此处会发 ESC）", flush=True)
                            elif not self._game_is_foreground():
                                # 游戏不在前台时 ESC 会打到别的程序上
                                self.n_skip_fg += 1
                                if now - last_warn >= 5.0:
                                    last_warn = now
                                    print("[esc] 命中但游戏不在前台，未发送（累计 %d 次）"
                                          % self.n_skip_fg, flush=True)
                            elif self.dry_run or self.driver is None:
                                last_press = now
                                self.n_press += 1
                                print("[esc] DRY-RUN 命中，未实际按键", flush=True)
                            else:
                                try:
                                    self.driver.tap("esc", hold=0.05)
                                    self.n_press += 1
                                    print("[esc] 已发 ESC 关确认框（第 %d 次）"
                                          % self.n_press, flush=True)
                                except Exception as e:
                                    print("[esc] ESC 发送失败: %r" % (e,), flush=True)
                                last_press = now
                    else:
                        if seen and self.verbose:
                            print("[esc] 确认框已消失", flush=True)
                        seen = False

                rest = period - (time.perf_counter() - t0)
                if rest > 0:
                    time.sleep(rest)
        finally:
            if cap is not None:
                try:
                    cap.close()
                except Exception:
                    pass

    def stop(self) -> None:
        self._stop.set()


class Bridge:
    def __init__(self, host: str, port: int, driver, geom: ClientGeometry,
                 dry_run: bool, hz: float, verbose: bool,
                 vmax: float = 900.0, gain: float = 40.0,
                 dead: float = 0.5, watcher: Optional["ConfirmWatcher"] = None) -> None:
        self.host = host
        self.port = port
        self.driver = driver
        self.geom = geom
        self.watcher = watcher
        self.dry_run = dry_run
        self.hz = max(1.0, float(hz))
        self.period = 1.0 / self.hz
        self.verbose = verbose
        # 速度上限（px/s）。远距离每帧步长 = vmax * period，与 hz 解耦：
        # 改 hz 只改平滑度，不改滑行时长。
        self.vmax = max(10.0, float(vmax))
        # 比例增益（1/s）：v = min(vmax, dist * gain)。决定减速曲线与稳态滞后。
        # 稳定性要求 gain * period < 1（120Hz 下 gain<120）；滞后 ≈ 目标速度 / gain。
        self.gain = max(1.0, float(gain))
        self.dead = max(0.0, float(dead))
        # 亚像素残差：整数像素走不掉的零头留到下一帧，避免低速时被取整丢步
        self._res = [0.0, 0.0]

        self._lock = threading.Lock()
        self._target: Optional[Tuple[int, int]] = None   # 最新目标，覆盖式，不排队
        self._stop = threading.Event()

        self.n_rx = 0
        self.n_move = 0          # 收到的 move_px 条数
        self.n_exec = 0          # 真正执行掉的条数
        self.n_drop = 0          # 被更新的点覆盖掉的条数
        self.n_conn = 0
        self.sent_px = 0.0       # 累计发出的位移（px），用于位移比自检
        self.moved_px = 0.0      # 光标实际走过的路程（px）
        self._prev_cursor: Optional[Tuple[int, int]] = None
        self.last_xy: Optional[Tuple[int, int]] = None
        self.phase = "IDLE"

        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind((host, port))
        self._srv.listen(8)
        self._srv.settimeout(0.5)

    # ------------------------------------------------------------ 坐标换算
    def to_screen(self, x: float, y: float, w: Optional[int], h: Optional[int]) -> Tuple[int, int]:
        ox, oy, cw, ch = self.geom.get()
        if cw <= 0 or ch <= 0:
            # 窗口没找到：直接把报文坐标当屏幕坐标用（只在窗口贴左上角时成立）
            return int(round(x)), int(round(y))
        if w and h and (int(w) != cw or int(h) != ch):
            # 采集分辨率和客户区不一致 → 等比换算，别指望它总是 1:1
            return (int(round(ox + x * cw / float(w))),
                    int(round(oy + y * ch / float(h))))
        return int(round(ox + x)), int(round(oy + y))

    # ------------------------------------------------------------ 执行线程
    def _step_toward(self, tgt: Tuple[int, int]) -> None:
        """朝目标走一步：连续速度剖面 + 亚像素残差，全程无分段突变。"""
        try:
            cx, cy = self.driver.position()
        except Exception:
            return
        # 位移比自检：把光标真实走过的路程累计起来
        if self._prev_cursor is not None:
            self.moved_px += math.hypot(cx - self._prev_cursor[0],
                                        cy - self._prev_cursor[1])
        self._prev_cursor = (cx, cy)

        dx = float(tgt[0]) - cx
        dy = float(tgt[1]) - cy
        dist = math.hypot(dx, dy)
        if dist <= self.dead:
            self._res[0] = self._res[1] = 0.0   # 到点清残差，别留推力
            return
        # v = min(vmax, dist*gain)：远处被 vmax 封顶、近处随距离线性减速，
        # 全程连续。2026-12-10 第三版：删掉 approach 分段，因为 dist 从 61 跨到 59
        # 时步长会从 9px 突跳到 40px（4.4 倍），那一下就是肉眼看到的顿挫。
        step = min(self.vmax, dist * self.gain) * self.period
        ux = dx / dist
        uy = dy / dist
        # 亚像素残差：中速 111px/s ÷ 100Hz = 1.11px/步，round 会把它丢成 1,1,1,2 的抖动，
        # 累积余量后输出变成连续的整数序列。
        self._res[0] += ux * step
        self._res[1] += uy * step
        mx = int(self._res[0])          # 向零截断，零头自然留在 _res 里
        my = int(self._res[1])
        if not mx and not my:
            return                      # 这一拍还不够 1px，余量留到下一拍
        self._res[0] -= mx
        self._res[1] -= my
        try:
            self.driver.move_by(mx, my)
        except Exception as e:
            print("[bridge] move_by 失败: %r" % (e,), flush=True)
            return
        self.n_exec += 1
        self.sent_px += math.hypot(mx, my)
        self.last_xy = (cx + mx, cy + my)
        if self.verbose:
            print("[bridge] %s -> (%d,%d) 目标(%d,%d) 余%.1f"
                  % ("%+d,%+d" % (mx, my), self.last_xy[0], self.last_xy[1],
                     tgt[0], tgt[1], max(0.0, dist - step)), flush=True)

    def _worker(self) -> None:
        period = self.period
        next_t = time.perf_counter()
        last_dry_print = 0.0
        while not self._stop.is_set():
            tgt = None
            with self._lock:
                tgt = self._target
            now = time.perf_counter()
            if tgt is not None:
                if self.dry_run or self.driver is None:
                    # 只验证换算，不动鼠标；2Hz 打一条，别把控制台刷爆
                    if now - last_dry_print >= 0.5:
                        last_dry_print = now
                        print("[bridge] dry target=(%d,%d)" % tgt, flush=True)
                else:
                    self._step_toward(tgt)

            # 绝对时刻累加：sleep 只睡到目标时刻前 1ms，剩下自旋锁死节拍。
            # 不用 sleep(period - elapsed)，那会累积漂移（实测 60Hz 只跑到 54Hz）。
            next_t += period
            d = next_t - time.perf_counter()
            if d > 0.003:
                time.sleep(d - 0.001)
            while time.perf_counter() < next_t:
                pass
            if time.perf_counter() - next_t > 0.2:
                next_t = time.perf_counter()   # 落后太多（调试断点/GC）：重锚，别追着补

    # ------------------------------------------------------------ 协议
    def _reply(self, conn: socket.socket, rid, obj: dict) -> None:
        op = obj.get("op")
        if op == "ping":
            rep = {"id": rid, "op": "pong", "ok": True,
                   "hid_connected": True, "rtt_ms": 1}
        else:
            rep = {"id": rid, "op": op, "ok": True, "accepted": True,
                   "applied": True, "hid_connected": True,
                   "mouse_mode": obj.get("mouse_mode", "absolute")}
        conn.sendall((json.dumps(rep, ensure_ascii=False) + "\n").encode())

    def _on_message(self, conn: socket.socket, obj: dict) -> None:
        op = obj.get("op")
        self.n_rx += 1
        if op == "ping":
            self._reply(conn, obj.get("id"), obj)
            return
        if op == "move_px":
            self.n_move += 1
            sx, sy = self.to_screen(obj.get("x", 0), obj.get("y", 0),
                                    obj.get("width"), obj.get("height"))
            with self._lock:
                if self._target is not None:
                    self.n_drop += 1
                self._target = (sx, sy)
            return
        if op == "start":
            self.phase = obj.get("phase", "?")
            with self._lock:
                self._target = None          # 新一局：丢掉上一局残留的目标
            print("[bridge] START phase=%s mouse_mode=%s release_all=%s"
                  % (self.phase, obj.get("mouse_mode"), obj.get("release_all")), flush=True)
            if obj.get("release_all") and not self.dry_run and self.driver is not None:
                try:
                    self.driver.release_all()
                except Exception as e:
                    print("[bridge] release_all 失败: %r" % (e,), flush=True)
            self._reply(conn, obj.get("id"), obj)
            return
        if op == "heartbeat":
            self.phase = obj.get("phase", self.phase)
            return
        if op == "end":
            self.phase = "IDLE"
            with self._lock:
                self._target = None          # 收工：别再朝最后的点漂
            print("[bridge] END reason=%s  rx_move=%d exec=%d drop=%d"
                  % (obj.get("reason"), self.n_move, self.n_exec, self.n_drop), flush=True)
            if not self.dry_run and self.driver is not None:
                try:
                    self.driver.release_all()
                except Exception:
                    pass
            return
        print("[bridge] 未识别 op=%r %s" % (op, json.dumps(obj, ensure_ascii=False)), flush=True)
        self._reply(conn, obj.get("id"), obj)

    def _serve(self, conn: socket.socket) -> None:
        self.n_conn += 1
        buf = b""
        conn.settimeout(3.0)
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(65536)
                except socket.timeout:
                    break
                except Exception:
                    break
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line.decode("utf-8", "replace"))
                    except Exception:
                        print("[bridge] 非 JSON: %r" % (line[:160],), flush=True)
                        continue
                    try:
                        self._on_message(conn, obj)
                    except Exception as e:
                        print("[bridge] 处理失败 %r: %r" % (obj.get("op"), e), flush=True)
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ------------------------------------------------------------ 主循环
    def run(self) -> None:
        ox, oy, cw, ch = self.geom.get()
        print("[bridge] LISTEN %s:%d  window=%r client=(%d,%d)+%dx%d  driver=%s  "
              "hz=%.0f (每帧最多%.1fpx)  vmax=%.0fpx/s  gain=%.0f/s "
              "(111px/s 目标滞后≈%.1fpx)  dead=%.1f%s"
              % (self.host, self.port, self.geom.title, ox, oy, cw, ch,
                 "dry-run" if self.dry_run else getattr(self.driver, "port", "?"),
                 self.hz, self.vmax * self.period, self.vmax, self.gain,
                 111.0 / self.gain, self.dead,
                 "  [DRY-RUN]" if self.dry_run else ""), flush=True)
        if cw <= 0 or ch <= 0:
            print("[bridge] 警告：没找到窗口 %r，坐标将按屏幕坐标原样使用" % self.geom.title, flush=True)

        th = threading.Thread(target=self._worker, daemon=True)
        th.start()
        if self.watcher is not None and self.watcher.enabled:
            threading.Thread(target=self.watcher.run, daemon=True).start()
        last_stat = time.time()
        try:
            while not self._stop.is_set():
                try:
                    conn, addr = self._srv.accept()
                except socket.timeout:
                    pass
                except OSError:
                    break
                else:
                    threading.Thread(target=self._serve, args=(conn,), daemon=True).start()
                if time.time() - last_stat >= 2.0:
                    last_stat = time.time()
                    ratio = (self.moved_px / self.sent_px) if self.sent_px > 1 else 0.0
                    esc = ""
                    if self.watcher is not None and self.watcher.enabled:
                        esc = "  esc_hit=%d esc_press=%d esc_score=%.4f" % (
                            self.watcher.n_hit, self.watcher.n_press,
                            self.watcher.last_score)
                    print("[stats] phase=%-7s rx=%d move=%d exec=%d drop=%d conn=%d "
                          "sent=%.0fpx moved=%.0fpx ratio=%.2f pos=%s%s"
                          % (self.phase, self.n_rx, self.n_move, self.n_exec,
                             self.n_drop, self.n_conn, self.sent_px, self.moved_px,
                             ratio,
                             "-" if self.last_xy is None else "%d,%d" % self.last_xy,
                             esc),
                          flush=True)
        except KeyboardInterrupt:
            print("\n[bridge] 收到 Ctrl+C", flush=True)
        finally:
            self._stop.set()
            try:
                self._srv.close()
            except Exception:
                pass

    def stop(self) -> None:
        self._stop.set()


def main() -> int:
    ap = argparse.ArgumentParser(description="UnifiedMonitor -> Pico 桥接")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--listen-port", type=int, default=24910)
    ap.add_argument("--port", default="COM5", help="Pico 数据串口")
    ap.add_argument("--window", default="北斗")
    ap.add_argument("--hz", type=float, default=120.0, help="执行频率，默认 120Hz")
    ap.add_argument("--vmax", type=float, default=900.0,
                    help="速度上限 px/s（与 hz 解耦，默认 900）")
    ap.add_argument("--gain", type=float, default=40.0,
                    help="比例增益 1/s：v=min(vmax,dist*gain)。越大贴得越紧、越小越柔，"
                         "需 <hz 才稳定（默认 40，滞后≈111/gain）")
    ap.add_argument("--dead", type=float, default=0.5, help="到点死区 px")
    # ---- 测谎结束确认框：看到「确认」按钮就发 ESC ----
    ap.add_argument("--esc-template", default=DEFAULT_ESC_TPL,
                    help="确认按钮模板（默认取 BeiDou 资源目录里的 btn_confirm_normal.png）")
    ap.add_argument("--esc-thr", type=float, default=0.03,
                    help="SQDIFF 阈值，越小越严（真按钮≈0.002，无按钮≈0.099）")
    ap.add_argument("--esc-hz", type=float, default=5.0, help="确认框检测频率")
    ap.add_argument("--esc-cooldown", type=float, default=3.0,
                    help="两次 ESC 最小间隔秒数，防止连按把系统菜单弹出来")
    ap.add_argument("--esc-peek", action="store_true",
                    help="只检测并打印，不真的按 ESC")
    ap.add_argument("--no-esc", action="store_true", help="关闭确认框检测")
    ap.add_argument("--dry-run", action="store_true", help="只打印换算后的屏幕坐标，不动鼠标")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    driver = None
    if not args.dry_run:
        sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
        from core.input_driver import InputDriver
        driver = InputDriver(port=args.port, random_delay_ms=0)
        if not driver._ser:
            print("[bridge] 打不开串口 %s，退出" % args.port, flush=True)
            return 2
        print("[bridge] ping Pico -> %r" % (driver.ping(),), flush=True)
        if not driver.verified:
            print("[bridge] 警告：Pico 未应答 ID，固件可能没跑起来", flush=True)

    geom = ClientGeometry(args.window)
    watcher = None
    if not args.no_esc:
        watcher = ConfirmWatcher(geom, driver, args.esc_template, args.dry_run,
                                 thr=args.esc_thr, hz=args.esc_hz,
                                 cooldown=args.esc_cooldown, peek=args.esc_peek,
                                 verbose=args.verbose)

    br = Bridge(args.host, args.listen_port, driver, geom,
                args.dry_run, args.hz, args.verbose,
                vmax=args.vmax, gain=args.gain, dead=args.dead,
                watcher=watcher)
    try:
        br.run()
    finally:
        br.stop()
        if watcher is not None:
            watcher.stop()
        if driver is not None:
            try:
                driver.release_all()
                driver.close()
            except Exception:
                pass
        print("[bridge] 退出  move=%d exec=%d drop=%d%s"
              % (br.n_move, br.n_exec, br.n_drop,
                 "" if watcher is None or not watcher.enabled
                 else "  esc_hit=%d esc_press=%d skip_fg=%d  last_score=%.4f"
                 % (watcher.n_hit, watcher.n_press, watcher.n_skip_fg,
                    watcher.last_score)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
