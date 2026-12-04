"""测谎 arena 离屏渲染的「搭台」层：形状采样 + 一帧的渲染 + 白形几何真值。

它只做三件事，别的都不做（原来的 `lie_gen_dataset.py` 已删，见下）：
  1. `sample_params()` —— 按 shapes.json 采一组 cb0 参数（形状号 / 部件 / 难度 / 时间）；
  2. `draw()`          —— 把一组参数渲成一张 750×500 的 BGR 图；
  3. `white_bbox()`    —— opacity=1 时白光剪影的 bbox，当**精确几何真值**用。

为什么把 YOLO 数据集生成器删成这个
----------------------------------
`lie_gen_dataset.py` 原本是「渲 opacity=0 的折射外观 + 用 opacity=1 的剪影当框，
批量产出 YOLO 训练集」的生成器，v1/v2/v3 三次训出来的模型在真机上全部退化成
「找岩石凸起」。2026-12-04 用同一个渲染器把量级量清楚了（见
`tools/probes/probe_lie_signal_budget.py`）：真身在单帧里只有一条 3~6px 的细亮
骨架，和岩石等高线同构 —— 正样本和负样本是同一类东西，数据集再怎么加都救不了。
所以生成器、微调集构建、人工标框工具一起下线，只留下这套「精确真值搭台」给
判据探针当裁判用（探针见 `tools/probes/probe_lie_rigid.py`）。

素材依赖：`data/lie_webgl/{arena.frag, arena.vert, stone.png, shapes.json}`
（由 `tools/lie_webgl_extract.py` 从原版页面抽出），渲染器见 `tools/lie_render.py`。
"""
from __future__ import annotations

import json
import os
import random

import cv2
import numpy as np

import lie_render as LR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 真机实测的尺寸分布（1859 张白光剪影：bbox 131.1 ± 11.3，范围 110~170）
TARGET_MEAN = 131.0
TARGET_STD = 11.0
TARGET_MIN = 110
TARGET_MAX = 170

WHITE_TH = 200          # 白光阈值（与 eval 口径一致）
MIN_WHITE_AREA = 1500   # 白块面积下限，太小说明没渲出形状
EDGE_MARGIN = 8         # 目标贴边余量，bbox 必须在画面内留这么多


def load_shapes():
    return json.load(open(os.path.join(ROOT, "data", "lie_webgl", "shapes.json"),
                          encoding="utf-8"))


def white_bbox(img: np.ndarray, th: int = WHITE_TH, min_area: int = MIN_WHITE_AREA):
    """白光剪影的最大连通域 bbox。返回 (x, y, w, h, area) 或 None。"""
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = (g >= th).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return None
    i = 1 + int(np.argmax(st[1:, 4]))
    x, y, w, h, a = (int(v) for v in st[i])
    if a < min_area:
        return None
    return (x, y, w, h, a)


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

    return dict(shape=shape, parts=parts, scales=scales, level=lv,
                part_flag_order=shapes["part_flag_order"],
                t=round(rng.uniform(0.0, 12.56), 4),      # 两个整周期，相位随机
                target_max=float(np.clip(rng.gauss(TARGET_MEAN, TARGET_STD),
                                         TARGET_MIN, TARGET_MAX)))


def draw(r: LR.ArenaRenderer, p: dict, cx: float, cy: float,
         scale: float, opacity: float) -> np.ndarray:
    """按参数字典渲一帧。opacity=0 = 追踪段（纯折射），1 = 白光剪影。"""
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
    r.set(139, (0.0, 0.0, 0.0, 0.0))     # 形状旋转无效（6 个角度剪影 IoU 全 1.000）
    return r.render()
