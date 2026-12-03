"""测谎小游戏 S2 —— 目标合成器。

用途
----
1. ``--preview``：在真实干净岩石底图上合成一个目标，出「合成 vs 真图」并排放大对照图
   （B-0 域验证：合成域与真实渲染域的差距是否可接受）。
2. 后续 ``--batch``（暂未实现）：批量生成 YOLO 训练图 + 标注。

实测依据（data/fixtures/lie_s2_singleframe_findings_20261203.txt）
------------------------------------------------------------
* 真目标 = 纯折射体，只位移底图、不改变亮度；
* 目标内部相对干净帧的稠密光流位移 mean 3.1px / p90 6.8px / max 9.7px，
  背景区 mean 0.4px —— 所以位移幅度上限按 ~10px 建模；
* 位移场沿空间低频变化（不是整体平移），且不同朝向的面片位移方向不同；
* 内部高频能量相对外部降 51%（spec ``band_bilinear=0.85``）→ 内部先取模糊版本再位移；
* 形状来自 ``shapes_sdf.bin``（240x240 float32 SDF，单位 = 逻辑竞技场像素，1:1），
  20 个凹多边形，eff_radius 47.8~64.8px，bbox 119~151px。
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass

import cv2
import numpy as np

ASSETS = r"D:/BeiDou_Shapes_v4_Release/shapes_sim_assets"
SDF_BIN = os.path.join(ASSETS, "shapes_sdf.bin")
SPEC = os.path.join(ASSETS, "assets_spec.json")
SDF_N = 20
SDF_W = SDF_H = 240
SDF_PX = 500.0  # SDF 归一化常数：原始值 ×500 = 竞技场像素


# ---------------------------------------------------------------- 形状资源


def load_spec() -> dict:
    with open(SPEC, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sdf(idx: int) -> np.ndarray:
    """读一个形状的有符号距离场（负=内部），**单位已换算成竞技场像素**。

    原始值按约 1/500 归一化（实测 距离变换 / |sdf| 的中位数 517，取整 500），
    所以 ×500 即为像素。
    """
    with open(SDF_BIN, "rb") as f:
        raw = f.read()
    off = 36 + SDF_N * 64  # 文件头 36B + 索引 20*64B
    arr = np.frombuffer(raw, dtype="<f4", count=SDF_N * SDF_W * SDF_H, offset=off)
    return arr.reshape(SDF_N, SDF_H, SDF_W)[idx].astype(np.float32) * SDF_PX


# ---------------------------------------------------------------- 几何


def sdf_to_frame(sdf: np.ndarray, shape, center, scale=1.0, angle=0.0) -> np.ndarray:
    """把 240x240 的 SDF 摆到整幅画面坐标系里（负=内部），外部填大正数。"""
    h, w = shape
    cx, cy = center
    # 整幅画面 -> 形状局部坐标（先平价再反旋转，再除以缩放，最后映射到 SDF 索引）
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = xs - cx
    dy = ys - cy
    ca, sa = np.cos(np.deg2rad(-angle)), np.sin(np.deg2rad(-angle))
    lx = (ca * dx - sa * dy) / max(scale, 1e-3)
    ly = (sa * dx + ca * dy) / max(scale, 1e-3)
    # SDF 图心 = (SDF_W/2, SDF_H/2)
    mx = (lx + SDF_W / 2.0).astype(np.float32)
    my = (ly + SDF_H / 2.0).astype(np.float32)
    out = cv2.remap(sdf, mx, my, interpolation=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=1e3)
    return out


# ---------------------------------------------------------------- 折射场


@dataclass
class RefractParams:
    # 三个分量，按 mode 组合
    amp_wave: float = 4.0        # 低频波动（整体性的错位）
    amp_facet: float = 4.0       # 面片法向（SDF 梯度在面片内近似常数 -> 硬接缝）
    amp_rim: float = 18.0        # 边界法向，随深度指数衰减（产生边界一圈去相关带）
    rim_tau: float = 8.0        # 边界分量衰减长度 px
    wavelength: float = 165.0    # 波动分量空间波长 px
    blur_sigma: float = 0.8      # 内部轻微模糊（重模糊会毁掉真目标的锐利双线，实测不成立）
    mix: float = 1.0             # 模糊版本权重
    darken: float = 0.0          # 内部整体压暗（实测内部比底图暗 4~6）
    strength: float = 1.0        # 全局幅度倍率（批量造数据时应随机 0.8~2.5，覆盖真实差异强度）
    stroke: float = 14.0         # 边界内侧 2px 提亮（真实渲染的浮雕双边效果）
    shadow: float = 10.0         # 边界外侧 4px 压暗
    mode: str = "mix"            # wave | facet | rim | mix


def refract_field(sdf_full: np.ndarray, shape, rng: np.random.Generator,
                  p: RefractParams):
    """生成 (dx, dy) 位移场。只在形状内部有意义，外部强制 0。"""
    h, w = shape
    scale = p.strength
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    ph = rng.uniform(0, 2 * np.pi, 4)
    lam = p.wavelength * rng.uniform(0.85, 1.15)
    aw = p.amp_wave * scale * rng.uniform(0.75, 1.25)
    # 1) 低频波动：x 方向位移随 y 变、y 方向位移随 x 变（斜向波，避免可分性太强）
    dx_w = aw * np.sin(2 * np.pi * xs / lam + ph[0]) + 0.5 * aw * np.sin(
        2 * np.pi * ys / (lam * 1.37) + ph[1])
    dy_w = aw * np.sin(2 * np.pi * ys / lam + ph[2]) + 0.5 * aw * np.sin(
        2 * np.pi * xs / (lam * 1.61) + ph[3])

    # 2) 面片法向：SDF 梯度方向（凹多边形内部近似分片常数 -> 硬接缝）
    gx = cv2.Sobel(sdf_full, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(sdf_full, cv2.CV_32F, 0, 1, ksize=3)
    n = np.hypot(gx, gy) + 1e-6
    nx, ny = gx / n, gy / n
    af = p.amp_facet * scale * rng.uniform(0.7, 1.3)
    dx_f = af * nx
    dy_f = af * ny

    # 3) 边界法向 + 深度衰减：实测「去相关带」只出现在边界约 13px 宽的环里
    tau = max(2.0, p.rim_tau * rng.uniform(0.8, 1.2))
    ar = p.amp_rim * scale * rng.uniform(0.7, 1.3) * rng.choice([-1.0, 1.0])
    decay = np.exp(-np.abs(sdf_full) / tau)
    dx_r = ar * nx * decay
    dy_r = ar * ny * decay

    if p.mode == "wave":
        dx, dy = dx_w + dx_f, dy_w + dy_f
    elif p.mode == "facet":
        # 纯面片法向：每个面片取一个常数位移 -> 内部被折线切成若干块，边界与外部的错位最大
        dx, dy = dx_f, dy_f
    elif p.mode == "rim":
        dx, dy = dx_r + 0.3 * dx_f, dy_r + 0.3 * dy_f
    else:
        dx, dy = dx_w + dx_f + dx_r, dy_w + dy_f + dy_r

    inside = sdf_full < 0
    return (dx * inside).astype(np.float32), (dy * inside).astype(np.float32)


def apply_target(base: np.ndarray, sdf_full: np.ndarray, p: RefractParams,
                 rng: np.random.Generator) -> np.ndarray:
    """把折射体合成到 base 上，返回新图。"""
    h, w = base.shape[:2]
    inside = sdf_full < 0

    sig = p.blur_sigma * rng.uniform(0.85, 1.15)
    coarse = cv2.GaussianBlur(base, (0, 0), sig)

    dx, dy = refract_field(sdf_full, (h, w), rng, p)
    # 位移边界处做一次 1px 羽化，避免硬零边界产生锯齿状台阶（真实渲染是双线性采样的）
    k = np.ones((3, 3), np.uint8)
    inside_u8 = inside.astype(np.uint8)
    eroded = cv2.erode(inside_u8, k).astype(bool)
    dx *= eroded
    dy *= eroded

    xs, ys = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    warped = cv2.remap(coarse, xs + dx, ys + dy, interpolation=cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_REFLECT)

    out = base.astype(np.float32)
    blend = p.mix * warped.astype(np.float32) + (1 - p.mix) * out
    if p.darken:
        blend -= p.darken
    blend = np.clip(blend, 0, 255)
    out[inside] = blend[inside]
    out = out.astype(np.uint8)

    if p.stroke or p.shadow:
        band_in = ((sdf_full > -2.5) & inside).astype(np.float32)[..., None]
        band_out = ((sdf_full >= 0) & (sdf_full < 4.5)).astype(np.float32)[..., None]
        f = out.astype(np.float32) + p.stroke * band_in - p.shadow * band_out
        out = np.clip(f, 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------- 底图


def clean_base(frame_paths, hole_center, hole_r=88):
    """取一张真实帧做底图，并把它自己那处真目标用「同相位帧」的同一块填掉。

    F120 / F223 / F327 三帧背景**完全同相位**（整周期 ~103 帧，=6.28s，
    对上 spec 的 bg_omega_rad_s=1.0），两两局部 NCC 可达 1.000、差分只剩目标 blob，
    所以可以直接用后者的同位置像素盖掉前者身上的目标。

    注意：除了这三帧以外的任意两帧背景都**对不上**（实测全幅搜最优平移 ncc 仅 0.2~0.6），
    背景是 ExactR0xyWave 波场而不是刚体平移，所以底图无法靠平移合成，
    只能用这一张 + 随机裁窗/小位移来造多样性。
    """
    a = cv2.imread(frame_paths[0], cv2.IMREAD_COLOR)
    b = cv2.imread(frame_paths[1], cv2.IMREAD_COLOR)
    if a is None or b is None:
        raise SystemExit("底图读取失败：%s" % frame_paths)
    if b.shape != a.shape:
        raise SystemExit("两张底图尺寸不一致")
    h, w = a.shape[:2]
    y0, y1 = max(0, hole_center[1] - hole_r), min(h, hole_center[1] + hole_r)
    x0, x1 = max(0, hole_center[0] - hole_r), min(w, hole_center[0] + hole_r)
    a[y0:y1, x0:x1] = b[y0:y1, x0:x1]
    return a


# ---------------------------------------------------------------- 预览


def _zoom(img, k, label=""):
    z = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
    if label:
        cv2.rectangle(z, (0, 0), (z.shape[1] - 1, 20), (0, 0, 0), -1)
        cv2.putText(z, label, (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (255, 255, 255), 1, cv2.LINE_AA)
    return z


def preview(args):
    rng = np.random.default_rng(args.seed)
    base = clean_base([args.frame_a, args.frame_b], tuple(args.hole))
    sdf = load_sdf(args.shape)
    p = RefractParams(amp_wave=args.amp, amp_facet=args.amp_facet,
                      amp_rim=args.rim, rim_tau=args.tau, wavelength=args.wave_len,
                      blur_sigma=args.blur, mix=args.mix, darken=args.darken,
                      stroke=args.stroke, shadow=args.shadow, mode=args.mode,
                      strength=args.strength)
    sdf_full = sdf_to_frame(sdf, base.shape[:2], args.at, args.scale, args.angle)
    synth = apply_target(base, sdf_full, p, rng)

    real = cv2.imread(args.frame_real, cv2.IMREAD_COLOR)
    if real is None:
        raise SystemExit("真图读取失败：%s" % args.frame_real)

    # 真图也做同样的全局对齐（F120/F223 差 0.8px），保证两块可比
    ref_g = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY).astype(np.float32)
    real_g = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY).astype(np.float32)
    win = cv2.createHanningWindow((real_g.shape[1], real_g.shape[0]), cv2.CV_32F)
    (sx, sy), _ = cv2.phaseCorrelate(ref_g, real_g, win)
    real = cv2.warpAffine(real, np.float32([[1, 0, -sx], [0, 1, -sy]]),
                          (real.shape[1], real.shape[0]))

    S = args.win
    cx, cy = args.at
    def cut(img):
        return img[cy - S:cy + S, cx - S:cx + S]

    k = max(1, 700 // (2 * S))
    a = _zoom(cut(real), k, "REAL %s" % os.path.basename(args.frame_real))
    b = _zoom(cut(synth), k, "SYNTH shape%d" % args.shape)
    c = _zoom(cut(base), k, "BASE clean")
    gap = np.full((a.shape[0], 6, 3), 255, np.uint8)
    panel = np.hstack([c, gap, a, gap, b])

    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, "b0_synth_vs_real.png")
    cv2.imwrite(out, panel)
    print("saved:", out, panel.shape)

    # 量化：合成块 vs 真块、以及两块各自与干净底图的差异能量
    ga = cv2.cvtColor(cut(real), cv2.COLOR_BGR2GRAY).astype(np.float32)
    gb = cv2.cvtColor(cut(synth), cv2.COLOR_BGR2GRAY).astype(np.float32)
    gc = cv2.cvtColor(cut(base), cv2.COLOR_BGR2GRAY).astype(np.float32)
    print("mean|real-base| = %.2f   mean|synth-base| = %.2f   mean|synth-real| = %.2f"
          % (np.abs(ga - gc).mean(), np.abs(gb - gc).mean(), np.abs(gb - ga).mean()))

    # 变体sheet：随机形状/位置/角度，检查「类内多样性」而不是只对一个样本过拟合
    tiles = []
    for i in range(6):
        idx = int(rng.integers(0, 20))
        cxx = int(rng.integers(150, 600))
        cyy = int(rng.integers(140, 360))
        ang = float(rng.uniform(0, 360))
        f2 = sdf_to_frame(load_sdf(idx), base.shape[:2], (cxx, cyy), 1.0, ang)
        im = apply_target(base, f2, p, rng)
        S2 = 80
        tiles.append(_zoom(im[cyy - S2:cyy + S2, cxx - S2:cxx + S2], 3,
                           "s%d (%d,%d) %d deg" % (idx, cxx, cyy, int(ang))))
    gap2 = np.full((tiles[0].shape[0], 6, 3), 255, np.uint8)
    sheet = np.hstack([tiles[0], gap2, tiles[1], gap2, tiles[2]])
    sheet2 = np.hstack([tiles[3], gap2, tiles[4], gap2, tiles[5]])
    gp = np.full((6, sheet.shape[1], 3), 255, np.uint8)
    cv2.imwrite(os.path.join(args.outdir, "b0_variety.png"), np.vstack([sheet, gp, sheet2]))
    print("saved:", os.path.join(args.outdir, "b0_variety.png"))


# ---------------------------------------------------------------- 批量合成


def make_crosshair(size=34):
    """按实测参数画一个绿准星（34x34、面积 427、BGR≈(3,236,109)）。

    直接从真实帧抠会带一圈岩石底色雾（alpha 羽化把周围像素也贴上去了），
    程序画反而干净，且遮挡效果一致 —— 目的是让模型别把准星当特征。
    """
    s = size
    img = np.zeros((s, s, 3), np.uint8)
    a = np.zeros((s, s), np.uint8)
    c = (s // 2, s // 2)
    col = (3, 236, 109)
    cv2.circle(img, c, 14, col, 2, cv2.LINE_AA)
    cv2.circle(a, c, 14, 255, 2, cv2.LINE_AA)
    cv2.line(img, (c[0] - 6, c[1]), (c[0] + 6, c[1]), col, 2, cv2.LINE_AA)
    cv2.line(img, (c[0], c[1] - 6), (c[0], c[1] + 6), col, 2, cv2.LINE_AA)
    cv2.circle(img, c, 2, col, -1, cv2.LINE_AA)
    cv2.line(a, (c[0] - 6, c[1]), (c[0] + 6, c[1]), 255, 2, cv2.LINE_AA)
    cv2.line(a, (c[0], c[1] - 6), (c[0], c[1] + 6), 255, 2, cv2.LINE_AA)
    cv2.circle(a, c, 2, 255, -1, cv2.LINE_AA)
    return img, a


def grab_crosshair(frame, pad=2):
    """从真实帧里抠一个绿准星（带 alpha）。保留给需要真实纹理的场合。"""
    b, g, r = cv2.split(frame.astype(np.int16))
    m = ((g - np.maximum(r, b) > 40) & (g > 120)).astype(np.uint8)
    if m.sum() < 30:
        return None
    ys, xs = np.nonzero(m)
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1 = min(frame.shape[1], xs.max() + pad + 1)
    y1 = min(frame.shape[0], ys.max() + pad + 1)
    crop = frame[y0:y1, x0:x1].copy()
    # 二值 alpha + 1px 羽化：羽化太宽会把周围岩石半透明贴上去，形成一眼可见的雾块
    a = cv2.GaussianBlur(m[y0:y1, x0:x1] * 255, (3, 3), 0.6)
    return crop, a


def paste_crosshair(img, ch, rng, at=None):
    crop, a = ch
    h, w = crop.shape[:2]
    H, W = img.shape[:2]
    if h >= H or w >= W:
        return img
    if at is None:
        x = int(rng.integers(0, W - w + 1))
        y = int(rng.integers(0, H - h + 1))
    else:
        x = int(np.clip(at[0] - w // 2, 0, W - w))
        y = int(np.clip(at[1] - h // 2, 0, H - h))
    roi = img[y:y + h, x:x + w].astype(np.float32)
    al = (a.astype(np.float32) / 255.0)[..., None]
    img[y:y + h, x:x + w] = np.clip(
        crop.astype(np.float32) * al + roi * (1 - al), 0, 255).astype(np.uint8)
    return img


def photometric(img, rng):
    """光度增强：亮度/对比度/gamma/轻模糊/噪声。抓屏与编码差异都靠它兜。"""
    f = img.astype(np.float32) * rng.uniform(0.88, 1.12) + rng.uniform(-10, 10)
    m = float(f.mean())
    f = (f - m) * rng.uniform(0.92, 1.10) + m
    if rng.random() < 0.45:
        f = 255.0 * np.power(np.clip(f, 0, 255) / 255.0, rng.uniform(0.88, 1.15))
    out = np.clip(f, 0, 255).astype(np.uint8)
    if rng.random() < 0.30:
        out = cv2.GaussianBlur(out, (0, 0), rng.uniform(0.3, 0.7))
    if rng.random() < 0.45:
        out = np.clip(out.astype(np.float32) +
                      rng.normal(0, rng.uniform(1.0, 3.0), out.shape),
                      0, 255).astype(np.uint8)
    return out


def jitter_base(base, rng, max_shift=12.0, max_rot=1.2, max_scale=0.03):
    """模拟相邻时刻的背景：小位移 + 微旋转缩放。

    实测背景每帧真实位移 6~11px（225px 振幅 / 6.28s），所以 ±12px 在物理上合理；
    而背景并非刚体平移（波场），大位移会造出游戏里不存在的纹理，故不做大范围平移。
    """
    h, w = base.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), rng.uniform(-max_rot, max_rot),
                                1.0 + rng.uniform(-max_scale, max_scale))
    M[0, 2] += rng.uniform(-max_shift, max_shift)
    M[1, 2] += rng.uniform(-max_shift, max_shift)
    return cv2.warpAffine(base, M, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT)


def _rand_params(args, rng) -> RefractParams:
    """每个样本抖动一圈渲染参数，避免模型只认固定强度。

    标定依据（_b1_calib.py，真值锚点 F120 vs F223）：
    目标 bbox 内 mean|Δ| 真图 34.8、边界 5px 环 27.9、内部 45.2；
    默认参数（strength 1.5 / stroke 14 / shadow 10）只能到 23.2 / 22.8 / 32.0，
    所以 stroke/shadow 基准上调到 24/17，strength 提到 1.6~2.8。
    """
    s = float(np.exp(rng.uniform(np.log(args.smin), np.log(args.smax))))
    return RefractParams(
        amp_wave=4.0 * rng.uniform(0.6, 1.4),
        amp_facet=4.0 * rng.uniform(0.6, 1.4),
        amp_rim=18.0 * rng.uniform(0.75, 1.25),
        rim_tau=8.0 * rng.uniform(0.8, 1.2),
        wavelength=165.0 * rng.uniform(0.9, 1.1),
        blur_sigma=0.8 * rng.uniform(0.8, 1.2),
        mix=1.0,
        darken=float(rng.uniform(0.0, 8.0)),
        strength=s,
        stroke=24.0 * rng.uniform(0.7, 1.3),
        shadow=17.0 * rng.uniform(0.7, 1.3),
        mode="rim" if rng.random() < 0.7 else "mix",
    )


def batch(args):
    W, H = args.size
    rng = np.random.default_rng(args.seed)

    base = clean_base([args.frame_a, args.frame_b], tuple(args.hole))
    if base.shape[1] < W or base.shape[0] < H:
        raise SystemExit("底图 %dx%d 小于目标尺寸 %dx%d" % (
            base.shape[1], base.shape[0], W, H))

    # 准星素材：程序绘制（抠真实帧会带一圈底色雾），尺寸/颜色按实测
    chs = [make_crosshair(34)]
    print("底图 %dx%d  准星 %dx%d  输出 %dx%d" % (
        base.shape[1], base.shape[0], chs[0][0].shape[1], chs[0][0].shape[0], W, H))

    img_dir = os.path.join(args.out, "images")
    lbl_dir = os.path.join(args.out, "labels")
    for split in ("train", "val"):
        os.makedirs(os.path.join(img_dir, split), exist_ok=True)
        os.makedirs(os.path.join(lbl_dir, split), exist_ok=True)

    n_val = int(round(args.batch * args.val))
    n_train = args.batch - n_val
    stats = {"pos": 0, "neg": 0, "xhair": 0, "shape": np.zeros(20, int)}
    sdf_cache = {}

    for k in range(args.batch):
        split = "val" if k >= n_train else "train"
        view = jitter_base(base, rng)
        # 随机裁窗：这一步顺带让底图上的假诱饵位置也随机化
        x0 = int(rng.integers(0, base.shape[1] - W + 1))
        y0 = int(rng.integers(0, base.shape[0] - H + 1))
        view = view[y0:y0 + H, x0:x0 + W].copy()

        labels = []
        if rng.random() >= args.neg:
            idx = int(rng.integers(0, 20))
            if idx not in sdf_cache:
                sdf_cache[idx] = load_sdf(idx)
            sdf = sdf_cache[idx]
            sc = float(rng.uniform(args.scale_min, args.scale_max))
            ang = float(rng.uniform(0.0, 360.0))
            m0 = (sdf < 0).astype(np.uint8)
            _, _, bw, bh = cv2.boundingRect(m0)
            hw, hh = bw * sc / 2.0, bh * sc / 2.0
            pad = 6.0
            if 2 * hw + 2 * pad >= W or 2 * hh + 2 * pad >= H:
                sc *= 0.6
                hw, hh = bw * sc / 2.0, bh * sc / 2.0
            cx = float(rng.uniform(hw + pad, W - hw - pad))
            cy = float(rng.uniform(hh + pad, H - hh - pad))
            sdf_full = sdf_to_frame(sdf, (H, W), (cx, cy), sc, ang)
            view = apply_target(view, sdf_full, _rand_params(args, rng), rng)
            m = (sdf_full < 0).astype(np.uint8)
            bx, by, bwd, bht = cv2.boundingRect(m)
            labels.append((bx, by, bwd, bht))
            stats["pos"] += 1
            stats["shape"][idx] += 1
        else:
            stats["neg"] += 1

        if chs and rng.random() < args.xhair:
            ch = chs[int(rng.integers(0, len(chs)))]
            at = None
            if labels and rng.random() < 0.6:
                # 实机里准星是追着目标跑的，六成概率压在目标附近，
                # 否则模型会把「有准星处」学成负样本，跟住目标时反而漏框
                bx, by, bw, bh = labels[0]
                at = (bx + bw / 2.0 + rng.uniform(-0.55, 0.55) * bw,
                      by + bh / 2.0 + rng.uniform(-0.55, 0.55) * bh)
            view = paste_crosshair(view, ch, rng, at=at)
            stats["xhair"] += 1

        view = photometric(view, rng)

        name = "lie_%06d" % k
        cv2.imwrite(os.path.join(img_dir, split, name + ".jpg"), view,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        with open(os.path.join(lbl_dir, split, name + ".txt"), "w", encoding="utf-8") as f:
            for (bx, by, bwd, bht) in labels:
                f.write("0 %.6f %.6f %.6f %.6f\n" % (
                    (bx + bwd / 2.0) / W, (by + bht / 2.0) / H,
                    bwd / float(W), bht / float(H)))

        if args.batch >= 100 and (k + 1) % max(1, args.batch // 10) == 0:
            print("  %3d%%  %d/%d" % (int(100 * (k + 1) / args.batch), k + 1, args.batch))

    yml = os.path.join(args.out, "data.yaml")
    with open(yml, "w", encoding="utf-8") as f:
        f.write("path: %s\ntrain: images/train\nval: images/val\n\n"
                "names:\n  0: target\n" % os.path.abspath(args.out).replace("\\", "/"))
    print("\n完成: train=%d val=%d  正样本=%d 负样本=%d 贴准星=%d"
          % (n_train, n_val, stats["pos"], stats["neg"], stats["xhair"]))
    used = np.nonzero(stats["shape"])[0]
    print("用到的形状 %d/20：%s" % (len(used), list(used)))
    print("data.yaml ->", yml)


def build_parser():
    ap = argparse.ArgumentParser(description="测谎目标合成器")
    ap.add_argument("--preview", action="store_true", help="出单帧并排对照图")
    ap.add_argument("--shape", type=int, default=13, help="形状索引 0..19")
    ap.add_argument("--at", type=int, nargs=2, default=[668, 190], help="目标中心 (x y)")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--angle", type=float, default=0.0)
    ap.add_argument("--amp", type=float, default=4.0, help="波动位移幅度 px")
    ap.add_argument("--amp-facet", type=float, default=4.0, help="面片法向位移幅度 px")
    ap.add_argument("--rim", type=float, default=18.0, help="边界法向位移幅度 px")
    ap.add_argument("--tau", type=float, default=8.0, help="边界位移衰减长度 px")
    ap.add_argument("--wave-len", type=float, default=165.0, help="波动空间波长 px")
    ap.add_argument("--blur", type=float, default=0.8, help="内部模糊 sigma")
    ap.add_argument("--mix", type=float, default=1.0, help="模糊版本权重")
    ap.add_argument("--darken", type=float, default=0.0, help="内部整体压暗量")
    ap.add_argument("--stroke", type=float, default=14.0, help="边界内侧提亮")
    ap.add_argument("--shadow", type=float, default=10.0, help="边界外侧压暗")
    ap.add_argument("--strength", type=float, default=1.0, help="全局幅度倍率")
    ap.add_argument("--mode", default="rim", choices=["wave", "facet", "rim", "mix"])
    ap.add_argument("--batch", type=int, default=0, help="批量生成 N 张 YOLO 训练图")
    ap.add_argument("--out", default="data/lie_yolo", help="数据集输出目录")
    ap.add_argument("--size", type=int, nargs=2, default=[576, 384],
                    help="输出 W H（3:2，32 的倍数）")
    ap.add_argument("--neg", type=float, default=0.28, help="负样本比例（不含目标）")
    ap.add_argument("--xhair", type=float, default=0.25, help="随机贴绿准星的概率")
    ap.add_argument("--val", type=float, default=0.10, help="验证集比例")
    ap.add_argument("--smin", type=float, default=1.6, help="strength 下限")
    ap.add_argument("--smax", type=float, default=2.8, help="strength 上限")
    ap.add_argument("--scale-min", type=float, default=0.92, dest="scale_min")
    ap.add_argument("--scale-max", type=float, default=1.08, dest="scale_max")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--win", type=int, default=110, help="对比窗半径 px")
    ap.add_argument("--hole", type=int, nargs=2, default=[98, 183],
                    help="底图里要填掉的真目标中心")
    ap.add_argument("--frame-a", default="logs/lie_grab_r2/g0120.png")
    ap.add_argument("--frame-b", default="logs/lie_grab_r2/g0223.png")
    ap.add_argument("--frame-real", default="logs/lie_grab_r2/g0223.png")
    ap.add_argument("--outdir", default="logs/lie_s2")
    return ap


if __name__ == "__main__":
    a = build_parser().parse_args()
    if a.batch > 0:
        batch(a)
    elif a.preview:
        preview(a)
    else:
        build_parser().print_help()
