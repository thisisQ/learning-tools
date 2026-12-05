# -*- coding: utf-8 -*-
"""扫 ijl15.dll 里所有访问 [ebx+0x1dc] / [reg+0x1dc] 的指令，找真值 dump 的开关读写点。

背景：`0x10021AA3` 处直接 push `{"frame_idx":%d,...}` 格式化串，进函数即写，没有任何
条件分支 —— 说明「写完不写」不在这里判。开关字段 `+0x1dc` 必定由上层（0x1001F589 附近）
读写。本探针不 patch、不执行，只反汇编定位。

用法
python tools/lie/probe_gt_flag.py --dll "D:/BeiDou_Shapes_v4_Release/Beidou-Client/ijl15.dll" --disp 0x1dc
"""

import argparse

import capstone
import pefile

BASE_REGS = {capstone.x86.X86_REG_EBX, capstone.x86.X86_REG_EDX,
             capstone.x86.X86_REG_ECX, capstone.x86.X86_REG_EAX,
             capstone.x86.X86_REG_ESI, capstone.x86.X86_REG_EDI,
             capstone.x86.X86_REG_EBP}


def sec(pe, name):
    for s in pe.sections:
        if s.Name.rstrip(b"\x00").decode(errors="replace") == name:
            return pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress, s.get_data()
    return None, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", required=True)
    ap.add_argument("--disp", default="0x1dc")
    ap.add_argument("--ctx", type=int, default=10)
    a = ap.parse_args()
    disp = int(a.disp, 0) if isinstance(a.disp, str) else a.disp

    pe = pefile.PE(a.dll, fast_load=True)
    tva, tdata = sec(pe, ".text")
    print("image_base 0x%X  .text 0x%X(%d)" % (pe.OPTIONAL_HEADER.ImageBase, tva, len(tdata)))

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    md.skipdata = True          # 不给 skipdata 会在第一处解码失败处静默停住，
    insns = list(md.disasm(tdata, tva))   # 实测只解到 0x100100ee 就没了后半段
    print("反汇编 %d 条指令  覆盖 0x%X..0x%X / 段尾 0x%X"
          % (len(insns), insns[0].address, insns[-1].address, tva + len(tdata)))

    idx_hit = []
    for i, ins in enumerate(insns):
        if ins.id == 0:          # skipdata 伪指令（.byte）没有 operands
            continue
        try:
            ops = ins.operands
        except Exception:
            continue
        for op in ops:
            if op.type != capstone.x86.X86_OP_MEM:
                continue
            if op.mem.disp != disp:
                continue
            idx_hit.append(i)
            break
    print("命中 [reg+0x%X] 的指令 %d 条" % (disp, len(idx_hit)))

    for i in idx_hit:
        ins = insns[i]
        regs = [op.mem.base for op in ins.operands if op.type == capstone.x86.X86_OP_MEM]
        base = ins.reg_name(regs[0]) if regs else "?"
        lo = max(0, i - a.ctx)
        hi = min(len(insns), i + a.ctx + 1)
        print("\n===== 0x%X  [%s+0x%X]  %s %s =====" %
              (ins.address, base, disp, ins.mnemonic, ins.op_str))
        for j in range(lo, hi):
            k = insns[j]
            mark = ">>" if j == i else "  "
            print("%s 0x%X  %-8s %s" % (mark, k.address, k.mnemonic, k.op_str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
