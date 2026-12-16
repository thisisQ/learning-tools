# -*- coding: utf-8 -*-
"""L4 战斗层验证工具（05 §2 状态机 / §3 中断 / §4 动作 / §6 脱困）。

三种用法：
  1. 纯合成自测，**不开游戏、不发真按键**：
        python tools/probe_combat.py --selftest
     假驱动 + 假人跑完「走位 / 跑跳 / 下跳 / 爬绳 / 状态迁移 / 卡死 / 边惩罚」。
  2. 实机演练（默认只打印决策，**不按任何键**）：
        python tools/probe_combat.py --live --frames 200
  3. 确认要真按键（角色会动，先确保游戏窗口有焦点、人站在安全平台）：
        python tools/probe_combat.py --live --send --frames 200 --stops 88,90
  4. 先跨图再开打（04 §6 步骤 2~4，会走到出口门、发 Up、等 OCR 确认换图）：
        python tools/probe_combat.py --live --send --to 104000400 --stops 24,17

`--live` 不带 `--send` 是**只读演练**：会抓屏、会识别、会打印「我要做什么」，
但一个按键都不发。这是故意的——战斗状态机一跑就是满屏乱走，误触代价太大。
"""
from __future__ import annotations

import os
import sys
import time
from types import SimpleNamespace
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.combat import (BotState, CombatFSM, PatrolPhase,  # noqa: E402
                         PlatformPatrolFSM, WorldState, _StopAny, to_rect)
from core.config import load  # noqa: E402
from core.motion import MotionController  # noqa: E402
from core.topology import PlatformEdge  # noqa: E402


# --------------------------------------------------------------------------- 自测工具

class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad: List[str] = []

    def __call__(self, cond: bool, title: str, detail="") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s   %s" % (title, detail))
        return bool(cond)

    def report(self) -> int:
        print("\n通过 %d 条，失败 %d 条" % (self.ok, len(self.bad)))
        for t in self.bad:
            print("  ×", t)
        return 0 if not self.bad else 1


class FakeDriver:
    """记录每次按键的假驱动。`held` 与 FakePlayer 联动，所以走位是闭环的。"""

    paused = False          # 与 InputDriver 同名的暂停闸门，FSM 的中断通道会读它

    def __init__(self) -> None:
        self.events: List[tuple] = []
        self.held: set = set()
        self.on_tap = None

    def _push(self, kind: str, key: str, hold: float = 0.0) -> None:
        self.events.append((time.perf_counter(), kind, key, hold))

    def key_down(self, k: str) -> None:
        self.held.add(k)
        self._push("down", k)

    def key_up(self, k: str) -> None:
        self.held.discard(k)
        self._push("up", k)

    def tap(self, k: str, hold: float = 0.05) -> None:
        self._push("tap", k, float(hold))
        if self.on_tap is not None:
            self.on_tap(k)

    def release_all(self) -> None:
        self.held.clear()
        self._push("release", "")

    # ---- 断言用
    def seq(self) -> List[tuple]:
        return [(e[1], e[2]) for e in self.events]

    def first_index(self, kind: str, key: str) -> int:
        for i, e in enumerate(self.events):
            if e[1] == kind and e[2] == key:
                return i
        return -1

    def clear(self) -> None:
        self.events.clear()
        self.held.clear()


class FakePlayer:
    """按 held 里的方向键推算位置。时间用真实时钟推，所以走位函数照常闭环。"""

    def __init__(self, driver: FakeDriver, x: float = 0.0, y: float = 400.0,
                 speed: float = 1200.0, climb_speed: float = 900.0,
                 climb_top: Optional[float] = None,
                 drop_on_down: float = 60.0) -> None:
        self.d = driver
        self.x = float(x)
        self.y = float(y)
        # 下跳一次掉多远。默认 60（老用例都按 60 写断言）；落差小的边
        # （P6→P7 实测 28px）要单独给 28 才能验证「按边算 drop_min」。
        self.drop_on_down = float(drop_on_down)
        self.speed = float(speed)
        self.climb_speed = float(climb_speed)
        # 绳顶：真游戏里爬到绳顶客户端就不让继续上，y 停在这里。
        # 不给的话 climb_ladder 的「y 停住 = 到顶」永远不成立，会一路爬出屏（实测 -2001）。
        self.climb_top = None if climb_top is None else float(climb_top)
        self.climb_enabled = True
        self.frozen = False
        self._t = time.perf_counter()
        driver.on_tap = self._on_tap

    def _advance(self) -> None:
        now = time.perf_counter()
        dt = now - self._t
        self._t = now
        if self.frozen:
            return
        if "left" in self.d.held:
            self.x -= self.speed * dt
        if "right" in self.d.held:
            self.x += self.speed * dt
        if "up" in self.d.held and self.climb_enabled:
            self.y -= self.climb_speed * dt
            if self.climb_top is not None and self.y < self.climb_top:
                self.y = self.climb_top
        if "down" in self.d.held:
            self.y += self.climb_speed * dt

    def _on_tap(self, key: str) -> None:
        # 下跳：按住 Down 时按 Alt → 角色掉一格
        if self.frozen:
            return
        if key == "alt" and "down" in self.d.held:
            self._advance()
            self.y += self.drop_on_down

    def x_now(self) -> float:
        self._advance()
        return self.x

    def y_now(self) -> float:
        self._advance()
        return self.y


def make_cfg(**kw) -> dict:
    """`patrol` 是顶层配置键，其余都塞进 combat 段（与 config.json 的结构一致）。"""
    cfg = load()
    # 自测不能跟着用户当前选的模式走：config.json 里 patrol.mode 一旦是 hold，
    # 逼近/跨层这类平台模式的断言会连带变红（实测用户切定点后 3 条误报）。
    cfg.setdefault("patrol", {})["mode"] = "platform"
    # 2026-12-16：HUD 会把自动按键/回血勾选实时写进 config.json。自测的动作序列
    # 断言必须只由用例自己灌的 action 决定（_test_potion / _test_rapid 会设），
    # 否则用户一开 rapid1 就会多出一颗 tap 把 §5.3 起手序列断言打红。
    cfg["action"] = {}
    # 2026-12-14 删掉 tap 之后不再需要钉 `attack_mode`：全仓库只剩 hold 一条
    # 路径，配置里连这个字段都删了，`_mk_fsm(attack_mode=...)` 传进来也无人读。
    for k, v in kw.items():
        if k == "patrol":
            cfg["patrol"].update(v or {})
        else:
            cfg["combat"][k] = v
    return cfg


# --------------------------------------------------------------------------- 自测：动作层

def _test_walk(ck: Check) -> None:
    print("\n§4.1 地面走位 walk_to_x")
    cfg = make_cfg(walk={"tolerance": 18, "timeout": 3.5, "safe_margin": 25,
                         "duty_scale": 0.4, "period": 0.005})

    # 1) 正常到位
    d = FakeDriver()
    p = FakePlayer(d, x=0.0, speed=1500.0)
    m = MotionController(d, cfg)
    ok = m.walk_to_x(300, p.x_now, timeout_sec=1.5)
    ck(ok and abs(p.x_now() - 300) <= 20, "走到 300 并停在容差内",
       (ok, round(p.x_now(), 1)))
    ck("right" not in d.held, "到位后方向键已松开", d.held)

    # 2) 向左走
    d.clear()
    ok = m.walk_to_x(-200, p.x_now, timeout_sec=2.0)
    ck(ok and abs(p.x_now() + 200) <= 20, "反向走到 -200", (ok, round(p.x_now(), 1)))

    # 3) 防跌落：目标越界被夹到 [x_min+margin, x_max-margin]
    d.clear()
    m.walk_to_x(9999, p.x_now, platform_bounds=(-400.0, 400.0), timeout_sec=2.0)
    ck(p.x_now() <= 400 - 25 + 20, "目标 9999 被安全边距夹进平台内（≤395）",
       round(p.x_now(), 1))

    # 4) 超时：人冻住不动
    d.clear()
    p.frozen = True
    t0 = time.perf_counter()
    ok = m.walk_to_x(300, p.x_now, timeout_sec=0.25)
    dt = time.perf_counter() - t0
    ck(not ok and dt < 0.6, "人不动时按时超时返回 False（%.2fs）" % dt)
    ck("right" not in d.held, "超时后方向键已松开")
    p.frozen = False

    # 5) 提前起跳门控
    d.clear()
    p.x = 0.0
    p._t = time.perf_counter()
    ok = m.walk_to_x(2000, p.x_now, early_takeoff_x=200,
                     preserve_direction_on_arrival=True, timeout_sec=2.0)
    ck(ok and "right" in d.held and p.x_now() >= 199,
       "过起跳线即返回且方向键保持按下（接力跑跳）",
       (ok, round(p.x_now(), 1), sorted(d.held)))
    m.release_dir()

    # 6) 攻击中断让行
    d.clear()
    p.x = 0.0
    p._t = time.perf_counter()
    ok = m.walk_to_x(2000, p.x_now, interrupt=lambda: True, timeout_sec=2.0)
    ck(not ok and m.last_walk_priority_interrupted,
       "中断回调为真时立即刹车并置 last_walk_priority_interrupted")
    ck(not d.held, "中断后所有键已释放", d.held)

    # 7) 连续看不见人 → 刹车（不许一直按着方向键）
    d.clear()
    calls = {"n": 0}

    def lost_x():
        calls["n"] += 1
        return 0.0 if calls["n"] <= 2 else None

    t0 = time.perf_counter()
    ok = m.walk_to_x(2000, lost_x, timeout_sec=3.0)
    dt = time.perf_counter() - t0
    ck(not ok and dt < 1.2, "连续丢人 0.5s 就刹车，不等满超时（%.2fs）" % dt)
    ck(not d.held, "丢人刹车后方向键已松开")

    # 8) 冲过起跳线也要返回（target==line 时最易踩：跑过线后 dx 变号，旧代码
    #    用实时 dx 判方向 → 条件永远不成立 → 一路按到超时。实机"差-8 超时"就是这个）
    d.clear()
    p2 = FakePlayer(d, x=160.0, speed=6000.0)   # 每 5ms 走 30px，必然越过线
    m2 = MotionController(d, cfg)
    ok = m2.walk_to_x(200, p2.x_now, tolerance=1, early_takeoff_x=200,
                      preserve_direction_on_arrival=True, timeout_sec=1.5)
    ck(ok and p2.x_now() > 200,
       "冲过起跳线（x>线）也立即返回 True，不等超时",
       (ok, round(p2.x_now(), 1)))
    m2.release_dir()
    ck(not d.held, "起跳返回后调用方能收干净方向键", sorted(d.held))

    # 9) 方向回调喂运动模型：点按的「松」不许把意图方向归零（01 §7.1）
    d.clear()
    p3 = FakePlayer(d, x=0.0, speed=1500.0)
    m3 = MotionController(d, cfg)
    h = []
    m3.dir_hook = lambda v: h.append(v)
    ok = m3.walk_to_x(60, p3.x_now, timeout_sec=2.0)   # 末段进入自动点按
    # 2026-12-10 release_dir 起无条件补发左右抬起（丢包保险）→ 收尾会连续回调 0，
    # 只要求「非零回调恒为 +1」且最后归零。
    _nz = [v for v in h if v != 0]
    ck(ok and len(h) > 5 and set(_nz) == {1} and h[-1] == 0,
       "点按期间意图方向恒为 +1，非收尾不归零（共 %d 次回调）" % len(h),
       (sorted(set(h)), h[-1:]))

    # 10) 05 §4.1：**有起跳线时容差作废**，只认过线。
    #     人停在「线前 10px」（在容差 18 内），旧代码会立刻返回 True →
    #     带着不足的速度起跳 → 落不到目标平台 → JUMP_RIGHT 连续失败被惩罚改路。
    d.clear()
    p4 = FakePlayer(d, x=190.0, speed=1500.0)          # 线 200，还差 10px
    m4 = MotionController(d, cfg)
    ok = m4.walk_to_x(200, p4.x_now, tolerance=18, early_takeoff_x=200,
                      preserve_direction_on_arrival=True, timeout_sec=1.5)
    ck(ok and p4.x_now() >= 200,
       "差在容差内但有起跳线时不过线不返回（实到 >= 线）",
       (ok, round(p4.x_now(), 1)))
    m4.release_dir()
    ck(not d.held, "收尾干净", sorted(d.held))

    # 11) 按键续命：全速段按住方向键时，每 _REFRESH_SEC 无条件重发 KD。
    #     2026-12-02 实测根因是固件 `WATCHDOG=2.0`（2 秒没新命令就 release_all），
    #     一次 KD 只活 2 秒；原来靠「发现 x 不动才补发」，于是每走 2.1 秒停 0.6 秒。
    d.clear()
    p5 = FakePlayer(d, x=0.0, speed=1500.0)
    m5 = MotionController(d, cfg)
    p5.frozen = True
    m5.walk_to_x(600, p5.x_now, timeout_sec=1.6)
    downs = [e for e in d.events if e[1] == "down" and e[2] == "right"]
    ck(m5.stats["rekey"] >= 2 and len(downs) >= 3,
       "人不动也每 0.45s 续命一次 KD（重发 %d 次 / KD 共 %d 条）"
       % (m5.stats["rekey"], len(downs)), (m5.stats["rekey"], len(downs)))
    p5.frozen = False

    # 12) 正常走动**同样**要定时续命 —— 看门狗不看你走没走。
    #     走 400px @300px/s ≈ 1.33 秒，中途必须补发 ≥2 次（0.45 / 0.90）。
    d.clear()
    p6 = FakePlayer(d, x=0.0, speed=300.0)
    m6 = MotionController(d, cfg)
    t6 = time.perf_counter()
    ok = m6.walk_to_x(400, p6.x_now, timeout_sec=3.0)
    dt6 = time.perf_counter() - t6
    ck(ok and m6.stats["rekey"] >= 2,
       "正常走动也定时续命（%.2f 秒里重发 %d 次）" % (dt6, m6.stats["rekey"]),
       (ok, round(dt6, 2), m6.stats["rekey"]))

    # 13) 用户 2026-12-02「在平台上走动走走停停」：点按减速的门槛从
    #     tolerance*3（54px）收到 fine_px（15px）。距目标 40px 必须全程按住。
    d.clear()
    p7 = FakePlayer(d, x=0.0, speed=1500.0)
    m7 = MotionController(d, cfg)
    p7.frozen = True                        # 停在原地，只看按键状态
    m7.walk_to_x(40, p7.x_now, timeout_sec=0.5)
    ups = [e for e in d.events if e[1] == "up" and e[2] == "right"]
    ck(len(ups) <= 2,
       "距目标 40px 不再点按（无周期松键，仅收尾 release_dir 的两记安全抬起）", ups)

    # 14) 最后 15px 仍然点按减速（普通走位 tol=18 时根本走不到这段，
    #     所以用精细对齐的 tol=8 验证：dx=10 落在 (8, 15) 区间）
    d.clear()
    p8 = FakePlayer(d, x=0.0, speed=1500.0)
    m8 = MotionController(d, cfg)
    p8.frozen = True
    m8.walk_to_x(10, p8.x_now, tolerance=8, timeout_sec=0.5)
    ups = [e for e in d.events if e[1] == "up" and e[2] == "right"]
    ck(len(ups) >= 3, "最后 15px 仍点按减速（%d 次松键）" % len(ups), len(ups))


def _test_jump(ck: Check) -> None:
    print("\n§4.2 跑跳接力 / 原地跳")
    cfg = make_cfg(jump={"run_delay": 0.02, "hold": 0.06, "land_wait": 0.12, "nudge": 0.04})

    d = FakeDriver()
    p = FakePlayer(d, x=0.0, y=300.0)
    m = MotionController(d, cfg)

    # 跑跳：必须先按住方向、再按 Alt
    d.clear()
    m.jump_step("right", get_player_y=p.y_now, is_grounded=lambda: True)
    i_dir = d.first_index("down", "right")
    i_jump = d.first_index("tap", "alt")
    ck(0 <= i_dir < i_jump, "跑跳先按方向再按跳（方向=%d 跳=%d）" % (i_dir, i_jump))
    ck("right" not in d.held, "落地后方向键已松开")
    ck(all(k not in d.held for k in ("alt", "right", "left")), "无按键残留", d.held)

    # 原地跳：不许发方向键
    d.clear()
    m.jump_step(None, stationary=True, get_player_y=p.y_now)
    seq = d.seq()
    ck(("down", "left") not in seq and ("down", "right") not in seq,
       "原地跳不发方向键", seq[:6])
    ck(("tap", "alt") in seq, "原地跳确实按了跳键")


def _test_down_jump(ck: Check) -> None:
    print("\n§4.3 平台下跳 down_jump")
    cfg = make_cfg(down_jump={"hold_down": 0.03, "hold_alt": 0.05, "gap": 0.02,
                             "drop_min": 40, "timeout": 0.8})
    d = FakeDriver()
    p = FakePlayer(d, y=400.0)
    m = MotionController(d, cfg)
    ok = m.down_jump(p.y_now)
    i_down = d.first_index("down", "down")
    i_alt = d.first_index("tap", "alt")
    i_up = d.first_index("up", "down")
    ck(ok, "下跳成功（下落 ≥40px）")
    ck(0 <= i_down < i_alt, "Down 必须先于 Alt（%d < %d）" % (i_down, i_alt))
    ck(i_up > i_alt, "Alt 抬起后 Down 才松开（%d > %d）" % (i_up, i_alt))
    ck("down" not in d.held, "下跳结束后 Down 已松开")

    # 没掉下去 → 必须返回 False，不能瞎报成功
    d.clear()
    p.frozen = True
    p.climb_enabled = False
    ok2 = MotionController(d, cfg).down_jump(p.y_now)
    ck(not ok2, "Y 没下落时返回 False（不许谎报成功）")
    p.frozen = False

    # 一次跳变 60px：判成功，且日志里的落差必须是真实值 60。
    # 旧代码把 `break` 写在 `best = max(best, y)` 前面，日志会打成「109→109（0px）成功」，
    # 人看着像判据出错，其实只是 best 少更新了一拍（2026-12-10 用户抓出来）。
    logs = []
    it = iter([400.0, 460.0])
    ok3 = MotionController(d, cfg, log=logs.append)._verify_drop(
        lambda: next(it, 460.0), 400.0, 40.0, 0.6)
    ck(ok3, "一次跳变 60px 判成功")
    ck(bool(logs) and "（60px" in logs[-1],
       "日志落差按真实值打（不能是 0px）", logs[-1:] if logs else None)

    # 分段下降：每帧只掉 25px、累计 75px。旧代码用「逐帧差」判，best 一路追高
    # （400→425→450），单步差永远凑不够 40，真掉下去了反而报失败。
    vals = [400.0, 425.0, 450.0, 475.0]
    i2 = {"n": -1}

    def _gy2():
        i2["n"] += 1
        return vals[min(i2["n"], len(vals) - 1)]

    ok4 = MotionController(d, cfg)._verify_drop(_gy2, 400.0, 40.0, 0.8)
    ck(ok4, "分段下降累计 75px 判成功（按总落差判，不是逐帧差）")


def _test_climb(ck: Check) -> None:
    print("\n§4.4 梯绳对齐与攀爬 climb_ladder")
    cfg = make_cfg(climb={"align_tol": 3, "align_scale": 0.4, "grab_lead": 0.01,
                          "jump_tap": 0.01, "confirm_sec": 0.06, "grab_retry": 0,
                          "check_sec": 0.02, "climb_timeout": 3.0, "top_hold_sec": 0.02,
                               "top_land_sec": 0.02},
                   walk={"tolerance": 18, "timeout": 3.0, "safe_margin": 25,
                         "duty_scale": 0.4, "period": 0.005})
    d = FakeDriver()
    p = FakePlayer(d, x=0.0, y=500.0, climb_speed=1200.0, climb_top=200.0)
    m = MotionController(d, cfg)

    ok = m.climb_ladder(0.0, target_y=200.0, get_player_x=p.x_now,
                        get_player_y=p.y_now, timeout_sec=2.0)
    ck(ok, "对齐后抓绳并爬到顶（y=%.0f）" % p.y_now())
    ck("up" not in d.held, "爬完 Up 已松开")
    ck(("tap", "alt") in d.seq(), "抓绳起跳用了 tap")
    # 2026-12-02：到顶不再 tap 跳，改成继续按住 up 让客户端自己把人抬上台面。
    # 原来「松 up 再跳」跳起来一下就落回绳上（截图里人挂在台面下沿）。
    ck(d.seq().count(("tap", "alt")) == 1,
       "到顶不再额外 tap 跳（全程只抓绳那一次）", d.seq().count(("tap", "alt")))

    # 绳尾悬空 34~72px（本图 8 根实测），站着按上够不着 → 抓绳前必须先起跳
    i_down = d.first_index("down", "up")
    i_jump = d.first_index("tap", "alt")
    ck(i_down >= 0 and i_jump > i_down,
       "先按住 Up 再起跳（跳起来碰绳子，不是站着按）", (i_down, i_jump))

    # 抓不住绳：Y 不下降 → 必须失败退出，不能一直按着 Up
    d.clear()
    p.y = 500.0
    p.climb_enabled = False
    ok2 = MotionController(d, cfg).climb_ladder(0.0, target_y=200.0, get_player_x=p.x_now,
                                                get_player_y=p.y_now, timeout_sec=2.0)
    ck(not ok2, "跳完落回原地时判抓绳失败（Y 没变高）")
    ck("up" not in d.held, "抓绳失败后 Up 已松开", d.held)
    p.climb_enabled = True

    # 半路停滞（擦边吸附，2026-12-10 17:10 实测）：抓住后 y 停在半空不爬，
    # 客户端其实没认成「挂住」。这时不能直接判脱绳整段重来 —— 先松 up 再重按，
    # 相当于人重新按一下上，重新做一次吸附判定。
    cfgS = make_cfg(climb={"align_tol": 3, "align_scale": 0.4, "grab_lead": 0.01,
                           "jump_tap": 0.01, "confirm_sec": 0.02, "grab_retry": 0,
                           "check_sec": 0.005, "climb_timeout": 3.0, "top_hold_sec": 0.02,
                           "top_land_sec": 0.02, "stall_sec": 0.04, "stuck_retry": 1,
                           "stuck_relead": 0.02,
                           # 这一条只验「爬行半路停滞」，抓绳顺序无关 → 关掉横扫，
                           # 否则新代码会先跑一次真横扫，把按键序列污染掉
                           "diag_grab": False},
                    walk={"tolerance": 18, "timeout": 3.0, "safe_margin": 25,
                          "duty_scale": 0.4, "period": 0.005})
    dS = FakeDriver()
    mS = MotionController(dS, cfgS)
    mS._grab_ladder = lambda *a, **kw: True      # 只验爬行监控，跳过抓绳
    readsS = {"n": 0}

    def _gyS():
        # 没松过 up 就一直卡在 500（擦边吸附：贴住但不爬）；松过一次（重按）后才开始爬
        if ("up", "up") not in dS.seq():
            return 500.0
        readsS["n"] += 1
        return max(200.0, 500.0 - readsS["n"] * 80.0)

    okS = mS.climb_ladder(0.0, target_y=200.0, get_player_x=lambda: 0.0,
                          get_player_y=_gyS, timeout_sec=3.0)
    seqS = dS.seq()
    relink = any(seqS[i] == ("up", "up") and i + 1 < len(seqS)
                 and seqS[i + 1] == ("down", "up") for i in range(len(seqS)))
    ck(okS and relink,
       "半路停滞 → 松 up 再重按一次继续爬（不直接判脱绳）", (okS, relink))

    # 单边判据（2026-12-03）：高层平台视觉 Y 有**负向死区**（实测 P12 差 -22、
    # P18 差 -31）。原来写 abs(y-target)<=tol，abs 恒 > 12 → 提前退出条件永远为假，
    # 「保持 up 0.45s」+「松手落定 0.45s」两段各死等满，爬一次绳白站 0.9s。
    # 现在只防「人挂在台面下面」（y 比台面大），y 比台面小多少都算站上去了。
    m3 = MotionController(FakeDriver(), make_cfg())
    _t0 = time.perf_counter()
    m3._wait_on_floor(lambda: 178.0, 200.0, 0.45, 12.0)   # 台面 200，视觉高 22
    _dt = time.perf_counter() - _t0
    ck(_dt < 0.25, "y 比台面高 22px（负向死区）→ 站稳就提前退出，不死等 0.45s",
       round(_dt, 3))
    _t0 = time.perf_counter()
    m3._wait_on_floor(lambda: 240.0, 200.0, 0.20, 12.0)   # 挂在台面下 40px
    _dt2 = time.perf_counter() - _t0
    ck(_dt2 >= 0.18, "y 比台面低 40px（真挂在台面下）→ 照样等满，不误判站上去",
       round(_dt2, 3))
    # 重试机制本身还在（默认 grab_retry=0 已关，因为原地重试位置/时机全一样、
    # 实测等于同一个坑跳两遍）。这里显式开 1，只为验证机制没坏 ——
    # 将来要做「偏移重试 / 小步盲扫」时就是改这一处。
    cfg2 = make_cfg(climb={"align_tol": 3, "align_scale": 0.4, "grab_lead": 0.01,
                           "jump_tap": 0.01, "confirm_sec": 0.05, "grab_retry": 1,
                           "check_sec": 0.02, "climb_timeout": 2.0, "top_hold_sec": 0.02,
                               "top_land_sec": 0.02},
                    walk={"tolerance": 18, "timeout": 3.0, "safe_margin": 25,
                          "duty_scale": 0.4, "period": 0.005})
    d3 = FakeDriver()
    p3 = FakePlayer(d3, x=0.0, y=500.0)
    p3.climb_enabled = False
    m3 = MotionController(d3, cfg2)
    ok3 = m3.climb_ladder(0.0, target_y=200.0, get_player_x=p3.x_now,
                          get_player_y=p3.y_now, timeout_sec=2.0)
    ck(not ok3, "两次都没抓住 → 判失败（不许谎报成功）")
    ck(m3.stats["climb_retry"] == 1, "显式开 grab_retry 时重试 1 次（默认已关）",
       m3.stats["climb_retry"])
    ck("up" not in d3.held, "重试也失败后 Up 已松开", d3.held)
    p3.climb_enabled = True

    # ---- 下绳方向 + y 口径（2026-12-10）----
    # target_y 是**台面**（脚底口径），get_player_y 是**黄点**口径，差一个 bias。
    # 遗迹之墓4 实测 bias=51：旧代码拿黄点 y 直接减台面 y，diff 恒为 -51 < -12，
    # 每根绳都判「没下到台面」—— 人明明已经站上去了。
    d4 = FakeDriver()
    p4 = FakePlayer(d4, x=0.0, y=60.0, climb_speed=1200.0)
    floor4 = 149.0          # 台面 200 - bias 51

    def _y4():
        return min(p4.y_now(), floor4)

    m4 = MotionController(d4, cfg)
    ok4 = m4.climb_ladder(0.0, target_y=200.0, get_player_x=p4.x_now,
                          get_player_y=_y4, direction="down", on_rope=True,
                          bias=51.0, timeout_sec=3.0)
    ck(ok4, "下绳到台面判成功（黄点口径已折算，不再差 bias）", (_y4(), ok4))
    ck("down" not in d4.held, "下绳成功后 Down 已松开", d4.held)

    # 对照组：不给 bias（= 旧口径）就必须判失败，否则这条回归等于没测
    d5 = FakeDriver()
    p5 = FakePlayer(d5, x=0.0, y=60.0, climb_speed=1200.0)

    def _y5():
        return min(p5.y_now(), floor4)

    ok5 = MotionController(d5, cfg).climb_ladder(
        0.0, target_y=200.0, get_player_x=p5.x_now, get_player_y=_y5,
        direction="down", on_rope=True, bias=0.0, timeout_sec=3.0)
    ck(not ok5, "不传 bias 时按旧口径必然判失败（钉住这个坑，防以后又漏传）", ok5)

    # ---- slide_down_rope：定点脱绳用，按住 Down 滑到停住 ----
    d6 = FakeDriver()
    p6 = FakePlayer(d6, x=784.0, y=20.0, climb_speed=1200.0)

    def _y6():
        return min(p6.y_now(), floor4)

    m6 = MotionController(d6, cfg)
    ok6 = m6.slide_down_rope(_y6, timeout_sec=2.0, stall_sec=0.15)
    ck(ok6 and abs(_y6() - floor4) < 2.0,
       "脱绳下滑：按住 Down 一路滑到台面停住", (ok6, round(_y6(), 1)))
    ck("down" not in d6.held, "脱绳后 Down 已松开（finally 无条件抬键）", d6.held)
    d7 = FakeDriver()
    p7 = FakePlayer(d7, x=784.0, y=20.0, climb_speed=1200.0)
    p7.frozen = True
    ok7 = MotionController(d7, cfg).slide_down_rope(
        p7.y_now, timeout_sec=2.0, stall_sec=0.15)
    ck(not ok7, "按 Down 不往下滑（已在绳底/没抓住）→ 快速返回 False", ok7)
    ck("down" not in d7.held, "没下滑也不会把 Down 留在按下状态", d7.held)


# --------------------------------------------------------------------------- 自测：状态机

def _tgt(**kw) -> SimpleNamespace:
    base = dict(is_fresh_for_attack=True, is_in_attack_range=True,
                relative_direction="right", center=(120, 400), distance=60,
                track_id=1, name="蓝蜗牛", is_in_range=True)
    base.update(kw)
    return SimpleNamespace(**base)


def _mk_fsm(topo=None, hwnd: int = 0, **combat) -> tuple:
    cfg = make_cfg(**combat)
    d = FakeDriver()
    p = FakePlayer(d, x=100.0, y=400.0)
    m = MotionController(d, cfg)
    box: Dict[str, object] = {}

    def snap():
        ws = box.get("ws")
        if isinstance(ws, dict):
            ws = WorldState(**ws)
            box["ws"] = ws
        return ws

    fsm = CombatFSM(d, m, topo, cfg, snapshot=snap, hwnd=hwnd)
    return fsm, box, d, p


