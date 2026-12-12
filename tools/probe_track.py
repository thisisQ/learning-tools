# -*- coding: utf-8 -*-
"""L3 追踪层验证工具（03 §5~§7）。

两种用法：
  1. 纯合成自测，不依赖画面也不依赖游戏窗口：
        python tools/probe_track.py --selftest
     逐条验「关联不串号 / 外推 / 漏检回收 / 攻击新鲜度 / 锁敌保持 / 相机位移补偿」。
  2. 真帧回放，验证一批检测喂进追踪器后的稳定性：
        python tools/probe_track.py --image logs/mobtest.png [--frames 6]
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Dict, List, Optional, Tuple

import numpy as np

from core.combat import to_rect
from core.config import load
from core.matcher import Detection, Matcher
from core.tracker import MobTracker, is_fresh_attack_observation


# --------------------------------------------------------------------------- 工具

def det(mob_id: int, name: str, cx: float, cy: float, w: float = 54.0, h: float = 55.0,
        score: float = 0.70, corr: float = 0.99) -> Detection:
    return Detection(mob_id=mob_id, name=name,
                     box=(int(cx - w / 2), int(cy - h / 2), int(w), int(h)),
                     score=score, corr=corr, block="frames/f00.png",
                     anchor=(int(cx), int(cy - h * 0.2)))


class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad: List[str] = []

    def __call__(self, cond: bool, title: str, detail: str = "") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s   %s" % (title, detail))
        return cond


def ids(tracks) -> List[int]:
    return sorted(t.track_id for t in tracks)


def find(tracks, cx: float, tol: float = 25.0):
    for t in tracks:
        if abs(t.cx - cx) <= tol:
            return t
    return None


# --------------------------------------------------------------------------- 自测

def selftest() -> int:
    ck = Check()
    cfg = load().get("mot", {})

    # ---------------------------------------------------------------- 1 关联
    print("\n[1] 同类关联：两只绿水灵一起走，id 不能换")
    tr = MobTracker(cfg)
    a = det(210100, "绿水灵", 700, 140)
    b = det(210100, "绿水灵", 900, 140)
    tr.step([a, b], ts=0.0)
    ck(len(tr.tracks) == 2, "首帧建 2 条轨迹", "实际 %d" % len(tr.tracks))
    id_a, id_b = ids(tr.tracks)
    tr.step([det(210100, "绿水灵", 712, 141), det(210100, "绿水灵", 888, 139)], ts=0.10)
    ck(ids(tr.tracks) == [id_a, id_b], "轻微移动后 id 不变", "实际 %s" % ids(tr.tracks))
    ta = find(tr.tracks, 712)
    ck(ta is not None and ta.hits == 2, "命中次数累加到 2",
       "hits=%s" % (ta.hits if ta else "?"))

    # ---------------------------------------------------------------- 2 同类门限
    print("\n[2] 跨类不关联：红蜗牛和蓝蜗牛贴在一起也不串号")
    tr = MobTracker(cfg)
    tr.step([det(100100, "红蜗牛", 700, 300), det(100101, "蓝蜗牛", 715, 300)], ts=0.0)
    ck(len(tr.tracks) == 2, "两只不同怪各建一条轨迹", "实际 %d" % len(tr.tracks))
    snap = {t.mob_id for t in tr.tracks}
    ck(snap == {100100, 100101}, "轨迹保留各自 mob_id", "实际 %s" % snap)

    # ---------------------------------------------------------------- 3 外推
    print("\n[3] 受击闪白外推：0.2s 内没检测到框仍往前画，位置随速度推进")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    tr.step([det(210100, "绿水灵", 640, 300)], ts=0.10)   # 40px/0.1s → 明显速度
    t = tr.tracks[0]
    vx = t.vx
    ck(vx > 0.2, "速度估计为正（向右走）", "vx=%.3f" % vx)
    x0 = t.cx
    tr.step([], ts=0.20, full_scan=False)                 # 本帧没检测
    t = tr.tracks[0]
    ck(t.cx > x0, "无观测时仍按速度外推", "x %.1f → %.1f" % (x0, t.cx))
    ck(t.time_since_update_sec > 0.09, "未更新时间在累积",
       "%.3fs" % t.time_since_update_sec)

    # ------------------------------------------------ 3b 投影到当前时刻（2026-12-10）
    # 用户实测「识别框跟不上怪」。根因三条：① HUD 画的是最新帧、框坐标却停在
    # dr.ts（检测提交时刻，300ms 前）；② 判定用的 anchor 根本没跟 predict 动；
    # ③ anchor 是 int，每帧只推零点几像素会被取整吃掉。
    print("\n[3b] 投影外推：坐标推到当前时刻、锚点保精度、关联不拿外推态配旧检测")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    tr.step([det(210100, "绿水灵", 640, 300)], ts=0.10)      # 400px/s
    t = tr.tracks[0]
    base_x, base_ax = t._base_cx, t.anchor_f[0]

    # ① 幂等：任意顺序/次数调到同一时刻，结果一致（否则每帧多推一点会越跑越偏）
    t.extrapolate_to(0.40)
    x_once = t.cx
    t.extrapolate_to(0.20)
    t.extrapolate_to(0.40)
    ck(abs(t.cx - x_once) < 1e-6, "extrapolate_to 幂等（先退后进结果相同）",
       "%.4f vs %.4f" % (x_once, t.cx))
    ck(t.cx > base_x + 8.0, "无新观测也能推到 0.40s 的位置",
       "%.1f → %.1f" % (base_x, t.cx))

    # ② 锚点跟着走，且保留小数：锚点位移必须与中心位移逐 px 一致
    ax0 = t.anchor_f[0]
    cx0 = t.cx
    t.extrapolate_to(0.401)
    ck(abs((t.anchor_f[0] - ax0) - (t.cx - cx0)) < 1e-6,
       "锚点位移与中心位移完全一致（float 传导，无取整损失）",
       "锚点 %.3f / 中心 %.3f" % (t.anchor_f[0] - ax0, t.cx - cx0))
    a_before = t.anchor_f[0]
    t.extrapolate_to(0.406)          # +5ms ≈ 0.26px，int 锚点根本推不动
    ck(t.anchor_f[0] - a_before > 0.2, "5ms 的亚像素位移也累积进 float 锚点",
       "%.3f → %.3f" % (a_before, t.anchor_f[0]))
    ck(abs(t.anchor[0] - round(t.anchor_f[0])) <= 1, "对外 anchor 仍是取整值",
       "%s vs %.2f" % (t.anchor, t.anchor_f[0]))

    # ③ last_update_ts 不被投影污染：obs_age / attack_max_age 门控只认真实观测
    lu = t.last_update_ts
    t.extrapolate_to(0.80)
    ck(t.last_update_ts == lu, "投影不改 last_update_ts（不骗过攻击新鲜度门控）",
       "%.3f" % t.last_update_ts)

    # ④ step(out_ts=...) 返回的位置已经在当前时刻，而不是检测时刻
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    tr.step([det(210100, "绿水灵", 640, 300)], ts=0.10, out_ts=0.40)
    t = tr.tracks[0]
    ck(t.cx > 640.0, "out_ts 把返回坐标推到 0.40s（HUD 画的是最新帧）",
       "cx=%.1f（检测给的是 640）" % t.cx)
    ck(tr.stats.get("out_lag", 0) > 0.29, "stats 记录 out_lag",
       "%.3f" % tr.stats.get("out_lag", 0))

    # ⑤ 关联口径：先被 extrapolate 一路推到 2.0s（远超前），再喂 0.20s 的新检测。
    #    正确实现从基准态(0.10) 算位移 → 速度仍为正；
    #    若拿外推态去配旧检测，残差会变成负的，vx 直接翻负（这就是要防的坑）。
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    tr.step([det(210100, "绿水灵", 640, 300)], ts=0.10)
    tr.extrapolate(2.00)
    tr.step([det(210100, "绿水灵", 660, 300)], ts=0.20)     # 0.10→0.20 走 20px
    ck(tr.tracks[0].vx > 1.0,
       "关联按检测时刻的基准态算，速度不被外推态带偏",
       "vx=%.2f（拿外推态关联会翻负）" % tr.tracks[0].vx)

    # ---------------------------------------------------------------- 4 新鲜度    tr = MobTracker(cfg)
    ma = float(tr.max_age)
    # 03 §6.2 的文档值是 0.50s；2026-12-03 因为「死怪外推还在补刀」压到 0.30
    # （config.mot.attack_max_age）。断言按 tr.max_age 现算，改参数不用再改测试。
    print("\n[4] 攻击新鲜度硬门控（§6）：%.2fs 没真实命中就不许打" % ma)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    tr.step([], ts=ma * 0.6, full_scan=False)
    t = tr.tracks[0]
    ck(t.is_fresh_for_attack(now=ma * 0.6), "%.2fs 还可打" % (ma * 0.6))
    ck(t.is_fresh_for_attack(now=ma * 0.95), "%.2fs 还可打（未超 %.2fs）"
       % (ma * 0.95, ma))
    ck(not t.is_fresh_for_attack(now=t.last_update_ts + ma + 0.01),
       "%.2fs 判过期" % (ma + 0.01))
    ck(not is_fresh_attack_observation(t, now=t.last_update_ts + 0.9), "0.90s 判过期")

    # ---------------------------------------------------------------- 5 回收
    print("\n[5] 失活回收（§5.3）：超过 buffer_sec 没命中就删（固定缓冲模式）")
    tr = MobTracker(dict(cfg, buffer_adaptive=False))
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    buf = tr.buffer_sec
    tr.step([], ts=buf * 0.6, full_scan=True)
    ck(len(tr.tracks) == 1, "%.2fs 内先留着" % (buf * 0.6))
    tr.step([], ts=buf * 1.3, full_scan=True)
    ck(len(tr.tracks) == 0, "超时后回收", "剩余 %d" % len(tr.tracks))

    print("\n[5b] 自适应缓冲：检测 271ms/次（精检提速后实测值）时缓冲跟着放大")
    tr = MobTracker(cfg)
    for i in range(4):
        tr.step([det(210100, "绿水灵", 600, 300)], ts=i * 0.271)
    ebuf = tr.stats["buffer"]
    ck(0.70 <= ebuf <= 0.90, "缓冲 = 3×0.271 ≈ 0.81s", "实测 %.2fs" % ebuf)
    tr.step([], ts=4 * 0.271, full_scan=False)
    tr.step([], ts=5 * 0.271, full_scan=False)
    ck(len(tr.tracks) == 1, "连漏 2 次（0.54s）轨迹还在，固定 0.35s 会删",
       "剩余 %d" % len(tr.tracks))

    print("\n[5c] 检测很快时缓冲退回下限，不会无限放大")
    tr = MobTracker(cfg)
    for i in range(6):
        tr.step([det(210100, "绿水灵", 600, 300)], ts=i * 0.05)
    ck(abs(tr.stats["buffer"] - tr.buffer_sec) < 1e-6,
       "50ms 间隔 → 缓冲 = 下限 %.2fs" % tr.buffer_sec,
       "实测 %.2fs" % tr.stats["buffer"])

    print("\n[6] 连续 3 次完整扫描未见 → 回收（哪怕还在 buffer 内）")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    for i in range(1, 4):
        tr.step([], ts=i * 0.02, full_scan=True)   # 间隔极小，靠 misses 而非时间
    ck(len(tr.tracks) == 0, "misses=3 后回收", "剩余 %d" % len(tr.tracks))

    print("\n[7] 快路径（full_scan=False）不累加 misses")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 600, 300)], ts=0.0)
    for i in range(1, 6):
        tr.step([], ts=i * 0.02, full_scan=False)
    ck(len(tr.tracks) == 1, "只扫活跃集时漏检不删轨迹",
       "剩余 %d" % len(tr.tracks))

    # ---------------------------------------------------------------- 8 相机位移
    print("\n[8] 相机位移补偿：整屏平移 70px，超过 65px 关联门限")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 700, 300)], ts=0.0)
    tr.step([det(210100, "绿水灵", 630, 300)], ts=0.10, shift=(-70, 0))
    ck(len(tr.tracks) == 1 and tr.stats["matched"] == 1,
       "带 shift 时关联上同一条轨迹", "tracks=%d matched=%d" % (
           len(tr.tracks), tr.stats["matched"]))
    tr2 = MobTracker(cfg)
    tr2.step([det(210100, "绿水灵", 700, 300)], ts=0.0)
    tr2.step([det(210100, "绿水灵", 630, 300)], ts=0.10)
    ck(len(tr2.tracks) == 2, "不带 shift 会新建轨迹（这就是走动时 id 乱跳的原因）",
       "tracks=%d" % len(tr2.tracks))

    # ---------------------------------------------------------------- 9 锁敌保持
    print("\n[9] 锁敌 + 保持窗口（§7.2）：0.6s 内不许换目标")
    tr = MobTracker(cfg)
    wide = (0.0, 0.0, 1366.0, 768.0)
    tr.step([det(210100, "绿水灵", 800, 300), det(210100, "绿水灵", 812, 300)], ts=0.0)
    p = tr.pick_target(player_pos=(790, 300), facing=1, attack_rect=wide, now=0.0)
    ck(p is not None and p.center[0] == 800, "先锁最近的（cx=800）",
       "锁了 %s" % (str(p.center) if p else "None"))
    locked = p.track_id
    # 锁定的那只往右跑远了，另一只站着不动 —— 严格按距离已经该换了
    tr.step([det(210100, "绿水灵", 830, 300), det(210100, "绿水灵", 812, 300)], ts=0.30)
    p = tr.pick_target(player_pos=(790, 300), facing=1, attack_rect=wide, now=0.30)
    ck(p is not None and p.track_id == locked, "保持窗口内 0.30s 不换目标（12fps 下 0.15s 只够 1~2 帧）",
       "换成 %s（d=%.0f）" % (p.track_id if p else "None", p.distance if p else -1))
    tr.step([det(210100, "绿水灵", 860, 300), det(210100, "绿水灵", 812, 300)], ts=0.70)
    p = tr.pick_target(player_pos=(790, 300), facing=1, attack_rect=wide, now=0.70)
    ck(p is not None and p.track_id != locked and abs(p.center[0] - 812) <= 3,
       "窗口过期后改锁更近的那只（cx≈812）",
       "锁了 %s" % (str(p.center) if p else "None"))

    # ------------------------------------------------- 9b 保持锁的释放条件（2026-12-03）
    # 用户口径：0.6s 只给「还打得到」的目标吃。怪被打死（漏检变陈旧）/ 自己走出盒
    # 就立刻释放换下一只，不许为了这半秒锁着打空的；盒内有目标时不许锁框外候补。
    print("\n[9b] 保持锁释放：死了 / 出盒立刻换人，盒内优先于框外")
    from core.tracker import TrackedMob

    def traj(tid: int, cx: float, cy: float, ts: float,
             w: float = 40.0, h: float = 40.0) -> TrackedMob:
        return TrackedMob(track_id=tid, name="绿水灵",
                          bbox=(int(cx - w / 2), int(cy - h / 2), int(w), int(h)),
                          cx=float(cx), cy=float(cy), w=w, h=h, score=0.90,
                          last_update_ts=ts, last_track_ts=ts,
                          attack_observation_hard_timeout_sec=0.30)

    boxf = (750.0, 250.0, 900.0, 350.0)       # 前盒：以 anchor(=cx,cy) 判框

    trf = MobTracker(cfg)
    p = trf.pick_target(tracks=[traj(101, 800, 300, 0.0), traj(102, 880, 300, 0.0)],
                        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.0)
    ck(p is not None and p.track_id == 101, "先锁盒内最近的那只（#101，d=10）",
       "锁了 %s" % (p.describe() if p else "None"))
    # ① 同一只往右滑出盒（还在视野里，只是打不到了）
    p = trf.pick_target(tracks=[traj(101, 920, 300, 0.10), traj(102, 880, 300, 0.10)],
                        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.10)
    ck(p is not None and p.track_id == 102,
       "锁定目标走出攻击盒 → 立刻换下一只（不等 0.6s）",
       "锁了 %s" % (p.describe() if p else "None"))

    # ② 被打死：漏检后时间戳不再更新 → 0.4s 后已陈旧，池里根本没有它
    trg = MobTracker(cfg)
    p = trg.pick_target(tracks=[traj(201, 800, 300, 0.0), traj(202, 880, 300, 0.0)],
                        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.0)
    locked_g = p.track_id if p else None
    p = trg.pick_target(tracks=[traj(201, 800, 300, 0.0),      # 死亡后不再刷新
                                traj(202, 880, 300, 0.40)],
                        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.40)
    ck(locked_g == 201 and p is not None and p.track_id == 202,
       "锁定目标被打死变陈旧 → 立刻换下一只（不对尸体空挥）",
       "锁了 %s" % (p.describe() if p else "None"))

    # ③ 盒内优先：上一拍锁的是框外候补，这一拍盒里出现目标 → 立刻放弃框外锁
    trh = MobTracker(cfg)
    p = trh.pick_target(tracks=[traj(301, 400, 300, 0.0)], player_pos=(790, 300),
                        facing=1, attack_rect=boxf,
                        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 301, "框外同层怪仍能被锁（逼近要靠它）",
       "锁了 %s" % (p.describe() if p else "None"))
    p = trh.pick_target(tracks=[traj(301, 400, 300, 0.10), traj(302, 800, 300, 0.10)],
                        player_pos=(790, 300), facing=1, attack_rect=boxf,
                        include_out_of_range=True, now=0.10)
    ck(p is not None and p.track_id == 302,
       "盒内出现目标 → 立刻放弃框外锁（优先保框内，不再出框）",
       "锁了 %s" % (p.describe() if p else "None"))

    print("\n[9c] 朝向偏好只管「已经打得到」：框外追怪纯就近（2026-12-03 用户实测）")
    # 现象：身后 120px 有怪，脚本却先去追面朝方向 400px 外那只。原因是 key(c) 里
    # same_side 排在 distance 前面，且对 reach==2（框外要跑过去）也生效。
    tri = MobTracker(cfg)
    p = tri.pick_target(tracks=[traj(401, 1200, 300, 0.0),   # 面朝方向（右）410px
                                traj(402, 650, 300, 0.0)],   # 身后 140px
                        player_pos=(790, 300), facing=1, attack_rect=boxf,
                        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 402,
       "框外候补纯比距离：身后 140px 的那只优先于面朝方向 410px 那只",
       "锁了 %s" % (p.describe() if p else "None"))

    trj = MobTracker(cfg)
    p = trj.pick_target(tracks=[traj(411, 760, 300, 0.0),    # 盒内、身后侧（d=30）
                                traj(412, 880, 300, 0.0)],   # 盒内、面朝方向（d=90）
                        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.0)
    ck(p is not None and p.track_id == 412,
       "盒内仍然优先面朝那只（朝向偏好没被一起删掉）",
       "锁了 %s" % (p.describe() if p else "None"))

    # ------------------------------------------------- 9d 邻域密度选怪（2026-12-12）
    #
    # 算式：score = density * density_w - (distance + 异侧? side_pen : 0)
    # 只在**同一 reach 档内**比 —— 「能直接打 > 只需转身 > 框外」仍是第一优先，
    # 否则远处怪堆会把前盒里那只压下去，变成明明能打却转头去追（主动造空挥）。
    #
    # 密度的实际作用域要说清：攻击盒只有 ~150px 宽，而 density_radius=200，
    # 所以**盒内所有怪的密度恒等** → 盒内比分数等价于纯就近，原行为不变。
    # 密度真正起作用的地方是「框外有多堆怪，先追哪一堆」。
    print("\n[9d] 邻域密度选怪：框外舍近求远打怪堆，盒内行为不变")
    _pick = MobTracker(dict(cfg))
    p = _pick.pick_target(
        tracks=[traj(501, 500, 300, 0.0),                       # 左：落单，d=290
                traj(502, 1300, 300, 0.0),                      # 右：三只堆
                traj(503, 1350, 300, 0.0),
                traj(504, 1400, 300, 0.0)],
        player_pos=(790, 300), facing=1, attack_rect=boxf,
        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 502 and p.density == 3,
       "框外：右边 3 只堆（d=510）压过左边落单（d=290）",
       "锁了 %s" % (p.describe() if p else "None"))

    _pick0 = MobTracker(dict(cfg, density_w=0.0))
    p = _pick0.pick_target(
        tracks=[traj(511, 500, 300, 0.0), traj(512, 1300, 300, 0.0),
                traj(513, 1350, 300, 0.0), traj(514, 1400, 300, 0.0)],
        player_pos=(790, 300), facing=1, attack_rect=boxf,
        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 511,
       "density_w=0 → 关闭密度、退回纯就近（选 d=290 那只）",
       "锁了 %s" % (p.describe() if p else "None"))

    _pickr = MobTracker(dict(cfg))
    p = _pickr.pick_target(
        tracks=[traj(521, 800, 300, 0.0),                       # 前盒内，d=10
                traj(522, 1300, 300, 0.0), traj(523, 1350, 300, 0.0),
                traj(524, 1400, 300, 0.0)],                     # 框外三只堆
        player_pos=(790, 300), facing=1, attack_rect=boxf,
        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 521,
       "reach 仍是第一优先：前盒 1 只压过框外 3 只堆（不许舍近求远到打不到）",
       "锁了 %s" % (p.describe() if p else "None"))

    _pickd = MobTracker(dict(cfg))
    p = _pickd.pick_target(
        tracks=[traj(531, 500, 300, 0.0),                       # 落单 d=290
                traj(532, 1300, 300, 0.0),                      # 距 531 仍有 800
                traj(533, 1550, 300, 0.0)],                     # 距 532 有 250 > 半径
        player_pos=(790, 300), facing=1, attack_rect=boxf,
        include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 531 and p.density == 1,
       "density_radius 边界：间距 250px 的两只不算同伴（各 density=1）",
       "锁了 %s 密度%d" % (p.describe() if p else "None", p.density if p else -1))

    # side_pen：默认 150 在盒内**翻不动**（盒宽只 150，距离差最大 ~70），
    # 所以盒内行为与原来的「朝向硬优先级」完全一致 —— 上面 [9c] 那条用例就是这个。
    # 调到 60 之后软惩罚才真正生效：异侧近 70px 就能盖过同侧的 60px 惩罚。
    _picks = MobTracker(dict(cfg, side_pen=60.0))
    p = _picks.pick_target(
        tracks=[traj(541, 760, 300, 0.0),                       # 异侧 d=30
                traj(542, 890, 300, 0.0)],                      # 同侧 d=100
        player_pos=(790, 300), facing=1, attack_rect=boxf, now=0.0)
    ck(p is not None and p.track_id == 541,
       "side_pen=60 → 盒内软惩罚生效：异侧近 30px 盖过同侧 100px（可调旋钮）",
       "锁了 %s" % (p.describe() if p else "None"))

    # 迟滞：锁住以后，另一个目标只优一点点不让位；拉开门槛才让位
    _pickh = MobTracker(dict(cfg))
    p = _pickh.pick_target(tracks=[traj(601, 600, 300, 0.0)], player_pos=(790, 300),
                           facing=1, attack_rect=boxf,
                           include_out_of_range=True, now=0.0)
    ck(p is not None and p.track_id == 601, "先锁框外 601（唯一候选）",
       "锁了 %s" % (p.describe() if p else "None"))
    p = _pickh.pick_target(tracks=[traj(601, 600, 300, 0.10),   # d=190
                                   traj(602, 960, 300, 0.10)],  # d=170，只优 20
                           player_pos=(790, 300), facing=1, attack_rect=boxf,
                           include_out_of_range=True, now=0.10)
    ck(p is not None and p.track_id == 601,
       "只优 20px（< margin 175）→ 持锁不换（防左右横跳）",
       "锁了 %s" % (p.describe() if p else "None"))
    p = _pickh.pick_target(tracks=[traj(601, 300, 300, 0.20),   # d=490，差 320
                                   traj(602, 960, 300, 0.20)],
                           player_pos=(790, 300), facing=1, attack_rect=boxf,
                           include_out_of_range=True, now=0.20)
    ck(p is not None and p.track_id == 602,
       "拉开 320 > margin 175 → 让位换目标（该转就转）",
       "锁了 %s" % (p.describe() if p else "None"))

    print("\n[10] 只打攻击盒内 + 只打新鲜目标")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 400, 300), det(210100, "绿水灵", 900, 300)], ts=0.0)
    box = (700.0, 200.0, 1000.0, 400.0)
    p = tr.pick_target(player_pos=(850, 300), facing=1, attack_rect=box, now=0.0)
    ck(p is not None and p.center[0] == 900, "盒外的怪物不选",
       "锁了 %s" % (str(p.center) if p else "None"))
    # 过期时刻跟着 tracker 真实的门控走（原来硬编码 0.80，attack_max_age 从 0.30
    # 调到 0.80 后这一拍正好等于门限、判成新鲜 → 用例自己失效）。
    p2 = tr.pick_target(player_pos=(850, 300), facing=1, attack_rect=box,
                        now=tr.max_age + 0.05)
    ck(p2 is None, "全部过期时返回 None（不许空挥）",
       "返回 %s" % (p2.describe() if p2 else "None"))

    # ---------------------------------------------------------------- 10b 框外目标
    # 2026-12-03：engine 恒传 attack_rect，上面那条过滤把框外目标全丢掉 →
    # CombatFSM 的 APPROACHING 变成死代码（实测「怪在屏幕里，人站着不动」）。
    print("\n[10b] 框外目标：默认仍不选，显式开 include_out_of_range 才返回")
    tr_b = MobTracker(cfg)
    tr_b.step([det(210100, "绿水灵", 400, 300)], ts=0.0)
    p_none = tr_b.pick_target(player_pos=(850, 300), facing=1, attack_rect=box, now=0.0)
    ck(p_none is None, "默认口径下框外目标仍然不选（旧语义一字不变）",
       "返回 %s" % (p_none.describe() if p_none else "None"))
    p_out = tr_b.pick_target(player_pos=(850, 300), facing=1, attack_rect=box,
                             include_out_of_range=True, now=0.0)
    ck(p_out is not None and p_out.center[0] == 400 and not p_out.is_in_attack_range,
       "开开关后返回框外新鲜怪（战斗层靠它走逼近）",
       "返回 %s" % (p_out.describe() if p_out else "None"))

    # ------------------------------------------------------------- 10c 框外候补按层过滤
    # 2026-12-03 实测：上层平台的怪被当次优候补抢走 target → 每帧「进 ATTACKING →
    # can_reach 失败 → 退出」，6 条打击记录全出框（y 溢出 187~259），一次没打出去。
    print("\n[10c] 框外候补只捞同层（04 §8 跨层怪不追），盒内的一律放行")
    tr_c = MobTracker(cfg)
    tr_c.step([det(210100, "绿水灵", 400, 300)], ts=0.0)      # 同层（脚底差 0）、框外
    p_same = tr_c.pick_target(player_pos=(850, 300), facing=1, attack_rect=box,
                              include_out_of_range=True, now=0.0)
    ck(p_same is not None and p_same.center[0] == 400,
       "同层框外怪仍进池（逼近逻辑不受影响）",
       "返回 %s" % (p_same.describe() if p_same else "None"))

    tr_d = MobTracker(cfg)
    tr_d.step([det(210100, "绿水灵", 400, 50)], ts=0.0)       # 上层平台，脚底差 250
    p_up = tr_d.pick_target(player_pos=(850, 300), facing=1, attack_rect=box,
                            include_out_of_range=True, now=0.0)
    ck(p_up is None, "上层平台的怪不进池（不再抢 target 打空挥）",
       "返回 %s" % (p_up.describe() if p_up else "None"))

    tr_e = MobTracker(cfg)
    tr_e.step([det(210100, "绿水灵", 700, 200)], ts=0.0)      # 脚底差 -100，但盒子够高
    tall = (0.0, -100.0, 1200.0, 700.0)                        # 上 350 / 下 350（周身技）
    p_in = tr_e.pick_target(player_pos=(850, 300), facing=1, attack_rect=tall,
                            include_out_of_range=True, now=0.0)
    ck(p_in is not None and p_in.is_in_attack_range,
       "盒内可打的一律放行（纵向差 100 > 60 也不滤，防换大纵向技能误杀）",
       "返回 %s" % (p_in.describe() if p_in else "None"))

    # ------------------------------------------------------------------ 02 §6.2 身后回身盒
    # 攻击盒改成「前方单侧、身后 0」之后，身后的怪只能靠 rear_attack_box 进来。
    # 不传 rear_rect 就是老行为：身后那只对它而言根本不存在。
    print("\n[11] 身后回身盒（02 §6.2）：前方 0 身后也有怪时，不许当作没怪")
    tr = MobTracker(cfg)
    tr.step([det(210100, "绿水灵", 430, 300)], ts=0.0)
    front = (500.0, 218.0, 662.0, 382.0)      # 朝右：前方 162px
    rear = (338.0, 218.0, 500.0, 382.0)       # 转身后能打到：左侧 162px
    p3 = tr.pick_target(player_pos=(500, 300), facing=1,
                        attack_rect=front, rear_rect=rear, now=0.0)
    ck(p3 is not None and p3.needs_turn and not p3.is_in_attack_range,
       "身后 70px 的怪被锁到，标记 needs_turn",
       "返回 %s turn=%s" % (p3.describe() if p3 else "None",
                            getattr(p3, "needs_turn", None)))
    p4 = tr.pick_target(player_pos=(500, 300), facing=1, attack_rect=front, now=0.0)
    ck(p4 is None, "不给后盒时丢掉（旧行为，说明这条改动确实是必须的）",
       "返回 %s" % (p4.describe() if p4 else "None"))

    # 转身之后：同一只怪应该落进前盒，不许再要求转身（否则会左右抽）
    tr2 = MobTracker(cfg)
    tr2.step([det(210100, "绿水灵", 430, 300)], ts=0.0)
    front_l = (338.0, 218.0, 500.0, 382.0)    # 朝左：前方 162px
    rear_l = (500.0, 218.0, 662.0, 382.0)
    p5 = tr2.pick_target(player_pos=(500, 300), facing=-1,
                         attack_rect=front_l, rear_rect=rear_l, now=0.0)
    ck(p5 is not None and p5.is_in_attack_range and not p5.needs_turn,
       "转身后同一只怪进前盒，不再要求转身（防左右抽）",
       "返回 %s" % (p5.describe() if p5 else "None"))

    print("\n[11b] 前盒优先：前方和身后各有一只，先打前面那只")
    tr3 = MobTracker(cfg)
    tr3.step([det(210100, "绿水灵", 560, 300), det(210100, "绿水灵", 420, 300)], ts=0.0)
    p6 = tr3.pick_target(player_pos=(500, 300), facing=1,
                         attack_rect=front, rear_rect=rear, now=0.0)
    ck(p6 is not None and p6.center[0] == 560 and p6.is_in_attack_range,
       "前盒目标优先于后盒目标",
       "锁了 %s" % (str(p6.center) if p6 else "None"))

    # ---------------------------------------------- [12] 合并模型的朝向接线（2026-12-12）
    # 只验「映射对、传得对、仲裁规则对」，不验模型准不准（那要实机一局）。
    print("\n[12] 合并模型：玩家类映射 + worker 透传 + 视觉仲裁")
    import numpy as np

    from core.detectworker import DetectWorker
    from core.mainview import FacingEngine
    from core.yolo_matcher import player_class_map

    cids, dirs = player_class_map(["斧木妖", "黑斧木妖",
                                   "主角色_左", "主角色_右", "主角色_中"])
    ck(cids == {2, 3, 4} and dirs == {2: "left", 3: "right", 4: "center"},
       "合并模型：三个方向类都算人，方向按名字后缀映射", (cids, dirs))
    c2, d2 = player_class_map(["蓝蜗牛", "木妖", "主角色"])
    ck(c2 == {2} and d2 == {}, "老模型单「主角色」类：认人但不产方向", (c2, d2))

    class _FakeHit:
        def __init__(self) -> None:
            self.n = 0

        def detect(self, frame, ts=None, mob_ids=None):
            self.n += 1
            from core.matcher import DetectResult
            return DetectResult(ts=ts or 0.0, player_dir="left", player_dir_score=0.9)

        def close(self):
            pass

    fh = _FakeHit()
    wk = DetectWorker(fh)
    wk.submit(np.zeros((16, 16, 3), np.uint8), 1.0, mob_ids=set())
    r1 = wk.wait(2.0)
    wk.close()
    ck(fh.n == 1 and r1 is not None and getattr(r1, "player_dir", None) == "left",
       "单模型同批产出的 player_dir 经 worker 透传到上层",
       (fh.n, getattr(r1, "player_dir", None)))

    fe = FacingEngine({})                       # 走默认配置：验的就是实机生效的那套
    step, thr, guard = fe.visual_stable, fe.visual_min_score, fe.visual_guard_sec
    ck(step == 2 and abs(thr - 0.60) < 1e-6 and abs(guard - 0.15) < 1e-6,
       "默认门槛（stable=2 / min_score=0.60 / guard=0.15）", (step, thr, guard))
    fe.current_facing = "right"
    for i in range(step - 1):                   # 差一批到 stable → 不许改
        fe.note_visual("left", 0.9, now=100.0 + i * 0.1)
    ck(fe.current_facing == "right" and fe.vis_flip == 0,
       "差一批到 stable 不改判（visual_stable=%d）" % step, fe.current_facing)
    fe.note_visual("left", 0.9, now=100.0 + (step - 1) * 0.1)
    ck(fe.current_facing == "left" and fe.vis_flip == 1,
       "连满 %d 批同向 → 改判并计数" % step, (fe.current_facing, fe.vis_flip))

    fe = FacingEngine({})
    fe.current_facing = "right"
    for i in range(step + 2):                   # 0.55 连给很多批，仍然不够
        fe.note_visual("left", 0.55, now=150.0 + i * 0.1)
    ck(fe.current_facing == "right" and fe.vis_flip == 0,
       "0.55 分不到 min_score=%.2f，连给 %d 批也不改判" % (thr, step + 2),
       fe.current_facing)

    fe = FacingEngine({})                       # 新引擎：连击计数必须是干净的
    fe.current_facing = "right"
    fe.note_visual("left", 0.9, now=200.0)      # 连击 1
    fe.note_visual("left", 0.10, now=200.1)     # 分数不够 → 连击清零
    fe.note_visual("left", 0.9, now=200.2)      # 重新从 1 开始（还没到 stable）
    ck(fe.current_facing == "right", "低分批打断连击（不拿靠不住的分改判）",
       fe.current_facing)

    # 攻击锁：2026-12-12 视觉主力档起**不再拦视觉**（hold 每拍续锁会把视觉永久
    # 关在门外，那是「朝向只认发键」的根因）；盒子改吃 cmd_facing 所以安全。
    # 但退回档（visual_primary=False）必须仍然拦 —— 两档都要验。
    fe.current_facing = "right"
    fe.vis_flip = 0
    fe.lock("right", 10.0, now=300.0)
    for i in range(4):
        fe.note_visual("left", 0.9, now=300.3 + i * 0.1)   # 跳过发键守卫窗 0.15s
    ck(fe.current_facing == "left" and fe.vis_flip == 1,
       "视觉主力档：攻击锁窗内视觉能改信念（不然永远插不上手）",
       (fe.current_facing, fe.vis_flip))
    ck(fe.box_facing(now=300.6) == "left",
       "档 2：锁窗内攻击盒跟**信念**（已删「信 cmd_facing」那条口径）",
       fe.box_facing(now=300.6))

    fe = FacingEngine({"visual_primary": False})
    fe.current_facing = "right"
    fe.vis_flip = 0
    fe.lock("right", 10.0, now=300.0)
    for i in range(4):
        fe.note_visual("left", 0.9, now=300.3 + i * 0.1)
    ck(fe.current_facing == "right" and fe.vis_flip == 0,
       "退回档（visual_primary=False）：攻击锁窗内视觉一律不改", fe.current_facing)

    # 视觉主力档：发键只写 cmd_facing、不抢信念；攻击盒另有口径
    # 2026-12-12 档 1：`_vis_ts` / `visual_alive()` 已随断检兜底一起删除。
    fe = FacingEngine({})
    fe.current_facing = "left"
    fe.note_dir(1)                               # 走位发右（真实时钟）
    ck(fe.current_facing == "left" and fe.cmd_facing == "right",
       "视觉主力档：发键只写 cmd_facing，不顶掉视觉信念（滞后帧不许回流）",
       (fe.current_facing, fe.cmd_facing))
    ck(fe.box_facing(now=fe._cmd_ts + 0.2) == "left"
       and fe.box_facing(now=fe._cmd_ts + 2.0) == "left",
       "档 2：发键后 0.2s / 2s 攻击盒都还是信念（不再有 1.5s 指令窗）",
       (fe.box_facing(now=fe._cmd_ts + 0.2), fe.box_facing(now=fe._cmd_ts + 2.0)))

    # 档 2 修的真 bug：`_hold_tick` 每拍调 `lock()` 续锁，原来每次都刷 `_cmd_ts`
    # → 守卫窗 0.15s 在长按期间永远过不去 → 打怪全程视觉被挡在门外。
    # 这条断言就是那个回归的守门人：每 25ms 续一次锁，YOLO 每 50ms 报一次 left。
    fe = FacingEngine({})
    fe.current_facing = "right"
    for i in range(40):
        now_i = 500.0 + i * 0.025
        fe.lock("right", 0.30, now=now_i)          # 与 combat._hold_tick 同频
        if i % 2 == 0:
            fe.note_visual("left", 0.9, now=now_i)
    ck(fe.current_facing == "left" and fe.vis_flip >= 1,
       "hold 每拍续锁不再把视觉挡在门外（_cmd_ts 只由真发键刷新）",
       (fe.current_facing, fe.vis_flip))

    # 档 3 修的同款 bug（2026-12-12，第二个入口）：`walk_to_x` 的点按占空比每 10ms
    # 重下一次同方向键，`_set_dir` 不重发串口但仍 `_notify_dir` → `note_dir` 每 10ms
    # 刷 `_cmd_ts` → 守卫窗在整个走路过程里永远过不去。实测改前 1.2s 内 18 批视觉
    # 报同向、改判 0 次。这三条是那个修复的守门人。
    fe = FacingEngine({})
    fe.cmd_facing = "left"
    fe.note_dir(1)                                # 真换向（左→右）：必须开窗
    ts0 = fe._cmd_ts
    fe._vs_dir, fe._vs_n = "left", 1              # 假装视觉已连了 1 批
    fe.note_dir(1)                                # 同向重下（走路点按占空比）
    fe.note_dir(1)
    ck(fe._cmd_ts == ts0, "同方向重下不刷新发键守卫窗（走路时视觉不许被永久挡住）",
       (round(ts0, 3), round(fe._cmd_ts, 3)))
    ck(fe._vs_dir == "left" and fe._vs_n == 1,
       "同方向重下不清视觉连击计数（否则永远凑不满 visual_stable 批）",
       (fe._vs_dir, fe._vs_n))
    fe.note_dir(0)                                # 松键
    ck(fe._cmd_ts == ts0 and fe.cmd_facing == "right",
       "松键（0）不刷窗、也不把 cmd_facing 改成 0", (fe._cmd_ts == ts0, fe.cmd_facing))
    fe.note_dir(-1)                               # 真换向（右→左）
    ck(fe._cmd_ts > ts0 and fe._vs_n == 0,
       "真换向仍刷新窗口并清视觉连击", (fe._cmd_ts > ts0, fe._vs_n))

    # 断检兜底**已删**（2026-12-12 档 1，用户拍板「纯视觉」）：YOLO 缺席时信念
    # 冻结在最后一个过线方向，不再回落到方向键。这条断言就是那个改动的守门人。
    fe = FacingEngine({})
    fe.current_facing = "left"
    fe.note_dir(1)
    ck(fe.current_facing == "left" and fe.cmd_facing == "right"
       and fe.confidence < 1.0,
       "断检兜底已删：发键只改 cmd_facing，信念冻结等视觉（置信也不许刷成 1.0）",
       (fe.current_facing, fe.cmd_facing, fe.confidence))

    fe = FacingEngine({})
    fe.current_facing = "right"
    # 显式给 `_cmd_ts`：不靠 note_dir 的真实时钟，避免「4 次调用耗时 > guard」让断言
    # 随机器快慢抖动。4 批共 0.09s，仍落在 guard 0.15s 内。
    fe._cmd_ts = 1000.0
    for i in range(4):
        fe.note_visual("left", 0.9, now=1000.0 + i * 0.03)
    ck(fe.current_facing == "right",
       "发键后保护窗内不改（guard=%.2fs，4 批共 0.09s）" % fe.visual_guard_sec,
       fe.current_facing)
    # 过窗之后必须能接管：guard 收得太狠就变成永久屏蔽，这条防的就是那个
    fe.note_visual("left", 0.9, now=1000.0 + fe.visual_guard_sec + 0.01)
    fe.note_visual("left", 0.9, now=1000.0 + fe.visual_guard_sec + 0.08)
    ck(fe.current_facing == "left" and fe.vis_flip == 1,
       "guard 过期后视觉能接管（不是永久屏蔽）", (fe.current_facing, fe.vis_flip))

    fe = FacingEngine({})
    fe.current_facing = "right"
    for i in range(4):
        fe.note_visual("center", 0.95, now=500.0 + i * 0.1)
    ck(fe.current_facing == "right", "背面视角（中）只冻结不改", fe.current_facing)

    # `vis_sure`：视觉「确认过」的方向，单独一格给 05 层 combat 判吞键（2026-12-12）。
    # 必须凑够 `visual_stable` 批才写 —— 单批就写等于把「拿初始值当证据」那个缺陷
    # 搬到新字段上；combat 用它时无法再分辨「视觉说的」还是「启动默认的」。
    fe = FacingEngine({})
    fe.current_facing = "right"
    fe.note_visual("left", 0.9, now=2000.0)
    ck(fe.vis_sure is None, "vis_sure：单批不够 stable → 不算「视觉确认过」", fe.vis_sure)
    fe.note_visual("left", 0.9, now=2000.1)
    ck(fe.vis_sure == "left" and fe.current_facing == "left",
       "vis_sure：凑够 stable 批 → 记下确认方向（与改判同步）",
       (fe.vis_sure, fe.current_facing))

    fe = FacingEngine({})
    for i in range(3):
        fe.note_visual("left", 0.30, now=2100.0 + i * 0.1)
    ck(fe.vis_sure is None, "vis_sure：分数不到 min_score 的批不算确认", fe.vis_sure)
    for i in range(3):
        fe.note_visual("center", 0.95, now=2110.0 + i * 0.1)
    ck(fe.vis_sure is None, "vis_sure：背面视角（中）不算确认方向", fe.vis_sure)

    fe = FacingEngine({"visual_enable": False})
    for i in range(4):
        fe.note_visual("left", 0.9, now=2200.0 + i * 0.1)
    ck(fe.vis_sure is None,
       "vis_sure：visual_enable=False 只统计，不产生确认", fe.vis_sure)

    fe = FacingEngine({"visual_enable": False})
    fe.current_facing = "right"
    for i in range(4):
        fe.note_visual("left", 0.9, now=700.0 + i * 0.1)
    vs = fe.visual_stats()
    ck(fe.current_facing == "right" and vs["n"] == 4,
       "visual_enable=False 退回只统计（可一键关掉）", (fe.current_facing, vs["n"]))
    ck(fe.visual_stats()["n"] == 0, "visual_stats 默认清零（60s 一次一行）", "未清零")

    # ----------------------------------------- [13] 朝向与位置同源（2026-12-12）
    # 串台事故：位置按连续性挑了 A，方向却取整帧最高分框 B。这里用「路人分数
    # 更高、位置更远」的构造复现，验证方向跟着 _yp 走、不跟着最高分走。
    print("\n[13] 朝向与位置同源：路人分数更高时不许取到路人的方向")
    from core.mainview import MainViewDetector, _DIR_OF_NAME
    from core.matcher import Detection

    ck(_DIR_OF_NAME == {"主角色_左": "left", "主角色_右": "right", "主角色_中": "center"},
       "类名后缀 → left/right/center 映射表", _DIR_OF_NAME)

    def _mk_mv():
        mv = object.__new__(MainViewDetector)   # 绕过 __init__：不加载任何模板
        mv._yp = None
        mv.yolo_max_age = 0.6
        mv.yolo_jump_max = 180.0
        return mv

    me0 = Detection(mob_id=-1, name="主角色_左", box=(100, 200, 40, 55), score=0.70)
    me1 = Detection(mob_id=-1, name="主角色_左", box=(108, 200, 40, 55), score=0.62)
    wayfarer = Detection(mob_id=-1, name="主角色_右", box=(900, 300, 40, 55), score=0.97)

    mv = _mk_mv()
    mv.update_player_from_yolo([me0], 10.0)      # 首帧：只有自己
    ck(mv.player_dir_from_yp(10.05) == ("left", 0.70),
       "首帧方向与位置同源（left / 0.70）", mv.player_dir_from_yp(10.05))

    mv.update_player_from_yolo([me1, wayfarer], 10.2)   # 路人分数 0.97 更高
    d, s = mv.player_dir_from_yp(10.25)
    ck(d == "left" and abs(s - 0.62) < 1e-6,
       "路人 0.97 在旁边时，方向仍取自己那框（不是最高分框）", (d, s))

    ck(mv.player_dir_from_yp(11.0) == (None, 0.0),
       "超过 yolo_max_age 的旧框不给方向（宁可没有，不能给错）",
       mv.player_dir_from_yp(11.0))

    old_v7 = Detection(mob_id=-1, name="主角色", box=(100, 200, 40, 55), score=0.9)
    mv2 = _mk_mv()
    mv2.update_player_from_yolo([old_v7], 20.0)
    ck(mv2.player_dir_from_yp(20.05) == (None, 0.0),
       "旧 v7 单「主角色」类：有位置但不给方向", mv2.player_dir_from_yp(20.05))


    # ---------------------------------------------------------------- 汇总
    print("\n" + "=" * 62)
    total = ck.ok + len(ck.bad)
    print("自测 %d/%d 通过" % (ck.ok, total))
    if ck.bad:
        for b in ck.bad:
            print("  未通过：%s" % b)
        return 1
    return 0


# --------------------------------------------------------------------------- 真帧回放

def replay(image: str, frames: int, loop: bool) -> int:
    import cv2
    from core import mobs as moblib

    cfg = load()
    mot_cfg = cfg.get("mot", {})
    b = np.fromfile(image, dtype=np.uint8)
    frame = cv2.imdecode(b, cv2.IMREAD_UNCHANGED)
    if frame is None:
        print("读不到图：%s" % image)
        return 1
    H, W = frame.shape[:2]
    print("画面 %dx%d   %s" % (W, H, image))

    m = Matcher(cfg)
    print(m.info())
    tr = MobTracker(mot_cfg)
    print("追踪器：关联 %.0fpx / 缓冲 %.2fs%s / 攻击时限 %.2fs / 保持 %.2fs\n" % (
        tr.assoc_dist, tr.buffer_sec,
        "（自适应 ×%.0f 个检测周期）" % tr.buffer_frames if tr.buffer_adaptive else "",
        tr.max_age, tr.hold_sec))

    ts = 0.0
    for i in range(frames):
        r = m.detect(frame, ts=ts)
        # 第 3 帧起故意丢掉一半检测，模拟受击闪白/漏检，看轨迹能不能扛住
        dets = r.detections
        if i >= 2 and len(dets) > 1:
            dets = dets[::2]
        tr.step(dets, ts=ts, full_scan=True)
        tgt = tr.pick_target(player_pos=(W / 2, H / 2), facing=1, now=ts)
        print("帧%d ts=%.2f 检测 %d（喂 %d）→ 轨迹 %d | 锁：%s" % (
            i, ts, len(r.detections), len(dets), len(tr.tracks),
            tgt.describe() if tgt else "无"))
        for t in tr.tracks:
            print("    #%-3d %-8s(%d) cx=%.0f cy=%.0f %dx%d hits=%d 漏%d 未更新%.2fs %s" % (
                t.track_id, t.name, t.mob_id, t.cx, t.cy, t.w, t.h, t.hits,
                t.consecutive_full_scan_misses, t.time_since_update_sec,
                "新鲜" if t.is_fresh_for_attack(ts) else "过期"))
        ts += 0.10
        print("    耗时 %s" % r.summary())
        if not loop:
            break
    m.close()
    return 0


def pipeline(image: str, frames: int) -> int:
    """验证 03 §8.2：抓帧不阻塞，检测跟不上时丢帧而不是堵画面。"""
    import time

    import cv2

    from core.detectworker import DetectWorker

    cfg = load()
    b = np.fromfile(image, dtype=np.uint8)
    frame = cv2.imdecode(b, cv2.IMREAD_UNCHANGED)
    if frame is None:
        print("读不到图：%s" % image)
        return 1
    print("画面 %dx%d   %s" % (frame.shape[1], frame.shape[0], image))
    m = Matcher(cfg)
    w = DetectWorker(m)
    tr = MobTracker(cfg.get("mot", {}))

    # 第一档：全库扫一帧，拿到活跃怪种
    print("第 1 档 全库扫描（159 只全比）：")
    w.submit(frame.copy(), 0.0)
    res = w.wait(3.0)
    if res is None:
        print("  全库扫描超时")
        w.close()
        return 1
    active = {d.mob_id for d in res.detections}
    tr.step(res.detections, ts=0.0, full_scan=True)
    print("  %s" % res.summary())
    print("  活跃怪种 %s → 后续帧只扫这几种\n" % (sorted(active) or "无"))

    print("第 2 档 活跃集快路径（抓帧 10fps、每帧 submit、主循环每帧 poll）：")
    got = 0
    t0 = time.perf_counter()
    for i in range(1, frames + 1):
        ts = i * 0.10
        w.submit(frame.copy(), ts, mob_ids=active)   # 抓帧侧：立刻返回
        res = w.poll()                               # 主循环侧：有就吃，没有靠外推
        if res is not None:
            got += 1
            tr.step(res.detections, ts=res.ts, full_scan=False)
            print("  帧%d poll 拿到 %-32s 轨迹 %d" % (i, res.summary(), len(tr.tracks)))
        else:
            tr.step([], ts=ts, full_scan=False)
            print("  帧%d poll 空（靠外推）%s  轨迹 %d" % (
                i, " " * 30, len(tr.tracks)))
        time.sleep(0.08)          # 凑够 ~10fps 的真实间隔（20ms 抓帧 + 80ms 等下一帧）
    res = w.wait(2.0)
    if res is not None:
        got += 1
        tr.step(res.detections, ts=res.ts, full_scan=False)
        print("  收尾拿到 %-32s 轨迹 %d" % (res.summary(), len(tr.tracks)))
    total = (time.perf_counter() - t0) * 1000
    print("\n主循环 %.0fms / %d 帧 = %.0fms/帧（含 20ms 模拟抓帧间隔）" % (
        total, frames, total / max(1, frames)))
    print("流水线：%s" % w.describe())
    print("拿到检测结果的轮次 %d / %d 帧" % (got, frames))
    w.close()
    return 0


def live(frames: int) -> int:
    """实机跑一遍 L2+L3：抓屏 → 后台检测 → 追踪，看 track_id 是否稳定。"""
    import time

    import cv2

    from core.capture import ScreenCapture
    from core.detectworker import DetectWorker
    from core.window import find_by_keyword

    cfg = load()
    kw = (cfg.get("window") or {}).get("title_keyword", "冒险岛")
    hw = find_by_keyword(kw)
    if not hw:
        print("找不到游戏窗口（关键词 %s）" % kw)
        return 1
    crop = cfg["capture"].get("crop")
    cap = ScreenCapture(hw, crop=tuple(crop) if crop else None)
    m = Matcher(cfg)
    w = DetectWorker(m)
    tr = MobTracker(cfg.get("mot", {}))
    # 人物坐标由 02 主视口模块提供（名字牌）。没有模板就不锁敌，绝不用画面中心凑数。
    mv = None
    try:
        from core.mainview import MainViewDetector
        mv = MainViewDetector(cfg)
        print("人物识别：%s" % mv.info())
    except Exception as exc:
        print("人物识别不可用（%s）→ 本轮只验追踪，不锁敌" % exc)
    active = None
    print("实机运行 %d 帧（约 %.1fs）。全库首帧较慢，之后走活跃集。\n" % (
        frames, frames * 0.1))

    seen: Dict[int, List[float]] = {}
    last_frame = None
    last_mvr = None

    # 首帧同步做一次全库扫描，拿到「这张图现在有哪几种怪」当活跃集。
    # 实时循环里不每帧全库扫是**性能**考虑（1707 宽帧实测 1s/次），不是为了绕开丢弃：
    # 03 §8.2 只丢「因切图导致晚到」的批次，滞后本身不丢。
    frame = None
    for _ in range(5):
        frame = cap.grab()
        if frame is not None:
            break
        time.sleep(0.05)
    if frame is None:
        print("抓帧失败：窗口最小化 / 被别的窗口全屏遮挡。")
        cap.close()
        w.close()
        return 1
    print("首帧全库扫描（同步，约 0.5s）…")
    w.submit(frame, time.perf_counter())
    res = w.wait(4.0)
    if res is not None and not res.error:
        tr.step(res.detections, ts=res.ts, full_scan=True)
        if res.detections:
            active = {d.mob_id for d in res.detections}
        last_frame = frame
        print("  %s → 活跃怪种 %s\n" % (res.summary(), sorted(active or [])))
    else:
        print("  全库扫描失败/超时，继续按全库扫\n")

    t_start = time.perf_counter()
    for i in range(frames):
        t = time.perf_counter()
        frame = cap.grab()
        if frame is None:
            print("抓帧失败：窗口最小化 / 被别的窗口全屏遮挡。")
            break
        w.submit(frame, t, mob_ids=active)
        res = w.poll()
        if res is not None and not res.error:
            tr.step(res.detections, ts=res.ts, full_scan=(active is None))
            if res.detections:
                active = {d.mob_id for d in res.detections}
            stat = res.summary()
            last_frame = frame
        else:
            tr.step([], ts=t, full_scan=False)
            stat = "（等检测）" if not res else "检测异常 %s" % res.error
        for tk in tr.tracks:
            seen.setdefault(tk.track_id, []).append(tk.cx)
        # 02 → 03 §7：人物坐标 + 朝向 + 攻击盒喂给锁敌
        self_pos, atk, fac = None, None, 1
        if mv is not None:
            mvr = mv.detect(frame, t)
            if mvr.player_found:
                self_pos = mvr.player_pos
                atk = mvr.attack_box
                fac = 1 if mvr.facing_direction == "right" else -1
                last_mvr = mvr
        # attack_box 是 (x,y,w,h)，tracker 要四角 (x0,y0,x1,y1)，必须转换
        pick = tr.pick_target(player_pos=self_pos, facing=fac,
                              attack_rect=to_rect(atk), now=t, require_fresh=False)
        print("帧%-3d %-40s 轨迹 %d 人%s 锁%s  %s" % (
            i, stat, len(tr.tracks),
            "%d,%d" % self_pos if self_pos else "-",
            pick.describe() if pick else "无",
            " ".join("#%d@%.0f%s" % (tk.track_id, tk.cx,
                                     "" if tk.is_fresh_for_attack(t) else "过期")
                     for tk in tr.tracks)))
        gap = 0.1 - (time.perf_counter() - t)
        if gap > 0:
            time.sleep(gap)

    cost = (time.perf_counter() - t_start) * 1000
    print("\n%d 帧 %.0fms（%.0fms/帧）| 流水线：%s" % (
        frames, cost, cost / max(1, frames), w.describe()))
    print("\ntrack_id 存活情况（同一只怪的 cx 抖动）= 追踪是否稳定：")
    for tid, xs in sorted(seen.items()):
        span = max(xs) - min(xs)
        print("  #%-3d 出现 %2d 帧  cx %.0f~%.0f  跨度 %.0fpx%s" % (
            tid, len(xs), min(xs), max(xs), span,
            "  ← 跨度大，可能在追不同的怪或相机在动" if span > 35 else ""))

    if last_frame is not None and (tr.tracks or last_mvr is not None):
        vis = last_frame.copy()
        if last_mvr is not None:
            if last_mvr.attack_box:
                ax, ay, aw, ah = last_mvr.attack_box
                cv2.rectangle(vis, (ax, ay), (ax + aw, ay + ah), (60, 60, 255), 1)
            if last_mvr.player_pos:
                cv2.drawMarker(vis, last_mvr.player_pos, (0, 0, 255),
                               cv2.MARKER_CROSS, 14, 2)
                cv2.putText(vis, "SELF %s" % last_mvr.facing_direction,
                            (last_mvr.player_pos[0] - 26, last_mvr.player_pos[1] - 26),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1)
        for tk in tr.tracks:
            x, y, wd, hh = tk.bbox
            color = (0, 255, 255) if tk.is_fresh_for_attack() else (128, 128, 128)
            cv2.rectangle(vis, (x, y), (x + wd, y + hh), color, 2)
            cv2.putText(vis, "#%d %s" % (tk.track_id, tk.name), (x, max(12, y - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
            if tk.anchor != (0, 0):
                cv2.drawMarker(vis, tk.anchor, (0, 0, 255), cv2.MARKER_CROSS, 9, 1)
        out = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "logs", "track_live.png"))
        cv2.imwrite(out, vis)
        print("\n标注图：%s" % out)
    cap.close()
    w.close()
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv or not argv:
        return selftest()
    frames = 6
    if "--frames" in argv:
        i = argv.index("--frames")
        frames = int(argv[i + 1])
    if "--live" in argv:
        return live(frames)
    img = None
    for flag in ("--image", "--pipeline"):
        if flag in argv:
            i = argv.index(flag)
            img = argv[i + 1] if i + 1 < len(argv) else None
    if not img:
        print("用法：\n"
              "  python tools/probe_track.py --selftest              合成自测（不用开游戏）\n"
              "  python tools/probe_track.py --live [--frames 30]    实机抓屏跑 L2+L3\n"
              "  python tools/probe_track.py --image <png> [--frames N]   历史截图回放\n"
              "  python tools/probe_track.py --pipeline <png> [--frames N] 后台流水线两档对比")
        return 1
    if "--pipeline" in argv:
        return pipeline(img, frames)
    return replay(img, frames, loop=True)


if __name__ == "__main__":
    raise SystemExit(main())
