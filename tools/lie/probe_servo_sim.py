"""[05] 控鼠离线验收：仿真光标 + 真 `MouseServo` 控制律，量「鼠标 vs 真值」。

为什么要单独做这一层
--------------------
`probe_pipeline_closed.py` 量的是「`[04]` 锁点 vs 真值」，那是**没有控鼠延迟**的
数。实机上还有两层滞后：

1. `MouseServo` 自己的指数平滑（`alpha=0.45` 时等效一阶滞后 ~1.2 帧）；
2. 固件 `MM` 报文 + 系统指针移动 + 下一帧抓屏之间的一整拍。

本探针把 `InputDriver` 换成 `SimDriver`（位置由我们自己积分、`move_by` 按帧延迟
生效），其余全部走现役 `core/lie` 真代码，测量链路末端的误差。

两个必须说明的仿真假设
----------------------
* **不读绿准心**：录像里绿准心是**玩家**的鼠标位置（实测 300/300 帧可检出），
  真读它等于在测人手。所以这里把 `detect_crosshair_or_glove` 猴补丁成永远返回
  UNKNOWN，`servo` 走 `driver.position()` 分支 —— 等价于「准心检测零误差」，
  比实机乐观 1~2px，可忽略。
* **不产生像素**：仿真光标不往帧里画准心。实机我们自己的准心会在盘内移动、
  在残差里留一点痕迹（`cursor_r` 那条已实测为负收益，故不建模）。

用法
----
    python tools/lie/probe_servo_sim.py --dir logs/rec_success
    python tools/lie/probe_servo_sim.py --selftest
"""

import argparse
import math
import os
import sys
from collections import deque

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.lie import servo as servo_mod                    # noqa: E402
from core.lie.beam import BeamFilter                       # noqa: E402
from core.lie.detector import DiscMatchDetector            # noqa: E402
from core.lie.pipeline import LiePipeline                  # noqa: E402
from core.lie.stabilizer import Stabilizer                 # noqa: E402
from core.lie.tracker import DiscTracker2                  # noqa: E402

import probe_pipeline_closed as P                          # noqa: E402


class SimDriver:
    """`InputDriver` 的离线替身：位置由自己积分，`move_by` 立即生效。

    这里**不建模观测延迟**：实机 `position()` 走 `GetCursorPos`，读的是实时值。
    真正的延迟在上游 —— `lock` 来自一张十几毫秒前的画面，所以延迟要加在**喂给
    `[05]` 的目标**上（见 `_LagServo`），不是加在读数上。两者差别极大：
    给读数加延迟会变成「相对位移 + 滞后观测」的开环积分，`d2` 直接发散到 18.8%
    （err50 93px），那是模型 artifact，不是物理。

    `vmax` 是单帧最大位移（px/帧），真身峰值 220px/s ≈ 3.7px/帧，`vmax>=10`
    就不会成为瓶颈。
    """

    def __init__(self, x: float, y: float, vmax: float = 1e9) -> None:
        self.x = float(x)
        self.y = float(y)
        self.vmax = float(vmax)
        self.n_move = 0

    # ---- InputDriver 接口 ----
    def position(self):
        return (int(round(self.x)), int(round(self.y)))

    def move_by(self, dx: int, dy: int) -> None:
        dx, dy = int(dx), int(dy)
        if not dx and not dy:
            return
        d = math.hypot(dx, dy)
        if d > self.vmax:
            k = self.vmax / d
            dx, dy = dx * k, dy * k
        self.x += dx
        self.y += dy
        self.n_move += 1

    def click(self, *a, **k):
        pass

    def close(self):
        pass


