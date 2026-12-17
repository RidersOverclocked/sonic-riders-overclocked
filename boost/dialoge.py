"""Native Windows file / folder dialogs with an owner window (Befund 7, laptop test 14.12.).

tkinter dialogs had no owner: Windows put them behind the browser, in the taskbar group of BOOST's small
start window, and the user had to look for them. Here the window in front when the user clicked (the BOOST
page in Edge / Chrome) becomes the owner, so the dialog opens in front of it and blocks nothing else.
Elsewhere than Windows, or if the native call fails, the old tkinter dialog is used.

    datei(titel, filter)            -> path or ""
    dateien(titel, filter)          -> [paths] (multi-select)
    ordner(titel)                   -> path or ""
filter: [("GameCube-Abbild", "*.iso *.gcm"), ("Alle Dateien", "*.*")] like tkinter's filetypes.
"""
import os
import sys

_WIN = sys.platform == "win32"


def _owner():
    """the window in front (where the user just clicked) - the dialog's owner; 0 = none"""
    import ctypes
    try:
        return ctypes.windll.user32.GetForegroundWindow() or 0
    except Exception:                                    # noqa: BLE001
        return 0


def _win_datei(titel, filter_, mehrere):
    import ctypes
    from ctypes import wintypes

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
                    ("lpstrFilter", wintypes.LPCWSTR), ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD),
                    ("nFilterIndex", wintypes.DWORD), ("lpstrFile", wintypes.LPWSTR), ("nMaxFile", wintypes.DWORD),
                    ("lpstrFileTitle", wintypes.LPWSTR), ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                    ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
                    ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
                    ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR), ("pvReserved", ctypes.c_void_p),
                    ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD)]

    OFN_EXPLORER, OFN_FILEMUSTEXIST, OFN_PATHMUSTEXIST, OFN_ALLOWMULTISELECT, OFN_NOCHANGEDIR = 0x80000, 0x1000, 0x800, 0x200, 0x8
    filt = "".join("%s (%s)\0%s\0" % (n, m, m.replace(" ", ";")) for n, m in (filter_ or [("Alle Dateien", "*.*")])) + "\0"
    n = 65536 if mehrere else 4096
    buf = ctypes.create_unicode_buffer(n)
    o = OPENFILENAMEW()
    o.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    o.hwndOwner = _owner()
    o.lpstrFilter = filt
    o.nFilterIndex = 1
    o.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    o.nMaxFile = n
    o.lpstrTitle = titel
    o.Flags = OFN_EXPLORER | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR | (OFN_ALLOWMULTISELECT if mehrere else 0)
    if not ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(o)):
        if ctypes.windll.comdlg32.CommDlgExtendedError():
            raise OSError("GetOpenFileNameW: Fehler %d" % ctypes.windll.comdlg32.CommDlgExtendedError())
        return []                                        # cancelled
    teile = buf[:].split("\0")
    teile = teile[:teile.index("")] if "" in teile else teile
    if len(teile) == 1:                                  # one file: the full path
        return [os.path.normpath(teile[0])]
    return [os.path.normpath(os.path.join(teile[0], t)) for t in teile[1:]]   # folder, then the names


def _win_ordner(titel):
    import ctypes
    from ctypes import wintypes

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [("hwndOwner", wintypes.HWND), ("pidlRoot", ctypes.c_void_p), ("pszDisplayName", wintypes.LPWSTR),
                    ("lpszTitle", wintypes.LPCWSTR), ("ulFlags", wintypes.UINT), ("lpfn", ctypes.c_void_p),
                    ("lParam", wintypes.LPARAM), ("iImage", ctypes.c_int)]

    BIF_RETURNONLYFSDIRS, BIF_NEWDIALOGSTYLE = 0x1, 0x40
    ole32, shell32 = ctypes.windll.ole32, ctypes.windll.shell32
    ole32.CoInitializeEx(None, 0x2)                      # apartment threaded (the new dialog style needs COM)
    try:
        name = ctypes.create_unicode_buffer(260)
        b = BROWSEINFOW()
        b.hwndOwner = _owner()
        b.pszDisplayName = ctypes.cast(name, wintypes.LPWSTR)
        b.lpszTitle = titel
        b.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE
        shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
        pidl = shell32.SHBrowseForFolderW(ctypes.byref(b))
        if not pidl:
            return ""
        pfad = ctypes.create_unicode_buffer(32768)
        ok = shell32.SHGetPathFromIDListW(ctypes.c_void_p(pidl), pfad)
        ole32.CoTaskMemFree(ctypes.c_void_p(pidl))
        return os.path.normpath(pfad.value) if ok and pfad.value else ""
    finally:
        ole32.CoUninitialize()


def _tk():
    import tkinter
    tk = tkinter.Tk()
    tk.withdraw()
    tk.attributes("-topmost", True)
    return tk


def datei(titel, filter_=None):
    if _WIN:
        try:
            r = _win_datei(titel, filter_, False)
            return r[0] if r else ""
        except Exception:                                # noqa: BLE001 - fall back to tkinter
            pass
    from tkinter import filedialog
    tk = _tk()
    try:
        return filedialog.askopenfilename(title=titel, filetypes=filter_ or [("Alle Dateien", "*.*")]) or ""
    finally:
        tk.destroy()


def dateien(titel, filter_=None):
    if _WIN:
        try:
            return _win_datei(titel, filter_, True)
        except Exception:                                # noqa: BLE001
            pass
    from tkinter import filedialog
    tk = _tk()
    try:
        return list(filedialog.askopenfilenames(title=titel, filetypes=filter_ or [("Alle Dateien", "*.*")]))
    finally:
        tk.destroy()


def ordner(titel):
    if _WIN:
        try:
            return _win_ordner(titel)
        except Exception:                                # noqa: BLE001
            pass
    from tkinter import filedialog
    tk = _tk()
    try:
        return filedialog.askdirectory(title=titel) or ""
    finally:
        tk.destroy()
