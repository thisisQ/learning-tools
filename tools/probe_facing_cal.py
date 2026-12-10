# -*- coding: utf-8 -*-
"""朝向模板标定（02 §4.2 文档外补丁，2026-12-10）。

## 为什么要重裁

旧的 `facing_left_100.png / facing_right_100.png` 是随手从画面上抠下来的，结果：
- 左模板裁成了**左右对称的正脸**（两颗眼珠）→ 朝左朝右都拿 **1.000**，方向信息为零；
- 左右尺寸还不一样（35x20 vs 34x24），分数天然不可比；
- 于是 `arbitrate()` 每帧都以 conf=1.00 投 `left`，按键/`vx`/保持三条兜底全被压死，
  实战表现「怪在背面也照左挥」。

这个工具**不靠抠图**，靠固定几何：以名字牌框为锚点，按固定偏移和固定尺寸裁一块
「头 + 武器/披风伸出侧」的区域。左右两次只差人物朝向，尺寸、偏移、背景比例完全一致，
分数才可比、才谈得上方向信息。

## 用法

    python tools/probe_facing_cal.py --side left      # 角色朝左站定后跑
    python tools/probe_facing_cal.py --side right     # 角色朝右站定后跑
    python tools/probe_facing_cal.py --both           # 依次两次，中间会停下来等你转身

**背景越干净越好**（天空、纯色墙）：左右两张模板会共享一大片完全相同的背景，
CCOEFF 的分辨率会被稀释 —— 站在花草/木堆前面时正反向分数容易贴在一起。

写盘位置 `assets/templates/facing/facing_{left,right}_cal.png`，
预览图在 `logs/facing_cal_{side}_preview.png`（放大 4 倍 + 红框标出裁剪区）。
两次都裁完会自动打印 2x2 交叉评分矩阵 —— 那张表才是「模板到底有没有方向信息」的判据。

`--no-write` 只出预览不落盘；`--selftest` 不抓屏，验几何与判据。
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.capture import ScreenCapture                        # noqa: E402
from core.config import load                                 # noqa: E402
from core.mainview import MainViewDetector, _match_template   # noqa: E402
from core.window import find_by_keyword                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "logs")
TPL_DIR = os.path.join(ROOT, "assets", "templates", "facing")

# 裁窗几何（相对**身体框** (bx, by, bw, bh)，不是名字牌框）：
#   名字牌框的 y 是**脚底**（MODE_PLATE：feet = nametag.y，身体框 = (cx-w/2, feet-char_h, w, char_h)），
#   按名字牌 y 往下裁会裁到脚底下方的地面 —— 这里必须用 res.player_bbox。
#   横向必须比身体宽得多：身体只有 38px，而双手武器/披风能伸到中心左右各 50px 外，
#   那些**才是唯一带方向的像素**（2026-12-10 实测：44 宽只框到躯干，武器全在框外）。
#   纵向从头顶开始取 ch 行，一直包到脚底（武器常垂到脚踝高度）。
CAL_CW = 112
CAL_CH = 56
CAL_DY = 0


def crop_rect(box, cw: int = CAL_CW, ch: int = CAL_CH, dy: int = CAL_DY,
              shape=None):
    """**身体框** → 固定尺寸裁剪矩形 (x, y, w, h)，越界就整体平移回画面内。"""
    bx, by, bw, bh = [int(v) for v in box[:4]]
    cx = bx + bw // 2
    x = cx - cw // 2
    y = by + dy
    if shape is not None:
        H, W = int(shape[0]), int(shape[1])
        if W >= cw:
            x = max(0, min(x, W - cw))
        else:
            x = 0
            cw = W
        if H >= ch:
            y = max(0, min(y, H - ch))
        else:
            y = 0
            ch = H
    return int(x), int(y), int(cw), int(ch)


def score_in(tpl, gray, rect):
    """在 rect 外扩 8px 的搜索窗里求模板最大 CCOEFF 分（与 visual_scores 同口径）。"""
    x, y, w, h = rect
    H, W = gray.shape[:2]
    pad = 8
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    roi = gray[y0:y1, x0:x1]
    if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
        return None
    r = _match_template(roi, tpl)
    _mn, mx, _ml, _loc = cv2.minMaxLoc(r)
    return float(mx) if np.isfinite(mx) else None


def verdict(own, cross, trap_score: float = 0.995, gap: float = 0.15) -> str:
    """模板有没有方向信息。own=自己朝向的分，cross=反朝向的分。"""
    if own is None or cross is None:
        return "样本不足，无法判定"
    if own >= trap_score and cross >= own - gap:
        return "通吃：反向也 %.2f（差 %.2f），这张模板对朝向不敏感，别用" % (cross, own - cross)
    if own - cross < 0.05:
        return "区分度太低（差 %.2f < 0.05），实用上限不高" % (own - cross)
    return "可用（正向 %.2f / 反向 %.2f，差 %.2f）" % (own, cross, own - cross)


def _write(path: str, img: np.ndarray) -> None:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("编码失败: %s" % path)
    buf.tofile(path)


def _sharpness(gray: np.ndarray) -> float:
    # Laplacian 不收 float32 源 + CV_64F 目标（OpenCV 5 直接抛 -213），先落回 uint8
    g = gray if gray.dtype == np.uint8 else np.clip(gray, 0, 255).astype(np.uint8)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def capture_side(side: str, cfg: dict, hw: int, det: MainViewDetector,
                 cap: ScreenCapture, frames: int = 12, wait: float = 3.0,
                 preview: bool = True, geo=(CAL_CW, CAL_CH, CAL_DY)) -> dict:
    """抓一批帧 → 选最清晰的一帧 → 按固定几何裁窗 → 存模板 + 预览。

    只接受「本帧认出人、且名字牌框连续 3 帧稳定（±3px）」的帧，
    避免人物还在走的时候裁到半截。
    """
    print("    %d 秒后开始抓帧，请让角色**站定**（不要走动）..." % int(wait), flush=True)
    t_end = time.time() + max(0.0, wait)
    while time.time() < t_end:
        time.sleep(0.05)

    best = None
    stable = []
    t0 = time.time()
    while len(stable) < frames and time.time() - t0 < 8.0:
        f = cap.grab()
        if f is None:
            time.sleep(0.02)
            continue
        res = det.detect(f)
        if not res.player_found or not res.nametag_box:
            stable.clear()
            continue
        box = tuple(int(v) for v in res.nametag_box)
        body = tuple(int(v) for v in (res.player_bbox or (0, 0, 0, 0)))
        if stable and max(abs(box[0] - stable[-1][1][0]),
                          abs(box[1] - stable[-1][1][1])) > 3:
            stable.clear()
        stable.append((f, box, res))
        if len(stable) >= 3:
            gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
            sh = _sharpness(gray)
            if best is None or sh > best["sharp"]:
                best = {"frame": f, "box": box, "body": body,
                        "gray": gray, "sharp": sh}

    if best is None:
        raise RuntimeError("8 秒内没抓到「认出人且名字牌稳定」的帧 —— "
                           "人物可能还在走动，或名字牌没认出来")

    rect = crop_rect(best["body"], cw=geo[0], ch=geo[1], dy=geo[2],
                     shape=best["frame"].shape[:2])
    x, y, w, h = rect
    tpl = best["gray"][y:y + h, x:x + w].copy()
    if tpl.size == 0:
        raise RuntimeError("裁剪区为空：rect=%s 画面=%s" % (rect, best["frame"].shape))

    os.makedirs(LOGS, exist_ok=True)
    src_path = os.path.join(LOGS, "facing_cal_%s_frame.png" % side)
    _write(src_path, best["frame"])

    if preview:
        vis = best["frame"].copy()
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 0, 255), 1)
        big = cv2.resize(vis, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        cv2.rectangle(big, (x * 4, y * 4), ((x + w) * 4, (y + h) * 4), (0, 0, 255), 2)
        _write(os.path.join(LOGS, "facing_cal_%s_preview.png" % side), big)

    print("    nametag=%s 身体框=%s rect=%s 清晰度 %.0f"
          % (best["box"], best["body"], rect, best["sharp"]), flush=True)
    return {"side": side, "tpl": tpl, "rect": rect, "frame": best["frame"],
            "gray": best["gray"], "src_path": src_path}


def _load_gray(path: str):
    """读灰度（走 imread_any：支持中文路径，且文件不存在时静默返回 None，
    不像 cv2.imread 那样先吐一堆 findDecoder 警告）。"""
    from core.mainview import imread_any
    img = imread_any(path)
    if img is None:
        return None
    if img.ndim == 3:
        img = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
    return np.asarray(img, dtype=np.float32)


def matrix(cfg_facing_trap: float = 0.995, geo=(CAL_CW, CAL_CH, CAL_DY)) -> int:
    """两个方向都裁过之后，打印 2x2 交叉评分矩阵。返回失败条数。"""
    fl = _load_gray(os.path.join(LOGS, "facing_cal_left_frame.png"))
    fr = _load_gray(os.path.join(LOGS, "facing_cal_right_frame.png"))
    tl = _load_gray(os.path.join(TPL_DIR, "facing_left_cal.png"))
    tr = _load_gray(os.path.join(TPL_DIR, "facing_right_cal.png"))
    if fl is None or fr is None or tl is None or tr is None:
        print("\n（两个方向都裁完才能出交叉矩阵）")
        return 0

    det = MainViewDetector(load(), key_reader=lambda: None)
    out = {}
    for side, frame in (("left", fl), ("right", fr)):
        res = det.detect(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
        if not res.player_found or not res.player_bbox:
            print("\n[矩阵] %s 帧重跑没认出人，跳过" % side)
            return 1
        rect = crop_rect(res.player_bbox, cw=geo[0], ch=geo[1], dy=geo[2],
                         shape=frame.shape[:2])
        out[side] = {
            "left": score_in(tl, frame, rect),
            "right": score_in(tr, frame, rect),
        }

    print("\n" + "=" * 66)
    print("交叉评分矩阵（行=画面实际朝向，列=模板）")
    print("%-10s %10s %10s" % ("", "左模板", "右模板"))
    for side in ("left", "right"):
        print("%-10s %10.3f %10.3f"
              % ("朝" + ("左" if side == "left" else "右"),
                 out[side]["left"] or -1, out[side]["right"] or -1))
    print("\n对角线（同向）应该明显高过反对角线（反向）：")
    bad = 0
    for side, tpl_key in (("left", "left"), ("right", "right")):
        other = "right" if side == "left" else "left"
        own, cross = out[side][tpl_key], out[side][other]
        v = verdict(own, cross, cfg_facing_trap)
        print("  %s模板：%s" % ("左" if side == "left" else "右", v))
        if not v.startswith("可用"):
            bad += 1
    print("=" * 66)
    return bad


def selftest() -> int:
    fails = []

    def ck(ok, msg, extra=""):
        print(("  [ok] " if ok else "  [FAIL] ") + msg + ("  " + str(extra) if extra else ""))
        if not ok:
            fails.append(msg)

    print("[1] crop_rect 几何（入参是**身体框**，不是名字牌框）")
    r = crop_rect((100, 200, 36, 20))
    ck(r[2] == CAL_CW and r[3] == CAL_CH, "尺寸固定为 %dx%d" % (CAL_CW, CAL_CH), r)
    ck(r[0] + CAL_CW // 2 == 100 + 18, "以身体中心为轴", r)
    ck(r[1] == 200 + CAL_DY, "从身体顶（头顶）开始，dy=%d" % CAL_DY, r)

    print("[2] crop_rect 越界平移（不能裁出画面外）")
    H, W = 768, 1366
    for box in ((2, 2, 36, 20), (1340, 700, 36, 20), (1360, 760, 36, 20)):
        x, y, w, h = crop_rect(box, shape=(H, W))
        ck(x >= 0 and y >= 0 and x + w <= W and y + h <= H and (w, h) == (CAL_CW, CAL_CH),
           "box=%s → 完整落在画面内" % (box,), (x, y, w, h))

    print("[3] 判据：真模板 vs 通吃模板")
    ck(verdict(0.92, 0.41).startswith("可用"), "正向 0.92 / 反向 0.41 → 可用")
    ck("通吃" in verdict(1.000, 0.98), "1.000 / 0.98 → 判通吃（旧左模板的行为）")
    ck("区分度太低" in verdict(0.90, 0.88), "0.90 / 0.88 → 区分度太低")
    ck(verdict(None, 0.5).startswith("样本不足"), "缺一侧 → 样本不足")

    print("[4] score_in：同向高分、反向低分")
    rng = np.random.default_rng(3)
    base = rng.integers(30, 200, (90, 90)).astype(np.float32)
    patch_l = base[20:58, 10:54].copy()            # 44x38，天然当「左向」样本
    frame = np.full((200, 200), 120, np.float32)
    frame[40:130, 40:130] = base
    frame[:, :40] = 120
    rect = (10 + 40 - 8, 20 + 40 - 8, 44, 38)      # 大致覆盖 patch_l（±8 搜索窗内）
    s_own = score_in(patch_l, frame, rect)
    s_cross = score_in(np.random.default_rng(9).integers(30, 200, (38, 44)).astype(np.float32),
                       frame, rect)
    ck(s_own is not None and s_own > 0.95, "同向模板在原帧上接近满分", s_own)
    ck(s_cross is not None and s_own - s_cross > 0.3, "无关模板明显低", (s_own, s_cross))

    print("\n" + ("全部通过" if not fails else "失败 %d 条" % len(fails)))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="朝向模板固定几何标定")
    ap.add_argument("--side", choices=["left", "right"], default="left")
    ap.add_argument("--both", action="store_true", help="依次裁左右，中间停 5 秒等你转身")
    ap.add_argument("--frames", type=int, default=12, help="稳定后抓多少帧（取最清晰的一张）")
    ap.add_argument("--wait", type=float, default=3.0, help="开始前的等待秒数")
    ap.add_argument("--cw", type=int, default=CAL_CW, help="裁剪宽（要盖住武器伸出侧）")
    ap.add_argument("--ch", type=int, default=CAL_CH, help="裁剪高（头顶到脚底）")
    ap.add_argument("--dy", type=int, default=CAL_DY, help="相对身体顶的纵向偏移")
    ap.add_argument("--no-write", action="store_true", help="只出预览，不写模板")
    ap.add_argument("--matrix", action="store_true", help="只打印已有模板的交叉矩阵")
    ap.add_argument("--selftest", action="store_true", help="不抓屏，验几何与判据")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    geo = (a.cw, a.ch, a.dy)
    if a.matrix:
        return 1 if matrix(geo=geo) else 0

    cfg = load()
    kw = (cfg.get("window") or {}).get("title_keyword", "冒险岛")
    hw = find_by_keyword(kw)
    if not hw:
        print("找不到窗口（title_keyword=%r）—— 游戏没开或标题不含关键字" % kw)
        return 2
    print("窗口 hwnd=0x%X  关键字=%r" % (hw, kw), flush=True)

    crop = (cfg.get("capture") or {}).get("crop")
    cap = ScreenCapture(hw, crop=tuple(crop) if crop else None)
    det = MainViewDetector(cfg, key_reader=lambda: None, hwnd=hw)
    print("人物：%s" % det.info(), flush=True)

    print("提示：站在背景干净处（天空/纯色墙）标定，方向特征更容易分开", flush=True)
    sides = ["left", "right"] if a.both else [a.side]
    got = {}
    try:
        for i, side in enumerate(sides):
            print("\n===== %s =====" % ("朝左" if side == "left" else "朝右"), flush=True)
            if i > 0:
                print("   5 秒内把角色转向%s（按一下方向键即可）..." %
                      ("右" if side == "right" else "左"), flush=True)
                time.sleep(5.0)
            r = capture_side(side, cfg, hw, det, cap, a.frames, a.wait, geo=geo)
            got[side] = r
            tpl = r["tpl"]
            print("    模板 %dx%d  std=%.1f（太低说明裁到了纯色区域）"
                  % (tpl.shape[1], tpl.shape[0], float(tpl.std())), flush=True)
            if not a.no_write:
                os.makedirs(TPL_DIR, exist_ok=True)
                p = os.path.join(TPL_DIR, "facing_%s_cal.png" % side)
                _write(p, tpl.astype(np.uint8))
                print("    已写入 %s" % p, flush=True)
    finally:
        try:
            cap.close()
        except Exception:
            pass

    if len(got) == 1:
        side = list(got)[0]
        r = got[side]
        own = score_in(r["tpl"], r["gray"], r["rect"])
        print("\n本侧自评分 %.3f（接近 1.0 是正常的：模板就是从这帧裁的）" % (own or -1))
        print("把角色转向另一边再跑一次，才能看出有没有方向信息。")
    print("\n裁剪几何 cw=%d ch=%d dy=%d（不一致会用不同几何重裁，矩阵就不可比）"
          % geo)
    bad = matrix(geo=geo)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
