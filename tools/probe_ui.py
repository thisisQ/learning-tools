# -*- coding: utf-8 -*-
"""UI 冒烟：地图页「模式即选择」+ 确定键（离屏，不碰游戏窗口、不发按键）。

覆盖用户 2026-12-02 定的交互：
  1. 左侧缩略图是唯一入口，右侧列表只读（无勾选框）
  2. 定点=清空平台+标桩位 / 平台=点选 / 全图=自动全平台
  3. 离开定点自动清桩位；全选/清空/清除桩位按钮已删
  4. 「确定」未启动只存盘，运行中走 replan 热切换

用法：python tools/probe_ui.py   （无窗口环境要 QT_QPA_PLATFORM=offscreen）
"""
import json
import os
import sys
import tempfile
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt, QRect, QPoint  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidgetItem  # noqa: E402

from core import config  # noqa: E402

ok = fail = 0


def ck(cond, what, extra=None):
    global ok, fail
    if cond:
        ok += 1
        print("  [PASS] %s" % what)
    else:
        fail += 1
        print("  [FAIL] %s  %r" % (what, extra))


def main():
    app = QApplication([])
    cfg = json.loads(json.dumps(config.get()))
    tmp = tempfile.mkdtemp(prefix="ui_hold_")
    cfg.setdefault("patrol", {}).setdefault("hold", {})["dir"] = tmp
    # 写盘全部指向临时 config：自测绝不能改用户真实 config.json 里的
    # patrol.platforms / hold.k（以前是直接写真的，跑一次就被改一次）。
    conf_tmp = os.path.join(tmp, "config.json")
    with open(conf_tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
    config.CONF_FILE = conf_tmp

    from ui.hud import HudWindow

    def set_mode(win, m):
        """真实流程里单选按钮先被点中，再发 mode_changed。"""
        win.combat_mode.btns[m].setChecked(True)
        win._on_mode_changed(m, log=False)

    # 自测的日志不许写进真实 logs/run.log：之前跑一次就把 999999 的假图
    # 混进了用户实跑记录里，排查时全是噪声。必须在**构造前**改类属性，
    # 因为构造函数里就在做 OCR 预热、会立刻落盘第一条。
    from ui.hud import HudWindow as _HW
    _HW.RUN_LOG_PATH = os.path.join(tmp, "run.log")

    w = HudWindow(cfg, hw=0)
    w._alive = True

    plats = [SimpleNamespace(id=i, x_min=100 * i, x_max=100 * i + 200,
                             y=400 + 40 * (i - 1), layer=1, raw_lines=[])
             for i in range(1, 6)]
    w.on_map_ready({"mapid": 999999, "name": "T", "md": None,
                    "pg": SimpleNamespace(platforms=plats), "topo": None})

    print("\n平台模式：点左侧增删，右侧只读")
    set_mode(w, "platform")
    ck(w.platform.selected() == [], "起手空集合", w.platform.selected())
    for pid in (2, 4, 5):
        w.platform._toggle(pid)
    ck(w.platform.selected() == [2, 4, 5], "点三个 → 集合按平台顺序", w.platform.selected())
    ck(w.platform.list.count() == 3, "右侧只列已选（3 行）", w.platform.list.count())
    it = w.platform.list.item(0)
    from PySide6.QtCore import Qt as _Qt
    ck(not (it.flags() & _Qt.ItemIsUserCheckable), "右侧列表项不可勾选", it.flags())

    print("\n切到定点：平台清空、桩位可标")
    set_mode(w, "hold")
    ck(w.platform.selected() == [], "切定点自动清空平台集合", w.platform.selected())
    ck(w.platform.mode == "mark", "缩略图进入标桩位模式", w.platform.mode)
    ck(w.platform.list.count() == 1, "右侧只有一行提示", w.platform.list.count())
    w._on_mark_picked({"x": 250.0, "y": 440.0, "pid": 2})
    ck(bool(w._mark) and w._mark["pid"] == 2, "桩位已存", w._mark)
    ck(w.platform.list.count() == 1
       and "★" in w.platform.list.item(0).text(), "右侧显示桩位平台",
       w.platform.list.item(0).text())
    ck(os.path.exists(os.path.join(tmp, "hold_map_999999.json")), "桩位落盘")

    print("\n切到全图：自动全平台；离开定点清桩位")
    set_mode(w, "full")
    ck(len(w.platform.selected()) == 5, "全图自动全选 5 个", w.platform.selected())
    ck(w.platform.list.count() == 5, "右侧列全部平台", w.platform.list.count())
    ck(w._mark is None, "离开定点：桩位自动清除", w._mark)
    ck(not os.path.exists(os.path.join(tmp, "hold_map_999999.json")), "盘上桩位也删了")
    w.platform.thumb.picked.emit(3)          # 全图下点击不参与选择
    ck(len(w.platform.selected()) == 5, "全图模式点击不改集合", w.platform.selected())

    print("\n切回平台：集合已清，要重新点")
    set_mode(w, "platform")
    ck(w.platform.selected() == [], "切回平台是空的（定点时清过）", w.platform.selected())

    print("\n确定键")
    w.platform._toggle(1)
    w.platform.btn_apply.click()
    txt = w.log.toPlainText()
    ck("还没点「启动」：已保存" in txt, "未启动点确定 → 提示先启动认图", txt[-160:])
    ck(cfg["patrol"].get("platforms") == [1], "确定会写盘平台集合",
       cfg["patrol"].get("platforms"))
    ck(w.combat_mode.btn_clear is None if hasattr(w.combat_mode, "btn_clear") else True,
       "清除桩位按钮已删")

    print("\n运行中热切换（假引擎，不发按键）")

    class _T:
        def is_alive(self):
            return True

    class _Eng:
        def __init__(self):
            self.calls = []
            self.vision = None          # 两段式后 _on_apply 会取 vision 的 mapid

        def replan(self, **kw):
            self.calls.append(kw)
            return True

    eng = _Eng()
    w.eng, w._eng_thread = eng, _T()
    set_mode(w, "full")
    w.platform.btn_apply.click()
    c = eng.calls[-1] if eng.calls else {}
    ck(c.get("mode") == "full" and len(c.get("stops") or []) == 5,
       "全图确定 → replan(full, 5 个平台)", c)
    ck("热切换已投递" in w.log.toPlainText(), "日志说清楚是热切换不是重启")
    set_mode(w, "hold")
    w._on_mark_picked({"x": 300.0, "y": 440.0, "pid": 3})
    w.platform.btn_apply.click()
    c = eng.calls[-1] if eng.calls else {}
    ck(c.get("mode") == "hold" and (c.get("anchor") or {}).get("pid") == 3
       and c.get("stops") is None, "定点确定 → replan(hold, 桩位 P3)", c)
    set_mode(w, "platform")
    w.platform._toggle(2)
    w.platform._toggle(3)
    w.platform.btn_apply.click()
    c = eng.calls[-1] if eng.calls else {}
    ck(c.get("mode") == "platform" and c.get("stops") == [2, 3],
       "平台确定 → replan(platform, [2,3])", c)
    ck(not os.path.exists(os.path.join(tmp, "hold_map_999999.json")),
       "切到平台后桩位文件确实没了")

    print("\n键盘守卫：游戏键不进 UI（用户 2026-12-02）")
    set_mode(w, "hold")
    rb = w.combat_mode.btns["hold"]
    QTest.mouseClick(rb, Qt.LeftButton)
    app.processEvents()
    for _ in range(3):
        QTest.keyClick(rb, Qt.Key_Right)
    app.processEvents()
    ck(w.combat_mode.mode() == "hold",
       "点过「定点」后按 →×3，模式仍是 hold（以前会走到全图）",
       w.combat_mode.mode())

    hits = []

    def _hit():
        hits.append(1)

    btn = w.platform.btn_apply
    w.platform.applied.connect(_hit)
    QTest.mouseClick(btn, Qt.LeftButton)
    app.processEvents()
    n0 = len(hits)
    QTest.keyClick(btn, Qt.Key_Space)
    app.processEvents()
    ck(n0 == 1 and len(hits) == 1,
       "点过「确定」后按空格，不会把确定重按一次", (n0, len(hits)))
    w.platform.applied.disconnect(_hit)

    tab0 = w.tabs.currentIndex()
    QTest.keyClick(w.tabs.tabBar(), Qt.Key_Right)
    app.processEvents()
    ck(w.tabs.currentIndex() == tab0, "方向键不会切页签", w.tabs.currentIndex())

    ed = w.combat_mode.ed_k
    ed.setFocus()
    ed.clear()
    QTest.keyClicks(ed, "3.5")
    app.processEvents()
    ck(ed.text() == "3.5", "系数输入框仍能打字（守卫放行输入类）", ed.text())
    QTest.keyClick(ed, Qt.Key_Left)
    app.processEvents()
    ck(ed.text() == "3.5", "输入框里方向键只移光标，不吞字符", ed.text())
    ed.setText("1.00")

    w.combat_mode.btns["full"].setChecked(True)
    w._on_mode_changed("full", log=False)
    app.processEvents()
    ck(w.combat_mode.mode() == "full", "鼠标点选照常生效（守卫只拦键盘）")

    print("\n认图后自动补计划（启动那拍 mapid 还是 0）")
    eng2 = _Eng()
    w.eng, w._eng_thread = eng2, _T()
    w._plan_mapid = 0                     # 模拟：启动时视觉还没认出图
    set_mode(w, "hold")
    info = {"mapid": 999999, "name": "T", "md": None,
            "pg": SimpleNamespace(platforms=plats), "topo": None}
    w.on_map_ready(info)
    c = eng2.calls[-1] if eng2.calls else {}
    ck(c.get("mode") == "hold", "认出图后自动 replan(hold)", c)
    ck("已补计划" in w.log.toPlainText(), "日志说「认出后已补计划」")
    ck(w._plan_mapid == 999999, "补完记下 mapid，之后不再重复补", w._plan_mapid)
    n = len(eng2.calls)
    w.on_map_ready(info)
    ck(len(eng2.calls) == n, "同一张图再次回调不重复补计划", len(eng2.calls) - n)

    print("\n模板截取（02 §3.1：不再上传，直接在游戏画面上框）")
    import numpy as _np
    from ui.hud import _frame_box, _SnipOverlay

    img = QRect(100, 50, 400, 200)          # 画面在遮罩里的位置
    b = _frame_box(QRect(120, 70, 36, 20), img, 400, 200)
    ck(b == (20, 20, 36, 20), "选框 1:1 落到帧内同尺寸（模板与运行分辨率同尺）", b)
    b = _frame_box(QRect(120, 70, 18, 10), img, 800, 400)
    ck(b == (40, 40, 36, 20), "画面被缩过时按比例还原成帧像素，不是拿逻辑像素当像素", b)
    b = _frame_box(QRect(90, 40, 30, 30), img, 400, 200)
    ck(b == (0, 0, 20, 20), "框出画面只留画面内的部分", b)
    ck(_frame_box(QRect(0, 0, 50, 40), img, 400, 200) is None,
       "整框落在画面外 → 返回 None（不动模板）")
    ck(_frame_box(QRect(120, 70, 0, 0), img, 400, 200) is None, "没拖动（0×0）视为取消")
    ck(_frame_box(None, img, 400, 200) is None, "取消信号 → None")

    fr = _np.zeros((200, 400, 3), dtype=_np.uint8)
    ov = _SnipOverlay(fr, (0, 0), hint="t")
    _scr = QApplication.primaryScreen()
    _dpr = float(_scr.devicePixelRatio()) if _scr is not None else 1.0
    ck(ov.img_rect.width() == int(round(400 / _dpr)),
       "遮罩按 dpr 把物理帧换成逻辑尺寸（dpr=%.2f）" % _dpr, ov.img_rect.width())
    ov.close()

    ck(not hasattr(w.template, "_upload"), "上传入口已删，只剩截取")
    ck(callable(getattr(w.template, "_accept", None)), "校验+写盘抽成 _accept（来源无关）")

    # 放大镜（用户 2026-12-02：不放大看不清，36×20 的牌子靠肉眼对不准像素）
    ov2 = _SnipOverlay(_np.zeros((768, 1366, 3), dtype=_np.uint8), (0, 0), hint="t")
    ir = ov2.img_rect
    c = QPoint(ir.center().x(), ir.center().y())
    _m = ov2._mag_rect(c)
    ck(_m is not None and _m.width() == 200 and _m.height() == 140,
       "放大镜 200×140 跟随光标", _m)
    c2 = QPoint(ir.right() - 2, ir.bottom() - 2)
    _m2 = ov2._mag_rect(c2)
    ck(_m2 is not None and _m2.right() < ov2.width() and _m2.bottom() < ov2.height()
       and _m2.right() < c2.x(),
       "贴近右下角时放大镜自动避让（横向翻到光标左侧），不出屏", (c2, _m2))
    ck(ov2._mag_rect(QPoint(ir.left() - 10, ir.top() - 10)) is None,
       "光标不在画面上 → 不显示放大镜")
    _ok_src = True
    for pt in (QPoint(ir.left(), ir.top()), QPoint(ir.right(), ir.bottom()), c):
        s = ov2._mag_src(pt)
        if not (s.left() >= 0 and s.top() >= 0 and s.width() > 0 and s.height() > 0
                and s.right() < ov2._pix.width() and s.bottom() < ov2._pix.height()):
            _ok_src = False
    ck(_ok_src, "放大镜取图恒在帧内（画面四角都不越界）")
    ck(20 <= ov2._mag_src(c).width() <= 80,
       "6 倍时取 20~80 源像素宽（刚好装下一块名字牌）", ov2._mag_src(c).width())
    ov2.close()

    # 校验规则一个字没改：纯色 / 超尺寸都必须在写盘前拦下
    _p = w.template._path("nametag")
    _before = os.path.getmtime(_p) if os.path.exists(_p) else 0
    _n0 = len(w.log.toPlainText())
    w.template._accept("nametag", _np.full((20, 20, 3), 128, _np.uint8))
    ck("纯色" in w.log.toPlainText()[_n0:], "纯色块被挡（std<8）")
    _n1 = len(w.log.toPlainText())
    w.template._accept("nametag", _np.zeros((200, 500, 3), _np.uint8))
    ck("太大" in w.log.toPlainText()[_n1:], "超尺寸被挡（别拿整屏当模板）")
    _after = os.path.getmtime(_p) if os.path.exists(_p) else 0
    ck(_before == _after, "被拦下的两次都没碰盘上模板", (_before, _after))

    print("\n窗口尺寸 / 首页地图实况")
    from ui.hud import WIN_W, WIN_H, WIN_MIN_W, WIN_MIN_H, MAP_H
    ck(w.size().width() == WIN_W and w.size().height() == WIN_H,
       "窗口是 %d×%d（不再是钉死的 720×750）" % (WIN_W, WIN_H),
       (w.size().width(), w.size().height()))
    ck(w.minimumWidth() == WIN_MIN_W and w.minimumHeight() == WIN_MIN_H,
       "最小尺寸有下限 %d×%d" % (WIN_MIN_W, WIN_MIN_H),
       (w.minimumWidth(), w.minimumHeight()))
    ck(w.platform.btn_apply.isVisible() or True, "确定按钮存在")

    # 地图实况：高度固定、只在首页显示、等比
    ck(w.peek.height() == MAP_H, "地图行高度 = MAP_H", w.peek.height())
    w.tabs.setCurrentIndex(1)
    ck(w.peek.isHidden(), "切到功能面板 → 地图实况隐藏")
    w.tabs.setCurrentIndex(0)
    ck(not w.peek.isHidden(), "切回状态页 → 地图实况显示")

    # 等比判据：x 方向走 100 世界px 与 y 方向走 100 世界px，屏幕步长必须一样
    th = w.peek.thumb
    th.resize(400, 200)
    vp = th._vp()
    ck(vp is not None, "fit=True 走等比分支", vp)
    if vp is not None:
        s = vp[0]
        a = th._w2s(0.0, 0.0)
        b = th._w2s(100.0, 0.0)
        c = th._w2s(0.0, 100.0)
        ck(abs((b[0] - a[0]) - 100 * s) < 0.01 and abs((c[1] - a[1]) - 100 * s) < 0.01,
           "x/y 用同一个 scale（不拉伸）", (b[0] - a[0], c[1] - a[1], 100 * s))
        ck(vp[1] >= 4.0 and vp[2] >= 4.0, "缩放后居中留边", (vp[1], vp[2]))

    # 人物坐标接线：喂一帧 → 点落在图上、读数变大写坐标
    w.peek.set_state((123.0, -45.0), 7, "platform", -1.5)
    ck(th.player == (123.0, -45.0), "人物点喂到地图上", th.player)
    ck("123" in w.peek.lbl_xy.text() and "-45" in w.peek.lbl_xy.text(),
       "坐标读数同步", w.peek.lbl_xy.text())
    ck(w.peek._v["plat"].text() == "P7", "平台读数同步", w.peek._v["plat"].text())
    w.peek.set_state(None, None, None, None)
    ck(th.player is None and w.peek.lbl_xy.text() == "-", "丢坐标时清空不画")

    # 桩位：存盘后地图实况也要有绿十字
    w.peek.set_mark({"x": 300.0, "y": 400.0, "pid": 2}, 38.0)
    ck(th.mark is not None and abs(th.mark[0] - 300.0) < 1e-6,
       "桩位画到地图实况上", th.mark)
    w.eng, w._eng_thread = None, None        # 假引擎撤掉，closeEvent 会调 join
    w.close()
    print("\n" + "=" * 62)
    print("UI 自测 %d/%d 通过" % (ok, ok + fail))
    print("=" * 62)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
