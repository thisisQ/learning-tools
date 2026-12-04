"""测谎 S2 —— 自动框抽检工具（不再人工标框）。

为什么要改
----------
`lie_autobox.py` 已经能从整周期相减 + 四方参考交集里自动给出真身框。追踪段的图形
本身在像素上不可见（中心 200×200 与四角对照区的梯度均值 75~84、99.9 分位 683~973
逐帧相同），人工"标 all-shapes"没有对象可标 —— 人唯一的职责变成**抽检**：
这个框看着合理就放行，歪了就否掉或拖一个正确的上去。

键位
----
    空格 / n / →   放行，下一张
    k              否掉（清空本帧标签），下一张
    p / ←          上一张
    鼠标左键拖动   重画（覆盖本帧所有框）
    鼠标右键点框   删掉那一个框
    r              恢复本帧的自动框（撤销手改）
    u              连放/暂停（**静态图看不出目标，必须靠运动看水波纹**）
    , / .          连放变慢 / 变快
    q / Esc        退出（当前帧也会落盘）

落盘
----
* 标签就是标准 YOLO txt（多框），直接给 `tools/lie_build_finetune.py` 用；
* 抽检决定写到 `<labels>/../review.csv`：name, decision(keep/reject/edit)。

用法
----
    python tools/lie_label.py --images logs/lie_autobox/images ^
        --labels logs/lie_autobox/labels
"""
from __future__ import annotations

import argparse
import csv
import os
import time

import cv2
import numpy as np

EXTS = (".png", ".bmp", ".jpg", ".jpeg")
WIN = "lie review"
MIN_SIDE = 24          # 小于这个的拖框当误触丢弃


def load_any(p: str):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def list_images(d: str, start: int, end: int):
    fs = sorted(f for f in os.listdir(d) if f.lower().endswith(EXTS))
    fs = fs[start:end] if end > 0 else fs[start:]
    return [os.path.join(d, f) for f in fs]


def read_boxes(label_dir: str, stem: str, w: int, h: int):
    """读 YOLO txt -> [(x0, y0, x1, y1)]（像素）。没有文件就是空列表。"""
    p = os.path.join(label_dir, stem + ".txt")
    out = []
    if not os.path.exists(p):
        return out
    with open(p, encoding="utf-8") as f:
        for line in f:
            s = line.split()
            if len(s) < 5:
                continue
            cx, cy, bw, bh = (float(v) for v in s[1:5])
            out.append(((cx - bw / 2) * w, (cy - bh / 2) * h,
                        (cx + bw / 2) * w, (cy + bh / 2) * h))
    return out


def write_boxes(label_dir: str, stem: str, boxes, w: int, h: int):
    os.makedirs(label_dir, exist_ok=True)
    p = os.path.join(label_dir, stem + ".txt")
    with open(p, "w", encoding="utf-8") as f:
        for b in boxes:
            x0, x1 = sorted((max(0.0, b[0]), min(float(w), b[2])))
            y0, y1 = sorted((max(0.0, b[1]), min(float(h), b[3])))
            if x1 - x0 < 2 or y1 - y0 < 2:
                continue
            f.write("0 %.6f %.6f %.6f %.6f\n"
                    % ((x0 + x1) / 2 / w, (y0 + y1) / 2 / h,
                       (x1 - x0) / w, (y1 - y0) / h))


