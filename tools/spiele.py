"""Other games for the library (BOOST package 2 "Bauanleitung statt Spieldateien", 2026-12-05).

A track recipe (tools/bauanleitung.py) names the library files it needs. They come from the
receiver's OWN games: this tool reads a game (GameCube disc image or PC folder) into the library
(strecken/_<game>/...) with the same readers that built the sender's library.

Files are compared by CONTENT, not by bytes: a PNG compares by its pixels (Pillow / zlib versions
write different bytes), a JSON file without machine paths ("source"), anything else by bytes. So
another region of a game works as long as the needed models and textures are the same; and a file
the recipe expects at one place (e.g. seaside_hill/tex/k1_umi02.png) is found wherever the
receiver's library holds the same content (_heroes/s01/tex/k1_umi02.png) and copied there.

    python tools/spiele.py erkennen <iso | ordner>          which game is it?
    python tools/spiele.py einlesen <iso | ordner> [--disc-behalten]   read it into the library (the unpacked disc
                                                            is removed afterwards, tools/nachschlage.py keeps what is needed)
    python tools/spiele.py status                           which games are in the library
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIB = os.path.join(ROOT, "strecken")
TOOLS = os.path.join(ROOT, "tools")
INDEX = os.path.join(ROOT, "work", "inhalt_index.json")

# key -> name, platform, disc ids (any region), library folders it fills
SPIELE = {
    "riders": {"name": "Sonic Riders", "name_en": "Sonic Riders", "plattform": "GameCube, US-Fassung",
               "ids": ["GXEE8P"], "ordner": ["_riders", "original_*"],
               "hinweis": "über „ROM wählen“ in BOOST", "hinweis_en": "via “Choose ROM” in BOOST"},
    "heroes": {"name": "Sonic Heroes", "name_en": "Sonic Heroes", "plattform": "GameCube",
               "ids": ["G9SE8P", "G9SP8P", "G9SJ8P"], "ordner": ["_heroes", "seaside_hill"]},
    "shadow": {"name": "Shadow the Hedgehog", "name_en": "Shadow the Hedgehog", "plattform": "GameCube",
               "ids": ["GUPE8P", "GUPP8P", "GUPJ8P"], "ordner": ["_shadow"]},
    "sa2b": {"name": "Sonic Adventure 2: Battle", "name_en": "Sonic Adventure 2: Battle", "plattform": "GameCube",
             "ids": ["GSNE8P", "GSNP8P", "GSNJ8P"], "ordner": ["_sa2b"]},
    "sadx": {"name": "Sonic Adventure DX", "name_en": "Sonic Adventure DX", "plattform": "GameCube",
             "ids": ["GXSE8P", "GXSP8P", "GXSJ8P"], "ordner": ["_sadx"]},
    "sxsg": {"name": "Sonic X Shadow Generations", "name_en": "Sonic X Shadow Generations", "plattform": "PC, Steam",
             "ids": [], "ordner": ["_gens", "_shadowgens"],
             "hinweis": "Spielordner SONIC_X_SHADOW_GENERATIONS wählen (Steam: Verwalten → Lokale Dateien durchsuchen)",
             "hinweis_en": "choose the game folder SONIC_X_SHADOW_GENERATIONS (Steam: Manage → Browse local files)"},
    "p5r": {"name": "Persona 5 Royal", "name_en": "Persona 5 Royal", "plattform": "PC, Steam/Xbox-App",
            "ids": [], "ordner": ["_p5r"],
            "hinweis": "Spielordner von Persona 5 Royal wählen – Steam: Verwalten → Lokale Dateien durchsuchen; "
                       "Xbox-App/Microsoft Store: Ordner …\\XboxGames\\Persona 5 Royal\\Content",
            "hinweis_en": "choose the Persona 5 Royal game folder – Steam: Manage → Browse local files; "
                          "Xbox app/Microsoft Store: folder …\\XboxGames\\Persona 5 Royal\\Content"},
    "oot": {"name": "The Legend of Zelda: Ocarina of Time", "name_en": "The Legend of Zelda: Ocarina of Time",
            "plattform": "N64-ROM", "ids": ["NZLE", "NZLP", "NZLJ", "CZLE", "CZLJ"], "ordner": ["_oot"],
            "hinweis": "ROM (.z64/.n64/.v64) über „Disc-Abbild / ROM einlesen“",
            "hinweis_en": "ROM (.z64/.n64/.v64) via “Read disc image / ROM”"},
    "mm": {"name": "The Legend of Zelda: Majora's Mask", "name_en": "The Legend of Zelda: Majora's Mask",
           "plattform": "N64-ROM", "ids": ["NZSE", "NZSP", "NZSJ"], "ordner": ["_mm"],
           "hinweis": "ROM (.z64/.n64/.v64) über „Disc-Abbild / ROM einlesen“",
           "hinweis_en": "ROM (.z64/.n64/.v64) via “Read disc image / ROM”"},
    # Nintendo standard formats (tools/gc_nintendo.py): official discs only
    "sms": {"name": "Super Mario Sunshine", "name_en": "Super Mario Sunshine", "plattform": "GameCube",
            "ids": ["GMSE01", "GMSP01", "GMSJ01"], "ordner": ["_sms"], "nintendo": True},
    "tww": {"name": "The Legend of Zelda: The Wind Waker", "name_en": "The Legend of Zelda: The Wind Waker",
            "plattform": "GameCube", "ids": ["GZLE01", "GZLP01", "GZLJ01"], "ordner": ["_tww"], "nintendo": True},
    "tp": {"name": "The Legend of Zelda: Twilight Princess", "name_en": "The Legend of Zelda: Twilight Princess",
           "plattform": "GameCube", "ids": ["GZ2E01", "GZ2P01", "GZ2J01"], "ordner": ["_tp"], "nintendo": True},
    "mkdd": {"name": "Mario Kart: Double Dash!!", "name_en": "Mario Kart: Double Dash!!", "plattform": "GameCube",
             "ids": ["GM4E01", "GM4P01", "GM4J01"], "ordner": ["_mkdd"], "nintendo": True},
}

FEST = tuple(SPIELE)          # the games BOOST knows by name (list "Fest unterstützt"); the others are added when read

# every other GameCube disc read so far (key "gc_<id>"): recorded when it is read
WEITERE = os.path.join(ROOT, "strecken", "weitere_spiele.json")


def _weitere_laden():
    if os.path.exists(WEITERE):
        for k, s in json.load(open(WEITERE, encoding="utf-8")).items():
            SPIELE.setdefault(k, s)


_weitere_laden()


def spiel_von_pfad(rel):
    """library path (relative to strecken/) -> game key or None"""
    top = rel.replace("\\", "/").split("/")[0]
    for k, s in SPIELE.items():
        for o in s["ordner"]:
            if top == o or (o.endswith("*") and top.startswith(o[:-1])):
                return k
    return None


def beschreibung(key, en=False):
    s = SPIELE[key]
    return "%s (%s)" % (s["name_en" if en else "name"], s["plattform"])


# ------------------------------------------------------------------ content
def _ohne_quelle(v):
    if isinstance(v, dict):
        return {k: _ohne_quelle(x) for k, x in v.items() if k != "source"}
    if isinstance(v, list):
        return [_ohne_quelle(x) for x in v]
    return v


def inhalt(p):
    """content hash: PNG pixels (RGBA), JSON without machine paths, other files by bytes"""
    pl = p.lower()
    if pl.endswith(".png"):
        from PIL import Image
        with Image.open(p) as im:
            im = im.convert("RGBA")
            return "png:" + hashlib.sha1(b"%dx%d:" % im.size + im.tobytes()).hexdigest()
    if pl.endswith(".json"):
        try:
            v = json.load(open(p, encoding="utf-8"))
            return "json:" + hashlib.sha1(json.dumps(_ohne_quelle(v), sort_keys=True).encode()).hexdigest()
        except ValueError:
            pass
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return "bin:" + h.hexdigest()


def teil_inhalt(rel, teil, pfade=()):
    """content of only the part a track uses:
    {"art": "karte"}: texture map JSON - only the entries pointing at files the track read (pfade);
    {"art": "dreiecke", "index": [...]}: level.bin - only the triangles used as foreign triangles"""
    if teil["art"] == "karte":
        m = json.load(open(os.path.join(LIB, rel), encoding="utf-8"))
        ps = set(pfade)
        sub = sorted((k, v) for k, v in m.items() if v in ps)
        return "karte:" + hashlib.sha1(json.dumps(sub).encode()).hexdigest()
    if teil["art"] == "dreiecke":
        import baukasten as bk
        L = bk.load_level(os.path.dirname(rel))
        idx = np.asarray(sorted(set(teil["index"])), np.int64)
        h = hashlib.sha1()
        for k in ("pos", "uv", "col"):
            h.update(np.ascontiguousarray(L[k][idx]).tobytes())
        return "dreiecke:" + h.hexdigest()
    raise ValueError(teil["art"])


def _bibliotheksordner():
    out = []
    if not os.path.isdir(LIB):
        return out
    for d in sorted(os.listdir(LIB)):
        if spiel_von_pfad(d) and os.path.isdir(os.path.join(LIB, d)):
            out.append(d)
    return out


def inhaltsindex(melde=None):
    """content -> [library paths]; cached in work/inhalt_index.json by (size, mtime)"""
    try:
        cache = json.load(open(INDEX, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    neu, n = {}, 0
    for d in _bibliotheksordner():
        for r, _dirs, fs in os.walk(os.path.join(LIB, d)):
            for f in fs:
                if not f.lower().endswith((".png", ".json", ".bin")):
                    continue
                p = os.path.join(r, f)
                rel = os.path.relpath(p, LIB).replace("\\", "/")
                st = os.stat(p)
                key = [st.st_size, int(st.st_mtime)]
                c = cache.get(rel)
                if c and c[0] == key:
                    neu[rel] = c
                    continue
                try:
                    neu[rel] = [key, inhalt(p)]
                except Exception:          # noqa: BLE001 - unreadable file: not indexed
                    continue
                n += 1
                if melde and n % 2000 == 0:
                    melde("  Inhaltsverzeichnis: %d neue Dateien ..." % n)
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(neu, f)
    rev = {}
    for rel, (_k, h) in neu.items():
        rev.setdefault(h, []).append(rel)
    return rev


def pruefen(eintraege, index=None):
    """eintraege: [{"pfad", "sha1", "inhalt"?}] -> [(eintrag, status, fundort)]
    status: vorhanden (same content at the path) / gefunden (same content elsewhere, fundort) /
    andere_version (file there, other content) / fehlt"""
    out = []
    pfade = [x["pfad"] for x in eintraege]
    for e in eintraege:
        p = os.path.join(LIB, e["pfad"])
        soll = e.get("inhalt")
        if os.path.exists(p):
            try:
                ist = teil_inhalt(e["pfad"], e["teil"], pfade) if e.get("teil") else inhalt(p)
            except Exception:              # noqa: BLE001
                ist = None
            if (soll and ist == soll) or (not soll and _sha1(p) == e.get("sha1")):
                out.append((e, "vorhanden", None))
                continue
        if soll and not e.get("teil"):
            if index is None:
                index = inhaltsindex()
            treffer = [t for t in index.get(soll, ()) if t != e["pfad"]]
            if treffer:
                out.append((e, "gefunden", treffer[0]))
                continue
        out.append((e, "andere_version" if os.path.exists(p) else "fehlt", None))
    return out


def bereitstellen(liste):
    """copy the files found elsewhere to the place the recipe expects"""
    n = 0
    for e, st, fund in liste:
        if st == "gefunden":
            dst = os.path.join(LIB, e["pfad"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(LIB, fund), dst)
            n += 1
    return n


def _sha1(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def fehlende_spiele(liste, en=False):
    """[(key, description, number of missing files)] for the entries that are missing"""
    z = {}
    for e, st, _f in liste:
        if st in ("fehlt", "andere_version"):
            k = e.get("spiel") or spiel_von_pfad(e["pfad"]) or "?"
            z[k] = z.get(k, 0) + 1
    return [(k, beschreibung(k, en) if k in SPIELE else k, n) for k, n in sorted(z.items())]


def status():
    """game key -> number of library folders present"""
    out = {}
    for k, s in SPIELE.items():
        n = 0
        for o in s["ordner"]:
            n += len(glob.glob(os.path.join(LIB, o)))
        out[k] = n
    return out


# ------------------------------------------------------------------ reading a game
def _import_kette(quelle):
    """Wii / 3DS / Wii U (tools/importkette.py) -> game key, or None when it is none of these"""
    import importkette
    wiiu = os.path.isdir(quelle) and os.path.exists(os.path.join(quelle, "meta", "meta.xml"))
    if os.path.isdir(quelle) and not wiiu:
        return None
    if not wiiu:
        with open(quelle, "rb") as f:
            kopf = f.read(0x60)
        wii = kopf[0x18:0x1C] == bytes.fromhex("5d1c9ea3") or kopf[:4] in (b"WBFS", b"RVZ\x01", b"WIA\x01")
        if not wii and not importkette._ctr_kopf(quelle):
            return None
    info = importkette.erkennen(quelle)                  # ValueError with a readable reason
    key = info["key"]
    if info.get("mod") and not key.startswith("mod_"):
        key = info["key"] = "mod_%s_%s" % (key, importkette._fingerabdruck(quelle))
    if key not in SPIELE:
        SPIELE[key] = {"name": info["name"], "name_en": info["name"],
                       "plattform": info["plattform"] + (", Mod" if info.get("mod") else ""),
                       "ids": [info.get("id", "")], "ordner": ["_" + key], "allgemein": True,
                       "konsole": info["plattform"], "import": True, **({"mod": True} if info.get("mod") else {})}
    SPIELE[key]["import"] = True
    return key


P5R_APPID, P5R_BUILD = 1687950, "15515071"


def _p5r_ordner(quelle):
    """the P5R game folder (P5R.exe + CPK/BASE.CPK) or None; Xbox app / Microsoft Store: the folder one level
    above ("Persona 5 Royal", holding "Content") works too (13.12., same 45 files as Steam)"""
    for d in (quelle, os.path.join(quelle, "Content")):
        if os.path.isfile(os.path.join(d, "CPK", "BASE.CPK")) and os.path.isfile(os.path.join(d, "P5R.exe")):
            return d
    return None


def _p5r_fassung(quelle, melde):
    """Steam version of P5R (buildid in steamapps/appmanifest_1687950.acf, two folders above the game folder).
    Only warns: p5r.py einlesen decides by the SHA-1 of every needed file (plan P5R in BOOST, user 13.12.)."""
    import re
    acf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(quelle))), "appmanifest_%d.acf" % P5R_APPID)
    try:
        m = re.search(r'"buildid"\s+"(\d+)"', open(acf, encoding="utf-8", errors="replace").read())
    except OSError:
        m = None
        melde("Hinweis: kein Steam-Manifest (Xbox-App/Microsoft Store oder kopierte Installation) - die Dateiprüfung "
              "entscheidet / note: no Steam manifest (Xbox app/Microsoft Store or copied install) - the file check decides")
        return
    if not m:
        melde("Hinweis: keine buildid im Steam-Manifest - die Dateiprüfung entscheidet / "
              "note: no buildid in the Steam manifest - the file check decides")
    elif m.group(1) != P5R_BUILD:
        melde("Warnung: andere P5R-Fassung (buildid %s, geprüft %s) - die Dateiprüfung entscheidet / "
              "warning: different P5R version (buildid %s, tested %s) - the file check decides"
              % (m.group(1), P5R_BUILD, m.group(1), P5R_BUILD))
    else:
        melde("P5R-Fassung %s (geprüft) / P5R version %s (tested)" % (P5R_BUILD, P5R_BUILD))


def erkennen(quelle):
    """-> game key or raise ValueError"""
    k = _import_kette(quelle)
    if k:
        return k
    if os.path.isdir(quelle):
        if _p5r_ordner(quelle):
            return "p5r"
        if glob.glob(os.path.join(quelle, "image", "x64", "raw")) and \
                glob.glob(os.path.join(quelle, "image", "x64", "generations", "raw")):
            return "sxsg"
        raise ValueError("Ordner nicht erkannt - erwartet wird der Spielordner von Sonic X Shadow Generations "
                         "(mit image/x64/raw), von Persona 5 Royal (mit CPK/BASE.CPK und P5R.exe) oder ein "
                         "Wii-U-Spielordner (mit code/, content/, meta/)")
    with open(quelle, "rb") as f:
        kopf = f.read(0x40)
    if kopf[:4].hex() in ("80371240", "37804012", "40123780"):   # N64 ROM (any byte order)
        import zelda64
        code = zelda64.spiel_von_rom(zelda64.rom_lesen(quelle))[1]
        for k, s in SPIELE.items():
            if code in s["ids"]:
                return k
        raise ValueError("%s: N64-Spiel %s wird nicht unterstützt (nur Ocarina of Time und Majora's Mask)"
                         % (os.path.basename(quelle), code))
    gid = kopf[:6].decode("latin-1", "replace")
    if kopf[0x1C:0x20] == bytes.fromhex("c2339f3d") and not gid.startswith("RVZ"):
        sha1, original = pruefung(quelle)
        basis_key = next((k for k, sp in SPIELE.items() if gid in sp["ids"] and not sp.get("mod")), None)
        if original:                                 # ID + checksum = an original disc (Redump)
            if basis_key:
                return basis_key
            key = "gc_" + gid.lower()
            if key not in SPIELE:
                titel = _disc_titel(quelle) or gid
                SPIELE[key] = {"name": titel, "name_en": titel, "plattform": "GameCube", "ids": [gid],
                               "ordner": ["_" + key], "allgemein": True, "redump": original}
            return key
        # not an original: a mod or another changed disc - its own source, never mixed with the original
        basis = SPIELE.get(basis_key) if basis_key else next(
            (sp for sp in SPIELE.values() if sp.get("nintendo") and any(gid[:4] == i[:4] for i in sp["ids"])), None)
        key = "mod_%s_%s" % (gid.lower(), sha1[:8])
        if key not in SPIELE:
            titel = _disc_titel(quelle) or gid
            zusatz = ("Mod von %s" % basis["name"]) if basis else "veränderte Disc"
            zusatz_en = ("mod of %s" % basis["name_en"]) if basis else "modified disc"
            SPIELE[key] = {"name": "%s (%s)" % (titel, zusatz), "name_en": "%s (%s)" % (titel, zusatz_en),
                           "plattform": "GameCube, Mod", "ids": [gid], "sha1": sha1,
                           "ordner": ["_" + key], "allgemein": True, "mod": True}
        return key
    if gid.startswith("RVZ") or gid.startswith("WBFS") or quelle.lower().endswith((".rvz", ".ciso", ".gcz", ".wia")):
        raise ValueError("%s: komprimiertes Abbild - bitte als .iso speichern (Dolphin: Rechtsklick → "
                         "Konvertieren → ISO)" % os.path.basename(quelle))
    for k, s in SPIELE.items():
        if gid in s["ids"]:
            return k
    raise ValueError("%s: Spiel-ID %s ist keins der unterstützten Spiele" % (os.path.basename(quelle), gid))


REDUMP = os.path.join(TOOLS, "gc_redump.json")
PRUEF_CACHE = os.path.join(ROOT, "work", "pruefsummen.json")


def sha1_disc(pfad, melde=None):
    """SHA-1 of the whole disc image, remembered per path / size / date"""
    st = os.stat(pfad)
    schluessel = "%s|%d|%d" % (os.path.abspath(pfad), st.st_size, int(st.st_mtime))
    cache = json.load(open(PRUEF_CACHE, encoding="utf-8")) if os.path.exists(PRUEF_CACHE) else {}
    if schluessel in cache:
        return cache[schluessel]
    if melde:
        melde("Prüfsumme berechnen (%d MB) ..." % (st.st_size >> 20))
    h = hashlib.sha1()
    import fortschritt
    z = fortschritt.Zaehler("Prüfsumme", st.st_size >> 20, "MB", melde=melde or (lambda t: None), einruecken="  ")
    with open(pfad, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
            z.weiter(auf=f.tell() >> 20)
    cache[schluessel] = h.hexdigest()
    os.makedirs(os.path.dirname(PRUEF_CACHE), exist_ok=True)
    json.dump(cache, open(PRUEF_CACHE, "w", encoding="utf-8"), indent=0)
    return cache[schluessel]


REDUMP_SEITE = "http://redump.org/downloads/"      # the user downloads the GameCube datfile there himself


def redump_status():
    """the disc list is not shipped (unclear licence, user 13.12.): {"da", "quelle", "eintraege"}"""
    if not os.path.exists(REDUMP):
        return {"da": False, "seite": REDUMP_SEITE}
    try:
        d = json.load(open(REDUMP, encoding="utf-8"))
        return {"da": True, "quelle": d.get("quelle", ""), "eintraege": len(d.get("iso", {})), "seite": REDUMP_SEITE}
    except (OSError, ValueError):
        return {"da": False, "kaputt": True, "seite": REDUMP_SEITE}


def redump_laden(datei, melde=print):
    """Redump datfile (.dat / .xml, or the .zip from redump.org with the .dat inside) -> gc_redump.json
    {"quelle", "iso": {sha1: [name, size]}}. Only GameCube discs are kept."""
    import xml.etree.ElementTree as ET
    import zipfile
    name = os.path.basename(datei)
    if zipfile.is_zipfile(datei):
        with zipfile.ZipFile(datei) as z:
            dats = [n for n in z.namelist() if n.lower().endswith((".dat", ".xml"))]
            if not dats:
                raise ValueError("Im Zip liegt kein Datfile (.dat)")
            name, daten = dats[0], z.read(dats[0])
    else:
        daten = open(datei, "rb").read()
    try:
        wurzel = ET.fromstring(daten)
    except ET.ParseError as e:
        raise ValueError("Kein Datfile von Redump (kein lesbares XML: %s)" % e)
    kopf = wurzel.find("header")
    titel = (kopf.findtext("name") if kopf is not None else "") or ""
    if "gamecube" not in (titel + " " + name).lower():
        raise ValueError("Das ist nicht das GameCube-Datfile (%s) - auf redump.org „Nintendo - GameCube“ wählen"
                         % (titel or name))
    iso = {}
    for g in wurzel.iter("game"):
        for r in g.iter("rom"):
            sha1, groesse = (r.get("sha1") or "").lower(), r.get("size")
            if len(sha1) == 40 and (r.get("name") or "").lower().endswith((".iso", ".gcm")):
                iso[sha1] = [g.get("name") or r.get("name"), int(groesse) if (groesse or "").isdigit() else 0]
    if not iso:
        raise ValueError("Im Datfile stehen keine Disc-Abbilder mit SHA-1")
    os.makedirs(os.path.dirname(REDUMP), exist_ok=True)
    with open(REDUMP, "w", encoding="utf-8") as f:
        json.dump({"quelle": "Redump: %s (%s, geladen %s)" % (name, titel, time.strftime("%Y-%m-%d")), "iso": iso},
                  f, ensure_ascii=False, indent=0)
    melde("Disc-Liste geladen: %d GameCube-Discs (%s)" % (len(iso), titel or name))
    return len(iso)


# Own list (user 13.12., variant A): SHA-1 of the whole disc image, measured by us from our own original discs
# (work/pruefsummen.json, LAPTOP-TEST.md). Enough for every included track without the Redump list; the
# Redump datfile the user loads adds every other GameCube disc. A mod with the same disc ID has another
# checksum and stays a mod.
EIGENE_DISCS = {
    "ce0cecf57034bef8bab7d6f588ce92c85a849613": ("GXEE8P", "Sonic Riders (USA)"),
    "8dcbe1de97db28b6392454c140093ccac34f875c": ("G9SP8P", "Sonic Heroes (Europa)"),
    "118d5c2b654fba80de2efd37ebabff351c836e7a": ("GSNP8P", "Sonic Adventure 2: Battle (Europa)"),
    "05b34c82c0fe8aa504539e4dfbba89957c7fc788": ("GUPP8P", "Shadow the Hedgehog (Europa)"),
    "99ce5f51388919a95d571a730c50362ba14277c3": ("GXSP8P", "Sonic Adventure DX (Europa, Rev 1)"),
    "26798080de5e5c0f154915324c5c7dd6aa36056a": ("GMSP01", "Super Mario Sunshine (Europa)"),
    "7beacb902785df2a2752c0bf0a805a246241696b": ("GM4P01", "Mario Kart: Double Dash!! (Europa)"),
    "98f0a19d9a3b2ca3352621c77f47a547c97a27f1": ("GZLP01", "The Legend of Zelda: The Wind Waker (Europa)"),
    "2601822a488eeb86fb89db16ca8f29c2c953e1ca": ("GZ2P01", "The Legend of Zelda: Twilight Princess (Europa)"),
}


def pruefung(pfad, melde=None):
    """-> (sha1, name of the original disc or None): own list first, then the user's Redump list"""
    sha1 = sha1_disc(pfad, melde)
    if sha1 in EIGENE_DISCS:
        return sha1, EIGENE_DISCS[sha1][1]
    tab = json.load(open(REDUMP, encoding="utf-8"))["iso"] if os.path.exists(REDUMP) else {}
    e = tab.get(sha1)
    return sha1, (e[0] if e else None)


