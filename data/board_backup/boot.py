# Pico 端启动配置 —— 在开始 USB 枚举前运行
# 作用：在默认 CDC 控制台之外，再开一路 CDC 数据串口用于接收 PC 命令
import usb_cdc
import storage

# 隐藏 CIRCUITPY 盘符：只留 HID 键鼠 + 两个 CDC 串口，插上后不会出现 U 盘。
# 这样和之前那个隐藏盘符的固件效果一样，不会被系统当成存储设备扫到。
# 注意：隐藏后不能再直接拖文件进去。要改脚本时，用任意串口工具连上
# 数据口发一条 SHOWDISK（见 code.py），盘符会立刻出现；改完重启又自动隐藏。
storage.disable_usb_drive()

# console=True  : 保留 REPL 控制台（调试用，会出现一个 COM 口）
# data=True     : 额外的数据串口（脚本通信用，会出现第二个 COM 口）
# 注意：RP2040 endpoint 充足，CDC(2) + HID(3) 可共存；若进入安全模式，
#       把 console 改成 False 只留 data 口。
usb_cdc.enable(console=True, data=True)
