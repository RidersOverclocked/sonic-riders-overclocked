"""BOOST: Mario Kart: Double Dash!! courses as Riders tracks (second track set, user 2026-12-05).

    python tools/build_mkdd.py <key> [...]        keys: see KURSE (diddy, donkey, nokonoko, rainbow)

The course layout is the original one (user: "Für die Mario Kart Strecken ist der Streckenverlauf ja
klar, wir müssen nur Riders Objekte platzieren"):
  - look: the course model from the library (strecken/_mkdd/Course_<X>_<x>_course), sky dome and far
    scenery left out, marked "no collision" (flag 2)
  - collision: the course's own collision (.bco, library level ..._kollision) as invisible floor
    (material without a texture -> never drawn, export_seaside.build_textures)
  - course line: the checkpoints of the .bol (tools/mkdd_bol.py), midpoint of each checkpoint, heights
    from the collision; corridor half widths from the checkpoint widths
  - objects: item boxes where the original has them (object id 1), rings and dash panels along the
    course (strecke_bauen.auto_objects, its own item rows dropped)
  - scale: the lap becomes ZIEL_RUNDE Riders units (originals 2534-3755)
Writes strecken/<ordner>/ (level, tex, route.json, sky.png, menu_preview.png). Built into the ISO like
every other track (zielplaetze.json).
"""
import json
import math
import re
import os
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_level  # noqa: E402
import mkdd_bol  # noqa: E402
import strecke_bauen  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "strecken")
ARC = os.path.join(ROOT, "work", "iso", "mkdd", "files", "Course")
BOL = os.path.join(ROOT, "strecken", "_mkdd", "kurse_bol")      # written at import (tools/nachschlage.py)


def bol_holen(arc):
    """course data of a Double Dash archive: from the library (kurse_bol), else from the unpacked disc"""
    p = os.path.join(BOL, arc + ".bol")
    if os.path.exists(p):
        return mkdd_bol.lesen(open(p, "rb").read())
    return mkdd_bol.aus_archiv(os.path.join(ARC, arc + ".arc"))
ZIEL_RUNDE = 3600.0        # Riders units per lap
LIFT = 15.0                # export_seaside.LIFT: route points float this far above the floor (level units)
ABSTAND = 25.0             # route point spacing (Riders units)
RAND = 1.12                # corridor = checkpoint width x RAND (checkpoints sit on the road edges)
KEIN_BODEN = (0x0A, 0x0F)
TEILEN = 40.0              # longest collision triangle edge (Riders units), see teilen()
MAX_HALB = 110.0          # corridor half width cap (Riders units): open areas have very wide checkpoints

KURSE = {
    "diddy": {"arc": "Diddy", "lib": "Course_Diddy_diddy_course", "ordner": "mk_dino_dino_jungle",
              "name": "Dino Dino Jungle", "region": 4, "himmel": "tag",
              # the big walking dinosaur, the one in the water and the palm trees (user test 2026-12-05:
              # "der große Dino fehlt") - static, in their placement pose. The swimming one (4518 swimnossie,
              # ~123 long, 28 from the course line) is left out: static it stood in the course (test 2026-12-06)
              "modelle": {4516: "dinotree1", 4517: "nossie"}},
    "donkey": {"arc": "Donkey", "lib": "Course_Donkey_donkey_course", "ordner": "mk_dk_mountain",
               "name": "DK Mountain", "region": 2, "himmel": "tag", "kanone": 0x09,
               # course objects drawn as part of the map (bol object id -> model in Donkey.arc)
               "modelle": {4501: "cannon1", 4502: "donkytree1", 4504: "hbmaruta", 4505: "hbmarutalope"},
               # rope bridge: bol object 7 (scale x = width / 100), built in the game from logs
               "bruecke": {"objekt": 7, "bohle": "hbmaruta"}},
    "nokonoko": {"arc": "Nokonoko", "lib": "Course_Nokonoko_nokonoko_course", "ordner": "mk_mushroom_bridge",
                 "name": "Mushroom Bridge", "region": 1, "himmel": "nacht", "optik_weg": "asamoya"},   # 14.12. nachm.: Nutzer will die Rauchwände unsichtbar (additiv reichte nicht), Optik vor CPU-Statistik
    "rainbow": {"arc": "Rainbow", "lib": "Course_Rainbow_rainbow_course", "ordner": "mk_rainbow_road",
                "name": "Rainbow Road", "region": 7, "himmel": "nacht",
                # cannon before the finish (surface 0x09): the AI line climbs ~800 with the shot
                "kanone": 0x09, "landung": "boden",
                # the road's first texture is the sky reflection (sky4), the rainbow is a second texture we
                # do not take over -> the road was grey (user test 2026-12-05): rainbow across the road
                "regenbogen": {"material": "sky4", "bild": "NIZI011"}},
}


def _praefix(names):
    p = names[0]
    for n in names[1:]:
        while not n.startswith(p):
            p = p[:-1]
    return p


def level_lesen(d):
    m = json.load(open(os.path.join(d, "level.json")))
    n = m["triangles"]
    b = open(os.path.join(d, "level.bin"), "rb").read()
    P = np.frombuffer(b, "<f4", n * 9, 0).reshape(n, 3, 3).astype(np.float64)
    C = np.frombuffer(b, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(b, "<f4", n * 6, n * 48).reshape(n, 3, 2)
    M = np.frombuffer(b, "<u2", n, n * 74)
    return m, P, C, UV, M


def boden_hoehen(K, xz, start_y, toleranz=None):
    """height of the collision floor under each point, the floor closest to the previous height.
    start_y may also be one reference height per point (e.g. the AI path's own heights): then each point
    takes the floor closest to its own reference - robust on tracks with several levels (Rainbow Road's
    route jumped 700 units after a stretch without floor). toleranz: a floor further than this from the
    reference counts as none."""
    a, b, c = K[:, 0], K[:, 1], K[:, 2]
    v0, v1 = c[:, [0, 2]] - a[:, [0, 2]], b[:, [0, 2]] - a[:, [0, 2]]
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    # walls (no area seen from above) would give den 0 -> u = v = 0 -> a false hit: leave them out
    flach = den > 1e-6 * np.maximum(d00 * d11, 1e-12)
    a, b, c, v0, v1 = a[flach], b[flach], c[flach], v0[flach], v1[flach]
    d00, d01, d11, den = d00[flach], d01[flach], d11[flach], den[flach]
    je_punkt = np.ndim(start_y) > 0
    out, prev = [], (None if je_punkt else start_y)
    for i, (x, z) in enumerate(xz):
        ref = float(start_y[i]) if je_punkt else prev
        v2 = np.array([x, z]) - a[:, [0, 2]]
        d02, d12 = (v0 * v2).sum(1), (v1 * v2).sum(1)
        u = (d11 * d02 - d01 * d12) / den
        v = (d00 * d12 - d01 * d02) / den
        ok = (u >= -1e-3) & (v >= -1e-3) & (u + v <= 1 + 1e-3)
        if ok.any():
            h = (a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1]))[ok]
            best = float(h[np.argmin(np.abs(h - ref))])
            if toleranz is not None and abs(best - ref) > toleranz:
                out.append((ref, False))
                continue
            prev = best
            out.append((best, True))
        else:
            out.append((ref, False))
    return out


def wand_oben(pts, hs, wl, wr, sc, hoch=40.0, abstand=8.0, mindest=6.0):
    """corridor wall top per course point (Riders units): 40, or less where another part of the course runs
    above within reach (spirals, crossings) - the walls must end `abstand` below that road"""
    hy = np.array([h for h, _ok in hs]) / sc
    P = pts / sc
    n = len(P)
    wl, wr = np.asarray(wl, float), np.asarray(wr, float)
    wo = np.full(n, hoch)
    for i in range(n):
        d = np.linalg.norm(P - P[i], axis=1)
        k = np.arange(n)
        weit = np.minimum(np.abs(k - i), n - np.abs(k - i)) > 4
        reach = np.maximum(wl[i], wr[i]) + np.maximum(wl, wr) + 10.0
        dy = hy - hy[i]
        sel = weit & (d < reach) & (dy > 0) & (dy < hoch + abstand)
        if sel.any():
            wo[i] = max(mindest, float(dy[sel].min()) - abstand)
    return wo


