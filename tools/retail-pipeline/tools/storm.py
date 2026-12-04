"""StormLib (ctypes) for reading and writing MPQ archives.

Reads everything the client reads: encrypted files, imploded files, sector
CRCs, every MPQ format version. Writing produces MPQ v2 archives with
compressed, listed files.
"""
import ctypes
import os
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DLL = os.path.join(ROOT, "third_party", "StormLib", "build", "Release", "StormLib.dll")
if not os.path.exists(DLL):
    # a lane's tree holds no build of it: the main tree's, by paths.py's workspace
    DLL = os.path.join(os.environ.get("ATHERION_WORKSPACE", os.path.join(__import__("paths").WORKSPACE)), "AtherionWoW", "pipeline", "third_party", "StormLib", "build", "Release", "StormLib.dll")

_storm = ctypes.WinDLL(DLL)

HANDLE = ctypes.c_void_p

STREAM_FLAG_READ_ONLY = 0x00000100
MPQ_OPEN_NO_LISTFILE = 0x00010000
MPQ_CREATE_LISTFILE = 0x00100000
MPQ_CREATE_ATTRIBUTES = 0x00200000
MPQ_CREATE_ARCHIVE_V2 = 0x01000000
MPQ_FILE_COMPRESS = 0x00000200
MPQ_FILE_REPLACEEXISTING = 0x80000000
MPQ_COMPRESSION_ZLIB = 0x02
SFILE_INVALID_SIZE = 0xFFFFFFFF


class SFILE_FIND_DATA(ctypes.Structure):
    _fields_ = [
        ("cFileName", ctypes.c_char * 1024),
        ("szPlainName", ctypes.c_char_p),
        ("dwHashIndex", wintypes.DWORD),
        ("dwBlockIndex", wintypes.DWORD),
        ("dwFileSize", wintypes.DWORD),
        ("dwFileFlags", wintypes.DWORD),
        ("dwCompSize", wintypes.DWORD),
        ("dwFileTimeLo", wintypes.DWORD),
        ("dwFileTimeHi", wintypes.DWORD),
        ("lcLocale", wintypes.DWORD),
    ]


def _sig(name, res, *args):
    fn = getattr(_storm, name)
    fn.restype = res
    fn.argtypes = list(args)
    return fn


SFileOpenArchive = _sig("SFileOpenArchive", ctypes.c_bool, ctypes.c_char_p, wintypes.DWORD, wintypes.DWORD,
                        ctypes.POINTER(HANDLE))
SFileCreateArchive = _sig("SFileCreateArchive", ctypes.c_bool, ctypes.c_char_p, wintypes.DWORD, wintypes.DWORD,
                          ctypes.POINTER(HANDLE))
SFileCloseArchive = _sig("SFileCloseArchive", ctypes.c_bool, HANDLE)
SFileHasFile = _sig("SFileHasFile", ctypes.c_bool, HANDLE, ctypes.c_char_p)
SFileOpenFileEx = _sig("SFileOpenFileEx", ctypes.c_bool, HANDLE, ctypes.c_char_p, wintypes.DWORD,
                       ctypes.POINTER(HANDLE))
