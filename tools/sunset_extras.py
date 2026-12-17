"""Sunset Heights: fills the baked track with game objects and shortcuts.

Runs after design_sunset.py (needs bauplan.json, route.json and the baked level):
  * shortcuts: straight, free connections between two course points that are much shorter than
    the course between them. Flat ones become Power shortcuts (own road, breakable objects 0x824
    at the entrance), the others Fly shortcuts (chain of dash rings 0x848).
  * rings (0x834) in lines, item boxes (0x7DA) and dash panels (0x83E) in rows of three.
  * visible markings (yellow-line strip) on the trick ramps ("kickers").
Writes route.json "objects" (Riders units, see export_seaside.extra_objects) and "shortcuts"
(polylines, Riders units: the exporter opens the corridor walls there and adds their floors),
appends the shortcut roads / markings to bauplan.json and bakes again.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import baukasten as bk  # noqa: E402
import rezept  # noqa: E402
import export_seaside as es  # noqa: E402
import streckenbau as sb  # noqa: E402
from streckenbau import (RAIL_BAR_TEX, RAIL_BAR_W, RAIL_BAR_H, RAIL_BAR_U, RAIL_GLOW_TEX, RAIL_GLOW,  # noqa: E402,F401
                         RAIL_BAR_V, RAIL_R, COLLISION_FLAGS, bezier, rail_spline, rail_style, rail_bar,
                         model_collision)

TRACK = "sunset_heights_bau"
DIR = os.path.join(bk.LIB, TRACK)
MARK_TEX = {"name": "s0100_nn017", "url": "_shadow/stg0100/tex/s0100_nn017.png"}
SHORT_TEX = {"name": "s0202_nn002", "url": "_shadow/stg0202/tex/s0202_nn002.png"}

RING, ITEM, PANEL, DASHRING, POWER = 0x834, 0x7DA, 0x83E, 0x848, 0x824
SPEED_LINES = [(1775, 2555), (3150, 3700)]      # drawn by the user (course distance, Riders units)
RAIL_TEX = {"name": "schiene_metall", "url": "_shadow/stg0100/tex/s0100_nn011.png"}   # own name: no collision
NO_COLLISION = ("schiene_metall", "st01_rail02", "st01_rail00", "st01_rail01")
# standard rail look (user 2026-12-02): the bar of Metal City's rail 1 - texture st01_rail02, box profile
# 0.36 wide / 0.16 high with its top on the grind path, texture repeating every 9.9 units (u = 0.101 * s).
# Start / end glow markers (st01_rail00 blue / rail01 red, three crossing 4.4 quads), drawn additively.
# object heights above the road (Riders units), from the originals (2026-12-02): rings / item
# boxes near the ground stand 0 (Egg Factory) .. 1.5 (Night Chase) .. 2-3 (Metal City) above it
RING_H, ITEM_H = 0.5, 1.0         # rings: 4 -> 1.5 -> 0.5 (user: still too high at 1.5)
# 0x824 in Night Chase: 5 of 6 are variant 3, par [0, 7, 1] (solid barriers); the first one
# (variant 1, [0, 6, 0], our old template) lets riders pass through (live test 2026-12-02)
RAIL_VIEW = 80.0                  # open the main road's rail where a shortcut runs alongside within this
SIGN_H = 6.0                      # type signs 0x802: height above the road edge
# first rings after a fly ramp: (distance ahead of the ramp, height above it). Defaults guessed; once
# measured in Dolphin (tools/flug_messen.py -> strecken/flugbahn.json) the rings sit on the real flight
# path without a jump (user 2026-12-03: "Man sollte den ersten Ring durch Fahren über die Rampe mittig
# erreichen" - before: driving over the ramp was too low, jumping too high)
FLY_START_RINGS = ((29.0, 11.5), (46.0, 14.0), (60.0, 17.0))


def fly_start_rings():
    import json as _j
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "strecken", "flugbahn.json")
    try:
        prof = _j.load(open(p, encoding="utf-8"))["ohne_sprung"]
    except (OSError, ValueError, KeyError):
        return FLY_START_RINGS
    xs = [q[0] for q in prof]
    hs = [q[1] for q in prof]
    import numpy as _np
    return tuple((x, float(_np.interp(x, xs, hs))) for x, _h in FLY_START_RINGS)


POWER_KIND = {"variant": 3, "par": [0.0, 7.0, 1.0], "template": 1}   # template 1 = a variant-3 entry
# power objects (0x824): rows on the shortcut road, POWER_AT units after its start, POWER_ROW apart
POWER_AT, POWER_ROW, POWER_LANES = 12.0, 14.0, (-10.0, 0.0, 10.0)
RAIL_SPEED = 240          # grind speed (Metal City rails use 240)


def rail_curves(at):
    """the user's two Speed lines as smooth rails (Riders units)"""
    (a1, b1), (a2, b2) = SPEED_LINES
    A, B = at(a1), at(b1)          # right: around the car park on its outside (east, +x)
    r1 = bezier([A, A + [175, 15, -40], B + [220, 35, 40], B], 48)
    A, B = at(a2), at(b2)          # bottom: over the S-bend, raised 30 in the middle
    M = (A + B) / 2 + [0, 30, 0]
    r2 = bezier([A, 2 * M - (A + B) / 2, B], 40)
    return [r1, r2]


