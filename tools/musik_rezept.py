"""Music of a track's course-menu slot in a BOOST recipe (Teil B4, user 2026-12-12).

The music belongs to the course-menu slot (musik/musik.json slots "<key><R|L|D|U|A>"); a recipe takes
the music of the slot its track is on, as it is assigned at export time:
- song from a game the receiver may own: only a reference {id, datei, groesse[, paar]} + the cut
  (loop, level). The receiver makes the ADX again from his own disc in the Musik-Editor.
- own / downloaded file, and every SR Future song (a mod - nothing of it is passed on): only the
  song's name as a hint (user: "Möglichkeit 1, nur der Name als Hinweis"). No file, no hash, no path.
On import the entries go to musik/rezept_offen.json (not musik.json: an open Musik-Editor writes
musik.json as a whole; the build reads only musik.json, so the original music plays until the
receiver assigns a song in the Musik-Editor).

    python tools/musik_rezept.py ausfuhr 3-3        -> the entries a recipe of slot 3-3 would carry
    python tools/musik_rezept.py scan <datei.boost>  -> checks a recipe for audio data / music paths
"""
import json
import os
import re
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RICHTUNGEN = "RLDUA"
OFFEN = "rezept_offen.json"
AUDIO_ENDUNGEN = (".adx", ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus", ".ast", ".afc", ".dsp",
                  ".brstm", ".bcstm", ".bfstm", ".hps", ".aw")
SCHNITT_FELDER = ("start", "end", "loop", "loopAt", "norm", "gainDb", "fadeIn", "fadeOut")
ID_RX = re.compile(r"[A-Z0-9]{4,6}|CTR-[PN]-[A-Z0-9]{4}")   # 17.12.: + 3DS product code (musik_spiele._ctr_info)
PFAD_RX = re.compile(r"[A-Za-z0-9 _.()\[\]'&!+,-]+(/[A-Za-z0-9 _.()\[\]'&!+,-]+){0,8}")


class Unsicher(ValueError):
    pass


def musik_ordner():
    return _ORDNER[0] or os.environ.get("MUSIK_ORDNER") or os.path.join(ROOT, "musik")


_ORDNER = [None]          # set for one call by belegung() / belegung_einspielen() (BOOST test copies)
KEY_RX = re.compile(r"[0-9]{2}[XYZ]?")
BELEGUNG = "boost-musikbelegung"


def slot_key(platz):
    """"r-v" -> musik.json key: r-1 hero stage, r-2 Babylon stage, r-3..5 "<r>X/Y/Z" (as in the Musik-Editor)"""
    m = re.fullmatch(r"([1-8])-([1-5])", str(platz or ""))
    if not m:
        return None
    r, v = int(m.group(1)), int(m.group(2))
    return "%02d" % r if v == 1 else "%02d" % (r + 8) if v == 2 else "%02d%s" % (r, "XYZ"[v - 3])


def _name(text):
    """song name as a hint: no folders, no audio file ending, at most 80 characters"""
    t = re.split(r"[\\/]", str(text or ""))[-1]
    t = re.sub(r"\.(%s)$" % "|".join(e[1:] for e in AUDIO_ENDUNGEN), "", t.strip(), flags=re.I)
    t = re.sub(r"[\x00-\x1f:]", " ", t).strip()
    return t[:80] or "?"


