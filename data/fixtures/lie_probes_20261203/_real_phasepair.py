"""只读探针：真实无损帧(750x500 BMP) 跨组同相位伙伴搜索
用法: python _real_phasepair.py [--queries N] [--pool N] [--ds 8]
"""
import os, re, sys, glob, time, argparse, random
import numpy as np, cv2

ROOT = r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1"

def list_groups():
    gs = sorted(d for d in os.listdir(ROOT) if d.startswith("cycle_") and os.path.isdir(os.path.join(ROOT, d)))
    out = []
    for g in gs:
        fs = glob.glob(os.path.join(ROOT, g, "*.bmp"))
        if not fs: continue
        out.append((g, sorted(fs)))
    return out

def thumb(path, ds):
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    h, w = im.shape
    t = cv2.resize(im, (w // ds, h // ds), interpolation=cv2.INTER_AREA).astype(np.float32)
    t -= t.mean()
    n = np.linalg.norm(t)
    return (t / n if n > 1e-6 else t).ravel()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", type=int, default=200)
    ap.add_argument("--pool", type=int, default=1500)
    ap.add_argument("--ds", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    random.seed(a.seed); np.random.seed(a.seed)

    t0 = time.time()
    groups = list_groups()
    allf = [(g, f) for g, fs in groups for f in fs]
    print("groups=%d  frames=%d  load+thumb..." % (len(groups), len(allf)))
    idx = list(range(len(allf)))
    random.shuffle(idx)
    sel = idx[: a.pool + a.queries]
    qsel, psel = sel[:a.queries], sel[a.queries:]
    qg = set(allf[i][0] for i in qsel)
    # 只保留与查询不同组的候选（真正的跨组）
    def build(ids):
        return np.stack([thumb(allf[i][1], a.ds) for i in ids])
    Q = build(qsel); P = build(psel)
    print("thumbs %dx%d  (%.1fs)" % (Q.shape[0], Q.shape[1], time.time()-t0))
    S = Q @ P.T                      # NCC
    # 屏蔽同组
    pg = [allf[i][0] for i in psel]; qgv = [allf[i][0] for i in qsel]
    mask = np.zeros_like(S, dtype=bool)
    for i, g in enumerate(qgv):
        mask[i] = np.array([x == g for x in pg])
    S[mask] = -9
    best = S.max(axis=1)
    print("cross-group NCC  best: min %.3f  p10 %.3f  median %.3f  max %.3f"
          % (best.min(), np.percentile(best,10), np.median(best), best.max()))
    for th in (0.90, 0.95, 0.97, 0.98, 0.99):
        print("   NCC>=%.2f : %d/%d" % (th, (best>=th).sum(), len(best)))
    # 取 top10 做全分辨率验证
    order = np.argsort(-best)[:10]
    print("\n=== top10 全分辨率复核 ===")
    for i in order:
        j = int(np.argmax(S[i]))
        ia, ib = qsel[i], psel[j]
        A = cv2.imread(allf[ia][1], cv2.IMREAD_COLOR).astype(np.int16)
        B = cv2.imread(allf[ib][1], cv2.IMREAD_COLOR).astype(np.int16)
        d = np.abs(A-B).mean()
        print("  ncc %.4f  mean|d| %6.2f   %s  <->  %s"
              % (best[i], d, os.path.basename(allf[ia][1]), os.path.basename(allf[ib][1])))

if __name__ == "__main__":
    main()
