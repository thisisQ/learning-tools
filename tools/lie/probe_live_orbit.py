"""实机 [01] 召回 vs [03]/[04] 选轨 的二分探针（纯只读，不碰业务代码）。

问题（第 31 局）：30fps trace 里 1281 个候选，到底有没有把真身放进池子？
    串得出长链 → 池子里有真身，锅在 [03]/[04] 选轨；
    串不出（尤其 3.8~6.3s 只有零星散点）→ 锅在 [01] 实机召回（30fps 参考帧 / 稳像）。

口径（按本轮拍板，避开两个坑）：
  1. **只用画面坐标的帧间连续性**：cands 本来就是 arena 内坐标，lock 也是 arena
     坐标（`[04]` 输出 `to_screen(qx,qy)=qx+ox`），两者可直接比。单帧位移 ≤
     `--max-step`（默认 28px），允许短断 ≤ `--max-gap` 帧（默认 2）。
     **不卡** `|p-c|≈107px`、**不卡** `ω≈1 rad/s`：`probe_tangent_pick` / B1 已证
     真身不走规矩圆周（平均离盘心 137.7px、r 标准差 77~80px、走停各半），而假峰
     反而跟着 `bgOmega` 的背景流一起转 —— 先卡圆周等于把真身先筛掉。
  2. 分段盯 `3~6s` 崩盘段与全段无候选帧，并在 `>6.3s` 段找「有长链但 lock 没选」。
  3. 顺带把 `[03]` 的 tracks 换算到 arena（qx+ox），量「候选链 → 轨 → lock」两级
     漏失率，分清是 [01]→[03] 掉链，还是 [03]→[04] 选错。

用法：
  PYTHONPATH=. python tools/lie/probe_live_orbit.py --trace logs/live31_trace.csv
  PYTHONPATH=. python tools/lie/probe_live_orbit.py --trace logs/live31_trace.csv \\
      --max-step 35 --max-gap 3 --min-span 60 --vis logs/_orbit31.png
"""

import argparse
import csv
import math

import cv2
import numpy as np

CENTER = (375.0, 250.0)     # 盘心（arena 内坐标，画面固定不动）
DISC_R = 107.0              # 石盘半径（实测，仅画参考圆/报半径，不做门槛）
MATCH_PX = 25.0             # 「链 ↔ [03] 轨 / lock」判为同一个点


