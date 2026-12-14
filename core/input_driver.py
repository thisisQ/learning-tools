# -*- coding: utf-8 -*-
"""L1 输入驱动：**只走 Pico 开发板**（USB HID 输出）。

为什么不走 SendInput 扫描码（文档 05 §7）：你的按键是从开发板以真实 HID 报文
发出去的，游戏侧看到的是硬件设备。塞进同一个类里会让人误以为两条路可以互换，
实际上时序特性完全不同，所以这里只保留一条通道。

协议（与固件 `固件/code.py` v1.1 约定，**以固件为准**）：
    ID                       -> ID:SingleAutoPico:1.1
    KD <hid>                 -> 按下
    KU <hid>                 -> 抬起
    PRESS <hid> <ms>         -> 端侧原子按下-延时-抬起（不受串口抖动影响）
    MACRO <gap> <hold> <c,c,..> -> 端侧连招
    RELEASE                  -> 全部松开（键盘 + 鼠标按钮）
    MM <dx> <dy>             -> 鼠标**相对**移动，单包 -127..127
    MC <btn>                 -> 点击（端侧按下-20ms-抬起，1=左 2=右 4=中）
    MD <btn> / MU <btn>      -> 按下 / 抬起
    MW <delta>               -> 滚轮（一格 120，正上负下，固件自己拆 ±127）

2026-12-03 修正：旧版这里写的是 `MM=x y 绝对`/`MR`/`CLICK`/`WHEEL`，**四条全部
不存在于固件**（固件只认 MM/MC/MD/MU/MW）。以前没暴露是因为 HUD 里没有鼠标入口。
绝对定位靠 `move_to()` 读 `GetCursorPos` 闭环，不靠固件。

并发：`_send` / `_send_raw` 共用一把锁。控鼠伺服线程（60Hz）与主线程的按键 /
`release_all()` 会同时写串口，不加锁会串包（Pico 是按行解析的，半个包就成 ERR）。
鼠标路径走 `_send_raw`，**不吃 `random_delay_ms`**：那条随机延时是给键盘做拟人
节奏的，60Hz 一拍只有 16.7ms，白睡 0~8ms 等于丢掉半个控制周期。
"""

from __future__ import annotations

import atexit
import ctypes
import json
import os
import random
import threading
import time
from typing import Iterable, List, Optional, Tuple

# ---- USB HID Usage ID（Keyboard/Keypad page 0x07）----
HID: dict = {
    "ctrl": 0xE0, "lctrl": 0xE0, "rctrl": 0xE4,
    "shift": 0xE1, "lshift": 0xE1, "rshift": 0xE5,
    "alt": 0xE2, "lalt": 0xE2, "ralt": 0xE6,
    "space": 0x2C, "enter": 0x28, "esc": 0x29, "tab": 0x2B,
    "backspace": 0x2A, "delete": 0x4C,
    "left": 0x50, "right": 0x4F, "up": 0x52, "down": 0x51,
    "insert": 0x49, "home": 0x4A, "end": 0x4D, "pageup": 0x4B, "pagedown": 0x4E,
    "minus": 0x2D, "equal": 0x2E, "leftbracket": 0x2F, "rightbracket": 0x30,
    "backslash": 0x31, "semicolon": 0x33, "quote": 0x34, "comma": 0x36,
    "period": 0x37, "slash": 0x38, "grave": 0x35, "capslock": 0x39,
}
for _i, _c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    HID[_c] = 0x04 + _i
for _i, _n in enumerate("123456789"):
    HID[_n] = 0x1E + _i
HID["0"] = 0x27
for _i in range(1, 13):
    HID["f%d" % _i] = 0x3A + _i - 1


def hid_of(key: str) -> int:
    k = str(key).strip().lower()
    if k in HID:
        return HID[k]
    if len(k) == 1:
        if "a" <= k <= "z":
            return 0x04 + (ord(k) - ord("a"))
        if "1" <= k <= "9":
            return 0x1E + (ord(k) - ord("1"))
        if k == "0":
            return 0x27
    raise ValueError("未知按键: %s" % key)


