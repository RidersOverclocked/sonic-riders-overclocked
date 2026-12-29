"""Begrenzung (corridor wall edges) of a track exactly as the export builds it - one calculation for the
Strecken-Editor and the export (19.12., user: "Der Streckeneditor soll immer genau das anzeigen, was im Spiel
landet." and "Alles nach dem Schnittpunkt der Begrenzungen soll entfernt werden ... Der Schnittpunkt muss aber
als separater Punkt hinzugefügt werden").

kanten(route, src) -> {"einheit": "route", "links": [[x, y, z], ...], "rechts": [...], "kp": [...],
                       "schnitte": [{"seite", "von", "bis", "kp_von", "kp_bis", "punkt"}]}
  route: the route object (also the editor's unsaved state), src: track folder (level.bin, level.json, tex).
  Coordinates like the route points (level units, height + LIFT). Every point from "von"+1 to "bis" of a cut
  equals "punkt" (the edge is cut at its crossing point and runs on from there): the editor draws the line
  from point to point and marks each "punkt".
  The floor comes from the saved level (ramp wedges, cut-outs, rails as on disk) - the course, widths and
  edge points from the given route.

Command line: python tools/begrenzung.py <track folder> [out.json]  (compares with <track>/begrenzung.json
of the last export when it exists)."""
import copy
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_seaside as es


_BODEN = {}          # floor cache: the floor choice depends on the course, widths (reach), shortcuts, rails, rings -
                     # not on the free / deleted edge points kl / kr / ol / or (dragging those is quick)


def _boden_schluessel(route, src, loop):
    import hashlib
    r = {k: v for k, v in route.items() if k != "points"}
    r["points"] = [{k: v for k, v in q.items() if k not in ("kl", "kr", "ol", "or")} for q in route["points"]]
    zeit = tuple(os.path.getmtime(os.path.join(src, f)) if os.path.exists(os.path.join(src, f)) else 0
                 for f in ("level.bin", "level.json", "route.json", "bauplan.json"))
    return hashlib.sha1(json.dumps([os.path.abspath(src), zeit, loop, r], sort_keys=True).encode()).hexdigest()


def kanten(route, src, loop=None, leise=True):
    route = copy.deepcopy(route)
    if loop is None:
        loop = not route.get("abschnitte")
    alt = es.SRC, es.ORIGINAL_KOLLISION, es.CUR_ROUTE
    puffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(puffer) if leise else contextlib.nullcontext():
            es.SRC = src
            schluessel = _boden_schluessel(route, src, loop)
            route["rail_paths"], _neu = es.schienen_frisch(route)
            sc = route.get("scale", 7)
            corr = es.Corridor(route, sc)
            corr.loop = loop
            es.CUR_ROUTE = route
            es.ORIGINAL_KOLLISION = bool(route.get("kollision_original"))
            floor = _BODEN.get(schluessel)
            if floor is None:
                _meta, tris, flags = es.load_level()
                short = es.kollision_abkuerzungen(route, corr, sc)
                floor, _sw, _d = es._boden_waehlen(tris, flags, corr, sc, short)
                if len(_BODEN) > 8:
                    _BODEN.clear()
                _BODEN[schluessel] = floor
            schnitte = []
            _P, seg, _tt, _wo, ed = es.wandkanten(corr, floor, schnitte)
    finally:
        es.SRC, es.ORIGINAL_KOLLISION, es.CUR_ROUTE = alt
    return es.begrenzung_daten(sc, ed, seg, schnitte)


def gleich(a, b, tol=0.01):
    """-> list of differences (empty = equal)"""
    d = []
    for k in ("links", "rechts"):
        if len(a[k]) != len(b[k]):
            d.append("%s: %d / %d Punkte" % (k, len(a[k]), len(b[k])))
            continue
        n = sum(1 for p, q in zip(a[k], b[k]) if max(abs(u - v) for u, v in zip(p, q)) > tol)
        if n:
            d.append("%s: %d Punkte abweichend" % (k, n))
    if a["kp"] != b["kp"]:
        d.append("kp abweichend")
    if len(a["schnitte"]) != len(b["schnitte"]):
        d.append("schnitte: %d / %d" % (len(a["schnitte"]), len(b["schnitte"])))
    return d


if __name__ == "__main__":
    src = os.path.abspath(sys.argv[1])
    r = json.load(open(os.path.join(src, "route.json"), encoding="utf-8"))
    k = kanten(r, src)
    if len(sys.argv) > 2:
        json.dump(k, open(sys.argv[2], "w", encoding="utf-8"))
    print("%s: links %d, rechts %d Punkte, %d Schnitte" % (os.path.basename(src), len(k["links"]), len(k["rechts"]), len(k["schnitte"])))
    for c in k["schnitte"]:
        print("  %s Kp %d-%d Schnittpunkt %s" % (c["seite"], c["kp_von"], c["kp_bis"], c["punkt"]))
    ex = os.path.join(src, "begrenzung.json")
    if os.path.exists(ex):
        d = gleich(k, json.load(open(ex, encoding="utf-8")))
        print("Vergleich mit Export:", "gleich" if not d else "; ".join(d))
