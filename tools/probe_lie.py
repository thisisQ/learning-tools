"""测谎小游戏探针：阶段机离线验收 + 实时画面取样。

五种模式，**默认全离线、不碰硬件**：

    --selftest          纯离线自检（模板、常量、录屏一帧定位、折射定位纯函数）
    --video <mp4>       拿录屏跑阶段时间线，验收 S1 的判据
    --grab <秒>         等弹窗出现后实时抓屏 <秒> 秒存无损帧（不控鼠不按键）
    --loopdiff [DIR]    对已存的抓屏目录跑"过零帧对 -> 残差块"，找隐身段的目标
    --live              实时跑阶段机，只打日志

`--grab` 存在的理由：录屏是 H.264，`refract_scale=2.0` 的水波折射 + 压缩噪声让
相邻帧结构相关性只有 0.75（+5 帧掉到 0.16），任何形状类判据都被淹没。BitBlt
实时抓屏是无损的，是唯一能验证“真图形在自转”的数据源。

`--grab` 现在是**先等弹窗再计时**（早期版本启动即倒计时，跟起局时机错开就白跑）。

`--loopdiff` 存在的理由：追踪段的真身是**纯折射体**（只扭曲底图、不改亮度），
所有基于绝对像素的判据都失效。但背景是正弦摆动（周期 103 帧），总有"净位移≈0"
的帧对，那一对直接相减、背景自相消，目标就显出来了。这就是 2026-12-03 突破
"图形抓不到"的那条链路，固化下来免得每次重写临时脚本。
"""

from __future__ import annotations

import argparse
import ctypes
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


