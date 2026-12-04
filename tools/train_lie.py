"""测谎小游戏 S2 —— 目标检测器训练。

【已冻结 2026-12-04】单帧检测真身这条路已被物理量级证伪，本文件不再维护。
真身在单帧里的贡献是一条 3~6px 细亮骨架（max|Δ|=161），和岩石等高线同构；
正样本与负样本同类，数据集怎么加都救不了。见
`tools/probes/probe_lie_signal_budget.py` 的实测数字（子命令 shape）。
后续主线是整周期相减 + 白光起点，本文件仅作历史存档。


数据来自 ``tools/synth_lie.py --batch``（合成域），
验证分两路：
1. 合成验证集（val split）—— 只能证明学得动，不能证明能用；
2. 真实帧 ``logs/lie_grab_r2`` —— 真正决定成败（用 ``tools/eval_lie.py``）。

关键设置说明
------------
* ``fliplr/flipud = 0``：游戏画面不会翻转，翻转会造出物理上不存在的岩石纹理；
* ``mosaic = 0.8``：**这是弥补底图单一的主要手段** —— 4 张不同裁窗拼一张，
  等于把背景多样性放大 4 倍；
* ``mixup = 0``：游戏里不存在两张画面半透明叠加；
* ``degrees = 0``：目标自旋已在合成阶段按 0~360° 均匀覆盖，不需要再增广；
* 单类检测，不做 20 形状分类（每局只有 1 个真目标，分类无收益）。
"""
from __future__ import annotations

import argparse
import os

import yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="logs/lie_yolo/data.yaml")
    ap.add_argument("--weights", default="yolo11n.pt",
                    help="预训练权重；拿不到时用 yolo11n.yaml 从零训")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=576)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--device", default="0")
    ap.add_argument("--workers", type=int, default=2,
                    help="Windows 页面文件吃紧时 workers>2 会在 epoch 中段 MemoryError")
    ap.add_argument("--name", default="lie_s2")
    ap.add_argument("--project", default=os.path.join(os.getcwd(), "logs", "lie_runs"))
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.data):
        raise SystemExit("找不到数据集配置：%s" % a.data)
    with open(a.data, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    root = cfg.get("path", "")
    tr = os.path.join(root, cfg["train"])
    if not os.path.isdir(tr):
        raise SystemExit("训练图目录不存在：%s" % tr)
    n = len([x for x in os.listdir(tr) if x.lower().endswith((".jpg", ".png"))])
    print("数据集 %s  训练 %d 张  类别 %s" % (root, n, cfg.get("names")))

    from ultralytics import YOLO

    model = YOLO(a.weights)
    model.train(
        data=a.data,
        epochs=a.epochs,
        imgsz=a.imgsz,
        batch=a.batch,
        device=a.device,
        workers=a.workers,
        project=a.project,
        name=a.name,
        exist_ok=True,
        resume=a.resume,
        # --- 增广：只保留物理上成立的 ---
        mosaic=0.8,
        close_mosaic=15,
        mixup=0.0,
        copy_paste=0.0,
        degrees=0.0,
        shear=0.0,
        perspective=0.0,
        flipud=0.0,
        fliplr=0.0,
        scale=0.25,
        translate=0.08,
        hsv_h=0.015,
        hsv_s=0.3,
        hsv_v=0.3,
        # --- 优化 ---
        optimizer="auto",
        lr0=0.01,
        lrf=0.01,
        warmup_epochs=3.0,
        patience=40,
        val=True,
        plots=True,
        seed=0,
    )
    print("\n权重：%s" % os.path.join(a.project, a.name, "weights", "best.pt"))


if __name__ == "__main__":
    main()
