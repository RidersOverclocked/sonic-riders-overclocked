"""External tools BOOST uses but never ships (user 2026-12-12: "Das soll entweder automatisch erkannt werden,
oder der Nutzer soll das externe Werkzeug auswählen. Da es ein externes Tool ist, werden wir es nicht mit
einbauen."). ffmpeg is no longer one of them (2026-12-14: the ISO build needs none, TITLE_G.SFD stays
the original, the other videos are placeholders from tools/sfd_schwarz.m1v). Search order per tool as in work/veroeffentlichung/EINE-DATEI.md section 4a; the result is kept
in boost/config.json (key = tool name), so the tools read it via projconf.get(<name>). BOOST downloads nothing.

    finden(name, cfg)   -> path ("" = not found); a stored path that is gone is searched again
    status(cfg)         -> {name: {ok, pfad, titel, meldung, meldung_en}}
    waehlen(name)       -> file dialog (native, boost/dialoge.py), only the tool's own exe name is accepted
    env(cfg)            -> PATH with the folders of the found tools first (tools call DolphinTool by name)
    fehlen(namen, cfg)  -> the missing ones of these tools, with their messages
"""
import glob
import os
import shutil
import sys

MAC = sys.platform == "darwin"                  # Mac version 1.1.0: apps in /Applications, binaries without .exe

LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))
PF = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
DOLPHIN_ORDNER = [os.path.join(PF[0], "Dolphin"), os.path.join(PF[0], "Dolphin-x64"), os.path.join(LOCAL, "Dolphin")] \
    + sorted(glob.glob(os.path.join(LOCAL, "Programs", "Dolphin*")))

WERKZEUGE = {
    "dolphin": {
        "titel": "Dolphin", "exe": ("Dolphin.exe",),
        "wofuer": ("Testen im Emulator", "testing in the emulator"),
        "meldung": ("Dolphin wurde nicht gefunden. Zum Testen braucht BOOST den Emulator Dolphin (kostenlos, dolphin-emu.org). "
                    "Ist er installiert, wähle die Datei Dolphin.exe aus.",
                    "Dolphin was not found. BOOST needs the Dolphin emulator for testing (free, dolphin-emu.org). "
                    "If it is installed, choose the file Dolphin.exe."),
    },
    "dolphintool": {
        "titel": "DolphinTool", "exe": ("DolphinTool.exe", "dolphin-tool.exe"),
        "wofuer": ("Wii-Discs und .rvz-Abbilder", "Wii discs and .rvz images"),
        "meldung": ("DolphinTool wurde nicht gefunden. Es liegt im Dolphin-Ordner und wird für Wii-Discs und .rvz-Abbilder "
                    "gebraucht. Wähle DolphinTool.exe aus.",
                    "DolphinTool was not found. It comes with Dolphin and is needed for Wii discs and .rvz images. "
                    "Choose DolphinTool.exe."),
    },
    "realesrgan": {
        "titel": "Real-ESRGAN", "exe": ("realesrgan-ncnn-vulkan.exe",), "optional": True,
        "wofuer": ("KI-Vergrößerung der HD-Texturen", "AI upscaling of HD textures"),
        "meldung": ("Real-ESRGAN wurde nicht gefunden – HD-Texturen werden ohne KI vergrößert. "
                    "Für die KI-Vergrößerung realesrgan-ncnn-vulkan.exe auswählen.",
                    "Real-ESRGAN was not found – HD textures are upscaled without AI. "
                    "For AI upscaling, choose realesrgan-ncnn-vulkan.exe."),
    },
    "edge": {
        "titel": "Microsoft Edge", "exe": ("msedge.exe",), "optional": True,
        "wofuer": ("eigene Fenster für BOOST und die Editoren", "own windows for BOOST and the editors"),
        "meldung": ("Microsoft Edge wurde nicht gefunden – BOOST öffnet sich im Standardbrowser. "
                    "Für das eigene Fenster msedge.exe auswählen.",
                    "Microsoft Edge was not found – BOOST opens in your default browser. "
                    "For its own window, choose msedge.exe."),
    },
}
if MAC:                                         # same keys (config.json stays the same), Mac names and texts
    MAC_PROGRAMME = ["/Applications", os.path.expanduser("~/Applications")]
    WERKZEUGE["dolphin"].update(exe=("Dolphin",), meldung=(
        "Dolphin wurde nicht gefunden. Zum Testen braucht BOOST den Emulator Dolphin (kostenlos, dolphin-emu.org). "
        "Ist er installiert, wähle die App Dolphin aus (im Ordner Programme).",
        "Dolphin was not found. BOOST needs the Dolphin emulator for testing (free, dolphin-emu.org). "
        "If it is installed, choose the Dolphin app (in the Applications folder)."))
    WERKZEUGE["dolphintool"].update(exe=("dolphin-tool", "DolphinTool"), meldung=(
        "DolphinTool wurde nicht gefunden. Es wird für Wii-Discs und .rvz-Abbilder gebraucht. Wähle das Programm "
        "dolphin-tool aus (liegt bei Dolphin oder wird z. B. über Homebrew installiert).",
        "DolphinTool was not found. It is needed for Wii discs and .rvz images. Choose the program dolphin-tool "
        "(it comes with Dolphin or e.g. from Homebrew)."))
    WERKZEUGE["realesrgan"].update(exe=("realesrgan-ncnn-vulkan",), meldung=(
        "Real-ESRGAN wurde nicht gefunden – HD-Texturen werden ohne KI vergrößert. "
        "Für die KI-Vergrößerung das Programm realesrgan-ncnn-vulkan auswählen.",
        "Real-ESRGAN was not found – HD textures are upscaled without AI. "
        "For AI upscaling, choose the program realesrgan-ncnn-vulkan."))
    WERKZEUGE["edge"].update(titel="Google Chrome / Microsoft Edge",
                             exe=("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"), meldung=(
        "Weder Google Chrome noch Microsoft Edge wurde gefunden – BOOST öffnet sich im Standardbrowser (Safari). "
        "Für ein eigenes Fenster Google Chrome oder Microsoft Edge auswählen.",
        "Neither Google Chrome nor Microsoft Edge was found – BOOST opens in your default browser (Safari). "
        "For its own window, choose Google Chrome or Microsoft Edge."))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SUCHE = {}          # name -> path found this session (also "" : searched, nothing there)