class _LagServo:
    """把喂给 `[05]` 的 `lock` 延迟 d 帧：等价于「抓到的是 d 帧前的画面」。

    `pipeline` 每帧把当帧 `lock` 交给 `servo.step`，这里先入队，只有队列长度超过
    `delay` 才把最老的那个交给真 `MouseServo`。所以 `delay=1` 时 `[05]` 追的是
    上一帧的目标 —— 这正是抓屏 → 推理 → 控鼠整条链路的端到端滞后。
    """

    def __init__(self, inner, delay: int = 0) -> None:
        self.inner = inner
        self.delay = max(0, int(delay))
        self._q = deque()

    def reset(self) -> None:
        self._q.clear()
        self.inner.reset()

    def step(self, arena_xy, arena_bgr, lock, t: float = 0.0) -> None:
        self._q.append((lock, float(t)))
        if len(self._q) > self.delay:
            lk, tt = self._q.popleft()
            self.inner.step(arena_xy, arena_bgr, lk, tt)

    @property
    def last_jump(self) -> bool:
        return bool(getattr(self.inner, "last_jump", False))

    def click_at(self, xy) -> None:
        self.inner.click_at(xy)


def _patch_crosshair() -> None:
    """让 `servo` 永远走 `driver.position()`：仿真里没有我们自己的准心可读。"""
    servo_mod.detect_crosshair_or_glove = (
        lambda *a, **k: ("UNKNOWN", 0.0, 0.0))


def run_one(src, lo, hi, truths, ts, alpha, lag, max_step, vmax, init,
            jump_gate=True):
    """跑一遍完整链路，返回 (逐帧 (帧号, 鼠标误差, 锁点误差), 发包次数)。"""
    det = DiscMatchDetector(period=376, blank_r=110, cursor_r=0,
                            prev_white_fill=True)
    stage = P._ReplayStage(lo, hi, None)
    if init == "truth" and lo in truths:
        sx, sy = truths[lo]
    elif init == "center":
        sx, sy = 375.0, 250.0
    else:
        sx, sy = float(init), float(init)
    drv = SimDriver(sx, sy, vmax=vmax)
    srv = _LagServo(servo_mod.MouseServo(drv, alpha=alpha, max_step=max_step,
                                         glove_tpl=None, origin=(0, 0),
                                         jump_gate=jump_gate), lag)
    pipe = LiePipeline(stage, det, DiscTracker2(), Stabilizer(),
                       beam=BeamFilter(), servo=srv)

    rows = []
    cap = cv2.VideoCapture(src)
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok or i > hi:
            break
        t = ts[i] if i < len(ts) else i / 59.9
        stage.pos = i                      # 显式喂帧号，和回归探针同口径
        pipe.tick(frame, t)
        lock = pipe.last_lock
        g = truths.get(i)
        if i >= lo and g is not None:
            rows.append((i,
                         math.hypot(drv.x - g[0], drv.y - g[1]),
                         None if lock is None or lock.mode == "LOST"
                         else math.hypot(lock.x - g[0], lock.y - g[1])))
        i += 1
    cap.release()
    return rows, drv.n_move


def _stat(vals, hit):
    if not vals:
        return "     -  "
    v = np.array(vals, np.float32)
    return "%6.1f%%" % (100.0 * (v <= hit).mean())


