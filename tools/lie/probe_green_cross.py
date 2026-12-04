"""[05] 前置标定（只读）：绿准心 vs `GetCursorPos`，到底哪个可信。

为什么要这个探针
--------------
`core/lie/servo.py` 的 `[05]` 有两条路：优先读盘内绿十字准心，兜底读系统光标。
选哪条取决于一个还没实测量过的问题 —— **游戏里 `GetCursorPos()` 是不是真的**。
`core/input_driver.py` 的注释只说"岩石区里游戏画的是自绘绿准星，系统光标可能被
隐藏或锁死"，那是推测，没有数字。

这个探针每帧同时记两样：
  * 绿准心在**帧内**的坐标（`G - max(R,B) > 30 & G > 170`，≥12px，取中位）；
  * `GetCursorPos()` 减客户区原点后的**帧内**坐标。
两者对齐 → 系统光标可用，`[05]` 走兜底分支也稳；
两者偏一个常量 → 系统光标可用但要补偏移；
绿准心动、系统光标不动 → 光标被锁死，`[05]` **只能**走视觉闭环。

产物
----
    logs/cross_burst/cross_xxxx.png   每隔 N 帧存一张（默认每 10 帧）
    logs/cross_burst/cross.csv        t, state, cx, cy, mx, my, green_px
`state` 是 `GREEN` / `OUT_OF_ARENA`（命中白手套）/ `UNKNOWN`。

用法
----
    python tools/lie/probe_green_cross.py --sec 6
    python tools/lie/probe_green_cross.py --sec 8 --keyword 北斗 --out logs/cross1

窗口必须在前台且没被遮挡（浏览器是 GPU 合成，`BitBlt(hwnd)` 会抓到纯白，
这里自动降级成整屏裁客户区，和 `arena_bench.py` 同一个 `_Grabber`）。
"""

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2
import numpy as np

from core import window as win
from core.input_driver import cursor_pos
from core.lie.servo import GREEN_DOM, GREEN_MIN, GREEN_PIXELS
from tools.lie.arena_bench import _Grabber


