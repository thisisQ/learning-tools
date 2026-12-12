# -*- coding: utf-8 -*-
"""输入闸门 / 测谎接管回归（2026-12-12）。

覆盖三件事：
  ① `InputDriver._write` 两层闸门的优先级：
        RELEASE 永远放行 → `paused` 拦一切（含 override）→
        `override_active` 只放行 `override=True`
  ② `CombatEngine.set_lie_override` 的协调顺序，以及「人工急停优先」：
        测谎期间按 F10 解急停，状态机仍保持冻结
  ③ `liebridge._ovr_call` 对新旧 driver 都成立（旧桩没有 override 形参）

不碰真板子：串口用 FakeSer 替身、`verified` 手工置 True，跑完不留副作用。

跑法：
    python tools/probe_gate.py
"""

from __future__ import annotations

import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PASS = 0
FAIL = 0


def ck(cond, msg, got=None):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok   %s" % msg)
    else:
        FAIL += 1
        print("  ×    %s   → %r" % (msg, got))


class Log(list):
    def __call__(self, m):
        self.append(m)


class FakeSer:
    """串口替身：只记写进来的行。"""

    def __init__(self):
        self.lines = []

    def write(self, b):
        self.lines.append(b.decode("utf-8").strip())

    def flush(self):
        pass


def mk_driver():
    """真 InputDriver + 假串口。port 给个不存在的名字，避免 auto_detect 去扫板子。"""
    from core.input_driver import InputDriver
    d = InputDriver(port="COM_NOT_EXIST", log=lambda m: None)
    d._ser = FakeSer()
    d.verified = True
    d.random_delay_ms = 0          # 拟人延时会把探针拖慢
    return d


# ============================================================ ① 驱动闸门
def test_gate():
    print("\n[1] InputDriver 闸门优先级")
    d = mk_driver()
    ser = d._ser

    # 平时：普通键通
    d.key_down("a")
    ck(ser.lines == ["KD 4"], "平时 key_down 正常下发", ser.lines)
    d.key_up("a")
    ser.lines.clear()

    # 急停：拦键盘、拦鼠标、放 RELEASE
    d.set_paused(True)
    ck(ser.lines == ["RELEASE"], "set_paused(True) 立刻发 RELEASE 松键", ser.lines)
    ser.lines.clear()
    d.key_down("a")
    d.move_by(5, 0)
    ck(ser.lines == [], "急停拦下 KD 与 MM", ser.lines)
    ck(d._blocked.get(("KD", "急停")) == 1,
       "拦下的 KD 记在 (KD, 急停) 名下", d._blocked)

    # 急停优先：override 也不能穿过去
    d.move_by(5, 0, override=True)
    d.tap("esc", hold=0.05, override=True)
    ck(ser.lines == [], "急停期间 override=True 照样拦（人工急停优先）", ser.lines)
    ck(d._blocked.get(("MM", "急停")) == 2,
       "override 被急停拦下也记在同一原因下", d._blocked)

    # RELEASE 在任何状态下都放行
    ck(d._write("RELEASE") is True, "急停期间 RELEASE 仍放行（否则键卡在按下）", None)
    d.set_paused(False)
    ser.lines.clear()

    # 测谎接管：普通键拦、override 通
    logs = Log()
    d.log = logs
    d.set_override(True)
    ck(ser.lines == ["RELEASE"], "set_override(True) 也先松键", ser.lines)
    ser.lines.clear()
    d.key_down("a")
    d.tap("pageup")
    d.move_by(5, 0)
    ck(ser.lines == [], "接管期间普通挂机键全拦（KD/PRESS/MM）", ser.lines)
    d.move_by(5, 0, override=True)
    ck(ser.lines == ["MM 5 0"], "接管期间 override 的控鼠放行", ser.lines)
    ser.lines.clear()
    d.tap("esc", hold=0.05, override=True)
    ck(ser.lines and ser.lines[0].startswith("PRESS "),
       "接管期间 override 的 ESC 放行", ser.lines)
    ser.lines.clear()

    # 退出：打汇总日志，计数清空
    d.set_override(False)
    ck(any("[闸]" in m and "MM/测谎" in m for m in logs),
       "退出接管时打 [闸] 汇总，按命令字分原因计数", logs)
    ck(not d._blocked, "汇总后计数清空（下一轮从 0 起）", d._blocked)
    d.key_down("a")
    ck(ser.lines == ["KD 4"], "退出接管后普通键恢复", ser.lines)
    ser.lines.clear()

    # 幂等：重复设同一状态不重复 release
    d.set_override(False)
    ck(ser.lines == [], "重复 set_override(False) 不产生任何写入", ser.lines)
    return d


