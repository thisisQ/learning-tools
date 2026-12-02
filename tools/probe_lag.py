# -*- coding: utf-8 -*-
"""走动滞后分析：从 probe_truth 的 jsonl 里把视觉滞后拟合出来（离线、只读）。

为什么要单独一个工具
--------------------
probe_truth 的 lag_ms 是「在内存历史里反向找最早匹配」：来回走动时同一个 x 会经过
多次，取最早那次等于系统性高估。这里用两种互相独立的方法，并且**分方向**统计。

  A. 最小二乘：位移差 d = vx - mx；若视觉滞后 L 秒，则 d ≈ -L·v（v 是内存速度），
     所以 L = -Σ(d·v)/Σ(v²)。只看 d 与 v 的相关，不受来回走动影响。
  B. 最近匹配：找内存历史里 |mx - vx| 最小的时刻（取最接近而非最早），取时间差。

分方向是必须的：2026-12-02 实测右走 166ms、左走 29ms，同一速度下差 5.7 倍。
混在一起算出来的 86ms 是个没有物理意义的平均值。

另外量三件事：走动时 dx/dy 有没有漂移、视觉帧间隔、内存走速分布。

用法
----
    python tools/probe_lag.py data/fixtures/truth_104040000_walk.jsonl
    python tools/probe_lag.py <jsonl> --json data/fixtures/truth_walk_stats.json
"""
import json
import sys


def load(path):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    return [r for r in rows if r.get("vx") is not None and r.get("mx") is not None]


def mem_velocity(t, mx, win=3):
    """内存速度：中心差分，窗口 ±win 帧。取中心而不是前向，换向处不会被切得太钝。"""
    v = []
    for i in range(len(t)):
        a, b = max(0, i - win), min(len(t) - 1, i + win)
        dt = t[b] - t[a]
        v.append((mx[b] - mx[a]) / dt if dt > 0.005 else 0.0)
    return v


def stat(sel, key):
    a = [r[key] for r in sel if r.get(key) is not None]
    if not a:
        return None
    mu = sum(a) / len(a)
    sd = (sum((x - mu) ** 2 for x in a) / len(a)) ** 0.5
    return mu, sd, len(a)


def fit_dir(t, vx, mx, still, v, sign):
    """单方向的滞后拟合。sign=+1 右走，-1 左走。"""
    num = den = 0.0
    n = 0
    ds = []
    sp = 0.0
    for i in range(len(t)):
        if still[i] or v[i] * sign < 40.0:
            continue
        d = vx[i] - mx[i]
        num += d * v[i]
        den += v[i] * v[i]
        n += 1
        ds.append(d)
        sp += abs(v[i])
    if not n or den <= 1e-9:
        return None
    ds.sort()
    q = lambda p: ds[min(len(ds) - 1, int(p * (len(ds) - 1)))]
    return {"n": n, "lag_ms": -num / den * 1000.0,
            "dx_med": q(0.5), "dx_p25": q(0.25), "dx_p75": q(0.75),
            "speed": sp / n}


