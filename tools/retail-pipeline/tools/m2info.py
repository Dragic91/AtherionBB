"""Submesh geoset ids and textures of M2 models in the game client's archives (searched as the client searches them).

  python tools/m2info.py <model path without extension> ...
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_items  # noqa: E402

_ARCS = None


def read(name):
    global _ARCS
    if _ARCS is None:
        _ARCS = retail_items.client_archives()
    for a in _ARCS:
        d = a.read(name)
        if d is not None:
            return d
    return None


def submeshes(stem):
    s = read(stem + "00.skin")
    if not s:
        return None
    n, o = struct.unpack_from("<II", s, 0x1C)
    return [struct.unpack_from("<H", s, o + i * 48)[0] for i in range(n)]


if __name__ == "__main__":
    for stem in sys.argv[1:]:
        print(stem, submeshes(stem))
