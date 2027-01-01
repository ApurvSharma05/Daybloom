"""Read Windows app and shortcut icons without persisting local paths."""
import ctypes as c
from functools import lru_cache
import os
from pathlib import Path
import stat
import time
import winreg
from ctypes import wintypes as w
from io import BytesIO
import logging
import struct

from PIL import Image

shell = c.WinDLL("shell32")
user = c.WinDLL("user32")
gdi = c.WinDLL("gdi32")
handle = w.HANDLE


class _ShellFileInfo(c.Structure):
    _fields_ = [("icon", handle), ("index", c.c_int), ("attributes", w.DWORD),
                ("display_name", w.WCHAR * 260), ("type_name", w.WCHAR * 80)]


shell.ExtractIconExW.argtypes = [w.LPCWSTR, c.c_int, c.POINTER(handle), c.c_void_p, w.UINT]
shell.SHGetFileInfoW.argtypes = [w.LPCWSTR, w.DWORD, c.POINTER(_ShellFileInfo), w.UINT, w.UINT]
shell.SHGetFileInfoW.restype = c.c_size_t
user.DestroyIcon.argtypes = [handle]
user.DrawIconEx.argtypes = [handle, c.c_int, c.c_int, handle, c.c_int, c.c_int, w.UINT, handle, w.UINT]
gdi.CreateCompatibleDC.argtypes = [handle]
gdi.CreateCompatibleDC.restype = handle
gdi.CreateDIBSection.argtypes = [handle, c.c_void_p, w.UINT, c.POINTER(c.c_void_p), handle, w.DWORD]
gdi.CreateDIBSection.restype = handle
gdi.SelectObject.argtypes = [handle, handle]
gdi.SelectObject.restype = handle
gdi.DeleteDC.argtypes = [handle]
gdi.DeleteObject.argtypes = [handle]


def app_icon(path, index=0):
    if len(path) < 4 or path[1:3] != ":\\" or not path.lower().endswith((".exe", ".ico")):
        return None
    icon = handle()
    dc = bitmap = old = None
    try:
        if not shell.ExtractIconExW(path, index, c.byref(icon), None, 1) or not icon:
            info = _ShellFileInfo()
            if not shell.SHGetFileInfoW(path, 0, c.byref(info), c.sizeof(info), 0x100) or not info.icon:
                return None
            icon = info.icon
        dc = gdi.CreateCompatibleDC(None)
        if not dc:
            return None
        # Top-down 32-bit BGRA bitmap. DrawIconEx supplies premultiplied alpha.
        header = struct.pack("<IiiHH24x", 40, 32, -32, 1, 32)
        bits = c.c_void_p()
        bitmap = gdi.CreateDIBSection(dc, header, 0, c.byref(bits), None, 0)
        if not bitmap or not bits:
            return None
        old = gdi.SelectObject(dc, bitmap)
        c.memset(bits, 0, 4096)
        if not old or not user.DrawIconEx(dc, 0, 0, icon, 32, 32, 0, None, 3):
            return None
        gdi.GdiFlush()
        image = Image.frombytes("RGBA", (32, 32), c.string_at(bits, 4096), "raw", "BGRa")
        if image.getbbox() is None:
            return None
        out = BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
    except (OSError, ValueError):
        logging.debug("App icon unavailable")
        return None
    finally:
        if old:
            gdi.SelectObject(dc, old)
        if bitmap:
            gdi.DeleteObject(bitmap)
        if dc:
            gdi.DeleteDC(dc)
        if icon:
            user.DestroyIcon(icon)


# Historical sessions contain display names only. Look up installed shortcuts
# by exact name, never using a session value as a path or running the shortcut.
_SYSTEM = {
    "windows command processor": "System32/cmd.exe",
    "task manager": "System32/Taskmgr.exe",
    "notepad": "System32/notepad.exe",
    "settings": "ImmersiveControlPanel/SystemSettings.exe",
    "file explorer": "explorer.exe",
    "shellhost": "System32/ShellHost.exe",
    "application frame host": "System32/ApplicationFrameHost.exe",
    "searchhost": "SystemApps/MicrosoftWindows.Client.CBS_cw5n1h2txyewy/SearchHost.exe",
    "windows start experience host": "SystemApps/Microsoft.Windows.StartMenuExperienceHost_cw5n1h2txyewy/StartMenuExperienceHost.exe",
    "windows shell experience host": "SystemApps/ShellExperienceHost_cw5n1h2txyewy/ShellExperienceHost.exe",
}
_drive_type = c.WinDLL("kernel32").GetDriveTypeW
_drive_type.argtypes = [w.LPCWSTR]
_drive_type.restype = w.UINT


