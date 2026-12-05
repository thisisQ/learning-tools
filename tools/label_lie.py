"""测谎 YOLO 数据集专用标注器（零依赖，OpenCV 窗口，直出 YOLO txt）。

为什么不用 LabelImg / X-AnyLabeling
----------------------------------
* 目标只有单类、框数少、需要**原图像素级放大**才能看到 3~6px 的折射边缘，
  LabelImg 的缩放在中文路径 + Qt 缩放下容易糊；
* 本工具用 INTER_NEAREST（最近邻）放大，保证看到的是原始像素；
* 直接读写 `labels/<split>/<stem>.txt` 的 YOLO 归一化格式，无导出步骤，不会串格式。

操作
----
  左键拖动        画框（松开即保存）
  右键点框内      删除该框
  a / ←           上一张
  d / →           下一张
  + / -           切换放大倍率 1x / 1.5x / 2x / 3x
  u               撤销最后一个框
  c               清空当前图所有框
  空格            下一张（等于 d）
  q / ESC         退出（自动保存）

标注口径
--------
  真身 + 所有能看清轮廓的诱饵，全部标成同一类（nc=1），不要漏框诱饵。

用法
----
PYTHONPATH=. python tools/label_lie.py --root logs/lie_yolo_try
"""
from __future__ import annotations

import argparse
import glob
import os

import cv2
import numpy as np

SCALES = [1.0, 1.5, 2.0, 3.0]


def imread_u(path: str):
    buf = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