# ============================================================ ② 引擎协调
class FakeDrv:
    def __init__(self):
        self.calls = []
        self.paused = False
        self.ovr = False

    def set_paused(self, p):
        self.paused = bool(p)
        self.calls.append(("paused", bool(p)))

    def set_override(self, a):
        self.ovr = bool(a)
        self.calls.append(("ovr", bool(a)))


class FakeTrail:
    def __init__(self):
        self.tracks = [object(), object()]
        self._locked_id = 7
        self._locked_until = 99.0


class FakeMotion:
    def __init__(self):
        self.n = 0

    def reset(self):
        self.n += 1


class FakeWC:
    def __init__(self):
        self.motion = FakeMotion()


class FakeVision:
    def __init__(self):
        self.suspend_ev = threading.Event()
        self.tracker = FakeTrail()
        self.wc = FakeWC()


def mk_engine():
    from core.engine import CombatEngine
    e = CombatEngine({}, 0, log=lambda m: None)
    e.driver = FakeDrv()
    e.vision = FakeVision()
    e.fsm = None
    return e


def test_engine():
    print("\n[2] CombatEngine.set_lie_override 协调")
    e = mk_engine()
    d, v = e.driver, e.vision

    e.set_lie_override(True)
    ck(d.calls == [("ovr", True)],
       "进入接管：只动 override，**不动 driver.paused**（动了就拦死桥接）", d.calls)
    ck(d.paused is False, "进入接管后 driver.paused 仍为 False", d.paused)
    ck(v.suspend_ev.is_set(), "进入接管挂起视觉", v.suspend_ev.is_set())
    ck(e.paused is True, "进入接管冻结状态机", e.paused)

    # 幂等
    e.set_lie_override(True)
    ck(d.calls == [("ovr", True)], "重复进入不重复下发", d.calls)

    e.set_lie_override(False)
    ck(d.calls[-1] == ("ovr", False), "退出接管摘掉 override", d.calls)
    ck(not v.suspend_ev.is_set(), "退出接管恢复视觉", v.suspend_ev.is_set())
    ck(e.paused is False, "没按急停时退出接管正常解冻", e.paused)
    ck(v.tracker.tracks == [] and v.tracker._locked_id is None,
       "退出接管清空轨迹与锁定目标", v.tracker.__dict__)
    ck(v.tracker._locked_until == 0.0, "锁定有效期清零", v.tracker._locked_until)
    ck(v.wc.motion.n == 1, "退出接管复位速度估计", v.wc.motion.n)

    # 急停优先：测谎期间按 F10 → 解急停不能把状态机放开
    e2 = mk_engine()
    e2.set_lie_override(True)
    e2.set_paused(True)
    ck(e2.driver.paused is True, "测谎期间 F10 → driver 急停生效", e2.driver.paused)
    e2.set_paused(False)
    ck(e2.driver.paused is False, "F10 解除后 driver 急停解除", e2.driver.paused)
    ck(e2.paused is True,
       "接管未结束 → 解急停后状态机仍冻结（否则会在测谎界面上原地判怪）", e2.paused)
    e2.set_lie_override(False)
    ck(e2.paused is False, "接管结束后才真正解冻", e2.paused)

    # 恢复正常路径不受影响
    e3 = mk_engine()
    e3.set_paused(True)
    ck(e3.driver.paused is True and e3.paused is True, "普通 set_paused(True) 两层都切", None)
    e3.set_paused(False)
    ck(e3.driver.paused is False and e3.paused is False, "普通 set_paused(False) 两层都松", None)


# ============================================================ ③ 桥接调用
def test_bridge():
    print("\n[3] liebridge._ovr_call 兼容")
    from core.liebridge import _ovr_call

    def new_api(a, b=0, override=False):
        return ("new", a, b, override)

    def old_api(a):
        return ("old", a)

    ck(_ovr_call(new_api, 1, b=2) == ("new", 1, 2, True),
       "新 driver：自动带 override=True", _ovr_call(new_api, 1, b=2))
    ck(_ovr_call(old_api, 5) == ("old", 5),
       "旧桩 driver（没有该形参）：退回普通调用，不抛异常", _ovr_call(old_api, 5))

    # 真 driver：桥接那两条调用确实能穿过接管闸门
    d = mk_driver()
    d.set_override(True)
    d._ser.lines.clear()
    _ovr_call(d.move_by, 7, 0)
    _ovr_call(d.tap, "esc", hold=0.05)
    ck(d._ser.lines == ["MM 7 0", "PRESS 41 50"],
       "接管期间桥接的 MM 与 ESC 真的写出去了", d._ser.lines)


def main():
    test_gate()
    test_engine()
    test_bridge()
    print("\n%d 通过 / %d 失败" % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
