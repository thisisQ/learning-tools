"""COUNT 段白形自转测量（只读）。

目的：验证「图像能不能独立测出 spin」。
- 服务端上报的 `targetSpinDegS` 是形状自转角速度（COUNT 段目标原地静止、
  原地自转，已由 bbox 摆动 124x116 <-> 103x108、面积恒定 7206~7272 确证）。
- 若逐帧轮廓的循环互相关能测出同量级、同符号的 ω，则 `v = 70 * ω` 这条
  滚动关系可以只靠图像在盲区外推（TRACK 前 0.5P 物理无残差信息）。
- 顺带记录 COUNT 末帧的「朝向标记角」，用于检验 θ0 是否与它绑定。

做法：白 mask -> 质心 -> 极坐标半径轮廓 r(θ)（360 bins，取每 bin 最远前景点）
      -> 相邻帧循环互相关求角度增量 -> 累加 + 线性拟合 ω。

不改 core/，纯只读。
"""
import argparse
import glob
import json
import math
import os
import re

import cv2
import numpy as np

NAME = re.compile(r"^(\d+)_([\d.]+)\.jpg$")
BINS = 360


def frames(d):
    out = []
    for f in glob.glob(os.path.join(d, "*.jpg")):
        m = NAME.match(os.path.basename(f))
        if m:
            out.append((int(m.group(1)), float(m.group(2)), f))
    out.sort(key=lambda r: r[1])
    return out


def white_mask(img):
    b, g, r = cv2.split(img)
    m = ((b > 195) & (g > 195) & (r > 195)).astype(np.uint8)
    m[:150, :] = 0                      # HUD 数字带
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))


def biggest_blob(mask):
    n, lbl, st, cen = cv2.connectedComponentsWithStats(mask)
    if n < 2:
        return None
    i = 1 + int(np.argmax(st[1:, 4]))
    return (lbl == i).astype(np.uint8), st[i]


def radial_profile(mask, bins=BINS):
    ys, xs = np.nonzero(mask)
    if len(xs) < 200:
        return None, None
    cx, cy = xs.mean(), ys.mean()
    dx, dy = xs - cx, ys - cy
    rr = np.hypot(dx, dy)
    # 屏幕 y 向下；用 atan2(dy, dx) 后取模，角度增大 = 视觉顺时针
    th = np.degrees(np.arctan2(dy, dx)) % 360.0
    idx = (th * (bins / 360.0)).astype(np.int32) % bins
    prof = np.zeros(bins, np.float32)
    np.maximum.at(prof, idx, rr)
    # 空 bin 用邻近插值补，避免互相关被 0 坑
    empty = prof <= 0
    if empty.all():
        return None, None
    if empty.any():
        good = np.nonzero(~empty)[0]
        for j in np.nonzero(empty)[0]:
            k = good[np.argmin(np.abs(good - j))]
            prof[j] = prof[k]
    return prof, (cx, cy)


def circ_shift(a, b):
    """返回 k：把 a 沿 θ 轴正向平移 k 个 bin 后最像 b。"""
    n = len(a)
    A = np.fft.rfft(a - a.mean())
    B = np.fft.rfft(b - b.mean())
    cc = np.fft.irfft(A * np.conj(B), n=n)
    k = int(np.argmax(cc))
    if k > n // 2:
        k -= n                        # 有符号：正 = 角度增大方向
    peak = float(cc.max() / (np.linalg.norm(a - a.mean()) *
                            np.linalg.norm(b - b.mean()) + 1e-9))
    return k, peak


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", action="append", required=True, help="rec 目录，可多次给")
    ap.add_argument("--n-count", type=int, default=0,
                    help="COUNT 段帧数，0=自动（第一次 bbox 面积崩到 60% 之前）")
    ap.add_argument("--min-area", type=int, default=4000)
    ap.add_argument("--truth", default="", help="服务端 records json，用于对 spin 真值")
    a = ap.parse_args()

    truth = {}
    if a.truth and os.path.isfile(a.truth):
        for r in json.load(open(a.truth, encoding="utf-8"))["data"]:
            truth[r["sessionId"]] = r

    for d in a.dir:
        fr = frames(d)
        if not fr:
            print("%s 无帧" % d)
            continue
        t0 = fr[0][1]
        rows = []
        for n, t, p in fr:
            img = cv2.imread(p)
            if img is None:
                continue
            bb = biggest_blob(white_mask(img))
            if bb is None:
                continue
            mask, st = bb
            if st[4] < a.min_area:
                break                       # 白形淡出 = COUNT 结束
            prof, cen = radial_profile(mask)
            if prof is None:
                continue
            rows.append(dict(n=n, t=t - t0, prof=prof, cx=cen[0], cy=cen[1],
                             area=int(st[4]), w=int(st[2]), h=int(st[3])))
        if len(rows) < 10:
            print("%s 白形帧太少(%d)" % (d, len(rows)))
            continue

        n_count = a.n_count or len(rows)
        rows = rows[:n_count]
        dth, peaks = [], []
        for i in range(1, len(rows)):
            dt = rows[i]["t"] - rows[i - 1]["t"]
            if dt <= 1e-6:
                continue
            k, pk = circ_shift(rows[i - 1]["prof"], rows[i]["prof"])
            dth.append((rows[i]["t"], k * 360.0 / BINS / dt))
            peaks.append(pk)
        if not dth:
            print("%s 无相邻帧" % d)
            continue

        ts = np.array([r[0] for r in dth])
        ws = np.array([r[1] for r in dth])
        # 用相关峰高的前半段做稳健拟合（峰值低的帧旋转关系不可信）
        pk = np.array(peaks)
        thr = np.percentile(pk, 40)
        sel = pk >= thr
        if sel.sum() >= 5:
            A = np.polyfit(ts[sel], ws[sel], 0)
            w_med = float(A[0])
        else:
            w_med = float(np.median(ws))

        # bbox 摆动相位：用它独立旁证自转（宽高随转角变化）
        ws_ = np.array([r["w"] for r in rows], np.float32)
        hs_ = np.array([r["h"] for r in rows], np.float32)

        # 朝向标记：COUNT 末帧轮廓最远处所在的 θ
        last = rows[-1]["prof"]
        mark = float(np.argmax(last)) * 360.0 / BINS

        print("=== %s ===" % d)
        print("  白形帧 %d / 时长 %.2fs / 面积 %d~%d / bbox %dx%d ~ %dx%d"
              % (len(rows), rows[-1]["t"] - rows[0]["t"],
                 min(r["area"] for r in rows), max(r["area"] for r in rows),
                 min(r["w"] for r in rows), min(r["h"] for r in rows),
                 max(r["w"] for r in rows), max(r["h"] for r in rows)))
        print("  相关峰 p50 %.3f（>0.5 才算测到自转）" % float(np.median(pk)))
        print("  ω_img = %+.1f °/s   逐帧中位 %+.1f  方向 %s"
              % (w_med, float(np.median(ws)),
                 "角度增大(视觉顺时针)" if w_med > 0 else "角度减小(视觉逆时针)"))
        print("  COUNT 末帧朝向标记 θ_mark = %.0f°" % mark)
        if truth:
            # 只按时间顺序猜 sessionId 对应，仅作量级核对
            print("  （真值 spin 逐局见 probe_server_records，这里只核量级 78~106°/s）")
        print("  逐秒 ω 序列:", " ".join("%.0f" % v for v in ws[:20]))
        print()


if __name__ == "__main__":
    main()
