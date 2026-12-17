"""ISO fingerprint: a small JSON list of a GameCube ISO (header, apploader, DOL, FST and every file with size + SHA-1)
and a comparison of two such lists, grouped by track slot, music, menu and code.

Use (python or BOOST.exe --run):
  iso_fingerabdruck.py liste     <iso> [-o liste.json] [--schnell]
  iso_fingerabdruck.py vergleich <a.json> <b.json> [-o bericht.md] [--bauanleitungen <ordner>]

Purpose (13.12.2026, work/veroeffentlichung/LAPTOP-TEST.md): a second PC that has only BOOST.exe, the recipes
(bauanleitungen/*.boost) and its own discs builds the ISO; both lists are compared file by file.
The list holds no paths of this PC: only the ISO file name, the slot names (zielplaetze.json) and the music slot
file names (musik/musik.json). --schnell skips the SHA-1 of the whole ISO (saves reading 1.4 GB once more).
HD textures live outside the ISO (Dolphin Load folder) and are never part of the comparison.
"""
import datetime
import hashlib
import json
import os
import re
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMAT = "iso-fingerabdruck"


def boost_version():
    """BOOST's version number from boost/version.py (one place); "" if it cannot be read"""
    try:
        g = {}
        exec(open(os.path.join(ROOT, "boost", "version.py"), encoding="utf-8").read(), g)
        return g.get("VERSION", "")
    except OSError:
        return ""
SUFFIXES = "XYZW"                     # variant 3, 4, 5, 6 (zielplaetze.SUFFIXES)
REGION_NAMES = ["Metal City", "Splash Canyon", "Egg Factory", "Green Cave", "Sand Ruins", "Babylon Garden",
                "Digital Dimension", "SEGA Carnival", "Night Chase", "Red Canyon", "Ice Factory", "White Cave",
                "Dark Desert", "Sky Road", "Babylon Guardian", "SEGA Illusion"]


def _sha1(data):
    return hashlib.sha1(data).hexdigest()


def _read(f, off, size):
    f.seek(off)
    return f.read(size)


def _dol_size(head):
    """main.dol size from its header: end of the last of 7 text + 11 data sections"""
    offs = struct.unpack_from(">18I", head, 0)
    sizes = struct.unpack_from(">18I", head, 0x90)
    return max([0x100] + [o + s for o, s in zip(offs, sizes) if s])


def _plaetze():
    """slot -> {strecke, name} of this project (zielplaetze.json); names only, no paths"""
    try:
        import zielplaetze
        cfg = zielplaetze.load()
        return {"sets": cfg.get("sets"), "plaetze": {k: {"strecke": v.get("strecke"), "name": v.get("name")}
                                                     for k, v in sorted(cfg["plaetze"].items()) if v.get("strecke")}}
    except Exception as e:                     # noqa: BLE001 - the list works without it
        return {"fehler": "zielplaetze.json nicht lesbar: %s" % e}


def _musik():
    """music slot -> file name from musik/musik.json (as build_overclocked.music_slots reads it); names only"""
    p = os.environ.get("MUSIK_JSON") or os.path.join(ROOT, "musik", "musik.json")
    if not os.path.exists(p):
        return {}
    try:
        cfg = json.load(open(p, encoding="utf-8"))
        return {k: os.path.basename(s.get("file", "")) for k, s in sorted(cfg.get("slots", {}).items())}
    except Exception as e:                     # noqa: BLE001
        return {"fehler": "musik.json nicht lesbar: %s" % e}


def liste(iso, schnell=False, melde=print):
    f = open(iso, "rb")
    size = os.path.getsize(iso)
    head = _read(f, 0, 0x2440)
    gid = head[:6].decode("ascii", "replace")
    titel = head[0x20:0x400].split(b"\0")[0].decode("shift_jis", "replace")
    dol_off, fst_off, fst_size = struct.unpack_from(">III", head, 0x420)
    ap_size, ap_trailer = struct.unpack(">II", _read(f, 0x2454, 8))
    ap = _read(f, 0x2440, 0x20 + ap_size + ap_trailer)
    dol_head = _read(f, dol_off, 0x100)
    dol = _read(f, dol_off, _dol_size(dol_head))
    fst = _read(f, fst_off, fst_size)
    dateien = []
    eintraege = gcm.read_fst(f)
    for i, (name, off, n) in enumerate(eintraege):
        dateien.append({"pfad": name, "groesse": n, "sha1": _sha1(_read(f, off, n))})
        if melde and i % 250 == 0:
            melde("  %d/%d Dateien ..." % (i, len(eintraege)))
    out = {
        "format": FORMAT, "version": 1,
        "erstellt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "boost_version": boost_version(),
        "iso": {"name": os.path.basename(iso), "groesse": size},
        "kopf": {"spielkennung": gid, "disc": head[6], "version": head[7], "titel": titel,
                 "boot_bin_sha1": _sha1(head[:0x440]), "bi2_sha1": _sha1(head[0x440:0x2440])},
        "apploader": {"groesse": len(ap), "sha1": _sha1(ap)},
        "dol": {"offset": dol_off, "groesse": len(dol), "sha1": _sha1(dol)},
        "fst": {"offset": fst_off, "groesse": fst_size, "sha1": _sha1(fst), "dateien": len(dateien)},
        "dateien": dateien,
        "plaetze": _plaetze(),
        "musik": _musik(),
    }
    if not schnell:
        h = hashlib.sha1()
        f.seek(0)
        while True:
            b = f.read(1 << 24)
            if not b:
                break
            h.update(b)
        out["iso"]["sha1"] = h.hexdigest()
    return out


