"""Send one command to an existing worldserver console without desktop keystrokes.

python tools/server_console.py <worldserver pid> "server shutdown 1"
"""
import ctypes as c
from ctypes import wintypes as w
import sys


class Key(c.Structure):
    _fields_ = [("down", w.BOOL), ("repeat", w.WORD), ("vk", w.WORD), ("scan", w.WORD),
                ("char", w.WCHAR), ("control", w.DWORD)]


class Event(c.Union):
    _fields_ = [("key", Key), ("padding", c.c_byte * 16)]


class Input(c.Structure):
    _fields_ = [("type", w.WORD), ("event", Event)]


def send(pid, command):
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.AttachConsole.argtypes = [w.DWORD]
    kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    kernel.CreateFileW.restype = w.HANDLE
    kernel.WriteConsoleInputW.argtypes = [w.HANDLE, c.POINTER(Input), w.DWORD, c.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.FreeConsole()
    if not kernel.AttachConsole(pid):
        raise c.WinError(c.get_last_error())
    handle = kernel.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None)
    if handle == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        records = []
        for char in command + "\r":
            for down in (True, False):
                record = Input()
                record.type = 1
                record.event.key = Key(down, 1, 13 if char == "\r" else 0, 0, char, 0)
                records.append(record)
        inputs = (Input * len(records))(*records)
        written = w.DWORD()
        if not kernel.WriteConsoleInputW(handle, inputs, len(inputs), c.byref(written)):
            raise c.WinError(c.get_last_error())
        if written.value != len(inputs):
            raise RuntimeError("Incomplete console command")
    finally:
        kernel.CloseHandle(handle)
        kernel.FreeConsole()


if __name__ == "__main__":
    send(int(sys.argv[1]), sys.argv[2])
    print("Command sent to worldserver PID", sys.argv[1])
