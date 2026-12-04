"""测谎 S2 —— 整周期相减 + 两方参考交集 + 时序选链，自动给真机帧打框。

为什么不再人工标
----------------
追踪段的图形在像素上**完全不可见**（4 倍放大只有岩石；中心 200×200 与四角对照区的
梯度均值 75~84、99.9 分位 683~973 逐帧相同）。人工标 all-shapes 没有对象可标，
标出来只会是岩石疙瘩（`tools/lie_label.py` 已删）。唯一"看得见"目标的量是整周期相减：

    R = |F(t) − F(t ± P)|      P≈6.27s，resp≈0.88

残差里是 1~2 个边界清晰的环状斑块，单帧 5.1ms。但 F(t) 与 F(t−P) 相减会同时点亮
**「真身此刻」和「真身一个周期前」**，只靠最近邻挑会跳飞（实测 p90 898px/s）。

解法：四方参考取交集 + 时序选链
------------------------------
    ref t−P  → {A_t, A_{t−P}}
    ref t−2P → {A_t, A_{t−2P}}
    ref t+P  → {A_t, A_{t+P}}
    ref t+2P → {A_t, A_{t+2P}}

`A_t` 出现在**四张**残差里，鬼影各只出现一次 → 按 26px 聚类数「被几张残差支持」，
支持数 >=2 的才是真身。

（2026-12-04 试过删成只剩 ±P：有候选的帧 752→215，链直接建不起来，输出 0 帧。
±2P 负责的是头尾——追踪段前半的 t−P 落在石盘还没渲染的那 2.8s 里，只剩 t+P、t+2P
可用；而且「4 张里凑 2 张」比「2 张里必须 2 张」宽松得多。所以留着。）

副产品：假诱饵随背景刚体运动，隔整周期严丝合缝回到原位 → 相减后自己抵消，
自动框天然只含真身，不需要再挂 `hungarian()` 排诱饵。

判据口径（2026-12-04 按 server.log 修正）
----------------------------------------
* 追踪段 **18s**（不是 12s）：`[测谎] 已下发 ... duration=18.0s`，12 条记录一致。
* 过关线 passRatio **60%**（我们自定的 90% 不是游戏的要求）。
* 真身速度 **110px/s**（`!devtest speed=110`），所以链上净速度只留 110±35 px/s。

实测结论（2026-12-04，这条必须写在前面）
----------------------------------------
本工具**做不了连续轨迹**，只能做"偶发定位"。18s 追踪段实测：

    有候选的帧        752 / 1080（70%）
    最长连续段         52 帧（0.87s）  @v_step=6
                      57 帧           @v_step=12
                      62 帧           @v_step=24
    链上净速度中位     120~138 px/s

也就是说：支持数 >=2 的斑块在 70% 的帧里都能找到，但相邻帧之间**串不起来** ——
v_step 从 6 放到 24（40 倍余量）只多连出 10 帧，说明瓶颈不是位移上限，而是候选本身
不连续（真身的细骨架只在部分帧被 p99.5 阈值抓到，其余帧抓到的是岩石疙瘩）。

另外，之前那次「481 帧出框、速度中位 121」是**兜底逻辑的产物**：旧版 `chain()` 在整链
断掉时退化成"逐帧取支持数最高的"，等于零连续性约束。修掉兜底后立刻暴露真身只连得上
0.87s。别再把 481 当成绩。

用法
----
    python tools/lie_autobox.py --src "C:/.../Desktop 2026.12.03 - 09.58.32.01.mp4" \\
        --crop 558,180,748,500 --out logs/lie_autobox --video out.mp4
    python tools/lie_autobox.py --src logs/lie_grab_r3 --fps 31 --ext .bmp --period 194
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lie_period_probe import align_to, load_frames, parse_crop, scan_period

EDGE = 40             # 边框豁免区（warp 边界会造出假斑块）
DIFF_SIGMA = 9
MIN_AREA = 120
MAX_SIDE = 200
TOL = 26.0            # 跨参考聚类容差
PICK_PCT = 99.5
PICK_FLOOR = 12.0
V_STEP = 6.0          # DP 允许的最大帧间位移（px/帧）≈ 360px/s @60fps，只当安全阀
V_MIN, V_MAX = 75.0, 145.0   # 真身净速度 110±35 px/s（!devtest speed=110）
BOX_SIDE = 131.0      # 框边长固定 = 真身直径（真机白光剪影实测 131.1±11.3）
SPEED_WIN = 0.5       # 净速度判定的时间窗口（秒）


def blobs_of(diff, edge=EDGE):
    """从一张残差图里取斑块。返回 [(cx, cy, area, w, h, peak)]。"""
    d = diff.copy()
    d[:edge] = 0
    d[-edge:] = 0
    d[:, :edge] = 0
    d[:, -edge:] = 0
    thr = max(float(np.percentile(d[d > 0], PICK_PCT)) if (d > 0).any() else 0.0,
              PICK_FLOOR)
    m = (d > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, _, st, cent = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, bw, bh, ar = (int(v) for v in st[i])
        if ar < MIN_AREA or bw > MAX_SIDE or bh > MAX_SIDE:
            continue
        out.append((float(cent[i][0]), float(cent[i][1]), ar, bw, bh,
                    float(d[y:y + bh, x:x + bw].max())))
    out.sort(key=lambda b: -b[2])
    return out


def residuals(frames, t, P, cd):
    """t 帧对 ±P、±2P 的残差。返回 [(diff, resp, 参考帧号)]。

    ±2P **不能删**（2026-12-04 实测）：只留 ±P 时，`candidates()` 需要两张残差都
    支持同一位置才算候选，于是有候选的帧从 752 掉到 215，链直接建不起来，输出 0 帧。
    原因是 ±2P 负责头尾——追踪段前半段的 t−P 落在石盘还没渲染的那 2.8s，只有 t+P
    和 t+2P 可用；而且「4 张里凑 2 张」比「2 张里必须 2 张」宽松得多。
    """
    refs = []
    for k in (-1, -2, 1, 2):
        j = t + k * P
        if j < 0 or j >= len(frames) or cd[t] or cd[j]:
            continue
        w2, resp, _ = align_to(frames[t], frames[j])
        diff = cv2.GaussianBlur(
            np.abs(frames[t].astype(np.float32) - w2.astype(np.float32)),
            (DIFF_SIGMA, DIFF_SIGMA), 0)
        refs.append((diff, resp, j))
    return refs


def candidates(refs, tol=TOL, min_support=2):
    """四方参考聚类。返回 [(支持数, cx, cy, w, h, 峰值, 面积)]，按支持数降序。"""
    if len(refs) < 2:
        # 只有一张参考时没有任何"交集"可做：任意斑块都能通过，鬼影照样混进来。
        # 宁可这一帧不出框，也不要往训练集里灌假框。
        return []
    need = min(min_support, len(refs))
    pts = []
    for si, (diff, _, _) in enumerate(refs):
        for b in blobs_of(diff):
            pts.append(b + (si,))
    if not pts:
        return []
    used = [False] * len(pts)
    out = []
    for i, p in enumerate(pts):
        if used[i]:
            continue
        members = [i]
        used[i] = True
        for j in range(i + 1, len(pts)):
            if used[j]:
                continue
            if abs(pts[j][0] - p[0]) <= tol and abs(pts[j][1] - p[1]) <= tol:
                members.append(j)
                used[j] = True
        srcs = {pts[k][6] for k in members}
        if len(srcs) < need:
            continue
        out.append((len(srcs),
                    float(np.mean([pts[k][0] for k in members])),
                    float(np.mean([pts[k][1] for k in members])),
                    float(np.median([pts[k][3] for k in members])),
                    float(np.median([pts[k][4] for k in members])),
                    float(np.max([pts[k][5] for k in members])),
                    int(np.sum([pts[k][2] for k in members]))))
    out.sort(key=lambda c: (-c[0], -c[6]))
    return out


def chain(track_cands, v_step=V_STEP, support_w=1000.0, dist_w=0.6,
          restart_penalty=400.0):
    """动态规划选**一段**最可信的连续轨迹。

    track_cands: [(t, [候选...])]，t 递增。返回 {t: 候选}。
    转移约束 |Δp| <= v_step*Δt，代价 = 支持数*1000 − 0.6*位移。

    两个 2026-12-04 的修正：
    * **不再退化兜底**。旧版整链断掉时返回「逐帧取支持数最高的」，等于把连续性约束
      整个扔掉 —— 之前那 481 帧输出就是兜底产物，帧间 68 处跳变 >6px。
    * **允许分段重启**（`restart_penalty`）。旧版只要有一帧的候选全都够不着上一帧，
      该帧 dp 就变 −∞，之后逐帧级联全 −∞，最后直接判"整链断掉"（实测 752 个候选帧
      全灭）。现在够不着时可以开新段（代价 400，小于一帧的支持分 1000），回溯只取
      得分最高的**那一段**，所以输出仍然是一条连续链，只是可能更短。
    """
    if not track_cands:
        return {}
    dp = []
    prev = []
    for k, (t, cands) in enumerate(track_cands):
        scores = []
        backs = []
        for i, c in enumerate(cands):
            best, bi = -1e18, -1
            if k == 0:
                best = c[0] * support_w
            else:
                tp, cp = track_cands[k - 1]
                dt = max(t - tp, 1)
                lim = v_step * dt
                for j, cj in enumerate(cp):
                    if dp[k - 1][j] <= -1e17:
                        continue
                    d = float(np.hypot(c[1] - cj[1], c[2] - cj[2]))
                    if d > lim:
                        continue
                    sc = dp[k - 1][j] + c[0] * support_w - dist_w * d
                    if sc > best:
                        best, bi = sc, j
                if bi < 0:
                    best = c[0] * support_w - restart_penalty
            scores.append(best)
            backs.append(bi)
        dp.append(scores)
        prev.append(backs)
    # 全局取最高分那一点，回溯到段首
    flat = [(dp[k][i], k, i) for k in range(len(dp)) for i in range(len(dp[k]))]
    if not flat:
        return {}
    _, bk, bi = max(flat, key=lambda z: z[0])
    if dp[bk][bi] <= -1e17:
        print("  ! 一帧都串不起来，本段不出框")
        return {}
    out = {}
    while bk >= 0 and bi >= 0:
        t, cands = track_cands[bk]
        out[t] = cands[bi]
        bi = prev[bk][bi]
        bk -= 1
    return out


def speed_filter(items, fps, win=SPEED_WIN, v_min=V_MIN, v_max=V_MAX):
    """只留「净速度落在 110±35 px/s」的帧。

    逐帧位移太吵（斑块质心抖几 px 就等于几百 px/s），所以按 ±win 窗口取净值。
    窗口内没有后续帧（链尾）时直接保留，不误杀。
    """
    if len(items) < 3 or fps <= 0:
        return items
    ts = np.array([t for t, _ in items], float)
    cx = np.array([c[1] for _, c in items], float)
    cy = np.array([c[2] for _, c in items], float)
    span = win * fps
    keep = []
    for i, (t, c) in enumerate(items):
        j = int(np.searchsorted(ts, ts[i] + span))
        if j >= len(items):
            keep.append((t, c))
            continue
        dt = (ts[j] - ts[i]) / fps
        v = float(np.hypot(cx[j] - cx[i], cy[j] - cy[i])) / max(dt, 1e-6)
        if v_min <= v <= v_max:
            keep.append((t, c))
    return keep


def read_color(src, used_crop, idx, ext):
    """第二遍：按需读彩色原图（灰度只拿来算残差，训练集必须是彩色）。"""
    out = {}
    if os.path.isdir(src):
        files = sorted(p for p in glob.glob(os.path.join(src, "*"))
                       if p.lower().endswith(tuple(
                           e if e.startswith(".") else "." + e
                           for e in ext.replace(";", ",").split(","))))
        for t in idx:
            im = cv2.imdecode(np.fromfile(files[t], dtype=np.uint8),
                              cv2.IMREAD_COLOR)
            if used_crop:
                x, y, w, h = used_crop
                im = im[y:y + h, x:x + w]
            out[t] = im
        return out
    cap = cv2.VideoCapture(src)
    x, y, w, h = used_crop
    for t in idx:
        cap.set(cv2.CAP_PROP_POS_FRAMES, t)
        ok, f = cap.read()
        if ok:
            out[t] = f[y:y + h, x:x + w]
    cap.release()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="整周期相减自动出框")
    ap.add_argument("--src", required=True, help="视频文件或帧目录")
    ap.add_argument("--crop", default="auto")
    ap.add_argument("--ext", default=".bmp")
    ap.add_argument("--fps", type=float, default=0)
    ap.add_argument("--period", type=int, default=0, help="背景周期（帧）；0 = 自动扫")
    ap.add_argument("--out", default="logs/lie_autobox")
    ap.add_argument("--min-support", type=int, default=2)
    ap.add_argument("--img-ext", default=".jpg")
    ap.add_argument("--jpeg-q", type=int, default=95)
    ap.add_argument("--preview", type=int, default=12)
    ap.add_argument("--save-all", action="store_true")
    ap.add_argument("--video", default="", help="导出带框的连放视频（抽检用，运动中才看得见）")
    ap.add_argument("--video-fps", type=float, default=30.0)
    ap.add_argument("--track-sec", type=float, default=18.0,
                    help="追踪段时长（秒），从最长非白光段的起点起算；0 = 不限")
    ap.add_argument("--no-speed-filter", action="store_true",
                    help="关掉 110±35 px/s 净速度筛选（对照用）")
    ap.add_argument("--v-step", type=float, default=V_STEP,
                    help="DP 帧间位移上限（px/帧）；真身只有 110/60=1.8px/帧，"
                         "这里放大只是因为斑块质心会抖")
    a = ap.parse_args(argv)

    frames, fps, names, cd, used_crop = load_frames(
        a.src, parse_crop(a.crop), a.ext, a.fps or None)
    print("帧 %d  fps %.1f  可用（非白光）%d" % (len(frames), fps, int((~cd).sum())))
    P = a.period
    if P <= 0:
        P, r, _ = scan_period(frames, fps, exclude=cd, quiet=True)
        print("周期 P=%d（resp=%.3f，%.3f s）" % (P, r, P / fps))
    else:
        print("周期 P=%d（指定）" % P)

    # 0) 圈出追踪段：最长的一段连续「非白光」帧
    runs, i = [], 0
    while i < len(cd):
        if cd[i]:
            i += 1
            continue
        j = i
        while j < len(cd) and not cd[j]:
            j += 1
        runs.append((i, j))
        i = j
    if not runs:
        raise SystemExit("找不到非白光段：检查 --crop / 白光阈值")
    a0, a1 = max(runs, key=lambda r: r[1] - r[0])
    if a.track_sec > 0:
        a1 = min(a1, a0 + int(round(a.track_sec * fps)))
    print("追踪段 = 帧 %d..%d（%.1fs，共 %d 段非白光区）"
          % (a0, a1, (a1 - a0) / fps, len(runs)))

    # 1) 逐帧取候选
    per_frame = []
    for t in range(a0, a1):
        c = candidates(residuals(frames, t, P, cd), min_support=a.min_support)
        if c:
            per_frame.append((t, c))
    print("有候选的帧 %d" % len(per_frame))
    if not per_frame:
        raise SystemExit("一帧都没出候选：检查 --period / --crop")

    # 2) 时序选链 + 净速度筛选
    pick = chain(per_frame, v_step=a.v_step)
    if not pick:
        raise SystemExit("链断了，一帧都没出：检查 --period / --crop / --min-support")
    items = sorted(pick.items())
    if not a.no_speed_filter:
        n0 = len(items)
        items = speed_filter(items, fps)
        print("净速度筛选 %d -> %d 帧（110±35 px/s，窗口 %.1fs）"
              % (n0, len(items), SPEED_WIN))
    pick = dict(items)

    di = os.path.join(a.out, "images")
    dl = os.path.join(a.out, "labels")
    os.makedirs(di, exist_ok=True)
    os.makedirs(dl, exist_ok=True)
    H, W = frames.shape[1:3]

    rows = []
    order = sorted(pick.items())
    pv_idx = set()
    if a.preview > 0 and order:
        pv_idx = {int(v) for v in np.linspace(0, len(order) - 1,
                                              min(a.preview, len(order)))}
    plan = []                       # (rank, t, 候选, 框)
    for rank, (t, c) in enumerate(order):
        sup, cx, cy, bw, bh, peak, area = c
        side = min(BOX_SIDE, float(min(W, H)))
        x0, y0 = max(0.0, cx - side / 2), max(0.0, cy - side / 2)
        x1, y1 = min(float(W), cx + side / 2), min(float(H), cy + side / 2)
        nm = ("v%05d" % t) if names is None else \
            os.path.splitext(os.path.basename(names[t]))[0]
        with open(os.path.join(dl, nm + ".txt"), "w", encoding="utf-8") as f:
            f.write("0 %.6f %.6f %.6f %.6f\n"
                    % ((x0 + x1) / 2 / W, (y0 + y1) / 2 / H,
                       (x1 - x0) / W, (y1 - y0) / H))
        rows.append((nm, t, cx, cy, side, sup))
        plan.append((rank, t, nm, (x0, y0, x1, y1), sup))

    colors = read_color(a.src, used_crop, [p[1] for p in plan], a.ext)
    previews = []
    for rank, t, nm, box, sup in plan:
        img = colors.get(t)
        if img is None:
            continue
        cv2.imencode(a.img_ext, img, [int(cv2.IMWRITE_JPEG_QUALITY), a.jpeg_q])[1] \
            .tofile(os.path.join(di, nm + a.img_ext))
        if rank in pv_idx:
            v = img.copy()
            x0, y0, x1, y1 = box
            cv2.rectangle(v, (int(x0), int(y0)), (int(x1), int(y1)), (0, 0, 255), 2)
            cv2.putText(v, "#%d sup=%d" % (t, sup), (6, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            previews.append(cv2.resize(v, (W * 3 // 5, H * 3 // 5)))

    if a.video:
        vw = None
        n_w = 0
        for rank, t, nm, box, sup in plan:
            img = colors.get(t)
            if img is None:
                continue
            if vw is None:
                vw = cv2.VideoWriter(a.video, cv2.VideoWriter_fourcc(*"mp4v"),
                                     a.video_fps, (img.shape[1], img.shape[0]))
            v = img.copy()
            x0, y0, x1, y1 = box
            cv2.rectangle(v, (int(x0), int(y0)), (int(x1), int(y1)), (0, 0, 255), 2)
            vw.write(v)
            n_w += 1
        if vw is not None:
            vw.release()
        print("连放视频 %s（%d 帧 @%.0ffps≈%.0fs）"
              % (a.video, n_w, a.video_fps, n_w / max(a.video_fps, 1)))

    with open(os.path.join(a.out, "boxes.csv"), "w", encoding="utf-8") as f:
        f.write("name,frame,cx,cy,side,support\n")
        for r in rows:
            f.write("%s,%d,%.2f,%.2f,%.1f,%d\n" % r)

    # 3) 自检：链的速度是否落在 spec 的 125~220
    if len(rows) > 20:
        fr = np.array([r[1] for r in rows], float)
        px = np.array([r[2] for r in rows], float)
        py = np.array([r[3] for r in rows], float)
        sp = []
        for i in range(1, len(fr)):
            dt = (fr[i] - fr[i - 1]) / fps
            if dt <= 0:
                continue
            sp.append(np.hypot(px[i] - px[i - 1], py[i] - py[i - 1]) / dt)
        sp = np.array(sp)
        sp = sp[sp < 900]
        print("链上速度：中位 %.0f  p10 %.0f  p90 %.0f px/s（spec 125~220）"
              % (np.median(sp), np.percentile(sp, 10), np.percentile(sp, 90)))
        print("出框 %d 帧，占可用帧 %.0f%%" % (len(rows), 100.0 * len(rows) / max((~cd).sum(), 1)))
    if previews:
        while len(previews) % 2:
            previews.append(np.zeros_like(previews[0]))
        rowsimg = [np.hstack(previews[i:i + 2]) for i in range(0, len(previews), 2)]
        pv = os.path.join(a.out, "preview.jpg")
        cv2.imwrite(pv, np.vstack(rowsimg), [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        print("抽检拼图 %s" % pv)
    print("图 %s\n标签 %s" % (di, dl))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
