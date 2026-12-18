"""Test Dolphin for BOOST (user 2026-12-09, part 1b): start a Dolphin of our own and stop it again - for
the quick start of single tracks and the automatic test runs.

- own user folder work/dolphin_test (Dolphin -u): the user's settings, profiles and saves stay untouched.
  On first use the graphics / controller settings and the Riders saves are COPIED in (never moved).
- in that folder only: no "confirm on stop", no panic pop-ups (errors go to the log), no update / analytics
  questions.
- batch mode (-b): Dolphin closes itself when the emulation ends.
- BOOST only ever stops the Dolphin it started itself: it keeps the process handle (and, for a restarted
  BOOST, process id + start time in work/dolphin_test/boost_pid.json, checked before anything is done).
- stopping: first gently (WM_CLOSE to its windows, like closing the window), after a few seconds without
  reaction hard (TerminateProcess).

    python tools/dolphin_steuerung.py start <main.dol | iso>
    python tools/dolphin_steuerung.py stop
"""
import ctypes
import json
import os
import shutil
import signal
import subprocess
import sys
import time

WIN = sys.platform == "win32"                                # Mac (1.1.0): signals instead of window messages
if WIN:
    from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import projconf  # noqa: E402

ROOT = projconf.ROOT
TEST_DIR = os.path.join(ROOT, "work", "dolphin_test")
PID_FILE = os.path.join(TEST_DIR, "boost_pid.json")
CONFIG_FILES = ("Dolphin.ini", "GFX.ini", "GCPadNew.ini", "GCKeyNew.ini", "Hotkeys.ini")
# forced in the test folder on every start ([section], key, value)
ERZWUNGEN = [("Interface", "ConfirmStop", "False"),          # no "really stop?" question
             ("Interface", "UsePanicHandlers", "False"),     # errors into the log, no pop-up that blocks
             ("Analytics", "Enabled", "False"), ("Analytics", "PermissionAsked", "True"),
             ("AutoUpdate", "UpdateTrack", ""),               # no update question
             ("Display", "Fullscreen", "False"),
             ("Core", "MMU", "True")]                         # memory checks: a bad read stops the game with
                                                             # "Unhandled Exception" in the log, like the GC
                                                             # freezes (power barrels 14.12.); without it Dolphin
                                                             # only logs "Invalid read" and runs on

_proc = None                                                 # Popen of the Dolphin we started


class DolphinFehler(Exception):
    """message for the user (German, plain words)"""


# ------------------------------------------------------------------ user folders
def nutzer_ordner():
    """the user's normal Dolphin user folder (only read from)"""
    for p in (os.path.expanduser("~/OneDrive/Dokumente/Dolphin Emulator"),
              os.path.expanduser("~/OneDrive/Documents/Dolphin Emulator"),
              os.path.expanduser("~/Documents/Dolphin Emulator"),
              os.path.join(os.environ.get("APPDATA", ""), "Dolphin Emulator"),
              os.path.expanduser("~/Library/Application Support/Dolphin")):          # Mac
        if os.path.isfile(os.path.join(p, "Config", "Dolphin.ini")):
            return p
    return ""


def _ini_setzen(path, werte):
    """set [section] key = value in a Dolphin ini (keeps everything else as it is)"""
    zeilen = open(path, encoding="utf-8", errors="replace").read().splitlines() if os.path.exists(path) else []
    for sek, key, val in werte:
        kopf = "[%s]" % sek
        if kopf not in zeilen:
            zeilen += [kopf]
        i = zeilen.index(kopf) + 1
        ende = next((j for j in range(i, len(zeilen)) if zeilen[j].startswith("[")), len(zeilen))
        for j in range(i, ende):
            if zeilen[j].split("=")[0].strip() == key:
                zeilen[j] = "%s = %s" % (key, val)
                break
        else:
            zeilen.insert(ende, "%s = %s" % (key, val))
    open(path, "w", encoding="utf-8").write("\n".join(zeilen) + "\n")


def einrichten():
    """create / refresh the test user folder; returns its path"""
    cfg = os.path.join(TEST_DIR, "Config")
    neu = not os.path.isfile(os.path.join(cfg, "Dolphin.ini"))
    os.makedirs(cfg, exist_ok=True)
    quelle = nutzer_ordner()
    if neu and quelle:
        for f in CONFIG_FILES:                                  # graphics, controllers, hotkeys: copies
            s = os.path.join(quelle, "Config", f)
            if os.path.isfile(s):
                shutil.copy2(s, os.path.join(cfg, f))
        if os.path.isdir(os.path.join(quelle, "Config", "Profiles")):
            shutil.copytree(os.path.join(quelle, "Config", "Profiles"), os.path.join(cfg, "Profiles"), dirs_exist_ok=True)
    if quelle:                                                  # Riders saves (everything unlocked): copies,
        for reg in ("USA", "EUR"):                              # only if the test folder has none yet
            s = os.path.join(quelle, "GC", reg, "Card A")
            z = os.path.join(TEST_DIR, "GC", reg, "Card A")
            if os.path.isdir(s):
                for f in os.listdir(s):
                    if f.startswith("8P-SRX") and not os.path.exists(os.path.join(z, f)):
                        os.makedirs(z, exist_ok=True)
                        shutil.copy2(os.path.join(s, f), os.path.join(z, f))
    _ini_setzen(os.path.join(cfg, "Dolphin.ini"), ERZWUNGEN)
    return TEST_DIR