def _local(path):
    return (len(path.drive) == 2 and path.drive[1] == ":" and path.is_absolute()
            and _drive_type(path.anchor) == 3 and ".." not in path.parts
            and ":" not in str(path)[2:])


def _plain(path):
    # Avoid junctions, symbolic links and cloud placeholders.
    return not path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _terminal():
    packages = (r"Software\Classes\Local Settings\Software\Microsoft\Windows"
                r"\CurrentVersion\AppModel\Repository\Packages")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, packages) as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            name = winreg.EnumKey(root, i)
            if name.startswith("Microsoft.WindowsTerminal_") and name.endswith("__8wekyb3d8bbwe"):
                with winreg.OpenKey(root, name) as package:
                    return Path(winreg.QueryValueEx(package, "PackageRootFolder")[0]) / "WindowsTerminal.exe"
    return Path()


@lru_cache(maxsize=1)
def _shortcuts(epoch):
    links = {}
    for key in ("ProgramData", "APPDATA"):
        root = Path(os.environ.get(key, "")) / "Microsoft/Windows/Start Menu/Programs"
        try:
            if not _local(root) or not all(_plain(p) for p in (*reversed(root.parents), root)):
                continue
        except OSError:
            continue
        for folder, dirs, files in os.walk(root):
            try:
                dirs[:] = [d for d in dirs if _plain(Path(folder) / d)]
            except OSError:
                dirs.clear()
            for filename in files:
                if filename.lower().endswith(".lnk"):
                    links[filename[:-4].casefold()] = Path(folder) / filename
    return links


def _shortcut_source(data):
    """Read MS-SHLLINK local target and icon fields only. Never resolve links via the shell."""
    if data[:20] != bytes.fromhex("4c000000 01140200 0000 0000 c000 000000000046"):
        return "", 0
    flags = struct.unpack_from("<I", data, 20)[0]
    pos = 76
    target = ""
    if flags & 1:  # LinkTargetIDList
        pos += 2 + struct.unpack_from("<H", data, pos)[0]
    if flags & 2:  # LinkInfo
        size, header, kind, _, offset = struct.unpack_from("<5I", data, pos)
        block = data[pos:pos + size]
        if kind & 1 and offset:
            wide = struct.unpack_from("<I", block, 28)[0] if header >= 36 else 0
            if wide:
                target = block[wide:].decode("utf-16le", errors="ignore").split("\0", 1)[0]
            else:
                target = block[offset:].split(b"\0", 1)[0].decode("mbcs")
        pos += size
    # StringData contains optional name, relative path, working dir, arguments, icon.
    width = 2 if flags & 128 else 1
    for flag in (4, 8, 16, 32, 64):
        if flags & flag:
            length = struct.unpack_from("<H", data, pos)[0] * width
            pos += 2
            if flag == 64 and length and pos + length <= len(data):
                source = data[pos:pos+length].decode("utf-16le" if width == 2 else "mbcs")
                return source, struct.unpack_from("<i", data, 56)[0]
            pos += length
    return target, 0


@lru_cache(maxsize=256)
def _installed(name, epoch):
    try:
        index = 0
        if name == "terminal":
            path = _terminal()
        elif name == "easy anti-cheat bootstrapper (eos)":
            path = Path(os.environ.get("ProgramFiles(x86)", "")) / "EasyAntiCheat_EOS/EasyAntiCheat_EOS.exe"
        elif name in _SYSTEM:
            path = Path(os.environ.get("SystemRoot", "")) / _SYSTEM[name]
        else:
            link = _shortcuts(epoch).get(name)
            if not link or not _plain(link):
                return None
            with link.open("rb") as stream:
                source, index = _shortcut_source(stream.read(65536))
            path = Path(os.path.expandvars(source.strip('"')))
        if (_local(path) and path.suffix.casefold() in (".exe", ".ico")
                and all(_plain(p) for p in reversed(path.parents)) and _plain(path) and path.is_file()):
            return app_icon(str(path), index)
    except (OSError, ValueError, struct.error):
        return None


def installed_icon(name):
    return _installed(name.casefold(), int(time.monotonic() // 900))
