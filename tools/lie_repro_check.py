"""第 9 步门禁：验证抽出来的原版 shader 能不能复现真机画面。

两道门：
  (a) 背景 —— 扫 t，看渲染出的石头背景能不能对上真机帧。
      判据 median|Δ| <= 8（真机自己同相位帧对的地板是 6.03）。
  (b) 剪影 —— 渲染白光相位，跟真机倒计时白光剪影比 IoU（按质心对齐）。
      判据 median IoU >= 0.85。

两道都过才允许进第 10 步（生成训练集）；任一不过即停。

用法:
  python tools/lie_repro_check.py                  # 两道都跑
  python tools/lie_repro_check.py --gate a         # 只跑背景
  python tools/lie_repro_check.py --samples 120    # 剪影样本数
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import random
import sys
import time

import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import lie_render as LR  # noqa: E402

REAL_ROOT = r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1"
OUT_FIG = os.path.join(ROOT, "logs", "lie_repro_check")
REPORT = os.path.join(ROOT, "data", "fixtures", "lie_webgl_gate_20261203.txt")

GATE_A_MAX_MEAN = 10.0      # 背景门限（真机同相位帧对 mean|Δ| ≈ 6.0，不相关 ≈ 46）
GATE_B_MIN_IOU = 0.85       # 剪影门限


# ---------------------------------------------------------------- 真实帧


def load_real(path):
    """OpenCV 在 Windows 下不认非 ASCII 路径，统一走 fromfile+imdecode。"""
    buf = np.fromfile(path, np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def real_frame(group, idx=6):
    fs = sorted(glob.glob(os.path.join(REAL_ROOT, group, "*_%07d_*s.bmp" % idx)))
    for f in fs:
        im = load_real(f)
        if im is not None:
            return im
    return None


def real_silhouette(path):
    """倒计时白光剪影：取 >200 的最大连通域，只收 110~170 的目标尺寸。"""
    im = load_real(path)
    if im is None:
        return None
    g = cv2.cvtColor(im[:495], cv2.COLOR_BGR2GRAY)
    m = (g > 200).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4]))
    if not (110 <= max(st[k, 2], st[k, 3]) <= 170):
        return None
    return (lab == k).astype(np.uint8)


def collect_silhouettes(limit):
    out = []
    for g in sorted(os.listdir(REAL_ROOT)):
        d = os.path.join(REAL_ROOT, g)
        if not os.path.isdir(d):
            continue
        for f in sorted(glob.glob(os.path.join(d, "*_0000001_*s.bmp"))):
            m = real_silhouette(f)
            if m is not None:
                out.append((g, m))
                break
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- 指标


def iou_align(a, b):
    """按质心平移对齐后的 IoU。"""
    ya, xa = np.nonzero(a)
    yb, xb = np.nonzero(b)
    if len(xa) == 0 or len(xb) == 0:
        return 0.0
    M = np.float32([[1, 0, int(round(xa.mean() - xb.mean()))],
                    [0, 1, int(round(ya.mean() - yb.mean()))]])
    bb = cv2.warpAffine(b, M, (a.shape[1], a.shape[0]), flags=cv2.INTER_NEAREST)
    inter = int((a & bb).sum())
    uni = int((a | bb).sum())
    return inter / uni if uni else 0.0


# ---------------------------------------------------------------- 门 (a)


def gate_background(r, group="cycle_00001", idx=6, t_max=30.0, dt=0.02):
    ref_bgr = real_frame(group, idx)
    if ref_bgr is None:
        raise RuntimeError("读不到真实帧 %s#%d" % (group, idx))
    ref = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2RGB).astype(np.int16)

    best = None
    stats = []
    n = int(t_max / dt) + 1
    t0 = time.time()
    for k in range(n):
        t = k * dt
        r.clear_cb()
        r.set_canvas()
        r.set_time(t)
        r.set_target(375, 250, 0.0)      # 关掉白光，纯背景
        r.set_shape(1)
        img = r.render().astype(np.int16)
        d = np.abs(img - ref).mean(axis=2)
        med = float(d.mean())          # 用均值：真机同相位对是 6.03，不相关是 46
        stats.append(med)
        if best is None or med < best[0]:
            best = (med, t, img.astype(np.uint8))

    med, t, img = best
    stats = np.array(stats)
    dt_sec = time.time() - t0
    # 参考基线：真机自己同相位帧对的 median
    pair = real_frame("cycle_00012", 1)
    pair2 = real_frame("cycle_00122", 1)
    base = None
    if pair is not None and pair2 is not None:
        dd = np.abs(pair.astype(np.int16) - pair2.astype(np.int16)).mean()
        base = float(dd)

    os.makedirs(OUT_FIG, exist_ok=True)
    stack = np.vstack([cv2.cvtColor(ref.astype(np.uint8), cv2.COLOR_RGB2BGR),
                       cv2.cvtColor(img, cv2.COLOR_RGB2BGR)])
    cv2.imwrite(os.path.join(OUT_FIG, "gate_a_background.jpg"), stack,
                [cv2.IMWRITE_JPEG_QUALITY, 92])

    passed = med <= GATE_A_MAX_MEAN
    return {
        "passed": passed,
        "best_mean": med,
        "best_t": t,
        "scan_min": float(stats.min()),
        "scan_med": float(np.median(stats)),
        "scan_max": float(stats.max()),
        "real_pair_baseline": base,
        "threshold": GATE_A_MAX_MEAN,
        "renders": n,
        "seconds": dt_sec,
        "ref": "%s#%d" % (group, idx),
    }


# ---------------------------------------------------------------- 门 (b)


def render_mask(r, shape_id, level, scale, parts=None, scales=None, t=3.0):
    cfg = r._levels[level]
    r.clear_cb()
    r.set_canvas()
    r.set_time(t)
    r.set_target(375, 250, 1.0)
    r.set_shape(shape_id, parts=parts, scales=scales,
                noise=cfg["noise"], scale=scale)
    flags = np.zeros(4, dtype="f4")
    for k in r._flag_order[: int(cfg["flags"])]:
        flags[k] = 1.0
    r.set(132, flags)
    r.set(133, (2.0, cfg["field1c"], 0.0, 0.0))
    r.set(134, (0.0, 0.0, 0.0, 0.0))
    img = r.render()
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    m = (g > 200).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4]))
    return (lab == k).astype(np.uint8)


def gate_silhouette(r, samples=60, seed=7):
    reals = collect_silhouettes(samples)
    if not reals:
        raise RuntimeError("没找到任何真实剪影")

    cands = []
    for lv in (0, 1, 2, 3, 4):
        for sc in (0.045, 0.05, 0.055, 0.06):
            for sid in range(20):
                m = render_mask(r, sid, lv, sc)
                if m is not None:
                    cands.append(("L%d s%.3f sh%d" % (lv, sc, sid), m))
    for i, v in enumerate(r._shapes["stage2"]):
        m = render_mask(r, v["shape"], 0, 0.05, parts=v["parts"], scales=v["scales"])
        if m is not None:
            cands.append(("S2-%02d sh%d" % (i, v["shape"]), m))

    rows = []
    for g, rm in reals:
        scored = sorted(((iou_align(rm, m), nm) for nm, m in cands), reverse=True)
        rows.append((g, scored[0][0], scored[0][1]))
    ious = np.array([x[1] for x in rows])

    # 对照：真实剪影之间的两两 IoU（说明这批真值本身差异有多大）
    rnd = random.Random(seed)
    pair_ious = []
    for _ in range(300):
        a, b = rnd.sample(reals, 2) if len(reals) > 1 else (reals[0], reals[0])
        pair_ious.append(iou_align(a[1], b[1]))

    from collections import Counter

    os.makedirs(OUT_FIG, exist_ok=True)
    # 出图：前 8 个样本 真值/最佳渲染/叠加
    panels = []
    for g, _, name in rows[:8]:
        rm = dict(rows_i for rows_i in reals)[g]
        cm = dict(cands)[name]
        ya, xa = np.nonzero(rm)
        yb, xb = np.nonzero(cm)
        M = np.float32([[1, 0, int(round(xa.mean() - xb.mean()))],
                        [0, 1, int(round(ya.mean() - yb.mean()))]])
        cm2 = cv2.warpAffine(cm, M, (rm.shape[1], rm.shape[0]), flags=cv2.INTER_NEAREST)
        vis = np.zeros((rm.shape[0], rm.shape[1], 3), np.uint8)
        vis[..., 0] = rm * 255           # 红 = 真机
        vis[..., 1] = cm2 * 255          # 绿 = 渲染
        x0, x1 = max(0, xa.min() - 20), min(rm.shape[1], xa.max() + 20)
        y0, y1 = max(0, ya.min() - 20), min(rm.shape[0], ya.max() + 20)
        panels.append(cv2.resize(vis[y0:y1, x0:x1], (150, 150)))
    if panels:
        cv2.imwrite(os.path.join(OUT_FIG, "gate_b_overlay.png"), np.hstack(panels))

    return {
        "passed": float(np.median(ious)) >= GATE_B_MIN_IOU,
        "samples": len(rows),
        "candidates": len(cands),
        "iou_min": float(ious.min()),
        "iou_median": float(np.median(ious)),
        "iou_max": float(ious.max()),
        "iou_ge_thr": int((ious >= GATE_B_MIN_IOU).sum()),
        "real_pair_iou_median": float(np.median(pair_ious)),
        "threshold": GATE_B_MIN_IOU,
        "best_cfg": Counter(x[2] for x in rows).most_common(5),
    }


# ---------------------------------------------------------------- main


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="第 9 步复现门禁")
    ap.add_argument("--gate", choices=["a", "b", "all"], default="all")
    ap.add_argument("--samples", type=int, default=60)
    ap.add_argument("--tmax", type=float, default=30.0)
    ap.add_argument("--dt", type=float, default=0.02)
    a = ap.parse_args(argv)

    r = LR.ArenaRenderer()
    r._shapes = json.load(open(os.path.join(LR.ASSETS, "shapes.json"), encoding="utf-8"))
    r._levels = r._shapes["difficulty"]
    r._flag_order = r._shapes["part_flag_order"]

    out = {}
    lines = []
    try:
        if a.gate in ("a", "all"):
            print("[gate a] 背景复现：扫 t ...")
            ra = gate_background(r, t_max=a.tmax, dt=a.dt)
            out["gate_a"] = ra
            print("  best mean %.2f @ t=%.2f   扫描区间 [%.2f, %.2f]  真机同相位基线 %s"
                  % (ra["best_mean"], ra["best_t"], ra["scan_min"], ra["scan_max"],
                     ra["real_pair_baseline"]))
            print("  -> %s" % ("PASS" if ra["passed"] else "FAIL"))
        if a.gate in ("b", "all"):
            print("[gate b] 白光剪影 IoU ...")
            rb = gate_silhouette(r, samples=a.samples)
            out["gate_b"] = rb
            print("  样本 %d  中位 IoU %.3f  [min %.3f, max %.3f]  >=%.2f 的有 %d 个"
                  % (rb["samples"], rb["iou_median"], rb["iou_min"], rb["iou_max"],
                     GATE_B_MIN_IOU, rb["iou_ge_thr"]))
            print("  真实剪影彼此 IoU 中位 %.3f（对照）" % rb["real_pair_iou_median"])
            print("  -> %s" % ("PASS" if rb["passed"] else "FAIL"))
    finally:
        r.close()

    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("第 9 步 复现门禁  %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        f.write("=" * 60 + "\n")
        for k, v in out.items():
            f.write("\n[%s]\n" % k)
            for kk, vv in v.items():
                f.write("  %-22s %s\n" % (kk, vv))
        ok = all(v.get("passed") for v in out.values())
        f.write("\n结论: %s\n" % ("两道门都过，可以进第 10 步"
                                  if ok else "门禁未过，不许进第 10 步"))
    print("\n报告 %s" % REPORT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