def regenbogen_fahrbahn(P, UV, C, pts, hs, half, sc):
    """road triangles (centroid on the course: within the half width + 15 beside it, 40 above / below) get
    UVs for a rainbow across the road (u = 0..1 from the left to the right edge, v along the road) and white
    vertex colours -> (P, UV, C, mask of road triangles) or (..., None)"""
    hy = np.array([h for h, _ok in hs])
    tg = np.roll(pts, -1, 0) - np.roll(pts, 1, 0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    sd = np.stack([tg[:, 1], -tg[:, 0]], 1)
    cen = P.mean(1)
    weg = np.zeros(len(P), bool)
    UV, C = UV.copy(), C.copy()
    for i, c in enumerate(cen):
        d = np.linalg.norm(pts - c[[0, 2]], axis=1) / sc + np.abs(hy - c[1]) / sc * 0.5
        j = int(np.argmin(d))
        lat = abs(float(np.dot(c[[0, 2]] - pts[j], sd[j]))) / sc
        if lat > half[j] + 15 or abs(c[1] - hy[j]) / sc > 40:
            continue
        weg[i] = True
        for v in range(3):
            q = P[i, v]
            l_ = float(np.dot(q[[0, 2]] - pts[j], sd[j])) / sc
            UV[i, v] = (0.5 + 0.5 * l_ / max(half[j], 1.0), float(np.dot(q[[0, 2]] - pts[j], tg[j])) / sc / 60.0 + j * 25 / 60.0)
        C[i] = 255
    return P, UV, C, (weg if weg.any() else None)


def nahe(T, pts, rad):
    """triangles whose xz bounding box comes within rad (level units) of a course point - the exporter
    drops the others anyway; keeps teilen() and the export small (Delfino's sea: 126k pieces)"""
    T = np.asarray(T, float)
    if not len(T):
        return T
    lo, hi = T[:, :, [0, 2]].min(1), T[:, :, [0, 2]].max(1)
    keep = np.zeros(len(T), bool)
    for a in range(0, len(pts), 32):
        q = pts[a:a + 32][:, None, :]
        d = np.maximum(np.maximum(lo[None] - q, q - hi[None]), 0)
        keep |= (np.linalg.norm(d, axis=2) <= rad).any(0)
    return T[keep]


def teilen(T, maxlen):
    """split triangles until no edge is longer than maxlen (level units), halving the longest edge.
    The game collision of the Nintendo tracks has huge triangles (Zelda / Sunshine terrain, DK's slopes:
    edges up to 1350 Riders units); riders fell through such floors now and then (user test 2026-12-05)."""
    T = np.asarray(T, float)
    out = []
    while len(T):
        L = np.stack([np.linalg.norm(T[:, 1] - T[:, 0], axis=1), np.linalg.norm(T[:, 2] - T[:, 1], axis=1),
                      np.linalg.norm(T[:, 0] - T[:, 2], axis=1)], 1)
        k = L.argmax(1)
        gross = L.max(1) > maxlen
        out.append(T[~gross])
        T, k = T[gross], k[gross]
        if not len(T):
            break
        # rotate so that the longest edge is 0-1, then split it at its midpoint
        idx = np.stack([k, (k + 1) % 3, (k + 2) % 3], 1)
        R = np.take_along_axis(T, idx[:, :, None].repeat(3, 2), 1)
        m = (R[:, 0] + R[:, 1]) / 2
        T = np.concatenate([np.stack([R[:, 0], m, R[:, 2]], 1), np.stack([m, R[:, 1], R[:, 2]], 1)])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def wand_dreiecke(K_alle, K_boden, pts, half, sc, hs, steil_ny=0.5, hoch=40.0, tief=6.0, wo=None):
    """walls of a Mario Kart course for Riders (user test 2026-12-05: "durch Wände fahren", Dino: through
    the fences). MKDD's .bco has no vertical walls: a kart is stopped by triangle edges without a
    neighbour and by steep slopes. -> (steep slopes of K_boden as walls, K_boden without them,
    vertical wall quads on the open edges). Open edges across the road (bridge / cannon ends: the floor
    goes on as objects or a ride) are left out: midpoint closer than 0.6 x the half width to the course."""
    nrm = np.cross(K_boden[:, 1] - K_boden[:, 0], K_boden[:, 2] - K_boden[:, 0])
    ny = np.abs(nrm[:, 1]) / (np.linalg.norm(nrm, axis=1) + 1e-12)
    steil = ny < steil_ny
    # open edges of the whole collision (fall-out zones / water count as neighbours: no wall there)
    q = np.round(K_alle / (0.05 * sc)).astype(np.int64)
    zaehl = {}
    for t in q:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = (tuple(t[a]), tuple(t[b]))
            key = e if e[0] <= e[1] else (e[1], e[0])
            zaehl[key] = zaehl.get(key, 0) + 1
    hy = np.array([h for h, _ok in hs])
    quads = []
    for t, tq in zip(K_boden[~steil], np.round(K_boden[~steil] / (0.05 * sc)).astype(np.int64)):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = (tuple(tq[a]), tuple(tq[b]))
            key = e if e[0] <= e[1] else (e[1], e[0])
            if zaehl.get(key, 0) != 1:
                continue
            A, B = t[a], t[b]
            m = (A + B) / 2
            d = np.linalg.norm(pts - m[[0, 2]], axis=1) + np.abs(hy - m[1]) * 0.5
            j = int(np.argmin(d))
            lat = float(np.linalg.norm(pts[j] - m[[0, 2]]))
            if abs(hy[j] - m[1]) > 60.0 * sc or lat > (half[j] + 40.0) * sc:
                continue                                   # far from the course: not needed
            if lat < 0.6 * half[j] * sc:
                continue                                   # across the road
            lo, hi = -tief * sc, (min(hoch, wo[j]) if wo is not None else hoch) * sc
            a0, b0 = A + [0, lo, 0], B + [0, lo, 0]
            a1, b1 = A + [0, hi, 0], B + [0, hi, 0]
            quads += [[a0, b0, b1], [a0, b1, a1]]
    return K_boden[steil], K_boden[~steil], np.array(quads, float).reshape(-1, 3, 3)


def flacher_start(hs, sc, grenze=0.3, weit=1.5, suche=10):
    """shift of the start (route points, + = later) so that the start grid does not slope down towards the
    line: the riders stand ~43 units behind the gate; going downhill they slid over the line before "GO",
    were on their boards early and got shocked by the gate (user test 2026-12-05, DK Mountain: the start
    lay in a hollow, +5.8 units 75 behind it). Uphill towards the line is harmless (they slide back).
    Allowed: the floor 25 / 50 behind at most `grenze`, 75 behind at most `weit` Riders units higher."""
    n = len(hs)

    def ok(i):
        if not all(hs[(i + k) % n][1] for k in range(-3, 2)):
            return False
        h0 = hs[i % n][0]
        d = [(hs[(i + k) % n][0] - h0) / sc for k in (-3, -2, -1)]
        return d[1] <= grenze and d[2] <= grenze and d[0] <= weit
    for s in sorted(range(-suche, suche + 1), key=lambda v: (abs(v), v < 0)):
        if ok(s):
            return s % n
    print("Warnung: kein Startfeld ohne Gefälle zur Linie gefunden")
    return 0


def breite_auf_boden(K, pts, hs, wl, wr, sc, schritt=3.0, toleranz=25.0, rand=4.0, minimum=14.0):
    """clip the corridor half widths (Riders units) to the floor that is really there: walk out to each
    side from the course line and stop where there is no floor within `toleranz` of the course height
    (cliff edge, fall-out zone left out of the collision). The invisible corridor wall then sits just
    inside the edge (Dolphin test 2026-12-05: Dino Dino Jungle, riders went straight over the edge at the
    first hairpin). Points without floor (bridges, rides) keep their width."""
    n = len(pts)
    wl, wr = np.array(wl, float), np.array(wr, float)
    tg = np.roll(pts, -1, 0) - np.roll(pts, 1, 0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    sd = np.stack([tg[:, 1], -tg[:, 0]], 1)                 # (x, z) side vector, + = right (export_seaside)
    nrm = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    K = K[np.abs(nrm[:, 1]) / (np.linalg.norm(nrm, axis=1) + 1e-12) >= 0.25]     # export_seaside.FLOOR_MIN_NY
    lo2, hi2 = K[:, :, [0, 2]].min(1), K[:, :, [0, 2]].max(1)

    def boden(q, h):
        idx = np.where(np.all((lo2 <= q + 1e-3) & (hi2 >= q - 1e-3), 1))[0]
        if not len(idx):
            return False
        r = boden_hoehen(K[idx], [q], h)[0]
        return r[1] and abs(r[0] - h) < toleranz * sc
    geaendert = 0
    for i in range(n):
        h, ok = hs[i]
        if not ok:
            continue
        for seite, w in ((-1, wl), (1, wr)):
            s = schritt
            while s <= w[i] and boden(pts[i] + seite * sd[i] * s * sc, h):
                s += schritt
            if s <= w[i]:
                w[i] = max(s - rand, minimum)
                geaendert += 1
    # the exporter draws a smooth curve through the points: a neighbour's narrower width holds here too
    for w in (wl, wr):
        w[:] = np.minimum(w, np.minimum(np.roll(w, 1), np.roll(w, -1)))
    return wl, wr, geaendert


def _stufe(boden, A, B, lo, hi, sc, abstand=1.5):
    """True if the upright face A-B (xz, from lo to hi) is a step in the floor: floor at its top on one side and at
    its bottom on the other (sampled `abstand` Riders units off the face middle). A fence stands on one floor."""
    if boden is None or not len(boden):
        return False
    m = (A + B) / 2
    d = B - A
    n = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-9)
    hoehen = []
    for q in (m + n * abstand * sc, m - n * abstand * sc):
        a_, b_, c_ = boden[:, 0][:, [0, 2]], boden[:, 1][:, [0, 2]], boden[:, 2][:, [0, 2]]

        def cr(u, v):
            return (v[:, 0] - u[:, 0]) * (q[1] - u[:, 1]) - (v[:, 1] - u[:, 1]) * (q[0] - u[:, 0])
        s1, s2, s3 = cr(a_, b_), cr(b_, c_), cr(c_, a_)
        inn = ((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))
        hoehen.append(boden[inn][:, :, 1].mean(1) if inn.any() else np.zeros(0))
    tol = max(1.0 * sc, 0.3 * (hi - lo))
    for h_oben, h_unten in ((hoehen[0], hoehen[1]), (hoehen[1], hoehen[0])):
        if (np.abs(h_oben - hi) < tol).any() and (np.abs(h_unten - lo) < tol).any():
            return True
    return False


def zaun_waende(P_opt, pts, hs, wl, wr, sc, frei=(), hoch_min=0.8, hoch_max=15.0, ueber=5.0, unter=3.0, boden=None, stufen=()):
    """collision walls where the course model has fences / railings (user test 2026-12-06: DK Bergland and
    Pilz-Brücke "durch die Zäune fahren"; 73 % / 90 % of the visible upright faces near the course had no wall
    within 3 Riders units). MKDD keeps karts in with collision the Riders conversion does not use, so the
    visible upright faces themselves become wall quads: footprint = the face's longest xz extent, from
    `unter` below the floor to `ueber` above its top (Riders units). Kept: faces near the floor (standing on
    it), 0.8..15 high, inside the corridor plus 10, not crossing the course line, not at jump rides / bridges."""
    T = np.asarray(P_opt, float)
    if not len(T):
        return np.zeros((0, 3, 3))
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ny = np.abs(n[:, 1]) / (np.linalg.norm(n, axis=1) + 1e-12)
    ylo, yhi = T[:, :, 1].min(1), T[:, :, 1].max(1)
    sel = (ny < 0.2) & (yhi - ylo > hoch_min * sc) & (yhi - ylo < hoch_max * sc)
    T, ylo, yhi = T[sel], ylo[sel], yhi[sel]
    hy = np.array([h for h, _ok in hs])
    ok = np.array([bool(o) for _h, o in hs]) & ~np.isin(np.arange(len(pts)), list(frei))
    wl, wr = np.asarray(wl, float), np.asarray(wr, float)
    c = T.mean(1)
    quads = []
    seg_a, seg_b = pts, np.roll(pts, -1, 0)
    for t, m, lo, hi in zip(T, c, ylo, yhi):
        d = np.linalg.norm(pts - m[[0, 2]], axis=1) + np.abs(hy - lo) * 0.3
        j = int(np.argmin(d))
        if not ok[j] or abs(lo - hy[j]) > 4.0 * sc:
            continue                                        # not standing on the course floor
        lat = float(np.linalg.norm(pts[j] - m[[0, 2]]))
        if lat > (max(wl[j], wr[j]) + 10.0) * sc or lat < 3.0 * sc:
            continue
        xz = t[:, [0, 2]]
        dd = np.linalg.norm(xz[:, None] - xz[None], axis=2)
        a, b = np.unravel_index(int(dd.argmax()), dd.shape)
        A, B = xz[a], xz[b]
        if dd[a, b] < 0.3 * sc:
            continue
        # only at course points listed in route["zaun_stufen"] (13.12.: applied everywhere it changed 4 release
        # tracks and the CPU runs could not tell better from worse): across the road inside the corridor AND floor at
        # its top on one side, at its bottom on the other: a step in the floor, not a fence (13.12., Toad's P78: the step
        # face at z=166 became a wall 5 above the upper floor right across the road, riders hung there).
        # Fences along the road run roughly parallel to the course or stand at its edge.
        tj = pts[(j + 1) % len(pts)] - pts[(j - 1) % len(pts)]
        tj = tj / (np.linalg.norm(tj) + 1e-9)
        fd = (B - A) / (dd[a, b] + 1e-9)
        quer = abs(float(fd @ tj)) < 0.5
        seitlich = abs(float((m[[0, 2]] - pts[j]) @ np.array([-tj[1], tj[0]])))
        if j in stufen and quer and seitlich < 0.8 * max(wl[j], wr[j]) * sc and _stufe(boden, A, B, lo, hi, sc):
            continue
        # crossing the course line near j (segments j-3 .. j+3): skip
        kreuzt = False
        for k_ in range(j - 3, j + 4):
            p0, p1 = seg_a[k_ % len(pts)], seg_b[k_ % len(pts)]
            r_, s_ = p1 - p0, B - A
            den = r_[0] * s_[1] - r_[1] * s_[0]
            if abs(den) < 1e-9:
                continue
            q = A - p0
            u = (q[0] * s_[1] - q[1] * s_[0]) / den
            v = (q[0] * r_[1] - q[1] * r_[0]) / den
            if 0 <= u <= 1 and 0 <= v <= 1:
                kreuzt = True
                break
        if kreuzt:
            continue
        y0, y1 = lo - unter * sc, hi + ueber * sc
        a0, b0 = np.array([A[0], y0, A[1]]), np.array([B[0], y0, B[1]])
        a1, b1 = np.array([A[0], y1, A[1]]), np.array([B[0], y1, B[1]])
        quads += [[a0, b0, b1], [a0, b1, a1]]
    Q = np.array(quads, float).reshape(-1, 3, 3)
    if len(Q):                                              # both sides of thin fences: drop duplicates
        key = np.round(np.sort(Q.reshape(len(Q), -1), axis=1) / (0.25 * sc)).astype(np.int64)
        _u, first = np.unique(key, axis=0, return_index=True)
        Q = Q[np.sort(first)]
    return Q


def ohne_kehren(pts, ref_y, grad=150.0, max_lang=12):
    """drop out-and-back spurs of the AI line (DK Bergland before the cannon, user test 2026-12-06: the
    line ran to the cannon, back, and to the cannon again; the first rail followed it): between two
    turns sharper than `grad` at most `max_lang` points apart, the points of the spur are removed"""
    pts, ref_y = np.asarray(pts, float), np.asarray(ref_y, float)
    n = len(pts)
    d = np.diff(np.vstack([pts, pts[:1]]), axis=0)
    dn = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9)
    turn = np.degrees(np.arccos(np.clip((dn * np.roll(dn, 1, 0)).sum(1), -1, 1)))   # turn at point i
    weg = np.zeros(n, bool)
    scharf = [i for i in range(n) if turn[i] > grad]
    for a, b in zip(scharf, scharf[1:]):
        if 0 < b - a <= max_lang and not weg[a]:
            weg[a:b + 1] = True
            print("Fahrlinie: Kehre Punkte %d..%d entfernt" % (a, b))
    return pts[~weg], ref_y[~weg]



