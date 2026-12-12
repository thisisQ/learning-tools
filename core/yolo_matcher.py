# -*- coding: utf-8 -*-
"""L2 怪物识别的 YOLO 后端：ultralytics + torch，GPU 优先。

为什么从 onnxruntime 换成 torch（2026-12-12 实测决定，不是拍的）：
同一模型 mob_wz_v6、imgsz 960、1366x768 输入，端到端（含前后处理 + NMS）：
    onnxruntime CPU 版 41.6ms（其中推理 33.6ms）
    ultralytics CPU    22.6ms
    ultralytics CUDA    8.0ms   ← 5.2x，且 8ms < 16.7ms 帧预算，检测不再拖后腿
ORT CPU 之所以慢，除了 CPU EP 本身，还有原手写 `to_tensor` 产出的是**非连续内存**
（`C_CONTIGUOUS=False`），ORT 拿到后要内部再拷一次。而 ultralytics 的 letterbox/NMS
用 torch 实现，比手写 numpy 版更快也更稳。所以 `_letterbox` / `_nms` / `_infer` /
provider 选择（cpu/dml/cuda/auto）整体删除，`yolo.provider` 配置项不再生效。
要回到 ONNX 那条路，从 git 历史取回本文件的旧版本。

接口不变：`detect(frame, ts, mob_ids) -> DetectResult`、`close()`、`info()`、`warnings()`。
`DetectWorker` / `MobTracker` / `CombatFSM` / `worldcoord` 一行不用动。

和模板后端的三处语义差异（沿用，未改）：
1. **没有亚像素和锚点**：`anchor` 一律给 `(0, 0)`，`MobTracker` 见到 (0,0) 会自动
   退到 bbox 中心（`tracker.py:183`）。
2. **没有三档尺度**：YOLO 对尺度是内生的。
3. **`templates` 是占位集合**：`engine.py` 只用 `mob_id` / `name`。

坐标：ultralytics 的 `boxes.xyxy` **已经是原图像素坐标**（它内部把 letterbox 还原了），
不需要再乘 `1/r` 减 offset —— 这是替换后比旧实现少的一整段易错代码。

NMS：`agnostic_nms=False` 即「按类各自压」，正好等于旧实现「只压同一类内的重叠」的语义
（跨类压制会让红/蓝蜗牛互相挤掉，see matcher.nms_same_class 注释）。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from .config import load
from .matcher import Detection, DetectResult


@dataclass
class _Tpl:
    """占位模板：`engine.py` 只用 mob_id 和 name，不碰 frames。"""
    mob_id: int
    name: str


_DIR_TAILS = (("left", ("_左", "_left", "左")),
              ("right", ("_右", "_right", "右")),
              ("center", ("_中", "_center", "中")))


def player_class_map(names) -> Tuple[set, Dict[int, str]]:
    """从类别名里认出「哪些类是人」和「哪个类是什么方向」。

    2026-12-12 起模型是合并的：0/1 是怪，2/3/4 是 主角色_左/_右/_中。
    类号一律按**名字**认，不硬编码 —— 换数据集顺序变了也不会静默认错人。
    单独抽出来是为了自测能在不加载权重的前提下验这套映射。

    返回 (玩家类号集合, {类号: left/right/center})。老模型只有一个「主角色」
    类（无方向）时，第二个返回空 dict —— 那时 `player_dir` 恒为 None。
    """
    cids = set()
    dirs: Dict[int, str] = {}
    for i, nm in enumerate(names or ()):
        s = str(nm)
        if s in ("主角色", "player") or s.startswith("主角色"):
            cids.add(i)
            for k, tails in _DIR_TAILS:
                if s.endswith(tails):
                    dirs[i] = k
                    break
    return cids, dirs


def _resolve_weights(yc: dict, model_path: Optional[str]) -> str:
    """按优先级找 .pt：显式入参 → yolo.weights → yolo.model_path 换扩展名。"""
    cands: List[str] = []
    if model_path:
        cands.append(model_path)
    if yc.get("weights"):
        cands.append(str(yc["weights"]))
    mp = yc.get("model_path") or ""
    if mp:
        cands.append(os.path.splitext(mp)[0] + ".pt")
    for c in cands:
        if c and os.path.isfile(c):
            return c
    raise FileNotFoundError(
        "YOLO 权重不存在，试过：%s\n"
        "  需要 models/*.pt（tools/train_yolo.py 训完从 runs/.../best.pt 复制过来）"
        % ", ".join(cands) or "(空)")


class YoloMatcher:
    """`Matcher` 的同接口替代：ultralytics YOLO 前向（GPU 优先）。"""

    def __init__(self, cfg: Optional[dict] = None, model_path: Optional[str] = None):
        self.cfg = cfg or load()
        yc = self.cfg.get("yolo") or {}
        dc = self.cfg.get("mobdetect") or {}

        self.weights = _resolve_weights(yc, model_path)
        self.imgsz = int(yc.get("imgsz", 960))
        self.conf = float(yc.get("conf", 0.25))
        self.iou = float(yc.get("iou", 0.45))
        self.max_det = int(yc.get("max_det", 64))
        self.device_want = str(yc.get("device", "cuda")).lower()
        # 这两项跟模板后端共用，保证「UI 区不出框」的语义一致
        self.exclude_ui = bool(dc.get("exclude_ui", True))
        self.exclude_rects = dc.get("exclude_rects") or [
            [0.00, 0.00, 0.10, 0.25],
            [0.00, 0.90, 1.00, 1.00],
        ]

        # class_id → mob_id：优先读权重旁边的 classes.json，其次 config.yolo.classes
        cpath = yc.get("classes") or (os.path.splitext(self.weights)[0] + ".classes.json")
        self.mob_ids: List[int] = []
        self.names: List[str] = []
        if cpath and os.path.isfile(cpath):
            with open(cpath, encoding="utf-8") as f:
                d = json.load(f)
            self.mob_ids = [int(v) for v in d.get("mob_ids") or []]
            self.names = list(d.get("names") or [])
        if not self.mob_ids:
            raise RuntimeError("缺 class 映射：%s（tools/train_yolo.py 会一起导出）" % cpath)
        # 玩家类号跟 label 名字走，不硬编码 —— 类顺序变了也不会静默认错人。
        # 2026-12-12 起模型是合并的：0/1 是怪，2/3/4 是 主角色_左/_右/_中（三个都是人）。
        self.player_cids, self.dir_of_cid = player_class_map(self.names)
        self.templates = [_Tpl(mid, nm) for mid, nm in
                          zip(self.mob_ids, self.names + [""] * len(self.mob_ids))]

        self.last: Optional[DetectResult] = None
        self._warned: List[str] = []

        import torch
        from ultralytics import YOLO

        self._torch = torch
        if self.device_want in ("cuda", "gpu", "0", "auto") and torch.cuda.is_available():
            self.device = 0
        else:
            self.device = "cpu"
            if self.device_want not in ("cpu",):
                self._warned.append("CUDA 不可用，退回 CPU（device=%r available=%r）"
                                    % (self.device_want, torch.cuda.is_available()))
        # FP16：ultralytics 8.4 已把 `half` 参数标为弃用（改叫 quantize，语义也变了），
        # 传 `half=` 会**每帧**刷一条弃用警告，把日志刷满。所以一律不传，固定 FP32。
        # 真要上 FP16 得先单独确认 quantize 的实际行为，不拿实时链路做试验。
        self.half = False

        self.model = YOLO(self.weights)
        # 主角色不能被 max_det 截断（旧实现专门为此把它分流到前面）：
        # 让 ultralytics 多留一些，怪的数量由我们自己按 max_det 限。
        self._det_cap = max(self.max_det + 16, 100)
        # 预热：第一次前向要做 CUDA context / kernel 编译，不能让实机第一帧背这个开销
        self._warm()

    # ---------------------------------------------------------------- 内部

    def _predict_raw(self, img: np.ndarray):
        return self.model.predict(
            img, imgsz=self.imgsz, conf=self.conf, iou=self.iou,
            max_det=self._det_cap, device=self.device,
            agnostic_nms=False, verbose=False,
        )[0]

    def _warm(self) -> None:
        """预热。注意 ultralytics 按输入 `(h, w)` **精确缓存** predictor 配置，
        所以实机分辨率（如 1366x768）的首帧还会再付一次 25~33ms 的 setup，
        之后稳态 7ms 左右。分辨率固定，这一笔只在每轮启动的第一帧出现，不值得为它
        再加一层「用真实帧预热」的钩子。
        """
        try:
            dummy = np.zeros((self.imgsz, self.imgsz, 3), np.uint8)
            self._predict_raw(dummy)
        except Exception as e:
            self._warned.append("warmup: %r" % e)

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
        # ultralytics 对空数组 / 尺寸为 0 的帧会**抛 ValueError**（不是返回空结果），
        # 而旧 ORT 实现能容忍（letterbox 会缩出来）。所以必须在这里先挡。
        if frame is None or frame.ndim != 3 \
                or frame.shape[0] < 8 or frame.shape[1] < 8:
            return res
        H, W = frame.shape[:2]

        r = self._predict_raw(frame)
        boxes = getattr(r, "boxes", None)
        n = 0 if boxes is None else len(boxes)
        if n == 0:
            # conf 已在 ultralytics 内部过滤，拿不到「未过阈值的最高分」，
            # 诊断字段给 0（旧实现能读到，但只用于对照 gate，不影响逻辑）
            res.total_ms = (time.perf_counter() - t0) * 1000.0
            res.coarse_peak = 0.0
            self.last = res
            return res

        xyxy = boxes.xyxy.detach().cpu().numpy().astype(np.float64)
        cf = boxes.conf.detach().cpu().numpy().astype(np.float64)
        cl = boxes.cls.detach().cpu().numpy().astype(np.int64)
        res.coarse_peak = float(cf.max())
        res.coarse_candidates = int(n)

        # 按分降序（ultralytics 已排过，这里再稳一次，别依赖内部实现）
        order = np.argsort(-cf)

        out: List[Detection] = []
        plist: List[Detection] = []
        best_dir: Optional[str] = None          # 同一批里最高分人物框的方向
        best_dir_score = 0.0
        want = mob_ids
        for i in order:
            cid = int(cl[i])
            mid = self.mob_ids[cid] if cid < len(self.mob_ids) else -1
            bx1 = max(0.0, float(xyxy[i, 0]))
            by1 = max(0.0, float(xyxy[i, 1]))
            bx2 = min(float(W), float(xyxy[i, 2]))
            by2 = min(float(H), float(xyxy[i, 3]))
            w, h = bx2 - bx1, by2 - by1
            if w < 6 or h < 6:                       # 贴边被裁废的框
                continue
            # ---- 主角色单独分流（2026-12-11 起；2026-12-12 变成三个方向类）
            # 三处必须绕开：① mob_ids 过滤（人不在刷怪名单）；② UI 屏蔽区
            # （人走到画面下沿 10% 时框心会落进去，丢一整帧就丢定位）；
            # ③ max_det 上限（怪多时不能把人物挤掉）。
            if cid in self.player_cids:
                nm = self.names[cid] if cid < len(self.names) else "主角色"
                sc = float(cf[i])
                plist.append(Detection(
                    mob_id=mid, name=nm,
                    box=(int(round(bx1)), int(round(by1)),
                         int(round(w)), int(round(h))),
                    score=sc, corr=sc, anchor=(0, 0),
                ))
                d = self.dir_of_cid.get(cid)
                if d and sc > best_dir_score:
                    best_dir, best_dir_score = d, sc
                continue
            if len(out) >= self.max_det:
                continue                             # 不 break：后面可能还有主角色
            if want is not None and mid not in want:
                continue
            if self._excluded(bx1 + w / 2.0, by1 + h / 2.0, W, H):
                continue
            nm = self.names[cid] if cid < len(self.names) else str(mid)
            out.append(Detection(
                mob_id=mid, name=nm,
                box=(int(round(bx1)), int(round(by1)), int(round(w)), int(round(h))),
                score=float(cf[i]), corr=float(cf[i]),
                anchor=(0, 0),                       # MobTracker 自动退到 bbox 中心
            ))

        plist.sort(key=lambda d: -d.score)
        res.player_dets = plist[:4]
        # 朝向与怪来自**同一次前向**（2026-12-12 合并模型）：取本批分数最高的
        # 人物框的类名后缀。不再有第二路 ROI 推理，也没有「v7 漏人就没方向」这个坑。
        res.player_dir, res.player_dir_score = best_dir, best_dir_score
        res.detections = out
        res.verified = len(out)
        res.total_ms = (time.perf_counter() - t0) * 1000.0
        self.last = res
        return res

    def detect_mobs(self, frame: np.ndarray, mob_ids, **kw) -> DetectResult:
        return self.detect(frame, mob_ids=set(mob_ids), **kw)

    def close(self) -> None:
        self.model = None
        if self.device != "cpu":
            try:
                self._torch.cuda.empty_cache()
            except Exception:
                pass

    def info(self) -> str:
        dev = "cuda:0" if self.device != "cpu" else "cpu"
        name = self._torch.cuda.get_device_name(0) if self.device != "cpu" else "CPU"
        return ("YOLO %s | imgsz %d conf %.2f iou %.2f %s | %d 类 %s | %s(%s)"
                % (os.path.basename(self.weights), self.imgsz, self.conf, self.iou,
                   "half" if self.half else "fp32", len(self.mob_ids), self.mob_ids,
                   dev, name))

    def warnings(self) -> List[str]:
        return list(self._warned)
