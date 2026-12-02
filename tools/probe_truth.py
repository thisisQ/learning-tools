#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""内存真值 vs 视觉世界坐标 —— 走位精度对账（只读，不参与控制）。

用法
----
    python tools/probe_truth.py --sec 45
    python tools/probe_truth.py --sec 45 --out logs/truth_run1.jsonl

前提：内存服务开着（`tools\\mem_serv_admin.bat` 管理员，窗口别关）、游戏客户端开着。

为什么必须分「静止帧 / 运动帧」两段统计
----------------------------------------
静止帧测的是**精度**：视觉准不准、与真值差几个像素。
运动帧只有误差均值和极差，**不算滞后** —— 滞后交给 tools/probe_lag.py。

2026-12-02 的教训：这个工具原来按「拿视觉值在内存历史里反向找时刻」估滞后，
报出 86ms/116ms/P95 283ms，全是假的。因为 `视觉−真值` 里含一个随位置变化的
量化残差（19 个静止点内部 sd=0.000，点间从 -14.61 摆到 +1.16，跨度一整格），
最小二乘会把它整块折算成时延。去掉 offset 后实测真滞后 ≤3ms，可视为零。
所以这里**不再报滞后**，要走时延请用 probe_lag.py 的去偏移模式。

静止的判定不看视觉、只看内存：内存坐标在 STILL_WIN 内一个数都没变才算站定。
0.3s 是按走速 60~92px/s 倒推的 —— 站着不动绝不可能产生 18px 以上的位移却读成同一个值。