def _window_class(hwnd: int) -> str:
    """窗口类名。游戏主窗口是 MapleStoryClass，标题含关键字的资源管理器是 CabinetWClass。"""
    try:
        buf = ctypes.create_unicode_buffer(128)
        ctypes.windll.user32.GetClassNameW(int(hwnd), buf, 128)
        return buf.value
    except Exception:
        return ""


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

    print("\n[4] 折射定位纯函数（合成数据，不依赖素材）")
    rng = np.random.default_rng(7)
    base = cv2.GaussianBlur(rng.normal(128, 40, (400, 600)).astype(np.float32), (0, 0), 2.5)
    base = np.clip(base, 0, 255).astype(np.uint8)
    moved = cv2.warpAffine(base, np.float32([[1, 0, 7.4], [0, 1, -3.2]]),
                           (base.shape[1], base.shape[0]),
                           flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    r = lie.align_residual(base, moved)
    _chk(abs(r.dx - 7.4) <= 0.35 and abs(r.dy + 3.2) <= 0.35,
         "相位相关求回亚像素位移 (7.4,-3.2)", "得到 (%.2f,%.2f)" % (r.dx, r.dy))
    raw = float(np.abs(moved.astype(np.float32) - base.astype(np.float32)).mean())
    _chk(raw > 4.0 and r.diff.mean() < raw * 0.25, "对齐后残差大幅下降",
         "未对齐 %.2f -> 对齐 %.2f" % (raw, r.diff.mean()))

    def _dot(g, cx, cy):
        b = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        cv2.circle(b, (cx, cy), 17, (40, 230, 60), -1)
        return b

    f0, f1 = _dot(base, 120, 120), _dot(moved, 430, 300)
    z0, z1 = lie.crosshair_zone(f0), lie.crosshair_zone(f1)
    _chk(int(z0[120, 120]) == 1 and int(z0[60, 300]) == 0,
         "准星掩膜只盖准星附近（自适应，非硬编码）",
         "覆盖 %d px" % int(z0.sum()))
    r2 = lie.align_residual(f0, f1)
    _chk(float(r2.diff[z0 > 0].max()) == 0.0 and float(r2.diff[z1 > 0].max()) == 0.0,
         "两帧各自准星都被挖掉（取并集）",
         "zone0max=%.1f zone1max=%.1f" % (r2.diff[z0 > 0].max(), r2.diff[z1 > 0].max()))

    seq = []
    for j in range(60):
        s = 10.0 * float(np.sin(2 * np.pi * j / 30.0))
        seq.append(cv2.warpAffine(base, np.float32([[1, 0, s], [0, 1, 0.5 * s]]),
                                  (base.shape[1], base.shape[0]),
                                  flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    pairs = lie.find_loop_pairs(seq, ref_idx=0, span=45)
    zs = sorted(p.idx for p in pairs)
    _chk(bool(pairs) and pairs[0].shift <= 0.5
         and any(abs(i - 15) <= 2 for i in zs) and any(abs(i - 30) <= 2 for i in zs),
         "正弦摆动扫出过零帧对（半周期 15 / 全周期 30 都是过零点）",
         ("最佳 idx=%d shift=%.2f resp=%.2f，命中 %s"
          % (pairs[0].idx, pairs[0].shift, pairs[0].response, zs)) if pairs else "无")

    d = np.zeros((400, 600), np.float32)
    for _ in range(120):        # 稀疏“岩石边”线，模拟真实残差底噪
        x, y = int(rng.integers(0, 600)), int(rng.integers(0, 400))
        cv2.line(d, (x, y), (x + int(rng.integers(-60, 60)), y + int(rng.integers(-40, 40))),
                 3.0, 1)
    d[150:180, 200:230] += 60.0
    bl = lie.residual_blobs(d)
    _chk(bool(bl) and 800 <= bl[0].area <= 2000
         and abs(bl[0].cx - 215) <= 8 and abs(bl[0].cy - 165) <= 8,
         "残差块检测（30x30 方块）",
         ("area=%d @(%d,%d)" % (bl[0].area, bl[0].cx, bl[0].cy)) if bl else "无")

    print("\n[5] 白光锁种（合成数据 + 真抓屏）")
    # 合成一帧：灰底 + 顶部倒计时带 + 底部 UI 白线 + 白形 + 压在正中的绿准星。
    # 三个"脏东西"全放进来，是要证明它们都不影响质心。
    SH, SW = 500, 750
    syn = np.full((SH, SW, 3), 90, np.uint8)
    cv2.rectangle(syn, (0, 0), (SW, lie.TOP_EXCLUDE - 1), (200, 200, 200), -1)
    cv2.line(syn, (0, SH - 2), (SW, SH - 2), (255, 255, 255), 3)
    cv2.circle(syn, (375, 248), 55, (250, 250, 250), -1)
    cv2.circle(syn, (375, 248), 17, (40, 230, 60), -1)
    hb = lie.ArenaHit(0, 0, 1.0, 0, 0, SW, SH)
    bl = loc.bright_blob(syn, hb)
    _chk(bool(bl) and abs(bl.center[0] - 375) <= 2.0 and abs(bl.center[1] - 248) <= 2.0,
         "白形质心落回 (375,248)（顶部带/底部白线/绿准星都不干扰）",
         ("(%.1f,%.1f) count=%d size=%s" % (bl.center[0], bl.center[1], bl.count, bl.size))
         if bl else "无")
    syn_noline = syn.copy()
    syn_noline[SH - lie.BOTTOM_EXCLUDE:, :] = 90
    b_nl = loc.bright_blob(syn_noline, hb)
    _chk(bool(b_nl) and bool(bl) and abs(b_nl.count - bl.count) <= 2
         and (bl.count_raw - b_nl.count_raw) >= 700,
         "底部 UI 白线只影响 count_raw，不影响 count",
         "count 有/无 = %d/%d，raw 差 %d"
         % (bl.count if bl else -1, b_nl.count if b_nl else -1,
            (bl.count_raw - b_nl.count_raw) if (bl and b_nl) else -1))

    blank = np.full((SH, SW, 3), 90, np.uint8)
    _chk(not lie.ArenaLocator.bright_blob(blank, hb), "无白形时 center=None", "ok")

    class _Loc:
        dir = "."
        locate = staticmethod(lambda frame: hb)
        bright_blob = staticmethod(lie.ArenaLocator.bright_blob)
        bright_count = staticmethod(lie.ArenaLocator.bright_count)

    ss = lie.LieSession(locator=_Loc())
    ss._set(lie.COUNT)
    ss.update(syn)
    seeded = ss.seed
    for _ in range(3):
        ss.update(blank)
        time.sleep(0.06)
    early = ss.white_finished
    for _ in range(7):
        ss.update(blank)
        time.sleep(0.06)
    _chk(seeded is not None and abs(seeded[0] - 375) <= 2.0
         and (not early) and ss.white_finished,
         "white_finished 按秒置位（0.18s 不触发 / 0.6s 触发）",
         "seed=%s 0.18s=%s 0.6s=%s"
         % ("(%.1f,%.1f)" % seeded if seeded else None, early, ss.white_finished))

    gs = os.path.join(ROOT, "logs", "lie_grab_r2", "g0025.png")
    if os.path.exists(gs):
        b3 = lie.ArenaLocator.bright_blob(cv2.imread(gs), lie.ArenaHit(0, 0, 1.0, 0, 0, 750, 500))
        _chk(bool(b3) and abs(b3.center[0] - 375.6) <= 1.5 and abs(b3.center[1] - 248.1) <= 1.5,
             "真抓屏 g0025 质心 = (375.6,248.1)（F20~F41 实测均值）",
             ("(%.1f,%.1f)" % b3.center) if b3 else "无")
    else:
        print("  %s g0025 不在，跳过真抓屏复核" % _WARN)

    print("\n[6] 真抓屏复核（2026-12-03 第二局，有则跑）")
    gd = os.path.join(ROOT, "logs", "lie_grab_r2")
    p0, p1 = os.path.join(gd, "g0120.png"), os.path.join(gd, "g0223.png")
    if not (os.path.exists(p0) and os.path.exists(p1)):
        print("  %s 抓屏目录不在，跳过（不影响其它模式）" % _WARN)
    else:
        rr = lie.align_residual(cv2.imread(p0), cv2.imread(p1))
        bb = lie.residual_blobs(rr.diff)
        _chk(rr.response >= 0.85 and rr.shift <= 2.0, "过零帧对 120/223 仍是亚像素对齐",
             "shift=%.2f resp=%.2f" % (rr.shift, rr.response))
        _chk(len(bb) >= 2, "真数据出残差块（真目标前后两个位置）",
             "%d 块，最大 %d px² @(%d,%d)" % (len(bb), bb[0].area, bb[0].cx, bb[0].cy)
             if bb else "无")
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
def grab(seconds: float, fps: float = 20.0, wait: float = 180.0, fmt: str = "auto") -> int:
    """实时抓屏存无损帧。给 S2 做判据用，不控鼠、不发按键。

    **先等弹窗出现再生效**：轮询按 20Hz 走，`chrome` 一命中就立刻把**那第一帧**
    存成 `g0000.png`，然后才开始计 `seconds` 秒。这样起局时机随便，
    30 秒足够把倒计时 3s + 追踪 18s + 结果 1s 完整收进来，不用再对口号。

    格式按帧率选：**≥40fps 用 BMP**（1.9ms/帧），否则 PNG。
    PNG 编码器太慢（750x500 实测 level1 23ms、level3 40ms），60fps 的预算是 16.7ms，
    同步写 PNG 一定拖垮帧率；BMP 不压缩，1.1MB/帧、1.9ms。

    注意抓屏本身的地板：全屏 2560x1440 要 33.6ms，裁到窗口后 **16.5ms**
    （750x500 / 768x600 / 1372x797 三档完全一样 —— 那是桌面合成的 vsync 地板，
    不是像素数），所以 60fps 是理论上限，实际吞吐 = 16.5ms + 定位 + 写盘。
    """
    from core.window import find_by_keyword, window_rect
    from core.capture import ScreenCapture

    kw = (lie.config.get().get("window") or {}).get("title_keyword") or "北斗"
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("%s 找不到窗口「%s」。先开游戏再跑这条。" % (_FAIL, kw))
        return 1
    wr = window_rect(hwnd)
    cls = _window_class(hwnd)
    print("窗口「%s」 hwnd=%d class=%s%s"
          % (kw, hwnd, cls, ("  %dx%d @(%d,%d)" % (wr[2], wr[3], wr[0], wr[1])) if wr else ""))
    if cls and cls != "MapleStoryClass":
        # 标题含「冒险岛」的资源管理器窗口会顶掉游戏窗口（CabinetWClass），
        # 这时候裁剪区就是第二块屏上的一个文件夹，永远等不到弹窗。
        print("%s 窗口类不是 MapleStoryClass —— 可能找错了（资源管理器标题也含关键字）。"
              % _WARN)

    # 裁到游戏窗口：全屏是 33.6ms，裁完 16.5ms，白赚一倍
    cap = ScreenCapture(fullscreen=True, crop=wr) if wr else ScreenCapture(fullscreen=True)
    loc = lie.ArenaLocator(log=lambda m: print("   " + m))
    if not loc.usable:
        print("%s 模板不可用，无法定位石盘" % _FAIL)
        cap.close()
        return 1

    ext = "bmp" if (fmt == "bmp" or (fmt == "auto" and fps >= 40)) else "png"
    params = [] if ext == "bmp" else [cv2.IMWRITE_PNG_COMPRESSION, 1]
    est_mb = (1.10 if ext == "bmp" else 0.55) * seconds * fps / 1024.0

    out = os.path.join(ROOT, "logs", "lie_grab")
    os.makedirs(out, exist_ok=True)
    for old in os.listdir(out):
        if old.endswith((".png", ".bmp")):
            os.remove(os.path.join(out, old))

    print("等待弹窗出现（最多 %.0fs，20Hz 轮询）……现在可以起局" % wait)
    tw = time.perf_counter()
    polls = 0
    hit = None
    first = None
    while True:
        if time.perf_counter() - tw > wait:
            print("\n%s 等满 %.0fs 没等到弹窗，退出。" % (_FAIL, wait))
            cap.close()
            return 1
        f = cap.grab()
        if f is None:
            time.sleep(0.02)
            continue
        polls += 1
        hit = loc.locate(f)
        if hit is not None and hit.score >= lie.CHROME_HIT:
            # 弹窗淡入那几帧 chrome 分只有 0.6x，位置会偏 2~11px。
            # 丢掉这次粗锁定强制全屏重搜一次，保证 g0000 与后续帧同一几何
            # （否则 --ref 0 时几何对不上，残差里会多出一道边框伪影）。
            loc._last = None
            hit = loc.locate(f)
            if hit is None or hit.score < lie.CHROME_HIT:
                continue
            first = f
            break
        if polls % 40 == 0:
            print("   等待中 %4.1fs   chrome=%s"
                  % (time.perf_counter() - tw,
                     ("%.2f" % hit.score) if hit else "未命中"))
        time.sleep(0.05)

    # **命中第一帧立刻落盘**，别等进循环（否则开局第 1 帧白光就漏了）
    saved = 0
    x, y, w, h = hit.arena()
    cv2.imwrite(os.path.join(out, "g%04d.%s" % (saved, ext)), first[y:y + h, x:x + w], params)
    saved += 1
    print("弹窗出现（chrome=%.2f @%d,%d），开始计 %.0fs，%s/帧 -> logs/lie_grab/"
          % (hit.score, hit.chrome_x, hit.chrome_y, seconds, ext.upper()))

    t0 = time.perf_counter()
    interval = 1.0 / max(1.0, fps)
    next_t = time.perf_counter()
    n = 0
    t_report = t0
    while True:
        el = time.perf_counter() - t0
        if el >= seconds:
            break
        f = cap.grab()
        if f is not None:
            n += 1
            hh = loc.locate(f)
            if hh is not None and hh.score >= lie.CHROME_HIT:
                ax, ay, aw, ah = hh.arena()
                cv2.imwrite(os.path.join(out, "g%04d.%s" % (saved, ext)),
                            f[ay:ay + ah, ax:ax + aw], params)
                saved += 1
        now = time.perf_counter()
        if now - t_report >= 1.0:
            print("   %4.1f/%.0fs  存 %d 张  实得 %.0f fps"
                  % (now - t0, seconds, saved, n / max(0.01, now - t0)))
            t_report = now
        next_t += interval
        d = next_t - time.perf_counter()
        if d > 0:
            time.sleep(d)
        else:
            next_t = time.perf_counter()     # 落后了就别追，直接从当下重新排

    cap.close()
    el = time.perf_counter() - t0
    print("\n共 %.1fs，抓 %d 帧，存 %d 张 750x500 无损 %s（实得 %.1f fps，约 %.2f GB）"
          % (el, n, saved, ext.upper(), saved / max(0.01, el),
             saved * (1.10 if ext == "bmp" else 0.55) / 1024.0))
    if saved == 0:
        print("%s 一张都没存到 —— 弹窗开了但马上关了，或者模板与画面不同尺。" % _FAIL)
        return 1

    _chk(saved >= max(20, fps * 5), "有效帧 ≥5 秒的量", "%d 张" % saved)
    print("\n下一步：python tools/probe_lie.py --loopdiff --span 0 --top 5")
    return _summary("实时取样")


# ---------------------------------------------------------------- 过零帧对定位
def loopdiff(directory: str, ref: int = 0, span: int = 120,
             resp: float = lie.LOOP_RESP_MIN, shift: float = lie.LOOP_SHIFT_MAX,
             top: int = 3, save: bool = True) -> int:
    """在已存的抓屏目录里找"背景自己转回原位"的帧对，输出残差块。

    默认 span=120 覆盖 1 个摆动周期（实测 103 帧）；span=0 扫完整个目录。
    """
    if not os.path.isdir(directory):
        print("%s 目录不存在: %s" % (_FAIL, directory))
        return 1
    files = sorted(f for f in os.listdir(directory) if f.lower().endswith((".png", ".bmp")))
    if len(files) < 2:
        print("%s 目录里 PNG 不足: %d 张" % (_FAIL, len(files)))
        return 1

    start = max(0, min(ref, len(files) - 1))
    stop = len(files) if span <= 0 else min(len(files), start + 1 + span)
    print("目录 %s  共 %d 张" % (directory, len(files)))
    print("参考帧 %s（第 %d/%d 张），扫 %d 帧"
          % (files[start], start + 1, len(files), stop - start - 1))

    ref0 = cv2.imread(os.path.join(directory, files[start]), cv2.IMREAD_GRAYSCALE)
    if ref0 is None:
        print("%s 参考帧读不出来" % _FAIL)
        return 1
    lit = int((ref0[:ref0.shape[0] - lie.BOTTOM_EXCLUDE] > 210).sum())
    if lit > lie.BRIGHT_HIT:
        print("%s 参考帧还在倒计时段（亮像素 %d > %d），真身是实心白块，"
              "跟追踪段相减会得到中心那个大白斑而不是目标。建议 --ref 往后挪 40~60 帧。"
              % (_WARN, lit, lie.BRIGHT_HIT))

    t0 = time.perf_counter()
    frames = []
    for k in range(start, stop):
        g = cv2.imread(os.path.join(directory, files[k]), cv2.IMREAD_GRAYSCALE)
        if g is not None:
            frames.append(g)
    if len(frames) < 2:
        print("%s 载入失败" % _FAIL)
        return 1
    load_ms = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    pairs = lie.find_loop_pairs(frames, ref_idx=0, span=0,
                                resp_min=resp, shift_max=shift)
    scan_ms = (time.perf_counter() - t1) * 1000
    print("载入 %.1fms / 相位相关扫 %d 对 %.1fms（%.1f ms/对）"
          % (load_ms, len(frames) - 1, scan_ms,
             scan_ms / max(1, len(frames) - 1)))
    print("合格帧对（响应 ≥%.2f 且 净位移 ≤%.2fpx）: %d 个"
          % (resp, shift, len(pairs)))
    if not pairs:
        print("\n%s 没找到过零帧对。可能原因：span 太短、背景没动、或者抓屏里没有弹窗。"
              % _WARN)
        print("   试 `--span 0` 扫全目录，或 `--shift 4` 放宽净位移上限。")
        return 1

    print("\n   帧序   净位移   响应     dx       dy")
    for p in pairs[:15]:
        print("  %4d  %7.2f  %.2f  %+7.2f %+7.2f   %s"
              % (start + p.idx, p.shift, p.response, p.dx, p.dy, files[start + p.idx]))
    if len(pairs) > 15:
        print("  …… 另有 %d 个" % (len(pairs) - 15))

    outdir = os.path.join(ROOT, "logs", "lie_loopdiff")
    if save:
        os.makedirs(outdir, exist_ok=True)
    ref_bgr = cv2.imread(os.path.join(directory, files[start]), cv2.IMREAD_COLOR)
    print("\n前 %d 个帧对的残差块：" % min(top, len(pairs)))
    for p in pairs[:min(top, len(pairs))]:
        fp = os.path.join(directory, files[start + p.idx])
        img_bgr = cv2.imread(fp, cv2.IMREAD_COLOR)
        if img_bgr is None:
            continue
        r = lie.align_residual(ref_bgr, img_bgr)
        blobs = lie.residual_blobs(r.diff)
        print("\n  %s vs %s   净位移 %.2fpx  响应 %.2f  残差 mean %.2f"
              % (files[start], files[start + p.idx], r.shift, r.response, r.diff.mean()))
        if not blobs:
            print("    无块（低于 %d px²）" % lie.BLOB_MIN_AREA)
        for b in blobs[:6]:
            print("    %5d px²  @(%3d,%3d)  %dx%d"
                  % (b.area, b.cx, b.cy, b.w, b.h))
        if save:
            v = np.clip(r.diff * 8, 0, 255).astype(np.uint8)
            dst = os.path.join(outdir, "%s_vs_%s.png"
                               % (os.path.splitext(files[start])[0],
                                  os.path.splitext(files[start + p.idx])[0]))
            cv2.imwrite(dst, v)
            print("    残差图 -> %s" % os.path.relpath(dst, ROOT))

    _chk(len(pairs) >= 1, "至少找到 1 个过零帧对", "%d 个" % len(pairs))
    return _summary("过零帧对定位")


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
    ap.add_argument("--grab", type=float, metavar="SEC", help="实时抓屏 SEC 秒存无损帧（先等弹窗）")
    ap.add_argument("--fps", type=float, default=20.0, help="抓屏频率")
    ap.add_argument("--wait", type=float, default=180.0, help="--grab 等弹窗的最长秒数")
    ap.add_argument("--fmt", choices=("auto", "png", "bmp"), default="auto",
                    help="--grab 存盘格式，auto = fps≥40 用 bmp（png 编码太慢，拖垮帧率）")
    ap.add_argument("--loopdiff", nargs="?", const="", metavar="DIR",
                    help="对已存抓屏目录找过零帧对（默认 logs/lie_grab）")
    ap.add_argument("--ref", type=int, default=0, help="--loopdiff 参考帧序号")
    ap.add_argument("--span", type=int, default=120,
                    help="--loopdiff 扫描帧数，0=扫全目录（默认 120 ≈ 1 个摆动周期）")
    ap.add_argument("--resp", type=float, default=lie.LOOP_RESP_MIN,
                    help="--loopdiff 相位相关响应下限")
    ap.add_argument("--shift", type=float, default=lie.LOOP_SHIFT_MAX,
                    help="--loopdiff 净位移上限（px）")
    ap.add_argument("--top", type=int, default=3, help="--loopdiff 输出前几个帧对的残差块")
    ap.add_argument("--no-save", action="store_true", help="--loopdiff 不写残差图")
    ap.add_argument("--live", nargs="?", const=0.0, type=float, metavar="SEC",
                    help="实时阶段机（SEC 秒后自动停，不给则一直跑）")
    a = ap.parse_args()
    # `config.get()` 不会自己读盘（只有 `load()` 之后才是 config.json 的值），
    # 探针以前没调，拿到的一直是 DEFAULTS —— title_keyword 是写死的「冒险岛」，
    # 于是 find_by_keyword 命中了「冒险岛资源」那个资源管理器窗口。
    lie.config.load()
    if a.video:
        return video(a.video, a.step)
    if a.grab:
        return grab(a.grab, a.fps, a.wait, a.fmt)
    if a.loopdiff is not None:
        d = a.loopdiff or os.path.join(ROOT, "logs", "lie_grab")
        return loopdiff(d, a.ref, a.span, a.resp, a.shift, a.top, not a.no_save)
    if a.live is not None:
        return live(a.live)
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
