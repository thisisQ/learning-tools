# -*- coding: utf-8 -*-
"""临时：把 probe_navstate 的输出切成「静止 / 走 / 跳 / 爬绳」几段看。

    python tools/_seg_navstate.py [logs/navstate_run.txt]
"""
import re
import sys

LINE = re.compile(
    r"^\s*\*?\s*(\d+)\s+([\d.]+)\s+\(\s*(-?\d+),\s*(-?\d+)\)\s+"
    r"v\(\s*(-?\d+),\s*(-?\d+)\)\s+(\w+)\s+(-|P\d+)\s+"
    r"dy=\s*([-+\d.]+)\s+dyR=\s*([-+\d.na]+)\s+lad=(-|L\d+)\s+"
    r"floor=(\d)\s+climb=(\d)\s+f3C=(\S+)")


def main(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        m = LINE.match(ln)
        if not m:
            continue
        g = m.groups()
        rows.append(dict(n=int(g[0]), t=float(g[1]), x=int(g[2]), y=int(g[3]),
                         vx=int(g[4]), vy=int(g[5]), mode=g[6], pid=g[7],
                         dy=float(g[8]), dyR=float(g[9]) if g[9] != "nan" else None,
                         lad=g[10], floor=int(g[11]), climb=int(g[12]),
                         f3c=g[13]))
    if not rows:
        print("没解析到行")
        return
    print("帧 %d  t=%.2f..%.2f" % (len(rows), rows[0]["t"], rows[-1]["t"]))

    # 1. 状态段
    print("\n== 状态段（mode + floor + climb 为一个键）==")
    cur = None
    seg = None
    segs = []
    for r in rows:
        k = (r["mode"], r["floor"], r["climb"], r["pid"], r["lad"])
        if k != cur:
            if seg:
                segs.append(seg)
            cur = k
            seg = dict(k=k, t0=r["t"], t1=r["t"], x0=r["x"], x1=r["x"],
                       y0=r["y"], y1=r["y"], n=0)
        seg["t1"] = r["t"]
        seg["x1"] = r["x"]
        seg["y1"] = r["y"]
        seg["n"] += 1
    segs.append(seg)
    for s in segs:
        k = s["k"]
        print("  %6.2f~%6.2f %4d帧  %-8s %-4s lad=%-3s floor=%d climb=%d  "
              "x %5d→%5d  y %5d→%5d"
              % (s["t0"], s["t1"], s["n"], k[0], k[3], k[4], k[1], k[2],
                 s["x0"], s["x1"], s["y0"], s["y1"]))

    # 2. 运动段（|vx| 明显）
    print("\n== 水平移动段（|vx|>30）==")
    runs = []
    cur = None
    for r in rows:
        if abs(r["vx"]) > 30:
            if cur is None:
                cur = dict(t0=r["t"], t1=r["t"], x0=r["x"], x1=r["x"], vs=[])
            cur["t1"] = r["t"]
            cur["x1"] = r["x"]
            cur["vs"].append(r["vx"])
        elif cur:
            runs.append(cur)
            cur = None
    if cur:
        runs.append(cur)
    for r in runs:
        span = r["t1"] - r["t0"]
        vmax = max(r["vs"], key=abs)
        print("  %6.2f~%6.2f  %.2fs  x %5d→%5d (%+5d)  vx峰 %+5d  实测 %.0f px/s"
              % (r["t0"], r["t1"], span, r["x0"], r["x1"], r["x1"] - r["x0"],
                 vmax, (r["x1"] - r["x0"]) / span if span > 0.05 else 0))

    # 3. 垂直速度（跳/爬）
    print("\n== 垂直速度极值 ==")
    jump = [r for r in rows if abs(r["vy"]) > 60]
    print("  |vy|>60 的帧 %d 个" % len(jump))
    if jump:
        print("  vy 最小 %+d  vy 最大 %+d" % (min(r["vy"] for r in jump),
                                              max(r["vy"] for r in jump)))
        for r in jump[:8]:
            print("    t=%6.2f y=%5d vy=%+5d mode=%-8s floor=%d"
                  % (r["t"], r["y"], r["vy"], r["mode"], r["floor"]))

    # 4. dyR 分布
    ds = [r["dyR"] for r in rows if r["dyR"] is not None and r["floor"]]
    if ds:
        ds.sort()
        print("\n== on_floor 帧的 dyR ==")
        print("  n=%d  min %+.1f  中位 %+.1f  max %+.1f  |dyR|<=2 占 %.0f%%"
              % (len(ds), ds[0], ds[len(ds) // 2], ds[-1],
                 100.0 * sum(1 for d in ds if abs(d) <= 2) / len(ds)))

    # 5. f3C
    vals = {}
    for r in rows:
        vals[r["f3c"]] = vals.get(r["f3c"], 0) + 1
    print("\n== f3C 取值 ==")
    print("  " + "  ".join("%s×%d" % (k, v) for k, v in sorted(vals.items())))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "logs/navstate_run.txt")
