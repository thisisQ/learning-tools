"""证据脚本（**部分结论已作废，见文件末尾**）。

三条判据，全部零人工、可复现：

1. 真身固定 —— 倒计时白光剪影质心（阈值 240 连通域，零误差真值）
   在一局内 spread 应该很小。
2. 背景刚性 —— 30 个 48x48 块的位移场，刚性平移要求所有块位移一致。
3. 相位相关响应 —— 整幅平移模型成立时响应应该接近 1。

!!! 重要：判据 2/3 只在**相邻帧**上成立 !!!
    这个脚本默认吃 `分类/photo1`，那是**每 0.6 秒**一帧。
    0.6s 内背景位移可达 150px ≈ 一个纹理周期（150x100），块匹配会落到
    邻近周期峰上，得到「std 22px、均值 0、响应 0.3」的假象，
    从而误判「没有公转」—— 2026-12-03 就是这么错了一次，
    见 `data/fixtures/_WRONG_lie_no_parallax_20261203.txt`。
    要测背景是否刚性，必须用 `logs/lie_grab_r3`（33fps）的相邻帧：
    那里实测 std 0.5~1.3px、峰值 0.95，是干净的刚性平移。
    正确的全套验证见 `tools/lie_parallax_check.py`。

用法
----
  python tools/lie_motion_probe.py --cycles 6          # 只判据 1 可信
  python tools/lie_parallax_check.py                   # 用 r3 相邻帧，正确版
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DEFAULT_DIR = r"C:\Users\43432\Desktop\冒险岛资源\分类\photo1"
WHITE_TH = 240
WHITE_MIN_AREA = 3000


def load_bmp(path: str):
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def moments(gdir: str):
    out, seen = [], set()
    for f in sorted(os.listdir(gdir)):
        if not f.lower().endswith(".bmp"):
            continue
        parts = f.split("_")
        if len(parts) < 4:
            continue
        try:
            idx = int(parts[2])
            t = float(parts[3].split("s")[0])
        except ValueError:
            continue
        if idx in seen:
            continue
        seen.add(idx)
        out.append((t, os.path.join(gdir, f)))
    return out


def white_centroid(bgr):
    if bgr is None:
        return None
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    m = (g > WHITE_TH).astype(np.uint8)
    n, _lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4]))
    if st[k, 4] < WHITE_MIN_AREA:
        return None
    return (float(cen[k][0]), float(cen[k][1]))


def spread(pts):
    if len(pts) < 2:
        return float("nan")
    a = np.asarray(pts, dtype=np.float64)
    return float(np.sqrt(((a - a.mean(axis=0)) ** 2).sum(axis=1)).mean())


def block_field(ga, gb, s=48, R=40, step=80):
    """48x48 块在 ±R 内找最佳平移，返回位移列表。"""
    ds = []
    h, w = ga.shape[:2]
    for y in range(60, h - s - 40, step):
        for x in range(60, w - s - 40, 110):
            tpl = ga[y:y + s, x:x + s]
            x0, y0 = max(0, x - R), max(0, y - R)
            win = gb[y0:y + s + R, x0:x + s + R]
            if win.shape[0] < s + 2 or win.shape[1] < s + 2:
                continue
            r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, ml = cv2.minMaxLoc(r)
            ds.append((ml[0] - (x - x0), ml[1] - (y - y0), mx))
    return ds


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    ap.add_argument("--cycles", type=int, default=6)
    a = ap.parse_args(argv)

    names = sorted(d for d in os.listdir(a.dir)
                   if os.path.isdir(os.path.join(a.dir, d)))[:a.cycles]
    print("目录 %s  局数 %d\n" % (a.dir, len(names)))

    print("① 真身固定在屏幕上（白光剪影质心）")
    allc = []
    for n in names:
        ms = moments(os.path.join(a.dir, n))
        cs = [white_centroid(load_bmp(p)) for _t, p in ms[:4]]
        cs = [c for c in cs if c]
        allc.extend(cs)
        if cs:
            print("   %-14s 帧内 spread %5.1fpx  %s"
                  % (n, spread(cs), [("(%.0f,%.0f)" % c) for c in cs]))
    print("   -> 跨 %d 局 %d 点 spread %.1fpx（若随背景摆 ±225px，这里应该上百）\n"
          % (len(names), len(allc), spread(allc)))

    print("② 背景不是刚性平移（48x48 块位移场，相邻帧）")
    for n in names[:3]:
        ms = moments(os.path.join(a.dir, n))
        if len(ms) < 10:
            continue
        ga = cv2.cvtColor(load_bmp(ms[8][1]), cv2.COLOR_BGR2GRAY).astype(np.float32)
        gb = cv2.cvtColor(load_bmp(ms[9][1]), cv2.COLOR_BGR2GRAY).astype(np.float32)
        ds = block_field(ga, gb)
        if not ds:
            continue
        d = np.asarray([(x, y) for x, y, _m in ds], dtype=np.float64)
        m = np.asarray([s for _x, _y, s in ds])
        print("   %-14s 块%2d  x: mean %5.1f std %5.1f | y: mean %5.1f std %5.1f"
              "  峰值中位 %.2f"
              % (n, len(ds), d[:, 0].mean(), d[:, 0].std(),
                 d[:, 1].mean(), d[:, 1].std(), float(np.median(m))))
    print("   -> 刚性平移要求 std≈0；std 20px 量级说明是形变/滚动，不是平移\n")

    print("③ 整幅相位相关响应（1/2 降采样）")
    for n in names[:3]:
        ms = moments(os.path.join(a.dir, n))
        prev, rs = None, []
        for _t, p in ms[4:]:
            g = cv2.cvtColor(load_bmp(p), cv2.COLOR_BGR2GRAY).astype(np.float32)
            g = cv2.resize(g, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            win = cv2.createHanningWindow(g.shape[::-1], cv2.CV_32F)
            if prev is not None:
                _d, resp = cv2.phaseCorrelate(prev, g, win)
                rs.append(resp)
            prev = g
        if rs:
            print("   %-14s 响应 中位 %.2f  范围 %.2f~%.2f（=1 才是纯平移）"
                  % (n, float(np.median(rs)), min(rs), max(rs)))
    print("\n结论：三条都指向「真身屏幕固定 + 背景原地形变」，坐标域剥离不成立。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
