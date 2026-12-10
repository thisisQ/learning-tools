# CircuitPython 启动配置 —— 在任何 USB 枚举开始之前运行
#
# 这一版做「伪装」：对外只暴露键盘 + 鼠标 + 一条数据串口，
# 系统的设备枚举里不再出现 Pico / Adafruit / CircuitPython 这些字样。
#
# 改动日期 2026-12-10；原始版本备份在项目 data/board_backup/boot.py
import storage
import supervisor
import usb_cdc
import usb_hid

# 1) USB 身份：VID/PID 连同厂商名、产品名一起换掉。
#    046D:C077 是一款很普通的罗技 USB 光电鼠标，混在系统设备里不起眼；
#    而原来的 239A:80F4 是 Adafruit 的开发板号，一眼就能认出是 CircuitPython 板。
#    只对下一次枚举生效，所以必须在 boot.py 里（不能在 code.py）。
supervisor.set_usb_identification(
    manufacturer="Logitech",
    product="USB Optical Mouse",
    vid=0x046D,
    pid=0xC077,
)

# 2) 隐藏 CIRCUITPY 盘：插上后不出 U 盘，扫盘的看不到存储设备。
#    要改脚本时向数据口发一条 SHOWDISK（见 code.py），盘符立刻出现；
#    改完重启，这里会重新把它隐藏。
storage.disable_usb_drive()

# 3) HID 只留键盘 + 鼠标两个集合。
#    默认配置里还有第三个「用户控制设备」集合，真鼠标身上不会有，去掉更干净。
_kbd = None
_mouse = None
for _d in usb_hid.devices:
    if _d.usage_page == 0x01 and _d.usage == 0x06:      # Generic Desktop / Keyboard
        _kbd = _d
    elif _d.usage_page == 0x01 and _d.usage == 0x02:    # Generic Desktop / Mouse
        _mouse = _d
if _kbd is not None and _mouse is not None:
    usb_hid.enable((_kbd, _mouse))
usb_hid.set_interface_name("USB Input Device")

# 4) CDC 两路：
#    console=True → 保留 REPL 控制台（唯一救援通道，关掉就再也改不了代码）
#    data=True    → PC 发命令的通道，就是脚本握手 ID:SingleAutoPico 的那个口
usb_cdc.enable(console=True, data=True)