def _test_states(ck: Check) -> None:
    print("\n§2/§5 战斗状态迁移")
    # 0) 攻击盒格式：02 给 (x,y,w,h)，tracker 要四角。混用不报错但锁敌恒空。
    ck(to_rect((636, 267, 280, 280)) == (636.0, 267.0, 916.0, 547.0),
       "attack_box (x,y,w,h) → 四角 (x0,y0,x1,y1)")
    ck(to_rect((60, 120, 280, 280)) == (60.0, 120.0, 340.0, 400.0),
       "人物在屏幕左侧（x0 < w）也照样按宽高算，不做猜测")
    ck(to_rect(None) is None, "None 透传不炸")

    # 0b) can_hit 与 ws.can_reach 同口径（2026-12-03）。
    #     原来 can_hit 只判 is_in_attack_range，怪掉进**身后盒**时不打断走位 →
    #     人一路按着方向键朝怪走，走到脸上被撞才停（用户实测「贴脸才打」）。
    #     can_hit 只读 self.cache，用一个只有 cache 的壳就能测。
    from core.engine import VisionEngine
    shell = SimpleNamespace(cache={})
    ck(VisionEngine.can_hit(shell) is False, "can_hit：没有快照 → False")
    shell.cache["ws"] = WorldState(player_found=True, player_xy=(700.0, 400.0),
                                   target=_tgt(
        is_in_attack_range=False, needs_turn=True, distance=200, center=(600, 400)))
    ck(VisionEngine.can_hit(shell) is True,
       "can_hit：怪只在身后盒（needs_turn）也算能打，必须打断走位")
    # 玩家没定位（player_xy=None）→ 没有真盒子，走位不许被「冻结 bool」打断（2026-12-11）
    shell.cache["ws"] = WorldState(player_found=False, player_xy=None, target=_tgt(
        is_in_attack_range=True, distance=0, center=(600, 400)))
    ck(VisionEngine.can_hit(shell) is False,
       "can_hit：玩家未定位 → 不打断走位（没盒子就没有能打这回事）")
    shell.cache["ws"] = WorldState(player_found=True, target=_tgt(
        is_in_attack_range=False, needs_turn=False, distance=600, center=(900, 400)))
    ck(VisionEngine.can_hit(shell) is False, "can_hit：两个盒都不在 → 不打断（继续靠近）")

    # 前台自检（用户 2026-12-02 实跑根因：点完 HUD 按钮，前台留在 HUD 上，
    # Pico 的 HID 按键全被 HUD 吃掉 —— 抓屏照常、坐标照读，角色一步不动）。
    # 这里只验「只报不停」：没填 hwnd 不许误报，填了且不符要留日志但不阻断。
    fsm0, _b0, _d0, _p0 = _mk_fsm()
    ck(fsm0._check_focus("t") is True, "没填 hwnd 时前台自检恒为真（不误报）")

    logs: List[str] = []
    fsm1, _b1, _d1, _p1 = _mk_fsm(hwnd=1234567)      # 一个绝不可能是前台的句柄
    fsm1.log = logs.append
    r = fsm1._check_focus("t", every=0.0)
    ck(r is False and any("不在前台" in s for s in logs),
       "hwnd 与前台不符 → 报「按键大概率无效」但不阻断",
       (r, logs[:1]))

    fsm, box, d, p = _mk_fsm()
    fsm.state = BotState.PATROLLING

    # 1) 攻击盒内新鲜怪 → ATTACKING
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0), facing=1,
                           target=_tgt(is_in_attack_range=True), player_found=True)
    fsm.tick()
    ck(fsm.state is BotState.ATTACKING, "攻击盒内有新鲜怪 → ATTACKING", fsm.state)

    # 2) 打一刀 + 冷却
    d.clear()
    fsm.attack_cd_until = 0.0
    fsm.tick()
    ck(("down", "ctrl") in d.seq(), "ATTACKING 里按住攻击键")
    n1 = len([e for e in d.events if e[1] == "down" and e[2] == "ctrl"])
    fsm.tick()
    n2 = len([e for e in d.events if e[1] == "down" and e[2] == "ctrl"])
    ck(n2 == n1, "按住期间不重复按下攻击键（%d → %d）" % (n1, n2))

    # 3) 怪在身后 → 先转身
    d.clear()
    fsm.attack_cd_until = 0.0
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0), facing=1,
                           target=_tgt(relative_direction="left"), player_found=True)
    fsm.tick()
    seq = d.seq()
    i_turn = seq.index(("tap", "left")) if ("tap", "left") in seq else -1
    i_hit = seq.index(("down", "ctrl")) if ("down", "ctrl") in seq else -1
    # hold 下已按住时换向 = 「当拍只松键，等这一刀播完再转再按」（详见 §5.3）。
    # tap 那套「当拍转身 + 出刀」已经不存在了。
    ck(i_turn < 0 and i_hit < 0 and ("up", "ctrl") in seq,
       "怪在身后 + 已按住：当拍只松键，转身等这一刀播完", (seq[:4], i_turn, i_hit))

    # 4) 目标消失（2026-12-16 现行语义）：`_t_attack` 的 `t is None` 分支**当拍
    #    松键退态**，不留余帧续出下一刀空挥；「目标还在但出盒」的单帧抖动才由
    #    `hold_miss_frames` 去抖（§5.3 覆盖）。
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0), facing=1,
                           target=_tgt(is_in_attack_range=True), player_found=True)
    fsm.attack_cd_until = 0.0
    fsm._swing_busy_until = 0.0        # 模拟上一刀已播完（换向留下的后摇门清掉）
    d.clear()
    fsm.tick()
    ck(fsm._atk_down is True, "目标消失前：盒里起手确实按住攻击键", fsm._atk_down)
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                           target=None, player_found=True)
    d.clear()
    fsm.tick()
    ck(fsm.state is BotState.PATROLLING,
       "目标消失当拍 → 立即回 PATROLLING（不留余帧空挥）", fsm.state)
    ck(fsm._atk_down is False and ("up", "ctrl") in d.seq(),
       "退态时已放掉攻击键（发 KU）", d.seq()[:4])

    # 5) 同层远处怪 → APPROACHING
    d.clear()
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0), facing=1,
                           target=_tgt(is_in_attack_range=False, distance=260,
                                       center=(320, 400)), player_found=True,
                           world_pos=(100.0, 400.0))
    fsm.state = BotState.PATROLLING
    fsm.tick()
    ck(fsm.state in (BotState.APPROACHING, BotState.ATTACKING),
       "同层远处怪 → 进入逼近（或已在盒内直接打）", fsm.state)

    # 6) 跨层怪不追
    fsm2, box2, _d, _p = _mk_fsm()
    fsm2.state = BotState.PATROLLING
    box2["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                            target=_tgt(is_in_attack_range=False, distance=200,
                                        center=(300, 250)), player_found=True,
                            world_pos=(100.0, 400.0))
    fsm2.tick()
    ck(fsm2.state is BotState.PATROLLING, "跨层怪（Y 差 150）不逼近", fsm2.state)

    # 6b) 世界坐标缺失 → 不进 APPROACHING。原来会进，然后 _t_approach 立刻
    # 「缺世界坐标，先不走」退回，下一拍又进 —— 实机每秒互切 92~97 次，
    # patrol.tick 一次都跑不到，人钉在原地不动。
    fsm4, box4, _d4, _p4 = _mk_fsm()
    fsm4.state = BotState.PATROLLING
    box4["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                            target=_tgt(is_in_attack_range=False, distance=260,
                                        center=(320, 400)), player_found=True,
                            world_pos=None)
    fsm4.tick()
    ck(fsm4.state is BotState.PATROLLING,
       "世界坐标缺失 → 不进退近（否则每秒互切上百次饿死巡逻）", fsm4.state)

    # 7) 仅攻击待命模式不巡逻
    fsm3, box3, _d3, _p3 = _mk_fsm()
    fsm3.start()
    ck(fsm3.state is BotState.ATTACK_ONLY_WAIT, "没有拓扑图时 start() 进 ATTACK_ONLY_WAIT")
    box3["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                            target=_tgt(), player_found=True)
    fsm3.tick()
    ck(fsm3.state is BotState.ATTACKING, "待命模式下贴脸怪照样打", fsm3.state)


    # 8) pos_getter 优先于 tick 快照（走位闭环全靠它拿到新鲜 X）
    fsm4, box4, _d4, _p4 = _mk_fsm()
    live_x = {"v": 111.0}
    fsm4.pos_getter = lambda: (live_x["v"], 400.0)
    box4["ws"] = WorldState(player_xy=(999.0, 400.0), player_found=True)
    fsm4.state = BotState.PATROLLING
    fsm4.tick()
    ck(fsm4.get_player_x() == 111.0, "pos_getter 实时坐标优先于 tick 快照",
       fsm4.get_player_x())
    live_x["v"] = 222.0
    ck(fsm4.get_player_x() == 222.0, "pos_getter 变了立刻能读到（不停在快照上）",
       fsm4.get_player_x())
    # 世界坐标解不出来时必须返回 None，**不许回落快照**（快照是画面坐标）。
    # 回落不报错，只会让 walk_to_x 拿 712 去追世界坐标 -135，一路走到墙边。
    fsm4.pos_getter = lambda: None
    ck(fsm4.get_player_x() is None, "实时坐标缺失时不回落画面坐标（防坐标系混用）",
       fsm4.get_player_x())
    fsm4.pos_getter = None
    ck(fsm4.get_player_x() == 999.0, "没注入读取器时才用 tick 快照",
       fsm4.get_player_x())

    # 9) 逼近方向（2026-12-03）：画面差 → 世界 x。修之前把 center[0] 直接当世界 x，
    #    相机偏移一大方向就反。FakePlayer 的 x 就是「世界 x」，pos_getter 指过去。
    fsmA, boxA, _dA, plA = _mk_fsm()
    fsmA.pos_getter = lambda: (plA.x_now(), plA.y_now())
    fsmA.state = BotState.PATROLLING
    boxA["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(100.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=False, distance=300,
                                        center=(1000, 400)), player_found=True)
    fsmA.tick()
    ck(fsmA.state is BotState.APPROACHING,
       "同层框外怪 → APPROACHING（修之前这条分支永远进不来）", fsmA.state)
    fsmA.tick()
    expA = 100.0 + 300.0 - fsmA.approach_stop       # 世界x + 画面差 − 停在怪前方
    ck(abs(plA.x_now() - expA) < 40,
       "怪在画面右侧 → 往右走到「怪前方 approach_stop」(实到%.0f 期望%.0f)"
       % (plA.x_now(), expA))

    fsmB, boxB, _dB, plB = _mk_fsm()
    fsmB.pos_getter = lambda: (plB.x_now(), plB.y_now())
    fsmB.state = BotState.PATROLLING
    boxB["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(100.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=False, distance=300,
                                        center=(400, 400), relative_direction="left"),
                            player_found=True)
    fsmB.tick()
    fsmB.tick()
    expB = 100.0 - 300.0 + fsmB.approach_stop
    ck(abs(plB.x_now() - expB) < 40,
       "怪在画面左侧 → 往左走到「怪前方 approach_stop」(实到%.0f 期望%.0f)"
       % (plB.x_now(), expB))

    # 9c) 远处同平台的怪要主动过去打（2026-12-03 删掉 `distance > 420` 画面距离上限）。
    #     旧口径：`t.distance` 是画面像素距离，1366 宽的屏幕里同平台另一头（500~1000px）
    #     的怪被判「太远」→ 只追身边 420px 内的 → 远处有怪站着不动（用户实测）。
    #     新口径：同层（脚底差 ≤40）且怪的世界 x 落在当前平台 [x_min,x_max] ±60 内就追。
    fsmD, boxD, _dD, plD = _mk_fsm()
    fsmD.pos_getter = lambda: (plD.x_now(), plD.y_now())
    fsmD.platform_of = lambda _ws: 1
    fsmD.platform_bounds = lambda _pid: (-500.0, 500.0)
    fsmD.state = BotState.PATROLLING
    # 玩家世界 x=0、画面 x=700 → 怪画面 center=1100 就是世界 x=400（同平台另一头，画面差 760）
    boxD["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(0.0, 400.0), platform_id=1, facing=1,
                            target=_tgt(is_in_attack_range=False, distance=760,
                                        center=(1100, 400)), player_found=True)
    fsmD.tick()
    ck(fsmD.state is BotState.APPROACHING,
       "同平台 760px 外的怪也过去打（旧 420px 上限下这里会站着不动）", fsmD.state)

    # 走位超时按距离推：写死 3.0s 时走 900px（实测走速 60~92px/s）会在半路超时退回巡逻。
    seen: Dict[str, float] = {}

    def _rec_walk(tx, getter=None, **kw):
        seen["to"] = float(kw.get("timeout_sec") or 0.0)
        return True

    fsmD.motion.walk_to_x = _rec_walk
    fsmD.state = BotState.APPROACHING
    fsmD.tick()
    ck(seen.get("to", 0.0) > 3.0,
       "逼近走位超时按剩余距离推（不是写死 3.0s）", seen)

    # 同层但另一块平台（世界 x 越界）→ 不追，交给巡逻换台
    fsmD.state = BotState.PATROLLING
    boxD["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(0.0, 400.0), platform_id=1, facing=1,
                            target=_tgt(is_in_attack_range=False, distance=750,
                                        center=(1450, 400)), player_found=True)
    fsmD.tick()
    ck(fsmD.state is BotState.PATROLLING,
       "同层但世界 x 超出本平台 ±60 → 不追（跨断层的怪交给巡逻）", fsmD.state)

    # 10) 怪走出攻击框要立刻退出，不许对着空气连挥
    fsmC, boxC, dC, _pC = _mk_fsm()
    fsmC.state = BotState.ATTACKING
    boxC["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(100.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=False, distance=300,
                                        center=(1000, 400)), player_found=True)
    fsmC._atk_miss = 0
    dC.clear()
    fsmC.tick()                         # 第 1 拍：抖出框，不退
    ck(fsmC.state is BotState.ATTACKING and ("tap", "ctrl") not in dC.seq(),
       "出框第 1 拍：抗抖不退出、也不发攻击键", (fsmC.state, dC.seq()[:3]))
    fsmC.tick()                         # 第 2 拍：仍出框 → 转逼近
    ck(fsmC.state is BotState.APPROACHING, "连续 2 拍出框 → 转逼近（不再空挥）", fsmC.state)
    ck(("tap", "ctrl") not in dC.seq(), "出框那两拍都不许发攻击键", dC.seq()[:3])

    fsmC.state = BotState.ATTACKING
    fsmC._atk_miss = 0
    boxC["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(100.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=False, distance=300,
                                        center=(1000, 200)), player_found=True)
    fsmC.tick()
    fsmC.tick()                         # hold_miss_frames=2：连续 2 拍
    ck(fsmC.state is BotState.PATROLLING,
       "出框且跨层（脚底差 200）→ 回巡逻，不追头顶怪", fsmC.state)

    # 老用例的通用快照：前盒 BOX、不带 rear_rect → `in_box_now` 退回
    # `is_in_attack_range / needs_turn` 两个 bool（离线用例的老语义，语义不变）。
    BOX = (300.0, 366.0, 560.0, 466.0)      # 前盒，宽 260 高 100

    def _ws(tgt, facing=1):
        return WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                          world_pos=(100.0, 400.0), facing=facing,
                          attack_rect=BOX, target=tgt, player_found=True)

    # 11) 当拍盒判定 / 后摇冻结 / 转身失败（2026-12-11 用户拍板 2·3·6）
    #     补刀驻留（attack_hold_sec + 贴边容差）已随 3Hz 慢批一起删除：
    #     882 刀里只命中 27 刀，却是「怪已死、锚点外推贴边」时的空挥入口。
    print("\n§2.3 当拍盒判定（in_box_now）+ 后摇冻结 + 转身失败放弃")
    FRONT = (700.0, 356.0, 960.0, 456.0)      # 朝右前盒：reach_x=260
    REAR = (440.0, 356.0, 700.0, 456.0)       # 回身盒 = 转身之后的前盒

    def _ws_h(tgt, facing=1, vis=0):
        return WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                          world_pos=(100.0, 400.0), facing=facing, facing_vis=vis,
                          attack_rect=FRONT, rear_rect=REAR,
                          target=tgt, player_found=True)

    logs_h: List[str] = []
    fsmH, boxH, dH, _pH = _mk_fsm()
    fsmH.log = logs_h.append
    fsmH.state = BotState.ATTACKING

    # ① 锚点落在前盒里 → 正常出手
    boxH["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120))
    dH.clear()
    fsmH.tick()
    ck(fsmH.state is BotState.ATTACKING, "前盒内 → 保持 ATTACKING", fsmH.state)
    ck(("down", "ctrl") in dH.seq(), "前盒内那一拍按住攻击键", dH.seq()[:3])
    # 2026-12-11 起正常刀不逐刀写日志（60s 汇总一条），本刀几何记在 `_hit_last`。
    ck(" 前 " in getattr(fsmH, "_hit_last", ""),
       "出手要记录本刀几何（_hit_last，供 60s 汇总/排查）",
       [getattr(fsmH, "_hit_last", "")])

    # ② 前盒外、回身盒里 → 也认出「转身就能打到」，方向按目标侧
    fsmH.attack_cd_until = 0.0
    boxH["ws"] = _ws_h(_tgt(anchor=(650, 440), distance=50, relative_direction="left"))
    dH.clear()
    fsmH.tick()
    ck(fsmH.state is BotState.ATTACKING, "回身盒内 → 也认「能打」（不算出框）", fsmH.state)
    ck(dH.seq() == [("up", "ctrl")],
       "回身盒 + 已按住：当拍只松键，转身等这一刀播完", dH.seq()[:4])

    # ③ 两盒外 → 立刻退出，且日志与闸门同源（溢出拿两个盒里更近的那个算）
    fsmH.attack_cd_until = 0.0
    fsmH._reach_log_t = 0.0
    logs_h.clear()
    boxH["ws"] = _ws_h(_tgt(is_in_attack_range=True, anchor=(200, 440), distance=520))
    fsmH._atk_miss = 0
    dH.clear()
    fsmH.tick()
    fsmH.tick()                         # hold_miss_frames=2：连续 2 拍
    ck(fsmH.state is not BotState.ATTACKING, "两盒外连续 2 拍 → 退出攻击态", fsmH.state)
    ck(("tap", "ctrl") not in dH.seq(), "出框那一拍不许发攻击键", dH.seq()[:3])
    hit = [s for s in logs_h if "[打击] 出框" in s]
    ck(bool(hit) and "溢出 x240" in hit[0],
       "出框日志的溢出 = 回身盒 440 − 锚 200（与闸门同一个公式）", hit[:1])

    # ④ 已按住时目标跑出两盒 → **连续 2 拍**才松手（`hold_miss_frames=2`，
    #    2026-12-14 用户拍板：单帧抖动不许断按）。tap 那套「后摇冻结」在 hold 下不存在。
    fsmH.state = BotState.ATTACKING      # ③ 退到了 APPROACHING，先拉回来
    fsmH.attack_cd_until = 0.0
    fsmH._swing_busy_until = 0.0         # 模拟上一刀已播完（③ 出框松键记的后摇门）
    boxH["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120))
    fsmH.tick()
    ck(fsmH._atk_down is True, "前置：起手后确实按着", fsmH._atk_down)
    boxH["ws"] = _ws_h(_tgt(anchor=(200, 440), distance=520))
    dH.clear()
    logs_h.clear()
    fsmH.tick()                          # 第 1 拍：抖出去，仍按着
    ck(fsmH._atk_down is True, "出盒第 1 拍：抗抖不松手", dH.seq()[:4])
    fsmH.tick()                          # 第 2 拍：仍出盒 → 松手
    ck(fsmH._atk_down is False, "连续 2 拍出盒 → 松手（不残留按住）", dH.seq()[:4])
    ck(("up", "ctrl") in dH.seq(), "松手发的是攻击键 KU", dH.seq()[:4])

    # ⑤ 转身键发不出去 → 放弃这一刀（第 6 条），不许背身空挥
    fsmF, boxF, dF, _pF = _mk_fsm()
    fsmF.state = BotState.ATTACKING
    fsmF.motion.face = lambda *a, **kw: False
    boxF["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120))
    dF.clear()
    fsmF.tick()
    ck(("tap", "ctrl") not in dF.seq(), "face() 失败 → 不发攻击键（不背身空挥）", dF.seq()[:3])
    ck(fsmF.attack_cd_until - time.perf_counter() < 0.1,
       "face() 失败 → 只压 0.05s 冷却，下一拍立刻重试")

    # 12) 出手日志当拍几何 + 换目标标记（2026-12-11 用户拍板）
    #     实跑两局都踩到：`[打击] 出框` 是**退出那一拍**写的，用的是当前锁定目标，
    #     出现「刚打完 8px 的怪，立刻打出距 591 溢出 331」这种假出框。所以
    #     ① 出手日志当场写 侧/锚/溢出（按攻击键之前那一瞬，不是 70ms 前）；
    #     ② 退出时目标已换人 → 只写「换目标」，不产出「出框」。
    print("\n§2.4 出手日志当拍几何 + _last_hit_track 换目标标记")
    fsmG, boxG, dG, _pG = _mk_fsm()
    logs_g: List[str] = []
    fsmG.log = logs_g.append
    fsmG.state = BotState.ATTACKING
    fsmG._reach_log_t = 0.0

    # ① 前盒出手：记录带「前」+ 锚 + 溢出 0（2026-12-11 起存字段，不逐刀写日志）
    boxG["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120, track_id=7))
    fsmG.attack_cd_until = 0.0
    dG.clear()
    logs_g.clear()
    fsmG.tick()
    line = [fsmG._hit_last] if fsmG._hit_last else []
    ck(bool(line) and " 前 " in line[0] and "锚(820,440)" in line[0]
       and "溢出x0 y0" in line[0],
       "前盒出手记录带 侧/锚/溢出（当拍几何）", line[:1])
    ck(fsmG._last_hit_track == 7, "打中后记下这一刀的 track_id", fsmG._last_hit_track)

    # ② 回身盒 + 已按住 → hold 走「换向重按」分支，当拍不会重新起手
    #    （`_hit_last` 只在起手时写）。所以这里验「断按重来」，出刀几何在 ① 已验。
    fsmG.attack_cd_until = 0.0
    logs_g.clear()
    boxG["ws"] = _ws_h(_tgt(anchor=(600, 440), distance=100, track_id=8,
                            relative_direction="left", needs_turn=True))
    dG.clear()
    _brk0 = fsmG._atk_breaks
    fsmG.tick()
    ck(fsmG._atk_breaks == _brk0 + 1,
       "回身盒目标：按住期间换向 → 断按重来一次", (fsmG._atk_breaks, dG.seq()[:4]))

    # ③ 退出时锁的已是别的目标 → 只写「换目标」，不产出「出框」
    fsmG.attack_cd_until = 0.0
    fsmG._reach_log_t = 0.0
    logs_g.clear()
    boxG["ws"] = _ws_h(_tgt(anchor=(200, 440), distance=520, track_id=99))
    fsmG._atk_miss = 0
    fsmG.tick()
    fsmG.tick()                         # hold_miss_frames=2：连续 2 拍
    ck(fsmG.state is not BotState.ATTACKING, "两盒外连续 2 拍 → 退出攻击态", fsmG.state)
    ck(any("换目标" in s for s in logs_g), "换目标要单独标出来", logs_g[:2])
    ck(not any("[打击] 出框" in s for s in logs_g),
       "换目标不许再产出「出框」（假出框的根源）")

    # ④ 退出时还是同一目标真出盒 → 照常写「出框」
    fsmG2, boxG2, dG2, _pG2 = _mk_fsm()
    logs_g2: List[str] = []
    fsmG2.log = logs_g2.append
    fsmG2.state = BotState.ATTACKING
    fsmG2._reach_log_t = 0.0
    boxG2["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120, track_id=31))
    fsmG2.attack_cd_until = 0.0
    fsmG2.tick()
    fsmG2.attack_cd_until = 0.0
    fsmG2._reach_log_t = 0.0
    logs_g2.clear()
    boxG2["ws"] = _ws_h(_tgt(anchor=(200, 440), distance=520, track_id=31))
    fsmG2.tick()
    fsmG2.tick()                        # hold_miss_frames=2：连续 2 拍才退
    ck(any("[打击] 出框" in s for s in logs_g2),
       "同一目标真出盒 → 仍写「出框」（这条才是真空挥证据）", logs_g2[:1])

    # ⑤ 进/出 ATTACKING 清空；同一状态重复 enter 不许清（否则换目标检测失效）
    fsmG2.state = BotState.ATTACKING     # ④ 已经退到 APPROACHING，先拉回攻击态
    fsmG2._last_hit_track = 5
    fsmG2.enter(BotState.ATTACKING)
    ck(fsmG2._last_hit_track == 5, "同一状态重复 enter(ATTACKING) 不许清空")
    fsmG2.enter(BotState.PATROLLING)
    ck(fsmG2._last_hit_track is None, "切出攻击态 → 清空 _last_hit_track")
    fsmG2.enter(BotState.ATTACKING)
    ck(fsmG2._last_hit_track is None, "切进攻击态、还没出手 → 仍是 None（不背旧账）")

    # 14) 玩家未定位 = 没有真盒子 = 不许出手（2026-12-11 实机挖出来的）
    #     链路：人物识别丢一帧 → `res.player_pos=None`、`attack_box=None`
    #       → `attack_rect/rear_rect` 双双为空 → `in_box_now` 退回**冻结 bool**
    #       （`snapshot()` 里 `in_range=True` 是初值，无盒时不覆盖 → 恒 True）
    #       → 照样出手；同时快照把玩家坐标取成怪自己的中心 → `距0`、朝向恒 `right`。
    #     实机一局 377 刀里 40 刀（10.6%）全是这形态：`距0 无盒 溢出x-1 y-1 朝右`。
    print("\n§2.5 玩家未定位（无攻击盒）")
    FRONT2 = (700.0, 356.0, 960.0, 456.0)      # 前盒，宽 260（抽回身后的那只在 820）
    _f, _b, _d, _p = _mk_fsm()
    # ① 两个盒都没有 + 玩家未定位：老的「永动机」路径，必须 False
    ws_np = WorldState(now=time.perf_counter(), player_xy=None, player_found=False,
                       target=_tgt(is_in_attack_range=True, needs_turn=False,
                                   distance=0, anchor=(600, 440)))
    ck(ws_np.in_box_now() is False,
       "玩家未定位 + 两盒皆空 → 打不了（不再退回冻结 bool）")
    ck(ws_np.can_reach() is False, "玩家未定位 → can_reach() 也是 False")
    # ② 有盒但玩家未定位：同样 False（盒子依赖玩家坐标，是假的）
    ws_np2 = WorldState(now=time.perf_counter(), player_xy=None, player_found=False,
                        attack_rect=FRONT2, rear_rect=None,
                        target=_tgt(is_in_attack_range=True, distance=0,
                                    anchor=(820, 440)))
    ck(ws_np2.in_box_now() is False, "玩家未定位 + 有盒 → 仍然打不了")
    # ③ tick 不出手、状态不退、日志要说人话
    _logs_np: List[str] = []
    _f.log = _logs_np.append
    _f.state = BotState.ATTACKING
    _f.attack_cd_until = 0.0
    _b["ws"] = ws_np2
    _d.clear()
    _f.tick()
    ck(("tap", "ctrl") not in _d.seq(), "玩家未定位那一拍不许按攻击键")
    ck(_f.state is BotState.ATTACKING,
       "玩家未定位 → 保持攻击态等定位回来（不许退巡逻乱走）", _f.state)
    ck(any("玩家未定位" in s for s in _logs_np),
       "玩家未定位要打日志（否则看着只是「站着不动」）", _logs_np[:1])
    # ④ 定位回来后立刻恢复出手（不是永久卡死）
    _f.attack_cd_until = 0.0
    _b["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                          attack_rect=FRONT2, player_found=True,
                          target=_tgt(is_in_attack_range=True, distance=120,
                                      anchor=(820, 440)))
    _d.clear()
    _f.tick()
    ck(("down", "ctrl") in _d.seq(), "定位回来 → 同一拍就能恢复出手", _d.seq()[:3])
    # ⑤ tracker：玩家没定位时 distance 给 inf，别再伪造「怪踩在脚下」
    try:
        from core.matcher import Detection
        from core.tracker import MobTracker
        tk = MobTracker({})
        tk.step([Detection(mob_id=100101, name="蓝蜗牛", box=(780, 420, 34, 34),
                           score=0.9, corr=0.99, block="")],
                ts=time.perf_counter(), full_scan=True)
        tr0 = tk.tracks[0]
        s_np = tk.snapshot(tr0, player_pos=None)
        ck(s_np.distance == float("inf"),
           "snapshot：玩家未定位 → distance=inf（旧实现恒 0）", s_np.distance)
        s_ok = tk.snapshot(tr0, player_pos=(700.0, 400.0))
        ck(s_ok.distance < 400.0, "snapshot：玩家有坐标 → 距离正常算", s_ok.distance)
        pick = tk.pick_target(player_pos=None, attack_rect=None,
                              include_out_of_range=True)
        ck(pick is not None, "pick_target：玩家未定位也不许抛异常（inf 参与排序）")
    except Exception as e:                                  # noqa: BLE001
        ck(False, "tracker inf 距离用例没跑起来: %s" % e)

    # ⑥ 朝向：身后怪多 2 只才转身（2026-12-14 用户要求）
    #    原来 `reach` 档位是硬的：前盒只要有 1 只，身后回身盒里扎堆的怪永远轮不到，
    #    人只会朝怪少的那边砍。现在 `n_rear >= n_front + 2` 才把两档对调 ——
    #    差 1 只就翻脸的话，怪一走位（1:2 → 2:1）就来回转身，每次转身都断一套连招。
    #    前盒一只都没有时不动档位，原排序自然选回身盒，不需要额外分支。
    try:
        from core.matcher import Detection
        from core.tracker import MobTracker
        FR = (740.0, 360.0, 1000.0, 520.0)      # 前盒（人朝右）
        RR = (300.0, 360.0, 640.0, 520.0)       # 回身盒
        F1 = (800, 380, 34, 34)                 # 前盒里那只的框
        R1 = (500, 380, 34, 34)                 # 回身盒里那只的框

        def _pick(n_front, n_rear, tk=None):
            tk = tk if tk is not None else MobTracker({})
            boxes = [F1] * n_front + [R1] * n_rear
            dets = [Detection(mob_id=100101, name="m%d" % i, box=b,
                              score=0.9, corr=0.99, block="")
                    for i, b in enumerate(boxes)]
            tk.step(dets, ts=time.perf_counter(), full_scan=True)
            return tk, tk.pick_target(player_pos=(700.0, 400.0), facing=1,
                                      attack_rect=FR, rear_rect=RR,
                                      include_out_of_range=True)

        _tk, _p = _pick(1, 2)
        ck(_p is not None and not _p.needs_turn,
           "1 前 2 后 → 差 1 只不转身，继续打前盒", _p and (_p.needs_turn, _p.distance))
        _tk, _p = _pick(1, 3)
        ck(_p is not None and _p.needs_turn,
           "1 前 3 后 → 差 2 只，切回身盒优先", _p and (_p.needs_turn, _p.distance))
        _tk, _p = _pick(0, 1)
        ck(_p is not None and _p.needs_turn,
           "前面一只都没有、身后 1 只 → 兜底仍会转身", _p and (_p.needs_turn, _p.distance))
        # Hold 锁的档位逆转让位：不加这条，转身要等 `hold_sec` 过期才发生，
        # 而 `_score()` 里身后目标恒吃 side_pen +150，走「分数让位」永远轮不到。
        _tk, _p1 = _pick(1, 2)
        _tk2, _p2 = _pick(1, 3, tk=_tk)
        ck(_p1 is not None and not _p1.needs_turn and _p2 is not None and _p2.needs_turn,
           "锁着前盒时身后涨到 3 只 → 让位转身（不吃 hold 锁）",
           (_p1 and _p1.needs_turn, _p2 and _p2.needs_turn))
    except Exception as e:                                  # noqa: BLE001
        ck(False, "朝向用例没跑起来: %s" % e)

    # 15) 自身误检过滤（2026-12-11 下午，用户穿白装的实机录像）
    #     连续录 100s / 500 帧：与玩家框 IoU≥0.35 的检测 68 次，最高分 0.939，
    #     看图确认框住的正是用户自己的白衣服身体（蓝蜗牛42/花蘑菇14/木妖4…）。
    #     过滤判据是**双条件**：中心在玩家框（外扩 8px）内 **且** IoU≥0.35。
    print("\n§2.6 自身误检过滤（strip_self_dets）")

    from core.engine import strip_self_dets
    PB = (775.0, 410.0, 38.0, 55.0)          # 实测玩家框 38x55（名字牌定脚底）

    def _det(box, score=0.9):
        return SimpleNamespace(box=box, score=score, mob_id=100101, name="木妖")

    # ① 35x35 正好落在玩家框内（实测 IoU 0.59 那种）→ 必须丢
    keep, drop = strip_self_dets([_det((778, 418, 35, 35), 0.86)], PB)
    ck(not keep and len(drop) == 1,
       "自身误检：框落在玩家身体里（IoU0.59）→ 丢掉", (len(keep), len(drop)))

    # ② 贴脸真怪：只擦到一点（IoU 0.16）、中心虽在 pad 内但 IoU 不够 → 保留
    keep, drop = strip_self_dets([_det((800, 430, 34, 34), 0.65)], PB)
    ck(len(keep) == 1 and not drop, "贴脸真怪（IoU0.16）→ 保留",
       [(k.box, len(drop)) for k in keep])

    # ③ 大框横扫过去（只擦玩家一角、中心在 pad 外）→ 保留，不许误杀
    keep, drop = strip_self_dets([_det((700, 400, 110, 70), 0.55)], PB)
    ck(len(keep) == 1 and not drop, "大框只擦过玩家（中心在框外）→ 保留",
       [(k.box, len(drop)) for k in keep])

    # ④ 同一批混着假框和真怪 → 只丢假的，真怪一只不少
    batch = [_det((778, 418, 35, 35), 0.86), _det((900, 440, 35, 35), 0.92)]
    keep, drop = strip_self_dets(batch, PB)
    ck(len(keep) == 1 and keep[0].box == (900, 440, 35, 35) and len(drop) == 1,
       "混批：丢自身、留真怪", [(k.box) for k in keep])

    # ⑤ 人物没定位（玩家框 None）→ 一只都不许丢（宁可不滤，也不能凭空丢怪）
    keep, drop = strip_self_dets([_det((778, 418, 35, 35), 0.86)], None)
    ck(len(keep) == 1 and not drop, "玩家框缺失 → 不过滤", (len(keep), len(drop)))

    # ⑥ 空检测 / 畸形框不许抛异常
    ck(strip_self_dets([], PB) == ([], []), "空批量 → 返回空")
    keep, drop = strip_self_dets([SimpleNamespace(box=None, score=0.5)], PB)
    ck(len(keep) == 1, "畸形框（box=None）→ 保留不炸")

    # ⑦ 实战线程的包装与模块函数同口径
    _eng = VisionEngine.__new__(VisionEngine)
    keep_m, drop_m = _eng._strip_self_dets([_det((778, 418, 35, 35), 0.86)], PB)
    ck(not keep_m and len(drop_m) == 1, "VisionEngine._strip_self_dets 与模块口径一致")


    #     `interrupt_check` 用视觉帧 A 返回 True 打断走位，下一拍 `_read()` 拿到
    #     帧 B（目标换成 600px 外那只）→ 原来无条件进 ATTACKING，于是空转到
    #     「[打击] 出框 溢出 x639 → 退出」。现在要拿当拍 ws 再确认一次。
    print("\n§3.2 逼近打断的跨帧竞态")

    def _mk_approach(name):
        f, b, d, p = _mk_fsm()
        f.state = BotState.APPROACHING
        b["ws"] = _ws(_tgt(is_in_attack_range=False, distance=400,
                           center=(900, 440), anchor=(900, 440)))

        def _walk(*a, **kw):
            f.motion.last_walk_priority_interrupted = True
            return False
        f.motion.walk_to_x = _walk
        return f, b, d

    fA, bA, dA = _mk_approach("race-far")
    fA.tick()
    ck(fA.state is BotState.APPROACHING,
       "打断但当拍目标已换远 → 不进攻击态（不空出框）", fA.state)
    ck(("tap", "ctrl") not in dA.seq(), "空进攻击态的那一拍不该有攻击键")

    fB, bB, dB = _mk_approach("race-hit")
    bB["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120))
    fB.tick()
    ck(fB.state is BotState.ATTACKING, "打断且当拍真能打 → 照常进攻击态", fB.state)

    # 13) 出手顺序（2026-12-10 第二轮，用户实测「怪在背面也打」）
    #     根因：`face()` / `lock_facing()` 写在冷却判断前面 →
    #       ① 僵直期发 face，转身键被游戏吞掉；
    #       ② 紧跟着 lock_facing 把视觉 current_facing **直接写**成 want
    #          （FacingEngine.lock：锁定期 arbitrate 一律返回它、不读视觉）；
    #       ③ 下一拍 ws.facing 报 want → want == have → 跳过 face 直接 attack，
    #          人其实还朝旧方向 → 背对怪挥空气。
    print("\n§5.2 出手顺序（冷却 / 转身 / 锁朝向）")

    # 2026-12-14 删掉 tap 之后，这一节只留**与出手方式无关**的不变量。
    # 原来还有一批「同向连击省掉转身 / 朝向事实超过 TTL 强制转身」的用例，
    # 测的是已删除的 `_strike`（每刀一个原子 PRESS + 因果链省转身）。hold 是
    # 按住不放、客户端自己连砍，脚本侧根本没有「下一刀要不要转身」这件事，
    # 那批断言连同机制一起删了。换向那一整套（松键 → 等这一刀播完 → 再转 →
    # 再按住）在 §5.3 里验。

    locks: List[str] = []
    fsmS, boxS, dS, _pS = _mk_fsm()
    fsmS.log = lambda s: None
    fsmS.lock_facing = lambda want, sec: locks.append(want)
    fsmS.state = BotState.ATTACKING
    fsmS.attack_cd_until = time.perf_counter() + 30.0        # 一直在冷却
    boxS["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120,
                          relative_direction="left"), facing=1)   # 人朝右、怪在左
    dS.clear()
    fsmS.tick()
    ck(locks == [], "冷却期内不调 lock_facing（假朝向就是把这里锁出来的）", locks)
    ck(("tap", "left") not in dS.seq(),
       "冷却期内不发转身键（僵直期这次转身必被吞）", dS.seq()[:4])
    ck(("down", "ctrl") not in dS.seq(), "冷却期内不按攻击键", dS.seq()[:4])

    logsU: List[str] = []
    locks2: List[str] = []
    fsmU, boxU, dU, _pU = _mk_fsm()
    fsmU.log = logsU.append
    fsmU.lock_facing = lambda want, sec: locks2.append(want)
    fsmU.state = BotState.ATTACKING
    fsmU.attack_cd_until = 0.0
    boxU["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120,
                          relative_direction="left"), facing=1)
    dU.clear()
    fsmU.tick()
    seqU = dU.seq()
    i_face = next((k for k, e in enumerate(seqU) if e == ("tap", "left")), -1)
    i_down = next((k for k, e in enumerate(seqU) if e == ("down", "ctrl")), -1)
    ck(i_face >= 0 and i_down > i_face,
       "起手顺序：先转身、再按住攻击键（顺序不能反）", seqU[:4])
    ck(locks2 == ["left"], "锁朝向在起手之后调（不预告下一次转身）", locks2)
    ck("观测" in getattr(fsmU, "_hit_last", ""),
       "出手记录带观测年龄（分辨打的是活怪还是尸体）",
       [getattr(fsmU, "_hit_last", "")])

    # 转身等待真的发生了（不是 0.04s 那种「发出去了但没翻完」）
    ck(fsmU.turn_wait >= 0.06, "turn_wait 至少 60ms（0.04 不够客户端翻完身）",
       fsmU.turn_wait)

    # 首刀不能拿 `ws.facing` 判「已经朝对」（2026-12-11 用户拍板 1）：那只是**我们
    # 刚发的键的回显**，判反了就一个键不发 → 背身挥空。这里让「人已经朝左、怪也在左」
    # （want == `facing`）仍然必须发 face —— `facing_vis == 0`（视觉没确认过）时同理。
    fsmX, boxX, dX, _pX = _mk_fsm()
    fsmX.log = lambda s: None
    fsmX.lock_facing = lambda want, sec: None
    fsmX.state = BotState.ATTACKING
    fsmX.attack_cd_until = 0.0
    boxX["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120,
                          relative_direction="left"), facing=-1)   # 本来就朝左
    dX.clear()
    fsmX.tick()
    ck(("tap", "left") in dX.seq(),
       "want == `facing` 回显时照样发转身键（回显不作判据）", dX.seq()[:4])
    ck(getattr(fsmX, "_faced", None) is not None and fsmX._faced[0] == "left",
       "起手后记下朝向事实", getattr(fsmX, "_faced", None))

    # 视觉**已确认**同向时不再空按方向键（2026-12-14 用户实测「起手往前微幅移动」）：
    # `face()` 点一下方向键，客户端收到必然往那边走 1~3px —— 已经朝对还要为这记
    # 转身挪一下，外加白等 70ms。判据只认 `facing_vis`（视觉连续确认才写），
    # 不认 `facing`（回显）。
    fsmV, boxV, dV, _pV = _mk_fsm()
    fsmV.log = lambda s: None
    fsmV.lock_facing = lambda want, sec: None
    fsmV.state = BotState.ATTACKING
    fsmV.attack_cd_until = 0.0
    # 2026-12-16：`already_faced` 还要求本轮起手已发过 face(want)（`_faced` 非空）；
    # 刚进 ATTACKING 时 `_faced is None`，即使视觉同向也必须发一次（防冻结/背面帧
    # 导致背身空挥）。这里预置 `_faced` 验「已 facing 后」才跳过转身。
    fsmV._faced = ("right", time.perf_counter())
    boxV["ws"] = _ws_h(_tgt(is_in_attack_range=True, anchor=(820, 440), distance=120,
                            relative_direction="right"), facing=1, vis=1)
    dV.clear()
    _t0 = time.perf_counter()
    fsmV.tick()
    _dtV = time.perf_counter() - _t0
    ck(("tap", "right") not in dV.seq(),
       "视觉已确认同向（facing_vis=1）→ 起手不发转身键（不再往前蹭 1~3px）",
       dV.seq()[:4])
    ck(("down", "ctrl") in dV.seq() and fsmV._atk_down is True,
       "同向起手照样按住攻击键（省掉的是转身，不是这一刀）", dV.seq()[:4])
    ck(fsmV._faced is not None and fsmV._faced[0] == "right",
       "跳过转身也要记朝向事实（`_turn_wrong` 拿它计时判「转身被吞」）",
       fsmV._faced)
    ck(_dtV < fsmV.turn_wait * 0.9,
       "同向起手不等 turn_wait（省 70ms）", "%.1fms" % (_dtV * 1000))

    # 刚进 ATTACKING（`_faced is None`）：哪怕视觉说同向也必须先发一次 face，
    # 否则冻结/背面「中」帧会把旧 `facing_vis` 当真、跳过转身 → 背身空挥。
    fsmV2, boxV2, dV2, _pV2 = _mk_fsm()
    fsmV2.log = lambda s: None
    fsmV2.lock_facing = lambda want, sec: None
    fsmV2.state = BotState.ATTACKING
    fsmV2.attack_cd_until = 0.0
    boxV2["ws"] = _ws_h(_tgt(is_in_attack_range=True, anchor=(820, 440), distance=120,
                             relative_direction="right"), facing=1, vis=1)
    dV2.clear()
    fsmV2.tick()
    ck(("tap", "right") in dV2.seq(),
       "刚进 ATTACKING（_faced is None）即使视觉同向也发一次 face", dV2.seq()[:4])
    ck(fsmV2._faced is not None and fsmV2._faced[0] == "right",
       "新起手记下本轮朝向事实", fsmV2._faced)

    # 反方向 / 视觉哑火（facing_vis=0）仍必须发转身键 —— 上面 fsmX 那条已覆盖 0，
    # 这里补「视觉确认在反方向」：want=right 但 vis=-1。
    fsmW, boxW, dW, _pW = _mk_fsm()
    fsmW.log = lambda s: None
    fsmW.lock_facing = lambda want, sec: None
    fsmW.state = BotState.ATTACKING
    fsmW.attack_cd_until = 0.0
    boxW["ws"] = _ws_h(_tgt(is_in_attack_range=True, anchor=(820, 440), distance=120,
                            relative_direction="right"), facing=1, vis=-1)
    dW.clear()
    fsmW.tick()
    ck(("tap", "right") in dW.seq(),
       "视觉确认在反方向（facing_vis=-1）→ 照样发转身键", dW.seq()[:4])

    # 续命那一拍只刷 `KD`，不重发 face：按住期间每拍都 face 会白占固件队列 30ms，
    # 而且方向键在攻击动作里本来就无效（客户端直接吞）。
    dX.clear()
    fsmX.attack_cd_until = 0.0
    _t0 = time.perf_counter()
    fsmX.tick()
    _dt = time.perf_counter() - _t0
    ck([e[2] for e in dX.events if e[1] == "tap"] == [],
       "按住期间续命不重发转身键", dX.seq()[:4])
    ck(_dt < fsmX.turn_wait * 0.9,
       "续命那一拍不等 turn_wait（起手才等）", "%.1fms" % (_dt * 1000))

    # 离开攻击态 → 朝向事实作废（走位 / 跳 / 爬都可能改朝向）
    fsmX.enter(BotState.PATROLLING)
    ck(getattr(fsmX, "_faced", None) is None,
       "离开 ATTACKING 即清朝向事实", getattr(fsmX, "_faced", None))

    # 14) 长按连击（2026-12-12，`attack_mode="hold"`，文档外补丁）
    #     这里只验**按键序列**与状态标记；「客户端按住会不会自己连砍」只能实机
    #     按住 3s 数刀，离线无法断言（用户拍板：先验再切默认值）。
    print("\n§5.3 长按连击（attack_mode=hold）")

    def _mk_hold(protect: float = 0.12, miss: int = 3):
        """hold 用例的公共壳。

        `protect` / `miss` 显式传值（不是实跑默认）：§5.3 后面几条断言要验
        「保护窗挡得住单帧抖动」「连续 3 拍才退」这两个**旧旋钮行为**，
        而实跑默认已改成 `miss=1 / protect=0`（当拍立即松，2026-12-12 用户要求）。
        默认值本身由末尾那组独立断言钉住，不靠这里。
        """
        f, b, d, _p = _mk_fsm(attack_mode="hold",
                              hold_protect_sec=protect, hold_miss_frames=miss)
        f.log = lambda s: None
        f.lock_facing = lambda want, sec: None
        f.state = BotState.ATTACKING
        f.attack_cd_until = 0.0
        return f, b, d

    fsmK, boxK, dK = _mk_hold()
    ck(not hasattr(fsmK, "attack_mode"), "attack_mode 开关已删，只剩 hold")
    ck(fsmK._atk_down is False, "一开始没有按着攻击键", fsmK._atk_down)
    boxK["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120,
                          relative_direction="left"), facing=1)
    dK.clear()
    fsmK.tick()
    ck(dK.seq() == [("tap", "left"), ("down", "ctrl")],
       "起手：先转身 tap 再按住攻击键（不是 tap ctrl）", dK.seq())
    ck(fsmK._atk_down is True and fsmK._atk_dir == "left",
       "起手后标记为「按住 left」", (fsmK._atk_down, fsmK._atk_dir))

    # 已按住且同向 → 一拍什么键都不发（这是长按的全部意义：脚本侧 0ms）
    dK.clear()
    fsmK.tick()
    ck(dK.seq() == [], "已按住且同向：一拍零按键", dK.seq())

    # 续命：距上次 KD ≥0.45s 补一枪（固件 2s 看门狗；KD 幂等）
    fsmK._atk_kd_t = time.perf_counter() - 0.5
    dK.clear()
    fsmK.tick()
    ck(dK.seq() == [("down", "ctrl")], "距上次 KD ≥0.45s → 补一枪续命", dK.seq())

    # 换向：先松 → **等这一刀播完** → 再转 → 再按住（2026-12-12 用户拍板）
    #
    # `KU` 不打断客户端正在播的挥刀（实测 0.63~0.75s），同拍发出去的方向键必被吞
    # → 原来每次换向都白吃一次「转身被吞」。现在松键后把 `attack_cd_until` 压到
    # 「这一刀播完 + turn_wait」，下一拍由 `_t_attack` 开头的冷却门挡住，到期才从
    # 起手分支发 face。所以这里断言的是「当拍只有 KU」，不是「KU+tap+KD」。
    boxK["ws"] = _ws_h(_tgt(anchor=(820, 440), distance=120,
                            relative_direction="right"), facing=1)
    dK.clear()
    _t_before = time.perf_counter()
    fsmK.tick()
    ck(dK.seq() == [("up", "ctrl")],
       "换向：只松攻击键、当拍不发方向键（等这一刀播完）", dK.seq())
    ck(fsmK._atk_breaks == 1, "换向断按计数 +1", fsmK._atk_breaks)
    ck(fsmK._atk_down is False
       and fsmK.attack_cd_until > _t_before + fsmK.turn_wait,
       "换向：冷却压到「这一刀播完 + turn_wait」",
       round(fsmK.attack_cd_until - _t_before, 3))
    dK.clear()
    fsmK.tick()
    ck(dK.seq() == [], "换向冷却期内零按键（不发方向键去撞硬直）", dK.seq())
    fsmK.attack_cd_until = 0.0          # 模拟「这一刀播完」
    fsmK._swing_busy_until = 0.0        # 完整剩余硬直同样到期（2026-12-16 不再截 0.20s）
    dK.clear()
    fsmK.tick()
    ck(dK.seq() == [("tap", "right"), ("down", "ctrl")],
       "换向冷却到期 → 转身 + 按住（方向键不再撞硬直）", dK.seq())

    # 起手保护窗：刚起手 0.12s 内连续出盒也不退（这一刀还没打完，锚点抖是常态）
    fsmK._atk_t0 = time.perf_counter()
    fsmK._atk_miss = 0
    boxK["ws"] = _ws_h(_tgt(anchor=(2000, 440), distance=120,
                            relative_direction="right"), facing=1)
    for _ in range(4):
        fsmK.tick()
    ck(fsmK.state is BotState.ATTACKING,
       "起手保护窗内连续出盒也不退态", fsmK.state)

    # 保护窗过后：连续 _ATK_MISS_N 拍出盒才退（单拍抖动不许断按）
    fsmK._atk_t0 = time.perf_counter() - 1.0
    fsmK._atk_miss = 0
    dK.clear()
    fsmK.tick()
    ck(fsmK.state is BotState.ATTACKING, "出盒第 1 拍：忍着不退（去抖）", fsmK.state)
    fsmK.tick()
    ck(fsmK.state is BotState.ATTACKING, "出盒第 2 拍：仍不退", fsmK.state)
    fsmK.tick()
    ck(fsmK.state is not BotState.ATTACKING, "连续 3 拍出盒 → 退态", fsmK.state)
    ck(("up", "ctrl") in dK.seq() and fsmK._atk_down is False,
       "退态时已经松开攻击键（防卡键）", dK.seq())
    ck(fsmK._atk_miss_exit >= 1, "缺帧退态计数 +1（判 _ATK_MISS_N 够不够）",
       fsmK._atk_miss_exit)

    # 离开 ATTACKING 立刻放键（怪死 / 改追 / 脱困全走 enter 这一个出口）
    fsmK.state = BotState.ATTACKING
    fsmK.attack_cd_until = 0.0
    fsmK._atk_down = True
    fsmK._atk_dir = "right"
    fsmK._atk_t0 = time.perf_counter()
    dK.clear()
    fsmK.enter(BotState.APPROACHING)
    ck(("up", "ctrl") in dK.seq() and fsmK._atk_down is False,
       "enter() 离开 ATTACKING → 立刻松攻击键", dK.seq())

    # 暂停：driver 的 release_all() 会把键松开，FSM 的标记必须同步清
    #（2026-12-12 抓的静默失效：不清就「软件以为按着」→ 恢复后一条 KD 都不补）
    fsmK._atk_down = True
    fsmK._atk_dir = "right"
    fsmK._atk_t0 = time.perf_counter()
    dK.clear()
    fsmK.on_pause(True)
    ck(("up", "ctrl") in dK.seq() and fsmK._atk_down is False,
       "on_pause(True) → 放键 + 清 _atk_down（否则恢复后哑火）", dK.seq())

    # 12) 转身被吞纠偏（2026-12-12 用户拍板）
    #
    #     病根：换向那记 face() 撞在上一刀收招硬直里被客户端吞掉，而硬件回执
    #     照样成功 → `_atk_dir` 记成新方向 → 之后每拍都认为「已经朝对了」，
    #     一直背身空挥到那只怪出盒。
    #     判据：按住超过 hold_turn_grace 后**视觉确认过**的方向仍与 `_atk_dir`
    #     相反 → 松键（`_release_attack` 清 `_atk_dir`）落回起手分支重转。
    def _ws_tf(tgt, vis: int):
        """facing 钉 1 / 盒用 FRONT：只让 facing_vis 这一个变量变化，别的都别动。"""
        return WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                          world_pos=(100.0, 400.0), facing=1, facing_vis=vis,
                          attack_rect=FRONT, rear_rect=REAR,
                          target=tgt, player_found=True)

    fsmT, boxT, dT, _pT = _mk_fsm(attack_mode="hold",
                                  hold_turn_grace=0.40, hold_turn_retry_max=2)
    _logT: List[str] = []
    fsmT.log = _logT.append
    fsmT.lock_facing = lambda want, sec: None
    fsmT.state = BotState.ATTACKING
    fsmT.attack_cd_until = 0.0
    _tgtT = _tgt(anchor=(820, 440), distance=120, relative_direction="right")
    boxT["ws"] = _ws_tf(_tgtT, 0)
    fsmT.tick()
    ck(fsmT._atk_down is True and fsmT._atk_dir == "right",
       "纠偏前提：按住朝右（视觉未确认时照常起手）", (fsmT._atk_down, fsmT._atk_dir))

    # ① 视觉确认反方向 + 已过 grace → 主动松键重转
    fsmT._faced = ("right", time.perf_counter() - 0.50)
    boxT["ws"] = _ws_tf(_tgtT, -1)
    dT.clear()
    fsmT.tick()
    ck(("up", "ctrl") in dT.seq(),
       "转身被吞：视觉确认反方向 → 主动松攻击键", dT.seq())
    ck(fsmT._atk_turn_fix == 1 and fsmT._atk_turn_retry == 1,
       "重转计数 +1（fix 供 60s 汇总 / retry 受上限约束）",
       (fsmT._atk_turn_fix, fsmT._atk_turn_retry))
    ck(any("转身被吞" in s for s in _logT), "重转要打一行日志（含视觉/指令两侧）",
       [s for s in _logT if "转身被吞" in s][:1])

    # ② 视觉一次都没确认过（facing_vis=0）→ 视觉侧没有证据，只剩几何。
    #    `ws.facing` 初值是 1（右），视觉哑火时一直是 1；拿它当证据会让
    #    「朝左打怪」每进一次 ATTACKING 白断两次按。这一点不许改。
    #    但「没有视觉证据」≠「方向对」：怪在这一组盒子里落在**前盒**（anchor
    #    820 在 FRONT 700~960 内）→ 几何也证明打得到 → 不纠偏。
    fsmT.attack_cd_until = 0.0          # ① 松键后压了冷却，这里模拟已到期
    fsmT._atk_down = True
    fsmT._atk_dir = "right"
    fsmT._atk_turn_retry = 0
    fsmT._faced = ("right", time.perf_counter() - 0.50)
    boxT["ws"] = _ws_tf(_tgtT, 0)
    dT.clear()
    fsmT.tick()
    ck(("up", "ctrl") not in dT.seq() and fsmT._atk_turn_fix == 1,
       "视觉没确认过 + 怪在前盒 → 不纠偏（防误伤朝左打怪）", dT.seq())

    # ③ 未过 grace → 不纠偏（0.15s 发键守卫窗 + stable=2 批 ≈ 0.28s 才可能报新方向）
    fsmT.attack_cd_until = 0.0
    fsmT._atk_down = True
    fsmT._atk_dir = "right"
    fsmT._faced = ("right", time.perf_counter())      # 刚发键
    boxT["ws"] = _ws_tf(_tgtT, -1)
    dT.clear()
    fsmT.tick()
    ck(("up", "ctrl") not in dT.seq(), "刚发键不到 grace → 不纠偏（防旧帧回弹）",
       dT.seq())

    # ④ 额度用尽 + 证据仍在 → 「背身放弃」：松键退态重进，不再死磕空挥
    #    （2026-12-12 用户要求）原来这一路让 `_turn_swallowed()` 永久 False，
    #    既不重转也不退态 → 按住背身空挥到怪自己走出回身盒。
    fsmT.attack_cd_until = 0.0
    fsmT.state = BotState.ATTACKING
    fsmT._atk_down = True
    fsmT._atk_dir = "right"
    fsmT._atk_turn_retry = 2
    fsmT._faced = ("right", time.perf_counter() - 0.50)
    dT.clear()
    _logT.clear()
    fsmT.tick()
    ck(("up", "ctrl") in dT.seq() and fsmT._atk_abandon == 1,
       "额度用尽仍背身 → 松键 + 背身放弃计数 +1", (dT.seq(), fsmT._atk_abandon))
    ck(fsmT._atk_down is False and fsmT.state is BotState.PATROLLING,
       "背身放弃：退态到 PATROLLING（下一拍由 _t_patrol 重新进 ATTACKING）",
       (fsmT._atk_down, fsmT.state))
    ck(fsmT._atk_turn_retry == 0, "退态经 enter() → 重转额度复位（下一轮还能救）",
       fsmT._atk_turn_retry)
    ck(any("背身放弃" in s for s in _logT),
       "背身放弃要打日志（这是「永久空挥」的唯一指纹）",
       [s for s in _logT if "背身放弃" in s][:1])

    # ⑤ 视觉确认同向 → 纠偏额度复位
    fsmT.attack_cd_until = 0.0
    fsmT.state = BotState.ATTACKING
    fsmT._atk_down = True
    fsmT._atk_dir = "right"
    fsmT._faced = ("right", time.perf_counter() - 0.10)
    fsmT._atk_turn_retry = 2
    boxT["ws"] = _ws_tf(_tgtT, 1)
    fsmT.tick()
    ck(fsmT._atk_turn_retry == 0, "视觉确认转对了 → 纠偏额度复位", fsmT._atk_turn_retry)

    # ⑤' 视觉哑火的盲区出口（2026-12-12 补）：发的是 left、`_faced` 也记着 left，
    #     而怪**只在回身盒**（朝右口径的 x<px 那半）、不在前盒 → 那记 left 没生效，
    #     盒子朝向（=视觉信念）还停在右。视觉一次没确认过也要重转。
    _tgtL = _tgt(anchor=(520, 440), distance=120, relative_direction="left")
    fsmT.attack_cd_until = 0.0
    fsmT.state = BotState.ATTACKING
    fsmT._atk_down = True
    fsmT._atk_dir = "left"
    fsmT._atk_turn_retry = 0
    fsmT._atk_turn_fix = 0
    fsmT._faced = ("left", time.perf_counter() - 0.50)
    boxT["ws"] = _ws_tf(_tgtL, 0)
    dT.clear()
    _logT.clear()
    fsmT.tick()
    ck(("up", "ctrl") in dT.seq() and fsmT._atk_turn_fix == 1,
       "视觉哑火 + 怪只在回身盒 → 判转身被吞、松键重转", dT.seq())
    ck(any("未知/后盒" in s for s in _logT),
       "该路径日志写「视觉=未知/后盒」，不许打成「左」",
       [s for s in _logT if "转身被吞" in s][:1])
    ck(fsmT.attack_cd_until > time.perf_counter(),
       "重转同样要等这一刀播完（否则重按照样撞硬直）", fsmT.attack_cd_until)

    # ⑤'' `_rear_only()` 的三道边界（纯函数直测，不走 tick 免得搅乱计数）
    _wsO = _ws_tf(_tgt(anchor=(730, 440), distance=80, relative_direction="left"), 0)
    _wsO.rear_rect = (440.0, 356.0, 760.0, 456.0)      # 与 FRONT 在 700~760 交叠
    ck(fsmT._rear_only(_wsO, _wsO.target) is False,
       "两盒交叠区（贴脸）→ 后盒不算证据（与前盒优先同口径）")
    ck(fsmT._rear_only(_wsO, None) is False, "没有目标 → 不判（不崩）")
    _wsO.rear_rect = None
    ck(fsmT._rear_only(_wsO, _wsO.target) is False,
       "回身盒缺失（behind_x 关掉 / 离线老用例）→ 不判")
    _wsF = _ws_tf(_tgt(anchor=(520, 440), distance=120, relative_direction="left"), 0)
    ck(fsmT._rear_only(_wsF, _wsF.target) is True,
       "只在回身盒（440~700）、不在前盒 → 才算几何证据")

    # ⑤''' `_swing_left()` 相位取余（纯函数直测，2026-12-12）
    #
    #     hold 是「按住让客户端自己连砍」，`_atk_t0` 只是按下那一刻。第二刀起必须
    #     按周期取余；直接用 `_atk_t0 + swing - now` 只在第一刀准，之后会偏掉整整
    #     一个周期（等成 0 或等成两刀），方向键照样撞硬直。
    _S = fsmT.hold_swing_sec
    ck(_S > 0.0, "hold_swing_sec 默认开启（%.2fs）" % _S, _S)
    _nowW = time.perf_counter()
    fsmT._atk_t0 = 0.0
    ck(fsmT._swing_left(_nowW) == 0.0, "没按着（_atk_t0=0）→ 不等")
    fsmT._atk_t0 = _nowW
    ck(abs(fsmT._swing_left(_nowW) - _S) < 1e-6, "刚按下 → 等整刀 %.2fs" % _S,
       fsmT._swing_left(_nowW))
    fsmT._atk_t0 = _nowW - 0.10
    ck(abs(fsmT._swing_left(_nowW) - (_S - 0.10)) < 0.02,
       "第一刀播了 0.10s → 还剩 %.2fs" % (_S - 0.10), fsmT._swing_left(_nowW))
    fsmT._atk_t0 = _nowW - (_S + 0.10)
    ck(abs(fsmT._swing_left(_nowW) - (_S - 0.10)) < 0.02,
       "第二刀（相位 %.2f %% %.2f）→ 还剩 %.2fs，不是 0 也不是多一刀"
       % (_S + 0.10, _S, _S - 0.10), fsmT._swing_left(_nowW))
    fsmT.hold_swing_sec = 0.0
    ck(fsmT._swing_left(_nowW) == 0.0, "hold_swing_sec=0 → 关掉等待（一键回退老行为）")
    fsmT.hold_swing_sec = _S
    fsmT._atk_t0 = 0.0

    # ⑥ grace=0 = 一键关闭（用户回退旋钮）
    fsmG, boxG, dG, _pG = _mk_fsm(attack_mode="hold", hold_turn_grace=0.0)
    fsmG.log = lambda s: None
    fsmG.lock_facing = lambda want, sec: None
    fsmG.state = BotState.ATTACKING
    fsmG.attack_cd_until = 0.0
    boxG["ws"] = _ws_tf(_tgtT, 0)
    fsmG.tick()
    fsmG._faced = ("right", time.perf_counter() - 0.50)
    boxG["ws"] = _ws_tf(_tgtT, -1)
    dG.clear()
    fsmG.tick()
    ck(("up", "ctrl") not in dG.seq() and fsmG._atk_turn_fix == 0,
       "hold_turn_grace=0 → 纠偏整体关闭（一键回退）", dG.seq())

    # ⑦ 换状态复位额度：上一轮用掉的额度不许带到下一只怪身上
    fsmT._atk_turn_retry = 2
    fsmT.enter(BotState.APPROACHING)
    ck(fsmT._atk_turn_retry == 0, "enter() 换状态 → 重试额度复位", fsmT._atk_turn_retry)

    # ⑧ 没按着时不判（tap 模式 / 起手前 `_atk_down=False` 一律不纠偏）
    fsmT._atk_down = False
    fsmT._atk_turn_retry = 0
    ck(fsmT._turn_swallowed(boxT["ws"], time.perf_counter()) is False,
       "_atk_down=False → 不判吞键", "ok")

    # 默认必须还是 tap（用户 2026-12-12 拍板 1：验完长按连击再切）
    fsmZ, boxZ, dZ, _pZ = _mk_fsm()
    fsmZ.log = lambda s: None
    fsmZ.lock_facing = lambda want, sec: None
    fsmZ.state = BotState.ATTACKING
    fsmZ.attack_cd_until = 0.0
    boxZ["ws"] = _ws(_tgt(is_in_attack_range=True, anchor=(400, 440), distance=120,
                          relative_direction="left"), facing=1)
    dZ.clear()
    fsmZ.tick()
    # 实跑默认必须是 hold（2026-12-12 用户拍板：拟人优先，真人打怪就是按住不放）。
    # 注意这断言读 **DEFAULTS**，不经过 make_cfg（后者为自测基线钉死 tap）。
    from core import config as _C
    # 2026-12-14 删掉 tap 后没有「两套语义」：开关字段整个不存在了。
    ck(not hasattr(fsmZ, "attack_mode"),
       "CombatFSM 上不再有 attack_mode 字段（只剩 hold 一条路径）")
    ck(("tap", "ctrl") not in dZ.seq() and ("down", "ctrl") in dZ.seq()
       and fsmZ._atk_down is True,
       "只剩 hold：按住攻击键、并留下按住状态", dZ.seq())

    # ---- hold 的实跑默认值（2026-12-14 用户拍板：miss 2 抗单帧抖动）----
    fsmV, _bV, _dV, _pV = _mk_fsm(attack_mode="hold")
    ck(fsmV.hold_miss_n == 2, "默认 hold_miss_frames=2（兜住单帧抖动，50ms）",
       fsmV.hold_miss_n)
    ck(fsmV.hold_protect == 0.0, "默认 hold_protect_sec=0（不做起手保护）",
       fsmV.hold_protect)
    ck(abs(fsmV.hold_refresh - 0.45) < 1e-9, "默认 hold_refresh_sec=0.45（< 固件 2.0s 看门狗）",
       fsmV.hold_refresh)
    # 打出默认值 ← 第 1 拍抗抖、第 2 拍才退态放键
    # （不靠 `_mk_hold` 那套旧旋钮，验的就是 DEFAULTS 本身）
    fsmV.log = lambda s: None
    fsmV.lock_facing = lambda w, s: None
    fsmV.state = BotState.ATTACKING
    fsmV.attack_cd_until = 0.0
    fsmV._atk_down = True
    fsmV._atk_dir = "right"
    fsmV._atk_t0 = time.perf_counter() - 1.0
    boxV = {}
    fsmV._read = lambda: WorldState(
        now=time.perf_counter(), player_xy=(100.0, 398.0), world_pos=(0.0, 400.0),
        facing=1, attack_rect=(60.0, 350.0, 400.0, 460.0),
        rear_rect=(60.0, 350.0, 400.0, 460.0),
        target=_tgt(anchor=(2000, 440), distance=120, relative_direction="right"),
        player_found=True)
    _dV.clear()
    fsmV.tick()                          # 第 1 拍：抖一下，不退
    ck(fsmV.state is BotState.ATTACKING and fsmV._atk_down is True
       and ("up", "ctrl") not in _dV.seq(),
       "hold_miss_frames=2：第 1 拍盒内无怪不退态、不松键",
       (fsmV.state, _dV.seq()[-3:]))
    fsmV.tick()                          # 第 2 拍：退态并松键
    ck(fsmV.state is not BotState.ATTACKING and fsmV._atk_down is False
       and ("up", "ctrl") in _dV.seq(),
       "hold_miss_frames=2：第 2 拍才退态并松键", (fsmV.state, _dV.seq()[-3:]))

    # ---- 位置安全门（2026-12-12 用户要求：别当木桩）---------------------
    # 定点：偏离 > break(120) 松手；回到 ≤ resume(60) 才解除。中间那 60px 是滞回带。
    fsmG, _bG, dG, _pG = _mk_fsm(attack_mode="hold", hold_protect_sec=0.0,
                                 hold_miss_frames=1)
    fsmG.log = lambda s: None
    fsmG.mode = "hold"
    fsmG.anchor = {"x": 0.0, "y": 0.0, "pid": None}
    fsmG._atk_down = True
    fsmG._atk_dir = "right"
    fsmG._atk_t0 = time.perf_counter()

    def _wg(x: float, pid=None):
        return WorldState(now=time.perf_counter(), world_pos=(float(x), 0.0),
                          player_xy=(160.0, 398.0), platform_id=pid,
                          player_found=True)

    dG.clear()
    ck(fsmG._pos_blocked(_wg(150.0)) is True,
       "定点偏离 150px > break 120 → 守卫触发", fsmG._pos_guard)
    ck(("up", "ctrl") in dG.seq() and fsmG._atk_down is False,
       "越界立刻松攻击键（不是只记个标志）", dG.seq())
    ck(fsmG._rel_cnt.get("out_of_anchor") == 1,
       "放键原因 out_of_anchor 进统计", dict(fsmG._rel_cnt))
    ck(fsmG._pos_blocked(_wg(80.0)) is True,
       "回到 80px（在 break 与 resume 之间）仍算不安全 → 继续撤退（滞回）",
       fsmG._pos_guard)
    ck(fsmG._pos_blocked(_wg(50.0)) is False,
       "回到 50px ≤ resume 60 → 解除守卫，允许重新开打", fsmG._pos_guard)

    # 平台：阈值按平台宽收缩，`hold_edge_*`(150/200) 只是上限
    #   400 宽 → 0.30/0.45 → break 120 / resume 180
    fsmP, _bP, dP, _pP = _mk_fsm(attack_mode="hold")
    fsmP.log = lambda s: None
    fsmP.mode = "platform"
    fsmP.anchor = None
    fsmP.topo = SimpleNamespace(_by_id={5: SimpleNamespace(x_min=0.0, x_max=400.0)})
    fsmP._atk_down = True
    fsmP._atk_t0 = time.perf_counter()
    dP.clear()
    _bP4, _rP4 = fsmP._edge_limits(SimpleNamespace(x_min=0.0, x_max=400.0))
    # 2026-12-14 改口径：红区不再写死 150、也不再被 `reach - 容差` 压一道，
    # 而是 = 射程 × edge_reach_k(2026-12-16 起 1.0 = 攻击范围本身)，再按平台宽
    # 0.30 收窄。400 台上 射程 130×1.0=130 与 0.30×400=120 取小 → 120
    # （宽度是更紧的那一项）。期望值跟着技能表算，换技能不会变成假失败。
    _reach4 = fsmP.attack_reach_x()
    _exp_b4 = min(_reach4 * fsmP.edge_reach_k, 0.30 * 400.0)
    # resume 跟着 break（2026-12-14）：brk × edge_resume_k，再被 0.45×宽 收窄；
    # 2026-12-16 起再兜一条「至少 brk + edge_resume_gap(80)」给一次击退留余量。
    _exp_r4 = min(max(_exp_b4 * fsmP.edge_resume_k,
                      _exp_b4 + fsmP.edge_resume_gap), 0.45 * 400.0)
    ck(abs(_bP4 - _exp_b4) < 0.01 and abs(_rP4 - _exp_r4) < 0.01,
       "400 宽台生效 %.0f/%.0f（红区=射程%.0f×%.1f，resume=break×%.1f，都被 0.30/0.45×宽 收窄）"
       % (_exp_b4, _exp_r4, _reach4, fsmP.edge_reach_k, fsmP.edge_resume_k),
       (_bP4, _rP4))
    ck(fsmP._pos_blocked(_wg(10.0, pid=5)) is True,
       "距平台左边 10px < break %.0f → 松手（防被顶下平台）" % _bP4, fsmP._pos_guard)
    ck(fsmP._rel_cnt.get("plat_edge") == 1, "放键原因 plat_edge 进统计",
       dict(fsmP._rel_cnt))
    ck(fsmP._pos_blocked(_wg(100.0, pid=5)) is True,
       "回到 100px（< resume %.0f）仍不安全 → 继续撤退（滞回）" % _exp_r4,
       fsmP._pos_guard)
    ck(fsmP._pos_blocked(_wg(190.0, pid=5)) is False,
       "回到 190px ≥ resume %.0f → 解除" % _exp_r4, fsmP._pos_guard)

    # 宽台「追怪↔回撤」抽搐回归 + full 模式临边保护（2026-12-14 用户实机报的）
    #   1187 宽台、近战 95：原来 break=150 而落点被 `_approach_margin` 封顶 60 →
    #   追到 60 撞红区 → 退回 232 → 够不着又追回去，每趟白走 172px。
    #   现在 break 被压到 reach-12，落点 = break + 容差，正好停在红区外。
    #   顺带覆盖 `full` 模式 —— 原来那里落到 `else: return False`，全图等于没保护。
    fsmW, _bW, dW, _pW = _mk_fsm(attack_mode="hold")
    fsmW.log = lambda s: None
    fsmW.mode = "full"
    fsmW.anchor = None
    _wide = SimpleNamespace(x_min=-500.0, x_max=687.0)      # 1187 宽
    _wpid = 7
    fsmW.topo = SimpleNamespace(_by_id={_wpid: _wide})
    _bw, _rw = fsmW._edge_limits(_wide)
    _exp_bw = min(fsmW.attack_reach_x() * fsmW.edge_reach_k, 0.30 * 1187.0)
    ck(abs(_bw - _exp_bw) < 0.01,
       "1187 宽台 break = 射程%.0f×%.1f = %.0f（不再被写死的 150 截断，resume %.0f）"
       % (fsmW.attack_reach_x(), fsmW.edge_reach_k, _bw, _rw),
       (_bw, _rw))
    ck(fsmW._pos_blocked(_wg(-500.0 + 10.0, pid=_wpid)) is True,
       "全图模式（full）也进临边保护（原来直接 return False）", fsmW._pos_guard)
    ck(fsmW._pos_blocked(_wg(-500.0 + 232.0, pid=_wpid)) is False,
       "回撤到 232（≥ resume-容差）→ 解除守卫", fsmW._pos_guard)
    _mw = fsmW._approach_margin(_wg(-500.0 + 400.0, pid=_wpid))
    ck(abs(_mw - (_bw + fsmW.retreat_tol)) <= 1.0,
       "追怪落点 = break + 容差 = %.0f（不再被 60 封顶）" % _mw, _mw)
    ck(fsmW._pos_blocked(_wg(-500.0 + _mw, pid=_wpid)) is False,
       "落在安全边距上不再触发临边 → 抽搐消失", fsmW._pos_guard)

    # 窄台不许被判「永远临边」（2026-12-12 加）：54px 台中心离边只有 27px，
    # 硬套 break=150 就是「永远不安全、永远不攻击」—— 比掉下去更糟。
    fsmN, _bN, dN, _pN = _mk_fsm(attack_mode="hold")
    fsmN.log = lambda s: None
    fsmN.mode = "platform"
    fsmN.anchor = None
    fsmN.topo = SimpleNamespace(_by_id={7: SimpleNamespace(x_min=0.0, x_max=54.0)})
    fsmN._atk_down = True
    fsmN._atk_t0 = time.perf_counter()
    ck(abs(fsmN._edge_limits(SimpleNamespace(x_min=0.0, x_max=54.0))[0] - 16.2) < 0.01,
       "54 宽台收缩成 break 16.2", fsmN._edge_limits(
           SimpleNamespace(x_min=0.0, x_max=54.0)))
    ck(fsmN._pos_blocked(_wg(27.0, pid=7)) is False,
       "54 宽台站中心（离边 27px）不算临边 → 仍然能攻击", fsmN._pos_guard)
    ck(fsmN._pos_blocked(_wg(8.0, pid=7)) is True,
       "54 宽台离边 8px < 16.2 → 松手", fsmN._pos_guard)

    # 回撤（2026-12-12 新增）：临边后必须**真的往内走**，而且不许被「盒里有怪」打断
    fsmR, _bR, dR, _pR = _mk_fsm(attack_mode="hold")
    fsmR.log = lambda s: None
    fsmR.mode = "platform"
    fsmR.anchor = None
    fsmR.topo = SimpleNamespace(_by_id={9: SimpleNamespace(x_min=0.0, x_max=136.0)})
    fsmR._atk_down = True
    fsmR._atk_t0 = time.perf_counter()
    _calls = []

    def _fake_walk(tx, *a, **k):
        _calls.append((float(tx), k))
        return True

    fsmR.motion.walk_to_x = _fake_walk
    okR = fsmR._retreat_from_edge(_wg(130.0, pid=9))
    ck(okR is True and bool(_calls), "临边后真的调走位回撤（不是只松手罚站）", _calls)
    _tx, _kw = _calls[-1]
    # 期望值按公式现算（2026-12-14 改口径）：resume 跟随 break、pad 收敛到 tolerance。
    # 136 台：break=0.30×136=40.8、resume=40.8×1.3=53.0、pad=min(12, 68-53.0)=12
    # → 目标 = 136 - 53.0 - 12 = 71.0
    _brk9, _rsm9 = fsmR._edge_limits(SimpleNamespace(x_min=0.0, x_max=136.0))
    _pad9 = max(0.0, min(fsmR.retreat_pad, 68.0 - _rsm9))
    _exp_t9 = 136.0 - _rsm9 - _pad9
    ck(abs(_tx - _exp_t9) < 0.6,
       "136 宽台靠右（离边 6px）→ 退到 右内侧 resume %.1f + pad %.1f，目标≈%.0f"
       % (_rsm9, _pad9, _exp_t9), _tx)
    ck(_kw.get("interrupt") is None,
       "回撤 interrupt=None（盒里有怪也不许打断，否则一步都退不回去）", _kw)
    ck(_kw.get("platform_bounds") == (0.0, 136.0), "回撤带平台边界", _kw)
    ck(abs(float(_kw.get("tolerance")) - fsmR.retreat_tol) < 1e-6,
       "回撤 tolerance 与解除条件的宽容同一个量（差 12px 判到位 → 必须一起放）", _kw)

    # 回撤死锁修复（2026-12-12，16:19 那次 27 分钟一刀不出的根因）：
    #   目标点原来正好压在 `resume` 上，`walk_to_x` 差 12px 就判到位 → 停在
    #   `resume-12` → 解除条件仍要 `resume` → 守卫永不解除 → 每拍「回撤 0.02s
    #   到位」却永远不进攻击态。修法：目标再加 `retreat_pad`，解除留 `retreat_tol`。
    fsmQ, _bQ, dQ, _pQ = _mk_fsm(attack_mode="hold")
    _qlogs: list = []
    fsmQ.log = _qlogs.append
    fsmQ.mode = "platform"
    fsmQ.anchor = None
    _nQ = SimpleNamespace(x_min=0.0, x_max=1187.0)
    fsmQ.topo = SimpleNamespace(_by_id={11: _nQ})
    fsmQ._atk_down = True
    fsmQ._atk_t0 = time.perf_counter()
    _qok = []
    fsmQ.motion.walk_to_x = lambda tx, *a, **k: (_qok.append(float(tx)), True)[1]
    ck(fsmQ._pos_blocked(_wg(6.0, pid=11)) is True,
       "1187 宽台离边 6px < break %.0f → 松手走位"
       % fsmQ._edge_limits(_nQ)[0], fsmQ._pos_guard)
    fsmQ._retreat_from_edge(_wg(6.0, pid=11), _nQ)
    _exp_rQ, _exp_pQ = fsmQ._edge_limits(_nQ)[1], fsmQ.retreat_pad
    ck(abs(_qok[-1] - (_exp_rQ + _exp_pQ)) < 0.6,
       "宽台回撤目标 = 边 + resume %.0f + pad %.0f = %.0f（不再压线）"
       % (_exp_rQ, _exp_pQ, _exp_rQ + _exp_pQ), _qok)

    # 解不出平台时的两条出口（2026-12-14）：
    #   原来 `_edge_guard` 无条件 return True，而 `_retreat_from_edge` 在 node None
    #   时什么都不做直接 False —— `_t_patrol` 第一行就被拦，既不回撤也不巡逻，
    #   一直愣到 stuck 3.5s。现在：攻击态必须退出（strict），巡逻放行。
    fsmE2, _bE2, dE2, _pE2 = _mk_fsm(attack_mode="hold")
    fsmE2.log = lambda s: None
    fsmE2.mode = "platform"
    fsmE2.anchor = None
    fsmE2.topo = SimpleNamespace(_by_id={})
    fsmE2._pos_guard = True                 # 已经在危险区里
    _wsE = _wg(20.0, pid=99)                # 平台不存在 → platform_node 返回 None
    ck(fsmE2._edge_guard(_wsE, strict=True) is True,
       "解不出平台：攻击态仍必须退出（不许继续在台边挥刀）", None)
    ck(fsmE2._edge_guard(_wsE, strict=False) is False,
       "解不出平台：巡逻放行（否则 _t_patrol 每拍被拦、愣到 stuck）", None)

    # 回撤跳脱身（2026-12-14 用户拍板 → 2026-12-16 改冷却式）：
    # 原来一圈只许跳一次；现在极危区（距边 <80px）第一拍直接跳，其余走「上一拍未到位」，
    # 两次跳之间 1.5s 冷却，被怪一路顶着还能继续跳；回到安全区冷却清零。
    fsmH, _bH, dH, _pH = _mk_fsm(attack_mode="hold")
    fsmH.log = lambda s: None
    fsmH.mode = "platform"
    fsmH.anchor = None
    _nH = SimpleNamespace(x_min=0.0, x_max=966.0)
    fsmH.topo = SimpleNamespace(_by_id={13: _nH})
    fsmH._atk_down = True
    fsmH._atk_t0 = time.perf_counter()
    _hops: list = []
    fsmH.motion.jump_step = lambda d, **k: (_hops.append(d), True)[1]
    fsmH.motion.walk_to_x = lambda tx, *a, **k: False    # 模拟被怪顶着走不到位
    _brkH, _rsmH = fsmH._edge_limits(_nH)
    _tH = _rsmH + fsmH.retreat_pad
    ck(fsmH._retreat_from_edge(_wg(20.0, pid=13), _nH) is False,
       "回撤没走到位 → 返回 False（供 _edge_guard 决定是否放行巡逻）", _hops)
    ck(_hops == ["right"],
       "距边 20px < 80 极危 + 还差 %.0fpx → 第一拍直接跳脱身" % abs(_tH - 20.0), _hops)
    ck(fsmH._retreat_miss_target == round(_tH),
       "没到位时记下目标 %.0f 供下一拍判" % _tH, fsmH._retreat_miss_target)
    fsmH._retreat_from_edge(_wg(20.0, pid=13), _nH)
    ck(_hops == ["right"], "冷却 1.5s 内不重复跳", _hops)
    fsmH._hop_ts = time.perf_counter() - 2.0
    fsmH._retreat_from_edge(_wg(20.0, pid=13), _nH)
    ck(_hops == ["right", "right"], "冷却 1.5s 过后可再跳（不再一圈锁一次）", _hops)
    fsmH._pos_guard = True
    fsmH._pos_blocked(_wg(_rsmH + 30.0, pid=13), _nH)
    ck(fsmH._hop_ts == -1e9, "回到安全区 → 跳脱身冷却复位", fsmH._hop_ts)

    # 距边 ≥80px 不在极危区：第一拍不跳（等上一拍未到位的记录）
    fsmH2, _bH2, dH2, _pH2 = _mk_fsm(attack_mode="hold")
    fsmH2.log = lambda s: None
    fsmH2.mode = "platform"
    fsmH2.anchor = None
    fsmH2.topo = SimpleNamespace(_by_id={13: _nH})
    _hops2: list = []
    fsmH2.motion.jump_step = lambda d, **k: (_hops2.append(d), True)[1]
    fsmH2.motion.walk_to_x = lambda tx, *a, **k: False
    fsmH2._retreat_from_edge(_wg(100.0, pid=13), _nH)
    ck(_hops2 == [], "距边 100px（≥80）+ 无失败记录 → 第一拍不跳", _hops2)
    fsmH2._retreat_from_edge(_wg(100.0, pid=13), _nH)
    ck(_hops2 == ["right"],
       "同目标 + 还差 %.0fpx（≥60）→ 上一拍未到位后起手跳一步" % abs(_tH - 100.0), _hops2)

    # 回撤超时但平台还在（node 非 None）：巡逻/逼近也不许放行，继续下一拍回撤
    fsmG, _bG, dG, _pG = _mk_fsm(attack_mode="hold")
    fsmG.log = lambda s: None
    fsmG.mode = "platform"
    fsmG.anchor = None
    fsmG.topo = SimpleNamespace(_by_id={13: _nH})
    fsmG.motion.jump_step = lambda d, **k: True
    fsmG.motion.walk_to_x = lambda tx, *a, **k: False
    fsmG._pos_guard = True
    ck(fsmG._edge_guard(_wg(20.0, pid=13), strict=False) is True,
       "回撤失败但 node 有效：巡逻/逼近也必须被拦（不再跌回攻击态挨顶）", None)

    # 窄台把 pad 夹住 → 目标落在**平台中心**；walk 差 12px 停下也必须解除守卫
    fsmZ, _bZ, dZ, _pZ = _mk_fsm(attack_mode="hold")
    _zlogs: list = []
    fsmZ.log = _zlogs.append
    fsmZ.mode = "platform"
    fsmZ.anchor = None
    _nZ = SimpleNamespace(x_min=0.0, x_max=91.0)
    fsmZ.topo = SimpleNamespace(_by_id={12: _nZ})
    fsmZ._atk_down = True
    fsmZ._atk_t0 = time.perf_counter()
    _zok = []
    fsmZ.motion.walk_to_x = lambda tx, *a, **k: (_zok.append(float(tx)), True)[1]
    ck(fsmZ._pos_blocked(_wg(6.0, pid=12), _nZ) is True,
       "91 宽台离边 6px < break 27.3 → 松手走位", fsmZ._pos_guard)
    fsmZ._retreat_from_edge(_wg(6.0, pid=12), _nZ)
    ck(abs(_zok[-1] - 45.5) < 0.6,
       "91 宽台 pad 被夹到 4.55 → 目标正好是平台中心 45.5", _zok)
    ck(fsmZ._pos_blocked(_wg(33.5, pid=12), _nZ) is False,
       "窄台走到 中心-12（walk 的判到位误差）→ 守卫必须解除，不能永远差 12px",
       fsmZ._pos_guard)

    # 极端窄台：pad 夹到 0 也要落在台内，不许算出负数往危险边缩
    fsmY, _bY, dY, _pY = _mk_fsm(attack_mode="hold")
    fsmY.log = lambda s: None
    fsmY.mode = "platform"
    fsmY.anchor = None
    _nY = SimpleNamespace(x_min=0.0, x_max=8.0)
    fsmY.topo = SimpleNamespace(_by_id={13: _nY})
    fsmY._atk_down = True
    fsmY._atk_t0 = time.perf_counter()
    _yok = []
    fsmY.motion.walk_to_x = lambda tx, *a, **k: (_yok.append(float(tx)), True)[1]
    fsmY._retreat_from_edge(_wg(1.0, pid=13), _nY)
    ck(0.0 < _yok[-1] < 8.0, "8 宽台 pad 被 max(0,…) 夹住 → 目标仍在台内", _yok)

    # 同一拍判定与回撤必须用同一张台（各算一遍实测会打架：91 宽台判临边、
    # 1187 宽台算目标）
    fsmW, _bW, dW, _pW = _mk_fsm(attack_mode="hold")
    fsmW.log = lambda s: None
    fsmW.mode = "platform"
    fsmW.anchor = None
    _nW = SimpleNamespace(x_min=0.0, x_max=1187.0)
    fsmW.topo = SimpleNamespace(_by_id={5: _nW, 12: _nZ})
    fsmW._atk_down = True
    fsmW._atk_t0 = time.perf_counter()
    fsmW.motion.walk_to_x = lambda *a, **k: True
    # px=45：按 91 宽台算 margin 45 ≥ break 27.3（不临边）；按 1187 宽台算 45 < 150
    ck(fsmW._pos_blocked(_wg(45.0, pid=5), _nZ) is False,
       "传入 91 宽台 → 按窄台判（margin 45 不临边）", fsmW._pos_guard)
    ck(fsmW._pos_blocked(_wg(45.0, pid=12), _nW) is True,
       "传入 1187 宽台 → 按宽台判（margin 45 < 150 临边）", fsmW._pos_guard)

    # ---- 临边守卫提到状态机入口（2026-12-14 用户复核第 1 条 + 第 2 条后半）
    #
    # 真实掉层路径：`ATTACKING` 挨一撞进红区 → `_t_attack` 判到 → `enter(PATROLLING)`
    # → 下一拍怪已经出盒（被打死/被撞开）→ 原 `_t_patrol` 只在 `can_reach()` 分支里
    # 判临边，直接跳过去追怪 / 原地 DWELLING，人留在红区里等下一撞。
    # `_t_approach` 更糟：`can_reach()` 为 False 时直接 `walk_to_x` 追怪，全程不看 guard。
    def _mk_g(pos: float, pid: int, x_max: float = 1187.0):
        f, _b, _d, _p = _mk_fsm(attack_mode="hold")
        f.log = lambda s: None
        f.mode = "platform"
        f.anchor = None
        f.topo = SimpleNamespace(_by_id={pid: SimpleNamespace(x_min=0.0, x_max=x_max)})
        calls = []
        f.motion.walk_to_x = lambda tx, *a, **k: (calls.append(float(tx)), True)[1]
        f._watch_stuck = lambda *a, **k: None
        return f, calls

    def _ws_at(x: float, pid: int, y: float = 0.0):
        return WorldState(now=time.perf_counter(), world_pos=(float(x), y),
                          player_xy=(160.0, 398.0), platform_id=pid,
                          player_found=True)

    _ws_nm = _ws_at(6.0, 21)
    ck(_ws_nm.can_reach() is False, "前置：这拍盒里真的没怪", _ws_nm.can_reach())

    fsmPT, _pt = _mk_g(6.0, 21)
    _pt_tick = []
    fsmPT.patrol.tick = lambda ws: _pt_tick.append(1)
    fsmPT.patrol.phase = PatrolPhase.OBSERVE
    fsmPT._t_patrol(_ws_nm)
    ck(bool(_pt), "_t_patrol 盒里没怪也回撤（原来跳过 → 站在红区等下一撞）", _pt)
    ck(not _pt_tick, "回撤那一拍不许再让巡逻 tick 把人拉走", _pt_tick)

    fsmAP, _ap = _mk_g(6.0, 21)
    fsmAP.patrol.phase = PatrolPhase.OBSERVE
    fsmAP._t_approach(_ws_nm)
    ck(bool(_ap), "_t_approach 盒里没怪也回撤（原来带着 guard 去追怪，越追越靠边）", _ap)

    fsmAK, _ak = _mk_g(6.0, 21)
    fsmAK.attack_cd_until = 0.0
    fsmAK._t_attack(_ws_nm)
    ck(bool(_ak), "_t_attack 判到临边当拍就回撤（原来等下一拍，抢不回那 1 帧）", _ak)
    ck(fsmAK.state is BotState.PATROLLING, "当拍回撤后仍退回 PATROLLING", fsmAK.state)

    # 安全门必须**先于冷却门**（2026-12-14 用户复核）：hold 收招后摇 ~0.77s，
    # 原来冷却判断在最前面，被撞进红区的这一拍先被 return 吃掉，要等收招完才回撤，
    # 而击退 60~80px 早够把人推出平台。
    fsmAC, _ac = _mk_g(6.0, 21)
    fsmAC.patrol.phase = PatrolPhase.OBSERVE
    fsmAC.attack_cd_until = time.perf_counter() + 0.77
    fsmAC._t_attack(_ws_nm)
    ck(bool(_ac) and fsmAC.state is BotState.PATROLLING,
       "收招冷却期（0.77s）内被撞进红区也当拍回撤（原来被冷却门吃掉）",
       (round(fsmAC.attack_cd_until - time.perf_counter(), 2), _ac))

    # 松手原因不许双计（2026-12-14 用户复核）：`_pos_blocked` 记 plat_edge，
    # 紧接着 `enter(PATROLLING)` 又松一次 —— 原来 `_rel_cnt` 无条件 +1，
    # 60s 汇总里 `plat_edge` 与 `离开攻击态` 各多一份，看不出真实占比。
    fsmRC, _rc = _mk_g(6.0, 21)
    fsmRC.patrol.phase = PatrolPhase.OBSERVE
    fsmRC.state = BotState.ATTACKING
    fsmRC._atk_down = True
    fsmRC._atk_t0 = time.perf_counter()
    fsmRC._rel_cnt = {}
    fsmRC._t_attack(_ws_nm)
    ck(fsmRC._rel_cnt.get("plat_edge") == 1 and "离开攻击态" not in fsmRC._rel_cnt,
       "松手原因不双计：plat_edge 记 1 次、离开攻击态记 0 次", fsmRC._rel_cnt)

    # 换层阶段必须放行：`walk_to_x` 会把跳台/爬绳打断
    fsmTG, _tg = _mk_g(6.0, 21)
    fsmTG.patrol.phase = PatrolPhase.EXECUTE
    ck(fsmTG._edge_guard(_ws_nm) is False and not _tg,
       "换层阶段（EXECUTE）不判临边，免得把跳台打断", (fsmTG.patrol.phase, _tg))

    # 掉层遥测：撤退中（guard=1）掉层必须留证据，计划内走位仍不吵
    def _mk_f(pid_seq):
        f, _c = _mk_g(0.0, 21)
        logs = []
        f.log = logs.append
        f.state = BotState.PATROLLING
        return f, logs

    fsmFD, _fdlog = _mk_f(None)
    fsmFD._pos_guard = True
    fsmFD._watch_floor(_ws_at(0.0, 31))
    fsmFD._watch_floor(_ws_at(300.0, 32, y=200.0))
    ck(any("疑似掉层" in s for s in _fdlog),
       "撤退中（guard=1）掉层必须留日志（原来被 PATROLLING 直接吞掉）", _fdlog)

    fsmFN, _fnlog = _mk_f(None)
    fsmFN._pos_guard = False
    fsmFN._retreat_t = -1e9
    fsmFN._watch_floor(_ws_at(0.0, 31))
    fsmFN._watch_floor(_ws_at(300.0, 32, y=200.0))
    ck(not any("疑似掉层" in s for s in _fnlog),
       "计划内巡逻下台仍不记（不制造噪声）", _fnlog)

    # 回撤日志 1s 限流（卡死那 27 分钟 747 条全是这一句，把现场冲干净了）
    fsmL, _bL, dL, _pL = _mk_fsm(attack_mode="hold")
    _llogs: list = []
    fsmL.log = _llogs.append
    fsmL.mode = "platform"
    fsmL.anchor = None
    fsmL.topo = SimpleNamespace(_by_id={9: SimpleNamespace(x_min=0.0, x_max=136.0)})
    fsmL._atk_down = True
    fsmL._atk_t0 = time.perf_counter()
    fsmL.motion.walk_to_x = lambda *a, **k: True
    fsmL._retreat_from_edge(_wg(130.0, pid=9))
    fsmL._retreat_from_edge(_wg(130.0, pid=9))
    fsmL._retreat_from_edge(_wg(130.0, pid=9))
    ck(sum(1 for s in _llogs if "回撤 → 目标" in s) == 1,
       "连续 3 次回撤只留 1 条日志（1s 限流）", _llogs)

    # 掉层观测：只在「平台变了 + y 下沉 > 一格」时记一行，置空不算
    _flogs: list = []
    fsmF, _bF, _dF, _pF = _mk_fsm(attack_mode="hold")
    fsmF.log = _flogs.append
    _PF = lambda y, pid: WorldState(now=time.perf_counter(), world_pos=(100.0, y),
                                    platform_id=pid, player_found=True)
    fsmF._watch_floor(_PF(400.0, 5))
    fsmF._watch_floor(_PF(410.0, 5))
    ck(not _flogs, "同平台小位移不记掉层", _flogs)
    # 2026-12-12：门限 16 → 55。101030404 相邻台层距就是 32px，20px 的落差是
    # 正常下台，记下来就是构造性误报（实机 7 条里 6 条是假的，真掉层被噪声埋掉）。
    fsmF._watch_floor(_PF(430.0, 6))
    ck(not _flogs, "P5→P6 只下沉 20px（< drop_log_dy）→ 不记", _flogs)
    fsmF._watch_floor(_PF(520.0, 7))
    ck(any("疑似掉层" in s for s in _flogs), "P6→P7 且 y 下沉 90px → 记一行", _flogs)
    # 主动走位/换层时落差是计划内的，全图模式每跳一次台都会跨层
    _n1 = len(_flogs)
    fsmF.state = BotState.PATROLLING
    fsmF._watch_floor(_PF(640.0, 8))
    ck(len(_flogs) == _n1, "巡逻走位中跨台不记掉层", _flogs[_n1:])
    fsmF.state = BotState.IDLE
    _n0 = len(_flogs)
    fsmF._watch_floor(_PF(640.0, None))
    fsmF._watch_floor(_PF(645.0, 8))
    ck(len(_flogs) == _n0, "爬绳/跳跃那几帧 platform_id 置空不算掉层", _flogs[_n0:])

    # 配置写反（resume ≥ break）不许变成单阈值 —— 自动折半/加倍，保证一定有余量
    fsmQ, _bQ, _dQ, _pQ = _mk_fsm(attack_mode="hold", hold_drift_break=100.0,
                                  hold_drift_resume=100.0, hold_edge_break=25.0,
                                  hold_edge_resume=25.0)
    ck(abs(fsmQ.drift_resume - 50.0) < 0.01,
       "drift_resume ≥ break 时自动折半（否则边界线鬼畜）", fsmQ.drift_resume)
    ck(abs(fsmQ.edge_resume - 50.0) < 0.01,
       "edge_resume ≤ break 时自动 2×（保证留出滞回带）", fsmQ.edge_resume)


def _test_hold(ck: Check) -> None:
    """定点守桩（文档外补丁）：桩位 + 半径 + 偏离回位。"""
    print("\n定点守桩（文档外：桩位 / 半径 / 偏离回位优先）")

    def mk(anchor=None, world=(100.0, 400.0), target=None, plat=None):
        fsm, _box, d, _p = _mk_fsm(patrol={"mode": "hold",
                                           "hold": {"k": 1.0, "body_w": 38,
                                                    "tol_ratio": 0.3, "min_tol": 16,
                                                    "timeout_sec": 3.5}})
        fsm.state = BotState.PATROLLING
        fsm.anchor = anchor
        calls = []

        def rec(target_x, getter=None, **kw):
            calls.append({"x": target_x, "interrupt": kw.get("interrupt"),
                          "tol": kw.get("tolerance")})
            return True

        fsm.motion.walk_to_x = rec          # 不真走，只记录参数
        ws = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                        world_pos=world, target=target, player_found=True,
                        platform_id=plat)
        return fsm, ws, calls, d

    # 1) 半径 = k × 一个身位宽
    fsm, ws, calls, _d = mk()
    ck(abs(fsm.hold_radius - 38.0) < 0.01, "k=1.0 → 半径 38px（一个身位）",
       fsm.hold_radius)
    fsm.hold_k = 3.0
    ck(abs(fsm.hold_radius - 114.0) < 0.01, "k=3.0 → 半径 114px（不设上限）",
       fsm.hold_radius)

    # 2) 无桩位 → 退回文档原本的原地炮台，绝不自己走
    fsm, ws, calls, _d = mk(anchor=None)
    fsm._t_hold(ws)
    ck(not calls, "无桩位时绝不走位（退回原地炮台）", calls)

    # 3) 偏离超半径 → 回位；回位途中不打；容差守住下限
    fsm, ws, calls, _d = mk(anchor={"x": 500.0, "y": 400.0, "pid": None})
    fsm._t_hold(ws)
    ck(bool(calls) and abs(calls[0]["x"] - 500.0) < 0.01,
       "偏离 400px > 半径 → 走向桩位的**世界**坐标 500", calls[:1])
    ck(bool(calls) and calls[0]["interrupt"] is None,
       "回位途中 interrupt=None（用户定：不打，优先归位）", calls[:1])
    ck(bool(calls) and calls[0]["tol"] >= 16,
       "回位容差 ≥16px（0.3R=11px 会让闭环左右摆）", calls[:1])
    ck(fsm.state is not BotState.ATTACKING, "回位时不进 ATTACKING（哪怕有怪）", fsm.state)

    # 4) 2026-12-02 实测 bug：射手训练场Ⅰ的 P1/P6/P12/P18 x 区间互相重叠，
    #    只比 x 会让站在底层、x 恰好压在桩位上的角色判定「到了」，永远不上绳。
    fsm, ws, calls, _d = mk(anchor={"x": 100.0, "y": -325.0, "pid": 12}, plat=1)
    fsm._t_hold(ws)
    ck(bool(calls), "x 压在桩位上但在 P1（桩位 P12）→ 仍要回位，不能站桩", calls[:1])

    fsm, ws, calls, _d = mk(anchor={"x": 100.0, "y": -325.0, "pid": 12}, plat=12)
    fsm._t_hold(ws)
    ck(not calls, "同平台且 x 在半径内 → 不走位", calls)

    # 5) 两条「什么都不做」的静默分支现在必须说话（限流 3s）
    logs = []
    fsm, ws, calls, _d = mk(anchor=None)
    fsm.log = lambda m: logs.append(m)
    fsm._t_hold(ws)
    ck(any("没有桩位" in m for m in logs), "无桩位 → 打一行说明（不再静默）", logs)

    fsm, ws, calls, _d = mk(anchor={"x": 500.0, "y": 400.0, "pid": None}, world=None)
    fsm.log = lambda m: logs.append(m)
    logs.clear()
    fsm._t_hold(ws)
    ck(not calls and any("世界坐标" in m for m in logs),
       "世界坐标没解出 → 不走位且说明原因", (calls, logs))

    # 4) 圈内 → 不回位；能打就打
    fsm, ws, calls, _d = mk(anchor={"x": 120.0, "y": 400.0, "pid": None},
                            target=_tgt(is_in_attack_range=True))
    fsm._t_hold(ws)
    ck(not calls, "在定点圈内（偏 20px < 38）不回位", calls)
    ck(fsm.state is BotState.ATTACKING, "圈内能打就打", fsm.state)

    # 5) 圈内够不着 → 站着等，不追（定点模式不追怪）
    fsm, ws, calls, _d = mk(anchor={"x": 120.0, "y": 400.0, "pid": None},
                            target=_tgt(is_in_attack_range=False, distance=300,
                                        center=(400, 400)))
    fsm._t_hold(ws)
    ck(not calls and fsm.state is BotState.PATROLLING,
       "圈内够不着也不追（定点不追怪）", (calls, fsm.state))

    # 6) 世界坐标缺失 → 不乱走（地图没认出时宁可原地）
    fsm, ws, calls, _d = mk(anchor={"x": 500.0, "y": 400.0, "pid": None}, world=None)
    fsm._t_hold(ws)
    ck(not calls, "世界坐标缺失时不乱走", calls)