_BTN_BITS = {"left": 1, "right": 2, "middle": 4}


def _btn_bits(button: str) -> int:
    """按钮名 → 固件位值。**中键是 4，不是 3**（旧代码写 3，那是"左+右"）。"""
    return _BTN_BITS.get(str(button).strip().lower(), 1)


_user32 = ctypes.windll.user32


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def cursor_pos() -> Tuple[int, int]:
    """系统光标屏幕坐标。**只给闭环定位用，不是游戏内准星位置**。

    岩石区里游戏画的是自绘绿准星，系统光标可能被隐藏或锁死；`move_to()` 依赖
    这个读数收敛，所以探针必须先验「发 MM 后它到底动不动」。不动就只能改用
    屏幕检测绿准星做闭环（lie 模块的方案）。
    """
    p = _POINT()
    _user32.GetCursorPos(ctypes.byref(p))
    return int(p.x), int(p.y)


# ---------------------------------------------------------------- 指针加速
# 实测（2026-12-03，2560x1440，MouseSpeed=1/th1=6/th2=10）：
#     指令  2    4    6    8   10   12   16   20   30   60  100  127
#     实际  0    0    5    8   11   13   20   33   60  140  247  320
#     倍率 0.00 0.00 0.83 1.00 1.10 1.08 1.25 1.65 2.00 2.33 2.47 2.52
# 两个致命点：**≤4px 被系统吞成 0 位移**（伺服最后几像素永远收不拢），
# **≥16px 放大到 2.5 倍**（大步长必然过冲）。只有 6~12 这条窄带近似 1:1。
# 所以跑脚本前关掉，退出还原。
SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPIF_UPDATEINIFILE = 0x0001
SPIF_SENDCHANGE = 0x0002

_ACCEL_BAK = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "mouse_accel_backup.json")


def get_mouse_accel() -> Tuple[int, int, int]:
    arr = (ctypes.c_int * 3)()
    _user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(arr), 0)
    return int(arr[0]), int(arr[1]), int(arr[2])


