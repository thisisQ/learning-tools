"""抓绳决定性实验：内存真值精确对齐，再分段试动作。

目的：分清三种失败——
  A 只按「上」不跳：y 变了说明绳底够低、按上就能抓；不动说明够不着
  B 按「上」+「跳」：抓住会看到 y 持续上升（不是抛物线回落）
  C B 失败就把 x 左右各挪 3px 再试，验证是不是「差几像素就抓不住」

与正式脚本的区别：**这里用内存真值做对齐**。正式逻辑不许碰内存，
但这是离线诊断，要的就是排除视觉 ±8px 量化误差，只测动作本身。

用法：python tools/_grab_test.py [绳x]     默认 675
脚本会等游戏窗口到前台（最多 180s），期间不按任何键。
"""
import sys
import time

sys.path.insert(0, ".")

from core import config as C
from core import window as W
from core.input_driver import InputDriver
from tools import memread as M

LADDER_X = float(sys.argv[1]) if len(sys.argv) > 1 else 675.0
WAIT_FG_SEC = 180.0


def pos():
    try:
        r = M.rpc("pos", {}, timeout=6.0)
        return r.get("x"), r.get("y")
    except Exception:
        return None, None


def wait_fg():
    hw = W.find_by_keyword("北斗")
    if not hw:
        print("找不到游戏窗口", flush=True)
        return None
    t0 = time.time()
    while time.time() - t0 < WAIT_FG_SEC:
        if W.foreground_hwnd() == hw:
            return hw
        time.sleep(0.5)
    return None


def sample(sec, step=0.08):
    out = []
    t0 = time.time()
    while time.time() - t0 < sec:
        x, y = pos()
        out.append((round(time.time() - t0, 2), x, y))
        time.sleep(step)
    return out


def show(title, rows):
    ys = [r[2] for r in rows if r[2] is not None]
    xs = [r[1] for r in rows if r[1] is not None]
    print("  %s：%d 采样，x %.0f→%.0f，y %.0f→%.0f，最低 y=%s"
          % (title, len(rows), xs[0] if xs else -1, xs[-1] if xs else -1,
             ys[0] if ys else -1, ys[-1] if ys else -1,
             min(ys) if ys else "--"), flush=True)
    for t, x, y in rows:
        print("     %4.2fs x=%6s y=%6s" % (t, x, y), flush=True)


def align(drv, target, tol=3.0, tmax=20.0):
    """短脉冲闭环对齐到 target（脉冲 25~60ms，越近越短）。"""
    t0 = time.time()
    last = None
    while time.time() - t0 < tmax:
        x, y = pos()
        if x is None:
            time.sleep(0.06)
            continue
        last = (x, y)
        dx = target - x
        if abs(dx) <= tol:
            return last
        k = "right" if dx > 0 else "left"
        on = 0.06 if abs(dx) > 25 else (0.04 if abs(dx) > 8 else 0.02)
        drv.key_down(k)
        time.sleep(on)
        drv.key_up(k)
        time.sleep(0.06)
    return last


def main():
    C.load()
    cfg = C.get()
    hw = wait_fg()
    if not hw:
        print("等不到游戏到前台，退出（没按任何键）", flush=True)
        return 1
    print("[前台] 游戏已在前台", flush=True)

    drv = InputDriver(port=(cfg.get("input") or {}).get("port", ""), log=print)
    print("[Pico] ready=%s" % drv.ready, flush=True)
    if not drv.ready:
        print("Pico 未就绪：%s" % drv.status(), flush=True)
        return 1
    try:
        print("\n[1] 对齐到 x=%.0f（内存真值闭环，容差 3px）" % LADDER_X, flush=True)
        a = align(drv, LADDER_X)
        drv.release_all()
        time.sleep(0.5)
        print("    落点 x=%s y=%s  偏差 %s" % (
            a[0] if a else "--", a[1] if a else "--",
            ("%+.0f" % (a[0] - LADDER_X)) if a else "--"), flush=True)
        if not a or a[0] is None:
            print("    读不到坐标，退出", flush=True)
            return 1

        print("\n[2A] 只按「上」1.5 秒，不跳", flush=True)
        drv.key_down("up")
        rows_a = sample(1.5)
        drv.key_up("up")
        drv.release_all()
        show("2A", rows_a)
        time.sleep(0.6)

        print("\n[2B] 按「上」+ 跳", flush=True)
        drv.key_down("up")
        time.sleep(0.05)
        drv.tap("alt", 0.06)
        rows_b = sample(1.8)
        drv.key_up("up")
        drv.release_all()
        show("2B", rows_b)

        ys_b = [r[2] for r in rows_b if r[2] is not None]
        held = bool(ys_b) and (min(ys_b) < ys_b[0] - 8) and (ys_b[-1] < ys_b[0] - 8)
        print("    判定：%s" % ("抓住了（y 停在更低处）" if held
                            else "没抓住（回到起跳高度）"), flush=True)

        if not held:
            for off in (-3.0, 3.0):
                print("\n[2C] x 挪 %+.0f → %.0f，再试「上+跳」" % (off, LADDER_X + off), flush=True)
                align(drv, LADDER_X + off, tol=2.0)
                drv.release_all()
                time.sleep(0.4)
                p = pos()
                print("    起点 x=%s y=%s" % (p[0], p[1]), flush=True)
                drv.key_down("up")
                time.sleep(0.05)
                drv.tap("alt", 0.06)
                rows = sample(1.6)
                drv.key_up("up")
                drv.release_all()
                ys = [r[2] for r in rows if r[2] is not None]
                ok = bool(ys) and (min(ys) < ys[0] - 8) and (ys[-1] < ys[0] - 8)
                print("    最低 y=%s 落定 y=%s → %s" % (
                    min(ys) if ys else "--", ys[-1] if ys else "--",
                    "抓住了" if ok else "没抓住"), flush=True)
                if ok:
                    break
                time.sleep(0.6)
    finally:
        try:
            drv.release_all()
            drv.close()
        except Exception:
            pass
    print("\n[完]", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
