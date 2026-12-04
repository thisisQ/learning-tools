"""测谎 S2 —— 环形核定位探针：整周期相减之后，用「环带核」找盘心而不是找斑块质心。

为什么换判据
------------
`probe_lie_period_synth.py` 已把 autobox 那套 `blob → 质心 → 聚类 → chain` 搬到了
离屏渲染器（零噪声、真值精确）上跑，结果和真机**几乎一模一样**：

                    有候选帧      最长连续段      链上命中真身
    真机 60fps       70%          52 帧 0.87s     —
    离屏渲染器       74%          41 帧 0.68s     0%

也就是说：**不是压缩/帧时序的域差，是候选建模错了**。真身残差是形状折射的**轮廓线**
（3~6px 细骨架），轮廓围起来是**空心**的 —— 真身中心 40×40 内掩膜像素实测为 **0**，
所以 blob 质心必然落在边缘弧段上，天生偏 55~65px，`chain()` 的"候选≈真身中心"假设
从一开始就不成立。顺带否掉用户的怀疑方向：去掉 `MORPH_OPEN` 只把最长段从 21 拉到
27 帧（远小于 1080），形态学是次要因素。

判据
----
在残差图上用**环带核**做匹配滤波（环半径 R，环宽 w），响应峰值即盘心：

    S(p) = Σ_{R-w/2 <= |q-p| <= R+w/2} R(q)

真身轮廓大致是半径 55~70 的多边形，环带正好压在轮廓上；岩石残差是零散边缘、不成环，
环带平均后互相抵消。

**结论（2026-12-04，实测否定，只在个例上成立）**
------------------------------------------------
单看一个 seed 会误判成"成了"，扫 5 个形状就现原形：

    seed  形状  target_max  最佳 R  命中(<=30px)   速度中位
      0    13      120        58      100%          117px/s
      2     1      140        50       72%          128px/s
      3     4      118        42       47%          171px/s
      1     7      120        43       32%          190px/s
      7     9      143        52       11%          160px/s

平均只有 ~50%，而且**最佳 R 与 target_max 无关**（seed0 尺寸 120 用 R=58，seed2 尺寸 140
却用 R=50）——等效半径由形状自身的几何决定（多边形 / 星形 / 细长），不是一个可标定的常数。
按 `0.44×target_max` 自适应扫 5 个系数也救不回来。

关键点：这是**离屏渲染器**上的数字——零噪声、无自转（`cb0[139]=0`，真机 `spin=-100`）。
合成域都只有 1/5 稳，真机只会更差。

真机 60fps 录屏上的实时数字（无真值，只能看速度/SNR）：

    SNR 5.5~8.9（旧记忆里「1.10 不可用」是在已报废的 r3/BitBlt 31fps 上测的，不适用）
    速度中位 127px/s（对上 spec 110），但 30% 的帧位移 >160px/s = 在跳

同批被否掉的另外两种候选建模（见 `probe_lie_period_synth.py` 与提交记录）：
窗口能量法（min(d1,d2) 滑 131 窗取最大）误差中位 88px / 命中 0%；闭合轮廓填洞取质心
一帧都检不出。

用法
----
    # 合成域：有精确真值，看命中率
    python tools/probes/probe_lie_ring.py --src synth --seeds 0 1 2

    # 真机：无真值，看速度/SNR/贴边，并导出可肉眼验证的连放视频
    python tools/probes/probe_lie_ring.py \\
        --src "C:/Users/43432/Videos/NVIDIA/Desktop/Desktop 2026.12.03 - 09.58.32.01.mp4" \\
        --period 376 --video logs/_period_synth/ring.mp4
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FPS = 60.0
SPEED_NOM = 110.0     # !devtest speed=110
GATE = 26             # 预测位置门控半径（真身 6.3s 走 691px，靠速度预测比全图搜稳）
STEP = 3              # 采样步长（帧）


def ring_kernel(R: int, w: int = 14) -> np.ndarray:
    sz = 2 * R + 2 * w + 1
    k = np.zeros((sz, sz), np.float32)
    c = sz // 2
    yy, xx = np.mgrid[0:sz, 0:sz]
    r = np.hypot(xx - c, yy - c)
    k[(r >= R - w / 2) & (r <= R + w / 2)] = 1.0
    return k / k.sum()


def ring_map(frame, ref, k, edge=40):
    """frame 与 ref 对齐后相减，过环带核。返回 (响应图, 对齐 resp)。"""
    import lie_period_probe as PP
    w2, resp, _ = PP.align_to(frame, ref)
    d = cv2.GaussianBlur(np.abs(frame.astype(np.float32) - w2.astype(np.float32)),
                         (9, 9), 0)
    d[:edge] = 0
    d[-edge:] = 0
    d[:, :edge] = 0
    d[:, -edge:] = 0
    return cv2.filter2D(d, -1, k), resp


def track(maps, gate=GATE, alpha=0.25, v_nom=SPEED_NOM, step=STEP, fps=FPS):
    """带速度预测门控的极简跟踪。maps: 按时间序的响应图列表。

    返回 [(x, y, snr, on_edge)]。起点取第一帧全局峰。
    """
    h, w = maps[0].shape
    dt = step / fps
    _, _, _, ml = cv2.minMaxLoc(maps[0])
    prev = np.array(ml, float)
    vel = np.zeros(2)
    out = [(prev[0], prev[1], -1.0, False)]
    for m in maps[1:]:
        med = max(float(np.median(m[m > 0])), 1e-6)
        pred = prev + vel * dt
        x0 = int(round(pred[0])) - gate
        y0 = int(round(pred[1])) - gate
        x0 = max(0, min(w - 2 * gate - 1, x0))
        y0 = max(0, min(h - 2 * gate - 1, y0))
        sub = m[y0:y0 + 2 * gate + 1, x0:x0 + 2 * gate + 1]
        _, mv, _, ml2 = cv2.minMaxLoc(sub)
        on_edge = ml2[0] in (0, 2 * gate) or ml2[1] in (0, 2 * gate)
        cand = np.array([ml2[0] + x0, ml2[1] + y0], float)
        v_new = (cand - prev) / dt
        if np.linalg.norm(v_new) > 3 * v_nom:      # 跳变保护：>330px/s 只信预测
            v_new = vel
        vel = (1 - alpha) * vel + alpha * v_new
        prev = cand
        out.append((cand[0], cand[1], mv / med, bool(on_edge)))
    return out


def report(tr, step=STEP, fps=FPS, truth=None, tag=""):
    pts = np.array([[x, y] for x, y, _, _ in tr], float)
    step_px = np.hypot(*(np.diff(pts, axis=0).T))
    spd = step_px / (step / fps)
    snr = np.array([s for _, _, s, _ in tr])[1:]
    edge = np.mean([e for _, _, _, e in tr])
    print("  %s样本 %d  速度中位 %.0fpx/s  p90 %.0f  >160px/s 占 %.0f%%"
          % (tag, len(tr), np.median(spd), np.percentile(spd, 90),
             100 * np.mean(spd > 160)))
    print("  %sSNR 中位 %.1f p10 %.1f   贴边 %.0f%%   坐标范围 x[%.0f,%.0f] y[%.0f,%.0f]"
          % (tag, np.median(snr), np.percentile(snr, 10), 100 * edge,
             pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()))
    if truth is not None:
        d = np.hypot(pts[:, 0] - truth[:len(pts), 0], pts[:, 1] - truth[:len(pts), 1])
        print("  %s真值误差 中位 %.1f  p90 %.1f   命中(<=30px) %.0f%%"
              % (tag, np.median(d), np.percentile(d, 90), 100 * np.mean(d <= 30)))
    return pts


def run_synth(seeds, radii, step=STEP, refs=2):
    import probe_lie_period_synth as S
    P = int(round(2 * np.pi * FPS))
    n = refs * P + int(12 * FPS)
    for seed in seeds:
        frames, pos, p = S.render_series(seed, n, fps=FPS)
        print("\n=== 合成 seed %d  shape=%s  周期 P=%d ===" % (seed, p["shape"], P))
        t_list = list(range(refs * P, n, step))
        for R in radii:
            k = ring_kernel(R)
            maps = []
            for t in t_list:
                refs_l = S.residuals(frames, t, P, refs)
                if not refs_l:
                    maps.append(np.zeros(frames.shape[1:], np.float32))
                    continue
                m = np.minimum.reduce([r[0] for r in refs_l])
                maps.append(cv2.filter2D(m, -1, k))
            tr = track(maps, step=step)
            report(tr, step=step, truth=pos[t_list], tag="R=%-2d " % R)
        del frames, pos


def run_real(src, crop, period, radii, step=STEP, video=""):
    import lie_period_probe as PP
    frames, fps, names, cd, used = PP.load_frames(src, crop, fps=FPS, gray=True)
    P = period
    print("读入 %d 帧  fps %.1f  crop %s  倒计时帧 %d" % (len(frames), fps, used, cd.sum()))
    t_list = [t for t in range(P + 60, len(frames) - 1, step)
              if not cd[t] and not cd[t - P]]
    print("可用追踪样本 %d 帧（%.1fs）" % (len(t_list), (t_list[-1] - t_list[0]) / fps))
    out_v = None
    if video:
        h, w = frames.shape[1:]
        out_v = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    for R in radii:
        k = ring_kernel(R)
        maps = []
        for t in t_list:
            m, _ = ring_map(frames[t], frames[t - P], k)
            maps.append(m)
        tr = track(maps, step=step)
        report(tr, step=step, tag="R=%-2d " % R)
        if out_v is not None:
            for t, (x, y, s, _) in zip(t_list, tr):
                vis = cv2.cvtColor(frames[t], cv2.COLOR_GRAY2BGR)
                cv2.circle(vis, (int(x), int(y)), R, (0, 255, 0), 2)
                cv2.circle(vis, (int(x), int(y)), 3, (0, 0, 255), -1)
                cv2.putText(vis, "R=%d t=%d snr=%.1f" % (R, t, s), (12, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                out_v.write(vis)
    if out_v is not None:
        out_v.release()
        print("视频 -> %s" % video)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="synth", help="synth 或视频/目录")
    ap.add_argument("--crop", default="", help="真机裁切 x,y,w,h")
    ap.add_argument("--period", type=int, default=376)
    ap.add_argument("--radii", type=int, nargs="*", default=[52, 58, 65])
    ap.add_argument("--seeds", type=int, nargs="*", default=[0])
    ap.add_argument("--step", type=int, default=STEP)
    ap.add_argument("--video", default="")
    a = ap.parse_args(argv)
    if a.src == "synth":
        run_synth(a.seeds, a.radii, step=a.step)
    else:
        crop = None
        if a.crop:
            import lie_period_probe as PP
            crop = PP.parse_crop(a.crop)
        run_real(a.src, crop, a.period, a.radii, step=a.step, video=a.video)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
