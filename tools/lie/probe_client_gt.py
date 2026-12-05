# -*- coding: utf-8 -*-
"""定位客户端 ijl15.dll 里「逐帧真值 NDJSON」的写入点与开关条件。

背景
----
`shapes_sim_gt_%s.ndjson` + 一整条 JSON 格式串就躺在 ijl15.dll 的 .rdata 里，
字段是 target_pos / target_local / target_radius_px / target_angle_deg /
cursor_pos / cursor_hit / hit_ratio / decoys —— 正是我们缺的逐帧真值。
但磁盘上从来没生成过这个文件，说明写入被某个条件挡住。

做法
----
1. 把字符串的文件偏移换算成 VA；
2. 在 .text 里扫 `lea reg,[rip+disp]` 找引用点（x64 取字符串的标准写法）；
3. 反汇编每个引用点前后各 120 条指令，标出邻近的字符串引用，方便肉眼找条件。

只读：不 patch、不执行 DLL。

用法
python tools/lie/probe_client_gt.py --dll "D:/BeiDou_Shapes_v4_Release/BeiDou-Client/ijl15.dll"
"""

import argparse
import os
import sys

import capstone
import pefile

WANT = [b"shapes_sim_gt_%s.ndjson", b"{\"frame_idx\":%d", b"target_local"]


def file_off_to_va(pe, off):
    for s in pe.sections:
        if s.PointerToRawData <= off < s.PointerToRawData + s.SizeOfRawData:
            return pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress + (off - s.PointerToRawData)
    return None


def sec_bytes(pe, name):
    for s in pe.sections:
        if s.Name.rstrip(b"\x00").decode(errors="replace") == name:
            return s.VirtualAddress + pe.OPTIONAL_HEADER.ImageBase, s.get_data()
    return None, None


def cstr_at(data, va_target, base_va, limit=120):
    off = va_target - base_va
    if not (0 <= off < len(data)):
        return None
    end = data.find(b"\x00", off, off + limit)
    if end < 0:
        end = off + limit
    raw = data[off:end]
    if all(32 <= c < 127 or c in (9,) for c in raw) and len(raw) >= 3:
        return raw.decode(errors="replace")
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", default="D:/BeiDou_Shapes_v4_Release/BeiDou-Client/ijl15.dll")
    ap.add_argument("--ctx", type=int, default=60, help="每个引用点前后展示多少条指令")
    a = ap.parse_args()
    if not os.path.isfile(a.dll):
        print("找不到 DLL: %s" % a.dll)
        return 1

    pe = pefile.PE(a.dll, fast_load=True)
    raw = open(a.dll, "rb").read()
    base = pe.OPTIONAL_HEADER.ImageBase
    text_va, text = sec_bytes(pe, ".text")
    rdata_va, rdata = sec_bytes(pe, ".rdata")
    print("image_base 0x%X  .text 0x%X(%d)  .rdata 0x%X(%d)"
          % (base, text_va, len(text), rdata_va, len(rdata)))

    targets = {}
    for w in WANT:
        off = raw.find(w)
        while off >= 0:
            va = file_off_to_va(pe, off)
            if va:
                targets.setdefault(va, w.decode(errors="replace"))
            off = raw.find(w, off + 1)
    for va, s in targets.items():
        print("字符串 0x%X  %s" % (va, s[:50]))
    if not targets:
        return 1

    is64 = pe.OPTIONAL_HEADER.Magic == 0x20B
    md = capstone.Cs(capstone.CS_ARCH_X86,
                     capstone.CS_MODE_64 if is64 else capstone.CS_MODE_32)
    md.detail = True
    print("位数: %s" % ("64" if is64 else "32"))

    xrefs = []
    if is64:
        for insn in md.disasm(text, text_va):
            if insn.mnemonic != "lea" or len(insn.operands) != 2:
                continue
            op = insn.operands[1]
            if op.type != capstone.x86.X86_OP_MEM or \
                    op.mem.base != capstone.x86.X86_REG_RIP:
                continue
            tgt = insn.address + insn.size + op.mem.disp
            if tgt in targets:
                xrefs.append((insn.address, tgt))
    else:
        # 32 位：字符串以 `push imm32` / `mov reg, imm32` 形式出现，直接扫 4 字节
        for tva in targets:
            pat = tva.to_bytes(4, "little")
            off = text.find(pat)
            while off >= 0:
                xrefs.append((text_va + off, tva))
                off = text.find(pat, off + 1)

    print("\n找到 %d 处引用：" % len(xrefs))
    for addr, tgt in xrefs:
        print("  0x%X -> 0x%X (%s)" % (addr, tgt, targets[tgt]))

    for addr, tgt in xrefs:
        win_va = max(text_va, addr - a.ctx * 4)
        win = text[win_va - text_va: addr - text_va + a.ctx * 4]
        print("\n===== 上下文 0x%X（%s）=====" % (addr, targets[tgt]))
        for insn in md.disasm(win, win_va):
            mark = "  <<<" if insn.address == addr else ""
            note = ""
            for op in insn.operands:
                t = None
                if op.type == capstone.x86.X86_OP_MEM and \
                        op.mem.base == capstone.x86.X86_REG_RIP:
                    t = insn.address + insn.size + op.mem.disp
                elif op.type == capstone.x86.X86_OP_IMM:
                    t = op.imm & 0xFFFFFFFF
                if t is None:
                    continue
                s = cstr_at(rdata, t, rdata_va)
                if s:
                    note = "   ; \"%s\"" % s[:60]
                    break
            line = "  0x%X  %-7s %s%s%s" % (insn.address, insn.mnemonic,
                                            insn.op_str, note, mark)
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
