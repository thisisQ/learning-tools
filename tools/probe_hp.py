# -*- coding: utf-8 -*-
"""自动回血 / 回蓝的回归探针（2026-12-12 新增）。

两段独立验证：
  A. `core/hpbar.read_bar` —— 条形填充比例的读数精度与「读不到」的判定
  B. `CombatFSM._maybe_potion` —— 喝药触发、冷却、三条停手条件

**不依赖任何真实截图**：A 段用合成的红/蓝条（槽位来自 `hpbar.bar_rect`，与实机同一套
比例），所以换机器、换分辨率都能跑。实机标定的真值（HP 73.9% / MP 40.0%）只在
提交信息里留档，不进仓库（截图是临时文件）。

跑：python tools/probe_hp.py
"""
from __future__ import annotations

import os
import sys
import types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import hpbar                     # noqa: E402
from core.combat import CombatFSM, WorldState   # noqa: E402

OK = 0
BAD = 0
FAILS = []


def ck(cond, name, detail="") -> None:
    global OK, BAD
    if cond:
        OK += 1
    else:
        BAD += 1
        FAILS.append((name, detail))
        print("  × %s  %s" % (name, detail))


# ---------------------------------------------------------------- 合成图
W, H = 1366, 768
RED = (40, 40, 210)     # BGR
BLUE = (200, 60, 30)


def synth(fill: float, name: str = "hp", w: int = W, h: int = H,
          color=None, gap_at: int = -1):
    img = np.zeros((h, w, 3), np.uint8)
    x0, y0, x1, y1 = hpbar.bar_rect(name, w, h)
    n = int(round((x1 - x0) * fill))
    c = color if color is not None else (BLUE if name == "mp" else RED)
    img[y0:y1, x0:x0 + n] = c
    if 0 <= gap_at < n:                     # 人为制造 2px 缺口（模拟刻度纹/抗锯齿）
        img[y0:y1, x0 + gap_at:x0 + gap_at + 2] = (0, 0, 0)
    return img


def near(a, b, tol=0.012) -> bool:
    return a is not None and abs(float(a) - float(b)) <= tol


# ================================================================ A 读数
print("[A] 血条读数")
ck(near(hpbar.read_bar(synth(1.0), hpbar.HP_BAR, "hp"), 1.0),
   "满条 → 1.0", hpbar.read_bar(synth(1.0), hpbar.HP_BAR, "hp"))
ck(near(hpbar.read_bar(synth(0.5), hpbar.HP_BAR, "hp"), 0.5),
   "半条 → 0.5", hpbar.read_bar(synth(0.5), hpbar.HP_BAR, "hp"))
ck(near(hpbar.read_bar(synth(0.739), hpbar.HP_BAR, "hp"), 0.739),
   "73.9%（实机标定真值）→ 0.739",
   hpbar.read_bar(synth(0.739), hpbar.HP_BAR, "hp"))
ck(near(hpbar.read_bar(synth(0.40, "mp"), hpbar.MP_BAR, "mp"), 0.40),
   "MP 蓝条 40%（实机标定真值）→ 0.40",
   hpbar.read_bar(synth(0.40, "mp"), hpbar.MP_BAR, "mp"))
ck(hpbar.read_bar(np.zeros((H, W, 3), np.uint8), hpbar.HP_BAR, "hp") is None,
   "整条无填充色 → None（不能报 0.0，否则会当成血空狂喝）",
   hpbar.read_bar(np.zeros((H, W, 3), np.uint8), hpbar.HP_BAR, "hp"))
ck(hpbar.read_bar(synth(0.5, color=BLUE), hpbar.HP_BAR, "hp") is None,
   "红判据不吃蓝条 → None（两条互不串色）",
   hpbar.read_bar(synth(0.5, color=BLUE), hpbar.HP_BAR, "hp"))
ck(hpbar.read_bar(synth(0.5, color=RED), hpbar.MP_BAR, "mp") is None,
   "蓝判据不吃红条 → None",
   hpbar.read_bar(synth(0.5, color=RED), hpbar.MP_BAR, "mp"))
ck(hpbar.read_bar(None, hpbar.HP_BAR, "hp") is None, "frame=None → None")
ck(hpbar.read_bar(np.zeros((10, 10, 3), np.uint8), hpbar.HP_BAR, "hp") is None,
   "过小帧（<32px）→ None，不越界")
ck(near(hpbar.read_bar(synth(0.5, gap_at=40), hpbar.HP_BAR, "hp"), 0.5),
   "条内有 2px 缺口 → 仍读 0.5（桥接）",
   hpbar.read_bar(synth(0.5, gap_at=40), hpbar.HP_BAR, "hp"))

# 分辨率变化：ROI 按比例算，槽位跟着缩，读数应与尺寸无关
img_s = synth(0.5, w=1024, h=576)
ck(near(hpbar.read_bar(img_s, hpbar.HP_BAR, "hp"), 0.5, tol=0.02),
   "1024×576 同比例 → 仍 0.5（ROI 按客户区比例算）",
   hpbar.read_bar(img_s, hpbar.HP_BAR, "hp"))

