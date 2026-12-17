"""Win32 窗口查找、前台切换与鼠标点击封装（仅使用 ctypes + user32）。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import time

GAME_WINDOW_KEYWORD = "QQ三国"

# 窗口/线程相关常量
GA_ROOT = 2
SW_RESTORE = 9
SW_SHOW = 5
PM_NOREMOVE = 0x0000

# 鼠标事件常量
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

# 64 位兼容：ULONG_PTR 随指针宽度变化
ULONG_PTR = ctypes.c_size_t

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", _POINT),
    ]


_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# 函数原型设置（argtypes/restype），确保 64 位下指针/句柄不被截断
_user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
_user32.EnumWindows.restype = wintypes.BOOL

_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL

_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL

_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL

_user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_user32.GetWindowTextLengthW.restype = ctypes.c_int

_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int

_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND

_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND

_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.ShowWindow.restype = wintypes.BOOL

_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.SetForegroundWindow.restype = wintypes.BOOL

_user32.BringWindowToTop.argtypes = [wintypes.HWND]
_user32.BringWindowToTop.restype = wintypes.BOOL

_user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_user32.AttachThreadInput.restype = wintypes.BOOL

_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD

_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
_user32.GetClientRect.restype = wintypes.BOOL

_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(_POINT)]
_user32.ClientToScreen.restype = wintypes.BOOL

_user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL

_user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
_user32.SetCursorPos.restype = wintypes.BOOL

_user32.mouse_event.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ULONG_PTR,
]
_user32.mouse_event.restype = None

_user32.PeekMessageW.argtypes = [
    ctypes.POINTER(_MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
]
_user32.PeekMessageW.restype = wintypes.BOOL

_kernel32.GetCurrentThreadId.argtypes = []
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD

# 保持 EnumWindows 回调引用，避免被垃圾回收
_enum_callback_ref = None


def window_title_matches(title: str, keyword: str = GAME_WINDOW_KEYWORD) -> bool:
    """判断窗口标题是否包含关键字（忽略大小写）。"""
    if not title or not keyword:
        return False
    return keyword.casefold() in title.casefold()


def _is_valid_hwnd(hwnd: int | None) -> bool:
    if not hwnd:
        return False
    try:
        return bool(_user32.IsWindow(hwnd))
    except (ctypes.ArgumentError, TypeError, OSError):
        return False


def _get_window_title(hwnd: int) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def find_game_window(keyword: str = GAME_WINDOW_KEYWORD) -> int | None:
    """枚举可见顶层窗口，返回标题包含关键字的第一个窗口句柄。"""
    global _enum_callback_ref
    if not keyword:
        return None

    found: list[int] = []

    def _callback(hwnd, lparam):  # noqa: ANN001
        try:
            if not hwnd:
                return True
            if not _user32.IsWindowVisible(hwnd):
                return True
            title = _get_window_title(int(hwnd))
            if window_title_matches(title, keyword):
                found.append(int(hwnd))
                return False  # 找到后停止枚举
        except Exception:
            pass
        return True

    callback = _WNDENUMPROC(_callback)
    _enum_callback_ref = callback
    try:
        _user32.EnumWindows(callback, 0)
    except (ctypes.ArgumentError, OSError):
        return None
    return found[0] if found else None


def is_foreground(hwnd: int) -> bool:
    """判断 hwnd（或其顶层根窗口）是否为当前前台窗口。"""
    if not _is_valid_hwnd(hwnd):
        return False
    try:
        foreground = _user32.GetForegroundWindow()
        if not foreground:
            return False
        root = _user32.GetAncestor(hwnd, GA_ROOT)
        target = int(root) if root else int(hwnd)
        return int(foreground) == target
    except (ctypes.ArgumentError, TypeError, OSError):
        return False


def _wait_foreground(hwnd: int, timeout: float) -> bool:
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        if is_foreground(hwnd):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)


def _ensure_message_queue() -> None:
    """确保当前线程拥有消息队列，以便 AttachThreadInput 生效。"""
    msg = _MSG()
    try:
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
    except (ctypes.ArgumentError, OSError):
        pass


def bring_to_foreground(hwnd: int) -> bool:
    """将窗口切到前台；最小化时先恢复。最多轮询约 300ms 确认结果。"""
    if not _is_valid_hwnd(hwnd):
        return False
    if is_foreground(hwnd):
        return True

    try:
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, SW_RESTORE)

        deadline = time.monotonic() + 0.3

        _user32.SetForegroundWindow(hwnd)
        if _wait_foreground(hwnd, min(0.15, max(0.0, deadline - time.monotonic()))):
            return True

        # 失败：AttachThreadInput 附加前台线程（及目标线程）后重试
        _ensure_message_queue()
        current_thread = _kernel32.GetCurrentThreadId()
        foreground = _user32.GetForegroundWindow()
        fg_thread = (
            _user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
        )
        target_thread = _user32.GetWindowThreadProcessId(hwnd, None)

        attached: list[int] = []
        try:
            if fg_thread and fg_thread != current_thread:
                if _user32.AttachThreadInput(current_thread, fg_thread, True):
                    attached.append(fg_thread)
            if (
                target_thread
                and target_thread != current_thread
                and target_thread != fg_thread
            ):
                if _user32.AttachThreadInput(current_thread, target_thread, True):
                    attached.append(target_thread)

            _user32.BringWindowToTop(hwnd)
            _user32.SetForegroundWindow(hwnd)

            remaining = max(0.0, deadline - time.monotonic())
            if _wait_foreground(hwnd, remaining):
                return True
        finally:
            for thread_id in reversed(attached):
                try:
                    _user32.AttachThreadInput(current_thread, thread_id, False)
                except (ctypes.ArgumentError, OSError):
                    pass

        return is_foreground(hwnd)
    except (ctypes.ArgumentError, TypeError, OSError):
        return False


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """返回窗口客户区的屏幕坐标 (left, top, width, height)；无效窗口返回 None。"""
    if not _is_valid_hwnd(hwnd):
        return None
    try:
        rect = _RECT()
        if not _user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return None

        origin = _POINT(0, 0)
        if not _user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            return None
        return (int(origin.x), int(origin.y), int(width), int(height))
    except (ctypes.ArgumentError, TypeError, OSError):
        return None


def click_at(x: int, y: int, restore_cursor: bool = True) -> bool:
    """移动光标到 (x, y) 并左键单击，可选恢复原光标位置。"""
    try:
        target_x = int(x)
        target_y = int(y)
    except (TypeError, ValueError):
        return False

    saved = _POINT()
    has_saved = bool(_user32.GetCursorPos(ctypes.byref(saved)))

    if not _user32.SetCursorPos(target_x, target_y):
        return False

    try:
        time.sleep(0.03)
        _user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        try:
            time.sleep(0.02)
        finally:
            _user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    finally:
        if restore_cursor and has_saved:
            _user32.SetCursorPos(saved.x, saved.y)
    return True
