"""Disassemble Wow.exe (3.3.5a 12340) at a virtual address.

  python tools/disasm.py <hex address> [instruction count]
"""
import os
import sys

import capstone
import pefile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import GAME  # noqa: E402

_pe = pefile.PE(os.path.join(GAME, "Wow.exe"), fast_load=True)
_base = _pe.OPTIONAL_HEADER.ImageBase
_md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)


def code(va, size):
    return _pe.get_data(va - _base, size)


def disasm(va, count=80):
    out = []
    for ins in _md.disasm(code(va, count * 8), va):
        out.append(ins)
        if len(out) >= count:
            break
    return out


if __name__ == "__main__":
    va = int(sys.argv[1], 16)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 80
    for ins in disasm(va, n):
        print("%08X  %-8s %s" % (ins.address, ins.mnemonic, ins.op_str))