def _test_topo_backfill(ck: Check) -> None:
    """拓扑回填（工程补丁，2026-12-02 实测「定点走不到桩位」的根因）。

    `build()` 在启动那一拍构造 FSM，那时还没认图，`vision.topo` 是 None，
    FSM 与 patrol 各拿一份 None 的副本且永不再更新 —— 于是 platform_of 恒 None、
    goto_platform 直接 return False、巡逻死在 OBSERVE。这里钉住三件事：
    认图后能补进来、补进来层判定才有效、启动落在「仅攻击待命」的要回巡逻。
    """
    print("\n拓扑回填（认图晚于 build() 的补丁）")
    from types import SimpleNamespace
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph

    cfg = make_cfg()
    md = SimpleNamespace(mapid=999002,
                         footholds=[{"id": 1, "x1": -500, "y1": 400, "x2": 500, "y2": 400,
                                     "prev": 0, "next": 0},
                                    {"id": 2, "x1": -300, "y1": 100, "x2": 300, "y2": 100,
                                     "prev": 0, "next": 0}],
                         ladders=[])
    pg = PlatformGraph(md, cfg)
    tg = TopologyGraph(pg, cfg)
    bottom = [p for p in pg.platforms if abs(p.y - 400) < 5][0]
    top = [p for p in pg.platforms if abs(p.y - 100) < 5][0]

    ws = WorldState(player_found=True, player_xy=(0.0, 400.0),
                    world_pos=(0.0, 400.0))

    # 1) 没有拓扑时：层判定必须如实返回 None（这时只能退化比 x，是有意的）
    fsm, _box, _d, _p = _mk_fsm(topo=None)
    ck(fsm.platform_of(ws) is None, "无拓扑时 platform_of = None（不瞎猜层）",
       fsm.platform_of(ws))

    # 2) set_topo 的幂等与防空
    ck(fsm.set_topo(None) is False, "set_topo(None) 不动现有拓扑", True)
    ck(fsm.set_topo(tg) is True, "认图后 set_topo 成功接管", True)
    ck(fsm.patrol.topo is tg, "patrol 也拿到同一个拓扑（巡逻靠它）", fsm.patrol.topo)
    ck(fsm.set_topo(tg) is False, "同一个拓扑重复注入返回 False（不白清路径）", True)

    # 3) 补进来之后：层判定只认吸附结果，不再拿「最近平台」硬塞
    ws_snapped = WorldState(player_found=True, player_xy=(0.0, 400.0),
                            world_pos=(0.0, 400.0), platform_id=bottom.id)
    ck(fsm.platform_of(ws_snapped) == bottom.id,
       "platform_id 有值时 platform_of 直接返回它", fsm.platform_of(ws_snapped))
    ck(fsm.platform_of(ws) is None,
       "platform_id 为空时返回 None（不再用最近平台硬猜：y=45 被判成 P6 就是这条）",
       fsm.platform_of(ws))

    # 4) 启动那拍没拓扑 → ATTACK_ONLY_WAIT；拓扑一到要自己回巡逻
    fsm2, _b2, _d2, _p2 = _mk_fsm(topo=None)
    fsm2.state = BotState.ATTACK_ONLY_WAIT
    fsm2.set_topo(tg)
    ck(fsm2.state is BotState.PATROLLING,
       "「仅攻击待命」在拓扑到位后回 PATROLLING（否则平台/全图永远不迈步）",
       fsm2.state)

    # 5) 回位超时按距离推，不再固定 3.5s
    fsm3, _b3, d3, _p3 = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm3.state = BotState.PATROLLING
    fsm3.anchor = {"x": 1000.0, "y": 400.0, "pid": bottom.id}
    fsm3.get_player_x = lambda: 100.0          # 当前 x，离桩位 900px
    got = {}

    def rec(tx, getter=None, **kw):
        got["timeout"] = kw.get("timeout_sec")
        return True

    fsm3.motion.walk_to_x = rec
    # 用 ws_snapped：人确实站在底层（platform_id 有值）。不带 platform_id 的
    # `ws` 现在会被「层未知不横走」接手，那条规矩由 7c 单独钉。
    fsm3._t_hold(ws_snapped)
    ck(got.get("timeout", 0) > 3.6,
       "900px 回位的超时 > 默认 3.5s（否则每 3.5 秒断一次重走）", got)

    # 6) engine.tick 每拍对一眼「FSM 的拓扑是不是视觉线程那一份」，不是就补
    from core.engine import CombatEngine
    eng = CombatEngine.__new__(CombatEngine)
    eng.log = lambda m: None
    eng.paused = False          # tick 的暂停闸门；__new__ 绕过了 __init__，得自己补
    eng.vision = SimpleNamespace(topo=tg)
    eng.fsm = fsm2
    fsm2.topo, fsm2.patrol.topo = None, None
    eng.tick()
    ck(fsm2.topo is tg and fsm2.patrol.topo is tg,
       "engine.tick 自动回填拓扑（换图也会跟着换，不用重启）",
       (fsm2.topo, fsm2.patrol.topo))

    # 6b) F10 暂停闸门：paused 时 tick 第一句就返回，一个动作都不发
    fsm2.topo, fsm2.patrol.topo = None, None
    eng.paused = True
    eng.tick()
    ck(fsm2.topo is None, "paused 时 tick 不推进（F10 暂停/恢复）", fsm2.topo)
    eng.paused = False

    # 6c) 两段式（用户 2026-12-03）：启动只认图，认出来才允许 begin() 开始动作。
    #     认不出就不开打 —— 没图没平台可选，用户也点不出桩位。
    eng2 = CombatEngine.__new__(CombatEngine)
    eng2.log = lambda m: None
    eng2._started = False
    eng2.stops = None
    started = []

    class _F:
        topo = None

        def set_topo(self, t):
            self.topo = t
            return True

        def start(self, stops=None, mode=None, anchor=None):
            started.append((stops, mode, anchor))

    eng2.fsm = _F()
    eng2.vision = SimpleNamespace(mapid=None, topo=None)
    ck(eng2.begin(mode="hold") is False and not started,
       "认不出地图 → begin() 拒绝开始（一个动作都不发）", started)

    eng2.vision = SimpleNamespace(mapid=104040000, topo=tg)
    ok = eng2.begin(stops=[1, 2], mode="platform")
    ck(ok and started and started[-1][0] == [1, 2],
       "认出地图 → begin() 才启动作", started)
    ck(eng2.fsm.topo is tg,
       "begin 先回填拓扑再启动（否则平台/全图退成原地站桩）", eng2.fsm.topo)
    ck(eng2._started is True, "begin 之后 _started 置位（replan 才认）", eng2._started)

    # 7) 这条是用户实测现象的直接复现：x 与桩位**完全重合**，但人在下层。
    #    拓扑在位时必须走「换层」，拓扑缺席时才会退化站桩 —— 两者都钉住。
    ws_bottom = WorldState(player_found=True, player_xy=(0.0, 400.0),
                           world_pos=(0.0, 400.0), platform_id=bottom.id)
    fsm4, _b4, _d4, _p4 = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4.state = BotState.PATROLLING
    fsm4.anchor = {"x": 0.0, "y": 100.0, "pid": top.id}   # 桩位在上层，x 与人相同
    hit = []
    fsm4.goto_platform = lambda pid, deadline=None: hit.append(pid) or True
    fsm4.motion.walk_to_x = lambda *a, **kw: True
    fsm4._t_hold(ws_bottom)
    ck(hit == [top.id], "x 与桩位重合但在下层 → 先换层，不是原地开打", hit)

    # 7b) 层解不出来时，宁可停着等吸附，也不能因为 x 对了就开打
    ws_unknown = WorldState(player_found=True, player_xy=(0.0, 100.0),
                            world_pos=(0.0, 100.0), platform_id=None)
    fsm4b, _b4b, _d4b, _p4b = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4b.state = BotState.PATROLLING
    fsm4b.anchor = {"x": 0.0, "y": 100.0, "pid": top.id}
    walked = []
    fsm4b.motion.walk_to_x = lambda *a, **kw: walked.append(a) or True
    fsm4b.goto_platform = lambda pid, deadline=None: walked.append(pid) or True
    fsm4b._t_hold(ws_unknown)
    ck(not walked and fsm4b.state is not BotState.ATTACKING,
       "x 到位但层未知 → 不横走也不开打（等吸附恢复）",
       (walked, fsm4b.state))

    # 7c) x **没**到位、层也解不出来 → 同样不许横走（2026-12-10）。
    #     实跑现场：人挂在 L8 绳顶（平台的 platform_id 为空），定点要横走到
    #     x=622，绳上左右键无效 → 3 次 3.7s 超时 → 脱困随机跳把人甩到 P1。
    ws_far_unknown = WorldState(player_found=True, player_xy=(784.0, 31.0),
                                world_pos=(784.0, 31.0), platform_id=None)
    fsm4c, _b4c, _d4c, _p4c = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4c.state = BotState.PATROLLING
    fsm4c.anchor = {"x": 622.0, "y": -754.0, "pid": 22}
    walked_c = []
    fsm4c.motion.walk_to_x = lambda *a, **kw: walked_c.append(a) or True
    fsm4c.goto_platform = lambda pid, deadline=None: walked_c.append(pid) or True
    fsm4c._t_hold(ws_far_unknown)
    ck(not walked_c,
       "层未知且 x 没到位 → 不横走（绳上/悬空迈一步就是掉层）", walked_c)

    # 7d) 但「本图没有拓扑」必须留口子：那种图 cur 永远是 None，
    #     堵掉横走等于原地站桩，永远回不到桩位。
    fsm4d, _b4d, _d4d, _p4d = _mk_fsm(topo=None, patrol={"mode": "hold"})
    fsm4d.state = BotState.PATROLLING
    fsm4d.anchor = {"x": 622.0, "y": -754.0, "pid": 22}
    walked_d = []
    fsm4d.motion.walk_to_x = lambda *a, **kw: walked_d.append(a) or True
    fsm4d._t_hold(ws_far_unknown)
    ck(walked_d, "没有拓扑时层恒未知 → 仍按 x 横走（否则永远站桩）", walked_d)

    # 7e) 人在绳上 → 朝桩位横跳脱绳，不横走也不换层（2026-12-10 实测改定）
    #     用户实测：挂绳时**按住方向键再按跳**才脱绳；单独按方向键不脱绳也不
    #     移动（15:27 连按左 11 秒 x 恒 784），所以老「按 Down 顺绳滑」虽有效
    #     但要等 1.2s 以上，横跳 0.6s 就离开。
    ws_rope = WorldState(player_found=True, player_xy=(784.0, 31.0),
                         world_pos=(784.0, 31.0), platform_id=None,
                         climbing=True)
    fsm4e, _b4e, _d4e, _p4e = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4e.state = BotState.PATROLLING
    fsm4e.anchor = {"x": 622.0, "y": -754.0, "pid": 22}   # 桩位在人左边
    jumps_e, walked_e, off_e = [], [], []
    fsm4e.rope_off = lambda sec=0.0: off_e.append(sec)
    fsm4e.motion.jump_step = lambda *a, **kw: (jumps_e.append(a), True)[1]
    fsm4e.motion.slide_down_rope = lambda *a, **kw: True
    fsm4e.motion.walk_to_x = lambda *a, **kw: walked_e.append(a) or True
    fsm4e._t_hold(ws_rope)
    ck(len(jumps_e) == 1 and jumps_e[0][0] == "left" and not walked_e,
       "绳上 → 朝桩位方向横跳脱绳（桩位在左就 left），不横走",
       (jumps_e, walked_e))
    ck(off_e, "横跳前先关绳判定（否则落回绳轴又判回绳上，无限连跳）", off_e)

    # 7f) 横跳没落定（撞墙/又挂回去）→ 退回顺绳下滑，别原地硬跳
    fsm4f, _b4f, _d4f, _p4f = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4f.state = BotState.PATROLLING
    fsm4f.anchor = {"x": 622.0, "y": -754.0, "pid": 22}
    down_f, walked_f = [], []
    fsm4f.rope_off = lambda sec=0.0: None
    fsm4f.motion.jump_step = lambda *a, **kw: False        # 没等到落地
    fsm4f.motion.slide_down_rope = lambda *a, **kw: down_f.append(a) or False
    fsm4f.motion.walk_to_x = lambda *a, **kw: walked_f.append(a) or True
    fsm4f._t_hold(ws_rope)
    ck(len(down_f) == 1 and not walked_f,
       "横跳没落定 → 退回按 Down 顺绳下滑（已验证有效的手法做兜底）",
       (len(down_f), walked_f))

    # 7g) 桩位在人右边 → 该往右跳，不许方向写反
    fsm4g, _b4g, _d4g, _p4g = _mk_fsm(topo=tg, patrol={"mode": "hold"})
    fsm4g.state = BotState.PATROLLING
    fsm4g.anchor = {"x": 900.0, "y": -754.0, "pid": 22}   # 桩位在人右边
    jumps_g = []
    fsm4g.rope_off = lambda sec=0.0: None
    fsm4g.motion.jump_step = lambda *a, **kw: (jumps_g.append(a), True)[1]
    fsm4g.motion.walk_to_x = lambda *a, **kw: True
    fsm4g._t_hold(ws_rope)
    ck(jumps_g and jumps_g[0][0] == "right",
       "桩位在右 → 往右横跳（方向跟着桩位走，不是写死左）", jumps_g)

    fsm5, _b5, _d5, _p5 = _mk_fsm(topo=None, patrol={"mode": "hold"})
    fsm5.state = BotState.PATROLLING
    fsm5.anchor = {"x": 0.0, "y": 100.0, "pid": top.id}
    fsm5.goto_platform = lambda pid, deadline=None: True
    logs5 = []
    fsm5.log = logs5.append
    fsm5.motion.walk_to_x = lambda *a, **kw: True
    fsm5._t_hold(ws_unknown)
    ck(any("拓扑" in m or "吸附" in m for m in logs5),
       "层判不了时如实说出来，不假装已到位", logs5)


