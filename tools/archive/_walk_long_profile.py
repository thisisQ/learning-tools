# -*- coding: utf-8 -*-
"""1000px 长距离速度剖面：内存真值 40Hz 采样，看底层 walk_to_x 有没有停顿。

上一轮 300px 已证明左右对称、误差 ±6px。这一轮换长距离，要回答的是：
「走走停停」到底在不在底层走位？

判据：
    - 1000px 走完，除「起跑 0.25s 加速」和「最后 15px 点按减速」外，
      速度曲线应全程贴着实测平走中位（约 121 px/s）；
    - 中途出现 >=0.08s 的 v≈0 段就是停顿，记下距起点的距离，
      和 fine_px=15 / sweep_step=150 对照。

只读内存、只发方向键，走完一定 RELEASE。
"""
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from core.motion import MotionController
from tools import memread as M

RATE_HZ = 40
DIST = 1000.0
TIMEOUT = 15.0
OUT = os.path.join(ROOT, "data", "fixtures", "walk_profile_104040000_1000px.jsonl")
X_LO, X_HI = -490.0, 1747.0

# 判定停顿的门限
V_STILL = 30.0      # px/s，低于它算「几乎没动」
STILL_SEC = 0.08    # 至少持续这么久才算停顿
SKIP_HEAD = 0.30    # 起跑加速段不判
SKIP_TAIL = 20.0    # 进入容差/点按减速区不判（px）


class Sampler(threading.Thread):
    """40Hz 读内存 x/y，独立 socket，线程安全。"""

    def __init__(self, hz=RATE_HZ):
        super().__init__(daemon=True)
        self.per = 1.0 / float(hz)
        self.rows = []          # (t_rel, x, y)
        self.stop_ev = threading.Event()
        self.t0 = None
        self.sent_at = None     # 方向键按下的时刻（相对），用来切起跑段
        self.n_err = 0

    def run(self):
        nxt = time.perf_counter()
        while not self.stop_ev.is_set():
            t = time.perf_counter()
            try:
                r = M.rpc("pos", {}, timeout=1.0)
                if r.get("ok") and r.get("x") is not None:
                    self.rows.append((t, float(r["x"]), float(r["y"])))
            except Exception:
                self.n_err += 1
            nxt += self.per
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)


def _vel(rows, win=0.10):
    """中心差分速度（px/s），窗口 win 秒。返回 [(t, v)]。"""
    out = []
    n = len(rows)
    j = 0
    for i in range(n):
        t, x, _y = rows[i]
        while j < n and rows[j][0] < t - win * 0.5:
            j += 1
        k = i
        while k + 1 < n and rows[k + 1][0] <= t + win * 0.5:
            k += 1
        if k <= j:
            continue
        dt = rows[k][0] - rows[j][0]
        if dt <= 1e-6:
            continue
        out.append((t, (rows[k][1] - rows[j][1]) / dt))
    return out


