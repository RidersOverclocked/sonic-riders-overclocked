"""Areas and library models in a copied original track ("Weg 2", step 3, 2026-12-12; WISSEN 10.26).

The editor fields of our own tracks, now also for strecken/kopie_*:
  route["models"]   library models placed in the Strecken-Editor (as streckenbau.add_editor_models)
  route["flaechen"] drawn areas: platte / weg / wand (as streckenbau.add_flaechen)
Units: a copy is in Riders units, scale 1.

Look: the triangles are appended to the original map models with gno_append (original data byte-exact), each
to the map piece with the most geometry around it (rail_model's 40-unit grid, so the game's piece hiding by
course section shows them together with their surroundings). Textures: PNG -> CMPR with mip maps, appended to
the stage's map texture archive ("k_" + name, old indices keep their numbers). Materials: the Metal City rail
bar block (opaque, 0x101) or an alpha-test block (0x104) from Metal City for textures with transparent pixels.
Archives without a map of their own (e.g. Metal City 1M / 1V) only get the collision.
Collision: as new meshes via kollision_kopie (boden -> type 0, hindernis -> 1 wall, toedlich -> 2 death plane,
wasser -> 0 (no water surface type known in Riders), ohne -> none).

anhaengen(groups, route) -> (triangles in the map, kollision_neu entries); groups changed in place.
"""
import hashlib
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gno  # noqa: E402
import gno_append  # noqa: E402
import gno_read  # noqa: E402
import paths  # noqa: E402
import rail_model  # noqa: E402
from import_riders import texture_archive  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRECKEN = os.path.join(ROOT, "strecken")
MAX_TEX = 128
KOLLISION = {"boden": 0, "hindernis": 1, "toedlich": 2, "wasser": 0}
_punch = None


def vorhanden(route):
    rand = any(isinstance(q, dict) and (q.get("kl") or q.get("kr") or q.get("ol") or q.get("or"))
               for q in route.get("points") or [])
    return bool(route.get("models") or route.get("flaechen") or route.get("ramps") or rand)


def dreiecke(route):
    """-> [(texture name, png path or None, collision kind, ((p, uv, rgba) x3))] in Riders units"""
    import baukasten as bk
    import streckenbau as se
    out = []
    for md in route.get("models") or []:
        pc = {"kind": "model", "archive": md["archive"], "index": md["index"], "texmap": md.get("texmap"), "game": md.get("game")}
        it = {"pos": [float(v) for v in md["pos"]], "yaw": float(md.get("yaw", 0)), "pitch": float(md.get("pitch", 0)),
              "roll": float(md.get("roll", 0)), "scale": float(md.get("size", 1.0)) * float(md.get("unit", 1.0))}
        mat = bk.inst_matrix(it)
        kind = se.model_collision(md)
        for name, url, Pm, UVm, Cm in bk.piece_parts(pc):
            Q = (Pm.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]).reshape(-1, 3, 3)
            for t in range(len(Q)):
                out.append((name, url, kind, tuple((tuple(map(float, Q[t, k])), tuple(map(float, UVm[t, k])),
                                                    tuple(int(x) for x in Cm[t, k])) for k in range(3))))
    for f in route.get("flaechen") or []:
        url = f.get("textur") or "original_02_splash_canyon/tex/st02_road_04.png"
        name = "fl_" + os.path.splitext(os.path.basename(url))[0][:24]
        kind = f.get("kollision") or ("hindernis" if f.get("art") == "wand" else "boden")
        for T, U in se.area_triangles(f, 1.0):
            out.append((name, os.path.join(STRECKEN, url), kind,
                        tuple((tuple(map(float, T[i])), tuple(map(float, U[i])), (255, 255, 255, 255)) for i in range(3))))
    # step 5: lining of cut-out boxes (ausschnitt_kopie): walls / ceiling = obstacle, floor = ground
    import ausschnitt_kopie
    out += ausschnitt_kopie.auskleidung(route)
    # step 4: ramps = one entry each in route["ramps"], visible wedge as for our own tracks
    if route.get("ramps"):
        import export_seaside as es
        for tex, T, UV in es.rampen_keile(route["ramps"], 1.0):
            out.append((tex, es._rampen_bild(tex), "ohne", tuple((tuple(map(float, T[i])), tuple(map(float, UV[i])),
                                                                    (255, 255, 255, 255)) for i in range(3))))
    return out


def punch_vorlage():
    """(desc, texmap) of an alpha-test material (mesh type 0x104) of Metal City, or None"""
    global _punch
    if _punch is None:
        groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(rail_model.KIT_STAGE)))
        models, _a = rail_model._map_files(groups)
        _punch = False
        for g, i in models:
            r = gno_read.read_gno(g["files"][i])
            for m in r["meshes"]:
                if m["mtype"] == 0x104 and r["materials"][m["material"]]["texmap"]:
                    mt = r["materials"][m["material"]]
                    _punch = (mt["desc"], mt["texmap"])
                    break
            if _punch:
                break
    return _punch or None