# ------------------------------------------------------------------ Windows helpers (no psutil)
if WIN:
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _u32 = ctypes.WinDLL("user32", use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION, SYNCHRONIZE, PROCESS_TERMINATE = 0x1000, 0x100000, 0x0001
WM_CLOSE = 0x0010


def _startzeit_posix(pid):
    """Mac/Linux: start time of a process as text ("ps -o lstart=") or None if it does not exist (or is a zombie)"""
    try:
        out = subprocess.run(["ps", "-o", "lstart=,stat=", "-p", str(int(pid))], capture_output=True, text=True,
                             timeout=10).stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not out or out.split()[-1].startswith("Z"):
        return None
    return " ".join(out.split()[:-1])


def _startzeit(pid):
    """creation time of a process (FILETIME as int) or None if it does not exist"""
    if not WIN:
        return _startzeit_posix(pid)
    h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        c, e, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return None
        code = wintypes.DWORD()
        if _k32.GetExitCodeProcess(h, ctypes.byref(code)) and code.value != 259:     # 259 = STILL_ACTIVE
            return None
        return (c.dwHighDateTime << 32) | c.dwLowDateTime
    finally:
        _k32.CloseHandle(h)


def _fenster_schliessen(pid):
    """WM_CLOSE to all top-level windows of the process (= clicking the window's X); number of windows"""
    if not WIN:                                             # Mac/Linux: SIGTERM, Dolphin stops the emulation and quits
        try:
            os.kill(pid, signal.SIGTERM)
            return 1
        except OSError:
            return 0
    n = [0]
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        p = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and _u32.IsWindowVisible(hwnd):
            _u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            n[0] += 1
        return True
    _u32.EnumWindows(proto(cb), 0)
    return n[0]


def _hart_beenden(pid):
    if not WIN:
        try:
            os.kill(pid, signal.SIGKILL)
            return True
        except OSError:
            return False
    h = _k32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not h:
        return False
    try:
        return bool(_k32.TerminateProcess(h, 1))
    finally:
        _k32.CloseHandle(h)


# ------------------------------------------------------------------ start / stop
def _eigene_pid():
    """pid of the Dolphin BOOST started, if it still runs (checked by start time, so a reused pid of
    another program - or the user's own Dolphin - is never taken)"""
    if _proc is not None and _proc.poll() is None:
        return _proc.pid
    try:
        d = json.load(open(PID_FILE))
    except (OSError, ValueError):
        return None
    if _startzeit(d["pid"]) == d["start"]:
        return d["pid"]
    return None


def laeuft():
    return _eigene_pid() is not None


def starten(ziel, dolphin=None, warte=4.0, extra=()):
    """start the test Dolphin with `ziel` (main.dol of the quick swap folder or an ISO). An already running
    test Dolphin is stopped first. Raises DolphinFehler with a plain message."""
    global _proc
    dolphin = dolphin or projconf.get("dolphin", "")
    if not dolphin or not os.path.isfile(dolphin):
        raise DolphinFehler("Dolphin wurde nicht gefunden. Bitte den Pfad zu Dolphin.exe in boost/config.json "
                            "(Eintrag „dolphin“) eintragen.")
    ziel = os.path.abspath(ziel)
    if not os.path.exists(ziel):
        raise DolphinFehler("Das Spiel zum Starten fehlt (%s). Bitte zuerst den Schnellwechsel bauen." % ziel)
    if laeuft():
        stoppen()
    einrichten()
    log = open(os.path.join(TEST_DIR, "boost_start.log"), "w")
    try:
        _proc = subprocess.Popen([dolphin, "-u", TEST_DIR, "-b", *extra, "-e", ziel], stdout=log, stderr=log,
                                 cwd=os.path.dirname(dolphin))
    except OSError as e:
        raise DolphinFehler("Dolphin ließ sich nicht starten (%s)." % e)
    json.dump({"pid": _proc.pid, "start": _startzeit(_proc.pid)}, open(PID_FILE, "w"))
    t0 = time.time()
    while time.time() - t0 < warte:
        if _proc.poll() is not None:
            raise DolphinFehler("Dolphin hat sich gleich nach dem Start wieder beendet (Code %s). Meist fehlt "
                                "eine Datei oder die Grafikeinstellung passt nicht. Protokoll: %s"
                                % (_proc.returncode, os.path.join(TEST_DIR, "Logs")))
        time.sleep(0.2)
    return _proc.pid


def stoppen(sanft_sekunden=8.0):
    """stop the Dolphin BOOST started: gently, then hard. Returns 'nicht gestartet' / 'sanft' / 'hart'."""
    global _proc
    pid = _eigene_pid()
    if pid is None:
        _proc = None
        return "nicht gestartet"
    _fenster_schliessen(pid)
    t0 = time.time()
    while time.time() - t0 < sanft_sekunden:
        if _startzeit(pid) is None:
            _proc = None
            return "sanft"
        time.sleep(0.25)
    _hart_beenden(pid)
    t0 = time.time()
    while time.time() - t0 < 5:
        if _startzeit(pid) is None:
            _proc = None
            return "hart"
        time.sleep(0.25)
    raise DolphinFehler("Dolphin reagiert nicht und ließ sich nicht beenden. Bitte im Task-Manager "
                        "„Dolphin.exe“ beenden." if WIN else
                        "Dolphin reagiert nicht und ließ sich nicht beenden. Bitte in der Aktivitätsanzeige "
                        "„Dolphin“ beenden.")


if __name__ == "__main__":
    if sys.argv[1] == "start":
        print("gestartet, Prozess", starten(sys.argv[2]))
        if "--warten" in sys.argv:                 # keep the handle for a later stop from this process
            input("Enter zum Beenden ...")
            print(stoppen())
    elif sys.argv[1] == "stop":
        print(stoppen())
    elif sys.argv[1] == "einrichten":
        print(einrichten())