def effekt_bild(t, im):
    """grey effect textures of Mario Kart (ef_wave, enkei_kumo, spot lights ...) are tinted / blended by the
    material in the original; Riders draws them as they are (black-white blotches, white walls): water waves
    get a water colour, clouds / light cones / other effects alpha from brightness"""
    import re
    import numpy as np
    from PIL import Image
    n = (t or "").lower()
    if not re.search(r"(^|_)ef_|kumo|cloud|wave|spot|light", n):
        return im
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    if np.abs(a[..., 0] - a[..., 1]).mean() > 2 or np.abs(a[..., 1] - a[..., 2]).mean() > 2:
        return im                                            # coloured texture: drawn as it is
    lum = a[..., :3].mean(-1, keepdims=True) / 255.0
    if re.search(r"wave|water|umi|mizu", n):                 # water surface: deep blue-green, waves as highlights
        rgb = np.array([22, 70, 96], np.float32) + lum * np.array([120, 150, 150], np.float32)
        out = np.concatenate([np.clip(rgb, 0, 255), np.full(lum.shape, 255, np.float32)], -1)
    else:                                                    # additive / blended: alpha from brightness
        alpha = a[..., 3:] * np.clip(lum * 1.2, 0, 1)        # keep the shape of an own alpha channel
        out = np.concatenate([np.full(lum.shape[:2] + (3,), 255, np.float32), alpha], -1)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def _kmp_rot(r):
    """KMP object rotation (degrees, x / y / z) -> 3x3 matrix (Rz @ Ry @ Rx)"""
    x, y, z = np.radians(np.asarray(r, float))
    Rx = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
    Ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    Rz = np.array([[np.cos(z), -np.sin(z), 0], [np.sin(z), np.cos(z), 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def kmp_objekte(k):
    """14.12. (Toad's Factory): objects of the source course (KMP GOBJ) as fixed models at their rest pose.
    import_quelle "objekt_modelle": {"archiv": "_<game>/models/<place>", "texmap": "_<game>/texmap.json",
    "ids": {"<GOBJ id>": {"modell": "<model name>", "kollision": "<library collision level>"}}};
    "kollision" only for drivable parts (its upward floor triangles become road, walls stay out),
    "boden_bis": local height limit for those floor triangles
    -> [(spec, R, S, pos)]"""
    om = k.get("objekt_modelle") or {}
    ids = {int(i): s for i, s in (om.get("ids") or {}).items()}
    out = []
    for o in k.get("kmp_objekte") or ():
        if o["id"] not in ids:
            continue
        spec = ids[o["id"]]
        # 14.12. (Mushroom Gorge): "varianten": {"<setting 1>": {...}} overrides the spec per object (red / green)
        var = (spec.get("varianten") or {}).get(str((o.get("einst") or [0])[0]))
        if var:
            spec = dict(spec, **var)
        out.append((spec, _kmp_rot(o.get("rot", (0, 0, 0))), np.asarray(o.get("skal", (1, 1, 1)), float),
                    np.asarray(o["pos"], float)))
    return out


def kmp_objekt_optik(k):
    """[(texture name, png path, P, UV, C)] of kmp_objekte in level units"""
    import baukasten
    om = k.get("objekt_modelle") or {}
    if not om:
        return []
    meta = json.load(open(os.path.join(LIB, om["archiv"] + ".json")))
    namen = [m["name"] for m in meta["models"]]
    cache, out = {}, []
    for spec, R, S, pos in kmp_objekte(k):
        # "modell": a name or a list of names (mushroom: cap + stem); "archiv" per spec overrides the default
        for n in ([spec["modell"]] if isinstance(spec["modell"], str) else spec["modell"]):
            arch = spec.get("archiv", om["archiv"])
            if (arch, n) not in cache:
                am = meta if arch == om["archiv"] else json.load(open(os.path.join(LIB, arch + ".json")))
                cache[(arch, n)] = baukasten.model_parts({"archive": arch, "index": [m["name"] for m in am["models"]].index(n),
                                                          "texmap": om.get("texmap"), "game": om.get("spiel", "mkwii")})
            for tex, png, P, UV, C in cache[(arch, n)]:
                out.append((tex, png, ((P.reshape(-1, 3) * S) @ R.T + pos).reshape(P.shape), UV, C))
    return out


def kmp_objekt_boden(k):
    """upward triangles (n_y > 0.7) of the objects' own collision at their rest pose (level units)"""
    out = []
    for spec, R, S, pos in kmp_objekte(k):
        if not spec.get("kollision"):
            continue
        _m, Ko, _c, _u, _M = level_lesen(os.path.join(LIB, spec["kollision"]))
        if spec.get("boden_bis") is not None:        # local height limit: no floor on post tops etc.
            Ko = Ko[Ko[:, :, 1].max(1) <= float(spec["boden_bis"])]
        W = ((Ko.reshape(-1, 3) * S) @ R.T + pos).reshape(-1, 3, 3)
        nrm = np.cross(W[:, 1] - W[:, 0], W[:, 2] - W[:, 0])
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
        out.append(W[nrm[:, 1] > 0.7])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def objekt_modelle(k, bol, sc_dummy=None):
    """static course objects (bridge logs and ropes, trees, cannon) as map triangles:
    [(texture name, png path, P, UV, C)] in level units"""
    import baukasten
    if k.get("objekt_modelle"):                      # source course objects from KMP (14.12.)
        return kmp_objekt_optik(k)
    zuordnung = k.get("modelle") or {}
    if not zuordnung:
        return []
    arch = "_mkdd/models/Course_" + k["arc"]
    meta = json.load(open(os.path.join(LIB, arch + ".json")))
    index = {m["name"].split("_", 2)[-1]: i for i, m in enumerate(meta["models"])}
    cache, out = {}, []
    for o in bol["objekte"]:
        name = zuordnung.get(o["id"])
        if name is None or name not in index:
            continue
        if name not in cache:
            cache[name] = baukasten.model_parts({"archive": arch, "index": index[name],
                                                 "texmap": "_mkdd/texmap.json", "game": "mkdd"})
        f, u = np.asarray(o["fwd"], float), np.asarray(o["up"], float)
        if np.linalg.norm(f) < 0.5 or np.linalg.norm(u) < 0.5:
            f, u = np.array([0, 0, 1.0]), np.array([0, 1.0, 0])
        x = np.cross(u, f)
        Rm = np.stack([x, u, f], axis=1)
        S = np.asarray(o["scale"], float)
        for tex, png, P, UV, C in cache[name]:
            Q = (P * S) @ Rm.T + np.asarray(o["pos"], float)
            out.append((tex, png, Q, UV, C))
    return out


def bohlen(k, modell, band, breite_halb):
    """bridge logs across the invisible bridge band: one log every ~1.1 log diameters, axis across the
    course, top on the band"""
    import baukasten
    arch = "_mkdd/models/Course_" + k["arc"]
    meta = json.load(open(os.path.join(LIB, arch + ".json")))
    idx = next(i for i, m in enumerate(meta["models"]) if m["name"].endswith("_" + modell))
    bb = meta["models"][idx]["bbox"]
    parts = baukasten.model_parts({"archive": arch, "index": idx, "texmap": "_mkdd/texmap.json", "game": "mkdd"})
    r = (bb[4] - bb[1]) / 2
    laenge = bb[5] - bb[2]
    out = []
    # band = pairs of triangles per segment: (A, B, C) with A/B the left/right edge at the segment start
    segs = band.reshape(-1, 2, 3, 3)
    for s2 in segs:
        A, B, Cc = s2[0]
        D = s2[1][1]
        m0, m1 = (A + B) / 2, (Cc + D) / 2
        L = np.linalg.norm(m1 - m0)
        n = max(1, int(L / (3.0 * r)))
        for t in (np.arange(n) + 0.5) / n:
            c = m0 + (m1 - m0) * t
            f = (m1 - m0) / (L + 1e-9)
            quer = (B - A) / (np.linalg.norm(B - A) + 1e-9)
            up = np.cross(f, quer)
            if up[1] < 0:
                up = -up
            Rm = np.stack([np.cross(up, quer), up, quer], axis=1)     # model z (log axis) -> across
            S = np.array([1.0, 1.0, 2 * breite_halb / laenge])
            for tex, png, P, UV, C in parts:
                out.append((tex, png, (P * S) @ Rm.T + c - up * r, UV, C))
    return out


def bruecken_band(pts, hs, half, sc, frei, linie=False):
    """invisible floor over stretches without collision floor (DK Mountain's rope bridge is made of
    objects, its floor is not in the .bco): a flat band along the course line, heights interpolated
    between the floors at both ends. frei: point indices already covered (cannon ride)."""
    n = len(pts)
    los = [i for i in range(n) if not hs[i][1] and i not in frei]
    tris, segs = [], []
    for i in los:
        for s in (((i - 1) % n, i), (i, (i + 1) % n)):
            if s not in segs:
                segs.append(s)
    def quer(j):
        """across direction AT a point = mean of the two segment directions there (13.12., Gorge P92-P119:
        one direction per segment left wedge gaps up to 5 units on the outside of curves - riders fell
        through; now neighbouring segments share their edge)"""
        f = pts[(j + 1) % n] - pts[(j - 1) % n]
        f = f / (np.linalg.norm(f) + 1e-9)
        return np.array([-f[1], f[0]])
    for j0, j1 in segs:
        if True:
            p0, p1 = pts[j0], pts[j1]
            nn0, nn1 = quer(j0), quer(j1)
            w0, w1 = half[j0] * sc * 0.8, half[j1] * sc * 0.8
            # heights: floors at the ends of the run, linear in between
            lo_i, hi_i = j0, j1
            y = []
            for j in (j0, j1):
                if hs[j][1] or linie:
                    # linie (14.12., Gorge mushrooms): the band follows the course line (its reference height),
                    # not a straight slope between the floors at both ends - the line runs over the mushroom caps
                    y.append(hs[j][0])
                    continue
                k0 = j
                while not hs[k0 % n][1] and k0 > j - n:
                    k0 -= 1
                k1 = j
                while not hs[k1 % n][1] and k1 < j + n:
                    k1 += 1
                t = (j - k0) / max(k1 - k0, 1)
                y.append(hs[k0 % n][0] * (1 - t) + hs[k1 % n][0] * t)
            A = [p0[0] + nn0[0] * w0, y[0], p0[1] + nn0[1] * w0]
            B = [p0[0] - nn0[0] * w0, y[0], p0[1] - nn0[1] * w0]
            Cc = [p1[0] + nn1[0] * w1, y[1], p1[1] + nn1[1] * w1]
            D = [p1[0] - nn1[0] * w1, y[1], p1[1] - nn1[1] * w1]
            tris += [[A, B, Cc], [B, D, Cc]]
    return np.array(tris, float).reshape(-1, 3, 3), len(los)


def kanonen_fahrt(kanone, pts, hs, mid, route_pts, K, sc, landung="luecke"):
    """cannon (DK Mountain, user 2026-12-05: "das müssen wir mit einer Pfadfahrt übersetzen"): a path ride
    from the cannon trigger to the landing - the end of the longest checkpoint gap after the cannon -
    as an arc clear of the mountain; the route points of the shot follow the arc"""
    c = kanone.reshape(-1, 3).mean(0)
    hy = np.array([h for h, _ok in hs])
    # nearest route point to the trigger, height included (Rainbow Road: several levels above each other)
    i_c = int(np.argmin(np.linalg.norm(pts - c[[0, 2]], axis=1) + np.abs(hy - c[1])))
    n = len(pts)
    if landung == "boden":
        # Rainbow Road: the AI line climbs with the shot (no floor under it) - landing = first point
        # with floor again after the stretch without floor
        i, frei_gesehen = (i_c + 1) % n, False
        while i != i_c:
            if not hs[i][1]:
                frei_gesehen = True
            elif frei_gesehen:
                break
            i = (i + 1) % n
        # land on solid floor, not on its first edge (user test 2026-12-06: the tube ride ended at the
        # top against a wall, the rider fell and was reset): 4 points with floor in a row, then 2 more
        while not all(hs[(i + a) % n][1] for a in range(4)) and i != i_c:
            i = (i + 1) % n
        i_l = (i + 2) % n
    else:
        gaps = np.linalg.norm(np.diff(np.vstack([mid, mid[:1]])[:, [0, 2]], axis=0), axis=1)
        j = int(np.argmax(gaps))
        land = mid[(j + 1) % len(mid)]
        i_l = int(np.argmin(np.linalg.norm(pts - land[[0, 2]], axis=1)))
    idx = [(i_c + t) % n for t in range((i_l - i_c) % n + 1)]
    y0, y1 = hs[idx[0]][0], hs[idx[-1]][0]
    t = np.linspace(0, 1, len(idx))
    base = y0 + (y1 - y0) * t
    ground = np.array([hs[i][0] for i in idx])
    clear = 25.0 * sc
    bump = 4 * t * (1 - t)
    need = np.where(bump > 0.05, (ground + clear - base) / np.maximum(bump, 0.05), 0)
    H = max(float(need.max()), 40.0 * sc)
    arc = base + H * bump
    pts3 = [[float(pts[i][0]), float(a + LIFT), float(pts[i][1])] for i, a in zip(idx, arc)]
    for i, a in zip(idx[1:-1], arc[1:-1]):
        route_pts[i]["p"][1] = round(float(a + LIFT), 2)
    print("Kanone: Pfadfahrt von Punkt %d nach %d, %d Punkte, Scheitel %.0f Riders über dem Start"
          % (idx[0], idx[-1], len(idx), (arc.max() - y0) / sc))
    return {"points": [[round(v, 2) for v in p] for p in pts3], "radius": 40.0}, set(idx)


def senken(hs, sc, tief=20.0, max_punkte=12, zurueck=10.0):
    """short dips of the course line (canals, lake shores: the floor drops for a few points and comes back
    to about the same height) -> [(s, e)] index pairs of the edges before / after the dip. Long descents
    (the line stays down) are no dip. Heights in level units, thresholds in Riders units."""
    y = np.array([h for h, _ok in hs])
    n, out, i = len(y), [], 0
    while i < n:
        a = y[i]
        if y[(i + 1) % n] < a - tief * sc:
            for k in range(i + 2, i + max_punkte + 2):
                if y[k % n] >= a - zurueck * sc:
                    out.append((i, k % n))
                    i = k
                    break
        i += 1
    return out


def stufen_hoch(hs, sc, schwelle=30.0, besetzt=()):
    """steps up the course line cannot climb (quay walls, terraces: more than `schwelle` Riders units up
    from one point to the next) -> [(s, e)]: a jump from the point before the step onto the upper level"""
    y = np.array([h for h, _ok in hs])
    n, out = len(y), []
    belegt = set()
    for a, b in besetzt:
        belegt |= {(a + t) % n for t in range((b - a) % n + 1)}
    for i in range(n):
        if y[(i + 1) % n] - y[i] > schwelle * sc:
            s, e = (i - 1) % n, (i + 2) % n
            if not ({s, i, (i + 1) % n, e} & belegt):
                out.append((s, e))
                belegt |= {s, i, (i + 1) % n, e}
    return out


def sprung_fahrt(pts, hs, s, e, route_pts, sc, LIFT_=None):
    """jump over a dip (user plan 2026-12-05: water and gaps become jumps): a path ride in an arc from the
    edge before to the edge after, clear of the ground between; the route points follow the arc"""
    lift = LIFT if LIFT_ is None else LIFT_
    n = len(pts)
    idx = [(s + t) % n for t in range((e - s) % n + 1)]
    y0, y1 = hs[idx[0]][0], hs[idx[-1]][0]
    t = np.linspace(0, 1, len(idx))
    base = y0 + (y1 - y0) * t
    bump = 4 * t * (1 - t)
    ground = np.array([hs[i][0] for i in idx])
    need = np.where(bump > 0.05, (ground + 8.0 * sc - base) / np.maximum(bump, 0.05), 0)
    H = max(float(need.max()), 12.0 * sc)
    arc = base + H * bump
    for i, a in zip(idx[1:-1], arc[1:-1]):
        route_pts[i]["p"][1] = round(float(a + lift), 2)
    pts3 = [[float(pts[i][0]), float(a + lift), float(pts[i][1])] for i, a in zip(idx, arc)]
    return {"points": [[round(v, 2) for v in p] for p in pts3], "radius": 30.0}, set(idx[1:-1])


def fahrlinie(gegner, gruppe, link, K, start):
    """driving line from the AI points (enemy points) - checkpoint midpoints can lie beside the road
    (Rainbow Road: checkpoint lines reach far past one road edge), the AI points lie on it.
    The AI points come in groups (path pieces, byte +0x16) joined by junction ids (+0x0E on the first and
    last point): walk from the group at the kart start along the junctions back to it. Where several
    groups leave a junction (shortcuts, jump ramps) the one with floor under all points wins, then the
    longer one (the main road)."""
    boden = np.array([ok for _h, ok in boden_hoehen(K, gegner[:, [0, 2]], gegner[0, 1])])
    gr = {}
    for i, g in enumerate(gruppe):
        gr.setdefault(int(g), []).append(i)
    info = {}
    for g, idx in gr.items():
        info[g] = {"idx": idx, "von": int(link[idx[0]]), "nach": int(link[idx[-1]]), "boden": boden[idx].mean(),
                   "laenge": np.linalg.norm(np.diff(gegner[idx][:, [0, 2]], axis=0), axis=1).sum()}
    g0 = min(info, key=lambda g: np.linalg.norm(gegner[info[g]["idx"]][:, [0, 2]] - start[[0, 2]], axis=1).min())
    weg, g = [], g0
    while g not in weg:
        weg.append(g)
        nxt = [h for h in info if info[h]["von"] == info[g]["nach"]]
        if not nxt:
            break
        g = max(nxt, key=lambda h: (info[h]["boden"] > 0.99, info[h]["laenge"]))
    rest = sorted(set(info) - set(weg))
    if rest:
        print("Fahrlinie: Gruppen %s (Abzweige) weggelassen" % rest)
    return np.array([gegner[i] for g in weg for i in info[g]["idx"]])


def schliessen(M, step):
    """closed polyline -> evenly spaced points (Catmull-Rom through the checkpoints)"""
    n = len(M)
    dense = []
    for i in range(n):
        p0, p1, p2, p3 = M[i - 1], M[i], M[(i + 1) % n], M[(i + 2) % n]
        k = max(2, int(np.linalg.norm(p2 - p1) / (step / 4)))
        for t in np.arange(k) / k:
            dense.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    dense = np.array(dense)
    seg = np.linalg.norm(np.diff(np.vstack([dense, dense[:1]]), axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    # a whole number of equal steps: with arange(0, total, step) a lap of exactly k steps (build_set2 scales
    # the lap to ZIEL_RUNDE) put the last point 0.16 before the first - a closing segment of length ~0, and
    # the game never saw the start line (user test 2026-12-05: no jump onto the board, laps not counted)
    k = max(3, int(round(total / step)))
    ds = np.arange(k) * (total / k)
    i = np.searchsorted(cum, ds, side="right") - 1
    t = (ds - cum[i]) / np.maximum(seg[i], 1e-9)
    j = (i + 1) % len(dense)
    return dense[i] + (dense[j] - dense[i]) * t[:, None], total


def schliessen_mit_hoehe(M3, step):
    """closed 3D line -> evenly spaced points in the plane (like schliessen) + the line's height at each
    as reference, interpolated along the horizontal arc length (resampling in 3D stacked points on steep
    stretches)"""
    pts, total = schliessen(M3[:, [0, 2]], step)
    ctrl = np.vstack([M3, M3[:1]])
    cum_c = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ctrl[:, [0, 2]], axis=0), axis=1))])
    cum_p = np.arange(len(pts)) * (total / len(pts)) * (cum_c[-1] / max(total, 1e-9))
    return pts, np.interp(cum_p, cum_c, ctrl[:, 1]), total


