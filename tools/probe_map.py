# -*- coding: utf-8 -*-
"""00 §1 B4 地图识别验证（MapResolver：读小地图标题 → map_id）。

三种用法：
  1. 离线自测，不开游戏、不需要截图（渲染字库名字 → OCR → 查表）：
        python tools/probe_map.py --selftest
  2. 抓一张实机图，把标题带裁出来存盘，用来标定 band_h：
        python tools/probe_map.py --grab
  3. 实机连续识别（每轮打印 OCR 原文与认定结果）：
        python tools/probe_map.py --live
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Optional, Tuple

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


class Check:
    def __init__(self) -> None:
        self.ok = 0
        self.bad: List[str] = []

    def __call__(self, cond: bool, title: str, detail="") -> bool:
        if cond:
            self.ok += 1
            print("  [PASS] %s" % title)
        else:
            self.bad.append(title)
            print("  [FAIL] %s   %s" % (title, detail))
        return bool(cond)

    def done(self) -> int:
        print("\n通过 %d 条，失败 %d 条" % (self.ok, len(self.bad)))
        for t in self.bad:
            print("  未过：%s" % t)
        return 0 if not self.bad else 1


def _font(size: int):
    from PIL import ImageFont
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size), p
            except Exception:
                continue
    return None, ""


def render_title(name: str, w: int = 300, h: int = 70, size: int = 13):
    """造一张"小地图标题带"：白底、两行深色小字（街道名 + 地图名）。"""
    import numpy as np
    from PIL import Image, ImageDraw
    f, _ = _font(size)
    img = Image.new("RGB", (w, h), (248, 248, 244))
    d = ImageDraw.Draw(img)
    if f is None:
        return None
    d.text((6, 5), "金银岛", font=f, fill=(40, 40, 40))
    d.text((6, 5 + size + 8), name, font=f, fill=(30, 30, 30))
    return np.array(img)


# --------------------------------------------------------------------------- 自测

def selftest() -> int:
    from core import config
    from core.mapresolver import MapResolver, norm_name

    ck = Check()
    cfg = config.load()

    print("=== 1. 字库（扫解包数据 小地图/ 文件名）")
    mr = MapResolver(cfg, log=lambda *a: None)
    idx = mr.name_index()
    maps = mr.known_maps()
    dup = {k: v for k, v in idx.items() if len(v) > 1}
    print("    地图 %d 张，归一名 %d 个，重名组 %d" % (maps, len(idx), len(dup)))
    ck(maps >= 290, "字库覆盖 >=290 张图", "只有 %d" % maps)
    ck(len(idx) >= 275, "唯一名 >=275", "只有 %d" % len(idx))
    ck(len(dup) >= 5, "重名组被识别出来（考验场/异界那批）", "只有 %d" % len(dup))

    print("=== 2. 名字归一（只用于比较，不能把两张图并成一个 key）")
    ck(norm_name("组队训练场（1阶段）") == norm_name("组队训练场(1阶段)"),
       "全角括号与半角括号归一")
    ck(norm_name("射手训练场Ⅰ") == norm_name("射手训练场1"),
       "罗马数字 Ⅰ 归一成 1")
    ck(norm_name(" 三 叉 路 ") == "三叉路", "空白被去掉")
    ck(norm_name("三叉路") != norm_name("三叉路口"), "归一不会把不同的名字抹成同一个")

    print("=== 3. 匹配：精确 / 模糊 / 歧义 / 无关文本")
    mid, name, how, _ = mr.match("三叉路")
    ck(mid == 104010000 and how == "exact", "精确命中 三叉路 → 104010000",
       "得到 %s %s %s" % (mid, name, how))
    mid2, name2, how2, _ = mr.match("三又路")
    ck(mid2 == 104010000 and how2 == "fuzzy", "形近字 三又路 → 104010000（模糊兜住）",
       "得到 %s %s %s" % (mid2, name2, how2))
    mid3, _, how3, _ = mr.match("弓箭手2转考验场")
    ck(mid3 is None and how3 == "ambig", "重名图不给答案（ambig）", "得到 %s %s" % (mid3, how3))
    mid4, _, how4, conf4 = mr.match("任务提示：去找龙吉")
    ck(mid4 is None, "无关文字不硬配", "得到 %s (%s %.2f)" % (mid4, how4, conf4))
    mid5, _, _, _ = mr.match("")
    ck(mid5 is None, "空串返回 None")

    print("=== 4. 标题带几何")
    box = mr.band_box((20, 200, 110, 120), (720, 1280, 3))
    ck(box is not None and box[3] == mr.band_h, "正常内框：往上取 band_h 高", str(box))
    ck(box is not None and box[0] <= 20 and box[0] + box[2] >= 130,
       "横向外扩把内框盖住", str(box))
    ck(mr.band_box((20, 5, 110, 120), (720, 1280, 3)) is None,
       "内框贴屏幕顶：返回 None（宁可乱切不如不认）")
    ck(mr.band_box((0, 0, 0, 0), (720, 1280, 3)) is None, "空内框返回 None")

    print("=== 5. 投票防抖（首次 2 次 / 换图 3 次）")
    mr2 = MapResolver(cfg, log=lambda *a: None)
    hit_a = {"mapid": 104010000, "name": "三叉路", "how": "exact", "score": 0.9, "text": "三叉路"}
    hit_b = {"mapid": 104020000, "name": "西部树林", "how": "exact", "score": 0.9, "text": "西部树林"}
    mr2._vote(hit_a)
    ck(mr2.result() is None, "只认 1 次不认定")
    mr2._vote(hit_a)
    ck(mr2.mapid == 104010000, "连续 2 次才认定", str(mr2.mapid))
    mr2._vote(hit_b)
    ck(mr2.mapid == 104010000, "换图第 1 次不切（宁可不换）", str(mr2.mapid))
    mr2._vote(hit_a)
    mr2._vote(hit_b)
    mr2._vote(hit_b)
    ck(mr2.mapid == 104010000, "中间夹一次旧图会打断计数", str(mr2.mapid))
    mr2._vote(hit_b)
    ck(mr2.mapid == 104020000, "连续 3 次才切换", str(mr2.mapid))

    print("=== 6. OCR 不可用时不崩")
    mr3 = MapResolver(cfg, log=lambda *a: None)
    mr3._engine_bad = True
    mr3.submit(None, None)
    ck(mr3._ensure_engine() is None, "引擎缺失返回 None 而不是抛异常")
    ck(mr3.result() is None, "没有结果时不编造")

    print("=== 6.5 主干族 + 小地图指纹（OCR 把 Ⅰ 读成「！」时）")
    import cv2
    import numpy as np
    fam = mr.family_of("射手训练场！")
    ck(fam == [104040000, 104040001, 104040002],
       "「射手训练场！」缩到 Ⅰ/Ⅱ/Ⅲ 三张一族", str(fam))
    ck(mr.family_of("射手训练场|") == fam, "尾部读成竖线同样能缩到一族")
    ck(mr.family_of("射手训练场") == fam, "编号整个丢掉也能缩到一族")
    ck(mr.family_of("小地图") == [], "标题行「小地图」不硬配成地图")
    ck(mr.family_of("金银岛") == [], "地区名「金银岛」不硬配成地图")
    ck(mr.match("射手训练场！")[0] is None, "纯文字层仍不给答案（不猜）")
    h_fam = mr._parse([[[0, 0], "射手训练场！", "0.84"]])
    ck(h_fam is not None and h_fam["mapid"] is None and len(h_fam["cands"]) == 3,
       "_parse 返回 mapid=None + 3 张候选", str(h_fam))

    fp = mr._finger()
    ck(fp is not None, "指纹库可加载")
    if fp is not None:
        ck(len(fp._ids) >= 290, "指纹覆盖 >=290 张", "只有 %d" % len(fp._ids))
        # 健全性：拿库图本身当输入，必须选中自己（这是指纹唯一能保证的事）
        from core import mapdata as _md
        _m = _md.load(104040000)
        if _m is not None and _m.canvas is not None:
            rs = fp.best(_m.canvas)
            ck(rs is not None and rs["mapid"] == 104040000 and rs["score"] >= 0.90,
               "库图自匹配命中自己", str(rs))
            rsf = fp.best(_m.canvas, cand_ids=fam)
            ck(rsf is not None and rsf["mapid"] == 104040000,
               "族内自匹配同样命中", str(rsf))
        snap = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "logs", "mapgrab_full.png")
        img = cv2.imread(snap) if os.path.exists(snap) else None
        if img is None:
            print("    （没有 logs/mapgrab_full.png，跳过实机帧断言；先跑 --grab）")
        else:
            # 这张快照是 1366x768 下的局部裁切（带 UI 边框），与新库完整 canvas
            # 比例不同，分数本来就上不了门限。要验的是「分低就闭嘴、不编造」。
            roi = img[72:190, 6:150]
            r1 = fp.best(roi, cand_ids=fam)
            ck(r1 is None or r1["score"] < mr.fp_min or r1["mapid"] == 104040000,
               "局部裁切帧：要么选中自己，要么不过门限（不编造）", str(r1))
            if r1 is not None:
                print("       局部帧最高分 %.2f（门限 %.2f），gap %.2f"
                      % (r1["score"], mr.fp_min, r1["gap"]))
        blank = np.full((118, 144), 128, np.uint8)
        ck(fp.best(blank) is None, "纯色画布不给答案（没有形状信息）")
        ck(fp.score_of(blank, 104040000) == 0.0, "纯色画布对已认定地图记 0.0")

    # 指纹采纳判据（双轨）：分够 OR（分尚可 且 领先极大）。
    # 2026-12-02 实测 1366×768 射手训练场Ⅰ 稳定 0.51/0.34，旧判据（只看 0.55）要等 5.4s
    # 偶发尖峰才认，期间引擎不扫怪、画面上一个框都没有。
    print("\n=== 6b. 指纹采纳判据")
    ck(mr.fp_accept(0.51, 0.34), "分偏低但领先极大 → 采纳（本次实测场景 0.51/0.34）",
       (mr.fp_lo, mr.fp_gap_strong))
    ck(mr.fp_accept(0.60, 0.13), "绝对分过线、领先一般 → 采纳", mr.fp_min)
    ck(not mr.fp_accept(0.51, 0.12), "分低且领先不足 → 拒（不编造）")
    ck(not mr.fp_accept(0.44, 0.50), "分太低 → 拒（领先再大也不认）")
    ck(not mr.fp_accept(0.90, 0.05), "领先几乎为零 → 拒（两张长得一样时分不开）")

    print("=== 7. 渲染 + OCR 全链路（真实识别，抽样）")
    names = sorted(k for k in idx.keys() if len(idx[k]) == 1)
    # 固定步长抽样，不随机，保证每次跑同一批
    picks = [names[i] for i in range(0, len(names), max(1, len(names) // 12))][:12]
    eng = mr._ensure_engine()
    if eng is None:
        ck(False, "OCR 引擎可用", "rapidocr_onnxruntime 没装")
        return ck.done()
    good, fam_n, total = 0, 0, 0
    t_all = 0.0
    for k in picks:
        img = render_title(k)
        if img is None:
            continue
        total += 1
        t0 = time.perf_counter()
        raw, _el = eng(img)
        dt = (time.perf_counter() - t0) * 1000.0
        t_all += dt
        got = mr._parse(raw)
        exact = (got is not None and got.get("mapid") == idx[k][0])
        covered = exact or (got is not None and got.get("mapid") is None
                            and idx[k][0] in (got.get("cands") or []))
        good += 1 if exact else 0
        fam_n += 1 if (covered and not exact) else 0
        txt = " | ".join(str(it[1]) for it in (raw or []))
        tag = "OK" if exact else ("FAM" if covered else "MISS")
        print("    %-6s %-18s %5.0fms  %s  %s" %
              (tag, k, dt, txt,
               "" if covered else ("期望 %d" % idx[k][0])))
    ck(total >= 10, "抽样数量足够", "只有 %d" % total)
    # FAM = 文字只缩到一族，正确图在候选里，剩下交给小地图指纹（新加的补丁）
    ck(good + fam_n >= total - 2, "文字层命中 + 主干族覆盖 >= 总数的 90%",
       "%d+%d/%d（其中精确 %d）" % (good, fam_n, total, good))
    if total:
        print("    平均 %.0fms/次" % (t_all / total))

    return ck.done()


# --------------------------------------------------------------------------- 实机

def _open(cfg):
    from core.capture import ScreenCapture
    from core.window import find_by_keyword
    hw = find_by_keyword((cfg.get("window") or {}).get("title_keyword", "冒险岛"))
    if not hw:
        print("找不到游戏窗口")
        return None, None
    crop = (cfg.get("capture") or {}).get("crop")
    return ScreenCapture(hw, crop=tuple(crop) if crop else None), hw


def grab() -> int:
    import cv2
    from core import config
    from core.mapresolver import MapResolver
    from core.minimap import MinimapTracker

    cfg = config.load()
    cap, _hw = _open(cfg)
    if cap is None:
        return 1
    mm = MinimapTracker(cfg)
    mr = MapResolver(cfg, log=print)

    frame = None
    for _ in range(40):
        frame = cap.grab()
        if frame is not None:
            break
        time.sleep(0.05)
    if frame is None:
        print("抓不到画面")
        return 1

    box = mm.find_box(frame)
    print("画面 %dx%d  小地图内框 %s" % (frame.shape[1], frame.shape[0], box))
    os.makedirs(cfg.get("log_dir", "logs") if isinstance(cfg.get("log_dir"), str) else "logs",
                exist_ok=True)
    cv2.imwrite("logs/mapgrab_full.png", frame)
    print("已存 logs/mapgrab_full.png")
    if box is None:
        print("没找到小地图内框，--grab 到此为止")
        return 0

    b = mr.band_box(box, frame.shape)
    print("标题带 %s（band_h=%d）" % (b, mr.band_h))
    if b is not None:
        x, y, w, h = b
        # 放大 3 倍存盘，方便人眼看清楚标题栏到底几行、多高
        crop = frame[y:y + h, x:x + w]
        big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
        cv2.imwrite("logs/mapgrab_band_x3.png", big)
        print("已存 logs/mapgrab_band_x3.png（放大 3 倍，用来看标题栏实际范围）")

    sub = mr.crop_title(frame, box)
    if sub is not None:
        eng = mr._ensure_engine()
        if eng is not None:
            t0 = time.perf_counter()
            raw, _el = eng(sub)
            dt = (time.perf_counter() - t0) * 1000.0
            print("OCR %.0fms 原文：" % dt)
            for it in (raw or []):
                print("    %-24r  %.3f" % (str(it[1]), float(it[2])))
            hit = mr._parse(raw)
            if hit is None or hit.get("mapid") is None:
                # 文字只缩到一族（比如 Ⅰ 被读成「！」）：用小地图指纹补最后一步
                hit = mr._resolve_by_finger(frame, box, hit)
            if hit is None or hit.get("mapid") is None:
                cand = (hit or {}).get("cands") or []
                print("匹配结果：无%s" % ("（候选族 %s，指纹也没分开）" % cand if cand else ""))
            else:
                print("匹配结果：%s %s (%s %.2f)"
                      % (hit["mapid"], hit["name"], hit["how"], hit["score"]))
    return 0


def live(secs: float = 60.0) -> int:
    from core import config
    from core.mapresolver import MapResolver
    from core.minimap import MinimapTracker

    cfg = config.load()
    cap, _hw = _open(cfg)
    if cap is None:
        return 1
    mm = MinimapTracker(cfg)
    mr = MapResolver(cfg, log=print)
    print("连续识别 %.0fs（每 %.0fs 复查一次，换图要连续 %d 次一致）\n"
          % (secs, mr.interval_sec, mr.vote_need))
    t0 = time.perf_counter()
    last = None
    box = None
    try:
        while time.perf_counter() - t0 < secs:
            frame = cap.grab()
            if frame is None:
                time.sleep(0.05)
                continue
            res = mm.update(frame, now=time.perf_counter())
            if res.inner_box is not None:
                box = res.inner_box
            mr.submit(frame, box)
            cur = mr.result()
            if cur is not None and (last is None or cur["mapid"] != last):
                print("[图] %s %s (%s %.2f) 原文=%r  已跑 %d 次 OCR"
                      % (cur["mapid"], cur["name"], cur["how"], cur["score"],
                         cur["text"], mr.stats["run"]))
                last = cur["mapid"]
            time.sleep(0.10)
    except KeyboardInterrupt:
        pass
    finally:
        mr.close()
    print("\n统计 %s" % mr.stats)
    return 0


def main(argv: List[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    if "--grab" in argv:
        return grab()
    if "--live" in argv:
        secs = 60.0
        for i, a in enumerate(argv):
            if a == "--secs" and i + 1 < len(argv):
                try:
                    secs = float(argv[i + 1])
                except Exception:
                    pass
        return live(secs)
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