def rail_clear(T, pts, skip=0.1):
    k0, k1 = int(len(pts) * skip), int(len(pts) * (1 - skip))
    a, b = [], []
    for i in range(k0, k1 - 1):
        p, q = pts[i], pts[i + 1]
        u = q - p
        sd = np.array([-u[2], 0, u[0]])
        sd /= np.linalg.norm(sd) + 1e-9
        # the rail tube itself; measured in the game (Metal City, 2026-12-02): walls at the
        # rider's head / board width do not knock a grinding rider off
        for h in (0.5,):
            for o in (0,):
                a.append(p + sd * o + [0, h, 0])
                b.append(q + sd * o + [0, h, 0])
    return not seg_hits(T, np.array(a), np.array(b)).any()


def load_level_riders(sc):
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    return np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3).astype(np.float64) / sc


def seg_hits(T, a, b):
    """Segments a[i]->b[i] (k,3) against triangles T (n,3,3): bool per segment (Moller-Trumbore)."""
    hit = np.zeros(len(a), bool)
    v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    for i in range(len(a)):
        d = b[i] - a[i]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-9
        f = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        s = a[i] - v0
        u = f * (s * h).sum(1)
        q = np.cross(s, e1)
        v = f * (q * d).sum(1)
        t = f * (q * e2).sum(1)
        hit[i] = (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < 1)).any()
    return hit


def chord_clear(T, A, B, half_w, end_skip=32.0):
    """True when nothing blocks a corridor of half width half_w from A to B (7..24 above the line: road rails are lower and have no collision),
    ignoring the first/last end_skip units (that is where the main road is)."""
    d = B - A
    L = np.linalg.norm(d)
    if L < 2 * end_skip + 20:
        return False
    u = d / L
    side = np.array([-u[2], 0.0, u[0]])
    side /= np.linalg.norm(side) + 1e-9
    a0, b0 = A + u * end_skip, B - u * end_skip
    lo, hi = np.minimum(a0, b0) - half_w - 25, np.maximum(a0, b0) + half_w + 25
    c = T.mean(1)
    sel = np.all((c > lo) & (c < hi), 1)
    if not sel.any():
        return True
    Ts = T[sel]
    starts, ends = [], []
    for h in (7.0, 14.0, 24.0):           # above the road rails (5 high, no collision)
        for o in (-half_w, 0.0, half_w):
            starts.append(a0 + side * o + [0, h, 0])
            ends.append(b0 + side * o + [0, h, 0])
    return not seg_hits(Ts, np.array(starts), np.array(ends)).any()


@rezept.schritt("sunset_extras.open_rails", lambda a: DIR)
def open_rails(shortcuts, sc, corr=None):
    """Cut the road rails (low steep strips) where a shortcut leaves or rejoins the course, so
    the junctions look open. Rails have no collision; this is only about the look."""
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
    Q = P.astype(np.float64) / sc
    N = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])
    ny = np.abs(N[:, 1]) / (np.linalg.norm(N, axis=1) + 1e-9)
    cen = Q.mean(1)
    height = Q[:, :, 1].max(1) - Q[:, :, 1].min(1)
    protect = np.isin([m["materials"][i]["texture"] for i in M], NO_COLLISION)   # never cut the rail tubes
    # dense centre lines of all shortcuts (whole length: a shallow branch reaches the rail late)
    lines = []
    for s in shortcuts:
        Pp = np.array(s["pts"], float)
        D = [Pp[0]]
        for a, b in zip(Pp[:-1], Pp[1:]):
            k = max(1, int(np.linalg.norm(b - a) // 3))
            D += [a + (b - a) * t for t in np.linspace(0, 1, k + 1)[1:]]
        lines.append((np.array(D), s["half_width"]))
    # rail candidates (low steep strips) near a shortcut; long rail triangles are split into small
    # pieces first, so the opening is only as wide as the shortcut (2026-12-02: a straight rail is
    # one long triangle pair whose centre lay far away -> the second power entrance stayed closed)
    rail = (ny < 0.5) & (height < 7) & ~protect
    near = np.zeros(n, bool)
    lo_t, hi_t = Q.min(1), Q.max(1)
    for D, hw in lines:
        lo, hi = D.min(0) - hw - 3, D.max(0) + hw + 3
        near |= (hi_t[:, 0] >= lo[0]) & (lo_t[:, 0] <= hi[0]) & (hi_t[:, 2] >= lo[2]) & (lo_t[:, 2] <= hi[2])
    cand = np.where(rail & near)[0]
    keep = np.ones(n, bool)
    keep[cand] = False
    pieces = []                                       # (P level units 3x3, UV 3x2, C 3x4, L, F, M)

    def split(p, uv, c, depth=0):
        e = max(np.linalg.norm(p[0] - p[1]), np.linalg.norm(p[1] - p[2]), np.linalg.norm(p[2] - p[0])) / sc
        if e <= 6.0 or depth > 10:
            return [(p, uv, c)]
        m01, m12, m20 = (p[0] + p[1]) / 2, (p[1] + p[2]) / 2, (p[2] + p[0]) / 2
        u01, u12, u20 = (uv[0] + uv[1]) / 2, (uv[1] + uv[2]) / 2, (uv[2] + uv[0]) / 2
        c01, c12, c20 = (c[0] + c[1]) / 2, (c[1] + c[2]) / 2, (c[2] + c[0]) / 2
        out = []
        for tp, tu, tc in (([p[0], m01, m20], [uv[0], u01, u20], [c[0], c01, c20]), ([m01, p[1], m12], [u01, uv[1], u12], [c01, c[1], c12]),
                           ([m20, m12, p[2]], [u20, u12, uv[2]], [c20, c12, c[2]]), ([m01, m12, m20], [u01, u12, u20], [c01, c12, c20])):
            out += split(np.array(tp), np.array(tu), np.array(tc), depth + 1)
        return out
    removed = 0
    for t in cand:
        part, gone_any = [], False                    # pieces of this triangle; kept whole if none goes
        for p, uv, c in split(P[t].astype(np.float64), UV[t].astype(np.float64), C[t].astype(np.float64)):
            ce = p.mean(0) / sc
            gone = False
            if corr is not None:                      # only the MAIN road's rails (road 60 wide, rail at ~30
                lat, dy = corr.nearest(tuple(ce))[:2]   # beside the route); the shortcut roads keep theirs
                if not (22.0 < lat < 38.0 and abs(dy) < 10.0):
                    part.append((p, uv, c, L[t], F[t], M[t]))
                    continue
            for D, hw in lines:
                dd = np.hypot(D[:, 0] - ce[0], D[:, 2] - ce[2])
                k = int(dd.argmin())
                # main-road rail (corr given): also where a shortcut runs alongside within RAIL_VIEW
                # (user 2026-12-02: a lower parallel shortcut was hidden behind the rail); only the
                # look - the invisible corridor walls stay
                reach = hw + (RAIL_VIEW if corr is not None else 2)
                if dd[k] < reach and abs(ce[1] - D[k, 1]) < 15:
                    gone = True
                    break
            if gone:
                removed += 1
                gone_any = True
            else:
                part.append((p, uv, c, L[t], F[t], M[t]))
        if gone_any:
            pieces += part
        else:                                         # nothing cut here: the original triangle stays
            keep[t] = True
    drop = ~keep
    if not drop.any():
        return 0
    keep = np.where(~drop)[0]
    out = [(m["materials"][M[t]]["texture"], int(L[t]), int(F[t]),
            tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3)))
           for t in keep]
    out += [(m["materials"][mm]["texture"], int(ll), int(ff),
             tuple((tuple(map(float, p[k])), tuple(map(float, uv[k])), tuple(int(round(x)) for x in c[k])) for k in range(3)))
            for p, uv, c, ll, ff, mm in pieces]
    export_level.write_level(out, m["layers"], DIR, (), source=m.get("source", DIR), units=m.get("units", "shadow"))
    print(f"Leitplanken an den Abkürzungen geöffnet: {int(drop.sum())} Dreiecke geteilt, {removed} Teilstücke entfernt, "
          f"{len(pieces)} Teilstücke neu")
    return removed


