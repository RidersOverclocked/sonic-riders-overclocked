"""Cloud-Sync-Ordner erkennen (Laptop-Test 13.12.: BOOST.exe im OneDrive-Ordner gestartet -> die entpackte ISO
und ~16 GB Bibliothek wären in die Cloud gewandert). Spieldaten dürfen nicht synchronisiert oder weitergegeben
werden, deshalb legt BOOST sein Projekt dann in einem lokalen Ordner an (Standard %USERPROFILE%\\BOOST Riders).

  pruefen(pfad)        -> Name des Dienstes ("OneDrive", "Dropbox", "Google Drive", "iCloud Drive") oder None
  gemerkt() / merken() -> lokaler Projektordner dieses PCs (%LOCALAPPDATA%\\BOOST\\projektordner.txt)
  projekt_waehlen(exe_ordner, dienst) -> Projektordner (gemerkt oder per Dialog) oder None = beenden
Wird von exe_entry.py (vor dem Entpacken) und von boost.py (Hinweis in der Oberfläche) benutzt."""
import glob
import json
import os
import sys

import plattform

STANDARD = os.path.join(os.path.expanduser("~"), "BOOST Riders")
MERKER = os.path.join(plattform.daten_ordner(), "projektordner.txt")    # Mac: ~/Library/Application Support/BOOST


def _norm(p):
    return os.path.normcase(os.path.abspath(p)).rstrip("\\/")


def _unter(pfad, wurzel):
    p, w = _norm(pfad), _norm(wurzel)
    return p == w or p.startswith(w + os.sep)


def wurzeln():
    """bekannte Wurzeln der Sync-Dienste auf diesem PC: [(dienst, pfad)]"""
    w = []
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(v):
            w.append(("OneDrive", os.environ[v]))
    home = os.path.expanduser("~")
    for name, dienst in (("Dropbox", "Dropbox"), ("iCloudDrive", "iCloud Drive"), ("Google Drive", "Google Drive"),
                         ("My Drive", "Google Drive")):
        w.append((dienst, os.path.join(home, name)))
    for basis in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):     # Dropbox: info.json nennt den Ort
        try:
            info = json.load(open(os.path.join(basis or "", "Dropbox", "info.json"), encoding="utf-8"))
            for konto in info.values():
                if isinstance(konto, dict) and konto.get("path"):
                    w.append(("Dropbox", konto["path"]))
        except (OSError, ValueError):
            pass
    if sys.platform == "darwin":                            # Mac: File Provider folders and iCloud Drive
        for p in glob.glob(os.path.join(home, "Library", "CloudStorage", "*")):
            n = os.path.basename(p).lower()
            dienst = ("OneDrive" if n.startswith("onedrive") else "Dropbox" if n.startswith("dropbox") else
                      "Google Drive" if n.startswith("googledrive") else "Box" if n.startswith("box") else "Cloud")
            w.append((dienst, p))
        w.append(("iCloud Drive", os.path.join(home, "Library", "Mobile Documents")))
    return w


def _laufwerk_name(pfad):
    """Datenträgername (Google Drive für Desktop bindet ein eigenes Laufwerk ein, z. B. G: „Google Drive“)"""
    try:
        import ctypes
        wurzel = os.path.splitdrive(os.path.abspath(pfad))[0] + "\\"
        name = ctypes.create_unicode_buffer(261)
        if ctypes.windll.kernel32.GetVolumeInformationW(wurzel, name, 261, None, None, None, None, 0):
            return name.value
    except Exception:                                       # noqa: BLE001  (kein Windows / kein Laufwerk)
        pass
    return ""


def pruefen(pfad):
    """Name des Cloud-Dienstes, in dessen Ordner der Pfad liegt, sonst None"""
    for dienst, wurzel in wurzeln():
        if wurzel and _unter(pfad, wurzel):
            return dienst
    teile = [t.lower() for t in _norm(pfad).replace("/", "\\").split("\\")]
    for t in teile:
        if "onedrive" in t:
            return "OneDrive"
        if t in ("dropbox",) or t.startswith("dropbox ("):
            return "Dropbox"
        if t in ("google drive", "my drive", "meine ablage", "googledrive"):
            return "Google Drive"
        if t in ("icloud drive", "iclouddrive", "com~apple~clouddocs", "mobile documents"):   # Mac: iCloud Drive
            return "iCloud Drive"
        if t.startswith("googledrive-"):                    # Mac: ~/Library/CloudStorage/GoogleDrive-<konto>
            return "Google Drive"
    if "google drive" in _laufwerk_name(pfad).lower():
        return "Google Drive"
    return None


def gemerkt():
    try:
        p = open(MERKER, encoding="utf-8").read().strip()
    except OSError:
        return None
    return p if p and os.path.isdir(p) and not pruefen(p) else None