def _laden(name):
    try:
        return json.load(open(os.path.join(musik_ordner(), name), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ausfuhr(platz):
    """-> (entries, games) for the recipe of a track on this slot; ([], []) without slot or music"""
    key = slot_key((platz or {}).get("platz") if isinstance(platz, dict) else platz)
    if not key:
        return [], []
    out, ids = _eintraege(key, _laden("musik.json").get("slots", {}), _laden("lieder.json").get("lieder", {}))
    return out, _spiele(ids)


def _eintraege(key, slots, lieder):
    """entries of one slot key (all five directions): game references + cut, own songs by name only"""
    out, ids = [], set()
    for d in RICHTUNGEN:
        s = slots.get(key + d)
        if not s:
            continue
        l = lieder.get(s.get("lied")) or {}
        name = _name(l.get("spitzname") or l.get("name") or s.get("name"))
        sp = s.get("spiel") or {}
        if sp.get("id") and sp["id"] != "FUTURE" and ID_RX.fullmatch(sp["id"]):
            e = {"richtung": d, "art": "spiel", "name": name,
                 "spiel": {k: sp[k] for k in ("id", "datei", "groesse", "paar") if k in sp}}
            if isinstance(s.get("schnitt"), dict):
                e["schnitt"] = {k: s["schnitt"][k] for k in SCHNITT_FELDER if k in s["schnitt"]}
                e["schnitt"]["loop"] = bool(s.get("loop"))
            ids.add(sp["id"])
        else:
            e = {"richtung": d, "art": "eigen", "name": name + (" (SR Future)" if _ist_future(s, l) else "")}
        out.append(e)
    return out, ids


def _ist_future(s, l):
    return (s.get("spiel") or {}).get("id") == "FUTURE" or "future" in str(l.get("gruppe") or "").lower() \
        or str(s.get("name", "")).startswith("Future ")


def _spiele(ids):
    if not ids:
        return []
    titel = {}
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import musik_spiele
        for g in musik_spiele.spiele():
            titel.setdefault(g.get("id"), g.get("titel"))
    except Exception:                                   # noqa: BLE001 - the title is only a hint
        pass
    return [{"id": i, "titel": _name(titel.get(i) or i)} for i in sorted(ids)]


# ------------------------------------------------------------------ check (positive list)
def pruefen(m):
    """music part of a recipe manifest; raises Unsicher on anything not in the positive list"""
    mus, sp = m.get("musik", []), m.get("musik_spiele", [])
    if not isinstance(mus, list) or not isinstance(sp, list) or len(mus) > len(RICHTUNGEN):
        raise Unsicher("Musikteil hat die falsche Form")
    seen = set()
    for e in mus:
        if not isinstance(e, dict) or set(e) - {"richtung", "art", "name", "spiel", "schnitt"}:
            raise Unsicher("unbekannte Angabe im Musikteil")
        if e.get("richtung") not in tuple(RICHTUNGEN) or e["richtung"] in seen:
            raise Unsicher("ungültige Richtung im Musikteil")
        seen.add(e["richtung"])
        if not isinstance(e.get("name"), str) or _name(e["name"]) != e["name"]:
            raise Unsicher("ungültiger Liedname im Musikteil")
        if e.get("art") == "eigen":
            if "spiel" in e or "schnitt" in e:
                raise Unsicher("eigene Datei mit Dateiangaben im Musikteil")
        elif e.get("art") == "spiel":
            s = e.get("spiel")
            if not isinstance(s, dict) or set(s) - {"id", "datei", "groesse", "paar"}:
                raise Unsicher("ungültiger Spiel-Verweis im Musikteil")
            if not ID_RX.fullmatch(str(s.get("id", ""))):
                raise Unsicher("ungültige Spiel-ID im Musikteil")
            for k in ("datei", "paar"):
                if k in s and not (isinstance(s[k], str) and PFAD_RX.fullmatch(s[k]) and ".." not in s[k]):
                    raise Unsicher("ungültige Spieldatei im Musikteil")
            if not isinstance(s.get("groesse"), int) or s["groesse"] < 0:
                raise Unsicher("ungültige Dateigröße im Musikteil")
            sch = e.get("schnitt", {})
            if not isinstance(sch, dict) or set(sch) - set(SCHNITT_FELDER) or \
                    any(not isinstance(v, (int, float, bool)) for v in sch.values()):
                raise Unsicher("ungültiger Schnitt im Musikteil")
        else:
            raise Unsicher("unbekannte Art im Musikteil")
    for g in sp:
        if not isinstance(g, dict) or set(g) - {"id", "titel"} or not ID_RX.fullmatch(str(g.get("id", ""))) \
                or not isinstance(g.get("titel"), str) or _name(g["titel"]) != g["titel"]:
            raise Unsicher("ungültige Spielangabe im Musikteil")
    return m


# ------------------------------------------------------------------ content scan of a whole recipe
_KOEPFE = ((b"\x80\x00", b"(c)CRI"), (b"ID3", None), (b"OggS", None), (b"fLaC", None), (b"RIFF", b"WAVE"),
           (b"STRM", None), (b"RSTM", None), (b"CSTM", None), (b"FSTM", None), (b" HALPST", None))
_TEXT_RX = re.compile(rb"(?i)(musik[/\\]|quellen[/\\]|lieder[/\\]|\b[a-z]:[/\\]|\.(mp3|wav|flac|ogg|m4a)\b)")


def _audio(data):
    if data[:2] == b"\x80\x00" and b"(c)CRI" in data[:0x1000]:
        return "ADX"
    for kopf, zusatz in _KOEPFE[1:]:
        if data.startswith(kopf) and (zusatz is None or zusatz in data[:16]):
            return kopf.decode("latin1").strip()
    if len(data) > 4 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0 and data[1] & 0x06 \
            and any(t in data[:0x1000] for t in (b"Xing", b"Info", b"LAME", b"Lavf")):   # MPEG frame + encoder tag
        return "MP3"
    if b"(c)CRI" in data:
        return "ADX"
    return None


def scan(datei_oder_zip):
    """-> list of findings (empty = clean): audio data in any member, music paths / drive paths in the text"""
    if not isinstance(datei_oder_zip, zipfile.ZipFile) and not zipfile.is_zipfile(datei_oder_zip):
        data = open(datei_oder_zip, "rb").read()             # a single JSON file (music assignment)
        n = os.path.basename(datei_oder_zip)
        out = [f"{n}: enthält {a}-Daten" for a in [_audio(data)] if a]
        out += [f"{n}: Pfad oder Dateiname „{t}“" for t in sorted({x[0].decode("latin1") for x in _TEXT_RX.findall(data)})]
        return out
    z = datei_oder_zip if isinstance(datei_oder_zip, zipfile.ZipFile) else zipfile.ZipFile(datei_oder_zip)
    out = []
    for n in z.namelist():
        if n.lower().endswith(AUDIO_ENDUNGEN):
            out.append(f"{n}: Audiodatei")
            continue
        data = z.read(n)
        a = _audio(data)
        if a:
            out.append(f"{n}: enthält {a}-Daten")
        if n.endswith(".json"):
            for t in sorted({x[0].decode("latin1") for x in _TEXT_RX.findall(data)}):
                out.append(f"{n}: Pfad oder Dateiname „{t}“")
    return out


# ------------------------------------------------------------------ import
def einspielen(manifest, platz, strecke, melde=print):
    """recipe music -> musik/rezept_offen.json for the receiver's slot (musik.json stays as it is)"""
    mus = manifest.get("musik") or []
    if not mus:
        return 0
    key = slot_key(platz)
    if not key:
        melde("Musik: die Strecke liegt auf keinem Menüplatz - Musik aus der Bauanleitung nicht übernommen")
        return 0
    pruefen(manifest)
    p = os.path.join(musik_ordner(), OFFEN)
    try:
        offen = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        offen = {}
    offen.setdefault("version", 1)
    o = offen.setdefault("offen", {})
    titel = {g["id"]: g["titel"] for g in manifest.get("musik_spiele", [])}
    for e in mus:
        x = dict(e, strecke=strecke)
        if e["art"] == "spiel":
            x["spiel_titel"] = titel.get(e["spiel"]["id"], e["spiel"]["id"])
        o[key + e["richtung"]] = x
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(offen, f, indent=1, ensure_ascii=False)
    os.replace(tmp, p)
    melde(f"Musik: {len(mus)} Lied(er) für Platz {platz} vorgemerkt - im Musik-Editor zuordnen "
          f"(bis dahin läuft die Originalmusik)")
    return len(mus)


# ------------------------------------------------------------------ whole music assignment (laptop test, 13.12.)
# user 2026-12-13: "Ja, soll sie." - the music of every slot (also the original slots 1-1 ... 8-2, which no recipe
# carries) as one file. Same rules as B4: game songs by reference, own songs by name, no audio; importing only notes
# the songs in rezept_offen.json, musik.json is never written.
def belegung(ordner=None):
    """-> the assignment file (dict) of the music folder"""
    import time
    _ORDNER[0] = ordner
    try:
        slots = _laden("musik.json").get("slots", {})
        lieder = _laden("lieder.json").get("lieder", {})
    finally:
        _ORDNER[0] = None
    plaetze, ids = {}, set()
    for key in sorted({k[:-1] for k in slots if k[-1:] in RICHTUNGEN and KEY_RX.fullmatch(k[:-1])}):
        e, i = _eintraege(key, slots, lieder)
        if e:
            plaetze[key], ids = e, ids | i
    return {"format": BELEGUNG, "version": 1, "erstellt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "plaetze": plaetze, "musik_spiele": _spiele(ids)}


def belegung_pruefen(d):
    """positive list for an assignment file; raises Unsicher"""
    if not isinstance(d, dict) or d.get("format") != BELEGUNG or set(d) - {"format", "version", "erstellt", "plaetze", "musik_spiele"}:
        raise Unsicher("keine Musikbelegung von BOOST")
    if not isinstance(d.get("version"), int) or d["version"] > 1:
        raise Unsicher("Musikbelegung einer neueren BOOST-Fassung")
    if not isinstance(d.get("erstellt", ""), str) or len(d.get("erstellt", "")) > 40:
        raise Unsicher("ungültiges Datum")
    pl = d.get("plaetze")
    if not isinstance(pl, dict) or len(pl) > 64:
        raise Unsicher("Musikbelegung hat die falsche Form")
    for k, e in pl.items():
        if not KEY_RX.fullmatch(str(k)):
            raise Unsicher("ungültiger Platz in der Musikbelegung")
        pruefen({"musik": e, "musik_spiele": d.get("musik_spiele", [])})
    return d


def belegung_einspielen(d, ordner=None, melde=print):
    """assignment file -> rezept_offen.json (notes only); slots already holding that song are skipped -> count"""
    belegung_pruefen(d)
    _ORDNER[0] = ordner
    try:
        slots = _laden("musik.json").get("slots", {})
        lieder = _laden("lieder.json").get("lieder", {})
        p = os.path.join(musik_ordner(), OFFEN)
    finally:
        _ORDNER[0] = None
    try:
        offen = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        offen = {}
    offen.setdefault("version", 1)
    o = offen.setdefault("offen", {})
    titel = {g["id"]: g["titel"] for g in d.get("musik_spiele", [])}
    n = gleich = 0
    for key, eintraege in d["plaetze"].items():
        hier = {e["richtung"]: e for e in _eintraege(key, slots, lieder)[0]}
        for e in eintraege:
            h = hier.get(e["richtung"])
            if h and h.get("art") == e["art"] and h.get("name") == e["name"] and \
                    (e["art"] == "eigen" or {k: h["spiel"].get(k) for k in ("id", "datei")} == {k: e["spiel"].get(k) for k in ("id", "datei")}):
                gleich += 1                             # this slot already plays that song
                continue
            x = dict(e, strecke="Musikbelegung", herkunft="belegung")
            if e["art"] == "spiel":
                x["spiel_titel"] = titel.get(e["spiel"]["id"], e["spiel"]["id"])
            o[key + e["richtung"]] = x
            n += 1
    if n:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(offen, f, indent=1, ensure_ascii=False)
        os.replace(tmp, p)
    melde(f"Musikbelegung: {n} Lied(er) vorgemerkt, {gleich} schon so belegt")
    return n, gleich


def main(a):
    if len(a) == 2 and a[0] == "ausfuhr":
        e, s = ausfuhr(a[1])
        print(json.dumps({"musik": e, "musik_spiele": s}, indent=1, ensure_ascii=False))
        return 0
    if len(a) == 2 and a[0] == "scan":
        f = scan(a[1])
        print("\n".join(f) if f else "sauber: keine Audiodaten, keine Musikpfade")
        return 1 if f else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