# ------------------------------------------------------------------ original ramps / boost panels (13.12.)
# User 13.12. (Toad's Factory): "Mario Kart Wii hat bereits Rampen, die möchte ich eigentlich übernehmen, statt extra
# Rampen reinzumachen und die originalen Rampen ohne Funktion." Source collision flags (MKWii KCL, material kol_XXXX):
# type = flag & 0x1F, 0x07 boost ramp and the trickable bit 0x2000 -> Riders trick ramp on the original slope (route.ramps
# entry "original": true = kicker surface only, no wedge of its own), 0x06 boost panel -> Riders dash panel.
def _kcl_flag(name):
    try:
        return int(name[4:8], 16)
    except ValueError:
        return -1


def _cluster(T, weite):
    C = T.mean(1)
    lab = np.arange(len(T))
    for i in range(len(T)):
        nah = np.nonzero(np.linalg.norm(C - C[i], axis=1) < weite)[0]
        z = lab[nah].min()
        for j in nah:
            lab[lab == lab[j]] = z
    return [T[lab == v] for v in np.unique(lab)]


def original_teile(K, KM, km, was):
    """-> {"rampen": [triangles per ramp], "panels": [...]} (level units) from the source collision flags"""
    out = {"rampen": [], "panels": []}
    if not was or not len(K):
        return out
    fl = np.array([_kcl_flag(km["materials"][i]["texture"]) for i in KM])
    ok = fl >= 0
    rampe = ok & (((fl & 0x1F) == 0x07) | ((fl & 0x2000) != 0))
    panel = ok & ((fl & 0x1F) == 0x06)
    out["rampen"], out["panels"] = K[rampe], K[panel]     # clustered once the scale is known
    return out


