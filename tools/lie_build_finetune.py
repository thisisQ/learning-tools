"""把真实标注 + 合成域组装成微调数据集。

【已冻结 2026-12-04】单帧检测真身这条路已被物理量级证伪，本文件不再维护。
真身在单帧里的贡献是一条 3~6px 细亮骨架（max|Δ|=161），和岩石等高线同构；
正样本与负样本同类，数据集怎么加都救不了。见
`tools/probes/probe_lie_signal_budget.py` 的实测数字（子命令 shape）。
后续主线是整周期相减 + 白光起点，本文件仅作历史存档。


为什么需要这一步
----------------
`tools/lie_label.py` 标出来的东西（真实帧 + YOLO txt）不能直接丢给
`train_lie.py` —— 那边的 data.yaml 是「合成图 + 合成标签」的目录结构。
这里负责把两边拼成一个标准 YOLO 数据集：

    out/images/{train,val}   真实帧全进 train，合成帧按比例分
    out/labels/{train,val}
    out/data.yaml            path/train/val/nc/names

配比原则
--------
* 真实帧全部进 **train**，不切 val —— 真实帧要是有 val，mAP 就不再是
  同一把尺子，跨版本比不了；真实域效果用 `tools/eval_lie_count.py` 单独看。
* 合成帧给 val 留 `--val` 比例。真实:合成的比例由 `--synth-n` 控制，
  建议真实帧占 20~35%（低于 15% 学不到真实域，高于 40% 会把
  「找亮块」学成主判据 —— v2 用 26% 白光帧就把追踪段召回从 89% 打到 33%）。

用法
----
    python tools/lie_build_finetune.py --real logs/lie_grab_r2 --synth logs/lie_synth
    python tools/lie_build_finetune.py --real logs/lie_grab_r2 --synth logs/lie_synth \
        --out logs/lie_ft --synth-n 600 --val 0.08
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTS = (".png", ".bmp", ".jpg", ".jpeg")


def collect_real(real_dir: str, label_dir: str):
    """收集「图 + 同名 txt」成对的文件。没有 txt 的图跳过（没标就是没标）。"""
    pairs = []
    for f in sorted(os.listdir(real_dir)):
        if not f.lower().endswith(EXTS):
            continue
        stem = os.path.splitext(f)[0]
        lp = os.path.join(label_dir, stem + ".txt")
        if not os.path.exists(lp):
            continue
        pairs.append((os.path.join(real_dir, f), lp))
    return pairs


def collect_synth(synth_dir: str, split: str):
    img_dir = os.path.join(synth_dir, "images", split)
    lbl_dir = os.path.join(synth_dir, "labels", split)
    if not os.path.isdir(img_dir):
        return []
    out = []
    for f in sorted(os.listdir(img_dir)):
        if not f.lower().endswith((".jpg", ".png")):
            continue
        stem = os.path.splitext(f)[0]
        lp = os.path.join(lbl_dir, stem + ".txt")
        if os.path.exists(lp):
            out.append((os.path.join(img_dir, f), lp))
    return out


def copy_pairs(pairs, out, split, prefix=""):
    di = os.path.join(out, "images", split)
    dl = os.path.join(out, "labels", split)
    os.makedirs(di, exist_ok=True)
    os.makedirs(dl, exist_ok=True)
    for src, lb in pairs:
        ext = os.path.splitext(src)[1].lower()
        stem = prefix + os.path.splitext(os.path.basename(src))[0]
        shutil.copyfile(src, os.path.join(di, stem + ext))
        shutil.copyfile(lb, os.path.join(dl, stem + ".txt"))
    return len(pairs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, help="真实帧目录")
    ap.add_argument("--labels", default="", help="真实标签目录，默认 <real>/labels")
    ap.add_argument("--synth", default="logs/lie_synth", help="合成数据集目录")
    ap.add_argument("--out", default="logs/lie_ft")
    ap.add_argument("--synth-n", type=int, default=800, help="合成帧取多少张进 train")
    ap.add_argument("--val", type=float, default=0.10, help="合成帧的 val 比例")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)

    label_dir = a.labels or os.path.join(a.real, "labels")
    real = collect_real(a.real, label_dir)
    if not real:
        raise SystemExit("没有成对的真实帧+标签（%s / %s）" % (a.real, label_dir))

    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out, exist_ok=True)

    n_real = copy_pairs(real, a.out, "train", prefix="real_")

    syn = collect_synth(a.synth, "train")
    rng = random.Random(a.seed)
    rng.shuffle(syn)
    syn = syn[:a.synth_n]
    n_val = int(round(len(syn) * a.val))
    val, tr = syn[:n_val], syn[n_val:]
    n_tr = copy_pairs(tr, a.out, "train", prefix="syn_")
    n_va = copy_pairs(val, a.out, "val", prefix="syn_")

    with open(os.path.join(a.out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write("path: %s\ntrain: images/train\nval: images/val\nnc: 1\nnames: ['target']\n"
                % a.out.replace("\\", "/"))

    total = n_real + n_tr
    print("真实帧 %d 张 -> train" % n_real)
    print("合成帧 %d 张 -> train %d / val %d" % (len(syn), n_tr, n_va))
    print("train 合计 %d 张，真实占比 %.0f%%" % (total, 100.0 * n_real / max(total, 1)))
    print("配置 %s" % os.path.join(a.out, "data.yaml"))
    if total and n_real / total > 0.40:
        print("! 真实帧占比 >40%%，追踪段召回有被「找亮块」带偏的风险（v2 的教训）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