def _disc_titel(iso):
    try:
        with open(iso, "rb") as f:
            f.seek(0x20)
            return f.read(0x3E0).split(bytes(1))[0].decode("latin-1").strip()
    except OSError:
        return None


def _weitere_merken(key):
    s = SPIELE[key]
    alt = json.load(open(WEITERE, encoding="utf-8")) if os.path.exists(WEITERE) else {}
    alt[key] = s
    json.dump(alt, open(WEITERE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def _run(args, melde, env=None):
    import projconf
    cmd = projconf.python_cmd() + args
    e = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", **(env or {}))
    p = subprocess.Popen(cmd, cwd=ROOT, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    import fortschritt                  # silence > 15 s: "läuft noch" (laptop test 13.12.)
    for line in fortschritt.mit_lebenszeichen(p.stdout, p, melde):
        line = line.rstrip()
        if line:
            melde("  " + line)
    if p.wait():
        raise RuntimeError("Schritt fehlgeschlagen: " + " ".join(os.path.basename(a) for a in args))


def _entpacken(iso, out, melde):
    import gcm
    with open(iso, "rb") as f:
        entries = gcm.read_fst(f)
        todo = [e for e in entries if not (os.path.exists(os.path.join(out, *e[0].split("/")))
                                          and os.path.getsize(os.path.join(out, *e[0].split("/"))) == e[2])]
        import fortschritt
        z = fortschritt.Zaehler("Entpacken", sum(e[2] for e in todo) >> 20, "MB", melde=melde, einruecken="  ")
        mb = 0
        for n, (path, off, size) in enumerate(todo, 1):
            d = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            f.seek(off)
            with open(d, "wb") as g:
                left = size
                while left:
                    b = f.read(min(left, 1 << 22))
                    g.write(b)
                    left -= len(b)
            mb += size
            z.weiter(auf=mb >> 20, zusatz="%d / %d Dateien" % (n, len(todo)))
    melde("  %d Dateien entpackt" % len(entries))


def _one_entpacken(files, out, nur_oben, melde):
    """every .one archive -> out/<folder>/<name>/ (Heroes: top level only)"""
    import heroes
    n = 0
    import fortschritt
    alle_one = sorted(glob.glob(os.path.join(files, "**", "*.one"), recursive=True))
    z = fortschritt.Zaehler("Archive", len(alle_one), "", melde=melde, einruecken="  ")
    for p in alle_one:
        z.weiter()
        rel = os.path.relpath(p, files)
        if nur_oben and os.sep in rel:
            continue
        dst = os.path.join(out, os.path.splitext(rel)[0])
        if os.path.isdir(dst) and os.listdir(dst):
            continue
        try:
            items = heroes.read_any_one(open(p, "rb").read())
        except Exception:                  # noqa: BLE001 - not an archive of this kind
            continue
        os.makedirs(dst, exist_ok=True)
        for name, data in items:
            base = os.path.basename(name.replace("\\", "/"))
            if not base:                   # folder entry of the archive
                continue
            with open(os.path.join(dst, base), "wb") as g:
                g.write(data)
        n += 1
    melde("  %d Archive entpackt" % n)


def einlesen(quelle, melde=print, disc_behalten=False):
    key = erkennen(quelle)
    s = SPIELE[key]
    melde("Spiel erkannt: %s" % beschreibung(key))
    if key.startswith("mod_") and not redump_status()["da"]:
        melde("HINWEIS: " + ("Diese Disc steht nicht in BOOSTs eingebauter Liste. Für die mitgelieferten Strecken wird die Disc-Liste "
               "von Redump nicht benötigt, für Community-Strecken aus weiteren Spielen aber schon: auf %s das "
               "GameCube-Datfile herunterladen und unter „Bibliothek“ mit „Disc-Liste laden …“ wählen. Bis dahin gilt "
               "diese Disc als veränderte Disc." % REDUMP_SEITE))
    t0 = time.time()
    if key == "riders":
        raise ValueError("Sonic Riders wird über „ROM wählen“ / „Projekt umwandeln“ eingelesen")
    py = lambda *a: [os.path.join(TOOLS, a[0])] + list(a[1:])          # noqa: E731
    if s.get("import"):                              # Wii / 3DS / Wii U: modular import chain
        melde("1/1 Abbild lesen: Archive, Modelle, Texturen, Kollision, Kursdaten (%s)" % s.get("konsole", ""))
        _run(py("importkette.py", "einlesen", quelle, "--gc"), melde)
    elif s.get("nintendo") or s.get("allgemein"):
        files = os.path.join(ROOT, "work", "iso", key, "files")
        melde("1/2 Disc entpacken -> work/iso/%s" % key)
        _entpacken(quelle, files, melde)
        melde("2/2 Archive, Texturen, Modelle, Orte (Nintendo-Standardformate)")
        _run(py("gc_nintendo.py", files, key), melde)
        if s.get("allgemein"):
            _weitere_merken(key)
    elif key in ("oot", "mm"):
        melde("1/1 ROM lesen: Orte, Modelle, Texturen")
        _run(py("zelda64.py", quelle), melde)
    elif key == "p5r":
        quelle = _p5r_ordner(quelle) or quelle
        _p5r_fassung(quelle, melde)
        melde("1/2 Mementos-Dateien aus CPK/BASE.CPK")
        _run(py("p5r.py", "einlesen", quelle), melde)
        melde("2/2 Mementos-Bibliothek (Farben, Schatten)")
        _run(py("build_mementos.py", "--bibliothek"), melde)
    elif key == "sxsg":
        env = {"GENS_RAW": os.path.join(quelle, "image", "x64", "generations", "raw"),
               "SXSG_RAW": os.path.join(quelle, "image", "x64", "raw")}
        melde("1/4 Generations-Modelle und -Texturen")
        _run(py("hedgehog.py", "gens-models"), melde, env)
        melde("2/4 Generations-Stufen")
        _run(py("hedgehog.py", "gens-levels"), melde, env)
        melde("3/4 Shadow-Generations-Stufen")
        _run(py("shadowgens.py", "levels"), melde, env)
        melde("4/4 Shadow-Generations-Modelle und -Texturen")
        _run(py("shadowgens.py", "models"), melde, env)
    else:
        files = os.path.join(ROOT, "work", "iso", key, "files")
        melde("1/5 Disc entpacken -> work/iso/%s" % key)
        _entpacken(quelle, files, melde)
        if key in ("heroes", "shadow"):
            melde("2/5 Archive (.one) entpacken")
            _one_entpacken(files, os.path.join(ROOT, "work", key + "_one"), key == "heroes", melde)
            melde("3/5 Stufen")
            _run(py("heroes_library.py", *(["shadow"] if key == "shadow" else [])), melde,
                 {"HEROES_ISO": files} if key == "heroes" else None)
            melde("4/5 Modelle")
            _run(py("model_library.py", key + "-models"), melde)
            melde("5/5 Texturen")
            _run(py("model_library.py", key + "-textures"), melde, {"HEROES_ISO": files} if key == "heroes" else None)
        else:
            melde("2/5 Stufen")
            _run(py("adventure_library.py", key), melde)
            melde("3/5 Modelle")
            _run(py("adventure_library.py", key + "-models"), melde)
            melde("4/5 Texturen")
            _run(py("model_library.py", key + "-textures"), melde)
            melde("5/5 -")
    kopie = os.path.join(ROOT, "work", "iso", key)
    if os.path.isdir(kopie):                         # what later tools need from the disc, then the disc can go
        import nachschlage
        melde("Nachschlagedaten sichern")
        nachschlage.alles(key, os.path.join(kopie, "files"), melde)
    melde("Bibliothekskatalog")
    _run(py("library_index.py"), melde)
    melde("Inhaltsverzeichnis")
    inhaltsindex(melde)
    if not disc_behalten:
        weg = [d for d in (kopie, os.path.join(ROOT, "work", key + "_one")) if os.path.isdir(d)]
        for d in weg:
            shutil.rmtree(d, ignore_errors=True)
        if weg:
            melde("Entpackte Disc entfernt (%s)" % ", ".join(os.path.relpath(d, ROOT) for d in weg))
    melde("%s eingelesen in %.0f s" % (s["name"], time.time() - t0))
    return key


def mehrere(liste, melde=print):
    """several games in one job (user 18.12., laptop: "dann kann ich nachher alle ISO auf einmal starten").
    liste: [{"pfad", "key"|None, "fehler"|None, "schon": bool}] from BOOST. One failing game does not stop the others;
    games already in the library are skipped (to read one again, choose it on its own). Returns [(mark, name, text)]."""
    erg, n = [], len(liste)
    for i, e in enumerate(liste, 1):
        p = e["pfad"]
        name = beschreibung(e["key"]) if e.get("key") in SPIELE else os.path.basename(p)
        melde("Spiel %d/%d (%d %%): %s …" % (i, n, 100 * (i - 1) // max(1, n), name))
        if e.get("fehler"):
            erg.append(("✘", os.path.basename(p), e["fehler"]))
            melde("✘ %s: %s" % (os.path.basename(p), e["fehler"]))
            continue
        if e.get("schon"):
            erg.append(("•", name, "schon eingelesen, übersprungen / already read, skipped"))
            melde("• %s: schon eingelesen, übersprungen / already read, skipped" % name)
            continue
        try:
            einlesen(p, melde)
            erg.append(("✔", name, "eingelesen / read"))
        except Exception as x:                       # noqa: BLE001 - one game must not stop the others
            erg.append(("✘", name, str(x) or type(x).__name__))
            melde("✘ %s: %s" % (name, x))
    melde("")
    melde("Zusammenfassung / summary (%d):" % n)
    for z, name, t in erg:
        melde("%s %s – %s" % (z, name, t))
    if any(z == "•" for z, _n, _t in erg):
        melde("Ein Spiel erneut einlesen: es einzeln wählen. / To read a game again, choose it on its own.")
    return erg


def main(a):
    if len(a) >= 2 and a[0] == "mehrere":                  # list file from BOOST (job spiel_mehrere)
        with open(a[1], encoding="utf-8") as f:
            liste = json.load(f)
        try:
            os.remove(a[1])
        except OSError:
            pass
        if any(z == "✘" for z, _n, _t in mehrere(liste)):
            sys.exit(1)
        return
    if len(a) >= 2 and a[0] in ("erkennen", "einlesen") and not os.path.exists(a[1]):
        print("ABBRUCH: Datei oder Ordner nicht gefunden / file or folder not found: %s" % a[1])
        sys.exit(1)
    if len(a) >= 2 and a[0] == "erkennen":
        try:
            print(beschreibung(erkennen(a[1])))
        except ValueError as e:
            print("nicht erkannt:", e)
            sys.exit(1)
    elif len(a) >= 2 and a[0] == "einlesen":
        try:
            einlesen(a[1], disc_behalten="--disc-behalten" in a)
        except (ValueError, RuntimeError, OSError) as e:
            print("ABBRUCH:", e)
            sys.exit(1)
    elif a[:1] == ["status"]:
        for k, n in status().items():
            print("%-8s %-40s %s" % (k, beschreibung(k), "%d Ordner" % n if n else "fehlt"))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