# ================================================================ A2 滤波
print("[A] 中位数滤波")
rd = hpbar.BarReader(n=5)
for _ in range(3):
    rd.read(synth(0.80))
ck(near(rd.read(synth(0.80))["hp"], 0.80), "稳定输入 → 0.80", rd.read(synth(0.80)))
# 单帧整条读不到（受击闪白）→ 中位数不动
_v = rd.read(np.zeros((H, W, 3), np.uint8))["hp"]
ck(near(_v, 0.80), "单帧闪白（读不到）→ 中位数仍 0.80", _v)
# 单帧骤降（掉一刀血）→ 中位数不动，不会立刻触发
_v = rd.read(synth(0.20))["hp"]
ck(_v is not None and _v > 0.5, "单帧骤降到 20% → 中位数仍 >50%（防一帧误触发）", _v)
rd2 = hpbar.BarReader(n=5)
for _ in range(6):
    rd2.read(np.zeros((H, W, 3), np.uint8))
ck(rd2.read(np.zeros((H, W, 3), np.uint8))["hp"] is None,
   "连续读不到 → 最终返回 None（不把旧值当现值）")
rd3 = hpbar.BarReader(n=5)
for _ in range(5):
    rd3.read(synth(0.30))
_v = rd3.read(synth(0.70))["hp"]
ck(_v is not None and _v < 0.45, "持续低血时突然回血 → 中位数滞后但会跟上", _v)


# ================================================================ B 触发
class Drv:
    def __init__(self):
        self.paused = False
        self.ticks = []

    def tap(self, key, hold=0.05):
        self.ticks.append(key)


class Log(list):
    """日志桩。`__bool__` 必须显式返 True：

    `CombatFSM.__init__` 写的是 `self.log = log or (lambda m: None)`，空 list 是 falsy，
    不覆盖 `__bool__` 的话桩会被换成空函数，所有「打了日志」的断言假通过/假失败。
    """

    def __bool__(self):
        return True

    def __call__(self, m):
        self.append(m)


def mkfsm(action, log=None):
    drv = Drv()
    fsm = CombatFSM(driver=drv, motion=types.SimpleNamespace(),
                    cfg={"action": action}, log=log or Log())
    return fsm, drv


def hp_ws(pct):
    return WorldState(now=1.0, hp_pct=pct)


print("[B] 喝药触发")
A_ON = {"hp": {"on": True, "value": 60.0, "key": "pageup"}}

fsm, drv = mkfsm(A_ON)
fsm._maybe_potion(hp_ws(0.28), 100.0)
ck(drv.ticks == ["pageup"], "28% < 60% → 按 pageup", drv.ticks)

fsm, drv = mkfsm(A_ON)
fsm._maybe_potion(hp_ws(0.80), 100.0)
ck(drv.ticks == [], "80% ≥ 60% → 不喝", drv.ticks)

fsm, drv = mkfsm({"hp": {"on": False, "value": 60.0, "key": "pageup"}})
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == [], "on=False → 不喝", drv.ticks)

fsm, drv = mkfsm({"hp": {"on": True, "value": 60.0, "key": ""}})
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == [], "键为空 → 不喝", drv.ticks)

fsm, drv = mkfsm({})
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == [], "没有 action 段 → 不喝（config 里本来可能没有这一段）", drv.ticks)

fsm, drv = mkfsm(A_ON)
fsm._maybe_potion(hp_ws(None), 100.0)
ck(drv.ticks == [], "血量读不到（None）→ 绝不喝", drv.ticks)

fsm, drv = mkfsm(A_ON)
fsm._maybe_potion(hp_ws(0.28), 100.0)      # 第一次喝
fsm._maybe_potion(hp_ws(0.28), 100.1)      # 冷却内
fsm._maybe_potion(hp_ws(0.28), 100.7)      # 还没到 0.8s
ck(len(drv.ticks) == 1, "冷却 0.8s 内不重复喝", drv.ticks)
fsm._maybe_potion(hp_ws(0.28), 100.85)
ck(len(drv.ticks) == 2, "过了冷却 → 再喝一次", drv.ticks)

# 阈值写成小数也要认（0.6 与 60.0 等价）
fsm, drv = mkfsm({"hp": {"on": True, "value": 0.6, "key": "pageup"}})
fsm._maybe_potion(hp_ws(0.28), 100.0)
ck(drv.ticks == ["pageup"], "阈值写成 0.6（小数）也认", drv.ticks)

print("[B] 三条停手")
# ① 连续读不到 → 停手
logs = Log()
fsm, drv = mkfsm(A_ON, logs)
fsm.potion_none_limit = 3
for i in range(3):
    fsm._maybe_potion(hp_ws(None), 100.0 + i)
ck(fsm._pot_stop.get("hp") is True, "连续 3 拍读不到 → 标停手", fsm._pot_stop)
ck(any("读不到血条" in s for s in logs), "停手时打了日志", logs[-1:] if logs else [])
fsm._maybe_potion(hp_ws(0.10), 200.0)
ck(drv.ticks == [], "停手后即使读到低血也不再喝", drv.ticks)

