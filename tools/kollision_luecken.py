"""Find surfaces that look drivable but have no collision in the game (user 2026-12-13: "Ja, das Prüfwerkzeug soll
sie bauen." - after Dino Dino Jungle's wide bridge: its floor was in level.bin, the export's corridor filter
(export_seaside.build_collision) left it out, a rider drove onto it and fell through).

Compares per track
  * level.bin: every triangle that can be floor - collision-capable triangles (flag 2 "no collision" not set)
    facing up (ny >= 0.25) = "Boden laut level.bin"; for tracks whose collision is a game's own collision
    layer ("kollision_original", look marked flag 2) also the flat look (ny >= 0.85) = "Optik wie Fahrbahn"
  * spielkollision.bin (written by every export): the floor the game really gets
A surface is "missing" where no game floor lies within +-MAX_DY under / over its centre.
"Reachable" = the centre lies at most NAH Riders units beside the course line (beyond its corridor width),
at most HOCH above / below it, and no game wall cuts the straight way from the line to it (two heights).

    python tools/kollision_luecken.py [platz|ordner ...]        default: every slot of zielplaetze.json
    python tools/kollision_luecken.py --linie <ordner> [--probe]  B5: course line on to the visible floor (raise only)
    python tools/kollision_luecken.py --setzen <ordner> ...     B3: proposals -> route.auto_waende (invisible walls;
        entries switched off by the user ("aus": true) stay; inside the corridor only as hint, switched off)
        -> work/kollision_luecken/<ordner>.png (top view), <ordner>.json, liste.md (all tracks)

Top view: look grey (brighter = higher), game floor green, game walls blue, course line red with point
numbers every 5, missing + reachable surfaces RED, missing but out of reach / behind a wall light pink.
B2 (2026-12-13): ORANGE = visible upright part (fence / railing, 0.8-15 high, foot near line height, up to width + 40
beside the line, no plants) without a game wall within 3; YELLOW = drop edge (game floor ends, nothing within 10
below beyond it, no wall in between); VIOLET dots = visible floor more than 1.5 above the game floor (>= 3 of 9
samples across the corridor). Columns in liste.md / keys "zaeune", "kanten", "unter_modell" in <ordner>.json.
Reads only (track folders of the user stay untouched).
"""
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(ROOT, "strecken")
OUT = os.path.join(ROOT, "work", "kollision_luecken")
MAX_DY = 3.0          # game floor this close above / below counts as "covered" (Riders units)
OPTIK_DY = 10.0       # look surfaces: the game's simplified collision may lie this far off the visible ground
MAX_DREIECK = 2500.0  # look triangles larger than this (Riders units^2) are far scenery / water planes
NAH = 40.0            # reachable: at most this far beyond the corridor edge
HOCH = 25.0           # ... at most this far below the course line
UEBER = 6.0           # ... and at most this far above it (higher surfaces are roofs / ledges out of reach)
WEIT = 150.0          # surfaces this far beside the corridor are looked at: a missing surface joined to a reachable
                      # one is reachable too (Dino's wide bridge leaves the course at a fork and runs 60+ beside it)
MIN_FLAECHE = 4.0     # clusters smaller than this (Riders units^2) are left out (slivers, seams)
ZELLE = 24.0          # grid cell (Riders units)
SPREAD_UNTER, SPREAD_UEBER = 60.0, 30.0   # level floor joined to a reachable spot spreads in this window (ramps, bridges)
UNTER_DACH = 30.0     # a surface below the line with game floor at most this far above it is hidden under the road


def _lade_level(d):
    m = json.load(open(os.path.join(d, "level.json")))
    nt = m["triangles"]
    nv = 3 * nt
    raw = open(os.path.join(d, "level.bin"), "rb").read()
    pos = np.frombuffer(raw, "<f4", nv * 3).reshape(nt, 3, 3).astype(np.float64)
    o = nv * 24 if m.get("version", 1) >= 2 else nv * 16
    lay = np.frombuffer(raw, np.uint8, nt, o)
    flg = np.frombuffer(raw, np.uint8, nt, o + nt)
    try:
        mat = np.frombuffer(raw, "<u2", nt, o + 2 * nt)
        namen = np.array([str(x.get("texture", "")) for x in m.get("materials", [])] + [""])
        m["_mat_namen"] = namen[np.minimum(mat, len(namen) - 1)]
    except ValueError:
        m["_mat_namen"] = np.array([""] * nt)
    return m, pos, lay, flg


def _materialien(m, raw_len):
    """texture name per triangle (level.bin material u16 after layer / flags), filled in by pruefen()"""
    return m.get("_mat_namen")


def _lade_spiel(d):
    m = json.load(open(os.path.join(d, "spielkollision.json")))
    T = np.fromfile(os.path.join(d, "spielkollision.bin"), "<f4").reshape(-1, 3, 3).astype(np.float64)
    n = m["anzahl"]
    return T[:n[0]], T[n[0]:n[0] + n[1]]


class _Gitter:
    """triangles per xz cell (Riders units)"""

    def __init__(self, T, zelle):
        self.T, self.z = T, zelle
        self.zellen = {}
        if not len(T):
            return
        lo = np.floor(T[:, :, [0, 2]].min(1) / zelle).astype(int)
        hi = np.floor(T[:, :, [0, 2]].max(1) / zelle).astype(int)
        for i, (a, b) in enumerate(zip(lo, hi)):
            for x in range(a[0], b[0] + 1):
                for z in range(a[1], b[1] + 1):
                    self.zellen.setdefault((x, z), []).append(i)

    def bei(self, x0, z0, x1=None, z1=None):
        x1 = x0 if x1 is None else x1
        z1 = z0 if z1 is None else z1
        out = set()
        for x in range(int(math.floor(min(x0, x1) / self.z)), int(math.floor(max(x0, x1) / self.z)) + 1):
            for z in range(int(math.floor(min(z0, z1) / self.z)), int(math.floor(max(z0, z1) / self.z)) + 1):
                out.update(self.zellen.get((x, z), ()))
        return np.fromiter(out, int) if out else np.zeros(0, int)


