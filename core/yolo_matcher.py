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
from typing import Dict, List, Optional, Tuple

import numpy as np

from .config import load
from .matcher import Detection, DetectResult


@dataclass
class _Tpl:
    """占位模板：`engine.py` 只用 mob_id 和 name，不碰 frames。"""
    mob_id: int
    name: str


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
        # 「主角色」类号跟着 label 名走，不硬编码 7 —— 类顺序变了也不会静默认错人
        self.player_cid = -1
        for i, nm in enumerate(self.names):
            if nm in ("主角色", "player"):
                self.player_cid = i
                break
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

        # ---- 第二路：主角色三方向（旁路，2026-12-12 用户拍板方案 A）--------
        # **只统计，不参与决策**：结果写进 `DetectResult.player_dir`，由上层喂给
        # `FacingEngine.note_visual()` 记一致率。开关默认关，关着连模型都不加载。
        self.dir_model = None
        self.dir_cids: Dict[str, int] = {}
        self.dir_enable = bool(yc.get("player_dir_enable", False))
        self.dir_imgsz = int(yc.get("player_dir_imgsz", 320))
        self.dir_conf = float(yc.get("player_dir_conf", 0.25))
        self.dir_fail = 0
        if self.dir_enable:
            self._load_dir_model(yc)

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

    # ------------------------------------------------- 第二路：主角色朝向（旁路）
    def _load_dir_model(self, yc: dict) -> None:
        """加载主角色三方向权重。**类别表必须读它自己的 classes.json**。

        `player_dir_v1` 的 0/1 是斧木妖/黑斧木妖，2/3/4 才是 主角色_左/_右/_中，
        与 `mob_wz_v7` 的 9 类顺序毫无关系 —— 混用会把「蓝蜗牛」当成「主角色_左」。
        所以类号按**名字**认，且只认这个文件自己的表；读不到三方向就整体关掉，
        不退回 v7 的类号（宁可没数据，也不要错数据）。
        """
        w = str(yc.get("player_dir_weights") or "")
        if not w or not os.path.isfile(w):
            self._warned.append("player_dir 权重不存在：%r → 旁路关闭" % w)
            self.dir_enable = False
            return
        cp = os.path.splitext(w)[0] + ".classes.json"
        names: List[str] = []
        if os.path.isfile(cp):
            try:
                with open(cp, encoding="utf-8") as f:
                    names = list(json.load(f).get("names") or [])
            except Exception as e:
                self._warned.append("player_dir classes.json 读失败：%r" % e)
        want = {"left": ("_左", "_left", "左"),
                "right": ("_右", "_right", "右"),
                "center": ("_中", "_center", "中")}
        for i, nm in enumerate(names):
            for k, tails in want.items():
                if k not in self.dir_cids and str(nm).endswith(tails):
                    self.dir_cids[k] = i
        if len(self.dir_cids) < 3:
            self._warned.append("player_dir 只认出 %d/3 个方向类（%s）→ 旁路关闭"
                                % (len(self.dir_cids), cp))
            self.dir_enable = False
            self.dir_cids = {}
            return
        try:
            from ultralytics import YOLO
            self.dir_model = YOLO(w)
            dummy = np.zeros((self.dir_imgsz, self.dir_imgsz, 3), np.uint8)
            self.dir_model.predict(dummy, imgsz=self.dir_imgsz, device=self.device,
                                   verbose=False)
        except Exception as e:
            self._warned.append("player_dir 加载失败：%r → 旁路关闭" % e)
            self.dir_model = None
            self.dir_enable = False

    def _predict_dir(self, frame: np.ndarray, det=None,
                     hint: Optional[Tuple[int, int]] = None
                     ) -> Tuple[Optional[str], float, float]:
        """按锚点裁 `dir_imgsz` 见方跑第二路，返回 (方向, 分数, 耗时ms)。

        锚点优先级：先主视口给的 `hint`（`MainViewResult.player_pos`，名字牌路径，
        就是身体中心），没有才退回 v7 的主角色框 —— 实测 v7 的「主角色」类会整帧
        漏（9:59 那帧 10 个框全是怪、人完全没框到），只靠它当锚，旁路会大段没数据。
        """
        if self.dir_model is None:
            return None, 0.0, 0.0
        H, W = frame.shape[:2]
        if hint is not None:
            cx, cy = int(hint[0]), int(hint[1])
        elif det is not None:
            bx, by, bw, bh = det.box
            cx, cy = int(bx + bw / 2), int(by + bh / 2)
        else:
            return None, 0.0, 0.0
        half = self.dir_imgsz // 2
        x0 = max(0, min(W - 1, cx - half))
        y0 = max(0, min(H - 1, cy - half))
        x1 = min(W, x0 + self.dir_imgsz)
        y1 = min(H, y0 + self.dir_imgsz)
        roi = frame[y0:y1, x0:x1]
        if roi.size == 0 or roi.shape[0] < 8 or roi.shape[1] < 8:
            return None, 0.0, 0.0
        t0 = time.perf_counter()
        r = self.dir_model.predict(roi, imgsz=self.dir_imgsz, conf=self.dir_conf,
                                   iou=self.iou, max_det=8, device=self.device,
                                   verbose=False)[0]
        ms = (time.perf_counter() - t0) * 1000.0
        boxes = getattr(r, "boxes", None)
        if boxes is None or len(boxes) == 0:
            return None, 0.0, ms
        cl = boxes.cls.detach().cpu().numpy().astype(np.int64)
        cf = boxes.conf.detach().cpu().numpy().astype(np.float64)
        for i in np.argsort(-cf):                     # 按分取第一个落在三方向类里的
            cid = int(cl[i])
            for k, kc in self.dir_cids.items():
                if cid == kc:
                    return k, float(cf[i]), ms
        return None, 0.0, ms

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
               mob_ids: Optional[set] = None,
               roi_hint: Optional[Tuple[int, int]] = None) -> DetectResult:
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
            if self.dir_model is not None and roi_hint is not None:
                # 一帧都没框到时，靠主视口给的人物中心仍然可以判方向
                try:
                    d, sc, ms = self._predict_dir(frame, None, roi_hint)
                    res.player_dir, res.player_dir_score, res.player_dir_ms = d, sc, ms
                except Exception as e:
                    self._warned.append("player_dir(hint): %r" % e)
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
            # ---- 「主角色」单独分流（2026-12-11）
            # 三处必须绕开：① mob_ids 过滤（人不在刷怪名单）；② UI 屏蔽区
            # （人走到画面下沿 10% 时框心会落进去，丢一整帧就丢定位）；
            # ③ max_det 上限（怪多时不能把人物挤掉）。
            if self.player_cid >= 0 and cid == self.player_cid:
                nm = self.names[cid] if cid < len(self.names) else "主角色"
                plist.append(Detection(
                    mob_id=mid, name=nm,
                    box=(int(round(bx1)), int(round(by1)),
                         int(round(w)), int(round(h))),
                    score=float(cf[i]), corr=float(cf[i]), anchor=(0, 0),
                ))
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
        # 旁路：有锚点才跑第二路（每批一次，耗时进 player_dir_ms）。
        # 锚点优先用主视口给的人物中心，退回 v7 主角色框。
        if self.dir_model is not None and (roi_hint is not None or plist):
            try:
                d, sc, ms = self._predict_dir(frame, plist[0] if plist else None,
                                              roi_hint)
                res.player_dir, res.player_dir_score, res.player_dir_ms = d, sc, ms
            except Exception as e:
                self.dir_fail += 1
                self._warned.append("player_dir: %r → 旁路关闭" % e)
                self.dir_model = None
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