def _test_walk_speed(ck: Check) -> None:
    """2026-12-02 实跑「走不到桩位」的三条硬原因。

    实测（只读探针，游戏在前台）：静止时世界坐标 8 帧一丝不变、移动时单调递增
    （坐标没问题）；全速按住 2 秒只走 126.7px = 64.7px/s；`walk_to_x` 全速
    68px/s、点按 speed_scale=0.4 只有 9.7px/s。而配置按 125px/s 算超时，
    爬绳又要用 0.4 点按走完 531px —— 两件事叠加，CLIMB_UP 永远超时。
    """
    print("\n走位速度 / 爬绳对齐（2026-12-02 实测标定）")

    cfg = make_cfg()
    pf = dict(cfg.get("pathfind") or {})
    ck(abs(float(pf.get("walk_speed", 0)) - 70.0) < 0.01,
       "pathfind.walk_speed 默认 70（125 是 01 §7.1 理论值，实测全速 68）",
       pf.get("walk_speed"))

    fsm, _box, d, _p = _mk_fsm()
    ck(abs(float(fsm.patrol.walk_speed) - 70.0) < 0.01,
       "巡航/换层用的 walk_speed 同一口径（70）", fsm.patrol.walk_speed)
    # 900px 按 70px/s × 1.6 算 = 18.3s；旧值 125 只给 11.5s，必然半路断
    _box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                            world_pos=(100.0, 400.0), player_found=True)
    fsm._read()                          # 填 _ws_cache，_walk_timeout 才读得到坐标
    to900 = fsm.patrol._walk_timeout(900.0)
    ck(to900 > 18.0, "900px 走位超时 > 18s（按实测速度算，不再提前断）", to900)

    # ---- 换层途中只让贴身怪（攻击盒/回身盒）打断，远怪不打断（2026-12-13 改口）
    fsm, _box, d, _p = _mk_fsm()
    seen = []
    fsm.motion.walk_to_x = lambda *a, **kw: (seen.append(kw.get("interrupt")), True)[1]
    fsm.motion.jump_step = lambda *a, **kw: True
    ws = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                    world_pos=(100.0, 400.0), player_found=True)
    e = PlatformEdge(from_id=1, to_id=2, action="JUMP_UP", cost=1.0, takeoff_x=100.0)
    fsm.patrol._run_edge(e, ws, allow_interrupt=False)
    ck(bool(seen) and seen[0] is not None and callable(seen[0]) and seen[0]() is False,
       "换层途中 walk_to_x 挂上让行闸门（interrupt_keyword=interrupt_check，无怪时不拦）",
       seen[:1])
    seen.clear()
    fsm.interrupt_check = lambda: True   # 假装攻击盒里有怪
    fsm.patrol._run_edge(e, ws, allow_interrupt=True)
    # 2026-12-13 改口：抽搐前提已消失（让行中断 → 原地重试同一条边，不 RECOVER→PLAN），
    # 所以走位途中允许贴身怪让行，不再硬扛着撞过去。
    ck(bool(seen) and seen[0] is not None and seen[0]() is True,
       "巡逻途中盒内有怪会让行（拦完原地重试同一条边）", seen[:1])

    # ---- 暂停/失焦期间不进换层（2026-12-10 实跑：切窗口后 1 秒刷 4 次「第1/9段」）
    #      根因是 walk_to_x 被 stop_event 打断后 0.00s 返回 False，goto_platform
    #      把它当真失败：累 fails、penalize_edge、烧 plans，日志直接冲爆。
    from core.platformgraph import PlatformGraph as _PG
    from core.topology import TopologyGraph as _TG
    from types import SimpleNamespace as _SN
    _md = _SN(mapid=999003,
              footholds=[{"id": 1, "x1": -500, "y1": 400, "x2": 500, "y2": 400,
                          "prev": 0, "next": 0},
                         {"id": 2, "x1": -300, "y1": 100, "x2": 300, "y2": 100,
                          "prev": 0, "next": 0}],
              ladders=[])
    _pg = _PG(_md, cfg)
    _tg = _TG(_pg, cfg)
    _bot = [p for p in _pg.platforms if abs(p.y - 400) < 5][0]
    _top2 = [p for p in _pg.platforms if abs(p.y - 100) < 5][0]

    class _Ev:
        def __init__(self, on=False):
            self.on = on

        def is_set(self):
            return self.on

        def wait(self, timeout=None):
            return self.on

    fsmP, _bP, _dP, _pP = _mk_fsm(topo=_tg)
    fsmP.stop_event = _Ev(True)               # 一进来就是「暂停中」
    ranP = []
    fsmP.patrol._run_edge = lambda *a, **kw: ranP.append(1)
    fsmP.penalize_edge = lambda e: ranP.append(("pen", e))
    ck(fsmP.goto_platform(_top2.id) is False and not ranP,
       "stop_event 置位（暂停/失焦）→ 换层立刻返回，一条边都不跑、不罚边", ranP)

    # 段执行「跑到一半被暂停」：不许把这条边记成失败（否则切回游戏路已标脏）
    ev2 = _Ev(False)
    fsmQ, _bQ, _dQ, _pQ = _mk_fsm(topo=_tg)
    fsmQ.stop_event = ev2
    wsQ = WorldState(player_found=True, player_xy=(0.0, 400.0),
                     world_pos=(0.0, 400.0), platform_id=_bot.id)
    fsmQ._read = lambda: wsQ
    fsmQ.patrol._run_edge = lambda *a, **kw: setattr(ev2, "on", True)
    penQ = []
    fsmQ.penalize_edge = lambda e: penQ.append(e)
    ck(fsmQ.goto_platform(_top2.id) is False and not penQ,
       "某一段被暂停打断 → 直接返回，不惩罚这条边、不重规划", penQ)

    # 快照里没有世界坐标 → 这一段根本不该开跑
    fsmR, _bR, _dR, _pR = _mk_fsm(topo=_tg)
    walkedR = []
    fsmR.motion.walk_to_x = lambda *a, **kw: walkedR.append(a) or True
    ck(fsmR.patrol._run_edge(e, WorldState(player_found=True, player_xy=None,
                                           world_pos=None)) is None
       and not walkedR,
       "这一拍没有世界坐标 → 返回 None（重试本段，不计边失败）",
       walkedR)

    # ---- 换层失败后不许在本层横走（否则会「到达」一个假的桩位坐标）
    fsm, _box, d, _p = _mk_fsm(patrol={"mode": "hold",
                                       "hold": {"k": 1.0, "body_w": 38,
                                                "tol_ratio": 0.3, "min_tol": 16,
                                                "timeout_sec": 3.5}})
    fsm.state = BotState.PATROLLING
    fsm.anchor = {"x": 500.0, "y": -325.0, "pid": 12}
    fsm.topo = object()                       # 只为让 _hold_return 走换层分支
    calls = []
    fsm.motion.walk_to_x = lambda *a, **kw: (calls.append(a[0]), True)[1]
    went = []
    fsm.goto_platform = lambda pid, deadline=None: (went.append(pid), False)[1]
    ws = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                    world_pos=(100.0, 400.0), player_found=True, platform_id=1)
    fsm._t_hold(ws)
    ck(went == [12], "层不对 → 先去 P12 换层", went)
    ck(not calls, "换层失败 → 本拍不横走（否则死循环：走到假桩位→又换层）", calls)

    # ---- 抓绳：向上**先横扫、没中才原地对齐跳**（2026-12-13 反转，推翻 12-10）
    d2 = FakeDriver()
    m2 = MotionController(d2, cfg)
    recs = []
    m2.walk_to_x = lambda tx, gx=None, **kw: (
        recs.append((tx, kw.get("tolerance"), kw.get("speed_scale"),
                     kw.get("early_takeoff_x"), kw.get("preserve_direction_on_arrival"))),
        True)[1]
    m2.c_climb["confirm_sec"] = 0.0     # 这一条只验走位记录，不验抓绳
    m2.c_climb["grab_retry"] = 0
    m2.climb_ladder(1000.0, 0.0, get_player_x=lambda: 700.0,
                    get_player_y=lambda: 400.0)
    _lead = float(m2.c_climb["diag_lead"])
    # 正向冲线会提前 up_lead 对应的距离触发到达（等 up 那段时间正好补上这点距离），
    # 所以走位目标是起跳线 955，而 early_takeoff_x 比它再往回 4.2px。
    _early = 1000.0 - _lead - min(_lead * 0.5,
                                  float(m2.walk_speed)
                                  * float(m2.c_climb["diag_grab_lead"]))
    # get_player_y 恒定 400 → 横扫也判不出「抓住」，所以整条链一定走完横扫再回垂直
    ck(len(recs) >= 2 and abs(float(recs[0][0]) - (1000.0 - _lead)) < 1e-6
       and abs(float(recs[0][3]) - _early) < 1e-6 and recs[0][4] is True,
       "向上第一段就是横扫：起跳线设在绳前 %.0fpx，提前 %.1fpx 触发、过线不松方向键"
       % (_lead, 1000.0 - _lead - _early),
       recs[:1])
    ck(len(recs) >= 2 and recs[0][2] in (None, 1.0),
       "横扫全程全速（不点按）", recs[:1])
    ck(any(abs(float(r[0]) - 1000.0) < 1e-6 for r in recs[1:]),
       "横扫没中才回到原地对齐（后面的走位目标是绳 x，不是起跳线）", recs)

    d3 = FakeDriver()
    m3 = MotionController(d3, cfg)
    m3.c_climb["diag_grab"] = False     # 关掉兜底：只剩「对齐 + 原地跳」
    m3.c_climb["confirm_sec"] = 0.0
    m3.c_climb["grab_retry"] = 0
    recs2 = []
    m3.walk_to_x = lambda tx, gx=None, **kw: (
        recs2.append((tx, kw.get("tolerance"), kw.get("speed_scale"),
                      kw.get("early_takeoff_x"))), True)[1]
    m3.climb_ladder(1000.0, 0.0, get_player_x=lambda: 700.0,
                    get_player_y=lambda: 400.0)
    ck(len(recs2) >= 1 and recs2[0][2] in (None, 1.0),
       "diag_grab=False 时第一段是全速贴近", recs2[:1])
    ck(len(recs2) >= 2 and abs(float(recs2[1][2]) - 0.4) < 1e-6,
       "diag_grab=False 时后面降到 0.4 点按微调", recs2[1:2])
    ck(all(r[3] is None for r in recs2),
       "diag_grab=False → 根本不出起跳线（不横扫）", recs2)

    # ---- grab_lead 期间人自己上绳了 → 不许再按跳（挂绳按跳 = 跳离绳索）
    d4 = FakeDriver()
    m4 = MotionController(d4, cfg)
    m4.c_climb["grab_lead"] = 0.2       # 只验逻辑，不真等 0.5s（门槛 0.15 以上）
    m4.c_climb["confirm_sec"] = 0.0
    ys = [400.0, 380.0]                 # 按上前 400 → 等完 380（已经在往上爬）
    jumps = []
    m4._tap_key = lambda k, h: jumps.append(k)
    ok4 = m4._grab_ladder(lambda: (ys.pop(0) if ys else 380.0), 400.0, None)
    ck(ok4 is True and not jumps,
       "按↑期间已经自己上绳 → 不按跳（挂绳按跳会把人物跳离绳索）", (ok4, list(jumps)))

    # ---- 同一路径，y 没动 → 正常按跳
    d5 = FakeDriver()
    m5 = MotionController(d5, cfg)
    m5.c_climb["grab_lead"] = 0.2
    m5.c_climb["confirm_sec"] = 0.0
    jumps5 = []
    m5._tap_key = lambda k, h: jumps5.append(k)
    m5._grab_ladder(lambda: 400.0, 400.0, None)
    ck(len(jumps5) == 1,
       "按↑期间 y 不动（梯底悬空）→ 照常按跳", list(jumps5))