def _passt(name, p):
    return bool(p) and os.path.isfile(p) and os.path.basename(p).lower() in {e.lower() for e in WERKZEUGE[name]["exe"]}


def _in(ordner, name):
    for o in ordner:
        for e in WERKZEUGE[name]["exe"]:
            p = os.path.join(o, e)
            if os.path.isfile(p):
                yield p


def _pfad(name):
    for e in WERKZEUGE[name]["exe"]:
        p = shutil.which(e) or shutil.which(os.path.splitext(e)[0])
        if p and os.path.basename(p).lower() == e.lower():
            yield p


def _registrierung(schluessel):
    """default value / InstallLocation of registry keys (HKCU and HKLM)"""
    try:
        import winreg
    except ImportError:
        return
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for k in schluessel:
            try:
                with winreg.OpenKey(root, k) as h:
                    for wert in ("", "Path", "InstallLocation", "DisplayIcon"):
                        try:
                            v = winreg.QueryValueEx(h, wert)[0]
                        except OSError:
                            continue
                        if isinstance(v, str) and v:
                            yield v.split(",")[0].strip('" ')
            except OSError:
                continue


def _deinstall(teil):
    """InstallLocation / DisplayIcon of uninstall entries whose name contains `teil`"""
    try:
        import winreg
    except ImportError:
        return
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for basis in (r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                      r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            try:
                with winreg.OpenKey(root, basis) as h:
                    for i in range(winreg.QueryInfoKey(h)[0]):
                        sub = winreg.EnumKey(h, i)
                        if teil.lower() not in sub.lower():
                            try:
                                with winreg.OpenKey(h, sub) as s:
                                    if teil.lower() not in str(winreg.QueryValueEx(s, "DisplayName")[0]).lower():
                                        continue
                            except OSError:
                                continue
                        yield from _registrierung([basis + "\\" + sub])
            except OSError:
                continue


def _verknuepfungen(muster):
    """targets of start menu shortcuts (Windows Script Host via PowerShell, only when nothing else found it)"""
    orte = [os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs")]
    lnk = [p for o in orte for p in glob.glob(os.path.join(o, "**", muster), recursive=True)]
    if not lnk:
        return
    import subprocess
    skript = "$s=New-Object -ComObject WScript.Shell; " + "; ".join(
        "$s.CreateShortcut('%s').TargetPath" % p.replace("'", "''") for p in lnk[:10])
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", skript], capture_output=True, text=True,
                             encoding="oem", errors="replace",   # 18.12.: console output is OEM (paths with umlauts)
                             timeout=15, creationflags=0x08000000).stdout
    except Exception:                                   # noqa: BLE001
        return
    for z in out.splitlines():
        if z.strip():
            yield z.strip()


def _app_binaer(p):
    """Mac: a chosen / found Something.app -> the program inside it (Contents/MacOS/<name of one of its exe names>)"""
    if MAC and p and p.rstrip("/").endswith(".app") and os.path.isdir(p):
        for n in WERKZEUG_NAMEN_ALLE:
            b = os.path.join(p, "Contents", "MacOS", n)
            if os.path.isfile(b):
                return b
    return p


def _mac_kandidaten(name, cfg):
    """Mac: apps in /Applications and ~/Applications, then PATH (Homebrew)"""
    if name == "dolphin":
        for o in MAC_PROGRAMME:
            yield os.path.join(o, "Dolphin.app", "Contents", "MacOS", "Dolphin")
        yield from _pfad(name)
    elif name == "dolphintool":
        d = finden("dolphin", cfg)
        if d:
            yield from _in([os.path.dirname(d), os.path.join(os.path.dirname(os.path.dirname(d)), "Resources")], name)
        yield from _pfad(name)
        yield from _in(["/opt/homebrew/bin", "/usr/local/bin"], name)
    elif name == "realesrgan":
        yield from _in([os.path.join(ROOT, "extern", "realesrgan")], name)
        yield from _pfad(name)
    elif name == "edge":
        for app in WERKZEUGE["edge"]["exe"]:
            for o in MAC_PROGRAMME:
                yield os.path.join(o, app + ".app", "Contents", "MacOS", app)


def _kandidaten(name, cfg):
    """every place in the order of the report (EINE-DATEI.md 4a); the first existing match wins"""
    if MAC:
        yield from _mac_kandidaten(name, cfg)
        return
    if name == "dolphin":
        yield from _pfad(name)
        yield from _in(DOLPHIN_ORDNER, name)
        for z in _verknuepfungen("Dolphin*.lnk"):
            yield z
        for v in _registrierung([r"Software\Classes\Applications\Dolphin.exe\shell\open\command"]):
            yield v
        for v in _deinstall("Dolphin"):
            yield v if v.lower().endswith(".exe") else os.path.join(v, "Dolphin.exe")
    elif name == "dolphintool":
        d = finden("dolphin", cfg)
        if d:
            yield from _in([os.path.dirname(d)], name)
        yield from _in(DOLPHIN_ORDNER, name)
        yield from _pfad(name)
    elif name == "realesrgan":
        yield from _in([os.path.join(ROOT, "extern", "realesrgan")], name)
        yield from _pfad(name)
    elif name == "edge":
        yield from _in([os.path.join(PF[1], r"Microsoft\Edge\Application"), os.path.join(PF[0], r"Microsoft\Edge\Application")], name)
        for v in _registrierung([r"Software\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"]):
            yield v


def finden(name, cfg=None, neu=False):
    """path of the tool or "" - 1. config (if the file is still there), 2. the search list"""
    cfg = cfg if cfg is not None else {}
    if _passt(name, cfg.get(name)):
        return os.path.normpath(cfg[name])
    if name in _SUCHE and not neu:
        return _SUCHE[name]
    gefunden = ""
    for p in _kandidaten(name, cfg):
        if _passt(name, p):
            gefunden = os.path.normpath(p)
            break
    _SUCHE[name] = gefunden
    return gefunden


def eintragen(cfg):
    """found tools -> cfg (returns True when something changed); a chosen path that still exists stays"""
    changed = False
    for name in WERKZEUGE:
        p = finden(name, cfg)
        if p and cfg.get(name) != p and not _passt(name, cfg.get(name)):
            cfg[name] = p
            changed = True
    return changed


def status(cfg):
    out = {}
    for name, w in WERKZEUGE.items():
        p = finden(name, cfg)
        out[name] = {"ok": bool(p), "pfad": p, "titel": w["titel"], "optional": bool(w.get("optional")),
                     "wofuer": w["wofuer"][0], "wofuer_en": w["wofuer"][1], "exe": w["exe"][0],
                     "meldung": w["meldung"][0], "meldung_en": w["meldung"][1]}
    return out


def waehlen(name):
    """file dialog for one tool -> path, "" (cancelled); ValueError when another file was chosen"""
    import dialoge                               # native, owner = browser window (Befund 7, 14.12.)
    w = WERKZEUGE[name]
    if MAC:                                      # Mac: no filter (apps are folders, programs have no extension)
        p = _app_binaer(dialoge.datei("%s auswählen / choose %s" % (w["titel"], w["titel"])))
    else:
        p = dialoge.datei("%s auswählen / choose %s (%s)" % (w["titel"], w["titel"], w["exe"][0]),
                          [(w["titel"], " ".join(w["exe"])), ("Programme / programs", "*.exe")])
    if not p:
        return ""
    if not _passt(name, p):
        raise ValueError("„%s“ ist nicht %s – bitte %s auswählen." % (os.path.basename(p), w["titel"], w["exe"][0]))
    _SUCHE[name] = os.path.normpath(p)
    return os.path.normpath(p)


def env(cfg, basis=None):
    """environment for tool jobs: folders of the found tools in front of PATH (DolphinTool by name)"""
    e = dict(basis if basis is not None else os.environ)
    vorne = []
    for name in ("dolphintool", "dolphin"):
        p = finden(name, cfg)
        if p and os.path.dirname(p) not in vorne:
            vorne.append(os.path.dirname(p))
    if vorne:
        e["PATH"] = os.pathsep.join(vorne + [e.get("PATH", "")])
    for name in ("dolphintool",):                              # projconf.get(<name>) also works through the environment
        p = finden(name, cfg)
        if p:
            e.setdefault(name.upper(), p)
    return e


def fehlen(namen, cfg):
    """-> [{name, titel, meldung, meldung_en}] of the given tools that are missing"""
    return [{"werkzeug": n, "titel": WERKZEUGE[n]["titel"], "meldung": WERKZEUGE[n]["meldung"][0],
             "meldung_en": WERKZEUGE[n]["meldung"][1]} for n in namen if not finden(n, cfg)]


WERKZEUG_NAMEN_ALLE = [e for w in WERKZEUGE.values() for e in w["exe"]]      # Mac: program names inside an .app
