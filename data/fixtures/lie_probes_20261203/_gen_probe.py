"""只读探针：确认 cb0[139].x=旋转角、opacity 对目标的影响、标签 bbox 来源。

跑法: python data/fixtures/lie_probes_20261203/_gen_probe.py
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "tools"))
import numpy as np, cv2
import lie_render as LR

SH = json.load(open(os.path.join(LR.ASSETS, "shapes.json"), encoding="utf-8"))


def setup(r, lv, shape, parts, scales, scale, cx=375, cy=250, opacity=1.0, t=3.0, angle=0.0):
    l = SH["difficulty"][lv]
    r.clear_cb()
    r.set_canvas()
    r.set_time(t)
    r.set_target(cx, cy, opacity)
    r.set_shape(shape, parts=parts, scales=scales, noise=l["noise"], scale=scale)
    f = np.zeros(4, dtype="f4")
    for k in SH["part_flag_order"][: int(l["flags"])]:
        f[k] = 1.0
    r.set(132, f)
    r.set(133, (2.0, l["field1c"], 0.0, 0.0))
    r.set(134, (0.0, 0.0, 0.0, 0.0))
    r.set(139, (angle, 0.0, 0.0, 0.0))      # 假设：旋转角
    return r.render()


def white_mask(img, th=200):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    m = (g > th).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None, None
    k = 1 + int(np.argmax(st[1:, 4]))
    return (lab == k).astype(np.uint8), tuple(int(x) for x in st[k])


def iou(a, b):
    i = int((a & b).sum()); u = int((a | b).sum())
    return i / u if u else 0.0


def main():
    r = LR.ArenaRenderer()
    try:
        print("=== 1) cb0[139].x 是不是旋转角（opacity=1 白光剪影）===")
        base = None
        for ang in (0.0, 0.3, 0.6, 0.9, 1.2, 1.57):
            img = setup(r, 0, 4, [0, 1, 2, 3], [1, 1, 1, 1], 0.05, angle=ang)
            m, st = white_mask(img)
            if m is None:
                print("  ang %.2f  no mask" % ang); continue
            if base is None:
                base = m
                print("  ang %.2f  bbox=%s  area=%d  (基准)" % (ang, st[2:4], st[4]))
            else:
                print("  ang %.2f  bbox=%s  area=%d  IoU(vs ang0)=%.3f"
                      % (ang, st[2:4], st[4], iou(base, m)))

        print("\n=== 2) opacity=0 时目标是否还画（跟'无目标'比）===")
        cfg = dict(lv=0, shape=4, parts=[0, 1, 2, 3], scales=[1, 1, 1, 1], scale=0.05)
        off = setup(r, cfg["lv"], cfg["shape"], cfg["parts"], cfg["scales"], cfg["scale"],
                    cx=-2000, cy=-2000, opacity=0.0)          # 目标踢到画面外 = 无目标
        on0 = setup(r, cfg["lv"], cfg["shape"], cfg["parts"], cfg["scales"], cfg["scale"], opacity=0.0)
        on1 = setup(r, cfg["lv"], cfg["shape"], cfg["parts"], cfg["scales"], cfg["scale"], opacity=1.0)
        d0 = np.abs(on0.astype(np.int16) - off.astype(np.int16)).max(axis=2)
        d1 = np.abs(on1.astype(np.int16) - off.astype(np.int16)).max(axis=2)
        print("  opacity=0 vs 无目标:  最大差 %3d   差>10 的像素 %6d  (中心 200x200 内 %d)"
              % (d0.max(), (d0 > 10).sum(), (d0[150:350, 275:475] > 10).sum()))
        print("  opacity=1 vs 无目标:  最大差 %3d   差>10 的像素 %6d  (中心 200x200 内 %d)"
              % (d1.max(), (d1 > 10).sum(), (d1[150:350, 275:475] > 10).sum()))
        cv2.imwrite("logs/lie_real_peek/gen_off.png", cv2.cvtColor(off, cv2.COLOR_RGB2BGR))
        cv2.imwrite("logs/lie_real_peek/gen_op0.png", cv2.cvtColor(on0, cv2.COLOR_RGB2BGR))
        cv2.imwrite("logs/lie_real_peek/gen_op1.png", cv2.cvtColor(on1, cv2.COLOR_RGB2BGR))
        cv2.imwrite("logs/lie_real_peek/gen_diff0.png", cv2.applyColorMap(np.clip(d0 * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO))
        cv2.imwrite("logs/lie_real_peek/gen_diff1.png", cv2.applyColorMap(np.clip(d1 * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO))

        print("\n=== 3) 白光 bbox vs 折射影响区 bbox ===")
        for lv, sh, parts, scales, sc in ((0, 4, [0, 1, 2, 3], [1, 1, 1, 1], 0.05),
                                          (4, 4, [0, 1, 2, 3], [1, 1, 1, 1], 0.05),
                                          (4, 13, [0, 1, 2, 3], [1.2, 0.8, 1.1, 0.9], 0.06)):
            w = white_mask(setup(r, lv, sh, parts, scales, sc, opacity=1.0))[1]
            d = np.abs(setup(r, lv, sh, parts, scales, sc, opacity=0.0).astype(np.int16)
                       - setup(r, lv, sh, parts, scales, sc, cx=-2000, cy=-2000, opacity=0.0).astype(np.int16)).max(axis=2)
            ys, xs = np.where(d > 10)
            rb = (xs.min(), ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1) if len(xs) else None
            print("  lv%d sh%-2d 白光 bbox=%s  area=%d | 折射区 bbox=%s  面积比 %.2f"
                  % (lv, sh, w[2:4], w[4], rb[2:4] if rb else None,
                     (rb[2] * rb[3]) / (w[2] * w[3]) if rb else 0))
    finally:
        r.close()


if __name__ == "__main__":
    main()
