"""Keep what the user changed in the level editor when a track is built again (build_mkdd.py, build_set2.py).

User 2026-12-06: "Die Pfadfahrt und die Speed-Schienen kann ich auch im Editor bauen", Hyrule: "besser,
wenn ich einen Streckenverlauf festlege". Those scripts generate the course line, the rides, rails, ramps
and objects anew on every build - edits made in the editor would be lost.

Every generated field gets a fingerprint in route["auto_stempel"] (not "_..." - the editor drops keys
starting with "_" when it saves). On the next build a field whose content no longer matches its fingerprint
was changed in the editor: it is taken over as it is and marked "eigen" (stays the user's from then on).
Delete the entry in "auto_stempel" (or the whole key) to let the script generate the field again.
The fingerprint uses only the meaningful values, rounded (the editor rounds numbers when saving)."""
import hashlib
import json

FELDER = ("points", "rides", "rails", "ramps", "objects")
# fields no build script generates, written by tools / the editor into route.json: carried over unchanged on every
# build (2026-12-13: build_mkdd / build_set3 / build_import lost "boden_flicken" from tools/risse_finden.py)
BEHALTEN = ("vorschau_kamera", "boden_flicken", "ausschnitte", "auto_waende", "kollision_aus_optik", "forks", "ki_linie", "zaeune_entfernen", "zaun_stufen", "rampen_aus", "kollision_weg",
            "nebel_stufe", "licht_stufe", "nebel", "hintergrund", "sky_stage", "sky_replace",
            "schienen_enden_offen", "schienen_auslauf", "textur_ersetzen", "additiv_textur", "zaun_rand", "beschreibung", "weltenteile", "bruecken_aus")   # 25.12.: bruecken_aus = build_set2 (Hyrule)
EIGEN = "eigen"
# sky picker in the editor (BOOST, 14.12.): every change there writes "himmel_eigen": true. Then these fields come
# exactly from the old route.json on a rebuild - also their absence (standard) - and the source's values
# (import_quelle / spiel_quelle / Bauplan) do not apply. Without the mark nothing changes.
HIMMEL = ("sky_stage", "sky_replace", "sky", "nebel_stufe", "licht_stufe")
HIMMEL_MARKE = "himmel_eigen"


def himmel_uebernehmen(alt, route):
    """old route has the mark: the sky fields as there (absent = removed). -> True if applied"""
    if not (alt or {}).get(HIMMEL_MARKE):
        return False
    for f in HIMMEL:
        if f in alt:
            route[f] = alt[f]
        else:
            route.pop(f, None)
    route[HIMMEL_MARKE] = True
    return True


def _r(v, nd=1):
    return [round(float(x), nd) for x in v]


def _kern(feld, wert):
    wert = wert or []
    if feld == "points":
        return [_r(q["p"]) + _r([q.get("wl", 0), q.get("wr", 0)]) for q in wert]
    if feld == "rides":
        return [[_r(p) for p in rd.get("points", [])] for rd in wert]
    if feld == "rails":
        return [[_r(p) for p in r.get("points", [])] for r in wert]
    if feld == "ramps":
        return [_r(r.get("p", [])) + _r([r.get("heading", 0)]) + [r.get("type")] for r in wert]
    if feld == "objects":
        return [[o.get("type")] + _r(o.get("pos", []), 2) for o in wert]
    return wert


def stempel(feld, wert):
    return hashlib.sha1(json.dumps(_kern(feld, wert), sort_keys=True).encode()).hexdigest()[:16]