class App:
    def __init__(self, files, label_dir, decisions, play_fps=20.0):
        self.files = files
        self.lab = label_dir
        self.dec = decisions          # stem -> 'keep' / 'reject' / 'edit'
        self.playing = False
        self.play_dt = 1.0 / max(play_fps, 1.0)
        self._t_next = 0.0
        self.i = 0
        self.boxes = []               # 当前帧
        self.origin = []              # 自动框（撤销用）
        self.img = None
        self.h = self.w = 0
        self.p0 = None
        self.drag = None
        self.load(0)

    @property
    def stem(self):
        return os.path.splitext(os.path.basename(self.files[self.i]))[0]

    def load(self, i):
        self.i = max(0, min(i, len(self.files) - 1))
        self.img = load_any(self.files[self.i])
        self.h, self.w = self.img.shape[:2]
        self.boxes = read_boxes(self.lab, self.stem, self.w, self.h)
        self.origin = list(self.boxes)

    def save(self, decision=None):
        write_boxes(self.lab, self.stem, self.boxes, self.w, self.h)
        if decision is None:
            decision = self.dec.get(self.stem)
        if decision:
            self.dec[self.stem] = decision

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
                self.boxes = [(min(x0, x), min(y0, y),
                               max(x0, x), max(y0, y))]
                self.save("edit")
        elif ev == cv2.EVENT_RBUTTONDOWN:
            for k, b in enumerate(self.boxes):
                if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                    self.boxes.pop(k)
                    self.save("edit")
                    break

    def render(self):
        v = self.img.copy()
        for b in self.boxes:
            cv2.rectangle(v, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])),
                          (0, 200, 0), 2)
        if self.drag:
            x0, y0, x1, y1 = self.drag
            cv2.rectangle(v, (min(x0, x1), min(y0, y1)),
                          (max(x0, x1), max(y0, y1)), (255, 0, 255), 1)
        d = self.dec.get(self.stem, "")
        tag = {"keep": "KEEP", "reject": "REJECT", "edit": "EDITED"}.get(d, "-")
        cv2.rectangle(v, (0, 0), (self.w, 26), (0, 0, 0), -1)
        mode = ("PLAY %.0ffps" % (1.0 / self.play_dt)) if self.playing else "PAUSE"
        cv2.putText(v, "%d/%d  %s  box=%d  %s  %s   [space]ok [k]reject [u]play [q]uit"
                    % (self.i + 1, len(self.files), self.stem, len(self.boxes), tag, mode),
                    (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return v

    def run(self):
        cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(WIN, self.on_mouse)
        while True:
            if self.playing and time.perf_counter() >= self._t_next:
                self._t_next = time.perf_counter() + self.play_dt
                if self.i < len(self.files) - 1:
                    self.load(self.i + 1)
                else:
                    self.playing = False
            cv2.imshow(WIN, self.render())
            k = cv2.waitKey(15) & 0xFF
            if k in (ord("q"), 27):
                self.save()
                break
            if k in (ord(" "), ord("n"), 3, 83):
                self.save("keep" if self.boxes else "reject")
                if self.i < len(self.files) - 1:
                    self.load(self.i + 1)
                else:
                    break
            elif k == ord("k"):
                self.boxes = []
                self.save("reject")
                if self.i < len(self.files) - 1:
                    self.load(self.i + 1)
                else:
                    break
            elif k in (ord("p"), 2, 81):
                self.save()
                self.load(self.i - 1)
            elif k == ord("r"):
                self.boxes = list(self.origin)
                self.save("keep" if self.boxes else "reject")
            elif k == ord("u"):
                self.playing = not self.playing
                self._t_next = time.perf_counter()
            elif k == ord(","):
                self.play_dt = min(self.play_dt * 1.5, 0.5)
            elif k == ord("."):
                self.play_dt = max(self.play_dt / 1.5, 1 / 240.0)
        cv2.destroyWindow(WIN)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="自动框抽检")
    ap.add_argument("--images", required=True)
    ap.add_argument("--labels", default="", help="默认 <images>/../labels")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=0, help="0 = 到结尾")
    ap.add_argument("--play-fps", type=float, default=20.0, help="连放帧率")
    a = ap.parse_args(argv)

    files = list_images(a.images, a.start, a.end)
    if not files:
        raise SystemExit("没有图：%s" % a.images)
    lab = a.labels or os.path.join(os.path.dirname(a.images.rstrip("/\\")), "labels")
    dec_path = os.path.join(os.path.dirname(lab.rstrip("/\\")), "review.csv")
    dec = {}
    if os.path.exists(dec_path):
        with open(dec_path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                dec[r["name"]] = r["decision"]
    print("共 %d 帧，标签 %s" % (len(files), lab))
    app = App(files, lab, dec, a.play_fps)
    app.run()

    rows = sorted(dec.items())
    with open(dec_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "decision"])
        for k, v in rows:
            w.writerow([k, v])
    nk = sum(1 for _, v in rows if v == "keep")
    nr = sum(1 for _, v in rows if v == "reject")
    ne = sum(1 for _, v in rows if v == "edit")
    print("抽检结果：放行 %d / 否掉 %d / 手改 %d -> %s" % (nk, nr, ne, dec_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