@rezept.schritt("sunset_extras.cut_openings", lambda a: DIR)
def cut_openings(rails, sc, cell=10.0, half=8.0, below=4.0, above=14.0, textures=None):
    """Openings for the grind rails in walls they pass through (car park walls): steep triangles
    near a rail are split into small cells (colours / UVs interpolated) and the cells around
    the rail are removed."""
    import export_level
    m = json.load(open(os.path.join(DIR, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(DIR, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3).astype(np.float64) / sc
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4).astype(np.float64)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2).astype(np.float64)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    R = np.concatenate([np.array(r) for r in rails])
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ny = np.abs(N[:, 1]) / (np.linalg.norm(N, axis=1) + 1e-9)
    lo, hi = P.min(1), P.max(1)

    def near_rail(lo_, hi_, pad):
        return ((R[None, :, 0] > lo_[:, None, 0] - pad) & (R[None, :, 0] < hi_[:, None, 0] + pad) &
                (R[None, :, 2] > lo_[:, None, 2] - pad) & (R[None, :, 2] < hi_[:, None, 2] + pad) &
                (R[None, :, 1] > lo_[:, None, 1] - above) & (R[None, :, 1] < hi_[:, None, 1] + below)).any(1)
    allowed = np.ones(n, bool) if textures is None else np.isin([m["materials"][i]["texture"] for i in M], textures)
    cand = np.where((ny < 0.5) & allowed & near_rail(lo, hi, half + 2))[0]
    if not len(cand):
        return 0
    work = [(P[t], C[t], UV[t], t) for t in cand]
    keep_new, removed = [], 0
    while work:
        tri, col, uv, t = work.pop()
        e = [np.linalg.norm(tri[(i + 1) % 3] - tri[i]) for i in range(3)]
        i = int(np.argmax(e))
        if e[i] > cell and near_rail(tri.min(0)[None], tri.max(0)[None], half + e[i])[0]:
            j, k = (i + 1) % 3, (i + 2) % 3
            mid = lambda X: (X[i] + X[j]) / 2
            for A_, B_ in ((i, None), (None, j)):
                pass
            t1 = (np.array([tri[i], mid(tri), tri[k]]), np.array([col[i], mid(col), col[k]]), np.array([uv[i], mid(uv), uv[k]]), t)
            t2 = (np.array([mid(tri), tri[j], tri[k]]), np.array([mid(col), col[j], col[k]]), np.array([mid(uv), uv[j], uv[k]]), t)
            work += [t1, t2]
            continue
        c = tri.mean(0)
        d = np.hypot(R[:, 0] - c[0], R[:, 2] - c[2])
        kk = int(np.argmin(d))
        if d[kk] < half and R[kk, 1] - below < c[1] < R[kk, 1] + above:
            removed += 1
            continue
        keep_new.append((tri, col, uv, t))
    drop = set(cand.tolist())
    out = []
    for t in range(n):
        if t in drop:
            continue
        out.append((m["materials"][M[t]]["texture"], int(L[t]), int(F[t]),
                    tuple((tuple(map(float, P[t, k] * sc)), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3))))
    for tri, col, uv, t in keep_new:
        out.append((m["materials"][M[t]]["texture"], int(L[t]), int(F[t]),
                    tuple((tuple(map(float, tri[k] * sc)), tuple(map(float, uv[k])), tuple(int(round(x)) for x in col[k])) for k in range(3))))
    export_level.write_level(out, m["layers"], DIR, (), source=m.get("source", DIR), units=m.get("units", "shadow"))
    print(f"Öffnungen für die Schienen: {len(cand)} Wanddreiecke geteilt, {removed} Teile entfernt")
    return removed


PARK_TEX = "s0100_nn044"
RAMP_LEN, RAMP_H, RAMP_W = 14.0, 4.5, 9.0         # trick ramp wedge like the originals (18 wide, 14 long, 4.5 high; RAMP_W = half width)
RAMP_SIDE_TEX = {"name": "s0202_nn002", "url": "_shadow/stg0202/tex/s0202_nn002.png"}
SIGN = 0x802                    # type sign: variant 0 = Speed, 1 = Fly, 2 = Power (from the original layouts)


def park_breakthrough(T_all, tex, at, heading, straight, plan, sc, total):
    """Power shortcut straight through the car park instead of the spiral: entrance on the straight
    before it, two ramp pieces via a bend inside, exit behind it. Car park walls / roof do not count
    as obstacles (they get openings), the spiral roads do. -> (saving, d1, d2, M) or None"""
    T = T_all[(tex != PARK_TEX) & (tex != "schiene_metall")]
    park = next((it for it in plan["placed"] if plan["pieces"][it["piece"]].get("name") == "Parkhaus"), None)
    if park is None:
        return None
    import design_sunset as ds
    Q = ds.world_tris(plan["pieces"][park["piece"]], park).reshape(-1, 3) / sc
    lo, hi = Q.min(0), Q.max(0)
    dev = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
    # course stretch before / after the spiral (route points inside the car park footprint)
    D = np.arange(0, total, 10.0)
    inside = [d for d in D if lo[0] <= at(d)[0] <= hi[0] and lo[2] <= at(d)[2] <= hi[2]]
    if not inside:
        return None
    d_in, d_out = min(inside), max(inside)

    def clear(pts, hw=12, skip=30):
        S = []
        for a, b in zip(pts[:-1], pts[1:]):
            k = max(1, int(np.linalg.norm(b - a) // 10))
            S += [a + (b - a) * i / k for i in range(k)]
        S.append(pts[-1])
        S = np.array(S)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))])
        A_, B_ = [], []
        for i in range(len(S) - 1):
            if cum[i] < skip or cum[i + 1] > cum[-1] - skip:
                continue
            u = S[i + 1] - S[i]
            sd = np.array([-u[2], 0, u[0]])
            sd /= np.linalg.norm(sd) + 1e-9
            for h in (7, 14, 24):
                for o in (-hw, 0, hw):
                    A_.append(S[i] + sd * o + [0, h, 0])
                    B_.append(S[i + 1] + sd * o + [0, h, 0])
        if not A_:
            return True
        A_, B_ = np.array(A_), np.array(B_)
        c = T.mean(1)
        sel = np.all((c > np.minimum(A_, B_).min(0) - 45) & (c < np.maximum(A_, B_).max(0) + 45), 1)
        return not seg_hits(T[sel], A_, B_).any()

    cands = []
    for d1 in np.arange(d_in - 120, d_in + 40, 20.0):
        if not straight(d1 - 110, d1 - 20, 25):
            continue
        A = at(d1)
        for d2 in np.arange(d_out - 40, d_out + 260, 20.0):
            B = at(d2)
            for mx in np.arange(lo[0] + 25, hi[0] - 15, 30.0):
                for mz in np.arange(lo[2] + 25, hi[2] - 15, 30.0):
                    h1, h2 = math.hypot(mx - A[0], mz - A[2]), math.hypot(B[0] - mx, B[2] - mz)
                    if h1 < 40 or h2 < 40:
                        continue
                    my = A[1] + (B[1] - A[1]) * h1 / (h1 + h2)
                    if max(abs(my - A[1]) / h1, abs(B[1] - my) / h2) > 0.35:
                        continue
                    a_in, a_out = math.atan2(mx - A[0], mz - A[2]), math.atan2(B[0] - mx, B[2] - mz)
                    if dev(a_in, heading(d1 - 40)) > math.radians(90) or dev(a_out, heading(d2 + 20)) > math.radians(90):
                        continue
                    if dev(a_in, a_out) > math.radians(100):
                        continue
                    cands.append((d2 - d1 - h1 - h2, d1, d2, np.array([mx, my, mz])))
    cands.sort(key=lambda c: -c[0])
    for c in cands:                       # best saving first; the first free one wins
        if clear([at(c[1]), c[3], at(c[2])]):
            return c
    return None