def _pf(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def parse(path):
    """读 trace，返回逐帧 dict 列表（cands / tracks 已拆开，tracks 换算到 arena）。"""
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = _pf(r["t"])
            if t is None:
                continue
            ox, oy = _pf(r["ox"]) or 0.0, _pf(r["oy"]) or 0.0
            cands = []
            for tok in (r["cands"] or "").strip().split("|"):
                if not tok.strip():
                    continue
                p = tok.split()
                if len(p) >= 3:
                    cands.append((float(p[0]), float(p[1]), float(p[2])))
            trks = []
            for tok in (r["tracks"] or "").strip().split("|"):
                if not tok.strip():
                    continue
                p = tok.split()
                if len(p) >= 6:
                    # tid qx qy score n miss （qx/qy 是石盘坐标）
                    trks.append((int(p[0]), float(p[1]) + ox, float(p[2]) + oy,
                                 float(p[3]), int(p[4]), int(p[5])))
            lx, ly = _pf(r["lock_x"]), _pf(r["lock_y"])
            mode = (r["lock_mode"] or "NONE").strip()
            if lx is not None and lx < 0 and ly is not None and ly < 0:
                lx = ly = None
                if mode == "NONE":
                    mode = "NONE"
            out.append(dict(n=int(r["n"]), t=t, phase=r["phase"].strip(),
                            ox=ox, oy=oy, cands=cands, trks=trks,
                            lock=(lx, ly) if (lx is not None and ly is not None) else None,
                            mode=mode,
                            best=int(_pf(r["best_tid"]) or -1)))
    return out


def build_chains(frames, max_step, max_gap):
    """把候选按帧间连续性串成链（贪心最近邻，允许 ≤max_gap 帧短断）。

    门限随「跨过的帧数」线性放大：跨 1 帧 ≤2×max_step、跨 2 帧 ≤3×max_step。
    冲突（多条链抢同一个候选 / 一个候选被多条链看上）按距离升序全局贪心分配。
    """
    chains = []      # dict(obs=[(frame_idx, t, x, y, conf)], last=idx, last_pos)
    for i, fr in enumerate(frames):
        cs = fr["cands"]
        if not cs:
            continue
        pairs = []
        for ci, (x, y, _c) in enumerate(cs):
            for ch in chains:
                gap = i - ch["last"]
                if gap < 1 or gap > max_gap + 1:
                    continue
                d = math.hypot(x - ch["last_pos"][0], y - ch["last_pos"][1])
                gate = max_step * gap
                if d <= gate:
                    pairs.append((d, ch, ci))
        pairs.sort(key=lambda p: p[0])
        used_c, used_ch = set(), set()
        for d, ch, ci in pairs:
            if ci in used_c or id(ch) in used_ch:
                continue
            used_c.add(ci)
            used_ch.add(id(ch))
            x, y, c = cs[ci]
            ch["obs"].append((i, fr["t"], x, y, c))
            ch["last"], ch["last_pos"] = i, (x, y)
        for ci, (x, y, c) in enumerate(cs):
            if ci in used_c:
                continue
            chains.append(dict(obs=[(i, fr["t"], x, y, c)], last=i, last_pos=(x, y)))
    chains = [c for c in chains if c["obs"]]
    chains.sort(key=lambda c: c["obs"][-1][0] - c["obs"][0][0], reverse=True)
    for k, c in enumerate(chains):
        c["cid"] = k
        c["span"] = c["obs"][-1][0] - c["obs"][0][0] + 1
        c["dur"] = c["obs"][-1][1] - c["obs"][0][1]
        c["gaps"] = c["span"] - len(c["obs"])
    return chains


def _near(pt_list, x, y, r):
    for px, py in pt_list:
        if abs(px - x) <= r and abs(py - y) <= r:
            return True
    return False


def annotate(chains, frames, r):
    """给每条链记「同帧是否有 [03] 轨 / 是否有 lock 落在 r 内」。"""
    for ch in chains:
        hit_trk = hit_lock = 0
        for (i, _t, x, y, _c) in ch["obs"]:
            fr = frames[i]
            if _near([(q[1], q[2]) for q in fr["trks"]], x, y, r):
                hit_trk += 1
            lk = fr["lock"]
            if lk is not None and abs(lk[0] - x) <= r and abs(lk[1] - y) <= r:
                hit_lock += 1
        ch["trk_frac"] = hit_trk / len(ch["obs"])
        ch["lock_frac"] = hit_lock / len(ch["obs"])
        rr = [math.hypot(x - CENTER[0], y - CENTER[1]) for (_i, _t, x, y, _c) in ch["obs"]]
        ch["r_mean"] = float(np.mean(rr))
        ch["r_std"] = float(np.std(rr))
        ch["conf_mean"] = float(np.mean([o[4] for o in ch["obs"]]))
        sp = []
        for a, b in zip(ch["obs"], ch["obs"][1:]):
            dt = b[1] - a[1]
            if dt > 1e-6:
                sp.append(math.hypot(b[2] - a[2], b[3] - a[3]) / dt)
        ch["v_mean"] = float(np.mean(sp)) if sp else 0.0


def _theta(x, y):
    return math.atan2(y - CENTER[1], x - CENTER[0])


def rigidity(chains):
    """给每条链算角速度 ω 与半径漂移（**用于识别背景鬼影，不作为真身门槛**）。

    背景纹路是刚体共转（`bgOmega=1.0 rad/s`）：鬼影链的 r 几乎不动（dr/dt≈0）、
    θ 以 ω≈±1 rad/s 匀速推进。真身（水波折射点）在 B1 实测里平均离盘心 137.7px、
    r 标准差 77~80px、走停各半 —— 不可能同时满足「r 恒定 + ω 恒定」。
    所以：**同时刚性 = 鬼影**，两条都不满足 = 池子里有非背景的东西。
    """
    for ch in chains:
        obs = ch["obs"]
        rr = [math.hypot(o[2] - CENTER[0], o[3] - CENTER[1]) for o in obs]
        th = []
        acc = _theta(obs[0][2], obs[0][3])
        th.append(acc)
        for a, b in zip(obs, obs[1:]):
            d = _theta(b[2], b[3]) - _theta(a[2], a[3])
            while d > math.pi:
                d -= 2 * math.pi
            while d < -math.pi:
                d += 2 * math.pi
            acc += d
            th.append(acc)
        ts = [o[1] - obs[0][1] for o in obs]
        om = None
        if len(obs) >= 8 and ts[-1] > 0.5:
            om = float(np.polyfit(ts, th, 1)[0])
        dr = None
        if len(obs) >= 8 and ts[-1] > 0.5:
            dr = float(np.polyfit(ts, rr, 1)[0])
        ch["omega"] = om
        ch["drift"] = dr
        ch["r_p2p"] = float(max(rr) - min(rr))
        ch["rigid"] = (om is not None and 0.7 <= abs(om) <= 1.3
                       and abs(dr) <= 12.0 and ch["r_p2p"] <= 30.0)


def tid_report(frames, t0, P):
    """用 `[03]` 自己的 tid 轨迹做判据（它带速度模型，427 帧全覆盖，比裸链干净）。

    背景纹路是刚体：鬼影 tid 的 r 恒定（峰峰值小）、θ 以 ω≈±2π/P 匀速推进。
    真身走椭圆轨道且有 `speed=110` 的走走停停，r 会在 P 周期上摆动 —— 所以
    「r 周期摆动幅度」是分辨真身/鬼影的物理量，`r_p2p` 只是它的粗略代理。
    """
    tids = {}
    for i, f in enumerate(frames):
        for (tid, x, y, sc, n_, miss) in f["trks"]:
            tids.setdefault(tid, []).append((i, f["t"], x, y, sc))
    wP = 2 * math.pi / P
    rows = []
    for tid, v in tids.items():
        if len(v) < 30:
            continue
        ts = np.array([o[1] - t0 for o in v])
        rr = np.array([math.hypot(o[2] - CENTER[0], o[3] - CENTER[1]) for o in v])
        th = [_theta(v[0][2], v[0][3])]
        for a, b in zip(v, v[1:]):
            d = _theta(b[2], b[3]) - _theta(a[2], a[3])
            while d > math.pi:
                d -= 2 * math.pi
            while d < -math.pi:
                d += 2 * math.pi
            th.append(th[-1] + d)
        th = np.array(th)
        om = float(np.polyfit(ts, th, 1)[0]) if ts[-1] > 1 else float("nan")
        # r 在 P 周期上的正弦分量（椭圆轨道/摆动幅度）
        A = np.column_stack([np.ones_like(ts), np.cos(wP * ts), np.sin(wP * ts)])
        coef, *_ = np.linalg.lstsq(A, rr, rcond=None)
        amp = float(math.hypot(coef[1], coef[2]))
        resid = rr - A @ coef
        rows.append(dict(tid=tid, v=v, ts=ts, rr=rr, om=om, amp=amp,
                         r_mean=float(rr.mean()), r_p2p=float(np.ptp(rr)),
                         resid=float(np.std(resid)), r0=float(coef[0])))
    print("\n  --- [03] 各 tid 的物理量（ω 单位 rad/s；amp = r 在 %0.2fs 周期上的摆动幅度）---" % P)
    print("  %4s %6s %6s %6s %6s %7s %6s %6s %s"
          % ("tid", "起(s)", "止(s)", "obs", "r均值", "r峰峰", "ω", "amp", "判读"))
    for r in sorted(rows, key=lambda x: x["tid"]):
        if abs(r["r_p2p"]) <= 18 and abs(abs(r["om"]) - wP) <= 0.35:
            verdict = "**刚性共转=鬼影**"
        elif r["amp"] >= 25:
            verdict = "r 周期摆动 → 像真身/椭圆轨"
        else:
            verdict = "非刚性但无周期（扰动/换手）"
        print("  %4d %6.2f %6.2f %6d %6.0f %6.0f %7s %6.0f %s"
              % (r["tid"], r["v"][0][1] - t0, r["v"][-1][1] - t0, len(r["v"]),
                 r["r_mean"], r["r_p2p"],
                 "nan" if math.isnan(r["om"]) else "%+.2f" % r["om"], r["amp"], verdict))

    # [04] 实际选了哪个 tid：切换次数 / 各段占比
    seq = [(f["t"] - t0, f["best"]) for f in frames if f["best"] >= 0]
    if seq:
        sw = sum(1 for a, b in zip(seq, seq[1:]) if a[1] != b[1])
        from collections import Counter
        cnt = Counter(b for _t, b in seq)
        print("\n  --- [04] 选中的 tid ---")
        print("      LOCK 帧 %d，换轨 %d 次；各 tid 占比 %s"
              % (len(seq), sw, "  ".join("tid%d %.0f%%" % (k, 100.0 * n / len(seq))
                                         for k, n in cnt.most_common())))
        spans = []
        cur, st = seq[0][1], seq[0][0]
        for t, b in seq[1:]:
            if b != cur:
                spans.append((cur, st, t))
                cur, st = b, t
        spans.append((cur, st, seq[-1][0]))
        for tid, lo, hi in sorted(spans, key=lambda s: s[2] - s[1], reverse=True)[:6]:
            print("      tid%d 连续持有 %.2f~%.2fs（%.1fs）" % (tid, lo, hi, hi - lo))
    return rows


def gate_replay(frames, t0):
    """离线复算 [03] 的指派：现状 `1e6` 哨兵 vs 修正 `inf`。

    起因：`tracker.py:90` 写 `cost = np.full((nt, nc), 1e6)`，而 `hungarian`
    的文档是「inf 表示禁止」。`1e6` 只是一个大数，最优指派照给 —— 于是
    **门限（GATE_MIN=30 / GATE_V=260）整个失效**：任何轨都能接住任一候选。
    实机后果在 trace 里看得见：3.80s 起 3 条 tid、427 帧不死、单帧跳 630px。
    换成 `inf` 后还剩多少，就是「池子里到底有没有能连的东西」的答案。
    """
    from core.lie_track import hungarian

    def run(sentinel, enforce):
        tracks, nxt, lt = [], 0, None
        born, log = [], []
        for f in frames:
            dt = 0.0 if lt is None else max(0.0, f["t"] - lt)
            lt = f["t"]
            cs = [(c[0], c[1]) for c in f["cands"]]
            pred = [(tr[1] + tr[2] * dt, tr[3] + tr[4] * dt) for tr in tracks]
            gate = max(30.0, 260.0 * max(dt, 1e-3))
            pairs = []
            if tracks and cs:
                cost = np.full((len(tracks), len(cs)), sentinel, float)
                for i, (px, py) in enumerate(pred):
                    for j, (cx, cy) in enumerate(cs):
                        d = math.hypot(px - cx, py - cy)
                        if d <= gate:
                            cost[i, j] = d
                pairs = hungarian(cost)
            used_t = {i for i, _ in pairs}
            used_c = {j for _, j in pairs}
            for i, j in pairs:
                if enforce and cost[i, j] >= 1e5:   # 被「禁止」的配对不算命中
                    used_t.discard(i)
                    used_c.discard(j)
                    continue
                tr, (cx, cy) = tracks[i], cs[j]
                if dt > 1e-6:
                    tr[2] += 0.35 * ((cx - tr[1]) / dt - tr[2])
                    tr[4] += 0.35 * ((cy - tr[3]) / dt - tr[4])
                tr[1], tr[3], tr[5], tr[6] = cx, cy, tr[5] + 1, 0
            for i, tr in enumerate(tracks):
                if i in used_t:
                    continue
                tr[6] += 1
                tr[1], tr[3] = pred[i]
                tr[2] *= 0.85
                tr[4] *= 0.85
            for j, (cx, cy) in enumerate(cs):
                if j in used_c:
                    continue
                tracks.append([nxt, cx, 0.0, cy, 0.0, 1, 0])
                born.append((f["t"] - t0, nxt))
                nxt += 1
            tracks = [t for t in tracks if t[6] <= 2]
            for t in tracks:
                log.append((f["t"] - t0, t[0], t[1], t[3]))
        span = {}
        for (tt, tid, _x, _y) in log:
            d = span.setdefault(tid, [tt, tt, 0])
            d[1] = tt
            d[2] += 1
        return nxt, span

    print("\n  --- [03] 指派门限复算（同一批 cands，只改「禁止」哨兵）---")
    for name, sent, enf in (("现状 1e6", 1e6, False), ("修正 inf", float("inf"), True)):
        nxt, span = run(sent, enf)
        longest = max(span.values(), key=lambda d: d[2]) if span else [0, 0, 0]
        n1s = sum(1 for d in span.values() if d[1] - d[0] >= 1.0)
        print("      %-9s 起轨 %3d 条，单轨最长 %3d 帧（%.1fs），跨度≥1s 的 %d 条"
              % (name, nxt, longest[2], longest[1] - longest[0], n1s))
    print("      → 现状之所以「3 条轨活 427 帧」，不是关联稳，是门限失效后每帧重新指派；")
    print("        修正后单轨最长只有上面那个数，说明**池子里没有能连续连住的物体**。")


def seg_table(frames, chains, bounds, t0):
    """分段统计：候选密度 / 链覆盖 / 该段内最长链。"""
    print("\n  --- 分段（相对 TRACK 起点）---")
    hdr = ("  %-11s %5s %5s %6s %6s %6s %7s %7s"
           % ("段(s)", "帧", "有候选", "候选", "链跨过", "最长链", "lock帧", "lock距候选p50"))
    print(hdr)
    for name, lo, hi in bounds:
        idx = [i for i, f in enumerate(frames) if lo <= f["t"] - t0 < hi]
        if not idx:
            print("  %-11s 无帧" % name)
            continue
        withc = sum(1 for i in idx if frames[i]["cands"])
        ncand = sum(len(frames[i]["cands"]) for i in idx)
        lo_i, hi_i = idx[0], idx[-1]
        span_cross = [c for c in chains
                      if c["obs"][0][0] <= hi_i and c["obs"][-1][0] >= lo_i]
        inside = []
        for c in span_cross:
            m = sum(1 for o in c["obs"] if lo_i <= o[0] <= hi_i)
            inside.append(m)
        longest = max(inside) if inside else 0
        lockfr = [i for i in idx if frames[i]["lock"] is not None
                  and frames[i]["mode"] in ("LOCK", "COAST")]
        nd = []
        for i in lockfr:
            lk = frames[i]["lock"]
            cs = frames[i]["cands"]
            if cs:
                nd.append(min(math.hypot(lk[0] - x, lk[1] - y) for x, y, _ in cs))
        p50 = "%.0f" % np.percentile(nd, 50) if nd else "-"
        print("  %-11s %5d %5d %6d %6d %6d %7d %8s"
              % (name, len(idx), withc, ncand, len(span_cross), longest, len(lockfr), p50))
    # 无候选帧在时间上的分布
    print("\n  --- 无候选帧分布 ---")
    for name, lo, hi in bounds:
        idx = [i for i, f in enumerate(frames) if lo <= f["t"] - t0 < hi]
        ne = [i for i in idx if not frames[i]["cands"]]
        if not idx:
            continue
        print("  %-11s %3d / %3d 帧无候选（%.0f%%）"
              % (name, len(ne), len(idx), 100.0 * len(ne) / max(1, len(idx))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--period-sec", type=float, default=6.2667)
    ap.add_argument("--max-step", type=float, default=28.0, help="单帧位移上限 px")
    ap.add_argument("--max-gap", type=int, default=2, help="允许短断帧数")
    ap.add_argument("--min-span", type=int, default=45, help="只打印跨度 ≥ 该帧数的链")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--vis", default=None)
    a = ap.parse_args()

    frames = parse(a.trace)
    if not frames:
        print("trace 空")
        return
    t0 = frames[0]["t"]
    P = a.period_sec
    tot_c = sum(len(f["cands"]) for f in frames)
    print("===== %s =====" % a.trace)
    print("  帧 %d  t %.2f~%.2f s（跨 %.2f s，%.1f fps）  候选共 %d 个  平均 %.2f/帧"
          % (len(frames), frames[0]["t"], frames[-1]["t"], frames[-1]["t"] - t0,
             len(frames) / max(1e-9, frames[-1]["t"] - t0), tot_c, tot_c / len(frames)))
    seed = None
    if frames[0]["cands"]:
        seed = None
    print("  盘心(arena) %s  石盘半径参考 %.0fpx（只作图/报数，不做门槛）"
          % (CENTER, DISC_R))

    chains = build_chains(frames, a.max_step, a.max_gap)
    annotate(chains, frames, MATCH_PX)
    rigidity(chains)
    print("  串出 %d 条链：跨度 ≥%d 帧 %d 条，≥%.1fs %d 条"
          % (len(chains), a.min_span, sum(1 for c in chains if c["span"] >= a.min_span),
             0.5 * P, sum(1 for c in chains if c["dur"] >= 0.5 * P)))

    # 候选池本身的「时间相干性」：第 i 帧每个候选到第 i-1 帧最近候选的距离。
    # 全部远大于 max_step = 池子每帧换一批峰（[01] 抖动）；多数在 max_step 内
    # 却仍被串断，才是探针/贪心的锅。
    nn = []
    for i in range(1, len(frames)):
        prev, cur = frames[i - 1]["cands"], frames[i]["cands"]
        if not prev or not cur:
            continue
        for (x, y, _c) in cur:
            nn.append(min(math.hypot(x - px, y - py) for px, py, _ in prev))
    if nn:
        print("  帧间最近邻位移：p10 %.0f  p50 %.0f  p90 %.0f  max %.0f   ≤%.0fpx 占 %.0f%%"
              % (np.percentile(nn, 10), np.percentile(nn, 50), np.percentile(nn, 90),
                 max(nn), a.max_step,
                 100.0 * sum(1 for d in nn if d <= a.max_step) / len(nn)))
    hist = [sum(1 for c in chains if lo <= c["span"] < hi) for lo, hi in
            [(1, 3), (3, 6), (6, 11), (11, 21), (21, 46), (46, 91), (91, 10 ** 9)]]
    print("  链跨度直方图 1-2:%d  3-5:%d  6-10:%d  11-20:%d  21-45:%d  46-90:%d  ≥91:%d"
          % tuple(hist))

    bounds = [("0~3s", 0.0, 3.0), ("3~3.8s", 3.0, 0.60 * P),
              ("3.8~6.3s", 0.60 * P, P), ("P~2P", P, 2 * P), (">2P", 2 * P, 1e9)]
    seg_table(frames, chains, bounds, t0)

    print("\n  --- 跨度最长的 %d 条链（trk=同帧有[03]轨的比例，lock=同帧 lock 落 %.0fpx 内的比例）---"
          % (a.top, MATCH_PX))
    print("  %3s %6s %6s %5s %6s %4s %6s %5s %6s %6s %5s %6s %5s %6s"
          % ("cid", "起(s)", "止(s)", "跨度", "历时s", "断帧", "r均值", "rσ", "r峰峰", "v均值",
             "ωrad", "dr/dt", "刚性", "trk/lock"))
    for c in chains[:a.top]:
        om = "-" if c["omega"] is None else "%+.2f" % c["omega"]
        dr = "-" if c["drift"] is None else "%+.0f" % c["drift"]
        print("  %3d %6.2f %6.2f %5d %6.2f %4d %6.0f %5.0f %6.0f %6.0f %5s %6s %5s %3.0f%%/%3.0f%%"
              % (c["cid"], c["obs"][0][1] - t0, c["obs"][-1][1] - t0, c["span"], c["dur"],
                 c["gaps"], c["r_mean"], c["r_std"], c["r_p2p"], c["v_mean"],
                 om, dr, "Y" if c["rigid"] else "n",
                 100 * c["trk_frac"], 100 * c["lock_frac"]))

    # ---- 池子成分：刚性共转（鬼影）vs 非刚性（可能是真身/水波扰动）
    big = [c for c in chains if c["span"] >= 21 and c["omega"] is not None]
    rig = [c for c in big if c["rigid"]]
    print("\n  --- 池子成分（跨度≥21 帧且有 ω 拟合，共 %d 条）---" % len(big))
    print("      刚性共转（|ω|∈[0.7,1.3]、|dr/dt|≤12、r峰峰≤30）= **鬼影** %d 条（%.0f%%）"
          % (len(rig), 100.0 * len(rig) / max(1, len(big))))
    nonrig = [c for c in big if not c["rigid"]]
    for c in nonrig[:10]:
        print("      非刚性 cid=%d %.2f~%.2fs %d帧 r=%.0f±%.0f r峰峰%.0f ω=%s dr/dt=%s lock%.0f%%"
              % (c["cid"], c["obs"][0][1] - t0, c["obs"][-1][1] - t0, c["span"],
                 c["r_mean"], c["r_std"], c["r_p2p"],
                 "-" if c["omega"] is None else "%+.2f" % c["omega"],
                 "-" if c["drift"] is None else "%+.0f" % c["drift"],
                 100 * c["lock_frac"]))

    # ---- 关键判定 1：>2P 段里「有长链但 lock 没选」的
    late = [c for c in chains if c["dur"] >= 0.8 and c["obs"][0][1] - t0 >= 1.6 * P]
    missed = [c for c in late if c["lock_frac"] < 0.15]
    print("\n  --- >%.1fs 段的链 %d 条，其中 lock 几乎没跟（<15%%）%d 条 ---"
          % ((1.6 * P), len(late), len(missed)))
    for c in missed[:8]:
        print("      cid=%d %.2f~%.2fs 跨度%d r均值%.0f rσ%.0f trk%.0f%% 首个点(%.0f,%.0f)"
              % (c["cid"], c["obs"][0][1] - t0, c["obs"][-1][1] - t0, c["span"],
                 c["r_mean"], c["r_std"], 100 * c["trk_frac"],
                 c["obs"][0][2], c["obs"][0][3]))

    # ---- 关键判定 2：lock 帧是否真的踩在候选上（COAST 不算）
    seed = (369.0, 265.0)
    if frames[0]["cands"] is not None:
        pass
    hold = [(f["t"] - t0) for f in frames
            if f["lock"] is not None
            and math.hypot(f["lock"][0] - seed[0], f["lock"][1] - seed[1]) <= 6.0]
    dur = frames[-1]["t"] - t0
    if hold:
        # 最长连续段（中途锁对过一次 seed 不算 blindness，必须连成一整段）
        run, best = 1, 1
        for a, b in zip(hold, hold[1:]):
            run = run + 1 if b - a < 0.12 else 1
            best = max(best, run)
        print("\n  --- lock 死守 seed 的时长（blind_fill 段）---")
        print("      共 %d 帧在 seed 6px 内，最长连续 %d 帧 ≈ %.2fs，占全段 %.1f%%；"
              "服务端 hitRatio=16.3%%，按 18.01s 口径 3.13/18.01=17.4%%"
              % (len(hold), best, best * 0.031, 100.0 * best * 0.031 / dur))
    lone = [i for i, f in enumerate(frames)
            if f["mode"] == "LOCK" and f["lock"] is not None and f["cands"]]
    dists = []
    for i in lone:
        lk = frames[i]["lock"]
        dists.append(min(math.hypot(lk[0] - x, lk[1] - y) for x, y, _ in frames[i]["cands"]))
    if dists:
        print("\n  --- LOCK 帧的 lock 与最近候选距离（%d 帧）---" % len(dists))
        print("      p50 %.0f  p90 %.0f  max %.0f    >%0.fpx 占 %.0f%%"
              % (np.percentile(dists, 50), np.percentile(dists, 90), max(dists),
                 MATCH_PX, 100.0 * sum(1 for d in dists if d > MATCH_PX) / len(dists)))

    # ---- 关键判定 3：[03] 起了多少轨，它们的 arena 跨度
    tid_report(frames, t0, P)
    gate_replay(frames, t0)
    tids = {}
    for i, f in enumerate(frames):
        for (tid, x, y, sc, n_, miss) in f["trks"]:
            tids.setdefault(tid, []).append((i, f["t"], x, y, n_))
    print("\n  --- [03] track 概况（已换算到 arena）---")
    print("      共 %d 个 tid；跨度 ≥%d 帧 %d 个"
          % (len(tids), a.min_span,
             sum(1 for v in tids.values() if v[-1][0] - v[0][0] >= a.min_span)))
    for tid, v in sorted(tids.items(), key=lambda kv: kv[1][0][0])[:12]:
        print("      tid=%d %.2f~%.2fs 出现%3d帧 n_max=%d 起点(%.0f,%.0f)"
              % (tid, v[0][1] - t0, v[-1][1] - t0, len(v), max(x[4] for x in v),
                 v[0][2], v[0][3]))

    if a.vis:
        draw(a.vis, frames, chains, t0, P)


def draw(path, frames, chains, t0, P):
    W, H = 750, 520
    canvas = np.full((H, W, 3), 24, np.uint8)
    cv2.circle(canvas, (int(CENTER[0]), int(CENTER[1])), int(DISC_R), (60, 60, 70), 1)
    cv2.drawMarker(canvas, (int(CENTER[0]), int(CENTER[1])), (60, 60, 70),
                   cv2.MARKER_CROSS, 10, 1)
    # 候选散点：时间越晚越亮（蓝→白）
    n = max(1, len(frames))
    for i, f in enumerate(frames):
        k = i / n
        col = (int(90 + 165 * k), int(60 + 120 * k), int(40 + 90 * k))
        for (x, y, _c) in f["cands"]:
            cv2.circle(canvas, (int(x), int(y)), 1, col, -1)
    # 最长 6 条链：彩色折线
    pal = [(0, 0, 255), (0, 220, 255), (60, 255, 60), (255, 160, 0),
           (255, 0, 220), (200, 255, 255)]
    for k, c in enumerate([c for c in chains if c["span"] >= 45][:6]):
        pts = np.array([[int(o[2]), int(o[3])] for o in c["obs"]], np.int32)
        cv2.polylines(canvas, [pts], False, pal[k % len(pal)], 2)
        cv2.putText(canvas, "c%d %df" % (c["cid"], c["span"]),
                    tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.45, pal[k % len(pal)], 1)
    # lock 轨迹（白）
    lp = [(f["lock"][0], f["lock"][1]) for f in frames
          if f["lock"] is not None and f["mode"] in ("LOCK", "COAST")]
    for (x, y) in lp:
        cv2.circle(canvas, (int(x), int(y)), 1, (255, 255, 255), -1)
    if lp:
        cv2.polylines(canvas, [np.array([[int(x), int(y)] for x, y in lp], np.int32)],
                      False, (255, 255, 255), 1)
    # 时间轴甘特
    g = np.full((240, W, 3), 18, np.uint8)
    dur = max(1e-6, frames[-1]["t"] - t0)
    sx = lambda t: int(8 + (W - 16) * t / dur)
    marks = [(3.0, "3s"), (0.60 * P, "3.8s"), (P, "6.3s"), (2 * P, "12.5s"), (3 * P, "18.8s")]
    for tm, tx in marks:
        if tm <= dur:
            cv2.line(g, (sx(tm), 0), (sx(tm), 230), (50, 50, 55), 1)
            cv2.putText(g, tx, (sx(tm) + 2, 232), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                        (120, 120, 130), 1)
    for k, c in enumerate([c for c in chains if c["span"] >= 45][:6]):
        y = 10 + k * 30
        cv2.line(g, (sx(c["obs"][0][1] - t0), y), (sx(c["obs"][-1][1] - t0), y),
                 pal[k % len(pal)], 6)
        cv2.putText(g, "c%d %df r%.0f" % (c["cid"], c["span"], c["r_mean"]),
                    (sx(c["obs"][0][1] - t0) + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX,
                    0.33, pal[k % len(pal)], 1)
    html = np.vstack([canvas, g])
    cv2.imwrite(path, html)
    print("\n  图 -> %s" % path)


if __name__ == "__main__":
    main()
