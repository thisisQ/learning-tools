"""测谎 S2 —— 真实帧标注工具（鼠标拖框，写 YOLO txt）。

为什么要人工标这一步
--------------------
合成域能教模型「折射长什么样」，但教不了「这个游戏里数字/UI/诱饵长什么样」。
真实追踪段的真值只有 2 个点，模型把候选连成链之后还是不知道哪条是真的。
30~50 帧真实标注 = 唯一能把「多候选」压成「单框」的数据。

设计上一直在做减法
------------------
* **不是从零标**：进每一帧前先用当前权重预测，最高分框直接当预填。
  你只需要「拖一下改成对的」或「空格接受」，30 帧大概 10 分钟。
* 不做撤销栈、不做多框、不做格式选择、不做类别选择 —— 单类单框，写 YOLO txt。
* 拖框即存盘（翻页就落盘），不给你「忘了保存」的机会。

键位
----
    鼠标左键拖动   画新框（覆盖预填）
    空格           接受当前框，下一张
    n / →         下一张（自动存盘）
    p / ←         上一张
    d             清空本帧的框（这一帧确实没有目标时用）
    q / Esc       退出（当前帧也会存盘）

用法
----
    python tools/lie_label.py --dir logs/lie_grab_r2 --start 0 --end 60 ^
        --weights logs/lie_runs/lie_synth_v2/weights/best.pt
    python tools/lie_label.py --dir logs/lie_grab_r2 --export-preview 8   # 只导图看预填
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTS = (".png", ".bmp", ".jpg", ".jpeg")
WIN = "lie label"
MIN_SIDE = 24          # 小于这个的拖框当误触丢弃


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def list_files(d: str, start: int, end: int):
    fs = sorted(f for f in os.listdir(d) if f.lower().endswith(EXTS))
    if end > 0:
        fs = fs[start:end]
    else:
        fs = fs[start:]
    return [os.path.join(d, f) for f in fs]


def predict_prefill(files, weights, conf=0.02):
    """用当前权重给每帧一个预填框（最高分），拿不到就是 None。"""
    out = [None] * len(files)
    if not weights or not os.path.exists(weights):
        print("未给可用权重，从零开始标")
        return out
    from ultralytics import YOLO
    m = YOLO(weights)
    print("预填：%d 帧推理中…" % len(files), flush=True)
    for i, p in enumerate(files):
        r = m.predict(p, conf=conf, verbose=False, imgsz=576)[0]
        if r.boxes is None or len(r.boxes) == 0:
            continue
        j = int(r.boxes.conf.argmax())
        x0, y0, x1, y1 = (float(v) for v in r.boxes.xyxy[j])
        out[i] = (x0, y0, x1, y1, float(r.boxes.conf[j]))
    n = sum(1 for b in out if b)
    print("预填命中 %d/%d 帧" % (n, len(files)))
    return out


def write_yolo(out_dir: str, path: str, box, w: int, h: int):
    stem = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(out_dir, stem + ".txt")
    os.makedirs(out_dir, exist_ok=True)
    if box is None:
        open(dst, "w", encoding="utf-8").close()
        return
    x0, x1 = sorted((max(0.0, box[0]), min(float(w), box[2])))
    y0, y1 = sorted((max(0.0, box[1]), min(float(h), box[3])))
    if x1 - x0 < 2 or y1 - y0 < 2:
        open(dst, "w", encoding="utf-8").close()
        return
    with open(dst, "w", encoding="utf-8") as f:
        f.write("0 %.6f %.6f %.6f %.6f\n"
                % ((x0 + x1) / 2 / w, (y0 + y1) / 2 / h,
                   (x1 - x0) / w, (y1 - y0) / h))


class App:
    def __init__(self, files, out_dir, prefill):
        self.files = files
        self.out = out_dir
        self.boxes = [None if b is None else tuple(b[:4]) for b in prefill]
        self.confs = [0.0 if b is None else b[4] for b in prefill]
        self.i = 0
        self.img = None
        self.h = self.w = 0
        self.p0 = None
        self.drag = None
        self.load(0)

    def load(self, i):
        self.i = max(0, min(i, len(self.files) - 1))
        self.img = load_any(self.files[self.i])
        self.h, self.w = self.img.shape[:2]

    def save(self):
        write_yolo(self.out, self.files[self.i], self.boxes[self.i], self.w, self.h)

    def on_mouse(self, ev, x, y, flags, _p):
        if ev == cv2.EVENT_LBUTTONDOWN:
            self.p0 = (x, y)
            self.drag = None
        elif ev == cv2.EVENT_MOUSEMOVE and self.p0 is not None:
            self.drag = (self.p0[0], self.p0[1], x, y)
        elif ev == cv2.EVENT_LBUTTONUP and self.p0 is not None:
            x0, y0 = self.p0
            self.p0 = None
            self.drag = None
            if abs(x - x0) >= MIN_SIDE and abs(y - y0) >= MIN_SIDE:
                self.boxes[self.i] = (min(x0, x), min(y0, y),
                                      max(x0, x), max(y0, y))
                self.confs[self.i] = 1.0
                self.save()

    def render(self):
        v = self.img.copy()
        b = self.boxes[self.i]
        if b:
            c = (0, 200, 0) if self.confs[self.i] >= 0.99 else (0, 160, 255)
            cv2.rectangle(v, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), c, 2)
            tag = "manual" if self.confs[self.i] >= 0.99 else "%.2f" % self.confs[self.i]
            cv2.putText(v, tag, (int(b[0]), max(14, int(b[1]) - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, c, 2)
        if self.drag:
            x0, y0, x1, y1 = self.drag
            cv2.rectangle(v, (min(x0, x1), min(y0, y1)),
                          (max(x0, x1), max(y0, y1)), (255, 0, 255), 1)
        name = os.path.basename(self.files[self.i])
        cv2.rectangle(v, (0, 0), (self.w, 26), (0, 0, 0), -1)
        cv2.putText(v, "%d/%d  %s   [space]ok [n]ext [p]rev [d]el [q]uit"
                    % (self.i + 1, len(self.files), name),
                    (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return v

    def run(self):
        cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(WIN, self.on_mouse)
        while True:
            cv2.imshow(WIN, self.render())
            k = cv2.waitKey(15) & 0xFF
            if k in (ord("q"), 27):
                self.save()
                break
            if k in (ord(" "), ord("n"), 3, 83):
                self.save()
                if self.i < len(self.files) - 1:
                    self.load(self.i + 1)
                else:
                    break
            elif k in (ord("p"), 2, 81):
                self.save()
                self.load(self.i - 1)
            elif k == ord("d"):
                self.boxes[self.i] = None
                self.confs[self.i] = 1.0
                self.save()
        cv2.destroyWindow(WIN)
        print("已写入 %s" % self.out)


def export_preview(files, prefill, n, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    rows = []
    for p, b in list(zip(files, prefill))[:n]:
        im = load_any(p)
        if b:
            cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])),
                          (0, 0, 255), 2)
            cv2.putText(im, "%.2f" % b[4], (int(b[0]), max(14, int(b[1]) - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        rows.append(im)
    if not rows:
        return
    while len(rows) % 2:
        rows.append(np.zeros_like(rows[0]))
    out = np.vstack([np.hstack(rows[k:k + 2]) for k in range(0, len(rows), 2)])
    cv2.imwrite(dst, out)
    print("预览 %s" % dst)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="真实帧标注")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=0, help="0 = 到结尾")
    ap.add_argument("--out", default="", help="标签目录，默认 <dir>/labels")
    ap.add_argument("--weights", default="", help="预填权重")
    ap.add_argument("--export-preview", type=int, default=0,
                    help="不交互，只把前 N 帧预填画出来")
    a = ap.parse_args(argv)

    files = list_files(a.dir, a.start, a.end)
    if not files:
        raise SystemExit("没有图：%s" % a.dir)
    out = a.out or os.path.join(a.dir, "labels")
    prefill = predict_prefill(files, a.weights)

    if a.export_preview:
        export_preview(files, prefill, a.export_preview,
                       os.path.join(ROOT, "logs", "_probe", "label_prefill.jpg"))
        return 0

    print("共 %d 帧，标签写到 %s" % (len(files), out))
    App(files, out, prefill).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
