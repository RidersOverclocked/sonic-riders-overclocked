"""BOOST: a Riders track from an imported place (Wii / 3DS / Wii U, tools/importkette.py).

The place's own course data (kurse/*.json of the same group: driving line, checkpoints, start) gives the
course line, its main collision the floor - the same building steps as the Double Dash courses
(tools/build_mkdd.py: look without collision, game collision as invisible floor, walls, rings / item boxes /
dash panels along the course, air refill, lap scaled to about 3600 Riders units).

    python tools/build_import.py anlegen <spiel-key> <ort-ebene> "<Name>" <region 1-8> [himmel]
    python tools/build_import.py <ordner>                 rebuild (BOOST "Neu bauen")
    python tools/build_import.py liste                    places with a course line

The track folder holds import_quelle.json (game, place, collision, course data); the editor's own changes
(course line, ramps, rails, objects) stay across rebuilds like for every built track (editor_schutz).
"""
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_mkdd as bm  # noqa: E402

ROOT = bm.ROOT
LIB = bm.LIB

# KCL surface types (Mario Kart Wii / 7: type = attribute & 0x1F) that are no floor: fall boundary,
# cannon activator, recalculation, sound / effect / item triggers, invisible walls
KCL_KEIN_BODEN = (0x0D, 0x10, 0x11, 0x12, 0x18, 0x1A, 0x1B, 0x1F)
MIN_DREIECKE = 500                      # smaller "places" are effect meshes, not a whole course


def _index(key):
    return json.load(open(os.path.join(LIB, "_" + key, "index.json")))


