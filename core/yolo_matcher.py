# -*- coding: utf-8 -*-
"""L2 怪物识别的 YOLO 后端：替代 `Matcher` 的粗精双级模板金字塔。

为什么单独一个文件而不是改 `Matcher`：
`DetectWorker` 只认 `detect(frame, ts, mob_ids) -> DetectResult` 和 `close()`，
`MobTracker` / `CombatFSM` / `worldcoord` 一行都不用动。所以后端做成同接口的
平行实现，`config.mobdetect.backend` 一键切换，模板后端随时能切回来做对照
（03 §4 的模板金字塔在文档里，不删）。

和模板后端的三处语义差异（都是有意为之）：
1. **没有亚像素和锚点**：`anchor` 一律给 `(0, 0)`，`MobTracker` 见到 (0,0) 会自动
   退到 bbox 中心（`tracker.py:183`），这是现成的兜底，不需要额外映射表。
2. **没有三档尺度**：YOLO 对尺度是内生的，`scales/mirror_blocks/subpixel` 这些
   模板专用参数在这里一律不读，避免「改了半天发现改的是不生效的字段」。
3. **`templates` 是占位集合**：`engine.py` 用它判断「本图怪种有没有素材」
   （203 行）和统计活跃集覆盖率（514 行），只用到 `mob_id`，所以给个轻量对象即可。

ONNX 输出形状（ultralytics YOLO11，`nms=False` 导出）：
    (1, 4 + nc, 8400)  —— 列是 cx, cy, w, h, cls0..clsN-1，值是已过 sigmoid 的分数
老版本 v5/v8 会带 objectness（(1, N, 5+nc)），这里按「列数 - 4」判断是否多一列。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .config import load
from .matcher import Detection, DetectResult

# ultralytics 的 letterbox 填充色（训练和推理必须一致，否则边缘像素分布对不上）
_PAD = 114


@dataclass
class _Tpl:
    """占位模板：`engine.py` 只用 mob_id 和 name，不碰 frames。"""
    mob_id: int
    name: str


def _letterbox(frame: np.ndarray, imgsz: int) -> Tuple[np.ndarray, float, int, int]:
    h, w = frame.shape[:2]
    r = min(imgsz / float(h), imgsz / float(w))
    nw, nh = int(round(w * r)), int(round(h * r))
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR) \
        if (nw, nh) != (w, h) else frame
    dw, dh = (imgsz - nw) / 2.0, (imgsz - nh) / 2.0
    top, left = int(round(dh - 0.1)), int(round(dw - 0.1))
    canvas = np.full((imgsz, imgsz, 3), _PAD, np.uint8)
    canvas[top:top + nh, left:left + nw] = resized
    return canvas, r, left, top


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thr: float) -> List[int]:
    """按分降序做 IoU 抑制；boxes 是 xyxy。"""
    if boxes.size == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: List[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(x1[i], x1[rest])
        yy1 = np.maximum(y1[i], y1[rest])
        xx2 = np.minimum(x2[i], x2[rest])
        yy2 = np.minimum(y2[i], y2[rest])
        inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        iou = inter / np.maximum(1e-9, areas[i] + areas[rest] - inter)
        order = rest[iou <= iou_thr]
    return keep


class YoloMatcher:
    """`Matcher` 的同接口替代：ONNX Runtime 前向 + 自己做的 letterbox/NMS。"""

    def __init__(self, cfg: Optional[dict] = None, model_path: Optional[str] = None):
        self.cfg = cfg or load()
        yc = self.cfg.get("yolo") or {}
        dc = self.cfg.get("mobdetect") or {}

        self.model_path = model_path or yc.get("model_path") or ""
        if not self.model_path or not os.path.isfile(self.model_path):
            raise FileNotFoundError("YOLO 模型不存在：%s（先跑 tools/train_yolo.py）"
                                    % self.model_path)
        self.imgsz = int(yc.get("imgsz", 960))
        self.conf = float(yc.get("conf", 0.25))
        self.iou = float(yc.get("iou", 0.45))
        self.max_det = int(yc.get("max_det", 64))
        self.provider_want = str(yc.get("provider", "auto"))
        # 这两项跟模板后端共用，保证「UI 区不出框」的语义一致
        self.exclude_ui = bool(dc.get("exclude_ui", True))
        self.exclude_rects = dc.get("exclude_rects") or [
            [0.00, 0.00, 0.10, 0.25],
            [0.00, 0.90, 1.00, 1.00],
        ]

        # class_id → mob_id：优先读 onnx 旁边的 classes.json，其次 config.yolo.classes
        cpath = yc.get("classes") or (os.path.splitext(self.model_path)[0] + ".classes.json")
        self.mob_ids: List[int] = []
        self.names: List[str] = []
        if cpath and os.path.isfile(cpath):
            with open(cpath, encoding="utf-8") as f:
                d = json.load(f)
            self.mob_ids = [int(v) for v in d.get("mob_ids") or []]
            self.names = list(d.get("names") or [])
        if not self.mob_ids:
            raise RuntimeError("缺 class 映射：%s（tools/train_yolo.py 会一起导出）" % cpath)
        # 第 8 类「主角色」：label 名固定，类号跟着它走，不硬编码 7 ——
        # 将来类顺序变了（比如再加一类）也不会静默把别的类当成人。
        self.player_cid = -1
        for i, nm in enumerate(self.names):
            if nm in ("主角色", "player"):
                self.player_cid = i
                break
        # engine.py 只读 mob_id/name，给占位对象即可
        self.templates = [_Tpl(mid, nm) for mid, nm in
                          zip(self.mob_ids, self.names + [""] * len(self.mob_ids))]

        import onnxruntime as ort
        self._ort = ort
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        avail = ort.get_available_providers()
        want = self.provider_want.lower()
        if want == "cpu":
            providers = ["CPUExecutionProvider"]
        elif want in ("dml", "directml"):
            providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
        elif want == "cuda":
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        else:                     # auto：能用 GPU 就用
            providers = [p for p in ("DmlExecutionProvider", "CUDAExecutionProvider",
                                     "CPUExecutionProvider") if p in avail]
        self.providers = [p for p in providers if p in avail] or ["CPUExecutionProvider"]
        self.sess = ort.InferenceSession(self.model_path, sess_options=so,
                                         providers=self.providers)
        self.input_name = self.sess.get_inputs()[0].name
        self.last: Optional[DetectResult] = None
        self._warned: List[str] = []
        # 预热一次：第一次 run 会做内存分配/算子融合，不能让实机第一帧背这个开销
        self._warm()

    # ---------------------------------------------------------------- 内部

    def _warm(self) -> None:
        try:
            dummy = np.zeros((self.imgsz, self.imgsz, 3), np.uint8)
            self._infer(dummy)
        except Exception as e:
            self._warned.append("warmup: %r" % e)

    def _infer(self, canvas_bgr: np.ndarray) -> np.ndarray:
        """跑一次前向，返回 (N, 4+nc) 的原始输出（letterbox 坐标系）。"""
        rgb = cv2.cvtColor(canvas_bgr, cv2.COLOR_BGR2RGB)
        blob = rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.input_name: np.ascontiguousarray(blob)})[0]
        out = np.asarray(out)
        if out.ndim != 3:
            raise RuntimeError("ONNX 输出维度异常：%s" % (out.shape,))
        # (1, 4+nc, A) → (A, 4+nc)；已经转置过的就不再动
        if out.shape[1] < out.shape[2]:
            out = out.transpose(0, 2, 1)
        return out[0]

    def _excluded(self, cx: float, cy: float, W: int, H: int) -> bool:
        if not self.exclude_ui:
            return False
        for r in self.exclude_rects:
            x0, y0, x1, y1 = [float(v) for v in r]
            if x0 * W <= cx <= x1 * W and y0 * H <= cy <= y1 * H:
                return True
        return False

    # ---------------------------------------------------------------- 主流程

    def detect(self, frame: np.ndarray, ts: Optional[float] = None,
               mob_ids: Optional[set] = None) -> DetectResult:
        t0 = time.perf_counter()
        res = DetectResult(ts=time.perf_counter() if ts is None else float(ts))
        if frame is None or frame.ndim != 3:
            return res
        H, W = frame.shape[:2]
        canvas, r, left, top = _letterbox(frame, self.imgsz)

        pred = self._infer(canvas)                    # (A, 4+nc)
        if pred.shape[1] < 5:
            res.total_ms = (time.perf_counter() - t0) * 1000.0
            self.last = res
            return res
        nc = len(self.mob_ids)
        has_obj = pred.shape[1] == 5 + nc            # v5/v8 老格式
        cls_scores = pred[:, 5:] if has_obj else pred[:, 4:]
        if cls_scores.shape[1] != nc:
            nc = cls_scores.shape[1]                 # 模型类别数与 classes.json 不一致
        obj = pred[:, 4] if has_obj else 1.0
        cls_id = cls_scores.argmax(axis=1)
        score = cls_scores.max(axis=1) * (obj if has_obj else 1.0)

        m = score >= self.conf
        if not m.any():
            res.total_ms = (time.perf_counter() - t0) * 1000.0
            res.coarse_peak = float(score.max()) if score.size else 0.0
            self.last = res
            return res
        pred, cls_id, score = pred[m], cls_id[m], score[m]
        res.coarse_peak = float(score.max())
        res.coarse_candidates = int(len(score))

        # letterbox 坐标 → 原图 xyxy
        cx, cy, bw, bh = pred[:, 0], pred[:, 1], pred[:, 2], pred[:, 3]
        x1 = (cx - bw / 2.0 - left) / r
        y1 = (cy - bh / 2.0 - top) / r
        x2 = (cx + bw / 2.0 - left) / r
        y2 = (cy + bh / 2.0 - top) / r
        boxes = np.stack([x1, y1, x2, y2], axis=1)

        # 只压同一类内的重叠：跨类压制会让红/蓝蜗牛（外形几乎一样）互相挤掉，
        # 这一点在模板时代已经踩过（see matcher.nms_same_class 注释）。
        keep: List[int] = []
        for c in np.unique(cls_id):
            idx = np.nonzero(cls_id == c)[0]
            for k in _nms(boxes[idx], score[idx], self.iou):
                keep.append(int(idx[k]))
        keep.sort(key=lambda i: -score[i])

        out: List[Detection] = []
        plist: List[Detection] = []
        want = mob_ids
        for i in keep:
            cid = int(cls_id[i])
            mid = self.mob_ids[cid] if cid < len(self.mob_ids) else -1
            bx1 = max(0.0, float(boxes[i, 0]))
            by1 = max(0.0, float(boxes[i, 1]))
            bx2 = min(float(W), float(boxes[i, 2]))
            by2 = min(float(H), float(boxes[i, 3]))
            w, h = bx2 - bx1, by2 - by1
            if w < 6 or h < 6:                       # 贴边被裁废的框
                continue
            # ---- 第 8 类「主角色」：单独分流（2026-12-11）
            # 三处必须绕开的地方，绕错任何一处都会让「自己」重新变成怪：
            #   ① `mob_ids` 过滤：主角色本来就不在刷怪名单里，一过滤就丢；
            #   ② `_excluded`（UI 屏蔽区）：人走到画面下沿 10% 时框心会落进去，
            #      那是「掉坑/下跳」的常见位置，误丢一整帧就丢定位；
            #   ③ `max_det` 上限：怪多的时候不能因为截断把人物挤掉。
            if cid == self.player_cid and self.player_cid >= 0:
                nm = self.names[cid] if cid < len(self.names) else "主角色"
                plist.append(Detection(
                    mob_id=mid, name=nm,
                    box=(int(round(bx1)), int(round(by1)),
                         int(round(w)), int(round(h))),
                    score=float(score[i]), corr=float(score[i]), anchor=(0, 0),
                ))
                continue
            if len(out) >= self.max_det:
                break
            if want is not None and mid not in want:
                continue
            if self._excluded(bx1 + w / 2.0, by1 + h / 2.0, W, H):
                continue
            nm = self.names[cid] if cid < len(self.names) else str(mid)
            out.append(Detection(
                mob_id=mid, name=nm,
                box=(int(round(bx1)), int(round(by1)), int(round(w)), int(round(h))),
                score=float(score[i]), corr=float(score[i]),
                # anchor 故意留 (0,0)：MobTracker 会自动退到 bbox 中心
                anchor=(0, 0),
            ))
        # 同屏多个白衣路人都可能被框成主角色，按分排序交给上层挑
        plist.sort(key=lambda d: -d.score)
        res.player_dets = plist[:4]
        res.detections = out
        res.verified = len(out)
        res.total_ms = (time.perf_counter() - t0) * 1000.0
        self.last = res
        return res

    def detect_mobs(self, frame: np.ndarray, mob_ids, **kw) -> DetectResult:
        return self.detect(frame, mob_ids=set(mob_ids), **kw)

    def close(self) -> None:
        self.sess = None

    def info(self) -> str:
        return ("YOLO %s | imgsz %d conf %.2f iou %.2f | %d 类 %s | %s"
                % (os.path.basename(self.model_path), self.imgsz, self.conf, self.iou,
                   len(self.mob_ids), self.mob_ids, ",".join(self.providers)))

    def warnings(self) -> List[str]:
        return list(self._warned)
