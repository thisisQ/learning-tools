# -*- coding: utf-8 -*-
"""L4 物理动作执行器（05 §4）：走位 / 跑跳 / 下跳 / 爬绳。

这一层只管「按什么键、按多久、什么时候松」，不认识怪物也不认识平台图：
所有坐标都从回调里要（`get_player_x` / `get_player_y`），所以整套动作逻辑
可以拿假驱动 + 假坐标完整单测，不碰游戏、不发真按键（tools/probe_combat.py）。

与文档的差异（都是实机/硬件特性逼出来的）
1. **按键走 Pico 串口 `InputDriver`，不是 SendInput 扫描码**（05 §7 那条已作废，
   原因写在 core/input_driver.py 头部）。`tap()` 是端侧原子 `PRESS`，
   「按下-延时-抬起」在板子上一次性完成，不受串口抖动影响，正好是下跳/跑跳要的。
2. **`walk_to_x` 加「近距离自动占空比」**。文档只在抓绳对齐时用 `speed_scale=0.4`，
   但实机最后一小段无论多近都全速按住，必然冲过头来回摆（人物 x 本身有 ±8px 噪声）。
   这里在 `|dx| < tol*3` 时自动切点按，不需要调用方每次算。
   **`early_takeoff_x` 在场时不点按**：05 §4.1 的提前起跳是要保持方向键全速冲过线，
   点按会让人走走停停，到不了起跳速度。
3. **`walk_to_x` 加「连续看不见人就刹车」**。人物识别偶尔丢帧，原来只等超时，
   期间方向键一直按着 —— 人已经走到平台边缘，看不见的那几帧正好把它送下去。
   连续丢 0.5s 直接松键返回 False，交给上层重定位。
4. **方向要喂给运动学模型**（`dir_hook`）。01 §7.1 的 `HorizontalMotionModel` 靠
   `direction` 做推力积分；没人喂它，`worldcoord.solve` 里就只剩 `correct()` 的
   0.3 系数软拉齐，X 永远追不上真实位置（实机表现为走过头再回头摆）。
   `_set_dir` 只在方向真正变化时回调，点按的「松」报的是意图方向不是 0。
"""
from __future__ import annotations

import random
import time
from typing import Callable, Optional

# 占空比的「按下」时长（秒）。文档 05 §4.1 给的是按下 30ms / 释放 45ms → duty 0.4
_ON_SEC = 0.030
# 连续多久读不到人物 x 就刹车（秒）
_LOST_BRAKE_SEC = 0.50
# 按键心跳：全速段已经按着方向键、人却在原地不动时，每隔这么久补发一次 KD。
# 起因（2026-12-02 实跑）：走位日志「目标+675 实到+570 差+105 | 2.51s 超时」——
# 2.5 秒一步没挪。Pico 走串口，KD 只在「方向真正变化」时发一次；那一行丢了
# （板子忙 / CDC 缓冲抖动）上层完全不知道，`_dir_key` 仍记着「按着」，于是
# 一直等到超时。重复发 KD 在固件里是幂等置位，没有副作用。
_HEARTBEAT_SEC = 0.6
# 位移小于它就当「没动」（世界坐标静止实测抖动 0~3px）
_HEARTBEAT_EPS = 3.0


def _now() -> float:
    return time.perf_counter()


