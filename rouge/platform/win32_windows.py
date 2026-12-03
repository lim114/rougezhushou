
import ctypes
import pywintypes
import win32gui
import win32process
from ctypes import wintypes

def process_names():
    class Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                    ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', wintypes.LONG), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', wintypes.WCHAR * 260)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise RuntimeError('无法读取进程列表。')
    names = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        available = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while available:
            names[entry.th32ProcessID] = entry.szExeFile
            available = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return names


def list_game_windows():
    windows = []
    names = process_names()
    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if '明日方舟' not in title and 'Arknights' not in title:
            return
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            executable = names.get(pid, '')
            if executable.lower() != 'arknights.exe':
                return
            windows.append({'hwnd': hwnd, 'pid': pid, 'title': title, 'executable': executable,
                            'minimized': bool(win32gui.IsIconic(hwnd))})
        except pywintypes.error:
            return
    win32gui.EnumWindows(visit, None)
    return windows