# ------------------------------------------------------------------------------------------------ comparison

def _slot_key(stage, suffix):
    """('2', 'X') -> '2-3'; ('10', '') -> '2-2'; ('3', '') -> '3-1'; story stages -> None"""
    stage = int(stage)
    if suffix:
        return "%d-%d" % (stage, SUFFIXES.index(suffix) + 3) if 1 <= stage <= 8 else None
    if 1 <= stage <= 8:
        return "%d-1" % stage
    if 9 <= stage <= 16:
        return "%d-2" % (stage - 8)
    return None


STAGE_RE = re.compile(r"^(\d+)([XYZW]?)(M|V|TE|TJ)?$")
MUSIC_RE = re.compile(r"^M(\d\d)([XYZW]?)([ADLRU])\.ADX$", re.I)
MENU_RE = re.compile(r"^(GMF|GNF|GTS|LK|MEXP|ME$|MB$|TG|TS|SVR|SVB|AS$|EVDM$|opening\.bnr$)|\.SFD$", re.I)
CODE = {"_Main.rel"}


def gruppe(pfad):
    """(group, slot or None) of an ISO file"""
    name = pfad.rsplit("/", 1)[-1]
    m = STAGE_RE.match(name)
    if m:
        return "strecke", _slot_key(m.group(1), m.group(2))
    m = MUSIC_RE.match(name)
    if m:
        return "musik", _slot_key(m.group(1), m.group(2))
    if name in CODE:
        return "code", None
    if MENU_RE.search(name):
        return "menue", None
    return "sonstiges", None


def _rezepte(ordner):
    """slot -> {strecke, name, musik: {richtung: art}} of all recipes in the folder"""
    out = {}
    if not ordner or not os.path.isdir(ordner):
        return out
    for fn in sorted(os.listdir(ordner)):
        if not fn.endswith(".boost"):
            continue
        try:
            m = json.loads(zipfile.ZipFile(os.path.join(ordner, fn)).read("strecke.boost.json"))
        except Exception:                      # noqa: BLE001
            continue
        platz = (m.get("platz") or {}).get("platz")
        if platz:
            out[platz] = {"datei": fn, "strecke": m.get("strecke"), "name": (m.get("platz") or {}).get("name"),
                          "musik": {x.get("richtung"): x.get("art") for x in m.get("musik") or []}}
    return out


def _belegung(ordner):
    """music key ('01', '09', '01X') -> {richtung: art} from bauanleitungen/Musikbelegung.json (BOOST Musik-Editor
    „Musikbelegung speichern“, format boost-musikbelegung); None if there is no such file"""
    p = os.path.join(ordner or "", "Musikbelegung.json")
    if not ordner or not os.path.isfile(p):
        return None
    try:
        d = json.load(open(p, encoding="utf-8"))
        if d.get("format") != "boost-musikbelegung":
            return None
        return {k: {e.get("richtung"): e.get("art") for e in v} for k, v in (d.get("plaetze") or {}).items()}
    except Exception:                          # noqa: BLE001
        return None


def _slot_name(slot, plaetze):
    if not slot:
        return "Story/Tutorial-Stufen"
    p = (plaetze.get("plaetze") or {}).get(slot)
    if p:
        return "%s %s" % (slot, p.get("name") or p.get("strecke"))
    r, v = (int(x) for x in slot.split("-"))
    if v <= 2:
        return "%s %s (Original)" % (slot, REGION_NAMES[r - 1 + (8 if v == 2 else 0)])
    return "%s (leer)" % slot


