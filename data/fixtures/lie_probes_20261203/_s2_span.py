# 【探针】S2 判定 3：背景对齐所需的最短时间跨度（决定前 5s 盲区大小）
#
# 已知：F120 与 F327（相隔 207 帧 ≈ 两周期）像素级完全相同 → 背景严格周期化。
# 若相位相关在任意跨度上都能给出可信的全局位移，则「warp 对齐后再差分」不必等整周期：
# 半周期（~103 帧）甚至更短就能用，前 5.15s 盲区可以大幅缩小。
#
# 量：以 F120 为参考，对 k = 1..120 逐帧 phaseCorrelate，记录
#     resp（可信度）/ shift（位移量）/ warp 后全局残差 / 目标位置 (670,200) 残差。
import os

import cv2
import numpy as np

R2 = "logs/lie_grab_r2"
OUT = "logs/lie_s2"
REF = 120
CX, CY, HALF = 670, 200, 40
BOTTOM = 5


def load(i):
    return cv2.imread(os.path.join(R2, "g%04d.png" % i), cv2.IMREAD_GRAYSCALE).astype(np.float32)


def align_residual(a, b):
    """a, b: gray float. 返回 (dx, dy, resp, mean_abs_diff)。"""
    win = cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F)
    (dx, dy), resp = cv2.phaseCorrelate(a, b, win)
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    bw = cv2.warpAffine(b, M, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR,
                        borderMode=cv2.BORDER_REPLICATE)
    d = np.abs(a - bw)
    d[a.shape[0] - BOTTOM:, :] = 0
    return dx, dy, resp, float(d.mean())


def main():
    ref = load(REF)
    print("ref = F%d  %s" % (REF, ref.shape))
    print(" k   frame   dx     dy   |shift|  resp   warp_resid  target_resid")
    rows = []
    for k in list(range(1, 21)) + list(range(25, 121, 5)):
        f = REF + k
        p = os.path.join(R2, "g%04d.png" % f)
        if not os.path.exists(p):
            continue
        img = load(f)
        dx, dy, resp, resid = align_residual(ref, img)
        # 目标位置残差单独看
        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        iw = cv2.warpAffine(img, M, (ref.shape[1], ref.shape[0]),
                            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        t = np.abs(ref[CY - HALF:CY + HALF, CX - HALF:CX + HALF]
                   - iw[CY - HALF:CY + HALF, CX - HALF:CX + HALF]).mean()
        rows.append((k, np.hypot(dx, dy), resp, resid, t))
        print("%4d %6d %6.2f %6.2f %7.2f  %.3f  %9.2f  %9.2f"
              % (k, f, dx, dy, np.hypot(dx, dy), resp, resid, t))

    print("\n读数提示：")
    print("  resp 低（<0.45）或 |shift| 超过 2px 的跨度上，相位相关不可信，必须靠 warp 补偿。")
    print("  若 target_resid 在 k≈103（半/整周期）处与 warp_resid 同量级 → 目标也随背景对齐 = 那里没有目标。")

    # 残差曲线图
    canvas = np.zeros((260, 700, 3), np.uint8)
    ks = [r[0] for r in rows]
    mx = max(r[3] for r in rows) + 1e-6
    for i in range(1, len(rows)):
        x0 = int(20 + (ks[i - 1] / max(ks)) * 650)
        x1 = int(20 + (ks[i] / max(ks)) * 650)
        y0 = int(240 - rows[i - 1][3] / mx * 200)
        y1 = int(240 - rows[i][3] / mx * 200)
        cv2.line(canvas, (x0, y0), (x1, y1), (0, 255, 0), 1)
        y0t = int(240 - rows[i - 1][4] / mx * 200)
        y1t = int(240 - rows[i][4] / mx * 200)
        cv2.line(canvas, (x0, y0t), (x1, y1t), (0, 0, 255), 1)
    cv2.putText(canvas, "warp residual (green) / target core residual (red) vs k",
                (20, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    p = os.path.join(OUT, "s2_resid_vs_k.png")
    cv2.imwrite(p, canvas)
    print("写出 %s" % p)


if __name__ == "__main__":
    main()
