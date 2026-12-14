# -*- coding: utf-8 -*-
"""UnifiedMonitor -> Pico 桥接内核（控制台内嵌用）。

代码从 `tools/lie/bridge_pico.py` 原样搬来，只改了两处：
1. `ConfirmWatcher.run()` 抓屏改用包内相对导入 `from .capture import ...`
   （原写法靠脚本路径插 sys.path，搬进 core/ 之后 parents[2] 指错了）。
2. 不带 argparse / main —— 独立调试入口留在 `tools/lie/bridge_pico.py`（薄壳）。

为什么搬进 core/
----------------
一块 Pico 只有一个 COM5。控制台打怪要写串口，测谎控鼠也要写串口，两者必须是
**同一个 InputDriver 实例**。所以桥接不能作为独立进程存在，只能活在控制台进程里，
由 `HudWindow._bootstrap_bridge()` 把已经开好的 driver 注入进来。

协议与实测说明见 tools/lie/bridge_pico.py 的文件头（搬过来的 docstring 保留在那里）。
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import socket
import sys
import threading
import time
from ctypes import wintypes
from typing import Optional, Tuple

from . import liewatch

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

# 仓库根（`core/` 的上一级）。config.json 里的相对路径模板按它解析。
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _abs_tpl(p: str) -> str:
    """相对路径按仓库根解析。

    `config.json` 里写的是 `assets/btn_confirm_normal.png`；运行时 cwd 不一定是
    仓库根（双击 .lnk / 从别处起），所以不能直接丢给 `cv2.imdecode`。
    """
    if not p:
        return p
    return p if os.path.isabs(p) else os.path.join(_ROOT, p)


# 测谎结束确认框里的「确认」按钮素材。**不再单独存一份**：直接复用
# `liewatch.CONFIRM_TPL`，两处各自硬编码一份迟早会走偏（2026-12-14 统一）。
# 2026-12-14 起模板已入库 `assets/btn_confirm_normal.png`，不再依赖
# `D:\BeiDou_Shapes_v4_Release`（旧注释说「不复制进仓库」，那条已作废：
# assets_spec.json 的 source_provenance 证明这张图本来就是本客户端解的）。
DEFAULT_ESC_TPL = liewatch.CONFIRM_TPL


def port_in_use(host: str = "127.0.0.1", port: int = 24910,
                timeout: float = 0.3) -> bool:
    """24910 上是不是已经有人在听。

    **不能靠 bind 试**：Windows 下 socket 带 SO_REUSEADDR 时，第二个进程 bind 会
    静悄悄成功并把监听权抢走，老进程 accept 随后报错退出（2026-12-10 连踩两次）。
    主动 connect 一次是唯一可靠的判定，代价是老桥接会多收一条空连接（无害）。
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, int(port)))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


class ClientGeometry:
    """游戏客户区在屏幕上的位置与大小（物理像素）。窗口挪动了会自动重读。"""

    def __init__(self, title: str = "北斗") -> None:
        self.title = title
        self._hwnd: Optional[int] = None
        self._last: Tuple[int, int, int, int] = (0, 0, 0, 0)

    def _find(self) -> Optional[int]:
        h = user32.FindWindowW(None, self.title)
        if not h and self.title:
            # 标题精确匹配不上就退化成模糊匹配：客户端换名（北斗 → 冒险岛怀旧服）
            # 时配置里只写「冒险岛」也能找到，不用改代码。
            try:
                from .window import find_by_keyword
                h = find_by_keyword(self.title) or 0
            except Exception:
                h = 0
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


def _ovr_call(fn, *args, **kwargs):
    """走 `InputDriver` 的 override 通道；driver 没有该形参就退回普通调用。

    测谎期间主控把 driver 挂上了 `override_active` 闸门（普通挂机键全拦），
    桥接的控鼠 MM 和确认框 ESC 必须带 `override=True` 才发得出去。
    第三方 / 旧桩 driver（`tools/lie/bridge_pico.py` 之类）没有这个参数，
    退回普通调用 —— 那种情况下本来也没有闸门，行为不变。
    """
    try:
        return fn(*args, override=True, **kwargs)
    except TypeError:
        return fn(*args, **kwargs)


