# -*- coding: utf-8 -*-
"""Phase 1 自检：配置 / 窗口 / 抓屏 / 地图 / Pico 五件事能不能通。

用法：
    python tools/selfcheck.py            # 默认地图 1000000
    python tools/selfcheck.py 1000002
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, mapdata, window  # noqa: E402
from core.capture import ScreenCapture  # noqa: E402
from core.input_driver import InputDriver, list_ports  # noqa: E402


def detect_content_box(frame):
    """量出帧里的有效画面（非纯黑外接矩形）。窗口被拉大时右下会留黑边。"""
    import numpy as np
    g = frame.max(axis=2)
    xs = np.where(g.max(axis=0) > 8)[0]
    ys = np.where(g.max(axis=1) > 8)[0]
    if len(xs) == 0 or len(ys) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def main() -> int:
    cfg = config.load()
    config.ensure_dirs()
    print("ROOT       %s" % config.ROOT)
    print("ASSETS     %s  存在=%s" % (cfg["assets"], os.path.isdir(cfg["assets"])))

    # ---------- 窗口 ----------
    hwnd = window.resolve(cfg)
    if not hwnd:
        print("\n[窗口] 没找到，关键字=%r。先把游戏开起来再跑。" % cfg["window"]["title_keyword"])
    else:
        rc = window.client_rect(hwnd)
        wr = window.window_rect(hwnd)
        print("\n[窗口] hwnd=%d  标题=%r" % (hwnd, window.title_of(hwnd)))
        print("       整窗   %s" % (wr,))
        print("       客户区 %s  <- 抓图基准" % (rc,))

    # ---------- 抓屏 ----------
    crop = cfg["capture"].get("crop")
    cap = ScreenCapture(hwnd or 0, fullscreen=not hwnd, crop=crop)
    f = cap.grab()
    if f is None:
        print("\n[抓屏] 失败（窗口最小化 / 句柄失效 / 无权限）")
    else:
        print("\n[抓屏] %dx%d  crop=%s" % (f.shape[1], f.shape[0], crop))
        box = detect_content_box(f)
        if box:
            x0, y0, x1, y1 = box
            print("       有效画面 x %d~%d  y %d~%d  = %dx%d  宽高比 %.3f"
                  % (x0, x1, y0, y1, x1 - x0, y1 - y0, (x1 - x0) / float(y1 - y0)))
            print("       黑边 右 %d  下 %d  左 %d  上 %d"
                  % (f.shape[1] - x1, f.shape[0] - y1, x0, y0))
            if (x0, y0, x1 - x0, y1 - y0) != (0, 0, f.shape[1], f.shape[0]):
                ox = (crop[0] if crop else 0) + x0
                oy = (crop[1] if crop else 0) + y0
                print("       建议 config.json: \"capture\": {\"crop\": [%d, %d, %d, %d]}"
                      % (ox, oy, x1 - x0, y1 - y0))
        n = 30
        t0 = time.perf_counter()
        for _ in range(n):
            cap.grab()
        dt = time.perf_counter() - t0
        print("       %d 帧 %.1fms/帧 -> %.0f fps" % (n, dt / n * 1000, n / dt))
        p = os.path.join(config.LOGS, "selfcheck_frame.png")
        try:
            import cv2
            cv2.imencode(".png", f)[1].tofile(p)
            print("       存图 %s" % p)
        except Exception as e:
            print("       存图失败 %s" % e)

    # ---------- 地图 ----------
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else 104040000
    md = mapdata.load(mid)
    if md is None:
        print("\n[地图] %d 加载失败 -> %s" % (mid, mapdata.path_of(mid)))
        ids = mapdata.available_ids()
        print("       新库启用 %d 张（例 %s）" % (len(ids), ids[:3]))
    else:
        print("\n[地图] %s" % md)
        print("       世界 %dx%d  center=(%.0f, %.0f)  mag=%.0f"
              % (md.world_w, md.world_h, md.center_x, md.center_y, md.magnification))
        print("       canvas %dx%d  foothold 包围盒 %s"
              % (md.canvas_w, md.canvas_h, tuple(round(v) for v in md.bounds())))
        vis = md.visible_portals()
        print("       可见门(type=2) %d 个: %s"
              % (len(vis), [(p["name"], p["to_map"]) for p in vis[:4]]))
        mobs = md.mob_ids()
        print("       本图怪种 %d 种: %s" % (len(mobs), mobs[:8]))

    # ---------- Pico ----------
    ports = list_ports()
    print("\n[Pico] 串口 %s" % (ports or "无"))
    drv = InputDriver(port=cfg["input"]["port"], baudrate=cfg["input"]["baudrate"],
                      random_delay_ms=cfg["input"]["random_delay_ms"])
    if drv.ready:
        print("       握手成功 %s  (%s)" % (drv.port, drv.ping()))
    else:
        print("       未就绪 port=%r verified=%s" % (drv.port, drv.verified))
        print("       两个口都没应答，先确认板子插好且刷的是 SingleAutoPico 固件")
    drv.close()

    # ---------- 小地图 + 世界坐标 ----------
    print("\n[小地图] 01 §3 §4 §5")
    if md is None:
        print("       跳过：地图数据没加载（世界坐标无处可算）")
    try:
        from core.minimap import MinimapTracker
        from core.worldcoord import WorldCoord
        from core.motionmodel import HorizontalMotionModel

        frame = cap.grab()
        try:
            import cv2
            cv2.imencode(".png", frame)[1].tofile(os.path.join(config.LOGS, "selfcheck_mm_frame.png"))
        except Exception:
            pass
        trk = MinimapTracker(cfg)
        res = trk.update(frame, now=time.perf_counter())
        if not res.is_detected:
            print("       未检出：检查小地图是否在左上、游戏是否遮挡")
        else:
            bx, by, bw, bh = res.inner_box
            print("       inner_box %s  视口 %dx%d  (%.1f,%.1f)"
                  % (res.inner_box, bw, bh, bx, by))
            print("       黄点 pixel=%s norm=(%.3f, %.3f)"
                  % (res.pixel_pos, res.norm_pos[0], res.norm_pos[1]))
            print("       红点 %d  传送门 %d" % (len(res.other_players), len(res.portals)))
            print("       黄点屏幕坐标 (%d, %d)" % (bx + res.pixel_pos[0], by + res.pixel_pos[1]))

            print("       世界范围 %dx%d  视口 %dx%d（面板整图等比缩放，不参与坐标换算）"
                  % (int(md.world_w), int(md.world_h), bw, bh))

            wc = WorldCoord(md, cfg)
            wp = wc.solve(res, frame)
            if wp is None:
                print("       世界坐标: 无（地图数据缺失或换算失败）")
            else:
                print("       世界坐标 raw=(%.1f, %.1f) -> final=(%.1f, %.1f)  source=%s confident=%s"
                      % (wp.raw_x, wp.raw_y, wp.x, wp.y, wp.source, wp.confident))
                print("       吸附 %s  platform=%s  dy=%.1f  黄点抬高 %.0f 世界px (%.2f 画布px)"
                      % (wp.snap, wp.platform_id, wp.snap_dy,
                         wc.bias_world, wc.bias_canvas))

            mm = HorizontalMotionModel(cfg)
            if wp is not None:
                mm.reset(wp.x)
                mm.set_direction(1)
                mm.predict(time.perf_counter() + 0.1)
                print("       运动模型 v_max=%.0f  0.1s 预测 x=%.1f" % (mm.v_max, mm.x))

        # 连抓 20 帧验证稳定性
        boxes, hits, tcost = [], 0, []
        for _ in range(20):
            f = cap.grab()
            a = time.perf_counter()
            r = trk.update(f, now=time.perf_counter())
            tcost.append((time.perf_counter() - a) * 1000)
            if r.inner_box:
                boxes.append(r.inner_box)
            if r.is_detected:
                hits += 1
        print("       20 帧: 内框 %d 种 / 检出 %d / %.2fms 每帧"
              % (len(set(boxes)), hits, sum(tcost) / len(tcost)))
    except Exception as e:
        print("       小地图自检异常: %s: %s" % (type(e).__name__, e))

    # ---------- 平台拓扑与吸附（01 §6 / 04 §3） ----------
    print("\n[平台拓扑] 04 §3.1 / 01 §6")
    if md is None:
        print("       跳过：地图数据没加载")
    else:
        try:
            from core.platformgraph import PlatformGraph

            t0 = time.perf_counter()
            pg = PlatformGraph(md, cfg)
            dt = (time.perf_counter() - t0) * 1000
            print("       平台 %d / 梯绳 %d / 剔掉侧墙 %d   构建 %.1fms"
                  % (len(pg.platforms), len(pg.ladders), len(pg.walls), dt))
            long_p = sorted(pg.platforms, key=lambda p: -p.length)[:3]
            for p in long_p:
                print("       最长平台 %s  surface_y_at 中点=%.1f"
                      % (p, p.surface_y_at((p.x_min + p.x_max) / 2)))
            # 斜坡插值是否真的在插（同一条平台两端高度差）
            slope = [p for p in pg.platforms
                     if abs(p.surface_y_at(p.x_min + 1) - p.surface_y_at(p.x_max - 1)) > 5]
            print("       含斜坡的平台 %d 个（surface_y_at 必须逐段插值，不能平均成水平线）"
                  % len(slope))
            mid_p = pg.platforms[0] if pg.platforms else None
            if mid_p:
                x = (mid_p.x_min + mid_p.x_max) / 2
                sr = pg.snap(x, mid_p.y + 30, bias=0.0, climbing=False)
                print("       吸附演练 @x=%.0f  -> mode=%s dy=%.1f surface=%.1f"
                      % (x, sr.mode, sr.dy, sr.surface if sr.surface is not None else float("nan")))

            # ---------- 04 §4 §5：动作边 + 寻路 ----------
            from core.topology import TopologyGraph

            t0 = time.perf_counter()
            tg = TopologyGraph(pg, cfg)
            dt = (time.perf_counter() - t0) * 1000
            st = tg.stats()
            print("       动作边 %d（下跳%d 跳跃%d 上跳%d 爬绳%d）  构建 %.1fms  无出边 %d"
                  % (st["edges"],
                     st["by_action"].get("DOWN_JUMP", 0),
                     st["by_action"].get("JUMP_LEFT", 0) + st["by_action"].get("JUMP_RIGHT", 0),
                     st["by_action"].get("JUMP_UP", 0),
                     st["by_action"].get("CLIMB_UP", 0), dt, len(st["no_outgoing"])))
            if pg.platforms:
                a = pg.platforms[0]
                # 目标选「起点真能到达、且位置最高」的平台 —— 顶层平台常常没入边
                # （手绘/几何上就上不去），直接拿最上层来演练会打出「不可达」误导人
                reach = tg.reachable(a.id)
                cand = [p for p in pg.platforms if p.id in reach and p.id != a.id]
                b = min(cand, key=lambda p: p.y) if cand else None
                if b is None:
                    print("       寻路演练：这张图从 P%d 出去就到不了别处" % a.id)
                else:
                    t0 = time.perf_counter()
                    path = tg.find_path(a.id, b.id)
                    dt = (time.perf_counter() - t0) * 1000
                    print("       寻路演练 P%d→P%d（最高可达层）：%s  (%.2fms)"
                          % (a.id, b.id, tg.describe_path(path)[:110], dt))

        except Exception as e:
            print("       平台拓扑异常: %s: %s" % (type(e).__name__, e))

    # ---------- 05 §2 §4 §6：战斗层（空驱动，一个键都不发） ----------
    print("\n[战斗层] 05 §2 §4 §6")
    try:
        from types import SimpleNamespace

        from core.combat import BotState, CombatFSM, WorldState
        from core.motion import MotionController

        class _Dry:
            """把按键记下来、一个都不发。自检绝不能让角色动。"""

            def __init__(self):
                self.events = []

            def key_down(self, k):
                self.events.append(("down", k))

            def key_up(self, k):
                self.events.append(("up", k))

            def tap(self, k, hold=0.05):
                self.events.append(("tap", k))

            def release_all(self):
                self.events.append(("release", ""))

        dry = _Dry()
        mo = MotionController(dry, cfg)
        print("       动作层就绪：跳=%s 攻击=%s 拾取=%s（Pico HID 单通道，无扫描码）"
              % (mo.jump_key, mo.attack_key, mo.pickup_key))
        fsm = CombatFSM(dry, mo, None, cfg)
        box = {}
        fsm.snapshot = lambda: box.get("ws")
        fsm.state = BotState.PATROLLING
        box["ws"] = WorldState(
            player_xy=(100.0, 400.0), facing=1, player_found=True,
            target=SimpleNamespace(is_fresh_for_attack=True, is_in_attack_range=True,
                                   relative_direction="right", center=(140, 400),
                                   distance=40, track_id=1))
        fsm.tick()          # 第一拍只切状态
        fsm.tick()          # 第二拍才出手
        fired = len([e for e in dry.events if e[0] == "tap"])
        print("       演练：攻击盒内有怪 → %s，挥刀 %d 次（虚发，一个键都没出口）"
              % (fsm.state.value, fired))
        stuck_ok = (fsm.stuck_sec, fsm.edge_fail_max, round(fsm.penalty_sec))
        print("       脱困参数：停滞 %.1fs / 边失败 %d 次 / 惩罚 %.0fs"
              % stuck_ok)
    except Exception as e:
        print("       战斗层异常: %s: %s" % (type(e).__name__, e))

    # ---------- 04 §6 §7：跨图门图 + 航点录制（全离线，不碰游戏） ----------
    print("\n[跨图与航点] 04 §6 / §7")
    try:
        from core.waypoint import WaypointManager
        from core.worldroute import PortalGraph

        gr = PortalGraph(cfg).build()
        st2 = gr.stats()
        print("       门图 %d 张图 / %d 张有跨图门 / %d 条门（%.0fms）"
              % (st2["maps"], st2["with_links"], st2["links"], st2["build_ms"]))
        print("       库外目标图 %d 张（这份解包库是筛过的子集，跨图只能局部不是全岛）"
              % (st2["targets"] - st2["targets_in_lib"]))
        plan = gr.plan(104010000, 104000100)
        print("       规划 104010000→104000100：%s" % plan.describe())
        if plan.ok and plan.legs:
            lg = plan.legs[0]
            print("       首段 出门 %s(%d,%d) → 落点 %s%s"
                  % (lg.out_portal["name"], lg.out_portal["x"], lg.out_portal["y"],
                     (lg.land_portal or {}).get("name") or "-",
                     "（出生点兜底，不是 tn 命中）" if lg.land_guess else ""))

        wm = WaypointManager(104010000)
        for i, wx in enumerate((0.0, 100.0, 200.0, 210.0)):
            wm.feed((wx, 100.0, 24), now=float(i))
        wm.mark("WAIT", wpos=(215.0, 100.0, 24), now=9.0)
        s3 = wm.stats()
        print("       航点：喂 4 帧(0/100/200/210)+1 次打标 → %d 点 %s"
              % (s3["count"], s3["by_action"]))

        # 04 §6 步骤 2~4 执行层：门 → 平台定位（走位/按 Up 在 probe_route 自测里）
        from core.mapdata import load as _lm
        from core.platformgraph import PlatformGraph as _PG
        from core.travel import portal_platform
        md0 = _lm(104010000)
        pg0 = _PG(md0, cfg)
        got = []
        for p in md0.visible_portals():
            got.append("%s→P%s" % (p["name"], portal_platform(pg0, p)))
        print("       出口门→平台定位：%s" % "  ".join(got))
    except Exception as e:
        print("       跨图/航点异常: %s: %s" % (type(e).__name__, e))

    cap.close()
    print("\nPhase 1 自检结束。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
