"""从 tools/lie_ref/滑鼠001.html 抽出原版 arena 渲染管线（第 7 步）。

抽出来的东西：
  arena.frag / arena.vert   —— 原版片元/顶点着色器（GLSL ES 3.00）
  stone.png                 —— 90x60 REPEAT 平铺的石头贴图
  native_atlas.png          —— 2048x2048 原版图集（倒计时数字、准星光标）
  cursor.png                —— 准星
  shapes.json               —— 5 档难度预设 + 50 个组合变体（parts/scales）
  meta.json                 —— cb0 槽位语义 + 源文件 sha1

零依赖（只用标准库 + PIL），不渲染、不联网。

用法:
  python tools/lie_webgl_extract.py
  python tools/lie_webgl_extract.py --html tools/lie_ref/滑鼠001.html --out data/lie_webgl
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_HTML = os.path.join(ROOT, "tools", "lie_ref", "滑鼠001.html")
DEFAULT_OUT = os.path.join(ROOT, "data", "lie_webgl")

# ---------------------------------------------------------------- cb0 槽位语义
# 来自 S(level, shape) 常数 520/524/528/532/536/540/544/548/552/564 与 paint() 的 set(15)/set(130)/set(131)
CB_SLOTS = {
    "15": "时间: (t/20, t, 2t, 3t) —— 背景是四个时间尺度的叠加，所以没有整周期",
    "130": "目标中心: ((x-375)/500, (y-250)/500, 5, 5)  ← 真值就在这",
    "131": "白光: (1, 1, 1, opacity)，opacity = 1-(counter-150)/20",
    "132": "部件启用位: [3,0,2,1].slice(0, flags) 置 1",
    "133": "(2, field1c, rand(-.675,.675), rand(-.45,.45))",
    "134": "(rand(-.675,.675), rand(-.45,.45), rand(0,2pi), rand(0,2pi))",
    "135": "(shapeId, noise, scale, 0)",
    "136": "(counter-150, 0, 0, parts[0])",
    "137": "(parts[1], parts[2], parts[3], scales[0])",
    "138": "(scales[1], scales[2], scales[3], 0)",
    "141": "(750, 500, 0, 0) —— 画布尺寸",
}

# ---------------------------------------------------------------- JS 字面量解析


class _JsParser:
    """够用的 JS 对象/数组字面量解析器：数字、字符串、true/false/null、裸键名。"""

    def __init__(self, s: str, pos: int = 0):
        self.s = s
        self.i = pos

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n,":
            if self.s[self.i] == ",":
                break
            self.i += 1

    def skip(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def value(self):
        self.skip()
        c = self.s[self.i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "\"'`":
            return self.string()
        return self.primitive()

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "\\":
                nxt = self.s[self.i + 1]
                if nxt == "u":
                    out.append(chr(int(self.s[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                self.i += 2
                continue
            if c == q:
                self.i += 1
                break
            out.append(c)
            self.i += 1
        return "".join(out)

    def primitive(self):
        start = self.i
        while self.i < len(self.s) and self.s[self.i] not in ",]}:) ":
            self.i += 1
        tok = self.s[start:self.i]
        if tok == "true":
            return True
        if tok == "false":
            return False
        if tok in ("null", "undefined"):
            return None
        try:
            return float(tok) if ("." in tok or "e" in tok.lower()) else int(tok)
        except ValueError:
            return tok

    def obj(self):
        assert self.s[self.i] == "{"
        self.i += 1
        out = {}
        while True:
            self.skip()
            if self.s[self.i] == "}":
                self.i += 1
                break
            if self.s[self.i] in "\"'":
                key = self.string()
            else:
                start = self.i
                while self.s[self.i] not in ":,}":
                    self.i += 1
                key = self.s[start:self.i].strip()
            self.skip()
            assert self.s[self.i] == ":", (self.i, self.s[self.i - 20:self.i + 20])
            self.i += 1
            out[key] = self.value()
            self.skip()
            if self.s[self.i] == ",":
                self.i += 1
            elif self.s[self.i] == "}":
                self.i += 1
                break
        return out

    def arr(self):
        assert self.s[self.i] == "["
        self.i += 1
        out = []
        while True:
            self.skip()
            if self.s[self.i] == "]":
                self.i += 1
                break
            out.append(self.value())
            self.skip()
            if self.s[self.i] == ",":
                self.i += 1
            elif self.s[self.i] == "]":
                self.i += 1
                break
        return out


def _find_bracket(src: str, open_pos: int) -> int:
    """从 open_pos 的 [ 或 { 开始做括号配对，返回闭合位置。"""
    pairs = {"[": "]", "{": "}"}
    stack = [pairs[src[open_pos]]]
    i = open_pos + 1
    in_str = None
    while i < len(src):
        c = src[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == in_str:
                in_str = None
        elif c in "\"'`":
            in_str = c
        elif c in pairs:
            stack.append(pairs[c])
        elif c in "]}":
            if not stack or c != stack[-1]:
                raise ValueError("括号不匹配 @%d" % i)
            stack.pop()
            if not stack:
                return i
        i += 1
    raise ValueError("未闭合 @%d" % open_pos)


def _after(src: str, marker: str, open_ch: str = "[") -> tuple:
    """找到 marker 后第一个 open_ch 位置并解析，返回 (解析结果, 结束位置)。

    用 rfind：HTML 里三段脚本拼在一起，Phaser 压缩包里也有 `var Z=` 之类的短名，
    而我们要的东西全在最后那段 app 脚本里，取最后一次出现才稳。
    """
    i = src.rfind(marker)
    if i < 0:
        raise KeyError(marker)
    j = src.find(open_ch, i)
    end = _find_bracket(src, j)
    return _JsParser(src, j).value(), end


def _backtick_text(src: str, marker: str) -> str:
    i = src.rfind(marker)
    if i < 0:
        raise KeyError(marker)
    a = src.find("`", i)
    b = src.find("`", a + 1)
    if a < 0 or b < 0:
        raise ValueError("没找到反引号字符串: " + marker)
    return src[a + 1:b]


def _data_uri(src: str, key: str) -> bytes:
    m = re.search(r'"%s"\s*,\s*"data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=]+)"' % re.escape(key), src)
    if not m:
        raise KeyError("no data uri for " + key)
    return base64.b64decode(m.group(1))


# ---------------------------------------------------------------- 主流程


def extract(html_path: str, out_dir: str) -> dict:
    raw = open(html_path, "rb").read()
    src = raw.decode("utf-8", "replace")
    # 源码里中文是 \uXXXX 转义的，先还原，后面解析名字才不会出错
    src = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), src)

    os.makedirs(out_dir, exist_ok=True)
    report = {}

    # 1) shader
    frag = _backtick_text(src, 'add("arena-fragment"')
    vert = _backtick_text(src, 'add("arena-vertex"')
    for name, text in (("arena.frag", frag), ("arena.vert", vert)):
        p = os.path.join(out_dir, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        report[name] = len(text)

    # 2) 贴图
    from PIL import Image

    for key, fname in (("stone", "stone.png"), ("native-atlas", "native_atlas.png"),
                       ("cursor-native", "cursor.png")):
        blob = _data_uri(src, key)
        im = Image.open(io.BytesIO(blob))
        im.load()
        im.save(os.path.join(out_dir, fname))
        report[fname] = "%dx%d %s" % (im.size[0], im.size[1], im.mode)

    # 3) 难度预设 + 变体池
    diff, _ = _after(src, "var Z=")
    _k = src.rfind(",e=[1,2,0,3]")                  # e=[1,2,0,3] 变体池
    pool = _JsParser(src, src.find("[", _k)).value()
    report["difficulty_levels"] = len(diff)
    report["variant_pool"] = pool

    # 4) 阶段一 20 个形状（只有名字，无 parts）
    names, _ = _after(src, "var Y=")
    stage1 = []
    for i in range(20):
        if i < len(names):
            nm = names[i]
        else:
            nm = "原版图形 %02d" % (i + 1)
        stage1.append({"id": i, "name": nm})
    report["stage1_shapes"] = len(stage1)

    # 5) 阶段二 50 个组合变体（带 parts/scales）
    stage2, _ = _after(src, "async function V(){return")
    report["stage2_variants"] = len(stage2)

    shapes = {
        "difficulty": diff,
        "variant_pool": pool,
        "stage1": stage1,
        "stage2": stage2,
        "part_flag_order": [3, 0, 2, 1],
    }
    with open(os.path.join(out_dir, "shapes.json"), "w", encoding="utf-8") as f:
        json.dump(shapes, f, ensure_ascii=False, indent=1)

    meta = {
        "source": os.path.relpath(html_path, ROOT).replace("\\", "/"),
        "source_sha1": hashlib.sha1(raw).hexdigest(),
        "source_bytes": len(raw),
        "canvas": [750, 500],
        "stone_tile": [90, 60],
        "frag_chars": len(frag),
        "vert_chars": len(vert),
        "cb_slots": CB_SLOTS,
    }
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="抽 滑鼠001.html 的原版 arena 渲染管线")
    ap.add_argument("--html", default=DEFAULT_HTML)
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    if not os.path.exists(a.html):
        print("找不到 %s" % a.html, file=sys.stderr)
        return 2
    rep = extract(a.html, a.out)
    print("输出目录: %s" % a.out)
    for k, v in rep.items():
        print("  %-18s %s" % (k, v))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