def _hoehen_unter(T, x, z):
    """y of every triangle of T over / under the point (x, z)"""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-9
    d = np.where(ok, d, 1)
    l1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
    l2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    l3 = 1 - l1 - l2
    e = -1e-3
    h = ok & (l1 >= e) & (l2 >= e) & (l3 >= e)
    return (l1 * a[:, 1] + l2 * b[:, 1] + l3 * c[:, 1])[h]


def _schnitt(T, o, d):
    """does the segment o -> o + d hit a triangle of T (Moeller-Trumbore, 0 < t < 1)"""
    if not len(T):
        return False
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-9
    f = np.where(ok, 1 / np.where(ok, a, 1), 0)
    s = o - T[:, 0]
    u = f * (s * h).sum(1)
    q = np.cross(s, e1)
    v = f * (q @ d)
    t = f * (e2 * q).sum(1)
    return bool((ok & (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < 1)).any())


def _linie(route, sc):
    P = np.array([q["p"] for q in route["points"]], float) / sc
    W = np.array([max(float(q.get("wl") or 30), float(q.get("wr") or 30)) for q in route["points"]])
    return P, W


def _flaeche(T):
    return np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2


def _ohne_auto_waende(W, route, sc):
    """the export already put route.auto_waende into spielkollision.bin: those walls must not count as 'a wall is
    there' - else proposing again drops every fence wall (BOOST card 13.12.: 12 instead of 27 on Dino)"""
    aw = [e for e in route.get("auto_waende") or [] if not e.get("aus")]
    if not aw or not len(W):
        return W
    weg = np.zeros(len(W), bool)
    for e in aw:
        a, b = np.array(e["a"], float) / sc, np.array(e["b"], float) / sc
        ab = (b - a)[[0, 2]]
        l2 = float(ab @ ab) or 1.0
        auf = np.ones(len(W), bool)
        for v in range(3):
            q = W[:, v, [0, 2]] - a[[0, 2]]
            t = (q @ ab) / l2
            d = np.linalg.norm(q - np.outer(t, ab), axis=1)
            auf &= (d < 0.3) & (t > -0.05) & (t < 1.05)
        weg |= auf
    return W[~weg]


