# -*- coding: utf-8 -*-
"""自动动作面板的「存了能读回来」往返自测（只读，不碰真 config.json）。

    python tools/probe_action_cfg.py

覆盖用户 2026-12-10 提的三件事：
  1. 面板 state() → load_state() 一圈回来值不变（含手打的键）
  2. `skills.active` 灌回技能下拉
  3. config.json 是**读-改-写**：只动目标段，别的段（patrol/lie/…）原样不动

窗口用 offscreen 起，不会在屏幕上弹东西。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.hud import AutoActionPanel, apply_key, patch_config  # noqa: E402

_fails = 0


def ck(ok: bool, name: str, detail: str = "") -> None:
    global _fails
    print("  [%s] %s%s" % ("PASS" if ok else "FAIL", name,
                           ("" if ok or not detail else "  ← " + detail)))
    if not ok:
        _fails += 1


def main() -> int:
    app = QApplication.instance() or QApplication([])   # noqa: F841

    print("\n[1] 构造默认值")
    p = AutoActionPanel()
    s = p.state()
    ck(s["fixed"] == {"atk": "ctrl", "jump": "alt", "dash": ""},
       "攻击/跳跃=ctrl/alt，闪现=空（未选）", str(s["fixed"]))
    ck(s["hp"]["value"] == 70.0 and s["hp"]["key"] == "3"
       and s["mp"]["value"] == 50.0 and s["mp"]["key"] == "4",
       "回血 70%/3、回蓝 50%/4", "%s %s" % (s["hp"], s["mp"]))
    ck(all(not s[k]["on"] for k in ("hp", "mp", "rapid1")), "勾选默认全关")
    # 2026-12-16：自动按键间隔必须整数秒，输入框不放小数点进去
    ck(isinstance(s["rapid1"]["value"], int) and s["rapid1"]["value"] == 1,
       "默认自动按键值 = 整数 1（不是 1.0）", repr(s["rapid1"]["value"]))
    ed = p.val["rapid1"]
    ck(ed.text() == "1" and ed.hasAcceptableInput(), "输入框默认显示 '1' 且合法", ed.text())
    ed.setText("2.5")
    ck(not ed.hasAcceptableInput(), "输入 '2.5' → validator 不认可（小数被拒）", ed.text())
    ed.setText("0")
    ck(not ed.hasAcceptableInput(), "输入 '0'（下界外）不认可", ed.text())
    ed.setText("1")

    print("\n[2] 改一套非默认值 → state()")
    p.fixed["atk"].setCurrentText("shift")
    p.fixed["dash"].setCurrentText("x")             # 手打（不在下拉列表里也要存）
    p.chk["hp"].setChecked(True)
    i = p.val["hp"].findData(30)
    p.val["hp"].setCurrentIndex(i)
    apply_key(p.key["hp"], "5")
    p.chk["rapid1"].setChecked(True)
    p.val["rapid1"].setText("3")
    apply_key(p.key["rapid1"], "f9")                # 手打键
    s1 = p.state()
    ck(s1["fixed"]["atk"] == "shift", "攻击键改成 shift", s1["fixed"]["atk"])
    ck(s1["fixed"]["dash"] == "x", "闪现手打成 x", s1["fixed"]["dash"])
    ck(s1["hp"]["on"] and s1["hp"]["value"] == 30.0 and s1["hp"]["key"] == "5",
       "回血 开/30%/5", str(s1["hp"]))
    ck(s1["rapid1"]["value"] == 3 and isinstance(s1["rapid1"]["value"], int)
       and s1["rapid1"]["key"] == "f9",
       "自动按键1 整数 3 秒/手打 f9", str(s1["rapid1"]))

    print("\n[3] 新面板 load_state(s1) → 值应一模一样")
    p2 = AutoActionPanel()
    p2.load_state(s1, skill_id="")
    s2 = p2.state()
    ck(s2 == s1, "state → load_state → state 完全相等",
       "%s\n        vs %s" % (s2, s1))

    print("\n[3b] 旧配置小数（2.5）灌回 → 取整成整数秒显示")
    p5 = AutoActionPanel()
    p5.load_state({"rapid2": {"on": True, "value": 2.5, "key": "f9"}})
    ck(p5.val["rapid2"].text() == "3" and p5.state()["rapid2"]["value"] == 3,
       "2.5 → 3（四舍五入取整，输入框无小数点）",
       "%r / %r" % (p5.val["rapid2"].text(), p5.state()["rapid2"]["value"]))

    print("\n[4] 空值不该写成列表第一项")
    p3 = AutoActionPanel()
    p3.load_state({"fixed": {"atk": "", "jump": "", "dash": ""}})
    s3 = p3.state()
    ck(s3["fixed"]["atk"] == "" and p3.fixed["atk"].currentIndex() == -1,
       "空串 → 保持「选键」未选（index=-1）",
       "atk=%r idx=%d" % (s3["fixed"]["atk"], p3.fixed["atk"].currentIndex()))

    print("\n[5] config.json 读-改-写：只动目标段")
    with tempfile.TemporaryDirectory() as td:
        from core import config as _c
        old_fp = _c.CONF_FILE
        _c.CONF_FILE = os.path.join(td, "config.json")
        try:
            with open(_c.CONF_FILE, "w", encoding="utf-8") as f:
                json.dump({"patrol": {"platforms": [12], "mode": "platform"},
                           "lie": {"hz": 120.0},
                           "action": {"fixed": {"atk": "keep"}}}, f)
            patch_config("action", {"fixed": {"atk": "ctrl"}, "hp": {"on": True}})
            got = json.load(open(_c.CONF_FILE, encoding="utf-8"))
            ck(got["patrol"] == {"platforms": [12], "mode": "platform"},
               "patrol 段一字不动", str(got.get("patrol")))
            ck(got["lie"] == {"hz": 120.0}, "lie 段一字不动", str(got.get("lie")))
            ck(got["action"]["fixed"]["atk"] == "ctrl",
               "action 段被覆盖", str(got.get("action")))
            ck(got["action"]["hp"] == {"on": True},
               "action 段内新增键（不是整段替换）", str(got.get("action")))

            patch_config("skills", {"active": "2001002"})
            got = json.load(open(_c.CONF_FILE, encoding="utf-8"))
            ck(got["skills"] == {"active": "2001002"}, "skills 段落盘", str(got.get("skills")))
            ck(got["action"]["fixed"]["atk"] == "ctrl", "写 skills 没把 action 抹掉")
        finally:
            _c.CONF_FILE = old_fp

    print("\n[6] 技能：灌回下拉 + 手打全名也认")
    p4 = AutoActionPanel()
    rows = [(p4.skill.itemData(i), p4.skill.itemText(i)) for i in range(p4.skill.count())]
    ck(len(rows) >= 2, "技能表非空（assets/skills.json）", "%d 项" % len(rows))
    if len(rows) >= 2:
        sid0, name0 = rows[0]
        sid1, name1 = rows[1]
        p4.load_state({}, skill_id=sid0)
        ck(p4.skill_id() == sid0, "load_state(skill_id) 把下拉摆到那一项",
           "期望 %s 实测 %s" % (sid0, p4.skill_id()))
        # 从下拉点选
        p4.skill.setCurrentIndex(1)
        ck(p4.skill_id() == sid1, "下拉点选 → 拿到自己的 ID",
           "期望 %s 实测 %s" % (sid1, p4.skill_id()))
        # 手打：只改编辑框文本，index 不动（这才是用户真实操作）
        p4.skill.setCurrentIndex(0)
        p4.skill.lineEdit().setText(name1)
        ck(p4.skill.itemText(p4.skill.currentIndex()) != name1, "前提：手打后 index 没跟着变")
        ck(p4.skill_id() == sid1, "手打技能全名 → 反查得到 ID（旧代码会报上一项）",
           "期望 %s 实测 %s" % (sid1, p4.skill_id()))
        # 手打一个不在表里的名字 → 空（不报旧值）
        p4.skill.lineEdit().setText("这不是技能")
        ck(p4.skill_id() == "", "手打不存在的名字 → 空，不偷偷报旧值",
           "实测 %r" % p4.skill_id())

    print("\n" + "=" * 62)
    print("自测 %d 条失败" % _fails)
    return 1 if _fails else 0


if __name__ == "__main__":
    sys.exit(main())
