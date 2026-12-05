"""方盘（折纸纹理）实机录像的 [02b]/[01] 兼容性探针 —— 纯只读。

三个问题，一次答完：
  1. locate：ArenaLocator 认不认这个盘（原始分数 + 命中区间 + arena 矩形是否贴合）；
  2. period：这套折纸纹理的背景有没有整周期运动，周期 P 是不是还等于 6.267s；
     做法是扫 P，算 `mean|gray[t] - gray[t-P]|`（先 phaseCorrelate 对齐），取最小；
  3. det：[01] DiscMatchDetector 在这个盘上出峰干不干净（峰数 / 峰值 / 累加计数）。

坐标：`--crop` 默认按 locate 结果换算（chrome + ARENA_CUT），也可手动指定。

用法
----
  python -u tools/probe_square_arena.py --mode locate
  python -u tools/probe_square_arena.py --mode period --range 480,1800
  python -u tools/probe_square_arena.py --mode det --range 480,1800 --period 376
"""

import argparse
import math
import os
import sys
from collections import deque

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

AVI = "logs/_gemini_live/real1/frames.avi"
CROP = (309, 116, 750, 500)


def read_range(avi, a, b, stride=1):
    """读 [a,b) 帧，返回 [(帧号, frame_bgr)]"""
    cap = cv2.VideoCapture(avi)
    out = []
    i = 0
    while i < b:
        ok, f = cap.read()
        if not ok:
            break
        if i >= a and (i - a) % stride == 0:
            out.append((i, f))
        i += 1
    cap.release()
    return out


def crop_of(f, r):
    x, y, w, h = r
    return f[y:y + h, x:x + w]


# ---------------------------------------------------------------- locate
def mode_locate(a):
    from core.lie_legacy import ArenaLocator, ARENA_CUT, CHROME_MISS

    loc = ArenaLocator(downscale=0.25)
    if not loc.usable:
        print("模板缺失，ArenaLocator 不可用")
        return
    frames = read_range(a.avi, a.start, a.end, a.locate_stride)
    print("chrome_dialog 模板 %dx%d，CHROME_MISS=%.2f，ARENA_CUT=%s"
          % (loc._g.shape[1], loc._g.shape[0], CHROME_MISS, (ARENA_CUT,)))

    rows = []
    for fi, f in frames:
        h = loc.locate(f)                      # 走迟滞逻辑（真实路径）
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        sc, cx, cy = loc._match(g, (0, 0))     # 无迟滞的原始分数
        rows.append((fi, sc, cx, cy, h is not None,
                     h.arena() if h else None))

    scores = np.array([r[1] for r in rows])
    hit = [r for r in rows if r[4]]
    print("locate() 命中 %d/%d 帧" % (len(hit), len(rows)))
    print("原始分数 min/median/max = %.3f / %.3f / %.3f"
          % (scores.min(), np.median(scores), scores.max()))
    if hit:
        rects = {}
        for r in hit:
            rects[r[5]] = rects.get(r[5], 0) + 1
        print("命中帧的 arena 矩形（出现次数）：")
        for k, v in sorted(rects.items(), key=lambda x: -x[1]):
            print("   %s  x%d" % (k, v))
        print("命中帧号区间：连续段如下")
        segs = []
        cur = [hit[0][0], hit[0][0]]
        for r in hit[1:]:
            if r[0] - cur[1] <= 3 * a.locate_stride:
                cur[1] = r[0]
            else:
                segs.append(tuple(cur))
                cur = [r[0], r[0]]
        segs.append(tuple(cur))
        print("   " + "  ".join("%d~%d" % s for s in segs))
    print("\n逐帧（stride=%d）：" % a.locate_stride)
    print("  f     score  chrome左上    arena")
    for fi, sc, cx, cy, ok, rect in rows:
        print("  %4d  %.3f  (%4d,%4d)  %s"
              % (fi, sc, cx, cy, str(rect) if rect else "-"))