def set_mouse_accel(speed: int, th1: int, th2: int) -> bool:
    arr = (ctypes.c_int * 3)(int(speed), int(th1), int(th2))
    ok = _user32.SystemParametersInfoW(
        SPI_SETMOUSE, 0, ctypes.byref(arr),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
    return bool(ok)


def disable_mouse_accel(log=None) -> bool:
    """关掉「提高指针精确度」。返回 True = 现在是 1:1 线性。

    原值落到 `data/mouse_accel_backup.json`：正常退出由 `restore_mouse_accel()`
    还原；进程崩了文件还在，下次 disable 不覆盖它（那才是真原值），restore 仍能还原。
    """
    cur = get_mouse_accel()
    if cur == (0, 0, 0):
        return True                      # 本来就是线性，不必备份
    if not os.path.exists(_ACCEL_BAK):
        try:
            os.makedirs(os.path.dirname(_ACCEL_BAK), exist_ok=True)
            with open(_ACCEL_BAK, "w", encoding="utf-8") as f:
                json.dump({"speed": cur[0], "th1": cur[1], "th2": cur[2]}, f)
        except Exception as e:
            if log:
                log("[鼠标] 备份指针加速设置失败（退出时可能无法还原）: %s" % e)
    set_mouse_accel(0, 0, 0)
    now = get_mouse_accel()
    if log:
        log("[鼠标] 关指针加速 %s  原值=%s 现在=%s"
            % ("成功" if now == (0, 0, 0) else "失败", cur, now))
    return now == (0, 0, 0)


def restore_mouse_accel(log=None) -> bool:
    if not os.path.exists(_ACCEL_BAK):
        return False
    try:
        with open(_ACCEL_BAK, encoding="utf-8") as f:
            d = json.load(f)
        set_mouse_accel(d.get("speed", 1), d.get("th1", 6), d.get("th2", 10))
        os.remove(_ACCEL_BAK)
        if log:
            log("[鼠标] 指针加速已还原 %s"
                % ((d.get("speed"), d.get("th1"), d.get("th2")),))
        return True
    except Exception as e:
        if log:
            log("[鼠标] 还原指针加速失败: %s" % e)
        return False


def list_ports() -> List[Tuple[str, str]]:
    try:
        import serial.tools.list_ports as lp
        return [(p.device, p.description or "") for p in lp.comports()]
    except Exception:
        return []


def probe(port: str, timeout: float = 2.0) -> bool:
    """端口上是不是我们的 Pico（握手 ID:SingleAutoPico）。

    2026-12-02 实测：同一块 RP2040 会枚举出**两个** COM（MI_00 / MI_02），
    固件只在 MI_02 上应答。对 MI_00 写 ID 后原来的 `s.flush()` 会**永久阻塞**
    —— flush 等的是「数据发完」，那是 C 层行为，pyserial 的 timeout 只
    管 read，管不了它。表现就是 auto_detect() 遍历到那个死接口后整个进程
    卡死（实测 >15s 不返回，HUD 建按键驱动也走这条路）。
    所以：**不 flush**（3 个字节紧跟着就是 readline），并给 write 加
    write_timeout —— 写不进去直接抛 SerialTimeoutException，走 except。
    """
    try:
        import serial
        with serial.Serial(port, baudrate=115200, timeout=timeout,
                           write_timeout=timeout) as s:
            s.reset_input_buffer()
            s.write(b"ID\n")
            end = time.time() + timeout
            while time.time() < end:
                line = s.readline().decode("utf-8", "ignore").strip()
                if line.startswith("ID:SingleAutoPico"):
                    return True
        return False
    except Exception:
        return False


def auto_detect(timeout: float = 1.5) -> str:
    """找到刷过固件的板子就返回端口，找不到返回空串。

    不做"看着像就猜"：没握手的串口写进去没人执行，上层只会以为按键无效，
    进而把错误结论记进地图/轨迹。宁可报错让人去插板子。
    """
    ports = list_ports()
    ok = [dev for dev, _d in ports if probe(dev, timeout=timeout)]
    return ok[0] if len(ok) == 1 else ""


class InputDriver:
    """所有按键出口。上层只认这里的 key_down / key_up / tap，不碰串口。"""

    def __init__(self, port: str = "", baudrate: int = 115200, timeout: float = 0.5,
                 random_delay_ms: int = 8, log=None):
        self.log = log or (lambda m: None)
        self.random_delay_ms = max(0, int(random_delay_ms))
        self.port = port or auto_detect()
        self.baudrate = baudrate
        self.timeout = timeout
        self.verified = False
        self._ser = None
        self._held: set = set()
        # 串口写锁（2026-12-03）。控鼠伺服线程 60Hz 写 MM，主线程同时可能写 KD/KU
        # 或 RELEASE；固件按行解析，两行交错就成半包 ERR 加一个丢掉的按键。
        self._lock = threading.Lock()
        # 固件回包读线程（2026-12-02）。固件对每条命令都 reply 一行，
        # 以前从不读：CDC 缓冲堆满后 reply 静默失败，连 `WATCHDOG:released`
        # 这种「按键被固件松开了」的告警也一起丢掉。
        self._rd: Optional[threading.Thread] = None
        self._rd_stop: Optional[threading.Event] = None
        self._rd_pause: Optional[threading.Event] = None
        self.watchdog_n = 0        # 固件看门狗触发次数（续命失效才会涨）
        self.last_msg = ""         # 最后一条固件回包，调试用
        # 暂停闸门（用户 2026-12-02：测试时别动我键盘）。置位后所有按键静默丢弃，
        # 只有 RELEASE 放行 —— 否则暂停那一刻按住的键会一直卡在按下状态。
        self.paused = False
        # 第二层闸门（2026-12-12 用户拍板）：测谎接管。
        # 置位后只放行 `override=True` 的通道（Bridge 控鼠 MM / ConfirmWatcher 的 ESC），
        # 普通挂机键全拦。**不能复用 `paused` 做这件事**：那样桥接也会被拦死，
        # 测谎程序拖不动鼠标、确认框关不掉（`ui/hud.py` 内嵌启动的 Bridge
        # 与主控共用同一个 driver 实例）。
        self.override_active = False
        # 闸门拦下的计数：(命令字, 原因) → 次数。`set_override(False)` 时打一条
        # `[闸]` 汇总 —— 这是判断「桥接到底有没有在用这条链路」的唯一直接证据。
        self._blocked: dict = {}
        # 指针加速是否被我关掉了（退出要还原）。只有握手成功才关——板子都没连上
        # 的时候去动用户系统设置没有道理。
        self._accel_off = False
        if self.port:
            self._open()

    # ---------------------------------------------------------------- 连接
    def _open(self) -> bool:
        import serial
        try:
            self._ser = serial.Serial(self.port, baudrate=self.baudrate, timeout=self.timeout)
            self._ser.reset_input_buffer()
            time.sleep(0.2)
        except Exception as e:
            self.log("[Pico] 打开串口 %s 失败: %s" % (self.port, e))
            self._ser = None
            self.verified = False
            return False
        self.verified = self.ping().startswith("ID:SingleAutoPico")
        if not self.verified:
            self.log("[Pico] %s 未应答固件握手，按键将被拦截" % self.port)
        # 握手成功后才起读线程：`ping()` 自己要用 readline 抢 ID 回包，
        # 线程先起会把那一行吃掉，永远握手失败。
        self._start_reader()
        # 握手成功才关指针加速：MM 的位移必须 1:1，否则伺服在 <6px 死区里收不拢。
        # atexit 兜一层，防止上层忘了调 close()（进程被 kill 时文件仍留着，下次
        # 启动 disable 不会覆盖它，所以还能还原成真原值）。
        if self.verified and not self._accel_off:
            self._accel_off = disable_mouse_accel(self.log)
            if self._accel_off:
                atexit.register(restore_mouse_accel, self.log)
        return self.verified

    # ------------------------------------------------------- 固件回包读线程
    def _start_reader(self) -> None:
        self._stop_reader()
        self._rd_stop = threading.Event()
        self._rd_pause = threading.Event()
        t = threading.Thread(target=self._read_loop, name="pico-reader", daemon=True)
        t.start()
        self._rd = t

    def _stop_reader(self) -> None:
        if self._rd_stop is not None:
            self._rd_stop.set()
        t = self._rd
        self._rd = None
        if t is not None and t.is_alive():
            t.join(timeout=1.5)
        self._rd_stop = None

    def _read_loop(self) -> None:
        """把固件回包读走丢掉，只留意 WATCHDOG。

        用 `in_waiting` 轮询而不是阻塞 `readline()`：readline 会占住串口句柄
        最长 timeout(0.5s)，和每帧都在写 KD 的 `_send` 抢起来会拖慢按键。
        轮询每 20ms 一次，单次 `read` 是微秒级，和写几乎不重叠。
        """
        buf = b""
        while self._rd_stop is not None and not self._rd_stop.is_set():
            if self._rd_pause is not None and self._rd_pause.is_set():
                buf = b""            # 暂停期间的数据留给 ping()，不缓存
                time.sleep(0.02)
                continue
            ser = self._ser
            if ser is None:
                time.sleep(0.05)
                continue
            try:
                n = ser.in_waiting
                if not n:
                    time.sleep(0.02)
                    continue
                buf += ser.read(n)
            except Exception:
                time.sleep(0.05)
                continue
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", "ignore").strip()
                if not line:
                    continue
                self.last_msg = line
                if line.startswith("WATCHDOG"):
                    self.watchdog_n += 1
                    self.log("[Pico] 固件看门狗松开了按键（第 %d 次）—— 续命没跟上"
                             % self.watchdog_n)

    def _pause_reader(self, on: bool) -> None:
        """停/恢复读线程，给 `ping()` 腾出串口。"""
        if self._rd_pause is None:
            return
        if on:
            self._rd_pause.set()
            time.sleep(0.05)         # 让轮询线程走完当前这一拍
        else:
            self._rd_pause.clear()

    def ping(self) -> str:
        if not self._ser:
            return ""
        self._pause_reader(True)
        try:
            self._ser.reset_input_buffer()
            self._ser.write(b"ID\n")
            self._ser.flush()
            end = time.time() + max(1.0, self.timeout)
            while time.time() < end:
                line = self._ser.readline().decode("utf-8", "ignore").strip()
                if line.startswith("ID:"):
                    return line
        except Exception:
            pass
        finally:
            self._pause_reader(False)
        return ""

    def reconnect(self) -> bool:
        """USB CDC 掉线（供电抖动 / 枚举重建）后原地重开，不用重启程序。"""
        self._stop_reader()
        if not self.port:
            self.port = auto_detect()
            if not self.port:
                return False
        try:
            if self._ser:
                self._ser.close()
        except Exception:
            pass
        time.sleep(0.3)
        return self._open()

    def close(self) -> None:
        self._stop_reader()
        try:
            self.release_all()
            time.sleep(0.02)
            if self._ser:
                self._ser.close()
        except Exception:
            pass
        self._ser = None
        # 还原指针加速（在串口关掉之后做：先松手再动系统设置）
        if self._accel_off:
            restore_mouse_accel(self.log)
            self._accel_off = False

    # ---------------------------------------------------------------- 底层
    def _note_block(self, line: str, why: str) -> None:
        """记一次拦截。只做计数，不打日志（60Hz 的鼠标路径不能刷屏）。"""
        k = (line.split(" ", 1)[0], why)
        self._blocked[k] = self._blocked.get(k, 0) + 1

    def _write(self, line: str, override: bool = False) -> bool:
        """真正落串口：**唯一**的写入口，锁在这一层。

        锁只包 write+flush（微秒级），不包随机延时，否则 60Hz 的控鼠线程会被
        键盘的拟人延时堵在后面。

        闸门优先级（2026-12-12 用户拍板，顺序不能换）：
          · RELEASE 永远放行 —— 暂停那一刻正按着的键必须能松开；
          · `paused`（人工急停 / 失焦）**拦一切，连 override 也不放**：
            真想急停时不能因为测谎接管还在就继续动鼠标；
          · `override_active`（测谎接管）只放行 `override=True` 的通道，
            普通挂机键一律拦。
        """
        if not self._ser or not self.verified:
            return False
        if not line.startswith("RELEASE"):
            if self.paused:
                self._note_block(line, "急停")
                return False
            if self.override_active and not override:
                self._note_block(line, "测谎")
                return False
        with self._lock:
            try:
                self._ser.write((line + "\n").encode("utf-8"))
                self._ser.flush()
            except Exception as e:
                self.log("[Pico] 写入失败: %s" % e)
                self.verified = False
                return False
        return True

    def _send(self, line: str, override: bool = False) -> bool:
        """键盘路径：写完后按 `random_delay_ms` 做拟人扰动。"""
        if not self._write(line, override=override):
            return False
        if self.random_delay_ms:
            # 拟人化：给每帧按键周期加一点高斯扰动，避免固定节奏
            time.sleep(random.uniform(0, self.random_delay_ms) / 1000.0)
        return True

    def _send_raw(self, line: str, override: bool = False) -> bool:
        """鼠标 / 伺服路径：写完立刻返回，不加拟人延时。

        60Hz 一拍 16.7ms，`random_delay_ms=8` 会白睡掉最多 48% 的控制周期。
        """
        return self._write(line, override=override)

    # ---------------------------------------------------------------- 键盘
    def key_down(self, key: str, override: bool = False) -> None:
        code = hid_of(key)
        if self._send("KD %d" % code, override=override):
            self._held.add(code)

    def key_up(self, key: str, override: bool = False) -> None:
        code = hid_of(key)
        if self._send("KU %d" % code, override=override):
            self._held.discard(code)

    def tap(self, key: str, hold: float = 0.05, override: bool = False) -> None:
        """端侧原子 PRESS：按下和抬起在同一块板子上连着做，避免串口抖动拆成两次。"""
        self._send("PRESS %d %d" % (hid_of(key), int(max(0.01, hold) * 1000)),
                   override=override)

    # 兼容文档里的命名（05 §5 用 tap_key）
    tap_key = tap

    def combo(self, keys: Iterable[str], gap: float = 0.02,
              override: bool = False, hold: float = 0.02) -> None:
        """组合键：顺序按下 → 保持 `hold` → 逆序抬起。

        `hold` 是**最后一个键按下到开始抬起**之间的静置时间。默认 0.02s 对游戏够用
        （游戏是轮询键盘状态），但外部程序的热键判定窗口往往更宽：录屏软件存回放
        的 Alt+F10 在 20ms 内松开可能被漏掉，所以调用方可以传 0.05（2026-12-14）。
        """
        codes = [hid_of(k) for k in keys]
        for c in codes:
            self._send("KD %d" % c, override=override)
            if gap:
                time.sleep(gap)
        time.sleep(max(0.0, float(hold)))
        for c in reversed(codes):
            self._send("KU %d" % c, override=override)

    def macro(self, keys: Iterable[str], gap: float = 0.02, hold: float = 0.03,
              override: bool = False) -> None:
        parts = ["PRESS %d %d" % (hid_of(k), int(hold * 1000)) for k in keys]
        self._send("MACRO " + ";".join(parts), override=override)

    def release_all(self) -> None:
        """松开全部按键。**不关串口**，停止后还能立刻再启动。"""
        try:
            self._send("RELEASE")
        except Exception:
            pass
        self._held.clear()

    def set_paused(self, paused: bool) -> None:
        """暂停 / 恢复按键输出（F10 热键 / 失焦）。

        进入暂停先 `release_all()`：那一刻可能正按着方向键，光拦后续 `_send`
        会让那个键永远停在按下状态，角色会一直往一个方向走。

        这是**最强的一层**：置位后连 `override=True` 的桥接通道也拦
        （人工急停优先，见 `_write` 的闸门顺序）。
        """
        paused = bool(paused)
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self.release_all()

    def set_override(self, active: bool) -> None:
        """测谎接管闸门（2026-12-12 用户拍板）。

        进入：先松掉所有按键（那一刻可能正按着方向键），再挂上闸门 —— 之后
        普通挂机键全拦，只放行 `override=True` 的 Bridge 控鼠 / 确认框 ESC。
        退出：打一条 `[闸]` 汇总，把接管期间被拦下的量按命令字报出来。

        为什么必须单独一层而不是复用 `set_paused`：`paused` 会连桥接一起拦死，
        测谎程序拖不动鼠标、确认框关不掉；而测谎恰恰需要这两件事继续工作。
        """
        active = bool(active)
        if active == self.override_active:
            return
        self.override_active = active
        if active:
            self.release_all()
        elif self._blocked:
            # 接管期间到底拦了多少、拦的什么 —— 「桥接有没有在用这条链路」
            # 只能靠这个数确认（MM 为 0 = 外部程序根本不走桥，别怀疑闸门）。
            parts = []
            for (cmd, why), n in sorted(self._blocked.items()):
                parts.append("%s/%s %d" % (cmd, why, n))
            self.log("[闸] 测谎接管期间拦下：" + " ".join(parts))
            self._blocked.clear()

    def stop_all(self) -> None:
        """急停：等价于 release_all，语义上给状态机用。"""
        self.release_all()

    @property
    def ready(self) -> bool:
        return bool(self._ser) and self.verified

    # ---------------------------------------------------------------- 鼠标
    # 全部走 `_send_raw`：鼠标是控制回路，不吃拟人延时。
    def position(self) -> Tuple[int, int]:
        """系统光标坐标。**不是**游戏内准星；岩石区可能读不到真实值。"""
        return cursor_pos()

    def move_by(self, dx: int, dy: int, override: bool = False) -> None:
        """相对移动（固件 `MM`）。单包 ±127，超出自动拆步。

        `override=True` 给测谎桥接用：`override_active` 期间普通挂机键全拦，
        但外部程序拖动鼠标必须走得通（否则测谎小游戏做不动）。

        拆步之间留 2ms：Pico 每收一条就 `send_mouse()` 一次，背靠背连发会被
        USB 缓冲合并成一条报告，位移丢掉。单步（60Hz 伺服的常态）不打这个
        sleep，避免给控制周期加无谓开销。
        """
        dx, dy = int(dx), int(dy)
        if not dx and not dy:
            return
        steps = []
        while abs(dx) > 127 or abs(dy) > 127:
            sx = max(-127, min(127, dx))
            sy = max(-127, min(127, dy))
            steps.append((sx, sy))
            dx -= sx
            dy -= sy
        steps.append((dx, dy))
        # 拆步间隔 6ms（原 2ms）。固件是 CircuitPython，主循环也是 2ms 轮询一次
        # 串口，2ms 刚好卡在临界：报文在 USB CDC 缓冲里排队，然后攒成一批生效，
        # 位移串到下一轮去（实测 move_to 交替成功/失败，dy=0 的轮次却走了 +139）。
        # 6ms 给足一条报文被读走 + send_mouse 落地的余量，实测精确。
        for i, (sx, sy) in enumerate(steps):
            self._send_raw("MM %d %d" % (sx, sy), override=override)
            if i + 1 < len(steps):
                time.sleep(0.006)

    def move_to(self, x: int, y: int, max_iter: int = 24, tol: int = 2,
                override: bool = False) -> None:
        """闭环绝对定位：读真实光标 → 算差值 → 相对移动 → 再读。

        **每轮只发一条报文（≤127）**，不依赖 `move_by` 的拆步：拆步报文在 CDC
        缓冲里会攒批生效，位移串到下一轮，闭环就会震荡发散。一条一读最笨但最稳。
        2560x1440 对角线最多 21 轮，默认 24 轮留余量。
        前提是 `GetCursorPos` 在这款游戏里读数有效——探针 `probe_mouse` 验这一条。
        """
        for _ in range(max(1, max_iter)):
            cx, cy = cursor_pos()
            dx, dy = int(x - cx), int(y - cy)
            if abs(dx) <= tol and abs(dy) <= tol:
                return
            dx = max(-127, min(127, dx))
            dy = max(-127, min(127, dy))
            self.move_by(dx, dy, override=override)
            # 盯到光标真的动为止。**每轮只发了一条**，所以「变了」就等于这条
            # 报文生效了，不会像多条拆步那样提前 break。固定 sleep 不行：一条
            # 报文从串口到光标更新要 10~20ms（串口 0.7ms + 固件 2ms 轮询 +
            # HID 报告 + Windows 处理），6ms 读到的是旧位置 → 重复发 → 积压。
            deadline = time.perf_counter() + 0.03
            while time.perf_counter() < deadline:
                time.sleep(0.002)
                if cursor_pos() != (cx, cy):
                    break

    def mouse_down(self, button: str = "left") -> None:
        self._send_raw("MD %d" % _btn_bits(button))

    def mouse_up(self, button: str = "left") -> None:
        self._send_raw("MU %d" % _btn_bits(button))

    def click(self, x: Optional[int] = None, y: Optional[int] = None,
              hold: float = 0.04, button: str = "left") -> None:
        """点击。`hold` 已无用——按下-抬起的间隔由**固件**固定 20ms，
        这样才能保证不管串口抖动都能形成一个合法点击。参数留着只是为了
        不破坏调用方签名。"""
        if x is not None and y is not None:
            self.move_to(x, y)
            time.sleep(0.02)
        self._send_raw("MC %d" % _btn_bits(button))

    def wheel(self, delta: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        """滚轮，一格 120，正上负下。±127 的拆步由固件做。"""
        if x is not None and y is not None:
            self.move_to(x, y)
        self._send_raw("MW %d" % int(delta))
