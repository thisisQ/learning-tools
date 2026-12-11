# -*- coding: utf-8 -*-
"""录像：YOLO 有没有把玩家自己检成怪（只读，不碰键、不切前台）。

和 `_tmp_fit_check.py` 的单帧抽查不同，这个按时间连续录：每帧同时跑
人物识别 + YOLO，算每个检测框与玩家框的 IoU、以及检测框中心到玩家坐标
的距离，**只要越线就把整帧和玩家区域放大图落到磁盘**，事后可以直接看图
定案，不用猜。

判据（任一命中即留证）：
  · IoU(检测框, 玩家框) >= iou_thr     默认 0.35（比线上统计的 0.5 更松，
    宁可多留几张也别漏掉擦边的）
  · 检测框中心到玩家坐标 <= near_px    默认 28px（贴脸真怪也会进来，留证
    之后再靠图区分：真是人形 or 真是怪）

用法：
  python tools/probe_selfmob.py                     # 录 60 秒
  python tools/probe_selfmob.py --sec 90 --fps 8
  python tools/probe_selfmob.py --iou 0.5 --near 20 --out logs/_selfrec
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

import core.config as C

C.load()
from core.capture import ScreenCapture          # noqa: E402
from core.mainview import MainViewDetector      # noqa: E402
from core.matcher import _iou                   # noqa: E402
from core.window import client_rect, find_by_keyword  # noqa: E402
from core.yolo_matcher import YoloMatcher       # noqa: E402


def _iou_of(a, b) -> float:
    try:
        return float(_iou(a, b))
    except Exception:
        return 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sec", type=float, default=60.0)
    ap.add_argument("--fps", type=float, default=6.0)
    ap.add_argument("--iou", type=float, default=0.35)
    ap.add_argument("--near", type=float, default=28.0)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--out", default="logs/_selfrec")
    ap.add_argument("--zoom", type=float, default=2.6)
    a = ap.parse_args()

    cfg = C.get()
    kw = ((cfg.get("window") or {}).get("title_keyword") or "冒险岛")
    hwnd = find_by_keyword(kw)
    if not hwnd:
        print("找不到游戏窗口（关键字 %s）" % kw)
        return 2
    print("窗口 %s hwnd=%s 客户区=%s" % (kw, hwnd, client_rect(hwnd)))

    cap = ScreenCapture(hwnd)
    mv = MainViewDetector(cfg, hwnd=hwnd)
    ym = YoloMatcher(cfg)
    ym.conf = float(a.conf)
    os.makedirs(a.out, exist_ok=True)

    stat = {"frames": 0, "found": 0, "dets": 0, "hits": 0, "max_iou": 0.0,
            "max_score_hit": 0.0, "near_only": 0, "names": {}, "events": []}
    t_end = time.perf_counter() + float(a.sec)
    t_next = time.perf_counter()
    tick = time.perf_counter()
    idx = 0

    while time.perf_counter() < t_end:
        t_next += 1.0 / max(1.0, a.fps)
        frame = cap.grab()
        if frame is None:
            time.sleep(0.05)
            continue
        res = mv.detect(frame)
        dr = ym.detect(frame, mob_ids=None)
        pb = getattr(res, "player_bbox", None)
        px = getattr(res, "player_pos", None)
        stat["frames"] += 1
        stat["found"] += 1 if getattr(res, "player_found", False) else 0
        stat["dets"] += len(dr.detections)

        flagged, best_iou, best_info = [], 0.0, None
        for d in dr.detections:
            x, y, w, h = d.box
            iou = _iou_of(d.box, pb) if pb else 0.0
            best_iou = max(best_iou, iou)
            dist = None
            if px:
                cx, cy = x + w / 2.0, y + h / 2.0
                dist = ((cx - float(px[0])) ** 2 + (cy - float(px[1])) ** 2) ** 0.5
            hit_iou = bool(pb) and iou >= float(a.iou)
            hit_near = dist is not None and dist <= float(a.near)
            if hit_iou or hit_near:
                flagged.append((d, iou, dist, hit_iou))
                if hit_iou and (best_info is None or iou > best_info[1]):
                    best_info = (d, iou, dist)

        if flagged:
            idx += 1
            vis = frame.copy()
            if pb:
                x, y, w, h = pb
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(vis, "PLAYER", (x, max(12, y - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 1, cv2.LINE_AA)
            for d, iou, dist, hit_iou in flagged:
                x, y, w, h = d.box
                col = (255, 0, 255) if hit_iou else (0, 165, 255)
                cv2.rectangle(vis, (x, y), (x + w, y + h), col, 3 if hit_iou else 2)
                tag = "%s %.2f IoU%.2f d%s" % (
                    d.name, d.score, iou, "-" if dist is None else "%.0f" % dist)
                cv2.putText(vis, tag, (x, max(12, y - 4)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
            stem = os.path.join(a.out, "hit_%03d" % idx)
            cv2.imwrite(stem + ".png", vis)
            if pb:
                x, y, w, h = pb
                cx, cy = x + w / 2.0, y + h / 2.0
                half = max(90.0, 1.6 * max(w, h))
                x0, x1 = int(max(0, cx - half)), int(min(vis.shape[1], cx + half))
                y0, y1 = int(max(0, cy - half)), int(min(vis.shape[0], cy + half))
                crop = vis[y0:y1, x0:x1]
                if crop.size:
                    cv2.imwrite(stem + "_zoom.png",
                                cv2.resize(crop, None, fx=float(a.zoom), fy=float(a.zoom),
                                           interpolation=cv2.INTER_NEAREST))
            for d, iou, dist, hit_iou in flagged:
                if hit_iou:
                    stat["hits"] += 1
                    stat["max_score_hit"] = max(stat["max_score_hit"], float(d.score))
                    stat["names"][d.name] = stat["names"].get(d.name, 0) + 1
                else:
                    stat["near_only"] += 1
                stat["events"].append(
                    (time.strftime("%H:%M:%S"), d.name, round(float(d.score), 3),
                     round(iou, 2), "-" if dist is None else round(dist, 1),
                     "IoU" if hit_iou else "近"))
            print("  [留证 %d] 检测%d 人%s 命中%d（最大IoU%.2f）%s"
                  % (idx, len(dr.detections),
                     "OK" if getattr(res, "player_found", False) else "未找到",
                     len(flagged), best_iou,
                     " ".join("%s%s%.2f" % (d.name, "I" if hi else "d", sc)
                              for d, _i, _dd, hi in flagged[:3]
                              for sc in [float(d.score)])))
        stat["max_iou"] = max(stat["max_iou"], best_iou)

        if time.perf_counter() - tick >= 2.0:
            tick = time.perf_counter()
            print("  ... %.1fs/%ss 帧%d 人%s 检测%.1f/批 自身IoU≥%.2f %d次"
                  % (a.sec - (t_end - time.perf_counter()), int(a.sec), stat["frames"],
                     "%d%%" % (100 * stat["found"] // max(1, stat["frames"])),
                     stat["dets"] / max(1, stat["frames"]), a.iou, stat["hits"]))
        rest = t_next - time.perf_counter()
        if rest > 0:
            time.sleep(rest)

    dur = a.sec
    print("\n===== 汇总（%.0fs，%d 帧，%.1f fps）=====" % (dur, stat["frames"],
                                                       stat["frames"] / max(0.01, dur)))
    print("人物识别 %d/%d（%d%%） 每批检测 %.1f 只"
          % (stat["found"], stat["frames"],
             100 * stat["found"] // max(1, stat["frames"]),
             stat["dets"] / max(1, stat["frames"])))
    print("与玩家框 IoU≥%.2f 的检测 %d 次（涉及类别 %s，最高分 %.3f）；最大 IoU %.2f"
          % (a.iou, stat["hits"], stat["names"] or "无", stat["max_score_hit"], stat["max_iou"]))
    print("仅「贴近玩家坐标」留证 %d 次（≤%.0fpx，可能是真怪贴脸）"
          % (stat["near_only"], a.near))
    if stat["events"]:
        print("事件明细：")
        for e in stat["events"][:40]:
            print("   %s %s score=%.3f IoU=%s dist=%s [%s]" % e)
    print("留证图目录：%s（hit_NNN.png 全屏，hit_NNN_zoom.png 玩家区放大）" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
