"""只读探针 v2：真实无损帧跨组同相位伙伴搜索（跳过坏文件）
1) 索引对齐检验：不同组同一索引(同时刻)的帧差
2) 跨组全局 NCC 检索 + 全分辨率复核
"""
import os, re, glob, time, argparse, random
import numpy as np, cv2

ROOT = r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1"

def imread_u(path, flags=cv2.IMREAD_COLOR):
    """OpenCV 在 Windows 下不认非 ASCII 路径，走 fromfile+imdecode"""
    try:
        buf = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(buf, flags) if buf.size else None

def scan():
    gs = sorted(d for d in os.listdir(ROOT)
                if d.startswith("cycle_") and os.path.isdir(os.path.join(ROOT, d)))
    groups, bad = {}, []
    for g in gs:
        for f in sorted(glob.glob(os.path.join(ROOT, g, "*.bmp"))):
            m = re.search(r'_(\d{7})_(\d+\.\d+)s\.bmp$', f)
            if not m:
                continue
            im = imread_u(f, cv2.IMREAD_GRAYSCALE)
            if im is None or im.shape != (500, 750):
                bad.append(f); continue
            im = cv2.resize(im, (93, 62), interpolation=cv2.INTER_AREA)
            groups.setdefault(g, []).append((int(m.group(1)), float(m.group(2)), f, im))
    for g in groups:
        groups[g].sort(key=lambda x: (x[0], x[1]))
    return groups, bad

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", type=int, default=250)
    ap.add_argument("--pool", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    random.seed(a.seed)

    t0 = time.time()
    G, bad = scan()
    n = sum(len(v) for v in G.values())
    print("groups=%d frames=%d bad=%d  (%.1fs)" % (len(G), n, len(bad), time.time()-t0))
    if bad: print("  坏文件示例:", os.path.basename(bad[0]))

    # ---------- 1) 索引对齐 ----------
    keys = sorted(G)
    print("\n=== 1) 索引对齐：同 index 跨组 mean|Δ| ===")
    for idx in (1, 2, 5, 10, 15, 20):
        vals = []
        ref = None
        for g in keys[:120]:
            cand = [x for x in G[g] if x[0] == idx]
            if not cand: continue
            im = imread_u(cand[0][2], cv2.IMREAD_COLOR)
            if im is None: continue
            if ref is None:
                ref = im.astype(np.int16); continue
            vals.append(np.abs(im.astype(np.int16) - ref).mean())
        if vals:
            v = np.array(vals)
            print("  idx=%2d  n=%3d  min %5.2f  p10 %5.2f  median %5.2f"
                  % (idx, len(v), v.min(), np.percentile(v, 10), np.median(v)))

    # ---------- 2) 全局 NCC 检索 ----------
    def vec(im):
        t = im.astype(np.float32).ravel().copy()
        t -= t.mean(); nn = np.linalg.norm(t)
        return t / nn if nn > 1e-6 else t
    flat = [(g, x) for g in keys for x in G[g]]
    idxs = list(range(len(flat))); random.shuffle(idxs)
    qsel, psel = idxs[:a.queries], idxs[a.queries:a.queries+a.pool]
    Q = np.stack([vec(flat[i][1][3]) for i in qsel])
    P = np.stack([vec(flat[i][1][3]) for i in psel])
    S = Q @ P.T
    qg = [flat[i][0] for i in qsel]; pg = [flat[i][0] for i in psel]
    gmask = np.zeros_like(S, dtype=bool)
    for i, g in enumerate(qg):
        gmask[i] = np.array([x == g for x in pg])
    S[gmask] = -9
    best = S.max(axis=1)
    print("\n=== 2) 跨组 NCC（1/8 降采样） ===")
    print("  best: min %.4f  p10 %.4f  median %.4f  max %.4f"
          % (best.min(), np.percentile(best,10), np.median(best), best.max()))
    for th in (0.90, 0.95, 0.98, 0.99, 0.995):
        print("    NCC>=%.3f : %d/%d" % (th, (best>=th).sum(), len(best)))

    print("\n=== top12 全分辨率复核 ===")
    for i in np.argsort(-best)[:12]:
        j = int(np.argmax(S[i]))
        fa, fb = flat[qsel[i]][1][2], flat[psel[j]][1][2]
        A = imread_u(fa); B = imread_u(fb)
        if A is None or B is None: continue
        d = np.abs(A.astype(np.int16)-B.astype(np.int16)).mean()
        print("  ncc %.4f  mean|d| %6.2f  %s <-> %s"
              % (best[i], d, os.path.basename(fa), os.path.basename(fb)))

if __name__ == "__main__":
    main()
