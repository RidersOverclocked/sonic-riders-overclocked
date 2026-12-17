"""Moonlit Canyon (Canyon region, third track): flooded canyon at night, built from the course
draft of tools/design_tracks.py with Windy Valley (Sonic Adventure, Dreamcast textures) and
Splash Canyon (Sonic Riders) material (user 2026-12-02: combination of both, water is a must).

    python tools/build_moonlit.py

Built (all generated; editor objects are kept while route.json has "objects_auto": false):
  * road = one continuous band (design_tracks.road_band), texture per part: Wasserfälle = Windy
    Valley sand path, Stege = Splash Canyon planks, Damm = Windy Valley stone;
  * dam (user review 2026-12-02): the road ends in the water, the riders drive ON the water
    (collision + water flag) to the waterfall at the foot of the dam, a path ride carries them up
    the dam face to the crest; dam walls as continuous bands, reservoir behind the crest,
    spillway waterfalls;
  * terrain = height field around the course (sand bank only under the road of part 1, river
    bed, steep rock walls, grass rims); shortcut / special-path lines keep the canyon open;
  * ramps (measured in Splash Canyon 2026-12-02): a "weit" trick ramp (type 5) on the walkway
    straight - only the strongest jump reaches the special path 20 above the road starting ~125
    after the ramp (dash panels + ring boxes), weaker jumps land on the main road below it; a fly
    ramp (type 0x11 flat plate, no tricks: flyers take off into the ring chain, the others drive on);
  * Power shortcut from the corridor edge, no walls between the parallel roads, a closed row of
    breakable objects; Speed = grind rail; rock needles keep clear of the road;
  * rings (3 parallel rows), item boxes, dash panels, type signs; night tint + night sky.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402
import rezept  # noqa: E402
import design_tracks as dt  # noqa: E402
import export_level  # noqa: E402
import export_seaside as es  # noqa: E402
import sunset_extras as se  # noqa: E402

NAME = "moonlit_canyon"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
WV = "_sadx/textures/WINDY01"     # SADX GameCube (was the Dreamcast Conversion mod, 2026-12-05: no fan mods needed)
TEX = {
    "grass": {"name": "windy1_1", "url": WV + "/windy1_1.png"},
    "cliff": {"name": "st02_rock_01k", "url": "original_02_splash_canyon/tex/st02_rock_01k.png"},
    "bed": {"name": "st02_rock_02k", "url": "original_02_splash_canyon/tex/st02_rock_02k.png"},
    "needle": {"name": "windy1_6", "url": WV + "/windy1_6.png"},
    "wood": {"name": "st02_wood", "url": "original_02_splash_canyon/tex/st02_wood.png"},
    "dam": {"name": "windy1_4", "url": WV + "/windy1_4.png"},
    "planks": {"name": "st02_ita01", "url": "original_02_splash_canyon/tex/st02_ita01.png"},
    "water": {"name": "st02_water_00", "url": "_riders/textures/st02_Water_00.png"},
    "fall": {"name": "st02_water_03k", "url": "original_02_splash_canyon/tex/st02_water_03k.png"},   # Splash Canyon's waterfall
    "drive": {"name": "st02_water_00f", "url": "_riders/textures/st02_Water_00.png"},     # drivable water
    "facewater": {"name": "st02_water_00w", "url": "_riders/textures/st02_Water_00.png"},  # wall under the dam waterfall
}
ROAD_TEX = [{"name": "windy1_9", "url": WV + "/windy1_9.png"}, TEX["planks"], TEX["dam"]]
SOLID = ["grass", "cliff", "bed", "needle", "wood", "dam", "planks", "facewater"]
DECO = ["water", "fall"]
DRIVE = ["drive"]

YW = 90.0                         # water level (Riders units)
RIVER = {0: 120.0, 1: 95.0, 2: 55.0}   # half width of the open river per part (Riders units)
BANK = 36.0                       # sand bank under the road (half width)
WALL = 75.0                       # wall from river edge up to the rim
RIM = 150.0                       # rim height above the course / water
GRID = 30.0                       # terrain grid (Riders units)
MARGIN = 330.0
UVS = 22.0                        # texture repeat (Riders units)
UVW = 40.0                        # water texture repeat
CREST_Y = 215.0                   # course above this in part 3 = dam crest
DAM_HALF, VIADUCT_HALF = 46.0, 33.0
ROAD_HALF = dt.ROAD_W / 2 / SC    # 30
# measured in Splash Canyon (2026-12-02, riders-stage-formats): "weit" ramp, strongest jump lands
# ~140 on, 20 higher; weaker jumps land ~135-145 on the road below
DECK_FROM, DECK_UP, DECK_SIDE = 125.0, 20.0, 50.0
BARREL = 0x822                    # Splash Canyon power barrel (oPutBreak02)
ITEM_H = 0.0                      # item boxes stand on the road (user test 2026-12-02: 1.0 was too high)


def course():
    route = json.load(open(os.path.join(DIR, "route.json")))
    P = np.array([q["p"] for q in route["points"]], float)
    P[:, 1] -= dt.LIFT
    P /= SC
    spec = dt.TRACKS[NAME]
    f = 1.0
    for _ in range(4):                            # parts per course point (same sampling as design_tracks)
        C = dt.expand(dt.scaled(spec["pts"], f))
        Q, parts = dt.closed_spline(C, dt.STEP)
        f *= dt.LAP_TARGET / (len(Q) * dt.STEP / SC)
    return route, P, np.array(parts[:len(P)])


def zones(P, parts):
    """dam section of part 3: water (on the water to the dam), ride (up the dam face), crest,
    descent (back down to the start) -> index arrays"""
    idx = np.where(parts == 2)[0]
    first_crest = next(i for i in idx if P[i][1] >= CREST_Y - 3)
    water = [i for i in idx if i < first_crest and P[i][1] < YW + 2]
    ride = [i for i in idx if i < first_crest and i not in water]
    crest = [i for i in idx if i >= first_crest and P[i][1] >= CREST_Y - 3]
    desc = [i for i in idx if i > max(crest) and P[i][1] > YW + 12]
    return water, ride, crest, desc


def road_skip(Plevel, parts):
    """no road on the water and along the path ride (design_tracks hook, level units)"""
    P = np.asarray(Plevel, float) / SC
    water, ride, _c, _d = zones(P, np.asarray(parts))
    m = np.zeros(len(P), bool)
    m[water + ride] = True
    return m


def dense(P, step=4.0, closed=True, smooth=True):
    """resample a line; closed=False for open lines (shortcuts, rails). smooth (2026-12-05, user: "die
    Strecken glätten - eine flüssig geschwungene Steigung statt Stücke"): a centripetal Catmull-Rom
    curve through the points (also in height) instead of straight pieces with a kink at every point;
    it passes through every point and makes no loops. smooth=False: the old straight pieces."""
    P = np.asarray(P, float)
    n = len(P)
    if not smooth or n < 3:
        out = []
        for i in range(n if closed else n - 1):
            a, b = P[i], P[(i + 1) % n]
            k = max(1, int(np.linalg.norm(b - a) / step))
            out += [a + (b - a) * t for t in np.arange(k) / k]
        if not closed:
            out.append(P[-1])
        return np.array(out)
    out = []
    for i in range(n if closed else n - 1):
        p1, p2 = P[i], P[(i + 1) % n]
        p0 = P[(i - 1) % n] if (closed or i > 0) else 2 * p1 - p2
        p3 = P[(i + 2) % n] if (closed or i + 2 < n) else 2 * p2 - p1
        k = max(1, int(np.linalg.norm(p2 - p1) / step))
        t01 = max(np.linalg.norm(p1 - p0) ** 0.5, 1e-6)
        t12 = max(np.linalg.norm(p2 - p1) ** 0.5, 1e-6)
        t23 = max(np.linalg.norm(p3 - p2) ** 0.5, 1e-6)
        m1 = (p2 - p1 + t12 * ((p1 - p0) / t01 - (p2 - p0) / (t01 + t12)))
        m2 = (p2 - p1 + t12 * ((p3 - p2) / t23 - (p3 - p1) / (t12 + t23)))
        for t in np.arange(k) / k:
            t2, t3 = t * t, t * t * t
            out.append((2 * t3 - 3 * t2 + 1) * p1 + (t3 - 2 * t2 + t) * m1 + (-2 * t3 + 3 * t2) * p2 + (t3 - t2) * m2)
    if not closed:
        out.append(P[-1])
    return np.array(out)


def nearest(X, Q):
    """plan distance + index of the nearest Q point for every X point"""
    d = np.empty(len(X))
    j = np.empty(len(X), int)
    for s in range(0, len(X), 2000):
        x = X[s:s + 2000]
        dd = np.hypot(x[:, None, 0] - Q[None, :, 0], x[:, None, 2] - Q[None, :, 2])
        j[s:s + 2000] = dd.argmin(1)
        d[s:s + 2000] = dd[np.arange(len(x)), j[s:s + 2000]]
    return d, j


class Mesh:
    def __init__(self, names):
        self.names = names
        self.pos, self.uv, self.col, self.mat = [], [], [], []
        self.src = []                            # provenance per triangle (tools/herkunft.py), None = own
        self._platz = 0

    def platzierung(self):
        """new placement number for copied library triangles (one affine transform each)"""
        self._platz += 1
        return self._platz

    def tri(self, a, b, c, mat, cols=None, uvs=None, src=None):
        """src: (library level, triangle index, placement[, colour factor]) for copied game triangles"""
        P = np.array([a, b, c], float)
        if uvs is None:                          # tri-planar by the dominant normal axis
            n = np.cross(P[1] - P[0], P[2] - P[0])
            ax = np.argmax(np.abs(n))
            uvs = P[:, [0, 2]] if ax == 1 else (P[:, [2, 1]] if ax == 0 else P[:, [0, 1]])
            uvs = uvs / UVS
        uvs = np.asarray(uvs, float)
        uvs = uvs - np.floor(uvs.min(0))
        self.pos.append(P * SC)
        self.uv.append(uvs)
        self.col.append(np.array(cols if cols is not None else [[255, 255, 255, 255]] * 3, np.uint8))
        self.mat.append(self.names.index(mat))
        self.src.append(src)

    def quad(self, a, b, c, d, mat, cols=None, uvs=None):
        cc = (lambda k: None if cols is None else [cols[i] for i in k])
        uu = (lambda k: None if uvs is None else [uvs[i] for i in k])
        self.tri(a, b, c, mat, cc((0, 1, 2)), uu((0, 1, 2)))
        self.tri(a, c, d, mat, cc((0, 2, 3)), uu((0, 2, 3)))

    def save(self, path):
        d = {"pos": np.array(self.pos, np.float32).reshape(-1, 3, 3), "uv": np.array(self.uv, np.float32).reshape(-1, 3, 2),
             "col": np.array(self.col, np.uint8).reshape(-1, 3, 4), "mat": np.array(self.mat, np.int32)}
        if any(s is not None for s in self.src):        # foreign triangles: provenance for BOOST recipes
            import herkunft
            d.update(herkunft.pack(self.src, d["pos"], d["uv"], d["col"]))
        np.savez_compressed(path, **d)


def frames(P, closed=True):
    """per point: plan tangent f and left normal s"""
    n = len(P)
    F, S = [], []
    for i in range(n):
        a = P[(i - 1) % n] if closed else P[max(i - 1, 0)]
        b = P[(i + 1) % n] if closed else P[min(i + 1, n - 1)]
        f = np.array(b, float) - a
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        F.append(f)
        S.append(np.array([f[2], 0, -f[0]]))
    return F, S


def wall_band(m, pts, half, y0, mat, top=None):
    """continuous walls along pts (Riders, open line) at +-half, from y0 to the point heights,
    end caps; top: material for a top surface (else open, the road lies on it)"""
    pts = [np.asarray(p, float) for p in pts]
    F, S = frames(pts, closed=False)
    L = [p + s * half for p, s in zip(pts, S)]
    R = [p - s * half for p, s in zip(pts, S)]
    for i in range(len(pts) - 1):
        for E, flip in ((L, False), (R, True)):
            a, b = E[i], E[i + 1]
            q = [(a[0], y0, a[2]), (b[0], y0, b[2]), (b[0], b[1], b[2]), (a[0], a[1], a[2])]
            m.quad(*(q[::-1] if flip else q), mat)
        if top:
            m.quad(L[i], R[i], R[i + 1], L[i + 1], top)
    for k, (a, b) in enumerate(((L[0], R[0]), (L[-1], R[-1]))):
        q = [(a[0], y0, a[2]), (b[0], y0, b[2]), (b[0], b[1], b[2]), (a[0], a[1], a[2])]
        m.quad(*(q if k else q[::-1]), mat)


def terrain(P, parts, open_lines, solid, deco, drive, water_pts):
    """height field around the course -> solid ground, deco water, drivable water"""
    D = dense(P)
    _d, jj = nearest(D, P)
    Q = [D]
    Qp = [parts[jj]]
    Qroad = [parts[jj] == 0]                                  # sand bank only in part 1
    for pts, kind in open_lines:                              # kind: "road" (own ground) / "open" (water)
        S = dense(np.array(pts, float), 4.0, closed=False)
        Q.append(S)
        Qp.append(np.full(len(S), 1 if kind == "open" else 0))
        Qroad.append(np.full(len(S), kind == "road"))
    Q, Qp, Qroad = np.concatenate(Q), np.concatenate(Qp), np.concatenate(Qroad)
    lo = P[:, [0, 2]].min(0) - MARGIN
    hi = P[:, [0, 2]].max(0) + MARGIN
    X, Z = np.meshgrid(np.arange(lo[0], hi[0] + GRID, GRID), np.arange(lo[1], hi[1] + GRID, GRID))
    V = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], 1)
    d, j = nearest(V, Q)
    yq, part, road = Q[j, 1], Qp[j], Qroad[j]
    river = np.array([RIVER[int(p)] for p in part])
    dam = (j < len(D)) & (part == 2) & (yq > YW + 12)
    cen = P.mean(0)
    outward = ((V[:, 0] - Q[j, 0]) * (Q[j, 0] - cen[0]) + (V[:, 2] - Q[j, 2]) * (Q[j, 2] - cen[2])) > 0
    res = dam & (yq > CREST_Y - 3) & outward
    river = np.where(res, 170.0, river)
    top = np.maximum(yq, YW) + RIM + 25 * np.sin(V[:, 0] * 0.013) * np.cos(V[:, 2] * 0.011)
    bed = np.where((yq > YW + 12) & ~dam & road, yq - 4, YW - 22)
    bed = np.where(res, yq - 45, bed)
    bank = np.where(road & ~dam, yq - 3, bed)
    wl = np.where(res, yq - 8, YW)
    h = np.where(d < BANK, bank, np.where(d < BANK + 12, bank + (bed - bank) * (d - BANK) / 12, bed))
    t = np.clip((d - river) / WALL, 0, 1)
    t = t * t * (3 - 2 * t)
    h = np.where(d > river, bed + (top - bed) * t, h)
    h = np.where(d > river + WALL, top, h)
    H, WL, Dm = h.reshape(X.shape), wl.reshape(X.shape), d.reshape(X.shape)
    Wp = np.array(water_pts, float) if len(water_pts) else np.zeros((0, 3))
    nz, nx = X.shape

    def v(i, k):
        return (X[i, k], H[i, k], Z[i, k])
    for i in range(nz - 1):
        for k in range(nx - 1):
            if min(Dm[i, k], Dm[i + 1, k], Dm[i, k + 1], Dm[i + 1, k + 1]) > MARGIN - 20:
                continue
            for tri in ((v(i, k), v(i + 1, k), v(i + 1, k + 1)), (v(i, k), v(i + 1, k + 1), v(i, k + 1))):
                T = np.array(tri)
                n = np.cross(T[1] - T[0], T[2] - T[0])
                if n[1] < 0:
                    T = T[[0, 2, 1]]
                    n = -n
                ny = n[1] / (np.linalg.norm(n) + 1e-9)
                ym = T[:, 1].mean()
                mat = "bed" if ym < YW + 2 else ("grass" if ny > 0.8 and ym > YW + 40 else ("cliff" if ny < 0.8 else ("grass" if ym > YW + 40 else "bed")))
                shade = [int(np.clip(120 + 135 * (p[1] - (YW - 22)) / (RIM + 40), 110, 255)) for p in T]
                solid.tri(*T, mat, cols=[[s, s, s, 255] for s in shade])
            cs = ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))
            if any(H[a] < WL[a] - 1 for a in cs):
                c = [(X[a], WL[a], Z[a]) for a in cs]
                uv = [(p[0] / UVW, p[2] / UVW) for p in c]
                mid = np.mean(c, axis=0)
                drivable = len(Wp) and np.min(np.hypot(Wp[:, 0] - mid[0], Wp[:, 2] - mid[2])) < ROAD_HALF + GRID * 0.75
                (drive if drivable else deco).quad(c[0], c[3], c[2], c[1], "drive" if drivable else "water",
                                                   cols=[[230, 240, 255, 255]] * 4, uvs=[uv[0], uv[3], uv[2], uv[1]])
    return X, Z, H


def ground_at(X, Z, H, x, z):
    gx = (x - X[0, 0]) / (X[0, 1] - X[0, 0])
    gz = (z - Z[0, 0]) / (Z[1, 0] - Z[0, 0])
    i, k = int(np.clip(gz, 0, H.shape[0] - 2)), int(np.clip(gx, 0, H.shape[1] - 2))
    fz, fx = np.clip(gz - i, 0, 1), np.clip(gx - k, 0, 1)
    return float(H[i, k] * (1 - fx) * (1 - fz) + H[i, k + 1] * fx * (1 - fz) + H[i + 1, k] * (1 - fx) * fz + H[i + 1, k + 1] * fx * fz)


def needle(m, c, r, h, rng):
    k = 7
    ang = np.sort(rng.uniform(0, 2 * np.pi, k))
    rr = r * rng.uniform(0.75, 1.15, k)
    bot = [(c[0] + rr[i] * math.cos(ang[i]), YW - 22, c[2] + rr[i] * math.sin(ang[i])) for i in range(k)]
    top = [(c[0] + 0.45 * rr[i] * math.cos(ang[i]) + rng.uniform(-3, 3), h + rng.uniform(-8, 8), c[2] + 0.45 * rr[i] * math.sin(ang[i]) + rng.uniform(-3, 3)) for i in range(k)]
    for i in range(k):
        j = (i + 1) % k
        m.quad(bot[i], bot[j], top[j], top[i], "needle")
    cap = (sum(p[0] for p in top) / k, max(p[1] for p in top) + 4, sum(p[2] for p in top) / k)
    for i in range(k):
        m.tri(top[i], top[(i + 1) % k], cap, "grass")


def mesa(m, c, r, h, rng):
    """rock with a flat grassy top at height h (the special path lies on it)"""
    k = 11
    ang = np.linspace(0, 2 * np.pi, k, endpoint=False) + rng.uniform(0, 0.3)
    rb = r * rng.uniform(1.0, 1.15, k)
    bot = [(c[0] + rb[i] * 1.12 * math.cos(ang[i]), YW - 22, c[2] + rb[i] * 1.12 * math.sin(ang[i])) for i in range(k)]
    top = [(c[0] + rb[i] * math.cos(ang[i]), h, c[2] + rb[i] * math.sin(ang[i])) for i in range(k)]
    for i in range(k):
        j = (i + 1) % k
        m.quad(bot[i], bot[j], top[j], top[i], "needle")
        m.tri(top[i], top[j], (c[0], h, c[2]), "grass")


@rezept.schritt("build_moonlit.mark_flags", lambda a: DIR)
def mark_flags(names, bit):
    """sets flag bit on the baked triangles of these materials (1 = water floor, 2 = no collision)"""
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
    out, hit = [], 0
    for t in range(n):
        f = int(F[t])
        if mats[M[t]] in names:
            f |= bit
            hit += 1
        out.append((mats[M[t]], int(L[t]), f, tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3))))
    if hit:
        export_level.write_level(out, m["layers"], DIR, (), source=m.get("source", DIR), units=m.get("units", "heroes"))
    return hit


def main():
    # 1. course + continuous road (no road on the water / the path ride)
    spec = dt.TRACKS[NAME]
    spec["road_tex"] = ROAD_TEX
    spec["road_skip"] = road_skip
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts = course()
    water, ride, crest, desc = zones(P, parts)
    for i in water:                               # on the water: the course lies on the surface (spline dipped to 87)
        P[i][1] = YW + 0.5
        route["points"][i]["p"][1] = round(float((YW + 0.5) * SC + dt.LIFT), 2)
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(11)
    F, S = frames(P)
    plan = json.load(open(os.path.join(DIR, "bauplan.json"), encoding="utf-8"))
    pieces, placed = plan["pieces"], plan["placed"]
    Dd = np.arange(0, total_r, 5.0)
    R = np.array([es._route_at(corr, x) for x in Dd])

    def at(dd):
        return np.array(es._route_at(corr, dd % total_r))

    def frame(dd):
        p, q = at(dd), at(dd + 6)
        f = q - p
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        return p, f, np.array([f[2], 0, -f[0]])

    def course_d(q):
        return float(Dd[np.argmin(np.linalg.norm(R[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1))])

    def heading(f):
        return math.degrees(math.atan2(f[0], f[2]))

    # 2. shortcuts from the draft (level units -> Riders)
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, open_lines, roads = [], [], [], [], [], []
    fly_lines = []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            pts[:, 1] += 1.0
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
            open_lines.append((pts, "open"))
        elif sh["type"] == "fly":
            fly_lines.append((A, B))
            shortcuts.append({"type": "fly", "pts": [A.tolist(), B.tolist()], "half_width": 14})
            open_lines.append(([A, B], "open"))
        else:
            # Power road from main road to main road (no side walls of its own; the main road's
            # guard rail opens where it crosses the edge). Cut at the corridor edge, it ended short of
            # the main road with bare rock in between (user 2026-12-02)
            seg = dense(Sp, 2.0, closed=False)
            d0, d1 = course_d(seg[0]), course_d(seg[-1])
            pre = [at(d0 - x) for x in np.arange(30.0, 0.0, -2.0)]
            post = [at(d1 + x) for x in np.arange(2.0, 30.1, 2.0)]
            seg = np.vstack([pre, seg, post]) if pre and post else seg
            seg[:, 1] -= 0.05                       # a hair below the main road where both overlap
            roads.append(seg)
            # 10-ring boxes on the Power road (user 2026-12-02); item box variant = content
            # (Sewer56 ItemBoxAttribute: 0 Ring10, 1 Ring20, 2 Ring30, 3-5 Air30/50/100, 6 SpeedShoes,
            # 7 Magnet, 8 Invincibility, 9 Bomb, 10 BallAndChain, 11 Random, 12 Ring100, 13 AirMax)
            sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
            sF, sS = frames(seg, closed=False)
            for frac in (0.4, 0.6):
                i = int(np.searchsorted(sL, sL[-1] * frac))
                for o in (-9.0, 0.0, 9.0):
                    objects.append({"type": se.ITEM, "pos": (seg[i] + sS[i] * o + [0, ITEM_H, 0]).tolist(),
                                    "yaw": heading(sF[i]), "variant": 0})
            shortcuts.append({"type": "power", "pts": [seg[0].tolist(), seg[-1].tolist()], "half_width": 18})
            open_lines.append((seg, "road"))
            u = seg[-1] - seg[0]
            u[1] = 0
            u /= np.linalg.norm(u) + 1e-9
            side = np.array([u[2], 0, -u[0]])

    # 3. special path behind the "weit" trick ramp (user 2026-12-02): a REAL shortcut - the ramp
    #    stands where the road runs straight for ~150 and then bends; weaker jumps land on that
    #    straight, only the strongest one reaches the raised path ~125 on, which cuts across the
    #    bend and drops back to the road. As fast as a path ride: dash panels, air boxes, and the
    #    100-ring box at its end (variant 12, like the hidden boxes of the originals).
    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)
    busy_sc = [(course_d(np.array(sh["pts"][0])) - 25, course_d(np.array(sh["pts"][-1])) + 25) for sh in shortcuts]
    dam_from = course_d(P[water[0]]) - 20 if water else total_r
    best = None
    for dd in np.arange(40, total_r - 500, 10.0):
        k = int(np.argmin(np.linalg.norm(P - at(dd), axis=1)))
        if parts[k] not in (0, 1):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 201, 20)) > 5:   # level: the jumps were measured on flat road
            continue
        if max(turn(dd, dd + x) for x in range(20, 161, 20)) > 14:         # (nearly) straight where weak jumps land
            continue
        # the special path runs STRAIGHT on and rejoins where the course comes back onto its line
        # with about the same direction (user 2026-12-02: the merge after the bend was too tight
        # coming from above - "geradeaus durchfahren und hier auskommen")
        f0 = frame(dd)[1]
        A = at(dd) + f0 * DECK_FROM
        away = 0.0
        for d2 in np.arange(dd + 200, dd + 800, 5.0):
            if d2 + 40 > dam_from or any(not (d2 + 40 < x or dd - 40 > y) for x, y in busy_sc):
                break
            v = (at(d2) - A)
            v[1] = 0
            along = float(v @ f0)
            lat = float(np.linalg.norm(v - f0 * along))
            away = max(away, lat)
            if along > 60 and away > 45 and lat < 45 and turn(dd, d2) < 30:
                saved = (d2 - dd - DECK_FROM) - math.hypot(along, lat) * 1.03
                if saved < 260 and (best is None or lat < best[3]):     # the straightest merge
                    best = (dd, d2, saved, lat)
    deck = []
    if best is not None:
        dd, d2, saved = best[:3]
        p0, f0, s0 = frame(dd)
        ramps.append({"p": (p0 * SC).tolist(), "heading": round(heading(f0), 1), "type": "FF", "auto": True, "id": "weit"})
        A = at(dd + DECK_FROM) + [0, DECK_UP, 0]                          # 20 above the road where the jump lands
        A[0], A[2] = (p0 + f0 * DECK_FROM)[0], (p0 + f0 * DECK_FROM)[2]
        Bq, fB, _ = frame(d2)
        L = float(np.linalg.norm((Bq - A)[[0, 2]]))
        C1, C2 = A + f0 * L * 0.35, Bq - fB * L * 0.35                     # straight on, gentle merge along the road
        for t in np.linspace(0, 1, max(12, int(L / 6))):
            q = (1 - t) ** 3 * A + 3 * (1 - t) ** 2 * t * C1 + 3 * (1 - t) * t ** 2 * C2 + t ** 3 * Bq
            q[1] = (A[1] - DECK_UP) * (1 - t) + Bq[1] * t + DECK_UP               # stays 20 up all the way
            deck.append(q)
        deck = np.array(deck)
        full = deck
        shortcuts.append({"type": "trick", "pts": deck.tolist(), "half_width": 16})
        open_lines.append((deck, "open"))
        dF, dS = frames(deck, closed=False)
        n = len(deck)
        # objects along the FULL line; the path then ends right after the last dash panels on full
        # height (user 2026-12-02: riders below could hook on the merging end - "nach den Dashpads
        # abschneiden", the riders on top just drop down)
        # item boxes far apart: a second box collected right after the first one is lost (user test
        # 2026-12-02) -> the 100-ring box first, the air boxes only after two rows of dash panels
        for frac, kind in ((0.12, "ring100"), (0.25, "panel"), (0.4, "panel"), (0.55, "air"), (0.64, "panel")):
            i = int(frac * (n - 1))
            offs = (0.0,) if kind == "ring100" else (-9.0, 0.0, 9.0)
            for o in offs:
                q = deck[i] + dS[i] * o
                if kind == "panel":
                    objects.append({"type": se.PANEL, "pos": (q + [0, 0.2, 0]).tolist(), "yaw": heading(dF[i]), "par": [200.0, 0.0, 0.0]})
                else:              # item box variant (ItemBoxAttribute): 4 = Air50, 12 = Ring100
                    objects.append({"type": se.ITEM, "pos": (q + [0, ITEM_H, 0]).tolist(), "yaw": heading(dF[i]),
                                    "variant": 12 if kind == "ring100" else 4})
        # cut after the last dash panels, at the first point above the road below (half 30): the
        # riders on top drop onto the walkway, not onto its guard rail or into the water
        lowc = dense(np.array([at(x) for x in np.arange(dd + DECK_FROM + 80, d2 + 60, 4.0)]), 3.0, closed=False)
        cut = next((i + 1 for i in range(int(0.64 * (n - 1)) + 1, n)
                    if np.min(np.hypot(lowc[:, 0] - deck[i][0], lowc[:, 2] - deck[i][2])) <= ROAD_HALF - 4), n)
        deck = deck[:cut]
        shortcuts[-1]["pts"] = deck.tolist()
        open_lines[-1] = (deck, "open")
        print(f"Sonderweg: Rampe bei {dd:.0f}, Weg {len(deck)} von {len(full)} Punkten (endet nach den Dash-Panels), spart ~{saved:.0f}")
    # ramps edited in the Strecken-Editor keep their direction / place (same id)
    for old in json.load(open(os.path.join(DIR, "route.json"))).get("ramps", []):
        for r_ in ramps:
            if old.get("id") and old.get("id") == r_.get("id") and math.dist(old["p"], r_["p"]) < 40 * SC:
                r_["heading"], r_["p"] = old["heading"], old["p"]

    # 4. terrain, water, dam, needles, posts
    solid, deco, drive = Mesh(SOLID), Mesh(DECO), Mesh(DRIVE)
    water_pts = dense([P[max(0, water[0] - 1)]] + [P[i] for i in water] + [P[ride[0]]], 3.0, closed=False) if water else []
    X, Z, H = terrain(P, parts, open_lines, solid, deco, drive, water_pts)
    # dam: face under the path ride (stone, waterfall over it), crest walls, descent viaduct
    if ride and crest:
        face = [P[water[-1]] if water else P[ride[0]]] + [P[i] for i in ride] + [P[crest[0]]]
        face = [np.array([q[0], max(q[1], YW + 1) - 0.6, q[2]]) for q in face]
        # user 2026-12-02: "ein breiter animierter Wasserfall, darunter die Wand mit Wasser-Texturen"
        wall_band(solid, face, DAM_HALF, YW - 22, "dam", top="facewater")    # wall under the waterfall: water texture
        fF, fS = frames(face, closed=False)
        W = 2 * (DAM_HALF - 1)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.array(face), axis=0), axis=1))])
        top_v = cum[-1] / W
        for i in range(len(face) - 1):           # ONE wide sheet: the texture once across, repeating downwards
            a, b = face[i], face[i + 1]
            o0, o1 = -DAM_HALF + 1, DAM_HALF - 1
            c = [a + fS[i] * o0 + [0, 0.8, 0], a + fS[i] * o1 + [0, 0.8, 0], b + fS[i + 1] * o1 + [0, 0.8, 0], b + fS[i + 1] * o0 + [0, 0.8, 0]]
            va, vb = top_v - cum[i] / W, top_v - cum[i + 1] / W         # v grows downwards (0 at the crest)
            deco.quad(*c, "fall", cols=[[220, 235, 255, 255]] * 4, uvs=[(0, va), (1, va), (1, vb), (0, vb)])
        wall_band(solid, [np.array([P[i][0], P[i][1] - 0.6, P[i][2]]) for i in crest], DAM_HALF, YW - 22, "dam")
        cen = P.mean(0)
        for i in crest[:-1]:                     # spillway on the valley side of the crest
            a, b = P[i], P[i + 1]
            s = S[i]
            inner = 1.0 if ((cen - a)[0] * s[0] + (cen - a)[2] * s[2]) > 0 else -1.0
            p0, p1 = a + s * inner * (DAM_HALF + 1), b + S[i + 1] * inner * (DAM_HALF + 1)
            deco.quad((p1[0], YW, p1[2]), (p0[0], YW, p0[2]), (p0[0], a[1] - 2, p0[2]), (p1[0], b[1] - 2, p1[2]), "fall",
                      cols=[[220, 235, 255, 255]] * 4, uvs=[(0, 4), (1, 4), (1, 0), (0, 0)])
    if desc:
        wall_band(solid, [np.array([P[i][0], P[i][1] - 0.6, P[i][2]]) for i in [crest[-1]] + desc], VIADUCT_HALF, YW - 22, "dam")
    # power roads (own band, no side walls between the roads)
    if roads:
        for seg in roads:
            pF, pS = frames(seg, closed=False)
            Dm = dense(P, 2.0)
            on_main = lambda q: np.min(np.hypot(Dm[:, 0] - q[0], Dm[:, 2] - q[2])) < ROAD_HALF + 1.0
            prs = [[on_main(q + sv * 110 / SC), on_main(q - sv * 110 / SC)] for q, sv in zip(seg, pS)]
            band = dt.shortcut_band(seg, Dm, ROAD_HALF, SC, half=110, rail=dt.RAIL, rail_skip=prs)   # no step at the joins
            for T, U in zip(band["pos"], band["uv"]):
                solid.tri(*(T / SC), "planks", uvs=U)
    # special path deck (planks) + posts where it is off the main road
    if len(deck):
        band = dt.road_band(deck * SC, [0] * len(deck), closed=False, half=16 * SC, rail=0)
        for T, U in zip(band["pos"], band["uv"]):
            solid.tri(*(T / SC), "planks", uvs=U)
        dist = nearest(deck, dense(P, 3.0))[0]
        dF, dS = frames(deck, closed=False)
        for i in range(0, len(deck), 5):
            if dist[i] < ROAD_HALF + 20 or deck[i][1] < YW + 4:
                continue
            for o in (-13, 13):
                c = deck[i] + dS[i] * o
                wall_band(solid, [c - dF[i] * 1.5, c + dF[i] * 1.5], 1.5, YW - 22, "wood")
    # the big rock the walkway hairpin winds round (user 2026-12-02: tight drift bend), as large as
    # the road / special path allow
    if best is not None:
        dd, d2, _sv = best[:3]
        hp = np.array([at(x) for x in np.arange(dd + 100, d2 + 60, 4.0)])
        allp = dense(P, 4.0)
        lo_, hi_ = hp[:, [0, 2]].min(0), hp[:, [0, 2]].max(0)
        c, r = None, 0.0
        poly = np.concatenate([np.array([at(x) for x in np.arange(course_d(deck[0]), course_d(deck[-1]), 4.0)]), deck[::-1]])[:, [0, 2]]

        def inside(x, z):                                               # ray casting: inside bend + special path
            n_, ok = len(poly), False
            for k in range(n_):
                (x1, z1), (x2, z2) = poly[k], poly[(k + 1) % n_]
                if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
                    ok = not ok
            return ok
        for gx in np.arange(lo_[0], hi_[0], 3.0):                       # spot with the most room inside the bend
            for gz in np.arange(lo_[1], hi_[1], 3.0):
                if not inside(gx, gz):
                    continue
                cl = min(45.0, np.min(np.hypot(allp[:, 0] - gx, allp[:, 2] - gz)) - ROAD_HALF - 6)
                if cl > r:
                    c, r = np.array([gx, YW, gz]), cl
        if r > 6:
            # flat-topped rock: the special path runs over its top (user: "führt oben über den Felsen")
            dd_ = np.hypot(deck[:, 0] - c[0], deck[:, 2] - c[2])
            topy = float(deck[dd_ < r + 8][:, 1].min()) - 0.8 if (dd_ < r + 8).any() else YW + 60
            mesa(solid, c, r, topy, rng)
            print(f"Felsen im Haken: Radius {r:.0f}, Kuppe {topy:.0f}")
    # rock needles: clear of road, shortcuts and the special path
    keep_off = np.concatenate([dense(P, 4.0)] + [dense(np.array(s["pts"]), 4.0, closed=False) for s in shortcuts])
    n_needle = n_fall = n_post = 0
    for i in range(0, len(P), 3):
        if parts[i] not in (0, 1):
            continue
        for side in (-1, 1):
            if rng.random() < 0.45:
                continue
            r = rng.uniform(9, 17)
            off = rng.uniform(52, RIVER[int(parts[i])] - 18)
            c = P[i] + S[i] * side * off
            if np.min(np.hypot(keep_off[:, 0] - c[0], keep_off[:, 2] - c[2])) < ROAD_HALF + r * 1.15 + 8:
                continue
            needle(solid, c, r, YW + rng.uniform(55, 140), rng)
            n_needle += 1
    for k in [k for k in range(len(P)) if parts[k] == 0][5::14]:      # waterfalls on the walls of part 1
        for side in (-1, 1):
            c = P[k] + S[k] * side * (RIVER[0] + WALL * 0.35)
            if np.min(np.hypot(keep_off[:, 0] - c[0], keep_off[:, 2] - c[2])) < RIVER[0] + WALL * 0.3 - 5:
                continue
            topy = max(P[k][1], YW) + RIM + 5
            p0, p1 = c - F[k] * 45, c + F[k] * 45                      # wide (user: "nicht breit genug")
            p0o, p1o = p0 + S[k] * side * 6, p1 + S[k] * side * 6
            deco.quad((p0[0], YW, p0[2]), (p1[0], YW, p1[2]), (p1o[0], topy, p1o[2]), (p0o[0], topy, p0o[2]), "fall",
                      cols=[[220, 235, 255, 255]] * 4, uvs=[(0, 4), (1, 4), (1, 0), (0, 0)])
            n_fall += 1
            break
    for k in range(0, len(P), 3):                 # walkway posts (part 2), only where there is road
        if parts[k] == 1 and P[k][1] > YW + 3:
            for side in (-1, 1):
                c = P[k] + S[k] * side * 27
                wall_band(solid, [c - F[k] * 1.5, c + F[k] * 1.5], 1.5, YW - 22, "wood")
                n_post += 1
    # guard rails of the main road open where a Power road branches off / joins (user 2026-12-02:
    # "die Power Abkürzung ist noch immer durch die Leitplanke versperrt")
    if roads:
        Pl = np.array([q["p"] for q in route["points"]], float)
        Pl[:, 1] -= dt.LIFT
        # opening = exactly the stretch of the road edge that the Power road (31.4 wide) touches;
        # the entrance opening is closed again by ONE row of barrels (user 2026-12-02: "eine Reihe
        # dort wo die Leitplanke war" - before, the opening was longer than the row: open for all)
        # the main road is rebuilt from points every ~6 units here: rail openings follow the edge
        # that finely (with the course's ~23-unit points the opening was either too long - fall
        # down beside the barrels - or missing; user 2026-12-02)
        Pd = dense(P, 6.0)
        _dd, near_i = nearest(Pd, P)
        parts_d = parts[near_i]
        skip_d = road_skip(P * SC, parts)[near_i]
        Fd, Sd = frames(Pd)
        n = len(Pd)
        rs = [[False, False] for _ in range(n)]
        barrels = []
        for seg in roads:
            d_in, d_out = course_d(seg[0]) + 30, course_d(seg[-1]) - 30     # seg includes 30 on the main road
            near_in = lambda i: abs((course_d(Pd[i]) - d_in + total_r / 2) % total_r - total_r / 2) <                 abs((course_d(Pd[i]) - d_out + total_r / 2) % total_r - total_r / 2)
            for end, J in (("in", seg), ("out", seg)):
                for k, sgn in ((0, 1.0), (1, -1.0)):
                    idx = []
                    for i in range(n):
                        j = (i + 1) % n
                        # opens only if just outside it (both ends + middle) lies plank road
                        outs = [Pd[i] + Sd[i] * sgn * (ROAD_HALF + 3), Pd[j] + Sd[j] * sgn * (ROAD_HALF + 3),
                                (Pd[i] + Pd[j]) / 2 + (Sd[i] + Sd[j]) / 2 * sgn * (ROAD_HALF + 3)]
                        if all(np.min(np.hypot(J[:, 0] - e[0], J[:, 2] - e[2])) < 110 / SC - 1 for e in outs)                                 and near_in(i) == (end == "in"):
                            idx.append(i)
                    for i in idx:
                        rs[i][k] = True
                    if end == "in" and idx:
                        idx = sorted(idx, key=lambda i: course_d(Pd[i]))
                        j = (idx[-1] + 1) % n
                        edge = [Pd[i] + Sd[i] * sgn * (ROAD_HALF - 1.5) for i in idx] + [Pd[j] + Sd[j] * sgn * (ROAD_HALF - 1.5)]
                        barrels += list(dense(np.array(edge), 2.5, closed=False))
        for q in barrels:
            objects.append({"type": BARREL, "pos": (q + [0, 1.6, 0]).tolist(), "yaw": 0.0, "variant": 0, "par": [0.0, 1.0, 0.0], "src": 2})   # model centred: half its height up
        band = dt.road_band(Pd * SC, list(parts_d), skip=skip_d, rail_skip=rs)
        np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
        print("Leitplanke geöffnet auf", round(sum(a_ or b_ for a_, b_ in rs) * 6), "Einheiten,", len(barrels), "Fässer an der Einfahrt")
    for mesh, fn in ((solid, "gelaende.npz"), (deco, "wasser.npz"), (drive, "wasser_befahrbar.npz")):
        mesh.save(os.path.join(DIR, fn))
    pieces["gelaende"] = {"kind": "raw", "name": "Schlucht (Gelände, Damm, Stege, Felsnadeln)", "file": TRACK + "/gelaende.npz",
                          "textures": [TEX[k] for k in SOLID]}
    pieces["wasser"] = {"kind": "raw", "name": "Wasser und Wasserfälle", "file": TRACK + "/wasser.npz", "textures": [TEX[k] for k in DECO]}
    pieces["wasser_befahrbar"] = {"kind": "raw", "name": "Befahrbares Wasser vor dem Damm", "file": TRACK + "/wasser_befahrbar.npz",
                                  "textures": [TEX[k] for k in DRIVE]}
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "wasser", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    if drive.pos:
        placed.append({"piece": "wasser_befahrbar", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})

    # 5. fly ramp (type 0x11) on the main road, ring chain from its take-off into the air
    for A, B in fly_lines:
        dA = course_d(A)
        p, f, s = frame(dA)
        # 14 wide like Green Cave's fly ramp (user 2026-12-02: the 30-wide one took too much room)
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0})
        # like Splash Canyon's fly ramp (user test 2026-12-02: "die Fliegerampe startet den Flug
        # nicht"): the first rings hang STRAIGHT AHEAD of the ramp - 29 / 46 / 59 on, ~12 up,
        # pitch -10, par [170, 0.8] - only then does the chain swing towards the shortcut
        chain = [p + f * x + [0, h, 0] for x, h in ((29.0, 11.5), (46.0, 14.0), (60.0, 17.0))]
        P3 = chain[-1]
        L = float(np.linalg.norm((B - P3)[[0, 2]]))
        C1 = P3 + f * L * 0.35
        # user test 2026-12-02 ("ich komme unterhalb des drittletzten raus und falle herunter"): the hump
        # made the second half drop ~29 deg with rings up to 56 apart - the riders sank below the next
        # ring. Now: even spacing (~40 along the curve) and an even glide of at most 12 deg; the chain
        # ends higher above the landing if needed (the riders glide down from the last ring)
        tt = np.linspace(0, 1, 400)
        curve = np.array([(1 - t) ** 2 * P3 + 2 * (1 - t) * t * C1 + t * t * B for t in tt])
        cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve[:, [0, 2]], axis=0), axis=1))])
        n = max(3, int(round(cl[-1] / 40.0)))
        end_y = max(B[1] + 10, P3[1] - math.tan(math.radians(12)) * cl[-1])
        for k in range(1, n + 1):
            u = cl[-1] * k / n
            q = np.array([np.interp(u, cl, curve[:, c]) for c in range(3)])
            q[1] = P3[1] + (end_y - P3[1]) * (u / cl[-1]) + 4 * math.sin(math.pi * u / cl[-1])
            q[1] = max(q[1], ground_at(X, Z, H, q[0], q[2]) + 18)
            chain.append(q)
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1),
                            "par": [170.0, 0.8, 0.0]})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    # path ride up the dam face (the game's air-refill section)
    if ride and crest:
        rp = [P[water[-1]] if water else P[ride[0]]] + [P[i] for i in ride] + [P[crest[0]], P[crest[min(2, len(crest) - 1)]]]
        route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 14, "orient": "upright"}]
    plan["tint"] = {"color": "#3a5cc0", "amount": 0.42}
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    # 6. rings, item boxes, dash panels, type signs
    busy = [(course_d(np.array(r_["p"]) / SC) - 30, course_d(np.array(r_["p"]) / SC) + 40) for r_ in ramps]
    if ride:
        busy.append((course_d(P[water[0] if water else ride[0]]) - 10, course_d(P[crest[0]]) + 20))
    for sh in shortcuts:
        if sh["type"] == "trick":
            continue
        d1, d2 = course_d(np.array(sh["pts"][0])), course_d(np.array(sh["pts"][-1]))
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)
    for dd in np.arange(120, total_r - 80, 110.0):                       # user test 2026-12-02: more rings
        if not free(dd, dd + 30):
            continue
        for k in range(5):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(260, total_r - 80, 160.0):                       # user test 2026-12-02: more item boxes
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f)})
    for dd in np.arange(700, total_r - 80, 800.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})
    if route.get("objects_auto") is False:
        print("Objekte: von Hand bearbeitet, bleiben")
    else:
        route["objects"] = objects
    route["shortcuts"] = shortcuts
    route["rail_paths"] = rails
    route["rails"] = [{"points": [[round(v * SC, 2) for v in q] for q in r["pts"][::8]], "speed": r["speed"]} for r in rails]
    route["sky"] = "nacht"
    # flowing waterfalls: the texture scrolls 10 repeats in 300 frames (10 s) like Splash Canyon's
    # (export_seaside.uv_scroll_anim writes the chunks' material animation NGMA)
    route["uv_scroll"] = {"st02_water_03k": [0.0, -10.0]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + ("st02_water_00", "st02_water_03k"))
    nw = mark_flags(("st02_water_00f",), 1)
    nb = se.add_rail_bars(rails, SC, se.rail_style("holz", TEX["wood"]["url"], tile=3.0, along="v"))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(2, DIR, "nacht")
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Moonlit Canyon: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schiene, {nw} befahrbares Wasser, "
          f"Pfadfahrt {len(ride)} Punkte, Sonderweg {'ja' if len(deck) else 'NEIN'}, Rampen {[r_['type'] for r_ in ramps]}, "
          f"{n_needle} Felsnadeln, {n_fall} Wasserfälle, {n_post} Pfosten, Objekte {', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
