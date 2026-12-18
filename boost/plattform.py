"""Platform switches for BOOST (Mac version, 1.1.0). Windows keeps exactly its old behaviour: every function
runs the former Windows code when WIN is true; macOS (and Linux, untested) get their own branch.

    WIN, MAC                 -> which system
    KEIN_FENSTER             -> creationflags for subprocess (CREATE_NO_WINDOW on Windows, 0 elsewhere:
                                a non-zero value raises ValueError outside Windows)
    daten_ordner()           -> per-user folder for BOOST's own files (%LOCALAPPDATA%\\BOOST, ~/Library/Application Support/BOOST)
    oeffnen(pfad)            -> show a folder / open a file (Explorer, Finder)
    meldung(text, fehler)    -> blocking information box
    frage(text)              -> blocking Yes/No box -> True for Yes
    prozess_laeuft(name)     -> a process with this name runs (Dolphin.exe / Dolphin)
    prozess_eltern()         -> {pid: parent pid} of every process
    cpu_sekunden(pid)        -> user + kernel time of a process in seconds (0 when gone)
    baum_beenden(pid)        -> end a process with all its children
    app_fenster(browser, url)-> command that opens url as an app window (Edge/Chrome --app) or None
    TASKMANAGER              -> name of the system's process list (Task-Manager / Aktivitätsanzeige)
"""
import os
import subprocess
import sys

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
KEIN_FENSTER = 0x08000000 if WIN else 0
TASKMANAGER = "Task-Manager" if WIN else ("Aktivitätsanzeige" if MAC else "Prozessliste")
TASKMANAGER_EN = "Task Manager" if WIN else ("Activity Monitor" if MAC else "process list")


def daten_ordner():
    """folder for BOOST's per-user files (job logs, exe log, remembered project folder)"""
    if WIN or not MAC:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BOOST")
    return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "BOOST")


def oeffnen(pfad):
    if WIN:
        os.startfile(pfad)
    else:
        subprocess.Popen(["open" if MAC else "xdg-open", pfad])


def _as(text):
    """text as an AppleScript string literal"""
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def meldung(text, fehler=False, oben=True):
    """blocking box until OK (Windows: MessageBoxW as before; Mac: osascript)"""
    try:
        if WIN:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, "BOOST", (0x10 if fehler else 0x40) | (0x40000 if oben else 0))
        elif MAC:
            subprocess.run(["osascript", "-e", "display dialog %s with title \"BOOST\" buttons {\"OK\"} default button 1 "
                            "with icon %s" % (_as(text), "stop" if fehler else "note")], capture_output=True, timeout=3600)
        else:
            print(text)
    except Exception:                                  # noqa: BLE001
        print(text)


def frage(text):
    """blocking Yes/No box on top -> True for Yes"""
    try:
        if WIN:
            import ctypes
            return ctypes.windll.user32.MessageBoxW(0, text, "BOOST", 0x4 | 0x30 | 0x40000) == 6
        if MAC:
            r = subprocess.run(["osascript", "-e", "display dialog %s with title \"BOOST\" buttons {\"Nein\", \"Ja\"} "
                                "default button \"Ja\" cancel button \"Nein\" with icon caution" % _as(text)],
                               capture_output=True, text=True, timeout=3600)
            return r.returncode == 0 and "Ja" in r.stdout
    except Exception:                                  # noqa: BLE001
        pass
    print(text)
    return False


def prozess_laeuft(name):
    """Windows: tasklist (as before); elsewhere pgrep -x (name without .exe)"""
    try:
        if WIN:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % name, "/NH"], capture_output=True, text=True,
                                 encoding="oem", errors="replace",   # 18.12.: German tasklist says "ausgeführt" in OEM - UTF-8 mode broke the read
                                 creationflags=KEIN_FENSTER, timeout=10).stdout
            return name.lower() in out.lower()
        n = name[:-4] if name.lower().endswith(".exe") else name
        return subprocess.run(["pgrep", "-x", n], capture_output=True, timeout=10).returncode == 0
    except Exception:                                  # noqa: BLE001
        return False


def _ps(*args):
    return subprocess.run(["ps", *args], capture_output=True, text=True, timeout=10).stdout


def prozess_eltern():
    """pid -> parent pid of every process (Windows: Toolhelp snapshot; elsewhere: ps)"""
    if not WIN:
        eltern = {}
        for z in _ps("-A", "-o", "pid=,ppid=").splitlines():
            t = z.split()
            if len(t) == 2 and t[0].isdigit() and t[1].isdigit():
                eltern[int(t[0])] = int(t[1])
        return eltern
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PE)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k.CreateToolhelp32Snapshot(2, 0)                   # TH32CS_SNAPPROCESS
    e, eltern = PE(), {}
    e.dwSize = ctypes.sizeof(PE)
    ok = k.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        eltern[e.th32ProcessID] = e.th32ParentProcessID
        ok = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    return eltern


def _zeit_s(t):
    """ps cputime "[[dd-]hh:]mm:ss[.xx]" -> seconds"""
    tage = 0
    if "-" in t:
        d, t = t.split("-", 1)
        tage = int(d)
    s = 0.0
    for teil in t.split(":"):
        s = s * 60 + float(teil.replace(",", "."))
    return tage * 86400 + s


def cpu_sekunden(pid):
    """kernel + user time of one process in seconds (0 when it is gone)"""
    if not WIN:
        try:
            out = _ps("-o", "time=", "-p", str(pid)).strip()
            return _zeit_s(out) if out else 0.0
        except Exception:                              # noqa: BLE001
            return 0.0
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)                     # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return 0.0
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            return 0.0
        return sum((x.dwHighDateTime << 32 | x.dwLowDateTime) for x in t[2:]) / 1e7
    finally:
        k.CloseHandle(h)


def baum_beenden(pid):
    """end a process with all its children (Windows: taskkill /T /F as before; elsewhere children first, SIGKILL)"""
    if WIN:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=KEIN_FENSTER, timeout=15)
        return
    import signal
    eltern = prozess_eltern()
    kinder = {}
    for p, pp in eltern.items():
        kinder.setdefault(pp, []).append(p)
    baum, offen = [], [pid]
    while offen:
        q = offen.pop()
        if q in baum:
            continue
        baum.append(q)
        offen += kinder.get(q, [])
    for q in reversed(baum):
        try:
            os.kill(q, signal.SIGKILL)
        except OSError:
            pass


def app_fenster(browser, url):
    """command for an own app window (Chromium browsers: --app); None = use the default browser"""
    if not browser:
        return None
    return [browser, "--app=" + url, "--window-size=1600,950"]