def _kurs(key, gruppe):
    """course data file of the group with a driving line (race course before battle)"""
    kdir = os.path.join(LIB, "_" + key, "kurse")
    beste = None
    for f in sorted(os.listdir(kdir)) if os.path.isdir(kdir) else []:
        try:
            k = json.load(open(os.path.join(kdir, f), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (k.get("verbund") or k.get("gruppe")) != gruppe or not (k.get("fahrlinie") or k.get("checkpoints")):
            continue
        if beste is None or ("battle" in beste[0].lower() and "battle" not in f.lower()):
            beste = (f, k)
    return beste


def liste(key=None):
    """-> [(spiel, ort-ebene, gruppe, kursdatei, dreiecke)] places with course data"""
    out = []
    for d in sorted(os.listdir(LIB)):
        if not d.startswith("_") or (key and d != "_" + key) or not os.path.exists(os.path.join(LIB, d, "index.json")):
            continue
        k = d[1:]
        try:
            ix = _index(k)
        except (OSError, ValueError):
            continue
        for lv, e in ix.items():
            if not e.get("ort") or not e.get("gruppe") or e.get("gc_von"):   # reduced copies are used automatically
                continue
            if e.get("triangles", 0) < MIN_DREIECKE:            # effect helpers (caustics, floor lights)
                continue
            ku = _kurs(k, e.get("verbund") or e["gruppe"])
            if ku:
                out.append((k, lv, e.get("verbund") or e["gruppe"], ku[0], e.get("triangles", 0)))
    return out


def _hauptlinie(k, start):
    """driving line groups (start, anzahl, nach) -> one loop: from the group nearest the start, always the
    longest following group, until a group repeats"""
    pts = np.array([p["pos"] for p in k["fahrlinie"]], float)
    wege = k.get("fahrlinie_wege") or [{"start": 0, "anzahl": len(pts), "nach": [0]}]
    wege = [w for w in wege if w.get("anzahl")]
    if not wege:
        return pts
    laenge = [float(np.linalg.norm(np.diff(pts[w["start"]:w["start"] + w["anzahl"]], axis=0), axis=1).sum())
              for w in wege]
    g = min(range(len(wege)), key=lambda i: np.linalg.norm(
        pts[wege[i]["start"]:wege[i]["start"] + wege[i]["anzahl"]][:, [0, 2]] - start[[0, 2]], axis=1).min())
    weg = []
    while g not in weg and 0 <= g < len(wege):
        weg.append(g)
        nach = [h for h in wege[g].get("nach") or [] if 0 <= h < len(wege)]
        if not nach:
            break
        g = max(nach, key=lambda h: laenge[h])
    return np.concatenate([pts[wege[i]["start"]:wege[i]["start"] + wege[i]["anzahl"]] for i in weg])


def bol_aus_kurs(k):
    """course data (kurse/*.json) -> the dictionary build_mkdd expects from a .bol file"""
    st = (k.get("start") or [{}])[0]
    cps = k.get("checkpoints") or []
    if cps and "links" in cps[0]:                        # KMP: left / right points (x, z)
        L = np.array([[c["links"][0], 0.0, c["links"][1]] for c in cps])
        R = np.array([[c["rechts"][0], 0.0, c["rechts"][1]] for c in cps])
    elif cps and "pos" in cps[0]:                        # MK8 lap path: centre + width
        L, R = [], []
        for i, c in enumerate(cps):
            p = np.array(c["pos"], float)
            q = np.array(cps[(i + 1) % len(cps)]["pos"], float)
            t = q - p
            t[1] = 0
            t /= np.linalg.norm(t) or 1.0
            n = np.array([-t[2], 0.0, t[0]]) * float(c.get("breite", 20.0)) / 2
            L.append(p + n)
            R.append(p - n)
        L, R = np.array(L), np.array(R)
    else:                                                # driving line only: its own width or 30
        fl = k["fahrlinie"]
        L = np.array([[p["pos"][0], 0.0, p["pos"][2] + 15 * p.get("breite", 1.0)] for p in fl])
        R = np.array([[p["pos"][0], 0.0, p["pos"][2] - 15 * p.get("breite", 1.0)] for p in fl])
    start = np.array(st.get("pos") or (k.get("fahrlinie") or [{"pos": [0, 0, 0]}])[0]["pos"], float)
    gegner = _hauptlinie(k, start) if k.get("fahrlinie") else np.zeros((0, 3))
    return {"start": {"pos": list(start)}, "links": L, "rechts": R, "gegner": gegner,
            "gegner_gruppe": np.zeros(len(gegner), int), "gegner_link": np.zeros(len(gegner), int),
            "objekte": []}


def _typ_kcl(t):
    try:
        return int(t[4:8], 16) & 0x1F
    except ValueError:
        return -1


def spezifikation(q):
    """import_quelle.json -> entry for build_mkdd.bauen"""
    key, ort = q["spiel"], q["ort"]
    ix = _index(key)
    e = ix.get(ort) or {}
    gruppe = e.get("verbund") or e.get("gruppe")
    kol = q.get("kollision")
    if not kol:                                          # main collision of the group (reduced copy if any)
        kands = [(v.get("haupt", False), v.get("triangles", 0), n) for n, v in ix.items()
                 if n.endswith("_kollision") and (v.get("verbund") or v.get("gruppe")) == gruppe
                 and not v.get("gc_von")]
        if not kands:
            raise ValueError("Zu %s gibt es keine Kollision in der Bibliothek." % ort)
        kol = max(kands)[2]
    ku = _kurs(key, gruppe)
    if not ku:
        raise ValueError("Zu %s gibt es keine Kursdaten (Fahrlinie / Checkpunkte)." % ort)
    lib = os.path.join(LIB, "_" + key, ort + "_gc") if os.path.isdir(os.path.join(LIB, "_" + key, ort + "_gc")) \
        else os.path.join(LIB, "_" + key, ort)
    kurs = ku[1]
    kcl = kurs.get("format") in ("KMP", "MK8 BYAML")
    return {"lib_pfad": lib, "kol_pfad": os.path.join(LIB, "_" + key, kol), "ordner": q["ordner"],
            "name": q["name"], "region": int(q["region"]), "himmel": q.get("himmel", "tag"), "arc": ort,
            "typ": _typ_kcl if kcl else (lambda t: -1), "kein_boden": KCL_KEIN_BODEN if kcl else (),
            "bol": bol_aus_kurs(kurs), "auto_items": True,
            "quelle_text": "%s:%s" % (key, ort),
            "quelle": {"spiel": key, "ort": ort, "kurs": ku[0], "erzeugt_von": "tools/build_import.py"},
            # 13.12.: "sky_stage" (sky dome of another stage, e.g. 2 for region 3 = Egg Factory, indoors) and
            # "original": ["panels", "rampen"] (the source game's boost panels / ramps get their function, no auto ramps)
            "sky_stage": q.get("sky_stage"), "sky_replace": q.get("sky_replace"), "original": tuple(q.get("original") or ()),
            "original_keil": dict(q.get("original_keil") or {}),
            "optik_aus_kollision": q.get("optik_aus_kollision"),
            "himmel_kuppel": q.get("himmel_kuppel"),
            # 14.12.: fixed models of the source course's objects (KMP GOBJ), see build_mkdd.kmp_objekte
            "objekt_modelle": q.get("objekt_modelle"), "band_linie": q.get("band_linie"), "kmp_objekte": kurs.get("objekte") if q.get("objekt_modelle") else None,
            # 14.12.: fog / light / clear colour per track (export_seaside.nebel_licht)
            **{f: q.get(f) for f in ("nebel_stufe", "licht_stufe", "nebel", "hintergrund") if q.get(f)}}      # sky dome as part of the map (Egg Factory slots draw no sky group)      # visible floor where only collision exists (13.12.)      # wedge height per original ramp id (13.12.)


def bauen(ordner, ziel_ordner=None, eingaben_ordner=None):
    """ziel_ordner / eingaben_ordner: see tools/bauweg.py (default: strecken/<ordner>)"""
    import bauweg
    if ziel_ordner or eingaben_ordner:
        ordner = bauweg.ziel_vorbereiten(ordner, ziel_ordner, eingaben_ordner)   # absolute path
    q = json.load(open(os.path.join(LIB, ordner, "import_quelle.json"), encoding="utf-8"))
    q["ordner"] = ordner
    return _bauen_mit(spezifikation(q))


def _bauen_mit(spez):
    key = "__import__"
    bm.KURSE[key] = spez
    try:
        return bm.bauen(key)
    finally:
        bm.KURSE.pop(key, None)


def anlegen(key, ort, name, region, himmel="tag"):
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
                  .replace("ß", "ss")).strip("_") or "strecke"
    d = os.path.join(LIB, slug)
    if os.path.exists(d):
        raise ValueError("Es gibt schon eine Strecke mit diesem Ordnernamen (%s)." % slug)
    os.makedirs(d)
    json.dump({"spiel": key, "ort": ort, "name": name, "region": int(region), "himmel": himmel},
              open(os.path.join(d, "import_quelle.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    bauen(slug)
    return slug


def main(a):
    if a and a[0] == "liste":
        for k, lv, g, kf, n in liste(a[1] if len(a) > 1 else None):
            print("%-14s %-70s %7d Dreiecke  %s" % (k, lv, n, kf))
    elif len(a) >= 5 and a[0] == "anlegen":
        print("Angelegt:", anlegen(a[1], a[2], a[3], a[4], a[5] if len(a) > 5 else "tag"))
    elif a and a[0] not in ("liste", "anlegen"):
        import bauweg
        namen, ziel, eingaben = bauweg.cli(a)
        for n in namen:
            bauen(n, ziel, eingaben)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
