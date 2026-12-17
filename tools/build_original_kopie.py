"""Original track as an own track ("Weg 2", user 2026-12-12: "Ich weiß nicht, was andere Nutzer mit den
Originalstrecken machen werden. Nur weil ich die Originalstrecken behalten möchte, heißt es nicht, dass jeder es
so machen wird."). Mode B "original as base": the original stage archives (n, nM, nV) are the base, kept
byte-exact; only what the editor changed is rebuilt / appended. Plan: side-session notes
plan_original_als_eigene_strecke.md, WISSEN 10.20.

    python tools/build_original_kopie.py anlegen <stage 1-16> [--frisch] [--ordner <name>]
    python tools/build_original_kopie.py <ordner> [<archive>] [--ziel <dir>]   build -> work/us/stages/<archive>{,M,V}
    python tools/build_original_kopie.py pruefen <ordner> [<archive>] [--ziel <dir>]   unchanged copy == original?
    (--ordner / <ordner> may be absolute paths, e.g. a test folder outside strecken/; --ziel: archives go there
    instead of work/us/stages - 2026-12-13, plan "jede Strecke als Bauanleitung" 6a)
    python tools/build_original_kopie.py aussehen <ordner>          receiver: level.bin/tex/... from his own disc

Recipe (no game data): route.json + basis.json only. AUSSEHEN files and tex/ come from the receiver's own
original folder (import_riders), see aussehen(). In the build (build_overclocked.build_rides) a kopie_* folder
is allowed on its own home slot only (region-1 / region-2 of its stage), other slots are skipped with a note.

Folder strecken/kopie_<nn>_<name>/: level.bin/level.json/tex/sky.png/menu_preview.png (the look, as for the
original folder - from import_riders on the receiver's machine), route.json (like an original's, but
"basis_original": <stage> instead of "original"), basis.json (game id, stage, archive sizes + SHA-1 of the
original files: the recipe only names them, the receiver's own disc provides them).

Step 5 (2026-12-12): route "ausschnitte" (cut-outs) in the original map and collision, see ausschnitt_kopie.py.
Step 6 (2026-12-12): changed route points -> only the changed stretches of 0xD2 / 0xDC, see kurslinie_kopie.py.
Step 3 (2026-12-12): route "models" / "flaechen" into the map and the collision, see flaechen_kopie.py.
Step 2 (2026-12-12): collision as an editor level in kollision/ and route fields kollision_weg / kollision_neu,
see kollision_kopie.py.
Step 0 (2026-12-12): objects (0x131) and rails (0xCA) as export_original; nothing changed -> the original files are
copied as they are (byte-identical). Later steps: collision, faces / models, boundaries, ramps, cut-outs, course line.
"""
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_riders  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRECKEN = os.path.join(ROOT, "strecken")
ROM_FILES = import_riders.ROM_FILES
SPIEL_ID = "GXEE8P"                    # Sonic Riders (USA)
SFX = ("", "M", "V")
AUSSEHEN = ("level.bin", "level.json", "sky.png", "menu_preview.png", "modi.json")


def _name(st):
    return import_riders.TRACKS[st].lower().replace(" ", "_")