def _kurs_richtung(pts, x, z):
    i = int(np.argmin(np.linalg.norm(pts - np.array([x, z]), axis=1)))
    f = pts[(i + 1) % len(pts)] - pts[i - 1]
    return f / (np.linalg.norm(f) or 1.0)


def orig_rampen_fertig(teile, sc, pts, keil=None):
    """original ramp triangles -> route.ramps entries (Riders units except p in level units like every ramp)"""
    out = []
    for nr, T in enumerate(_cluster(teile["rampen"], 15.0 * sc) if len(teile["rampen"]) else []):
        V = T.reshape(-1, 3) / sc
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]).sum(0)
        n = n / (np.linalg.norm(n) or 1.0)
        kf = _kurs_richtung(pts / sc, V[:, 0].mean(), V[:, 2].mean())
        fh = -np.array([n[0], n[2]])
        f = fh / np.linalg.norm(fh) if np.linalg.norm(fh) > 0.1 else kf
        if f @ kf < 0:                                   # a slope falling in driving direction: along the course
            f = kf
        quer = np.array([-f[1], f[0]])
        s_ = V[:, [0, 2]] @ f
        q_ = V[:, [0, 2]] @ quer
        L = float(s_.max() - s_.min())
        if L < 2.0:
            continue
        if float(V[:, 1].max() - V[:, 1].min()) < 1.0:   # flat remains (Toad's P42: 0.2 high) are no ramp
            continue
        # kicker = the last 12 units before the take-off edge (riders launch there), resting on the highest
        # source points of that stretch (a trickable area is no plane: Toad's P113-116, 77 long)
        L = min(L, 12.0)
        s0 = float(s_.max()) - L
        hinten = s_ >= s0 - 1e-6
        Vh = V[hinten]
        sh = s_[hinten] - s0
        ng = float(np.polyfit(sh, Vh[:, 1], 1)[0]) if np.ptp(sh) > 1.0 else 0.0
        rest = Vh[:, 1] - ng * sh
        # bumpy trickable areas (Toad's P113-116, residuals over 0.5): start at the lowest point - from the highest
        # the kicker began above the riders and they passed under it (one-sided, 0 of 44 jumps, 13.12.)
        # bumpy trickable areas start at the lowest point (13.12.: from the highest, Toad's orig4 never triggered,
        # 0/44; from the lowest 59/59 - the landing then needs a catch wall, user "c": route.auto_waende)
        # (lowest point: 59/59 triggers, but riders fly onto the dead-end ledge left of P118-124 and hang; an
        # invisible catch wall did not stop riders in the air either, 13.12. - back to the highest point: no trigger)
        y0 = float(rest.max())
        mitte = f * s0 + quer * (q_.max() + q_.min()) / 2
        out.append({"p": [round(float(mitte[0] * sc), 2), round(y0 * sc, 2), round(float(mitte[1] * sc), 2)],
                    "heading": round(float(np.degrees(np.arctan2(f[0], f[1]))), 1), "type": "FF", "original": True,
                    "half_width": round(float(max(3.0, (q_.max() - q_.min()) / 2)), 1), "length": round(L, 1),
                    "height": float((keil or {}).get("orig%d" % nr, 2.5)), "lift": 0.15, "neigung": round(ng, 4), "id": "orig%d" % nr})
        # 13.12.: flush on the slope (height 0, lift 0.15 or 1.0) the game never gave the ramp jump (state 8 =
        # plain jump, 0 of ~95 passes) - the kicker needs a step at its end: invisible wedge 2.5 high
    return out


def orig_panels(teile, sc, pts):
    import strecke_bauen
    out = []
    for T in (_cluster(teile["panels"], 20.0 * sc) if len(teile["panels"]) else []):
        V = T.reshape(-1, 3) / sc
        c = V.mean(0)
        f = _kurs_richtung(pts / sc, c[0], c[2])
        out.append({"type": strecke_bauen.PANEL, "pos": [round(float(c[0]), 3), round(float(np.median(V[:, 1])) + 0.2, 3),
                    round(float(c[2]), 3)], "yaw": round(float(np.degrees(np.arctan2(f[0], f[1]))), 1), "par": [200.0, 0.0, 0.0]})
    return out


