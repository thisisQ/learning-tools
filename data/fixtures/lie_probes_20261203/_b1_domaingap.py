"""定位域差距来源：背景 vs 目标外观。

三个对照：
  A 合成图（训练同分布）            —— 已知能检出，基线
  B 真实帧 + 在该帧上合成一个目标    —— 背景真、目标假
  C 合成底图 + 贴一块真实目标        —— 背景假、目标真

判决：
  B 检出 / C 不检出 -> 模型靠"目标外观"辨别，且它学的那个外观和真实不符
  B 不检出 / C 检出  -> 模型靠"背景纹理"辨别（底图单一的直接后果）
  两者都不检出        -> 两者都偏
"""
import os
import sys

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from synth_lie import (RefractParams, apply_target, clean_base, load_sdf,  # noqa: E402
                       sdf_to_frame)

GRAB = os.path.join(ROOT, "logs", "lie_grab_r2")
W = os.path.join(ROOT, "runs/detect/logs/lie_runs/lie_s2/weights/best.pt")
# 真值：F223 目标 bbox（F120 vs F223 差分 + 实测）
RT = (601, 138, 138, 131)


def pred(model, img, tag):
    r = model.predict(img, imgsz=576, conf=0.001, verbose=False)[0]
    n = len(r.boxes)
    mx = float(r.boxes.conf.max()) if n else 0.0
    best = None
    if n:
        k = int(np.argmax(r.boxes.conf.cpu().numpy()))
        best = r.boxes.xyxy.cpu().numpy()[k]
    print("  %-22s n=%-3d maxconf=%.4f  top1=%s" %
          (tag, n, mx, "None" if best is None else "(%.0f,%.0f,%.0f,%.0f)" % tuple(best)))
    return mx, best


def main():
    from ultralytics import YOLO
    model = YOLO(W)

    base = clean_base([os.path.join(GRAB, "g0120.png"), os.path.join(GRAB, "g0223.png")],
                      (98, 183))
    real = cv2.imread(os.path.join(GRAB, "g0223.png"), cv2.IMREAD_COLOR)
    sdf = load_sdf(13)

    print("[A] 合成图基线")
    f = sdf_to_frame(sdf, base.shape[:2], (450, 250), 1.0, 30.0)
    syn = apply_target(base, f, RefractParams(mode="rim", strength=2.2,
                                              stroke=24, shadow=17),
                       np.random.default_rng(3))
    pred(model, syn, "synth on clean base")

    print("\n[B] 真实帧 + 合成目标（背景真、目标假）")
    f2 = sdf_to_frame(sdf, real.shape[:2], (300, 300), 1.0, 60.0)
    real_syn = apply_target(real, f2, RefractParams(mode="rim", strength=2.2,
                                                   stroke=24, shadow=17),
                            np.random.default_rng(4))
    pred(model, real_syn, "real bg + synth tgt")

    print("\n[C] 合成底图 + 真实目标块（背景假、目标真）")
    syn_real = base.copy()
    x, y, w, h = RT
    patch = real[y:y + h, x:x + w]
    dx, dy = 420 - x, 230 - y
    syn_real[dy:dy + h, dx:dx + w] = patch
    pred(model, syn_real, "clean bg + real tgt")

    print("\n[D] 原始真实帧（对照）")
    pred(model, real, "real frame")

    # 再看一件事：模型对"亮度/对比度归一化"是否敏感
    print("\n[E] 真实帧做亮度对齐后（把 F223 的均值/方差拉到与合成图一致）")
    g1 = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g2 = cv2.cvtColor(syn, cv2.COLOR_BGR2GRAY).astype(np.float32)
    print("      real mean %.1f std %.1f  |  synth mean %.1f std %.1f"
          % (g1.mean(), g1.std(), g2.mean(), g2.std()))
    k = g2.std() / max(g1.std(), 1e-6)
    b = g2.mean() - g1.mean() * k
    norm = np.clip(real.astype(np.float32) * k + b, 0, 255).astype(np.uint8)
    pred(model, norm, "real (mean/std matched)")

    outdir = os.path.join(ROOT, "logs", "lie_s2")
    os.makedirs(outdir, exist_ok=True)
    tiles = [syn, real_syn, syn_real, real, norm]
    lbl = ["A synth", "B realbg+syn", "C cleanbg+real", "D real", "E real norm"]
    sm = []
    for t, s in zip(tiles, lbl):
        z = cv2.resize(t, (375, 250), interpolation=cv2.INTER_AREA)
        cv2.rectangle(z, (0, 0), (z.shape[1] - 1, 18), (0, 0, 0), -1)
        cv2.putText(z, s, (4, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
        sm.append(z)
    gap = np.full((250, 6, 3), 255, np.uint8)
    cv2.imwrite(os.path.join(outdir, "domain_gap.png"),
                np.hstack([sm[0], gap, sm[1], gap, sm[2], gap, sm[3], gap, sm[4]]))
    print("\n图 -> logs/lie_s2/domain_gap.png")


if __name__ == "__main__":
    main()