def analyze(rows, t_send, tag):
    """返回 (摘要 dict, 停顿段 list)。时间全部相对 t_send。"""
    if len(rows) < 10:
        return None, []
    T = [r[0] - t_send for r in rows]
    X = [r[1] for r in rows]
    x0, x1 = X[0], X[-1]
    dist = x1 - x0
    dur = T[-1] - T[0]
    sign = 1.0 if dist >= 0 else -1.0

    vs = [(t - t_send, v) for t, v in _vel(rows)]

    def _x_at(rt):
        """该相对时刻最接近的原始采样 x。"""
        best, bd = None, 1e9
        for tt, xx, _yy in rows:
            d = abs((tt - t_send) - rt)
            if d < bd:
                bd, best = d, xx
        return best

    # 「本体段」：剔除起跑加速和终点减速，只看中途是否真匀速
    body = []
    for t, v in vs:
        if t < SKIP_HEAD:
            continue
        xa = _x_at(t)
        if xa is not None and abs(x1 - xa) < SKIP_TAIL:
            continue
        body.append(v)

    # 停顿段
    segs = []
    cur = None
    for t, v in vs:
        still = abs(v) < V_STILL
        if still and t >= SKIP_HEAD:
            if cur is None:
                cur = [t, t]
            else:
                cur[1] = t
        else:
            if cur is not None:
                if cur[1] - cur[0] >= STILL_SEC:
                    segs.append(tuple(cur))
                cur = None
    if cur is not None and cur[1] - cur[0] >= STILL_SEC:
        segs.append(tuple(cur))

    # 每段停顿时距起点的位移
    seg_info = []
    for a, b in segs:
        xa, xb = _x_at(a), _x_at(b)
        seg_info.append({"t0": round(a, 3), "t1": round(b, 3),
                         "dur": round(b - a, 3),
                         "moved": round((xb - xa) * sign, 1) if xa is not None and xb is not None else None,
                         "from_start": round((xa - x0) * sign, 1) if xa is not None else None,
                         "to_goal": round(abs(x1 - xa), 1) if xa is not None else None})

    vs_body = sorted(abs(v) for v in body)
    med = vs_body[len(vs_body) // 2] if vs_body else 0.0
    p10 = vs_body[int(len(vs_body) * 0.10)] if vs_body else 0.0
    p90 = vs_body[min(len(vs_body) - 1, int(len(vs_body) * 0.90))] if vs_body else 0.0

    return {
        "tag": tag,
        "dist": round(dist, 1),
        "dur": round(dur, 2),
        "avg": round(abs(dist) / dur, 1) if dur > 0 else 0.0,
        "v_med": round(med, 1),
        "v_p10": round(p10, 1),
        "v_p90": round(p90, 1),
        "n": len(rows),
        "hz": round(len(rows) / dur, 1) if dur > 0 else 0.0,
        "stops": seg_info,
    }, seg_info


def sparkline(vs, t0, t1, n=64):
    """把速度曲线压成一行字符，方便直接看形状。"""
    if not vs:
        return ""
    chars = " .:-=+*#%@"
    vmax = max(abs(v) for _t, v in vs) or 1.0
    buckets = [[] for _ in range(n)]
    for t, v in vs:
        i = int((t - t0) / max(1e-6, (t1 - t0)) * n)
        if 0 <= i < n:
            buckets[i].append(abs(v))
    s = []
    for b in buckets:
        if not b:
            s.append(" ")
        else:
            m = sum(b) / len(b)
            s.append(chars[min(len(chars) - 1, int(m / vmax * (len(chars) - 1) + 0.5))])
    return "".join(s)


def main():
    from core.engine import VisionEngine
    from core.mapresolver import MapResolver

    C.load()
    cfg = C.get()
    kw = (cfg.get("window") or {}).get("title_keyword", "北斗")
    hw = W.find_by_keyword(kw)
    if not hw or not W.is_alive(hw):
        print("找不到游戏窗口")
        return 2
    cr = W.client_rect(hw)
    print("[窗] %r %dx%d" % (W.title_of(hw), cr[2], cr[3]))

    try:
        r = M.rpc("pos", {}, timeout=5.0)
    except Exception as e:
        print("内存服务不可用：%s" % e)
        return 2
    if not r.get("ok"):
        print("读不到内存坐标：%s" % r.get("text"))
        return 2
    print("[真] 起始坐标 (%s, %s)" % (r["x"], r["y"]))

    drv = InputDriver(log=print)
    if not drv.ready:
        print("Pico 没连上，不能按键")
        return 2
    print("[键] Pico 就绪 %s" % drv.port)

    res = MapResolver(cfg, log=lambda s: None)
    vis = VisionEngine(cfg, hw, 0, log=lambda s: None, resolver=res)
    vis.build()
    vis.start()

    m = MotionController(drv, cfg, log=print)
    try:
        if vis.wc is not None and getattr(vis.wc, "motion", None) is not None:
            m.dir_hook = vis.wc.motion.set_direction
    except Exception:
        pass

    def vis_x():
        p = vis.pos()
        return None if p is None else float(p[0])

    print("[视] 等首帧…")
    t0 = time.time()
    while time.time() - t0 < 12:
        if vis_x() is not None:
            break
        time.sleep(0.1)
    if vis_x() is None:
        print("12 秒没有视觉坐标，放弃")
        vis.stop()
        drv.close()
        return 2
    print("[视] 视觉坐标就绪")

    rounds = []
    try:
        # 起点约 +914，先往左 1000 到 -86（地图下限 -530），再往右 1000 回来；
        # 顺序反了会被 X_HI=1747 截断成 829px。
        for k, sign in enumerate((-1, 1)):
            vx0 = vis_x()
            mx0 = M.rpc("pos", {}, timeout=3.0)
            if vx0 is None or not mx0.get("ok"):
                print("第%d趟读不到坐标，跳过" % (k + 1))
                continue
            target = max(X_LO, min(X_HI, vx0 + sign * DIST))
            name = "往右" if sign > 0 else "往左"
            print("")
            print("第%d趟 %s 1000px：视觉%.0f → 目标%.0f" % (k + 1, name, vx0, target))

            sp = Sampler()
            sp.t0 = time.perf_counter()
            sp.start()
            time.sleep(0.25)                 # 先采 0.25s 静止基线
            t_send = time.perf_counter()
            ok = m.walk_to_x(target, vis_x, timeout_sec=TIMEOUT)
            t_end = time.perf_counter()
            time.sleep(0.35)                 # 松键后滑行段也采到
            sp.stop_ev.set()
            sp.join(timeout=2.0)
            drv.release_all()

            rows = sp.rows
            print("  结果 %s | 用时 %.2fs | 采样 %d 点（%.0f Hz）| 错误 %d"
                  % ("到达" if ok else "超时", t_end - t_send, len(rows),
                     len(rows) / max(1e-6, t_end - sp.t0), sp.n_err))
            st, segs = analyze(rows, t_send, name)
            if st is None:
                print("  采样太少，跳过分析")
                continue
            rounds.append(st)
            print("  位移 %+.0f px | 平均 %.0f px/s | 速度中位 %.0f (P10 %.0f / P90 %.0f)"
                  % (st["dist"], st["avg"], st["v_med"], st["v_p10"], st["v_p90"]))
            print("  停顿 %d 段" % len(segs))
            for s in segs:
                print("    t=%5.2f~%5.2fs (%.3fs) 该段位移 %+.1fpx | 距起点 %+.1f | 距目标 %.1f"
                      % (s["t0"], s["t1"], s["dur"], s["moved"] or 0,
                         s["from_start"] or 0, s["to_goal"] or 0))
            vs = [(t - t_send, v) for t, v in _vel(rows)]
            if vs:
                print("  形状 |%s|" % sparkline(vs, vs[0][0], vs[-1][0]))
    finally:
        try:
            drv.release_all()
        except Exception:
            pass
        try:
            vis.stop()
        except Exception:
            pass
        try:
            drv.close()
        except Exception:
            pass

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "a", encoding="utf-8") as f:
        for st in rounds:
            f.write(json.dumps(st, ensure_ascii=False) + "\n")
    print("")
    print("汇总写入 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
