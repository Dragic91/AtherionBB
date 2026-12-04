"""A crash report's address to a function, when a build with the same PE stamp and its PDB are still on disk (lanes/deployed/*, the slots, the game folder, the scratchpad).
dbghelp, on files only: nothing runs. Each report's DBG-MODULE line names the image's stamp; `index()` reads every candidate's own."""
import ctypes
import glob
import os
import re
import struct

import common

DBG = re.compile(r'DBG-MODULE<([0-9A-Fa-f]+) ([0-9A-Fa-f]+) "(Atherion\w*\.exe)" "[^"]*" \d+ \{[^}]*\} \d+ (\d+)>')


class SYMBOL_INFO(ctypes.Structure):
    _fields_ = [("SizeOfStruct", ctypes.c_ulong), ("TypeIndex", ctypes.c_ulong), ("Reserved", ctypes.c_ulonglong * 2), ("Index", ctypes.c_ulong), ("Size", ctypes.c_ulong),
                ("ModBase", ctypes.c_ulonglong), ("Flags", ctypes.c_ulong), ("Value", ctypes.c_ulonglong), ("Address", ctypes.c_ulonglong), ("Register", ctypes.c_ulong),
                ("Scope", ctypes.c_ulong), ("Tag", ctypes.c_ulong), ("NameLen", ctypes.c_ulong), ("MaxNameLen", ctypes.c_ulong), ("Name", ctypes.c_char * 512)]


class IMAGEHLP_LINE64(ctypes.Structure):
    _fields_ = [("SizeOfStruct", ctypes.c_ulong), ("Key", ctypes.c_void_p), ("LineNumber", ctypes.c_ulong), ("FileName", ctypes.c_char_p), ("Address", ctypes.c_ulonglong)]


def pe_stamp(path):
    with open(path, "rb") as f:
        head = f.read(4096)
    at = struct.unpack_from("<I", head, 0x3C)[0]
    return struct.unpack_from("<I", head, at + 8)[0]


def index():
    found = {}
    patterns = [os.path.join(common.WORKSPACE, "lanes", "deployed", "*", "Atherion*.exe"), os.path.join(common.WORKSPACE, "lanes", "client*", "Atherion*.exe"), os.path.join(common.GAME, "Atherion*.exe"),
                os.path.join(common.WORKSPACE, "lanes", "*", "client", "bin", "Win*", "Atherion*.exe"), os.path.join(os.environ.get("TEMP", ""), "claude", "*", "*", "scratchpad", "*.exe")]
    for pattern in patterns:
        for path in glob.glob(pattern):
            pdb = os.path.splitext(path)[0] + ".pdb"
            if os.path.exists(pdb):
                try:
                    found.setdefault(pe_stamp(path), path)
                except (OSError, struct.error):
                    pass
    return found


class Resolver:
    def __init__(self):
        self.dbg = ctypes.WinDLL("dbghelp.dll")
        self.proc = ctypes.c_void_p(0x1234)
        self.dbg.SymSetOptions(0x00000012)  # UNDNAME | DEFERRED_LOADS... line numbers below
        self.dbg.SymInitialize.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool]
        self.dbg.SymLoadModuleEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulonglong, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong]
        self.dbg.SymLoadModuleEx.restype = ctypes.c_ulonglong
        self.dbg.SymFromAddr.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_void_p]
        self.dbg.SymGetLineFromAddr64.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        self.dbg.SymInitialize(self.proc, None, False)
        self.bases = {}
        self.next_base = 0x140000000

    def load(self, exe):
        if exe not in self.bases:
            base = self.dbg.SymLoadModuleEx(self.proc, None, exe.encode("mbcs"), None, self.next_base, 0x03000000, None, 0)
            self.bases[exe] = base or self.next_base
            self.next_base += 0x10000000
        return self.bases[exe]

    def name(self, exe, rva):
        base = self.load(exe)
        info = SYMBOL_INFO()
        info.SizeOfStruct = 88  # sizeof with one byte of name, as dbghelp checks it
        info.MaxNameLen = 511
        offset = ctypes.c_ulonglong()
        if not self.dbg.SymFromAddr(self.proc, base + rva, ctypes.byref(offset), ctypes.byref(info)):
            return None
        text = "%s+0x%x" % (info.Name.decode("latin-1"), offset.value)
        line = IMAGEHLP_LINE64()
        line.SizeOfStruct = ctypes.sizeof(IMAGEHLP_LINE64)
        disp = ctypes.c_ulong()
        if self.dbg.SymGetLineFromAddr64(self.proc, base + rva, ctypes.byref(disp), ctypes.byref(line)):
            text += " %s:%d" % (os.path.basename(line.FileName.decode("latin-1")), line.LineNumber)
        return text