def himmel_kuppel(cfg, pts, hs, sc, out):
    """User 13.12. (Toad's Factory, region 3): "Für Toxic haben wir einfach eine Kuppel über die Map gemacht." The
    Egg Factory slot never draws the sky group (0x82, export_seaside 06.12.) - background stays red even with
    sky_stage. cfg {"stufe": 2, "rand": 400}: a dome around the course with the sky panorama of that Riders stage
    (u = azimuth, v = 0 zenith .. 1 horizon), a skirt below the horizon in the horizon colour; texture name
    "himmel" -> the exporter always keeps and draws it."""
    import math
    import struct
    import gctex
    import paths as _paths
    _g, _c = _paths.load_stage(os.path.join(os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files"),
                                            str(int(cfg.get("stufe", 2)))))
    _t = next(g for g in _g if g["id"] == 0x82)["files"][1]
    _o = _t.find(b"GVRT")
    _z, _fl, _fmt, _w, _h = struct.unpack_from(">HBBHH", _t, _o + 8)
    import tempfile                                    # not in out/tex: the build clears that folder later
    png = os.path.join(tempfile.gettempdir(), "riders_himmel_kuppel_%d.png" % int(cfg.get("stufe", 2)))
    gctex.decode(_fmt, _w, _h, _t[_o + 16:]).convert("RGBA").save(png)
    h_ = np.array([h for h, _ok in hs], float)
    c_ = (pts.min(0) + pts.max(0)) / 2
    R = (float(np.linalg.norm(pts - c_, axis=1).max()) / sc + float(cfg.get("rand", 400.0))) * sc
    y0 = float(np.median(h_))
    unten = float(h_.min()) - 200.0 * sc
    NA, NE = 32, 8
    V, U = {}, {}
    # 14.12. (Dolphin): a round dome around the course centre lies up to ~1900 from the riders and the region's
    # fog paints it brown; "form": "kurs" follows the course (support function per azimuth + rand), height "hoehe"
    Ra = np.full(NA + 1, R)
    Hh = R
    if cfg.get("form") == "kurs":
        for j in range(NA + 1):
            a = 2 * math.pi * j / NA
            Ra[j] = float(((pts - c_) @ np.array([math.cos(a), math.sin(a)])).max()) + float(cfg.get("rand", 60.0)) * sc
        Hh = float(cfg.get("hoehe", 300.0)) * sc
        y0 = float(h_.min()) - float(cfg.get("horizont_unter", 0.0)) * sc     # horizon band below the riders' eyes
    for i in range(NE + 1):                            # elevation 0 (horizon) .. 90 (zenith)
        e = math.radians(90.0 * i / NE)
        for j in range(NA + 1):
            a = 2 * math.pi * j / NA
            V[i, j] = [c_[0] + Ra[j] * math.cos(e) * math.cos(a), y0 + Hh * math.sin(e), c_[1] + Ra[j] * math.cos(e) * math.sin(a)]
            U[i, j] = [j / NA, 1.0 - i / NE * 0.98]
    for j in range(NA + 1):                            # skirt: horizon row down below the lowest course point
        a = 2 * math.pi * j / NA
        V[-1, j] = [c_[0] + Ra[j] * math.cos(a), unten, c_[1] + Ra[j] * math.sin(a)]
        U[-1, j] = [j / NA, 0.995]
    T, TU = [], []
    for i in range(-1, NE):
        for j in range(NA):
            a, b, c, d = (i, j), (i, j + 1), (i + 1 if i >= 0 else 0, j), (i + 1 if i >= 0 else 0, j + 1)
            for tri in ((a, b, d), (a, d, c), (a, d, b), (a, c, d)):       # both sides
                T.append([V[x] for x in tri])
                TU.append([U[x] for x in tri])
    T, TU = np.array(T, float), np.array(TU, float)
    print("Himmelskuppel: %d Dreiecke, Radius %.0f Riders, Stufe %s" % (len(T), R / sc, cfg.get("stufe", 2)))
    return [("band__himmel_kuppel", png, T, TU, np.full((len(T), 3, 4), 255, np.uint8))]


def optik_aus_kollision(cfg, K, KM, km, O, sc, pts, lib, m):
    """User 13.12. (Toad's Factory): "Die bewegenden Böden. Die sind immer noch Löcher im Boden." The MKWii
    conveyor belts (KCL type 0x15) and the press floors (0x0C) are separate moving objects (GOBJ); the course
    model has a hole there, the collision is whole. cfg {"typen": [0x15, ...], "textur": "road_06_3"}: the
    collision floor triangles of these types that have no visible surface within 1.5 (Riders units) get a plain
    visible copy 0.05 above (planar UV, 16 Riders units per repeat); nothing moves."""
    import collections
    fl = np.array([_kcl_flag(km["materials"][i]["texture"]) for i in KM])
    typen = set(int(t) for t in cfg.get("typen", ()))
    nK = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    # only UPWARD faces (14.12., user: a tunnel ceiling got the road texture): the KCL winding is consistent
    # (all roads face up), type 0x0C has 125 ceilings facing down
    boden = nK[:, 1] / (np.linalg.norm(nK, axis=1) + 1e-9) > 0.7
    C_ = K.mean(1)
    dl = np.min(np.linalg.norm(C_[:, None, [0, 2]] - pts[None, :, :], axis=2), axis=1)
    kand = np.nonzero(boden & np.isin(fl & 0x1F, list(typen)) & (fl >= 0) & (dl < 60.0 * sc))[0]
    Z = 4.0 * sc
    gr = collections.defaultdict(list)
    lo_ = np.floor(O[:, :, [0, 2]].min(1) / Z).astype(int)
    hi_ = np.floor(O[:, :, [0, 2]].max(1) / Z).astype(int)
    for i, (a_, b_) in enumerate(zip(lo_, hi_)):
        if (b_ - a_).max() > 60:
            continue
        for x in range(a_[0], b_[0] + 1):
            for z in range(a_[1], b_[1] + 1):
                gr[(x, z)].append(i)

    def sichtbar(c):
        for i in gr.get((int(np.floor(c[0] / Z)), int(np.floor(c[2] / Z))), ()):
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = O[i]
            dn = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
            if abs(dn) < 1e-9:
                continue
            a_ = ((z1 - z2) * (c[0] - x2) + (x2 - x1) * (c[2] - z2)) / dn
            b_ = ((z2 - z0) * (c[0] - x2) + (x0 - x2) * (c[2] - z2)) / dn
            if min(a_, b_, 1 - a_ - b_) >= -1e-3 and abs(a_ * y0 + b_ * y1 + (1 - a_ - b_) * y2 - c[1]) < 1.5 * sc:
                return True
        return False
    wahl = [i for i in kand if not sichtbar(C_[i])]
    if not wahl:
        return []
    Q = K[wahl].copy()
    n_ = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])
    dreh = n_[:, 1] < 0                                  # face up
    Q[dreh] = Q[dreh][:, [0, 2, 1]]
    Q[:, :, 1] += 0.05 * sc
    UV = Q[:, :, [0, 2]] / (16.0 * sc)
    Cq = np.full((len(Q), 3, 4), 255, np.uint8)
    t = cfg.get("textur", "road_06_3")
    png = next((os.path.join(lib, x["file"]) for x in m["materials"] if x["texture"].endswith(t) and x.get("file")), None)
    print("Sichtbarer Boden aus Kollision: %d Dreiecke (Typen %s, Textur %s)" % (len(Q), sorted(hex(v) for v in typen), t))
    return [("band__boden_" + t, png, Q, UV, Cq)]


def bauen(key, ziel_ordner=None, eingaben_ordner=None):
    """build one track; ziel_ordner / eingaben_ordner: see tools/bauweg.py (default: its track folder)"""
    import bauweg
    return bauweg.mit_tabelle(KURSE, key, _bauen, ziel_ordner, eingaben_ordner)


