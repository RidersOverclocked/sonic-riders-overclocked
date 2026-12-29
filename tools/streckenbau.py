"""General track-building helpers (BOOST): grind rail look, collision marks, models placed in the
Strecken-Editor, driving-corridor test. Used by the exporter and by every track build script.

Functions that change a baked level work on the track folder DIR (set by the caller:
streckenbau.DIR = <strecken/<track>>).
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rezept  # noqa: E402  (steps after baking are recorded for BOOST recipes)

DIR = None          # track folder of the level being edited (set by the build script)

# standard rail look (user 2026-12-02): the bar of Metal City's rail 1 - texture st01_rail02, box profile
# 0.36 wide / 0.16 high with its top on the grind path, texture repeating every 9.9 units (u = 0.101 * s).
# Start / end glow markers (st01_rail00 blue / rail01 red, three crossing 4.4 quads), drawn additively.
RAIL_BAR_TEX = ("st01_rail02", "original_01_metal_city/tex/st01_rail02.png")
RAIL_BAR_W, RAIL_BAR_H, RAIL_BAR_U = 0.36, 0.16, 0.101
RAIL_GLOW_TEX = (("st01_rail00", "original_01_metal_city/tex/st01_rail00.png"),      # start, blue
                 ("st01_rail01", "original_01_metal_city/tex/st01_rail01.png"))      # end, red
RAIL_GLOW = 4.4                                    # marker size (Riders units), additive (export_seaside.ADDITIVE_TEXTURES)
RAIL_BAR_V = ((1.66, 1.91), (1.91, 2.36), (2.36, 3.18), (1.21, 1.66))   # top, right, bottom, left face          # grinding uses the path, the tube itself must not trip riders
RAIL_R = 6.0              # rail tube radius (source units)


def bezier(ctrl, n):
    """points of a Bezier curve through the control points (A ... B)"""
    P = np.array(ctrl, float)
    out = []
    for t in np.linspace(0, 1, n):
        Q = P.copy()
        while len(Q) > 1:
            Q = Q[:-1] * (1 - t) + Q[1:] * t
        out.append(Q[0])
    return np.array(out)


def rail_spline(P, step=4.0):
    """centripetal Catmull-Rom spline through the rail points (same as the Strecken-Editor),
    sampled about every `step` units -> smooth, never dead straight"""
    P = np.asarray(P, float)
    if len(P) < 3:
        return P
    ext = np.vstack([P[0] + (P[0] - P[1]), P, P[-1] + (P[-1] - P[-2])])
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        t01 = math.sqrt(np.linalg.norm(p1 - p0) or 1e-3)
        t12 = math.sqrt(np.linalg.norm(p2 - p1) or 1e-3)
        t23 = math.sqrt(np.linalg.norm(p3 - p2) or 1e-3)
        m1 = ((p1 - p0) / t01 - (p2 - p0) / (t01 + t12) + (p2 - p1) / t12) * t12
        m2 = ((p2 - p1) / t12 - (p3 - p1) / (t12 + t23) + (p3 - p2) / t23) * t12
        n = max(2, math.ceil(np.linalg.norm(p2 - p1) / step))
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(p1 * (2 * t3 - 3 * t2 + 1) + m1 * (t3 - 2 * t2 + t) + p2 * (-2 * t3 + 3 * t2) + m2 * (t3 - t2))
    out.append(P[-1])
    return np.array(out)

@rezept.schritt("streckenbau.mark_no_collision", lambda a: DIR)
def mark_no_collision(names):
    """sets flag bit 2 (no collision, see export_seaside.build_collision) on triangles of these materials"""
    import export_level
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    mats = [x["texture"] for x in m["materials"]]
    hit = 0
    out = []
    for t in range(n):
        f = int(F[t])
        if mats[M[t]] in names:
            f |= 2
            hit += 1
        out.append((mats[M[t]], int(L[t]), f,
                    tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3))))
    if hit:
        export_level.write_level(out, m["layers"], DIR, (), source=m.get("source", DIR), units=m.get("units", "shadow"))
    print(f"ohne Kollision: {hit} Dreiecke ({', '.join(names)})")


def rail_style(name, url, tile=2.0, along="u", col=(254, 254, 254, 255)):
    """own rail look per track (user 2026-12-03: rails themed to the track). The bar keeps the
    Metal City box profile; the texture is a track texture under an own name (sch_*), repeated
    every `tile` Riders units. along="u": the texture's x axis runs along the rail, "v": its y axis
    (for textures with vertical stripes / grain)."""
    return {"name": "sch_" + name, "url": url, "tile": tile, "along": along, "col": tuple(col)}


def rail_bar(pts, sc, style=None):
    """Metal City rail bar along a dense rail path (Riders units) -> triangles in level units:
    [(texture, layer, flags, ((p, uv, rgba) x3))], flag 2 = no collision. style: rail_style()
    for a track's own texture, None = Metal City bar"""
    P = np.asarray(pts, float)
    out, s = [], 0.0
    hw, h = RAIL_BAR_W / 2, RAIL_BAR_H
    prof = [(-hw, 0.0), (hw, 0.0), (hw, -h), (-hw, -h)]      # (side, up): TL, TR, BR, BL
    faces = [(0, 1), (1, 2), (2, 3), (3, 0)]
    col = style["col"] if style else (254, 254, 254, 255)
    tex_name = style["name"] if style else RAIL_BAR_TEX[0]
    faces_v = ((0.0, 1.0), (0.0, 0.45), (0.0, 1.0), (0.55, 1.0)) if style else RAIL_BAR_V
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        L = float(np.linalg.norm(b - a))
        if L < 1e-6:
            continue
        u = (b - a) / L
        side = np.array([-u[2], 0.0, u[0]])
        side = side / (np.linalg.norm(side) + 1e-9) if np.linalg.norm(side) > 1e-6 else np.array([1.0, 0, 0])
        up = np.cross(side, u)
        rate = 1.0 / style["tile"] if style else RAIL_BAR_U
        ua, ub = s * rate, (s + L) * rate
        swap = bool(style) and style["along"] == "v"
        for (i0, i1), (v0, v1) in zip(faces, faces_v):
            c = [(a + side * prof[k][0] + up * prof[k][1]) * sc for k in (i0, i1)]
            d = [(b + side * prof[k][0] + up * prof[k][1]) * sc for k in (i0, i1)]
            uvq = [(ua, v0), (ua, v1), (ub, v1), (ub, v0)]
            if swap:
                uvq = [(v, u) for u, v in uvq]
            q = [(tuple(c[0]), uvq[0]), (tuple(c[1]), uvq[1]), (tuple(d[1]), uvq[2]), (tuple(d[0]), uvq[3])]
            for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                out.append((tex_name, 1, 2, tuple((tuple(map(float, pp)), uv, col) for pp, uv in tri)))
        s += L
    # glow markers like Metal City: three crossing 4.4 x 4.4 quads at the start (blue) and end (red)
    if len(P) >= 2:
        for c, nxt, tex in ((P[0], P[1], RAIL_GLOW_TEX[0][0]), (P[-1], P[-2], RAIL_GLOW_TEX[1][0])):
            u = (c - nxt) if tex == RAIL_GLOW_TEX[1][0] else (nxt - c)
            u = u / (np.linalg.norm(u) + 1e-9)
            side = np.array([-u[2], 0.0, u[0]]); side /= np.linalg.norm(side) + 1e-9
            up = np.cross(side, u)
            hs = RAIL_GLOW / 2
            for e1, e2 in ((side, up), (side, u), (u, up)):
                q = [((c + e1 * a_ + e2 * b_) * sc, uv) for (a_, b_), uv in
                     (((-hs, -hs), (1.0, 0.0)), ((hs, -hs), (0.0, 0.0)), ((hs, hs), (0.0, 1.0)), ((-hs, hs), (1.0, 1.0)))]
                q = [(tuple(map(float, pp)), uv) for pp, uv in q]
                for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                    out.append((tex, 1, 2, tuple((pp, uv, (255, 255, 255, 255)) for pp, uv in tri)))
    return out