class Schutz:
    """alt: the route.json before this build ({} if none)"""

    def __init__(self, alt):
        self.alt = alt or {}
        self.st = dict(self.alt.get("auto_stempel") or {})

    def eigen(self, feld):
        """True: the user changed this field in the editor (or did so earlier)"""
        s = self.st.get(feld)
        if s == EIGEN:
            return True
        if feld == "ramps" and any(r.get("neigung_fest") for r in self.alt.get("ramps") or []):
            return True                        # 15.12.: slope / "quer" set in the editor (not part of the stamp)
        if s is None or feld not in self.alt:
            return False                       # never stamped: an old route, generated -> generate again
        return stempel(feld, self.alt[feld]) != s

    def wert(self, feld):
        return self.alt.get(feld)

    def abschliessen(self, route, selbst=()):
        """take over the user's fields, stamp the generated ones; prints what was kept.
        selbst: fields the script already built from the user's version (course line: the user's x/z
        and widths, heights from the floor profile) - only marked "eigen", not replaced"""
        neu, behalten = {}, []
        for f in FELDER:
            if self.eigen(f) and f in selbst:
                neu[f] = EIGEN
                behalten.append(f)
            elif self.eigen(f) and f in self.alt:
                route[f] = self.alt[f]
                neu[f] = EIGEN
                behalten.append(f)
            elif f in route:
                neu[f] = stempel(f, route[f])
        route["auto_stempel"] = neu
        if himmel_uebernehmen(self.alt, route):
            behalten.append("Himmel")
        for f in BEHALTEN:
            if f in self.alt and f not in route:
                route[f] = self.alt[f]
                behalten.append(f)
        # key order of the old route.json first (BOOST / tools add keys later, e.g. "vorschau_auto") -> a rebuild
        # without changes writes the same file
        reihe = [k for k in self.alt if k in route] + [k for k in route if k not in self.alt]
        alt_route = dict(route)
        route.clear()
        route.update((k, alt_route[k]) for k in reihe)
        if behalten:
            print("Aus dem Editor behalten:", ", ".join(behalten))
        return behalten


# ---- Baukasten tracks (design_tracks.write_track + tools/build_<track>.py), 2026-12-13 ----
# Toxic Factory: "Neu bauen" ran build_toxic.py, write_track made the course line anew and the script replaced
# objects / rails / shortcuts -> the user's edge points (kl/kr/ol/or), widths and objects were gone, a corridor
# wall folded across the road. Now an existing route.json wins: every field that is already there stays as it
# is; only pure script values (SKRIPT) are written anew, and new keys are added. To let the script make a field
# again: route["auto_stempel"][<field>] = "neu" (or env BAU_NEU=field,field). A copy of the old route.json goes to
# work/bau_sicherung/<track>/ before every build.
SKRIPT = ("scale", "units", "entwurf", "ramp_kickers", "uv_scroll")
_ALT = {}


def baukasten_vorher(track_dir):
    """remember the route.json before a Baukasten build (once per build; called by design_tracks.write_track)"""
    import os
    import time
    d = os.path.normcase(os.path.abspath(track_dir))
    if d in _ALT:
        return _ALT[d]
    p = os.path.join(track_dir, "route.json")
    alt = {}
    if os.path.exists(p):
        raw = open(p, "rb").read()
        alt = json.loads(raw.decode("utf-8"))
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        s = os.path.join(root, "work", "bau_sicherung", os.path.basename(os.path.normpath(track_dir)))
        os.makedirs(s, exist_ok=True)
        open(os.path.join(s, "route_%s.json" % time.strftime("%Y%m%d-%H%M%S")), "wb").write(raw)
    _ALT[d] = alt
    return alt


def baukasten_nachher(track_dir, route):
    """merge before the final json.dump of a Baukasten build script: the old route.json wins (see above)"""
    import os
    d = os.path.normcase(os.path.abspath(track_dir))
    alt = _ALT.pop(d, None)
    if not alt:
        return route
    st = dict(alt.get("auto_stempel") or {})
    neu = {f for f, v in st.items() if v == "neu"} | {f.strip() for f in os.environ.get("BAU_NEU", "").split(",") if f.strip()}
    behalten = []
    for k, v in alt.items():
        if k in SKRIPT or k in neu or k == "auto_stempel":
            continue
        if route.get(k) != v:
            behalten.append(k)
        route[k] = v
    if len(alt.get("points") or []) != len(route.get("points") or []):
        print("Hinweis: Kurslinie aus route.json behalten (%d Punkte), das Bauskript hätte %d erzeugt"
              % (len(alt.get("points") or []), len(route.get("points") or [])))
    if alt.get(HIMMEL_MARKE):                  # the old route wins anyway; a field the user set to standard stays away
        for f in HIMMEL:
            if f not in alt:
                route.pop(f, None)
    for f in neu:
        st.pop(f, None)
    if st:
        route["auto_stempel"] = st
    else:
        route.pop("auto_stempel", None)
    reihe = [k for k in alt if k in route] + [k for k in route if k not in alt]
    r2 = dict(route)
    route.clear()
    route.update((k, r2[k]) for k in reihe)
    if behalten:
        print("Aus route.json behalten (Editor-Stand):", ", ".join(behalten))
    if neu:
        print("Neu erzeugt (auf Wunsch):", ", ".join(sorted(neu)))
    return route
