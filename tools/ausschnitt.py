"""Cut-outs ("Ausschnitte") - remove parts of a track's level at export (user 2026-12-09: paths through
buildings instead of platforms, Delfino Plaza).

route.json "ausschnitte": [
  {"form": "kasten", "p": [x, y, z] (level units, middle of the floor), "heading": deg,
   "laenge": L, "breite": B, "hoehe": H (Riders units),
   "modus": "schneiden" | "ganz", "wasser": false, "auskleiden": false, "boden": false, "textur": "<path in strecken/>"},
  {"form": "umriss", "punkte": [[x, y, z], ...] (level units), "unten": y0, "oben": y1 (level units), "modus": ..., "wasser": ...}
]
- "schneiden": triangles are cut exactly at the walls of the box/outline (UV and colours interpolated) - clean
  gates in walls. "ganz": only triangles lying completely inside fall out (deleting a whole building).
- look AND collision are cut (Delfino has its own collision layer); water only with "wasser": true.
- "auskleiden" (box only): lining of the opening - side walls along the heading (collision wall), ceiling,
  floor with "boden" (collision floor); the front and back stay open (the way through).
level.bin itself stays untouched: the exporter applies this in export_seaside.level_daten (after the old
ramps are dropped, before the ramp wedges are added) and BOOST gives the editor the same result
(/api/ausschnitt) - one computation for both.
"""
import hashlib
import json
import math
import os
import re

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STRECKEN = os.path.join(ROOT, "strecken")
EPS = 1e-4
KACHEL = 20.0                       # lining texture repeat (Riders units)
F_WASSER, F_KEINE, F_WAND = 1, 2, 8


# ------------------------------------------------------------------ shapes
def _ohr_zerlegung(P):
    """ear clipping of a simple polygon [(x, z)] -> triangles (each convex)"""
    # 1.0.1: drop repeated points (also last == first) and points on a straight line; they made the
    # clipping stop early (Hyrule 17.12.: only 83 % of the polygon was cut)
    pts = []
    for q in P:
        if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > 1e-6:
            pts.append((float(q[0]), float(q[1])))
    while len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-6:
        pts.pop()
    k = 0
    while len(pts) >= 3 and k < len(pts):
        a, b, c = pts[k - 1], pts[k], pts[(k + 1) % len(pts)]
        if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) <= 1e-9:
            pts.pop(k)
            k = max(k - 1, 0)
        else:
            k += 1
    if len(pts) < 3:
        return []
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area < 0:
        pts.reverse()
    idx, out, guard = list(range(len(pts))), [], 0
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(cross(a, b, pts[j]) >= 0 and cross(b, c, pts[j]) >= 0 and cross(c, a, pts[j]) >= 0
                   for j in idx if j not in (i0, i1, i2)):
                continue
            out.append([a, b, c])
            idx.pop(k)
            break
        else:
            break                                    # self-intersecting: take what we have
    if len(idx) == 3:
        out.append([pts[i] for i in idx])
    return out