def analyse(path):
    rows = load(path)
    t = [r["t"] for r in rows]
    vx = [r["vx"] for r in rows]
    mx = [float(r["mx"]) for r in rows]
    still = [bool(r.get("still")) for r in rows]
    v = mem_velocity(t, mx)

    out = {"file": path, "frames": len(rows),
           "span_sec": round(t[-1] - t[0], 2)}

    # ---- A / B：总体
    num = den = 0.0
    n = 0
    for i in range(len(t)):
        if abs(v[i]) < 40.0:
            continue
        num += (vx[i] - mx[i]) * v[i]
        den += v[i] * v[i]
        n += 1
    out["lag_ls_ms"] = round(-num / den * 1000.0, 1) if den > 1e-9 else None
    out["lag_ls_n"] = n

    lags = []
    for i in range(len(t)):
        if still[i] or abs(v[i]) < 40.0:
            continue
        best = None
        for j in range(len(t)):
            if abs(t[j] - t[i]) > 0.5:
                continue
            dd = abs(mx[j] - vx[i])
            if best is None or dd < best[0]:
                best = (dd, t[j])
        if best is not None and best[0] <= 3.0:
            lags.append((t[i] - best[1]) * 1000.0)
    lags.sort()
    if lags:
        q = lambda p: round(lags[min(len(lags) - 1, int(p * (len(lags) - 1)))], 1)
        out["lag_near_med_ms"] = q(0.5)
        out["lag_near_p25_ms"] = q(0.25)
        out["lag_near_p75_ms"] = q(0.75)
        out["lag_near_n"] = len(lags)

    # ---- 分方向（核心）
    out["right"] = fit_dir(t, vx, mx, still, v, +1)
    out["left"] = fit_dir(t, vx, mx, still, v, -1)

    # ---- dx/dy 分组
    for tag, sel in (("still", [r for i, r in enumerate(rows) if still[i]]),
                     ("move", [r for i, r in enumerate(rows) if not still[i]])):
        s, s2 = stat(sel, "dx"), stat(sel, "dy")
        if s and s2:
            out[tag] = {"n": s[2],
                        "dx": round(s[0], 2), "dx_sd": round(s[1], 2),
                        "dy": round(s2[0], 2), "dy_sd": round(s2[1], 2)}

    # ---- 视觉刷新间隔
    dts = sorted(t[i] - t[i - 1] for i in range(1, len(t)) if vx[i] != vx[i - 1])
    if dts:
        out["vis_interval_ms"] = {
            "med": round(dts[len(dts) // 2] * 1000, 0),
            "p95": round(dts[int(0.95 * (len(dts) - 1))] * 1000, 0),
            "max": round(dts[-1] * 1000, 0), "n": len(dts)}

    # ---- 内存走速
    vv = sorted(abs(v[i]) for i in range(len(t)) if not still[i])
    if vv:
        q = lambda p: vv[min(len(vv) - 1, int(p * (len(vv) - 1)))]
        out["mem_speed"] = {
            "p25": round(q(0.25)), "med": round(q(0.5)),
            "p75": round(q(0.75)), "p95": round(q(0.95)), "max": round(vv[-1]),
            "stall_pct": round(100.0 * sum(1 for x in vv if x < 20) / len(vv), 1)}
    return out


def summary(st):
    L = []
    L.append("样本 %d 帧 / %.1fs" % (st["frames"], st["span_sec"]))
    L.append("")
    L.append("[总体] 最小二乘 L=%s ms（n=%d）   最近匹配 中位 %s ms (P25 %s / P75 %s)"
             % (st.get("lag_ls_ms"), st.get("lag_ls_n"),
                st.get("lag_near_med_ms"), st.get("lag_near_p25_ms"),
                st.get("lag_near_p75_ms")))
    for tag, key in (("右走", "right"), ("左走", "left")):
        d = st.get(key)
        if d:
            L.append("[%s] n=%d  平均速度 %.0fpx/s  L=%5.0f ms  dx 中位 %+6.2f (P25 %+6.2f / P75 %+6.2f)"
                     % (tag, d["n"], d["speed"], d["lag_ms"],
                        d["dx_med"], d["dx_p25"], d["dx_p75"]))
    r, l = st.get("right"), st.get("left")
    if r and l and l["lag_ms"]:
        L.append("[对称性] 右/左 = %.1f 倍  %s"
                 % (r["lag_ms"] / l["lag_ms"],
                    "=> 不对称，不是单纯处理慢" if r["lag_ms"] > 2 * l["lag_ms"] else "=> 基本对称"))
    L.append("")
    for tag, name in (("still", "静止"), ("move", "走动")):
        d = st.get(tag)
        if d:
            L.append("[%s] n=%d  dx %+.2f (sd %.2f)  dy %+.2f (sd %.2f)"
                     % (name, d["n"], d["dx"], d["dx_sd"], d["dy"], d["dy_sd"]))
    vi = st.get("vis_interval_ms")
    if vi:
        L.append("")
        L.append("[视觉刷新] 中位 %.0fms  P95 %.0fms  最大 %.0fms  => 约 %.1f Hz"
                 % (vi["med"], vi["p95"], vi["max"], 1000.0 / max(1.0, vi["med"])))
    ms = st.get("mem_speed")
    if ms:
        L.append("[内存走速] P25 %d  中位 %d  P75 %d  P95 %d  最大 %d px/s（<20 占 %.1f%%）"
                 % (ms["p25"], ms["med"], ms["p75"], ms["p95"], ms["max"], ms["stall_pct"]))
    return "\n".join(L)


def main():
    args = [a for a in sys.argv[1:]]
    out_json = None
    if "--json" in args:
        i = args.index("--json")
        out_json = args[i + 1]
        del args[i:i + 2]
    path = args[0] if args else "logs/truth_walk.jsonl"
    st = analyse(path)
    print(summary(st))
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        print("\n[存] %s" % out_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
