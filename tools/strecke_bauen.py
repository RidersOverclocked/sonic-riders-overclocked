"""BOOST: build a track drawn in the Strecken-Editor (user 2026-12-03: tracks from scratch).

    python tools/strecke_bauen.py <track folder in strecken/>

Reads strecken/<track>/route.json:
    points            course line (level units, editor)    -> road with side walls
    einstellungen     {"fahrbahn", "rand", "boden": texture paths below strecken/,
                       "untergrund": "boden" | "abgrund" | "wasser", "himmel": "tag" | "abend" |
                       "nacht" | "sturm" | "daten", "tint": {"color", "amount"}, "breite": Riders units,
                       "region": 1-8}
    rails, models, objects, ramps, rides, sections        as edited
and writes the baked level (level.bin/json, tex/), bauplan.json, sky.png and the fields the exporter
needs (rail_paths, objects when objects_auto is not false). The track is then built into the ISO by
BOOST like every other track.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402
import streckenbau as sb  # noqa: E402

LIB = bk.LIB
LIFT = 2.0                              # route points float this many Riders units above the road (editor)
DEFAULTS = {
    "fahrbahn": "original_01_metal_city/tex/st01_road01.png",
    "rand": "original_01_metal_city/tex/st01_roadwall01.png",
    "boden": "original_02_splash_canyon/tex/st02_ground_06k.png",
    "untergrund": "boden", "himmel": "tag", "breite": 30.0, "rand_hoehe": 5.0,
    "tint": {"color": "#ffffff", "amount": 0.0}, "region": 1,
}
RING, ITEM, PANEL = 0x834, 0x7DA, 0x83E
SKY_KIND = {"abend": "abend", "nacht": "nacht", "sturm": "sturm", "daten": "daten"}


def spline(P, closed, step):
    """centripetal Catmull-Rom through the points, about every `step` units"""
    P = np.asarray(P, float)
    if len(P) < 3:
        return P
    ext = np.vstack([P[-1], P, P[0], P[1]]) if closed else np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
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
    if not closed:
        out.append(P[-1])
    return np.array(out)


def road_band(P, half, wall, closed):
    """road floor (+ side walls of height `wall`) along P -> pos/uv/col/mat arrays (mat 0 road, 1 wall)"""
    n = len(P)
    nxt = (lambda i: (i + 1) % n) if closed else (lambda i: min(i + 1, n - 1))
    prv = (lambda i: (i - 1) % n) if closed else (lambda i: max(i - 1, 0))
    L, R = [], []
    for i in range(n):
        t = P[nxt(i)] - P[prv(i)]
        t[1] = 0
        t /= np.linalg.norm(t) + 1e-9
        nrm = np.array([t[2], 0, -t[0]])
        L.append(P[i] + nrm * half[i])
        R.append(P[i] - nrm * half[i])
    seg = np.linalg.norm(np.diff(np.vstack([P, P[:1]]) if closed else P, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    W = 2 * float(np.mean(half))
    pos, uv, mat = [], [], []

    def quad(a, b, c, d, ua, ub, uc, ud, m):
        for tri, tuv in (((a, b, c), (ua, ub, uc)), ((a, c, d), (ua, uc, ud))):
            q = np.array(tuv, float)
            q -= np.floor(q.min(0))
            pos.append(np.array(tri))
            uv.append(q)
            mat.append(m)
    for i in range(n if closed else n - 1):
        j = nxt(i)
        v0, v1 = cum[i] / W, cum[i + 1] / W
        quad(L[i], R[i], R[j], L[j], (0, v0), (1, v0), (1, v1), (0, v1), 0)
        if wall > 0:
            r = wall / W
            quad(L[i], L[j], L[j] + [0, wall, 0], L[i] + [0, wall, 0], (v0, 0), (v1, 0), (v1, r), (v0, r), 1)
            quad(R[j], R[i], R[i] + [0, wall, 0], R[j] + [0, wall, 0], (v1, 0), (v0, 0), (v0, r), (v1, r), 1)
    out = {"pos": np.array(pos, np.float32), "uv": np.array(uv, np.float32),
           "col": np.full((len(pos), 3, 4), 255, np.uint8), "mat": np.array(mat, np.int32)}
    T = out["pos"]
    if len(T):                                  # floors face up
        nr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        flip = (nr[:, 1] < 0) & (np.abs(nr[:, 1]) > 0.5 * np.linalg.norm(nr, axis=1))
        T[flip] = T[flip][:, [0, 2, 1]]
        out["uv"][flip] = out["uv"][flip][:, [0, 2, 1]]
    return out


def ground_plane(P, y, margin, tile):
    """flat ground under the whole track (grid of tiles, uv repeats every `tile` units)"""
    x0, z0 = P[:, 0].min() - margin, P[:, 2].min() - margin
    x1, z1 = P[:, 0].max() + margin, P[:, 2].max() + margin
    step = tile * 4
    xs = np.arange(x0, x1 + step, step)
    zs = np.arange(z0, z1 + step, step)
    pos, uv = [], []
    for xa, xb in zip(xs[:-1], xs[1:]):
        for za, zb in zip(zs[:-1], zs[1:]):
            a, b, c, d = [xa, y, za], [xa, y, zb], [xb, y, zb], [xb, y, za]
            ua, ub, uc, ud = [0, 0], [0, 4], [4, 4], [4, 0]
            pos += [[a, b, c], [a, c, d]]
            uv += [[ua, ub, uc], [ua, uc, ud]]
    n = len(pos)
    return {"pos": np.array(pos, np.float32), "uv": np.array(uv, np.float32),
            "col": np.full((n, 3, 4), 255, np.uint8), "mat": np.zeros(n, np.int32)}


def tex(url, name):
    return {"name": name, "url": url}


def auto_objects(D, sc, closed, density=1.0):
    """rings, item boxes and dash panels along the course (Riders units), like the originals:
    ring rows every ~300, item rows every ~600, a dash panel every ~700 units"""
    Pr = D / sc
    seg = np.linalg.norm(np.diff(np.vstack([Pr, Pr[:1]]) if closed else Pr, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]

    def at(d):
        d = d % total if closed else min(max(d, 0), total - 1e-3)
        i = int(np.searchsorted(cum, d, side="right") - 1)
        i = min(i, len(Pr) - 1)
        j = (i + 1) % len(Pr) if closed else min(i + 1, len(Pr) - 1)
        f = Pr[j] - Pr[i]
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        t = (d - cum[i]) / max(seg[i] if i < len(seg) else 1, 1e-6)
        p = Pr[i] + (Pr[j] - Pr[i]) * t
        p[1] -= LIFT
        return p, f, np.array([f[2], 0, -f[0]])
    head = lambda f: round(math.degrees(math.atan2(f[0], f[2])), 1)
    out = []
    start, end = 120.0, total - (60.0 if closed else 150.0)
    d, k = start, 0
    while d < end:
        p, f, s = at(d)
        lane = (-5.0, 0.0, 5.0)[k % 3]
        for r in range(5):
            q, _f, s2 = at(d + 6 * r)
            out.append({"type": RING, "pos": (q + s2 * lane + [0, 0.5, 0]).round(3).tolist(), "yaw": 0.0})
        if k % 2 == 1:
            q, f2, s2 = at(d + 150)
            for o in (-7.0, 0.0, 7.0):
                out.append({"type": ITEM, "pos": (q + s2 * o + [0, 1.0, 0]).round(3).tolist(), "yaw": head(f2)})
        if k % 3 == 2:
            q, f2, _s = at(d + 240)
            out.append({"type": PANEL, "pos": (q + [0, 0.2, 0]).round(3).tolist(), "yaw": head(f2), "par": [200.0, 0.0, 0.0]})
        d += 300.0 / max(0.3, density)
        k += 1
    return out


def build(track):
    d = os.path.join(LIB, track)
    rp = os.path.join(d, "route.json")
    route = json.load(open(rp, encoding="utf-8"))
    sc = route.get("scale", 7) or 7
    cfg = dict(DEFAULTS)
    cfg.update(route.get("einstellungen") or {})
    route["einstellungen"] = cfg
    pts = route.get("points") or []
    if len(pts) < 3:
        raise SystemExit("Die Strecke braucht mindestens 3 Routenpunkte.")
    closed = not route.get("abschnitte")
    P = np.array([q["p"] for q in pts], float)
    # corridor half widths wl / wr are Riders units (exporter: Corridor); the road is a bit narrower
    # than the corridor so the invisible walls stand just outside the guard rails
    W = np.array([0.5 * (q.get("wl", cfg["breite"] / 2) + q.get("wr", cfg["breite"] / 2)) for q in pts], float) * sc * 0.9
    D = spline(P, closed, 40.0)
    # width per dense point: from the nearest route point
    near = np.argmin(((D[:, None, :] - P[None]) ** 2).sum(-1), axis=1)
    half = W[near]
    road = D - [0, LIFT * sc, 0]
    band = road_band(road, half, cfg["rand_hoehe"] * sc, closed)
    np.savez_compressed(os.path.join(d, "fahrbahn.npz"), **band)
    pieces = {"fahrbahn": {"kind": "raw", "name": "Fahrbahn", "file": track + "/fahrbahn.npz",
                           "textures": [tex(cfg["fahrbahn"], "eig_fahrbahn"), tex(cfg["rand"], "eig_rand")]}}
    placed = [{"piece": "fahrbahn", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1}]
    under = cfg["untergrund"]
    if under in ("boden", "wasser"):
        y = float(road[:, 1].min()) - 2.0 * sc
        gp = ground_plane(road, y, 140.0 * sc, 12.0 * sc)
        np.savez_compressed(os.path.join(d, "boden.npz"), **gp)
        name = "eig_boden" if under == "boden" else "eig_wasser"
        url = cfg["boden"] if under == "boden" else "_riders/textures/st02_Water_00.png"
        pieces["boden"] = {"kind": "raw", "name": "Untergrund", "file": track + "/boden.npz", "textures": [tex(url, name)]}
        placed.append({"piece": "boden", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    plan = {"version": 1, "name": track, "style": "heroes", "scale": sc, "pieces": pieces, "placed": placed,
            "tint": cfg.get("tint") or {"color": "#ffffff", "amount": 0}}
    json.dump(plan, open(os.path.join(d, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    # exporter fields
    rails = []
    for r in route.get("rails") or []:
        cp = np.array(r.get("points") or [], float)
        if len(cp) >= 2:
            rails.append({"pts": (sb.rail_spline(cp / sc, 2.0)).tolist(), "speed": r.get("speed", 240)})
    route["rail_paths"] = rails
    if route.get("objects_auto") is not False:
        route["objects"] = auto_objects(D, sc, closed, float(cfg.get("dichte", 1.0)))
    route["sky"] = SKY_KIND.get(cfg["himmel"])
    route.setdefault("shortcuts", [])
    json.dump(route, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    meta = bk.bake(track)
    sb.DIR = d
    if under == "wasser":
        _mark(d, ("eig_wasser",), 1)
    elif under == "abgrund":
        pass                                       # no ground: falling off = out (the game respawns)
    sb.add_rail_bars(rails, sc)
    sb.add_editor_models(route)
    sb.add_flaechen(route, sc)
    try:
        import sky_png
        import editor_schutz                       # 14.12.: the editor's sky choice (himmel_eigen) wins
        alt_ = editor_schutz.baukasten_vorher(d)
        if alt_.get(editor_schutz.HIMMEL_MARKE):
            sky_png.sky_png(alt_.get("sky_stage") or int(cfg.get("region", 1)), d, alt_.get("sky") or False)
        else:
            sky_png.sky_png(int(cfg.get("region", 1)), d, route["sky"] or False)
    except Exception as e:                         # sky preview only for the editor
        print("Himmel-Vorschau übersprungen:", e)
    try:                                           # preview image for the course menu (keeps a chosen one)
        if not os.path.exists(os.path.join(d, "menu_preview.png")) or route.get("vorschau_auto", True):
            import menu_preview
            menu_preview.render(track, 0.04, 40.0, 200.0)
    except Exception as e:
        print("Vorschaubild übersprungen:", e)
    n_obj = len(route.get("objects") or [])
    print("%s: %d Routenpunkte, Fahrbahn %d Dreiecke, %d Schienen, %d Objekte, Untergrund %s -> %d Dreiecke gesamt"
          % (track, len(pts), len(band["pos"]), len(rails), n_obj, under, meta["triangles"]))


def _mark(d, names, bit):
    sb.DIR = d
    m = json.load(open(os.path.join(d, "level.json")))
    n = m["triangles"]
    raw = bytearray(open(os.path.join(d, "level.bin"), "rb").read())
    M = np.frombuffer(bytes(raw[n * 74:n * 76]), "<u2")
    mats = [x["texture"] for x in m["materials"]]
    F = np.frombuffer(bytes(raw[n * 73:n * 74]), np.uint8).copy()
    for i, t in enumerate(mats):
        if t in names:
            F[M == i] |= bit
    raw[n * 73:n * 74] = F.tobytes()
    open(os.path.join(d, "level.bin"), "wb").write(raw)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    build(sys.argv[1])