# helpers that edit the baked level: general versions in streckenbau, here bound to this DIR
def mark_no_collision(names):
    sb.DIR = DIR
    return sb.mark_no_collision(names)


def add_rail_bars(rails, sc, style=None):
    sb.DIR = DIR
    return sb.add_rail_bars(rails, sc, style)


def add_editor_models(route, sc=None):
    sb.DIR = DIR
    return sb.add_editor_models(route, sc)


def add_flaechen(route, sc=None):
    sb.DIR = DIR
    return sb.add_flaechen(route, sc)


def lower_roofs(plan, shortcuts, sc):
    """Buildings under the road (design_sunset.py) only know the main road: a shortcut road or
    fly line over their footprint cut through the roof (user, 2026-12-02). Same rule as there:
    the roof stays below every shortcut passing over it - 4 below a power road, 14 Riders units
    below a fly line; buildings that get too flat (< 120) are left out."""
    samples = []
    for sh in shortcuts:
        if sh["type"] not in ("power", "fly"):
            continue
        P = np.array(sh["pts"], float) * sc
        clear = 4.0 if sh["type"] == "power" else 14.0 * sc
        for a, b in zip(P[:-1], P[1:]):
            for t in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) // 20) + 1)):
                samples.append((a + (b - a) * t, sh["half_width"] * sc, clear))
    if not samples:
        return
    Q = np.array([x[0] for x in samples])
    H = np.array([x[1] for x in samples])
    C = np.array([x[2] for x in samples])
    pieces, out, low, drop = plan["pieces"], [], 0, 0
    for it in plan["placed"]:
        pc = pieces[it["piece"]]
        if pc.get("name") != "Gebäude" or pc.get("type") != "pillarpath":
            out.append(it)
            continue
        prm = pc["params"]
        L, w = float(prm["length"]), float(prm["width"])
        m_ = bk.inst_matrix(it)
        loc = (Q - m_[:3, 3]) @ m_[:3, :3]
        over = (np.abs(loc[:, 0]) < w / 2 + H) & (loc[:, 2] > -10) & (loc[:, 2] < L + 10)
        if over.any():
            zc = np.clip(loc[over, 2], 0, L)
            roof = it["pos"][1] + float(prm.get("rise", 0)) * zc / max(1.0, L)
            need = float((roof - (Q[over, 1] - C[over])).max())
            if need > 1.0:
                if prm["height"] - need < 120:
                    drop += 1
                    continue
                prm["height"] = round(prm["height"] - need)
                it["pos"][1] = float(it["pos"][1] - need)
                low += 1
        out.append(it)
    plan["placed"][:] = out
    print(f"Gebäude unter Abkürzungen: {low} Dächer abgesenkt, {drop} weggelassen")