def pruefen(ordner):
    d = os.path.join(ST, ordner)
    route = json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))
    sc = float(route.get("scale") or 1)
    m, pos, lay, flg = _lade_level(d)
    pos = pos / sc
    B, W = _lade_spiel(d)
    B, W = B / sc, W / sc
    W = _ohne_auto_waende(W, route, sc)
    P, Wb = _linie(route, sc)
    orig = bool(route.get("kollision_original"))
    n = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
    ny = np.abs(n[:, 1]) / (np.linalg.norm(n, axis=1) + 1e-12)
    boden = (flg & 2 == 0) & (ny >= 0.25) & (flg & 4 == 0) & (flg & 16 == 0)
    optik = np.zeros(len(pos), bool)
    if orig:
        optik = (flg & 2 != 0) & (lay == 0) & (ny >= 0.85) & (_flaeche(pos) <= MAX_DREIECK)
    kand = boden | optik
    cen = pos.mean(1)
    # distance to the line (top view) per candidate - only near the line is interesting at all
    seg_a, seg_b = P, np.roll(P, -1, 0)
    if route.get("abschnitte") or len(P) < 3:
        seg_a, seg_b = P[:-1], P[1:]
    idx = np.where(kand)[0]
    best_d = np.full(len(idx), 1e9)
    best_s = np.zeros(len(idx), int)
    best_t = np.zeros(len(idx))
    C2 = cen[idx][:, [0, 2]]
    for s, (a, b) in enumerate(zip(seg_a, seg_b)):
        ab = (b - a)[[0, 2]]
        l2 = float(ab @ ab) or 1.0
        t = np.clip(((C2 - a[[0, 2]]) @ ab) / l2, 0, 1)
        q = a[[0, 2]] + t[:, None] * ab
        dd = np.linalg.norm(C2 - q, axis=1)
        bb = dd < best_d
        best_d[bb], best_s[bb], best_t[bb] = dd[bb], s, t[bb]
    sn = len(seg_a)
    w = Wb[best_s % len(Wb)]
    nah = best_d <= w + WEIT
    idx, best_d, best_s, best_t, w = idx[nah], best_d[nah], best_s[nah], best_t[nah], w[nah]
    gb = _Gitter(B, ZELLE)
    gw = _Gitter(W, ZELLE)
    fehlt, erreichbar, fenster = [], [], []
    LB = pos[boden]                                   # the level's own floor (for look surfaces)
    gl = _Gitter(LB, ZELLE) if orig else None

    def gedeckt(T, g, p, tol, oben=0.0):
        """game floor at the same height - or (oben > 0) up to oben above it: the surface lies hidden under a
        road / bridge (Baukasten roads float ~5 over their ground plane)"""
        tri = g.bei(p[0], p[2])
        ys = _hoehen_unter(T[tri], p[0], p[2]) if len(tri) else np.zeros(0)
        return len(ys) and (np.abs(ys - p[1]).min() <= tol or ((ys > p[1]) & (ys - p[1] <= oben)).any())

    for k, i in enumerate(idx):
        x, y, z = cen[i]
        proben = [cen[i]] + [(cen[i] + v) / 2 for v in pos[i]]
        tol = OPTIK_DY if optik[i] else MAX_DY
        a, b = seg_a[best_s[k]], seg_b[best_s[k]]
        unter = y < (a + (b - a) * best_t[k])[1] - MAX_DY          # below the course line
        offen = [p for p in proben if not gedeckt(B, gb, p, tol, UNTER_DACH if unter else 0.0)]
        if optik[i]:
            offen = [p for p in offen if not gedeckt(LB, gl, p, tol)]
        if len(offen) < 3:
            continue
        a, b = seg_a[best_s[k]], seg_b[best_s[k]]
        q = a + (b - a) * best_t[k]
        dy = y - q[1]
        fehlt.append(i)
        fenster.append((-HOCH <= dy <= UEBER) or (boden[i] and -SPREAD_UNTER <= dy <= SPREAD_UEBER))
        if best_d[k] > w[k] + NAH or dy > UEBER or dy < -HOCH:
            erreichbar.append(False)
            continue
        # straight way from the line to the surface, 1.5 and 4 units above the lower end
        frei = False
        if best_d[k] <= w[k] * 0.8:
            # inside the corridor: a hole in the road only at road height (lower = ground under a raised road)
            frei = abs(dy) <= MAX_DY
        else:
            for hoch in (1.5, 4.0):
                o = np.array([q[0], max(q[1], y) + hoch, q[2]])
                e = np.array([x, max(q[1], y) + hoch, z])
                tri = gw.bei(o[0], o[2], e[0], e[2])
                if not _schnitt(W[tri], o, e - o):
                    frei = True
                    break
        erreichbar.append(frei)
    fehlt = np.array(fehlt, int)
    erreichbar = np.array(erreichbar, bool)
    fenster = np.array(fenster, bool)
    # clusters: missing reachable triangles sharing a grid cell (8 units) = one spot
    stellen = []
    if len(fehlt):
        # clusters: missing triangles sharing a corner (rounded to 0.5); a cluster of level floor is reachable when
        # one of its triangles is (look surfaces: only the reachable ones themselves - the terrain is one mesh)
        eltern = list(range(len(fehlt)))

        def wurzel(a):
            while eltern[a] != a:
                eltern[a] = eltern[eltern[a]]
                a = eltern[a]
            return a
        ecke = {}
        for j, i in enumerate(fehlt):
            if not fenster[j]:                        # only surfaces in the line's height window spread
                continue
            for v in pos[i]:
                for key in ({("b",) + tuple(np.round(v * 2).astype(int))} if boden[i] else
                            {("o", j) if not erreichbar[j] else ("z",) + tuple(np.floor(v[[0, 2]] / 8.0).astype(int))}):
                    if key in ecke:
                        a, b = wurzel(j), wurzel(ecke[key])
                        if a != b:
                            eltern[a] = b
                    else:
                        ecke[key] = j
        gruppen = {}
        for j in range(len(fehlt)):
            gruppen.setdefault(wurzel(j), []).append(j)
        for js in gruppen.values():
            if not erreichbar[js].any():
                continue
            erreichbar[js] = True
            teile = [int(fehlt[j]) for j in js]
            T = pos[teile]
            fl = float(_flaeche(T).sum())
            if fl < MIN_FLAECHE:
                continue
            c = T.reshape(-1, 3).mean(0)
            pi = int(np.argmin(np.linalg.norm(P[:, [0, 2]] - c[[0, 2]], axis=1)))
            art = "Optik wie Fahrbahn" if optik[teile].all() else ("Boden laut level.bin" if boden[teile].all() else "gemischt")
            lage = float(min(np.linalg.norm(P[:, [0, 2]] - c[[0, 2]], axis=1)))
            stellen.append({"punkt": pi, "mitte": [round(float(v), 1) for v in c], "flaeche": round(fl, 1),
                            "dreiecke": len(teile), "art": art, "abstand_linie": round(lage, 1),
                            "breite": round(float(Wb[pi]), 1), "_teile": teile})
    stellen.sort(key=lambda s: -s["flaeche"])
    return {"ordner": ordner, "sc": sc, "pos": pos, "lay": lay, "flg": flg, "B": B, "W": W, "P": P,
            "fehlt": fehlt, "erreichbar": erreichbar, "stellen": stellen, "orig": orig,
            "route": route, "Wb": Wb, "mat": _materialien(m, raw_len=len(pos))}


# ---- B2 (2026-12-13, plan_auto_waende_kollision.md, user: "Ja, das Prüfwerkzeug soll sie bauen."): fences
# without a game wall (orange), drop edges without a wall (yellow), visible floor above the game floor (violet)
ZAUN_H = (0.8, 15.0)      # height of a visible upright part that counts as fence / railing / wall
ZAUN_BODEN = 6.0          # its foot at most this far from the course line height (higher = gate / passage)
ZAUN_WEIT = 40.0          # at most this far beyond the corridor edge
ZAUN_WAND = 3.0           # a game wall this close counts as "has a wall"
PFLANZEN = ("tree", "leaf", "forest", "grass", "flag", "plant", "bush", "happa", "kusa", "flower", "hana_")
KANTE_TIEF = 10.0         # drop edge: beyond the floor's end nothing within this depth
UNTER_MODELL = 1.5        # violet: visible top surface this far above the game floor


