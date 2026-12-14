# -*- coding: utf-8 -*-
"""UnifiedMonitor -> Pico 桥接（独立进程版，仅用于调试）。

**正常使用不要跑这个文件。** 控制台（ui/hud.py）已经把桥接内嵌了，两边同时跑会
抢同一个 COM5 和 24910 端口。这里只在「不开控制台、单独测协议/测鼠标跟随」时用。

协议说明与全部实测数据见 core/liebridge.py（实现）与本文末尾的 main()（参数）。
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from core.liebridge import (Bridge, ClientGeometry, ConfirmWatcher,  # noqa: E402
                           DEFAULT_ESC_TPL, port_in_use)


def main() -> int:
    ap = argparse.ArgumentParser(description="UnifiedMonitor -> Pico 桥接")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--listen-port", type=int, default=24910)
    ap.add_argument("--port", default="",
                    help="Pico 数据串口；留空则按 ID 握手自动找"
                         "（换了 USB 身份后 COM 号会变，别写死）")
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
    ap.add_argument("--esc-thr", type=float, default=0.07,
                    help="SQDIFF 阈值，越小越严（实机真按钮 0.042~0.057，次优 0.14）")
    ap.add_argument("--esc-hz", type=float, default=5.0, help="确认框检测频率")
    ap.add_argument("--esc-cooldown", type=float, default=3.0,
                    help="两次 ESC 最小间隔秒数，防止连按把系统菜单弹出来")
    ap.add_argument("--esc-peek", action="store_true",
                    help="只检测并打印，不真的按 ESC")
    ap.add_argument("--no-esc", action="store_true", help="关闭确认框检测")
    ap.add_argument("--dry-run", action="store_true", help="只打印换算后的屏幕坐标，不动鼠标")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    # 控制台内嵌桥接常驻 24910，这里再起一个会抢走监听权、还抢同一个 COM5
    if port_in_use(args.host, args.listen_port):
        print("[bridge] %s:%d 已被占用 —— 控制台内嵌桥接正在跑，"
              "先关控制台再单独调试" % (args.host, args.listen_port), flush=True)
        return 3

    driver = None
    if not args.dry_run:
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
