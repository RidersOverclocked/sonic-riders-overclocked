"""Cut-outs ("Ausschnitte") in a copied original track ("Weg 2", step 5, 2026-12-12; WISSEN 10.29).

The same route field as for our own tracks (tools/ausschnitt.py, editor Flächen -> Ausschnitte):
  route["ausschnitte"] = [{"form": "kasten" | "umriss", ..., "modus": "schneiden" | "ganz", "auskleiden", "boden",
                           "textur"}]
A copy is in Riders units (scale 1), the shapes are computed by ausschnitt.formen / ausschnitt.anwenden as before.

Applied by build_original_kopie.bauen to every archive (n, nM, nV), BEFORE areas / models are appended:
- map look: the triangles of the original map models (0x64-0x69, 0xA5-0xA7) inside the shape go out of their
  display list (gno_cut.entfernen, the rest of the model stays byte-exact); with "schneiden" the pieces that stay
  outside are appended again with the triangle's own material (gno_append).
- collision: original triangles of 0x71 (track + gimmicks) and 0x72 (camera) inside the shape -> kollision_weg;
  with "schneiden" the outside pieces -> kollision_neu (same type / sub type / kind, same file).
- lining ("auskleiden", box only): look + collision as areas (flaechen_kopie: walls / ceiling = obstacle,
  floor = ground), see auskleidung().

anwenden(groups, route) -> (report, extra kollision_weg, extra kollision_neu); groups changed in place.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ausschnitt  # noqa: E402
import collision  # noqa: E402
import gno_append  # noqa: E402
import gno_cut  # noqa: E402
import gno_read  # noqa: E402
import kollision_kopie  # noqa: E402
import rail_model  # noqa: E402

SC = 1.0                                    # a copy is in Riders units


def vorhanden(route):
    return bool((route or {}).get("ausschnitte"))


def _arrays(tris):
    nt = len(tris)
    pos = np.array([[p for p, _uv, _c in t] for t in tris], np.float32).reshape(nt, 3, 3)
    uv = np.array([[x for _p, uv, _c in t for x in uv] for t in tris], np.float32).reshape(nt, 6)
    col = np.array([[x for _p, _uv, c in t for x in c] for t in tris], np.float32).clip(0, 255).astype(np.uint8).reshape(nt, 12)
    return pos, col, uv, np.zeros(nt, np.uint8)


def _karte(groups, aus):
    """cut the map models -> (removed, pieces appended)"""
    models, _arc = rail_model._map_files(groups)
    weg_n = neu_n = 0
    for g, i in models:
        b = g["files"][i]
        listen = gno_cut.dreiecke(b)
        alle = [(L["pl"], j, t) for L in listen for j, t in enumerate(L["tris"])]
        if not alle:
            continue
        pos, col, uv, flg = _arrays([t for _pl, _j, t in alle])
        weg, neu = ausschnitt.anwenden(pos, col, uv, flg, aus, SC)
        if not weg.any():
            continue
        w = {}
        for k in np.nonzero(weg)[0]:
            pl, j, _t = alle[k]
            w.setdefault(pl, set()).add(j)
        b2 = gno_cut.entfernen(b, w)
        meshes = []
        if neu:
            r = gno_read.read_gno(b)
            info = {L["pl"]: L for L in listen}
            by = {}
            for src, P, C, U in neu:
                L = info[alle[src][0]]
                by.setdefault(L["pl"], []).append(tuple((tuple(map(float, P[k])), tuple(int(x) for x in C[k]),
                                                         tuple(map(float, U[k]))) for k in range(3)))
            for pl, tl in by.items():
                mt = r["materials"][info[pl]["mat"]]
                if not mt["texmap"]:
                    continue                             # untextured material: the piece is left out
                tex = int.from_bytes(mt["texmap"][4:8], "big")
                meshes.append({"tris": tl, "tex": tex, "desc": mt["desc"], "texmap": mt["texmap"],
                               "mtype": info[pl]["mtype"]})
                neu_n += len(tl)
        b2 = gno_append.append_meshes(b2, meshes)
        files = list(g["files"])
        files[i] = b2
        g["files"] = files
        weg_n += int(weg.sum())
    return weg_n, neu_n


def _kollision(groups, aus):
    """-> (kollision_weg entries, kollision_neu entries) for the original collision files"""
    weg_ids, neu = [], []
    for key, blob in kollision_kopie.dateien(groups).items():
        ids, tris, attrs = [], [], []
        for mi, m in enumerate(collision.read(blob)):
            for ti, t in enumerate(m["tris"]):
                ids.append((mi, ti))
                tris.append(tuple((tuple(p), (0.0, 0.0), (255, 255, 255, 255)) for p in t))
                attrs.append((m["attr"], m["kind"]))
        if not tris:
            continue
        pos, col, uv, flg = _arrays(tris)
        weg, stuecke = ausschnitt.anwenden(pos, col, uv, flg, aus, SC)
        for k in np.nonzero(weg)[0]:
            weg_ids.append([key, ids[k][0], ids[k][1]])
        by = {}
        for src, P, _C, _U in stuecke:
            by.setdefault(attrs[src], []).append([[float(v) for v in P[k]] for k in range(3)])
        for (attr, kind), tl in sorted(by.items()):
            neu.append({"typ": attr >> 16, "untertyp": attr & 0xFFFF, "kind": kind, "datei": key, "tris": tl})
    return weg_ids, neu


def anwenden(groups, route):
    aus = (route or {}).get("ausschnitte") or []
    if not aus:
        return {}, [], []
    karte_weg, karte_neu = _karte(groups, aus)
    kweg, kneu = _kollision(groups, aus)
    rep = {"karte_weg": karte_weg, "karte_stuecke": karte_neu, "kollision_weg": len(kweg),
           "kollision_stuecke": sum(len(e["tris"]) for e in kneu)}
    return rep, kweg, kneu


def auskleidung(route):
    """lining of boxes as area triangles for flaechen_kopie: [(texture name, png path, kind, ((p, uv, rgba) x3))]"""
    out = []
    for a in (route or {}).get("ausschnitte") or ():
        for name, T, U, fl in ausschnitt.auskleidung(a, SC):
            png = ausschnitt.textur_datei(name, route)
            kind = "boden" if fl == 0 else "hindernis"
            out.append((name, png, kind, tuple((tuple(map(float, T[k])), tuple(map(float, U[k])), (255, 255, 255, 255))
                                              for k in range(3))))
    return out


def probe(ordner):
    """offline: apply to the original archive in memory, count map / collision triangles before and after"""
    import paths
    route = json.load(open(os.path.join(ordner, "route.json")))
    st = route["basis_original"]
    groups, _c = paths.load_stage(os.path.join(kollision_kopie.ROOT, "extracted_us", "files", str(st)))
    def karte_n(gs):
        models, _a = rail_model._map_files(gs)
        return sum(len(m["tris"]) for g, i in models for m in gno_read.read_gno(g["files"][i])["meshes"])
    vor = karte_n(groups)
    rep, kweg, kneu = anwenden(groups, route)
    nach = karte_n(groups)
    print(f"Karte: {vor} -> {nach} Dreiecke (-{rep['karte_weg']} +{rep['karte_stuecke']} Schnittstücke)")
    print(f"Kollision: -{rep['kollision_weg']} Original-Dreiecke, +{rep['kollision_stuecke']} Schnittstücke")
    return nach == vor - rep["karte_weg"] + rep["karte_stuecke"]


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "probe":
        sys.exit(0 if probe(a[1] if os.path.isdir(a[1]) else os.path.join(kollision_kopie.ROOT, "strecken", a[1])) else 1)
    else:
        print(__doc__)