@rezept.schritt("streckenbau.add_rail_bars", lambda a: DIR)
def add_rail_bars(rails, sc, style=None):
    """append the rail bars to the baked level (after the other level edits). style: the track's
    rail_style() (None = Metal City bar); a rail's own "style" key overrides it (e.g.
    one look per level part)"""
    import export_level
    from PIL import Image
    if not rails:
        return 0
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    mats = [x["texture"] for x in m["materials"]]
    out = [(mats[M[t]], int(L[t]), int(F[t]),
            tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3)))
           for t in range(n)]
    bars, used = [], {}
    for r in rails:
        st = r.get("style", style)
        if st:
            used[st["name"]] = st["url"]
        bars += rail_bar(r["pts"], sc, st)
    out += bars
    texs = (RAIL_BAR_TEX,) + RAIL_GLOW_TEX + tuple(used.items())
    imgs = [(name, Image.open(os.path.join(os.path.dirname(DIR), path)).convert("RGBA")) for name, path in texs]
    export_level.write_level(out, m["layers"], DIR, imgs, source=m.get("source", DIR), units=m.get("units", "shadow"))
    print(f"Schienen im Metal-City-Stil: {len(bars)} Dreiecke")
    return len(bars)


# collision type of a model placed in the Strecken-Editor (user 2026-12-03: "Kollision je Objekt")
# -> triangle flag bits as the exporter reads them (export_seaside.build_collision)
COLLISION_FLAGS = {"boden": 0, "hindernis": 8, "wasser": 1, "toedlich": 4, "ohne": 2}