def formen(a, sc):
    """-> (convex pieces [[(x, z), ...] counter-clockwise], y0, y1, frame) in level units; frame = (p, f, n, L, B)
    for a box (lining), else None"""
    if a.get("form", "kasten") == "kasten":
        p = [float(v) for v in a["p"]]
        h = math.radians(float(a.get("heading", 0.0)))
        f, n = (math.sin(h), math.cos(h)), (-math.cos(h), math.sin(h))
        L, B, H = (float(a.get(k, d)) * sc for k, d in (("laenge", 30.0), ("breite", 20.0), ("hoehe", 15.0)))
        c = [(p[0] + f[0] * s * L / 2 + n[0] * t * B / 2, p[2] + f[1] * s * L / 2 + n[1] * t * B / 2)
             for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        area = sum(c[i][0] * c[(i + 1) % 4][1] - c[(i + 1) % 4][0] * c[i][1] for i in range(4))
        if area < 0:
            c.reverse()
        return [c], p[1], p[1] + H, (p, f, n, L, B)
    P = [(float(q[0]), float(q[2])) for q in a.get("punkte", [])]
    return _ohr_zerlegung(P), float(a.get("unten", 0.0)), float(a.get("oben", 0.0)), None


def _ebenen(piece, y0, y1):
    """half-spaces n.p <= d (n 3d) of a convex prism"""
    out = []
    for i in range(len(piece)):
        (x0, z0), (x1, z1) = piece[i], piece[(i + 1) % len(piece)]
        nx, nz = z1 - z0, -(x1 - x0)                 # outward for counter-clockwise (x right, z up)
        l = math.hypot(nx, nz) or 1.0
        nx, nz = nx / l, nz / l
        out.append(((nx, 0.0, nz), nx * x0 + nz * z0))
    out.append(((0.0, -1.0, 0.0), -y0))
    out.append(((0.0, 1.0, 0.0), y1))
    return out


# ------------------------------------------------------------------ clipping
def _teilen(poly, n, d):
    """split a polygon (list of vertex rows [x, y, z, attrs...]) by a plane -> (outside part, inside part)"""
    aus, ein = [], []
    m = len(poly)
    s = [n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d for v in poly]
    if all(abs(x) <= EPS for x in s):              # lying in the wall itself (a floor on the bottom): stays
        return poly, None
    for i in range(m):
        a, b, sa, sb = poly[i], poly[(i + 1) % m], s[i], s[(i + 1) % m]
        if sa <= EPS:
            ein.append(a)
        if sa >= -EPS:
            aus.append(a)
        if (sa < -EPS and sb > EPS) or (sa > EPS and sb < -EPS):
            t = sa / (sa - sb)
            q = [x + (y - x) * t for x, y in zip(a, b)]
            ein.append(q)
            aus.append(q)
    return (aus if len(aus) >= 3 else None), (ein if len(ein) >= 3 else None)


def _flaeche(poly):
    a = np.array([v[:3] for v in poly])
    return float(np.linalg.norm(np.cross(a[1:-1] - a[0], a[2:] - a[0]), axis=1).sum()) / 2


def _innen(v, ebenen, tol=1e-3):
    return all(n[0] * v[0] + n[1] * v[1] + n[2] * v[2] <= d + tol for n, d in ebenen)


def anwenden(pos, col, uv, flg, ausschnitte, sc, sperre=None):
    """pos (nt,3,3), col (nt,12) u8, uv (nt,6), flg (nt,) of level.bin (level units).
    -> (weg bool (nt,), neu: list of (source triangle, verts (3,3), col (3,4), uv (3,2)))
    sperre: triangles that are left alone (old ramp models, dropped anyway)."""
    nt = len(pos)
    weg = np.zeros(nt, bool)
    neu = []
    lo, hi = pos.min(axis=1), pos.max(axis=1)
    for a in ausschnitte or ():
        pieces, y0, y1, _fr = formen(a, sc)
        if not pieces or y1 <= y0:
            continue
        ganz = a.get("modus") == "ganz"
        wasser = bool(a.get("wasser"))
        prismen = [(_ebenen(pc, y0, y1), np.array(pc)) for pc in pieces]
        allp = np.concatenate([q for _e, q in prismen])
        bx0, bz0 = allp.min(axis=0)
        bx1, bz1 = allp.max(axis=0)
        kand = np.nonzero((hi[:, 0] >= bx0) & (lo[:, 0] <= bx1) & (hi[:, 2] >= bz0) & (lo[:, 2] <= bz1)
                          & (hi[:, 1] >= y0) & (lo[:, 1] <= y1) & ~weg)[0]
        for t in kand:
            if sperre is not None and sperre[t]:
                continue
            if not wasser and flg[t] & F_WASSER:
                continue
            if ganz:
                if all(any(_innen(v, e) for e, _q in prismen) for v in pos[t]):
                    weg[t] = True
                continue
            poly = [list(pos[t][k]) + list(uv[t][2 * k:2 * k + 2]) + [float(c) for c in col[t][4 * k:4 * k + 4]] for k in range(3)]
            reste, getroffen = [poly], False
            for ebenen, _q in prismen:
                naechste = []
                for pl in reste:
                    innen = pl
                    for n, d in ebenen:
                        aus, innen = _teilen(innen, n, d)
                        if aus:
                            naechste.append(aus)
                        if innen is None:
                            break
                    if innen is not None and _flaeche(innen) > 1e-6:
                        getroffen = True
                    elif innen is not None:
                        pass
                reste = naechste
            if not getroffen:
                continue
            weg[t] = True
            for pl in reste:
                if _flaeche(pl) <= 1e-6:
                    continue
                for k in range(1, len(pl) - 1):                    # fan
                    tri = [pl[0], pl[k], pl[k + 1]]
                    neu.append((int(t), np.array([v[:3] for v in tri], np.float32),
                                np.clip(np.array([v[5:9] for v in tri]), 0, 255).astype(np.uint8),
                                np.array([v[3:5] for v in tri], np.float32)))
        # 24.12. (user "Ja, korrigieren"): the remnant pieces of EARLIER cut-outs are cut by this one too - before,
        # a triangle reaching over two neighbouring cut-outs kept its part inside the second one (Mystic canal:
        # terrain 10 above the canal floor, look and collision; the exporter then dropped the canal floor under it)
        alt_neu, neu = neu, []                         # (this cut-out's own pieces lie outside it and stay)
        for s_, P_, C_, U_ in alt_neu:
            q = np.asarray(P_, float)
            if (q[:, 0].max() < bx0 or q[:, 0].min() > bx1 or q[:, 2].max() < bz0 or q[:, 2].min() > bz1
                    or q[:, 1].max() < y0 or q[:, 1].min() > y1 or (sperre is not None and sperre[s_])
                    or (not wasser and flg[s_] & F_WASSER)):
                neu.append((s_, P_, C_, U_))
                continue
            if ganz:
                if not all(any(_innen(v, e) for e, _q in prismen) for v in q):
                    neu.append((s_, P_, C_, U_))
                continue
            poly = [list(q[k]) + list(U_[k]) + [float(c) for c in C_[k]] for k in range(3)]
            reste, getroffen = [poly], False
            for ebenen, _q in prismen:
                naechste = []
                for pl in reste:
                    innen = pl
                    for n, d in ebenen:
                        aus, innen = _teilen(innen, n, d)
                        if aus:
                            naechste.append(aus)
                        if innen is None:
                            break
                    if innen is not None and _flaeche(innen) > 1e-6:
                        getroffen = True
                reste = naechste
            if not getroffen:
                neu.append((s_, P_, C_, U_))
                continue
            for pl in reste:
                if _flaeche(pl) <= 1e-6:
                    continue
                for k in range(1, len(pl) - 1):
                    tri = [pl[0], pl[k], pl[k + 1]]
                    neu.append((s_, np.array([v[:3] for v in tri], np.float32),
                                np.clip(np.array([v[5:9] for v in tri]), 0, 255).astype(np.uint8),
                                np.array([v[3:5] for v in tri], np.float32)))
    return weg, neu


# ------------------------------------------------------------------ lining
def textur_name(pfad):
    """material name for a lining texture (from strecken/<...>.png)"""
    b = re.sub(r"[^a-z0-9_]", "_", os.path.splitext(os.path.basename(pfad or "wand"))[0].lower())[:20]
    return "x_aus_%s_%s" % (b, hashlib.md5((pfad or "").encode()).hexdigest()[:4])


def textur_datei(name, route):
    """PNG file (absolute) of a lining material name of this route, or None"""
    for a in (route or {}).get("ausschnitte", ()):
        if a.get("auskleiden") and a.get("textur") and textur_name(a["textur"]) == name:
            p = os.path.join(STRECKEN, *a["textur"].replace("\\", "/").split("/"))
            return p if os.path.exists(p) else None
    return None


def auskleidung(a, sc):
    """lining triangles of a box -> [(material name, verts (3,3), uv (3,2), flags)]"""
    if a.get("form", "kasten") != "kasten" or not a.get("auskleiden"):
        return []
    _pc, y0, y1, (p, f, n, L, B) = formen(a, sc)
    mat = textur_name(a.get("textur") or "")
    k = KACHEL * sc
    def pt(s, t, y):                                 # s along the heading, t sideways (level units)
        return [p[0] + f[0] * s + n[0] * t, y, p[2] + f[1] * s + n[1] * t]
    out = []
    def quad(A, Bv, C, D, ua, ub, fl):              # A B C D around, facing by winding
        U = [ua[0], ub[0], ub[1], ua[1]]
        for tri, uvs in (((A, Bv, C), (U[0], U[1], U[2])), ((A, C, D), (U[0], U[2], U[3]))):
            out.append((mat, np.array(tri, np.float32), np.array(uvs, np.float32), fl))
    s0, s1 = -L / 2, L / 2
    H = y1 - y0
    for side in (-1, 1):                             # side walls, facing inwards
        t = side * B / 2
        A, Bv, C, D = pt(s0, t, y0), pt(s1, t, y0), pt(s1, t, y1), pt(s0, t, y1)
        uvA, uvB = [(0, 0), (0, H / k)], [(L / k, 0), (L / k, H / k)]
        if side < 0:
            quad(A, Bv, C, D, uvA, uvB, F_WAND)
        else:
            quad(Bv, A, D, C, uvB, uvA, F_WAND)
    A, Bv, C, D = pt(s0, -B / 2, y1), pt(s1, -B / 2, y1), pt(s1, B / 2, y1), pt(s0, B / 2, y1)
    quad(A, D, C, Bv, [(0, 0), (0, B / k)], [(L / k, 0), (L / k, B / k)], F_WAND)          # ceiling, facing down
    if a.get("boden"):
        A, Bv, C, D = pt(s0, -B / 2, y0 + 0.02 * sc), pt(s1, -B / 2, y0 + 0.02 * sc), pt(s1, B / 2, y0 + 0.02 * sc), pt(s0, B / 2, y0 + 0.02 * sc)
        quad(A, Bv, C, D, [(0, 0), (0, B / k)], [(L / k, 0), (L / k, B / k)], 0)        # floor, facing up
    for i, (m_, T, U, fl) in enumerate(out):        # make sure the facing is right (normals by role)
        nrm = np.cross(T[1] - T[0], T[2] - T[0])
        if fl == 0 and nrm[1] < 0 or (fl == F_WAND and abs(nrm[1]) > 0.5 and nrm[1] > 0):
            out[i] = (m_, T[[0, 2, 1]], U[[0, 2, 1]], fl)
    return out


# ------------------------------------------------------------------ level.bin in / out
def lesen(src):
    meta = json.load(open(os.path.join(src, "level.json")))
    d = open(os.path.join(src, "level.bin"), "rb").read()
    nv, nt = meta["vertices"], meta["triangles"]
    if nv != 3 * nt:
        raise ValueError("altes level.bin-Format")
    return meta, {
        "pos": np.frombuffer(d, "<f4", nv * 3, 0).reshape(nt, 3, 3),
        "col": np.frombuffer(d, np.uint8, nv * 4, nv * 12).reshape(nt, 12),
        "uv": np.frombuffer(d, "<f4", nv * 2, nv * 16).reshape(nt, 6),
        "lay": np.frombuffer(d, np.uint8, nt, nv * 24),
        "flg": np.frombuffer(d, np.uint8, nt, nv * 24 + nt),
        "mat": np.frombuffer(d, "<u2", nt, nv * 24 + 2 * nt)}


# 25.12. (user: "höchstens so anpassen, dass Speed Schienen nicht erfasst werden"): rail models are never cut -
# the same rule as export_seaside.schienen_balken (rail textures st01_rail00/01/02 or sch_*, no-collision flag 2).
# Buildings, walls and other models stay cuttable (Delfino). Originals keep their own rail textures with collision.
SCHIENEN_TEXTUREN = ("st01_rail00", "st01_rail01", "st01_rail02")


def schienen_maske(meta, A):
    """bool per triangle: rail model (left alone by every cut-out)"""
    mats = [m.get("texture") or "" for m in meta["materials"]]
    rail = np.array([t in SCHIENEN_TEXTUREN or t.startswith("sch_") for t in mats] + [False], bool)
    mat = np.asarray(A["mat"]).astype(np.int64)
    return rail[np.minimum(mat, len(mats))] & ((np.asarray(A["flg"]) & F_KEINE) != 0)


def _mit_schienen(meta, A, sperre):
    m = schienen_maske(meta, A)
    if sperre is None:
        return m if m.any() else None
    return np.asarray(sperre, bool) | m


def level_anwenden(meta, A, route, sperre=None):
    """the exporter's step: arrays of level.bin (dict pos/col/uv/lay/flg/mat) -> new (meta, arrays) with the
    cut-outs and linings of route.json. Unchanged input when the route has none."""
    aus = (route or {}).get("ausschnitte") or []
    if not aus:
        return meta, A
    sc = (route or {}).get("scale", 7) or 7
    weg, neu = anwenden(A["pos"], A["col"], A["uv"], A["flg"], aus, sc, _mit_schienen(meta, A, sperre))
    kl = [t for a in aus for t in auskleidung(a, sc)]
    meta = json.loads(json.dumps(meta))
    mats = [m.get("texture") or "" for m in meta["materials"]]
    for m_, _T, _U, _f in kl:
        if m_ not in mats:
            mats.append(m_)
            meta["materials"].append({"texture": m_, "file": "tex/%s.png" % m_, "water": False})
    lay_kl = [0] * len(kl)
    layers = meta.get("layers") or []
    if (route or {}).get("kollision_original") and "kollision" in layers:
        # the look of these tracks has no collision (flag 2), a game's own collision layer has it: lining =
        # look without collision + the same triangles in the collision layer (floor by its normal, rest wall)
        kmat = mats.index("kol_boden") if "kol_boden" in mats else None
        ki = layers.index("kollision")
        extra = [(m_ if kmat is None else mats[kmat], T, U, F_WAND) for m_, T, U, _f in kl]
        kl = [(m_, T, U, F_KEINE) for m_, T, U, _f in kl] + extra
        lay_kl = [0] * len(extra) + [ki] * len(extra)
    bleib = ~weg
    src = [s for s, _p, _c, _u in neu]
    n1, n2 = len(neu), len(kl)
    def cat(key, extra):
        return np.concatenate([A[key][bleib]] + extra)
    B = {
        "pos": cat("pos", [np.array([p for _s, p, _c, _u in neu], np.float32).reshape(n1, 3, 3),
                           np.array([T for _m, T, _u, _f in kl], np.float32).reshape(n2, 3, 3)]),
        "col": cat("col", [np.array([c for _s, _p, c, _u in neu], np.uint8).reshape(n1, 12), np.full((n2, 12), 255, np.uint8)]),
        "uv": cat("uv", [np.array([u for _s, _p, _c, u in neu], np.float32).reshape(n1, 6),
                         np.array([U for _m, _T, U, _f in kl], np.float32).reshape(n2, 6)]),
        "lay": cat("lay", [A["lay"][src].astype(np.uint8), np.array(lay_kl, np.uint8)]),
        "flg": cat("flg", [A["flg"][src].astype(np.uint8), np.array([f for _m, _T, _U, f in kl], np.uint8)]),
        "mat": cat("mat", [A["mat"][src].astype(np.uint16), np.array([mats.index(m_) for m_, _T, _U, _f in kl], np.uint16)])}
    nt = len(B["pos"])
    meta["triangles"], meta["vertices"] = nt, 3 * nt
    print("Ausschnitte: %d Dreiecke entfernt, %d Schnittstücke, %d Auskleidung" % (int(weg.sum()), n1, n2))
    return meta, B


def roh(B):
    """arrays -> level.bin bytes"""
    return (B["pos"].astype("<f4").tobytes() + B["col"].astype(np.uint8).tobytes() + B["uv"].astype("<f4").tobytes()
            + B["lay"].astype(np.uint8).tobytes() + B["flg"].astype(np.uint8).tobytes() + B["mat"].astype("<u2").tobytes())


def vorschau(src, ausschnitte, sc=None, sperre=None):
    """for the editor (BOOST /api/ausschnitt): which triangles of level.bin go, what comes in their place.
    -> {"weg": [i], "neu": {"pos": [..9 per tri], "col": [..12], "uv": [..6], "flg": [..], "quelle": [source tri]},
        "auskleidung": {"pos", "uv", "flg", "mat": [names]}}"""
    meta, A = lesen(src)
    if sc is None:
        try:
            sc = json.load(open(os.path.join(src, "route.json"), encoding="utf-8")).get("scale", 7) or 7
        except (OSError, ValueError):
            sc = 7
    weg, neu = anwenden(A["pos"], A["col"], A["uv"], A["flg"], ausschnitte, sc, _mit_schienen(meta, A, sperre))
    kl = [t for a in ausschnitte or () for t in auskleidung(a, sc)]
    r = lambda x: [round(float(v), 3) for v in np.asarray(x).ravel()]
    return {"weg": [int(i) for i in np.nonzero(weg)[0]],
            "neu": {"pos": r([p for _s, p, _c, _u in neu]), "col": [int(v) for _s, _p, c, _u in neu for v in c.ravel()],
                    "uv": r([u for _s, _p, _c, u in neu]), "quelle": [s for s, _p, _c, _u in neu]},
            "auskleidung": {"pos": r([T for _m, T, _u, _f in kl]), "uv": r([U for _m, _T, U, _f in kl]),
                            "flg": [f for _m, _T, _U, f in kl], "mat": [m_ for m_, _T, _U, _f in kl]},
            "texturen": {textur_name(a.get("textur") or ""): a.get("textur") or "" for a in ausschnitte or () if a.get("auskleiden")}}
