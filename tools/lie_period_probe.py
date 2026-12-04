"""测谎 S2 —— 背景公转周期自动探测（不写死 376 帧）。

为什么需要它
------------
整周期相减是唯一能把真身从岩石里"看见"的手段（`F(t) − F(t−P)` 对齐后残差里
只剩 1~2 个边界清晰的环状斑块）。但 `P` 依赖游戏帧率与 `bg_omega`：

    60fps × 6.266s = 376 帧（实测 resp=0.90）
    31fps × 6.266s = 194 帧（非整数，resp 会掉）

所以不能写死，必须按 resp 峰值扫出来。扫法是拿若干基准帧，对候选滞后 L 做
`cv2.phaseCorrelate`，取平均 resp —— 背景公转回到原位的那一档 resp 会明显抬头。

判据纪律
--------
* 对齐只认 **FFT 相位相关**（亚像素）；LK 有 0.5px 误差，会被岩石等高线放大成满屏白线。
* 只有**整周期**能对齐：D=15/30/60/120 帧的残差全是岩石轮廓（背景不只用平移，
  还带旋转，只有整周期才同时回到原位与零转角）。**别用短间隔替代**。
* 倒计时帧（白光）既不能当基准也不能当参考，先剔掉。

用法
----
    # 视频：自动找石盘区 + 自动扫周期
    python tools/lie_period_probe.py --src "C:/.../Desktop 2026.12.03 - 09.58.32.01.mp4"
    # 已知裁切区（省掉自动定位）
    python tools/lie_period_probe.py --src xxx.mp4 --crop 558,180,748,500
    # 帧目录（已是石盘区裁切图）
    python tools/lie_period_probe.py --src logs/lie_grab_r3 --fps 31 --ext .bmp
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

ARENA_W, ARENA_H = 750, 500       # 石盘区裁切尺寸（与 BitBlt 抓帧同尺）
WHITE_V, WHITE_S = 185, 50        # 倒计时白形：高亮 + 低饱和
CD_AREA = 1500                    # 白像素数超过它就是倒计时阶段


# ---------------------------------------------------------------- 读帧
def parse_crop(s: str):
    if not s or s.lower() == "auto":
        return None
    x, y, w, h = (int(v) for v in s.replace(" ", "").split(","))
    return (x, y, w, h)


def _beige_frac(bgr):
    """一块区域里"岩石米黄"像素的占比 —— 用来在整屏里找石盘区。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, np.array([8, 55, 90]), np.array([34, 255, 255]))
    return float(m.mean()) / 255.0


