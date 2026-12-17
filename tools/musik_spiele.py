"""Game music from the user's own discs (Teil B, own code).

Finds game images, lists their streamed music files and reads one file straight out of the
image - nothing is published.
  GameCube  .iso/.gcm                    ADX AST AFC DSP (FST read directly)
  Wii       .iso/.wbfs/.rvz/.wia/.gcz    BRSTM ADX ... (DolphinTool lists / extracts single files;
            CRI .cvm containers (Zero Gravity): their music is copied once to work/musik_cache/<id>/)
  3DS       .3ds/.cci/.cxi (decrypted)   BCSTM (RomFS via importkette.RomFS)
  Wii U     game folder (code/content/meta, Cemu)   BFSTM
Games read in through BOOST ("Disc-Abbild / ROM einlesen") are remembered in config.json
"musik_abbilder" (merken()); the music editor puts their songs into the song library. The project only
stores a reference: disc ID + path inside the disc + file size (musik.json "spiel"; finden()
resolves it on the user's PC), the music itself is
read from the user's disc every time (decoding: tools/musik_formate.js).

  python tools/musik_spiele.py spiele [ordner ...]        games with music in these folders
  python tools/musik_spiele.py dateien <abbild>           music files of one disc image
  python tools/musik_spiele.py lesen <abbild> <datei> <ziel>  copy one file (tests only)

Folders: boost/config.json "musik_ordner" (list); default = the folder of rom_us and its parent.
Cache: work/musik_spiele.json (path, size, mtime -> ID, title, file list).
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gcm  # noqa: E402

CACHE = os.path.join(ROOT, "work", "musik_spiele.json")
CONFIG = os.path.join(ROOT, "boost", "config.json")
ENDUNGEN = (".adx", ".ast", ".afc", ".dsp", ".brstm", ".bcstm", ".bfstm")     # B1 + B2
ABBILD = (".iso", ".gcm", ".wbfs", ".rvz", ".wia", ".gcz", ".ciso", ".3ds", ".cci", ".cxi")
CACHE_DIR = os.path.join(ROOT, "work", "musik_cache")
VERSION = 2                                    # cache entries of older versions are read again


def _cfg():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def abbilder_gemerkt():
    """single images / Wii U folders remembered by BOOST's game import"""
    return [p for p in _cfg().get("musik_abbilder", []) if os.path.exists(p)]