def vergleich(a, b, rezept_ordner=None):
    """-> (markdown text, counts)"""
    rezepte = _rezepte(rezept_ordner)
    beleg = _belegung(rezept_ordner)
    pa = a.get("plaetze") or {}
    fa = {d["pfad"]: d for d in a["dateien"]}
    fb = {d["pfad"]: d for d in b["dateien"]}
    hb = {}
    for d in b["dateien"]:
        hb.setdefault((d["groesse"], d["sha1"]), []).append(d["pfad"])
    ha = {}
    for d in a["dateien"]:
        ha.setdefault((d["groesse"], d["sha1"]), []).append(d["pfad"])

    zeilen = []                                    # (group, slot, path, status, explanation)
    for p in sorted(set(fa) | set(fb)):
        da, db = fa.get(p), fb.get(p)
        grp, slot = gruppe(p)
        if da and db and (da["sha1"], da["groesse"]) == (db["sha1"], db["groesse"]):
            zeilen.append((grp, slot, p, "gleich", ""))
            continue
        if da and not db:
            anders = hb.get((da["groesse"], da["sha1"]))
            status = "gleich, anderer Name (%s)" % ", ".join(anders) if anders else "fehlt in B"
        elif db and not da:
            anders = ha.get((db["groesse"], db["sha1"]))
            status = "gleich, anderer Name (%s)" % ", ".join(anders) if anders else "nur in B"
        else:
            status = "abweichend (%d / %d Bytes)" % (da["groesse"], db["groesse"])
        zeilen.append((grp, slot, p, status, _erklaerung(grp, slot, p, status, rezepte, beleg)))

    # system parts
    sys_zeilen = []
    for teil, schluessel in (("Kopf (boot.bin)", ("kopf", "boot_bin_sha1")), ("bi2.bin", ("kopf", "bi2_sha1")),
                             ("Apploader", ("apploader", "sha1")), ("main.dol", ("dol", "sha1")),
                             ("FST", ("fst", "sha1")), ("ganze ISO", ("iso", "sha1"))):
        va, vb = a.get(schluessel[0], {}).get(schluessel[1]), b.get(schluessel[0], {}).get(schluessel[1])
        if va is None or vb is None:
            sys_zeilen.append((teil, "nicht verglichen (Liste mit --schnell)"))
        else:
            sys_zeilen.append((teil, "gleich" if va == vb else "abweichend"))

    n_gleich = sum(1 for z in zeilen if z[3] == "gleich" or z[3].startswith("gleich,"))
    abw = [z for z in zeilen if not (z[3] == "gleich" or z[3].startswith("gleich,"))]
    unerwartet = [z for z in abw if z[4].startswith("UNERWARTET")]
    erwartet = [z for z in abw if not z[4].startswith("UNERWARTET")]
    folge = any(z[0] in ("musik", "strecke") for z in abw)

    L = ["# ISO-Vergleich", "",
         "- A: `%s` (%s, %s)" % (a["iso"]["name"], a["kopf"]["spielkennung"], a["erstellt"]),
         "- B: `%s` (%s, %s)" % (b["iso"]["name"], b["kopf"]["spielkennung"], b["erstellt"]),
         "- Bauanleitungen für die Erklärung: %d (%s)" % (len(rezepte), ", ".join(sorted(rezepte)) or "keine"),
         "- Musikbelegung.json: %s" % ("%d Plätze" % len(beleg) if beleg is not None else "keine"),
         "", "**Ergebnis:** %d Dateien gleich, %d erwartbar verschieden, **%d unerwartet**."
         % (n_gleich, len(erwartet), len(unerwartet)), "",
         "HD-Texturen liegen außerhalb der ISO (Dolphin-Ordner Load) und gehören nicht in diesen Vergleich.", "",
         "## Systemteile", ""]
    for teil, st in sys_zeilen:
        hinweis = ""
        if st == "abweichend" and teil in ("main.dol", "FST", "ganze ISO", "Kopf (boot.bin)"):
            hinweis = (" – Folge der Abweichungen unten (Musik-Tabelle im DOL, Dateiliste/Lagen in der FST)"
                       if folge else " – **UNERWARTET**: keine Strecken-/Musikabweichung, die das erklärt")
        L.append("- %s: %s%s" % (teil, st, hinweis))
    if unerwartet:
        L += ["", "## Unerwartet", ""] + ["- `%s` (%s): %s – %s" % (p, _slot_name(s, pa) if g in ("strecke", "musik") else g,
                                                                    st, e) for g, s, p, st, e in unerwartet]
    L += ["", "## Nach Gruppen", ""]
    for grp, titel in (("strecke", "Strecken (Plätze)"), ("musik", "Musik"), ("menue", "Menü, Bilder, Videos"),
                       ("code", "Code"), ("sonstiges", "Sonstiges (Originaldateien)")):
        g = [z for z in zeilen if z[0] == grp]
        if not g:
            continue
        ng = sum(1 for z in g if z[3] == "gleich" or z[3].startswith("gleich,"))
        L.append("### %s – %d von %d gleich" % (titel, ng, len(g)))
        if grp in ("strecke", "musik"):
            slots = sorted({z[1] or "" for z in g}, key=lambda s: [int(x) for x in s.split("-")] if s else [99])
            for s in slots:
                gs = [z for z in g if (z[1] or "") == s]
                bad = [z for z in gs if not (z[3] == "gleich" or z[3].startswith("gleich,"))]
                L.append("- **%s**: %s" % (_slot_name(s or None, pa),
                                           "alles gleich (%d)" % len(gs) if not bad else
                                           "%d von %d verschieden" % (len(bad), len(gs))))
                for _g, _s, p, st, e in bad:
                    L.append("  - `%s`: %s%s" % (p, st, " – " + e if e else ""))
        else:
            for _g, _s, p, st, e in g:
                if not (st == "gleich" or st.startswith("gleich,")):
                    L.append("- `%s`: %s%s" % (p, st, " – " + e if e else ""))
        L.append("")
    return "\n".join(L) + "\n", {"gleich": n_gleich, "erwartbar": len(erwartet), "unerwartet": len(unerwartet)}


