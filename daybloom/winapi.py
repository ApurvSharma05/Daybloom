"""The few Windows calls the tracker needs, through ctypes (no pywin32)."""
import ctypes
import os
import sys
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
    pid = _pid(hwnd)
    # Both title calls send synchronous messages to windows in our process.
    # Tk may already be waiting for the tracking lock held by this caller.
    if pid == os.getpid():
        return "Daybloom.exe", "", "Daybloom", getattr(sys, "daybloom_exe", sys.executable)
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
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


def widget_shortcut(enabled, toggle, stop):
    """Own the Ctrl+Alt+W registration and its messages on this thread."""
    message = w.MSG()
    user32.PeekMessageW(ctypes.byref(message), None, 0x0312, 0x0312, 0)
    registered = requested = False
    try:
        while not stop.wait(.15):
            active = enabled()
            if active != requested:
                requested = active
                if active:
                    registered = bool(user32.RegisterHotKey(None, 1, 0x4003, ord("W")))
                elif registered:
                    user32.UnregisterHotKey(None, 1)
                    registered = False
            if registered and user32.PeekMessageW(ctypes.byref(message), None, 0x0312, 0x0312, 1):
                toggle()
    finally:
        if registered:
            user32.UnregisterHotKey(None, 1)


def autostart_command_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            for name in ("Daybloom", "Wellbeing"):
                try:
                    return winreg.QueryValueEx(key, name)[0]
                except FileNotFoundError:
                    continue
    except OSError:
        return None


def autostart_enabled():
    return bool(autostart_command_value())


def set_autostart(command):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if command:
            winreg.SetValueEx(key, "Daybloom", 0, winreg.REG_SZ, command)
        # Write the replacement before retiring the previous Run value.
        for name in (("Wellbeing",) if command else ("Daybloom", "Wellbeing")):
            try:
                winreg.DeleteValue(key, name)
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


def enable_rounded_corners(hwnd, native=True, border_color=None):
    """Use a single subtle outline matching the widget theme without harsh rims."""
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        corner = ctypes.c_int(2 if native else 1)
        if native and isinstance(border_color, str) and len(border_color) == 7 and border_color.startswith("#"):
            r, g, b = int(border_color[1:3], 16), int(border_color[3:5], 16), int(border_color[5:7], 16)
            border = w.DWORD((b << 16) | (g << 8) | r)
        else:
            border = w.DWORD(0xfffffffe)  # DWMWA_COLOR_NONE: suppress bright default rim
        dwmapi.DwmSetWindowAttribute(w.HWND(hwnd), 33, ctypes.byref(corner), ctypes.sizeof(corner))
        dwmapi.DwmSetWindowAttribute(w.HWND(hwnd), 34, ctypes.byref(border), ctypes.sizeof(border))
    except (OSError, AttributeError):
        pass


class _HighContrast(ctypes.Structure):
    _fields_ = [("size", w.UINT), ("flags", w.DWORD), ("scheme", w.LPWSTR)]


def transparency_allowed():
    contrast = _HighContrast(ctypes.sizeof(_HighContrast), 0, None)
    if user32.SystemParametersInfoW(0x42, contrast.size, ctypes.byref(contrast), 0) and contrast.flags & 1:
        return False
    try:
        path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
    except OSError:
        return True


class _CompositionData(ctypes.Structure):
    _fields_ = [("attribute", ctypes.c_int), ("policy", ctypes.c_void_p), ("size", ctypes.c_size_t)]


def set_widget_backdrop(hwnd, opacity):
    """Tint the acrylic behind Tk's client area without fading the text."""
    if sys.getwindowsversion().build < 17134:
        return False
    try:
        # WCA_ACCENT_POLICY accepts an ABGR tint. Zero disables acrylic.
        # Keep enough shade for white labels even at the clearest preset.
        tint = round(255 * max(.40, opacity ** 5.5)) << 24 | 0x110702
        # Clip the acrylic itself to SetWindowRgn, including the four corners.
        policy = (w.DWORD * 4)(4 if opacity else 0, 0x10, tint, 0)
        data = _CompositionData(19, ctypes.addressof(policy), ctypes.sizeof(policy))
        return bool(user32.SetWindowCompositionAttribute(w.HWND(hwnd), ctypes.byref(data)))
    except (OSError, AttributeError):
        return False


def clip_widget_corners(hwnd, diameter):
    """Keep a rounded outline when the layered widget has no DWM corner radius."""
    window = w.HWND(hwnd)
    if not diameter:
        return bool(user32.SetWindowRgn(window, None, True))
    bounds = w.RECT()
    if not user32.GetWindowRect(window, ctypes.byref(bounds)):
        return False
    gdi = ctypes.WinDLL("gdi32")
    gdi.CreateRoundRectRgn.restype = w.HANDLE
    gdi.DeleteObject.argtypes = [w.HANDLE]
    user32.SetWindowRgn.argtypes = [w.HWND, w.HANDLE, w.BOOL]
    region = gdi.CreateRoundRectRgn(0, 0, bounds.right - bounds.left + 1,
                                    bounds.bottom - bounds.top + 1, diameter, diameter)
    if not region:
        return False
    if user32.SetWindowRgn(window, region, True):
        return True  # Windows owns the region now.
    gdi.DeleteObject(region)
    return False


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
