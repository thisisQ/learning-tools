# -*- coding: utf-8 -*-
"""走动滞后分析：从 probe_truth 的 jsonl 里把视觉滞后拟合出来（离线、只读）。

为什么要单独一个工具
--------------------
probe_truth 只测精度、不测时延（它原来那个 lag_ms 已删：取「内存历史里最早匹配」，
来回走动时同一个 x 会经过多次，等于系统性高估，而且把量化残差算成了滞后）。
这里给三种互相独立的算法：

  A. 最小二乘：位移差 d = vx - mx；若视觉滞后 L 秒，则 d ≈ -L·v（v 是内存速度），
     所以 L = -Σ(d·v)/Σ(v²)。只看 d 与 v 的相关，不受来回走动影响。
     **但它同时把量化残差算进来**，所以下面两个才是主证据。
  B. 最近匹配：找内存历史里 |mx - vx| 最小的时刻（取最接近而非最早），取时间差。
  C. 去偏移 + 台阶时延：见下。

分方向是必须的，但**别把分方向的 L 当时延**：右走 166ms / 左走 29ms 那组数（曾以为是
「同速度下差 5.7 倍」）其实是量化残差被折算出来的。`d = 视觉 - 真值` 里含一个随位置
变化的量化残差（19 个静止点内部 sd=0.000，点间跨度一整格 15.8px），最小二乘会把它
整块算成时延。

真正能看的两块：

  [去偏移]   段内先减均值再拟合，量化常量不参与 → 管线自身残余滞后（实测 ≤3ms）
  [台阶时延] raw 跳一格的时刻 vs 真值首次越过该格的时刻 → 与量化无关的真时延
             （实测右 0ms / 左 32ms，即不到一帧）

另外量三件事：走动时 dx/dy 有没有漂移、视觉帧间隔、内存走速分布。

用法
----
    python tools/probe_lag.py data/fixtures/truth_104040000_ctrl.jsonl
    python tools/probe_lag.py <jsonl> --json out.json
    python tools/probe_lag.py <jsonl> --step 16.09     # 覆盖量化步长假设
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


# --------------------------------------------------------------- 去偏移与量化
def seg_index(rows, min_n=15):
    """连续同向段。返回 {+1: [帧序号], -1: [...]}。

    比「按帧过滤 |v|>=40」干净：换向瞬间、被撞瞬跳都不会混进来。
    """
    out = {1: [], -1: []}
    cur = None
    for i in range(1, len(rows)):
        dt = rows[i]["t"] - rows[i - 1]["t"]
        v = (rows[i]["mx"] - rows[i - 1]["mx"]) / dt if dt > 0.005 else 0.0
        sg = 1 if v >= 40 else (-1 if v <= -40 else 0)
        if sg == 0:
            if cur and cur["i1"] - cur["i0"] + 1 >= min_n:
                out[cur["sg"]].extend(range(cur["i0"], cur["i1"] + 1))
            cur = None
            continue
        if cur is None or cur["sg"] != sg:
            if cur and cur["i1"] - cur["i0"] + 1 >= min_n:
                out[cur["sg"]].extend(range(cur["i0"], cur["i1"] + 1))
            cur = {"sg": sg, "i0": i - 1, "i1": i}
        cur["i1"] = i
    if cur and cur["i1"] - cur["i0"] + 1 >= min_n:
        out[cur["sg"]].extend(range(cur["i0"], cur["i1"] + 1))
    return out


def fit_center(rows, idx, key):
    """段内**去偏移**拟合：先减掉该方向的 d 均值，只留时序相关。

    原始 L 会被「随位置变化的量化残差」整块折算成时延（实测虚高到 126ms）。
    去偏移后剩下的才是模型/管线自身的时间滞后。
    """
    pts = [i for i in idx if i > 0]
    ds = []
    for i in pts:
        dt = rows[i]["t"] - rows[i - 1]["t"]
        if dt <= 0.005:
            continue
        v = (rows[i]["mx"] - rows[i - 1]["mx"]) / dt
        if abs(v) < 40:
            continue
        val = rows[i].get(key)
        if val is None:
            continue
        ds.append((val - rows[i]["mx"], v))
    if len(ds) < 20:
        return None
    off = sum(d for d, _ in ds) / len(ds)
    num = sum((d - off) * v for d, v in ds)
    den = sum(v * v for _, v in ds)
    if den <= 1e-9:
        return None
    return {"n": len(ds), "lag_ms": -num / den * 1000.0, "offset": off}


def step_delay(rows):
    """台阶跳变时延：raw 跳一格的时刻 vs 真值首次越过该格的时刻（ms）。

    这才是**真时延**：与量化残差无关，因为量化只改变 raw 落在哪个格，
    不改变「何时跨过那一格」。正值 = 视觉晚于真值。
    """
    t = [r["t"] for r in rows]
    mx = [float(r["mx"]) for r in rows]
    raw = [r["raw_x"] for r in rows]
    out = {}
    for sg in (1, -1):
        ds = []
        for i in range(1, len(raw)):
            if abs(raw[i] - raw[i - 1]) < 4.0:
                continue
            a = max(0, i - 3)
            d = 1 if mx[i] - mx[a] >= 8 else (-1 if mx[i] - mx[a] <= -8 else 0)
            if d != sg:
                continue
            tgt = raw[i]
            for k in range(i, min(len(mx), i + 18)):
                if (d > 0 and mx[k] >= tgt) or (d < 0 and mx[k] <= tgt):
                    ds.append((t[k] - t[i]) * 1000.0)
                    break
        if len(ds) < 8:
            out[("right" if sg > 0 else "left")] = None
            continue
        ds.sort()
        q = lambda p: ds[min(len(ds) - 1, int(p * (len(ds) - 1)))]
        out[("right" if sg > 0 else "left")] = {
            "n": len(ds), "med": q(0.5), "p25": q(0.25), "p75": q(0.75)}
    return out


def quant_diag(rows, step):
    """量化诊断：跳变幅度、静止点 res、vx 是否等于 raw。"""
    out = {}
    raw = [r.get("raw_x") for r in rows]
    if any(x is None for x in raw):
        return out

    d = sorted(abs(raw[i] - raw[i - 1]) for i in range(1, len(rows))
               if abs(rows[i]["mx"] - rows[i - 1]["mx"]) > 2
               and abs(raw[i] - raw[i - 1]) > 0.05)
    if d:
        hist = {}
        for x in d:
            hist[round(x)] = hist.get(round(x), 0) + 1
        out["step_px"] = {"n": len(d), "med": round(d[len(d) // 2], 2),
                          "hist": dict(sorted(hist.items()))}

    buckets = {}
    for r in rows:
        if not r.get("still"):
            continue
        buckets.setdefault(int(r["mx"]), []).append(r["raw_x"] - r["mx"])
    pts = []
    for k in sorted(buckets):
        a = buckets[k]
        if len(a) < 10:
            continue
        mu = sum(a) / len(a)
        sd = (sum((x - mu) ** 2 for x in a) / len(a)) ** 0.5
        pts.append({"mx": k, "n": len(a), "res": round(mu, 2), "sd": round(sd, 3)})
    if pts:
        out["still_res"] = pts
        out["still_res_span"] = round(max(p["res"] for p in pts) -
                                      min(p["res"] for p in pts), 2)

    nz = sum(1 for r in rows if abs(r["vx"] - r["raw_x"]) > 0.01)
    out["vx_eq_raw_pct"] = round(100.0 * (len(rows) - nz) / len(rows), 1)
    out["step_assumed"] = step
    return out


def analyse(path, step=16.09):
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

    # ---- 去偏移滞后（分方向，段式选帧）
    segs = seg_index(rows)
    cen = {}
    for sg, tag in ((1, "right"), (-1, "left")):
        if not segs[sg]:
            continue
        slot = {}
        for key in ("raw_x", "vx"):
            f = fit_center(rows, segs[sg], key)
            if f:
                slot[key] = {"lag_ms": round(f["lag_ms"], 1), "n": f["n"],
                             "offset": round(f["offset"], 2)}
        if slot:
            cen[tag] = slot
    if cen:
        out["center"] = cen

    # ---- 真时延（台阶跳变）
    sd = step_delay(rows) if all("raw_x" in r for r in rows) else {}
    if sd:
        out["step_delay_ms"] = sd

    # ---- 量化诊断
    qd = quant_diag(rows, step)
    if qd:
        out["quant"] = qd
    return out


def summary(st):
    L = []
    L.append("样本 %d 帧 / %.1fs" % (st["frames"], st["span_sec"]))
    L.append("")
    L.append("[总体] 最小二乘 L=%s ms（n=%d）   最近匹配 中位 %s ms (P25 %s / P75 %s)"
             % (st.get("lag_ls_ms"), st.get("lag_ls_n"),
                st.get("lag_near_med_ms"), st.get("lag_near_p25_ms"),
                st.get("lag_near_p75_ms")))
    L.append("        !! 这两个数含「随位置变化的量化残差」，不是时延，别拿去做预算")
    for tag, key in (("右走", "right"), ("左走", "left")):
        d = st.get(key)
        if d:
            L.append("[%s] n=%d  平均速度 %.0fpx/s  L=%5.0f ms  dx 中位 %+6.2f (P25 %+6.2f / P75 %+6.2f)"
                     % (tag, d["n"], d["speed"], d["lag_ms"],
                        d["dx_med"], d["dx_p25"], d["dx_p75"]))
    r, l = st.get("right"), st.get("left")
    if r and l:
        mid = (r["dx_med"] + l["dx_med"]) / 2.0
        half = (r["dx_med"] - l["dx_med"]) / 2.0
        L.append("[分解] 中点 %+.2f 世界px（量化残差，左右同号）  半差 %+.2f（方向性空间偏置，左右异号）"
                 % (mid, half))
        L.append("       半差是空间偏置不是时延：它瞬时存在、随方向翻转，用「时间」解释会得到假滞后")

    cen = st.get("center")
    if cen:
        L.append("")
        L.append("[去偏移] 段内先减均值再拟合 —— 量化常量不参与，剩下的才是管线自身滞后")
        for tag, key in (("右走", "right"), ("左走", "left")):
            d = cen.get(key)
            if not d:
                continue
            parts = ["%s %s ms (n=%d, offset %+.2f)"
                     % (k, d[k]["lag_ms"], d[k]["n"], d[k]["offset"])
                     for k in ("raw_x", "vx") if k in d]
            L.append("   %s  %s" % (tag, "   ".join(parts)))

    sd = st.get("step_delay_ms")
    if sd:
        L.append("")
        L.append("[台阶时延] raw 跳一格 vs 真值首次越过该格 —— 与量化无关，这才是真时延")
        for tag, key in (("右走", "right"), ("左走", "left")):
            d = sd.get(key)
            if d:
                L.append("   %s  中位 %+.0fms (P25 %+.0f / P75 %+.0f, n=%d)"
                         % (tag, d["med"], d["p25"], d["p75"], d["n"]))
            else:
                L.append("   %s  样本不足" % tag)
        L.append("   正值 = 视觉晚于真值。若这里 <1 帧(32ms)，说明抓屏+检测几乎没有延迟。")

    qd = st.get("quant")
    if qd:
        L.append("")
        L.append("[量化]")
        sp = qd.get("step_px")
        if sp:
            L.append("   跳变幅度  中位 %.2fpx  n=%d  分布 %s"
                     % (sp["med"], sp["n"],
                        " ".join("%dpx×%d" % (k, v) for k, v in sp["hist"].items())))
        pts = qd.get("still_res")
        if pts:
            L.append("   静止点 res（raw−真值）：%d 个点，跨度 %.2fpx（= %.1f 格）"
                     % (len(pts), qd["still_res_span"],
                        qd["still_res_span"] / max(1e-9, qd["step_assumed"])))
            sd_all = [p["sd"] for p in pts]
            L.append("     点内 sd 最大 %.3f  —— 点内是定值、点间跳动 = 量化残差，不可补偿"
                     % max(sd_all))
            L.append("     %s" % "  ".join("%d:%+.1f" % (p["mx"], p["res"]) for p in pts[:8]))
        if "vx_eq_raw_pct" in qd:
            L.append("   vx == raw_x 的帧占 %.1f%%（余下是运动模型仍在平滑）"
                     % qd["vx_eq_raw_pct"])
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
    step = 16.09
    if "--json" in args:
        i = args.index("--json")
        out_json = args[i + 1]
        del args[i:i + 2]
    if "--step" in args:
        i = args.index("--step")
        step = float(args[i + 1])
        del args[i:i + 2]
    path = args[0] if args else "logs/truth_walk.jsonl"
    st = analyse(path, step)
    print(summary(st))
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        print("\n[存] %s" % out_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