# ② 连喝不涨 → 停手
logs = Log()
fsm, drv = mkfsm(A_ON, logs)
fsm.potion_max_fail = 3
for i in range(6):
    fsm._maybe_potion(hp_ws(0.28), 100.0 + i * 1.0)
ck(len(drv.ticks) == 3, "连喝 3 次不涨 → 只按 3 次就停（不无限按）", drv.ticks)
ck(fsm._pot_stop.get("hp") is True, "连喝不涨 → 标停手", fsm._pot_stop)
ck(any("不涨" in s for s in logs), "停手时打了「连喝 N 次不涨」日志", logs[-1:] if logs else [])

# ③ 喝了确实涨了 → 失败计数复位（即使还没超过阈值）
fsm, drv = mkfsm({"hp": {"on": True, "value": 0.90, "key": "pageup"}})
fsm.potion_max_fail = 2
fsm._maybe_potion(hp_ws(0.28), 100.0)          # 喝第 1 次（fail=1）
fsm._maybe_potion(hp_ws(0.35), 101.0)          # 涨了 7%，但仍 < 90% → 复位后重记 1
ck(near(fsm._pot_last.get("hp"), 0.35),
   "喝了之后涨了 7%（仍未过阈值）→ 以新血量作为下一口的基准", fsm._pot_last)
ck(fsm._pot_fail.get("hp", 0) == 1,
   "未过阈值但确实在回血 → 失败计数不累积（停在 1，不会走到 2 停手）", fsm._pot_fail)
ck(fsm._pot_stop.get("hp") is not True, "确实在回血 → 不停手", fsm._pot_stop)

# ④ 修饰键 → 不接
logs = Log()
fsm, drv = mkfsm({"hp": {"on": True, "value": 60.0, "key": "alt"}}, logs)
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == [], "喝药键是 alt（修饰键）→ 不接", drv.ticks)
ck(any("修饰键" in s for s in logs), "修饰键时打了警告日志", logs[-1:] if logs else [])

# ⑤ HP 优先，一拍只喝一种
A_BOTH = {"hp": {"on": True, "value": 60.0, "key": "pageup"},
          "mp": {"on": True, "value": 60.0, "key": "end"}}
fsm, drv = mkfsm(A_BOTH)
ws = WorldState(now=1.0, hp_pct=0.10, mp_pct=0.10)
fsm._maybe_potion(ws, 100.0)
ck(drv.ticks == ["pageup"], "HP/MP 同时低 → 这一拍只喝 HP（不拖长战斗拍）", drv.ticks)
fsm._maybe_potion(ws, 100.9)
ck(drv.ticks == ["pageup", "pageup"],
   "下一拍仍 HP 低 → 继续喝 HP，MP 一直让位", drv.ticks)
fsm._maybe_potion(WorldState(now=1.0, hp_pct=0.90, mp_pct=0.10), 101.8)
ck(drv.ticks == ["pageup", "pageup", "end"], "HP 回满后才轮到 MP", drv.ticks)

# ⑥ 暂停时不喝
fsm, drv = mkfsm(A_ON)
drv.paused = True
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == [], "暂停（F10）时不喝", drv.ticks)

# ⑦ 喝药后立刻补发续按（2026-12-13）
#   游戏喝药有硬直，会打断客户端正在播的连砍；hold 模式下攻击键靠
#   `hold_refresh`(0.45s) 续命才补 KD，被硬直吃掉的那一刀要干等 0.45s，
#   观感就是「喝口药站一下」。清零续命计时 → 下一拍 25ms 立刻补幂等 KD。
fsm, drv = mkfsm(A_ON)
fsm.attack_mode = "hold"
fsm._atk_down = True
fsm._atk_kd_t = 12.0
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(drv.ticks == ["pageup"] and fsm._atk_kd_t == 0.0,
   "hold 模式下喝药 → 续按计时清零（下一拍立刻补 KD）",
   "kd_t=%r ticks=%r" % (fsm._atk_kd_t, drv.ticks))

fsm, drv = mkfsm(A_ON)
fsm.attack_mode = "tap"
fsm._atk_down = True
fsm._atk_kd_t = 12.0
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(fsm._atk_kd_t == 12.0,
   "tap 模式不动续按计时（每刀原子，没有长按可续）", fsm._atk_kd_t)

fsm, drv = mkfsm(A_ON)
fsm.attack_mode = "hold"
fsm._atk_down = False
fsm._atk_kd_t = 12.0
fsm._maybe_potion(hp_ws(0.10), 100.0)
ck(fsm._atk_kd_t == 12.0,
   "hold 但没按着攻击键 → 不清零（没有可续的按下状态）", fsm._atk_kd_t)

print("\n合计 %d 通过 / %d 失败" % (OK, BAD))
if FAILS:
    for n, d in FAILS[:10]:
        print("  失败: %s  %s" % (n, d))
sys.exit(1 if BAD else 0)
