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


def clean_base(frame_paths, hole_center, hole_r=95):
    """取一张真实帧做底图，并把它自己那处真目标用「半周期帧」的同一块填掉。

    F120 / F223 背景相位差半周期，但实测整幅相位相关 shift < 2px，
    所以可以直接用后者的同位置像素盖掉前者身上的目标。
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
    if a.preview:
        preview(a)
    else:
        build_parser().print_help()