def _test_replan(ck: Check) -> None:
    """运行中改计划（文档外补丁，用户 2026-12-02：换模式不用重启程序）。"""
    print("\n热重排（运行中换模式 / 桩位 / 平台）")
    fsm, box, _d, _p = _mk_fsm()
    fsm.motion.walk_to_x = lambda *a, **kw: True   # 不真走
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                           world_pos=(100.0, 400.0), player_found=True)
    fsm.start(stops=[5], mode="platform")
    fsm.tick()
    ck(fsm.state is BotState.ATTACK_ONLY_WAIT,
       "无拓扑的图起手 platform → 原地待命（05 §5 原行为）", fsm.state)

    # 1) 投递只挂请求：跨线程直接改 motion 会把走位停半格上
    fsm.request_replan(stops=[24, 17], mode="platform")
    ck(fsm._pending is not None, "request_replan 只投递，不立刻改状态")
    ck(fsm.stop_event.is_set(), "_halt 置位：正在走的这一段能被打断")

    # 2) 下一拍应用
    fsm.tick()
    ck(fsm.patrol.stops == [24, 17], "下一拍平台序列已换", fsm.patrol.stops)
    ck(fsm._pending is None, "请求已消费")
    ck(not fsm.stop_event.is_set(), "应用后 _halt 清掉（不误伤后续走位）")

    # 3) 切定点：桩位 + k 一起应用
    fsm.request_replan(stops=None, mode="hold",
                       anchor={"x": 800.0, "y": 400.0, "pid": 3, "k": 2.0})
    fsm.tick()
    ck(fsm.mode == "hold" and bool(fsm.anchor)
       and abs(fsm.anchor["x"] - 800.0) < 0.01,
       "热切到定点：桩位生效", (fsm.mode, fsm.anchor))
    ck(abs(fsm.hold_radius - 76.0) < 0.01,
       "同一次请求里的 k 一起应用（k=2 → 半径 76）", fsm.hold_radius)
    ck(fsm.state is BotState.PATROLLING,
       "无拓扑 + 定点也进 PATROLLING（否则守桩永远不跑）", fsm.state)

    # 4) 切回平台：桩位清空
    fsm.request_replan(stops=[9], mode="platform", anchor=None)
    fsm.tick()
    ck(fsm.mode == "platform" and fsm.anchor is None,
       "切回平台：桩位清空", (fsm.mode, fsm.anchor))


