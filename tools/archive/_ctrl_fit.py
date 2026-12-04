# -*- coding: utf-8 -*-
"""受控实验离线分析：mx(内存真值) / raw_x(台阶观测) / vx(过运动模型) 三层剥离。

用法: python tools/_ctrl_fit.py logs/truth_ctrl2.jsonl [--step 16.09]
"""
import json
import sys
import statistics as st


def load(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        r = json.loads(ln)
        if r.get("mx") is None or "raw_x" not in r or r.get("vx") is None:
            continue
        rows.append(r)
    return rows


def fit_lag(rows, key):
    """最小二乘拟合滞后: L = -sum(d*v)/sum(v*v), d = 观测-真值, v = 真值速度。"""
    num = den = 0.0
    n = 0
    ds = []
    for i in range(1, len(rows)):
        dt = rows[i]["t"] - rows[i - 1]["t"]
        if dt <= 0.005:
            continue
        v = (rows[i]["mx"] - rows[i - 1]["mx"]) / dt
        if abs(v) < 40:
            continue
        d = rows[i][key] - rows[i]["mx"]
        num += d * v
        den += v * v
        n += 1
        ds.append(d)
    if n < 20 or den < 1e-9:
        return None
    ds.sort()
    q = lambda p: ds[min(len(ds) - 1, int(p * (len(ds) - 1)))]
    return dict(n=n, lag=-num / den * 1000.0, med=q(0.5),
                p25=q(0.25), p75=q(0.75),
                speed=sum(abs((rows[i]["mx"] - rows[i - 1]["mx"]) /
                              (rows[i]["t"] - rows[i - 1]["t"]))
                          for i in range(1, len(rows))
                          if rows[i]["t"] - rows[i - 1]["t"] > 0.005 and
                          abs((rows[i]["mx"] - rows[i - 1]["mx"]) /
                              (rows[i]["t"] - rows[i - 1]["t"])) >= 40) /
                      max(1, n))


def segments(rows, min_n=15):
    """按真值速度切连续同向段。"""
    segs = []
    cur = None
    for i in range(len(rows)):
        v = None
        if i:
            dt = rows[i]["t"] - rows[i - 1]["t"]
            if dt > 0.005:
                v = (rows[i]["mx"] - rows[i - 1]["mx"]) / dt
        sg = 1 if (v or 0) >= 40 else (-1 if (v or 0) <= -40 else 0)
        if sg == 0:
            if cur:
                segs.append(cur)
                cur = None
            continue
        if cur is None or cur["sg"] != sg:
            if cur:
                segs.append(cur)
            cur = dict(sg=sg, i0=i, i1=i)
        cur["i1"] = i
    if cur:
        segs.append(cur)
    return [s for s in segs if s["i1"] - s["i0"] + 1 >= min_n]


def main():
    path = sys.argv[1]
    step = 16.09
    for i, a in enumerate(sys.argv):
        if a == "--step":
            step = float(sys.argv[i + 1])
    rows = load(path)
    print("帧 %d   t %.2f..%.2f" % (len(rows), rows[0]["t"], rows[-1]["t"]))

    # ---------- 1. raw 与 vx 的差 ----------
    dv = [rows[i]["vx"] - rows[i]["raw_x"] for i in range(len(rows))]
    nz = sum(1 for x in dv if abs(x) > 0.01)
    print("\n[1] vx - raw_x : 非零 %d/%d 帧 (%.1f%%)  |差| 中位 %.4f 最大 %.3f"
          % (nz, len(dv), 100.0 * nz / len(dv),
             st.median([abs(x) for x in dv]), max(abs(x) for x in dv)))

    # ---------- 2. 分方向滞后 ----------
    print("\n[2] 分方向滞后拟合（对照内存真值）")
    print("    方向   层      n   滞后ms   dx中位     P25      P75   均速")
    for sg, tag in ((1, "右走"), (-1, "左走")):
        # 只取同向连续段内的点
        idx = set()
        for s in segments(rows):
            if s["sg"] == sg:
                idx.update(range(s["i0"], s["i1"] + 1))
        sub = [rows[i] for i in sorted(idx)]
        if len(sub) < 40:
            print("  %-4s 样本不足 %d" % (tag, len(sub)))
            continue
        for key in ("raw_x", "vx"):
            r = fit_lag(sub, key)
            if r is None:
                continue
            print("  %-4s %-6s %5d %8.1f %+9.2f %+8.2f %+8.2f %6.0f"
                  % (tag, key, r["n"], r["lag"], r["med"], r["p25"], r["p75"],
                     r["speed"]))

    # ---------- 3. 量化模型判别 ----------
    print("\n[3] 量化模型判别（step=%.2f）" % step)
    res = []
    for r in rows:
        frac = r["mx"] % step
        d = r["raw_x"] - r["mx"]
        res.append((frac, d, d + frac, d - (step / 2.0 - frac)))
    sd = lambda a: st.pstdev(a) if len(a) > 1 else 0.0
    print("    模型 A  floor : (raw-mx) + frac 应为常数")
    print("           均值 %+.3f   标准差 %.3f" % (st.mean([x[2] for x in res]),
                                                sd([x[2] for x in res])))
    print("    模型 B  round : (raw-mx) - (step/2 - frac) 应为常数")
    print("           均值 %+.3f   标准差 %.3f" % (st.mean([x[3] for x in res]),
                                                sd([x[3] for x in res])))

    # 静止点离散度：不同静止点 res 是否不同
    print("\n[4] 静止点（still=True 且 raw==vx）分布")
    still = [r for r in rows if r.get("still")]
    buckets = {}
    for r in still:
        k = int(r["mx"])
        buckets.setdefault(k, []).append(r["raw_x"] - r["mx"])
    for k in sorted(buckets):
        a = buckets[k]
        if len(a) < 10:
            continue
        print("    mx=%-5d n=%-4d  res 均值 %+7.2f  sd %.3f  frac %.2f"
              % (k, len(a), st.mean(a), sd(a), k % step))


if __name__ == "__main__":
    main()