def green_blobs(frame_bgr):
    """绿像素连通域列表 [(cx, cy, area)]，按面积降序。只为看清楚命中了什么。"""
    b, g, r = cv2.split(frame_bgr)
    g16 = g.astype(np.int16)
    m = ((g16 > GREEN_MIN) & (g16 - r > GREEN_DOM)
         & (g16 - b.astype(np.int16) > GREEN_DOM)).astype(np.uint8)
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] >= 4:
            out.append((float(cen[i][0]), float(cen[i][1]),
                        int(st[i, cv2.CC_STAT_AREA])))
    out.sort(key=lambda v: -v[2])
    return out, int(m.sum())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keyword", default="北斗")
    ap.add_argument("--sec", type=float, default=6.0)
    ap.add_argument("--fps", type=float, default=60.0)
    ap.add_argument("--out", default="logs/cross_burst")
    ap.add_argument("--every", type=int, default=10, help="每 N 帧存一张 png")
    ap.add_argument("--glove-dir", default=os.path.join(ROOT, "assets", "lie_ui"))
    a = ap.parse_args(argv)

    hw = win.find_by_keyword(a.keyword)
    if not hw:
        print("找不到标题含 %r 的窗口" % a.keyword)
        return 1
    rect = win.client_rect(hw)
    if not rect:
        print("窗口句柄无效（最小化？）")
        return 1
    ox, oy, cw, ch = rect
    print("窗口 %r 客户区 %dx%d @ (%d,%d)" % (win.title_of(hw), cw, ch, ox, oy))

    os.makedirs(a.out, exist_ok=True)
    grab = _Grabber(hw, rect)
    csv_path = os.path.join(a.out, "cross.csv")
    rows = []
    period = 1.0 / max(1.0, a.fps)
    t0 = time.perf_counter()
    nxt = t0
    i = 0
    try:
        while True:
            now = time.perf_counter()
            if now < nxt:
                time.sleep(nxt - now)
            nxt = max(nxt + period, time.perf_counter() - period)
            t = time.perf_counter() - t0
            if t > a.sec:
                break
            f = grab.grab()
            if f is None:
                continue
            px, py = cursor_pos()
            mx, my = px - ox, py - oy
            blobs, npx = green_blobs(f)
            if blobs:
                cx, cy = blobs[0][0], blobs[0][1]
                state = "GREEN"
            else:
                cx = cy = float("nan")
                state = "UNKNOWN"
            rows.append((t, state, cx, cy, mx, my, npx, len(blobs)))
            if a.every and i % a.every == 0:
                p = os.path.join(a.out, "cross_%04d.png" % i)
                cv2.imencode(".png", f)[1].tofile(p)
                if blobs:      # 把命中的绿块标出来，方便肉眼复核
                    vis = f.copy()
                    for bx, by, ba in blobs[:5]:
                        cv2.circle(vis, (int(bx), int(by)), 18, (0, 0, 255), 2)
                    cv2.imencode(".png",
                                 vis)[1].tofile(os.path.join(a.out, "hit_%04d.png" % i))
            i += 1
    finally:
        grab.close()

    with open(csv_path, "w", encoding="utf-8") as fp:
        fp.write("t,state,cx,cy,mx,my,green_px,n_blob\n")
        for r in rows:
            fp.write("%.4f,%s,%.1f,%.1f,%.1f,%.1f,%d,%d\n" % r)

    n = len(rows)
    if not n:
        print("一帧都没抓到")
        return 1
    dur = rows[-1][0] - rows[0][0]
    hit = [r for r in rows if r[1] == "GREEN"]
    print("\n帧数 %d，%.1f fps，窗口 %.2fs" % (n, (n - 1) / max(1e-6, dur), dur))
    print("绿准心命中 %d/%d = %.0f%%" % (len(hit), n, 100.0 * len(hit) / n))

    if not hit:
        print("\n绿准心一个都没命中：")
        print("  * 游戏可能还没进到石盘（追光/预警阶段不画准星）")
        print("  * 或者鼠标不在石盘区域内（区域判定才换绿十字）")
        print("  已存 %d 张 png 到 %s，先肉眼确认一下画面" % (len(rows) // max(1, a.every) + 1, a.out))
        return 2

    dx = np.array([r[2] - r[4] for r in hit])
    dy = np.array([r[3] - r[5] for r in hit])
    dist = np.hypot(dx, dy)
    print("\n绿准心 - 系统光标（帧内坐标）:")
    print("  dx 中位 %+.1f  p5 %+.1f  p95 %+.1f   std %.1f" % (
        np.median(dx), np.percentile(dx, 5), np.percentile(dx, 95), dx.std()))
    print("  dy 中位 %+.1f  p5 %+.1f  p95 %+.1f   std %.1f" % (
        np.median(dy), np.percentile(dy, 5), np.percentile(dy, 95), dy.std()))
    print("  距离 中位 %.1f  p95 %.1f  最大 %.1f" % (
        np.median(dist), np.percentile(dist, 95), dist.max()))

    csx = np.array([r[2] for r in hit])
    msx = np.array([r[4] for r in hit])
    print("\n运动相关性: cross std %.1fpx  cursor std %.1fpx  corr %.3f" % (
        csx.std(), msx.std(),
        float(np.corrcoef(csx, msx)[0, 1]) if csx.std() > 0 and msx.std() > 0 else float("nan")))

    verdict = ("系统光标可用，[05] 兜底分支成立"
               if np.median(dist) < 6 and csx.std() > 0.5
               else ("系统光标可读但有个固定偏移，[05] 要补 (%.0f,%.0f)"
                     % (np.median(dx), np.median(dy))
                     if np.median(dist) >= 6 and np.median(dist) < 60
                        and float(np.corrcoef(csx, msx)[0, 1]) > 0.9
                     else "系统光标和绿准心对不上 → [05] 必须走绿准心视觉闭环"))
    print("\n结论: " + verdict)
    print("明细 %s" % csv_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