def model_collision(md):
    """collision type of an editor model; old files only know collision true / false"""
    k = md.get("kollision")
    if k in COLLISION_FLAGS:
        return k
    return "boden" if md.get("collision", True) else "ohne"


@rezept.schritt("streckenbau.add_editor_models", lambda a: DIR)
def add_editor_models(route, sc=None):
    """append the library models placed in the Strecken-Editor (route["models"], level units) to the
    baked level - for every build script, after its own bake (like add_rail_bars). Each model gets
    the collision of its type (COLLISION_FLAGS) and the track's colour grading (bauplan tint)."""
    import baukasten as bk
    import export_level
    from PIL import Image
    models = route.get("models") or []
    if not models:
        return 0
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    mats = [x["texture"] for x in m["materials"]]
    out = [(mats[M[t]], int(L[t]), int(F[t]),
            tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3)))
           for t in range(n)]
    tint = {}
    plan_p = os.path.join(DIR, "bauplan.json")
    if os.path.exists(plan_p):
        tint = json.load(open(plan_p, encoding="utf-8")).get("tint", {}) or {}
    amt = tint.get("amount", 0)
    tc = np.array([int(tint["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]) if amt else None
    images, added, kinds = {}, 0, {}
    for md in models:
        pc = {"kind": "model", "archive": md["archive"], "index": md["index"], "texmap": md.get("texmap"), "game": md.get("game")}
        it = {"pos": [float(v) for v in md["pos"]], "yaw": float(md.get("yaw", 0)), "pitch": float(md.get("pitch", 0)),
              "roll": float(md.get("roll", 0)), "scale": float(md.get("size", 1.0)) * float(md.get("unit", 1.0))}
        mat = bk.inst_matrix(it)
        kind = model_collision(md)
        kinds[kind] = kinds.get(kind, 0) + 1
        flag = COLLISION_FLAGS[kind]
        for name, url, Pm, UVm, Cm in bk.piece_parts(pc):
            Q = (Pm.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]).reshape(-1, 3, 3)
            for t in range(len(Q)):
                out.append((name, 0, flag, tuple((tuple(map(float, Q[t, k])), tuple(map(float, UVm[t, k])),
                                                  tuple(int(x) for x in Cm[t, k])) for k in range(3))))
                added += 1
            if url and name not in images and name not in mats:
                try:
                    im = Image.open(url).convert("RGBA")
                    if amt and name not in tint.get("skip", ()):
                        a = np.asarray(im, np.float32).copy()
                        a[..., :3] = np.clip(a[..., :3] * (1 - amt) + a[..., :3] * tc * 1.6 * amt, 0, 255)
                        im = Image.fromarray(a.astype(np.uint8), "RGBA")
                    images[name] = im
                except OSError:
                    pass
    export_level.write_level(out, m["layers"], DIR, list(images.items()), source=m.get("source", DIR), units=m.get("units", "shadow"))
    print("Editor-Modelle: %d (%s), %d Dreiecke" % (len(models), ", ".join("%s %d" % kv for kv in kinds.items()), added))
    return added


def corridor_hits(Q, centre, side=350.0, below=60.0, above=650.0):
    """bool per point of Q: inside the driving corridor around the centre line `centre` (n, 3):
    closer than `side` horizontally and between `below` under and `above` over it (source units)"""
    hit = np.zeros(len(Q), bool)
    for i in range(0, len(Q), 4096):
        q = Q[i:i + 4096]
        d = np.hypot(q[:, None, 0] - centre[None, :, 0], q[:, None, 2] - centre[None, :, 2])
        near = d < side
        dy = q[:, None, 1] - centre[None, :, 1]
        hit[i:i + 4096] = (near & (dy > -below) & (dy < above)).any(1)
    return hit


# ---------------------------------------------------------------- areas drawn in the Strecken-Editor
# route["flaechen"]: [{"art": "platte" | "weg" | "wand" | "decke", "punkte": [[x, y, z] level units on the surface],
#   "hoehe": Riders units (plate thickness / wall height), "breite": Riders units (path width),
#   "textur": texture path below strecken/, "kollision": COLLISION_FLAGS key,
#   optional (23.12., fills of holes): "kachel": Riders units per texture repeat (default 8, take the neighbour's),
#   "farbe": [r, g, b(, a)] or "auto" (vertex colour; "auto" = median of the level triangles around the area,
#   so a fill gets the same shading as its surroundings; default white as before)}]
# "decke": like a plate, but the surface faces DOWN (ceiling over an opening), no sides.
# A plate that is not about horizontal (|normal y| < 0.9) is cut in its own plane, maps its texture on that plane
# (not on x/z), is drawn from both sides and has no thickness: slopes and upright patches of fills.
# The exporter only keeps floors near the course or near route["shortcuts"]: every area is entered
# there as well (type "flaeche"), so it gets its collision.
def _ear_clip(P2):
    """triangles (index triples) of a simple polygon given in 2D"""
    idx = list(range(len(P2)))
    area = sum(P2[i][0] * P2[(i + 1) % len(P2)][1] - P2[(i + 1) % len(P2)][0] * P2[i][1] for i in range(len(P2)))
    if area < 0:
        idx.reverse()
    out, guard = [], 0
    while len(idx) > 3 and guard < 5000:
        guard += 1
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            ax, ay = P2[a]; bx, by = P2[b]; cx, cy = P2[c]
            if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) <= 0:
                continue
            inside = False
            for j in idx:
                if j in (a, b, c):
                    continue
                px, py = P2[j]
                d1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                d2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
                d3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
                if d1 >= 0 and d2 >= 0 and d3 >= 0:
                    inside = True
                    break
            if not inside:
                out.append((a, b, c))
                idx.pop(k)
                break
        else:
            break
    if len(idx) == 3:
        out.append(tuple(idx))
    return out


def _flaechen_uv(pts, tile):
    """texture coordinates of a plate: x/z / tile when it lies about flat (as always), else on its own plane
    (u horizontal along the plane, v up the slope), so steep fills are not stretched"""
    c = pts.mean(0)
    nrm = np.zeros(3)
    for i in range(len(pts)):                          # Newell normal
        a, b = pts[i] - c, pts[(i + 1) % len(pts)] - c
        nrm += np.cross(a, b)
    nn = np.linalg.norm(nrm)
    if nn < 1e-9 or abs(nrm[1]) / nn >= 0.9:
        return (lambda T: T[:, [0, 2]] / tile), None
    nrm /= nn
    u = np.cross([0.0, 1.0, 0.0], nrm)
    u /= np.linalg.norm(u)
    v = np.cross(nrm, u)
    return (lambda T: np.stack([T @ u, -(T @ v)], 1) / tile), (u, v)


def area_triangles(f, sc):
    """-> [(P (3,3), UV (3,2))] of one area, level units"""
    pts = np.asarray(f.get("punkte") or [], float)
    art, tris = f.get("art", "platte"), []
    tile = float(f.get("kachel", 8.0)) * sc            # texture repeats every 8 Riders units (or "kachel")
    if art in ("platte", "decke") and len(pts) >= 3:
        th = float(f.get("hoehe", 2.0)) * sc
        uvf, ebene = _flaechen_uv(pts, tile)
        if ebene is not None:                          # steep / upright plate (fills): cut in its own plane,
            u, v = ebene                               # both sides, no thickness
            for a, b, c in _ear_clip(np.stack([pts @ u, pts @ v], 1).tolist()):
                for o in ((a, b, c), (a, c, b)):
                    T = pts[list(o)]
                    tris.append((T, uvf(T)))
            return tris
        for a, b, c in _ear_clip(pts[:, [0, 2]].tolist()):
            T = pts[[a, b, c]]
            if art == "decke":                         # facing down
                T = T[[0, 2, 1]]
            tris.append((T, uvf(T)))
        if art == "decke":
            return tris
        for i in range(len(pts)):                      # sides down to the thickness
            p, q = pts[i], pts[(i + 1) % len(pts)]
            L = np.linalg.norm(q - p) / tile
            quad = [p, q, q - [0, th, 0], p - [0, th, 0]]
            uv = [[0, 0], [L, 0], [L, th / tile], [0, th / tile]]
            tris += [(np.array([quad[0], quad[1], quad[2]]), np.array([uv[0], uv[1], uv[2]])),
                     (np.array([quad[0], quad[2], quad[3]]), np.array([uv[0], uv[2], uv[3]]))]
    elif art == "weg" and len(pts) >= 2:
        half = float(f.get("breite", 20.0)) * sc / 2
        L, R = [], []
        for i in range(len(pts)):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            t[1] = 0
            t /= np.linalg.norm(t) + 1e-9
            n = np.array([t[2], 0, -t[0]])
            L.append(pts[i] + n * half)
            R.append(pts[i] - n * half)
        v = 0.0
        for i in range(len(pts) - 1):
            dv = np.linalg.norm(pts[i + 1] - pts[i]) / (2 * half)
            uv = [[0, v], [1, v], [1, v + dv], [0, v + dv]]
            q = [L[i], R[i], R[i + 1], L[i + 1]]
            tris += [(np.array([q[0], q[1], q[2]]), np.array([uv[0], uv[1], uv[2]])),
                     (np.array([q[0], q[2], q[3]]), np.array([uv[0], uv[2], uv[3]]))]
            v += dv
    elif art == "wand" and len(pts) >= 2:
        h = float(f.get("hoehe", 8.0)) * sc
        u = 0.0
        for i in range(len(pts) - 1):
            p, q = pts[i], pts[i + 1]
            du = np.linalg.norm(q - p) / tile
            quad = [p, q, q + [0, h, 0], p + [0, h, 0]]
            uv = [[u, h / tile], [u + du, h / tile], [u + du, 0], [u, 0]]
            for o in ((0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)):          # both sides
                tris.append((np.array([quad[o[0]], quad[o[1]], quad[o[2]]]), np.array([uv[o[0]], uv[o[1]], uv[o[2]]])))
            u += du
    return tris


def area_shortcut(f, sc):
    """collision registration of an area (Riders units) for the exporter"""
    pts = np.asarray(f.get("punkte") or [], float) / sc
    if not len(pts):
        return None
    if f.get("art") == "weg":
        return {"type": "flaeche", "pts": pts.round(2).tolist(), "half_width": float(f.get("breite", 20.0)) / 2}
    c = pts.mean(0)
    r = float(np.max(np.linalg.norm((pts - c)[:, [0, 2]], axis=1))) if len(pts) > 1 else 5.0
    if f.get("art") == "wand":
        return {"type": "flaeche", "pts": pts.round(2).tolist(), "half_width": 4.0}
    return {"type": "flaeche", "pts": [c.round(2).tolist(), (c + [0.01, 0, 0]).round(2).tolist()], "half_width": r}


def _flaechen_farbe(farbe, tris, P, C, eigene, M, sc, umkreis=6.0, gleich=()):
    """vertex colour of an area: None -> white (as before), [r, g, b(, a)] -> that, "auto" -> median colour of the
    level triangles (not areas) whose centre lies within umkreis Riders units of the area - those with the area's own
    texture first (within 4 x umkreis), so a sand fill takes the dune's shade, not the wall's next to it.
    "auto" returns a function corner -> colour (shade of the nearest neighbour corners), the others a fixed colour"""
    if farbe is None:
        return (255, 255, 255, 255)
    if farbe != "auto":
        c = [int(v) for v in farbe] + [255] * (4 - len(farbe))
        return tuple(c[:4])
    if not tris:
        return (255, 255, 255, 255)
    V = np.concatenate([T for T, _U in tris]).astype(float)
    cen = P.reshape(-1, 3, 3).mean(1).astype(float)
    sel = []
    for mats_, um in ((list(gleich), 4 * umkreis), (eigene, umkreis)):
        if not len(mats_):
            continue
        lo, hi = V.min(0) - um * sc, V.max(0) + um * sc
        sel = np.nonzero(np.all((cen >= lo) & (cen <= hi), 1) & np.isin(M, mats_))[0]
        if len(sel):
            d = np.min(np.linalg.norm(cen[sel][:, None, :] - V[None, ::max(1, len(V) // 300), :], axis=2), 1)
            sel = sel[d <= um * sc]
        if len(sel):
            break
    if not len(sel):
        return (255, 255, 255, 255)
    med = np.median(C[sel].reshape(-1, 4).astype(float), 0)
    QP = P[sel].reshape(-1, 3).astype(float)            # per corner: shade of the nearest neighbour corners
    QC = C[sel].reshape(-1, 4).astype(float)            # (inverse distance), so a large fill keeps the light and
    reich = 4 * umkreis * sc                            # dark patches of the dune / wall next to it

    def ecke(v):
        d = np.linalg.norm(QP - np.asarray(v, float), axis=1)
        k = np.argsort(d)[:8]
        wgt = 1.0 / np.maximum(d[k], 0.05 * sc) ** 2
        c = (QC[k, :3] * wgt[:, None]).sum(0) / wgt.sum()
        a = min(1.0, d[k[0]] / reich)                   # far from every neighbour -> towards the median
        c = c * (1 - a) + med[:3] * a
        return tuple(int(round(x)) for x in c) + (255,)
    return ecke


@rezept.schritt("streckenbau.add_flaechen", lambda a: DIR)
def add_flaechen(route, sc=None):
    """bake the editor areas into the level (after the build script's own bake) and register them
    for the collision in route.json (route["shortcuts"] entries of type "flaeche")"""
    import export_level
    from PIL import Image
    areas = route.get("flaechen") or []
    sc = sc or route.get("scale", 7) or 7
    rp = os.path.join(DIR, "route.json")
    disk = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else route
    disk["shortcuts"] = [s for s in disk.get("shortcuts", []) if s.get("type") != "flaeche"]
    if not areas:
        json.dump(disk, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        return 0
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    mats = [x["texture"] for x in m["materials"]]
    out = [(mats[M[t]], int(L[t]), int(F[t]),
            tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3)))
           for t in range(n)]
    images, added = {}, 0
    for k, f in enumerate(areas):
        url = f.get("textur") or "original_02_splash_canyon/tex/st02_road_04.png"
        name = "fl_" + os.path.splitext(os.path.basename(url))[0][:24]
        flag = COLLISION_FLAGS.get(f.get("kollision") or ("hindernis" if f.get("art") == "wand" else "boden"), 0)
        tris = area_triangles(f, sc)
        eigene = [i for i, x in enumerate(mats) if not x.startswith("fl_")]
        gleich = [i for i, x in enumerate(mats) if x == name[3:] or x.startswith(name[3:])]
        farbe = _flaechen_farbe(f.get("farbe"), tris, P, C, eigene, M, sc, gleich=gleich)
        if callable(farbe) and f.get("hell"):           # "hell": factor on the "auto" shade (keeps a marker
            _f, _h = farbe, float(f["hell"])            # like Mystic's red power track visible, 23.12.)
            farbe = lambda v, _f=_f, _h=_h: tuple(min(255, int(round(x * _h))) for x in _f(v)[:3]) + (255,)
        for T, U in tris:
            out.append((name, 0, flag, tuple((tuple(map(float, T[i])), tuple(map(float, U[i])),
                                              farbe(T[i]) if callable(farbe) else farbe) for i in range(3))))
            added += 1
        if name not in images and name not in mats:
            try:
                images[name] = Image.open(os.path.join(os.path.dirname(DIR), url)).convert("RGBA")
            except OSError:
                pass
        reg = area_shortcut(f, sc)
        if reg and flag != 2:
            disk["shortcuts"].append(reg)
    export_level.write_level(out, m["layers"], DIR, list(images.items()), source=m.get("source", DIR), units=m.get("units", "shadow"))
    json.dump(disk, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("Flächen: %d, %d Dreiecke" % (len(areas), added))
    return added