def game_is_foreground(geom: "ClientGeometry") -> bool:
    """前台窗口是不是我们盯的那个游戏窗口。

    抓屏抓的是**屏幕像素**（`ScreenCapture` 的 `_base_region` 拿客户区屏幕矩形），
    所以压在游戏上面的窗口内容会混进画面 —— 本文件 `ConfirmWatcher` 的注释里记着
    WorkBuddy 文件列表缩略图曾给出 0.0017 的完美假阳性。

    因此两处都必须过这一关：桥接发 ESC 之前（否则按键打到别的程序上）、
    以及控制台判定「测谎结束该恢复打怪」之前（否则框还在就把键盘放开了）。
    """
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    h = geom.hwnd
    if h and fg == h:
        return True
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(fg, buf, 256)
    t = buf.value or ""
    return bool(t) and geom.title in t and "服务" not in t


class ConfirmWatcher:
    """测谎结束的确认框：画面里出现「确认」按钮，就发一次 ESC 把它关掉。

    判据来源（2026-12-10 合成图 / 2026-12-14 实机复测）
    ---------------------------------------------------
    `shapes_sim_assets/assets_spec.json` 给了 confirm_dialog 289x152、
    button_rect [242,125,39,18]，按钮单独存为 btn_confirm_normal.png(39x18)。
    把对话框按 spec 合成到真实客户区中央后实测：

        有按钮： (780,433)  TM_SQDIFF_NORMED = 0.0017
        抹掉后： 全图最低   = 0.0992

    **实机不是这个数。** 2026-12-14 13:33 抓到的结束帧里，按钮真实落点同样是
    (781,433)，分数却是 **0.0416**（同帧次优 0.1400、全图 p5 0.190），历史
    `esc_min` 还有 0.0568 —— 对比两张 39x18 图能看到**约 1 像素的整体错位**，
    合成图是逐像素贴上去的，所以才有 0.0017。按合成图定的 0.03 因此一直漏判：
    确认框明明弹了，一次 ESC 都没发。
    2x/3x 上采样试过（0.0351，没救），高斯模糊能降到 0.02 但次优一起塌到
    0.0355（分离度从 3.4x 掉到 1.7x），所以按实机重定阈值：**0.07**。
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
                 dry_run: bool = False, thr: float = 0.07,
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
        self.tpl_path = _abs_tpl(tpl_path)
        self._roi_key = None
        self._cap = None

        self.n_hit = 0              # 检出次数（含冷却内被拦下的）
        self.n_press = 0            # 实际发出 ESC 的次数
        self.n_skip_fg = 0          # 因为不在前台而没按的次数
        self.last_score = 9.9
        # 本期最小分（2026-12-13）：判据「确认按钮真值 0.002 / 空屏 0.1046」是从
        # 旧的北斗客户端标定的，换客户端后没重新验过。测谎期间 `last_score` 只在
        # stats 行里看到某一眼，看不出「框到底出现过没有、最像的时候多少分」。
        # 记最小值不额外抓帧、不额外算，下一轮拿 `esc_min` 就能一次定阈值。
        self.min_score = 9.9
        self.min_ts = 0.0
        self.last_xy: Optional[Tuple[int, int]] = None
        self.enabled = False

        self._load(tpl_path)

    # ------------------------------------------------------------ 模板
    def _load(self, tpl_path: str) -> None:
        """只探测模板能不能读：真正的加载、alpha 掩膜、缓存都由 `liewatch` 统一管。

        以前这里自己 imdecode 一份模板，跟 `liewatch` 同一条判据写了两遍，
        改阈值要改两处（2026-12-10 合并）。现在两边只共用 `liewatch.match_button`。
        """
        try:
            tg, _mask = liewatch._tpl(tpl_path)
        except Exception as e:      # 缺 cv2 / 文件不在，都只关这项功能，不拖垮桥接
            print("[esc] 确认框模板不可用：%s —— 确认框检测关闭（%r）"
                  % (tpl_path, e), flush=True)
            return
        self.enabled = True
        print("[esc] 确认框模板 %dx%d 已载入  阈值=%.3f  %.0fHz  冷却=%.1fs%s"
              % (tg.shape[1], tg.shape[0], self.thr, self.hz,
                 self.cooldown,
                 "  [PEEK 只看不按]" if self.peek else ""), flush=True)

    # ------------------------------------------------------------ 判据
    def _match(self, frame):
        """frame 在 run() 里已经裁成中央 400x240，直接匹配，不再套比例 ROI。"""
        _hit, score, loc = liewatch.match_button(frame, thr=self.thr,
                                                tpl_path=self.tpl_path)
        return score, loc

    def _game_is_foreground(self) -> bool:
        return game_is_foreground(self.geom)

    # ------------------------------------------------------------ 线程
    def run(self) -> None:
        if not self.enabled:
            return
        try:
            from .capture import ScreenCapture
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
                    if score < self.min_score:
                        self.min_score = score
                        self.min_ts = time.time()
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
                                    # override=True：确认框出现时主控可能还挂着
                                    # 测谎闸门，不带标记这一按会被静默丢掉，
                                    # 确认框关不掉、测谎流程卡死。
                                    # 前台判定在上面的 `_game_is_foreground()`，
                                    # 所以放行不会误按到别的窗口。
                                    _ovr_call(self.driver.tap, "esc", hold=0.05)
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
        self.n_nogeom = 0        # 找不到游戏窗口而丢弃的条数（内嵌后游戏可能还没开）
        self.n_conn = 0
        # 收到 `op=="end"`（小游戏结束）的次数（2026-12-13）。HUD 用它判断「这一局
        # 是不是已经结束了」，从而不用死等 `LIE_HOLD_MAX`（40s）——实机 10:42:02
        # 接管 → 10:42:42 兜底到点，而 Bridge 早就收到 `reason=minigame_ended` 了。
        # 用自增序号而不是布尔：一局里可能连收多次 end（重连后旧报文重放），
        # 序号只增不减，HUD 记下进入接管时的快照就不会被上一局的旧 end 骗到。
        self.n_end = 0
        self.last_end_ts = 0.0
        self.last_end_reason = ""
        # 最近一次收到任何报文的时间（time.time()）。**判活只认它**，不认上面的
        # 累计计数：`n_conn/n_rx` 只会往上涨，测谎关了也停在旧值，拿它判「现在
        # 连没连上」等于永远为真（2026-12-11 实测发现）。测谎长连接下每 2s 一条
        # ping，8 秒静默就算断（见 alive()）。
        self.last_rx_ts = 0.0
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
    def to_screen(self, x: float, y: float, w: Optional[int], h: Optional[int],
                  allow_fallback: bool = False) -> Optional[Tuple[int, int]]:
        """客户区坐标 → 屏幕坐标。窗口找不到时默认返回 None（丢弃这一条）。

        内嵌进控制台之后这条保护是必要的：控制台可以在游戏没开的时候就起来，
        `ClientGeometry` 拿不到客户区。此时若把报送来的客户区像素**直接当屏幕
        坐标**用，光标会按 0..1366 的横坐标在屏幕上乱窜（而不是停在中央）。
        `allow_fallback=True` 只留给「窗口就贴在 (0,0) 且尺寸一致」的调试场景。
        """
        ox, oy, cw, ch = self.geom.get()
        if cw <= 0 or ch <= 0:
            if not allow_fallback:
                return None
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
            # override=True：测谎接管期间主控挂的是 `override_active` 闸门，
            # 不带这个标记会被当成「普通挂机键」拦掉，鼠标就拖不动了。
            _ovr_call(self.driver.move_by, mx, my)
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

    def alive(self, window: float = 8.0) -> bool:
        """测谎**现在**还在连吗：window 秒内收到过任何报文。

        实测（2026-12-11 18:47 那局控制台日志，`conn=1` 恒定、`rx` 每 2 秒 +1）：
        测谎连上后是**一条长连接**，每 **2.0s** 一条 ping；连不上时才变成每秒新建
        一次短连接。所以判活只能看收包时间，不能看连接数（`n_conn/n_rx` 只涨不落，
        测谎关了也停在旧值）。

        窗口给 8s = 心跳的 4 倍余量：2s 间隔太密，窗口开到 3s 时一次 GC/卡顿就会
        把活的判成死的；8s 既容忍两次连续丢心跳，又能在测谎真关掉后 8 秒内拦住。
        """
        if self.last_rx_ts <= 0.0:
            return False
        return (time.time() - self.last_rx_ts) <= max(0.5, float(window))

    def _on_message(self, conn: socket.socket, obj: dict) -> None:
        op = obj.get("op")
        self.n_rx += 1
        self.last_rx_ts = time.time()     # 判活只认这个（见 alive()）
        if op == "ping":
            self._reply(conn, obj.get("id"), obj)
            return
        if op == "move_px":
            self.n_move += 1
            p = self.to_screen(obj.get("x", 0), obj.get("y", 0),
                               obj.get("width"), obj.get("height"))
            if p is None:                 # 找不到游戏窗口：丢掉，别当屏幕坐标乱动
                self.n_nogeom += 1
                return
            sx, sy = p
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
            # 每局重新起算最小分：`esc_min` 只统计**本局**，否则上一局残留的
            # 0.0416 会一直挂在 stats 里，看不出一局里到底有没有出现过框。
            if self.watcher is not None:
                self.watcher.min_score = 9.9
                self.watcher.min_ts = 0.0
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
            self.n_end += 1
            self.last_end_ts = time.time()
            self.last_end_reason = str(obj.get("reason") or "")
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
            print("[bridge] 警告：没找到窗口 %r —— 期间的 move_px 一律丢弃"
                  "（不换算成屏幕坐标，否则光标会在屏幕上乱窜）" % self.geom.title,
                  flush=True)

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
                # 2s 一条太吵（一局 12 小时能刷 2 万行），10s 够看出连接与 ESC 命中
                if time.time() - last_stat >= 10.0:
                    last_stat = time.time()
                    ratio = (self.moved_px / self.sent_px) if self.sent_px > 1 else 0.0
                    esc = ""
                    if self.watcher is not None and self.watcher.enabled:
                        # esc_min（2026-12-13）：本期最小分 + 它出现的时刻距今多久。
                        # 只在「很小」时才有意义：空屏基线 0.1046、真值 0.002，
                        # 下一轮看 esc_min 落在哪一格，就能判断阈值 0.03 是否还够用
                        # ——不再靠单帧 `esc_score` 猜。
                        esc = "  esc_hit=%d esc_press=%d esc_score=%.4f esc_min=%.4f(%.0fs前)" % (
                            self.watcher.n_hit, self.watcher.n_press,
                            self.watcher.last_score, self.watcher.min_score,
                            (time.time() - self.watcher.min_ts)
                            if self.watcher.min_ts > 0.0 else -1.0)
                    print("[stats] phase=%-7s hb=%s rx=%d move=%d exec=%d drop=%d conn=%d "
                          "sent=%.0fpx moved=%.0fpx ratio=%.2f pos=%s%s"
                          % (self.phase,
                             # 距上次报文秒数：判活的唯一依据，实跑时一眼看出
                             # 测谎还在不在（`-` = 从没连过，`9.9+` = 已断）
                             "-" if self.last_rx_ts <= 0.0
                             else "%.1f" % (time.time() - self.last_rx_ts),
                             self.n_rx, self.n_move, self.n_exec,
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
