"""只读探针：真机背景 vs replica 渲染 —— 用【局部 64x64 块匹配】判是否同一个域

上一轮用全图 mean|Δ| 判门禁 (a)，结果是 42.17（基线 46），但那把尺子错在：
波形位移场只要差一个相位，全图逐像素就会完全错开，而**纹理本身可能完全一样**。
这次改成 25 个局部块各自做模板匹配，看局部 NCC 与位移一致性。

用法: python _bg_fit_local.py [--group cycle_00001] [--idx 8]
"""
import sys, os, glob, argparse, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, "tools")
import numpy as np, cv2
import lie_render as LR

ROOT = r"C:/Users/43432/Desktop/冒险岛资源/分类/photo1"


def load_real(group, idx):
    fs = sorted(glob.glob(os.path.join(ROOT, group, "*_%07d_*s.bmp" % idx)))
    if not fs:
        raise SystemExit("找不到帧 %s idx%d" % (group, idx))
    return cv2.cvtColor(cv2.imdecode(np.fromfile(fs[0], np.uint8), cv2.IMREAD_COLOR),
                        cv2.COLOR_BGR2GRAY).astype(np.float32)


def score(real, rend, n=5, ps=64, sr=100):
    """返回 (中位 NCC, 位移中位数, 位移最大最小)"""
    H, W = real.shape
    ys = np.linspace(10, H - ps - 10, n).astype(int)
    xs = np.linspace(10, W - ps - 10, n).astype(int)
    nccs, dxs, dys = [], [], []
    for y in ys:
        for x in xs:
            tpl = real[y:y + ps, x:x + ps]
            y0, y1 = max(0, y - sr), min(H, y + ps + sr)
            x0, x1 = max(0, x - sr), min(W, x + ps + sr)
            r = cv2.matchTemplate(rend[y0:y1, x0:x1], tpl, cv2.TM_CCOEFF_NORMED)
            _, mv, _, ml = cv2.minMaxLoc(r)
            nccs.append(mv)
            dxs.append(ml[0] + x0 - x)
            dys.append(ml[1] + y0 - y)
    nccs = np.array(nccs); dxs = np.array(dxs); dys = np.array(dys)
    return float(np.median(nccs)), float(np.median(dxs)), float(np.median(dys)), nccs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default="cycle_00001")
    ap.add_argument("--idx", type=int, default=8)
    ap.add_argument("--step", type=float, default=0.15)
    a = ap.parse_args()

    real = load_real(a.group, a.idx)
    print("真帧 %s idx%d  %s" % (a.group, a.idx, real.shape))
    r = LR.ArenaRenderer()
    r.clear_cb(); r.set_canvas(); r.set_target(375, 250, 0.0); r.set_shape(0)

    t0 = time.time()
    rows = []
    ts = np.arange(0.0, 6.30 + 1e-6, a.step)
    for t in ts:
        r.set_time(float(t))
        img = r.render()
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        med, dx, dy, arr = score(real, g)
        rows.append((med, float(t), dx, dy, arr))
    rows.sort(key=lambda x: -x[0])
    print("扫描 %d 个 t，耗时 %.1fs（局部块 %.0f 个/帧）" % (len(ts), time.time() - t0, len(rows[0][4])))
    print("\n=== 按中位局部 NCC 排序 TOP6 ===")
    for med, t, dx, dy, arr in rows[:6]:
        print("  t=%5.2f  中位NCC %.3f  p25 %.3f  p75 %.3f  位移中位(%+.0f,%+.0f)"
              % (t, med, np.percentile(arr, 25), np.percentile(arr, 75), dx, dy))
    base = rows[-1]
    print("  最差：   t=%5.2f  中位NCC %.3f" % (base[1], base[0]))

    # 与"真机同相位帧对"做同一把尺子，得到基线
    print("\n=== 基线：真机同相位帧对用同一把尺子 ===")
    try:
        fa = sorted(glob.glob(os.path.join(ROOT, "cycle_00012", "*_0000001_*s.bmp")))[0]
        fb = sorted(glob.glob(os.path.join(ROOT, "cycle_00122", "*_0000001_*s.bmp")))[0]
        A = cv2.cvtColor(cv2.imdecode(np.fromfile(fa, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY).astype(np.float32)
        B = cv2.cvtColor(cv2.imdecode(np.fromfile(fb, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY).astype(np.float32)
        m, dx, dy, arr = score(A, B)
        print("  cycle_00012#1 vs cycle_00122#1  中位NCC %.3f  位移(%+.0f,%+.0f)" % (m, dx, dy))
    except Exception as e:
        print("  基线取样失败:", e)

    # 出图：最佳 t 的并排 + 局部位移场
    med, t, dx, dy, arr = rows[0]
    r.set_time(t); img = r.render()
    rgb = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    real8 = real.astype(np.uint8)
    diff = np.abs(real - cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32))
    vis = cv2.applyColorMap(np.clip(diff * 3, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    out = "logs/lie_real_peek/bgfit_t%.2f.jpg" % t
    cv2.imwrite(out, np.hstack([cv2.cvtColor(real8, cv2.COLOR_GRAY2BGR), rgb, vis]),
                [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("\n最佳对比图 ->", out)
    r.close()


if __name__ == "__main__":
    main()
