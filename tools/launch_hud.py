# -*- coding: utf-8 -*-
"""控制台启动器：每次用一个新的、像普通程序的文件名把 hud.py 跑起来。

为什么这么做
------------
原来 `newtools 控制台.lnk` 直接指向 `pythonw.exe "E:/wbspace/newtools/ui/hud.py"`，
进程名恒为 `pythonw.exe`、命令行里带完整项目路径，窗口标题还写着项目名 —— 这三样
都是「一眼就认出来」的特征。

实测确认（2026-12-10）：把 pythonw.exe 复制成任意名字、只要把解释器目录放进 PATH，
它就能正常解析 prefix 并加载 site-packages（PySide6 / cv2 / rapidocr 全部 OK），
进程名随之变成那个名字。所以不需要打包，复制一份就够。

这个名字每次启动都换，从一组「普通程序辅助进程」的基干里随机取，再拼 4 位十六进制
后缀。刻意不用 svchost / explorer 这类系统核心进程名 —— 冒用带签名的系统进程反而
更容易被安全软件盯上，带随机后缀的普通组件名才是不起眼的那个。

不做什么
--------
- 不复制整个解释器（只复制一个 100KB 的 exe，DLL 靠 PATH 找）
- 不改项目目录名
- 不留历史副本：每次启动先清空 .rt/ 下的旧 exe
"""

from __future__ import annotations

import glob
import os
import random
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = os.path.join(ROOT, ".rt")

# 基干：都是「某个普通程序的辅助进程」的常见命名风格，且不冒用系统核心进程
STEMS = (
    "AppHelper", "SysTrayAgent", "DeviceMonitor", "InputService",
    "HotKeySvc", "QuickLaunch", "TrayAgent", "PerfMon",
    "SessionHelper", "DeviceAssoc", "AppRuntime", "ShellHelper",
)


def _pick_name() -> str:
    stem = random.choice(STEMS)
    suffix = "%04x" % random.getrandbits(16)
    return "%s_%s" % (stem, suffix)


def _pythonw() -> str:
    """拿 pythonw.exe 当模板：python.exe 会多挂一个控制台窗口。"""
    exe = sys.executable or ""
    if exe.lower().endswith("python.exe"):
        cand = exe[:-len("python.exe")] + "pythonw.exe"
        if os.path.isfile(cand):
            return cand
    return exe


def main(argv) -> int:
    src = _pythonw()
    if not src or not os.path.isfile(src):
        print("找不到 python 解释器：%r" % (src,), file=sys.stderr)
        return 2

    os.makedirs(RT, exist_ok=True)
    # 清掉上一次的副本：目录里只留当前这一个，不堆历史
    for old in glob.glob(os.path.join(RT, "*.exe")):
        try:
            os.remove(old)
        except OSError:
            pass

    name = _pick_name()
    dst = os.path.join(RT, name + ".exe")
    shutil.copy2(src, dst)

    env = dict(os.environ)
    pydir = os.path.dirname(src)
    env["PATH"] = pydir + os.pathsep + env.get("PATH", "")
    # 副本 exe 不在解释器目录里，靠 PATH 找到 python3xx.dll；
    # PYTHONHOME 不设也能正确解析（实测 prefix 自动指回真解释器），
    # 但显式给上更稳，避免 PATH 里混进别的 Python。
    env.setdefault("PYTHONHOME", pydir)
    env["PYTHONIOENCODING"] = "utf-8"

    args = [dst, os.path.join(ROOT, "ui", "hud.py"), "--title", name] + list(argv)
    subprocess.Popen(args, cwd=ROOT, env=env, close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
