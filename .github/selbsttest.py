"""Self-test of BOOST without a window (GitHub Actions, Mac version 1.1.0). No game data is needed or created.

    python .github/selbsttest.py quelle            -> BOOST from the source (python boost/boost.py --kein-fenster)
    python .github/selbsttest.py app <BOOST.app>   -> the built Mac app (also: unpacking, --run jobs, ~/BOOST Riders)
    python .github/selbsttest.py exe <BOOST.exe>   -> the built Windows exe (same checks as the app)
Exit code 0 = everything passed. Every step prints one line.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAC = sys.platform == "darwin"
FEHLER = []


def pruef(ok, text):
    print(("OK    " if ok else "FEHLER") + "  " + text, flush=True)
    if not ok:
        FEHLER.append(text)


def anfrage(port, pfad, daten=None):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, pfad), method="POST" if daten is not None else "GET",
                                 data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def warten(port, proc, sekunden=90):
    t0 = time.time()
    while time.time() - t0 < sekunden:
        if proc.poll() is not None:
            return None
        try:
            return anfrage(port, "/api/status")[1]
        except (OSError, ValueError):
            time.sleep(1)
    return None


def server_pruefen(cmd, port, env, projekt=None, name=""):
    log = open(os.path.join(tempfile.gettempdir(), "boost_selbsttest_%d.log" % port), "w")
    proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, cwd=env.get("_CWD", ROOT))
    try:
        st = warten(port, proc)
        pruef(st is not None, "%s: Server antwortet auf /api/status" % name)
        if st is None:
            log.close()
            print(open(log.name, encoding="utf-8", errors="replace").read())
            return None
        pruef(st.get("plattform") == sys.platform, "%s: Plattform %s" % (name, st.get("plattform")))
        pruef(set(st.get("werkzeuge", {})) >= {"dolphin", "dolphintool", "realesrgan", "edge"}, "%s: Werkzeugliste" % name)
        if projekt:
            pruef(os.path.normcase(os.path.realpath(st.get("project", ""))) == os.path.normcase(os.path.realpath(projekt)),
                  "%s: Projektordner %s" % (name, st.get("project")))
        if MAC:                                  # (not on Windows: a found Dolphin would really start there)
            code, antwort = anfrage(port, "/api/job", {"job": "schnellstart", "platz": "1-1"})
            pruef(code == 400 and "Mac" in antwort.get("error", ""), "%s: Schnellstart auf dem Mac sauber abgelehnt" % name)
        if MAC:
            ed = st["werkzeuge"]["edge"]
            pruef("Chrome" in ed["titel"], "%s: Browser-Fenster-Werkzeug mit Mac-Text" % name)
        return st
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


def module_pruefen():
    sys.path[:0] = [os.path.join(ROOT, "boost"), os.path.join(ROOT, "tools")]
    import plattform
    import werkzeuge
    import dialoge
    import cloud_ordner
    import dolphin_steuerung                                  # must import without Windows (ctypes.WinDLL guarded)
    pruef(len(plattform.prozess_eltern()) > 3, "Prozessliste")
    pruef(plattform.cpu_sekunden(os.getpid()) >= 0, "CPU-Zeit eines Prozesses")
    pruef(plattform.prozess_laeuft("Dolphin.exe" if plattform.WIN else "Dolphin") is False, "Dolphin läuft nicht")
    pruef(os.path.isabs(plattform.daten_ordner()), "Datenordner %s" % plattform.daten_ordner())
    pruef(dolphin_steuerung._startzeit(os.getpid()) is not None, "Startzeit des eigenen Prozesses")
    pruef(dolphin_steuerung._startzeit(999999) is None, "Startzeit eines fehlenden Prozesses = keine")
    if MAC:
        pruef(dialoge._mac_endungen([("GC", "*.iso *.gcm"), ("Alle", "*.*")]) == [], "Dialogfilter mit *.* = alles")
        pruef(dialoge._mac_endungen([("GC", "*.iso *.gcm")]) == ["iso", "gcm"], "Dialogfilter Endungen")
        r = subprocess.run(["osascript", "-e", "return POSIX path of (path to home folder)"], capture_output=True, text=True)
        pruef(r.returncode == 0 and r.stdout.strip().startswith("/"), "osascript läuft")
        pruef(plattform.app_fenster("", "http://x") is None, "ohne Chrome: Standardbrowser")
        pruef(werkzeuge._app_binaer("/Applications/Safari.app").endswith(".app"), "fremde App bleibt unverändert")
        p = subprocess.Popen(["sleep", "30"])
        plattform.baum_beenden(p.pid)
        pruef(p.wait(10) is not None, "Prozessbaum beenden")
        print("Werkzeuge:", json.dumps({k: v["pfad"] for k, v in werkzeuge.status({}).items()}))
    pruef(cloud_ordner.pruefen(tempfile.gettempdir()) is None, "Temp-Ordner ist kein Cloud-Ordner")
    if MAC:                                                   # the cloud lock must know the Mac folders as well
        h = os.path.expanduser("~")
        for pfad, dienst in ((h + "/Library/CloudStorage/OneDrive-Persönlich/BOOST", "OneDrive"),
                             (h + "/Library/CloudStorage/OneDrive-Firma/x", "OneDrive"),
                             (h + "/Library/CloudStorage/Dropbox/BOOST", "Dropbox"),
                             (h + "/Library/CloudStorage/GoogleDrive-a@b.c/Meine Ablage/BOOST", "Google Drive"),
                             (h + "/Library/Mobile Documents/com~apple~CloudDocs/BOOST", "iCloud Drive"),
                             (h + "/Documents/BOOST", None), (h + "/BOOST Riders", None)):
            pruef(cloud_ordner.pruefen(pfad) == dienst, "Cloud-Sperre Mac: %s -> %s" % (pfad.replace(h, "~"), dienst))


def code_zip_pruefen(datei):
    with zipfile.ZipFile(datei) as z:
        namen = [n for n in z.namelist() if not n.endswith("/")]
    fremd = [n for n in namen if n != "STAND" and not (n.startswith("boost/") or n.startswith("tools/"))]
    pruef(not fremd, "code.zip nur boost/ und tools/ (%d Dateien)%s" % (len(namen), (": " + ", ".join(fremd[:5])) if fremd else ""))
    endungen = {os.path.splitext(n)[1].lower() for n in namen}
    verboten = endungen & {".iso", ".gcm", ".rvz", ".adx", ".gvm", ".gno", ".sfd", ".dol", ".rel", ".wbfs", ".cpk"}
    pruef(not verboten, "keine Spieldaten-Endungen in code.zip %s" % sorted(verboten))
    pruef("boost/plattform.py" in namen, "plattform.py ist im Paket")


def frozen_pruefen(programm):
    if programm.endswith(".app"):
        exe = os.path.join(programm, "Contents", "MacOS", "BOOST")
        zips = [os.path.join(d, f) for d, _, fs in os.walk(programm) for f in fs if f == "code.zip"]
    else:
        exe = programm
        zips = []
    pruef(os.path.isfile(exe), "Programm vorhanden: %s" % exe)
    for z in zips[:1]:
        code_zip_pruefen(z)
    projekt = tempfile.mkdtemp(prefix="boost_projekt_")
    env = dict(os.environ, BOOST_PROJEKT=projekt, PORT="8797", _CWD=projekt)
    server_pruefen([exe, "--kein-fenster"], 8797, env, projekt, "App (BOOST_PROJEKT)")
    pruef(os.path.isfile(os.path.join(projekt, "boost", "boost.py")) and os.path.isfile(os.path.join(projekt, "boost", ".aus_exe")),
          "Code ins Projekt entpackt")
    probe = os.path.join(projekt, "probe_module.py")
    open(probe, "w").write("import numpy, PIL.Image, capstone, json, plattform\nprint('MODULE-OK', numpy.__version__)\n")
    r = subprocess.run([exe, "--run", probe], env=env, capture_output=True, text=True, timeout=120, cwd=projekt)
    pruef("MODULE-OK" in r.stdout, "Auftrag über --run (numpy, Pillow, capstone): %s" % (r.stdout.strip() or r.stderr.strip()[-300:]))
    r = subprocess.run([exe, "--run", os.path.join(projekt, "tools", "iso_fingerabdruck.py"), "--help"], env=env,
                       capture_output=True, text=True, timeout=120, cwd=projekt)
    pruef(r.returncode in (0, 1, 2) and "Traceback" not in r.stderr, "Werkzeug über --run startet (iso_fingerabdruck --help)")
    if MAC:                                                   # without BOOST_PROJEKT: ~/BOOST Riders of a fresh user
        home = tempfile.mkdtemp(prefix="boost_home_")
        env2 = {k: v for k, v in os.environ.items() if k != "BOOST_PROJEKT"}
        env2.update(HOME=home, PORT="8798", _CWD=home)
        server_pruefen([exe, "--kein-fenster"], 8798, env2, os.path.join(home, "BOOST Riders"), "App (neuer Nutzer)")
        pruef(os.path.isfile(os.path.join(home, "BOOST Riders", "boost", "boost.py")), "~/BOOST Riders angelegt und entpackt")


def main():
    art = sys.argv[1] if len(sys.argv) > 1 else "quelle"
    print("Python", sys.version.split()[0], sys.platform)
    if art == "quelle":
        module_pruefen()
        env = dict(os.environ, PORT="8797")
        server_pruefen([sys.executable, os.path.join(ROOT, "boost", "boost.py"), "--kein-fenster"], 8797, env, ROOT, "Quelle")
    else:
        frozen_pruefen(os.path.abspath(sys.argv[2]))
    print()
    if FEHLER:
        print("%d FEHLER:" % len(FEHLER))
        for f in FEHLER:
            print("  -", f)
        sys.exit(1)
    print("Alles bestanden.")


if __name__ == "__main__":
    main()