def main():
    route = json.load(open(os.path.join(DIR, "route.json")))
    sc = route.get("scale", 7)
    corr = es.Corridor(route, sc)
    total = corr.cum[-1]
    # start from the plain track: drop pieces of an earlier run of this script and bake
    plan = json.load(open(os.path.join(DIR, "bauplan.json"), encoding="utf-8"))
    pieces, placed = plan["pieces"], plan["placed"]
    keep_ids = {k for k, v in pieces.items() if not v.get("extra")}
    placed[:] = [it for it in placed if it["piece"] in keep_ids]
    for k in [k for k in pieces if k not in keep_ids]:
        del pieces[k]
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    bk.bake(TRACK)
    T = load_level_riders(sc)
    D = np.arange(0, total, 10.0)
    R = np.array([es._route_at(corr, x) for x in D])

    def at(d):
        return np.array(es._route_at(corr, d % total))

    def frame(d):
        p, q = at(d), at(d + 6)
        f = q - p
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        return p, f, np.array([-f[2], 0, f[0]])

    # trick ramps (editor ramps, level units) -> course distances
    kick = [float(D[np.argmin(np.linalg.norm(R - np.array(r_["p"]) / sc, axis=1))]) for r_ in route.get("ramps", [])]

    # ---------------------------------------------------------------- shortcuts
    # candidates: straight connections clearly shorter than the course between their ends
    cands = []
    for d1 in np.arange(40, total - 150, 25.0):
        A = at(d1)
        for span in np.arange(140, 1000, 30.0):
            d2 = d1 + span
            if d2 > total - 30:
                break
            B = at(d2)
            hd = math.hypot(*(B - A)[[0, 2]])
            c = np.linalg.norm(B - A)
            if c > 0.82 * span or hd < 70:
                continue
            slope = (B[1] - A[1]) / hd
            if abs(slope) > 0.35:
                continue
            cands.append((span - c, d1, d2, slope))
    cands.sort(reverse=True)

    def heading(d):
        p, q = at(d), at(d + 5)
        return math.atan2(q[0] - p[0], q[2] - p[2])

    def straight(d0, d1, max_deg=12.0):
        a = [heading(x) for x in np.arange(d0, d1, 15.0)]
        return all(abs((x - a[0] + math.pi) % (2 * math.pi) - math.pi) <= math.radians(max_deg) for x in a)

    def pick(kind, n_max, half_w, max_slope, avoid, need_straight=False):
        out = []
        for save, d1, d2, slope in cands:
            if abs(slope) > max_slope:
                continue
            # power roads leave and rejoin the course only on straights: no turn-in where the racing
            # line drifts away from the entrance
            if need_straight:
                # reachable in normal play: the shortcut leaves within 90 degrees of the direction the
                # rider comes from, merges within 90 degrees of the course direction, and its sign
                # stands on a fairly straight stretch before the entrance (visible in time)
                A_, B_ = at(d1), at(d2)
                dirs = math.atan2(B_[0] - A_[0], B_[2] - A_[2])
                dev = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
                if dev(dirs, heading(d1 - 40)) > math.radians(90) or dev(dirs, heading(d2 + 20)) > math.radians(90):
                    continue
                if not straight(d1 - 110, d1 - 20, 25):
                    continue
            if any(not (d2 + 60 < c1 or d1 > c2 + 60) for _s, c1, c2, _sl in out + avoid):
                continue
            if not chord_clear(T, at(d1), at(d2), half_w):
                continue
            out.append((save, d1, d2, slope))
            if len(out) >= n_max:
                break
        return sorted(out, key=lambda c: c[1])

    power = pick("power", 3, 15.0, 0.20, [], need_straight=True)   # own road (220 wide): flat, on straights
    fly = pick("fly", 2, 8.0, 0.35, power)            # dash rings: narrow air corridor, apart from power
    # a fly line must not run through a power road
    fly = [f for f in fly if not any(abs(f[1] - p[1]) < 30 and abs(f[2] - p[2]) < 30 for p in power)]
    # balance: no type may be clearly ahead - two fly lines at most (independent of power)
    fly = fly[:2]
    plan_ = json.load(open(os.path.join(DIR, "bauplan.json"), encoding="utf-8"))
    tex_all = np.array([x["texture"] for x in json.load(open(os.path.join(DIR, "level.json")))["materials"]])
    raw_ = open(os.path.join(DIR, "level.bin"), "rb").read()
    n_ = json.load(open(os.path.join(DIR, "level.json")))["triangles"]
    tri_tex = tex_all[np.frombuffer(raw_, np.uint16, n_, n_ * 74)]
    park = park_breakthrough(T, tri_tex, at, heading, straight, plan_, sc, total)
    if park:
        print(f"Durchbruch Parkhaus: {park[1]:.0f} -> {park[2]:.0f}, Knick {park[3].round(0)}, spart {park[0]:.0f}")
    # Speed: grind rails drawn in the Strecken-Editor (route.json "rails", source units)
    rails, speed = [], []
    for rl in route.get("rails", []):
        pts = np.array(rl["points"], float) / sc
        if len(pts) < 2:
            continue
        pts = rail_spline(pts)
        rails.append((pts, int(rl.get("speed", RAIL_SPEED))))
        L = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        d1 = float(D[np.argmin(np.linalg.norm(R - pts[0], axis=1))])
        d2 = float(D[np.argmin(np.linalg.norm(R - pts[-1], axis=1))])
        speed.append((d2 - d1 - L, d1, d2, 0.0))
        print(f"Speed-Schiene {d1:.0f}-{d2:.0f}: Länge {L:.0f}, spart {d2 - d1 - L:.0f}, {'frei' if rail_clear(T, pts) else 'BLOCKIERT'}")
    if not rails:
        print("Speed: noch keine Schienen (im Strecken-Editor, Modus „Schiene“, zeichnen)")
    chosen = power + fly + speed
    print("Power:", [(round(d1), round(d2), f"spart {s:.0f}", f"{sl:+.2f}") for s, d1, d2, sl in power])
    print("Fly:  ", [(round(d1), round(d2), f"spart {s:.0f}", f"{sl:+.2f}") for s, d1, d2, sl in fly])

    objects, shortcuts = [], []

    def add_piece(name, typ, params, tex):
        pid = "x%03d" % len([k for k in pieces if k.startswith("x")])
        pieces[pid] = {"kind": "prim", "name": name, "type": typ, "params": params, "texture": tex, "extra": True}
        return pid

    if park:                                    # car park breakthrough: two flush ramp pieces
        save, d1, d2, Mk = park
        A, B = at(d1), at(d2)
        pts = [A, Mk, B]
        def road_h(q):                          # main road height under / next to q
            return es._route_at(corr, D[np.argmin(np.linalg.norm(R[:, [0, 2]] - q[[0, 2]], axis=1))])[1]
        for k in range(2):
            a, b = pts[k], pts[k + 1]
            u = (b - a) / np.linalg.norm(b - a)
            line = [a + (b - a) * t for t in np.linspace(0, 1, 200)]
            lat = [corr.nearest(tuple(q))[0] for q in line]
            if k == 0:                          # starts where the line leaves the driving corridor
                i0 = next((i for i, l in enumerate(lat) if l > 26.0), 0)
                s0 = line[max(0, i0 - 3)].copy()
                s0[1] = road_h(s0)
                s1 = b + u * 8                  # small overlap at the bend
                park_in = (s0.copy(), s1.copy())
            else:                               # ends where the line reaches the corridor again
                i1 = next((i for i, l in enumerate(lat) if i > 20 and l <= 26.0), len(line) - 1)
                s0 = a.copy()
                s1 = line[min(len(line) - 1, i1 + 3)].copy()
                s1[1] = road_h(s1)
            hd = math.hypot(*(s1 - s0)[[0, 2]])
            pid = add_piece("Durchbruch Parkhaus", "road", {"length": round(hd * sc), "width": 220, "rise": round((s1[1] - s0[1]) * sc, 1),
                                                           "rail": 35}, SHORT_TEX)
            placed.append({"piece": pid, "pos": [float(s0[0] * sc), float(s0[1] * sc), float(s0[2] * sc)],
                           "yaw": math.degrees(math.atan2(u[0], u[2])), "pitch": 0, "roll": 0, "scale": 1})
        u = (Mk - A) / np.linalg.norm(Mk - A)
        side = np.array([-u[2], 0, u[0]]) / (math.hypot(u[0], u[2]) + 1e-9)
        yaw = math.degrees(math.atan2(u[0], u[2]))
        ps0, ps1 = park_in                      # on the breakthrough ramp, as for the other shortcuts
        plen = float(np.linalg.norm((ps1 - ps0)[[0, 2]]))
        for row in (0, 1):
            p = ps0 + (ps1 - ps0) * min(1.0, (POWER_AT + POWER_ROW * row) / max(plen, 1.0))
            for o in POWER_LANES:
                objects.append({"type": POWER, "pos": (p + side * o).tolist(), "yaw": yaw, "src": 9, **POWER_KIND})
        dense = []
        for a, b in zip(pts[:-1], pts[1:]):
            dense += [a + (b - a) * t for t in np.linspace(0, 1, 30, endpoint=False)]
        dense.append(B)
        shortcuts.append({"type": "power", "pts": [q.tolist() for q in dense], "half_width": 18})
        park_path = np.array(dense)
        power = power + [(save, d1, d2, 0.0)]
        chosen.append((save, d1, d2, 0.0))
        park_dir = Mk
    else:
        park_path = None
        park_dir = None
    for save, d1, d2, slope in power[:len(power) - (1 if park else 0)]:
        A, B = at(d1), at(d2)
        u = (B - A) / np.linalg.norm(B - A)
        hd = math.hypot(*(B - A)[[0, 2]])
        yaw = math.degrees(math.atan2(u[0], u[2]))
        # flush with the main road: the shortcut road starts / ends where its line leaves / reaches
        # the edge of the driving corridor, at the height of the main road there (no step, no
        # deck hanging over the main road when the line crosses a curve)
        ts = np.linspace(0, 1, 200)
        line = [A + (B - A) * t for t in ts]
        lat = [corr.nearest(tuple(q))[0] for q in line]
        edge = 26.0
        i0 = next((i for i, l in enumerate(lat) if l > edge), 0)
        i1 = len(lat) - 1 - next((i for i, l in enumerate(reversed(lat)) if l > edge), 0)
        start, end = line[max(0, i0 - 3)].copy(), line[min(len(line) - 1, i1 + 3)].copy()
        start[1] = es._route_at(corr, D[np.argmin(np.linalg.norm(R[:, [0, 2]] - start[[0, 2]], axis=1))])[1]
        end[1] = es._route_at(corr, D[np.argmin(np.linalg.norm(R[:, [0, 2]] - end[[0, 2]], axis=1))])[1]
        length = float(math.hypot(*(end - start)[[0, 2]]))
        pid = add_piece("Abkürzung Power", "road", {"length": round(length * sc), "width": 220, "rise": round((end[1] - start[1]) * sc, 1),
                                                    "rail": 35}, SHORT_TEX)
        placed.append({"piece": pid, "pos": [float(start[0] * sc), float(start[1] * sc), float(start[2] * sc)],
                       "yaw": yaw, "pitch": 0, "roll": 0, "scale": 1})
        shortcuts.append({"type": "power", "pts": [A.tolist(), B.tolist()], "half_width": 18})
        side = np.array([-u[2], 0, u[0]]) / (math.hypot(u[0], u[2]) + 1e-9)
        # on the shortcut road itself (from its start at the corridor edge on), two rows across
        # the full width (road 220 / sc wide; 0x824 is ~6-7 wide as in Night Chase): before, the
        # rows stood 45 units after the branch point - still on the main road at shallow angles
        for row in (0, 1):
            t = min(1.0, (POWER_AT + POWER_ROW * row) / max(length, 1.0))
            p = start + (end - start) * t
            for o in POWER_LANES:
                q = p + side * o
                objects.append({"type": POWER, "pos": q.tolist(), "yaw": yaw, "src": 9, **POWER_KIND})
    rail_out = []
    for pts, spd in rails:
        # visible rail: the Metal City bar (rail_bar), added to the baked level below
        rail_out.append({"pts": pts.tolist(), "speed": spd})
        shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
    for save, d1, d2, slope in fly:
        A, B = at(d1), at(d2)
        L = np.linalg.norm(B - A)
        u = (B - A) / L
        yaw = math.degrees(math.atan2(u[0], u[2]))
        n = max(3, int((L - 40) // 45) + 1)
        chain = [A + u * (20 + (L - 40) * k / (n - 1)) + [0, 4 if k == 0 else (7 if k == 1 else 9), 0]
                 for k in range(n)]
        for k, q in enumerate(chain):
            # the first ring hangs low (drive straight in, as in Night Chase), the chain then climbs.
            # Tilt towards the next ring like the originals (Night Chase: next ring 13.7 deg higher
            # -> pitch -10, i.e. negative = up); par [speed, 1.0, 0] as in Metal City (spacing ~55)
            nxt = chain[min(k + 1, n - 1)] - q if k < n - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": DASHRING, "pos": q.tolist(), "yaw": yaw, "pitch": round(pitch, 1),
                            "par": [200.0, 1.0, 0.0]})
        shortcuts.append({"type": "fly", "pts": [A.tolist(), B.tolist()], "half_width": 14})

    # ---------------------------------------------------------------- rings, item boxes, dash panels
    busy = ([(c[1] - 30, c[1] + 60) for c in chosen] + [(c[2] - 60, c[2] + 30) for c in chosen]
            + [(k - 30, k + 40) for k in kick])
    free = lambda d0, d1: all(d1 < a or d0 > b for a, b in busy)
    n_lines = 0
    for d in np.arange(180, total - 100, 330.0):
        if not free(d, d + 30):
            continue
        p, f, s = frame(d)
        o = (-9, 0, 9)[n_lines % 3]
        for k in range(5):
            q = at(d + 6 * k) + s * o + [0, RING_H, 0]
            objects.append({"type": RING, "pos": q.tolist(), "yaw": 0.0})
        n_lines += 1
    for d in np.arange(420, total - 100, 900.0):
        dd = next((x for x in np.arange(d, d + 200, 20) if free(x - 10, x + 10)), None)
        if dd is None:
            continue
        p, f, s = frame(dd)
        yaw = math.degrees(math.atan2(f[0], f[2]))
        for o in (-12, 0, 12):
            objects.append({"type": ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": yaw})
    for d in np.arange(800, total - 100, 1100.0):
        dd = next((x for x in np.arange(d, d + 200, 20) if free(x - 10, x + 10)), None)
        if dd is None:
            continue
        p, f, s = frame(dd)
        yaw = math.degrees(math.atan2(f[0], f[2]))
        for o in (-8, 0, 8):
            objects.append({"type": PANEL, "pos": (p + s * o + [0, 0.2, 0]).tolist(), "yaw": yaw, "par": [200.0, 0.0, 0.0]})

    # ---------------------------------------------------------------- type signs (0x802)
    # 25 units before each entrance, beside the road on the shortcut's side, facing the rider
    def sign(d_entry, target, variant):
        d = max(0.0, d_entry - 25)
        p, f, sd = frame(d)
        to = np.array(target, float) - p
        side = 1.0 if (to[0] * sd[0] + to[2] * sd[2]) >= 0 else -1.0
        w = max(corr.wl[0], corr.wr[0])
        # like the originals (Metal City 3-9 above the floor): hanging at the road edge, not on the
        # ground beside it (there the small model sank into the kerb / had no floor; not visible)
        q = p + sd * side * (w - 3) + [0, SIGN_H, 0]
        objects.append({"type": SIGN, "pos": q.tolist(), "yaw": math.degrees(math.atan2(f[0], f[2])) + 180.0,
                        "variant": variant})
    for _s, d1, d2, _sl in power:
        sign(d1, park_dir if (park and d1 == park[1]) else at(d2), 2)
    for _s, d1, d2, _sl in fly:
        sign(d1, at(d2), 1)
    for (pts, _spd), (_s, d1, d2, _sl) in zip(rails, speed):
        sign(d1, pts[min(len(pts) - 1, 10)], 0)

    # physical trick ramps: none any more (2026-12-09 ramps = one object, the exporter builds the wedge)

    # library models placed in the Strecken-Editor (route["models"], level units): pieces of kind
    # "model" (baukasten.model_parts); "unit" = level units per model unit, "size" = user scale,
    # collision off -> layer "ohne_kollision" (flag 2)
    for k, md in enumerate(route.get("models", [])):
        pid = "lm%03d" % k
        pieces[pid] = {"kind": "model", "name": md.get("name", "Modell"), "archive": md["archive"], "index": md["index"],
                       "texmap": md.get("texmap"), "game": md.get("game"), "extra": True}
        plan["placed"].append({"piece": pid, "pos": [float(v) for v in md["pos"]], "yaw": float(md.get("yaw", 0)),
                               "pitch": float(md.get("pitch", 0)), "roll": float(md.get("roll", 0)),
                               "scale": float(md.get("size", 1.0)) * float(md.get("unit", 1.0)),
                               "nocoll": model_collision(md) == "ohne"})
    if route.get("models"):
        print(f"Bibliotheksmodelle: {len(route['models'])} eingebaut")
    lower_roofs(plan, shortcuts, sc)
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if route.get("objects_auto") is False:      # objects edited in the Strecken-Editor: keep them
        print("Objekte: von Hand bearbeitet, werden nicht neu verteilt")
    else:
        route["objects"] = objects
    route["shortcuts"] = shortcuts
    route["rail_paths"] = rail_out             # Riders units, for the exporter (group 0xCA)
    route.pop("speed_reserved", None)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    cut = open_rails(shortcuts, sc, corr)
    if park_path is not None:
        cut_openings([park_path], sc, cell=12.0, half=17.0, below=3.0, above=28.0, textures=[PARK_TEX])
    mark_no_collision(NO_COLLISION)
    add_rail_bars(rail_out, sc)
    import sky_png                               # sky panorama for the editor (stage 1 = Sunset slot)
    sky_png.sky_png(1, DIR, route.get("sky") == "abend")
    from collections import Counter
    print("Objekte:", {hex(t): n for t, n in Counter(o["type"] for o in objects).items()},
          f"Power {len(power)}, Fly {len(fly)}; {meta['triangles']} Dreiecke")


if __name__ == "__main__":
    main()