def _bauen(key):
    k = KURSE[key]
    out = os.path.join(LIB, k["ordner"])
    import editor_schutz
    rp = os.path.join(out, "route.json")
    alt = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    schutz = editor_schutz.Schutz(alt)
    # tools/build_import.py hands in other games' places: lib_pfad / kol_pfad (library levels), typ (surface
    # type from the collision material name), kein_boden, bol (course data in the shape of mkdd_bol)
    lib = k.get("lib_pfad") or os.path.join(LIB, "_mkdd", k["lib"])
    m, P, C, UV, M = level_lesen(lib)
    km, K, _c, _u, KM = level_lesen(k.get("kol_pfad") or lib + "_kollision")
    Kob = kmp_objekt_boden(k)                        # floors of fixed source objects (14.12., Toad's cranes)
    if len(Kob):
        km = dict(km, materials=list(km["materials"]) + [dict(km["materials"][0], texture="kol_0000")])
        K = np.concatenate([K, Kob])
        KM = np.concatenate([KM, np.full(len(Kob), len(km["materials"]) - 1, KM.dtype)])
        print("Objekt-Böden: %d Dreiecke" % len(Kob))
    # surface types (gc_nintendo.kol_bco): fall-out zones (0x0A) and water planes (0x0F) are no floor -
    # riders fall through and the game puts them back on the course
    typ = k.get("typ") or (lambda t: int(t[4:6], 16))
    ktyp = np.array([typ(km["materials"][i]["texture"]) for i in KM])
    orig_teile = original_teile(K, KM, km, k.get("original") or ())     # before kollision_weg / floor filters
    # route["kollision_weg"]: [{"punkte": [[x, z], ...], "unten": y0, "oben": y1}] (level units) - source collision
    # triangles with all three corners inside leave before the walls are made (13.12., Mushroom Bridge P70: an invisible
    # raised slab, 5 wide and 4 high, in the road; its open edges became a 15-high box, CPU riders hung at it)
    for w_ in alt.get("kollision_weg") or ():
        if w_.get("nur_waende"):                       # only the finished walls (waende_weg below)
            continue
        poly = np.asarray(w_["punkte"], float)
        drin = np.ones(len(K), bool)                   # every corner inside (big road triangles reaching in stay)
        for e in range(3):
            mk = K[:, e]
            ecke = np.zeros(len(K), bool)              # ray casting along +x
            for (x0, z0), (x1, z1) in zip(poly, np.roll(poly, -1, axis=0)):
                kreuzt = (z0 > mk[:, 2]) != (z1 > mk[:, 2])
                xs_ = x0 + (mk[:, 2] - z0) * (x1 - x0) / ((z1 - z0) if z1 != z0 else 1e-12)
                ecke ^= kreuzt & (mk[:, 0] < xs_)
            drin &= ecke & (mk[:, 1] >= float(w_["unten"])) & (mk[:, 1] <= float(w_["oben"]))
        if w_.get("nur_oben"):                         # keep the lowest layer (the floor), drop the layers above it
            sc_ = float(alt.get("scale") or 40.0)       # (sc is set further down; the entry needs a route.json anyway)
            Ks = K[drin]

            def _unter(x, z):                          # lowest chosen triangle under (x, z), interpolated
                h_ = np.inf
                for t_ in Ks:
                    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t_
                    dn = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
                    if abs(dn) < 1e-9:
                        continue
                    a_ = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / dn
                    b_ = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / dn
                    if min(a_, b_, 1 - a_ - b_) >= -1e-3:
                        h_ = min(h_, a_ * y0 + b_ * y1 + (1 - a_ - b_) * y2)
                return h_
            oben_ = np.array([all(v_[1] > _unter(v_[0], v_[2]) + 0.6 * sc_ for v_ in t_) for t_ in Ks], bool)
            idx_ = np.nonzero(drin)[0]
            drin[idx_[~oben_]] = False
        print("Kollision entfernt (kollision_weg): %d Dreiecke" % int(drin.sum()))
        K, KM, ktyp = K[~drin], KM[~drin], ktyp[~drin]
    kanone = K[ktyp == k["kanone"]] if k.get("kanone") else None
    K_alle = K
    K = K[~np.isin(ktyp, k.get("kein_boden", KEIN_BODEN))]
    bol = k["bol"] if "bol" in k else bol_holen(k["arc"])
    # ---- course line: checkpoint midpoints, starting at the checkpoint nearest the kart start
    L, R = bol["links"], bol["rechts"]
    mid = (L + R) / 2
    W = np.linalg.norm((L - R)[:, [0, 2]], axis=1)
    sp = np.array(bol["start"]["pos"])
    s0 = int(np.argmin(np.linalg.norm(mid[:, [0, 2]] - sp[[0, 2]], axis=1)))
    # the start line lies between checkpoint s0-1 and s0 when the kart start is behind s0
    mid, W = np.roll(mid, -s0, 0), np.roll(W, -s0)
    if schutz.eigen("points"):
        # the user's own course line from the editor: taken as it is (no resampling, no start shift)
        Q = np.array([q["p"] for q in alt["points"]], float)
        linie = Q
        sc = float(alt["scale"])
        print("Fahrlinie aus dem Editor: %d Punkte" % len(Q))
    else:
        linie = fahrlinie(bol["gegner"], bol["gegner_gruppe"], bol["gegner_link"], K, sp) if len(bol["gegner"]) > 8 else mid
        lap0 = np.linalg.norm(np.diff(np.vstack([linie, linie[:1]])[:, [0, 2]], axis=0), axis=1).sum()
        sc = lap0 / ZIEL_RUNDE
    # resample with the heights: the AI path's height is the reference for the floor under each point
    if schutz.eigen("points"):
        pts, ref_y = Q[:, [0, 2]].copy(), Q[:, 1] - LIFT
        total = float(np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1).sum())
    else:
        pts, ref_y, total = schliessen_mit_hoehe(linie, ABSTAND * sc)
    # start at the kart start: shift the dense line so it begins at the point nearest the start
    i0 = 0 if schutz.eigen("points") else int(np.argmin(np.linalg.norm(pts - sp[[0, 2]], axis=1) + np.abs(ref_y - sp[1])))
    pts, ref_y = np.roll(pts, -i0, 0), np.roll(ref_y, -i0)
    for _runde in range(0 if schutz.eigen("points") else 6):    # removing a spur can leave a new one behind
        n_vor = len(pts)
        pts, ref_y = ohne_kehren(pts, ref_y)
        if len(pts) == n_vor:
            break
    hs = boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
    s = 0 if schutz.eigen("points") else flacher_start(hs, sc)
    if s:
        pts, ref_y, hs = np.roll(pts, -s, 0), np.roll(ref_y, -s), hs[s:] + hs[:s]
        print("Start um %d Punkte verschoben (flaches Startfeld)" % s)
    if not schutz.eigen("points") and k.get("wand_frei", True):
        # night 06./07.12.: the chords of the tight Rainbow Road spiral cut its inner wall -> lead the line
        # around walls (tools/linie_reparieren.py) with the walls this builder makes (steep slopes + open edges)
        import linie_reparieren
        near0 = np.argmin(((pts[:, None, :] - mid[None, :, [0, 2]]) ** 2).sum(-1), axis=1)
        half0 = np.minimum(W[near0] / 2 * RAND / sc, MAX_HALB)
        ks, kf, kk = wand_dreiecke(K_alle, K, pts, half0, sc, hs, wo=wand_oben(pts, hs, half0, half0, sc))
        _h = np.array([h if ok else r_ for (h, ok), r_ in zip(hs, ref_y)], float)
        pts, _h2, ber = linie_reparieren.wand_frei(pts, _h, kf, np.concatenate([ks, kk]) if len(kk) else ks, sc)
        if ber["verschoben"] or ber["noch_blockiert"]:
            print("Linie um Wände geführt: %d Punkte verschoben, noch blockiert: %s"
                  % (len(ber["verschoben"]), ber["noch_blockiert"]))
            ref_y = _h2
            hs = boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
    # width per point: nearest checkpoint
    near = np.argmin(((pts[:, None, :] - mid[None, :, [0, 2]]) ** 2).sum(-1), axis=1)
    half = np.minimum(W[near] / 2 * RAND / sc, MAX_HALB)
    route_pts = [{"p": [round(float(x), 2), round(h + LIFT, 2), round(float(z), 2)],
                  "wl": round(float(w), 1), "wr": round(float(w), 1)}
                 for (x, z), (h, _ok), w in zip(pts, hs, half)]
    wo = wand_oben(pts, hs, half, half, sc)
    K_steil, K_flach, K_kante = wand_dreiecke(K_alle, K, pts, half, sc, hs, wo=wo)
    print("Wände: %d steile Hänge, %d Dreiecke an offenen Kanten" % (len(K_steil), len(K_kante)))
    wl, wr, n_kante = breite_auf_boden(K_flach, pts, hs, half, half, sc)
    for q, a_, b_ in zip(route_pts, wl, wr):
        q["wl"], q["wr"] = round(float(a_), 1), round(float(b_), 1)
    print("Breite an Kanten begrenzt: %d Seiten" % n_kante)
    if schutz.eigen("points"):                         # the user's widths
        for q, a_ in zip(route_pts, alt["points"]):
            q["wl"], q["wr"] = a_.get("wl", q["wl"]), a_.get("wr", q["wr"])
            for f_ in ("kl", "kr", "ol", "or"):            # boundary mode's edge points (09.12.): keep
                if f_ in a_:
                    q[f_] = a_[f_]
        wl, wr = np.array([q["wl"] for q in route_pts]), np.array([q["wr"] for q in route_pts])
    wo = wand_oben(pts, hs, wl, wr, sc)
    for q, w_ in zip(route_pts, wo):
        if w_ < 40.0:
            q["wo"] = round(float(w_), 1)
    if (wo < 40.0).any():
        print("Wandhöhe begrenzt (Fahrbahn darüber): %d Punkte, niedrigste %.0f" % (int((wo < 40.0).sum()), wo.min()))
    ohne_boden = sum(1 for _h, ok in hs if not ok)
    rides, frei = [], set()
    if schutz.eigen("rides"):
        # the user's rides from the editor: no automatic cannon ride; the points along them stay clear
        for rd in alt.get("rides") or []:
            for q in rd.get("points", []):
                d_ = np.linalg.norm(pts - np.array([q[0], q[2]]), axis=1)
                frei |= set(int(i) for i in np.where(d_ < 30.0 * sc)[0])
    elif kanone is not None and len(kanone):
        rd, frei = kanonen_fahrt(kanone, pts, hs, mid if schutz.eigen("points") else linie, route_pts, K, sc,
                                 k.get("landung", "luecke"))
        rides.append(rd)
    br = k.get("bruecke")
    br_halb = None
    if br:
        bo = next((o for o in bol["objekte"] if o["id"] == br["objekt"]), None)
        if bo is not None:
            br_halb = bo["scale"][0] * 100.0 / 2 / sc          # Riders units
            for i in range(len(pts)):
                if not hs[i][1] and i not in frei:              # corridor = bridge width: walls keep riders on it
                    route_pts[i]["wl"] = route_pts[i]["wr"] = round(br_halb + 2.0, 1)
                    half[i] = br_halb / 0.8
    band, n_band = bruecken_band(pts, hs, half, sc, frei, linie=bool(k.get("band_linie")))
    # ---- look: drop sky dome / far scenery (beyond the collision area)
    lo, hi = K.reshape(-1, 3).min(0), K.reshape(-1, 3).max(0)
    span = (hi - lo).max()
    cen = P.mean(1)
    inside = np.all((cen[:, [0, 2]] > lo[[0, 2]] - 0.25 * span) & (cen[:, [0, 2]] < hi[[0, 2]] + 0.25 * span), axis=1)
    inside &= (cen[:, 1] < hi[1] + 0.5 * span) & (np.linalg.norm(P[:, 0] - P[:, 1], axis=1) < 0.5 * span)
    mats = [x["texture"] for x in m["materials"]]
    praefix = _praefix([t for t in mats if t]) if len(mats) > 1 else ""
    from PIL import Image
    parts, images = [], []
    kurz_namen = {}
    for mi, t in enumerate(mats):
        sel = inside & (M == mi)
        if t and any(w in t.lower() for w in ("shadow", "kage")):
            continue        # shadow overlays multiply the ground in the original; Riders would draw them white
        if t and k.get("optik_weg") and re.search(k["optik_weg"], t):
            continue        # 14.12., Mushroom Bridge: the morning mist (asamoya) is see-through in MKDD (intensity =
            # alpha), our texture is opaque - four big grey walls with clouds in the game
        if not sel.any():
            continue
        name = ("mk_" + t[len(praefix):])[:31] if t else "mk_ohne"
        while name in kurz_namen.values():
            name = name[:28] + "_%02d" % len(kurz_namen)
        kurz_namen[t] = name
        rb = k.get("regenbogen")
        if rb and t and t.endswith(rb["material"]):
            P_, UV_, C_, weg = regenbogen_fahrbahn(P[sel], UV[sel], C[sel], pts, hs, half, sc)
            if weg is not None:
                parts.append(("mk_regenbogen", 0, P_[weg], UV_[weg], C_[weg]))
                bild = os.path.join(lib, "tex", "mk_" + rb["bild"] + ".png")
                if not os.path.exists(bild):
                    bild = next((os.path.join(lib, x["file"]) for x in m["materials"] if x["texture"].endswith(rb["bild"])), None)
                if bild and "mk_regenbogen" not in [i[0] for i in images]:
                    images.append(("mk_regenbogen", Image.open(bild).convert("RGBA").transpose(Image.Transpose.ROTATE_90)
                                   .resize((64, 8))))
                print("Regenbogen-Fahrbahn: %d Dreiecke" % int(weg.sum()))
                if (~weg).any():
                    parts.append((name, 0, P_[~weg], UV_[~weg], C_[~weg]))
                kurz_namen[t] = name
                f = m["materials"][mi].get("file")
                if f and os.path.exists(os.path.join(lib, f)):
                    images.append((name, Image.open(os.path.join(lib, f))))
                continue
        parts.append((name, 0, P[sel], UV[sel], C[sel]))
        f = m["materials"][mi].get("file")
        if f and os.path.exists(os.path.join(lib, f)):
            images.append((name, effekt_bild(t, Image.open(os.path.join(lib, f)))))
    extra = objekt_modelle(k, bol)
    if k.get("optik_aus_kollision"):
        extra += optik_aus_kollision(k["optik_aus_kollision"], K_alle, KM, km, P[inside], sc, pts, lib, m)
    if k.get("himmel_kuppel"):
        extra += himmel_kuppel(k["himmel_kuppel"], pts, hs, sc, out)
    if br and br_halb and len(band):
        extra += bohlen(k, br["bohle"], band, br_halb * sc)
    for tex, png, Q, UVq, Cq in extra:
        name = ("mk_" + tex.split("__")[-1])[:31]
        parts.append((name, 0, Q, UVq, Cq))
        if png and os.path.exists(png) and name not in [i[0] for i in images]:
            images.append((name, Image.open(png)))
    # air refill (user test 2026-12-05): trick / fly ramps, grind rails, power barrels (set2_extras)
    import set2_extras
    Kf = np.concatenate([K_flach, band]) if len(band) else K_flach
    ex_parts, ex_images, ex_felder = set2_extras.ausstatten(
        pts, hs, [q["wl"] for q in route_pts], [q["wr"] for q in route_pts], sc, Kf,
        gesperrt=sorted(frei) + [i for i, (_h, ok) in enumerate(hs) if not ok], name=k["name"],
        eigene_schienen=alt.get("rails") if schutz.eigen("rails") else None,
        eigene_rampen=alt.get("ramps") if schutz.eigen("ramps") else
        (orig_rampen_fertig(orig_teile, sc, pts, k.get("original_keil")) if "rampen" in (k.get("original") or ()) else None),
        rampen_aus=tuple(alt.get("rampen_aus") or ()))
    parts += ex_parts
    images += [im for im in ex_images if im[0] not in [i[0] for i in images]]
    # collision: one invisible material (+ band over floorless stretches)
    K = K_flach
    if len(band):
        K = np.concatenate([K, band])
    K = nahe(teilen(nahe(K, pts, (MAX_HALB + 80) * sc), TEILEN * sc), pts, (MAX_HALB + 80) * sc)
    opt = [p_[2] for p_ in parts if p_[1] == 0 and p_[0].startswith("mk_") and p_[0] != "mk_regenbogen" and len(p_[2])]
    opt = np.concatenate(opt) if opt else np.zeros((0, 3, 3))
    K_zaun = zaun_waende(opt, pts, hs, [q["wl"] for q in route_pts], [q["wr"] for q in route_pts], sc,
                         frei=set(frei) | {i for i, (_h, o) in enumerate(hs) if not o}, boden=K,
                         stufen=set(alt.get("zaun_stufen") or ()))
    print("Zaun-Wände (aus sichtbaren Zäunen): %d Dreiecke" % len(K_zaun))
    KW_ = nahe(teilen(nahe(np.concatenate([K_steil, K_kante, K_zaun]), pts, (MAX_HALB + 80) * sc), TEILEN * sc), pts, (MAX_HALB + 80) * sc)
    for w_ in alt.get("kollision_weg") or ():         # walls whose corners all lie in the outline (the slab's sides)
        if w_.get("waende_weg") and len(KW_):
            poly = np.asarray(w_["punkte"], float)
            drin = np.ones(len(KW_), bool)
            for e in range(3):
                mk = KW_[:, e]
                ecke = np.zeros(len(KW_), bool)
                for (x0, z0), (x1, z1) in zip(poly, np.roll(poly, -1, axis=0)):
                    kreuzt = (z0 > mk[:, 2]) != (z1 > mk[:, 2])
                    xs_ = x0 + (mk[:, 2] - z0) * (x1 - x0) / ((z1 - z0) if z1 != z0 else 1e-12)
                    ecke ^= kreuzt & (mk[:, 0] < xs_)
                drin &= ecke
            if w_.get("normale"):                     # only walls facing this way (x, z), either side, within ~30 deg
                nv = np.cross(KW_[:, 1] - KW_[:, 0], KW_[:, 2] - KW_[:, 0])[:, [0, 2]]
                rv = np.asarray(w_["normale"], float)
                drin &= np.abs(nv @ rv) > 0.85 * np.linalg.norm(nv, axis=1) * np.linalg.norm(rv)
            print("Wände entfernt (kollision_weg): %d Dreiecke" % int(drin.sum()))
            KW_ = KW_[~drin]
    ncol = len(K)
    parts.append(("kol_boden", 1, K, np.zeros((ncol, 3, 2)), np.full((ncol, 3, 4), 255, np.uint8)))
    if len(KW_):
        parts.append(("kol_wand", 2, KW_, np.zeros((len(KW_), 3, 2)), np.full((len(KW_), 3, 4), 255, np.uint8)))
    if os.path.isdir(os.path.join(out, "tex")):
        shutil.rmtree(os.path.join(out, "tex"))
    meta = export_level.write_level_np(parts, ["optik", "kollision", "wand"], out, images,
                                       k.get("quelle_text") or "mkdd:" + k["arc"], "mkdd")
    # flags: look = no collision (2)
    n = meta["triangles"]
    import rezept                       # fresh level -> fresh nachschritte.json (else every rebuild appended
    rezept.neu(out)                     # add_editor_models/sky_png once more, 13.12.)
    raw = bytearray(open(os.path.join(out, "level.bin"), "rb").read())
    lay = np.frombuffer(bytes(raw[n * 72:n * 73]), np.uint8)
    # look: no collision (2); game collision: flag 8 = steep parts become solid walls; walls: 8 + 16 (wall
    # whatever the slope, export_seaside.build_collision)
    F = np.select([lay == 0, lay == 2], [2, 24], 8).astype(np.uint8)
    raw[n * 73:n * 74] = F.tobytes()
    open(os.path.join(out, "level.bin"), "wb").write(raw)
    # ---- objects (Riders units)
    D = np.array([[q["p"][0], q["p"][1] - LIFT + strecke_bauen.LIFT * sc, q["p"][2]] for q in route_pts])
    objs = [o for o in strecke_bauen.auto_objects(D, sc, True) if o["type"] != strecke_bauen.ITEM or k.get("auto_items")]
    boxen = [o for o in bol["objekte"] if o["id"] == mkdd_bol.ITEM_BOX]
    # floor right under each box's own position (the chained search put boxes on tree tops / upper
    # levels - user test 2026-12-05 "Item Boxen sind zu hoch"); the originals sit on the floor (Metal City)
    bh = boden_hoehen(K, np.array([[o["pos"][0], o["pos"][2]] for o in boxen]).reshape(-1, 2),
                      np.array([o["pos"][1] for o in boxen]), toleranz=40.0 * sc) if boxen else []
    for o, (h, ok) in zip(boxen, bh):
        y = h if ok else o["pos"][1]
        q = np.array([o["pos"][0], y, o["pos"][2]])
        j = int(np.argmin(np.linalg.norm(pts - q[[0, 2]], axis=1)))
        f = pts[(j + 1) % len(pts)] - pts[j]
        objs.append({"type": strecke_bauen.ITEM, "pos": [round(float(q[0] / sc), 3), round(float(q[1] / sc), 3),
                                                       round(float(q[2] / sc), 3)],
                     "yaw": round(math.degrees(math.atan2(f[0], f[1])), 1)})
    objs += ex_felder["objects"]
    route = {"scale": round(float(sc), 4), "units": "mkdd", "name": k["name"], "points": route_pts,
             "sections": [], "ramps": [], "rides": rides, "rails": [], "shortcuts": [], "objects": objs,
             "objects_auto": False, "max_tex": 256, "kollision_original": True, "sky": strecke_bauen.SKY_KIND.get(k["himmel"]),
             "quelle": k.get("quelle") or {"spiel": "mkdd", "kurs": k["arc"], "erzeugt_von": "tools/build_mkdd.py"}}
    if k.get("sky_stage"):                           # 13.12. (Toad's Factory, region 3 = Egg Factory without a sky)
        route["sky_stage"] = int(k["sky_stage"])
        if k.get("sky_replace"):                     # 14.12. (V4 swap): replace the base stage's own sky
            route["sky_replace"] = True
    for f in ("nebel_stufe", "licht_stufe", "nebel", "hintergrund"):   # 14.12. fog / light (export_seaside.nebel_licht)
        if k.get(f):
            route[f] = k[f]
    for f in ("ramps", "ramp_kickers", "rail_paths", "rails"):
        route[f] = ex_felder[f]
    # no automatic rides over floorless stretches (user test 2026-12-06, Regenbogen Boulevard: "viele unnötige
    # Pfadfahrten, die durch eine simple Sprungrampe ersetzt werden könnten"): the two found there were a
    # drop after the start (the rider flies down on his own) and a hole in the floor search, not a gap
    route["luecken_fahrten"] = alt.get("luecken_fahrten", False) if schutz.eigen("rides") else False
    for f in ("weltenteile", "uv_scroll", "model_swaps", "vorschau_auto", "vorschau_kamera", "ausschnitte", "models"):   # keep editor settings
        if f in alt:
            route[f] = alt[f]
    schutz.abschliessen(route, selbst=("points",))   # the user's line (x/z, widths) / rides / rails / ramps / objects
    if "panels" in (k.get("original") or ()):        # after the editor's objects are back (Gorge: objects kept),
        for o_ in orig_panels(orig_teile, sc, pts):
            if not any(x_["type"] == strecke_bauen.PANEL and math.dist(x_["pos"], o_["pos"]) < 3.0 for x_ in route["objects"]):
                route["objects"].append(o_)
        if route["auto_stempel"].get("objects") not in (None, editor_schutz.EIGEN):    # generated objects: stamp with
            route["auto_stempel"]["objects"] = editor_schutz.stempel("objects", route["objects"])   # the panels
    json.dump(route, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    import streckenbau                               # library models placed in the Strecken-Editor (2026-12-09:
    streckenbau.DIR = out                            # were missing on every Nintendo track)
    streckenbau.add_editor_models(route)
    try:
        import sky_png
        sky_png.sky_png(route.get("sky_stage") or k["region"], out, route.get("sky") or False)
    except Exception as e:
        print("Himmel-Vorschau übersprungen:", e)
    try:
        if not os.path.exists(os.path.join(out, "menu_preview.png")) or route.get("vorschau_auto", True):
            import menu_preview
            menu_preview.render(k["ordner"], 0.04, 40.0, 200.0)
    except Exception as e:
        print("Vorschaubild übersprungen:", e)
    import schilder_setzen                           # 24.12. (Nutzer „ja“): Typ-Schilder aus Schienen / Fly-Rampen / Power-
    schilder_setzen.nach_bau(out)                    # Objekten wie der Knopf in BOOST (set2_extras setzt keine mehr)
    print("%s: Massstab 1/%.1f, Runde %.0f Riders, %d Routenpunkte (%d ohne Boden), Breite %.0f..%.0f, "
          "Optik %d + Kollision %d Dreiecke, %d Itemboxen, %d Objekte, Brückenband %d Punkte"
          % (k["name"], sc, total / sc, len(route_pts), ohne_boden, 2 * half.min(), 2 * half.max(),
             int((lay == 0).sum()), ncol, len(boxen), len(objs), n_band))
    return route


if __name__ == "__main__":
    import bauweg
    _namen, _ziel, _eingaben = bauweg.cli(sys.argv[1:])
    for a in _namen or list(KURSE):
        bauen(a, _ziel, _eingaben)