def merken(pfad):
    """BOOST game import: remember this image so its songs go into the song library"""
    c = _cfg()
    liste = list(dict.fromkeys(list(c.get("musik_abbilder", [])) + [os.path.normpath(pfad)]))
    c["musik_abbilder"] = liste
    json.dump(c, open(CONFIG, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return liste


def ordner_standard():
    c = _cfg()
    if c.get("musik_ordner"):
        return list(c["musik_ordner"])
    out = []
    rom = c.get("rom_us")
    if rom:
        d = os.path.dirname(rom)
        out += [d, os.path.dirname(d)]
    return [d for d in dict.fromkeys(out) if d and os.path.isdir(d)]


def _cache_laden():
    try:
        return json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _cache_schreiben(c):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(c, open(CACHE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def disc_info(pfad):
    """(ID, title) of a GameCube image, or None"""
    try:
        with open(pfad, "rb") as f:
            kopf = f.read(0x60)
    except OSError:
        return None
    if len(kopf) < 0x60 or struct.unpack_from(">I", kopf, 0x1C)[0] != 0xC2339F3D:    # GameCube magic
        return None
    gid = kopf[:6].decode("ascii", "replace")
    titel = kopf[0x20:0x60].split(b"\0")[0].decode("shift_jis", "replace").strip()
    return gid, titel


def _liste(eintraege):
    """[(path, size)] -> music entries; GameCube ...L.dsp + ...R.dsp pairs become one stereo entry"""
    eintraege = [(p, g) for p, g in eintraege if os.path.splitext(p)[1].lower() in ENDUNGEN]
    namen = {p.lower() for p, g in eintraege}
    out = []
    for p, g in eintraege:
        low = p.lower()
        if low.endswith("r.dsp") and low[:-5] + "l.dsp" in namen:
            continue                                              # right half of a pair
        e = {"datei": p, "groesse": g, "format": os.path.splitext(p)[1][1:].upper()}
        if low.endswith("l.dsp") and low[:-5] + "r.dsp" in namen:
            e["paar"] = next(q for q, _ in eintraege if q.lower() == low[:-5] + "r.dsp")
        out.append(e)
    return out


def _musik_der_disc(pfad):
    with open(pfad, "rb") as f:
        eintraege = gcm.read_fst(f)
    return _liste([(p, s) for p, o, s in eintraege])


# ---- Wii (DolphinTool)
def _dolphin_tool():
    """DolphinTool: found or chosen in BOOST (config "dolphintool", boost/werkzeuge.py), else the old search"""
    import projconf
    t = projconf.get("dolphintool")
    if t and os.path.isfile(t):
        return t
    import importkette
    return importkette.dolphin_tool()


def _dt(*args):
    import subprocess
    t = _dolphin_tool()
    if not t:
        raise FileNotFoundError("DolphinTool wurde nicht gefunden. Es liegt im Dolphin-Ordner und wird für Wii-Discs und "
                                ".rvz-Abbilder gebraucht. In BOOST unter Bibliothek → Projekt & ROMs DolphinTool.exe auswählen.")
    return subprocess.run([t] + list(args), capture_output=True, text=True, errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _wii_info(pfad):
    """(ID, title) of a Wii image via DolphinTool, or None (GameCube images in .rvz etc. too: then 'gc')"""
    if not _dolphin_tool():
        return None
    r = _dt("header", "-i", pfad, "-j")
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return None
    gid = j.get("game_id") or j.get("gameID") or ""
    titel = j.get("internal_name") or j.get("name") or os.path.splitext(os.path.basename(pfad))[0]
    return (gid, titel, "Wii" if j.get("title_id") else "GameCube") if gid else None


def _wii_extrahieren(pfad, datei, ziel):
    """one file of the DATA partition -> ziel folder; returns the path of the file"""
    os.makedirs(ziel, exist_ok=True)
    r = _dt("extract", "-i", pfad, "-g", "-s", datei, "-o", ziel, "-q")
    f = os.path.join(ziel, "DATA", "files", *datei.split("/"))
    if not os.path.exists(f):
        raise FileNotFoundError("DolphinTool: %s nicht gelesen %s" % (datei, (r.stderr or "")[-200:]))
    return f


def _cvm_ordner(gid):
    return os.path.join(CACHE_DIR, gid)


def _musik_der_wii(pfad, gid, melde=None):
    r = _dt("extract", "-i", pfad, "-l", "-g")
    namen = [l.strip() for l in r.stdout.splitlines() if l.strip() and not l.startswith("///") and not l.strip().endswith("/")]
    out = _liste([(n, 0) for n in namen])
    for cvm in [n for n in namen if n.lower().endswith(".cvm")]:  # CRI container (Zero Gravity): copy its music once
        ziel = os.path.join(_cvm_ordner(gid), cvm.replace("/", "_"))
        if not os.path.isdir(ziel):
            import shutil
            sys.path.insert(0, os.path.join(HERE, "import_module"))
            import sega_riders
            tmp = os.path.join(CACHE_DIR, "_tmp")
            if melde:
                melde("entpacke %s (einmalig) ..." % cvm)
            try:
                f = _wii_extrahieren(pfad, cvm, tmp)
                teile = [t for t in sega_riders._cvm_dateien(f) if os.path.splitext(t[0])[1].lower() in ENDUNGEN]
                os.makedirs(ziel + ".tmp", exist_ok=True)
                with open(f, "rb") as h:
                    for name, off, size in teile:
                        h.seek(off)
                        z = os.path.join(ziel + ".tmp", *name.split("/"))
                        os.makedirs(os.path.dirname(z), exist_ok=True)
                        open(z, "wb").write(h.read(size))
                os.replace(ziel + ".tmp", ziel)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        for wurzel, _d, fs in os.walk(ziel):
            for n in sorted(fs):
                rel = os.path.relpath(os.path.join(wurzel, n), ziel).replace(os.sep, "/")
                out += _liste([(cvm + "/" + rel, os.path.getsize(os.path.join(wurzel, n)))])
    return out


# ---- 3DS (decrypted NCSD / NCCH)
def _ctr_info(pfad):
    import importkette
    try:
        k = importkette._ctr_kopf(pfad)
    except OSError:
        return None
    if not k or not k[1][0x18F] & 4:                              # not 3DS or still encrypted
        return None
    base, h = k
    code = h[0x150:0x160].split(b"\0")[0].decode("latin-1")
    return code, importkette._smdh_name(pfad, base, h) or code


def _romfs(pfad):
    import importkette
    return importkette.RomFS(pfad)


def _musik_des_3ds(pfad):
    r = _romfs(pfad)
    try:
        return _liste([(n, sz) for n, (o, sz) in sorted(r.files.items())])
    finally:
        r.f.close()


# ---- Wii U (decrypted game folder)
def _wiiu_info(pfad):
    if not (os.path.isdir(os.path.join(pfad, "content")) and os.path.exists(os.path.join(pfad, "meta", "meta.xml"))):
        return None
    import importkette
    try:
        i = importkette.erkennen(pfad)
    except ValueError:
        return None
    return i["id"], i["name"]


def _musik_der_wiiu(pfad):
    c = os.path.join(pfad, "content")
    out = []
    for wurzel, _d, fs in os.walk(c):
        for n in fs:
            if os.path.splitext(n)[1].lower() in ENDUNGEN:
                f = os.path.join(wurzel, n)
                out.append((os.path.relpath(f, c).replace(os.sep, "/"), os.path.getsize(f)))
    return _liste(sorted(out))


def _erkennen(pfad):
    """-> (ID, title, console) or None"""
    if os.path.isdir(pfad):
        i = _wiiu_info(pfad)
        return (i[0], i[1], "Wii U") if i else None
    low = pfad.lower()
    if low.endswith((".3ds", ".cci", ".cxi")):
        i = _ctr_info(pfad)
        return (i[0], i[1], "3DS") if i else None
    if low.endswith((".iso", ".gcm")):
        i = disc_info(pfad)
        if i:
            return i[0], i[1], "GameCube"
        try:
            with open(pfad, "rb") as f:
                f.seek(0x18)
                wii = f.read(4) == bytes.fromhex("5d1c9ea3")
        except OSError:
            return None
        return _wii_info(pfad) if wii else None
    return _wii_info(pfad)                                         # .wbfs .rvz .wia .gcz .ciso


def _musik_liste(pfad, info, melde=None):
    k = info[2]
    if k == "GameCube" and pfad.lower().endswith((".iso", ".gcm")):
        return _musik_der_disc(pfad)
    if k == "3DS":
        return _musik_des_3ds(pfad)
    if k == "Wii U":
        return _musik_der_wiiu(pfad)
    return _musik_der_wii(pfad, info[0], melde)


def _kandidaten(ordner):
    """image files and Wii U folders in these folders (Wii U: also one level down, e.g. ...\\Games\\<game>)"""
    for d in ordner:
        try:
            namen = sorted(os.listdir(d))
        except OSError:
            continue
        if _wiiu_info(d):
            yield d
            continue
        for n in namen:
            p = os.path.join(d, n)
            if os.path.isfile(p) and n.lower().endswith(ABBILD):
                yield p
            elif os.path.isdir(p) and os.path.exists(os.path.join(p, "meta", "meta.xml")):
                yield p


def _stempel(p):
    st = os.stat(p)
    if os.path.isdir(p):
        st = os.stat(os.path.join(p, "meta", "meta.xml"))
    return st.st_size, int(st.st_mtime)


def eintrag(p, cache, melde=None):
    """cache entry of one image (read when new or changed); None = no game"""
    try:
        groesse, zeit = _stempel(p)
    except OSError:
        return None, False
    c = cache.get(p)
    if c and c.get("groesse") == groesse and c.get("zeit") == zeit and c.get("v") == VERSION:
        return c, False
    info = _erkennen(p)
    if not info:
        c = {"v": VERSION, "groesse": groesse, "zeit": zeit, "kein_spiel": True, "dateien": []}
    else:
        if melde:
            melde("lese " + os.path.basename(p))
        try:
            dat = _musik_liste(p, info, melde)
        except (OSError, ValueError, FileNotFoundError) as e:
            dat, info = [], info
            if melde:
                melde("  nicht lesbar: %s" % e)
        c = {"v": VERSION, "id": info[0], "titel": info[1], "konsole": info[2], "groesse": groesse, "zeit": zeit, "dateien": dat}
    cache[p] = c
    return c, True


def spiele(ordner=None, melde=None):
    """every image with music: [{id, titel, konsole, pfad, datei_name, anzahl, gemerkt}]. Mods often keep the
    game's ID (Double Dash Extended = GM4P01) - so every image is listed on its own (file name shown)."""
    cache, neu, out = _cache_laden(), False, []
    gemerkt = set(abbilder_gemerkt())
    for p in dict.fromkeys(list(_kandidaten(ordner or ordner_standard())) + sorted(gemerkt)):
        c, n = eintrag(p, cache, melde)
        neu |= n
        if c and c.get("dateien"):
            out.append({"id": c["id"], "titel": c["titel"], "konsole": c.get("konsole", "GameCube"), "pfad": p,
                        "datei_name": os.path.basename(p), "anzahl": len(c["dateien"]), "gemerkt": p in gemerkt})
    if neu:
        _cache_schreiben(cache)
    return out


def dateien(pfad):
    """music files of one image (path from spiele())"""
    cache = _cache_laden()
    c, neu = eintrag(pfad, cache)
    if neu:
        _cache_schreiben(cache)
    if not c or c.get("kein_spiel"):
        raise FileNotFoundError("kein lesbares Spiel: %s" % pfad)
    return c["dateien"]


def finden(verweis, ordner=None):
    """image path for a reference {id, datei, groesse}: same ID and the file with the same size
    (a mod with the same ID but other music does not match). None = the user lacks the game.
    17.12. (user: "Discs anderer Regionen dürfen erkannt werden"): else the same game in another region."""
    return finden_info(verweis, ordner)[0]


def _gleiches_spiel(a, b):
    """GameCube/Wii disc IDs of the same game in another region: game code (3) + maker (2) equal, region letter not"""
    a, b = str(a or ""), str(b or "")
    return len(a) == len(b) == 6 and a != b and a[:3] == b[:3] and a[4:] == b[4:]


def finden_info(verweis, ordner=None):
    """-> (image path, other-region disc ID or None). Order: same ID + same size; then another region of the
    same game with the same file name - same size first (very likely the same song), then any size (the cut,
    loop / end, may then not fit: reported as "andere Fassung")."""
    liste = spiele(ordner)
    for s in liste:
        if s["id"] != verweis["id"]:
            continue
        for d in dateien(s["pfad"]):
            if d["datei"] == verweis["datei"] and (not verweis.get("groesse") or d["groesse"] == verweis["groesse"]):
                return s["pfad"], None
    andere = [s for s in liste if _gleiches_spiel(s["id"], verweis["id"])]
    for gleich_gross in (True, False):
        for s in andere:
            for d in dateien(s["pfad"]):
                if d["datei"] == verweis["datei"] and (not gleich_gross or not verweis.get("groesse") or d["groesse"] == verweis["groesse"]):
                    return s["pfad"], s["id"] + ("" if gleich_gross else "~")
    return None, None


def lesen(pfad, datei):
    """bytes of one file inside a game (path from spiele(), file from dateien())"""
    c = _cache_laden().get(pfad) or {}
    k = c.get("konsole") or "GameCube"
    if os.path.isdir(pfad):                                        # Wii U folder
        f = os.path.normpath(os.path.join(pfad, "content", *datei.split("/")))
        if not f.startswith(os.path.normpath(os.path.join(pfad, "content"))) or not os.path.isfile(f):
            raise FileNotFoundError(datei)
        return open(f, "rb").read()
    if k == "3DS":
        r = _romfs(pfad)
        try:
            if datei not in r.files:
                raise FileNotFoundError(datei)
            return r.read(datei)
        finally:
            r.f.close()
    if k == "Wii" or not pfad.lower().endswith((".iso", ".gcm")):
        m = [n for n in (x["datei"] for x in c.get("dateien", [])) if n == datei] + \
            [x["paar"] for x in c.get("dateien", []) if x.get("paar") == datei]
        if not m:
            raise FileNotFoundError(datei)
        teile = datei.split("/")
        for i, t in enumerate(teile):                              # inside a copied .cvm
            if t.lower().endswith(".cvm"):
                f = os.path.join(_cvm_ordner(c["id"]), "/".join(teile[:i + 1]).replace("/", "_"), *teile[i + 1:])
                return open(f, "rb").read()
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp(prefix="lied_", dir=os.path.join(ROOT, "work"))
        try:
            return open(_wii_extrahieren(pfad, datei, tmp), "rb").read()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    with open(pfad, "rb") as f:
        for name, off, size in gcm.read_fst(f):
            if name == datei:
                f.seek(off)
                return f.read(size)
    raise FileNotFoundError("%s nicht in %s" % (datei, os.path.basename(pfad)))


def main(a):
    if not a or a[0] not in ("spiele", "dateien", "lesen", "merken"):
        print(__doc__)
        return 1
    if a[0] == "spiele":
        for s in spiele(a[1:] or None, melde=print):
            print("%-8s %-10s %-40s %4d  %s" % (s["konsole"], s["id"], s["titel"][:40], s["anzahl"], s["pfad"]))
    elif a[0] == "merken":
        print(merken(a[1]))
    elif a[0] == "dateien":
        for d in dateien(a[1]):
            print("%-5s %10d  %s" % (d["format"], d["groesse"], d["datei"]))
    else:
        open(a[3], "wb").write(lesen(a[1], a[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
