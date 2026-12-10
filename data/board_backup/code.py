# SingleAuto Pico 固件 —— USB HID 键盘/鼠标 + CDC 数据串口
# 板子：树莓派 Pico (RP2040)，固件：CircuitPython 9.x
# 安装：把 boot.py 和 code.py 复制到 CIRCUITPY 盘根目录即可
#
# 协议（PC -> Pico，每行一条，\n 结尾）：
#   PING            -> PONG:<固件版本>
#   ID              -> ID:SingleAutoPico:1.1
#   KD <code>       -> OK         按下键 (HID usage code, 含 0xE0-0xE7 修饰键)
#   KU <code>       -> OK         抬起键
#   PRESS <code> <ms> -> OK       按下、等待 ms 毫秒、抬起（原子操作）
#   MACRO <gap> <hold> <c1,c2,..> -> OK   原子宏：依次按下抬起整串键
#   MM <dx> <dy>    -> OK         鼠标相对移动，范围 -127..127
#   MC <btn>        -> OK         鼠标点击 1=左 2=右 4=中
#   MD <btn>        -> OK         鼠标按下
#   MU <btn>        -> OK         鼠标抬起
#   MW <delta>      -> OK         滚轮，正数向上、负数向下（一格=120）
#   RELEASE         -> OK         释放所有按键与鼠标按钮（急停/失联保护）
# 错误一律回 ERR:<原因>
import time
import storage
import usb_cdc
import usb_hid

VERSION = "1.1"

# ---- 找到键盘和鼠标 HID 设备 ----
kbd = None
mouse = None
for _d in usb_hid.devices:
    if _d.usage_page == 0x01 and _d.usage == 0x06:   # Generic Desktop / Keyboard
        kbd = _d
    elif _d.usage_page == 0x01 and _d.usage == 0x02: # Generic Desktop / Mouse
        mouse = _d

if kbd is None or mouse is None:
    raise RuntimeError("HID 设备未就绪：检查 boot.py 是否启用了 usb_hid")

# ---- 串口 ----
ser = usb_cdc.data
if ser is None:
    raise RuntimeError("CDC 数据串口未启用：检查 boot.py 的 usb_cdc.enable(data=True)")

# ---- 状态：修饰键位图 + 普通键集合 + 鼠标按钮 ----
mods = 0
keys = set()
buttons = 0

# 失联保护：超过 WATCHDOG 秒没收到任何命令就释放所有键，避免"卡键"
WATCHDOG = 2.0
last_cmd = time.monotonic()


def send_keyboard():
    """键盘报告 8 字节: [修饰键位图, 保留, 6 个 keycode]"""
    buf = bytearray(8)
    buf[0] = mods & 0xFF
    for i, code in enumerate(sorted(keys)[:6]):
        buf[2 + i] = code & 0xFF
    kbd.send_report(buf)


def send_mouse(dx=0, dy=0, wheel=0):
    """鼠标报告 4 字节: [按钮位图, dx, dy, 滚轮]，位移 -127..127"""
    def _clip(v):
        v = max(-127, min(127, int(v)))
        return v & 0xFF
    mouse.send_report(bytes((buttons & 0x07, _clip(dx), _clip(dy), _clip(wheel))))


def release_all():
    global mods, buttons
    keys.clear()
    mods = 0
    buttons = 0
    send_keyboard()
    send_mouse()


def reply(text):
    try:
        ser.write((text + "\n").encode())
    except Exception:
        pass


def key_down(code):
    global mods
    if 0xE0 <= code <= 0xE7:
        mods |= 1 << (code - 0xE0)
    else:
        keys.add(code)
    send_keyboard()


def key_up(code):
    global mods
    if 0xE0 <= code <= 0xE7:
        mods &= ~(1 << (code - 0xE0))
    else:
        keys.discard(code)
    send_keyboard()


def handle(line):
    global last_cmd, buttons
    last_cmd = time.monotonic()
    parts = line.split()
    if not parts:
        return
    cmd = parts[0]
    try:
        if cmd == "PING":
            reply("PONG:" + VERSION)
        elif cmd == "ID":
            reply("ID:SingleAutoPico:" + VERSION)
        elif cmd == "KD":
            key_down(int(parts[1]))
            reply("OK")
        elif cmd == "KU":
            key_up(int(parts[1]))
            reply("OK")
        elif cmd == "PRESS":
            code = int(parts[1])
            hold_ms = max(1, min(2000, int(parts[2])))
            key_down(code)
            time.sleep(hold_ms / 1000.0)
            key_up(code)
            reply("OK")
        elif cmd == "MACRO":
            # MACRO <gap_ms> <hold_ms> <c1,c2,...>：整串键依次按下抬起，一次往返完成
            gap_ms = max(0, min(500, int(parts[1])))
            hold_ms = max(1, min(2000, int(parts[2])))
            codes = [int(x) for x in parts[3].split(",") if x]
            for i, c in enumerate(codes):
                key_down(c)
                time.sleep(hold_ms / 1000.0)
                key_up(c)
                if gap_ms and i < len(codes) - 1:
                    time.sleep(gap_ms / 1000.0)
            reply("OK")
        elif cmd == "MM":
            send_mouse(int(parts[1]), int(parts[2]))
            reply("OK")
        elif cmd == "MW":
            # 滚轮一格是 120，单次报告只到 ±127，需要拆步
            delta = int(parts[1])
            while delta != 0:
                step = max(-127, min(127, delta))
                send_mouse(0, 0, step)
                delta -= step
                time.sleep(0.002)
            reply("OK")
        elif cmd == "MC":
            btn = int(parts[1]) & 0x07
            buttons |= btn
            send_mouse()
            time.sleep(0.02)
            buttons &= ~btn
            send_mouse()
            reply("OK")
        elif cmd == "MD":
            buttons |= int(parts[1]) & 0x07
            send_mouse()
            reply("OK")
        elif cmd == "MU":
            buttons &= ~(int(parts[1]) & 0x07)
            send_mouse()
            reply("OK")
        elif cmd == "RELEASE":
            release_all()
            reply("OK")
        elif cmd == "SHOWDISK":
            # 恢复 CIRCUITPY 盘符：boot.py 里把盘隐藏了，平时插上不像 U 盘。
            # 要改脚本时用串口工具连数据口发这条，盘符立刻出现；
            # 改完重启，boot.py 会再把它隐藏。只在本地串口可达时能发，无远程风险。
            storage.enable_usb_drive()
            reply("OK:disk visible until reboot")
        else:
            reply("ERR:unknown command " + cmd)
    except (ValueError, IndexError) as e:
        reply("ERR:bad args " + str(e))
    except Exception as e:
        reply("ERR:" + str(e))


# ---- 主循环：读串口命令 + 失联看门狗 ----
buf = b""
release_all()
reply("READY:" + VERSION)

while True:
    if ser.in_waiting:
        buf += ser.read(ser.in_waiting)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            handle(line.decode("utf-8", "ignore").strip())

    if (mods or keys or buttons) and (time.monotonic() - last_cmd > WATCHDOG):
        release_all()
        reply("WATCHDOG:released")

    time.sleep(0.002)
