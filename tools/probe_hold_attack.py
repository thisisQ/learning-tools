# -*- coding: utf-8 -*-
"""长按连击实机探针（2026-12-12）。

只做一件事：**按住攻击键 N 秒**（默认每 0.45s 补一枪 `KD` 压固件 2s 看门狗），
然后松开。不抓屏、不识别、不判定 —— 刀数靠你自己数。

为什么必须人工看：`combat.attack_mode="hold"` 押在「客户端按住攻击键会自动连续
出手」这个前提上，而这条在离线环境无法断言（probe_combat 只能验按键序列）。
探针负责回答唯一剩余的问题：我们这种「一次 key_down + 定时续命」的按住方式，
能不能让客户端进入连击。

判读：
  · 3 秒挥 6~8 刀          → 前提成立，把 `core/config.py` 的 `attack_mode` 切成
                             `hold`（只改那一行默认值），再实跑对比起手次数/击杀。
  · 只挥 1 刀然后一动不动   → 客户端只认重复按键消息（KeyRepeat 语义），
                             hold 作废，不要改默认值。
  · 挥了但节奏和 tap 一样   → 连击没触发；先确认 `attack_key` 绑的是不是攻击键。

`--no-refresh` 是反向对照：不续命时 2.0s 后固件应该自己 `release_all()`
（串口会回一行 `WATCHDOG:released`），用来确认看门狗真的在这个板子上生效。

用法（先让角色站在怪旁边、游戏窗口有焦点，运行后 5 秒倒计时再开始）：
    python tools/probe_hold_attack.py --seconds 3
    python tools/probe_hold_attack.py --seconds 4 --no-refresh   # 看 2s 看门狗
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config as conf                       # noqa: E402
from core.input_driver import InputDriver             # noqa: E402
from core.motion import MotionController              # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="长按攻击键 N 秒，看客户端是否连击")
    ap.add_argument("--seconds", type=float, default=3.0, help="按住多久（默认 3）")
    ap.add_argument("--refresh", type=float, default=0.45,
                    help="续命周期（默认 0.45，必须 < 固件 WATCHDOG 2.0）")
    ap.add_argument("--no-refresh", action="store_true", help="不续命（验看门狗）")
    ap.add_argument("--countdown", type=float, default=5.0, help="倒计时秒数")
    a = ap.parse_args()

    cfg = conf.load()
    inp = cfg.get("input") or {}
    # random_delay_ms=0：这一枪要卡准续命时刻，不要拟人抖动
    d = InputDriver(port=inp.get("port", ""),
                    baudrate=inp.get("baudrate", 115200),
                    timeout=inp.get("timeout", 0.5),
                    random_delay_ms=0, log=print)
    if not getattr(d, "ready", False):
        print("Pico 未就绪（没插板子 / 固件没握手）")
        try:
            d.close()
        except Exception:
            pass
        return 1

    m = MotionController(d, cfg, log=print)
    key = m.attack_key
    print("Pico 就绪：%s  攻击键=%s  按住 %.1fs  续命 %s"
          % (getattr(d, "port", "?"), key, a.seconds,
             "关闭（验看门狗）" if a.no_refresh else "%.2fs" % a.refresh))

    for i in range(int(a.countdown), 0, -1):
        print("  %d… 切回游戏窗口（角色站在怪旁边）" % i)
        time.sleep(1.0)

    print(">>> 按住 %s" % key)
    t0 = time.perf_counter()
    n_kd = 0
    try:
        if not m.attack_down():
            print("按下失败（串口写不进去）")
            return 1
        n_kd = 1
        next_ref = t0 + a.refresh
        while time.perf_counter() - t0 < a.seconds:
            if not a.no_refresh and time.perf_counter() >= next_ref:
                m.attack_down()          # 幂等重发，只刷固件 last_cmd
                n_kd += 1
                next_ref += a.refresh
            time.sleep(0.01)
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        m.release_attack()
        dt = time.perf_counter() - t0
        print(">>> 已松手  按住 %.2fs  共发 KD %d 条" % (dt, n_kd))
        if a.no_refresh and dt > 2.0:
            print("    （未续命且超过 2s：串口若出现 WATCHDOG:released，说明看门狗生效）")
        try:
            d.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