def _p50(vals):
    return float(np.median(vals)) if len(vals) else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="logs/rec_success")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--jump-gate", type=int, default=1, choices=(0, 1),
                    help="[05] 跳变门开关，对照用")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    src = os.path.join(a.dir, "frames.avi")
    ts = P.load_ts(os.path.join(a.dir, "ts.csv"))
    lo, hi = P.auto_seg(src, 0, 0, 750, 500)
    truths, ng, nc = P.build_truth(src, 0, 0, 750, 500)
    print("追踪段 %d..%d（%d 帧）  真值：绿准心 %d / cursor.csv %d"
          % (lo, hi, hi - lo + 1, ng, nc))

    _patch_crosshair()
    # 起点取追踪段第一帧真值（乐观：实机开局光标可能离得很远，那几帧一定 miss）

    # lag = 端到端延迟帧数（抓屏画面旧 + 固件往返），60fps 下 1 帧 = 16.7ms
    cfgs = [
        # name,            alpha, lag, max_step, vmax
        ("a45 d0 ms40",     0.45,  0,     40,       1e9),
        ("a45 d1 ms40",     0.45,  1,     40,       1e9),
        ("a45 d2 ms40",     0.45,  2,     40,       1e9),
        ("a70 d0 ms40",     0.70,  0,     40,       1e9),
        ("a100 d0 ms40",    1.00,  0,     40,       1e9),
        ("a100 d1 ms40",    1.00,  1,     40,       1e9),
        ("a100 d0 ms80",    1.00,  0,     80,       1e9),
    ]

    hits = (40.0, 50.0, 55.0)
    print("\n=== 鼠标落点（判据 = 鼠标 vs 真值；55px 对齐目标盘直径 110 的一半）"
          "  jump_gate=%s ===" % ("on" if a.jump_gate else "off"))
    print("  %-14s %7s %7s %7s | %7s %7s %7s | %7s %7s %6s"
          % ("配置", "全@40", "全@50", "全@55",
             "盲@55", "P2P@55", "2P@55", "err50", "锁err50", "移动"))
    segs = [
        ("盲区", lambda k: k < lo + 376),
        ("P..2P", lambda k: lo + 376 <= k < lo + 752),
        ("t>=2P", lambda k: k >= lo + 752),
    ]
    for name, alpha, lag, ms, vmax in cfgs:
        rows, nmove = run_one(src, lo, hi, truths, ts, alpha, lag, ms,
                              vmax, "truth", jump_gate=bool(a.jump_gate))
        allc = [c for (_k, c, _l) in rows]
        cells = [_stat(allc, h) for h in hits]
        seg_cells = [_stat([c for (k, c, _l) in rows if fn(k)], 55.0)
                     for (_nm, fn) in segs]
        e50 = _p50(allc)
        le50 = _p50([l for (_k, _c, l) in rows if l is not None])
        print("  %-14s %7s %7s %7s | %7s %7s %7s | %7.1f %7.1f %6d"
              % (name, cells[0], cells[1], cells[2],
                 seg_cells[0], seg_cells[1], seg_cells[2], e50, le50, nmove))
    return 0


def selftest() -> int:
    """SimDriver 语义 + `_LagServo` 的延迟帧数。"""
    ok = True

    def show(tag, cond, msg):
        nonlocal ok
        ok &= bool(cond)
        print("%-34s  %s" % (tag, "OK" if cond else "FAIL  " + msg))

    d = SimDriver(100.0, 100.0)
    d.move_by(10, 0)
    show("[1] move_by 立即生效", d.position() == (110, 100), str(d.position()))

    d = SimDriver(0.0, 0.0, vmax=3.0)
    d.move_by(100, 0)
    show("[2] vmax 限制单帧位移", abs(d.x - 3.0) < 1e-6, "%.2f" % d.x)

    d = SimDriver(5.0, 5.0)
    d.move_by(0, 0)
    show("[3] 零位移不发包", d.n_move == 0 and d.position() == (5, 5), "")

    class _Rec:
        def __init__(self):
            self.got = []

        def reset(self):
            self.got.clear()

        def step(self, _xy, _f, lock, t=0.0):
            self.got.append(lock)

        def click_at(self, xy):
            pass

    rec = _Rec()
    lag = _LagServo(rec, 0)
    for k in range(3):
        lag.step(None, None, k)
    show("[4] lag=0 当场透传", rec.got == [0, 1, 2], str(rec.got))

    rec = _Rec()
    lag = _LagServo(rec, 2)
    for k in range(4):
        lag.step(None, None, k)
    show("[5] lag=2 只收到前两个", rec.got == [0, 1], str(rec.got))
    lag.reset()
    show("[6] reset 清空队列", lag.step(None, None, 9) is None and not rec.got,
         str(rec.got))

    print("\nselftest %s" % ("全过" if ok else "有 FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
