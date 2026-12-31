"""Read a local executable's large icon without persisting its path."""
import ctypes as c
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


def app_icon(path):
    if len(path) < 4 or path[1:3] != ":\\" or not path.lower().endswith(".exe"):
        return None
    icon = handle()
    dc = bitmap = old = None
    try:
        if not shell.ExtractIconExW(path, 0, c.byref(icon), None, 1) or not icon:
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
