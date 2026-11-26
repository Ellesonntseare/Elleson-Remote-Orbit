"""Window behavior for the Windows launcher."""
import ctypes as C
from ctypes import wintypes as W
import sys
import threading

TITLE = 'Elleson Remote - Orbit'


def console_window():
    if sys.platform != 'win32' or not sys.stdout.isatty():
        return
    kernel = C.windll.kernel32
    user = C.windll.user32
    kernel.GetConsoleWindow.restype = W.HWND
    user.IsWindowVisible.argtypes = [W.HWND]
    user.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
    user.FindWindowW.restype = W.HWND
    user.ShowWindowAsync.argtypes = [W.HWND, C.c_int]
    window = kernel.GetConsoleWindow()
    if not window or not user.IsWindowVisible(window):
        window = user.FindWindowW('CASCADIA_HOSTING_WINDOW_CLASS', TITLE)
    return window


def minimize_console():
    window = console_window()
    if window:
        C.windll.user32.ShowWindowAsync(window, 6)


class ReplyShortcut:
    def __init__(self):
        self.quick_reply = threading.Event()
        self.ready = threading.Event()
        self.thread_id = None
        self.active = False

    def start(self):
        if not console_window():
            return False
        self.thread = threading.Thread(target=self._listen, daemon=True)
        self.thread.start()
        self.ready.wait()
        return self.active

    def _listen(self):
        user = C.windll.user32
        self.thread_id = C.windll.kernel32.GetCurrentThreadId()
        message = W.MSG()
        user.PeekMessageW(C.byref(message), None, 0, 0, 0)
        try:
            self.active = bool(user.RegisterHotKey(None, 1, 0x4003, ord('R')))
        finally:
            self.ready.set()
        if not self.active:
            return
        try:
            while user.GetMessageW(C.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312 and message.wParam == 1:  # WM_HOTKEY
                    window = console_window()
                    if window:
                        user.ShowWindow.argtypes = [W.HWND, C.c_int]
                        user.SetForegroundWindow.argtypes = [W.HWND]
                        user.ShowWindow(window, 9)  # SW_RESTORE
                        user.SetForegroundWindow(window)
                        self.quick_reply.set()
        finally:
            user.UnregisterHotKey(None, 1)

    def sent(self):
        if self.quick_reply.is_set():
            self.quick_reply.clear()
            minimize_console()

    def close(self):
        if self.active:
            C.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)  # WM_QUIT
            self.thread.join(timeout=1)
