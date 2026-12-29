"""BOOST - Builder Of Original Stages & Tracks (for Sonic Riders, US & Future).

Main window of the project: a small local web server (Python standard library only) that serves
the project folder (so the existing editors keep working) and an API for the hub page
boost/ui/index.html. Started by BOOST.exe (or: python boost/boost.py); opens as an app window in Edge.

API (JSON):
  GET  /api/status            project, base ROMs, built ISOs, track slots, music, HD stats
  POST /api/job   {job}       starts a background job (build_us, build_future, hd_alles, minimap,
                              extract) -> {id}; GET /api/job?id= -> {state, log}
  POST /api/open  {what, ...} opens an editor / Dolphin / a folder
  POST /api/rom   {}          file dialog: choose a ROM, detect US / Future
  GET  /api/sammlung          track collection: every track folder with preview, length, region, slots
  POST /api/platz {platz, strecke, name}  put a track on slot "<region>-<3..5>" (no strecke: free it)
Quick swap ("Schnellwechsel"): jobs schnell_us / schnell_future build into work/schnell/<base>
(extracted disc, tools/schnellwechsel.py); /api/open {what: dolphin, schnell: true} boots it.
"""
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import cloud_ordner                                # project in OneDrive & Co.: warning (laptop test 13.12.)
from version import VERSION                        # one place for the version number (boost/version.py)
import werkzeuge                                   # external tools: found or chosen, never shipped (boost/werkzeuge.py)

FROZEN = getattr(sys, "frozen", False)          # BOOST.exe built with PyInstaller (boost/build_exe.py)
if FROZEN:                                       # the exe lives in the project folder, next to boost/ and tools/
    # (or, when the exe lies in a cloud folder, exe_entry chose a local project folder: BOOST_PROJEKT)
    ROOT = os.environ.get("BOOST_PROJEKT") or os.path.dirname(os.path.abspath(sys.executable))
    HERE = os.path.join(ROOT, "boost")
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
CLOUD = cloud_ordner.pruefen(ROOT)               # name of the sync service the project lies in, else None
PORT = 8766                       # same origin as the editors' start files: their stored folder stays valid
CONFIG = os.path.join(HERE, "config.json")
JOBS, LOCK = {}, threading.Lock()
# automatic end (user 2026-12-05: closing the window left the server running, old servers then blocked
# the port): every BOOST / editor page reports every 15 s and says goodbye when it closes; with no page
# left and no job running the server ends itself after a short grace time (a reload is no closing)
PAGES = {}                          # page id -> last report time
PROCS = {}                          # job id -> Popen (not in JOBS: that one goes out as JSON)
AUTO_END_STALE = 90.0               # a page silent this long counts as closed (hidden tabs report only once a minute)
AUTO_END_GRACE = 20.0               # wait this long after the last page left
AUTO_END_START = 120.0              # no page at all this long after the start -> end as well
_LAST_LEFT = [time.time()]
# closing the BOOST main window ends BOOST at once (user 2026-12-09: "Jeder normale Mensch würde die Anwendung
# schließen"): the main page reports with haupt=1; its goodbye starts a short wait (a reload reports again
# within it), then BOOST ends - after a running job if there is one. Editor windows do not keep it alive.
HAUPT_WEG = [None]                  # time the main window said goodbye (None = open / not yet)
HAUPT_RELOAD = 3.0                  # a reload of the main window reports again within this time
DIRTY = {}                          # page id -> page has unsaved changes (editors report it)
HAUPT_IDS = set()                   # page ids of main windows (the rest are editors / other windows)
CODE_STAND = os.path.getmtime(os.path.abspath(__file__))     # code of this server (restart: replace older servers)
if FROZEN:                                       # jobs run in a second instance of the exe: BOOST.exe --run <script>
    PY = [sys.executable, "--run"]
else:                                            # console python next to pythonw (the launcher runs pythonw)
    _p = os.path.join(os.path.dirname(sys.executable), "python.exe")
    PY = [_p if os.path.exists(_p) else sys.executable]

BASES = {                         # game id on the disc -> base
    "GXEE8P": ("us", "Sonic Riders (US)"),
    "FUTURE": ("future", "Sonic Riders Future"),
    "SRXE8P": ("built", "Sonic Riders Overclocked (von BOOST gebaut)"),
    "SRXF8P": ("built", "Overclocked auf Riders Future (von BOOST gebaut)"),
    "GXEP8P": ("pal", "Sonic Riders (PAL) - nicht unterstützt"),
    "GM4E01": ("dd", "Mario Kart: Double Dash!! (für Mario)"),     # source of the new character Mario (rom_dd, 16.12.)
    "GM4P01": ("dd", "Mario Kart: Double Dash!! (für Mario)"),
    "GM4J01": ("dd", "Mario Kart: Double Dash!! (für Mario)"),
}


# ------------------------------------------------------------------ config
def find_dolphin():
    return werkzeuge.finden("dolphin")


def find_edge():
    return werkzeuge.finden("edge")


def load_config():
    cfg = {}
    if os.path.exists(CONFIG):
        cfg = json.load(open(CONFIG, encoding="utf-8"))
    changed = False
    defaults = {
        "rom_us": os.path.join(ROOT, "Spiele", "Sonic Riders (USA).iso"),
        "rom_future": os.path.join(ROOT, "Spiele", "SR-Future 1.2.iso"),
        "out_us": os.path.join(os.path.dirname(ROOT), "Sonic Riders Overclocked.iso"),
        "out_future": os.path.join(os.path.dirname(ROOT), "Overclocked auf Riders Future.iso"),
    }
    for k, v in defaults.items():
        if not cfg.get(k):
            cfg[k] = v
            changed = True
    changed |= iso_umbenennen(cfg)
    changed |= werkzeuge.eintragen(cfg)                # found tools are kept in config.json (a chosen one stays)
    if changed:
        save_config(cfg)
    return cfg


ISO_ALT = {"out_us": ("Sonic Riders Extended.iso", "Sonic Riders Overclocked.iso"),          # project renamed
           "out_future": ("Riders Future Extended.iso", "Overclocked auf Riders Future.iso")}   # 2026-12-09


def iso_umbenennen(cfg):
    """the built ISOs under the old project name (Extended) get the new name (Overclocked): the setting
    and, if it is there, the file itself. Same game id, so Dolphin finds it again by itself. Only for the
    old default names - a name the user chose himself stays."""
    changed = False
    for k, (alt, neu) in ISO_ALT.items():
        p = cfg.get(k) or ""
        if os.path.basename(p) != alt:
            continue
        q = os.path.join(os.path.dirname(p), neu)
        if os.path.exists(p) and not os.path.exists(q):
            try:
                os.rename(p, q)
            except OSError:                      # in use (Dolphin running) - try again next start
                continue
        cfg[k] = q
        changed = True
    return changed


BANNER_AUTOR_MAX = 31        # banner field "maker" is 0x20 bytes (Latin-1) incl. the closing zero
# course menu description (route.json "beschreibung", English): the track session's patch (tools/patches_us.py) shows
# it instead of the original text. ASCII via the game's glyph table; buffer 127, wraps after 40, two lines at most
# (so <= 80 recommended, the UI counts); empty / missing = no help box at all (track session 15.12.)
BESCHREIBUNG_MAX = 120


def beschreibung_fehler(t):
    """None if the text may go into route.json "beschreibung", else (German, English) reason"""
    if len(t) > BESCHREIBUNG_MAX:
        return ("Höchstens %d Zeichen (jetzt %d)." % (BESCHREIBUNG_MAX, len(t)),
                "At most %d characters (now %d)." % (BESCHREIBUNG_MAX, len(t)))
    falsch = " ".join(sorted({c for c in t if not (32 <= ord(c) < 127)}))
    if falsch:
        return ("Nur englische Buchstaben, Ziffern und Satzzeichen (ASCII) – nicht erlaubt: %s" % falsch,
                "Only English letters, digits and punctuation (ASCII) – not allowed: %s" % falsch)
    return None


