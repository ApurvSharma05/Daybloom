"""The few Windows calls the tracker needs, through ctypes (no pywin32)."""
import ctypes
import winreg
from ctypes import wintypes as w
from functools import lru_cache

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
version = ctypes.WinDLL("version")
shell32 = ctypes.WinDLL("shell32")

ENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.GetForegroundWindow.restype = w.HWND
user32.GetWindowTextLengthW.argtypes = [w.HWND]
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.EnumChildWindows.argtypes = [w.HWND, ENUMPROC, w.LPARAM]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
kernel32.GetTickCount.restype = w.DWORD
version.GetFileVersionInfoSizeW.argtypes = [w.LPCWSTR, ctypes.c_void_p]
version.GetFileVersionInfoW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p]
version.VerQueryValueW.argtypes = [ctypes.c_void_p, w.LPCWSTR,
                                   ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.UINT)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


def idle_seconds():
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def _pid(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _path(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)  # query limited information
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = w.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        return buf.value if ok else ""
    finally:
        kernel32.CloseHandle(handle)


@lru_cache(maxsize=256)
def _description(path):
    size = version.GetFileVersionInfoSizeW(path, None)
    if not size:
        return ""
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(path, 0, size, data):
        return ""
    ptr, length = ctypes.c_void_p(), w.UINT()
    if not version.VerQueryValueW(data, r"\VarFileInfo\Translation",
                                  ctypes.byref(ptr), ctypes.byref(length)) or length.value < 4:
        return ""
    lang, page = ctypes.cast(ptr, ctypes.POINTER(w.WORD))[0:2]
    key = f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription"
    if not version.VerQueryValueW(data, key, ctypes.byref(ptr), ctypes.byref(length)) or not length.value:
        return ""
    return ctypes.wstring_at(ptr.value).strip()


def foreground():
    """(exe name, window title, description, executable path), or None when locked / nothing focused."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    pid = _pid(hwnd)
    path = _path(pid)
    if path.lower().endswith("applicationframehost.exe"):  # Store apps hide behind this
        children = []

        def visit(child, _):
            child_pid = _pid(child)
            if child_pid != pid:
                children.append(child_pid)
                return False
            return True

        user32.EnumChildWindows(hwnd, ENUMPROC(visit), 0)
        if children:
            path = _path(children[0])
    exe = path.rsplit("\\", 1)[-1] or "Unknown"
    if exe.lower() in ("lockapp.exe", "logonui.exe"):
        return None
    return exe, buf.value, _description(path) if path else "", path


def _capability_in_use(name):
    """True if any app is using the mic/camera right now (same source as the tray icon)."""
    base = rf"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\{name}"

    def scan(path, depth):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                try:
                    if winreg.QueryValueEx(key, "LastUsedTimeStop")[0] == 0:
                        return True
                except OSError:
                    pass
                if depth:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        if scan(path + "\\" + winreg.EnumKey(key, i), depth - 1):
                            return True
        except OSError:
            pass
        return False

    return scan(base, 2)


def passive_activity():
    """Signs of watching or listening without touching the keyboard."""
    state = ctypes.c_int()
    if shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
        if state.value in (2, 3, 4):  # full screen app, full screen video/game, presentation
            return True
    return _capability_in_use("microphone") or _capability_in_use("webcam")


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, "Wellbeing")[0]
    except OSError:
        return None


def autostart_enabled():
    return bool(autostart_command_value())


def set_autostart(command):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if command:
            winreg.SetValueEx(key, "Wellbeing", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "Wellbeing")
            except FileNotFoundError:
                pass


def is_dark_theme():
    """True when Windows Apps theme is set to Dark mode."""
    path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            value = winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
            return value == 0
    except OSError:
        return False


def set_dpi_aware():
    """Enable crisp Per-Monitor v2 DPI scaling for the desktop widget."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except (AttributeError, OSError):
        pass
    try:
        user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def enable_rounded_corners(hwnd):
    """Ask Windows 11 DWM for native rounded corners on a borderless window."""
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        dwmwa_corner_pref = 33
        dwmwcp_round = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(
            w.HWND(hwnd),
            dwmwa_corner_pref,
            ctypes.byref(dwmwcp_round),
            ctypes.sizeof(dwmwcp_round),
        )
    except (OSError, AttributeError):
        pass


def send_to_bottom(hwnd):
    """Push a window behind normal windows so it rests quietly on the desktop."""
    try:
        hwnd_bottom = w.HWND(1)
        flags = 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        user32.SetWindowPos(w.HWND(hwnd), hwnd_bottom, 0, 0, 0, 0, flags)
    except (OSError, AttributeError):
        pass


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


user32.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]
user32.MonitorFromPoint.restype = w.HANDLE
user32.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(_MonitorInfo)]


def get_work_area(center=None):
    if center is not None:
        monitor = user32.MonitorFromPoint(w.POINT(*center), 2)  # nearest monitor
        info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            area = info.work
            return area.left, area.top, area.right, area.bottom
    """Return usable screen area (left, top, right, bottom) excluding the taskbar."""
    rect = w.RECT()
    if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
