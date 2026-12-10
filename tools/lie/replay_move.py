#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 ShadowPlay 落在 C 盘的录像搬到项目目录，避免占满 C 盘。

为什么需要这个
--------------
NVIDIA 即时回放（Alt+F10）固定把文件写到 ``C:\\Users\\43432\\Videos\\NVIDIA``，
改路径要同时动注册表 ``NVSPCAPS\\DefaultPathW`` 和 ``GallerySettings.json``，
还得重启 Overlay 清空缓冲 —— 不值得。所以让它照旧写 C 盘，外部定时器
（每 2 小时）把成品搬走，C 盘只在局间短暂占用。

搬迁判据（三条都要满足）
------------------------
1. ``mtime`` 距今 >= ``--settle`` 秒（默认 5s）；
2. 间隔 0.4s 的两次采样，文件大小完全一致；
3. 文件 > 1MB，排除半成品。

第 2 条是关键：mp4 的索引表（moov）写在文件末尾，NVIDIA 还在写的时候
搬走会得到一个打不开的坏文件。

用法
----
    python tools/lie/replay_move.py              # 扫一遍就退（定时器用这个）
    python tools/lie/replay_move.py --dry-run    # 只打印不搬
    python tools/lie/replay_move.py --settle 10  # 更保守的静置时间
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

SRC = Path(r"C:\Users\43432\Videos\NVIDIA")
DST = Path(r"E:\wbspace\newtools\logs\replay")
EXTS = {".mp4", ".mkv", ".mov"}
MIN_BYTES = 1024 * 1024


def iter_videos(src: Path):
    for p in src.rglob("*"):
        try:
            if p.is_file() and p.suffix.lower() in EXTS:
                yield p
        except OSError:
            continue


def is_settled(p: Path, settle: float) -> bool:
    """文件已写完：够老 + 大小稳定 + 不是碎片。"""
    try:
        st1 = p.stat()
    except OSError:
        return False
    if st1.st_size < MIN_BYTES:
        return False
    if time.time() - st1.st_mtime < settle:
        return False
    time.sleep(0.4)
    try:
        st2 = p.stat()
    except OSError:
        return False
    return st2.st_size == st1.st_size


def unique_target(dst: Path) -> Path:
    if not dst.exists():
        return dst
    stem, suf = dst.stem, dst.suffix
    for i in range(1, 10000):
        cand = dst.with_name("%s_%d%s" % (stem, i, suf))
        if not cand.exists():
            return cand
    raise RuntimeError("目标目录重名过多: %s" % dst)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC), help="源目录（NVIDIA 录像目录）")
    ap.add_argument("--dst", default=str(DST), help="目标目录（项目 logs/replay）")
    ap.add_argument("--settle", type=float, default=5.0,
                    help="文件静置多少秒才认为写完，默认 5")
    ap.add_argument("--dry-run", action="store_true", help="只打印不搬")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    if not src.is_dir():
        print("[move] 源目录不存在，跳过: %s" % src, flush=True)
        return 0

    dst.mkdir(parents=True, exist_ok=True)

    moved = 0
    moved_bytes = 0
    skipped = 0
    failed = 0

    for p in sorted(iter_videos(src)):
        if not is_settled(p, args.settle):
            skipped += 1
            print("[move] 跳过（还在写）: %s" % p.name, flush=True)
            continue
        try:
            size = p.stat().st_size
        except OSError:
            continue
        tgt = unique_target(dst / p.name)
        if args.dry_run:
            print("[move] DRY %s -> %s (%.0f MB)"
                  % (p.name, tgt.name, size / 1048576), flush=True)
            moved += 1
            moved_bytes += size
            continue
        try:
            shutil.move(str(p), str(tgt))
        except Exception as e:
            failed += 1
            print("[move] 失败 %s: %r" % (p.name, e), flush=True)
            continue
        moved += 1
        moved_bytes += size
        print("[move] %s -> %s (%.0f MB)"
              % (p.name, tgt.name, size / 1048576), flush=True)

    try:
        free_c = shutil.disk_usage(dst).free / 1073741824
    except OSError:
        free_c = float("nan")

    print("[move] 完成：搬走 %d 个 / %.0f MB，跳过 %d，失败 %d；E 盘剩余 %.1f GB"
          % (moved, moved_bytes / 1048576, skipped, failed, free_c), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
