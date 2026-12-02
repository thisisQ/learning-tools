# -*- coding: utf-8 -*-
"""03 §4 粗精双级匹配验证 —— 只读，不发任何按键。

    python tools/probe_detect.py                      # 实时抓屏跑一帧
    python tools/probe_detect.py --image logs/x.png    # 用已有截图
    python tools/probe_detect.py --only 210100,100101  # 只扫指定 MobID
    python tools/probe_detect.py --loop 20             # 连跑 20 帧看耗时分布
    python tools/probe_detect.py --no-exclude          # 关掉 UI 排除掩膜对比
    python tools/probe_detect.py --gate 0.30 --fine 0.60  # 临时改阈值试，不动 config.json

开头会跑 4 条断言（排除掩膜 / 亚像素 / 平坦退化），失败直接退出。

和 probe_mobs.py 的分工：那个是「单模板裸匹配」的调试器，用来问「这张模板在画面上
打多少分」；这个是产品链路的入口（core/matcher.py），问的是「这一帧有几只怪、在哪」。
"""

from __future__ import annotations

import os
import statistics as st
import sys
import time
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from core.config import load, LOGS
from core.matcher import Matcher


def imread_any(path: str) -> Optional[np.ndarray]:
    try:
        buf = np.fromfile(path, dtype=np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    except Exception:
        return None


def grab_live(cfg: dict) -> Optional[np.ndarray]:
    from core.capture import ScreenCapture
    from core.window import find_by_keyword

    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        return None
    crop = cfg["capture"].get("crop")
    cap = ScreenCapture(hw, crop=tuple(crop) if crop else None)
    frame = None
    for _ in range(4):
        frame = cap.grab()
        if frame is not None:
            break
        time.sleep(0.05)
    cap.close()
    if frame is None:
        print("抓帧失败：游戏窗口最小化了？把它恢复正常大小再跑。")
    return frame


def draw(frame: np.ndarray, dets: List) -> np.ndarray:
    vis = frame.copy()
    for d in dets:
        x, y, w, h = d.box
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 255, 255), 2)
        cv2.drawMarker(vis, d.anchor, (0, 0, 255), cv2.MARKER_CROSS, 9, 1)
        # 亚像素中心：画个绿点，肉眼能看出它和整数框中心偏了没有
        cv2.circle(vis, (int(round(d.cx)), int(round(d.cy))), 2, (0, 255, 0), -1)
        cv2.putText(vis, "%s %.3f" % (d.name, d.score), (x, max(12, y - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    return vis


def selftest(m: Matcher) -> int:
    """两条便宜的自检断言：排除掩膜、亚像素拟合。返回失败条数。"""
    fails = 0

    # 1) 03 §4.1 排除掩膜：小地图区必须为 0，画面主体必须为 1
    #    范围从配置读，不写死 —— 写死的话改了 exclude_rects 这条断言就成了假阳性。
    H, W = 200, 300
    ex = m._exclude_mask(H, W)
    r0 = m.exclude_rects[0]
    ui = ex[:int(H * (r0[3] - 0.01)), :int(W * (r0[2] - 0.01))]
    body = ex[int(H * 0.45):int(H * 0.85), int(W * 0.40):int(W * 0.85)]
    if ui.size and int(ui.max()) == 0:
        print("  ✓ 排除掩膜：小地图区已置零")
    else:
        print("  ✗ 排除掩膜：小地图区没被置零"); fails += 1
    if body.size and int(body.min()) == 1:
        print("  ✓ 排除掩膜：画面主体保留")
    else:
        print("  ✗ 排除掩膜：画面主体被误置零"); fails += 1

    # 2) 亚像素：合成抛物面，真峰在 (10.3, 9.7)，整数峰在 (10, 10)
    res = np.zeros((21, 21), np.float32)
    yy, xx = np.mgrid[0:21, 0:21]
    res[:, :] = -((xx - 10.3) ** 2).astype(np.float32) - ((yy - 9.7) ** 2).astype(np.float32)
    dx, dy = Matcher._subpix(res, 10, 10)
    ok = abs(dx - 0.3) <= 0.02 and abs(dy + 0.3) <= 0.02
    print("  %s 亚像素：期望 (+0.30,-0.30) 实测 (%+.2f,%+.2f)" % (
        "✓" if ok else "✗", dx, dy))
    fails += 0 if ok else 1

    # 3) 平坦响应（分母趋零）必须退化到整数峰，不能蹦出随机偏移
    flat = np.ones((21, 21), np.float32)
    dx, dy = Matcher._subpix(flat, 10, 10)
    ok = dx == 0.0 and dy == 0.0
    print("  %s 亚像素：平坦响应退化 (%+.2f,%+.2f)" % ("✓" if ok else "✗", dx, dy))
    fails += 0 if ok else 1
    return fails


def main() -> int:
    argv = sys.argv[1:]

    def opt(flag: str, default=None):
        if flag in argv:
            i = argv.index(flag)
            return argv[i + 1] if i + 1 < len(argv) else default
        return default

    cfg = load()
    image = opt("--image")
    only = opt("--only")
    only_set = {int(x) for x in str(only).split(",") if x.strip().isdigit()} if only else None
    loops = int(opt("--loop", 1))
    no_exclude = "--no-exclude" in argv

    m = Matcher(cfg, only=only_set)
    if no_exclude:
        m.exclude_ui = False
    # 命令行直接改阈值，省得为了试一个数去编辑 config.json
    if opt("--gate"):
        m.coarse_gate = float(opt("--gate"))
    if opt("--fine"):
        m.fine_gate = float(opt("--fine"))
    print(m.info())

    fails = selftest(m)
    print()
    if fails:
        print("自检失败 %d 条，先修再跑。" % fails)
        return 1

    if image:
        frame = imread_any(image)
        if frame is None:
            print("读不了这张图:", image)
            return 1
    else:
        frame = grab_live(cfg)
        if frame is None:
            return 1
    print("画面 %dx%d" % (frame.shape[1], frame.shape[0]))
    print()

    costs, lasts = [], []
    for i in range(max(1, loops)):
        t = time.perf_counter()
        r = m.detect(frame)
        costs.append((time.perf_counter() - t) * 1000)
        lasts.append(r)
        if loops > 1:
            print("帧%-3d %s" % (i + 1, r.summary()))

    r = lasts[-1]
    if loops > 1:
        print()
        print("耗时 中位 %.1fms  最小 %.1fms  最大 %.1fms   粗检 %d 只/帧  候选 %d  验证过 %d" % (
            st.median(costs), min(costs), max(costs), r.scanned_mobs,
            r.coarse_candidates, r.verified))
    print()
    print("粗检：本帧最高峰 %.3f / gate %.2f / 候选 %d 个" % (
        r.coarse_peak, m.coarse_gate, r.coarse_candidates))
    if r.coarse_peak < m.coarse_gate:
        print("  ↑ 最高峰没到 gate，所以 0 候选 —— 不是漏检，是阈值卡住了。"
              "用 --gate %.2f 再看一次" % max(0.05, r.coarse_peak - 0.05))
    print("精检：三档 %s / gate %.2f / 三档共产出 %d 框，NMS 后 %d" % (
        m.scales, m.fine_gate, r.raw_boxes, len(r.detections)))
    print()
    if not r.detections:
        print("没有检出任何怪物。")
    else:
        print("%-4s %-8s %-6s %-6s %-12s %-22s %-10s %s" % (
            "rank", "score", "corr", "sub", "name", "box(x,y,w,h)", "anchor", "block"))
        for i, d in enumerate(sorted(r.detections, key=lambda d: -d.score), 1):
            print("%-4d %-8.4f %-6.3f %-6s %-12s %-22s %-10s %s" % (
                i, d.score, d.corr,
                "%+.1f,%+.1f" % (d.sub[0], d.sub[1]),
                "%s(%d)" % (d.name, d.mob_id), d.box, d.anchor, d.block))

    out = os.path.join(LOGS, "mob_detect.png")
    cv2.imencode(".png", draw(frame, r.detections))[1].tofile(out)
    print("\n标注图 -> %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