SFileGetFileSize = _sig("SFileGetFileSize", wintypes.DWORD, HANDLE, ctypes.POINTER(wintypes.DWORD))
SFileReadFile = _sig("SFileReadFile", ctypes.c_bool, HANDLE, ctypes.c_void_p, wintypes.DWORD,
                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
SFileCloseFile = _sig("SFileCloseFile", ctypes.c_bool, HANDLE)
SFileFindFirstFile = _sig("SFileFindFirstFile", HANDLE, HANDLE, ctypes.c_char_p, ctypes.POINTER(SFILE_FIND_DATA),
                          ctypes.c_char_p)
SFileFindNextFile = _sig("SFileFindNextFile", ctypes.c_bool, HANDLE, ctypes.POINTER(SFILE_FIND_DATA))
SFileFindClose = _sig("SFileFindClose", ctypes.c_bool, HANDLE)
SFileAddFileEx = _sig("SFileAddFileEx", ctypes.c_bool, HANDLE, ctypes.c_char_p, ctypes.c_char_p, wintypes.DWORD,
                      wintypes.DWORD, wintypes.DWORD)
SFileCreateFile = _sig("SFileCreateFile", ctypes.c_bool, HANDLE, ctypes.c_char_p, ctypes.c_ulonglong,
                       wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(HANDLE))
SFileWriteFile = _sig("SFileWriteFile", ctypes.c_bool, HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD)
SFileFinishFile = _sig("SFileFinishFile", ctypes.c_bool, HANDLE)
SFileCompactArchive = _sig("SFileCompactArchive", ctypes.c_bool, HANDLE, ctypes.c_char_p, ctypes.c_bool)
GetLastError = ctypes.windll.kernel32.GetLastError


def _enc(name):
    return name.replace("/", "\\").encode("latin-1")


class Archive:
    def __init__(self, path, listfile=True):
        """listfile False: names are not loaded, a good part of an archive's memory; has() and read() by name still work, names() does not"""
        self.path = path
        self.handle = HANDLE()
        if not SFileOpenArchive(path.encode("mbcs"), 0, STREAM_FLAG_READ_ONLY | (0 if listfile else MPQ_OPEN_NO_LISTFILE), ctypes.byref(self.handle)):
            raise OSError("cannot open %s (error %d)" % (path, GetLastError()))

    def close(self):
        if self.handle:
            SFileCloseArchive(self.handle)
            self.handle = HANDLE()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def has(self, name):
        return SFileHasFile(self.handle, _enc(name))

    def read(self, name):
        fh = HANDLE()
        if not SFileOpenFileEx(self.handle, _enc(name), 0, ctypes.byref(fh)):
            return None
        try:
            size = SFileGetFileSize(fh, None)
            if size == SFILE_INVALID_SIZE:
                return None
            buf = ctypes.create_string_buffer(size)
            got = wintypes.DWORD()
            if size and not SFileReadFile(fh, buf, size, ctypes.byref(got), None):
                return None
            return buf.raw[:got.value]
        finally:
            SFileCloseFile(fh)

    def names(self, mask="*"):
        data = SFILE_FIND_DATA()
        find = SFileFindFirstFile(self.handle, mask.encode("latin-1"), ctypes.byref(data), None)
        out = []
        if not find:
            return out
        try:
            while True:
                out.append(data.cFileName.decode("latin-1"))
                if not SFileFindNextFile(find, ctypes.byref(data)):
                    break
        finally:
            SFileFindClose(find)
        return out


class Chain:
    """Archives searched last-to-first, the way the client layers its patches."""

    def __init__(self, paths):
        self.archives = [Archive(p) for p in paths]

    def read(self, name):
        for a in reversed(self.archives):
            data = a.read(name)
            if data is not None:
                return data
        return None

    def owner(self, name):
        for a in reversed(self.archives):
            if a.has(name):
                return a.path
        return None

    def close(self):
        for a in self.archives:
            a.close()


def write_archive(path, files, max_files=None, compress=None):
    """files: iterable of (archive_name, bytes). Builds a new MPQ v2, every file zlib-compressed unless
    compress(archive_name) says otherwise (a file read at every start is faster stored)."""
    files = list(files)
    count = max_files or max(64, 1 << (len(files) * 2).bit_length())
    if os.path.exists(path):
        os.remove(path)
    handle = HANDLE()
    flags = MPQ_CREATE_ARCHIVE_V2 | MPQ_CREATE_LISTFILE | MPQ_CREATE_ATTRIBUTES
    if not SFileCreateArchive(path.encode("mbcs"), flags, count, ctypes.byref(handle)):
        raise OSError("cannot create %s (error %d)" % (path, GetLastError()))
    try:
        for name, data in files:
            fh = HANDLE()
            packed = compress is None or compress(name)
            if not SFileCreateFile(handle, _enc(name), 0, len(data), 0,
                                   (MPQ_FILE_COMPRESS if packed else 0) | MPQ_FILE_REPLACEEXISTING, ctypes.byref(fh)):
                raise OSError("cannot add %s (error %d)" % (name, GetLastError()))
            if data and not SFileWriteFile(fh, data, len(data), MPQ_COMPRESSION_ZLIB if packed else 0):
                raise OSError("cannot write %s (error %d)" % (name, GetLastError()))
            if not SFileFinishFile(fh):
                raise OSError("cannot finish %s (error %d)" % (name, GetLastError()))
    finally:
        SFileCloseArchive(handle)