def _erklaerung(grp, slot, pfad, status, rezepte, beleg=None):
    if grp == "strecke":
        if slot and slot.endswith(("-1", "-2")):
            return "UNERWARTET: Originalstrecke (die Originale bleiben unangetastet)"
        if slot and slot not in rezepte:
            return "erwartbar: für Platz %s gibt es keine Bauanleitung" % slot
        return "UNERWARTET: Platz %s hat die Bauanleitung %s" % (slot, rezepte.get(slot, {}).get("datei", "?"))
    if grp == "musik":
        m = MUSIC_RE.match(pfad.rsplit("/", 1)[-1])
        richtung = m.group(3).upper() if m else None
        if status.startswith("gleich"):
            return ""
        if slot and not slot.endswith(("-1", "-2")) and not rezepte.get(slot):
            return "erwartbar: für Platz %s gibt es keine Bauanleitung" % slot
        art = None
        if beleg is not None and m:
            art = (beleg.get(m.group(1) + m.group(2).upper()) or {}).get(richtung)
        if art is None and rezepte.get(slot):
            art = rezepte[slot]["musik"].get(richtung)
        if art == "eigen":
            return "erwartbar: Lied steht in Bauanleitung/Musikbelegung nur als Name"
        if art is None:
            if slot and slot.endswith(("-1", "-2")) and beleg is None:
                return "erwartbar: Lied der Originalstrecke kommt aus musik/ (keine Musikbelegung.json)"
            if beleg is None and not rezepte.get(slot):
                return "erwartbar: für Platz %s gibt es keine Bauanleitung" % slot
            if beleg is None:
                return "erwartbar: Bauanleitung hat für diese Richtung kein Lied"
            return "UNERWARTET: Platz/Richtung fehlt in der Musikbelegung"
        if status.startswith(("fehlt", "nur in")):
            return ("vermutlich erwartbar: gleiche Lieder teilen sich eine Datei, der Name hängt davon ab, "
                    "welche Plätze belegt sind – Inhalt prüfen")
        return "UNERWARTET: Lied kommt als Spiel-Verweis (Bauanleitung/Musikbelegung)"
    if grp == "code":
        return "Folge: Code enthält Platz- und Musiktabellen; erwartbar, wenn dort etwas abweicht"
    if grp == "menue":
        return "prüfen: Menü/Kursbilder hängen an Platznamen und Kursbildern der belegten Plätze"
    return "UNERWARTET: Originaldatei"


def main(argv):
    if len(argv) >= 2 and argv[0] == "liste":
        iso = argv[1]
        out = argv[argv.index("-o") + 1] if "-o" in argv else os.path.splitext(os.path.basename(iso))[0] + ".fingerabdruck.json"
        d = liste(iso, schnell="--schnell" in argv)
        json.dump(d, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%s: %d Dateien, Spielkennung %s -> %s" % (d["iso"]["name"], len(d["dateien"]),
                                                        d["kopf"]["spielkennung"], out))
        return 0
    if len(argv) >= 3 and argv[0] == "vergleich":
        a = json.load(open(argv[1], encoding="utf-8"))
        b = json.load(open(argv[2], encoding="utf-8"))
        for x, n in ((a, argv[1]), (b, argv[2])):
            if x.get("format") != FORMAT:
                print("%s ist keine Fingerabdruck-Liste" % n)
                return 2
        ordner = argv[argv.index("--bauanleitungen") + 1] if "--bauanleitungen" in argv else os.path.join(ROOT, "bauanleitungen")
        text, n = vergleich(a, b, ordner)
        out = argv[argv.index("-o") + 1] if "-o" in argv else None
        if out:
            open(out, "w", encoding="utf-8").write(text)
        else:
            sys.stdout.reconfigure(encoding="utf-8")
            print(text)
        print("gleich %(gleich)d | erwartbar %(erwartbar)d | unerwartet %(unerwartet)d" % n
              + (" -> %s" % out if out else ""))
        return 1 if n["unerwartet"] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