def estimate_crop(frame):
    """在整屏里滑 750×500 找岩石占比最高的窗口（石盘四周是白边框，占比会掉下来）。"""
    f = cv2.resize(frame, (frame.shape[1] // 4, frame.shape[0] // 4),
                   interpolation=cv2.INTER_AREA)
    k = 4
    w, h = ARENA_W // k, ARENA_H // k
    H, W = f.shape[:2]
    if W < w or H < h:
        return None
    best, bpos = -1.0, (0, 0)
    for y in range(0, H - h + 1, 8):
        for x in range(0, W - w + 1, 8):
            s = _beige_frac(f[y:y + h, x:x + w])
            if s > best:
                best, bpos = s, (x * k, y * k)
    # 在粗定位附近再细扫一遍（步长 4px），避免 32px 网格带来的偏移
    x0, y0 = bpos
    best, bpos = -1.0, (x0, y0)
    for y in range(max(0, y0 - 16), min(frame.shape[0] - ARENA_H, y0 + 16) + 1, 2):
        for x in range(max(0, x0 - 16), min(frame.shape[1] - ARENA_W, x0 + 16) + 1, 2):
            s = _beige_frac(frame[y:y + ARENA_H, x:x + ARENA_W])
            if s > best:
                best, bpos = s, (x, y)
    print("石盘区自动定位 (%d,%d) 岩石占比 %.2f" % (bpos[0], bpos[1], best))
    return (bpos[0], bpos[1], ARENA_W, ARENA_H)


def _white_mask(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, np.array([0, 0, WHITE_V]),
                       np.array([180, WHITE_S, 255])) > 0


def rock_rect(bgr, pad=3):
    """在裁切块里框出**石盘岩石区**：最大的米黄连通域。

    不能靠「从边缘逐行切白」：石盘窗口的边框是「13 行白 + 2 行暗 + 5 行白」的双层，
    贪心切会在中间那道暗行停住，留下一条 742×5 的白条冒充倒计时白形。
    岩石区是唯一的大块米黄，取它的 bbox 最稳。返回相对矩形 (x, y, w, h)。
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, np.array([8, 55, 90]), np.array([34, 255, 255]))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((17, 17), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return (0, 0, bgr.shape[1], bgr.shape[0])
    i = 1 + int(np.argmax(st[1:, 4]))
    x, y, w, h = (int(v) for v in st[i][:4])
    H, W = bgr.shape[:2]
    x, y = min(x + pad, W - 8), min(y + pad, H - 8)
    w, h = max(w - 2 * pad, 8), max(h - 2 * pad, 8)
    return (x, y, min(w, W - x), min(h, H - y))


def _is_cd(bgr):
    """倒计时判据：存在一块**大的纯白连通域**。

    不能用"白像素总数"：岩石高光也有几千个低饱和亮点，会全程误判；
    白形是一整块 7000px 的连通域，岩石里不存在这个尺寸的白块。
    """
    m = _white_mask(bgr).astype(np.uint8)
    # 先抹掉最外 3px：r3 这类 BitBlt 抓帧自带 1px 亮边框，连通域 750×500 合计 2500px，
    # 不抹的话每一帧都会被判成「有白形」= 全程倒计时。
    m[:3] = 0
    m[-3:] = 0
    m[:, :3] = 0
    m[:, -3:] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return False
    return int(st[1:, 4].max()) >= CD_AREA


def load_frames(src, crop=None, ext=".bmp", fps=None, max_frames=0, gray=True):
    """读成 [N,H,W] uint8 灰度（crop 之后）。

    返回 (frames, fps, 名字列表, 倒计时掩膜, 实际用的裁切矩形)。裁切矩形要拿去做
    第二遍彩色重读（灰度图能算残差，但训练集要彩色，别把真机帧刷成灰的）。
    """
    if os.path.isdir(src):
        files = sorted(p for p in glob.glob(os.path.join(src, "*"))
                       if p.lower().endswith(tuple(
                           e if e.startswith(".") else "." + e
                           for e in ext.replace(";", ",").split(","))))
        if not files:
            raise SystemExit("目录里没有匹配 %s 的帧：%s" % (ext, src))
        if max_frames:
            files = files[:max_frames]
        out = np.empty((len(files), ARENA_H if not crop else crop[3],
                        ARENA_W if not crop else crop[2]), np.uint8)
        cd = np.zeros(len(files), bool)
        for i, p in enumerate(files):
            im = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)
            if im is None:
                raise SystemExit("读不了：%s" % p)
            if crop:
                x, y, w, h = crop
                im = im[y:y + h, x:x + w]
            cd[i] = _is_cd(im)
            out[i] = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if gray else im
        return out, float(fps or 30.0), files, cd, crop

    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit("打不开视频：%s" % src)
    vfps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    # 用中段帧定几何：录屏开头常常还是桌面/别的地图，拿第 0 帧定裁切会定错
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total // 2))
    ok, ref = cap.read()
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    if not ok:
        raise SystemExit("视频读不到帧：%s" % src)
    ok, first = cap.read()
    if not ok:
        raise SystemExit("视频读不到帧：%s" % src)
    if crop is None:
        crop = estimate_crop(ref)
    if crop is None:
        crop = (0, 0, ref.shape[1], ref.shape[0])
    x, y, w, h = crop
    # 切掉石盘窗口自带的白边框（否则它会冒充倒计时白形，把整段判成 COUNT）
    rx, ry, rw, rh = rock_rect(ref[y:y + h, x:x + w])
    if (rw, rh) != (w, h):
        print("收到石盘岩石区：(%d,%d,%d,%d) -> (%d,%d,%d,%d)"
              % (x, y, w, h, x + rx, y + ry, rw, rh))
    x, y, w, h = x + rx, y + ry, rw, rh
    n = total if not max_frames else min(total, max_frames)
    buf = np.empty((n, h, w), np.uint8)
    cd = np.zeros(n, bool)
    crop0 = first[y:y + h, x:x + w]
    cd[0] = _is_cd(crop0)
    buf[0] = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
    i = 1
    while i < n:
        ok, f = cap.read()
        if not ok:
            break
        c = f[y:y + h, x:x + w]
        cd[i] = _is_cd(c)
        buf[i] = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
        i += 1
    cap.release()
    print("读入 %d 帧  %.0f fps  裁切 %s  %.0f MB"
          % (i, vfps, crop, buf[:i].nbytes / 1e6))
    return buf[:i], vfps, None, cd[:i], (x, y, w, h)


# ---------------------------------------------------------------- 阶段
# ---------------------------------------------------------------- 周期
def align_to(ref, mov):
    """把 mov 用相位相关扳到 ref 的坐标系。返回 (warped, resp, (dx,dy))。"""
    (dx, dy), resp = cv2.phaseCorrelate(ref.astype(np.float32),
                                        mov.astype(np.float32))
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    w2 = cv2.warpAffine(mov, M, (mov.shape[1], mov.shape[0]),
                        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return w2, float(resp), (float(dx), float(dy))


def scan_period(frames, fps, min_sec=4.5, max_sec=9.0, n_base=8, exclude=None,
                margin=40, quiet=False):
    """扫出背景周期（帧数）。返回 (P, resp, 明细列表)。

    resp 是若干基准帧的平均相位相关响应；背景整周期回到原位的那一档会明显抬头。
    只统计两边都有效（非倒计时、非裁边框）的样本，避免被边缘空白拉高。
    """
    N = len(frames)
    bases = np.linspace(int(N * 0.25), int(N * 0.75), n_base).astype(int)
    lo = max(int(min_sec * fps), 2)
    hi = min(int(max_sec * fps), N // 2)
    rows = []
    for L in range(lo, hi + 1):
        rs = []
        for b in bases:
            a, c = b - L, b + L
            if a < 0 or c >= N:
                continue
            if exclude is not None and (exclude[b] or exclude[a]):
                continue
            _, r, _ = align_to(frames[b][margin:-margin, margin:-margin],
                               frames[a][margin:-margin, margin:-margin])
            rs.append(r)
        if not rs:
            continue
        rows.append((L, float(np.mean(rs)), float(np.max(rs)), len(rs)))
    if not rows:
        raise SystemExit("扫不出周期：样本不足（帧数 %d，fps %.0f）" % (N, fps))
    rows.sort(key=lambda t: -t[1])
    best = rows[0]
    if not quiet:
        print("\n%6s %8s %8s %6s" % ("L(帧)", "resp均值", "resp最大", "样本"))
        for L, m, mx, k in rows[:8]:
            print("%6d %8.3f %8.3f %6d  (%.3f s)"
                  % (L, m, mx, k, L / fps))
    return best[0], best[1], rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="背景公转周期探测")
    ap.add_argument("--src", required=True, help="视频文件或帧目录")
    ap.add_argument("--crop", default="auto", help="x,y,w,h 或 auto")
    ap.add_argument("--ext", default=".bmp", help="帧目录的扩展名，可逗号分隔")
    ap.add_argument("--fps", type=float, default=0, help="帧目录用；视频自动取")
    ap.add_argument("--min-sec", type=float, default=4.5)
    ap.add_argument("--max-sec", type=float, default=9.0)
    a = ap.parse_args(argv)

    frames, fps, _, cd, _ = load_frames(a.src, parse_crop(a.crop), a.ext,
                                       a.fps or None)
    print("倒计时帧 %d/%d" % (int(cd.sum()), len(frames)))
    P, r, _ = scan_period(frames, fps, a.min_sec, a.max_sec, exclude=cd)
    print("\n周期 P = %d 帧  resp=%.3f  -> %.3f s  ω=%.3f rad/s"
          % (P, r, P / fps, 2 * np.pi * fps / P))
    if r < 0.6:
        print("! resp 偏低（<0.6）：可能抓帧率不稳或周期不是整数帧，"
              "整周期相减的残差会变脏")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