class Labeler:
    def __init__(self, root: str, splits=("train", "val")):
        self.root = root
        self.items = []
        for sp in splits:
            for p in sorted(glob.glob(os.path.join(root, "images", sp, "*.png")) +
                            glob.glob(os.path.join(root, "images", sp, "*.jpg"))):
                self.items.append((sp, p))
        if not self.items:
            raise SystemExit("没有图片：%s/images/{train,val}" % root)
        self.i = self.recall()
        self.si = 0
        self.scale = SCALES[self.si]
        self.boxes = []          # 原图坐标 (x1,y1,x2,y2) float
        self.drag = None         # (x0,y0) 原图坐标
        self.hover = None        # 当前鼠标原图坐标
        self.win = "lie-label"
        cv2.namedWindow(self.win, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(self.win, self.on_mouse)
        self.load()

    # ---------- 文件 ----------
    def label_path(self, sp: str, img_path: str) -> str:
        stem = os.path.splitext(os.path.basename(img_path))[0]
        return os.path.join(self.root, "labels", sp, stem + ".txt")

    def load(self):
        sp, p = self.items[self.i]
        self.img = imread_u(p)
        if self.img is None:
            # 单张读不出来也不许杀进程：用灰底顶上，让人能按 d 跳过
            print("!! 读不出图，已跳过显示：%s" % p)
            self.img = np.zeros((500, 750, 3), np.uint8)
        self.h, self.w = self.img.shape[:2]
        self.boxes = []
        lp = self.label_path(sp, p)
        if os.path.exists(lp):
            for line in open(lp, encoding="utf-8"):
                f = line.split()
                if len(f) != 5:
                    continue
                _, cx, cy, bw, bh = f
                cx, cy, bw, bh = float(cx) * self.w, float(cy) * self.h, float(bw) * self.w, float(bh) * self.h
                self.boxes.append((cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))

    def save(self):
        sp, p = self.items[self.i]
        lp = self.label_path(sp, p)
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        with open(lp, "w", encoding="utf-8") as f:
            for x1, y1, x2, y2 in self.boxes:
                # 必须 clamp 到画面内。贴边画的框中心会算出 1.003~1.037，
                # ultralytics 见到就判 "non-normalized or out of bounds" 并把
                # **整张图丢弃**（不是丢这一个框）——实测 72 张里有 5 张被这样废掉。
                x1 = max(0.0, min(float(self.w), x1))
                y1 = max(0.0, min(float(self.h), y1))
                x2 = max(0.0, min(float(self.w), x2))
                y2 = max(0.0, min(float(self.h), y2))
                bw, bh = abs(x2 - x1) / self.w, abs(y2 - y1) / self.h
                if bw < 1e-4 or bh < 1e-4:
                    continue
                cx, cy = (x1 + x2) / 2 / self.w, (y1 + y2) / 2 / self.h
                f.write("0 %.6f %.6f %.6f %.6f\n" % (cx, cy, bw, bh))

    def goto(self, d: int):
        self.save()
        self.i = max(0, min(len(self.items) - 1, self.i + d))
        self.load()

    def goto_unlabeled(self, d: int = 1):
        """跳到下一张 txt 为空（尚未标过）的图，用来跳过已标好的旧集。"""
        self.save()
        n = len(self.items)
        for step in range(1, n + 1):
            j = (self.i + d * step) % n
            sp, p = self.items[j]
            lp = self.label_path(sp, p)
            if not (os.path.exists(lp) and os.path.getsize(lp) > 0):
                self.i = j
                self.load()
                return
        print("全部 %d 张都已有标签，没有未标的了" % n)

    # ---------- 进度记忆 ----------
    def _cursor_path(self) -> str:
        return os.path.join(self.root, ".cursor")

    def remember(self):
        try:
            with open(self._cursor_path(), "w", encoding="utf-8") as f:
                f.write(str(self.i))
        except OSError:
            pass

    def recall(self):
        p = self._cursor_path()
        if not os.path.exists(p):
            return 0
        try:
            v = int(open(p, encoding="utf-8").read().strip() or 0)
        except (OSError, ValueError):
            return 0
        return max(0, min(len(self.items) - 1, v))

    # ---------- 事件 ----------
    def to_img(self, x, y):
        return x / self.scale, y / self.scale

    def on_mouse(self, ev, x, y, flags, _):
        ix, iy = self.to_img(x, y)
        self.hover = (ix, iy)
        if ev == cv2.EVENT_LBUTTONDOWN:
            self.drag = (ix, iy)
        elif ev == cv2.EVENT_MOUSEMOVE and self.drag is not None:
            pass
        elif ev == cv2.EVENT_LBUTTONUP and self.drag is not None:
            x0, y0 = self.drag
            self.drag = None
            x1, y1, x2, y2 = min(x0, ix), min(y0, iy), max(x0, ix), max(y0, iy)
            if (x2 - x1) >= 3 and (y2 - y1) >= 3:
                self.boxes.append((x1, y1, x2, y2))
                self.save()
        elif ev == cv2.EVENT_RBUTTONUP:
            for k in range(len(self.boxes) - 1, -1, -1):
                x1, y1, x2, y2 = self.boxes[k]
                if x1 <= ix <= x2 and y1 <= iy <= y2:
                    self.boxes.pop(k)
                    self.save()
                    break

    # ---------- 渲染 ----------
    def draw(self):
        sc = self.scale
        vis = cv2.resize(self.img, (int(self.w * sc), int(self.h * sc)),
                         interpolation=cv2.INTER_NEAREST)
        for x1, y1, x2, y2 in self.boxes:
            a = (int(x1 * sc), int(y1 * sc))
            b = (int(x2 * sc), int(y2 * sc))
            cv2.rectangle(vis, a, b, (0, 255, 0), 2)
            cv2.putText(vis, "0", (a[0] + 2, max(12, a[1] - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
        if self.drag and self.hover:
            x0, y0 = self.drag
            x1, y1 = self.hover
            cv2.rectangle(vis, (int(min(x0, x1) * sc), int(min(y0, y1) * sc)),
                          (int(max(x0, x1) * sc), int(max(y0, y1) * sc)), (0, 200, 255), 1)
        sp, p = self.items[self.i]
        done = sum(1 for s, q in self.items
                   if os.path.getsize(self.label_path(s, q)) > 0)
        hud = ("[%d/%d] %s/%s   boxes=%d   x%.2g   labeled=%d   "
               "(L-drag=box  R-click=del  a/d=prev/next  n=next-unlabeled  "
               "+/-=zoom  u=undo  c=clear  q=save&quit, NOT the window X)"
               % (self.i + 1, len(self.items), sp, os.path.basename(p),
                  len(self.boxes), sc, done))
        cv2.rectangle(vis, (0, 0), (vis.shape[1], 26), (32, 32, 32), -1)
        cv2.putText(vis, hud, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.46,
                    (0, 255, 255), 1, cv2.LINE_AA)
        cv2.imshow(self.win, vis)

    def run(self):
        """主循环。三处保护：
        1. 窗口被点 X：getWindowProperty 检测到不可见就保存退出，不再让 imshow 抛异常；
        2. 任何异常都写 _label.log 并保存，绝不静默退出；
        3. finally 兜底 save + remember。
        """
        import traceback
        log = os.path.join(self.root, "_label.log")
        try:
            while True:
                self.draw()
                try:
                    vis = cv2.getWindowProperty(self.win, cv2.WND_PROP_VISIBLE)
                except cv2.error:
                    vis = 0.0
                if vis < 1:
                    print("窗口被关闭，已保存，重新打开会回到第 %d 张" % (self.i + 1))
                    break
                k = cv2.waitKeyEx(20)          # waitKeyEx 才拿得到方向键的扩展码
                if k == -1:
                    continue
                if k in (ord('q'), 27):
                    break
                elif k in (ord('d'), 32, 2555904, 2621440):   # d / 空格 / → / ↓
                    self.goto(1)
                    self.remember()
                elif k in (ord('a'), 2424832, 2490368):       # a / ← / ↑
                    self.goto(-1)
                    self.remember()
                elif k in (ord('+'), ord('=')):
                    self.si = min(len(SCALES) - 1, self.si + 1)
                    self.scale = SCALES[self.si]
                elif k in (ord('-'), ord('_')):
                    self.si = max(0, self.si - 1)
                    self.scale = SCALES[self.si]
                elif k == ord('n'):                           # 跳到下一张「未标」的图
                    self.goto_unlabeled(1)
                    self.remember()
                elif k == ord('u'):
                    if self.boxes:
                        self.boxes.pop()
                        self.save()
                elif k == ord('c'):
                    self.boxes = []
                    self.save()
        except BaseException:
            try:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(traceback.format_exc() + "\n")
            except OSError:
                pass
            raise
        finally:
            try:
                self.save()
                self.remember()
            except Exception:
                pass
            cv2.destroyAllWindows()
            print("已保存。标注结果：%s/labels/{train,val}" % self.root)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="logs/lie_yolo_try")
    a = ap.parse_args()
    Labeler(a.root).run()


if __name__ == "__main__":
    main()
