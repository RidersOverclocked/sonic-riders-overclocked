"""Entry point of BOOST.exe (PyInstaller). BOOST.exe is ONE file to hand out (EINE-DATEI.md, early form 13.12.):
it carries the Python runtime, the libraries and code.zip (boost/, tools/, the editors - own code only, the
positive list of repo_sync.py). At start the code is unpacked into the folder next to the exe:
  * folder without boost/boost.py (new, empty project folder)  -> unpack everything
  * folder unpacked by an older exe (boost/.aus_exe older)      -> unpack again (update; own data untouched)
  * folder with BOOST code but no boost/.aus_exe (the developer's project) -> never touched
Then it runs as before: BOOST itself is loaded from the project folder next to the exe.
Exception (laptop test 13.12.): the exe lies in a cloud sync folder (OneDrive, Dropbox, Google Drive, iCloud).
Game data must not land there, so the project goes into a local folder (remembered per PC, chosen once in a
dialog, default %USERPROFILE%\\BOOST Riders; boost/cloud_ordner.py). Jobs (--run) get it via BOOST_PROJEKT.
    BOOST.exe                 -> runs boost/boost.py
    BOOST.exe --run x.py ...  -> runs a tool script (used for jobs)"""
import os
import runpy
import sys



def _ausgabe_sichern():
    """windowed exe without console (and without a pipe): sys.stdout / sys.stderr are None, so every print,
    flush or print_exc failed (laptop test 13.12.: "'NoneType' object has no attribute 'flush'").
    They go into %LOCALAPPDATA%\\BOOST\\boost_exe.log instead (kept short), else to os.devnull."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        log = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BOOST", "boost_exe.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        if os.path.exists(log) and os.path.getsize(log) > 1_000_000:
            os.remove(log)
        f = open(log, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        f = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = f
    if sys.stderr is None:
        sys.stderr = f


_ausgabe_sichern()
JOB = len(sys.argv) > 2 and sys.argv[1] == "--run"
EXE_ORDNER = os.path.dirname(os.path.abspath(sys.executable))
ROOT = os.environ.get("BOOST_PROJEKT") or EXE_ORDNER


def _meldung(text):
    import ctypes
    ctypes.windll.user32.MessageBoxW(0, text, "BOOST", 0x10)


if getattr(sys, "frozen", False) and not os.environ.get("BOOST_PROJEKT"):
    try:
        import cloud_ordner
        _dienst = cloud_ordner.pruefen(EXE_ORDNER)
        if _dienst:
            ROOT = cloud_ordner.projekt_waehlen(EXE_ORDNER, _dienst)
            if not ROOT:
                sys.exit(0)                                  # "Beenden": nothing was written
    except SystemExit:
        raise
    except Exception as e:                                   # noqa: BLE001
        _meldung("BOOST konnte den Projektordner nicht prüfen:\n%s" % e)
        sys.exit(1)
ROOT = os.path.abspath(ROOT)                                  # "C:/x" from outside: commonpath() below needs one form
os.environ["BOOST_PROJEKT"] = ROOT                            # boost.py and every job (--run) use this folder
if os.path.normcase(ROOT) != os.path.normcase(EXE_ORDNER):    # project moved out of a cloud folder: a tool run by hand
    _cwd = os.path.normcase(os.path.abspath(os.getcwd()))      # with --run in the exe folder must not write there either
    _exe = os.path.normcase(EXE_ORDNER)
    if _cwd == _exe or _cwd.startswith(_exe + os.sep):
        os.chdir(ROOT)
MARKE = os.path.join(ROOT, "boost", ".aus_exe")


def code_auspacken(nur_fehlende=False):
    """unpack code.zip from the exe next to it when the folder is new or was unpacked by an older exe.
    Also repairs a half-deleted folder (laptop test 13.12.: boost/ and tools/ in the recycle bin while BOOST ran):
    code files missing in an exe-unpacked folder are unpacked again, own data is never touched.
    nur_fehlende: only that repair (jobs, --run: no code update while a server of the old code runs)."""
    paket = os.path.join(getattr(sys, "_MEIPASS", ""), "code.zip")
    if not getattr(sys, "frozen", False) or not os.path.isfile(paket):
        return
    import zipfile
    with zipfile.ZipFile(paket) as z:
        stand = z.read("STAND").decode()
        neu = not os.path.exists(os.path.join(ROOT, "boost", "boost.py"))
        alles = neu
        if not neu:
            if not os.path.exists(MARKE):
                return                                   # developer's project: never overwritten
            entpackt = open(MARKE, encoding="utf-8").read().strip()
            alles = not nur_fehlende and entpackt < stand
            if nur_fehlende and entpackt < stand:
                # 18.12. (1.0.1): a job (--run, also work/tutorial/tutorial_start.py) runs the unpacked code, which
                # is older than this exe's code - only a normal start of BOOST.exe updates it. Say so in the job log;
                # BOOST_CODE_ALT lets boost.py show it on its main page when the job is the BOOST server itself.
                os.environ["BOOST_CODE_ALT"] = "%s|%s" % (entpackt, stand)
                print("BOOST: WARNUNG – der entpackte Code (Stand %s) ist älter als der Code dieser BOOST.exe (Stand %s). "
                      "Aufträge (--run) frischen ihn nicht auf: BOOST.exe einmal normal starten.\n"
                      "BOOST: WARNING – the unpacked code (%s) is older than the code of this BOOST.exe (%s). "
                      "Jobs (--run) do not update it: start BOOST.exe normally once." % (entpackt, stand, entpackt, stand),
                      file=sys.stderr)
        geschrieben = 0
        for info in z.infolist():
            name = info.filename
            if name == "STAND" or name.endswith("/") or not (name.startswith("boost/") or name.startswith("tools/")):
                continue
            ziel = os.path.normpath(os.path.join(ROOT, *name.split("/")))
            if os.path.commonpath([ROOT, ziel]) != ROOT:
                continue
            if not alles and os.path.exists(ziel):
                continue                                 # repair only: what is there stays
            geschrieben += 1
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with z.open(info) as q, open(ziel, "wb") as f:
                f.write(q.read())
        if alles:
            with open(MARKE, "w", encoding="utf-8") as f:
                f.write(stand)
        elif geschrieben:
            print("BOOST: %d fehlende Code-Dateien neu entpackt." % geschrieben, file=sys.stderr)


try:                                                         # jobs (--run): only repair missing files
    code_auspacken(nur_fehlende=JOB)
except Exception as e:                                       # noqa: BLE001
    if JOB:
        print("BOOST konnte seine Dateien nicht entpacken / could not unpack its files: %s" % e, file=sys.stderr)
        sys.exit(2)
    _meldung("BOOST konnte seine Dateien nicht entpacken:\n%s" % e)
    sys.exit(1)

sys.path[:0] = [os.path.join(ROOT, "boost"), os.path.join(ROOT, "tools")]
if JOB:
    script = sys.argv[2]
    if not os.path.isfile(script):                           # no traceback, a clear message for the job log
        print("BOOST: Skript nicht gefunden / script not found: %s\nProjektordner / project folder: %s" % (script, ROOT),
              file=sys.stderr)
        sys.exit(2)
    sys.argv = sys.argv[2:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    # the frozen exe ignores PYTHONUNBUFFERED: without this every print without flush waited in an 8 KB buffer,
    # the job log showed "…" for minutes (laptop D2 14.12., Spiel einlesen: Sonic Heroes)
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(line_buffering=True)
        except (AttributeError, ValueError, OSError):
            pass
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit:
        raise
    except BaseException:                # windowed exe: an uncaught error would open a dialog and hang the job
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
else:
    main = os.path.join(ROOT, "boost", "boost.py")
    if not os.path.exists(main):
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, "boost\\boost.py nicht gefunden in / not found in:\n%s\n\n"
                                         "BOOST.exe muss im Projektordner liegen. / BOOST.exe must be in the project folder." % ROOT, "BOOST", 0x10)
        sys.exit(1)
    runpy.run_path(main, run_name="__main__")
