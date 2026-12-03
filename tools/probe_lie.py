"""测谎小游戏探针：阶段机离线验收 + 实时画面取样。

四种模式，**默认全离线、不碰硬件**：

    --selftest          纯离线自检（模板、常量、录屏一帧定位），13 项
    --video <mp4>       拿录屏跑阶段时间线，验收 S1 的判据
    --grab <秒>         实时抓屏存无损 PNG（S2 取样用，不控鼠不按键）
    --live              实时跑阶段机，只打日志

`--grab` 存在的理由：录屏是 H.264，`refract_scale=2.0` 的水波折射 + 压缩噪声让
相邻帧结构相关性只有 0.75（+5 帧掉到 0.16），任何形状类判据都被淹没。BitBlt
实时抓屏是无损的，是唯一能验证“真图形在自转”的数据源。
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import lie  # noqa: E402

_OK = "[OK]"
_FAIL = "[!!]"
_WARN = "[--]"
_n_pass = _n_fail = 0


def _chk(cond, name, detail=""):
    global _n_pass, _n_fail
    if cond:
        _n_pass += 1
        print("  %s %s%s" % (_OK, name, ("   " + detail) if detail else ""))
    else:
        _n_fail += 1
        print("  %s %s%s" % (_FAIL, name, ("   " + detail) if detail else ""))
    return bool(cond)


def _summary(title):
    print("\n" + "-" * 72)
    print("%s  %d 通过 / %d 失败" % (title, _n_pass, _n_fail))
    print("-" * 72)
    return 0 if _n_fail == 0 else 1


# ---------------------------------------------------------------- 自检
def selftest() -> int:
    print("[1] 模板资产")
    loc = lie.ArenaLocator(log=lambda m: print("   " + m))
    _chk(loc.usable, "chrome_dialog 模板可加载", "目录 %s" % loc.dir)
    if loc.usable:
        g, a = loc._g, loc._a
        _chk(g.shape == (600, 768), "chrome 尺寸 768x600", str(g.shape))
        _chk(int(a.min()) == 0 and int(a.max()) == 255, "chrome 带 alpha 掩膜",
             "min=%d max=%d" % (a.min(), a.max()))

    s = lie.LieSession(locator=loc, log=lambda m: print("   " + m))
    _chk(len(s._notice_tpl) >= 1, "预警模板至少 1 张", "%d 张" % len(s._notice_tpl))
    _chk(s.phase == lie.IDLE, "初始状态 IDLE", s.phase)

    print("\n[2] 常量与几何")
    _chk(lie.CHROME_HIT > lie.CHROME_MISS, "chrome 判据有迟滞",
         "hit=%.2f miss=%.2f" % (lie.CHROME_HIT, lie.CHROME_MISS))
    _chk(lie.BRIGHT_HIT > lie.BRIGHT_MISS, "亮度判据有迟滞",
         "hit=%d miss=%d" % (lie.BRIGHT_HIT, lie.BRIGHT_MISS))
    _chk(lie.ARENA_CUT == (9, 32, 750, 500), "arena 切割与 spec 一致", str(lie.ARENA_CUT))
    _chk(lie.TOP_EXCLUDE > 155, "顶部排除带覆盖倒计时数字（spec: 155）",
         "TOP_EXCLUDE=%d" % lie.TOP_EXCLUDE)
    ax, ay, aw, ah = lie.ARENA_CUT
    chrome_w, chrome_h = (loc._g.shape[1], loc._g.shape[0]) if loc.usable else (768, 600)
    _chk(ax + aw <= chrome_w and ay + ah <= chrome_h, "arena 落在 chrome 内",
         "(%d,%d)+%dx%d vs %dx%d" % (ax, ay, aw, ah, chrome_w, chrome_h))

    print("\n[3] 录屏一帧定位")
    v = os.path.join(os.path.expanduser("~"), "Videos", "NVIDIA", "Desktop",
                     "Desktop 2026.12.03 - 09.58.32.01.mp4")
    if not os.path.exists(v):
        print("  %s 录屏不在，跳过（不影响其它模式）" % _WARN)
    else:
        cap = cv2.VideoCapture(v)
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(12.0 * fps)))
        ok, f = cap.read()
        cap.release()
        if not ok:
            _chk(False, "录屏第 12 秒可读")
        else:
            t0 = time.perf_counter()
            hit = loc.locate(f)
            ms = (time.perf_counter() - t0) * 1000
            _chk(hit is not None and hit.score > 0.75, "定位到弹窗",
                 "score=%.3f at (%d,%d)" % (hit.score, hit.chrome_x, hit.chrome_y) if hit else "未命中")
            _chk(abs(hit.chrome_x - 552) <= 6 and abs(hit.chrome_y - 168) <= 6,
                 "位置与精搜一致 (552,168)",
                 "(%d,%d)" % (hit.chrome_x, hit.chrome_y))
            _chk(ms < 30.0, "单帧定位 <30ms", "%.1f ms" % ms)
            if hit:
                b = loc.bright_count(f, hit)
                _chk(b < lie.BRIGHT_MISS, "第 12 秒（追踪段）亮像素低于门限",
                     "%d < %d" % (b, lie.BRIGHT_MISS))
    return _summary("离线自检")


# ---------------------------------------------------------------- 录屏时间线
def video(path: str, step: float = 0.25) -> int:
    if not os.path.exists(path):
        print("%s 文件不存在: %s" % (_FAIL, path))
        return 1
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    nfr = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = nfr / fps if fps else 0
    print("录屏 %s  %.1ffps  %d 帧  %.1fs" % (os.path.basename(path), fps, nfr, dur))

    s = lie.LieSession(log=lambda m: None)
    t0 = time.perf_counter()
    cost = []
    rows = []
    t = 0.0
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
        ok, f = cap.read()
        if not ok:
            break
        a = time.perf_counter()
        info = s.update(f)
        cost.append((time.perf_counter() - a) * 1000)
        rows.append((t, info))
        t += step
    cap.release()

    print("\n    t    phase    chrome   bright   切换")
    for tt, info in rows:
        mark = "  <<<" if info.changed else ""
        print("  %5.2f  %-7s  %.3f   %5d%s" % (tt, info.phase, info.chrome, info.bright, mark))

    # 阶段区间
    print("\n阶段区间：")
    segs = []
    cur, start = None, 0.0
    for tt, info in rows:
        if info.phase != cur:
            if cur is not None:
                segs.append((cur, start, tt))
            cur, start = info.phase, tt
    if cur is not None:
        segs.append((cur, start, rows[-1][0] + step))
    for ph, a, b in segs:
        print("  %-7s  %5.2f ~ %5.2f   (%.2fs)" % (ph, a, b, b - a))

    cost.sort()
    print("\n单帧耗时 P50 %.1fms / P95 %.1fms  （%d 帧）"
          % (cost[len(cost) // 2], cost[int(len(cost) * 0.95)], len(cost)))
    total = time.perf_counter() - t0
    print("总耗时 %.1fs（含 seek）" % total)

    # 验收：录屏实测时间线（2026-12-03 测）
    exp = [(lie.IDLE, 0.0, 6.4), (lie.COUNT, 6.5, 8.9), (lie.TRACK, 9.0, 28.2), (lie.DONE, 28.3, dur)]
    print("\n验收（对照 2026-12-03 实测时间线）：")
    got = {}
    for ph, a, b in segs:
        if ph not in got:          # IDLE 会出现两段（开头 + 收尾），只取第一段
            got[ph] = (a, b)
    for ph, ea, eb in exp:
        if ph not in got:
            _chk(False, "出现 %s 阶段" % ph, "实际阶段: %s" % [x[0] for x in segs])
            continue
        ga, gb = got[ph]
        _chk(abs(ga - ea) <= 1.0, "%s 起点 %.1fs" % (ph, ea),
             "实际 %.2f（差 %+.2f）" % (ga, ga - ea))
    return _summary("录屏阶段时间线")


# ---------------------------------------------------------------- 实时取样
def grab(seconds: float, fps: float = 20.0) -> int:
    """实时抓屏存无损 PNG。给 S2 做判据用，不控鼠、不发按键。

    存成 PNG 而不是 mp4 是刻意的：mp4 的压缩噪声会把 1~2° 的自旋抹平，
    而“真图形自旋、干扰图形不转”正是唯一可靠的判真判据。
    """
    from core.window import find_by_keyword
    from core.capture import ScreenCapture

    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("%s 找不到窗口「%s」。先开游戏再跑这条。" % (_FAIL, kw))
        return 1
    print("窗口「%s」 hwnd=%d" % (kw, hwnd))

    cap = ScreenCapture(fullscreen=True)
    loc = lie.ArenaLocator(log=lambda m: print("   " + m))
    if not loc.usable:
        print("%s 模板不可用，无法定位石盘" % _FAIL)
        cap.close()
        return 1

    out = os.path.join(ROOT, "logs", "lie_grab")
    os.makedirs(out, exist_ok=True)
    for old in os.listdir(out):
        if old.endswith(".png"):
            os.remove(os.path.join(out, old))

    print("抓 %0.1fs @ %.0ffps，存到 logs/lie_grab/  ……长时间不动鼠标键盘" % (seconds, fps))
    interval = 1.0 / max(1.0, fps)
    n = 0
    saved = 0
    last_hit = None
    t0 = time.perf_counter()
    while True:
        el = time.perf_counter() - t0
        if el > seconds:
            break
        f = cap.grab()
        if f is None:
            time.sleep(0.02)
            continue
        n += 1
        hit = loc.locate(f)
        if hit is not None and hit.score >= lie.CHROME_HIT:
            last_hit = hit
            x, y, w, h = hit.arena()
            sub = f[y:y + h, x:x + w]
            cv2.imwrite(os.path.join(out, "g%04d.png" % saved), sub)
            saved += 1
        if n % 20 == 0:
            print("   %.1f/%0.1fs  抓到 %d 帧  弹窗%s"
                  % (el, seconds, saved, ("score=%.2f" % last_hit.score) if last_hit else "未出现"))
        time.sleep(max(0.0, interval - (time.perf_counter() - t0 - el)))

    cap.close()
    print("\n共 %.1fs，抓 %d 帧，存 %d 张 750x500 无损 PNG"
          % (time.perf_counter() - t0, n, saved))
    if saved == 0:
        print("%s 一张都没存到 —— 弹窗没出现过，或者窗口不是当前前台/被遮挡。" % _FAIL)
        print("   核查：游戏是否在前台、分辨率是否与模板同尺（768x600 chrome）。")
        return 1

    _chk(saved >= 20, "有效帧 ≥20 张", "%d 张" % saved)
    print("\n下一步：把 logs/lie_grab/ 交回来，我算时域统计判“真图形是否在自转”。")
    return _summary("实时取样")


# ---------------------------------------------------------------- 实时阶段机
def live(seconds: float = 0.0) -> int:
    from core.window import find_by_keyword
    from core.capture import ScreenCapture

    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("%s 找不到窗口「%s」" % (_FAIL, kw))
        return 1
    cap = ScreenCapture(fullscreen=True)
    s = lie.LieSession(log=lambda m: print("   " + m))
    print("实时阶段机（只识别，不控鼠）。Ctrl+C 停。")
    t0 = time.perf_counter()
    last = None
    try:
        while True:
            if seconds and time.perf_counter() - t0 > seconds:
                break
            f = cap.grab()
            if f is None:
                time.sleep(0.02)
                continue
            info = s.update(f)
            if info.phase != last or info.changed:
                print("[%6.2fs] %-7s chrome=%.2f bright=%5d"
                      % (time.perf_counter() - t0, info.phase, info.chrome, info.bright))
                last = info.phase
            time.sleep(0.04)
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        cap.close()
    return _summary("实时阶段机")


def main() -> int:
    ap = argparse.ArgumentParser(description="测谎小游戏探针（默认纯离线）")
    ap.add_argument("--selftest", action="store_true", help="纯离线自检（默认）")
    ap.add_argument("--video", metavar="MP4", help="跑录屏的阶段时间线")
    ap.add_argument("--step", type=float, default=0.25, help="录屏采样步长（秒）")
    ap.add_argument("--grab", type=float, metavar="SEC", help="实时抓屏 SEC 秒存无损 PNG")
    ap.add_argument("--fps", type=float, default=20.0, help="抓屏频率")
    ap.add_argument("--live", nargs="?", const=0.0, type=float, metavar="SEC",
                    help="实时阶段机（SEC 秒后自动停，不给则一直跑）")
    a = ap.parse_args()
    if a.video:
        return video(a.video, a.step)
    if a.grab:
        return grab(a.grab, a.fps)
    if a.live is not None:
        return live(a.live)
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
