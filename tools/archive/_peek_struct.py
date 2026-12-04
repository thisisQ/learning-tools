"""一次性把坐标周边内存按 int32/float/bool 三种视角打出来（只读诊断）。

用法: python tools/_peek_struct.py [size]
"""
import re
import struct
import sys

sys.path.insert(0, ".")

from tools import memread as M

X_OFF = 0x281E3F20


def parse_hex_lines(lines):
    """把 peek 的 hex dump 行解析成字节。"""
    out = []
    for ln in lines:
        m = re.match(r"^\+([0-9A-Fa-f]{4})\s+(.*)$", ln)
        if not m:
            continue
        body = m.group(2)
        hexpart = body[: body.index("  ") if "  " in body else len(body)]
        toks = hexpart.split()
        if len(toks) < 16:
            continue
        out.extend(int(t, 16) for t in toks[:16])
    return bytes(out)


def looks_ptr(v):
    return 0x00100000 < abs(v) < 0x40000000


def main():
    size = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x300
    start = X_OFF - size // 2
    size -= size % 16
    r = M.rpc("peek", {"addr": hex(start), "size": size}, timeout=40.0)
    raw = parse_hex_lines(r.get("lines") or [])
    print("起始 0x%08X  解析到 %d 字节（要 %d）" % (start, len(raw), size))
    if not raw:
        print("没解析到数据"); return

    n = len(raw) // 4
    print("")
    print("偏移(x起)  int32          float32        判断")
    print("-" * 62)
    for i in range(n):
        off = start + i * 4 - X_OFF
        v = struct.unpack_from("<i", raw, i * 4)[0]
        f = struct.unpack_from("<f", raw, i * 4)[0]
        tags = []
        if off == 0:
            tags.append("**x**")
        elif off == 4:
            tags.append("**y**")
        elif off in (8, 12):
            tags.append("x/y副本")
        if looks_ptr(v):
            tags.append("PTR")
        elif v in (0, 1):
            tags.append("0/1")
        elif -1e5 < f < 1e5 and abs(f) > 1e-4:
            tags.append("像float")
        elif v != 0:
            tags.append("int")
        # 只打有关注价值的（0 值只在坐标附近才看）
        interesting = bool(tags) and tags != ["int"] and (v != 0 or abs(off) <= 0x40)
        if abs(off) <= 0x40 or interesting:
            print("%+7d  %12d  %13.6f   %s" % (off, v, f, ",".join(tags) or "-"))


if __name__ == "__main__":
    main()