这个工具**不碰键盘、不写内存、不改任何配置**。pos_getter 仍然走视觉，
真值只在这里做旁路度量，是「改完参数变好还是变坏」的判据。
"""
import argparse
import json
import os
import sys
import time
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

LOGS = os.path.join(ROOT, "logs")

# 静止判定时间窗（秒）。见文件头说明。
STILL_WIN = 0.30
# 一格世界坐标 = 16px（mapfinger/motion 的 quantum 量级），误差判据用它
TILE = 16.0


# --------------------------------------------------------------------- 统计
def _pct(vals, q):
    """分位数，q 取 0~1。空列表返回 None。"""
    if not vals:
        return None
    s = sorted(vals)
    i = int(round(q * (len(s) - 1)))
    return s[max(0, min(len(s) - 1, i))]


def summarize(rows):
    """把逐帧记录压成一份统计。纯函数，自测直接喂合成行。"""
    still = [r for r in rows if r.get("still") and r.get("dx") is not None]
    move = [r for r in rows if r.get("still") is False and r.get("dx") is not None]
    miss = [r for r in rows if r.get("vx") is None]
    out = {
        "frames": len(rows),
        "with_pos": len(rows) - len(miss),
        "miss": len(miss),
        "still": len(still),
        "move": len(move),
        "hit_rate": (len(rows) - len(miss)) / float(len(rows) or 1),
    }

    if still:
        dx = [r["dx"] for r in still]
        dy = [r["dy"] for r in still]
        d = [r["d"] for r in still]
        out["still"] = len(still)
        out["dx_bias"] = sum(dx) / len(dx)          # 系统性偏移：常数偏差可以据此修
        out["dy_bias"] = sum(dy) / len(dy)
        out["dx_abs"] = sum(abs(v) for v in dx) / len(dx)
        out["dy_abs"] = sum(abs(v) for v in dy) / len(dy)
        out["d_mean"] = sum(d) / len(d)
        out["d_p95"] = _pct(d, 0.95)
        out["d_max"] = max(d)
        # d_sd 删了：它从没进过报告，而「常数偏移时离散度为 0」这个性质
        # 直接看 dx_bias 与 mean|dx| 相等就能判（零方差时两者数值相同）。
        # d_max 留着 —— 走动/被撞时它是唯一能看出离群点的量。

    # 运动段不给「滞后」—— 理由见文件头。只报误差水平，且明说是「含量化残差的
    # 混合量」，不能反推时延（曾经反推过，报出 86ms，真值 3ms）。
    if move:
        md = [r["dx"] for r in move]
        out["move_dx_bias"] = sum(md) / len(md)
        out["move_dx_abs"] = sum(abs(v) for v in md) / len(md)
        out["move_d_max"] = max(r["d"] for r in move)

    maps = [r.get("vmap") for r in rows if r.get("vmap")]
    if maps:
        out["vmap"] = maps[-1]
        for r in rows:
            if r.get("vmap"):
                out["vmap_t"] = r["t"]
                break
    return out


def fmt_report(st, secs):
    L = []
    L.append("")
    L.append("=" * 58)
    L.append(" 对账结果   采样 %.1fs   %d 帧" % (secs, st["frames"]))
    L.append("=" * 58)
    L.append(" 有视觉坐标 %d 帧（%.1f%%）   无坐标 %d 帧"
             % (st["with_pos"], st["hit_rate"] * 100.0, st["miss"]))
    if st.get("vmap"):
        L.append(" 地图识别   %s（第 %.1fs 认出）"
                 % (st["vmap"], st.get("vmap_t", 0.0)))
    L.append("")

    if st["still"] < 30:
        L.append("-- 静止精度：样本不足（%d 帧，至少要 30）--" % st["still"])
        L.append("   请站定别动再跑一次。走动期间的位移会掩盖真实误差。")
    else:
        L.append("-- 静止精度（%d 帧）--" % st["still"])
        L.append("   dx 偏移 %+.2f   离散 %.2f      dy 偏移 %+.2f   离散 %.2f"
                 % (st["dx_bias"], st["dx_abs"], st["dy_bias"], st["dy_abs"]))
        L.append("   距离 均值 %.2f   P95 %.2f   最大 %.2f"
                 % (st["d_mean"], st["d_p95"], st["d_max"]))
        verdict = ("合格：误差在一格（%.0fpx）以内" % TILE
                   if st["d_p95"] <= TILE else
                   "超标：P95 %.1f > 一格（%.0fpx），换算链路要查" % (st["d_p95"], TILE))
        L.append("   => " + verdict)
        L.append("   口径：dy 是「黄点」口径（WorldPos 定义），脚底 = 视觉 y + bias_world；")
        L.append("         dx 是量化残差，同一站位是定值、换站位就变，不可补偿")
        # 旧代码在这里报「存在系统性偏移，换算漏了个常量」—— 那条是错的。
        # 2026-12-02 实测 19 个静止点：每点内部 sd=0.000，点间从 -14.61 摆到 +1.16
        # （跨度一整格）。dx 不能补，能补的只有 dy 的黄点 bias。
        if abs(st["dy_bias"]) > TILE:
            L.append("   !! dy=%+.1f 超过一格，先确认 bias_world 是否取错"
                     % st["dy_bias"])

    L.append("")
    if "move_dx_bias" not in st:
        L.append("-- 运动段：没有样本 --")
        L.append("   走动时视觉坐标会短暂不可用，或全程没动过。")
    else:
        L.append("-- 运动段（%d 帧，含撞开/爬绳）--" % st["move"])
        L.append("   dx 均值 %+.2f   离散 %.2f   距离最大 %.2f"
                 % (st["move_dx_bias"], st["move_dx_abs"], st["move_d_max"]))
        L.append("   注：这里不报滞后。走动时 dx 混了量化残差，反推时延会虚高")
        L.append("       （曾报 86ms，真值 ≤3ms）。要时延用 tools/probe_lag.py。")
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------- 自测
def selftest():
    n = 0
    bad = 0

    def ck(cond, name, got=None):
        nonlocal n, bad
        n += 1
        if cond:
            print("  [OK] %s" % name)
        else:
            bad += 1
            print("  [FAIL] %s  got=%r" % (name, got))

    rows = []
    for i in range(100):
        rows.append({"t": i * 0.03, "vx": 100.0, "vy": 50.0, "mx": 100.0, "my": 50.0,
                     "dx": 0.0, "dy": 0.0, "d": 0.0, "still": True})
    for i in range(50):
        rows.append({"t": 3 + i * 0.03, "vx": 120.0, "vy": 50.0, "mx": 126.0, "my": 50.0,
                     "dx": -6.0, "dy": 0.0, "d": 6.0, "still": False})
    st = summarize(rows)
    ck(st["frames"] == 150, "帧数", st["frames"])
    ck(st["still"] == 100, "静止帧数", st["still"])
    ck(st["move"] == 50, "运动帧数", st["move"])
    ck(abs(st["d_mean"]) < 1e-6, "零误差帧均值 0", st["d_mean"])
    ck(abs(st["dx_bias"]) < 1e-6, "零误差帧偏移 0", st["dx_bias"])
    ck(st["d_max"] == 0.0, "零误差帧最大值 0", st["d_max"])
    ck(abs(st["move_dx_bias"] + 6.0) < 1e-6, "运动段 dx 均值", st["move_dx_bias"])
    ck("lag_med" not in st, "不再产出 lag_med（滞后交给 probe_lag）", st.get("lag_med"))
    ck(abs(st["hit_rate"] - 1.0) < 1e-9, "命中率 100%", st["hit_rate"])

    # 系统性偏移：全部 +10
    for r in rows[:100]:
        r["dx"] = 10.0
        r["d"] = 10.0
    st = summarize(rows)
    ck(abs(st["dx_bias"] - 10.0) < 1e-6, "常数偏移被算成 bias", st["dx_bias"])
    # 零方差：常数偏移下 mean|dx| 必须等于 |bias|，离散度自然是 0（d_sd 已删，
    # 用这条等价关系守住同一个性质）
    ck(abs(st["dx_abs"] - 10.0) < 1e-6, "常数偏移时离散度归零", st["dx_abs"])

    # 缺坐标
    rows2 = [{"t": 0.0, "vx": None, "vy": None, "mx": 1, "my": 2,
              "dx": None, "dy": None, "d": None, "still": True}
             for _ in range(10)]
    st = summarize(rows2)
    ck(st["miss"] == 10 and st["with_pos"] == 0, "全缺坐标", (st["miss"], st["with_pos"]))
    ck(st["hit_rate"] == 0.0, "命中率 0", st["hit_rate"])
    ck("still" not in st or st["still"] == 0, "缺坐标不计入静止样本", st.get("still"))

    # 分位数
    ck(_pct([], 0.95) is None, "空列表分位数 None")
    ck(_pct([1, 2, 3, 4, 5], 0.5) == 3, "P50", _pct([1, 2, 3, 4, 5], 0.5))
    ck(_pct([1, 2, 3, 4, 5], 1.0) == 5, "P100", _pct([1, 2, 3, 4, 5], 1.0))

    # 报告不能崩
    txt = fmt_report(summarize(rows), 9.0)
    ck("对账结果" in txt, "报告能生成")
    ck("量化残差" in txt, "dx 口径说明在报告里")
    ck("不报滞后" in txt, "运动段不再报滞后")
    # dy 超过一格才报警（黄点口径的 8px bias 属正常，不该刷警告）
    rows3 = [dict(r, dy=-20.0, d=22.0) for r in rows]
    ck("dy=" in fmt_report(summarize(rows3), 9.0), "dy 超一格会报警")

    print("\n 自测 %d/%d 通过" % (n - bad, n))
    return 0 if bad == 0 else 1


# --------------------------------------------------------------------- 主流程
def run(a):
    from core import config as C
    from core import window as W

    C.load()
    cfg = C.get()
    kw = (cfg.get("window") or {}).get("title_keyword", "北斗")
    hw = W.find_by_keyword(kw)
    if not hw or not W.is_alive(hw):
        print("找不到游戏窗口（关键字 %r）—— 先把客户端开起来" % kw)
        return 2
    cr = W.client_rect(hw)
    if not cr or cr[2] < 800 or cr[3] < 600:
        print("窗口客户区只有 %s，可能是「北斗服务管理器」不是游戏窗口" % (cr,))
        return 2
    print("[窗] %r 客户区 %dx%d @ (%d,%d)" % (W.title_of(hw), cr[2], cr[3], cr[0], cr[1]))

    # ---- 内存服务
    try:
        from tools import memread as M
    except Exception as e:
        print("导入内存工具失败：%s" % e)
        return 2
    try:
        r0 = M.rpc("pos", {}, timeout=5.0)
    except Exception as e:
        print("内存服务连不上 127.0.0.1:%d —— %s" % (M.RPC_PORT, e))
        print("先右键运行 tools\\mem_serv_admin.bat（管理员），窗口保持开着")
        return 2
    if not r0.get("ok") or r0.get("x") is None:
        print("内存服务在，但读不到坐标：%s" % r0.get("text"))
        print("客户端重启过的话地址会变，要重新定位（tools/memread.py setpos）")
        return 2
    print("[真] 内存坐标 (%s, %s)" % (r0["x"], r0["y"]))

    # ---- 视觉
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    vlog_lines = deque(maxlen=300)

    def vlog(s):
        vlog_lines.append(s)
        print("   | " + s)

    resolver = MapResolver(cfg, log=vlog)
    vis = VisionEngine(cfg, hw, 0, log=vlog, resolver=resolver)
    print("[视] 建视觉引擎…")
    if not vis.build():
        print("视觉引擎构建失败（抓屏不可用？）")
        return 2
    vis.start()
    if not vis.wait_ready(8.0):
        print("[视] 8 秒还没出第一帧，继续跑但可能全程没有视觉坐标")
    else:
        print("[视] 已出第一帧")

    print("")
    print("=" * 58)
    print(" 采样 %d 秒。请按这个顺序配合：" % a.sec)
    print("")
    print("   前 1/3：站着别动（测精度，动来动去会掩盖真实误差）")
    print("   后 2/3：左右来回走（测视觉滞后，别跳、别爬绳）")
    print("")
    print(" 全程别关游戏、别切图。按 Ctrl+C 可提前结束并出报告。")
    print("=" * 58)
    print("")

    rows = []
    hist = deque()
    t0 = time.perf_counter()
    t_end = t0 + a.sec
    next_report = t0 + 3.0
    last_map = None

    try:
        while time.perf_counter() < t_end:
            t = time.perf_counter() - t0

            mx = my = None
            try:
                r = M.rpc("pos", {}, timeout=2.0)
                if r.get("ok"):
                    mx, my = r.get("x"), r.get("y")
            except Exception:
                pass

            vp = vis.pos()
            vx, vy = (vp if vp else (None, None))

            still = False
            if mx is not None:
                hist.append((t, mx, my))
                while hist and t - hist[0][0] > STILL_WIN:
                    hist.popleft()
                still = (len(hist) >= 4
                         and all(h[1] == mx and h[2] == my for h in hist))

            row = {"t": round(t, 3), "vx": vx, "vy": vy, "mx": mx, "my": my,
                   "still": bool(still), "vmap": vis.mapid}
            # raw_* / snap / snap_dy 都在 WorldPos 里现成躺着，白拿：
            #   raw_x  = 未过运动模型的原始观测（小地图台阶保持后的值）
            #   vx     = 过完 HorizontalMotionModel.correct() 的输出
            # 两者并排才能把「抓屏+台阶保持」和「quantum 重置/软拉齐」两层滞后剥开。
            wp = vis.wpos()
            if wp is not None:
                row["raw_x"] = round(float(wp.raw_x), 3)
                row["raw_y"] = round(float(wp.raw_y), 3)
                row["snap"] = wp.snap
                row["snap_dy"] = round(float(wp.snap_dy), 3)
            if vx is not None and mx is not None:
                ddx, ddy = vx - mx, vy - my
                row["dx"] = round(ddx, 2)
                row["dy"] = round(ddy, 2)
                row["d"] = round((ddx * ddx + ddy * ddy) ** 0.5, 2)
            else:
                row["dx"] = row["dy"] = row["d"] = None
            rows.append(row)

            if vis.mapid != last_map:
                last_map = vis.mapid
                if last_map:
                    print("[图] 认出 %s @ %.1fs" % (last_map, t))

            now = time.perf_counter()
            if now >= next_report:
                n_still = sum(1 for x in rows if x.get("still"))
                n_ok = sum(1 for x in rows if x.get("dx") is not None)
                print("[%5.1f/%ds] 帧 %4d  有坐标 %4d  静止 %4d   真值(%s,%s)  视觉(%s,%s)"
                      % (t, a.sec, len(rows), n_ok, n_still, mx, my, vx, vy))
                next_report = now + 3.0

            time.sleep(0.02)
    except KeyboardInterrupt:
        print("\n[停] 手动中断，按已采数据出报告")

    secs = time.perf_counter() - t0
    try:
        vis.stop()
    except Exception:
        pass

    # ---- 落盘
    os.makedirs(LOGS, exist_ok=True)
    out = a.out or os.path.join(LOGS, time.strftime("truth_%m%d_%H%M%S.jsonl"))
    if not os.path.isabs(out):
        out = os.path.join(ROOT, out)
    try:
        with open(out, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("[存] 明细 %s（%d 行）" % (out, len(rows)))
    except Exception as e:
        print("[存] 写盘失败：%s" % e)

    st = summarize(rows)
    print(fmt_report(st, secs))
    return 0 if st["frames"] else 1


def main():
    p = argparse.ArgumentParser(description="内存真值 vs 视觉坐标 对账")
    p.add_argument("--sec", type=int, default=45, help="采样秒数（默认 45）")
    p.add_argument("--out", default="", help="明细输出路径，默认 logs/truth_<时间>.jsonl")
    p.add_argument("--selftest", action="store_true", help="只跑统计逻辑自测")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