def _textur(url):
    """-> (raw GVR bytes, transparent?) of a PNG (path) or a PIL image"""
    from PIL import Image
    import gcenc
    img = url.convert("RGBA") if hasattr(url, "convert") else Image.open(url).convert("RGBA")
    w, h, mips, data = gcenc.encode_cmpr_mips(img, MAX_TEX)
    return gno.gvr(0x0E, w, h, data, mips), img.getchannel("A").getextrema()[0] < 128


def _kollision(tris):
    by = {}
    for _n, _u, kind, tri in tris:
        if kind in KOLLISION:
            by.setdefault(KOLLISION[kind], []).append([list(p) for p, _uv, _c in tri])
    return [{"typ": t, "untertyp": 0, "kind": 0, "datei": "71/0", "tris": tl} for t, tl in sorted(by.items())]


def kollision_extra(route):
    """step 4: ramp kicker surfaces (type 5 / 6 / 9, kind 2, export_seaside.ramp_kickers) and boundary walls
    (rand_kopie.waende, type 1) as kollision_neu entries"""
    out = []
    if route.get("ramps"):
        import export_seaside as es
        for m in es.ramp_kickers(route["ramps"], None, 1.0):
            out.append({"typ": m["attr"] >> 16, "untertyp": m["attr"] & 0xFFFF, "kind": m.get("kind", 2),
                        "datei": "71/0", "tris": [[list(p) for p in tr] for tr in m["tris"]]})
    import rand_kopie
    w = rand_kopie.waende(route)
    if w:
        out.append({"typ": 1, "untertyp": 0, "kind": 0, "datei": "71/0", "tris": [[list(p) for p in tr] for tr in w]})
    return out


def anhaengen(groups, route):
    tris = dreiecke(route)
    kol = _kollision(tris) + kollision_extra(route)
    if not tris:
        return 0, kol
    models, arc = rail_model._map_files(groups)
    if not models or not arc:
        return 0, kol                                   # no map of its own (1M / 1V)
    K = rail_model.kit()
    opaque = K[rail_model.KIT_NAMES[0]][:2]
    flag_byte = K[rail_model.KIT_NAMES[0]][2]
    punch = punch_vorlage()
    ag, ai = arc
    hf, ents = rail_model._arc_raw(ag["files"][ai])
    names = [n for n, _i in texture_archive(ag["files"][ai])]
    n_alt = len(ents)
    tex_idx, mat_of = {}, {}
    for name, url, _k, _t in tris:
        if name in tex_idx:
            continue
        nm = "k_" + name
        if len(nm) > 31:                                 # archive names: 31 characters, keep them unique
            nm = nm[:22] + "_" + hashlib.sha1(name.encode()).hexdigest()[:8]
        transparent = False
        if nm in names:
            tex_idx[name] = names.index(nm)
        elif url is not None and (hasattr(url, "convert") or os.path.exists(url)):
            gvr, transparent = _textur(url)
            ents.append((flag_byte, nm.encode("ascii", "replace"), gvr))
            names.append(nm)
            tex_idx[name] = len(names) - 1
        else:
            tex_idx[name] = 0                            # no picture: first texture of the stage
        mat_of[name] = (punch, 0x104) if transparent and punch else (opaque, 0x101)
    if len(ents) > n_alt:
        ag["files"][ai] = rail_model._arc_write(hf, ents)
    # map piece per triangle: most own geometry in the 3x3x3 cells around it (as rail_model.add_rails)
    spheres = [rail_model._sphere_of(g["files"][i]) for g, i in models]
    grid = {}
    for j, (g, i) in enumerate(models):
        for m in gno_read.read_gno(g["files"][i])["meshes"]:
            for tri in m["tris"]:
                for v in tri:
                    k = tuple(int(math.floor(x / rail_model.CELL)) for x in v[0])
                    cnt = grid.setdefault(k, {})
                    cnt[j] = cnt.get(j, 0) + 1
    per = {}
    for name, _u, _k, tri in tris:
        c = [sum(p[0][k] for p in tri) / 3 for k in range(3)]
        ck = tuple(int(math.floor(x / rail_model.CELL)) for x in c)
        score = {}
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j, n in grid.get((ck[0] + dx, ck[1] + dy, ck[2] + dz), {}).items():
                        score[j] = score.get(j, 0) + n
        best = max(score, key=score.get) if score else min(
            range(len(models)), key=lambda j: max(0.0, math.dist(c, spheres[j][:3]) - spheres[j][3]) * 1e6 + math.dist(c, spheres[j][:3]))
        per.setdefault(best, {}).setdefault(name, []).append(tuple((p, col, uv) for p, uv, col in tri))
    for j, by_tex in per.items():
        g, i = models[j]
        meshes = [{"tris": tl, "tex": tex_idx[name], "desc": mat_of[name][0][0], "texmap": mat_of[name][0][1],
                   "mtype": mat_of[name][1]} for name, tl in by_tex.items()]
        files = list(g["files"])
        files[i] = gno_append.append_meshes(files[i], meshes, names)
        g["files"] = files
    print(f"Flächen/Modelle: {len(tris)} Dreiecke in {len(per)} Kartenstück(e), "
          f"{len(ents) - n_alt} Textur(en) neu (jetzt {len(ents)})")
    return len(tris), kol