def _test_stuck(ck: Check) -> None:
    print("\n§6.1 卡死检测")
    fsm, box, d, p = _mk_fsm(stuck={"dx": 12, "dy": 12, "sec": 0.06,
                                    "climb_sec": 2.0, "edge_fail": 2})
    fsm.state = BotState.PATROLLING
    ws = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0), player_found=True)
    fsm._watch_stuck(ws, want_move=True)
    time.sleep(0.08)
    fsm._watch_stuck(ws, want_move=True)
    ck(fsm.state is BotState.UNSTUCK, "位移停滞超时 → UNSTUCK", fsm.state)

    # 有位移就不该判卡死
    fsm2, _b, _d, _p = _mk_fsm(stuck={"dx": 12, "dy": 12, "sec": 0.06,
                                      "climb_sec": 2.0, "edge_fail": 2})
    fsm2.state = BotState.PATROLLING
    fsm2._watch_stuck(WorldState(player_xy=(100.0, 400.0)), want_move=True)
    time.sleep(0.08)
    fsm2._watch_stuck(WorldState(player_xy=(300.0, 400.0)), want_move=True)
    ck(fsm2.state is not BotState.UNSTUCK, "有位移时不算卡死", fsm2.state)

    # 不该动的时候（站着打怪）不判卡死
    fsm3, _b3, _d3, _p3 = _mk_fsm(stuck={"dx": 12, "dy": 12, "sec": 0.06,
                                         "climb_sec": 2.0, "edge_fail": 2})
    fsm3.state = BotState.PATROLLING
    fsm3._watch_stuck(WorldState(player_xy=(100.0, 400.0)), want_move=True)
    time.sleep(0.08)
    fsm3._watch_stuck(WorldState(player_xy=(100.0, 400.0)), want_move=False)
    ck(fsm3.state is not BotState.UNSTUCK, "want_move=False 时清空计时不误判", fsm3.state)

    # 一级脱困的方向：**背离怪**，与 ws.facing 无关（2026-12-12 用户拍板）。
    # 原实现 `140 if ws.facing >= 0 else -140` 的符号跟「往反方向走」的注释是反的
    # —— 朝右时它往右顶，卡死在怪身上就等于自己朝怪走。这组用例就是钉这个。
    def _escape(facing: int, target, px: float = 100.0):
        f, _b, _d, _p = _mk_fsm()
        calls: List[dict] = []

        def rec(target_x, getter=None, **kw):
            calls.append({"x": float(target_x)})
            return True

        f.motion.walk_to_x = rec
        f.motion.jump_step = lambda *a, **k: True
        f._escape_micro(WorldState(now=time.perf_counter(), player_xy=(px, 400.0),
                                   world_pos=(px, 400.0), facing=facing,
                                   player_found=True, target=target))
        return calls

    c = _escape(1, _tgt(anchor=(400, 440)))
    ck(bool(c) and c[0]["x"] < 100.0,
       "脱困：怪在右 → 往左退（朝右时不顺着朝向顶出去）", c[:1])
    c = _escape(-1, _tgt(anchor=(-200, 440)))
    ck(bool(c) and c[0]["x"] > 100.0,
       "脱困：怪在左 → 往右退（朝左时不顺着朝向顶出去）", c[:1])
    c1 = _escape(1, _tgt(anchor=(400, 440)))
    c2 = _escape(-1, _tgt(anchor=(400, 440)))
    ck(bool(c1) and bool(c2) and c1[0]["x"] == c2[0]["x"],
       "脱困方向与 ws.facing 无关（同一只怪、朝向相反 → 退向同一边）",
       (c1[:1], c2[:1]))
    c = _escape(-1, None)
    ck(bool(c) and abs(abs(c[0]["x"] - 100.0) - 140.0) < 0.01,
       "脱困：视野里没怪 → 随机一侧，幅度仍是 140px", c[:1])
    c = _escape(1, _tgt(anchor=(104, 440)))
    ck(bool(c) and abs(abs(c[0]["x"] - 100.0) - 140.0) < 0.01,
       "脱困：怪贴脸（|dx|<8）→ 判不出左右，退回随机一侧", c[:1])


def _test_penalty(ck: Check) -> None:
    print("\n§6.2 失败边惩罚")
    fsm, _b, _d, _p = _mk_fsm()
    e = SimpleNamespace(from_id=1, to_id=2, action="JUMP_RIGHT")
    ck(fsm.edge_penalty(e) == 0.0, "未失败过的边惩罚为 0")
    fsm.penalize_edge(e)
    ck(abs(fsm.edge_penalty(e) - fsm.penalty_sec) < 1e-6,
       "惩罚生效后 = %.0fs" % fsm.penalty_sec, fsm.edge_penalty(e))
    fsm._edge_pen[(1, 2, "JUMP_RIGHT")] = time.perf_counter() - 1.0
    ck(fsm.edge_penalty(e) == 0.0, "TTL 过期后惩罚自动失效")


def _test_patrol(ck: Check) -> None:
    print("\n§2.2 巡航验证与恢复")
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph, PlatformEdge

    cfg = make_cfg()
    md = SimpleNamespace(mapid=999001,
                         footholds=[{"id": 1, "x1": -500, "y1": 400, "x2": 500, "y2": 400,
                                     "prev": 0, "next": 0},
                                    {"id": 2, "x1": -300, "y1": 200, "x2": 100, "y2": 200,
                                     "prev": 0, "next": 0}],
                         ladders=[{"x": -250, "y1": 200, "y2": 400, "is_ladder": True}])
    pg = PlatformGraph(md, cfg)
    tg = TopologyGraph(pg, cfg)
    bottom = [p for p in pg.platforms if abs(p.y - 400) < 5][0]
    top = [p for p in pg.platforms if abs(p.y - 200) < 5][0]

    fsm, box, d, p = _mk_fsm(topo=tg,
                             patrol={"verify_sec": [0.02, 0.03], "empty_sec": 0.02,
                                     "dwell_max": 0.03, "platforms": [top.id, bottom.id]})
    # 两站：单站时代码刻意「不换站」（没有下一站可切，2026-12-03），
    # 这条测的是换站逻辑本身，所以给它一个真正的下一站。
    fsm.patrol.stops = [top.id, bottom.id]
    fsm.patrol.cur = bottom.id
    fsm.patrol._last_edge = PlatformEdge(from_id=bottom.id, to_id=top.id,
                                        action="CLIMB_UP", cost=2.0,
                                        trigger_x=-250.0, target_y=200.0)
    fsm.patrol._last_ok = False
    fsm.patrol.phase = PatrolPhase.VERIFY

    box["ws"] = WorldState(player_found=True, player_xy=(100.0, 400.0),
                           platform_id=bottom.id)
    ph = fsm.patrol.tick(box["ws"])
    ck(ph is PatrolPhase.RECOVER, "落错平台 → RECOVER", ph)

    ph = fsm.patrol.tick(box["ws"])
    ck(ph is PatrolPhase.PLAN and fsm.patrol.fails.get((bottom.id, top.id, "CLIMB_UP")) == 1,
       "恢复后回 PLAN 且失败计数 +1", (ph, fsm.patrol.fails))

    # 落地正确 → 边计数 +1，末尾到 ARRIVED。
    # 2026-12-03：落点这拍已经认出来了就直接过，不再无条件 sleep(0.2~0.4s)
    # （爬绳一次白等 0.2~0.4s 的那一段）。
    fsm.patrol.verify_sec = (0.20, 0.30)
    fsm.patrol.phase = PatrolPhase.VERIFY
    fsm.patrol.ei = 0
    fsm.patrol.edges = [fsm.patrol._last_edge]
    _t0 = time.perf_counter()
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=top.id))
    _dt = time.perf_counter() - _t0
    ck(ph is PatrolPhase.ARRIVED and _dt < 0.15,
       "落点已经认出来 → VERIFY 不再白睡 0.2~0.4s", (ph, round(_dt, 3)))

    fsm.patrol.phase = PatrolPhase.VERIFY
    fsm.patrol.ei = 0
    fsm.patrol.edges = [fsm.patrol._last_edge]
    box["ws"] = WorldState(player_found=True, player_xy=(100.0, 200.0),
                           platform_id=top.id)
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=top.id))
    ck(ph is PatrolPhase.ARRIVED and fsm.patrol.cur == top.id,
       "落点正确 → ADVANCE 到 ARRIVED", (ph, fsm.patrol.cur))

    # 到位 → 站位 → 驻留 → 下一站
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=top.id))
    ck(ph is PatrolPhase.POSITIONING, "ARRIVED → POSITIONING", ph)
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=top.id))
    ck(ph is PatrolPhase.DWELLING, "POSITIONING → DWELLING", ph)
    time.sleep(0.05)
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=top.id))
    ck(ph is PatrolPhase.OBSERVE and fsm.patrol.idx == 1,
       "驻留结束 → 下一站", (ph, fsm.patrol.idx))


def _test_sweep_dwell(ck: Check) -> None:
    """2026-12-02：宽台扫屏 + 空台秒切 + 超时兜底。

    05 §2.2 原文只有「走到平台中部驻留」「停留 3~8 秒」——实现里前者是空的
    （算出 mid 就扔），后者是随机罚站。用户定的新规则：
      · 宽台先走向离自己远的那一端，再回中心；
      · 屏幕里没怪 → empty_sec 连续确认后立刻换站；
      · 看得见怪 → 最多 dwell_max 强制换站。
    """
    print("\n§2.2 宽台扫屏 + 空台秒切（2026-12-02）")
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph

    cfg = make_cfg()
    md = SimpleNamespace(mapid=999002,
                         footholds=[{"id": 1, "x1": -500, "y1": 400, "x2": 500, "y2": 400,
                                     "prev": 0, "next": 0}],
                         ladders=[])
    pg = PlatformGraph(md, cfg)
    tg = TopologyGraph(pg, cfg)
    pid = pg.platforms[0].id

    def new_fsm(**patrol):
        # 两站：扫屏只在「还有下一站」时才跑。单站走的是另一条路（2026-12-03 定，
        # 见下面第 5 段断言）—— 走到远端后下一站还是自己，秒切回来又扫，纯往返。
        p2 = {"platforms": [pid, pid + 1], "sweep_min_w": 320.0, "sweep_edge": 40.0,
              "sweep_tol": 18.0, "sweep_step": 150.0, "empty_sec": 0.02, "dwell_max": 0.05}
        p2.update(patrol)
        return _mk_fsm(topo=tg, patrol=p2)

    # ---- 1. 站在左端 → 先扫右端（离自己远的那一侧），扫完回中心
    #     远端边距 = max(sweep_edge, 技能前向射程)（2026-12-03 用户「留一个攻击距离」）。
    #     这里钉死近战（前 95），免得跟着 config.json 里当前选的技能变。
    fsm, _box, _d, p = new_fsm()
    fsm._cfg.setdefault("skills", {})["active"] = "melee"
    edge = fsm.patrol._edge_now()
    fsm.pos_getter = lambda pp=p: (pp.x_now(), pp.y_now())   # 扫屏闭环读假人实时位置
    p.x = -420.0
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.ARRIVED
    # 2026-12-13：扫屏途中现在会实时推进空台计时，一路无怪就**半途收手换台**
    # （正是实机「走到边缘再折返」的修法）。这一段要测的仍是「走过去 → 回中心」，
    # 所以喂一只同层怪，让空台计时作废。
    _live = _tgt(is_in_attack_range=False, distance=300, center=(1000, 400))
    _ws = WorldState(player_found=True, platform_id=pid, target=_live)
    fsm.patrol.tick(_ws)
    far = []
    for _ in range(80):
        if fsm.patrol.phase is not PatrolPhase.POSITIONING:
            break
        if fsm.patrol._sweep_x is not None:
            far.append(fsm.patrol._sweep_x)
        fsm.patrol.tick(_ws)
    ck(bool(far) and abs(far[0] - (500.0 - edge)) < 1.0,
       "站在左端(x=-420) → 先扫右端 x_max-edge=%.0f（edge=射程 %.0f，不是死数 40）"
       % (500.0 - edge, edge), far[:1])
    ck(fsm.patrol._sweep_leg == 1, "远端到点后转回中心段", fsm.patrol._sweep_leg)
    ck(fsm.patrol.phase is PatrolPhase.DWELLING, "扫完回中心 → DWELLING", fsm.patrol.phase)
    ck(abs(p.x) <= 25.0, "最终停在平台中心附近（x≈0）", p.x)

    # ---- 2. 视野无怪：第一帧只起表，连续空了才走（防屏幕边缘一帧有一帧无）
    #     判据是 `target is None`（同层无目标），不是 n_fresh（全屏含上层怪）。
    fsm, _box, _d, p = new_fsm()
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.DWELLING
    fsm.patrol.dwell_until = time.perf_counter() + 99.0     # 上限给足，只考秒切
    idx0 = fsm.patrol.idx
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid, target=None))
    ck(ph is PatrolPhase.DWELLING and fsm.patrol.idx == idx0,
       "空台第一帧只起表，不立刻切", (ph, fsm.patrol.idx))
    time.sleep(0.05)
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid, target=None))
    ck(ph is PatrolPhase.OBSERVE and fsm.patrol.idx == idx0 + 1,
       "视野连续无怪 ≥ empty_sec → 立刻换站（不等 8 秒）", (ph, fsm.patrol.idx))

    # ---- 3. 看得见怪：不秒切；到 dwell_max 才兜底换站
    fsm, _box, _d, p = new_fsm(dwell_max=0.06)
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.DWELLING
    fsm.patrol.dwell_until = time.perf_counter() + 99.0
    _live = _tgt(is_in_attack_range=False, distance=300, center=(1000, 400))
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid,
                                    target=_live))
    ck(ph is PatrolPhase.DWELLING and fsm.patrol.idx == 0,
       "有怪且没到上限 → 留在原地打（不换站）", (ph, fsm.patrol.idx))
    fsm.patrol.dwell_until = time.perf_counter() + 0.06
    time.sleep(0.10)
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid,
                                    target=_live))
    ck(ph is PatrolPhase.OBSERVE and fsm.patrol.idx == 1,
       "有怪但到了 dwell_max → 强制换站（防卡角怪拖死）", (ph, fsm.patrol.idx))

    # ---- 4. 窄台（< sweep_min_w）不扫远端，直接回中心
    fsm, _box, _d, p = new_fsm(sweep_min_w=99999.0)
    fsm.pos_getter = lambda pp=p: (pp.x_now(), pp.y_now())
    p.x = -150.0
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.ARRIVED
    fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    ck(fsm.patrol._sweep_x is not None and abs(fsm.patrol._sweep_x) < 1.0,
       "窄台不扫远端，_sweep_x 直接指向中心", fsm.patrol._sweep_x)

    # ---- 5. 只有一站：端到端往返扫（2026-12-03 用户实测「周围没怪了站着干等」）
    #    原来「只有一站」直接 _begin_dwell() 死等 —— 视野外的怪永远看不见，平台长了
    #    就自始至终站在中间。现在在平台两端之间往返扫，每 tick 只走 sweep_step。
    fsm, _box, _d, p = new_fsm(platforms=[pid])
    fsm._cfg.setdefault("skills", {})["active"] = "melee"
    edge = fsm.patrol._edge_now()
    fsm.pos_getter = lambda pp=p: (pp.x_now(), pp.y_now())
    p.x = -420.0
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.ARRIVED
    fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))      # ARRIVED→站位
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    ck(ph is PatrolPhase.POSITIONING and fsm.patrol._sweep_dir == 1,
       "只有一站：不再直接驻留，先朝远端扫（站左端 → 方向 +1）",
       (ph, fsm.patrol._sweep_dir))
    for _ in range(80):
        if fsm.patrol._sweep_dir == -1:
            break
        fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    ck(fsm.patrol._sweep_dir == -1 and p.x > 500.0 - edge - 40.0,
       "走到右端(≈%.0f) → 掉头扫回左边（往返，不是只走一趟）" % (500.0 - edge),
       (fsm.patrol._sweep_dir, round(p.x, 1)))
    ck(fsm.patrol.idx == 0, "只有一站：全程不换站（idx 恒 0，不秒切回自己）",
       fsm.patrol.idx)

    # 驻留中同层空了 → 转扫屏（node 拿不到的降级路径也不会死等）
    fsm.patrol.phase = PatrolPhase.DWELLING
    fsm.patrol._empty_since = time.perf_counter() - 1.0
    ph = fsm.patrol.tick(WorldState(player_found=True, platform_id=pid, target=None))
    ck(ph is PatrolPhase.POSITIONING, "单站驻留中同层空台 → 转扫屏（不死等）", ph)

    # 判据是「同层有没有目标」而不是「全屏有几只新鲜怪」：上层平台有怪不算数。
    # （WorldState.n_fresh 这个全屏计数已经在 2026-12-03 去掉，见 _no_same_floor_target）

    # ---- 6. 多站 + 远端没怪：不横穿回中心，直接换站
    fsm, _box, _d, p = new_fsm()
    fsm.pos_getter = lambda pp=p: (pp.x_now(), pp.y_now())
    p.x = -420.0
    fsm.patrol.cur = pid
    fsm.patrol.phase = PatrolPhase.ARRIVED
    fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    fsm.patrol._empty_since = time.perf_counter() - 1.0       # 假装已经空了 1s
    for _ in range(80):
        if fsm.patrol.phase is not PatrolPhase.POSITIONING:
            break
        fsm.patrol.tick(WorldState(player_found=True, platform_id=pid))
    ck(fsm.patrol.idx == 1, "远端空台 → 直接换站", fsm.patrol.idx)
    ck(abs(p.x) > 200.0, "远端空台 → 不横穿回中心（人留在远端侧）", p.x)

    # ---- 7. 安全边距 = 当前技能前向射程（2026-12-03 用户：短平台会走到悬崖边）
    #     远端/扫屏的边距直接取技能射程：近战 95 就停 95px，远程 260 就停 260px；
    #     短台被射程吃光可扫段时直接站中间驻留，不贴边晃。
    md2 = SimpleNamespace(mapid=999003,
                          footholds=[{"id": 1, "x1": -200, "y1": 400, "x2": 200, "y2": 400,
                                      "prev": 0, "next": 0}],
                          ladders=[])
    pg2 = PlatformGraph(md2, cfg)
    tg2 = TopologyGraph(pg2, cfg)
    pid2 = pg2.platforms[0].id

    fsm, _box, _d, p = new_fsm()
    fsm._cfg.setdefault("skills", {})["active"] = "ranged"
    edge_r = fsm.patrol._edge_now()
    ck(edge_r >= 200.0,
       "远程技能的前向射程进了边距（edge=射程 %.0f），不是死数 40" % edge_r,
       edge_r)

    fsm2, _box2, _d2, p2v = _mk_fsm(topo=tg2, patrol={
        "platforms": [pid2], "sweep_min_w": 320.0, "sweep_edge": 40.0,
        "sweep_tol": 18.0, "sweep_step": 150.0, "empty_sec": 0.02, "dwell_max": 0.05})
    fsm2._cfg.setdefault("skills", {})["active"] = "ranged"
    fsm2.pos_getter = lambda pp=p2v: (pp.x_now(), pp.y_now())
    p2v.x = 0.0
    fsm2.patrol.cur = pid2
    fsm2.patrol.phase = PatrolPhase.ARRIVED
    fsm2.patrol.tick(WorldState(player_found=True, platform_id=pid2))
    ph = fsm2.patrol.tick(WorldState(player_found=True, platform_id=pid2))
    ck(ph is PatrolPhase.DWELLING and abs(p2v.x) <= 25.0,
       "远程(前 %.0f) + 400 宽短台：可扫段被射程吃光 → 站中间驻留，不贴悬崖"
       % round(edge_r), (ph, round(p2v.x, 1)))

    fsm3, _box3, _d3, p3v = _mk_fsm(topo=tg2, patrol={
        "platforms": [pid2, pid2 + 1], "sweep_min_w": 320.0, "sweep_edge": 40.0,
        "sweep_tol": 18.0, "sweep_step": 150.0, "empty_sec": 0.02, "dwell_max": 0.05})
    fsm3._cfg.setdefault("skills", {})["active"] = "ranged"
    fsm3.pos_getter = lambda pp=p3v: (pp.x_now(), pp.y_now())
    p3v.x = -150.0
    fsm3.patrol.cur = pid2
    fsm3.patrol.phase = PatrolPhase.ARRIVED
    fsm3.patrol.tick(WorldState(player_found=True, platform_id=pid2))
    fsm3.patrol.tick(WorldState(player_found=True, platform_id=pid2))
    ck(fsm3.patrol._sweep_x is not None and abs(fsm3.patrol._sweep_x) < 1.0,
       "多站 + 同一个短台：远端直接指中心（hi-lo<=tol 的保护没丢）",
       fsm3.patrol._sweep_x)

    # ---- 8. 扫屏走位的中断闸门（2026-12-03 用户：「身边有怪不打、反而越走越远」）
    #     09:35:20 同层刚好没怪 → 进巡逻往 +980 扫屏，walk_to_x **阻塞走完 150px
    #     （1.52s）**；挂的 can_hit 只认盒内/转身盒，框外同层怪拦不住它 →
    #     `09:35:21 选1(近435 在左)` 那只，人一路往右拖到 561px 才回头。
    fsm, box, _d, p = new_fsm(platforms=[pid])
    fsm._cfg.setdefault("skills", {})["active"] = "melee"
    fsm.pos_getter = lambda pp=p: (pp.x_now(), pp.y_now())
    fsm.platform_of = lambda _ws: pid
    fsm.platform_bounds = lambda _p: (-500.0, 500.0)
    pit = fsm.patrol
    fsm.interrupt_check = lambda: False          # 盒内闸门不参与，只看新增那条
    ck(pit._walk_interrupt() is False,
       "扫屏中断：没有快照 → 不打断（照常扫屏，不会原地抖）")

    def _mk_ws(tgt, px: float = 700.0, wx: float = 0.0):
        return WorldState(now=time.perf_counter(), player_xy=(px, 400.0),
                          world_pos=(wx, 400.0), platform_id=pid, facing=1,
                          target=tgt, player_found=True)

    # 同层、框外：人物世界 x=0 / 画面 x=700，怪画面 center=400 → 世界 x=-300（身后）
    # 脚底 428 ≈ 人物脚底 427.5 → 同层
    box["ws"] = _mk_ws(_tgt(is_in_attack_range=False, needs_turn=False,
                            distance=300, center=(400, 400),
                            bbox=(380, 388, 40, 40),
                            relative_direction="left"))
    pit._appr_next = 0.0
    ck(pit._walk_interrupt() is True,
       "扫屏中断：同层框外的怪 → 立刻松手回头（旧行为要走完 150px）")
    pit._appr_next = 0.0
    box["ws"] = _mk_ws(_tgt(is_in_attack_range=False, needs_turn=False,
                            distance=300, center=(400, 335),
                            bbox=(380, 323, 40, 40),      # 脚底 363，比人物高 64.5
                            relative_direction="left"))
    ck(pit._walk_interrupt() is False,
       "扫屏中断：上层平台的怪不打断（04 §8 跨层不追，别为它停下扫屏）")

    # 两条扫屏路径都得挂上这个闸门（多站 _positioning 原来一个 interrupt 都没传）
    seen: Dict[str, object] = {}

    def _rec(tx, getter=None, **kw):
        seen["interrupt"] = kw.get("interrupt")
        return False

    fsm.motion.walk_to_x = _rec
    p.x = -400.0
    pit.cur = pid
    pit.phase = PatrolPhase.ARRIVED
    pit._sweep_dir = None
    box["ws"] = _mk_ws(None)                      # 同层没怪，纯扫屏
    pit.tick(box["ws"])
    pit.tick(box["ws"])
    ck(callable(seen.get("interrupt")),
       "单站往返扫的 walk_to_x 挂了中断闸门", seen)

    fsmM, boxM, _dM, pM = new_fsm()               # 两站 → 走 _positioning 那条
    fsmM._cfg.setdefault("skills", {})["active"] = "melee"
    fsmM.pos_getter = lambda pp=pM: (pp.x_now(), pp.y_now())
    seen.clear()
    fsmM.motion.walk_to_x = _rec
    pM.x = -400.0
    fsmM.patrol.cur = pid
    fsmM.patrol.phase = PatrolPhase.ARRIVED
    fsmM.patrol._sweep_leg = 0
    fsmM.patrol._sweep_x = None
    boxM["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 400.0),
                            world_pos=(0.0, 400.0), platform_id=pid,
                            target=None, player_found=True)
    fsmM.patrol.tick(boxM["ws"])
    fsmM.patrol.tick(boxM["ws"])
    ck(callable(seen.get("interrupt")),
       "多站远端扫的 walk_to_x 也挂了闸门（旧代码一个 interrupt 都没传）", seen)


# --------------------------------------------------------------------------- 入口
def _test_pause_gate(ck) -> None:
    """F10 暂停闸门的下半截：按键出口那一层（用户 2026-12-02 要热键）。

    engine.tick 的早退只挡"状态机推进"，挡不住 tick 之外的按键路径，所以
    InputDriver 还有一道闸。这两层任意一层被改坏，都会出现"说暂停了还在动"。
    """
    from core.input_driver import InputDriver
    import threading
    d = InputDriver.__new__(InputDriver)
    sent = []
    d.verified = True
    d.paused = False
    d._held = set()
    # `_write()` 里要拿 `self._lock`，而 `__new__` 绕过了 `__init__`。
    # 原来这里漏了它，_test_pause_gate 一进来就 AttributeError，后面所有
    # 段（巡逻/换层/下绳）都跑不到 —— 2026-12-10 补齐。
    d._lock = threading.Lock()
    d.random_delay_ms = 0
    # `__new__` 同样绕过 2026-12-12 加的第二层闸门字段（测谎接管）。
    d.override_active = False
    d._blocked = {}
    d._ser = SimpleNamespace(write=lambda b: sent.append(b), flush=lambda: None)
    d.log = lambda m: None

    d._send("KD 4")
    ck(sent == [b"KD 4\n"], "未暂停时按键正常发出", sent)
    sent.clear()
    d.paused = True
    d._send("KD 4")
    d._send("PRESS 4 50")
    ck(sent == [], "暂停时 KD/PRESS 全部丢掉（一个字节都不发）", sent)
    d._send("RELEASE")
    ck(sent == [b"RELEASE\n"], "RELEASE 穿过闸门（否则按住的键卡死）", sent)

    sent.clear()
    d.paused = False
    d._held = {4}
    d.set_paused(True)
    ck(d._held == set() and any(b"RELEASE" in x for x in sent),
       "进入暂停先松键，不留按下状态", (d._held, sent))

    # 第二层闸门（2026-12-12 用户拍板）：测谎接管只拦普通键，桥接通道放行。
    # 这一层的存在理由是 `ui/hud.py` 内嵌启动的 Bridge 与主控共用同一个 driver ——
    # 拿 `paused` 当接管开关会把 Bridge 的控鼠 MM 和确认框 ESC 一起拦死。
    sent.clear()
    d.paused = False
    d.set_override(True)
    ck(any(b"RELEASE" in x for x in sent), "进入测谎接管也先松键", sent)
    sent.clear()
    d._send("KD 4")
    d._send_raw("MM 5 0")
    ck(sent == [], "测谎接管期间普通键与普通 MM 全拦", sent)
    d._send_raw("MM 5 0", override=True)
    d._send("PRESS 41 50", override=True)
    ck(len(sent) == 2, "测谎接管期间 override 通道放行（桥接控鼠/ESC）", sent)
    sent.clear()
    d.paused = True
    d._send_raw("MM 5 0", override=True)
    ck(sent == [], "急停优先于接管：paused 期间 override 也一样拦", sent)
    d.paused = False
    d.set_override(False)
    sent.clear()

    # 走位是阻塞的：光靠 tick 早退，按了暂停它还会等一个永远到不了的坐标，
    # 最长空转到 walk timeout 才松手（用户看到「说暂停了还在走」）。所以暂停
    # 必须并进 FSM 已有的 interrupt 通道。
    fsm, _box, fd, _pp = _mk_fsm()
    fd.paused = True
    t0 = time.perf_counter()
    ok = fsm.motion.walk_to_x(800.0, get_player_x=lambda: 100.0,
                              interrupt=fsm.interrupt_check, timeout_sec=5.0)
    el = time.perf_counter() - t0
    ck(not ok and el < 0.5 and not fd.held,
       "暂停时走位立刻中断并松键，不等超时", (ok, round(el, 3), fd.held))



def _test_pull_close(ck: Check) -> None:
    """2026-12-16：贴脸/重叠拉距 + 换向死区。

    贴脸（|ax-px| < min_attack_gap）时松键往背离怪一侧退到 min_attack_pull，
    平台边退无可退时照常原地打；按住时的换向死区避免 1~2px 锚点抖动翻向。
    """
    print("\n§5.4 贴脸拉距 + 换向死区（2026-12-16）")
    from core.combat import WorldState
    f, box, d, _p = _mk_fsm()
    f.log = lambda s: None
    f.lock_facing = lambda want, sec: None
    f.state = BotState.ATTACKING
    f.topo = SimpleNamespace(_by_id={5: SimpleNamespace(x_min=0.0, x_max=966.0)})
    f.mode = "platform"
    f.anchor = None
    walks = []
    f.motion.walk_to_x = lambda tx, *a, **kw: (walks.append(tx), True)[1]
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                           world_pos=(500.0, 400.0), platform_id=5, facing=1,
                           target=_tgt(is_in_attack_range=True, anchor=(820, 440),
                                       distance=120, relative_direction="right"),
                           player_found=True)
    d.clear()
    f.tick()
    ck(f._atk_down is True, "前置：正常间距（120px）起手按住攻击键", f._atk_down)

    # 贴脸：anchor 与 person x 仅差 5px（< min_attack_dist 22）→ 松键后退到 40px
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                           world_pos=(500.0, 400.0), platform_id=5, facing=1,
                           target=_tgt(is_in_attack_range=True, anchor=(705, 440),
                                       distance=5, relative_direction="right"),
                           player_found=True)
    d.clear()
    walks.clear()
    f.tick()
    ck(f._atk_down is False and ("up", "ctrl") in d.seq(),
       "贴脸（5px < 22）→ 松攻击键拉距", d.seq()[:4])
    ck(len(walks) == 1 and abs(walks[0] - 465.0) < 0.1,
       "往背离怪一侧退到 40px（世界坐标 505-40=465）", walks)

    # 冷却期内且已松键：让出这一拍（不重复走位）
    walks.clear()
    ck(f._try_pull_close(box["ws"], box["ws"].target, time.perf_counter()) is True,
       "拉距冷却期内未按住 → 让出这一拍避免贴脸空挥")
    ck(walks == [], "冷却期内不重复发起走位", walks)

    # 退无可退：窄台 200 宽、人在左侧贴边处，夹进安全区仍够不到 gap → 原地打
    f2, box2, d2, _p2 = _mk_fsm()
    f2.log = lambda s: None
    f2.lock_facing = lambda want, sec: None
    f2.state = BotState.ATTACKING
    f2.topo = SimpleNamespace(_by_id={5: SimpleNamespace(x_min=0.0, x_max=200.0)})
    f2.mode = "platform"
    f2.anchor = None
    walks2 = []
    f2.motion.walk_to_x = lambda tx, *a, **kw: (walks2.append(tx), True)[1]
    ws_edge = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                         world_pos=(70.0, 400.0), platform_id=5, facing=1,
                         target=_tgt(is_in_attack_range=True, anchor=(705, 440),
                                     distance=5, relative_direction="right"),
                         player_found=True)
    box2["ws"] = ws_edge
    d2.clear()
    f2.tick()
    ck(f2._atk_down is True and ("down", "ctrl") in d2.seq(),
       "窄台贴边退无可退 → 不松键、照常原地打", d2.seq()[:4])
    ck(walks2 == [], "退无可退不发起后撤走位", walks2)

    # 技能内沿盲区：百裂拳 inner_x=20 → 拉距阈值 24（inner+4 > min_attack_dist 22）
    f3, _b3, _d3, _p3 = _mk_fsm()
    f3._cfg["skills"] = dict(f3._cfg.get("skills") or {})
    f3._cfg["skills"]["active"] = "5001001"
    ck(abs(f3.min_attack_gap() - 24.0) < 0.01,
       "百裂拳内沿盲区 20px → 拉距阈值 inner+4=24px", f3.min_attack_gap())

    # 换向死区：按住时锚点跨过 px 但仍在 ±12px 内 → 不松键换向
    f4, box4, d4, _p4 = _mk_fsm()
    f4.log = lambda s: None
    f4.lock_facing = lambda want, sec: None
    f4.state = BotState.ATTACKING
    f4.mode = "platform"
    f4.anchor = None
    box4["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                            world_pos=(500.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=True, anchor=(820, 440),
                                        distance=120, relative_direction="right"),
                            player_found=True)
    f4.tick()
    ck(f4._atk_down is True and f4._atk_dir == "right", "起手朝右按住", f4._atk_dir)
    box4["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                            world_pos=(500.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=True, anchor=(705, 440),
                                        distance=5, relative_direction="left"),
                            player_found=True)
    d4.clear()
    f4.tick()
    ck(f4._atk_down is True and f4._atk_dir == "right" and ("up", "ctrl") not in d4.seq(),
       "重叠死区内（跨 px 仅 5px ≤12）→ 不换向、保持按住", (f4._atk_dir, d4.seq()[:3]))
    ck(f4._within_turn_deadzone(box4["ws"], box4["ws"].target) is True,
       "_within_turn_deadzone 判 5px 在死区内")
    box4["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                            world_pos=(500.0, 400.0), facing=1,
                            target=_tgt(is_in_attack_range=True, anchor=(660, 440),
                                        distance=40, relative_direction="left"),
                            player_found=True)
    d4.clear()
    f4.tick()
    ck(f4._atk_down is False and ("up", "ctrl") in d4.seq(),
       "跨 px 超过死区（-40px）→ 正常换向松键等这一刀播完", d4.seq()[:4])


