# -*- coding: utf-8 -*-
"""把本地文件按 hex 分块经 REPL 写进板子的闪存（改 boot.py 用）。

为什么不用「拖进 CIRCUITPY 盘」
------------------------------
`boot.py` 里有 `storage.disable_usb_drive()`，平时盘符根本不出现。
`code.py` 里那条 `SHOWDISK` 想临时放开，实测回
`ERR:Cannot change USB devices now` —— 运行期已经不允许再改 USB 配置。
所以改文件的唯一通道是 **COM 口的 REPL**（console 那一路）。

用法
----
    python tools/board_push.py data/board_backup/boot_new.py /boot.py
    python tools/board_push.py data/board_backup/boot_new.py /boot.py --reset

写完会把文件按 hex 拉回来逐字节比对；`--reset` 则顺手硬重启让 boot.py 生效。
**boot.py 只在硬重启时执行**，软重载（Ctrl-D）不会重跑它。

端口：默认 COM4。换了 USB 身份（VID/PID）之后编号会变，用 `--repl` 指定。
"""
from __future__ import annotations

import sys
import time

import serial

CHUNK = 256          # 每次写 256 字节（hex 512 字符，REPL 行缓冲留足余量）


def drain(s, t=1.2, quiet=0.25):
    end = time.time() + t
    buf = b""
    while time.time() < end:
        n = s.in_waiting
        if n:
            buf += s.read(n)
            end = time.time() + quiet
        else:
            time.sleep(0.02)
    return buf.decode("utf-8", "replace")


def cmd(s, line, t=1.5):
    s.write(line.encode() + b"\r\n")
    out = drain(s, t)
    if "Traceback" in out:
        print("!! 板子报错：\n" + out)
        raise SystemExit(1)
    return out


def pull(s, path):
    """把板子上的文件按 hex 拉回本地，用于校验。"""
    out = cmd(s, "print('LEN', len(open('%s','rb').read()))" % path)
    size = [ln.split()[1] for ln in out.splitlines() if ln.startswith("LEN ")]
    if not size:
        raise SystemExit("拿不到长度")
    size = int(size[0])
    got = bytearray()
    i = 0
    while len(got) < size:
        o = cmd(s, "print('CK%d', binascii.hexlify(open('%s','rb').read()[%d:%d]).decode())"
                % (i, path, len(got), len(got) + 1000))
        seg = [ln.split(" ", 1)[1].strip() for ln in o.splitlines()
               if ln.startswith("CK%d " % i)]
        if not seg:
            raise SystemExit("%s 第 %d 块没读回来" % (path, i))
        got += bytes.fromhex(seg[0])
        i += 1
    return bytes(got)


def main():
    argv = sys.argv[1:]
    port = "COM4"
    if "--repl" in argv:
        i = argv.index("--repl")
        port = argv[i + 1]
        del argv[i:i + 2]
    do_reset = "--reset" in argv
    argv = [a for a in argv if a != "--reset"]
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    data = open(src, "rb").read()
    print("写入 %s -> %s  %d 字节  经 %s" % (src, dst, len(data), port))

    s = serial.Serial(port, 115200, timeout=0.2)
    try:
        s.write(b"\x03\x03")
        drain(s, 1.5)
        s.write(b"\r\n")            # REPL 会吃掉首字母，先发一个空行垫一下
        drain(s, 0.4)
        cmd(s, "import binascii")
        cmd(s, "f=open('%s','wb')" % dst)
        done = 0
        for off in range(0, len(data), CHUNK):
            seg = data[off:off + CHUNK]
            cmd(s, "f.write(binascii.unhexlify('%s'))" % seg.hex(), 1.0)
            done += len(seg)
            sys.stdout.write("\r  %d/%d 字节" % (done, len(data)))
            sys.stdout.flush()
        print()
        cmd(s, "f.close()")

        back = pull(s, dst)
        print("板子 %d 字节 / 本地 %d 字节 / 逐字节一致 = %s"
              % (len(back), len(data), back == data))
        if back != data:
            raise SystemExit("校验失败，未重启")
        if do_reset:
            print("硬重启（boot.py 只在这时候执行）…")
            s.write(b"import microcontroller\r\n")
            drain(s, 0.6)
            s.write(b"microcontroller.reset()\r\n")
            time.sleep(0.5)
    finally:
        try:
            s.write(b"\x04")
        except Exception:
            pass
        s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
