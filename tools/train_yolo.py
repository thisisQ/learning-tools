# -*- coding: utf-8 -*-
"""训练本图怪物检测器并导出 ONNX（运行时只依赖 onnxruntime，不依赖 ultralytics）。

为什么 imgsz 默认 960 而不是 640：
本图怪只有 34~64 px（蓝蜗牛 35×34、木妖 62×51），1366 宽缩到 640 后只剩 16~30 px，
低于 YOLO 的稳定检出尺度。960 时是 24~45 px。代价是单帧推理慢约 1.8 倍，
但我们现在是 200ms → 目标是 60ms 以内，960 仍然大幅优于模板匹配。

为什么 `fliplr=0`：
WZ 每个动作只存一个朝向，游戏渲染另一侧靠像素翻转 —— 这一点和模板匹配时代的
`mirror_blocks` 是同一回事。但**训练时的随机水平翻转**会把「朝左的怪」翻成
「朝右的怪」，虽然怪物本身左右对称没问题，却和 `build_yolo_dataset.py` 里
已经做过的翻转重复叠加，且会破坏我们刻意保留的方向分布。ultralytics 默认开，
必须显式关掉（用户 2026-12-10 确认）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "yolo_mobs", "data.yaml"))
    ap.add_argument("--model", default=os.path.join(ROOT, "yolo11n.pt"))
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--name", default="mob7_v1")
    ap.add_argument("--device", default="0")
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()

    import torch
    from ultralytics import YOLO

    print("[env] torch %s cuda=%s" % (torch.__version__, torch.cuda.is_available()))
    if torch.cuda.is_available():
        print("[env] gpu %s" % torch.cuda.get_device_name(0))
    else:
        print("[env] !! 没有 CUDA，训练会慢十倍（检查 torch 是否是 cu128 版）")
        args.device = "cpu"

    model = YOLO(args.model)
    res = model.train(
        data=args.data,
        imgsz=args.imgsz,
        epochs=args.epochs,
        batch=args.batch,
        device=args.device,
        workers=6,
        project=os.path.join(ROOT, "runs", "yolo"),
        name=args.name,
        exist_ok=True,
        # —— 方向保护：WZ 只存一侧，训练侧再随机翻会打乱朝向分布
        fliplr=0.0,
        flipud=0.0,
        # —— 小目标常用增强：马赛克 + 随机缩放/平移，但别把 35px 的怪缩没了
        mosaic=1.0,
        close_mosaic=10,
        scale=0.30,
        translate=0.10,
        degrees=0.0,
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.3,
        # —— 中小目标定位损失权重（ultralytics 默认 7.5 已偏高，保持）
        cache=False,
        verbose=True,
        plots=True,
    )
    best = os.path.join(ROOT, "runs", "yolo", args.name, "weights", "best.pt")
    print("[train] best=%s" % best)

    if args.no_export:
        return
    m = YOLO(best)
    onnx = m.export(format="onnx", imgsz=args.imgsz, opset=12,
                    simplify=True, dynamic=False, half=False)
    dst_dir = os.path.join(ROOT, "models")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "%s.onnx" % args.name)
    shutil.copy2(onnx, dst)
    print("[export] %s" % dst)

    # classes.json 跟 onnx 放一起：class_id -> mob_id 的唯一真值，运行时按它映射
    src = os.path.join(os.path.dirname(args.data), "classes.json")
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(dst_dir, "%s.classes.json" % args.name))
        with open(src, encoding="utf-8") as f:
            print("[classes] %s" % json.load(f))
    print("[done] %s" % dst)


if __name__ == "__main__":
    main()
