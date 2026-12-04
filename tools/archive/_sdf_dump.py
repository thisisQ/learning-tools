# -*- coding: utf-8 -*-
"""一次性探针：解析 shapes_sdf.bin（结构见下），渲剪影拼图 + 量化边缘统计。

实测布局（2026-12-03 反推，文件 4609316 字节）：
    [0:36]   全局头  magic(8) ver(u32) count(u32) w(u32) h(u32) diam(f32) pad(4)
    [36:1316] 20 × 64 字节元数据：pad(4) name(32) 7×f32(28)
    [1316:]  20 × 240×240 float32  有符号距离场（<0 在内部）

只读分析，用于回答：20 个图形外形是否互不相同、边缘带宽有无可利用差异。
"""
import os
import struct
import numpy as np
import cv2

BIN = r"D:\BeiDou_Shapes_v4_Release\shapes_sim_assets\shapes_sdf.bin"
OUT = r"E:\wbspace\newtools\logs"

raw = open(BIN, "rb").read()
ver, cnt, W, H = struct.unpack("<IIII", raw[8:24])
diam = struct.unpack("<f", raw[24:28])[0]
print("ver=%d count=%d size=%dx%d diam=%.2f total=%d" % (ver, cnt, W, H, diam, len(raw)))

META0, REC, DATA0 = 36, 64, 36 + cnt * 64
assert DATA0 + cnt * W * H * 4 == len(raw), (DATA0, len(raw))

items = []
for i in range(cnt):
    base = META0 + i * REC
    name = raw[base:base + 32].split(b"\x00")[0].decode("ascii", "ignore")
    f = struct.unpack("<7f", raw[base + 32:base + 60])
    sdf = np.frombuffer(raw[DATA0 + i * W * H * 4:
                            DATA0 + (i + 1) * W * H * 4], dtype=np.float32).reshape(H, W)
    items.append((i, name, f, sdf))

print("%-24s %7s %7s %7s %6s %3s  %8s %7s" %
      ("name", "r_eff", "bbox_w", "bbox_h", "circ", "iso", "area", "band/peri"))
tiles = []
for i, name, f, sdf in items:
    mask = (sdf <= 0).astype(np.uint8) * 255
    area = int((mask > 0).sum())
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    peri = max([cv2.arcLength(c, True) for c in cs] or [1.0])
    band = int(((sdf > -1.5) & (sdf < 1.5)).sum())
    print("%-24s %7.2f %7.1f %7.1f %6.2f %3.0f  %8d %7.2f" %
          (name, f[0], f[1], f[2], f[3], f[4], area, band / peri))
    v = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
    v = cv2.resize(v, (160, 160), interpolation=cv2.INTER_AREA)
    cv2.putText(v, "%02d" % i, (3, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 1)
    cv2.putText(v, name.split("_", 1)[-1], (3, 156),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 210, 255), 1)
    tiles.append(v)

rows, cols = (len(tiles) + 4) // 5, 5
sheet = np.zeros((rows * 160, cols * 160, 3), np.uint8)
for k, t in enumerate(tiles):
    r, c = divmod(k, cols)
    sheet[r * 160:(r + 1) * 160, c * 160:(c + 1) * 160] = t
p = os.path.join(OUT, "lie_sdf_sheet.png")
cv2.imwrite(p, sheet)
print("写:", p)

# 两两相似度：面积归一后的 IoU，看 cls0 / cls1 是不是两族
m = [(s[3] <= 0).astype(np.uint8) for s in items]
print("\n互为镜像/重复检查（IoU > 0.97 视为同一外形）:")
for a in range(cnt):
    for b in range(a + 1, cnt):
        inter = int((m[a] & m[b]).sum())
        uni = int((m[a] | m[b]).sum()) or 1
        if inter / uni > 0.90:
            print("  %02d %-22s ~ %02d %-22s IoU=%.3f" %
                  (a, items[a][1], b, items[b][1], inter / uni))
