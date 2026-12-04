"""合成测谎追踪段数据集：原版 arena shader 离屏渲染 + 几何真值标签。

为什么这条路成立（前几轮实测，别再回头猜）
----------------------------------------
- `滑鼠001.html` 里的 arena 片元 shader 是**原版反编译**，`tools/lie_webgl_extract.py` 已抽出；
- 底图 `stone.png` 与真机 AssetBundle 里的 `Lie_detector_bg_tile_0` **逐字节相同**（mean|Δ|=0.00）；
- 平铺 tile 5×5 → 周期 150×100，真帧局部自相关也在 x+150 / y+100 出峰 —— 背景同源；
- 于是「合成域 → 真实域」的域差距只剩**形状系统**这一项，而形状正是 shader 自己画的。

标签从哪来（不需要任何人工标注）
------------------------------
同一组 cb0 参数渲两遍：
  opacity=1.0  → 白光剪影（真机倒计时段就是这个），取最大连通域 bbox = 精确几何框；
  opacity=真实  → 追踪段的折射外观，就是训练图。
两者几何完全一致，所以框是真值，不是猜的。
外扩 1.05 倍：真机追踪段视觉轮廓 138×132、白光剪影 131×131（实测比值 1.05）。

真机帧混入（`--real`，2026-12-03 补）
-----------------------------------
v1 模型在真实**倒计时**帧上会把**倒计时数字**框成目标（"2"/"开始"，浅蓝发光，
49x78 @ (348,81)，纯白核心面积 1088）—— 训练集里从没见过这东西。
数字不需要外部素材：真机帧里本来就有，而且这几帧的白光剪影自带真值。
做法：扫 `分类/photo1` 的 idx 1~3（倒计时 3/2/1 + 开始），阈值 240 取最大连通域
当 bbox（实测 9/9 帧干净；阈值 200 会把数字也抓进来 2291px，于是提到 240）。
真机帧全部进 train，val 保持纯合成 —— 这样 mAP 曲线跨版本可比，真实域另有回测。

多诱饵（`--decoys N`，2026-12-04 补）
-------------------------------------
真机追踪段有 10+ 个「像目标的东西」（假诱饵随石盘公转，实测满画面 85% 位置
两周期后 NCC=1.000）。但合成器原先只渲单目标，于是 YOLO 学成「整幅画面只挑
最像的一个」，实机 conf=0.01 也只吐 2.4 个框 —— 第二关的星座网（需要 ≥3 个
候选保持刚体队形）根本建不起来。

shader 的 `cb0[130]` 只有一个目标中心，渲不出多目标。所以用**渲染差叠加**：

    diff_i = render(诱饵形状 @ 位置 i) - render(同一诱饵形状 @ 画面外)
    final  = render(主目标) + Σ diff_i

两个前提都已实测（`tools/lie_decoy_probe.py`）：
- 同一组参数渲两次，只要**位置**不同、其余全同，diff 只在半径 70px 内非零，
  之外**精确为 0**（max|Δ|=0，64111 个远处像素逐字节相同）；
- 基线**随 shape/scale 变化**（max|Δ|=156~168，形状号影响全局噪声场），
  所以每个诱饵必须用**自己的**形状渲两遍，不能共用一个基线。

代价：每张图渲染次数 = 1(主) + 1(基线) + 2×诱饵数，5 个诱饵约 66ms。

已知限制（写在这里，免得以后当成 bug 查）
--------------------------------------
- shader 里没有形状旋转参数（`cb0[139].x` 只转噪声采样坐标，6 个角度剪影 IoU 全 1.000）；
  真机自旋 55~85°/s 靠训练时的 `degrees` 增强近似，不在渲染里做。
- 诱饵是**单帧随机位置**，没有按 offset(t) 公转的时序连续性 —— 星座网的时序验证
  需要另一套「连续帧序列」生成器，不在本脚本范围内。
- 诱饵 bbox 用 `main_bw × (scale比)^0.95` 近似（scale 与 bbox 近似线性），
  误差约 ±5%，不额外 calibrate 省掉 4 次渲染/个。

用法
----
  python tools/lie_gen_dataset.py --n 600 --out logs/lie_synth
  python tools/lie_gen_dataset.py --n 3000 --seed 1 --out logs/lie_synth_v2 \
      --real "C:/Users/43432/Desktop/冒险岛资源/分类/photo1"
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lie_render as LR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 真机实测的尺寸分布（1859 张白光剪影：bbox 131.1 ± 11.3，范围 110~170）
TARGET_MEAN = 131.0
TARGET_STD = 11.0
TARGET_MIN = 110
TARGET_MAX = 170

LABEL_PAD = 1.05        # 白光 bbox -> 视觉轮廓 bbox（实测 138/131）
WHITE_TH = 200          # 白光阈值（与 eval 口径一致）
MIN_WHITE_AREA = 1500   # 白块面积下限，太小说明没渲出形状
EDGE_MARGIN = 8         # 目标贴边余量，bbox 必须在画面内留这么多

# --- 真机倒计时帧（--real）---
REAL_IDXS = (1, 2, 3)   # 倒计时 3/2/1 + 「开始」；idx>=4 白形已淡出，无边可测
REAL_WHITE_TH = 240     # 200 会把数字「2」一起抓进来（2291px），240 只剩形状
REAL_MIN_AREA = 3000    # 实测形状 9000~11800，数字 1088~1544
REAL_SIZE_RANGE = (90, 210)   # 边长合理区间，超出说明串到别的东西上了


def white_bbox(img: np.ndarray, th: int = WHITE_TH, min_area: int = MIN_WHITE_AREA):
    """最大白色连通域 (x,y,w,h,area)，没有返回 None。"""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    m = (g > th).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4]))
    x, y, w, h, area = (int(v) for v in st[k])
    if area < min_area:
        return None
    return (x, y, w, h, area)


# ---------------------------------------------------------------- 真机帧
def load_bmp(path: str):
    """中文路径的 BMP —— cv2.imread 读不了，必须 fromfile + imdecode。"""
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def real_candidates(root: str, idxs=REAL_IDXS):
    """扫真机目录，返回倒计时帧路径（每个 cycle 的每个时刻只取第一张）。"""
    out = []
    if not os.path.isdir(root):
        return out
    for cyc in sorted(os.listdir(root)):
        g = os.path.join(root, cyc)
        if not os.path.isdir(g):
            continue
        seen = set()
        for f in sorted(os.listdir(g)):
            if not f.lower().endswith(".bmp"):
                continue
            parts = f.split("_")
            if len(parts) < 3:
                continue
            try:
                idx = int(parts[2])
            except ValueError:
                continue
            if idx not in idxs or idx in seen:
                continue
            seen.add(idx)
            out.append(os.path.join(g, f))
    return out


def real_one(path: str):
    """读一张真机倒计时帧 -> (rgb, box) 或 None。box 是白光剪影 bbox。"""
    bgr = load_bmp(path)
    if bgr is None or bgr.shape[:2] != (LR.CANVAS[1], LR.CANVAS[0]):
        return None
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    box = white_bbox(rgb, REAL_WHITE_TH, REAL_MIN_AREA)
    if box is None:
        return None
    if not (REAL_SIZE_RANGE[0] <= max(box[2], box[3]) <= REAL_SIZE_RANGE[1]):
        return None
    return rgb, box


def box_to_line(cx: float, cy: float, bw: float, bh: float) -> str:
    """中心点 + 宽高（像素）-> YOLO 归一化行，自动裁到画面内。"""
    x0 = max(0.0, cx - bw / 2)
    y0 = max(0.0, cy - bh / 2)
    x1 = min(float(LR.CANVAS[0]), cx + bw / 2)
    y1 = min(float(LR.CANVAS[1]), cy + bh / 2)
    x, y, w, h = x0 / LR.CANVAS[0], y0 / LR.CANVAS[1], \
        (x1 - x0) / LR.CANVAS[0], (y1 - y0) / LR.CANVAS[1]
    return "0 %.6f %.6f %.6f %.6f" % ((x + w / 2), (y + h / 2), w, h)


def draw(r: LR.ArenaRenderer, p: dict, cx: float, cy: float,
         scale: float, opacity: float) -> np.ndarray:
    """按参数字典渲一帧。"""
    lv = p["level"]
    r.clear_cb()
    r.set_canvas()
    r.set_time(p["t"])
    r.set_target(cx, cy, opacity)
    r.set_shape(p["shape"], parts=p["parts"], scales=p["scales"],
                noise=lv["noise"], scale=scale)
    flags = np.zeros(4, dtype="f4")
    for k in p["part_flag_order"][: int(lv["flags"])]:
        flags[k] = 1.0
    r.set(132, flags)
    r.set(133, (2.0, lv["field1c"], 0.0, 0.0))
    r.set(134, (0.0, 0.0, 0.0, 0.0))
    r.set(139, (0.0, 0.0, 0.0, 0.0))     # 形状旋转无效，见文件头
    return r.render()


def sample_params(rng: random.Random, shapes: dict) -> dict:
    """采样一个样本的形状/时间/透明度参数。"""
    stage2 = shapes["stage2"]

    # 40% 用官方组合变体（level 3/4 才有 flags=2/4，部件才生效）
    if rng.random() < 0.40:
        v = rng.choice(stage2)
        shape, parts, scales = v["shape"], list(v["parts"]), list(v["scales"])
        while True:
            lv = rng.choice(shapes["difficulty"])
            if int(lv["flags"]) > 0:
                break
    elif rng.random() < 0.5:
        shape = rng.randrange(20)
        parts = [rng.randrange(4) for _ in range(4)]
        scales = [round(rng.uniform(0.6, 1.5), 3) for _ in range(4)]
        lv = rng.choice(shapes["difficulty"])
    else:
        shape = rng.randrange(20)
        parts, scales = [0, 0, 0, 0], [1.0, 1.0, 1.0, 1.0]
        lv = rng.choice(shapes["difficulty"][:3])   # 低难度 = flags 0，纯基础形状

    # 透明度：80% 追踪段（0），12% 渐隐残留，8% 白光相位
    u = rng.random()
    if u < 0.80:
        opacity = 0.0
    elif u < 0.92:
        opacity = round(rng.uniform(0.15, 0.45), 3)
    else:
        opacity = round(rng.uniform(0.6, 1.0), 3)

    return dict(shape=shape, parts=parts, scales=scales, level=lv,
                part_flag_order=shapes["part_flag_order"],
                t=round(rng.uniform(0.0, 12.56), 4),      # 两个整周期，相位随机
                opacity=opacity,
                target_max=float(np.clip(rng.gauss(TARGET_MEAN, TARGET_STD),
                                         TARGET_MIN, TARGET_MAX)))


def sample_decoy(rng: random.Random, shapes: dict, t: float,
                 main_scale: float, main_bw: float, main_bh: float,
                 placed, tries: int = 24):
    """采样一个假诱饵：随机形状/难度 + 尺寸 0.85~1.20 倍主目标 + 不与其他目标重叠。

    `t` 必须与主图一致 —— 背景只由 t 和画布决定，t 不同 diff 就会混进背景差。
    返回 (cfg, cx, cy, scale, bw, bh) 或 None（试不出来就少放一个）。
    """
    gap = 0.5 * max(main_bw, main_bh) * 1.6 + 105.0    # 折射半径 ~70，留一倍余量
    for _ in range(tries):
        k = main_scale * rng.uniform(0.85, 1.20)
        r = k / main_scale
        bw, bh = main_bw * r ** 0.95, main_bh * r ** 0.95
        if bw > LR.CANVAS[0] - 2 * EDGE_MARGIN or bh > LR.CANVAS[1] - 2 * EDGE_MARGIN:
            continue
        cx = rng.uniform(EDGE_MARGIN + bw / 2, LR.CANVAS[0] - EDGE_MARGIN - bw / 2)
        cy = rng.uniform(EDGE_MARGIN + bh / 2, LR.CANVAS[1] - EDGE_MARGIN - bh / 2)
        if any(math.hypot(cx - px, cy - py) < gap for px, py in placed):
            continue

        lv = rng.choice(shapes["difficulty"])
        shape = rng.randrange(20)
        if rng.random() < 0.3:
            parts, scales = [0, 0, 0, 0], [1.0, 1.0, 1.0, 1.0]
        else:
            parts = [rng.randrange(4) for _ in range(4)]
            scales = [round(rng.uniform(0.6, 1.5), 3) for _ in range(4)]
        cfg = dict(shape=shape, parts=parts, scales=scales, level=lv,
                   part_flag_order=shapes["part_flag_order"], t=t,
                   opacity=0.0, target_max=0.0)
        return cfg, cx, cy, k, bw, bh
    return None


def calibrate(r: LR.ArenaRenderer, p: dict, iters: int = 4):
    """在画面中心试渲白光，迭代 scale 让 bbox 长边命中 target_max。"""
    scale = float(p["level"]["scale"])
    box = None
    for _ in range(iters):
        img = draw(r, p, 375.0, 250.0, scale, 1.0)
        box = white_bbox(img)
        if box is None:
            return None, None, None
        cur = max(box[2], box[3])
        err = (cur - p["target_max"]) / p["target_max"]
        if abs(err) <= 0.05:
            break
        scale = float(np.clip(scale * (p["target_max"] / max(cur, 1)) ** 0.95, 0.015, 0.20))
    return scale, box, img


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="原版 shader 合成 YOLO 数据集")
    ap.add_argument("--n", type=int, default=600, help="总样本数（含负样本）")
    ap.add_argument("--out", default=os.path.join(ROOT, "logs", "lie_synth"))
    ap.add_argument("--val", type=float, default=0.10, help="验证集比例")
    ap.add_argument("--neg", type=float, default=0.15, help="负样本比例（无目标纯背景）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jpg", type=int, default=92, help="JPEG 质量")
    ap.add_argument("--real", default="",
                    help="真机帧目录（分类/photo1）：倒计时帧按白光剪影自动出框，"
                         "白字数字的干扰天然带进来。**慎用**：实测占比 26%% 会把"
                         "追踪段召回从 89%% 打到 33%%（lie_synth_v2_findings），"
                         "合计占比必须 <=15%%，用 --real-max 卡数量")
    ap.add_argument("--real-max", type=int, default=0, help="真机帧上限，0=全用")
    ap.add_argument("--decoys", type=int, default=0,
                    help="每张图额外渲 1~N 个假诱饵（纯折射、随机位置/形状）。"
                         "0=旧行为（单目标）。设 4~6 让 YOLO 学会「每个像目标的都要框」，"
                         "第二关星座网才有 >=3 个候选可用")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    np.random.seed(a.seed)
    shapes = json.load(open(os.path.join(LR.ASSETS, "shapes.json"), encoding="utf-8"))

    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        os.makedirs(os.path.join(a.out, sub), exist_ok=True)

    r = LR.ArenaRenderer()
    t0 = time.time()
    made, skipped = 0, 0
    stats = {"box_w": [], "box_h": [], "opacity": [], "neg": 0, "shape": {}, "decoy_n": []}
    preview = []
    n_val = int(round(a.n * a.val))
    order = list(range(a.n))
    rng.shuffle(order)
    val_ids = set(order[:n_val])

    try:
        for i in range(a.n):
            is_neg = rng.random() < a.neg
            is_val = i in val_ids

            if is_neg:
                p = sample_params(rng, shapes)
                img = draw(r, p, -3000.0, -3000.0, float(p["level"]["scale"]), 0.0)
                lines = []
                stats["neg"] += 1
            else:
                p = None
                for _ in range(6):                     # 白块渲不出来就重采，最多 6 次
                    cand = sample_params(rng, shapes)
                    scale, box, _ = calibrate(r, cand)
                    if box is not None:
                        p, bp = cand, box
                        break
                if p is None:
                    skipped += 1
                    continue

                bw, bh = bp[2] * LABEL_PAD, bp[3] * LABEL_PAD
                # 采样中心，保证框完整在画面内
                cx = rng.uniform(EDGE_MARGIN + bw / 2, LR.CANVAS[0] - EDGE_MARGIN - bw / 2)
                cy = rng.uniform(EDGE_MARGIN + bh / 2, LR.CANVAS[1] - EDGE_MARGIN - bh / 2)
                img = draw(r, p, cx, cy, scale, p["opacity"])

                # --- 假诱饵：渲染差叠加（见文件头）---
                extra = []
                if a.decoys > 0:
                    nd = rng.randint(1, a.decoys)
                    acc = img.astype(np.int16)
                    placed = [(cx, cy)]
                    got = 0
                    for _ in range(nd * 3):
                        if got >= nd:
                            break
                        d = sample_decoy(rng, shapes, p["t"], scale, bw, bh, placed)
                        if d is None:
                            continue
                        dcfg, d_cx, d_cy, d_scale, d_bw, d_bh = d
                        acc += (draw(r, dcfg, d_cx, d_cy, d_scale, 0.0).astype(np.int16)
                                - draw(r, dcfg, -3000.0, -3000.0, d_scale, 0.0).astype(np.int16))
                        extra.append(box_to_line(d_cx, d_cy, d_bw, d_bh))
                        placed.append((d_cx, d_cy))
                        got += 1
                    if got:
                        img = np.clip(acc, 0, 255).astype(np.uint8)
                        stats["decoy_n"].append(got)

                x0 = max(0.0, cx - bw / 2)
                y0 = max(0.0, cy - bh / 2)
                x1 = min(float(LR.CANVAS[0]), cx + bw / 2)
                y1 = min(float(LR.CANVAS[1]), cy + bh / 2)
                lines = [box_to_line(cx, cy, bw, bh)] + extra
                stats["box_w"].append(bw)
                stats["box_h"].append(bh)
                stats["opacity"].append(p["opacity"])
                key = str(p["shape"])
                stats["shape"][key] = stats["shape"].get(key, 0) + 1
                if len(preview) < 12 and rng.random() < 0.25:
                    pv = cv2.cvtColor(img, cv2.COLOR_RGB2BGR).copy()
                    for ln in lines:
                        v = ln.split()
                        pcx, pcy = float(v[1]) * LR.CANVAS[0], float(v[2]) * LR.CANVAS[1]
                        pw, ph = float(v[3]) * LR.CANVAS[0], float(v[4]) * LR.CANVAS[1]
                        cv2.rectangle(pv, (int(pcx - pw / 2), int(pcy - ph / 2)),
                                      (int(pcx + pw / 2), int(pcy + ph / 2)), (0, 0, 255), 2)
                    preview.append(pv)

            split = "val" if is_val else "train"
            name = "g%05d" % i
            ok, buf = cv2.imencode(".jpg", cv2.cvtColor(img, cv2.COLOR_RGB2BGR),
                                   [int(cv2.IMWRITE_JPEG_QUALITY), a.jpg])
            if not ok:
                skipped += 1
                continue
            buf.tofile(os.path.join(a.out, "images", split, name + ".jpg"))
            with open(os.path.join(a.out, "labels", split, name + ".txt"), "w",
                      encoding="utf-8") as f:
                f.write("\n".join(lines))
            made += 1
            if (i + 1) % 100 == 0:
                el = time.time() - t0
                print("  %4d/%d  已用 %.0fs  预计剩余 %.0fs"
                      % (i + 1, a.n, el, el / (i + 1) * (a.n - i - 1)), flush=True)
    finally:
        r.close()

    # ------------------------------------------------ 真机倒计时帧（天然带数字干扰）
    # 这几帧的倒计时数字（浅蓝发光 "2"/"开始"）就是 v1 在真实 COUNT 段误检的元凶。
    # 标签取白光剪影（th=240 实测干净），全部进 train，val 保持纯合成以保 mAP 可比。
    real_made = real_bad = 0
    if a.real:
        paths = real_candidates(a.real)
        if a.real_max > 0:
            paths = paths[:a.real_max]
        print("\n真机候选 %d 张，按白光剪影自动出框…" % len(paths), flush=True)
        for k, pth in enumerate(paths):
            got = real_one(pth)
            if got is None:
                real_bad += 1
                continue
            rgb, bx = got
            bw, bh = bx[2] * LABEL_PAD, bx[3] * LABEL_PAD
            cx, cy = bx[0] + bx[2] / 2.0, bx[1] + bx[3] / 2.0
            name = "r%05d" % k
            ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
                                   [int(cv2.IMWRITE_JPEG_QUALITY), a.jpg])
            if not ok:
                real_bad += 1
                continue
            buf.tofile(os.path.join(a.out, "images", "train", name + ".jpg"))
            with open(os.path.join(a.out, "labels", "train", name + ".txt"), "w",
                      encoding="utf-8") as f:
                f.write(box_to_line(cx, cy, bw, bh))
            real_made += 1
            stats["box_w"].append(bw)
            stats["box_h"].append(bh)
        print("真机入集 %d 张（跳过 %d）" % (real_made, real_bad))

    yaml_p = os.path.join(a.out, "data.yaml")
    with open(yaml_p, "w", encoding="utf-8") as f:
        f.write("path: %s\ntrain: images/train\nval: images/val\nnc: 1\nnames: ['target']\n"
                % a.out.replace("\\", "/"))

    meta = dict(n_requested=a.n, n_made=made, n_skipped=skipped, seed=a.seed,
                neg_ratio=a.neg, val_ratio=a.val, label_pad=LABEL_PAD,
                decoys_max=a.decoys,
                decoy_per_img_mean=round(float(np.mean(stats["decoy_n"])), 2)
                if stats["decoy_n"] else 0,
                n_real=real_made, n_real_bad=real_bad,
                real_src=a.real or None,
                real_ratio=round(real_made / max(made + real_made, 1), 3),
                box_w_median=float(np.median(stats["box_w"])) if stats["box_w"] else 0,
                box_h_median=float(np.median(stats["box_h"])) if stats["box_h"] else 0,
                opacity_zero_ratio=float(np.mean(np.array(stats["opacity"]) == 0))
                if stats["opacity"] else 0,
                shapes_covered=len(stats["shape"]),
                elapsed_sec=round(time.time() - t0, 1))
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

    if preview:
        rows = []
        for k in range(0, len(preview), 4):
            row = preview[k:k + 4]
            while len(row) < 4:
                row.append(np.zeros_like(preview[0]))
            rows.append(np.hstack(row))
        cv2.imwrite(os.path.join(a.out, "preview.jpg"), np.vstack(rows),
                    [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    print("\n出图 %d 张（跳过 %d），耗时 %.1fs" % (made, skipped, time.time() - t0))
    if real_made:
        print("真机帧 %d 张已混入 train（占 %.0f%%）"
              % (real_made, 100.0 * real_made / max(made + real_made, 1)))
    print("负样本 %d  覆盖形状 %d/20  框宽中位 %.0f 框高中位 %.0f"
          % (stats["neg"], len(stats["shape"]), meta["box_w_median"], meta["box_h_median"]))
    if a.decoys > 0:
        print("诱饵 每张平均 %.1f 个（上限 %d）" % (meta["decoy_per_img_mean"], a.decoys))
    print("目录 %s" % a.out)
    print("配置 %s" % yaml_p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