def merken(pfad):
    os.makedirs(os.path.dirname(MERKER), exist_ok=True)
    with open(MERKER, "w", encoding="utf-8") as f:
        f.write(pfad)


def ziel_pruefen(pfad):
    """gewählten Ordner prüfen -> (projektordner, None) oder (None, Fehlertext DE/EN)"""
    if not pfad:
        return None, None
    d = pruefen(pfad)
    if d:
        return None, ("Dieser Ordner liegt ebenfalls in %s. Bitte einen Ordner außerhalb wählen.\n"
                      "This folder is in %s as well. Please choose a folder outside it." % (d, d))
    pfad = os.path.abspath(pfad)
    if os.path.isdir(pfad) and os.listdir(pfad) and not os.path.exists(os.path.join(pfad, "boost", "boost.py")):
        pfad = os.path.join(pfad, "BOOST Riders")         # nicht in einen vollen Ordner (z. B. Dokumente) entpacken
    try:
        os.makedirs(pfad, exist_ok=True)
        probe = os.path.join(pfad, ".boost_probe")
        open(probe, "w").close()
        os.remove(probe)
    except OSError as e:
        return None, "In diesen Ordner kann BOOST nicht schreiben.\nBOOST cannot write to this folder.\n%s" % e
    return pfad, None


def _reste(exe_ordner):
    """Ordner, die ein früherer Start schon im Cloud-Ordner angelegt hat"""
    return [n for n in ("boost", "tools", "extracted_us", "extracted_future", "work", "strecken", "musik")
            if os.path.isdir(os.path.join(exe_ordner, n))]


def text(exe_ordner, dienst):
    t = ("BOOST liegt in einem %s-Ordner:\n%s\n\n"
         "Beim Umwandeln entstehen Spieldaten (entpackte ISO, Strecken-Bibliothek, viele GB). Sie dürfen nicht "
         "synchronisiert oder weitergegeben werden. BOOST legt sein Projekt deshalb in einem lokalen Ordner an.\n\n"
         "BOOST is in a %s folder. Converting creates game data (unpacked ISO, track library, many GB) that must "
         "not be synced or shared, so BOOST puts its project into a local folder."
         % (dienst, exe_ordner, dienst))
    r = _reste(exe_ordner)
    if r:
        t += ("\n\nHier liegen schon Ordner von einem früheren Start (%s). Bitte lösche sie aus dem %s-Ordner.\n"
              "Folders from an earlier start are already here – please delete them from the %s folder."
              % (", ".join(r), dienst, dienst))
    return t


def projekt_waehlen(exe_ordner, dienst):
    """gemerkter lokaler Projektordner, sonst Dialog. None = Nutzer hat beendet."""
    p = gemerkt()
    if p:
        return p
    try:                                                    # sharp text on scaled screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:                                       # noqa: BLE001
        pass
    import tkinter as tk
    from tkinter import filedialog, messagebox
    wahl = {"pfad": None}
    win = tk.Tk()
    win.title("BOOST – Projektordner / project folder")
    win.attributes("-topmost", True)
    win.resizable(False, False)
    tk.Label(win, text="⚠ " + text(exe_ordner, dienst), justify="left", wraplength=int(620 * float(win.tk.call("tk", "scaling")) / 1.333), padx=16, pady=12,
             fg="#8a1c1c").pack(anchor="w")
    tk.Label(win, text="Projektordner / project folder:", padx=16).pack(anchor="w")
    var = tk.StringVar(value=STANDARD)
    tk.Entry(win, textvariable=var, width=78).pack(padx=16, pady=(2, 10), anchor="w")
    knoepfe = tk.Frame(win, padx=16, pady=12)
    knoepfe.pack(fill="x")

    def nehmen(p):
        ziel, fehler = ziel_pruefen(p)
        if fehler:
            messagebox.showerror("BOOST", fehler, parent=win)
            return
        if ziel:
            wahl["pfad"] = ziel
            win.destroy()

    def suchen():
        p = filedialog.askdirectory(parent=win, title="Projektordner wählen / choose project folder",
                                    initialdir=os.path.expanduser("~"))
        if p:
            var.set(os.path.normpath(p))
            nehmen(var.get())

    tk.Button(knoepfe, text="Hier anlegen / Create here", width=26, command=lambda: nehmen(var.get().strip()),
              default="active").pack(side="left")
    tk.Button(knoepfe, text="Anderen Ordner wählen … / Choose …", width=30, command=suchen).pack(side="left", padx=8)
    tk.Button(knoepfe, text="Beenden / Quit", width=14, command=win.destroy).pack(side="right")
    win.protocol("WM_DELETE_WINDOW", win.destroy)
    win._waehlen = (nehmen, suchen, var)                    # für Tests
    win.mainloop()
    if wahl["pfad"]:
        merken(wahl["pfad"])
    return wahl["pfad"]
