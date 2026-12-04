"""A crash report whose build and PDB are gone, named by its code: a minidump holds the bytes around the failing instruction; the same bytes in this tree's build give the function, where it has not changed.

  python -I pipeline/tools/offline/crash_by_bytes.py <report.dmp> <hex RIP> [<exe with its pdb>]

Votes among windows around the instruction; a window found once in the image names one function. No window found once says the function changed or is gone.
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import common  # noqa: E402
import symbolize  # noqa: E402


def code_around(dump, rip):
    with open(dump, "rb") as f:
        d = f.read()
    if d[:4] != b"MDMP":
        return None, 0
    count, directory = struct.unpack_from("<II", d, 8)
    for i in range(count):
        kind, size, offset = struct.unpack_from("<III", d, directory + i * 12)
        if kind == 5:
            n = struct.unpack_from("<I", d, offset)[0]
            for k in range(n):
                start, length, rva = struct.unpack_from("<QII", d, offset + 4 + k * 16)
                if start <= rip < start + length:
                    return d[rva:rva + length], rip - start
    return None, 0


def text_section(exe):
    with open(exe, "rb") as f:
        data = f.read()
    at = struct.unpack_from("<I", data, 0x3C)[0]
    sections = struct.unpack_from("<H", data, at + 6)[0]
    optional = struct.unpack_from("<H", data, at + 20)[0]
    first = at + 24 + optional
    for i in range(sections):
        name, vsize, va, rawsize, raw = struct.unpack_from("<8sIIII", data, first + i * 40)
        if name.startswith(b".text"):
            return data[raw:raw + rawsize], va
    return b"", 0


def name(dump, rip, exe, resolver, text=None):
    code, at = code_around(dump, rip)
    if code is None:
        return "no code in the dump"
    if text is None:
        text = text_section(exe)
    body, va = text
    votes = collections.Counter()
    for delta in range(-48, 49, 4):
        begin = at + delta
        if begin < 0 or begin + 16 > len(code):
            continue
        window = code[begin:begin + 16]
        hit = body.find(window)
        if hit >= 0 and body.find(window, hit + 1) < 0:
            rva = va + hit - delta
            votes[resolver.name(exe, rva) or hex(rva)] += 1
    if not votes:
        return "code not found once in this build: changed or gone"
    best, n = votes.most_common(1)[0]
    return "%s (%d windows of %d)" % (best, n, sum(votes.values()))


def main():
    dump, rip = sys.argv[1], int(sys.argv[2], 16)
    exe = sys.argv[3] if len(sys.argv) > 3 else os.path.join(common.CLIENT, "bin", "Win", "Atherion.exe")
    print(name(dump, rip, exe, symbolize.Resolver()))


if __name__ == "__main__":
    main()