def _test_vis_sure(ck: Check) -> None:
    """2026-12-16：`vis_sure` 带 TTL，发方向键即作废。"""
    print("\n§5.5 视觉确认 vis_sure TTL / 发键作废（2026-12-16）")
    from core.mainview import FacingEngine
    cfg = make_cfg()
    fc = dict(cfg["mainview"]["facing"])
    fc["visual_sure_ttl"] = 1.0
    fc["visual_guard_sec"] = 0.15
    fc["visual_stable"] = 2
    fc["visual_min_score"] = 0.6
    fe = FacingEngine(fc)
    fe.note_visual("left", 0.9, now=10.0)
    fe.note_visual("left", 0.9, now=10.01)
    ck(fe.vis_sure == "left", "连续 2 批 left → vis_sure=left", fe.vis_sure)
    ck(fe.vis_sure_at(10.5) == "left", "1.0s 内未过期仍返回 left")
    ck(fe.vis_sure_at(11.5) is None and fe.vis_sure is None,
       "超过 TTL 1.0s → 自动归 None（旧方向不再堵死纠偏门）", fe.vis_sure)

    fe2 = FacingEngine(fc)
    fe2.note_visual("left", 0.9, now=10.0)
    fe2.note_visual("left", 0.9, now=10.01)
    ck(fe2.vis_sure == "left", "重设 vis_sure=left", fe2.vis_sure)
    fe2.note_face("left", 0.03)
    ck(fe2.vis_sure is None, "note_face 真发方向键 → 旧视觉确认作废", fe2.vis_sure)

    fe3 = FacingEngine(fc)
    fe3.note_visual("left", 0.9, now=10.0)
    fe3.note_visual("left", 0.9, now=10.01)
    ck(fe3.vis_sure == "left", "重设 vis_sure=left", fe3.vis_sure)
    fe3.cmd_facing = "right"
    fe3.note_dir(-1)
    ck(fe3.vis_sure is None, "note_dir 真正换向 → 旧视觉确认作废", fe3.vis_sure)


def _test_swing_busy(ck: Check) -> None:
    """2026-12-16：松键记完整剩余硬直（不截断到 0.20s），后摇期不发键。"""
    print("\n§5.6 松键后摇记录完整剩余硬直（2026-12-16）")
    from core.combat import WorldState
    f, box, d, _p = _mk_fsm()
    f.log = lambda s: None
    f.lock_facing = lambda want, sec: None
    f.state = BotState.ATTACKING
    f.mode = "platform"
    f.anchor = None
    box["ws"] = WorldState(now=time.perf_counter(), player_xy=(700.0, 398.0),
                           world_pos=(500.0, 400.0), facing=1,
                           target=_tgt(is_in_attack_range=True, anchor=(820, 440),
                                       distance=120, relative_direction="right"),
                           player_found=True)
    f.tick()
    ck(f._atk_down is True, "前置：起手按住攻击键", f._atk_down)
    # 模拟已按住 0.05s（完整一刀 0.75s → 还剩约 0.70s，旧代码截成 0.20s）
    f._atk_t0 = time.perf_counter() - 0.05
    t0 = time.perf_counter()
    f._release_attack("测试")
    gap = f._swing_busy_until - t0
    ck(gap > 0.55,
       "松键后 _swing_busy_until ≈ now + 剩余硬直（%.2fs，不被截成 0.20s）" % gap,
       round(gap, 3))
    # 后摇期内即使 attack_cd 被清，起手也不得发 face/attack（防方向键被吞）
    f.attack_cd_until = 0.0
    d.clear()
    f.tick()
    ck(d.seq() == [], "后摇未结束（busy_until 未到）→ 起手不发任何键", d.seq())


def selftest() -> int:
    ck = Check()
    print("=" * 62)
    print("L4 战斗层自测（假驱动 + 假人，不发任何真实按键）")
    print("=" * 62)
    _test_walk(ck)
    _test_jump(ck)
    _test_down_jump(ck)
    _test_climb(ck)
    _test_states(ck)
    _test_hold(ck)
    _test_topo_backfill(ck)
    _test_pause_gate(ck)
    _test_walk_speed(ck)
    _test_replan(ck)
    _test_stuck(ck)
    _test_penalty(ck)
    _test_patrol(ck)
    _test_sweep_dwell(ck)
    _test_spawn_filter(ck)
    _test_potion(ck)
    _test_rapid(ck)
    _test_patrol_align(ck)
    _test_no_floor_target(ck)
    _test_walk_gate(ck)
    _test_edge_net(ck)
    _test_approach_inset(ck)
    _test_pull_close(ck)
    _test_vis_sure(ck)
    _test_swing_busy(ck)
    return ck.report()


def _test_spawn_filter(ck: Check) -> None:
    """2026-12-13：静态刷怪点 → 选站过滤 / 驻留分档；扫屏途中空台直接收手。

    只读诊断 101030404 的实测：`life` 33 条全 `type=m`、`fh` 命中 33/33、
    24 个平台里只有 6 个有刷怪点（P1/P11/P12/P13/P14/P21）。
    取数据的范围按用户授权钉死：只给「值不值得停」和「驻留多久」用，
    不参与找怪/瞄准/寻路 —— 所以这里也只测这两件事 + 可选的扫屏收缩。
    """
    print("\n§7 静态刷怪点 → 选站 / 驻留分档 / 扫屏途中收手（2026-12-13）")
    from core.platformgraph import PlatformGraph
    from core.topology import TopologyGraph

    def mk_md(spawns, fhs=None):
        md = SimpleNamespace(
            mapid=999003,
            footholds=fhs or [
                {"id": 11, "x1": -500, "y1": 400, "x2": -300, "y2": 400,
                 "prev": 0, "next": 0},
                {"id": 12, "x1": -100, "y1": 400, "x2": 100, "y2": 400,
                 "prev": 0, "next": 0},
                {"id": 13, "x1": 300, "y1": 400, "x2": 500, "y2": 400,
                 "prev": 0, "next": 0},
            ],
            ladders=[])
        md.mob_spawns = lambda: spawns
        return md

    # 9 点挂 fh=12（高产）、1 点挂 fh=11（低产）、fh=13 一个点都没有
    spawns = ([{"id": 1, "fh": 12, "x": -20 + 4 * i, "y": 400, "cy": 400,
                "rx0": -60.0, "rx1": 60.0} for i in range(9)]
              + [{"id": 1, "fh": 11, "x": -450, "y": 400, "cy": 400,
                  "rx0": -480.0, "rx1": -420.0}])
    cfg = make_cfg()
    pg = PlatformGraph(mk_md(spawns), cfg)
    tg = TopologyGraph(pg, cfg)
    by_fh = {}
    for p in pg.platforms:
        for fid in p.foothold_ids:
            by_fh[fid] = p
    hi_p, lo_p, zero_p = by_fh.get(12), by_fh.get(11), by_fh.get(13)
    ck(hi_p is not None and hi_p.spawn_count == 9,
       "fh 命中 → 高产台 spawn_count=9", getattr(hi_p, "spawn_count", None))
    ck(lo_p is not None and lo_p.spawn_count == 1,
       "fh 命中 → 低产台 spawn_count=1", getattr(lo_p, "spawn_count", None))
    ck(zero_p is not None and zero_p.spawn_count == 0,
       "没挂刷怪点的台 spawn_count=0", getattr(zero_p, "spawn_count", None))
    ck(hi_p.spawn_x_range is not None and hi_p.spawn_x_range[0] >= hi_p.x_min
       and hi_p.spawn_x_range[1] <= hi_p.x_max,
       "spawn_x_range 夹在台面内", getattr(hi_p, "spawn_x_range", None))

    # 选站过滤：only_spawns=True 只留有刷怪点的台；没数据时回退全平台
    only = pg.patrol_platform_ids(only_spawns=True)
    ck(len(only) == 2 and zero_p.id not in only,
       "full_skip_empty → 24 台变「有刷怪点的台」，0 点台被剔", only)
    ck(len(pg.patrol_platform_ids(only_spawns=False)) == len(pg.platforms),
       "开关关闭 → 全平台一个不少", len(pg.platforms))
    pg_empty = PlatformGraph(mk_md([]), cfg)
    ck(len(pg_empty.patrol_platform_ids(only_spawns=True)) == len(pg_empty.platforms),
       "整图没刷怪点数据 → 回退全平台（不会站着发呆）",
       len(pg_empty.patrol_platform_ids(only_spawns=True)))

    # 驻留分档：9 点 → high(12)、1 点 → low(6)、0 点 → dwell_max 不动
    fsm, _b, _d, _p = _mk_fsm(topo=tg, patrol={"dwell_max": 8.0})
    ck(abs(fsm.patrol._dwell_secs_for(hi_p.id) - 12.0) < 1e-6,
       "9 点台 → 驻留 12s", fsm.patrol._dwell_secs_for(hi_p.id))
    ck(abs(fsm.patrol._dwell_secs_for(lo_p.id) - 6.0) < 1e-6,
       "1 点台 → 驻留 6s", fsm.patrol._dwell_secs_for(lo_p.id))
    ck(abs(fsm.patrol._dwell_secs_for(zero_p.id) - 8.0) < 1e-6,
       "0 点台 → 用 dwell_max（可能是整图没 life，不瞎猜低产）",
       fsm.patrol._dwell_secs_for(zero_p.id))
    ck(abs(fsm.patrol._dwell_secs_for(None) - 8.0) < 1e-6,
       "定不到位 → 用 dwell_max", fsm.patrol._dwell_secs_for(None))

    # 扫屏途中连续空台 → 半途收手换台（实机「走到边缘又折返」的修法）
    wide_fh = [{"id": 21, "x1": -500, "y1": 400, "x2": 500, "y2": 400,
                "prev": 0, "next": 0}]
    md = SimpleNamespace(mapid=999004, footholds=wide_fh, ladders=[])
    md.mob_spawns = lambda: []
    pg2 = PlatformGraph(md, cfg)
    tg2 = TopologyGraph(pg2, cfg)
    pid = pg2.platforms[0].id
    fsm2, _b2, _d2, p2 = _mk_fsm(topo=tg2, patrol={
        "platforms": [pid, pid + 1], "sweep_min_w": 320.0, "sweep_edge": 40.0,
        "sweep_tol": 18.0, "sweep_step": 150.0, "empty_sec": 0.02,
        "dwell_max": 30.0})
    logs: List[str] = []
    fsm2.patrol.log = logs.append
    fsm2.pos_getter = lambda pp=p2: (pp.x_now(), pp.y_now())
    p2.x = -420.0
    fsm2.patrol.cur = pid
    fsm2.patrol.phase = PatrolPhase.ARRIVED
    fsm2.patrol.tick(WorldState(player_found=True, platform_id=pid, target=None))
    idx0 = fsm2.patrol.idx
    for _ in range(120):
        if fsm2.patrol.idx != idx0:
            break
        time.sleep(0.01)
        fsm2.patrol.tick(WorldState(player_found=True, platform_id=pid, target=None))
    ck(fsm2.patrol.idx == idx0 + 1 and fsm2.patrol._sweep_leg == 0,
       "一路空台 → 走不到远端就换台（`_sweep_leg` 仍是 0）",
       (fsm2.patrol.idx, fsm2.patrol._sweep_leg, round(p2.x, 1)))
    ck(any("扫屏途中" in m for m in logs),
       "换台原因写明「扫屏途中连续 …s 无同层目标」", logs[-1:])


def _test_patrol_align(ck: Check) -> None:
    """起点对齐（2026-12-12）：full 模式 stops[0] 恒为最顶层，从底层启动会先
    跨半张图奔顶层、路上不打怪。改成第一拍把环旋转到当前平台。"""
    print("\n§4.2 巡逻起点对齐 + DOWN_JUMP 改道开关")
    logs: List[str] = []

    class _Ov:
        def __init__(self, ys):
            self.ys = ys

        def platform_node(self, pid):
            y = self.ys.get(int(pid))
            return None if y is None else SimpleNamespace(y=float(y))

        def _should_approach(self, ws):
            return False

    ys = {1: 100.0, 2: 200.0, 3: 300.0, 4: 400.0, 5: 310.0}
    f = PlatformPatrolFSM(_Ov(ys), None, {"patrol": {"platforms": [1, 2, 3, 4]}},
                          log=logs.append)
    ck(f.stops == [1, 2, 3, 4], "初始站点保持原序（按 y 从上到下）", f.stops)
    ck(f.down_rope_always is False, "DOWN_JUMP 默认不再「有绳就改走绳」")
    f._align_start(3)
    ck(f.stops == [3, 4, 1, 2], "第一拍对齐到 P3：环旋转、先后关系不变", f.stops)
    ck(any("起点对齐 P3" in s for s in logs), "对齐打一行日志", logs)
    f._align_start(1)
    ck(f.stops == [3, 4, 1, 2], "只对齐一次，之后再调用不改序", f.stops)

    f2 = PlatformPatrolFSM(_Ov(ys), None,
                           {"patrol": {"platforms": [1, 2, 3, 4],
                                       "down_rope_always": True}},
                           log=logs.append)
    ck(f2.down_rope_always is True, "down_rope_always=true 能退回旧的「见绳就绕」")

    f3 = PlatformPatrolFSM(_Ov(ys), None, {"patrol": {"platforms": [1, 2, 3, 4]}},
                           log=logs.append)
    f3._align_start(9)
    ck(f3.stops == [1, 2, 3, 4], "当前平台查不到节点 → 不对齐（退回直奔 stops[0]）",
       f3.stops)

    f4 = PlatformPatrolFSM(_Ov(ys), None, {"patrol": {"platforms": [1, 2, 3, 4]}},
                           log=logs.append)
    f4._align_start(5)
    ck(f4.stops == [3, 4, 1, 2], "当前平台不在站点里 → 按 y 找最近的站（P3）", f4.stops)


def _test_edge_net(ck: Check) -> None:
    """§8 路网与助跑（2026-12-13）：bad_edges 并集 / run_delay 双源 / 落差自适应 / 走位归因。"""
    print("\n§8 路网与助跑：bad_edges 并集 / run_delay / 落差自适应 drop_min / [走位] 归因")
    from core import config as C

    # 1) bad_edges 是黑名单，合并时必须取并集。默认表里新加 [12,10]/[5,8] 后，
    #    一份只有 [[5,27]] 的旧 config.json 会把它们整段盖掉 —— 和 empty_sec 那次
    #    「默认值被配置文件默默覆盖」是同一类坑，所以这里钉死合并语义。
    mg = C._deep_merge({"ae": {"bad_edges": [[1, 2]]}},
                       {"ae": {"bad_edges": [[1, 2], [3, 4]]}})
    ck(mg["ae"]["bad_edges"] == [[1, 2], [3, 4]],
       "bad_edges 取并集（默认表新条目不会被旧配置盖掉）", mg["ae"]["bad_edges"])
    mg2 = C._deep_merge({"ae": {"bad_edges": [[1, 2]]}}, {"ae": {"bad_edges": []}})
    ck(mg2["ae"]["bad_edges"] == [[1, 2]],
       "配置里写空 list 也删不掉（黑名单只增不减，要删只能改默认表）",
       mg2["ae"]["bad_edges"])
    ck([12, 10] in C.DEFAULTS["action_edges"]["bad_edges"]
       and [5, 8] in C.DEFAULTS["action_edges"]["bad_edges"],
       "默认表已含 [12,10]（落差 12.9px < 一格）与 [5,8]（需横移 60.5px）")
    ck([5, 27] in C.DEFAULTS["action_edges"]["bad_edges"], "历史条目 [5,27] 仍保留")

    # 2) run_delay 是**双源**（config 默认表 + motion.c_jump 兜底），必须同值。
    #    20ms 等于原地干跳（20ms × 70px/s ≈ 1.4px），是 P5→P8「横移 -0」的直接原因。
    ck(abs(float(C.DEFAULTS["combat"]["jump"]["run_delay"]) - 0.12) < 1e-9,
       "config 默认 run_delay = 0.12（约 8px 助跑）",
       C.DEFAULTS["combat"]["jump"]["run_delay"])
    mj = MotionController(FakeDriver(), make_cfg())
    ck(abs(float(mj.c_jump["run_delay"]) - 0.12) < 1e-9,
       "motion.c_jump 兜底与之同值（双源同步，不再 0.02 vs 0.12）",
       mj.c_jump.get("run_delay"))

    # 3) 落差自适应 drop_min：全局 40 对落差 33.5px 的边（P6→P7 实测掉 28px）是
    #    构造性必失败 —— 同一份 28px 落差，不传就失败、传 23 就成功。
    #    直接打 `_verify_drop` 而不是整段 down_jump：FakePlayer 在按 Down 的那 20ms
    #    里还会按 climb_speed 往下走 ~18px，凑上 28px 就够 40 了，验不出区别。
    cfg = make_cfg(down_jump={"hold_down": 0.02, "hold_alt": 0.03, "gap": 0.01,
                              "drop_min": 40, "timeout": 0.6})
    it = iter([400.0, 428.0])
    ok_bad = MotionController(FakeDriver(), cfg)._verify_drop(
        lambda: next(it, 428.0), 400.0, 40.0, 0.4)
    ck(not ok_bad, "同一份 28px 落差配全局 drop_min=40 → 判失败（现网那条边的真实形态）")

    it2 = iter([400.0, 428.0])
    logs: list = []
    dmin = min(40.0, max(8.0, 33.5 * 0.7))
    ok2 = MotionController(FakeDriver(), cfg, log=logs.append)._verify_drop(
        lambda: next(it2, 428.0), 400.0, dmin, 0.4)
    ck(ok2, "同一落差 28px 传 drop_min=%.0f → 判成功" % dmin)
    ck(bool(logs) and "需 %.0f" % dmin in logs[-1],
       "日志打的是按边算的 %.0f，不再是全局 40" % dmin, logs[-1:])
    ck(abs(dmin - 23.45) < 0.01, "公式 min(40, max(8, 落差×0.7)) 对 33.5px 得 23.45")

    # 4) [走位] 归因（只读）：距怪多远 + 同一目标第几次被打断。
    #    `_walk_diag` 只依赖 snapshot / _walk_tid / _walk_n，可以脱离整个引擎单测。
    from types import SimpleNamespace as NS

    def mk_wd(tid, dist):
        host = NS()
        host.snapshot = lambda: WorldState(
            target=NS(track_id=tid, distance=dist, is_fresh_for_attack=True))
        host._walk_tid = None
        host._walk_n = 0
        return CombatFSM._walk_diag.__get__(host, type(host))

    wd = mk_wd(77, 412.0)
    s1 = wd("让行中断")
    ck("距怪+412" in s1 and "同一目标第" not in s1,
       "首次让行中断 → 只带距怪，不写「第 N 次」", s1)
    s2 = wd("让行中断")
    ck("同一目标第2次" in s2, "同一只怪再被打断 → 同一目标第2次", s2)
    s3 = wd("超时3.5s")
    ck("距怪+412" in s3 and "同一目标第" not in s3,
       "超时不是让行 → 只带距怪，不动计数", s3)
    wd2 = mk_wd(88, 250.0)
    s4 = wd2("让行中断")
    ck("距怪+250" in s4 and "同一目标第" not in s4,
       "换了一只怪 → 计数重置为第 1 次（不打印）", s4)
    host0 = NS()
    host0.snapshot = lambda: WorldState(target=None)
    host0._walk_tid = None
    host0._walk_n = 0
    wd_empty = CombatFSM._walk_diag.__get__(host0, type(host0))
    ck(wd_empty("让行中断") == "",
       "没有目标时返回空串（不污染日志）", wd_empty("让行中断"))


def _test_approach_inset(ck: Check) -> None:
    """§9 逼近内缩 / 换层禁追 / 抓绳顺序 / 按边助跑 / 扫屏冷却（2026-12-13）。"""
    print("\n§9 逼近内缩 9px（只缩远端）/ 换层禁追 / 横扫优先 / 按边助跑 / 扫屏 2s 冷却")
    import core.combat as CB
    from unittest import mock

    # 1) inset 只缩「远离玩家中心的那一侧」，Y 一律不缩。
    #    真实前盒形状 = [px, px+reach]：玩家 x=100，前盒 100~195（近战 95）。
    ws = WorldState(player_xy=(100.0, 400.0), player_found=True,
                    attack_rect=(100.0, 300.0, 195.0, 500.0),
                    target=_tgt(center=(105, 400)))
    ck(ws.in_box_now() is True and ws.in_box_now(inset=9.0) is True,
       "距 5px 贴身：内缩 9 后仍判盒内（近端不缩，脚下无盲区）")
    ws.target = _tgt(center=(190, 400))
    ck(ws.in_box_now() is True and ws.in_box_now(inset=9.0) is False,
       "距 90px 贴外沿：内缩 9 后出盒（远端确实缩了）")
    ws.target = _tgt(center=(105, 305))
    ck(ws.in_box_now(inset=9.0) is True,
       "y=305 贴盒上沿 300，内缩后仍判盒内（**Y 不缩**）")
    # 窄盒防缩空：40px 宽、inset 30 → 35% 封顶 14（不封顶就是 100~110 的空壳）
    ws2 = WorldState(player_xy=(100.0, 400.0), player_found=True,
                     attack_rect=(100.0, 300.0, 140.0, 500.0),
                     target=_tgt(center=(126, 400)))
    ck(ws2.in_box_now(inset=30.0) is True,
       "窄盒 40px 按 35% 封顶 14（不会被 inset 30 缩成空盒）")

    # 2) 逼近闸门：94px 不再打断、86px 才松手、贴到 3px 也打断；暂停优先。
    fsm, box, d, p = _mk_fsm()
    _box = (100.0, 300.0, 195.0, 500.0)        # 真实前盒：从玩家 x=100 起，宽 95
    box["ws"] = WorldState(player_xy=(100.0, 400.0), player_found=True,
                           attack_rect=_box, target=_tgt(center=(194, 400)))
    ck(box["ws"].can_reach() is True,
       "94px（x=194 贴盒右沿）未内缩时 can_hit 成立 —— 就是原地松手的那个点")
    ck(fsm._approach_interrupt() is False,
       "94px 不再打断逼近走位（内缩 9 → 打断点 86px）")
    box["ws"] = WorldState(player_xy=(100.0, 400.0), player_found=True,
                           attack_rect=_box, target=_tgt(center=(186, 400)))
    ck(fsm._approach_interrupt() is True, "86px 才松手开打（留 9px 余量）")
    box["ws"] = WorldState(player_xy=(100.0, 400.0), player_found=True,
                           attack_rect=_box, target=_tgt(center=(103, 400)))
    ck(fsm._approach_interrupt() is True,
       "距 3px 贴身也打断（旧版两侧对称缩会漏判，走过盲区顶怪）")
    ck(fsm.approach_stop == 72.0, "approach_stop 默认值已提到 72")
    d.paused = True
    ck(fsm._approach_interrupt() is True, "暂停/急停仍立刻打断（不走内缩判据）")
    d.paused = False

    # 3) 按边助跑：need_dist 夹到 [0.02, run_delay]，且 ≥60px 的边保住满额。
    m = MotionController(d, make_cfg())
    with mock.patch("core.motion.time.sleep") as sl:
        m.jump_step("right", wait_land=False)
        base = [c.args[0] for c in sl.call_args_list if c.args]
    with mock.patch("core.motion.time.sleep") as sl:
        m.jump_step("right", wait_land=False, need_dist=13.0)
        short = [c.args[0] for c in sl.call_args_list if c.args]
    with mock.patch("core.motion.time.sleep") as sl:
        m.jump_step("right", wait_land=False, need_dist=60.5)
        far = [c.args[0] for c in sl.call_args_list if c.args]
    ck(0.12 in base, "不传 need_dist → 仍用全局 run_delay 0.12")
    ck(0.02 in short and 0.12 not in short,
       "need_dist=13（P4→P2 那种短边）→ 助跑 0.02s，不再冲过头")
    ck(0.12 in far,
       "need_dist=60.5（P5→P8）→ 保住满额 0.12s（分母 400，不是 700）")

    # 4) 扫屏打断冷却：第 1 级盒内不受冷却；第 2 级远目标 2s 内只打断一次。
    pt = fsm.patrol
    fsm._should_approach = lambda ws: True
    box["ws"] = WorldState(player_xy=(100.0, 400.0), player_found=True,
                           target=_tgt(center=(391, 400)))
    pt._sweep_int_ts = 0.0
    pt._appr_next = 0.0
    first = pt._walk_interrupt()
    pt._appr_next = 0.0
    second = pt._walk_interrupt()
    ck(first is True and second is False,
       "同一次扫屏里 2s 内不再因远目标打断（防刚起步 20px 就掉头）")
    pt._sweep_int_ts = time.perf_counter() - (CB._SWEEP_INT_CD + 1.0)
    pt._appr_next = 0.0
    ck(pt._walk_interrupt() is True, "冷却过去后恢复「同层有目标就回头」")
    pt._sweep_int_ts = time.perf_counter()      # 冷却期内
    fsm.interrupt_check = lambda: True          # 第 1 级：盒内让行
    pt._appr_next = 0.0
    ck(pt._walk_interrupt() is True,
       "冷却期内盒内有怪照样立刻打断（第 1 级闸门不过冷却）")

    # 5) 换层阶段不许被同层远怪拉走；扫屏/驻留仍允许追（12-03 设定保留）。
    fsm2, box2, d2, p2 = _mk_fsm()
    far = WorldState(player_xy=(100.0, 400.0), player_found=True,
                     attack_rect=_box, target=_tgt(center=(400, 400)))
    box2["ws"] = far
    fsm2._should_approach = lambda ws: True
    n0 = fsm2.counters["approaches"]
    fsm2.patrol.phase = PatrolPhase.EXECUTE
    fsm2._t_patrol(far)
    ck(fsm2.counters["approaches"] == n0,
       "换层阶段（EXECUTE）不被同层远怪拉走")
    fsm2.patrol.phase = PatrolPhase.POSITIONING
    fsm2._t_patrol(far)
    ck(fsm2.counters["approaches"] == n0 + 1,
       "扫屏阶段（POSITIONING）仍允许回头追同层怪（12-03 设定保留）")

    # 6) 向上抓绳先横扫、没中才垂直（2026-12-13 顺序反转）。
    calls = []
    mc = MotionController(d, make_cfg())
    mc._diag_grab = lambda *a, **k: (calls.append("diag"), False)[1]
    mc._align_ladder = lambda *a, **k: (calls.append("align"), True)[1]
    mc._grab_ladder = lambda *a, **k: (calls.append("vert"), False)[1]
    mc.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0)
    ck(calls[:2] == ["diag", "align"],
       "向上抓绳先横扫（diag），没中才退回垂直对齐")
    calls.clear()
    mc._grab_ladder_down = lambda *a, **k: (calls.append("down"), False)[1]
    mc.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0, direction="down")
    ck("diag" not in calls,
       "向下抓绳不横扫（绳从台面穿下去，斜跳只会横向漂出去抓空）")

    # 7) 换层路途抓绳也让行（2026-12-13 用户方案）：CLIMB 也接 interrupt，
    #    并且让行/停止打断不记边失败 —— 否则一条好边被路过的怪挂两次就罚边。
    fsm3, _b3, _d3, _p3 = _mk_fsm()
    seen_cl = {}

    def _cl_false(*a, **kw):
        seen_cl.update(kw)
        return False

    fsm3.motion.climb_ladder = _cl_false
    ws3 = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                     world_pos=(100.0, 400.0), player_found=True)
    e3 = PlatformEdge(from_id=1, to_id=2, action="CLIMB_UP", cost=1.0,
                      trigger_x=120.0, target_y=300.0)
    fsm3.motion.last_walk_fail = "让行中断（距怪 40）"
    r3 = fsm3.patrol._run_edge(e3, ws3)
    ck(r3 is None and seen_cl.get("interrupt") is fsm3.interrupt_check,
       "CLIMB_UP 让行中断 → None（重试本段）；interrupt 仍传到 climb_ladder"
       "（只给垂直对齐用，助跑那段不接）", seen_cl)
    fsm3.patrol._retry_n = 0
    fsm3.motion.last_walk_fail = "超时3.5s"
    ck(fsm3.patrol._run_edge(e3, ws3) is False,
       "CLIMB_UP 真走不到（超时）→ False（照常计边失败）")

    # 8) 斜跳助跑的 `walk_to_x` **不接**让行 interrupt（2026-12-13 22:35 实跑定案）：
    #    从 x=740 跑向 1048 的绳，助跑 308px 要 4.5s，挂上它 0.08s 就被「距怪+68」
    #    截胡，5 次助跑 4 次白跑；垂直对齐仍接（几十 px 的短动作，打断便宜）。
    mc2 = MotionController(d, make_cfg())
    mc2.log = lambda *a, **k: None
    kw_seen2 = {}

    def _w2x(*a, **kw):
        kw_seen2.update(kw)
        return False

    mc2.walk_to_x = _w2x
    r2 = mc2._diag_grab(120.0, 60.0, lambda: 60.0, lambda: 400.0, None, None,
                        lead=36.0, interrupt=lambda: True)
    ck(r2 is False and kw_seen2.get("interrupt") is None,
       "斜跳助跑的 walk_to_x 不接 interrupt（长动作被打断整趟白跑）")

    # 9) 起跳线被平台边夹到**绳的对侧** → 直接放弃斜跳，交回垂直原地跳。
    #    lo = 120+25 = 145 > 绳 130，takeoff 94 被夹到 145，越过绳轴 15px。
    kw_seen3 = {}
    mc2.walk_to_x = lambda *a, **kw: (kw_seen3.update(kw), False)[1]
    r3d = mc2._diag_grab(130.0, 60.0, lambda: 60.0, lambda: 400.0,
                         (120.0, 300.0), None, lead=36.0)
    ck(r3d is False and not kw_seen3,
       "起跳线被夹到绳对侧 → 不助跑直接放弃（避免先走过绳再往外跳空）", kw_seen3)

    # 10) 绳底贴台面（ladder_hang 明确为 0）不走横扫；hang=None 保持原行为。
    calls4 = []
    mc3 = MotionController(d, make_cfg())
    mc3.log = lambda *a, **k: None
    mc3._diag_grab = lambda *a, **k: (calls4.append("diag"), False)[1]
    mc3._align_ladder = lambda *a, **k: (calls4.append("align"), True)[1]
    mc3._grab_ladder = lambda *a, **k: (calls4.append("vert"), False)[1]
    mc3.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0, hang=0.0)
    ck(calls4[:1] == ["align"] and "diag" not in calls4,
       "hang=0（绳底贴台面）跳过横扫，直接垂直对齐", calls4)
    calls4.clear()
    mc3.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0, hang=None)
    ck("diag" in calls4, "hang=None（老调用方/自测）保留横扫，不改自测口径", calls4)

    # 11) 垂直对齐被让行打断 → 和斜跳同口径免罪（return False，不打「抓绳失败」）。
    mc4 = MotionController(d, make_cfg())
    logs4 = []
    mc4.log = lambda s, *a, **k: logs4.append(str(s) if not a else (str(s) % a))
    mc4._diag_grab = lambda *a, **k: False
    mc4._up = lambda *a, **k: None

    def _align_int(*a, **k):
        mc4.last_walk_fail = "让行中断（距怪 40）"
        return False

    mc4._align_ladder = _align_int
    r4 = mc4.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0,
                          interrupt=lambda: True)
    ck(r4 is False and mc4.last_walk_fail.startswith("让行中断")
       and not any("抓绳失败" in s for s in logs4),
       "垂直对齐被让行打断 → 免罪（不打「抓绳失败」，交给 _run_edge 重试本段）", logs4)
    mc4.last_walk_fail = "超时3.5s"
    ck(mc4.climb_ladder(120.0, None, lambda: 100.0, lambda: 400.0) is False,
       "垂直对齐真对不准（超时）→ 照常判抓绳失败")

    # 12) `rel_sec` 分母用空中速度 128：lead=36 → 36/128+0.04 = 0.32s，
    #     不再是地面 70 算出的 0.55s 被夹到 0.42 上限。
    mc5 = MotionController(d, make_cfg())
    mc5.log = lambda *a, **k: None
    mc5.walk_to_x = lambda *a, **kw: True
    mc5._set_dir = lambda *a, **kw: None
    mc5._down = lambda *a, **kw: None
    mc5._tap_key = lambda *a, **kw: None
    mc5.release_dir = lambda: None
    mc5._await_grab = lambda *a, **kw: True
    with mock.patch("core.motion.time.sleep") as sl:
        mc5._diag_grab(120.0, 60.0, lambda: 60.0, lambda: 400.0, None, None, lead=36.0)
        sleeps5 = [c.args[0] for c in sl.call_args_list if c.args]
    ck(bool(sleeps5) and abs(sleeps5[-1] - 0.321) < 0.02,
       "rel_sec 用 air_speed=128（lead=36 → 0.32s），不再顶到 0.42 上限", sleeps5)

    # 13) 全图模式落地层有怪 → 中止换层先清本层；腾空/挂绳/非 full 一律不动。
    fsm4, _b4, _d4, _p4 = _mk_fsm()
    fsm4.mode = "full"
    fsm4._should_approach = lambda ws: True
    fsm4.platform_of = lambda ws: 1
    p4 = fsm4.patrol
    p4.stops = [1, 2]
    p4.cur = 5
    p4.idx = 1
    p4.phase = PatrolPhase.EXECUTE
    w4 = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                    world_pos=(100.0, 400.0), player_found=True,
                    grounded=True, climbing=False)
    n4 = fsm4.counters["approaches"]
    fsm4._t_patrol(w4)
    ck(fsm4.counters["approaches"] == n4 + 1
       and p4.edges == [] and p4.ei == 0 and p4._retry_n == 0
       and p4.cur == 1 and p4.idx == 0 and p4.phase is PatrolPhase.ARRIVED,
       "全图模式换层途中落地层有怪 → 作废路径、切 ARRIVED 先清本层",
       [p4.phase.value, p4.idx])
    p4.stops = [1, 2]
    p4.cur = 5
    p4.idx = 1
    p4.phase = PatrolPhase.EXECUTE
    n5 = fsm4.counters["approaches"]
    fsm4._t_patrol(WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                              world_pos=(100.0, 400.0), player_found=True,
                              grounded=False))
    ck(fsm4.counters["approaches"] == n5 and p4.phase is PatrolPhase.EXECUTE,
       "腾空途中（grounded=False）不中止换层（落点不可控）", [p4.phase.value])
    fsm4.mode = "platform"
    fsm4._t_patrol(w4)
    ck(fsm4.counters["approaches"] == n5 and p4.phase is PatrolPhase.EXECUTE,
       "非全图模式（platform）不中止换层（路线是用户指定的）", [p4.phase.value])

    # 9) 中止死循环的两道闸（2026-12-13 用户方案）：出发层免疫 + 同目标连续 2 次熔断。
    #    13h 切片：`换台 P11 → P1` 4 次，紧跟 4 次「落脚层 P11 有怪，中止换层」，
    #    5 分钟一步没离开出发层 —— 全图模式本来就是「扫屏 0.9s 无目标」才换层，
    #    脚下那张图的怪刷不完，一上来就中止等于永远起不来。
    fsm6, _b6, _d6, _p6 = _mk_fsm()
    fsm6.mode = "full"
    fsm6._should_approach = lambda ws: True
    fsm6.platform_of = lambda ws: 1
    p6 = fsm6.patrol
    p6.stops = [1, 2]
    p6.idx = 1
    p6.cur = 1
    p6.phase = PatrolPhase.EXECUTE
    p6._last_edge = PlatformEdge(from_id=1, to_id=3, action="JUMP", cost=1.0)
    w6 = WorldState(now=time.perf_counter(), player_xy=(100.0, 400.0),
                    world_pos=(100.0, 400.0), player_found=True,
                    grounded=True, climbing=False)
    ck(fsm6._abort_transit_for_mob(w6) is False and p6.phase is PatrolPhase.EXECUTE,
       "出发层免疫：这一段还没离开起跳层（from_id == 当前平台）→ 不中止",
       [p6.phase.value, p6.cur])

    # 落地在中转层（人已在 3、这一段是从 1 起跳）→ 照常中止
    fsm6.platform_of = lambda ws: 3
    ok6 = fsm6._abort_transit_for_mob(w6)
    ck(ok6 is True and p6.cur == 3 and p6._abort_n == 1,
       "落地层 ≠ 起跳层且本层有怪 → 照常中止（中间层落地该顺手清）",
       [ok6, p6.cur, p6._abort_n])

    # 同目标第 2 次仍中止，第 3 次熔断免疫
    p6.phase = PatrolPhase.EXECUTE
    p6._last_edge = PlatformEdge(from_id=1, to_id=3, action="JUMP", cost=1.0)
    ok6 = fsm6._abort_transit_for_mob(w6)
    p6.phase = PatrolPhase.EXECUTE
    p6._last_edge = PlatformEdge(from_id=1, to_id=3, action="JUMP", cost=1.0)
    ok7 = fsm6._abort_transit_for_mob(w6)
    ck(ok6 is True and p6._abort_n == 2 and ok7 is False
       and p6.phase is PatrolPhase.EXECUTE,
       "同一目标连续中止满 2 次 → 第 3 次熔断免疫直接换走",
       [ok6, ok7, p6._abort_n, p6.phase.value])

    # 换站 / 换层成功 → 计数归零，旧次数不串台
    p6._abort_n = 2
    p6._advance_stop("测试")
    ck(p6._abort_n == 0,
       "_advance_stop（换到下一站）把中止计数清零，旧次数不串台", p6._abort_n)

    # _plan 必须清 _last_edge，否则出发层免疫拿上一趟的旧 from_id 判（13h 就中了这条）
    class _Topo1:
        def find_path(self, a, b, extra_cost=None):
            return [PlatformEdge(from_id=a, to_id=b, action="JUMP", cost=1.0)]

    p6.topo = _Topo1()
    p6.stops = [1, 2]
    p6.idx = 1
    p6.cur = 5
    p6._last_edge = PlatformEdge(from_id=9, to_id=9, action="JUMP", cost=1.0)
    p6._plan(w6)
    ck(p6._last_edge is None and p6.phase is PatrolPhase.EXECUTE,
       "_plan 清 _last_edge（否则出发层免疫拿上一趟旧边判、直接失效）",
       [p6._last_edge, p6.phase.value])