class MotionController:
    """05 §4。所有方法都是阻塞的（在战斗线程里跑），但都支持 stop_event 打断。"""

    def __init__(self, driver, cfg: Optional[dict] = None, log=None) -> None:
        c = (cfg or {}) if isinstance(cfg, dict) else {}
        cb = dict(c.get("combat") or {})
        self.driver = driver
        self.log = log or (lambda m: None)
        # 01 §7.1：v_max = 125px/s @100% 移速。只用于按距离推走位超时。
        self.walk_speed = float(dict(c.get("pathfind") or {}).get("walk_speed", 70.0))
        self.jump_key = str(cb.get("jump_key", "alt"))
        self.attack_key = str(cb.get("attack_key", "ctrl"))
        self.pickup_key = str(cb.get("pickup_key", "z"))
        self.turn_tap = float(cb.get("facing_turn_tap", 0.03))
        self.attack_delay = float(cb.get("attack_delay", 0.35))

        self.c_walk = {"tolerance": 18, "timeout": 3.5, "safe_margin": 25,
                       "duty_scale": 0.4, "period": 0.01}
        self.c_walk.update(cb.get("walk") or {})
        self.c_jump = {"run_delay": 0.02, "hold": 0.06, "land_wait": 0.45, "nudge": 0.04}
        self.c_jump.update(cb.get("jump") or {})
        self.c_dj = {"hold_down": 0.06, "hold_alt": 0.08, "gap": 0.08,
                     "drop_min": 40, "timeout": 1.2}
        self.c_dj.update(cb.get("down_jump") or {})
        self.c_climb = {"align_tol": 8, "align_scale": 0.4, "grab_hold": 0.15,
                        "check_sec": 0.1, "climb_timeout": 8.0, "top_hop": 0.12}
        self.c_climb.update(cb.get("climb") or {})

        # 当前按着的方向键（只跟踪一维左右，上下由爬绳/下跳自己管）
        self._dir_key: Optional[str] = None
        # 01 §7.1：运动学模型需要知道「推力方向」才能积分。这里只在方向真正
        # 变化时回调一次（-1/0/+1），由上层接到 HorizontalMotionModel.set_direction。
        self.dir_hook: Optional[Callable[[int], None]] = None
        self.last_walk_priority_interrupted = False
        self.last_takeoff_x: Optional[float] = None
        self.stats = {"walk": 0, "walk_ok": 0, "jump": 0, "down": 0, "climb": 0,
                      "interrupt": 0, "lost": 0, "rekey": 0}

    # ---------------------------------------------------------------- 基础
    def _down(self, key: str) -> None:
        self.driver.key_down(key)

    def _up(self, key: str) -> None:
        self.driver.key_up(key)

    def _set_dir(self, key: Optional[str], intent: Optional[int] = None) -> None:
        """切换左右方向键。同一方向不重复发（0 延迟，也不刷屏串口）。

        `intent` 是「行走意图方向」，只在点按占空比里和实际按键不同（键抬起但人还在走）。
        """
        if self._dir_key == key:
            if intent is not None:
                self._notify_dir(intent)
            return
        if self._dir_key:
            try:
                self._up(self._dir_key)
            except Exception:
                pass
        self._dir_key = None
        if key:
            try:
                self._down(key)
                self._dir_key = key
            except Exception as e:
                self.log("[动作] 按 %s 失败: %s" % (key, e))
        self._notify_dir(intent)

    def _notify_dir(self, intent: Optional[int] = None) -> None:
        """把行走方向告诉运动学模型（01 §7.1 的 self.direction）。"""
        if self.dir_hook is None:
            return
        if intent is None:
            intent = 1 if self._dir_key == "right" else (-1 if self._dir_key == "left" else 0)
        try:
            self.dir_hook(intent)
        except Exception:
            pass

    def release_dir(self) -> None:
        self._set_dir(None)

    def stop(self) -> None:
        """刹车：松掉方向键并广播全松（05 §3 攻击中断里调的就是它）。"""
        self._dir_key = None
        try:
            self.driver.release_all()
        except Exception:
            pass
        self._notify_dir()

    # ---------------------------------------------------------------- 转身/攻击/拾取
    def face(self, direction) -> bool:
        """瞬时转身（05 §5.2）。direction: 'left'/'right'/1/-1。"""
        key = "right" if direction in ("right", 1, True) else "left"
        try:
            self.driver.tap(key, hold=self.turn_tap)
        except Exception:
            return False
        return True

    def attack(self) -> bool:
        """挥一刀/放一次技能。冷却由调用方（状态机）控制，这里只管按下去。"""
        try:
            self.driver.tap(self.attack_key, hold=0.06)
        except Exception:
            return False
        return True

    def pickup(self) -> bool:
        try:
            self.driver.tap(self.pickup_key, hold=0.06)
        except Exception:
            return False
        return True

    def press_up(self, hold: float = 0.08) -> bool:
        """瞬时 Up（04 §6 步骤 3「进门交互」）。

        文档写的是「发送瞬时 `Up` 键」——必须 tap 而不是按住：按住 Up 在门前是
        「向上抓绳/上跳」，只有短点到才会触发传送门交互。
        """
        try:
            self.driver.tap("up", hold=hold)
        except Exception as e:
            self.log("[动作] 按 up 失败: %s" % e)
            return False
        return True

    # ---------------------------------------------------------------- §4.1 地面走位
    def walk_to_x(self, target_x: float,
                  get_player_x: Callable[[], Optional[float]],
                  tolerance: Optional[int] = None,
                  timeout_sec: Optional[float] = None,
                  stop_event=None,
                  platform_bounds: Optional[tuple] = None,
                  safe_margin: Optional[int] = None,
                  early_takeoff_x: Optional[float] = None,
                  speed_scale: float = 1.0,
                  preserve_direction_on_arrival: bool = False,
                  interrupt: Optional[Callable[[], bool]] = None) -> bool:
        """闭环走到 target_x。到了 True / 超时·中断·看不见人 False。

        返回 False 时方向键一定已经松开（除非 preserve），调用方不用再擦屁股。
        """
        c = self.c_walk
        tol = int(c["tolerance"] if tolerance is None else tolerance)
        timeout = float(c["timeout"] if timeout_sec is None else timeout_sec)
        margin = int(c["safe_margin"] if safe_margin is None else safe_margin)
        period = float(c["period"])
        duty = float(c["duty_scale"])
        speed_scale = max(0.05, min(1.0, float(speed_scale)))

        target = float(target_x)
        if platform_bounds is not None:
            lo, hi = float(platform_bounds[0]) + margin, float(platform_bounds[1]) - margin
            if lo > hi:                      # 平台比两倍安全边距还窄，取中点
                lo = hi = 0.5 * (float(platform_bounds[0]) + float(platform_bounds[1]))
            target = min(max(target, lo), hi)

        self.stats["walk"] += 1
        self.last_walk_priority_interrupted = False
        self.last_takeoff_x = None
        t0 = _now()
        duty_t0 = t0
        last_seen = t0
        # 点按占空比只乘一次：duty 是基础点按比例，speed_scale 再压一档。
        # 旧写法「cyc 按 duty 拉长 + 按下时间又乘 speed_scale」等于平方
        # （0.4×0.4=16%），2026-12-02 实测速度只剩 9.7px/s，爬绳对齐 531px
        # 要 55 秒、超时只给 6.7 秒 → 永远走不到绳口。
        eff = max(0.05, min(1.0, duty * speed_scale))
        cyc = _ON_SEC / eff if eff < 0.999 else 0.0
        x: Optional[float] = None
        # 起跳线的「起始侧」符号。原来用实时 dx 判方向，一旦冲过线 dx 变号，
        # 条件就永远不成立 —— 人越线了还在按方向键，直到超时（实测差-8 超时）。
        # 05 §4.1 说「一旦到达该线立即返回」，所以按起始侧判，越线也算到。
        side = 0.0
        # 心跳状态：hb_x = 上一次「确认在动」的 x，hb_t = 那个时刻
        hb_x: Optional[float] = None
        hb_t = t0

        def _done(ok: bool, why: str) -> bool:
            """诊断出口：只报告，不改任何决策。

            没有这行就只能看到「成/败」计数，不知道是走到一半超时、还是
            坐标一直在丢；05 §4.1 只给了 timeout 默认值，没给判定依据，
            实测必须靠这行区分「超时」和「容差没到」。
            """
            dt = _now() - t0
            if x is None:
                self.log("[走位] 目标%+.0f | %.2fs %s（全程没读到坐标）"
                         % (target, dt, "到达" if ok else why))
            else:
                self.log("[走位] 目标%+.0f 实到%+.0f 差%+.0f | %.2fs %s"
                         % (target, x, target - x, dt, "到达" if ok else why))
            return ok

        try:
            while True:
                now = _now()
                if stop_event is not None and stop_event.is_set():
                    self.release_dir()
                    return _done(False, "被停止")
                if interrupt is not None and interrupt():
                    self.stop()
                    self.last_walk_priority_interrupted = True
                    self.stats["interrupt"] += 1
                    return _done(False, "让行中断")
                if now - t0 > timeout:
                    self.release_dir()
                    return _done(False, "超时%.1fs" % timeout)

                x = get_player_x()
                if x is None:
                    if now - last_seen > _LOST_BRAKE_SEC:
                        self.release_dir()
                        self.stats["lost"] += 1
                        return _done(False, "丢人%.1fs" % _LOST_BRAKE_SEC)
                    time.sleep(period)
                    continue
                last_seen = now
                dx = target - float(x)

                # 05 §4.1：**起跳线优先于容差**。
                # 原文「一旦角色 X 到达该线，函数立即返回 True」—— 有起跳线时只认过线，
                # 不认容差。容差 18 是给「停靠」用的，套到起跳线上就等于允许提前 18px
                # 起跳：人还在 186、线在 194 就返回 True，带着不足的速度跳出去，
                # 落不到目标平台，接着 JUMP_RIGHT 连续失败 2 次被惩罚改路（实测过）。
                if early_takeoff_x is None and abs(dx) <= tol:
                    if preserve_direction_on_arrival and self._dir_key:
                        self.stats["walk_ok"] += 1
                        return _done(True, "")
                    self.release_dir()
                    self.stats["walk_ok"] += 1
                    return _done(True, "")

                # 提前起跳门控：过线即返回，方向键保持按下，无缝接力跑跳
                if early_takeoff_x is not None:
                    line = float(early_takeoff_x)
                    if side == 0.0:
                        side = 1.0 if line >= float(x) else -1.0
                    crossed = (float(x) - line) * side >= 0.0
                    if crossed:
                        self.last_takeoff_x = float(x)
                        if preserve_direction_on_arrival:
                            self.stats["walk_ok"] += 1
                            return _done(True, "")
                        self.release_dir()
                        self.stats["walk_ok"] += 1
                        return _done(True, "")

                key = "right" if dx > 0 else "left"
                intent = 1 if key == "right" else -1
                # 全速 or 点按：目标远且不要求减速时一直按住。
                # 提前起跳（05 §4.1 的 Early Takeoff Gate）时必须全速冲过线，
                # 点按会让人走走停停，到不了起跳速度，所以这里禁用自动占空比。
                fine = speed_scale < 0.999 or (abs(dx) < tol * 3 and early_takeoff_x is None)
                if fine:
                    # 按下时长恒为 _ON_SEC，周期由 eff 决定 → 占空比 = eff。
                    # 这里**不能**再乘 speed_scale，否则和 cyc 里的 eff 叠成平方。
                    phase = (now - duty_t0) % cyc if cyc > 0 else 0.0
                    if phase < _ON_SEC:
                        self._set_dir(key, intent)
                    else:
                        # 点按的「松」只是键抬起，人还在朝这个方向滑行；
                        # 运动模型的 direction 表示行走意图，不能跟着归零。
                        self._set_dir(None, intent)
                else:
                    was = self._dir_key
                    self._set_dir(key, intent)
                    # ---- 按键心跳（见文件头 _HEARTBEAT_SEC 的说明）
                    # 只在「以为已经按着」的全速段补发；刚按下的那一拍重新计时，
                    # 给人起步加速留出时间，否则起步那 0.6s 会被当成"没动"。
                    if was != key or hb_x is None:
                        hb_x, hb_t = float(x), now
                    elif abs(float(x) - hb_x) > _HEARTBEAT_EPS:
                        hb_x, hb_t = float(x), now
                    elif now - hb_t > _HEARTBEAT_SEC:
                        try:
                            self._down(key)
                            self.stats["rekey"] += 1
                        except Exception as e:
                            self.log("[动作] 重发 %s 失败: %s" % (key, e))
                        hb_t = now
                time.sleep(period)
        finally:
            if not preserve_direction_on_arrival and self._dir_key:
                self.release_dir()

    # ---------------------------------------------------------------- §4.2 跑跳/原地跳
    def jump_step(self, direction=None, stationary: bool = False,
                  get_player_y: Optional[Callable[[], Optional[float]]] = None,
                  is_grounded: Optional[Callable[[], bool]] = None,
                  wait_land: bool = True,
                  hold_after: bool = False) -> bool:
        """跑跳接力 / 原地跳。

        direction 给了就保持该方向跑起来再跳（跑跳）；`stationary=True` 或没给
        direction 时原地跳，可选地在空中轻点方向微调。
        """
        c = self.c_jump
        self.stats["jump"] += 1
        key = None
        if direction is not None:
            key = "right" if direction in ("right", 1, True) else "left"

        if stationary or key is None:
            self.release_dir()
            self._tap_key(self.jump_key, c["hold"])
            if key is not None:
                time.sleep(c["nudge"])
                self._tap_key(key, c["nudge"])
        else:
            self._set_dir(key)
            time.sleep(c["run_delay"])
            self._tap_key(self.jump_key, c["hold"])

        if not wait_land:
            return True
        ok = self.wait_land(get_player_y, is_grounded, c["land_wait"])
        if not hold_after:
            self.release_dir()
        return ok

    def wait_land(self, get_player_y=None, is_grounded=None,
                  max_sec: float = 0.45) -> bool:
        """等落地：有 is_grounded 就信它，没有就看 Y 不再变化。"""
        t0 = _now()
        last_y: Optional[float] = None
        while _now() - t0 < max_sec:
            if is_grounded is not None:
                try:
                    if is_grounded():
                        return True
                except Exception:
                    pass
            if get_player_y is not None:
                try:
                    y = get_player_y()
                except Exception:
                    y = None
                if y is not None:
                    if last_y is not None and abs(y - last_y) < 1.0 and _now() - t0 > 0.12:
                        return True
                    last_y = y
            time.sleep(0.02)
        # 超时：有 Y 回调时「没动」也算落地（可能是顶到天花板），没有回调只能赌
        return get_player_y is not None

    # ---------------------------------------------------------------- §4.3 下跳
    def down_jump(self, get_player_y: Optional[Callable[[], Optional[float]]] = None,
                  timeout_sec: Optional[float] = None) -> bool:
        """Down 稳定按住 → Alt → 松 Down → 验证下落 ≥ drop_min。

        冒险岛下跳的时序极严：先按 Down 再按 Alt，顺序反了就是普通跳跃。
        Alt 用端侧原子 PRESS，按下和抬起在同一次串口事务里完成。
        """
        c = self.c_dj
        timeout = float(c["timeout"] if timeout_sec is None else timeout_sec)
        self.stats["down"] += 1
        self.release_dir()
        y0 = self._safe_y(get_player_y)
        try:
            self._down("down")
            time.sleep(float(c["hold_down"]) + random.uniform(0.01, 0.02))
            self._tap_key(self.jump_key, c["hold_alt"])
            time.sleep(float(c["gap"]))
            self._up("down")
        except Exception as e:
            self.log("[动作] 下跳按键失败: %s" % e)
            try:
                self._up("down")
            except Exception:
                pass
            return False
        return self._verify_drop(get_player_y, y0, float(c["drop_min"]), timeout)

    def _verify_drop(self, get_y, y0, drop_min: float, timeout: float) -> bool:
        if get_y is None:
            time.sleep(min(0.45, timeout))
            return True                       # 没有坐标源，只能按下发成功算
        t0 = _now()
        best = y0
        while _now() - t0 < timeout:
            y = self._safe_y(get_y)
            if y is not None:
                if best is None:
                    best = y
                if y - best >= drop_min:
                    return True
                best = max(best, y)
            time.sleep(0.02)
        return False

    # ---------------------------------------------------------------- §4.4 爬绳
    def climb_ladder(self, ladder_x: float, target_y: Optional[float] = None,
                     get_player_x: Optional[Callable[[], Optional[float]]] = None,
                     get_player_y: Optional[Callable[[], Optional[float]]] = None,
                     get_is_climbing: Optional[Callable[[], bool]] = None,
                     platform_bounds: Optional[tuple] = None,
                     stop_event=None,
                     timeout_sec: Optional[float] = None) -> bool:
        """对齐 → 抓绳 → 往上爬 → 到顶翻越。返回是否爬上去了。"""
        c = self.c_climb
        timeout = float(c["climb_timeout"] if timeout_sec is None else timeout_sec)
        self.stats["climb"] += 1

        # 1) 水平对齐：远距离全速贴近，最后一段才点按微调
        #    文档只给了 tolerance=3，没说绳离得远要不要等更久。原来整段都用
        #    align_scale=0.4 点按，2026-12-02 实测点按只有 9.7px/s（全速 68），
        #    绳在 531px 外时要 55 秒，而超时按 125px/s 给 6.7 秒 —— 永远到不了，
        #    日志表现就是「CLIMB_UP 反复超时、人在半路走来走去」。
        #    现在拆两段：先全速走到 ±_COARSE_ALIGN，再用点按修最后几十 px。
        _COARSE_ALIGN = 12
        if get_player_x is not None:
            _cx = None
            try:
                _cx = get_player_x()
            except Exception:
                _cx = None
            _dist = abs(float(ladder_x) - float(_cx)) if _cx is not None else 0.0
            if _dist > _COARSE_ALIGN:
                _far_to = max(2.5, (_dist - _COARSE_ALIGN) / max(1.0, self.walk_speed) * 1.6)
                if not self.walk_to_x(ladder_x, get_player_x,
                                      tolerance=_COARSE_ALIGN,
                                      timeout_sec=_far_to, stop_event=stop_event,
                                      platform_bounds=platform_bounds):
                    return False
            # 精确段：距离 ≤12px 才点按。占空比 = duty×align_scale，
            # 速度也按这个折算（70×0.4×0.4≈11px/s），12px 约 1.7 秒，给 2 秒。
            # 容差 8：一帧 100ms 就走 7px，容差 3 会一直冲过头
            # （世界坐标实测精度 2~3px，不是按 canvas 量化 9px）。
            _fine_speed = max(1.0, self.walk_speed * float(self.c_walk["duty_scale"])
                              * float(c["align_scale"]))
            _fine_to = max(2.0, _COARSE_ALIGN / _fine_speed * 1.6)
            if not self.walk_to_x(ladder_x, get_player_x,
                                  tolerance=int(c["align_tol"]),
                                  timeout_sec=_fine_to, stop_event=stop_event,
                                  platform_bounds=platform_bounds,
                                  speed_scale=float(c["align_scale"])):
                return False

        # 2) 抓绳：按住 Up 150ms，看 is_climbing 或 Y 是否开始下降
        y0 = self._safe_y(get_player_y)
        try:
            self._down("up")
        except Exception as e:
            self.log("[动作] 按 up 失败: %s" % e)
            return False
        time.sleep(float(c["grab_hold"]))
        if not self._confirm_climb(get_player_y, get_is_climbing, y0):
            self._up("up")
            self.log("[动作] 抓绳失败（Y 未下降）@x=%.0f" % float(ladder_x))
            return False

        # 3) 爬行监控：每 100ms 看 Y 是否还在降；连续 2s 不动判脱绳
        t0 = _now()
        last_y = self._safe_y(get_player_y)
        last_move = _now()
        reached = False
        try:
            while _now() - t0 < timeout:
                if stop_event is not None and stop_event.is_set():
                    self._up("up")
                    return False
                y = self._safe_y(get_player_y)
                if y is not None:
                    if last_y is not None and y < last_y - 1.0:
                        last_move = _now()
                        last_y = y
                        if target_y is not None and y <= float(target_y) + 20:
                            reached = True
                            break
                    elif _now() - last_move > 2.0:
                        self.log("[动作] 爬绳停滞 2s，判脱绳 y=%s" % y)
                        break
                time.sleep(float(c["check_sec"]))
        finally:
            self._up("up")

        # 4) 到顶翻越：轻点起跳方向键，把人从绳子上挪到平台面
        if reached:
            time.sleep(float(c["top_hop"]))
            self._tap_key(self.jump_key, 0.04)
            time.sleep(0.05)
        return reached

    def _confirm_climb(self, get_y, get_climbing, y0) -> bool:
        if get_climbing is not None:
            try:
                if get_climbing():
                    return True
            except Exception:
                pass
        y1 = self._safe_y(get_y)
        if y0 is not None and y1 is not None:
            return y1 < y0 - 4.0
        return True          # 两种证据都没有：先当抓到，靠爬行监控兜

    # ---------------------------------------------------------------- 小工具
    def _tap_key(self, key: str, hold: float) -> None:
        try:
            self.driver.tap(key, hold=max(0.01, float(hold)))
        except Exception as e:
            self.log("[动作] tap %s 失败: %s" % (key, e))

    @staticmethod
    def _safe_y(get_y) -> Optional[float]:
        if get_y is None:
            return None
        try:
            v = get_y()
        except Exception:
            return None
        return None if v is None else float(v)

    def close(self) -> None:
        self.stop()

    def describe(self) -> str:
        s = self.stats
        return ("动作 走位 %d(成%d 中断%d 丢失%d 重发%d) 跳 %d 下跳 %d 爬绳 %d"
                % (s["walk"], s["walk_ok"], s["interrupt"], s["lost"],
                   s.get("rekey", 0), s["jump"], s["down"], s["climb"]))