def save_config(cfg):
    json.dump(cfg, open(CONFIG, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ ROMs
def rom_info(path):
    if not path or not os.path.exists(path):
        return {"path": path, "ok": False, "text": "nicht gefunden"}
    with open(path, "rb") as f:
        gid = f.read(6).decode("latin-1", "replace")
        f.seek(0x20)
        title = f.read(0x40).split(b"\0")[0].decode("latin-1", "replace")
    kind, text = BASES.get(gid, ("?", "unbekannt"))
    return {"path": path, "ok": True, "id": gid, "kind": kind, "text": text, "title": title,
            "size_mb": round(os.path.getsize(path) / 2 ** 20), "mtime": time.strftime("%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(path)))}


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ tracks
def schnell_stand():
    """quick swap folders that are older than the course menu they should show (user 14.12.: "Ja, bitte einbauen.";
    Windfall loaded under the name of the track that held its slot before). Marker of the last full quick swap:
    work/schnell/<base>/sys/boot.bin - schnellwechsel.apply rewrites it on every run (game id / name), while it
    copies only the files whose content changed and a single-track test only renews one stage archive.
    Stale when strecken/zielplaetze.json, musik/musik.json or the menu picture of a track on a slot is newer.
    Only a hint - BOOST never starts a quick swap on its own (the test Dolphin may be running)."""
    import glob as _glob
    sys.path.insert(0, TOOLS)
    import zielplaetze
    out = {}
    try:
        belegt = sorted({p.get("strecke") for p in zielplaetze.load()["plaetze"].values() if p.get("strecke")})
    except Exception:                                   # noqa: BLE001 - no slots file: nothing to compare
        belegt = []
    for base in ("us", "future"):
        boot = os.path.join(ROOT, "work", "schnell", base, "sys", "boot.bin")
        if not os.path.isfile(boot) or not _glob.glob(os.path.join(ROOT, "work", "schnell", base, "files", "TSGM*")):
            out[base] = {"gebaut": False}
            continue
        t = os.path.getmtime(boot) + 2.0
        neu = lambda f: os.path.isfile(f) and os.path.getmtime(f) > t
        gruende = []
        if neu(os.path.join(ROOT, "strecken", "zielplaetze.json")):
            gruende.append("platz")
        if neu(os.path.join(ROOT, "musik", "musik.json")):
            gruende.append("musik")
        bilder = [s for s in belegt if neu(os.path.join(ROOT, "strecken", s, "menu_preview.png"))]
        if bilder:
            gruende.append("bild")
        out[base] = {"gebaut": True, "veraltet": bool(gruende), "gruende": gruende, "strecken": bilder,
                     "stand": time.strftime("%d.%m. %H:%M", time.localtime(t - 2.0))}
    return out


def slots():
    try:
        import zielplaetze
        out = []
        for r, v, track, name in sorted(zielplaetze.slots()):
            d = os.path.join(ROOT, "strecken", track)
            info = {"region": r, "variant": v, "track": track, "name": name, "rebuild": bool(track_script(track)),
                    "preview": "strecken/%s/menu_preview.png" % track if os.path.exists(os.path.join(d, "menu_preview.png")) else "",
                    "map": ""}
            mp = "work/us/minimap/" + ("karte_%d.png" % r if v == 3 else "karte_%d_%d.png" % (r, v))
            if os.path.exists(os.path.join(ROOT, mp)):
                info["map"] = mp
            info.update(check_track(d))
            out.append(info)
        return out
    except Exception as e:
        return [{"error": str(e)}]


def kopie_stufe(track):
    """stage (1-16) of a copy of an original track (strecken/kopie_*, route.json "basis_original",
    tools/build_original_kopie.py), else None"""
    if not (track or "").startswith("kopie_"):
        return None
    try:
        st = int(json.load(open(os.path.join(ROOT, "strecken", track, "route.json"), encoding="utf-8")).get("basis_original") or 0)
    except (OSError, ValueError, TypeError):
        return None
    return st if 1 <= st <= 16 else None


def stammplatz(st):
    """home slot of original stage st: stages 1-8 -> <region>-1, 9-16 -> <region>-2"""
    return "%d-%d" % ((st, 1) if st <= 8 else (st - 8, 2))


def collection():
    """every buildable track folder in strecken/ (not the library parts, not the originals) for the
    collection view: name, preview, length, region, check report and the slots it is placed on"""
    import zielplaetze
    cfg = zielplaetze.load()
    placed = {}
    for key, v in cfg["plaetze"].items():
        if v.get("strecke"):
            placed.setdefault(v["strecke"], []).append(key)
    out = []
    base = os.path.join(ROOT, "strecken")
    try:                                         # can the track be saved as a recipe? (13.12., every track)
        import bauanleitung
        rezept_status = bauanleitung.status
    except Exception:                            # noqa: BLE001 - the list must load even without it
        rezept_status = None
    for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:     # freshly unpacked exe folder: none yet
        d = os.path.join(base, f)
        if f.startswith(("_", ".", "original_")) or f.endswith("_br") or not os.path.isfile(os.path.join(d, "route.json")):
            continue
        try:
            rt = json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sc = rt.get("scale") or 7
        pts = [p["p"] for p in rt.get("points", []) if "p" in p]
        ring = pts + ([pts[0]] if pts and not rt.get("abschnitte") else [])
        length = sum(sum((a - b) ** 2 for a, b in zip(ring[i], ring[i + 1])) ** 0.5 for i in range(len(ring) - 1)) / sc
        keys = sorted(placed.get(f, []))
        info = {"track": f, "name": rt.get("name") or next((cfg["plaetze"][k].get("name") for k in keys), None) or f,
                "region": (rt.get("einstellungen") or {}).get("region") or (int(keys[0].split("-")[0]) if keys else 0),
                "length": round(length), "plaetze": keys, "rebuild": bool(track_script(f)),
                "beschreibung": rt.get("beschreibung") or "",
                "built": os.path.exists(os.path.join(d, "level.json")),
                "rezept": {k: v for k, v in rezept_status(f).items() if k != "bauweg"} if rezept_status else None,
                "mtime": time.strftime("%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(os.path.join(d, "route.json")))),
                "preview": "strecken/%s/menu_preview.png" % f if os.path.exists(os.path.join(d, "menu_preview.png")) else ""}
        st = rt.get("basis_original") if f.startswith("kopie_") else None
        if isinstance(st, int) and 1 <= st <= 16:                   # copy of an original: only on its home slot
            info["kopie"] = {"stufe": st, "stammplatz": stammplatz(st)}
            info["region"] = st if st <= 8 else st - 8
        try:
            info.update(check_track(d))
        except Exception as e:
            info.update({"warn": ["Prüfung fehlgeschlagen: %s" % e], "info": []})
        out.append(info)
    return {"tracks": out, "sets": cfg.get("sets", 3), "game_max": zielplaetze.GAME_MAX_SETS,
            "plaetze": cfg["plaetze"], "max_variant": 2 + len(zielplaetze.SUFFIXES) - 1,
            "originale": originals(cfg)}


def originals(cfg=None):
    """the 16 original stages (strecken/original_NN_*, from the ROM conversion) on slots <region>-1 / -2:
    name, preview, edited in the track editor (objects / rails differ from the game - the build then
    writes them onto their slot), replaced by an own track"""
    import zielplaetze
    cfg = cfg or zielplaetze.load()
    base = os.path.join(ROOT, "strecken")
    cache_p = os.path.join(ROOT, "work", "us", "originale_bearbeitet.json")      # shared with build_overclocked
    try:
        cache = json.load(open(cache_p))
    except (OSError, ValueError):
        cache = {}
    code = None
    out = []
    kopien = {}
    if not os.path.isdir(base):                     # freshly unpacked exe folder before "ROM umwandeln"
        return out
    for f in sorted(os.listdir(base)):
        st = kopie_stufe(f)
        if st:
            kopien.setdefault(st, []).append(f)
    for d in sorted(f for f in os.listdir(base) if f.startswith("original_") and os.path.isdir(os.path.join(base, f))):
        rp = os.path.join(base, d, "route.json")
        try:
            st = int(json.load(open(rp, encoding="utf-8")).get("original") or d[9:11])
        except (OSError, ValueError):
            continue
        r, v = (st, 1) if st <= 8 else (st - 8, 2)
        key = "%d-%d" % (r, v)
        edited = None
        try:
            if code is None:
                import export_original
                code = os.stat(export_original.__file__)
            k = "%d|%d|%d|%d" % (os.path.getsize(rp), int(os.path.getmtime(rp)), code.st_size, int(code.st_mtime))
            if cache.get(d, [None])[0] != k:
                import export_original
                cache[d] = [k, bool(export_original.is_edited(os.path.join(base, d), st))]
            edited = cache[d][1]
        except Exception:                                   # noqa: BLE001 (no extracted ROM yet)
            edited = None
        e = cfg["plaetze"].get(key) or {}
        out.append({"track": d, "stage": st, "region": r, "variant": v, "platz": key,
                    "name": zielplaetze.REGIONS[r - 1][v], "edited": edited,
                    "ersetzt": e.get("strecke") or "", "ersetzt_name": e.get("name") or "", "kopien": kopien.get(st, []),
                    "preview": "strecken/%s/menu_preview.png" % d if os.path.exists(os.path.join(base, d, "menu_preview.png")) else ""})
    try:
        os.makedirs(os.path.dirname(cache_p), exist_ok=True)
        json.dump(cache, open(cache_p, "w"))
    except OSError:
        pass
    return out


# ---- tab "Charaktere" (user 16.12.: new characters on slots 17-31, format of the analysis card) ----------
# belegung = <project>/figuren/plaetze.json, format "figurenplaetze" v1 (32 entries, written by the analysis
# card's figuren_plaetze.py; BOOST only changes slots 17-31). katalog = every new character the build tool
# knows (its own plaetze.json); preview images are derived (computed locally, never handed on).
FIGUREN_PLAETZE = os.environ.get("BOOST_FIGUREN") or os.path.join(ROOT, "figuren", "plaetze.json")
FIG_ERSTER, FIG_ANZAHL = 17, 32
# type of the 17 original characters (US character select; the package has no values file -> fixed here, 17.12.)
FIG_ORIG_TYP = ["Speed", "Fly", "Power", "Speed", "Speed", "Power", "Fly", "Power", "Fly", "Fly", "Speed",
                "Speed", "Fly", "Power", "Speed", "Power", "Speed"]
FIG_WERKZEUG_ORTE = [os.path.join(TOOLS, "figuren"),                                  # in the package (release 24.12.)
                     os.path.join(ROOT, "work", "spielfunktionen", "figuren")]          # analysis card's working copy


def _fig_werkzeug():
    """folder of the character build tool (figuren_bau.py), or None"""
    for d in FIG_WERKZEUG_ORTE:
        if os.path.isfile(os.path.join(d, "figuren_bau.py")):
            return d
    return None


def _fig_modul():
    """figuren_bau (constants only: FUTURE_TYP), or None"""
    d = _fig_werkzeug()
    if not d:
        return None
    try:
        if d not in sys.path:
            sys.path.insert(0, d)
        import figuren_bau                           # noqa: E402 (the analysis card's tool)
        return figuren_bau
    except Exception as e:                           # noqa: BLE001 (display only)
        print("figuren_bau:", e, flush=True)
        return None


def _figuren_katalog():
    """(file, data) of the character list: the project's computed catalogue (figuren_bau --katalog),
    else the tool's own list (working copy only), or (None, None)"""
    d = _fig_werkzeug()
    for p in [os.path.join(ROOT, "figuren", "katalog.json")] + ([os.path.join(d, "bibliothek", "plaetze.json")] if d else []):
        if os.path.isfile(p):
            return p, json.load(open(p, encoding="utf-8"))
    return None, None


def figuren_katalog_bauen(neu=False):
    """computed step: figuren_bau <project> --katalog -> figuren/katalog.json + preview images from the user's own
    games (job). Started by itself when a fresh project has no catalogue, or by the button (neu=True)."""
    d = _fig_werkzeug()
    if not d or not os.path.isdir(os.path.join(ROOT, "extracted_us", "files")):
        return None
    if not neu and _figuren_katalog()[0]:
        return None
    return start_job("figuren_katalog", PY + [os.path.join(d, "figuren_bau.py"), ROOT, "--katalog"],
                     "Figuren-Vorschau berechnen")


def _figur_typ(e, orig_typ, fb):
    """type the build gives the character: Super, else typ_fest, else Future's type, else that of the values donor"""
    if e.get("super") or e.get("typ_bits") == 7:
        return "Super"
    return e.get("typ_fest") or (getattr(fb, "FUTURE_TYP", {}) if fb else {}).get(e.get("id")) \
        or orig_typ.get(e.get("werte_von")) or e.get("typ")


def _figur_frei(n):
    return {"platz": n, "id": None, "art": "frei", "hinweis": "im Spiel nicht wählbar"}


def figuren_stand():
    """slots 0-31 (own file, else the catalogue's state as start), catalogue entries, where it came from"""
    kpfad, kat = _figuren_katalog()
    eintraege = {}
    for e in (kat or {}).get("plaetze", []):
        if e.get("id") and e.get("art") not in ("original", "frei") and e["id"] not in eintraege:
            eintraege[e["id"]] = dict(e)
    if os.path.isfile(FIGUREN_PLAETZE):
        bel, quelle = json.load(open(FIGUREN_PLAETZE, encoding="utf-8")), "projekt"
    elif kat:                                        # 1.0.1 (22.12., user: "Alles leer"): 17-31 start empty, only the
        bel, quelle = {"plaetze": [e for e in kat.get("plaetze", []) if isinstance(e.get("platz"), int)   # originals come
                                   and e["platz"] < FIG_ERSTER]}, "start"                              # from the catalogue
    else:
        bel, quelle = {"plaetze": []}, "leer"
    plaetze = {e.get("platz"): e for e in bel.get("plaetze", []) if isinstance(e.get("platz"), int)}
    liste = [plaetze.get(n) or _figur_frei(n) for n in range(FIG_ANZAHL)]
    for e in liste:                                  # own entries of a slot that the catalogue does not list (yet)
        if e.get("id") and e.get("art") not in ("original", "frei") and e["id"] not in eintraege:
            eintraege[e["id"]] = dict(e)
    fb = _fig_modul()
    orig_typ = dict(enumerate(FIG_ORIG_TYP))
    orig_typ.update({e.get("platz"): e.get("typ") for e in (kat or {}).get("plaetze", []) if e.get("art") == "original" and e.get("typ")})
    for e in liste:                                  # originals without a type in the catalogue (package: no values file)
        if e.get("art") == "original" and not e.get("typ") and e.get("platz") in orig_typ:
            e["typ"] = orig_typ[e["platz"]]
    for e in list(eintraege.values()) + [e for e in liste if e.get("id") and e.get("art") not in ("original", "frei")]:
        e["typ"] = _figur_typ(e, orig_typ, fb)
    fehlt = {e["id"]: e["fehlt"] for e in (kat or {}).get("plaetze", []) if e.get("id") and e.get("fehlt")}
    for e in liste:
        if kat:                                      # 1.0.1 (22.12.): the catalogue decides; an old "fehlt" saved with
            e.pop("fehlt", None)                     # the slot (laptop: DD read in later) must not stick
        if e.get("id") in fehlt:
            e["fehlt"] = fehlt[e["id"]]
    katalog = []
    for i, e in eintraege.items():
        k = {f: e.get(f) for f in ("id", "name", "art", "typ", "super", "werte_von", "eigenes_board", "buchstabe", "fehlt")}
        k["bilder"] = {a: "/api/figur_bild?id=%s&art=%s" % (i, a) for a in (e.get("vorschau") or {})}
        katalog.append(k)
    bilder = {e["id"]: e.get("vorschau") or {} for e in (kat or {}).get("plaetze", []) if e.get("id") and e.get("vorschau")}
    for e in liste:                                  # originals too (user 16.12.: preview of the standard characters)
        if e.get("art") == "original" and e.get("platz") in FIG_US_SYMBOL and e.get("id") not in bilder:
            e["bild_urls"] = {"symbol": "/api/figur_bild?id=%s&art=symbol" % e["id"]}
            if not _FIG_SYM_CACHE and not _FIG_SYM_LOCK.locked():   # cut them in the background right away
                threading.Thread(target=lambda: _ignorieren(_original_symbol, 0), daemon=True).start()
        if e.get("id") in bilder:
            e["bild_urls"] = {a: "/api/figur_bild?id=%s&art=%s" % (e["id"], a) for a in bilder[e["id"]]}
    return {"plaetze": liste, "katalog": katalog, "quelle": quelle, "erster": FIG_ERSTER,
            "katalog_da": bool(kat), "bau_da": bool(_fig_werkzeug()),
            "katalog_laeuft": any(j["name"] == "figuren_katalog" and j["state"] == "läuft" for j in JOBS.values()),
            "spiel_da": os.path.isdir(os.path.join(ROOT, "extracted_us", "files"))}


# symbol part of each original character in the US select screen (TSGM group 0x9C50, parts 55-71; 11 = none)
FIG_US_SYMBOL = {0: 59, 1: 58, 2: 62, 3: 56, 4: 60, 5: 61, 6: 55, 7: 57, 8: 64, 9: 63, 10: 65,
                 12: 70, 13: 69, 14: 71, 15: 66, 16: 67}
_FIG_SYM_CACHE = {}
_FIG_SYM_LOCK = threading.Lock()                     # the page asks for all 16 at once: cut them only once


def _original_symbol(nr):
    """symbol of an original character, cut from the user's own game files by the character tool (computed step)"""
    with _FIG_SYM_LOCK:
        return _original_symbol_frei(nr)


def _original_symbol_frei(nr):
    if nr in _FIG_SYM_CACHE:
        return _FIG_SYM_CACHE[nr]
    werkzeug = _fig_werkzeug() or ""                                          # the character tool (analysis card)
    if nr not in FIG_US_SYMBOL or not os.path.isfile(os.path.join(werkzeug, "auswahl_bilder.py")):
        raise ValueError("Kein Vorschaubild.")
    import io
    if werkzeug not in sys.path:
        sys.path.insert(0, werkzeug)
    import auswahl_bilder as AB                             # noqa: E402 (the analysis card's tool)
    from PIL import Image
    teile = AB._us_teile()                                  # unpack the game file once, cut all 16 symbols
    bilder = os.path.join(ROOT, "figuren", "_gebaut", "bilder_us")     # computed by figuren_bau (catalogue job)
    if not os.path.isfile(os.path.join(bilder, "01_ce_icon.png")):
        bilder = AB.BILD                                    # analysis card's working copy
    atlas = Image.open(os.path.join(bilder, "01_ce_icon.png")).convert("RGBA")
    for n, t in FIG_US_SYMBOL.items():
        r, buf = teile[t], io.BytesIO()
        atlas.crop((round(r[0] * 256), round(r[1] * 128), round((r[0] + r[2]) * 256), round((r[1] + r[3]) * 128))).save(buf, "PNG")
        _FIG_SYM_CACHE[n] = buf.getvalue()
    return _FIG_SYM_CACHE[nr]


def _ignorieren(f, *a):
    try:
        f(*a)
    except Exception:                                # noqa: BLE001 (preview only; the image request reports it)
        pass


def figur_bild(fid, art):
    """derived preview image of a catalogue character (only shown locally)"""
    kpfad, kat = _figuren_katalog()
    for e in (kat or {}).get("plaetze", []):
        if e.get("id") == fid and art in (e.get("vorschau") or {}):
            basis = os.path.normcase(os.path.normpath(os.path.dirname(kpfad)))
            p = os.path.normpath(os.path.join(os.path.dirname(kpfad), e["vorschau"][art]))
            if os.path.normcase(p).startswith(basis + os.sep) and p.lower().endswith(".png") and os.path.isfile(p):
                return open(p, "rb").read()
    if art == "symbol":                              # originals without a catalogue picture (user 16.12.: icons missing)
        for e in (kat or {}).get("plaetze", []):
            if e.get("id") == fid and e.get("art") == "original":
                return _original_symbol(e.get("platz"))
    raise ValueError("Kein Vorschaubild.")


def _figuren_schreiben(liste):
    kpfad, kat = _figuren_katalog()
    if os.path.isfile(FIGUREN_PLAETZE):
        keep_version(FIGUREN_PLAETZE)
        kopf = json.load(open(FIGUREN_PLAETZE, encoding="utf-8"))
    else:
        kopf = {k: v for k, v in (kat or {}).items() if k != "plaetze"} or {"format": "figurenplaetze", "version": 1}
        os.makedirs(os.path.dirname(FIGUREN_PLAETZE), exist_ok=True)
    kopf.update({"format": "figurenplaetze", "version": 1, "plaetze_gesamt": FIG_ANZAHL,
                 "stand": time.strftime("%Y-%m-%d"), "geaendert_von": "BOOST"})
    kopf["plaetze"] = [{k: v for k, v in e.items() if k not in ("bild_urls", "fehlt")} for e in liste]   # "fehlt": display only
    tmp = FIGUREN_PLAETZE + ".tmp"
    json.dump(kopf, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, FIGUREN_PLAETZE)


def _figur_platz_nr(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError("Ungültiger Figurenplatz.")
    if not FIG_ERSTER <= n < FIG_ANZAHL:
        raise ValueError("Nur die Plätze %d–%d lassen sich belegen; 0–16 sind die Originalfiguren." % (FIG_ERSTER, FIG_ANZAHL - 1))
    return n


def figur_platz_setzen(b):
    """put a catalogue character on slot 17-31 (one slot per character: it moves), or free it (id empty)"""
    n = _figur_platz_nr(b.get("platz"))
    fid = (b.get("id") or "").strip()
    st = figuren_stand()
    liste = st["plaetze"]
    if b.get("von") is not None:                     # move an occupied slot; onto an occupied one = swap (edits stay)
        v = _figur_platz_nr(b.get("von"))
        if not liste[v].get("id"):
            raise ValueError("Platz %d ist frei." % v)
        liste[v], liste[n] = dict(liste[n], platz=v), dict(liste[v], platz=n)
        if not liste[v].get("id"):
            liste[v] = _figur_frei(v)
    elif fid:
        _, kat = _figuren_katalog()
        quelle = next((e for e in liste if e.get("id") == fid and e.get("art") not in ("original", "frei")), None) \
            or next((e for e in (kat or {}).get("plaetze", []) if e.get("id") == fid and e.get("art") not in ("original", "frei")), None)
        if not quelle:
            raise ValueError("Figur nicht gefunden: %s" % fid)
        for i, e in enumerate(liste):
            if i >= FIG_ERSTER and e.get("id") == fid:
                liste[i] = _figur_frei(i)
        neu = {k: v for k, v in quelle.items() if k != "bild_urls"}
        neu["platz"] = n
        liste[n] = neu
    else:
        liste[n] = _figur_frei(n)
    _figuren_schreiben(liste)
    return figuren_stand()


FIG_TYPEN = {"Speed": None, "Fly": None, "Power": None, "Super": 7}


def figur_aendern(b):
    """character card: name, type, values donor (0-16) of an occupied slot 17-31"""
    n = _figur_platz_nr(b.get("platz"))
    liste = figuren_stand()["plaetze"]
    e = liste[n]
    if not e.get("id"):
        raise ValueError("Platz %d ist frei." % n)
    if "name" in b:
        name = str(b["name"]).strip()
        if not name or len(name) > 24:
            raise ValueError("Name: 1 bis 24 Zeichen.")
        e["name"] = name
    if "typ" in b:
        if b["typ"] not in FIG_TYPEN:
            raise ValueError("Typ: Speed, Fly, Power oder Super.")
        sup = b["typ"] == "Super"                    # the build reads typ_fest (16.12.: Future's type unless set here)
        e["typ"], e["typ_bits"], e["super"] = b["typ"], FIG_TYPEN[b["typ"]], sup
        if sup:
            e.pop("typ_fest", None)
        else:
            e["typ_fest"] = b["typ"]
    if "werte_von" in b:
        try:
            w = int(b["werte_von"])
        except (TypeError, ValueError):
            w = -1
        if not 0 <= w < FIG_ERSTER:
            raise ValueError("Werte von: eine Originalfigur 0–16.")
        e["werte_von"] = w
    _figuren_schreiben(liste)
    return figuren_stand()


def set_slot(b):
    """put a track on a slot "<region>-<variant>" (variant 1..5; 1 / 2 replace the original stage in the menu,
    user 2026-12-06 "Auch ersetzen"), or free it (strecke empty; on 1 / 2 the original comes back)"""
    import re
    import zielplaetze
    platz = b.get("platz", "")
    m = re.fullmatch(r"([1-8])-([1-5])", platz)
    if not m:
        raise ValueError("Ungültiger Platz (Region 1-8, Platz 1-5).")
    track = (b.get("strecke") or "").strip()
    if track and not os.path.isfile(os.path.join(ROOT, "strecken", track, "route.json")):
        raise ValueError("Strecke nicht gefunden: %s" % track)
    st = kopie_stufe(track)
    if st and platz != stammplatz(st) and int(m.group(2)) <= 2:   # copy: its home slot or X/Y/Z (3-5) of any region (Weg 2 step 7)
        raise ValueError("„%s“ ist eine Kopie einer Originalstrecke und kann auf Platz %s (statt des Originals) oder auf einen Platz 3–5 "
                         "jeder Region. Platz 1 und 2 anderer Regionen gehören deren Originalen." % (track, stammplatz(st)))
    cfg = zielplaetze.load()
    if os.path.exists(zielplaetze.PATH):
        keep_version(zielplaetze.PATH)
    if track:
        name = (b.get("name") or "").strip() or collection_name(track)
        for k in [k for k, v in cfg["plaetze"].items() if v.get("strecke") == track]:
            del cfg["plaetze"][k]                                  # one slot per track: move it
        cfg["plaetze"][platz] = {"strecke": track, "name": name}
    else:
        cfg["plaetze"].pop(platz, None)
    cfg["sets"] = max([3] + [int(k.split("-")[1]) for k in cfg["plaetze"]])
    json.dump(cfg, open(zielplaetze.PATH, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return cfg


def collection_name(track):
    try:
        return json.load(open(os.path.join(ROOT, "strecken", track, "route.json"), encoding="utf-8")).get("name") or track
    except (OSError, ValueError):
        return track


# limits found in the game / our builds (see memory notes): layout objects, textures per stage slot
MAX_OBJECTS, MAX_TEXTURES = 520, 70
MAX_TRIS, MAX_TRIS_NAME = 76700, "Digital Dimension"     # whole map of the largest original (tools/weltenteile.ORIGINALE)


def check_track(d):
    """small check report: counts against the known limits"""
    res = {"warn": [], "info": []}
    try:
        lv = json.load(open(os.path.join(d, "level.json")))
        rt = json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))
    except Exception as e:
        res["warn"].append("Strecke nicht gebaut (%s)" % e.__class__.__name__)
        return res
    tris, mats = lv.get("triangles", 0), len(lv.get("materials", []))
    lst = lambda k: rt.get(k) if isinstance(rt.get(k), list) else []      # older routes: objects_auto is a switch
    objs = len(lst("objects")) + len(lst("objects_auto"))
    res["info"] = ["%d Dreiecke" % tris, "%d Materialien" % mats, "%d Objekte" % objs,
                   "%d Schienen" % len(lst("rails")), "%d Pfadfahrten" % len(lst("rides")),
                   "Abschnittsstrecke" if rt.get("abschnitte") else "Rundkurs"]
    if objs > MAX_OBJECTS and not rt.get("basis_original"):      # a copy of an original keeps the game's own list
        res["warn"].append("%d Objekte > %d (Spiel lädt nicht alle)" % (objs, MAX_OBJECTS))
    # 18.12. (1.0.1, laptop test: copies of the originals warned although they run): the limit is the largest
    # original stage (weltenteile.ORIGINALE, measured on the US disc); copies / originals never warn
    eigen = rt.get("basis_original") is None and rt.get("original") is None
    if eigen and tris > MAX_TRIS:
        res["warn"].append("%d Dreiecke - größtes Original: %d (%s) - Ladezeit/Speicher prüfen"
                           % (tris, MAX_TRIS, MAX_TRIS_NAME))
    if not rt.get("points"):
        res["warn"].append("keine Kurslinie")
    return res


def music():
    mp, tp = os.path.join(ROOT, "musik", "musik.json"), os.path.join(ROOT, "musik", "titel.json")
    if not os.path.exists(mp):                    # fresh project (laptop finding 8): the music editor saved nothing yet
        return {"leer": True}
    try:
        m = json.load(open(mp, encoding="utf-8"))["slots"]
        t = json.load(open(tp, encoding="utf-8")) if os.path.exists(tp) else {}
        missing = [k for k in m if int(k[:2]) <= 16 and (k not in t or not t[k][1])]
        return {"slots": len(m), "titled": sum(1 for k in m if k in t), "missing_game": missing}
    except Exception as e:                        # noqa: BLE001 - shown on the start page, without own paths
        return {"error": "Musikzuordnung nicht lesbar: " + ohne_eigene_pfade(str(e)),
                "error_en": "Music assignment not readable: " + ohne_eigene_pfade(str(e))}


def hd_stats():
    try:
        import hd_texturen
        tdir = hd_texturen.textures_dir()
    except BaseException:
        return {"ok": False}
    out = {"ok": True, "dir": tdir, "dir_anzeige": ohne_eigene_pfade(tdir), "packs": sorted(d for d in os.listdir(tdir) if os.path.isdir(os.path.join(tdir, d))) if os.path.isdir(tdir) else []}
    p = os.path.join(ROOT, "work", "hd_alles.json")
    if os.path.exists(p):
        r = json.load(open(p))
        out.update({k: r[k] for k in ("gesamt", "schon_hd", "ki", "ohne_hd")})
    return out


# ------------------------------------------------------------------ new track (wizard)
def new_track(b):
    """creates strecken/<slug>/route.json with a starter course and takes the slot <region>-3"""
    import math
    import re
    name = (b.get("name") or "").strip()
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("_") or "strecke"
    d = os.path.join(ROOT, "strecken", slug)
    if os.path.exists(d):
        raise ValueError("Es gibt schon eine Strecke mit diesem Ordnernamen (%s)." % slug)
    region = int(b.get("region") or 1)
    if not 1 <= region <= 8:
        raise ValueError("Region 1 bis 8.")
    sc = 7
    L = max(1200.0, min(12000.0, float(b.get("laenge") or 3000)))      # Riders units
    half = max(10.0, min(60.0, float(b.get("breite") or 30))) / 2
    base = 60.0
    form = b.get("form", "oval")
    pts = []
    if form == "acht":                          # figure eight, the crossing 100 units apart in height
        a = L / 6.1
        for i in range(32):
            t = 2 * math.pi * i / 32 + math.pi / 2           # start at the end of a loop, not on the crossing
            pts.append([a * math.sin(t), base + 50 + 50 * math.cos(t), a * math.sin(t) * math.cos(t) * 1.6])
    elif form == "abschnitt":                   # section track: long, winding, from A to B
        n = max(12, int(L / 250))
        for i in range(n):
            t = i / (n - 1)
            pts.append([L * 0.9 * t, base + 25 * math.sin(3 * math.pi * t), 260 * math.sin(4 * math.pi * t)])
    else:                                       # oval with gentle hills
        a = L / (2 * math.pi) * 1.25
        bb = a * 0.55
        for i in range(24):
            t = 2 * math.pi * i / 24
            pts.append([a * math.cos(t), base + 15 * math.sin(2 * t), bb * math.sin(t)])
    route = {"version": 1, "scale": sc, "units": "heroes", "name": name,
             "points": [{"p": [round(x * sc, 1), round((y + 2.0) * sc, 1), round(z * sc, 1)], "wl": half, "wr": half}   # widths: Riders units
                        for x, y, z in pts],
             "sections": [], "ramps": [], "rides": [], "rails": [], "objects": [], "models": [],
             "einstellungen": {"region": region, "untergrund": b.get("untergrund", "boden"), "himmel": b.get("himmel", "tag"),
                               "breite": half * 2}}
    if form == "abschnitt":
        route["abschnitte"] = True
    os.makedirs(d)
    json.dump(route, open(os.path.join(d, "route.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return slug, _platz_nehmen(slug, name, region)


def new_import_track(b):
    """track from an imported place with its own course line (tools/build_import.py): strecken/<slug>/
    import_quelle.json + slot <region>-3..5; the build job makes level and route"""
    import re
    name = (b.get("name") or "").strip()
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    spiel, ort = (b.get("spiel") or "").strip(), (b.get("ort") or "").strip()
    if not spiel or not ort or not os.path.isdir(os.path.join(ROOT, "strecken", "_" + spiel, ort)):
        raise ValueError("Bitte einen Ort aus der Bibliothek wählen.")
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("_") or "strecke"
    d = os.path.join(ROOT, "strecken", slug)
    if os.path.exists(d):
        raise ValueError("Es gibt schon eine Strecke mit diesem Ordnernamen (%s)." % slug)
    region = int(b.get("region") or 1)
    if not 1 <= region <= 8:
        raise ValueError("Region 1 bis 8.")
    os.makedirs(d)
    json.dump({"spiel": spiel, "ort": ort, "name": name, "region": region, "himmel": b.get("himmel", "tag")},
              open(os.path.join(d, "import_quelle.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return slug, _platz_nehmen(slug, name, region)


_KARTE_ORTE = []


def karte_modul():
    sys.path.insert(0, TOOLS)
    import karte_aus_spiel
    return karte_aus_spiel


def karte_orte(b):
    """'Neue Strecke -> Aus einem Spiel': every library place (tools/karte_aus_spiel.py), filtered by text"""
    if not _KARTE_ORTE:
        _KARTE_ORTE.extend(karte_modul().orte())
    such = [w for w in (b.get("suche") or "").lower().split() if w]
    out = [o for o in _KARTE_ORTE if all(w in o["name"].lower() for w in such)]
    out.sort(key=lambda o: -o["dreiecke"])
    return {"orte": out[:300], "gesamt": len(out)}


def new_spiel_track(b):
    """track on a game place with the author's waypoints: strecken/<slug>/spiel_quelle.json + verlauf.json,
    slot <region>-3..5; the build job (tools/karte_aus_spiel.py <slug>) makes level and route"""
    import re
    name = (b.get("name") or "").strip()
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    v = b.get("verlauf") or {}
    if not v.get("spiel") or not v.get("ort") or len(v.get("punkte") or []) < 3:
        raise ValueError("Bitte einen Ort wählen und mindestens 3 Wegpunkte setzen.")
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("_") or "strecke"
    if os.path.exists(os.path.join(ROOT, "strecken", slug)):
        raise ValueError("Es gibt schon eine Strecke mit diesem Ordnernamen (%s)." % slug)
    region = int(b.get("region") or 1)
    if not 1 <= region <= 8:
        raise ValueError("Region 1 bis 8.")
    v["himmel"] = b.get("himmel", v.get("himmel", "tag"))
    karte_modul().anlegen(v, name, slug, region)
    return slug, _platz_nehmen(slug, name, region)


def import_orte():
    """places of imported games that have course data (for "Neue Strecke → Aus der Bibliothek")"""
    sys.path.insert(0, TOOLS)
    import build_import
    namen = {}
    w = os.path.join(ROOT, "strecken", "weitere_spiele.json")
    if os.path.exists(w):
        namen = {k: v.get("name", k) for k, v in json.load(open(w, encoding="utf-8")).items()}
    import re

    def kurz(g):
        g = re.sub(r"^(race_)?(course|stage|map|data)[_/]", "", g, flags=re.I)
        return re.sub(r"_(course_model|course|model|map)$", "", g, flags=re.I) or g
    return [{"spiel": k, "ort": lv, "text": "%s · %s%s" % (namen.get(k, k), kurz(g), " (GC-Maß)" if lv.endswith("_gc") else ""),
             "dreiecke": n} for k, lv, g, _kf, n in build_import.liste()]


def _platz_nehmen(slug, name, region):
    zp = os.path.join(ROOT, "strecken", "zielplaetze.json")
    z = json.load(open(zp, encoding="utf-8")) if os.path.exists(zp) else {"sets": 3, "plaetze": {}}
    # first free slot of the region (3-5); all taken -> slot 3 is replaced (folder stays in the collection)
    platz = next(("%d-%d" % (region, v) for v in (3, 4, 5) if not z["plaetze"].get("%d-%d" % (region, v), {}).get("strecke")),
                 "%d-3" % region)
    z["sets"] = max(z.get("sets", 3), int(platz.split("-")[1]))
    if os.path.exists(zp):
        keep_version(zp)
    z["plaetze"][platz] = {"strecke": slug, "name": name}
    json.dump(z, open(zp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return platz


# ------------------------------------------------------------------ jobs
JOB_CMDS = {
    "build_us": ("ISO bauen (US)", PY + [os.path.join(TOOLS, "build_overclocked.py")]),
    "build_future": ("ISO bauen (Future)", PY + [os.path.join(TOOLS, "build_overclocked.py"), "--future"]),
    "hd_alles": ("Alle Texturen in HD", PY + [os.path.join(TOOLS, "hd_alles.py")]),
    "minimap": ("Minikarten erzeugen", PY + [os.path.join(TOOLS, "minimap.py")]),
    "hd_texturen": ("HD-Streckenbilder", PY + [os.path.join(TOOLS, "hd_texturen.py")]),
    "schnell_us": ("Schnellwechsel (US)", PY + [os.path.join(TOOLS, "build_overclocked.py"), "--schnell"]),
    "schnell_future": ("Schnellwechsel (Future)", PY + [os.path.join(TOOLS, "build_overclocked.py"), "--future", "--schnell"]),
}


def track_key(track):
    """(script, key) of the tracks made by a script that builds several tracks (tools/build_mkdd.py,
    tools/build_set2.py: entry '"<key>": {... "ordner": "<track>"' in its track table), else None"""
    import re
    for f in ("build_mkdd.py", "build_set2.py", "build_set3.py"):
        p = os.path.join(TOOLS, f)
        if not os.path.exists(p):
            continue
        # the entry may run over several lines (build_set3.py): up to the next entry of the table
        m = re.search(r'^\s*"(\w+)": \{(?:(?!^\s*"\w+": \{).)*?"ordner": "%s"' % re.escape(track),
                      open(p, encoding="utf-8").read(), re.M | re.S)
        if m:
            return p, m.group(1)
    return None


def track_script(track):
    """build script of a track folder: tools/build_*.py with NAME = "<folder without _bau>";
    tracks made with BOOST (route.json has "einstellungen") use the general tools/strecke_bauen.py"""
    import re
    if kopie_stufe(track):                                         # copy of an original: build_overclocked builds it
        return None
    if track and os.path.exists(os.path.join(ROOT, "strecken", track, "import_quelle.json")):
        return os.path.join(TOOLS, "build_import.py")              # track from an imported place
    if track and os.path.exists(os.path.join(ROOT, "strecken", track, "spiel_quelle.json")):
        return os.path.join(TOOLS, "karte_aus_spiel.py")           # track on a game place, own waypoints
    try:
        if "einstellungen" in json.load(open(os.path.join(ROOT, "strecken", track, "route.json"), encoding="utf-8")):
            return os.path.join(TOOLS, "strecke_bauen.py")
    except (OSError, ValueError):
        pass
    if track_key(track):
        return track_key(track)[0]
    want = track[:-4] if track.endswith("_bau") else track
    for f in sorted(os.listdir(TOOLS)):
        if f.startswith("build_") and f.endswith(".py") and f != "build_overclocked.py":
            m = re.search(r'^NAME = "([^"]+)"', open(os.path.join(TOOLS, f), encoding="utf-8").read(), re.M)
            if m and m.group(1) == want:
                return os.path.join(TOOLS, f)
    return None


_HIMMEL_CACHE = {}


def latten_bild(strecke, textur):
    """rail fence preview for the Strecken-Editor (route zaun_rand "latten_aus", 14.12.): the picture
    tools/export_seaside.latten_bild computes from a wood texture in the track's own tex/ -> PNG bytes"""
    import io
    import re as _re
    if not _re.fullmatch(r"[\w.\- ]+", strecke or "") or not _re.fullmatch(r"[\w.\- ]+", textur or ""):
        raise ValueError("Name ungültig")
    sys.path.insert(0, TOOLS)
    import export_seaside
    im = export_seaside.latten_bild(os.path.join(ROOT, "strecken", strecke, "tex", textur + ".png"))
    if im is None:
        raise ValueError("Textur fehlt")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def himmel_bild(stufe, stimmung=""):
    """sky panorama of original stage 1-16 (group 0x82, file 1) as PNG bytes, with the mood of route "sky"
    (abend / nacht / sturm / daten) - the same picture tools/sky_png.py writes as sky.png, but in memory and
    without recording a build step (sky_png.sky_png is a recipe step). Stages 3 and 11 have no sky."""
    import io
    stimmung = stimmung if stimmung in ("abend", "nacht", "sturm", "daten") else ""
    if not 1 <= stufe <= 16:
        raise ValueError("Stufe 1-16")
    key = (stufe, stimmung)
    if key not in _HIMMEL_CACHE:
        sys.path.insert(0, TOOLS)
        import struct
        import gctex
        import paths
        d = os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files")
        groups, _c = paths.load_stage(os.path.join(d, str(stufe)))
        g = next((g for g in groups if g["id"] == 0x82), None)
        if not g or len(g["files"]) < 2:
            raise ValueError("Stufe %d hat keinen Himmel" % stufe)
        tex = g["files"][1]
        if stimmung:
            import export_seaside
            tex = {"abend": export_seaside.evening_sky, "nacht": export_seaside.night_sky,
                   "sturm": export_seaside.storm_sky, "daten": export_seaside.data_sky}[stimmung](tex)
        o = tex.find(b"GVRT")
        if o < 0:
            raise ValueError("Himmelstextur nicht lesbar")
        _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", tex, o + 8)
        buf = io.BytesIO()
        gctex.decode(fmt, w, h, tex[o + 16:]).convert("RGB").save(buf, "PNG")
        _HIMMEL_CACHE[key] = buf.getvalue()
    return _HIMMEL_CACHE[key]


def ohne_eigene_pfade(text):
    """job logs are shown in BOOST and the editors (and end up in screenshots / videos): the project folder
    becomes "<Projekt>", the user's home folder "~" - no drive letters or user names of the person working"""
    import re
    text = re.sub(r"[\\/]tools[\\/]\.\.(?=[\\/])", "", text)
    for ordner, ersatz in ((ROOT, "<Projekt>"), (os.path.expanduser("~"), "~")):
        for form in {ordner, ordner.replace("\\", "/"), ordner.replace("\\", "\\\\")}:   # also repr() form with doubled backslashes
            text = re.sub(re.escape(form), lambda _m, e=ersatz: e, text, flags=re.I)
    return text


# ---- job logs as files (laptop test 13.12.: BOOST was gone after the ISO build and nothing was left to read)
AUFTRAEGE_BEHALTEN = 20


def auftrag_ordner():
    """%LOCALAPPDATA%\\BOOST\\auftraege - outside the project; the test BOOSTs of the sessions use their own folder"""
    basis = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(basis, "BOOST", "auftraege_test" if TESTMODUS else "auftraege")


def _zeit(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""


def auftrag_speichern(j):
    """write the job's log file (start, every 30 s, end); keeps the newest AUFTRAEGE_BEHALTEN files"""
    if j.get("alt"):
        return
    try:
        d = auftrag_ordner()
        os.makedirs(d, exist_ok=True)
        if "datei" not in j:
            j["datei"] = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(j["start"])) + "_" + \
                re.sub(r"[^A-Za-z0-9_-]", "_", j["name"])[:40] + "_" + j["id"] + ".log"
        kopf = {"auftrag": j["name"], "titel": ohne_eigene_pfade(j["title"]), "zustand": j["state"],
                "start": _zeit(j["start"]), "ende": _zeit(j.get("end")), "start_s": j["start"], "ende_s": j.get("end")}
        text = "# BOOST " + json.dumps(kopf, ensure_ascii=False) + "\n" + "\n".join(j["log"]) + "\n"
        tmp = os.path.join(d, j["datei"] + ".tmp")
        open(tmp, "w", encoding="utf-8").write(text)
        os.replace(tmp, os.path.join(d, j["datei"]))
        alte = sorted(f for f in os.listdir(d) if f.endswith(".log"))
        for f in alte[:-AUFTRAEGE_BEHALTEN]:
            os.remove(os.path.join(d, f))
    except Exception as e:                             # noqa: BLE001 - a log file must never stop a job
        print("Auftragsprotokoll nicht gespeichert:", e, flush=True)


def alte_auftraege_laden():
    """jobs of earlier BOOST runs -> the job list (done / cancelled / error; one that was still running = interrupted)"""
    try:
        d = auftrag_ordner()
        dateien = sorted(f for f in os.listdir(d) if f.endswith(".log"))[-AUFTRAEGE_BEHALTEN:]
    except OSError:
        return
    for i, f in enumerate(dateien):
        try:
            zeilen = open(os.path.join(d, f), encoding="utf-8").read().split("\n")
            kopf = json.loads(zeilen[0][len("# BOOST "):])
            st = kopf.get("zustand") or "?"
            if st == "läuft":
                st = "unterbrochen"                        # BOOST ended while it ran
            JOBS["alt%d" % (i + 1)] = {"id": "alt%d" % (i + 1), "name": kopf.get("auftrag", ""), "title": kopf.get("titel", f),
                                       "state": st, "log": [z for z in zeilen[1:] if z][-400:], "alt": True, "datei": f,
                                       "start": kopf.get("start_s") or 0,   # interrupted: last save of its file
                                       "end": kopf.get("ende_s") or os.path.getmtime(os.path.join(d, f)),
                                       "letzt": kopf.get("ende_s") or 0, "cpu": None}
        except (OSError, ValueError, IndexError):
            continue


def start_job(name, cmd=None, title=None):
    with LOCK:
        builds = ("build_us", "build_future", "schnell_us", "schnell_future")     # share work/: one at a time
        if any(j["state"] == "läuft" and (j["name"] == name or (name in builds and j["name"] in builds)) for j in JOBS.values()):
            return None
        jid = "%d" % (sum(1 for j in JOBS.values() if not j.get("alt")) + 1)
        title, cmd = (title, cmd) if cmd else JOB_CMDS[name]
        if name in builds and load_config().get("hd_texturen"):     # box "HD-Texturen für Dolphin erzeugen" (13.12.)
            cmd, title = cmd + ["--hd"], title + " + HD"
        JOBS[jid] = {"id": jid, "name": name, "title": title, "state": "läuft", "log": [], "start": time.time(),
                     "letzt": time.time(), "cpu": None}

    def run():
        j = JOBS[jid]
        auftrag_speichern(j)
        gespeichert = time.time()
        try:
            env = werkzeuge.env(load_config(), dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"))
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                 text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)
            PROCS[jid] = p
            for line in p.stdout:
                j["letzt"] = time.time()                       # sign of life for the job list (laptop finding 6)
                j["log"].append(ohne_eigene_pfade(line.rstrip()))
                del j["log"][:-400]
                if time.time() - gespeichert > 30:
                    auftrag_speichern(j)
                    gespeichert = time.time()
            rc = p.wait()
            if j["state"] == "läuft":                          # not aborted meanwhile
                j["state"] = "fertig" if rc == 0 else "Fehler (%d)" % rc
        except Exception as e:
            j["log"].append(ohne_eigene_pfade(str(e)))
            j["state"] = "Fehler"
        j["end"] = time.time()
        auftrag_speichern(j)
    threading.Thread(target=run, daemon=True).start()
    return jid


def werkzeuge_fuer(name, b):
    """external tools a job needs before it starts (EINE-DATEI.md 4a): missing -> a message instead of a crash"""
    if name in ("schnellstart", "cpu_testlauf", "testfahrt"):
        return ["dolphin"]
    # ffmpeg is not needed (since 14.12. no longer in werkzeuge.py): TITLE_G.SFD stays the original, the other videos are
    # black placeholders from tools/sfd_schwarz.m1v; the ISO build was confirmed without ffmpeg on PATH (13.12.)
    # Node.js is no longer needed since 12.12.: export_seaside computes the ramp rides in Python (rampen_zu_fahrten)
    return []


def werkzeug_fehler(namen):
    """-> error dict for send_json, or None when every tool is there"""
    f = werkzeuge.fehlen(namen, load_config())
    if not f:
        return None
    return {"error": " ".join(x["meldung"] for x in f), "error_en": " ".join(x["meldung_en"] for x in f),
            "werkzeug": f[0]["werkzeug"], "werkzeuge": [x["werkzeug"] for x in f]}


def dolphin_running():
    """the quick swap rewrites files Dolphin has open: only while it is closed (user rule)"""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dolphin.exe", "/NH"], capture_output=True, text=True,
                             encoding="oem", errors="replace",   # 18.12.: German tasklist says "ausgeführt" in OEM - UTF-8 mode broke the read
                             creationflags=0x08000000, timeout=10).stdout
        return "dolphin.exe" in out.lower()
    except Exception:
        return False


def start_testfahrt(track=""):
    """recorder job (one at a time; an older one keeps running and is reused)"""
    for j in JOBS.values():
        if j["name"] == "testfahrt" and j["state"] == "läuft":
            return j["id"]
    stop = os.path.join(ROOT, "work", "testfahrt.stop")
    if os.path.exists(stop):
        os.remove(stop)
    cmd = PY + [os.path.join(TOOLS, "testfahrt.py")] + (["--strecke", track] if track else [])
    return start_job("testfahrt", cmd, "Testfahrt aufzeichnen" + (": " + track if track else ""))


# ------------------------------------------------------------------ opening things
def open_app(url):
    cfg = load_config()
    full = "http://127.0.0.1:%d/%s" % (PORT, url.lstrip("/"))
    if cfg.get("edge"):
        subprocess.Popen([cfg["edge"], "--app=" + full, "--window-size=1600,950"])
    else:
        webbrowser.open(full)


def redump_status():
    """the Redump disc list is not shipped (user 13.12.): loaded by the user -> tools/gc_redump.json"""
    p = os.path.join(TOOLS, "gc_redump.json")
    if not os.path.exists(p):
        return {"da": False}
    try:
        st = os.stat(p)
        if REDUMP_CACHE.get("k") != (st.st_size, st.st_mtime):
            d = json.load(open(p, encoding="utf-8"))
            REDUMP_CACHE.update(k=(st.st_size, st.st_mtime), v={"da": True, "eintraege": len(d.get("iso", {})), "quelle": d.get("quelle", "")})
        return REDUMP_CACHE["v"]
    except (OSError, ValueError):
        return {"da": False, "kaputt": True}


REDUMP_CACHE = {}


def platz_info(info, strecke):
    """menu slot of a recipe at the receiver (user 13.12.): free -> it lands there, taken -> assign it yourself"""
    if not info or not info.get("platz"):
        return None
    sys.path.insert(0, TOOLS)
    import zielplaetze
    e = zielplaetze.load()["plaetze"].get(info["platz"], {})
    belegt = e.get("strecke") if e.get("strecke") and e.get("strecke") != strecke else None
    selbe = (e.get("name") or strecke) if e.get("strecke") == strecke else None   # taken unless "replace" is chosen
    return {"platz": info["platz"], "belegt": (e.get("name") or belegt) if belegt else None, "selbe": selbe}


# file dialogs: native with the browser window as owner (boost/dialoge.py, Befund 7 laptop test 14.12. - the tkinter
# ones opened behind Edge in the taskbar group of the small start window)
def choose_models():
    import dialoge
    return dialoge.dateien("3D-Modelle importieren (OBJ, glTF, GLB, FBX)",
                           [("3D-Modelle", "*.obj *.gltf *.glb *.fbx"), ("Alle Dateien", "*.*")])


def choose_file():
    import dialoge
    return dialoge.datei("ROM wählen (Sonic Riders US oder Future)", [("GameCube-Abbild", "*.iso *.gcm"), ("Alle Dateien", "*.*")])


def choose_game(art):
    """another game for the library: a disc image / ROM (GameCube, Wii, 3DS, N64), the Sonic X Shadow
    Generations folder or a Wii U game folder"""
    import dialoge
    if art == "ordner":
        p = dialoge.ordner("PC-Spielordner wählen: Sonic X Shadow Generations (SONIC_X_SHADOW_GENERATIONS) "
                           "oder Persona 5 Royal (mit P5R.exe)")
    elif art == "wiiu":
        p = dialoge.ordner("Wii-U-Spielordner wählen (entschlüsselt, mit code, content, meta)")
    else:                                            # several at once (user 18.12.): list of files
        p = dialoge.dateien("Disc-Abbilder oder ROMs wählen – mehrere mit Strg/Umschalt (GameCube, Wii, 3DS; "
                            "Ocarina of Time, Majora's Mask - N64)",
                            [("Abbild / ROM", "*.iso *.gcm *.wbfs *.rvz *.wia *.3ds *.cci *.cxi *.z64 *.n64 *.v64"),
                             ("GameCube / Wii", "*.iso *.gcm *.wbfs *.rvz *.wia"),
                             ("3DS (entschlüsselt)", "*.3ds *.cci *.cxi"),
                             ("N64-ROM", "*.z64 *.n64 *.v64"),
                             ("Alle Dateien", "*.*")])
    return p


def spiele_mehrere_starten(pfade):
    """several disc images / ROMs as one job "spiel_mehrere" (tools/spiele.py mehrere). Recognition happens here so the
    answer can name every game; unknown files, Sonic Riders and games already read go into the list with a reason
    and the job reports them in its summary. Returns (json, status) for send_json."""
    import spiele
    schon_da = spiele.status()
    liste, namen = [], []
    for p in dict.fromkeys(pfade):                       # same file twice -> once
        e = {"pfad": p, "key": None, "fehler": None, "schon": False}
        try:
            key = spiele.erkennen(p)
            e["key"] = key
            if key == "riders":
                e["fehler"] = ("Sonic Riders bitte oben über „ROM wählen“ und „US-ROM umwandeln“ einlesen / "
                               "please read Sonic Riders via “Choose ROM” and “Convert US ROM” at the top")
            else:
                e["schon"] = bool(schon_da.get(key))
                namen.append(spiele.beschreibung(key))
        except (ValueError, OSError) as x:
            e["fehler"] = "nicht erkannt / not recognised: %s" % "".join(c if c.isprintable() else "?" for c in str(x))
        if e["key"] and not e["fehler"]:
            try:                                         # songs into the music editor's library, Mario source
                sys.path.insert(0, TOOLS)
                import musik_spiele
                musik_spiele.merken(p)
            except (OSError, ValueError) as x:
                print("Musik merken:", x, flush=True)
            _rom_dd_merken(p)
        liste.append(e)
    os.makedirs(os.path.join(ROOT, "work"), exist_ok=True)
    lf = os.path.join(ROOT, "work", "_spiele_liste_%d.json" % int(time.time() * 1000))
    with open(lf, "w", encoding="utf-8") as fh:
        json.dump(liste, fh, ensure_ascii=False)
    jid = start_job("spiel_mehrere", PY + [os.path.join(TOOLS, "spiele.py"), "mehrere", lf],
                    "Spiele einlesen: %d Dateien" % len(liste))
    if not jid:
        os.remove(lf)
        return {"error": "läuft bereits", "error_en": "already running"}, 200
    neu = sum(1 for e in liste if not e["fehler"] and not e["schon"])
    return {"id": jid, "text": "%d Dateien (%d neu)" % (len(liste), neu),
            "text_en": "%d files (%d new)" % (len(liste), neu),
            "liste": [{"datei": os.path.basename(e["pfad"]),
                       "spiel": spiele.beschreibung(e["key"]) if e["key"] and e["key"] in spiele.SPIELE else None,
                       "schon": e["schon"], "fehler": e["fehler"]} for e in liste]}, 200


def _rom_dd_merken(p):
    """Double Dash read in as a library game -> also the source of the new character Mario (config rom_dd),
    unless another existing Double Dash disc is set already. Only plain GameCube images (the figure tool reads the FST)."""
    try:
        if not p.lower().endswith((".iso", ".gcm")) or rom_info(p).get("kind") != "dd":
            return
        cfg = load_config()
        if cfg.get("rom_dd") and os.path.exists(cfg["rom_dd"]):
            return
        cfg["rom_dd"] = p
        save_config(cfg)
    except OSError as e:
        print("rom_dd:", e, flush=True)


def games_status(en=False):
    import spiele
    st = spiele.status()
    return [{"spiel": k, "text": spiele.beschreibung(k, en), "ordner": st[k], "fest": k in spiele.FEST,
             "hinweis": s.get("hinweis_en" if en else "hinweis", "")} for k, s in spiele.SPIELE.items()]


# ------------------------------------------------------------------ file access for the editors
# (boost/ui/boostfs.js): everything below the project folder may be read; writing / deleting only
# in WRITABLE. Before a file is overwritten or deleted, its old version goes to <folder>/.versionen
# (the last KEEP_VERSIONS per file).
WRITABLE = ("strecken", "musik")
KEEP_VERSIONS = 30


def fs_path(rel, write=False):
    rel = (rel or "").replace("\\", "/").strip("/")
    full = os.path.normpath(os.path.join(ROOT, *rel.split("/"))) if rel else ROOT
    if os.path.commonpath([ROOT, full]) != os.path.normpath(ROOT):
        raise PermissionError("außerhalb des Projekts")
    if write and (not rel or rel.split("/")[0] not in WRITABLE or "/." in "/" + rel):
        raise PermissionError("hier darf nicht geschrieben werden: " + rel)
    return full


def keep_version(full):
    if not os.path.isfile(full):
        return
    import shutil
    vdir = os.path.join(os.path.dirname(full), ".versionen")
    os.makedirs(vdir, exist_ok=True)
    name = os.path.basename(full)
    shutil.copy2(full, os.path.join(vdir, time.strftime("%Y%m%d-%H%M%S_") + name))
    old = sorted(f for f in os.listdir(vdir) if f[16:] == name)
    for f in old[:-KEEP_VERSIONS]:
        os.remove(os.path.join(vdir, f))


# favourites and nicknames of library models (user 2026-12-11): own file strecken/modell_namen.json,
# key = "<archive path>|<original model name>" (the same id the editor / recipes use); the library
# files, bibliothek_viewer.json and recipes stay untouched. The server merges each change into the
# file, so viewer and editor open at the same time don't overwrite each other.
MUSIK_LOCK = threading.Lock()
MODELLNAMEN_LOCK = threading.Lock()
BEGRENZUNG_LOCK = threading.Lock()                   # /api/begrenzung: begrenzung.kanten() switches export_seaside globals


def modellnamen_setzen(b):
    key = str(b.get("key") or "").strip()
    if not key or "|" not in key or len(key) > 400:
        return {"error": "Kennung fehlt"}
    full = fs_path("strecken/modell_namen.json", write=True)
    with MODELLNAMEN_LOCK:
        try:
            data = json.load(open(full, encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        e = dict(data.get(key) or {})
        if "fav" in b:
            e["fav"] = bool(b["fav"])
        if "name" in b:
            e["name"] = str(b["name"] or "").strip()[:80]
        e = {k: v for k, v in e.items() if v}          # empty entries go away
        if e:
            data[key] = e
        else:
            data.pop(key, None)
        keep_version(full)
        tmp = full + ".boost_tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, full)
    return {"ok": True, "namen": data}


def protokoll(entries):
    d = os.path.join(ROOT, "work", "protokoll")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, time.strftime("%Y-%m-%d") + ".jsonl"), "a", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + chr(10))


# ------------------------------------------------------------------ server
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    # the editors live in boost/editoren but keep their old addresses (/Strecken-Editor.html ...),
    # so their relative paths (strecken/, musik/, tools/) still point into the project folder
    EDITOREN = ("Strecken-Editor.html", "Musik-Editor.html", "Baukasten.html", "Bibliothek-Viewer.html", "Karte-aus-Spiel.html")

    def translate_path(self, path):
        name = unquote(path.split("?", 1)[0].split("#", 1)[0]).lstrip("/")
        if name in self.EDITOREN:
            return os.path.join(HERE, "editoren", name)
        return super().translate_path(path)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, obj, code=200):
        if isinstance(obj, dict):                 # laptop finding 8: no raw paths with the user name in messages
            for k in ("error", "error_en"):
                if isinstance(obj.get(k), str):
                    obj[k] = ohne_eigene_pfade(obj[k])
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    # ---- game music (user 2026-12-12: import a whole game soundtrack into the song library)
    # tools/musik_spiele.py lists GameCube / Wii / 3DS / Wii U games with streamed music and reads
    # single files out of them. The editor decodes (tools/musik_formate.js) and converts.
    # Games read in via "Disc-Abbild / ROM einlesen" are remembered (musik_abbilder); the editor puts
    # their songs into the song library as references (converted only when used on a slot).
    def musik_get(self, u):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import musik_spiele
        q = parse_qs(u.query)
        with MUSIK_LOCK:                                   # one reader at a time (cache file, DolphinTool)
            return self._musik_get(u, q, musik_spiele)

    def _musik_get(self, u, q, musik_spiele):
        try:
            if u.path == "/api/musik/spiele":
                ordner = musik_spiele.ordner_standard()
                return self.send_json({"spiele": musik_spiele.spiele(ordner), "ordner": ordner})
            if u.path == "/api/musik/finden":                           # recipe music (B4): the receiver's own disc
                v = {"id": q.get("id", [""])[0], "datei": q.get("datei", [""])[0]}
                g = q.get("groesse", [""])[0]
                if g.isdigit():
                    v["groesse"] = int(g)
                pf, anders = musik_spiele.finden_info(v) if v["id"] and v["datei"] else (None, None)
                ids = {v["id"], (anders or "").rstrip("~")}       # other region (17.12.): its ID counts as read in too
                eingelesen = False
                if pf:                                   # read into the library (disc ID of a known game) or remembered
                    import spiele as spiele_mod
                    st = spiele_mod.status()
                    eingelesen = any(st.get(k) for k, x in spiele_mod.SPIELE.items() if ids & set(x.get("ids", []))) or \
                        os.path.normcase(os.path.normpath(pf)) in {os.path.normcase(os.path.normpath(x)) for x in musik_spiele.abbilder_gemerkt()}
                return self.send_json({"pfad": pf, "eingelesen": eingelesen,     # False = only found in the ROM folder
                                       "andere_region": (anders or "").rstrip("~") or None, "andere_groesse": bool(anders and anders.endswith("~"))})
            pfad = q.get("pfad", [""])[0]
            if pfad not in {x["pfad"] for x in musik_spiele.spiele()}:          # only images of the list
                return self.send_json({"error": "Abbild nicht in der Liste"}, 404)
            if u.path == "/api/musik/dateien":
                return self.send_json({"dateien": musik_spiele.dateien(pfad)})
            if u.path == "/api/musik/datei":
                data = musik_spiele.lesen(pfad, q.get("datei", [""])[0])
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        except (FileNotFoundError, OSError, ValueError) as e:
            return self.send_json({"error": str(e)}, 404)
        return self.send_json({"error": "unbekannt"}, 404)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/lizenzen":                               # link "Lizenzen": MIT licence + third-party notices
            teile = []
            for name, rel in (("LICENSE", "LICENSE.txt"), ("THIRD-PARTY-NOTICES.md", "THIRD-PARTY-NOTICES.md")):
                for p in (os.path.join(HERE, "lizenzen", rel), os.path.join(ROOT, "work", "veroeffentlichung", "repo", name)):
                    if os.path.isfile(p):                           # exe: boost/lizenzen; developer project: repo texts
                        teile.append(open(p, encoding="utf-8").read())
                        break
            text = ("\n\n" + "=" * 78 + "\n\n").join(teile) or "Lizenztexte nicht gefunden / licence texts not found"
            body = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path in ("/", "/boost", "/boost/"):
            self.send_response(302)
            self.send_header("Location", "/boost/ui/index.html")
            self.end_headers()
            return
        if u.path == "/api/cpu_testlauf":                           # part 2: summary of the last CPU test run
            f = os.path.join(ROOT, "work", "cpu_testlauf", "letzter.json")
            try:
                d = json.load(open(f, encoding="utf-8"))
            except Exception:
                d = None
            laeuft = any(j["name"] == "cpu_testlauf" and j["state"] == "läuft" for j in JOBS.values())
            return self.send_json({"ergebnis": d, "laeuft": laeuft})
        if u.path.startswith("/api/musik/"):                         # game music for the music editor's library
            return self.musik_get(u)
        if u.path == "/api/beendet":                                # every page asks each second: close yourself (24.12.)
            return self.send_json({"beendet": BEENDEN[0] is not None})
        if u.path == "/api/offen":                                  # main window: may it close without asking?
            with LOCK:
                busy = [j["title"] if "title" in j else j["name"] for j in JOBS.values() if j["state"] == "läuft"]
                # open editors: the main window asks before closing (user 2026-12-09 "Nachfragen beim Schließen") -
                # closing it ends BOOST and an open editor could no longer load or save
                editoren = sum(1 for k in PAGES if k not in HAUPT_IDS)
                return self.send_json({"auftraege": busy, "ungespeichert": sum(1 for v in DIRTY.values() if v),
                                       "editoren": editoren, "code": CODE_STAND})
        if u.path == "/api/rampen_alt":                             # old ramp triangles the export drops (editor hides them too)
            name = os.path.basename(parse_qs(u.query).get("strecke", [""])[0])
            src = os.path.join(ROOT, "strecken", name)
            if not name or not os.path.isfile(os.path.join(src, "level.bin")):
                return self.send_json({"dreiecke": []})
            try:
                import export_seaside
                return self.send_json({"dreiecke": export_seaside.alte_rampen(src)})
            except Exception as e:
                return self.send_json({"dreiecke": [], "error": str(e)})
        if u.path == "/api/figuren":                                # tab "Charaktere" (16.12.): slots 0-31 + catalogue
            try:
                figuren_katalog_bauen()                                # fresh project: compute the catalogue once (job)
                return self.send_json(figuren_stand())
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": "Figurenplätze: %s" % e}, 500)
        if u.path == "/api/figur_bild":                             # derived preview of a character: shown locally only
            q = parse_qs(u.query)
            try:
                body = figur_bild(q.get("id", [""])[0], q.get("art", [""])[0])
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": str(e)}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/latten_bild":                            # fence picker of the Strecken-Editor (14.12.): preview only
            q = parse_qs(u.query)
            try:
                body = latten_bild(q.get("strecke", [""])[0], q.get("textur", [""])[0])
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": ohne_eigene_pfade("Lattenzaun: %s" % e)}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/himmel_bild":                            # sky picker of the Strecken-Editor (user 14.12.): preview only
            q = parse_qs(u.query)
            try:
                body = himmel_bild(int(q.get("stufe", ["0"])[0]), q.get("stimmung", [""])[0])
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": ohne_eigene_pfade("Himmelsbild: %s" % e)}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=3600")
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/baukasten/teil":                         # pieces the web kit cannot read itself (user 13.12.: Toxic black)
            q = parse_qs(u.query)
            name, pid = os.path.basename(q.get("strecke", [""])[0]), q.get("id", [""])[0]
            try:
                plan = json.load(open(os.path.join(ROOT, "strecken", name, "bauplan.json"), encoding="utf-8"))
                pc = plan["pieces"][pid]
                if pc.get("kind") not in ("raw", "model"):
                    raise KeyError(pid)
                import struct
                import numpy as np
                import baukasten
                lib = os.path.join(ROOT, "strecken")
                mats, draws, P, UV, C, k = [], [], [], [], [], 0
                for tex, png, pos, uv, col in baukasten.piece_parts(pc):
                    n = len(pos)
                    url = os.path.relpath(png, lib).replace(os.sep, "/") if png and os.path.isfile(png) else None
                    mats.append({"tex": tex, "url": url})
                    draws.append({"first": k, "count": n, "mat": len(mats) - 1})
                    P.append(np.asarray(pos, "<f4").reshape(-1)); UV.append(np.asarray(uv, "<f4").reshape(-1)); C.append(np.asarray(col, "u1").reshape(-1))
                    k += n
                kopf = json.dumps({"n": k, "mats": mats, "draws": draws}).encode("utf-8")
                kopf += b" " * (-len(kopf) % 4)                     # float arrays after it stay 4-byte aligned
                cat = lambda xs, t: np.concatenate(xs).astype(t).tobytes() if xs else b""
                body = struct.pack("<I", len(kopf)) + kopf + cat(P, "<f4") + cat(UV, "<f4") + cat(C, "u1")
            except Exception as e:
                return self.send_json({"error": ohne_eigene_pfade("Bauteil %s: %s" % (pid, e))}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/spiele":
            return self.send_json({"spiele": games_status(parse_qs(u.query).get("lang", ["de"])[0] == "en")})
        if u.path == "/api/status":
            cfg = load_config()
            return self.send_json({
                "project": ROOT, "version": VERSION, "config": cfg, "cloud": CLOUD,
                "code_alt": os.environ.get("BOOST_CODE_ALT") or None,   # exe_entry.py: unpacked code older than the exe (1.0.1)
                "roms": {k: rom_info(cfg.get(k)) for k in ("rom_us", "rom_future", "rom_dd", "out_us", "out_future")},
                "werkzeuge": werkzeuge.status(cfg),
                "slots": slots(), "music": music(), "hd": hd_stats(), "redump": redump_status(),
                "schnell": schnell_stand(),
                "jobs": [{k: v for k, v in j.items() if k != "log"} for j in JOBS.values()],
            })
        if u.path in ("/api/fs/list", "/api/fs/stat"):
            try:
                full = fs_path(parse_qs(u.query).get("p", [""])[0])
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            if u.path.endswith("stat"):
                return self.send_json({"exists": os.path.exists(full), "kind": "directory" if os.path.isdir(full) else "file"})
            if not os.path.isdir(full):
                return self.send_json({"error": "kein Ordner"}, 404)
            out = []
            for f in sorted(os.listdir(full)):
                if f.startswith(".") or f == "__pycache__":
                    continue
                fp = os.path.join(full, f)
                out.append({"name": f, "kind": "directory" if os.path.isdir(fp) else "file"})
            return self.send_json(out)
        if u.path == "/api/sammlung":
            return self.send_json(collection())
        if u.path == "/api/bauanleitung/status":                  # can this track be saved as a recipe? (no test build)
            import bauanleitung
            st = bauanleitung.status(parse_qs(u.query).get("track", [""])[0])
            return self.send_json({k: v for k, v in st.items() if k != "bauweg"})
        if u.path == "/api/job":
            j = JOBS.get(parse_qs(u.query).get("id", [""])[0])
            return self.send_json(j or {"state": "unbekannt", "log": []})
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/fs/"):                           # raw bodies: not JSON
            try:
                full = fs_path(parse_qs(u.query).get("p", [""])[0], write=True)
                n = int(self.headers.get("Content-Length") or 0)
                if u.path == "/api/fs/write":
                    data = self.rfile.read(n)
                    os.makedirs(os.path.dirname(full), exist_ok=True)
                    keep_version(full)
                    tmp = full + ".boost_tmp"
                    open(tmp, "wb").write(data)
                    os.replace(tmp, full)
                elif u.path == "/api/fs/mkdir":
                    os.makedirs(full, exist_ok=True)
                elif u.path == "/api/fs/delete":
                    if os.path.isfile(full):
                        keep_version(full)
                        os.remove(full)
                else:
                    return self.send_json({"error": "unbekannt"}, 404)
                return self.send_json({"ok": True})
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except OSError as e:
                return self.send_json({"error": str(e)}, 500)
        if u.path == "/api/redump/laden":                         # the user's own Redump datfile (.dat / .zip)
            sys.path.insert(0, TOOLS)
            import spiele
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n < 64 << 20:
                return self.send_json({"error": "Datei leer oder zu groß", "error_en": "File empty or too big"}, 400)
            d = os.path.join(ROOT, "work")
            os.makedirs(d, exist_ok=True)
            tmp = os.path.join(d, "_redump_upload.tmp")
            with open(tmp, "wb") as f:
                f.write(self.rfile.read(n))
            try:
                anzahl = spiele.redump_laden(tmp, melde=lambda t: None)
            except ValueError as e:
                return self.send_json({"error": str(e), "error_en": "Not the Redump GameCube datfile (%s)" % e}, 400)
            finally:
                os.remove(tmp)
            return self.send_json({"ok": True, "eintraege": anzahl})
        if u.path == "/api/bauanleitung/hochladen":                # dropped *.boost file (raw body) -> check list
            import bauanleitung
            n = int(self.headers.get("Content-Length") or 0)
            name = os.path.basename(parse_qs(u.query).get("name", ["strecke.boost"])[0]) or "strecke.boost"
            d = os.path.join(ROOT, "bauanleitungen", "eingang")
            os.makedirs(d, exist_ok=True)
            full = os.path.join(d, name if name.lower().endswith(".boost") else name + ".boost")
            open(full, "wb").write(self.rfile.read(n))
            try:
                manifest, liste = bauanleitung.pruefen(full)
            except Exception as e:                                  # noqa: BLE001 - shown to the user
                import zipfile
                if isinstance(e, zipfile.BadZipFile):
                    os.remove(full)
                    return self.send_json({"error": "Keine Bauanleitung von BOOST (Datei beschädigt oder falsche Datei)"
                                           if parse_qs(u.query).get("lang", ["de"])[0] != "en" else
                                           "Not a BOOST recipe (file damaged or wrong file)"}, 400)
                return self.send_json({"error": "Keine gültige Bauanleitung: %s" % e}, 400)
            st = {k: [x[1] for x in liste if x[2] == k] for k in ("vorhanden", "gefunden", "andere_version", "fehlt")}
            en = parse_qs(u.query).get("lang", ["de"])[0] == "en"
            return self.send_json({"datei": os.path.relpath(full, ROOT), "strecke": manifest["strecke"],
                                   "erstellt": manifest.get("erstellt"), "benoetigt": len(liste),
                                   "vorhanden": len(st["vorhanden"]) + len(st["gefunden"]),
                                   "andere_version": st["andere_version"], "fehlt": st["fehlt"],
                                   "spiele": [{"spiel": x.get("spiel"), "text": "%s (%s)" % (x.get("name"), x.get("plattform"))}
                                              for x in manifest.get("spiele", [])],
                                   "spiele_fehlen": [{"spiel": k, "text": b, "dateien": n} for k, b, n in
                                                     bauanleitung.fehlende_spiele([x for x in liste if x[2] == "fehlt"], en)],
                                   "spiele_anders": [{"spiel": k, "text": b, "dateien": n} for k, b, n in
                                                     bauanleitung.fehlende_spiele([x for x in liste if x[2] == "andere_version"], en)],
                                   # 1.0.1: "read the game again on its own" (parts computed by an older BOOST)
                                   "neu_einlesen": bauanleitung.neu_einlesen_text([x[3] for x in liste if x[2] == "andere_version"], en),
                                   "fremde_strecken": bauanleitung.fremde_strecken(full),
                                   "fremde_texte": {"de": [bauanleitung.fremde_text(f) for f in bauanleitung.fremde_strecken(full)],
                                                    "en": [bauanleitung.fremde_text(f, True) for f in bauanleitung.fremde_strecken(full)]},
                                   "eigene": len(manifest["eigene_dateien"]),
                                   "ordner_belegt": os.path.exists(os.path.join(ROOT, "strecken", manifest["strecke"])),
                                   "platz": platz_info(manifest.get("platz"), manifest["strecke"])})
        if u.path == "/api/protokoll":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                protokoll(json.loads(self.rfile.read(n) or b"[]"))
            except (ValueError, OSError):
                pass
            return self.send_json({"ok": True})
        try:
            b = self.body()
        except Exception:
            return self.send_json({"error": "ungültige Anfrage"}, 400)
        if u.path == "/api/job":
            name = b.get("job")
            if name == "convert":
                if CLOUD:                                    # no game data into OneDrive & Co. (laptop test 13.12.)
                    return self.send_json({"error": "Das Projekt liegt in einem %s-Ordner. Dort dürfen keine Spieldaten entstehen – bitte das Projekt in einen lokalen Ordner verschieben (z. B. „BOOST Riders“ im Benutzerordner)." % CLOUD,
                                           "error_en": "The project is in a %s folder. Game data must not be created there – please move the project to a local folder (e.g. “BOOST Riders” in your user folder)." % CLOUD}, 400)
                cfg = load_config()
                info = rom_info(cfg.get("rom_" + b.get("base", "us")))
                if not info["ok"] or info["kind"] not in ("us", "future"):
                    return self.send_json({"error": "Nur Sonic Riders US (GXEE8P) oder Future werden unterstützt."}, 400)
                cmd = PY + [os.path.join(HERE, "convert.py"), info["path"]]
                jid = start_job("convert", cmd, "ROM umwandeln (%s)" % info["text"])
            elif name == "rebuild":
                script = track_script(b.get("track", ""))
                if not script:
                    return self.send_json({"error": "Für diese Strecke gibt es kein Bauskript."}, 400)
                args = ([b["track"]] if script.endswith(("strecke_bauen.py", "build_import.py", "karte_aus_spiel.py")) else
                        [track_key(b["track"])[1]] if track_key(b["track"]) else [])
                jid = start_job("rebuild_" + b["track"], PY + [script] + args, "Strecke neu bauen: %s" % b.get("name", b["track"]))
            elif name == "original_zuruecksetzen":                 # objects / rails / course line back from the game
                import re
                tr = b.get("track", "")
                d = os.path.join(ROOT, "strecken", tr)
                if not re.fullmatch(r"original_\d\d_\w+", tr or "") or not os.path.isfile(os.path.join(d, "route.json")):
                    return self.send_json({"error": "unbekannte Originalstrecke"}, 400)
                keep_version(os.path.join(d, "route.json"))           # the edited state stays in .versionen
                jid = start_job("original_" + tr, PY + [os.path.join(TOOLS, "import_riders.py"), str(int(tr[9:11])), "--route"],
                                "Auf Original zurücksetzen: %s" % b.get("name", tr))
            elif name == "original_kopie":                         # original track as an own track (tools/build_original_kopie.py)
                import re
                tr = b.get("track", "")
                if not re.fullmatch(r"original_\d\d_\w+", tr or "") or not os.path.isfile(os.path.join(ROOT, "strecken", tr, "route.json")):
                    return self.send_json({"error": "unbekannte Originalstrecke"}, 400)
                st = int(tr[9:11])
                ordner, n = "kopie_" + tr[9:], 2
                while os.path.exists(os.path.join(ROOT, "strecken", ordner)):   # a second copy: kopie_01_metal_city_2
                    ordner, n = "kopie_%s_%d" % (tr[9:], n), n + 1
                cmd = PY + [os.path.join(TOOLS, "build_original_kopie.py"), "anlegen", str(st), "--ordner", ordner]
                if b.get("frisch"):
                    cmd.append("--frisch")
                jid = start_job("kopie_" + tr, cmd, "Als eigene Strecke kopieren: %s (%s)" % (
                    b.get("name", tr), "frisch aus dem Spiel" if b.get("frisch") else "mit deinen Änderungen"))
                return self.send_json({"id": jid, "ordner": ordner} if jid else {"error": "läuft bereits"})
            elif name == "bauanleitung_export":                      # recipe of a track -> bauanleitungen/<track>.boost
                tr = b.get("track", "")
                if not tr or os.path.basename(tr) != tr or not os.path.isdir(os.path.join(ROOT, "strecken", tr)):
                    return self.send_json({"error": "unbekannte Strecke"}, 400)
                out = os.path.join(ROOT, "bauanleitungen", tr + ".boost")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                jid = start_job("bauanleitung_" + tr, PY + [os.path.join(TOOLS, "bauanleitung.py"), "export", tr, out],
                                "Bauanleitung speichern: %s" % b.get("name", tr))
            elif name == "schilder_setzen":                           # 24.12. user "B": type signs from shortcuts[]
                # tools/schilder_setzen.py (track card) sets the 0x802 signs from route.shortcuts, marked "auto_schild"/"auto_pos";
                # --schreiben makes its own backup in work/bau_sicherung, --aus-boost skips its lock while BOOST runs (else code 2),
                # --alte-ersetzen (editor asks first) also removes unmarked signs. Editor saves before and reloads after.
                tr = b.get("track", "")
                tool = os.path.join(TOOLS, "schilder_setzen.py")
                if not tr or os.path.basename(tr) != tr or not os.path.isfile(os.path.join(ROOT, "strecken", tr, "route.json")):
                    return self.send_json({"error": "unbekannte Strecke", "error_en": "unknown track"}, 400)
                if not os.path.isfile(tool):
                    return self.send_json({"error": "tools/schilder_setzen.py fehlt.", "error_en": "tools/schilder_setzen.py is missing."}, 400)
                if tr.startswith("original_"):
                    return self.send_json({"error": "Originalstrecken bekommen keine automatischen Schilder.",
                                           "error_en": "Original tracks get no automatic signs."}, 400)
                if not os.path.isfile(os.path.join(ROOT, "strecken", tr, "spielkollision.bin")):   # height of the floor under each sign
                    return self.send_json({"error": "Die Strecke wurde noch nie exportiert (Schnellwechsel oder ISO bauen) – die Schilder brauchen den Boden aus diesem Export.",
                                           "error_en": "The track has never been exported (quick swap or build ISO) – the signs need the floor from that export."}, 400)
                keep_version(os.path.join(ROOT, "strecken", tr, "route.json"))   # the state before stays in .versionen
                cmd = PY + [tool, tr, "--schreiben", "--aus-boost"] + (["--alte-ersetzen"] if b.get("alte_ersetzen") else [])
                jid = start_job("schilder_" + tr, cmd, "Schilder setzen: %s" % b.get("name", tr))
            elif name == "bauanleitung_alle":                         # every track on a menu slot (user 13.12.)
                out = os.path.join(ROOT, "bauanleitungen")
                os.makedirs(out, exist_ok=True)
                jid = start_job("bauanleitung_alle", PY + [os.path.join(TOOLS, "bauanleitung.py"), "alle", out],
                                "Alle Bauanleitungen speichern (Strecken auf Menüplätzen)")
            elif name == "bauanleitung_import":
                f = os.path.join(ROOT, b.get("datei", ""))
                if not (os.path.isfile(f) and os.path.commonpath([ROOT, os.path.abspath(f)]) == ROOT and f.lower().endswith(".boost")):
                    return self.send_json({"error": "Datei nicht gefunden"}, 400)
                ziel = b.get("ordner", "")
                if ziel and (os.path.basename(ziel) != ziel or not all(c.isalnum() or c in "_-" for c in ziel)):
                    return self.send_json({"error": "Ordnername: nur Buchstaben, Ziffern, _ und -"}, 400)
                jid = start_job("bauanleitung_import", PY + [os.path.join(TOOLS, "bauanleitung.py"), "import", f] + ([ziel] if ziel else [])
                                + (["--ersetzen"] if b.get("ersetzen") else []),
                                "Bauanleitung bauen: %s" % os.path.basename(f))
            elif name in ("testfahrt", "schnellstart", "cpu_testlauf") and werkzeug_fehler(werkzeuge_fuer(name, b)):
                return self.send_json(werkzeug_fehler(werkzeuge_fuer(name, b)), 400)
            elif name == "bauanleitung_import_mehrere":              # several recipes, one job (user 13.12., laptop)
                liste = []
                for e in (b.get("dateien") or [])[:200]:
                    f = os.path.join(ROOT, str(e.get("datei", "")))
                    if not (os.path.isfile(f) and os.path.commonpath([ROOT, os.path.abspath(f)]) == ROOT and f.lower().endswith(".boost")):
                        return self.send_json({"error": "Datei nicht gefunden: %s" % e.get("datei")}, 400)
                    ziel = str(e.get("ordner") or "")
                    if ziel and (os.path.basename(ziel) != ziel or not all(c.isalnum() or c in "_-" for c in ziel)):
                        return self.send_json({"error": "Ordnername: nur Buchstaben, Ziffern, _ und -"}, 400)
                    liste.append({"datei": f, "ordner": ziel, "ersetzen": bool(e.get("ersetzen"))})
                if not liste:
                    return self.send_json({"error": "Keine Bauanleitung gewählt"}, 400)
                lf = os.path.join(ROOT, "bauanleitungen", "eingang", "_liste_%d.json" % int(time.time() * 1000))
                with open(lf, "w", encoding="utf-8") as fh:
                    json.dump(liste, fh, ensure_ascii=False)
                jid = start_job("bauanleitung_import_mehrere", PY + [os.path.join(TOOLS, "bauanleitung.py"), "mehrere", lf],
                                "Bauanleitungen bauen: %d Strecken" % len(liste))
            elif name == "testfahrt":                                # Phase 4: record test drives (tools/testfahrt.py)
                tr = b.get("strecke") or ""
                if tr and (os.path.basename(tr) != tr or not os.path.isdir(os.path.join(ROOT, "strecken", tr))):
                    return self.send_json({"error": "unbekannte Strecke"}, 400)
                jid = start_testfahrt(tr)
            elif name in ("schnellstart", "cpu_testlauf") and any(
                    j["name"] in ("schnellstart", "cpu_testlauf") and j["state"] == "läuft" for j in JOBS.values()):
                return self.send_json({"error": "Das Test-Dolphin ist gerade beschäftigt (Schnellstart oder CPU-Testlauf läuft)."}, 409)
            elif name == "cpu_testlauf":                             # part 2: CPU test run over chosen slots
                import re
                plaetze = [p for p in b.get("plaetze", []) if re.fullmatch(r"[1-8]-[1-5]", str(p))]
                base = b.get("base", "us")
                if not plaetze or base not in ("us", "future"):
                    return self.send_json({"error": "Keine Strecke gewählt"}, 400)
                if not os.path.isfile(os.path.join(ROOT, "work", "schnell", base, "sys", "main.dol")):
                    return self.send_json({"error": "Noch kein Schnellwechsel gebaut – erst „⚡ Schnellwechsel %s“." % base.upper()}, 400)
                runden = str(max(1, min(9, int(b.get("runden", 3)))))
                fahrer = str(max(1, min(8, int(b.get("fahrer", 8)))))
                jid = start_job("cpu_testlauf", PY + [os.path.join(TOOLS, "cpu_testlauf.py"), "--plaetze", ",".join(plaetze),
                                                      "--runden", runden, "--fahrer", fahrer] + (["--future"] if base == "future" else []),
                                "CPU-Testlauf: %d Strecke(n)" % len(plaetze))
            elif name == "cpu_testlauf_stop":
                open(os.path.join(ROOT, "work", "cpu_testlauf.stop"), "w").close()
                return self.send_json({"ok": True})
            elif name == "schnellstart":                             # part 1b: start one slot in the test Dolphin
                import re
                platz, base = str(b.get("platz", "")), b.get("base", "us")
                if not re.fullmatch(r"[1-8]-[1-5]", platz) or base not in ("us", "future"):
                    return self.send_json({"error": "Unbekannter Platz"}, 400)
                if not os.path.isfile(os.path.join(ROOT, "work", "schnell", base, "sys", "main.dol")):
                    return self.send_json({"error": "Noch kein Schnellwechsel gebaut – erst „⚡ Schnellwechsel %s“." % base.upper()}, 400)
                jid = start_job("schnellstart", PY + [os.path.join(TOOLS, "schnellstart.py"), "--boost", platz]
                                + (["--future"] if base == "future" else []), "Schnellstart %s (%s)" % (platz, base.upper()))
            elif name == "auto_waende":                              # editor "Neu vorschlagen": tools/kollision_luecken.py --setzen
                tr = b.get("track", "")
                if not tr or os.path.basename(tr) != tr or not os.path.isfile(os.path.join(ROOT, "strecken", tr, "route.json")):
                    return self.send_json({"error": "unbekannte Strecke", "error_en": "unknown track"}, 400)
                jid = start_job("auto_waende_" + tr, PY + [os.path.join(TOOLS, "kollision_luecken.py"), "--setzen", tr],
                                "Auto-Wände vorschlagen: %s" % tr)
            elif name == "iso_fingerabdruck":                        # laptop test: list of the built ISO (LAPTOP-TEST.md)
                cfg = load_config()
                iso = cfg.get("out_future" if b.get("base") == "future" else "out_us") or ""
                if not os.path.isfile(iso):
                    return self.send_json({"error": "Noch keine gebaute ISO gefunden – erst „US-ISO bauen“.",
                                           "error_en": "No built ISO found yet – first “Build US ISO”."}, 400)
                out = os.path.splitext(iso)[0] + ".fingerabdruck.json"
                jid = start_job("iso_fingerabdruck", PY + [os.path.join(TOOLS, "iso_fingerabdruck.py"), "liste", iso, "-o", out],
                                "ISO-Fingerabdruck: %s" % os.path.basename(iso))
            elif name == "dolphin_stop":                             # only the Dolphin BOOST started itself
                sys.path.insert(0, TOOLS)
                import dolphin_steuerung
                try:
                    wie = dolphin_steuerung.stoppen()
                except dolphin_steuerung.DolphinFehler as e:
                    return self.send_json({"error": str(e)}, 500)
                return self.send_json({"ok": True, "meldung": {"nicht gestartet": "Es läuft kein Test-Dolphin von BOOST.",
                                                               "sanft": "Test-Dolphin beendet.",
                                                               "hart": "Test-Dolphin reagierte nicht und wurde hart beendet."}[wie]})
            elif name == "testfahrt_stop":
                open(os.path.join(ROOT, "work", "testfahrt.stop"), "w").close()
                return self.send_json({"ok": True})
            elif name in ("schnell_us", "schnell_future") and dolphin_running():
                return self.send_json({"error": "Dolphin läuft noch – für den Schnellwechsel bitte erst schließen."}, 409)
            elif name in JOB_CMDS:
                jid = start_job(name)
            else:
                return self.send_json({"error": "unbekannter Auftrag"}, 400)
            return self.send_json({"id": jid} if jid else {"error": "läuft bereits"})
        if u.path == "/api/open":
            what = b.get("what")
            cfg = load_config()
            if what == "editor":
                from urllib.parse import quote
                q = ("?platz=%s" % quote(b["platz"]) if b.get("platz") else
                     "?strecke=%s" % quote(b["strecke"]) if b.get("strecke") else "")
                if q and b.get("ziel"):                             # CPU test run: jump to an error spot
                    q += "&ziel=" + quote(",".join("%.1f" % float(v) for v in b["ziel"][:3]))
                    if b.get("fahrt"):
                        q += "&fahrt=" + quote(os.path.basename(str(b["fahrt"])))
                open_app("Strecken-Editor.html" + q)
            elif what == "karte":                                  # Neue Strecke -> Aus einem Spiel
                from urllib.parse import urlencode
                open_app("Karte-aus-Spiel.html?" + urlencode({k: b.get(k, "") for k in ("name", "region", "himmel")}))
            elif what in ("musik", "bibliothek", "baukasten"):
                open_app({"musik": "Musik-Editor.html", "bibliothek": "Bibliothek-Viewer.html", "baukasten": "Baukasten.html"}[what])
            elif what == "dolphin":
                iso = cfg.get("out_future" if b.get("base") == "future" else "out_us")
                if b.get("schnell"):                                # quick swap folder: boot its main.dol
                    iso = os.path.join(ROOT, "work", "schnell", "future" if b.get("base") == "future" else "us", "sys", "main.dol")
                if werkzeug_fehler(["dolphin"]):
                    return self.send_json(werkzeug_fehler(["dolphin"]), 400)
                cfg["dolphin"] = werkzeuge.finden("dolphin", cfg)
                if not iso or not os.path.exists(iso):
                    return self.send_json({"error": "Noch nichts gebaut - erst " + ("den Schnellwechsel" if b.get("schnell") else "die ISO") + " bauen."}, 400)
                subprocess.Popen([cfg["dolphin"], "-e", iso])
                if b.get("aufzeichnen"):                            # Phase 4: record the test drive alongside
                    start_testfahrt(b.get("strecke") or "")
            elif what == "folder":
                target = {"projekt": ROOT, "strecken": os.path.join(ROOT, "strecken"), "musik": os.path.join(ROOT, "musik"),
                          "texturen": hd_stats().get("dir", ""), "bauanleitungen": os.path.join(ROOT, "bauanleitungen"), "ausgabe": os.path.dirname(cfg.get("out_us", ROOT))}.get(b.get("folder"))
                if b.get("folder") == "bauanleitungen":
                    os.makedirs(target, exist_ok=True)
                if target and os.path.isdir(target):
                    os.startfile(target)
            elif what == "datei":
                p = os.path.join(ROOT, b.get("file", ""))
                if os.path.exists(p) and os.path.commonpath([ROOT, os.path.abspath(p)]) == ROOT:
                    os.startfile(p)
            else:
                return self.send_json({"error": "unbekannt"}, 400)
            return self.send_json({"ok": True})
        if u.path == "/api/import":                                 # own models -> library (tools/import_modell.py)
            files = choose_models()
            if not files:
                return self.send_json({"cancel": True})
            cmd = PY + [os.path.join(TOOLS, "import_modell.py")] + files + ["--scale", str(float(b.get("scale") or 1))]
            if b.get("up") in ("y", "z"):
                cmd += ["--up", b["up"]]
            if b.get("pro_objekt"):
                cmd += ["--pro-objekt"]
            if b.get("herkunft") not in ("selbst", "spiel"):
                return self.send_json({"error": "Bitte angeben, ob das Modell selbst erstellt ist oder aus einem Spiel stammt."}, 400)
            if b["herkunft"] == "spiel" and not (b.get("quelle") or "").strip():
                return self.send_json({"error": "Bitte das Spiel oder die Mod angeben, aus der das Modell stammt."}, 400)
            cmd += ["--herkunft", b["herkunft"]] + (["--quelle", b["quelle"].strip()[:120]] if b["herkunft"] == "spiel" else [])
            jid = start_job("import", cmd, "Modelle importieren (%d Datei%s)" % (len(files), "en" if len(files) > 1 else ""))
            return self.send_json({"id": jid} if jid else {"error": "läuft bereits"})
        if u.path == "/api/karte/orte":                             # Neue Strecke -> Aus einem Spiel
            try:
                return self.send_json(karte_orte(b))
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"orte": [], "error": str(e)})
        if u.path == "/api/karte/bild":                             # top view of a place (+ pixel <-> world)
            try:
                pfad, meta = karte_modul().bild(b["spiel"], b["ort"])
                return self.send_json({"url": "/" + os.path.relpath(pfad, ROOT).replace("\\", "/"), "meta": meta})
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": str(e)}, 400)
        if u.path == "/api/karte/pruefen":                          # waypoints -> heights, gaps, steps, water
            try:
                km = karte_modul()
                v = b["verlauf"]
                os.makedirs(km.AUS, exist_ok=True)
                datei = os.path.join(km.AUS, "pruefung_%s__%s.png" % (v["spiel"], v["ort"]))
                _lin, bef = km.pruefen(v, datei)
                return self.send_json({"befund": bef, "url": "/" + os.path.relpath(datei, ROOT).replace("\\", "/") + "?t=%d" % int(time.time() * 1000)})
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"error": str(e)}, 400)
        if u.path == "/api/neue_strecke":
            try:
                track, platz = (new_import_track(b) if b.get("form") == "bibliothek" else
                                new_spiel_track(b) if b.get("form") == "spiel" else new_track(b))
            except ValueError as e:
                return self.send_json({"error": str(e)}, 400)
            script = {"bibliothek": "build_import.py", "spiel": "karte_aus_spiel.py"}.get(b.get("form"), "strecke_bauen.py")
            jid = start_job("rebuild_" + track, PY + [os.path.join(TOOLS, script), track], "Neue Strecke bauen: %s" % b.get("name"))
            return self.send_json({"id": jid, "track": track, "platz": platz})
        if u.path == "/api/import_orte":                           # imported places with course data
            try:
                return self.send_json({"orte": import_orte()})
            except Exception as e:                              # noqa: BLE001
                return self.send_json({"orte": [], "error": str(e)})
        if u.path == "/api/figuren_katalog":                       # tab "Charaktere": compute the previews again
            jid = figuren_katalog_bauen(neu=True)
            return self.send_json({"id": jid, "ok": True} if jid else {"error": "Figuren-Werkzeug oder eingelesenes US-Spiel fehlt, oder es läuft schon."})
        if u.path in ("/api/figurplatz", "/api/figur"):            # tab "Charaktere": occupy slot / character card
            try:
                st = figur_platz_setzen(b) if u.path == "/api/figurplatz" else figur_aendern(b)
                return self.send_json(dict(st, ok=True))
            except ValueError as e:
                return self.send_json({"error": str(e)}, 400)
        if u.path == "/api/platz":
            try:
                return self.send_json({"ok": True, "plaetze": set_slot(b)["plaetze"]})
            except ValueError as e:
                return self.send_json({"error": str(e)}, 400)
        if u.path == "/api/modellnamen":                            # favourite / nickname of a library model
            return self.send_json(modellnamen_setzen(b))
        if u.path == "/api/ausschnitt":                             # cut-out preview for the editor (tools/ausschnitt.py)
            name = os.path.basename(b.get("strecke") or "")
            src = os.path.join(ROOT, "strecken", name)
            if not name or not os.path.isfile(os.path.join(src, "level.bin")):
                return self.send_json({"error": "Strecke nicht gefunden"}, 404)
            try:
                import ausschnitt
                import export_seaside
                import numpy as np
                alt = export_seaside.alte_rampen(src)
                meta = json.load(open(os.path.join(src, "level.json")))
                sperre = np.zeros(meta["triangles"], bool)
                sperre[alt] = True
                return self.send_json(ausschnitt.vorschau(src, b.get("ausschnitte") or [], b.get("scale"), sperre))
            except Exception as e:
                return self.send_json({"error": str(e)}, 500)
        if u.path == "/api/begrenzung":                             # editor: corridor walls exactly as the export builds them
            name = os.path.basename(b.get("strecke") or "")         # (tools/begrenzung.py, user 19.12.: "Der Streckeneditor
            route = b.get("route")                                  #  soll immer genau das anzeigen, was im Spiel landet")
            if not isinstance(route, dict) or not route.get("points"):
                return self.send_json({"error": "keine Route"}, 400)
            try:
                import begrenzung
            except ImportError:
                return self.send_json({"fehlt": True})              # older tools: the editor keeps its own drawing
            src = os.path.join(ROOT, "strecken", name)
            if not name or not os.path.isfile(os.path.join(src, "level.bin")):
                return self.send_json({"error": "Strecke nicht gefunden"}, 404)
            try:
                with BEGRENZUNG_LOCK:                               # kanten() switches export_seaside globals
                    return self.send_json(begrenzung.kanten(route, src))
            except Exception as e:                                  # noqa: BLE001 - shown in the editor
                return self.send_json({"error": str(e)}, 500)
        if u.path == "/api/lebenszeichen":                          # page alive / page closed (auto end)
            q = parse_qs(u.query)
            pid = (q.get("id") or [""])[0][:40]
            haupt = bool((q.get("haupt") or [""])[0])
            with LOCK:
                if (q.get("weg") or [""])[0]:
                    DIRTY.pop(pid, None)
                    if PAGES.pop(pid, None) is not None:
                        _LAST_LEFT[0] = time.time()
                    if haupt:
                        HAUPT_WEG[0] = time.time()
                elif pid:
                    PAGES[pid] = time.time()
                    if haupt:
                        HAUPT_IDS.add(pid)
                    DIRTY[pid] = bool((q.get("ungespeichert") or [""])[0])
                    if haupt:
                        HAUPT_WEG[0] = None
            return self.send_json({"ok": True})
        if u.path == "/api/quit":                                   # "BOOST beenden" (the exe runs without console)
            self.send_json({"ok": True})                            # jobs, test Dolphin, all windows: alles_beenden
            def _quit():
                alles_beenden("„Beenden“ in der BOOST-Oberfläche")
                os._exit(0)                                         # also in the test mode, as before
            threading.Thread(target=_quit, daemon=True).start()
            return
        if u.path in ("/api/musik/belegung/export", "/api/musik/belegung/import"):   # whole music assignment (13.12.)
            import re
            sys.path.insert(0, TOOLS)
            import musik_rezept
            sub = b.get("musikordner") or ""
            if sub and not re.fullmatch(r"[\w-]+", sub):
                return self.send_json({"error": "ungültiger Musikordner"}, 400)
            ordner = os.path.join(ROOT, "musik", sub) if sub else None        # test copy musik/<sub> or the real one
            if u.path.endswith("export"):
                d = musik_rezept.belegung(ordner)
                ziel = os.path.join(ordner, "Musikbelegung.json") if sub else os.path.join(ROOT, "bauanleitungen", "Musikbelegung.json")
                os.makedirs(os.path.dirname(ziel), exist_ok=True)
                with open(ziel, "w", encoding="utf-8") as f:
                    json.dump(d, f, indent=1, ensure_ascii=False)
                funde = musik_rezept.scan(ziel)
                if funde:
                    os.remove(ziel)
                    return self.send_json({"error": "Musikbelegung nicht gespeichert, sie enthielt Musikdaten oder Pfade: " + "; ".join(funde[:3]),
                                           "error_en": "Music assignment not saved, it held music data or paths: " + "; ".join(funde[:3])}, 400)
                return self.send_json({"datei": os.path.relpath(ziel, ROOT).replace("\\", "/"), "plaetze": len(d["plaetze"]),
                                       "lieder": sum(len(v) for v in d["plaetze"].values())})
            try:
                neu, gleich = musik_rezept.belegung_einspielen(b.get("daten"), ordner, melde=lambda t: None)
            except musik_rezept.Unsicher as e:
                return self.send_json({"error": "Keine gültige Musikbelegung: %s" % e,
                                       "error_en": "Not a valid music assignment file (%s)" % e}, 400)
            return self.send_json({"neu": neu, "gleich": gleich})
        if u.path == "/api/sprache":                               # language of the main window -> small window
            sp = "en" if b.get("sprache") == "en" else "de"
            if SPRACHE[0] != sp or load_config().get("sprache", "de") != sp:
                SPRACHE[0] = sp
                cfg = load_config()
                cfg["sprache"] = sp
                save_config(cfg)
            return self.send_json({"sprache": sp})
        if u.path == "/api/hd":                                     # box "HD-Texturen für Dolphin erzeugen", default off
            cfg = load_config()
            cfg["hd_texturen"] = bool(b.get("an"))
            save_config(cfg)
            return self.send_json({"hd_texturen": cfg["hd_texturen"]})
        if u.path == "/api/banner_autor":                           # author line of the disc banner (user 15.12.)
            t = str(b.get("autor", "")).strip()
            try:
                t.encode("latin-1")
            except UnicodeEncodeError:
                return self.send_json({"error": "Nur Zeichen aus Latin-1 (Westeuropa) – keine Emojis o. Ä.",
                                       "error_en": "Latin-1 (Western European) characters only – no emojis etc."}, 400)
            if len(t) > BANNER_AUTOR_MAX or any(ord(c) < 32 for c in t):
                return self.send_json({"error": "Höchstens %d Zeichen, keine Steuerzeichen." % BANNER_AUTOR_MAX,
                                       "error_en": "At most %d characters, no control characters." % BANNER_AUTOR_MAX}, 400)
            cfg = load_config()
            if t:
                cfg["banner_maker"] = t
            else:
                cfg.pop("banner_maker", None)                       # empty: the build's default ("BOOST")
            save_config(cfg)
            return self.send_json({"banner_maker": cfg.get("banner_maker", "")})
        if u.path == "/api/beschreibung":                           # English course menu text of a track (route.json)
            import re                                               # do_POST imports re locally elsewhere
            tr, t = b.get("strecke", ""), str(b.get("text", "")).strip()
            d = os.path.join(ROOT, "strecken", tr)
            if not re.fullmatch(r"[\w\-]+", tr or "") or tr.startswith(("_", ".")) or not os.path.isfile(os.path.join(d, "route.json")):
                return self.send_json({"error": "unbekannte Strecke", "error_en": "unknown track"}, 400)
            fehler = beschreibung_fehler(t)
            if fehler:
                return self.send_json({"error": fehler[0], "error_en": fehler[1]}, 400)
            full = os.path.join(d, "route.json")
            rt = json.load(open(full, encoding="utf-8"))
            if (rt.get("beschreibung") or "") == t:
                return self.send_json({"beschreibung": t, "unveraendert": True})
            keep_version(full)                                      # the old state stays in .versionen
            if t:
                rt["beschreibung"] = t
            else:
                rt.pop("beschreibung", None)
            tmp = full + ".tmp"
            json.dump(rt, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            os.replace(tmp, full)
            return self.send_json({"beschreibung": t})
        if u.path == "/api/musik/ordner":                           # music editor: one more folder with game images
            import dialoge
            sys.path.insert(0, os.path.join(ROOT, "tools"))
            import musik_spiele
            d = dialoge.ordner("Ordner mit Spielen wählen (GameCube, Wii, 3DS, Wii-U-Spielordner)")
            if not d:
                return self.send_json({"cancel": True})
            d = os.path.normpath(d)
            cfg = load_config()
            liste = list(dict.fromkeys(musik_spiele.ordner_standard() + [d]))
            cfg["musik_ordner"] = liste
            save_config(cfg)
            return self.send_json({"ok": True, "ordner": liste})
        if u.path == "/api/spiel/einlesen":                         # another game -> library (for recipes)
            import spiele
            p = choose_game(b.get("art", "datei"))
            if not p:
                return self.send_json({"cancel": True})
            if isinstance(p, list) and len(p) == 1:
                p = p[0]                                            # one file: as before (also reads a game again)
            if isinstance(p, list):                                 # several files -> one job (user 18.12.)
                return self.send_json(*spiele_mehrere_starten(p))
            try:
                key = spiele.erkennen(p)
                if key == "riders":
                    return self.send_json({"error": "Sonic Riders bitte oben über „ROM wählen“ und „US-ROM umwandeln“ einlesen."}, 400)
            except (ValueError, OSError) as e:
                return self.send_json({"error": str(e)}, 400)
            try:                                                    # its songs go into the music editor's library too
                sys.path.insert(0, TOOLS)
                import musik_spiele
                musik_spiele.merken(p)
            except (OSError, ValueError) as e:
                print("Musik merken:", e, flush=True)
            _rom_dd_merken(p)
            jid = start_job("spiel_" + key, PY + [os.path.join(TOOLS, "spiele.py"), "einlesen", p],
                            "Spiel einlesen: %s" % spiele.beschreibung(key))
            return self.send_json({"id": jid, "text": spiele.beschreibung(key)} if jid else {"error": "läuft bereits"})
        if u.path == "/api/werkzeug":                               # external tool: choose the exe / search again
            name = b.get("name", "")
            if name not in werkzeuge.WERKZEUGE:
                return self.send_json({"error": "unbekanntes Werkzeug"}, 400)
            cfg = load_config()
            if b.get("suchen"):
                cfg.pop(name, None) if not werkzeuge._passt(name, cfg.get(name)) else None
                p = werkzeuge.finden(name, cfg, neu=True)
            else:
                try:
                    p = werkzeuge.waehlen(name)
                except ValueError as e:
                    return self.send_json({"error": str(e), "error_en": "This is not %s – please choose %s."
                                           % (werkzeuge.WERKZEUGE[name]["titel"], werkzeuge.WERKZEUGE[name]["exe"][0])}, 400)
                if not p:
                    return self.send_json({"cancel": True})
            if p:
                cfg[name] = p
                save_config(cfg)
            return self.send_json({"werkzeuge": werkzeuge.status(load_config())})
        if u.path == "/api/rom":
            p = choose_file()
            if not p:
                return self.send_json({"cancel": True})
            info = rom_info(p)
            if b.get("check"):
                info["md5"] = md5_of(p)
            if info.get("kind") in ("us", "future", "dd"):
                cfg = load_config()
                cfg["rom_" + info["kind"]] = p
                save_config(cfg)
            return self.send_json(info)
        return self.send_json({"error": "unbekannt"}, 404)


def _prozess_eltern():
    """pid -> parent pid of every process (Windows Toolhelp snapshot; psutil is not bundled)"""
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


def _cpu_sekunden(pid):
    """kernel + user time of one process in seconds (0 when it is gone)"""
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


def auftrag_watch():
    """every 2 s: CPU load of each running job incl. its child processes (convert -> import_riders ...), and a job
    whose process is gone while its output reader still waits counts as "abgebrochen" (laptop finding 6)"""
    vorher = {}
    kerne = os.cpu_count() or 1
    while True:
        time.sleep(2)
        try:
            laufend = [j for j in laufende_auftraege() if PROCS.get(j["id"])]
            if not laufend:
                vorher.clear()
                continue
            eltern = _prozess_eltern()
            kinder = {}
            for pid, ppid in eltern.items():
                kinder.setdefault(ppid, []).append(pid)
            jetzt = time.time()
            for j in laufend:
                p = PROCS[j["id"]]
                baum, offen = [], [p.pid]
                while offen:
                    q = offen.pop()
                    if q in baum:
                        continue
                    baum.append(q)
                    offen += kinder.get(q, [])
                summe = sum(_cpu_sekunden(q) for q in baum if q in eltern)
                alt = vorher.get(j["id"])
                if alt:
                    j["cpu"] = max(0, min(100, round(100 * (summe - alt[0]) / ((jetzt - alt[1]) * kerne))))
                vorher[j["id"]] = (summe, jetzt)
                if p.poll() is not None:                       # process ended, reader still waits (children?)
                    j.setdefault("tot_seit", jetzt)
                    if jetzt - j["tot_seit"] > 10 and j["state"] == "läuft":
                        j["state"] = "abgebrochen"
                        j["end"] = jetzt
        except Exception as e:                                 # noqa: BLE001  never stop the server for this
            print("Auftragsbeobachtung:", e, flush=True)


def kopien_beim_start():
    """projects converted before 13.12. have no copies of the originals yet: make them once, as a job"""
    try:
        import bauanleitung
        if os.path.isdir(bauanleitung.rom_files()) and bauanleitung.kopien_fehlen() and \
                os.path.isdir(os.path.join(ROOT, "strecken", "original_01_metal_city")):
            start_job("kopien", PY + [os.path.join(TOOLS, "bauanleitung.py"), "kopien"],
                      "Originalstrecken als bearbeitbare Kopien anlegen")
    except Exception as e:                       # noqa: BLE001 - never stop the start for this
        print("Kopien der Originale:", e, flush=True)


def laufende_auftraege():
    with LOCK:
        return [j for j in JOBS.values() if j["state"] == "läuft"]


def auftraege_abbrechen():
    """end every running job with all its child processes (convert -> import_riders, schnellstart -> Dolphin ...)"""
    for j in laufende_auftraege():
        j["state"] = "abgebrochen"
        p = PROCS.get(j["id"])
        if p and p.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=0x08000000, timeout=15)
            except Exception:                          # noqa: BLE001
                p.kill()


def _frage(text):
    """blocking Yes/No box on top (MB_YESNO | MB_ICONWARNING | MB_TOPMOST) -> True for Yes"""
    try:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(0, text, "BOOST", 0x4 | 0x30 | 0x40000) == 6
    except Exception:                                  # noqa: BLE001
        print(text)
        return False


def _fenster_zu_mit_auftrag(titel):
    """main window closed while a job runs (laptop test 13.12.): ask instead of silently running on"""
    t = ", ".join(titel)
    if _frage("Das BOOST-Fenster wurde geschlossen, aber es läuft noch: %s.\n\n"
              "Ja = Auftrag abbrechen und BOOST beenden.\nNein = Auftrag fertig laufen lassen, danach beendet sich BOOST.\n\n"
              "The BOOST window was closed, but this is still running: %s.\n"
              "Yes = cancel it and quit BOOST. No = let it finish, then BOOST quits." % (t, t)):
        auftraege_abbrechen()
        _beenden("BOOST-Fenster geschlossen, Auftrag abgebrochen - BOOST beendet sich.")


def ende_vermerken(grund):
    """why BOOST ends, with the time -> boost_exe.log (the exe's output goes there); job files written once more"""
    print("[%s] BOOST endet: %s" % (_zeit(time.time()), grund), flush=True)
    for j in list(JOBS.values()):
        if not j.get("alt"):
            if j["state"] == "läuft" and not TESTMODUS:
                j["state"], j["end"] = "unterbrochen", time.time()
            auftrag_speichern(j)


def _beenden(grund):
    ende_vermerken(grund)
    if TESTMODUS:                                  # test BOOSTs of the sessions keep running (only reported)
        return False
    os._exit(0)


BEENDEN = [None]                                   # time of "Beenden": every BOOST page closes itself (/api/beendet)


def ungespeicherte_fenster():
    with LOCK:
        return sum(1 for v in DIRTY.values() if v)


def alles_beenden(grund):
    """„Beenden“ in the main window or the small window (laptop 24.12., user: „Wenn man am Mini Fenster auf beenden
    drückt, sollten auch alle offenen Fenster geschlossen werden.“): cancel jobs, tell every page to close itself,
    stop the test Dolphin BOOST started, wait up to 3 s for the pages, then end. The asking happens before."""
    BEENDEN[0] = time.time()
    auftraege_abbrechen()
    if TESTMODUS:                                  # the PID file is shared: a test BOOST never stops the Dolphin
        print("Test-BOOST: Test-Dolphin wird nicht gestoppt.", flush=True)
    else:
        try:
            sys.path.insert(0, TOOLS)
            import dolphin_steuerung
            wie = dolphin_steuerung.stoppen()
            if wie != "nicht gestartet":
                print("Test-Dolphin beendet (%s)." % wie, flush=True)
        except Exception as e:                     # noqa: BLE001 - ending goes on
            print("Test-Dolphin nicht beendet: %s" % e, flush=True)
    t0 = time.time()
    while time.time() - t0 < 3.0:                  # pages say goodbye (pagehide) once they are closed
        with LOCK:
            if not PAGES:
                break
        time.sleep(0.1)
    return _beenden(grund)


def auto_end_watch():
    gemeldet = None
    while True:
        time.sleep(1)
        now = time.time()
        with LOCK:
            busy = any(j["state"] == "läuft" for j in JOBS.values())
            weg = HAUPT_WEG[0]
            if FENSTER_OFFEN[0]:                  # finding 2c: while the small window is open, only it ends BOOST
                if weg is not None and now - weg > HAUPT_RELOAD and gemeldet != "fenster":
                    print("[%s] BOOST-Fenster geschlossen - BOOST läuft weiter (kleines Fenster in der Taskleiste)."
                          % _zeit(now), flush=True)
                    gemeldet = "fenster"
                continue
            if weg is not None and now - weg > HAUPT_RELOAD:          # main window closed (no reload)
                if busy:
                    if gemeldet != "auftrag":
                        print("BOOST-Fenster geschlossen - BOOST endet, sobald der laufende Auftrag fertig ist.", flush=True)
                        gemeldet = "auftrag"
                        if not TESTMODUS:              # the question box must not block the watch loop
                            titel = [j["title"] for j in JOBS.values() if j["state"] == "läuft"]
                            threading.Thread(target=_fenster_zu_mit_auftrag, args=(titel,), daemon=True).start()
                    continue
                if gemeldet != "haupt":
                    gemeldet = "haupt"
                    _beenden("BOOST-Fenster geschlossen - BOOST beendet sich.")
                continue
            gemeldet = None
            for k in [k for k, t in PAGES.items() if now - t > AUTO_END_STALE]:
                PAGES.pop(k, None)
                DIRTY.pop(k, None)
                _LAST_LEFT[0] = now
            if PAGES or busy:
                if busy:
                    _LAST_LEFT[0] = now
                continue
            wait = AUTO_END_GRACE if _LAST_LEFT[0] > START_TIME + 1 else AUTO_END_START
            if now - _LAST_LEFT[0] < wait:
                continue
        _beenden("Kein BOOST- oder Editor-Fenster mehr offen und kein Auftrag aktiv - BOOST beendet sich.")
        _LAST_LEFT[0] = time.time()


START_TIME = time.time()
FENSTER_OFFEN = [False]                            # the small window is there (it keeps BOOST alive, finding 2c)
SPRACHE = ["de"]                                   # the language of the main window (it reports it, /api/sprache)

FENSTER_TEXTE = {"de": ("BOOST läuft", "Oberfläche öffnen", "Beenden",
                        "Das BOOST-Fenster wird geschlossen, aber es läuft noch: %s.\n\nJa = Auftrag abbrechen und BOOST beenden.\n"
                        "Nein = weiterlaufen lassen.",
                        "%d BOOST-Fenster mit ungespeicherten Änderungen. Beim Beenden schließen sich alle Fenster, "
                        "diese Änderungen gehen verloren.\n\nTrotzdem beenden?"),
                 "en": ("BOOST is running", "Open BOOST", "Quit",
                        "BOOST is being closed, but this is still running: %s.\n\nYes = cancel it and quit BOOST.\n"
                        "No = keep it running.",
                        "%d BOOST window(s) with unsaved changes. Quitting closes every window, these changes are lost."
                        "\n\nQuit anyway?")}


def kleines_fenster(beenden=None, oeffnen=None, laufende=None):
    """small window (laptop finding 6, part 2, user 13.12.): BOOST shows up under "Apps" in the Task Manager and in
    the taskbar, minimised at the start. Own thread with its own Tk; if it fails, BOOST simply runs on without it.
    The callbacks are parameters so the window can be tested without ending anything."""
    import tkinter as tk
    beenden = beenden or (lambda: alles_beenden("kleines BOOST-Fenster geschlossen bzw. „Beenden“ gedrückt"))
    oeffnen = oeffnen or (lambda: open_app("boost/ui/index.html"))
    laufende = laufende or (lambda: [j["title"] for j in laufende_auftraege()])
    root = tk.Tk()
    root.title("BOOST")
    root.resizable(False, False)                     # size from the content: fixed pixels cut the text at 150 % scaling
    try:
        root.iconbitmap(default=os.path.join(HERE, "launcher", "boost.ico"))
    except tk.TclError:
        pass
    zeile = tk.Label(root, font=("Segoe UI", 12, "bold"))
    zeile.pack(padx=24, pady=(16, 10))
    knoepfe = tk.Frame(root)
    knoepfe.pack(padx=16, pady=(0, 16))
    auf = tk.Button(knoepfe, width=18, command=oeffnen, padx=6, pady=3)
    weg = tk.Button(knoepfe, width=10, padx=6, pady=3)
    auf.pack(side="left", padx=6)
    weg.pack(side="left", padx=6)
    jetzt = [None]

    def texte():
        sp = SPRACHE[0] if SPRACHE[0] in FENSTER_TEXTE else "de"
        if sp != jetzt[0]:
            jetzt[0] = sp
            t = FENSTER_TEXTE[sp]
            zeile.config(text=t[0])
            auf.config(text=t[1])
            weg.config(text=t[2])
        root.after(1000, texte)

    def schliessen():
        n = ungespeicherte_fenster()                 # unsaved first: "No" there leaves the jobs running
        if n and not _frage(FENSTER_TEXTE[jetzt[0] or "de"][4] % n):
            return
        titel = laufende()
        if titel:
            if not _frage(FENSTER_TEXTE[jetzt[0] or "de"][3] % ", ".join(titel)):
                return
            auftraege_abbrechen()
        root.destroy()
        beenden()

    weg.config(command=schliessen)
    root.protocol("WM_DELETE_WINDOW", schliessen)
    texte()
    root.iconify()                                   # minimised at the start: the browser window is the main one
    FENSTER_OFFEN[0] = True
    try:
        root.mainloop()
    finally:
        FENSTER_OFFEN[0] = False


def kleines_fenster_starten():
    def lauf():
        try:
            kleines_fenster()
        except Exception as e:                       # noqa: BLE001 - no window, BOOST keeps running
            print("Kleines BOOST-Fenster nicht möglich: %s" % e, flush=True)
    threading.Thread(target=lauf, daemon=True, name="kleines_fenster").start()


def run_script():
    """BOOST.exe --run <script.py> [args]: run a tool inside the frozen app (no Python needed)"""
    import runpy
    script = sys.argv[2]
    sys.argv = sys.argv[2:]
    sys.path[:0] = [os.path.dirname(os.path.abspath(script)), TOOLS]
    runpy.run_path(script, run_name="__main__")


TESTMODUS = False


class Server(ThreadingHTTPServer):
    """the port belongs to ONE BOOST (Community card 13.12.): http.server sets allow_reuse_address, and on Windows
    SO_REUSEADDR lets several processes listen on the same port - a second start never got OSError, never asked,
    and requests landed at random at an old server (laptop finding 4). SO_EXCLUSIVEADDRUSE makes the second bind
    fail (WinError 10048), also next to an older non-exclusive BOOST; a restart right after a quit still binds."""
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _alten_abloesen():
    """Port taken at the start: an older BOOST is still running (user 2026-12-09: a restart then used the old
    server, new functions were missing). Ask it what it is; without a running job it is told to quit and
    this start takes over. With a job running it stays (message), this start only opens its window."""
    import urllib.request
    base = "http://127.0.0.1:%d" % PORT
    def hole(pfad):
        with urllib.request.urlopen(base + pfad, timeout=3) as r:
            return json.loads(r.read() or b"{}")
    try:
        st = hole("/api/status")
    except Exception:
        return None                                # not a BOOST (or hanging): leave it alone
    if not isinstance(st, dict) or "jobs" not in st:
        return None
    laufend = [j.get("title") or j.get("name") or "?" for j in st["jobs"] if j.get("state") == "läuft"]
    anderes = st.get("project") or "?"
    fremd = os.path.normcase(os.path.abspath(anderes)) != os.path.normcase(os.path.abspath(ROOT)) if anderes != "?" else True
    if fremd:                                      # laptop test 13.12.: never silently hand over to another folder
        auftrag = ("\nDort läuft gerade: %s – das wird abgebrochen.\nRunning there: %s – it will be cancelled.\n"
                   % (", ".join(laufend), ", ".join(laufend))) if laufend else ""
        if not _frage("BOOST läuft bereits aus einem anderen Ordner:\n%s\n%s\nDort beenden und BOOST hier starten?\n%s\n\n"
                      "BOOST is already running from another folder (above). Quit it and start BOOST here?"
                      % (anderes, auftrag, ROOT)):
            raise SystemExit(0)                    # "No": nothing happens, the other BOOST stays as it is
        srv = _abloesen(base)
        if srv is None:                            # never fall back to opening the other folder's window
            _hinweis_wartend("Das andere BOOST ließ sich nicht beenden. Bitte im Task-Manager alle „BOOST.exe“ beenden und neu starten.\n\n"
                             "The other BOOST could not be stopped. Please end every “BOOST.exe” in the Task Manager and start again.")
            raise SystemExit(1)
        return srv
    if laufend:                                    # same project, job running: this start opens its window
        _hinweis_wartend("BOOST läuft hier schon und führt gerade einen Auftrag aus (%s). Es öffnet sich sein Fenster;\n"
                                     "neue Funktionen gibt es erst nach einem Neustart, wenn der Auftrag fertig ist.\n\n"
                                     "BOOST is already running here with a job (%s). Its window opens; new functions only after a "
                                     "restart once the job is done." % (", ".join(laufend), ", ".join(laufend)))
        return None
    try:
        code = hole("/api/offen").get("code", 0)
    except Exception:
        code = 0                                   # older than this function
    if code >= CODE_STAND:
        return None                                # same code: just another window of it
    print("Älteres BOOST läuft noch - wird beendet und abgelöst.")
    return _abloesen(base)


def _abloesen(base):
    """tell the running BOOST to quit (it cancels its jobs) and take over the port"""
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/api/quit", data=b"{}", method="POST"), timeout=3).read()
    except Exception:
        pass
    for _ in range(50):
        time.sleep(0.2)
        try:
            return Server(("127.0.0.1", PORT), Handler)
        except OSError:
            continue
    return None


def _hinweis_wartend(text):
    """information box that is really seen: blocks until OK (the threaded _hinweis died with a short-lived start)"""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "BOOST", 0x40 | 0x40000)
    except Exception:                                  # noqa: BLE001
        print(text)


def _hinweis(text):
    try:
        import ctypes
        threading.Thread(target=lambda: ctypes.windll.user32.MessageBoxW(0, text, "BOOST", 0x40), daemon=True).start()
    except Exception:
        print(text)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--run":
        return run_script()
    load_config()
    try:                                  # for the C# launcher: the interpreter that has numpy / Pillow
        w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        open(os.path.join(HERE, "python.txt"), "w").write(w if os.path.exists(w) else sys.executable)
    except OSError:
        pass
    global PORT, TESTMODUS
    TESTMODUS = "--kein-fenster" in sys.argv
    if TESTMODUS and os.environ.get("PORT", "").isdigit():     # test BOOST started by the preview (free port)
        PORT = int(os.environ["PORT"])
    if os.environ.get("BOOST_TESTPORT", "").isdigit():      # exe probes with window (Community card 13.12.): own port,
        PORT = int(os.environ["BOOST_TESTPORT"])            # so the takeover only ever touches that port, never 8766
    try:
        srv = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        srv = None if TESTMODUS else _alten_abloesen()
        if srv is None:
            print("Port %d ist belegt - läuft BOOST oder ein Editor-Starter schon? Öffne nur das Fenster." % PORT)
            open_app("boost/ui/index.html")
            return
    print("BOOST läuft auf http://127.0.0.1:%d/  (endet von selbst, wenn kein BOOST-Fenster mehr offen ist und kein Auftrag läuft)" % PORT)
    if not TESTMODUS:
        threading.Timer(0.6, open_app, args=("boost/ui/index.html",)).start()
    alte_auftraege_laden()                                              # finding 2: results of earlier runs stay visible
    threading.Thread(target=auto_end_watch, daemon=True).start()       # test mode: only reports, never ends
    threading.Thread(target=auftrag_watch, daemon=True).start()        # CPU load / sign of life of running jobs
    if not TESTMODUS:                            # small window in the taskbar / Task Manager "Apps" (finding 6)
        SPRACHE[0] = load_config().get("sprache", "de")
        kleines_fenster_starten()
    if not TESTMODUS:                            # plan 9 (13.12.): an editable copy of every original, made once
        threading.Timer(2.0, kopien_beim_start).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
