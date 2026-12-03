"""离屏渲染器：把抽出来的原版 arena shader 跑起来（第 8 步）。

依赖：moderngl>=5.13, glcontext>=3.2（已在 2026-12-03 装好）
素材：data/lie_webgl/{arena.frag, arena.vert, stone.png}（由 tools/lie_webgl_extract.py 抽出）

移植补丁（GLSL ES 3.00 -> GLSL 330 core），只有三处，其余原样：
  1. `#version 300 es` -> `#version 330 core`
  2. 删掉 `precision highp float;` / `precision highp int;`（桌面 GL 不需要，留着也能过，删掉更干净）
  3. `uniform vec4 cb0[142];` -> `cb0[144]`：原 shader 有一条分支读 cb0[142]，
     正好越界（142 个 vec4 的合法下标是 0..141）。数组放大到 144 并把多出来的清零即可，
     不改变任何实际取值，其余索引一律不动。

用法:
  python tools/lie_render.py --demo            # 出一张默认参数图
  python tools/lie_render.py --demo --out a.png --shape 4 --cx 375 --cy 250 --opacity 1
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, "data", "lie_webgl")

CB_LEN = 144          # 见上面的移植补丁 3
CANVAS = (750, 500)   # cb0[141] = (750, 500)


# ---------------------------------------------------------------- shader 移植


def port_glsl(text: str) -> str:
    """GLSL ES 3.00 -> GLSL 330 core（只改上面写明的三处）。"""
    text = re.sub(r"#version\s+300\s+es", "#version 330 core", text, count=1)
    text = re.sub(r"^[ \t]*precision\s+\w+\s+\w+\s*;[ \t]*\n", "", text, flags=re.M)
    text = text.replace("uniform vec4 cb0[142];", "uniform vec4 cb0[%d];" % CB_LEN)
    return text


def load_shaders(assets: str = ASSETS):
    frag = open(os.path.join(assets, "arena.frag"), encoding="utf-8").read()
    vert = open(os.path.join(assets, "arena.vert"), encoding="utf-8").read()
    return port_glsl(vert), port_glsl(frag)


# ---------------------------------------------------------------- 渲染器


class ArenaRenderer:
    """原版 arena 的单 pass 渲染器。常量缓冲语义见 data/lie_webgl/meta.json。

    常用槽位（slot = cb0 下标）：
      15  时间 (t/20, t, 2t, 3t)
      130 目标中心 ((x-375)/500, (y-250)/500, 5, 5)
      131 (1, 1, 1, opacity)
      135 (shapeId, noise, scale, 0)
      136 (counter-150, 0, 0, parts[0])
      137 (parts[1..3], scales[0])
      138 (scales[1..3], 0)
      141 (750, 500, 0, 0)
    """

    def __init__(self, size=CANVAS, assets: str = ASSETS, cb_len: int = CB_LEN):
        import moderngl

        self.size = (int(size[0]), int(size[1]))
        self.cb_len = cb_len
        self.ctx = moderngl.create_standalone_context(require=330)
        vs, fs = load_shaders(assets)
        try:
            self.prog = self.ctx.program(vertex_shader=vs, fragment_shader=fs)
        except Exception:
            # moderngl 的 program 失败只抛一行，把编译日志捞出来
            sys.stderr.write("shader 编译失败\n")
            raise

        self.ctx.disable(moderngl.DEPTH_TEST)
        self.vao = self.ctx.vertex_array(self.prog, [])
        for name in ("uProbeEnabled", "uHitTest"):
            if name in self.prog:
                self.prog[name].value = 0

        # 石头贴图：90x60 REPEAT + 线性过滤（与原版 texParameteri 一致）
        from PIL import Image

        im = Image.open(os.path.join(assets, "stone.png")).convert("RGBA")
        if im.size != (90, 60):
            raise ValueError("stone.png 尺寸异常: %s" % (im.size,))
        self.stone = self.ctx.texture(im.size, 4, im.tobytes())
        self.stone.repeat_x = True
        self.stone.repeat_y = True
        self.stone.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.stone.use(0)
        if "t0" in self.prog:
            self.prog["t0"].value = 0

        self.fbo = self.ctx.simple_framebuffer(self.size)
        self.cb = np.zeros(cb_len * 4, dtype="f4")
        self._loc = self.prog["cb0"]

    # -------------------------------------------------- 常量缓冲
    def clear_cb(self):
        self.cb[:] = 0.0

    def set(self, slot: int, values):
        v = list(values)
        if slot < 0 or slot >= self.cb_len:
            raise IndexError("cb0 槽位越界: %d" % slot)
        self.cb[slot * 4:slot * 4 + len(v)] = v

    def set_scalar(self, flat_index: int, value: float):
        self.cb[flat_index] = value

    # -------------------------------------------------- 便捷封装
    def set_time(self, t: float):
        """原版 paint(): set(15, [clock/20, clock, clock*2, clock*3])"""
        self.set(15, (t / 20.0, t, t * 2.0, t * 3.0))

    def set_target(self, cx: float, cy: float, opacity: float = 1.0):
        """cb0[130] 中心（UV = (px-375)/500, (py-250)/500），cb0[131] 白光透明度。"""
        self.set(130, ((cx - 375.0) / 500.0, (cy - 250.0) / 500.0, 5.0, 5.0))
        self.set(131, (1.0, 1.0, 1.0, opacity))

    def set_shape(self, shape_id: int, parts=None, scales=None,
                  noise=0.1, scale=0.05):
        """cb0[135] 形状号 + cb0[136..138] 四个部件与缩放。"""
        self.set(135, (shape_id, noise, scale, 0.0))
        p = list(parts) if parts else [0, 0, 0, 0]
        s = list(scales) if scales else [1.0, 1.0, 1.0, 1.0]
        self.set(136, (0.0, 0.0, 0.0, p[0]))
        self.set(137, (p[1], p[2], p[3], s[0]))
        self.set(138, (s[1], s[2], s[3], 0.0))

    def set_canvas(self, w=None, h=None):
        w = w or self.size[0]
        h = h or self.size[1]
        self.set(141, (float(w), float(h), 0.0, 0.0))

    # -------------------------------------------------- 出图
    def render(self) -> np.ndarray:
        """返回 (H, W, 3) uint8，RGB，行序自上而下。"""
        self.fbo.use()
        self.ctx.viewport = (0, 0, self.size[0], self.size[1])
        self._loc.write(self.cb.tobytes())
        self.vao.render(mode=4, vertices=3)      # GL_TRIANGLES
        raw = self.fbo.read(components=3, alignment=1)
        img = np.frombuffer(raw, dtype="u1").reshape(self.size[1], self.size[0], 3)
        return img[::-1].copy()

    def close(self):
        try:
            self.fbo.release()
            self.stone.release()
            self.vao.release()
            self.prog.release()
            self.ctx.release()
        except Exception:
            pass


def render_array(frame, out_dir, name="render.png"):
    """便利函数：BGR ndarray -> 写 PNG（给别的脚本用）。"""
    import cv2

    p = os.path.join(out_dir, name)
    cv2.imwrite(p, frame)
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="原版 arena shader 离屏渲染")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "logs", "lie_webgl_render.png"))
    ap.add_argument("--shape", type=int, default=4)
    ap.add_argument("--cx", type=float, default=375.0)
    ap.add_argument("--cy", type=float, default=250.0)
    ap.add_argument("--opacity", type=float, default=1.0)
    ap.add_argument("--time", type=float, default=3.0)
    ap.add_argument("--scale", type=float, default=0.05)
    ap.add_argument("--level", type=int, default=4)
    a = ap.parse_args(argv)

    import json

    shapes = json.load(open(os.path.join(ASSETS, "shapes.json"), encoding="utf-8"))
    level = shapes["difficulty"][max(0, min(len(shapes["difficulty"]) - 1, a.level))]

    r = ArenaRenderer()
    r.clear_cb()
    r.set_canvas()
    r.set_time(a.time)
    r.set_target(a.cx, a.cy, a.opacity)
    r.set_shape(a.shape, noise=level["noise"], scale=a.scale)
    # 部件开关（cb0[132]）：flags 决定 [3,0,2,1] 里前 flags 个置 1
    flags = np.zeros(4, dtype="f4")
    for k in shapes["part_flag_order"][: int(level["flags"])]:
        flags[k] = 1.0
    r.set(132, flags)
    r.set(133, (2.0, level["field1c"], 0.0, 0.0))
    r.set(134, (0.0, 0.0, 0.0, 0.0))
    img = r.render()
    r.close()

    import cv2

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    cv2.imwrite(a.out, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    print("写出 %s  %dx%d  shape=%d level=%d opacity=%.2f"
          % (a.out, img.shape[1], img.shape[0], a.shape, a.level, a.opacity))
    print("  像素统计: mean %.1f  std %.1f  min %d  max %d"
          % (img.mean(), img.std(), img.min(), img.max()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