# ---------------------------------------------------------------- period
def mode_period(a):
    r = a.crop if a.crop else CROP
    frames = read_range(a.avi, a.start, a.end, 1)
    grays = [cv2.cvtColor(crop_of(f, r), cv2.COLOR_BGR2GRAY) for _, f in frames]
    n = len(grays)
    print("crop=%s 帧 %d（%d..%d）" % (r, n, frames[0][0], frames[-1][0]))

    # --- 1) 相邻帧背景位移（phaseCorrelate）
    win = cv2.createHanningWindow((r[2], r[3]), cv2.CV_32F)
    dxs, dys, resps = [], [], []
    for i in range(1, n):
        (dx, dy), resp = cv2.phaseCorrelate(grays[i - 1].astype(np.float32),
                                           grays[i].astype(np.float32), win)
        dxs.append(dx)
        dys.append(dy)
        resps.append(resp)
    dxs, dys, resps = np.array(dxs), np.array(dys), np.array(resps)
    mag = np.hypot(dxs, dys)
    print("\n[02b] 相邻帧位移：median %.2fpx  p90 %.2fpx  max %.2fpx  | phaseCorr resp median %.3f"
          % (np.median(mag), np.percentile(mag, 90), mag.max(), np.median(resps)))
    ang = np.degrees(np.arctan2(dys, dxs))
    print("      方向：dx median %.2f  dy median %.2f  | 主体方向 %.1f°"
          % (np.median(dxs), np.median(dys),
             np.degrees(np.arctan2(np.median(dys), np.median(dxs)))))
    print("      累计位移 |sum| = (%.1f, %.1f)" % (dxs.sum(), dys.sum()))

    # --- 2) 扫周期：gray[t] vs gray[t-P] 对齐后的平均绝对残差
    print("\n周期扫描（gray[t] 对齐 gray[t-P] 后的 mean|Δ|，越小越说明背景回到原位）")
    print("   P      mean|Δ|   aligned_mean|Δ|   phaseCorr resp")
    base = None
    best = None
    for P in range(a.pmin, a.pmax + 1, a.pstep):
        if P >= n:
            break
        raw, ali, rp = [], [], []
        for i in range(P, n, max(1, P // 12)):
            cur = grays[i].astype(np.float32)
            prev = grays[i - P].astype(np.float32)
            (dx, dy), resp = cv2.phaseCorrelate(prev, cur, win)
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            pa = cv2.warpAffine(prev, M, (r[2], r[3]), flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_REPLICATE)
            raw.append(np.abs(cur - prev).mean())
            ali.append(np.abs(cur - pa).mean())
            rp.append(resp)
        m_raw, m_ali, m_rp = np.mean(raw), np.mean(ali), np.mean(rp)
        if base is None:
            base = m_raw
        star = ""
        if best is None or m_raw < best[1]:
            best = (P, m_raw, m_ali)
            star = " *"
        print("  %3d   %7.2f   %10.2f   %.3f%s"
              % (P, m_raw, m_ali, m_rp, star))
    if best:
        print("\n最优周期 P = %d 帧，mean|Δ| = %.2f（相邻帧基线 %.2f）"
              % (best[0], best[1], np.abs(np.diff(grays[0].astype(np.float32))).mean()))
        print("  → 折纸纹理%s整周期回归" % ("有" if best[1] < 0.85 * base else "无显著"))


# ---------------------------------------------------------------- det
def load_cursor(path):
    """代理真值：盘内绿色光标精灵（96.8% 帧可提取，跨帧 p50 1.8px）。
    玩家这局服务端判定 hitRatio 99.6%，光标基本压在目标上。"""
    import pickle
    D = pickle.load(open(path, "rb"))
    return {f: (x, y) for f, x, y, _ in D if x >= 0}


def blank_cursor(img, cx, cy, r=19):
    """把光标精灵（34x34）用周围环形中值色盖掉，模拟「画面上没有光标」。
    cur / prev 各自按自己那一帧的光标位置抹 —— 两帧都抹才等于真的没有光标。"""
    h, w = img.shape[:2]
    x0, y0 = int(cx) - r, int(cy) - r
    x1, y1 = int(cx) + r + 1, int(cy) + r + 1
    if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
        return img
    ring = np.concatenate([
        img[max(0, y0 - 12):y0, max(0, x0 - 12):x1 + 12].reshape(-1, 3),
        img[y1:y1 + 12, max(0, x0 - 12):x1 + 12].reshape(-1, 3),
        img[y0:y1, max(0, x0 - 12):x0].reshape(-1, 3),
        img[y0:y1, x1:x1 + 12].reshape(-1, 3),
    ]).astype(np.float32)
    if len(ring) == 0:
        return img
    out = img.copy()
    out[y0:y1, x0:x1] = np.median(ring, axis=0).astype(np.uint8)
    return out


def mode_det(a):
    from core.lie.detector import DiscMatchDetector

    r = a.crop if a.crop else CROP
    frames = read_range(a.avi, a.start, a.end, 1)
    cur = load_cursor(a.cursor) if a.cursor else {}
    print("crop=%s 帧 %d（%d..%d） period=%d blank_r=%d ksize=%d hist=%s blank_cursor=%s"
          % (r, len(frames), frames[0][0], frames[-1][0],
             a.period, a.blank_r, a.ksize, a.hist, a.blank_cursor))
    if cur:
        print("代理真值（绿光标）：%d 帧" % len(cur))
    det = DiscMatchDetector(period=a.period, blank_r=a.blank_r, ksize=a.ksize,
                            top_exclude=a.top_exclude, store_bgr=bool(a.blank_cursor))
    n_peak0 = 0
    peak_counts = []
    peak_scores = []
    dump_f, dump_xy, dump_sc = [], [], []
    # 代理真值评分
    n_eval = n_pool = n_t1 = n_t3 = 0
    err_t1, dist_ghost = [], []
    trk = None          # self-track 臂的当前位置
    seed = None
    vel = (0.0, 0.0)
    in_count = False
    n_out = n_out_hit = 0
    e_out = []
    for k, (fi, f) in enumerate(frames):
        arena = crop_of(f, r)
        if a.blank_cursor and fi in cur:
            arena = blank_cursor(arena, cur[fi][0], cur[fi][1])
        cands = det.detect(arena, t=float(fi) / 59.9)
        dump_f.append(fi)
        dump_xy.append([(c.cx, c.cy) for c in cands])
        dump_sc.append([c.conf for c in cands])
        if not cands:
            n_peak0 += 1
        else:
            peak_counts.append(len(cands))
            peak_scores.extend([c.conf for c in cands])

        # 鬼影位置回填（下一周期抹这里）
        if a.hist == "oracle" and fi in cur and det._n > 0:
            det.feed_lock(cur[fi])
        elif a.hist == "self" and cands and det._n > 0:
            det.feed_lock((cands[0].cx, cands[0].cy))
        elif a.hist in ("track", "deploy") and det._n > 0:
            # deploy：按 [02a]→[04] 的真实顺序
            #   1) 白光段（>240 面积大）= COUNT，seed 取白光质心，hist 直接写 seed；
            #   2) 白光淡出后 = TRACK，从 seed 起步做「预测位置最近」的续跟。
            if a.hist == "deploy":
                gray = cv2.cvtColor(arena, cv2.COLOR_BGR2GRAY)
                wm = (gray > 240)
                nw, _, stw, cew = cv2.connectedComponentsWithStats(wm.astype(np.uint8))
                big = 0
                cen = None
                for kk in range(1, nw):
                    if stw[kk, cv2.CC_STAT_AREA] > big:
                        big = stw[kk, cv2.CC_STAT_AREA]
                        cen = (float(cew[kk][0]), float(cew[kk][1]))
                if big >= 2000 and cen is not None:
                    seed = cen if seed is None else (seed[0] + 0.35 * (cen[0] - seed[0]),
                                                     seed[1] + 0.35 * (cen[1] - seed[1]))
                    trk = seed
                    vel = (0.0, 0.0)
                    det.feed_lock(seed)
                    in_count = True
                else:
                    in_count = False
            else:
                in_count = False
            if not in_count:
                if cands:
                    if trk is None:
                        trk = (cands[0].cx, cands[0].cy)
                    else:
                        px_, py_ = trk[0] + vel[0], trk[1] + vel[1]
                        d = [math.hypot(c.cx - px_, c.cy - py_) for c in cands]
                        j = int(np.argmin(d))
                        if d[j] <= a.gate:
                            vel = (cands[j].cx - trk[0], cands[j].cy - trk[1])
                            trk = (cands[j].cx, cands[j].cy)
                if trk is not None:
                    det.feed_lock(trk)
            # 跟踪输出本身的命中率（这才是 [05] 真正交出去的东西）
            if trk is not None and fi in cur:
                gx, gy = cur[fi]
                n_out += 1
                e_out.append(math.hypot(trk[0] - gx, trk[1] - gy))
                if e_out[-1] <= a.tol:
                    n_out_hit += 1

        if cands and fi in cur:
            gx, gy = cur[fi]
            d = np.hypot(np.array([c.cx for c in cands]) - gx,
                         np.array([c.cy for c in cands]) - gy)
            n_eval += 1
            if d.min() <= a.tol:
                n_pool += 1
            if d[0] <= a.tol:
                n_t1 += 1
            if d[:3].min() <= a.tol:
                n_t3 += 1
            err_t1.append(float(d[0]))
            gp = cur.get(fi - a.period)
            if gp:
                dist_ghost.append(float(np.hypot(cands[0].cx - gp[0],
                                                 cands[0].cy - gp[1])))

        if (k + 1) % 200 == 0:
            print("  ... %d/%d 帧 | 无峰 %d | last_pc=%.2f"
                  % (k + 1, len(frames), n_peak0, det.last_pc))
    print("\n结果：")
    print("  无峰帧 %d/%d = %.1f%%" % (n_peak0, len(frames), 100.0 * n_peak0 / max(1, len(frames))))
    if peak_counts:
        print("  每帧候选数 median %.1f  max %d" % (np.median(peak_counts), max(peak_counts)))
        print("  峰值 median %.2f  p90 %.2f  max %.2f"
              % (np.median(peak_scores), np.percentile(peak_scores, 90), max(peak_scores)))
    print("  抹鬼影帧数 %d / 无 hist %d" % (det.n_hist_use, det.n_hist_none))
    if n_eval:
        print("\n对照代理真值（%d 帧，tol=%dpx）：" % (n_eval, a.tol))
        print("  池内命中 %.1f%% | top1 %.1f%% | top3 %.1f%%"
              % (100.0 * n_pool / n_eval, 100.0 * n_t1 / n_eval, 100.0 * n_t3 / n_eval))
        e = np.array(err_t1)
        print("  top1 误差 median %.1f  p90 %.1f px" % (np.median(e), np.percentile(e, 90)))
        if dist_ghost:
            dg = np.array(dist_ghost)
            print("  top1 距 t-P 光标 median %.1f px | <=%dpx %.1f%%（越高越像在跟鬼影）"
                  % (np.median(dg), a.tol, 100.0 * (dg <= a.tol).mean()))
    if n_out:
        eo = np.array(e_out)
        print("  跟踪输出（模拟 [04]/[05]）：%d 帧命中 %.1f%% | 误差 median %.1f  p90 %.1f px"
              % (n_out, 100.0 * n_out_hit / n_out, np.median(eo), np.percentile(eo, 90)))

    if a.dump_peaks:
        np.savez(a.dump_peaks,
                 frame=np.array(dump_f),
                 xy=np.array([np.array(p, np.float32).reshape(-1, 2) for p in dump_xy], dtype=object),
                 score=np.array([np.array(s, np.float32) for s in dump_sc], dtype=object),
                 allow_pickle=True)
        print("  峰值已落盘 -> %s" % a.dump_peaks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--avi", default=AVI)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=3000)
    ap.add_argument("--mode", default="locate", choices=["locate", "period", "det"])
    ap.add_argument("--locate-stride", type=int, default=40)
    ap.add_argument("--crop", default="", help="x,y,w,h；留空用 ARENA_CUT 换算值")
    ap.add_argument("--pmin", type=int, default=300)
    ap.add_argument("--pmax", type=int, default=430)
    ap.add_argument("--pstep", type=int, default=5)
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--blank-r", type=int, default=110)
    ap.add_argument("--ksize", type=int, default=111)
    ap.add_argument("--top-exclude", type=int, default=156)
    ap.add_argument("--dump-peaks", default="", help="把每帧峰值坐标/分值存 npz")
    ap.add_argument("--cursor", default="logs/_sq/_cursor.pkl",
                    help="代理真值（绿光标精灵轨迹 pkl），留空则不评")
    ap.add_argument("--tol", type=int, default=50)
    ap.add_argument("--hist", default="none", choices=["none", "oracle", "self", "track", "deploy"],
                    help="none=不抹 / oracle=按真值回填（天花板）/ self=闭环回填自己 top1")
    ap.add_argument("--blank-cursor", action="store_true",
                    help="消融：把绿光标从每一帧抹掉，验证命中不是光标贡献的")
    ap.add_argument("--gate", type=float, default=45.0,
                    help="track 臂的跟踪门限（px/帧）")
    a = ap.parse_args()
    if a.crop:
        a.crop = tuple(int(v) for v in a.crop.split(","))
    else:
        a.crop = None
    if a.mode == "locate":
        mode_locate(a)
    elif a.mode == "period":
        mode_period(a)
    else:
        mode_det(a)


if __name__ == "__main__":
    main()