def _test_walk_gate(ck: Check) -> None:
    """走位失败的两种出口 + 起跳线不再被安全边距夹死（2026-12-13）。

    实机证据：`[走位] 目标+1398 实到+1497 差-99 | 1.46s 被停止` 之后紧跟
    `向左跑跳起跳 x=1497 → 落定 x=1497（横移 +0）`。1398 正是 P14 的
    (1373+25)=1398 夹取结果（起跳线 1395.5），而 `early_takeoff_x` 只认过线 →
    人走到 1398 后掉头，永远过不了线。修完要求：目标仍是 1396；
    让行/被停止 → None（重试本段），超时/丢人 → False（记边失败）。
    """
    print("\n§4.1 走位闸门：失败分流 + 起跳线不被夹")
    nop = lambda m: None                                    # noqa: E731

    # 1) 起跳线不被 safe_margin 夹（真 MotionController + 钉死的坐标）
    logs = []
    d = FakeDriver()
    m = MotionController(d, make_cfg(), log=logs.append)
    m.walk_to_x(1395.5, lambda: 1497.0, tolerance=18,
                platform_bounds=(1373.0, 1648.0),
                early_takeoff_x=1395.5, timeout_sec=0.05)
    tgt = [l for l in logs if "[走位]" in l and "目标" in l]
    ck(bool(tgt) and "目标+1396" in tgt[-1],
       "起跳线 1395.5 不被夹成 1398（夹进去就是「永远过不了线」）", tgt[-1:])

    # 2) 失败原因分流：None = 重试本段不记账；False = 计边失败
    class _Ov2:
        def platform_node(self, pid):
            return None

        def get_player_x(self):
            return 1497.0

        def get_player_y(self):
            return 1550.0

        def platform_bounds(self, pid):
            return (1373.0, 1648.0)

        def _hold_log(self, key, msg, every=3.0):
            return None

    fsm = PlatformPatrolFSM(_Ov2(), None, {"patrol": {"platforms": [14, 12, 10]}},
                            log=nop)
    m.last_walk_fail = "让行中断"
    ck(fsm._edge_walk_fail(m) is None,
       "让行中断 → None（重试本段，不罚边）", [])
    m.last_walk_fail = "被停止"
    ck(fsm._edge_walk_fail(m) is None,
       "被停止（暂停/失焦）→ None（重试本段，不罚边）", [])
    m.last_walk_fail = "超时3.5s"
    ck(fsm._edge_walk_fail(m) is False,
       "超时 → False（真走不到，计边失败）", [])
    m.last_walk_fail = "丢人0.5s"
    ck(fsm._edge_walk_fail(m) is False,
       "丢人 → False（真走不到，计边失败）", [])

    # 2b) 暂停 / 测谎接管 → 正在阻塞的那一段走位立刻松键（2026-12-13）
    #     实机指纹：10:42:02 接管 → 10:42:10 才 `[走位] 8.65s 超时8.6s`，
    #     那 8 秒按键全被闸门拦下、人一步没动。修法是把 `_pause_ev` 并进
    #     `_StopAny`（所有传了 `self.stop_event` 的调用点自动受益），
    #     并要求 `on_pause` 与它同步置位/清位。
    import threading as _th
    ev_stop, ev_halt, ev_pause = _th.Event(), _th.Event(), _th.Event()
    stop_any = _StopAny(ev_stop, ev_halt, ev_pause)
    ck(not stop_any.is_set(), "三个停止源都没置位 → 走位正常开始", [])
    ev_halt.set()
    ck(stop_any.is_set(), "热重排事件 → 合成停止源置位（原有语义不变）", [])
    ev_halt.clear()
    ev_stop.set()
    ck(stop_any.is_set(), "视觉线程停止 → 合成停止源置位（原有语义不变）", [])
    ev_stop.clear()
    ev_pause.set()
    ck(stop_any.is_set(), "暂停事件 → 合成停止源置位（新增：测谎接管也走这条）", [])
    ev_pause.clear()
    ck(not stop_any.is_set(), "清位后不再拦（恢复打怪能继续走位）", [])

    logs_p = []
    mp = MotionController(FakeDriver(), make_cfg(), log=logs_p.append)
    _th.Timer(0.12, ev_pause.set).start()
    t_p = time.perf_counter()
    ok_p = mp.walk_to_x(10000.0, lambda: 100.0, tolerance=18,
                        timeout_sec=20.0, stop_event=stop_any)
    dt_p = time.perf_counter() - t_p
    ev_pause.clear()
    ck(ok_p is False and mp.last_walk_fail == "被停止" and dt_p < 2.0,
       "暂停置位 → 走位 %.2fs 内以「被停止」返回，不再干等 20s" % dt_p, logs_p[-1:])

    class _PauseProbe:
        def __init__(self):
            self._pause_ev = _th.Event()
            self.released = 0

        def _release_attack(self, reason=""):
            self.released += 1

    pp = _PauseProbe()
    CombatFSM.on_pause(pp, True)
    ck(pp._pause_ev.is_set() and pp.released == 1,
       "on_pause(True) 置位 _pause_ev 并松攻击键", "released=%d" % pp.released)
    CombatFSM.on_pause(pp, False)
    ck(not pp._pause_ev.is_set(),
       "on_pause(False) 清掉 _pause_ev（恢复后走位不再被拦）", [])

    # 3) 起跳前单侧校验：还没过线且差 > 24 → 本段重来，不许硬跳
    class _M:
        last_walk_fail = ""
        c_walk = {"timeout": 3.5}

        def __init__(self):
            self.jumped = False
            self.released = False

        def walk_to_x(self, *a, **kw):
            return True

        @staticmethod
        def _safe_x(get_x):
            return 1497.0

        def release_dir(self):
            self.released = True

        def jump_step(self, *a, **kw):
            self.jumped = True
            return True

    class _Ov3(_Ov2):
        motion = None
        stop_event = None

        def platform_bounds(self, pid):
            return (1373.0, 1648.0)

        def interrupt_check(self):
            # `_run_edge` 2026-12-13 起会给走位挂 interrupt_check（让行贴身怪），
            # 这个桩只验起跳线校验，永远不让行。
            return False

    ov = _Ov3()
    mv = _M()
    ov.motion = mv
    p = PlatformPatrolFSM(ov, None, {"patrol": {"platforms": [14, 12]}}, log=nop)
    # JUMP_LEFT：线 1395.5，人在 1497（还没过线，差 101.5 > 24）→ 不许跳
    e_l = SimpleNamespace(action="JUMP_LEFT", from_id=14, to_id=12,
                          takeoff_x_range=None, takeoff_x=1395.5, landing_x=1301.0,
                          target_y=1585.0, trigger_x=None, trigger_x_range=None)
    ws_l = WorldState(player_xy=(100.0, 400.0), world_pos=(1497.0, 1550.0))
    ck(p._run_edge(e_l, ws_l) is None and not mv.jumped and mv.released,
       "起跳前差 101px 没过线 → 返回 None 且松开方向键，不硬跳", [])
    # JUMP_RIGHT：线 1411.5，人在 1497（已过线）→ 正常起跳
    mv.jumped = False
    e_r = SimpleNamespace(action="JUMP_RIGHT", from_id=16, to_id=17,
                          takeoff_x_range=None, takeoff_x=1411.5, landing_x=1479.0,
                          target_y=1815.0, trigger_x=None, trigger_x_range=None)
    ck(p._run_edge(e_r, ws_l) is True and mv.jumped,
       "起跳前已过线（x=1497 > 线 1411.5）→ 照常起跳，不做单侧校验误伤", [])

    # 4) 重试上限：连续 None 到 edge_retry_max 之后落到正常记账
    fsm.edge_retry_max = 2
    fsm._retry_n = 0
    fsm.edges = [e_l]
    fsm.ei = 0
    fsm._last_edge = e_l
    fsm._run_edge = lambda e, ws: None
    ph1 = fsm._execute(ws_l)
    ph2 = fsm._execute(ws_l)
    ph3 = fsm._execute(ws_l)
    ck(ph1 is PatrolPhase.EXECUTE and ph2 is PatrolPhase.EXECUTE,
       "被打断前两次 → 回 EXECUTE 原地重试本段", [ph1, ph2])
    ck(ph3 is PatrolPhase.VERIFY and fsm._last_ok is False,
       "第 3 次超过 edge_retry_max(2) → 才按失败记账进 VERIFY（不会死循环）",
       [ph3, fsm._last_ok])

    # 5) 换台日志带上原因（下一轮判定「打完了不走」的唯一取证点）
    logs2 = []
    fsm2 = PlatformPatrolFSM(_Ov2(), None, {"patrol": {"platforms": [14, 12, 10]}},
                             log=logs2.append)
    fsm2.idx = 0
    fsm2._advance_stop("空台 1.2s 无同层目标")
    ck(any("换台 P14 → P12" in s and "空台" in s for s in logs2),
       "换台打一行（原因 + 站点序号），否则「为什么不走」完全无据可查", logs2)


def _test_no_floor_target(ck: Check) -> None:
    """空台判定（2026-12-12）：`pick_target` 的框外候补只卡 dy<=60 不卡平台 x，
    隔壁不连通平台的怪会进 `fresh_target()`，让空台秒切永不触发。"""
    print("\n§2.2 空台判定：邻台怪不再拖满 dwell_max")

    class _Ov:
        def __init__(self, approach):
            self.approach = approach

        def platform_node(self, pid):
            return None

        def _should_approach(self, ws):
            return self.approach

    class _WS:
        player_xy = (100.0, 400.0)

        def __init__(self, t, reach, blind=False):
            self._t, self._reach = t, reach
            if blind:
                self.player_xy = None

        def fresh_target(self):
            return self._t

        def can_reach(self):
            return self._reach

    nop = lambda m: None                                    # noqa: E731
    f = PlatformPatrolFSM(_Ov(False), None, {"patrol": {"platforms": [1]}}, log=nop)
    ck(f._no_same_floor_target(_WS(None, False)), "视野里没目标 → 判空")
    ck(not f._no_same_floor_target(_WS(object(), True)), "盒内能打 → 不判空")
    ck(not f._no_same_floor_target(_WS(object(), False, blind=True)),
       "定位丢失 → 不判空（宁可多站到 dwell_max）")
    ck(f._no_same_floor_target(_WS(object(), False)),
       "同层但够不着（邻台怪）→ 判空，不再干等 8s")

    f2 = PlatformPatrolFSM(_Ov(True), None, {"patrol": {"platforms": [1]}}, log=nop)
    ck(not f2._no_same_floor_target(_WS(object(), False)),
       "该追的目标 → 不判空（追怪途中不切台）")


def _test_potion(ck) -> None:
    """自动回血/回蓝（2026-12-12）。重点是**抖动不许把失败计数清零**。

    实机证据（101030404，18:01~18:05）：4 次喝药日志全是「本轮第 1 次」，
    而 `[药] 回血 30% < 30%` 说明按 `%.0f` 打出来的两边相等 —— 真实值是
    29.6 < 30.0，血条读数在阈值上本来就会抖。旧代码 `pct >= th` 就清
    `_pot_fail`，一抖上去就清零，于是 `potion_max_fail=8` 那条
    「连喝 8 次不涨 → 停手」的兜底**永远不会触发**（会一直按 pageup）。
    """
    print("\n§4.1 自动回血：阈值抖动不许清零失败计数")

    def _mk():
        fsm, box, d, _p = _mk_fsm()
        fsm._cfg["action"] = {"hp": {"on": True, "value": 30.0, "key": "pageup"},
                              "mp": {"on": False, "value": 20.0, "key": ""}}
        logs: List[str] = []
        fsm.log = logs.append
        return fsm, box, d, logs

    def _ws(pct):
        return WorldState(now=time.perf_counter(), hp_pct=pct, player_found=True)

    # 1) 正常触发 + 日志精度
    fsm, _box, d, logs = _mk()
    fsm._maybe_potion(_ws(0.296), 100.0)
    ck(any("tap" == e[1] and e[2] == "pageup" for e in d.events),
       "血量低于阈值 → 按一次回血键", d.events)
    ck(any("29.6% < 30.0%" in s for s in logs),
       "日志打到 1 位小数（不再出现 30% < 30%）", logs)

    # 2) 抖到阈值上方一点（还没到 +5% 安全区）→ 不许清零
    fsm._maybe_potion(_ws(0.304), 100.9)
    fsm._maybe_potion(_ws(0.296), 101.8)
    ck(any("第 2 次" in s for s in logs),
       "读数在阈值上抖一下不清零（第 2 次仍然累加）", logs)

    # 3) 真回到安全区才复位
    fsm._maybe_potion(_ws(0.40), 102.7)
    fsm._maybe_potion(_ws(0.296), 103.6)
    ck(any("第 1 次" in s for s in logs[logs.index(
        [x for x in logs if "第 2 次" in x][0]):]),
       "真回到 40%（> 阈值+5%）→ 计数复位成第 1 次", logs)

    # 4) 连喝不涨 → 到 8 次必须停手，之后一拍都不许再按
    fsm2, _b2, d2, logs2 = _mk()
    t = 200.0
    for _ in range(10):
        fsm2._maybe_potion(_ws(0.25), t)
        t += 1.0
    ck(fsm2._pot_stop.get("hp") is True, "连喝到上限 → 置停手（不再硬按）",
       fsm2._pot_stop)
    ck(any("停手" in s for s in logs2), "停手时打一行日志", logs2)
    n_tap = sum(1 for e in d2.events if e[1] == "tap")
    ck(n_tap == fsm2.potion_max_fail, "一共只按了 max_fail 次（不多按）",
       (n_tap, fsm2.potion_max_fail))

    # 5) 读不到（None）绝不喝 —— None 与 0.0 严格区分
    fsm3, _b3, d3, _l3 = _mk()
    fsm3._maybe_potion(WorldState(now=time.perf_counter(), hp_pct=None), 300.0)
    ck(not d3.events, "hp_pct=None（死亡/黑屏/闪白）→ 一次都不按", d3.events)

    # 6) 修饰键不接（端侧 PRESS 会覆盖 modifier 位图，把按着的攻击键冲掉）
    fsm4, _b4, d4, logs4 = _mk()
    fsm4._cfg["action"]["hp"]["key"] = "ctrl"
    fsm4._maybe_potion(_ws(0.20), 400.0)
    ck(not d4.events, "回血键设成修饰键 → 不按", d4.events)
    ck(any("修饰键" in s for s in logs4), "并且打一行说明", logs4)


def _test_rapid(ck) -> None:
    """自动按键 1~4（2026-12-16 接入）：整数秒设定 + 后台 ±10000ms 随机延迟。"""
    print("\n§4.2 自动按键：首次立按、间隔 = 设定 + ±10s、下限夹住、修饰键/暂停拒绝")

    def _mk(rapid=None):
        fsm, _box, d, _p = _mk_fsm()
        fsm._cfg["action"] = {"rapid1": {"on": True, "value": 60, "key": "f9"}}
        if rapid is not None:
            fsm._cfg["action"].update(rapid)
        logs: List[str] = []
        fsm.log = logs.append
        return fsm, d, logs

    # 1) 首次勾选当拍按一次，之后排到 now + 50~70s
    fsm, d, logs = _mk()
    fsm._maybe_rapid(1000.0)
    ck(d.seq() == [("tap", "f9")], "首次勾选当拍按一次", d.seq())
    due = fsm._rapid_due["rapid1"]
    ck(1050.0 <= due <= 1070.0, "下次排期 = 60s ± 10s（50~70s）", due - 1000.0)
    ck(any("[连发] rapid1 按 f9" in x for x in logs), "按下有连发日志", logs)

    # 2) 没到点不按；到点再按并重新抽间隔
    fsm._maybe_rapid(due - 0.01)
    ck(len(d.events) == 1, "未到点不按", d.events)
    fsm._maybe_rapid(due + 0.0001)
    ck(len(d.events) == 2 and d.seq()[-1] == ("tap", "f9"), "到点再按", d.events)
    ck(50.0 <= fsm._rapid_due["rapid1"] - due <= 70.0,
       "第二次排期同样 50~70s", fsm._rapid_due["rapid1"] - due)

    # 3) 随机范围：60s 设定全部落在 50~70s，且两侧都能抽到
    ds = [fsm._rapid_delay(60.0) for _ in range(400)]
    ck(all(50.0 <= x <= 70.0 for x in ds), "60s 设定：样本全在 50~70s", (min(ds), max(ds)))
    ck(min(ds) < 52.0 and max(ds) > 68.0, "±10s 两侧都抽到", (min(ds), max(ds)))

    # 4) 设定 <10s 时负半区夹到下限 1s，不会出现负/零间隔连按
    ds = [fsm._rapid_delay(1.0) for _ in range(300)]
    ck(min(ds) >= 1.0 and max(ds) <= 11.0, "1s 设定：夹到 [1, 11]s", (min(ds), max(ds)))

    # 5) 关掉后不再按并清排期
    fsm._cfg["action"]["rapid1"]["on"] = False
    fsm._maybe_rapid(2000.0)
    ck("rapid1" not in fsm._rapid_due and len(d.events) == 2,
       "关掉后不再按并清排期", fsm._rapid_due)

    # 6) 修饰键不接（端侧 PRESS 会覆盖 modifier 位图）
    fsm2, d2, logs2 = _mk({"rapid1": {"on": True, "value": 30, "key": "ctrl"}})
    fsm2._maybe_rapid(100.0)
    ck(not d2.events and any("修饰键" in x for x in logs2), "修饰键不按并提示", logs2)

    # 7) 暂停期间不按，恢复后立刻补
    fsm3, d3, _l3 = _mk()
    d3.paused = True
    fsm3._maybe_rapid(100.0)
    ck(not d3.events, "paused 期间不按", d3.events)
    d3.paused = False
    fsm3._maybe_rapid(101.0)
    ck(d3.seq() == [("tap", "f9")], "恢复后立刻补按", d3.seq())

    # 8) value 0 / 空键不按
    fsm4, d4, _l4 = _mk({"rapid1": {"on": True, "value": 0, "key": "f9"}})
    fsm4._maybe_rapid(100.0)
    ck(not d4.events, "value=0 不按", d4.events)
    fsm5, d5, _l5 = _mk({"rapid1": {"on": True, "value": 30, "key": ""}})
    fsm5._maybe_rapid(100.0)
    ck(not d5.events, "空键不按", d5.events)


# --------------------------------------------------------------------------- 日志
class _Tee:
    """stdout/stderr 同时写文件。

    每次 write 立即 flush：实跑中途按 Ctrl+C 或进程被杀时，日志结尾不会丢
    （默认 8KB 缓冲会整段丢掉，只剩开头）。
    """

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
                st.flush()
            except Exception:
                pass
        return len(s) if s else 0

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass

    def isatty(self):
        return False


def _log_path_of(spec: str) -> str:
    """`--log logs` 生成带时间戳的文件名；`--log a/b.txt` 直接用。"""
    ext = os.path.splitext(spec)[1]
    if ext.lower() in (".txt", ".log"):
        d = os.path.dirname(spec)
        if d:
            os.makedirs(d, exist_ok=True)
        return spec
    os.makedirs(spec, exist_ok=True)
    return os.path.join(spec, "live_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))


def _close_log(old_out, old_err, fp) -> None:
    """恢复 stdout/stderr 并关掉日志文件（收尾顺序错了最后几行就进不了日志）。"""
    sys.stdout, sys.stderr = old_out, old_err
    if fp is not None:
        try:
            fp.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- 实机
def live(frames: int = 200, send: bool = False, stops: Optional[List[int]] = None,
         mapid: int = 0, log: str = "", to_map: int = 0) -> int:
    """实机演练。send=False 时只打印决策，一个键都不发。"""
    import cv2  # noqa: F401

    _old_out, _old_err = sys.stdout, sys.stderr
    _log_fp = None
    if log:
        try:
            _log_fp = open(_log_path_of(log), "w", encoding="utf-8", buffering=1)
            sys.stdout = _Tee(_old_out, _log_fp)
            sys.stderr = _Tee(_old_err, _log_fp)
        except Exception as _e:
            print("日志文件打不开（%s），只输出到控制台" % _e)
            _log_fp = None

    from core.engine import CombatEngine
    from core.window import find_by_keyword

    cfg = load()
    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        _close_log(_old_out, _old_err, _log_fp)
        return 1

    # 组件、双线程、FSM 全部由 core/engine 统一构建（与 ui/hud.py 共用一份实现）。
    eng = CombatEngine(cfg, hw, mapid=mapid, send=send, log=print)
    if not eng.start(stops):
        _close_log(_old_out, _old_err, _log_fp)
        return 1

    # 视觉线程、快照 cache、CombatFSM 全部在 core/engine.py 里建好了
    # （05 §8.1 的双线程只有一份实现，probe 与 GUI 共用）。
    fsm = eng.fsm
    motion = eng.motion

    # 04 §6 步骤 2~4：先换图再开打。travel 期间由它独占动作，不跑战斗 tick。
    if to_map:
        print("\n[换图] 目标 %d，开始执行（走到门 → 发 Up → 等 OCR 确认）" % to_map)
        tr = eng.travel_to(to_map)
        print("[换图] %s" % tr.describe())
        if not tr.ok:
            eng.stop()
            _close_log(_old_out, _old_err, _log_fp)
            return 1
        # 换图成功后引擎已自动重载新图拓扑（01 §地图切换重置）
        print("[换图] 新图 %s 平台 %d"
              % (eng.vision.mapid, len(eng.vision.pg.platforms) if eng.vision.pg else 0))

    tick_hz = float((cfg.get("combat") or {}).get("tick_hz", 40))
    period = 1.0 / max(1.0, tick_hz)
    t_end = time.perf_counter() + max(1.0, frames * 0.1)
    print("实机演练 %d 帧（约 %.0fs），战斗线程 %.0fHz\n"
          % (frames, frames * 0.1, tick_hz))
    last_log = 0.0
    try:
        while time.perf_counter() < t_end and not eng.vision.stop_ev.is_set():
            t0 = time.perf_counter()
            eng.tick()
            if t0 - last_log > 1.0:
                last_log = t0
                res = eng.vision.result()
                print("  [视] %.1ffps %s" % (eng.vision.fps(),
                                            res.describe() if res is not None else "-"))
                wp = eng.vision.wpos()
                if eng.vision.wc is not None:
                    # 走位喂的坐标必须与世界坐标一致，差一个量级就是坐标系混用了
                    px = eng.vision.pos()
                    feed = ("(%.0f,%.0f)" % (px[0], px[1])) if px else "None→走位必超时"
                    if wp is not None and wp.confident:
                        print("  [地] 世界(%.0f,%.0f) 吸附%s 平台%s 画布分%.2f | 走位喂%s"
                              % (wp.x, wp.y, wp.snap, wp.platform_id,
                                 wp.canvas_score, feed))
                    elif wp is not None:
                        print("  [地] 未定（画布分%.2f < 门槛，坐标不可信）| 走位喂%s"
                              % (wp.canvas_score, feed))
                    else:
                        print("  [地] 小地图没解出坐标（黄点/内框丢失）| 走位喂%s" % feed)
                print("  [战] %s" % fsm.describe())
                print("  [动] %s\n" % motion.describe())
            dt = period - (time.perf_counter() - t0)
            if dt > 0:
                time.sleep(dt)
    except KeyboardInterrupt:
        print("\n用户中断")
    finally:
        eng.stop()
        # 收尾信息必须在恢复 stdout 之前打，否则不进日志
        print("\n结束。%s" % fsm.describe())
        if _log_fp is not None:
            print("日志已保存：%s" % _log_fp.name)
        _close_log(_old_out, _old_err, _log_fp)
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if not argv or "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    if "--selftest" in argv:
        return selftest()
    if "--live" in argv:
        n = 200
        if "--frames" in argv:
            n = int(argv[argv.index("--frames") + 1])
        stops = None
        for a in argv:
            if a.startswith("--stops="):
                stops = [int(v) for v in a.split("=", 1)[1].replace(",", " ").split()]
        # 也认空格写法 `--stops 24,17`：文档和记忆里一直是这么写的，只认等号容易踩
        if stops is None and "--stops" in argv:
            k = argv.index("--stops")
            if k + 1 < len(argv) and not argv[k + 1].startswith("--"):
                stops = [int(v) for v in argv[k + 1].replace(",", " ").split()]
        mid = 0
        if "--map" in argv:
            mid = int(argv[argv.index("--map") + 1])
        log = ""
        if "--log" in argv:
            k = argv.index("--log")
            log = argv[k + 1] if k + 1 < len(argv) else "logs"
        to_map = 0
        if "--to" in argv:
            to_map = int(argv[argv.index("--to") + 1])
        return live(n, send=("--send" in argv), stops=stops, mapid=mid, log=log,
                    to_map=to_map)
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