def _sha1(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()


def anlegen(st, frisch=False, ordner=None):
    """copy of strecken/original_<nn>_* (its route = the user's edits so far; --frisch: the game's route)"""
    src = import_riders.folder(st)
    if not os.path.exists(os.path.join(src, "level.bin")):
        import_riders.import_stage(st)
    ordner = ordner or "kopie_%02d_%s" % (st, _name(st))
    dst = os.path.join(STRECKEN, ordner)
    if os.path.exists(dst):
        raise SystemExit("Ordner gibt es schon: " + dst)
    os.makedirs(dst)
    for f in AUSSEHEN:
        if os.path.exists(os.path.join(src, f)):
            shutil.copy2(os.path.join(src, f), dst)
    if os.path.isdir(os.path.join(src, "tex")):
        shutil.copytree(os.path.join(src, "tex"), os.path.join(dst, "tex"))
    if frisch:
        route = _route_aus_spiel(st)
    else:
        route = json.load(open(os.path.join(src, "route.json")))
    route.pop("original", None)
    route["basis_original"] = st
    route["name"] = import_riders.TRACKS[st] + " (Copy)"      # 17.12. user: release all English
    json.dump(route, open(os.path.join(dst, "route.json"), "w"), indent=1)
    basis = {"version": 1, "spiel_id": SPIEL_ID, "stufe": st, "archive": {}}
    for s in SFX:
        p = os.path.join(ROM_FILES, str(st) + s)
        basis["archive"][str(st) + s] = {"groesse": os.path.getsize(p), "sha1": _sha1(p)}
    json.dump(basis, open(os.path.join(dst, "basis.json"), "w"), indent=1)
    import kollision_kopie
    kollision_kopie.ebene(dst, st)
    print("angelegt:", os.path.relpath(dst, ROOT), "(Route", "aus dem Spiel)" if frisch else "aus " + os.path.basename(src) + ")")
    return dst


def aussehen(ordner):
    """receiver side of a recipe: check basis.json against his disc, then copy the look (level.bin, level.json,
    sky / menu pictures, tex/) from strecken/original_<nn>_* (imported from his own ROM if missing)"""
    ordner = ordner if os.path.isdir(ordner) else os.path.join(STRECKEN, ordner)
    st = _basis_pruefen(ordner)
    src = import_riders.folder(st)
    if not os.path.exists(os.path.join(src, "level.bin")):
        import_riders.import_stage(st)
    for f in AUSSEHEN:
        if os.path.exists(os.path.join(src, f)):
            shutil.copy2(os.path.join(src, f), ordner)
    if os.path.isdir(os.path.join(src, "tex")):
        shutil.copytree(os.path.join(src, "tex"), os.path.join(ordner, "tex"), dirs_exist_ok=True)
    import kollision_kopie
    kollision_kopie.ebene(ordner, st)
    print("Aussehen aus", os.path.basename(src), "->", os.path.basename(ordner))


def _route_aus_spiel(st):
    """route.json as import_riders writes it for a fresh import (no editor changes)"""
    import paths
    import struct
    groups, _c = paths.load_stage(os.path.join(ROM_FILES, str(st)))
    G = {g["id"]: g["files"] for g in groups}
    route = {"version": 1, "units": "riders", "scale": 1, "name": import_riders.TRACKS[st],
             "points": [], "sections": [], "ramps": [], "rides": [], "rails": [], "objects_auto": False}
    if G.get(0xD2):
        route["points"] = import_riders.course_route(G[0xD2][0])
    if G.get(0x131):
        route["objects"] = import_riders.layout_objects(G[0x131][0])
    if G.get(0xCA):
        try:
            route["rails"] = [{"points": [[round(v, 3) for v in p] for p in q["points"]],
                               "speed": struct.unpack_from(">H", q["tail"], 2)[0] or 240}
                              for q in paths.read_paths(G[0xCA][0]) if len(q["points"]) > 1 and q["points"][0][1] > -5000]
        except AssertionError:
            pass
    return route


def _basis_pruefen(ordner):
    basis = json.load(open(os.path.join(ordner, "basis.json")))
    st = basis["stufe"]
    for name, soll in basis["archive"].items():
        p = os.path.join(ROM_FILES, name)
        if not os.path.exists(p) or os.path.getsize(p) != soll["groesse"] or _sha1(p) != soll["sha1"]:
            raise SystemExit("Original-Datei %s passt nicht zur Bauanleitung (andere Disc?)" % name)
    return st


def bauen(ordner, archiv=None, ziel=None):
    """-> report dict; writes <ziel or work/us/stages>/<archiv>{,M,V} (default: the stage's own name)"""
    import export_original
    import flaechen_kopie
    import kollision_kopie
    import paths
    ordner = ordner if os.path.isdir(ordner) else os.path.join(STRECKEN, ordner)
    st = _basis_pruefen(ordner)
    archiv = archiv or str(st)
    out = os.path.join(ziel or os.path.join(ROOT, "work", "us", "stages"), archiv)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    route = json.load(open(os.path.join(ordner, "route.json")))
    objekte = export_original.is_edited(ordner, st)
    import ausschnitt_kopie
    kol = kollision_kopie.geaendert(route) or flaechen_kopie.vorhanden(route) or ausschnitt_kopie.vorhanden(route)
    import kurslinie_kopie
    linie = kurslinie_kopie.geaendert(route, st)       # step 6: course line / AI line changed in the editor
    kol = kol or linie
    if not objekte:
        for s in SFX:
            shutil.copyfile(os.path.join(ROM_FILES, str(st) + s), out + s)
        if not kol:
            print(f"{os.path.basename(ordner)} -> {archiv}: unverändert, Original-Dateien übernommen")
            return {"unveraendert": True}
        rep = {}
    else:
        rep = export_original.export(ordner, archiv, st, ziel)
    rep["unveraendert"] = False
    if kol:      # step 3: areas / models into the map (flaechen_kopie.py), step 2: collision (kollision_kopie.py)
        for s in SFX:
            groups, comp = paths.load_stage(out + s)
            # step 5: cut-outs first (original map + collision), then the appended areas / models / lining
            rep_a, aweg, aneu = ausschnitt_kopie.anwenden(groups, route)
            if rep_a:                                   # nM / nV have no map: keep the largest numbers
                alt = rep.get("ausschnitte", {})
                rep["ausschnitte"] = {k: max(v, alt.get(k, 0)) for k, v in rep_a.items()}
            n, neu = flaechen_kopie.anhaengen(groups, route)
            weg = [list(x) for x in dict.fromkeys(tuple(x) for x in list(route.get("kollision_weg") or []) + aweg)]
            r2 = dict(route, kollision_weg=weg, kollision_neu=list(route.get("kollision_neu") or []) + neu + aneu)
            rep["kollision"] = kollision_kopie.anwenden(groups, r2)
            rep["flaechen"] = max(rep.get("flaechen", 0), n)
            if linie:                                   # step 6: only the changed stretches of 0xD2 / 0xDC
                rep["kurslinie"] = kurslinie_kopie.anwenden(groups, route, st)
            paths.save_stage(out + s, groups, comp)
        if linie:
            kl = rep["kurslinie"]
            print(f"  Kurslinie: {len(kl['stuecke'])} geänderte Stücke, verschobene Punkte Kurs {kl.get('kurs', 0)}, "
                  f"KI {kl.get('ki', 0)} (Abzweige und Ideallinie bleiben)")
        print(f"{os.path.basename(ordner)} -> {archiv}: Kollision "
              + ("unverändert" if not rep["kollision"] else "")
              + ", ".join(f"{k} -{a} +{b}" for k, (a, b) in rep["kollision"].items())
              + (f", {rep['flaechen']} Dreiecke Flächen/Modelle in der Karte" if rep["flaechen"] else "")
              + (", Ausschnitte: Karte -{karte_weg} +{karte_stuecke}, Kollision -{kollision_weg} +{kollision_stuecke}"
                 .format(**rep["ausschnitte"]) if rep.get("ausschnitte") else ""))
    return rep


def pruefen(ordner, archiv=None, ziel=None):
    """compare the built archives with the original: file bytes and unpacked contents per group"""
    import paths
    ordner = ordner if os.path.isdir(ordner) else os.path.join(STRECKEN, ordner)
    st = _basis_pruefen(ordner)
    archiv = archiv or str(st)
    ok = True
    for s in SFX:
        a, b = os.path.join(ROM_FILES, str(st) + s), os.path.join(ziel or os.path.join(ROOT, "work", "us", "stages"), archiv + s)
        gleich = open(a, "rb").read() == open(b, "rb").read()
        ga, _c = paths.load_stage(a)
        gb, _c = paths.load_stage(b)
        anders = [hex(x["id"]) for x, y in zip(ga, gb) if (x["id"], x["first"], x["files"]) != (y["id"], y["first"], y["files"])]
        if len(ga) != len(gb):
            anders.append("Gruppenzahl %d/%d" % (len(ga), len(gb)))
        print(f"{archiv + s}: Datei {'byte-gleich' if gleich else 'anders'}, Inhalt "
              + ("gleich" if not anders else "anders in " + ", ".join(anders)))
        ok = ok and not anders
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    _ziel = None
    if "--ziel" in a:
        i = a.index("--ziel")
        _ziel = os.path.abspath(a[i + 1])
        del a[i:i + 2]
    if a and a[0] == "anlegen":
        o = a[a.index("--ordner") + 1] if "--ordner" in a else None
        anlegen(int(a[1]), frisch="--frisch" in a, ordner=o)
    elif a and a[0] == "aussehen":
        aussehen(a[1])
    elif a and a[0] == "pruefen":
        sys.exit(0 if pruefen(a[1], a[2] if len(a) > 2 else None, _ziel) else 1)
    elif a:
        bauen(a[0], a[1] if len(a) > 1 else None, _ziel)
    else:
        print(__doc__)
