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
# 按键续命：全速段每隔这么久**无条件**重发一次 KD。
# 起因（2026-12-02 实测）：Pico 固件 code.py 里 `WATCHDOG = 2.0` —— 2 秒内没收到
# 任何新命令就 release_all()。原来 KD 只在「方向变化」时发一次，靠「发现 x 不动
# 才补发」兜底，于是每走 2.1 秒必被固件松手、再等 0.6 秒才发现：1000px 实测
# 停 4~5 次、每次 0.50~0.70s、间隔约 253px，正是用户说的「走走停停」。
# 重发 KD 在固件里是幂等置位（keys 是 set，重复 add 无副作用），所以不看位移、
# 定时续命更简单也更可靠。间隔取看门狗的 1/4 留余量。
_REFRESH_SEC = 0.45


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
        # `attack_delay` 不在这里读：节奏归 `CombatFSM`（tap 的冷却 / hold 的 0ms 干预），
        # 这一层只负责发键。原来这里有一个 `self.attack_delay`，全库没人用（2026-12-12 删）。

        self.c_walk = {"tolerance": 18, "timeout": 3.5, "safe_margin": 25,
                       "duty_scale": 0.4, "period": 0.01,
                       # 只在最后这么几像素才切点按减速（用户 2026-12-02：
                       # 走动走走停停）。原来取 tolerance*3=54px，一半路程都在点按。
                       "fine_px": 15.0,
                       # 方向滞回：视觉 x 抖动 ±10px，目标附近 dx 正负乱跳会让人
                       # 左右反复切键，原地抖。|dx| 小于它就保持当前方向。
                       "dir_hyst": 12.0}
        self.c_walk.update(cb.get("walk") or {})
        # run_delay 与 core/config.py 的 combat.jump.run_delay 必须同值（双源）。
        self.c_jump = {"run_delay": 0.12, "hold": 0.06, "land_wait": 0.85, "nudge": 0.04}
        self.c_jump.update(cb.get("jump") or {})
        # hold_down 与 core/config.py 的 combat.down_jump.hold_down 必须同值（双源）。
        # 0.06 → 0.10（2026-12-13）：实机 `x=1402` 两次 1px 没下去；虽然主因是
        # 滑行未停稳（已单独加 0.05s 停顿），但 Down 多按住 40ms 也顺手给容错。
        self.c_dj = {"hold_down": 0.10, "hold_alt": 0.08, "gap": 0.08,
                     "drop_min": 40, "timeout": 1.2}
        self.c_dj.update(cb.get("down_jump") or {})
        # 梯绳：对齐 → 起跳抓绳 → 每 100ms 看 Y 是否递减 → 顶部翻越
        # 2026-12-02 用户实机确认：绳/梯下端悬空 34~72px，站着按上够不着，必须起跳。
        # `confirm_sec` 是「起跳后等落定的时长」，不是原来的 grab_hold（按上 150ms 就看）。
        # `grab_lead` 是**起跳前先按住 ↑ 的提前量**：0.03s 只够 2 帧 @60fps，
        # 叠加串口拟人延时后游戏可能还没认成「按着」就收到 jump（2026-12-10 用户指出）。
        # 用户拍板 0.5s。斜跳单独用 diag_grab_lead —— 那条路人在冲线，等 0.5s 会跑过线。
        self.c_climb = {"align_tol": 8, "align_scale": 0.4, "grab_lead": 0.5,
                        "diag_grab_lead": 0.06,
                        "jump_tap": 0.05, "confirm_sec": 1.1, "grab_min_drop": 8.0,
                        "grab_retry": 0, "check_sec": 0.1, "climb_timeout": 8.0,
                        # 半路停滞（擦边吸附：贴住梯身但不爬）→ 松键重按救一次
                        "stuck_retry": 1, "stuck_relead": 0.12,
                        # 到顶容差：绳爬到平台底沿就顶住（实测脚底距台面 47~52px），
                        # 只认 target_y+20 会永远够不着，把到顶当脱绳。
                        "top_tol": 80.0,
                        # 到顶后继续按住 up 的时长：实测客户端会自己把人抬上台面，
                        # 一松手就挂在台面下沿（2026-12-02 截图）
                        "top_hold_sec": 0.45,
                        # 松手后等落定再读 y 的时长
                        "top_land_sec": 0.45,
                        # 验收容差：脚底离台面超过它就算没上去（原来不验收，谎报成功）。
                        # 12 → 18（2026-12-12 实机）：小地图 1 格 ≈ 16px，12 < 16
                        # 意味着**一格量化误差必然判失败**，构造性误报。实测
                        # `翻越后差 +15 判失败` 但人已经站上去了。放到 18（≈1.1 格），
                        # 2 格（32px）才是真挂绳上，仍拦得住。
                        "top_land_tol": 18.0,
                        # 到顶/脱绳判定：原来 0.8s（实测爬到绳顶后 y 只是不再变小，
                        # 0.8s 里有一半是白等）。0.45s 仍能区分「到顶」和「半路卡住」。
                        "stall_sec": 0.45,
                        # ---- 斜跳抓绳（文档外补丁，默认开；置 False 退回垂直抓绳）
                        # 起跳线设在绳前 diag_lead px（**这是视觉口径，不是真值**）。
                        # `walk_to_x` 的过线判定吃的是视觉 x，检测到过线时人已经冲过头
                        # 约 12px（实测 6 趟 lead=30：真值起跳距绳 6/17/18/20/32px，
                        # 只有 32px 那趟抓住，其余全是从绳子底下穿过去、高度还不够）。
                        # 而「抓住」的条件是：扫过绳身那一刻，y 已经升到绳底以上。
                        # 实测竖直上升 ~290px/s、水平 ~128px/s → 真值距离要 ≈ hang*0.44
                        # （L4 悬空 72px → 32px；x=336 那根悬空 42px → 18~30px）。
                        # 所以视觉 lead ≈ 真值需求 32 + 过冲 12 ≈ 45。
                        "diag_grab": True, "diag_lead": 45.0,
                        # 起跳后保持左右键的时长，之后立刻松（带着爬到一半会被拽下来）
                        "diag_release_sec": 0.30,
                        # **空中**带方向键的水平速度（px/s）。和 `pathfind.walk_speed`
                        # （地面实测 68）不是一回事：`_diag_grab` 里的 `early_x` 算地面
                        # 冲线用 walk_speed，而 `rel_sec` 算的是**离地之后**飞多宽，
                        # 必须用空中速度。同文件 `_lead_of` 的注释实测就是 128。
                        # 用 70 算会把 rel_sec 顶到 0.42s 上限，多按出 9~14px 过冲。
                        "air_speed": 128.0}
        self.c_climb.update(cb.get("climb") or {})

        # 当前按着的方向键（只跟踪一维左右，上下由爬绳/下跳自己管）
        self._dir_key: Optional[str] = None
        # 01 §7.1：运动学模型需要知道「推力方向」才能积分。这里只在方向真正
        # 变化时回调一次（-1/0/+1），由上层接到 HorizontalMotionModel.set_direction。
        self.dir_hook: Optional[Callable[[int], None]] = None
        # 转身回执（2026-12-11）：`face()` 的 tap 真发出去之后回调一次，
        # 参数 (key, hold_sec)。02 的 FacingEngine 靠它把朝向钉到该方向 ——
        # 这是朝向唯一确定性的来源，不经过画面、不经过系统键盘状态。
        self.face_hook: Optional[Callable[[str, float], None]] = None
        self.last_walk_priority_interrupted = False
        # 上一次 `walk_to_x` 为什么提前返回（2026-12-13）。
        # `last_walk_priority_interrupted` 只说「是不是让行」，其余失败（超时/丢人/
        # 被停止）在它眼里全一样，上层因此分不清该重试还是该记账。这里原样存
        # `_done` 的中文原因，让 `_run_edge` 按原因分流：
        #   · 让行中断 / 被停止 → 与地形无关，重试本段，**不计边失败**
        #   · 超时 / 丢人        → 真走不到，计边失败
        self.last_walk_fail = ""
        self.last_takeoff_x: Optional[float] = None
        self.stats = {"walk": 0, "walk_ok": 0, "jump": 0, "down": 0, "climb": 0,
                      "climb_retry": 0, "interrupt": 0, "lost": 0, "rekey": 0}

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
        """松方向键。**无条件**把左右各发一次抬起，不看 _dir_key。

        2026-12-10：原来只调 _set_dir(None)，而 _set_dir 有三处会让它变成空操作：
          · `if self._dir_key == key: return` —— 软件以为松开了，硬件还按着；
          · `_up` 抛异常被 `except Exception: pass` 吞掉 —— 串口丢一条命令；
          · 上面任一条发生后 `_dir_key` 已是 None，再调 release_dir 直接 return，
            **再也发不出第二次抬起**。
        实机表现：人一直朝一个方向走，走过短木板边缘掉下去，被吸到下一层，
        变成「走下来 → 吸错 → 再走下来」。串口 key_up 是幂等的，多发两条
        （约 2×1ms）换「永不残留」，值。
        """
        self._dir_key = None
        for k in ("left", "right"):
            try:
                self._up(k)
            except Exception:
                pass
        self._notify_dir()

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
        """瞬时转身（05 §5.2）。direction: 'left'/'right'/1/-1。

        发键成功后立刻回调 `face_hook(key, turn_tap)`：朝向由**这次真发出去的 tap**
        决定，不再靠视觉或运动学猜。tap 是幂等的 —— 不管人物此刻朝哪，按一次就一定
        转过去，所以回调值恒等于真实朝向。
        """
        key = "right" if direction in ("right", 1, True) else "left"
        try:
            self.driver.tap(key, hold=self.turn_tap)
        except Exception:
            return False
        if self.face_hook is not None:
            try:
                self.face_hook(key, self.turn_tap)
            except Exception as e:
                self.log("[动作] face_hook 失败: %s" % e)
        return True

    def attack(self) -> bool:
        """挥一刀/放一次技能。冷却由调用方（状态机）控制，这里只管按下去。"""
        try:
            self.driver.tap(self.attack_key, hold=0.06)
        except Exception:
            return False
        return True

    # ---------------------------------------------------- 长按攻击（2026-12-12）
    # `attack_mode="hold"` 用的两个原语。单独开方法而不是给 `attack()` 加
    # `hold=True` 参数：tap 路径是**原子**的（固件端 `PRESS` 按下抬起一气呵成），
    # 混进「按了不松」的语义会让所有调用点都得重新审一遍自己的释放责任 ——
    # 这类改动最容易漏出永久卡键，而卡键意味着人物无限挥砍、只能拔线。

    def attack_down(self) -> bool:
        """按住攻击键（不抬起）。抬起只由 `release_attack()` 负责。

        续命由调用方（`CombatFSM._hold_tick`）按 0.45s 重发本方法：固件 2.0s
        收不到任何命令会对所有按下的键 `release_all()`（`code.py:WATCHDOG`）。
        `KD` 是幂等的，重发不会抖，只是刷新固件的 `last_cmd`。
        """
        try:
            self.driver.key_down(self.attack_key)
            return True
        except Exception as e:
            self.log("[动作] 按住攻击键失败: %s" % e)
            return False

    def release_attack(self) -> None:
        """松攻击键。**无条件发** `KU`，不看软件以为自己按没按。

        照 `release_dir()` 的教训写（2026-12-10）：串口丢一条命令后，软件记的
        状态就和硬件对不上，任何「软件认为没按 → 跳过」的判断都会让键永久按着。
        `KU` 幂等，多发一条约 1ms，换永不残留。
        """
        try:
            self.driver.key_up(self.attack_key)
        except Exception:
            pass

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
                  interrupt: Optional[Callable[[], bool]] = None,
                  diag: Optional[Callable[[str], str]] = None) -> bool:
        """闭环走到 target_x。到了 True / 超时·中断·看不见人 False。

        返回 False 时方向键一定已经松开（除非 preserve），调用方不用再擦屁股。

        `diag`：失败日志的**附加归因**回调（返回已带前导空格的字符串，空串=不加）。
        只给 combat 用 —— 它能在 `[走位]` 那行后面补「距怪多远 / 同一目标第几次被
        打断」，这是判断「锁了 250~570px 外的远怪→走两步就被近怪打断」的唯一证据。
        **只读，不允许有副作用地改决策**；抛异常一律当没有。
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
            if early_takeoff_x is not None:
                # 起跳线不能被安全边距夹到内侧（2026-12-13，实机死锁）。
                # `early_takeoff_x` 的那条分支**只认过线、不认容差**（见下），
                # 而这里原来无条件把 target 夹进 [lo, hi]。台窄的时候起跳线就落在
                # 边距里，target 被夹到线内 2.5px：人走到 target 后 dx 翻号掉头，
                # 永远过不了线 → 超时 → 旧代码忽略失败直接硬跳 → `横移 +0`。
                # 实测 P14→P12 线 1395.5 被夹成 1398、P16→P17 线 1411.5 被夹成 1409，
                # 日志 `[走位] 目标+1398 实到+1497 差-99` 就是这个 1398。
                # 只放宽到能覆盖起跳线，边界保护本身不动（起跳线仍在平台内）。
                line = float(early_takeoff_x)
                lo = min(lo, line)
                hi = max(hi, line)
            target = min(max(target, lo), hi)

        self.stats["walk"] += 1
        self.last_walk_priority_interrupted = False
        self.last_walk_fail = ""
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
        # 按键续命计时：距上一次发 KD 过了多久（见 _REFRESH_SEC）。
        # 不看位移 —— 固件 2s 看门狗到点就松手，跟人有没有在动无关。
        refresh_t = t0

        def _done(ok: bool, why: str) -> bool:
            """诊断出口：只报告，不改任何决策。

            没有这行就只能看到「成/败」计数，不知道是走到一半超时、还是
            坐标一直在丢；05 §4.1 只给了 timeout 默认值，没给判定依据，
            实测必须靠这行区分「超时」和「容差没到」。

            2026-12-11 用户要求精简日志：**成功不写**。正常停靠一局几百次，
            每次一条「到达」纯噪音，成功数 `stats["walk_ok"]` 已经记着；
            这里只留异常（超时 / 让行中断 / 丢人）—— 真要查也是查这几类。
            """
            if ok:
                return True
            self.last_walk_fail = why
            dt = _now() - t0
            extra = ""
            if diag is not None:
                try:
                    extra = diag(why) or ""
                except Exception:
                    extra = ""          # 归因是诊断，绝不能因为它崩掉走位
            if x is None:
                self.log("[走位] 目标%+.0f | %.2fs %s（全程没读到坐标）%s"
                         % (target, dt, "到达" if ok else why, extra))
            else:
                self.log("[走位] 目标%+.0f 实到%+.0f 差%+.0f | %.2fs %s%s"
                         % (target, x, target - x, dt, "到达" if ok else why, extra))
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

                # 视觉 x 有 ±10px 抖动：目标附近 dx 会在正负之间跳，键跟着来回切，
                # 人就在原地抖（用户 2026-12-02 反馈「走走停停」的第二处来源）。
                # 已经朝某方向走、且 |dx| 还没超出滞回带时，保持当前方向不切。
                # 带子不小于容差：粗走位（tol 18）本来就靠容差吸收抖动，无需滞回；
                # 精细对齐（align_tol 8）才真正用得上它。
                hyst = max(float(c.get("dir_hyst", 12.0)), float(tol))
                want = "right" if dx > 0 else "left"
                if (self._dir_key in ("left", "right") and self._dir_key != want
                        and abs(dx) < hyst):
                    key = self._dir_key
                else:
                    key = want
                intent = 1 if key == "right" else -1
                # 全速 or 点按：只有「最后几像素减速」和「对齐/精细走位」才点按。
                # 提前起跳（05 §4.1 的 Early Takeoff Gate）时必须全速冲过线，
                # 点按会让人走走停停，到不了起跳速度，所以这里禁用自动占空比。
                fine = speed_scale < 0.999 or (abs(dx) < float(c.get("fine_px", 15.0))
                                               and early_takeoff_x is None)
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
                    # ---- 按键续命（见文件头 _REFRESH_SEC 的说明）
                    # 方向刚变时刷新计时（那一拍已经发过 KD），之后无条件每
                    # _REFRESH_SEC 重发一次，压住固件 2s 的看门狗。
                    if was != key:
                        refresh_t = now
                    elif now - refresh_t > _REFRESH_SEC:
                        try:
                            self._down(key)
                            self.stats["rekey"] += 1
                        except Exception as e:
                            self.log("[动作] 重发 %s 失败: %s" % (key, e))
                        refresh_t = now
                time.sleep(period)
        finally:
            # 原来还挂着 `and self._dir_key`：_dir_key 为 None 时跳过释放，
            # 可那正是「串口丢过抬起命令、软件状态已清、硬件还按着」的现场。
            # release_dir 现在无条件发，多跑一次没有副作用。
            if not preserve_direction_on_arrival:
                self.release_dir()

    # ---------------------------------------------------------------- §4.2 跑跳/原地跳
    def jump_step(self, direction=None, stationary: bool = False,
                  get_player_y: Optional[Callable[[], Optional[float]]] = None,
                  is_grounded: Optional[Callable[[], bool]] = None,
                  wait_land: bool = True,
                  hold_after: bool = False,
                  get_player_x: Optional[Callable[[], Optional[float]]] = None,
                  need_dist: Optional[float] = None,
                  tag: str = "") -> bool:
        """跑跳接力 / 原地跳。

        direction 给了就保持该方向跑起来再跳（跑跳）；`stationary=True` 或没给
        direction 时原地跳，可选地在空中轻点方向微调。

        get_player_x / tag 只用于打一行轨迹日志（起跳 x → 落定 x）。2026-12-10
        之前 jump_step 一行日志都不打，于是「跳了没落到平台上」和「压根没跳、
        被方向键走着掉下去」在日志里长得一模一样，P4→P5 那个 1 成 32 败的边
        因此被误判了三轮。
        """
        c = self.c_jump
        self.stats["jump"] += 1
        key = None
        if direction is not None:
            key = "right" if direction in ("right", 1, True) else "left"

        x0 = self._safe_x(get_player_x)
        if stationary or key is None:
            self.release_dir()
            self._tap_key(self.jump_key, c["hold"])
            if key is not None:
                time.sleep(c["nudge"])
                self._tap_key(key, c["nudge"])
        else:
            # 助跑时长按**这条边实际需要的水平位移**给（2026-12-13，方案 A，与
            # `drop_min` 同一套「按边算」范式）：全局 0.12 是照 P5→P8（需 60.5px）
            # 定的，但 P4→P2 只要 13px —— 同一份助跑让它冲过头，落定 273 vs 落点
            # 239（+47）越出台面判失败，连败 6 次并与 P6→P4 组成 20 秒弹跳死循环。
            #
            # 公式 `0.02 + (need-20)/400`，再夹到 [0.02, run_delay]：
            #   need 13~20 → 0.02（短边不冲）；need 40 → 0.07；need ≥60.5 → 0.12（满）。
            # **分母为什么是 400 不是 700**：按 700 算 60.5px 只有 0.078s，
            # 比上一轮的 0.12 短 42ms —— P5→P8 本来就卡在「能力 56px vs 需要 60.5px」
            # 的边界上，助跑再短一点等于确定过不去。400 让 ≥60px 的边保住满额助跑，
            # 只有真正短的边才降。
            rd = float(c["run_delay"])
            if need_dist is not None:
                rd = min(rd, max(0.02, 0.02 + (float(need_dist) - 20.0) / 400.0))
            self._set_dir(key)
            time.sleep(rd)
            self._tap_key(self.jump_key, c["hold"])

        if not wait_land:
            return True
        ok = self.wait_land(get_player_y, is_grounded, c["land_wait"])
        if not hold_after:
            self.release_dir()
        if x0 is not None:
            x1 = self._safe_x(get_player_x)
            self.log("[动作] %s起跳 x=%.0f → 落定 %s（横移 %s，落地=%s）%s"
                     % ("原地" if (stationary or key is None) else ("向右跑跳" if key == "right" else "向左跑跳"),
                        x0,
                        "?" if x1 is None else "x=%.0f" % x1,
                        "?" if x1 is None else "%+.0f" % (x1 - x0),
                        "是" if ok else "否",
                        (" " + tag) if tag else ""))
        return ok

    def wait_land(self, get_player_y=None, is_grounded=None,
                  max_sec: float = 0.85) -> bool:
        """等落地：有 is_grounded 就信它，没有就看 Y 不再变化。

        2026-12-10 修掉两个「空中就判落地」的出口（实机 P4→P5 历史 1 成 32 败）：
          1) 原来只要 >0.12s 且相邻两帧 |Δy|<1.0 就 return True。黄点一格 16.09px，
             起跳初段 y 本来就不动，0.12s 时人还在上升期 —— 而 jump_step 拿到 True
             立刻 release_dir()，半空松方向键，水平速度当场清零，跑跳飞不到对面。
          2) 循环超时后无条件 return True（只要给了 get_player_y）。跳跃滞空实机
             0.6~0.7s，而 land_wait 只给 0.45s，必然走这个出口，等于「永远提前松键」。
        现在：连续 3 帧不动（约 60ms，跨过一格量化）且已过 0.30s 才认落地；
        超时返回 False 让上层知道没等到，而不是假装成功。
        """
        t0 = _now()
        last_y: Optional[float] = None
        still = 0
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
                    if last_y is not None and abs(y - last_y) < 1.0:
                        still += 1
                        if still >= 3 and _now() - t0 > 0.30:
                            return True
                    else:
                        still = 0
                    last_y = y
            time.sleep(0.02)
        return False

    # ---------------------------------------------------------------- §4.3 下跳
    def down_jump(self, get_player_y: Optional[Callable[[], Optional[float]]] = None,
                  timeout_sec: Optional[float] = None,
                  drop_min: Optional[float] = None) -> bool:
        """Down 稳定按住 → Alt → 松 Down → 验证下落 ≥ drop_min。

        冒险岛下跳的时序极严：先按 Down 再按 Alt，顺序反了就是普通跳跃。
        Alt 用端侧原子 PRESS，按下和抬起在同一次串口事务里完成。

        `drop_min` 默认取 `c_dj["drop_min"]`（全局 40）。**按边的实际落差传更小的值**
        （2026-12-13）：落差 33.5px 的边卡在全局 40 上是构造性必失败 ——
        P6→P7 实测掉了 28px 却报「需 40 失败」，跟「16px 台层距当成掉层」是同一类
        阈值拍脑袋。调用方按 `min(40, max(8, 落差×0.7))` 算，本函数只负责用。
        """
        c = self.c_dj
        dmin = float(c["drop_min"] if drop_min is None else drop_min)
        timeout = float(c["timeout"] if timeout_sec is None else timeout_sec)
        self.stats["down"] += 1
        self.release_dir()
        # 先让水平滑行归零再按 Down（2026-12-13 实机）：`x=1402` 两次
        # `下跳 y=1590→1591（1px）失败`，而邻点 `x=1524/1571` 一次成功。
        # 原来 `release_dir()` 后**零间隔**就 `_down("down")`，人还在惯性滑行，
        # 客户端会把这次 Down 当成"走中按 Down"（= 什么都不做），随后 Alt 就是
        # 普通上跳 —— 但日志里 y 只动 1px，看起来像"没跳"而不是"跳了没下去"。
        # 50ms 足够把滑行吃掉（走速 60~92px/s，50ms ≈ 3~5px），也比单纯拉长
        # `hold_down` 更治本（后者只保证 Down 按得够久，不保证按的时候人已停稳）。
        time.sleep(0.05)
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
        return self._verify_drop(get_player_y, y0, float(dmin), timeout)

    def _verify_drop(self, get_y, y0, drop_min: float, timeout: float) -> bool:
        if get_y is None:
            time.sleep(min(0.45, timeout))
            return True                       # 没有坐标源，只能按下发成功算
        t0 = _now()
        best = y0                  # 观测到的最低点（y 越大越往下）
        first = None               # y0 缺失时的替代基准
        ok = False
        while _now() - t0 < timeout:
            y = self._safe_y(get_y)
            if y is not None:
                if best is None:
                    best = y
                    first = y
                # 两处顺序/口径都必须这么写（2026-12-10 用户抓出来的 bug）：
                # ① **先更新 best、再判**。原来是 `if y - best >= drop_min: ok=True; break`
                #    写在 `best = max(best, y)` 前面，一次跳变就成功的帧会直接 break，
                #    best 还停在旧值 —— 日志打字「下跳 y=109→109（0px，需 40）成功」，
                #    判据其实没问题、只是日志少更新了一拍，但它把人骗去查错地方。
                # ② **按「相对基准的总落差」判，不能按逐帧差**。逐帧判时 best 会一路
                #    追着人往下跑（109→130→155），单步差永远凑不够 40px，
                #    真掉下去了反而报失败。
                best = max(best, y)
                ref = y0 if y0 is not None else first
                if ref is not None and best - ref >= drop_min:
                    ok = True
                    break
            time.sleep(0.02)
        # 原来这里一行日志都没有：下跳到底掉没掉、掉了多少，日志里查不到，
        # 只能从「下一段又变成 CLIMB_UP」反推失败。2026-12-10 补上。
        ref = y0 if y0 is not None else first
        drop = (best - ref) if (best is not None and ref is not None) else 0.0
        self.log("[动作] 下跳 y=%s→%s（%.0fpx，需 %.0f）%s"
                 % ("?" if ref is None else "%.0f" % ref,
                    "?" if best is None else "%.0f" % best,
                    drop, drop_min, "成功" if ok else "失败"))
        return ok

    # ---------------------------------------------------------------- §4.4 爬绳
    def _align_ladder(self, ladder_x, get_player_x, platform_bounds, stop_event,
                      interrupt=None) -> bool:
        """水平对齐到绳/梯的 X：远距离全速贴近，最后一段才点按微调。

        文档只给了 tolerance=3，没说绳离得远要不要等更久。原来整段都用
        align_scale=0.4 点按，2026-12-02 实测点按只有 9.7px/s（全速 68），
        绳在 531px 外时要 55 秒，而超时按 125px/s 给 6.7 秒 —— 永远到不了，
        日志表现就是「CLIMB_UP 反复超时、人在半路走来走去」。
        现在拆两段：先全速走到 ±_COARSE_ALIGN，再用点按修最后几十 px。
        """
        if get_player_x is None:
            return True
        c = self.c_climb
        _COARSE_ALIGN = 12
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
                                  platform_bounds=platform_bounds,
                                  interrupt=interrupt):
                return False
        # 精确段：距离 ≤12px 才点按。占空比 = duty×align_scale，
        # 速度也按这个折算（70×0.4×0.4≈11px/s），12px 约 1.7 秒，给 2 秒。
        _fine_speed = max(1.0, self.walk_speed * float(self.c_walk["duty_scale"])
                          * float(c["align_scale"]))
        _fine_to = max(2.0, _COARSE_ALIGN / _fine_speed * 1.6)
        _tol = int(c["align_tol"])

        # 走完不算完：松键后还有滑行，视觉网格也要跳一格才反映真实位置。
        # 所以每一步都是「走 → 等停稳 → 复核」，差得远就再来一次。
        # 2026-12-02 实测：不复核时从左边过来真值过冲到 690~698（偏 15~23px），
        # 起跳碰不到绳，抓绳成败纯看运气。
        for attempt in range(2):
            ok = self.walk_to_x(ladder_x, get_player_x,
                                tolerance=_tol,
                                timeout_sec=_fine_to, stop_event=stop_event,
                                platform_bounds=platform_bounds,
                                speed_scale=float(c["align_scale"]),
                                interrupt=interrupt)
            if not ok:
                # 最后 12px 微调被让行（盒内有怪）/ 被暂停打断：这不是「还没对齐」，
                # 是这一趟根本不该继续往下走。直接退出去，让 climb_ladder → _run_edge
                # 按 None 原地重试同一条边（不罚边）。原来这里吞掉返回值，照样
                # _settle_x 白等 0.3s、再 return True，climb_ladder 就带着被打断的
                # 位置硬按 up 起跳 —— 必空，而且看上去像「抓绳失败」。
                why = str(getattr(self, "last_walk_fail", "") or "")
                if why.startswith("让行中断") or why.startswith("被停止"):
                    return False
            x = self._settle_x(get_player_x)
            if x is None:
                return True               # 读不到坐标，交给上层按原有节奏走
            dx = abs(float(ladder_x) - float(x))
            if dx <= _tol:
                self.log("[动作] 对齐停稳 x=%.0f 差 %+.0f（容差 %d）"
                         % (float(x), float(ladder_x) - float(x), _tol))
                return True
            self.log("[动作] 对齐复核 x=%.0f 差 %+.0f > %d，第%d次重来"
                     % (float(x), float(ladder_x) - float(x), _tol, attempt + 1))
        # 两轮还差：说明视觉网格就是落不到同一格（16px 量化），
        # 继续磨只会耗光超时，交给抓绳试一次比原地空转划算。
        self.log("[动作] 对齐两轮未收敛，仍按当前 x 起跳")
        return True

    def _grab_ladder(self, get_y, y0, stop_event) -> bool:
        """按住上 → 起跳 → 等落定，返回是否抓住绳。

        2026-12-02 用户实机确认（截图 + 实测）：这张图 8 根绳/梯的下端全部
        悬空 34~72px（顶端都精确接在上方面，差 2px），**站着按上够不着，
        必须跳起来碰到绳子**。18 次实跑全是「对齐到 ±2px → 按上 → Y 未下降」，
        一次没成过，换层因此永远卡在第一条边。

        判据只能看「跳完之后 Y 落在哪」：起跳上升阶段 Y 本来就变小，
        原来「Y 降 4px 就算抓住」在这里必然误判成成功，然后进爬行监控空等 2s。
        """
        c = self.c_climb
        # 时序必须「先按 ↑、再跳」（2026-12-10 用户明确）：跳起来才按上的话，
        # 人在空中撞到绳也挂不住 —— 客户端要在起跳那一刻就已经认为「按着上」。
        # 提前量 0.5s（用户拍板）。副作用是这段时间里人**可能自己就上绳了**
        # （梯底不悬空、或站得刚好），这时再按跳 = 挂绳按跳，会把人从绳上跳下来。
        # 所以等完之后先看 y 有没有开始降，已经在爬就不跳。
        lead = float(c.get("grab_lead", 0.5))
        t_up = _now()
        try:
            self._down("up")
        except Exception as e:
            self.log("[动作] 按 up 失败: %s" % e)
            return False
        y_wait = self._safe_y(get_y)
        time.sleep(lead)
        y_now = self._safe_y(get_y)
        self.log("[动作] 起跳前已按住 up %.0fms（要求 %.0fms）"
                 % ((_now() - t_up) * 1000.0, lead * 1000.0))
        # 注意门限 lead >= 0.15：0.03s 那种短提前量下人不可能真爬出一截，
        # 这时候的 y 变化只可能是抖动/误读，据此跳过起跳等于白白错过一次抓绳。
        if (lead >= 0.15 and y_wait is not None and y_now is not None
                and y_now < y_wait - float(c.get("grab_min_drop", 8.0))):
            self.log("[动作] 按上就已经在爬了（y %.0f→%.0f），不按跳（挂绳按跳=跳离）"
                     % (y_wait, y_now))
            return True
        self._tap_key(self.jump_key, float(c.get("jump_tap", 0.05)))
        return self._await_grab(get_y, y0, stop_event)

    def _await_grab(self, get_y, y0, stop_event) -> bool:
        """起跳之后等落定，判「挂上绳没有」。调用前必须已经按 up 并跳过。"""
        c = self.c_climb
        t_end = _now() + float(c.get("confirm_sec", 1.1))
        y_end = y0
        y_min = y0
        # 这段等待最长 1.1s，期间一条命令都不发；实测「按下 up → 确认」之间
        # 已经量到 1.67s 的间隔（再把 jump 的 PRESS 算进来还没超），但离固件
        # 2s 看门狗只剩 0.3s 余量。这里也按 _REFRESH_SEC 续，三处间隔才统一。
        refresh_t = _now()
        while _now() < t_end:
            if stop_event is not None and stop_event.is_set():
                break
            if _now() - refresh_t > _REFRESH_SEC:
                try:
                    self._down("up")
                    self.stats["rekey"] += 1
                except Exception as e:
                    self.log("[动作] 重发 up 失败: %s" % e)
                refresh_t = _now()
            v = self._safe_y(get_y)
            if v is not None:
                y_end = v
                if y_min is None or v < y_min:
                    y_min = v
            time.sleep(0.04)

        # 遥测（2026-12-02）：分辨两种长得一模一样的失败——「跳跃压根没生效」
        # 和「跳了但没咬住绳」。两者终态 y 相同，区别只在起跳中途的最低点：
        # 正常起跳会抬 40~70px，按键没进游戏则 y 全程不动。
        rise = None
        if y0 is not None and y_min is not None:
            rise = float(y0) - float(y_min)
        self.log("[动作] 抓绳遥测 起跳y=%s 最低y=%s 落定y=%s 幅度=%s"
                 % (("--" if y0 is None else "%.0f" % y0),
                    ("--" if y_min is None else "%.0f" % y_min),
                    ("--" if y_end is None else "%.0f" % y_end),
                    ("?" if rise is None else "%.0f" % rise)))
        if rise is not None and rise < 4.0:
            self.log("[动作] 跳跃未生效：Y 全程没动（按键没进游戏，或游戏内跳跃键不是当前设定）")

        if y0 is None or y_end is None:
            self.release_dir()
            return True          # 读不到 Y：交给爬行监控兜（2s 不动会被判脱绳）
        ok = float(y_end) < float(y0) - float(c.get("grab_min_drop", 8.0))
        if ok:
            # 起跳期残留的左右键会让人爬到一半从绳上掉下来（实测横漂 80~190px）。
            # 只松左右，**不能 release_all** —— up 是爬绳的持续按键，松了人就滑下去。
            self.release_dir()
        return ok

    def _lead_of(self, hang: Optional[float]) -> float:
        """横扫的起跳距（视觉口径）：真值 ≈ 悬空高度 × 0.44，再加过冲 pad。

        抓住的条件是「扫过绳身那一刻 y 已经升到绳底以上」（见 c_climb 里 diag_lead
        的长注释）：竖直上升 ~290px/s、水平 ~128px/s，悬空 72px 的绳要 32px 真值。

        **hang 必须是「平台面 − 梯底 y2」，不能拿黄点 y 算**：黄点比脚底高
        bias（本图 51px），用它算会把遗迹之墓4 L2 的 76 算成 25，起跳线贴到绳口，
        人还没加速就跳 —— 反而更抓不住（2026-12-10 差 1px 也走过这个坑）。

        实测这批梯绳：L2 悬空 76→lead 45（和老常量一样，所以这轮卡死**不是** lead
        的问题，是轴偏了）；L3 悬空 5→18、L10 悬空 69→42 —— 一个常数绑不住两头。
        拿不到 hang（老调用方、自测）时才退回 diag_lead。
        """
        c = self.c_climb
        if hang is None:
            return float(c.get("diag_lead", 45.0))
        k = float(c.get("lead_hang_k", 0.44))
        pad = float(c.get("lead_pad", 12.0))
        lo = float(c.get("lead_min", 18.0))
        hi = float(c.get("lead_max", 60.0))
        return max(lo, min(hi, max(0.0, float(hang)) * k + pad))

    def _diag_grab(self, ladder_x: float, x0: float, get_x, get_y,
                   platform_bounds, stop_event, lead: Optional[float] = None,
                   interrupt=None) -> bool:
        """斜跳抓绳（**文档外补丁**，`diag_grab` 开关控制，默认开）。

        05 §4.4 写的是「对齐到梯子 x0 → 起跳抓绳」。但 2026-12-02/03 实测：
        对齐要「点按微调 + 等停稳 0.30s + 复核」0.5~1.1s 才收敛，人站在绳口
        当活靶子，被打一次就得整段重来；而且视觉 16px 量化让停稳精度只有
        ±10px，抓绳成败看运气。

        这里改成：全速冲到「绳前 lead px」的起跳线，**带着方向键**直接起跳，
        靠水平初速度在空中扫过绳身挂上去 —— 容错从「停在 ±3px 绳宽内」变成
        「整段绳身扫过就行」，人也不停。起跳后 `diag_release_sec` 内必须把
        左右摘掉：带着方向键爬到一半会被拽下来（实测横漂 80~190px）。

        2026-12-10 两个修正（用户盯出来的坑）：
          · **到线后必须把方向键重新朝向梯子**。往回退起跳线时 `walk_to_x` 是
            `preserve_direction_on_arrival=True`，会把「退回来时那个反方向键」
            留在手上，直接起跳就一脚背对梯子跳走，扫不到绳身。
          · lead 可外部传入（按悬空高度算），不再固定 45。

        **顺序**（2026-12-13 反转，见 `climb_ladder` 步骤 1 注释）：现在是「先横扫
        后垂直原地跳」，不再是 12-10 的「垂直优先、横扫兜底」。

        2026-12-13 晚三项修正（22:35 实跑日志定案）：
          · 助跑段**不接让行 interrupt**：308px 的助跑挂上它 0.08s 就被截胡，
            5 次助跑 4 次「让行中断」，一次没跑到线（唯一走到线的那次成功了）。
          · `rel_sec` 分母换成**空中**速度 `air_speed`（128）：原来除地面 walk_v=70，
            lead=45 会算出 0.68s 顶到 0.42 上限，多按出 9~14px。
          · takeoff 被平台边夹到**绳的对侧**时直接放弃斜跳（`(ladder_x-takeoff)*side
            <= 0`），交回垂直原地跳，不再「先走过绳再往外跳空」。
        """
        c = self.c_climb
        lead = float(lead if lead is not None else c.get("diag_lead", 45.0))
        side = 1.0 if float(ladder_x) >= float(x0) else -1.0
        takeoff = float(ladder_x) - side * lead
        lo = hi = None
        # 起跳线不能落到平台外（safe_margin 内），否则会冲下平台。
        # 极窄台（宽 < 2*margin）lo > hi 时取中点 —— 与 walk_to_x 内部同口径，
        # 不能「夹不进去就干脆不夹」，那条路会让起跳线落到平台外。
        if platform_bounds:
            margin = float(self.c_walk.get("safe_margin", 25.0))
            lo = float(platform_bounds[0]) + margin
            hi = float(platform_bounds[1]) - margin
            if lo > hi:
                lo = hi = 0.5 * (float(platform_bounds[0]) + float(platform_bounds[1]))
            takeoff = min(max(takeoff, lo), hi)
            # 夹紧后**不能落到绳的另一侧**：那等于「先走过绳再往外跳空」。
            # 只有台边绳（ladder_x 落在 margin 带里）才会出现，正常 takeoff 恒在
            # 绳的来向侧，差值 = lead > 0。
            if (float(ladder_x) - takeoff) * side <= 0.0:
                self.log("[动作] 斜跳起跳线被平台边夹到绳对侧（起跳%.0f 绳%.0f），改原地垂直"
                         % (takeoff, float(ladder_x)))
                return False

        up_lead = float(c.get("diag_grab_lead", 0.06))
        walk_v = max(60.0, float(self.walk_speed))
        # 空中水平速度（见默认表 air_speed 的注释）。ground 用 walk_v，air 用 air_v。
        air_v = max(60.0, float(c.get("air_speed", 128.0)))
        # 正向门线**先无条件算出来**：`_back` 必须和 `walk_to_x` 用同一条门线判，
        # 否则 x0 落在 (early_x, takeoff] 那 4.2px 区间时两边判据打架 ——
        # `_back` 说「正向」，而 walk_to_x 按 early_x 在背后算出 side=-1，
        # crossed 恒为假，人在 955 附近左右震荡直到退回 early_x，起跳时速度≈0。
        early_fwd = takeoff - side * min(lead * 0.5, walk_v * up_lead)
        if lo is not None:
            early_fwd = min(max(early_fwd, lo), hi)

        # 人已经越过起跳门线（离梯子太近）→ 这一趟是「往回退」。
        # 原来这种情况被 climb_ladder 的 far_enough 挡掉、直接退回原地直跳，
        # 于是「差 5px 没进判定区 → 原地跳 8 次全空」死循环。现在照样退回去扫。
        _back = (float(x0) - early_fwd) * side > 0.0
        if _back:
            # 先退后跳：多退一段作为加速助跑区，切回正方向后加速再跳
            retreat = takeoff - side * 18.0
            if lo is not None:
                retreat = min(max(retreat, lo), hi)
            self.log("[动作] 离梯太近（x=%.0f 起跳线=%.0f），先退至%.0f再加速横扫"
                     % (float(x0), takeoff, retreat))
            walk_target = retreat
            early_x = retreat
        else:
            # 正向冲线：提前 up_lead 对应的距离触发到达，避免等 up 时二次过冲
            walk_target = takeoff
            early_x = early_fwd

        # 起跳线在背后（人已经冲过线）时 walk_to_x 会立刻返回，正好等于原地斜跳
        to = max(1.5, abs(walk_target - float(x0)) / walk_v * 2.0 + 0.6)
        # **助跑段不接让行中断**（2026-12-13 实跑 22:35 定案）：从 x=740 跑向 1048
        # 的绳，助跑 308px 按 68px/s 要 4.5s，挂上 `interrupt` 后 0.08s 就被攻击盒内
        # 的贴身怪截胡 —— 5 次助跑 4 次「让行中断」，一次都没跑到起跳线。
        # 垂直对齐（`_align_ladder`）只有几十 px，仍接 interrupt；这条长动作不接。
        # `stop_event`（暂停/失焦/急停）照旧生效，所以不会变成停不下来。
        if not self.walk_to_x(walk_target, get_x, tolerance=3,
                              early_takeoff_x=early_x,
                              preserve_direction_on_arrival=True,
                              timeout_sec=to, stop_event=stop_event,
                              platform_bounds=platform_bounds,
                              interrupt=None):
            self.log("[动作] 斜跳助跑没到线（%.0f）" % walk_target)
            return False

        # 方向键必须朝梯子：退回来时手上按的是反方向（见 docstring）。
        # 同一方向时 _set_dir 是空操作，不额外刷串口。
        self._set_dir("right" if side > 0 else "left", intent=int(side))
        if _back:
            time.sleep(float(c.get("diag_back_accel", 0.18)))
        y0 = self._safe_y(get_y)
        self.log("[动作] 斜跳 起跳x=%.0f 绳=%.0f 提前量=%.0f 来向=%s%s"
                 % (takeoff, float(ladder_x), lead, "右" if side > 0 else "左",
                    " 退" if _back else ""))
        try:
            self._down("up")          # 起跳前先按住上（见 _grab_ladder 的时序说明）
        except Exception as e:
            self.log("[动作] 按 up 失败: %s" % e)
            return False
        time.sleep(up_lead)
        self._tap_key(self.jump_key, float(c.get("jump_tap", 0.05)))
        # 按 lead 动态算松左右键时机，扫过绳轴即松。分母是**空中**速度：
        # 用地面 70 会让 lead=45 算出 0.68s → 顶到 0.42s 上限，多按 9~14px。
        rel_sec = float(c.get("diag_release_sec", 0.30))
        rel_sec = max(0.16, min(0.42, lead / air_v + 0.04, rel_sec + 0.12))
        time.sleep(rel_sec)
        self.release_dir()            # 只松左右，up 保留
        return self._await_grab(get_y, y0, stop_event)

    def _grab_ladder_down(self, get_y, stop_event=None,
                          hold: float = 0.40) -> bool:
        """向下抓绳：站在台面/绳顶时按住 Down，顺着绳子滑下去。

        和 `_grab_ladder`（按 Up + 起跳）完全相反 —— 绳是从台面穿下去的，
        向下不需要跳，按住 Down 就会抓住下滑。判据是 y **变大**（屏幕更靠下）。
        按住不放由调用方的爬行监控接着维持（含 2s 看门狗重发）。
        """
        y0 = self._safe_y(get_y)
        try:
            self._down("down")
        except Exception as e:
            self.log("[动作] 按下 Down 抓绳失败: %s" % e)
            return False
        t0 = _now()
        ok = False
        while _now() - t0 < float(hold):
            if stop_event is not None and stop_event.is_set():
                break
            y = self._safe_y(get_y)
            if y is not None and y0 is not None and y > y0 + 1.0:
                ok = True
                break
            time.sleep(0.03)
        y1 = self._safe_y(get_y)
        self.log("[动作] 向下抓绳%s y=%s→%s"
                 % ("成功" if ok else "按 Down 后没下滑",
                    "?" if y0 is None else "%.0f" % y0,
                    "?" if y1 is None else "%.0f" % y1))
        return ok

    def _wait_still(self, get_y, seconds: float, need: int = 3,
                    eps: float = 1.0) -> Optional[float]:
        """等 y 真正停稳（连续 need 帧变化 ≤ eps），返回最后的读数。

        `_wait_on_floor` 是「贴住台面就提前走」的单边判据，只适合向上翻越；
        向下落定时没有「贴台面」这种参照（人可能停在绳底、也可能站上台面），
        只能用「不动了」来判。
        """
        t_end = _now() + float(seconds)
        last = None
        stable = 0
        while _now() < t_end:
            y = self._safe_y(get_y)
            if y is not None:
                if last is not None and abs(float(y) - float(last)) <= float(eps):
                    stable += 1
                    if stable >= int(need):
                        return y
                else:
                    stable = 0
                last = y
            time.sleep(0.03)
        return last

    def _wait_on_floor(self, get_y, target_y, seconds: float,
                       tol: float) -> Optional[float]:
        """每 30ms 看一眼 y，已经站稳在台面（y 不低于台面 - tol 且不动）就提前退出。

        2026-12-03 实测：到顶后「保持 up 0.45s」+「松手落定 0.45s」两段固定
        死等，实际站上台面往往只要 0.1~0.2s，白等 0.6~0.8s。有 stop 条件
        就轮询；`target_y` 为 None 时退化成纯等待（保持原行为）。

        **判据是单边的**（2026-12-03 修，与下面翻越验收同口径）：
        只防「人挂在台面**下面**」（y 比台面大 = 屏幕更靠下）；y 比台面小多少都
        放行。原来写的是 `abs(y - target_y) <= tol`，而高层平台视觉 Y 有负向死区
        （实测 P12 差 -22、P18 差 -31），`abs` 恒 > 12 → 提前退出条件**永远为假**，
        两段各死等满 0.45s，爬一次绳白站 0.9s。
        """
        t_end = _now() + float(seconds)
        last = None
        stable = 0
        while _now() < t_end:
            y = self._safe_y(get_y)
            if y is not None:
                if (target_y is not None
                        and (float(y) - float(target_y)) <= float(tol)):
                    if last is not None and abs(float(y) - float(last)) <= 1.0:
                        stable += 1
                        if stable >= 2:
                            return y
                    else:
                        stable = 0
                last = y
            time.sleep(0.03)
        return last

    def slide_down_rope(self, get_y, stop_event=None,
                        timeout_sec: Optional[float] = None,
                        stall_sec: float = 0.5) -> bool:
        """脱绳专用：按住 Down 顺着绳滑到停住，然后松键。返回「确实往下滑过」。

        为什么单开一个轻量方法，不复用 `climb_ladder(direction="down")`：
          · 定点遇到的是「人在绳上、但不知道要去哪一层」—— 没有 target_y，
            走 climb_ladder 会一路报到端判据，日志全是假的；
          · climb_ladder 还要对齐/抓绳/翻越三段，人在绳上时这些全是无效动作。
        这里只做一件事：滑到不动为止。定点回位先用它把人从绳上弄下来，下一拍
        吸附恢复成平台，再按正常流程判层（2026-12-10 实跑：人挂在 L8 绳顶，
        定点按 x 横走 3×3.7s 全超时，脱困随机跳把人甩到 P1）。

        看门狗：固件 2s 不收键会自己松手，长绳下滑必须按 `_REFRESH_SEC` 续按，
        否则人停在半截绳上，下一拍还是 climbing，看起来像「怎么都下不来」。
        `finally` 里无条件抬起，异常/中断也不留一个按住的 Down。
        """
        c = self.c_climb
        to = float(timeout_sec if timeout_sec is not None
                   else c.get("climb_timeout", 6.0))
        y0 = self._safe_y(get_y)
        moved = False
        try:
            try:
                self._down("down")
            except Exception as e:
                self.log("[动作] 按下 Down 脱绳失败: %s" % e)
                return False
            refresh_t = _now()
            t0 = _now()
            last = y0
            last_move = _now()
            while _now() - t0 < to:
                if stop_event is not None and stop_event.is_set():
                    break
                if _now() - refresh_t > _REFRESH_SEC:
                    try:
                        self._down("down")
                        self.stats["rekey"] += 1
                    except Exception as e:
                        self.log("[动作] 重发 down 失败: %s" % e)
                    refresh_t = _now()
                y = self._safe_y(get_y)
                if y is not None and last is not None:
                    if y > last + 1.0:
                        moved = True
                        last = y
                        last_move = _now()
                    elif _now() - last_move > stall_sec:
                        # 不动了：滑到绳底/站上台面，或者压根没抓住绳
                        break
                time.sleep(float(c.get("check_sec", 0.03)))
        finally:
            self._up("down")
        # 松手后等停稳再报数：刚离绳那两帧还在空中，读数是半截的
        self._wait_still(get_y, float(c.get("down_land_sec", 0.8)))
        y1 = self._safe_y(get_y)
        self.log("[动作] 脱绳下滑 y=%s→%s %s"
                 % ("?" if y0 is None else "%.0f" % y0,
                    "?" if y1 is None else "%.0f" % y1,
                    "成功" if moved else "没下滑（可能已在绳底/没抓住）"))
        return moved

    def climb_ladder(self, ladder_x: float, target_y: Optional[float] = None,
                     get_player_x: Optional[Callable[[], Optional[float]]] = None,
                     get_player_y: Optional[Callable[[], Optional[float]]] = None,
                     platform_bounds: Optional[tuple] = None,
                     stop_event=None,
                     timeout_sec: Optional[float] = None,
                     direction: str = "up",
                     on_rope: bool = False,
                     bias: float = 0.0,
                     hang: Optional[float] = None,
                     interrupt=None) -> bool:
        """对齐 → 抓绳 → 沿绳爬 → 到端翻越。返回是否真的到了目标台面。

        direction:
          "up"   按 Up 往上爬，到顶后保持一下让客户端把人抬上台面（原行为）
          "down" 按 Down 顺着绳子滑下去。**不要跳**——绳从台面穿下去，站在
                 台面/绳顶按住 Down 就会抓住下滑（2026-12-10 P31→P1）。
                 原来这里只按 Up，CLIMB_DOWN 被当成「往上爬」，永远不可能成功。

        on_rope:
          视觉层这一帧已经把人吸附到绳上（WorldPos.snap == "ladder"）。
          此时左右方向键在客户端里无效，再跑 _align_ladder 必然超时 ——
          实测就是「走位 目标+784 实到+767 差+17 | 2.51s 超时」然后原地重来。
          所以只要人真挂在绳上（**不能只看 x 距离**：站在台面上时 x 也在绳轴
          附近，那时按 up/down 都不动），就跳过对齐与起跳。

        bias:
          黄点高出脚底的世界像素（WorldCoord.bias_world）。`target_y` 是平台面
          （脚底口径，来自 PlatformEdge.target_y），而 `get_player_y` 是黄点口径
          （脚底 - bias）。**不传就差一个 bias**：遗迹之墓4 实测 bias=51，下绳
          验收 `diff = y_after - target_y` 恒为 -51 < -top_land_tol(18) ——
          **每次必判「没下到台面」**；up 分支的 `翻越后 diff > tol` 反过来因为
          负偏侥幸通过，那条验收从来没真正干过活（2026-12-10 核对）。

        hang:
          梯底到源平台面的悬空高度（`PlatformEdge.ladder_hang`，建边时按「平台面 −
          梯底 y2」算好）。横扫的起跳距按它推（见 `_lead_of`）。
          不传就用 `diag_lead` 固定值（老调用方/自测保持原行为）。
        """
        c = self.c_climb
        down = (direction == "down")
        key = "down" if down else "up"
        timeout = float(c["climb_timeout"] if timeout_sec is None else timeout_sec)
        self.stats["climb"] += 1
        # 本次抓绳里「走位被打断」的原因要能被 _run_edge 读到（让行/停止 → 不计边失败）。
        # 不清空会把上一段的旧原因带进来（走位本身只在失败时写）。
        self.last_walk_fail = ""
        # 一次性折算成「黄点」口径。见 docstring 的 bias 段：target_y 是脚底、
        # get_player_y 是黄点，直接比就差一个 bias（本图 51）。
        ty = None if target_y is None else float(target_y) - float(bias)

        # 1) 先对齐 + 原地跳抓绳（05 §4.4 原路）。
        #    2026-12-02 实测：原来的「原地重试」是无效动作 —— 位置、朝向、起跳
        #    时机全都一样，`_align_probe` 显示同一个视觉格（669）对应真值 667~698，
        #    两次尝试落在同一片随机区间里，等于同一个坑跳两遍。所以默认不再重试。
        #    要加「偏移重试 / 小步盲扫」得先看停稳对齐之后真值还散多少，再定。
        #
        #    顺序为什么是「先垂直、后横扫」（2026-12-10 **反转**，原来是斜跳优先）：
        #    `action_edges.climb.ladder_dx` 把 trigger_x 直接钉到实测判定轴上之后，
        #    对齐不再靠猜，原地跳一次就上顶（#2 -276 幅度 157、#5 113 幅度 165，
        #    都是一发入魂）；而斜跳的起跳线 = trigger_x ∓ lead，轴一挪它整体跟着挪
        #    12px，扫过真实绳位时高度和速度全错位（#2 幅度 67/83 全灭）。
        #    斜跳当初只是补「对齐停不稳」的补丁，轴钉住之后它退成兜底。
        total = 1 + max(0, int(c.get("grab_retry", 0)))
        tries = 0
        grabbed = False
        lead = self._lead_of(hang)
        x0 = self._safe_x(get_player_x)
        # 已经在绳上：跳过对齐与起跳（见 docstring 的 on_rope）。距离只作为
        # 第二道闸 —— 吸附到绳上说明 x 本来就在绳轴附近，但要防「吸附滞后、
        # 人其实还在隔壁绳」这种情况。
        if (on_rope and x0 is not None
                and abs(float(ladder_x) - float(x0)) <= float(c.get("on_rope_tol", 30.0))):
            self.log("[动作] 已在绳上 x=%.0f（绳 %.0f），跳过对齐与起跳，直接向%s"
                     % (float(x0), float(ladder_x), "下" if down else "上"))
            grabbed = True
        # 1) 向上抓绳**先横扫**（2026-12-13 用户拍板，推翻 12-10 的「垂直优先」）。
        #    用户判断：本图小地图 1 格 ≈16.1px，原地直跳对 ±8~16px 的量化误差和
        #    inner_box 1px 偏移极敏感；横扫是带水平速度扫过绳身，天然吃掉这十几 px。
        #    代价必须记住：12-10 实机垂直 #2 幅度 157 / #5 幅度 165 一发入魂，
        #    斜跳 #2 幅度 67/83 全灭 —— 如果本轮抓绳成功率反而下降，把
        #    `climb.diag_grab` 关掉就能一键退回垂直优先（下面的 while 原样保留）。
        #    向下（down=True）不横扫：绳从台面穿下去，助跑斜跳只会横向漂出去抓空。
        #
        #    绳底**贴台面**（ladder_hang 明确为 0）也不横扫：`_lead_of(0)` 会夹到
        #    lead_min 18，而贴台面的绳不需要在空中扫过，斜跳只会从绳口外侧冲过去。
        #    `hang is None`（老调用方 / 自测）保持原行为，不改自测口径。
        _touch_ground = (hang is not None and float(hang) <= 0.0)
        if (not grabbed and not down and not _touch_ground
                and bool(c.get("diag_grab", True))):
            x1 = self._safe_x(get_player_x)
            if x1 is None:
                x1 = x0
            if x1 is not None:
                self.log("[动作] 向上抓绳先横扫 @x=%.0f（绳 %.0f，提前量 %.0f）"
                         % (float(x1), float(ladder_x), float(lead)))
                if self._diag_grab(ladder_x, x1, get_player_x, get_player_y,
                                   platform_bounds, stop_event, lead=lead,
                                   interrupt=interrupt):
                    grabbed = True
                else:
                    # _diag_grab 失败时 up 还按着（_await_grab 只在抓住时 release_dir），
                    # 不带出来 —— 否则下面的对齐走位全在「up 一直按着」下做。
                    self._up("up")
                    # 助跑途中被让行（盒内有贴身怪）/ 被暂停打断：不是抓绳失败，
                    # 直接退出去让 _run_edge 走「原地重试同一条边」，不累边失败次数。
                    why = str(getattr(self, "last_walk_fail", "") or "")
                    if why.startswith("让行中断") or why.startswith("被停止"):
                        return False

        # 2) 垂直对齐 + 原地跳：向下的主路，向上是横扫没中后的兜底。
        while not grabbed and tries < total:
            tries += 1
            if not self._align_ladder(ladder_x, get_player_x, platform_bounds,
                                      stop_event, interrupt=interrupt):
                # 让行中断 / 被停止：不是「对不准」，和步骤 1 同口径**免罪**，
                # 交给 `_run_edge` 原地重试同一条边。2026-12-13 22:35:09 实跑：
                # 这里原来直接落到下面的 break → 打「抓绳失败」，位置停滞后被
                # `_watch_stuck` 判成卡死脱困，乱跳把人带离绳口，越走越远。
                why = str(getattr(self, "last_walk_fail", "") or "")
                if why.startswith("让行中断") or why.startswith("被停止"):
                    return False
                # 对齐走位超时 / 对不准：原地跳没戏，直接跳出。
                # （横扫在步骤 1 已经先试过一遍，这里没有第二次兜底了。）
                break
            # 起跳前把左右清干净：带着方向键起跳会横向漂 80~190px，抓不住绳
            self.release_dir()
            if down:
                if self._grab_ladder_down(get_player_y, stop_event):
                    grabbed = True
                    break
                # 没滑下去就把 Down 松开：不然下一轮 _align_ladder 的走位会在
                # 「Down 一直按着」的状态下做，人可能被绳粘住走不动。
                self._up("down")
            else:
                y0 = self._safe_y(get_player_y)
                if self._grab_ladder(get_player_y, y0, stop_event):
                    grabbed = True
                    break
                self._up("up")
            if tries < total:
                self.stats["climb_retry"] += 1
            self.log("[动作] %s抓绳没抓住（%s）@x=%.0f 第%d/%d次"
                     % ("向下" if down else "向上",
                        "按 Down 后没下滑" if down else "跳完落回",
                        float(ladder_x), tries, total))

        if not grabbed:
            self.log("[动作] %s抓绳失败（试了 %d 次）@x=%.0f"
                     % ("向下" if down else "向上", tries, float(ladder_x)))
            return False

        # 3) 爬行监控：每 100ms 看 Y 是否还在降；连续 2s 不动先判「到顶」
        t0 = _now()
        last_y = self._safe_y(get_player_y)
        last_move = _now()
        # 爬绳期间这条循环只读 Y、不发任何命令，固件 2s 看门狗会把 up 松开
        # （表现就是爬到一半滑下来 / 到顶前掉）。抓绳那段 confirm 1.1s 也在
        # 这个预算里，所以从进函数前就开始计时。
        refresh_t = _now()
        reached = False
        hold_used = 0.0      # 到顶保持 up 实际用了多久（0.45s 上限，够就早退）
        land_used = 0.0      # 松手后等落定实际用了多久
        # 到顶容差（2026-12-02 实测）：这张图的绳爬到平台**底沿**就顶住了 ——
        # 脚底 -36 + 身高 55 → 头顶 -91，已高出台面 -85 六像素，客户端不让继续上。
        # 所以「距台面 ≤ top_tol」就是到顶；只认 target_y+20 会永远够不着。
        top_tol = float(c.get("top_tol", 80.0))
        # 停顿多久算「到顶/脱绳」。原来硬编码 2.0s；实测爬到绳顶后 y 只是不再变小，
        # 2s 纯粹是白等。0.8s 足够区分「正常到顶」和「半路卡住」。
        stall_sec = float(c.get("stall_sec", 0.8))
        # 半路停滞时「松键重按」能救几次（见下面 stall 分支的长注释）。
        # 默认 1 次：擦边吸附重按一下就好；重按两次还不动，那是真脱绳，别耗超时。
        stuck_retry = max(0, int(c.get("stuck_retry", 1)))
        stuck_fix = 0
        # 2026-12-02 删：原来这里有一句「抓绳后 y 已到 target_y+20 就直接算到顶」，
        # 它是拿**台面**当绳顶用的 —— 实测人爬到 -66（绳顶 -83，还没到）就被判到顶，
        # 接着松 Up、跳、落回绳上（截图）。绳顶 y1 才是 05 §4.4 的判据，
        # 而 y1 没有传进来，所以统一交给下面的「停顿 + top_tol」判定。
        try:
            while not reached and _now() - t0 < timeout:
                if stop_event is not None and stop_event.is_set():
                    self._up(key)
                    return False
                if _now() - refresh_t > _REFRESH_SEC:
                    try:
                        self._down(key)
                        self.stats["rekey"] += 1
                    except Exception as e:
                        self.log("[动作] 重发 %s 失败: %s" % (key, e))
                    refresh_t = _now()
                y = self._safe_y(get_player_y)
                if y is not None:
                    moved = (y > last_y + 1.0) if down else (y < last_y - 1.0)
                    if last_y is not None and moved:
                        last_move = _now()
                        last_y = y
                    elif _now() - last_move > stall_sec:
                        # 停住有两种：到端（撞进平台边缘，正常）和脱绳（半路掉了）。
                        # y 轴向下为正，所以「到端」的判据两个方向是反的：
                        #   向上 → y 已经爬到台面附近（≤ target_y + top_tol）
                        #   向下 → y 已经滑到台面附近（≥ target_y - top_tol）
                        # 沿用原来那条单边判据（不加 abs）是刻意的：高层平台视觉 Y
                        # 有负向死区，abs 会被卡成恒假。
                        near = (ty is not None
                                and (float(y) >= ty - top_tol if down
                                     else float(y) <= ty + top_tol))
                        if near:
                            self.log("[动作] 沿绳到端 y=%.0f（台面 %.0f，黄点口径 %.0f，"
                                     "差 %+.0f，≤%.0f）→ 收尾"
                                     % (float(y), float(target_y), float(ty),
                                        float(y) - float(ty), top_tol))
                            reached = True
                        elif stuck_fix < stuck_retry:
                            # **半路卡住 ≠ 脱绳**（2026-12-10 17:10 实测）：斜跳
                            # 撞上梯子时是「擦边吸附」——人贴在梯身上不落回，但
                            # 客户端没认成「挂住了」，按着 ↑ 也不爬（y 停在 106/110
                            # 不动，0.5s 后被判脱绳，接着整段重来）。
                            # 对这种「贴住没挂实」，最便宜的解法是**松开 ↑ 再重按**
                            # 一次：相当于人重新按一下上，客户端重新做一次吸附判定。
                            stuck_fix += 1
                            self.log("[动作] 沿绳停滞 %.1fs 但没到端（y=%s 台面 %.0f）"
                                     "→ 松 %s %.0fs 再重按（%d/%d）"
                                     % (stall_sec,
                                        ("?" if y is None else "%.0f" % float(y)),
                                        float(ty) if ty is not None else float("nan"),
                                        key, float(c.get("stuck_relead", 0.12)),
                                        stuck_fix, stuck_retry))
                            self._up(key)
                            time.sleep(float(c.get("stuck_relead", 0.12)))
                            self._down(key)
                            last_y = y
                            last_move = _now()
                            refresh_t = _now()
                            continue
                        else:
                            self.log("[动作] 沿绳停滞 %.1fs，判脱绳 y=%s"
                                     % (stall_sec,
                                        ("?" if y is None else "%.0f" % float(y))))
                        break
                time.sleep(float(c["check_sec"]))
        finally:
            # 05 §4.4：到了梯顶 y1 附近，角色会自己上抬到台面。
            # 2026-12-02 实测（`_flip_test.py` 两次）：继续按住 up 时人从 -87
            # 自己站到 -85；原来是「先松 up 再 tap 跳」，松得太早，跳起来一下
            # 就落回绳上（-58），截图里人挂在台面下沿。所以到顶后先保持住。
            # 向下则相反：按住 down 会一直往下滑，到端就得立刻松，不能等。
            if reached and not down:
                # 原来死等 0.45s，改成每 30ms 看 y：站上台面就立刻松手。
                # **单边判据修好之后这里会真的提前退出**（原来 abs() 被负向死区
                # 卡成恒假），所以把实际保持了多久记下来：万一「保持 up」的时间
                # 短到客户端来不及把人抬上台面，日志里的「翻越失败」会立刻暴露。
                _th = _now()
                self._wait_on_floor(get_player_y, ty,
                                    float(c.get("top_hold_sec", 0.45)),
                                    float(c.get("top_land_tol", 18.0)))
                hold_used = _now() - _th
            self._up(key)

        # 4) 到端验收：松键后等落定，读 y 确认真的站在台面上，而不是挂在绳上。
        #    原来这里只打日志、不判断，翻越失败也 return True（谎报成功）。
        if reached:
            if down:
                # 向下**不能**套 _wait_on_floor：那条判据是单边向上的
                # （`y - target_y <= tol` 就算站上台面），向下滑的时候一开始就
                # 成立，人刚离绳就提前松键、停在半空，然后被判成功。
                # 这里改成「等 y 真正停稳」再核对落点。
                _tl = _now()
                self._wait_still(get_player_y, float(c.get("down_land_sec", 0.8)))
                land_used = _now() - _tl
                y_after = self._safe_y(get_player_y)
                if y_after is not None and ty is not None:
                    diff = float(y_after) - float(ty)
                    tol = float(c.get("top_land_tol", 18.0))
                    self.log("[动作] 下绳后 y=%.0f（台面 %.0f，黄点口径 %.0f，差 %+.0f）"
                             "落定%.2fs"
                             % (float(y_after), float(target_y), float(ty), diff,
                                land_used))
                    if diff < -tol:
                        self.log("[动作] 没下到台面（差 %.0f < -%.0f，还挂在半空），"
                                 "判下绳失败" % (diff, tol))
                        return False
            else:
                # 松手后等落定：同样轮询，y 一贴住台面就走，不再固定死等 0.45s
                _tl = _now()
                self._wait_on_floor(get_player_y, ty,
                                    float(c.get("top_land_sec", 0.45)),
                                    float(c.get("top_land_tol", 18.0)))
                land_used = _now() - _tl
                y_after = self._safe_y(get_player_y)
                if y_after is not None and ty is not None:
                    diff = float(y_after) - float(ty)
                    tol = float(c.get("top_land_tol", 18.0))
                    self.log("[动作] 翻越后 y=%.0f（台面 %.0f，黄点口径 %.0f，差 %+.0f）"
                             " 保持%.2fs 落定%.2fs"
                             % (float(y_after), float(target_y), float(ty), diff,
                                hold_used, land_used))
                    if diff > tol:
                        self.log("[动作] 没站上台面（差 %.0f > %.0f），判翻越失败"
                                 % (diff, tol))
                        return False
        return reached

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

    @staticmethod
    def _safe_x(get_x) -> Optional[float]:
        if get_x is None:
            return None
        try:
            v = get_x()
        except Exception:
            return None
        return None if v is None else float(v)

    def _settle_x(self, get_x, seconds: float = 0.7,
                  need: int = 6, eps: float = 1.0,
                  lead: float = 0.30) -> Optional[float]:
        """等视觉 x 真正停住，返回停稳后的读数。

        2026-12-02 实测（`tools/_align_probe.py`，6 次对齐到绳 x=675）：
        `walk_to_x` 一进 align_tol 就松键返回，人还在滑行、视觉网格也没跳到
        停稳后的那一格。从右往左走来，视觉恒显示 669，真值却在 667~675；
        从左往右走来同样是 669，真值却是 690~698 —— 惯性过冲最多 23px，
        远超抓绳需要的几像素，于是抓绳成败纯看运气。

        2026-12-02 晚补：采样窗口一开始只有 0.2s，结果被视觉滞后骗了 ——
        实测视觉 x 比真值晚 0.3s 左右刷新（`_vis_check.py`），人已经滑出去
        一段，连续 5 帧读到的还是旧值，被判成「停稳」。所以先固定等 `lead`
        让滑行和刷新都走完，再按 40ms 采样要求连续 `need` 次不变。
        """
        if lead > 0:
            time.sleep(float(lead))
        t_end = _now() + float(seconds)
        last = None
        stable = 0
        while _now() < t_end:
            x = self._safe_x(get_x)
            if x is None:
                time.sleep(0.02)          # 丢了就继续等，别把 None 当停稳
                continue
            if last is not None and abs(x - last) <= eps:
                stable += 1
                if stable >= need:
                    return x
            else:
                stable = 0
            last = x
            time.sleep(0.04)
        return last

    def close(self) -> None:
        self.stop()

    def describe(self) -> str:
        s = self.stats
        return ("动作 走位 %d(成%d 中断%d 丢失%d 重发%d) 跳 %d 下跳 %d 爬绳 %d"
                % (s["walk"], s["walk_ok"], s["interrupt"], s["lost"],
                   s.get("rekey", 0), s["jump"], s["down"], s["climb"]))
