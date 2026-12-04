"""破闭环自锁：用「一周期前我自己选的那个峰」认鬼影，而不是靠 hist 抹洞。

背景（本轮实测）：
  probe_peak_prec 在 rec_success 上给出两条曲线 ——
    oracle（hist 灌真值）  err50 39px   40px 50.7%  55px 60.7%
    closed（hist 灌自己）  err50 190px  40px 34.8%  55px 36.2%
  差距不是判据精度，是**闭环自锁**：某一帧挑到鬼影后，hist[t-P] 记的是
  鬼影位置，下一周期抹洞就抹空，真鬼影还在，于是永远追鬼影（err≈|p(t)-p(t-P)|
  ≈190px）。实机第 4 局 38.0% 正落在这条 closed 曲线上。

本探针测另一条路（不用 hist 抹洞，用峰值自身的一周期一致性）：
  鬼影在 t 时刻的位置 = 真身在 t-P 的位置（实测 p50 21px）。
  所以「与我自己 P 秒前选的那个峰重合的那个峰，就是鬼影」——排除它，
  剩下的按常速外推（真身 ~1.1px/帧）挑。

只读诊断，不动 core。
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from core.lie.detector import DiscMatchDetector          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
D = os.path.join(ROOT, "logs", "rec_success")
P = 376                                  # 59.9fps 下的整周期帧数
LO, HI = 376, 1460                       # judge_gray 数组下标（对应 rec 376..1460）


def _pick(peaks, prev_choice, pred, ghost_r, use_rule=True):
    """从候选峰里挑真身。返回 (x, y, 用了哪条规则)。"""
    if not peaks:
        return None
    idx = list(range(len(peaks)))
    tag = "score"
    if use_rule and prev_choice is not None and len(idx) > 1:
        d = [np.hypot(peaks[k][0] - prev_choice[0],
                      peaks[k][1] - prev_choice[1]) for k in idx]
        j = int(np.argmin(d))
        if d[j] <= ghost_r:
            idx.remove(j)                # 与 P 秒前自己选的峰重合 → 判为鬼影
            tag = "pair"
    if pred is not None:
        k = min(idx, key=lambda k: np.hypot(peaks[k][0] - pred[0],
                                            peaks[k][1] - pred[1]))
        if tag == "pair":
            return peaks[k][0], peaks[k][1], "pair+pred"
        return peaks[k][0], peaks[k][1], "pred"
    k = max(idx, key=lambda k: peaks[k][2])
    return peaks[k][0], peaks[k][1], tag


def run(ghost_r=45.0):
    cross = np.load(os.path.join(D, "judge_cross_1544_3004.npy"))
    gray = np.load(os.path.join(D, "judge_gray_1544_3004.npy"))
    tx, ty = cross[:, 1].astype(float), cross[:, 2].astype(float)
    has = cross[:, 0] > 0

    det = DiscMatchDetector(period=P, ksize=111, resp_min=0.5, blank_r=0)
    peaks = []
    for i in range(len(gray)):
        bgr = np.repeat(gray[i][:, :, None], 3, axis=2)
        c = det.detect(bgr, i / 59.9)
        peaks.append([(float(q.cx), float(q.cy), float(q.conf)) for q in c]
                     if i >= LO - P else [])

    print("帧 %d  真值可用 %d  候选峰平均 %.1f 个/帧"
          % (len(gray), has.sum(),
             np.mean([len(p) for p in peaks[LO:HI + 1] if p])))

    for tag, use_rule in (("baseline 取分数最高", False), ("pair 规则", True)):
        chosen, kinds = {}, {}
        for i in range(len(gray)):
            if not peaks[i]:
                continue
            prev = chosen.get(i - P)
            pred = None
            if i - 1 in chosen and i - 2 in chosen:
                pred = (2 * chosen[i - 1][0] - chosen[i - 2][0],
                        2 * chosen[i - 1][1] - chosen[i - 2][1])
            r = _pick(peaks[i], prev, pred, ghost_r, use_rule)
            chosen[i] = (r[0], r[1])
            kinds[i] = r[2]

        idx = [i for i in range(LO, HI + 1) if i in chosen and has[i]]
        e = np.array([np.hypot(chosen[i][0] - tx[i], chosen[i][1] - ty[i])
                      for i in idx])
        cov = len(idx) / float(int(has[LO:HI + 1].sum()))
        from collections import Counter
        print("\n%-18s 覆盖 %.1f%%  err50 %5.1f  err90 %6.1f"
              % (tag, 100 * cov, np.median(e), np.percentile(e, 90)))
        for t in (40, 55, 70, 90, 110, 130):
            print("   %4dpx  %5.1f%%" % (t, 100.0 * (e <= t).mean()), end="")
        print()
        print("   规则分布:", dict(Counter(kinds[i] for i in idx)))


def main():
    ap_r = 45.0
    if len(sys.argv) > 1:
        ap_r = float(sys.argv[1])
    run(ap_r)


if __name__ == "__main__":
    main()
