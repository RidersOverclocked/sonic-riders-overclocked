"""Collision of a copied original track ("Weg 2", step 2, 2026-12-12; WISSEN 10.23).

Read side (for the Strecken-Editor, read only): the original collision (0x71 file 0 = track, 0x71 file 1.. = gimmicks,
0x72 = camera) is written as an extra level in the editor format into <folder>/kollision/ (level.bin + level.json,
one layer per surface type, one material per type, colour = type) plus kollision/index.json: for every triangle in
level.bin order its origin [file, mesh, triangle] and attr / kind.

    python tools/kollision_kopie.py ebene <folder>          write kollision/ (also done by build_original_kopie anlegen)
    python tools/kollision_kopie.py probe <folder>          offline check: apply route fields, read back, count

Write side (route.json of the copy, applied by build_original_kopie.bauen to all three archives n / nM / nV):
  "kollision_weg": [["71/0", mesh, tri], ...]              remove original triangles (ids from index.json)
  "kollision_neu": [{"typ": 1, "untertyp": 0, "kind": 0, "datei": "71/0",
                     "tris": [[[x,y,z],[x,y,z],[x,y,z]], ...]}, ...]
                                                          new triangles, as own small meshes (MESH_GRID cells)
Files without changes keep their original bytes. Changed files are rewritten with collision.write (triangle lists,
normals and bounding spheres recomputed) - the format our own tracks use.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collision  # noqa: E402
import paths  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = "kollision"
MESH_GRID = 120.0          # new triangles: one mesh per grid cell (xz) and type - small spheres, cheap checks
MESH_MAX = 240             # ... and at most this many triangles per mesh (originals: up to 522)

TYPEN = {0: "fahrbahn", 1: "wand", 2: "todesebene", 3: "offroad", 4: "boost", 5: "rampe_ff", 6: "rampe_bf",
         8: "halfpipe", 9: "sprungflaeche", 0x11: "fliegerampe", 0x23: "eis"}
FARBEN = {0: (150, 150, 150), 1: (230, 60, 50), 2: (40, 40, 40), 3: (150, 110, 60), 4: (60, 200, 255),
          5: (255, 210, 40), 6: (255, 140, 20), 8: (170, 90, 230), 9: (240, 140, 210), 0x11: (120, 230, 90),
          0x23: (190, 240, 255)}
KAMERA = (90, 90, 220)


def typ_name(typ):
    return TYPEN.get(typ, "typ_%02x" % typ)


def dateien(groups):
    """{"71/0": blob, "71/1": blob, ..., "72/0": blob} of a loaded stage archive"""
    out = {}
    for gid in (0x71, 0x72):
        for g in groups:
            if g["id"] == gid:
                for i, b in enumerate(g["files"]):
                    if b and len(b) >= 8 and b[:4] == b"\x01\x01\x00\x01":
                        out["%x/%d" % (gid, i)] = b
    return out


def ebene(ordner, stufe=None):
    """write <ordner>/kollision/ (level.bin/level.json/index.json) from the original archive of the stage"""
    import export_level
    if stufe is None:
        stufe = json.load(open(os.path.join(ordner, "basis.json")))["stufe"]
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(stufe)))
    tris, ids = [], []
    for key, blob in dateien(groups).items():
        kamera = key.startswith("72/")
        for mi, m in enumerate(collision.read(blob)):
            typ, sub = m["attr"] >> 16, m["attr"] & 0xFFFF
            name = "kamera" if kamera else typ_name(typ)
            mat = "kollision_" + name
            rgb = KAMERA if kamera else FARBEN.get(typ, (255, 0, 255))
            for ti, t in enumerate(m["tris"]):
                tris.append((mat, name, 0, tuple((tuple(p), (0.0, 0.0), rgb + (255,)) for p in t)))
                ids.append([key, mi, ti, m["attr"], m["kind"], sub])
    layers = sorted({t[1] for t in tris}, key=lambda n: (n == "kamera", n))
    lid = {n: i for i, n in enumerate(layers)}
    # write_level sorts stably by material name: sort the ids the same way
    order = sorted(range(len(tris)), key=lambda i: tris[i][0])
    tris = [(tris[i][0], lid[tris[i][1]], 0, tris[i][3]) for i in order]
    ids = [ids[i] for i in order]
    out = os.path.join(ordner, ORDNER)
    meta = export_level.write_level(tris, ["kol_" + n for n in layers], out, source="riders:%d:kollision" % stufe,
                                    units="riders")
    json.dump({"version": 1, "stufe": stufe, "felder": ["datei", "mesh", "dreieck", "attr", "kind", "untertyp"],
               "dreiecke": ids}, open(os.path.join(out, "index.json"), "w"))
    print(f"Kollision -> {os.path.relpath(out, ROOT)}: {meta['triangles']} Dreiecke, Ebenen {', '.join(layers)}")
    return meta


def geaendert(route):
    return bool(route.get("kollision_weg") or route.get("kollision_neu"))


def _neue_meshes(eintrag):
    typ, sub, kind = int(eintrag.get("typ", 0)), int(eintrag.get("untertyp", 0)), int(eintrag.get("kind", 0))
    zellen = {}
    for t in eintrag["tris"]:
        cx = sum(p[0] for p in t) / 3
        cz = sum(p[2] for p in t) / 3
        zellen.setdefault((math.floor(cx / MESH_GRID), math.floor(cz / MESH_GRID)), []).append(
            tuple(tuple(float(v) for v in p) for p in t))
    out = []
    for k in sorted(zellen):
        z = zellen[k]
        for i in range(0, len(z), MESH_MAX):
            out.append({"tris": z[i:i + MESH_MAX], "attr": (typ << 16) | sub, "kind": kind})
    return out


def anwenden(groups, route):
    """apply kollision_weg / kollision_neu to a loaded archive (in place) -> {file: (removed, added tris)}"""
    weg = {}
    for d, mi, ti in route.get("kollision_weg", ()):
        weg.setdefault(d, set()).add((int(mi), int(ti)))
    neu = {}
    for e in route.get("kollision_neu", ()):
        if e.get("tris"):
            neu.setdefault(e.get("datei", "71/0"), []).extend(_neue_meshes(e))
    bericht = {}
    for key in sorted(set(weg) | set(neu)):
        gid, fi = int(key.split("/")[0], 16), int(key.split("/")[1])
        g = next((g for g in groups if g["id"] == gid), None)
        if g is None or fi >= len(g["files"]):
            raise SystemExit(f"Kollisionsdatei {key} gibt es in diesem Archiv nicht")
        meshes = collision.read(g["files"][fi])
        w = weg.get(key, set())
        out = []
        for mi, m in enumerate(meshes):
            tris = [t for ti, t in enumerate(m["tris"]) if (mi, ti) not in w]
            if tris:
                out.append({"tris": tris, "attr": m["attr"], "kind": m["kind"]})
        out += neu.get(key, [])
        files = list(g["files"])
        files[fi] = collision.write(out)
        g["files"] = files
        bericht[key] = (len(w), sum(len(m["tris"]) for m in neu.get(key, [])))
    return bericht


def anwenden_archiv(pfad, route):
    groups, comp = paths.load_stage(pfad)
    rep = anwenden(groups, route)
    paths.save_stage(pfad, groups, comp)
    return rep


def probe(ordner):
    """offline: apply the route fields to the original archive in memory, read back, compare counts and types"""
    from collections import Counter
    route = json.load(open(os.path.join(ordner, "route.json")))
    st = route["basis_original"]
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(st)))
    vor = {k: collision.read(b) for k, b in dateien(groups).items()}
    rep = anwenden(groups, route)
    nach = {k: collision.read(b) for k, b in dateien(groups).items()}
    ok = True
    for k in vor:
        a = Counter((m["attr"], m["kind"]) for m in vor[k] for _t in m["tris"])
        b = Counter((m["attr"], m["kind"]) for m in nach[k] for _t in m["tris"])
        weg, dazu = rep.get(k, (0, 0))
        soll = sum(a.values()) - weg + dazu
        print(f"{k}: {sum(a.values())} -> {sum(b.values())} Dreiecke (soll {soll}), -{weg} +{dazu}")
        ok = ok and sum(b.values()) == soll
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "ebene":
        ebene(a[1] if os.path.isdir(a[1]) else os.path.join(ROOT, "strecken", a[1]))
    elif len(a) == 2 and a[0] == "probe":
        sys.exit(0 if probe(a[1] if os.path.isdir(a[1]) else os.path.join(ROOT, "strecken", a[1])) else 1)
    else:
        print(__doc__)