def _abstand_dreiecke(p, T):
    """distance from point p to each triangle of T (closest point, Ericson)"""
    if not len(T):
        return np.zeros(0)
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - b
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - c
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    den = va + vb + vc
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    v, w = vb / den, vc / den
    q = a + ab * v[:, None] + ac * w[:, None]
    # outside regions: fall back to the closest of the three edges
    def kante(x, y):
        e = y - x
        t = np.clip(((p - x) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
        return x + e * t[:, None]
    drin = (va >= 0) & (vb >= 0) & (vc >= 0)
    kand = np.stack([kante(a, b), kante(b, c), kante(c, a)])
    dk = np.linalg.norm(kand - p, axis=2).min(0)
    return np.where(drin, np.linalg.norm(q - p, axis=1), dk)


def _seitlich(P, i, geschlossen):
    n = len(P)
    a = P[(i + 1) % n] if geschlossen or i + 1 < n else P[i]
    b = P[i - 1] if geschlossen or i > 0 else P[i]
    t = a - b
    t = t / (np.linalg.norm(t[[0, 2]]) + 1e-9)
    return np.array([-t[2], 0.0, t[0]])


def _gruppen_ecken(T):
    """index groups of triangles sharing a corner (rounded to 0.5)"""
    eltern = list(range(len(T)))

    def wurzel(a):
        while eltern[a] != a:
            eltern[a] = eltern[eltern[a]]
            a = eltern[a]
        return a
    ecke = {}
    for j, t in enumerate(T):
        for v in t:
            key = tuple(np.round(v * 2).astype(int))
            if key in ecke:
                x, y = wurzel(j), wurzel(ecke[key])
                if x != y:
                    eltern[x] = y
            else:
                ecke[key] = j
    g = {}
    for j in range(len(T)):
        g.setdefault(wurzel(j), []).append(j)
    return list(g.values())


def zusatz(r):
    """-> {"zaeune": [...], "kanten": [...], "unter_modell": [...]} (lists of spots, see module doc / B2)"""
    pos, lay, flg, B, W, P, Wb, route = r["pos"], r["lay"], r["flg"], r["B"], r["W"], r["P"], r["Wb"], r["route"]
    mat = r.get("mat")
    if mat is None:
        mat = np.array([""] * len(pos))
    geschlossen = not route.get("abschnitte") and len(P) >= 3
    gb, gw = _Gitter(B, ZELLE), _Gitter(W, ZELLE)
    n = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
    nl = np.linalg.norm(n, axis=1) + 1e-12
    ny = np.abs(n[:, 1]) / nl
    cen = pos.mean(1)
    # nearest line point per triangle (top view)
    nah_i = np.zeros(len(pos), int)
    nah_d = np.full(len(pos), 1e9)
    for i0 in range(0, len(P), 64):
        d = np.linalg.norm(cen[:, None, [0, 2]] - P[None, i0:i0 + 64, [0, 2]], axis=2)
        k = d.argmin(1)
        dd = d[np.arange(len(d)), k]
        bb = dd < nah_d
        nah_d[bb], nah_i[bb] = dd[bb], (k + i0)[bb]
    out = {"zaeune": [], "kanten": [], "unter_modell": []}

    # orange: visible upright parts beside the course without a game wall within ZAUN_WAND
    pflanze = np.array([any(w in str(x).lower() for w in PFLANZEN) for x in mat])
    hoch = pos[:, :, 1].max(1) - pos[:, :, 1].min(1)
    fuss = pos[:, :, 1].min(1) - P[nah_i, 1]
    # parts on the road itself (bridge planks, steps, gates) are not fences: only from 2 inside the edge outwards
    kand = np.where((lay == 0) & (ny < 0.3) & ~pflanze & (hoch > 0.05) & (nah_d <= Wb[nah_i] + ZAUN_WEIT)
                    & (nah_d >= Wb[nah_i] - 2.0)
                    & (np.abs(fuss) <= ZAUN_BODEN + ZAUN_H[1]))[0]
    if len(kand):
        gruppen = _gruppen_ecken(pos[kand])
        ohne = []
        for js in gruppen:
            tri = kand[js]
            V = pos[tri].reshape(-1, 3)
            h = V[:, 1].max() - V[:, 1].min()
            f = V[:, 1].min() - P[nah_i[tri], 1].min()
            if not (ZAUN_H[0] <= h <= ZAUN_H[1]) or abs(f) > ZAUN_BODEN:
                continue
            for t in tri:
                c = cen[t]
                wt = gw.bei(c[0] - ZAUN_WAND, c[2] - ZAUN_WAND, c[0] + ZAUN_WAND, c[2] + ZAUN_WAND)
                if not len(wt) or _abstand_dreiecke(c, W[wt]).min() > ZAUN_WAND:
                    ohne.append(int(t))
        if ohne:
            for js in _gruppen_ecken(pos[ohne]):
                tri = [ohne[j] for j in js]
                V = pos[tri].reshape(-1, 3)
                xz = V[:, [0, 2]]
                lang = float(np.linalg.norm(xz.max(0) - xz.min(0)))
                if lang < 2.0:
                    continue
                c = V.mean(0)
                pi = int(nah_i[tri[0]])
                out["zaeune"].append({"punkt": pi, "mitte": [round(float(v), 1) for v in c], "laenge": round(lang, 1),
                                      "hoehe": round(float(V[:, 1].max() - V[:, 1].min()), 1), "dreiecke": len(tri),
                                      "material": str(mat[tri[0]]), "_teile": tri})
        out["zaeune"].sort(key=lambda z: -z["laenge"])

    # yellow: game floor ends inside / at the corridor, beyond it nothing within KANTE_TIEF, no wall in between
    roh = []
    schritte = [i + f for i in range(len(P) - (0 if geschlossen else 1)) for f in (0.0, 0.5)]
    for u in schritte:
        i = int(u)
        j = (i + 1) % len(P)
        p = P[i] + (P[j] - P[i]) * (u - i)
        s = _seitlich(P, i, geschlossen)
        w = float(Wb[i])
        for seite in (-1, 1):
            letzte, yl = None, p[1]
            for o in np.arange(0.0, w + 8.0, 1.0):
                x = p + s * seite * o
                ys = _hoehen_unter(B[gb.bei(x[0], x[2])], x[0], x[2])
                ys = ys[np.abs(ys - yl) <= 3.0]
                if not len(ys):
                    break
                yl = float(ys[np.argmin(np.abs(ys - yl))])
                letzte = (o, yl)
            if letzte is None or letzte[0] >= w + 7.0 or letzte[0] < 1.0:
                continue
            o, yl = letzte
            tief = False
            for oo in (o + 2.0, o + 5.0, o + 9.0):
                x = p + s * seite * oo
                ys = _hoehen_unter(B[gb.bei(x[0], x[2])], x[0], x[2])
                if ((ys > yl - KANTE_TIEF) & (ys < yl + 3.0)).any():
                    break
            else:
                tief = True
            if not tief:
                continue
            a = np.array([p[0], yl + 1.5, p[2]])
            e = p + s * seite * (o + 3.0)
            e = np.array([e[0], yl + 1.5, e[2]])
            if _schnitt(W[gw.bei(a[0], a[2], e[0], e[2])], a, e - a):
                continue
            roh.append((u, seite, p + s * seite * o, o))
    # runs of neighbouring samples on the same side
    for seite in (-1, 1):
        rr = sorted(x for x in roh if x[1] == seite)
        lauf = []
        for x in rr + [None]:
            if x is not None and lauf and x[0] - lauf[-1][0] <= 0.5 + 1e-6:
                lauf.append(x)
                continue
            if lauf:
                pts = np.array([q[2] for q in lauf])
                lang = float(np.linalg.norm(np.diff(pts[:, [0, 2]], axis=0), axis=1).sum()) if len(pts) > 1 else 0.0
                out["kanten"].append({"punkt": int(lauf[0][0]), "bis": int(lauf[-1][0]),
                                      "seite": "links" if seite < 0 else "rechts", "laenge": round(lang, 1),
                                      "abstand": round(float(np.mean([q[3] for q in lauf])), 1),
                                      "_pts": pts.tolist()})
            lauf = [x] if x is not None else []
    out["kanten"].sort(key=lambda k: -k["laenge"])

    # violet: top visible floor (look, ny > 0.6) up to 8 above the game floor, 9 samples across the corridor
    OPT = pos[(lay == 0) & (ny > 0.6)]
    go = _Gitter(OPT, ZELLE)
    for i in range(len(P)):
        s = _seitlich(P, i, geschlossen)
        q = route["points"][i]
        dd, proben = [], []
        for f in np.linspace(-0.8, 0.8, 9):
            w = float(q.get("wl" if f < 0 else "wr") or Wb[i])
            x = P[i] + s * f * w
            yb = _hoehen_unter(B[gb.bei(x[0], x[2])], x[0], x[2])
            yb = yb[np.abs(yb - P[i][1]) < 15]
            if not len(yb):
                continue
            b = yb[np.argmin(np.abs(yb - P[i][1]))]
            yo = _hoehen_unter(OPT[go.bei(x[0], x[2])], x[0], x[2])
            yo = yo[(yo > b - 2) & (yo < b + 8)]
            if len(yo) and yo.max() - b > UNTER_MODELL:
                dd.append(float(yo.max() - b))
                proben.append([float(x[0]), float(yo.max()), float(x[2])])
        if len(dd) >= 3:
            out["unter_modell"].append({"punkt": i, "proben": len(dd), "bis": round(max(dd), 1), "_pts": proben})
    return out


# ---- B3 (2026-12-13): proposals -> route.auto_waende (python tools/kollision_luecken.py --setzen <ordner>)
NICHT_SETZEN = ("z_hyrule_field", "z_termina_field")   # fences removed by the user there: list agreed first


def _seg_abstand(q, A, B):
    """xz distance from point q to segment A-B"""
    ab = B[[0, 2]] - A[[0, 2]]
    l2 = float(ab @ ab) or 1.0
    t = min(1.0, max(0.0, float((q[[0, 2]] - A[[0, 2]]) @ ab) / l2))
    return float(np.linalg.norm(q[[0, 2]] - A[[0, 2]] - ab * t))


def _kreuzt(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[2] - p[2]) - (q[2] - p[2]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def vorschlaege(r, z):
    """-> [entries] in route units (a / b) and Riders units (unten / oben), see export_seaside 'auto_waende'"""
    route, P, Wb, W, sc = r["route"], r["P"], r["Wb"], r["W"], r["sc"]
    geschlossen = not route.get("abschnitte") and len(P) >= 3
    frei = []                                       # (polyline in Riders units, half width) that stay open
    for fk in list(route.get("forks", ())) + list(route.get("shortcuts", ())):
        frei.append((np.array(fk["pts"], float) / sc, float(fk.get("half_width", 32.0))))
    rampen = [np.array(x["p"], float) / sc for x in route.get("ramps", ())]
    gw = _Gitter(W, ZELLE)
    roh = []
    pos = r["pos"]
    for zz in z["zaeune"]:
        V = pos[zz["_teile"]].reshape(-1, 3)
        fuss = float(V[:, 1].min())
        h = float(V[:, 1].max()) - fuss
        # split along the course: one straight wall per course point the fence passes
        ni = np.array([int(np.argmin(np.linalg.norm(P[:, [0, 2]] - v[[0, 2]], axis=1))) for v in V])
        for i in sorted(set(ni.tolist())):
            Vi = V[ni == i]
            if len(Vi) < 2:
                continue
            j = (i + 1) % len(P)
            t = P[j] - P[i - 1 if (geschlossen or i > 0) else i]
            t = t[[0, 2]] / (np.linalg.norm(t[[0, 2]]) + 1e-9)
            u = Vi[:, [0, 2]] @ t
            a, b = Vi[int(np.argmin(u))].copy(), Vi[int(np.argmax(u))].copy()
            if np.linalg.norm((b - a)[[0, 2]]) < 1.0:
                continue
            a[1] = b[1] = fuss
            roh.append(("zaun", a, b, 2.0, max(h, 3.0) + 2.0, i))
    for k in z["kanten"]:
        pts = np.array(k["_pts"], float)
        for a, b in zip(pts[:-1], pts[1:]):
            if np.linalg.norm((b - a)[[0, 2]]) < 0.5:
                continue
            roh.append(("absturz", a.copy(), b.copy(), 3.0, 8.0, int(k["punkt"])))
    out = []
    for art, a, b, unten, oben, i in roh:
        m = (a + b) / 2
        grund = None
        if any(_seg_abstand(m, L[q], L[q + 1]) < hw + 3.0 for L, hw in frei for q in range(len(L) - 1)):
            grund = "Abzweig/Abkürzung"
        elif any(np.linalg.norm((m - rp)[[0, 2]]) < 25.0 for rp in rampen):
            grund = "Rampe"
        else:
            n = len(P) if geschlossen else len(P) - 1
            if any(_kreuzt(a, b, P[q], P[(q + 1) % len(P)]) for q in range(n)):
                grund = "kreuzt die Linie"
        if grund is None:
            wt = gw.bei(m[0] - 2, m[2] - 2, m[0] + 2, m[2] + 2)
            if len(wt) and _abstand_dreiecke(np.array([m[0], m[1] + 1.5, m[2]]), W[wt]).min() < 2.0:
                grund = "Wand schon da"
        if grund in ("Abzweig/Abkürzung", "Rampe", "kreuzt die Linie", "Wand schon da"):
            continue
        d = float(min(_seg_abstand(m, P[q], P[(q + 1) % len(P)]) for q in range(max(0, i - 2), min(len(P) - 1, i + 2))))
        e = {"art": art, "a": [round(float(v) * sc, 2) for v in a], "b": [round(float(v) * sc, 2) for v in b],
             "unten": unten, "oben": round(oben, 1), "punkt": int(i), "aus": False}
        if d < float(Wb[i]) - 1.0:
            e["aus"] = True                          # inside the user's corridor: hint only, would narrow the road
            e["hinweis"] = "im Korridor"
        import hashlib
        e["id"] = hashlib.sha1(json.dumps([art, [round(v) for v in e["a"]], [round(v) for v in e["b"]]]).encode()).hexdigest()[:10]
        out.append(e)
    return out


def setzen(ordner, schreiben=True):
    _r = json.load(open(os.path.join(ST, ordner, "route.json"), encoding="utf-8"))
    if ordner in NICHT_SETZEN or os.path.basename(os.path.normpath(ordner)) in NICHT_SETZEN or _r.get("zaeune_entfernen"):
        raise SystemExit(ordner + ": Zäune vom Nutzer entfernt - Liste erst mit der Hauptsitzung abstimmen")
    r = pruefen(ordner)
    z = zusatz(r)
    neu = vorschlaege(r, z)
    p = os.path.join(ST, ordner, "route.json")
    route = json.load(open(p, encoding="utf-8"))
    alt = route.get("auto_waende") or []
    behalten = [e for e in alt if e.get("aus") and not e.get("hinweis")]          # switched off by the user
    ids = {e.get("id") for e in behalten}
    route["auto_waende"] = behalten + [e for e in neu if e["id"] not in ids]
    n_an = sum(1 for e in route["auto_waende"] if not e.get("aus"))
    print(f"{ordner}: {len(neu)} Vorschläge ({sum(1 for e in neu if e['art'] == 'zaun')} Zaun, "
          f"{sum(1 for e in neu if e['art'] == 'absturz')} Absturzkante, {sum(1 for e in neu if e.get('hinweis'))} "
          f"nur Hinweis im Korridor), {len(behalten)} vom Nutzer abgeschaltete behalten -> {n_an} Wände an")
    if schreiben:
        json.dump(route, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return route["auto_waende"]


def bild(r, datei, breite=1400):
    from PIL import Image, ImageDraw
    pos, P = r["pos"], r["P"]
    lo = P[:, [0, 2]].min(0) - 120
    hi = P[:, [0, 2]].max(0) + 120
    s = breite / max(hi[0] - lo[0], 1)
    H = int((hi[1] - lo[1]) * s) + 1
    f = lambda p: ((p[0] - lo[0]) * s, (p[2] - lo[1]) * s)
    img = Image.new("RGBA", (breite, H), "white")
    g = ImageDraw.Draw(img)
    cen = pos.mean(1)
    drin = np.where((cen[:, 0] > lo[0] - 50) & (cen[:, 0] < hi[0] + 50) & (cen[:, 2] > lo[1] - 50) & (cen[:, 2] < hi[1] + 50)
                    & (r["lay"] == 0))[0]
    if len(drin):
        y0, y1 = cen[drin, 1].min(), cen[drin, 1].max()
        for t in drin[np.argsort(cen[drin, 1])]:
            c = int(70 + 160 * (cen[t, 1] - y0) / max(y1 - y0, 1e-6))
            g.polygon([f(v) for v in pos[t]], fill=(c, c, c, 255))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    o = ImageDraw.Draw(ov)
    for T in r["B"]:
        o.polygon([f(v) for v in T], fill=(0, 190, 0, 90))
    for T in r["W"]:
        o.line([f(v) for v in T] + [f(T[0])], fill=(0, 0, 255, 110))
    for i, ok in zip(r["fehlt"], r["erreichbar"]):
        if not ok:
            o.polygon([f(v) for v in pos[i]], fill=(255, 190, 200, 110))     # missing, out of reach: light pink
    z = r.get("zusatz") or {}
    for um in z.get("unter_modell", ()):
        for q in um["_pts"]:
            x, y = f(q)
            o.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(150, 0, 200, 220))   # violet
    for zz in z.get("zaeune", ()):
        for i in zz["_teile"]:
            o.line([f(v) for v in pos[i]] + [f(pos[i][0])], fill=(255, 130, 0, 255), width=3)   # orange
    for k in z.get("kanten", ()):
        o.line([f(q) for q in k["_pts"]] if len(k["_pts"]) > 1 else [f(k["_pts"][0])] * 2, fill=(240, 210, 0, 255), width=5)
    for st in r["stellen"]:
        for i in st["_teile"]:
            o.polygon([f(v) for v in pos[i]], fill=(255, 0, 0, 230))
    img = Image.alpha_composite(img, ov)
    g = ImageDraw.Draw(img)
    g.line([f(p) for p in P] + ([] if len(P) < 3 else [f(P[0])]), fill=(200, 0, 0, 255), width=2)
    for i, p in enumerate(P):
        if i % 5 == 0:
            g.text(f(p), str(i), fill=(160, 0, 0, 255))
    for k, st in enumerate(r["stellen"][:20]):
        x, y = f(st["mitte"])
        g.ellipse([x - 9, y - 9, x + 9, y + 9], outline=(255, 0, 0, 255), width=2)
        g.text((x + 10, y - 6), "L%d" % (k + 1), fill=(0, 0, 0, 255))
    img.convert("RGB").save(datei)


def ziele(args):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import zielplaetze
    belegt = zielplaetze.load()["plaetze"]
    if not args:
        return sorted(((k, v["strecke"]) for k, v in belegt.items() if v.get("strecke")),
                      key=lambda kv: (int(kv[0].split("-")[1]), int(kv[0].split("-")[0])))
    out = []
    for a in args:
        out.append((a, belegt[a]["strecke"]) if a in belegt else ("", a))
    return out


# ---- B5 (2026-12-13): course line on to the visible floor (python tools/kollision_luecken.py --linie <ordner>)
LINIE_MAX = 8.0          # raise at most this much (Riders), never lower
LINIE_ABSTAND = 0.8      # usual line height above the floor (median of the set-3 tracks)


def linie_vorschlaege(r):
    """-> [(punkt, anhebung Riders)]: where the line runs on a lower floor although a visible surface WITH game
    collision lies 1.5 .. 8 above it (at the centre and at >= 3 of 5 samples across the inner corridor).
    Left out: ramps (25), rides/rails (8), jumps (line more than 3 above any floor). Neighbours may not differ by
    more than LINIE_MAX afterwards."""
    B, P, route, pos, lay, Wb = r["B"], r["P"], r["route"], r["pos"], r["lay"], r["Wb"]
    sc = float(route.get("scale") or 1)
    n = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
    ny = np.abs(n[:, 1]) / (np.linalg.norm(n, axis=1) + 1e-12)
    OPT = pos[(lay == 0) & (ny > 0.6)]
    gb, go = _Gitter(B, ZELLE), _Gitter(OPT, ZELLE)
    geschlossen = not route.get("abschnitte") and len(P) >= 3
    frei = []
    for rp in route.get("ramps") or []:
        frei.append((np.array(rp["p"], float) / sc, 25.0))
    for f in ("rides", "rails"):
        for x in route.get(f) or []:
            for q in x.get("points") or []:
                frei.append((np.array(q, float) / sc, 8.0))
    vor = {}
    for i in range(len(P)):
        if any(np.hypot(*(P[i][[0, 2]] - c[[0, 2]])) < d and abs(P[i][1] - c[1]) < 20 for c, d in frei):
            continue
        s = _seitlich(P, i, geschlossen)
        q = route["points"][i]
        werte = []
        for f in np.linspace(-0.4, 0.4, 5):
            w = float(q.get("wl" if f < 0 else "wr") or Wb[i])
            x = P[i] + s * f * w
            yb = _hoehen_unter(B[gb.bei(x[0], x[2])], x[0], x[2])
            yb = yb[np.abs(yb - (P[i][1] - LINIE_ABSTAND)) < 15]
            if not len(yb):
                werte.append(None)
                continue
            b = yb[np.argmin(np.abs(yb - (P[i][1] - LINIE_ABSTAND)))]
            if P[i][1] - b > 3.0:                         # jump / bridge in the air: leave it
                werte.append(None)
                continue
            yo = _hoehen_unter(OPT[go.bei(x[0], x[2])], x[0], x[2])
            yo = yo[(yo > b + UNTER_MODELL) & (yo <= b + LINIE_MAX)]
            yk = [y for y in yo if np.min(np.abs(yb - y)) < 0.6]
            werte.append(float(min(yk) - b) if yk else 0.0)
        if werte[2] and sum(1 for v in werte if v) >= 3:
            vor[i] = round(werte[2], 2)
    # neighbours: no step above LINIE_MAX after raising
    y = P[:, 1].copy()
    for i, d in vor.items():
        y[i] += d
    aus = []
    for i in list(vor):
        nb = [j % len(P) for j in (i - 1, i + 1)] if geschlossen else [j for j in (i - 1, i + 1) if 0 <= j < len(P)]
        if any(abs(y[i] - y[j]) > max(LINIE_MAX, abs(P[i][1] - P[j][1])) for j in nb):   # slopes/stairs: no worse step
            aus.append(i)
    return [(i, d) for i, d in sorted(vor.items()) if i not in aus]


def linie_anheben(ordner, schreiben=True):
    """B5: raise route.points[].p y by the proposals (folder stays the source; the points then count as
    editor-owned in later rebuilds)"""
    r = pruefen(ordner)
    v = linie_vorschlaege(r)
    sc = float(r["route"].get("scale") or 1)
    print("%s: Linie an %d Punkten angehoben: %s" % (ordner, len(v), ", ".join("P%d +%.1f" % x for x in v)))
    if schreiben and v:
        rp = os.path.join(ST, ordner, "route.json")
        route = json.load(open(rp, encoding="utf-8"))
        for i, d in v:
            route["points"][i]["p"][1] = round(route["points"][i]["p"][1] + d * sc, 2)
        json.dump(route, open(rp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return v


def main(args):
    os.makedirs(OUT, exist_ok=True)
    zeilen = ["# Befahrbar ohne Kollision (tools/kollision_luecken.py)", "",
              "Rot = befahrbar ohne Kollision; Zaun ohne Wand (orange) / Absturzkante (gelb): Anzahl / Länge in "
              "Riders-Einheiten; Kollision unter Modell (violett): Kurspunkte.", "",
              "| Platz | Strecke | erreichbare Stellen | Fläche gesamt | Zaun ohne Wand | Absturzkante | "
              "Kollision unter Modell | größte Stellen (Kurspunkt: Fläche, Art) |",
              "|---|---|---|---|---|---|---|---|"]
    gesamt = {}
    for platz, ordner in ziele(args):
        if not os.path.exists(os.path.join(ST, ordner, "spielkollision.bin")):
            print(f"{platz} {ordner}: keine spielkollision.bin (noch nie exportiert) - übersprungen")
            continue
        r = pruefen(ordner)
        r["zusatz"] = z = zusatz(r)
        bild(r, os.path.join(OUT, ordner + ".png"))
        st = [{k: v for k, v in s.items() if not k.startswith("_")} for s in r["stellen"]]
        zj = {k: [{a: b for a, b in e.items() if not a.startswith("_")} for e in v] for k, v in z.items()}
        json.dump({"platz": platz, "ordner": ordner, "stellen": st, **zj},
                  open(os.path.join(OUT, ordner + ".json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        fl = sum(s["flaeche"] for s in st)
        kurz = "; ".join(f"L{k + 1} P{s['punkt']}: {s['flaeche']:.0f}, {s['art']}" for k, s in enumerate(st[:4]))
        zl = sum(e["laenge"] for e in z["zaeune"])
        kl = sum(e["laenge"] for e in z["kanten"])
        zeilen.append(f"| {platz} | {ordner} | {len(st)} | {fl:.0f} | {len(z['zaeune'])} / {zl:.0f} | "
                      f"{len(z['kanten'])} / {kl:.0f} | {len(z['unter_modell'])} | {kurz} |")
        gesamt[platz] = {"ordner": ordner, "stellen": len(st), "flaeche": round(fl, 1),
                         "zaun_ohne_wand": len(z["zaeune"]), "zaun_laenge": round(zl, 1),
                         "absturzkanten": len(z["kanten"]), "kanten_laenge": round(kl, 1),
                         "unter_modell_punkte": len(z["unter_modell"])}
        print(f"{platz} {ordner}: {len(st)} erreichbare Stellen, {fl:.0f} Einheiten², fehlend gesamt "
              f"{len(r['fehlt'])} Dreiecke ({int(r['erreichbar'].sum()) if len(r['fehlt']) else 0} erreichbar); "
              f"Zaun ohne Wand {len(z['zaeune'])} ({zl:.0f}), Absturzkanten {len(z['kanten'])} ({kl:.0f}), "
              f"unter Modell {len(z['unter_modell'])} Punkte")
    if args:
        # single places (13.12.): update their rows in the overall list instead of overwriting it
        alt = {}
        lp, gp = os.path.join(OUT, "liste.md"), os.path.join(OUT, "gesamt.json")
        if os.path.exists(lp):
            for z_ in open(lp, encoding="utf-8").read().splitlines()[6:]:
                if z_.startswith("| "):
                    alt[z_.split(" | ")[0][2:]] = z_
        for z_ in zeilen[6:]:
            alt[z_.split(" | ")[0][2:]] = z_
        zeilen = zeilen[:6] + [alt[k] for k in sorted(alt)]
        g_alt = json.load(open(gp, encoding="utf-8")) if os.path.exists(gp) else {}
        g_alt.update(gesamt)
        gesamt_schreiben = dict(sorted(g_alt.items()))
    else:
        gesamt_schreiben = gesamt
    open(os.path.join(OUT, "liste.md"), "w", encoding="utf-8").write("\n".join(zeilen) + "\n")
    json.dump(gesamt_schreiben, open(os.path.join(OUT, "gesamt.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return gesamt


if __name__ == "__main__":
    if sys.argv[1:2] == ["--setzen"]:
        for o in sys.argv[2:]:
            setzen(o)
    elif sys.argv[1:2] == ["--linie"]:
        for o in [a for a in sys.argv[2:] if not a.startswith("--")]:
            linie_anheben(o, schreiben="--probe" not in sys.argv)
    else:
        main(sys.argv[1:])
