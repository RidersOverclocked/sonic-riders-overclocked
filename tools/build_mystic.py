"""Mystic Jungle (Cave region, third track): a night jungle with glowing plants (user concept
2026-12-02): Blätterdach (tree canopy) -> Sumpf (open swamp) -> Tempelruine.

    python tools/build_mystic.py

  * start at the foot of a giant tree, path ride up a spiral round its trunk into the canopy;
    canopy roads are branches (bark underside, leaf masses, Green Forest crowns), Kiki (SA2B robot
    monkey) sits in the crowns / hovers with its propeller;
  * Sumpf: an open, drivable swamp field (water floor, flag 1) with mud islands, stumps as
    obstacles, the Lost Jungle alligator (Heroes), frogs, lily pads, own snakes;
  * Tempelruine: stone road, two halls, broken pillars, snakes;
  * glowing mushrooms / flowers / lianas (not night-tinted), glowing animal eyes in the dark
    (own alpha texture, "leicht bedrohlich zum Schönen");
  * shortcuts per draft: speed = glowing liana (rail), fly = rings through a clearing, power =
    fallen trunk with rows of breakable boards (Green Cave 0x822 v1) + glowing grape clusters
    (0x822 v0) along the main road; air stations, air boxes, trick ramps; <= 520 objects.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402
import build_moonlit as bm  # noqa: E402
import design_tracks as dt  # noqa: E402
import export_seaside as es  # noqa: E402
import sunset_extras as se  # noqa: E402
from build_moonlit import Mesh, dense, frames, nearest, ground_at  # noqa: E402
from build_oasis import prism, box, emblem  # noqa: E402

NAME = "mystic_jungle"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
LJ = "_heroes/stg10/tex/"
TEX = {
    "grass": {"name": "n1_3009", "url": LJ + "n1_3009.png"},
    "soil": {"name": "n2_1017", "url": LJ + "n2_1017.png"},
    "rock": {"name": "n1_3008", "url": LJ + "n1_3008.png"},
    "stone": {"name": "n2_1025", "url": LJ + "n2_1025.png"},
    "brick": {"name": "n1_3010", "url": LJ + "n1_3010.png"},
    "brickmoss": {"name": "n1_3013", "url": LJ + "n1_3013.png"},
    "bark": {"name": "d_palma6", "url": LJ + "d_palma6.png"},
    "bark2": {"name": "d_treec6", "url": LJ + "d_treec6.png"},
    "swamp": {"name": "n2_1016", "url": LJ + "n2_1016.png"},          # drivable swamp water (flag 1)
    "planks": {"name": "n1_3011", "url": LJ + "n1_3011.png"},
}
GLOWTEX = {   # not night-tinted: they glow (vertex colours full)
    "mush": {"name": "gl_musha1", "url": TRACK + "/gl_musha1.png"},
    "mush2": {"name": "gl_mushb1", "url": TRACK + "/gl_mushb1.png"},
    "flower": {"name": "gl_wflow6", "url": TRACK + "/gl_wflow6.png"},
    "petal": {"name": "gl_pepeb1", "url": TRACK + "/gl_pepeb1.png"},
    "liana": {"name": "gl_nkai2", "url": TRACK + "/gl_nkai2.png"},
    "glowleaf": {"name": "gl_leafj1", "url": TRACK + "/gl_leafj1.png"},
    "eyes": {"name": "tx_augen", "url": TRACK + "/augen.png"},
    "eyes2": {"name": "tx_augen2", "url": TRACK + "/augen_rot.png"},
}
DECOTEX = {   # dark plants (tinted)
    "leaf": {"name": "d_leafb1", "url": LJ + "d_leafb1.png"},
    "leaf2": {"name": "d_leafg1", "url": LJ + "d_leafg1.png"},
    "leaf3": {"name": "d_leafj1", "url": LJ + "d_leafj1.png"},
    "bush": {"name": "d_busha1", "url": LJ + "d_busha1.png"},
    "ivy": {"name": "d_ivya1", "url": LJ + "d_ivya1.png"},
    "lily": {"name": "d_leaff1", "url": LJ + "d_leaff1.png"},
    "foliage": {"name": "n1_3002", "url": LJ + "n1_3002.png"},
    "python": {"name": "n1_3014", "url": LJ + "n1_3014.png"},         # snake skin (golden scales)
    "greensnake": {"name": "d_utubo1", "url": LJ + "d_utubo1.png"},   # snake skin (green)
}
ALL = {**TEX, **GLOWTEX, **DECOTEX}
ROAD_TEX = [TEX["bark2"], TEX["soil"], TEX["stone"]]
SOLID = list(TEX)
DECO = list(DECOTEX) + list(GLOWTEX)

ROAD_HALF = dt.ROAD_W / 2 / SC
HIGH = 135.0                      # road points above this are canopy branches (no terrain up to them)
FLOOR = 96.0                      # forest floor under the canopy
HALL_HALF, HALL_H = 40.0, 44.0
GRID = 20.0
MARGIN = 220.0
ITEM_H = 0.0
GRAPE, BOARD = 0x822, 0x822       # Green Cave breakables: v0 glowing grape cluster, v1 arrow board 13 x 5
PIT = 0x82A
DIM = [92, 100, 112, 255]                      # night: dark vertex colour (user: darker)


def glow_textures():
    """brightened, more saturated copies of the glowing plant textures (user 2026-12-02: brighter);
    the glowing leaf turned cyan-green. Derived from game pixels: recorded in abgeleitet.json, so a recipe
    carries the step, not the picture"""
    import abgeleitet
    schritte = []
    for src, dst, tint in (("d_musha1", "musha1", None), ("d_mushb1", "mushb1", None), ("d_wflow6", "wflow6", None),
                           ("d_pepeb1", "pepeb1", None), ("d_nkai2", "nkai2", (0.45, 1.0, 0.85)), ("d_leafj1", "leafj1", (0.4, 1.0, 0.8))):
        st = {"pfad": "gl_" + dst + ".png", "art": "glow", "quelle": LJ + src + ".png", "param": {"tint": tint} if tint else {}}
        abgeleitet.erzeugen(st, DIR)
        schritte.append(st)
    abgeleitet.merken(DIR, schritte)


def eye_textures():
    """own glowing eye pair textures (64 x 32, alpha): yellow-green and red-orange, slit pupils"""
    for fn, col in (("augen.png", (215, 255, 80)), ("augen_rot.png", (255, 120, 40))):
        yy, xx = np.mgrid[0:32, 0:64].astype(np.float32)
        img = np.zeros((32, 64, 4), np.float32)
        for cx in (17.0, 47.0):
            e = ((xx - cx) / 9.0) ** 2 + ((yy - 16) / 5.5) ** 2
            glow = np.clip(1.6 - np.sqrt(((xx - cx) / 16.0) ** 2 + ((yy - 16) / 13.0) ** 2), 0, 1) ** 2
            inside = e < 1
            a = np.maximum(img[..., 3] / 255, np.where(inside, 1.0, glow * 0.8))
            rgb = np.where(inside[..., None], np.array(col) * (1.0 - 0.35 * e[..., None]), np.array(col) * 0.8)
            pupil = inside & (np.abs(xx - cx) < 1.4 + 0.6 * (1 - np.abs(yy - 16) / 5.5))
            rgb = np.where(pupil[..., None], 0, rgb)
            img[..., :3] = np.where((a > img[..., 3] / 255)[..., None], rgb, img[..., :3])
            img[..., 3] = a * 255
        Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(DIR, fn))


def course():
    route = json.load(open(os.path.join(DIR, "route.json")))
    P = np.array([q["p"] for q in route["points"]], float)
    P[:, 1] -= dt.LIFT
    P /= SC
    spec = dt.TRACKS[NAME]
    f = 1.0
    for _ in range(4):
        C = dt.expand(dt.scaled(spec["pts"], f))
        Q, parts = dt.closed_spline(C, dt.STEP)
        f_used = f
        f *= spec.get("lap", dt.LAP_TARGET) / (len(Q) * dt.STEP / SC)
    return route, P, np.array(parts[:len(P)]), f_used


def road_skip(Plevel, parts):
    return np.zeros(len(Plevel), bool)


def noise(x, z):
    return 0.5 + 0.25 * np.sin(x * 0.019 + 0.7) * np.cos(z * 0.023) + 0.25 * np.sin(x * 0.047 - z * 0.031)


def runs_of(idx):
    """sorted index list -> contiguous runs"""
    runs, cur = [], []
    for i in idx:
        if cur and i != cur[-1] + 1:
            runs.append(cur)
            cur = []
        cur.append(i)
    if cur:
        runs.append(cur)
    return runs


def main():
    spec = dt.TRACKS[NAME]
    spec["road_tex"] = ROAD_TEX
    spec["road_skip"] = road_skip
    dt.write_track(NAME, spec, fresh=False)
    eye_textures()
    glow_textures()
    route, P, parts, f_used = course()
    n = len(P)
    for o in route.get("open", []):               # swamp: collision corridor as wide as the field
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(4)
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

    def course_d(q, near_y=None):
        d = np.linalg.norm(R[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1)
        if near_y is not None:
            d = d + np.abs(R[:, 1] - near_y) * 3
        return float(Dd[np.argmin(d)])

    def heading(f):
        return math.degrees(math.atan2(f[0], f[2]))

    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)

    # zones: spiral (helix round the giant trunk), canopy (high), swamp field, ruin
    hx = next(w for w in spec["pts"] if "helix" in w)
    cx_, cz_, rad_, _turns, _rise = hx["helix"]
    sp_c = np.array([cx_ * f_used, 0.0, cz_ * f_used])
    sp_r = rad_ * f_used
    spiral = [i for i in range(n // 3) if math.hypot(P[i][0] - sp_c[0], P[i][2] - sp_c[2]) < sp_r * 1.25 and parts[i] == 0]
    spiral = list(range(spiral[0], spiral[-1] + 1)) if spiral else []
    # path ride: the BUILT spiral is wider than the sketch radius (90 instead of 65 after scaling and
    # smoothing), the test above only caught its last 5 points at the top - the trigger sat at the exit,
    # not at the foot of the trunk (user 2026-12-05). The ride uses the points on the real radius.
    dist0 = [math.hypot(P[i][0] - sp_c[0], P[i][2] - sp_c[2]) for i in range(n // 3)]
    near0 = sorted(d for d in dist0 if d < sp_r * 2)
    r_eff = near0[len(near0) // 2] if near0 else sp_r
    ride_sp = [i for i in range(n // 3) if abs(dist0[i] - r_eff) < r_eff * 0.15 and parts[i] == 0]
    ride_sp = list(range(ride_sp[0], ride_sp[-1] + 1)) if ride_sp else spiral
    high = [i for i in range(n) if P[i][1] > HIGH or i in spiral]
    low = [i for i in range(n) if i not in high]
    opens = route.get("open", [])
    forks = [np.array(fk["pts"], float) / SC for fk in route.get("forks", [])]
    ruin = [i for i in range(n) if parts[i] == 2]
    print(f"Spirale {len(spiral)} Punkte (Radius {sp_r:.0f}), Kronendach {len(high)} Punkte, Ruine {len(ruin)} Punkte")

    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn"]
    solid, deco = Mesh([ALL[k]["name"] for k in SOLID]), Mesh([ALL[k]["name"] for k in DECO])
    T_ = lambda k: ALL[k]["name"]                       # noqa: E731

    # 1. shortcuts: speed = glowing liana rails, fly = ring chains, power = fallen trunks
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, carve, roads, fly_chains = [], [], [], [], [], [], []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            k = np.arange(len(pts))
            w = np.minimum(np.clip(k / 15, 0, 1), np.clip((len(pts) - 1 - k) / 15, 0, 1))
            pts[:, 1] = pts[:, 1] + 1.0 + 8.0 * w
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
            carve.append((pts, 10.0, -5.0))
        elif sh["type"] == "fly":
            p, f, _s = frame(course_d(A, A[1]))
            chain = [p + f * x + [0, hh, 0] for x, hh in se.fly_start_rings()]   # measured flight path (flugbahn.json)
            P3 = chain[-1]
            line = dense(np.vstack([[P3], Sp[len(Sp) // 6:]]), 2.0, closed=False)
            line[:, 1] = np.interp(np.arange(len(line)), [0, len(line) - 1], [P3[1], B[1] + 8]) + 8 * np.sin(np.linspace(0, math.pi, len(line)))
            cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
            nn = max(3, int(round(cl[-1] / 45.0)))
            for kk in range(1, nn + 1):
                chain.append(np.array([np.interp(cl[-1] * kk / nn, cl, line[:, c]) for c in range(3)]))
            fly_chains.append((p, f, chain))
            carve.append((dense(np.array(chain), 4.0, closed=False), 26.0, -16.0))
            shortcuts.append({"type": "fly", "pts": [A.tolist(), B.tolist()], "half_width": 14})
        else:
            seg = dense(Sp, 2.0, closed=False)
            d0, d1 = course_d(seg[0], seg[0][1]), course_d(seg[-1], seg[-1][1])
            pre = [at(d0 - x) for x in np.arange(24.0, 0.0, -2.0)]
            post = [at(d1 + x) for x in np.arange(2.0, 24.1, 2.0)]
            seg = np.vstack([pre, seg, post])
            seg[:, 1] -= 0.05
            roads.append(seg)
            shortcuts.append({"type": "power", "pts": seg[::4].tolist(), "half_width": 16})

    # 2. busy stretches, trick ramps (not on the spiral / swamp / shortcuts / forks)
    sp_d = (course_d(P[spiral[0]], P[spiral[0]][1]) - 30, course_d(P[spiral[-1]], P[spiral[-1]][1]) + 40) if spiral else (0, 0)
    busy_sc = [(course_d(np.array(sh["pts"][0]), sh["pts"][0][1]) - 25, course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1]) + 25) for sh in shortcuts]
    busy_sc += [(course_d(fk[0], fk[0][1]) - 30, course_d(fk[-1], fk[-1][1]) + 30) for fk in forks]
    busy_sc += [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    busy_sc.append(sp_d)
    busy_sc.append((0, 80))
    trick_at = []
    for dd in np.arange(100.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 450 for x in trick_at):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 9:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 16:
            continue
        trick_at.append(dd)
        if len(trick_at) >= 4:
            break
    for k, dd in enumerate(trick_at):
        pr, fr, _ = frame(dd)
        ramps.append({"p": (pr * SC).tolist(), "heading": round(heading(fr), 1), "type": "FF" if k % 2 == 0 else "BF",
                      "auto": True, "id": "trick%d" % k})
    print(f"Trickrampen: {len(trick_at)} bei {[round(x) for x in trick_at]}")

    # 3. terrain: forest floor shaped by the LOW roads only; canopy branches float above it
    Dm_all = dense(P, 4.0)
    _d, jd_all = nearest(Dm_all, P)
    lowmask = np.isin(jd_all, low)
    Dm, jd = Dm_all[lowmask], jd_all[lowmask]
    Dh = Dm_all[~lowmask]
    hw = np.full(len(Dm), ROAD_HALF + 4)
    for o in opens:
        half = np.array(o["half"]) / SC
        for q, j in enumerate(jd):
            if o["ia"] <= j <= o["ib"]:
                hw[q] = max(hw[q], half[j - o["ia"]] + 4)
    cons, chalf, cpart = [Dm], [hw], [parts[jd]]
    for fk in forks:
        Fd = dense(fk, 4.0, closed=False)
        if Fd[:, 1].mean() < HIGH:
            cons.append(Fd)
            chalf.append(np.full(len(Fd), ROAD_HALF + 4))
            cpart.append(np.full(len(Fd), 2))
    for seg in roads:
        if seg[:, 1].mean() < HIGH:
            cons.append(seg)
            chalf.append(np.full(len(seg), 110 / SC + 2))
            cpart.append(np.full(len(seg), 2))
    Q, Qh, Qpart = np.concatenate(cons), np.concatenate(chalf), np.concatenate(cpart)
    allc = Dm_all[:, [0, 2]]
    lo, hi = allc.min(0) - MARGIN, allc.max(0) + MARGIN
    X, Z = np.meshgrid(np.arange(lo[0], hi[0] + GRID, GRID), np.arange(lo[1], hi[1] + GRID, GRID))
    V = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], 1)
    d, j = nearest(V, Q)
    yq, half, part = Q[j, 1], Qh[j], Qpart[j]
    slope = np.where(part == 1, 30.0, 45.0)
    t = np.clip((d - half) / slope, 0, 1)
    t = t * t * (3 - 2 * t)
    rise = np.where(part == 1, 14 + 12 * noise(V[:, 0], V[:, 2]), 40 + 45 * noise(V[:, 0], V[:, 2]))
    h = yq - 0.4 + rise * t
    # under the canopy: the floor stays well below the branches
    if len(Dh):
        dh, jh = nearest(V, Dh)
        cap = Dh[jh, 1] - 34 + np.clip(dh - ROAD_HALF - 20, 0, None) * 0.8
        h = np.minimum(h, np.maximum(cap, FLOOR - 20))
    # swamp: mud islands as obstacles in the open field (stumps on them collide)
    islands = []
    for o in opens:
        for _ in range(400):
            if len(islands) >= 7:
                break
            jj = int(rng.integers(o["ia"] + 1, o["ib"]))
            hwj = o["half"][jj - o["ia"]] / SC
            r = float(rng.uniform(9, 15))
            c = P[jj] + S[jj] * rng.uniform(-hwj + r + 6, hwj - r - 6)
            dmin = np.min(np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2]))
            if dmin < r + 9 or any(math.hypot(c[0] - q[0][0], c[2] - q[0][2]) < q[1] + r + 18 for q in islands):
                continue
            c[1] = P[jj][1]
            islands.append((c, r))
    for c, r in islands:
        do = np.hypot(V[:, 0] - c[0], V[:, 2] - c[2])
        u = np.clip(1 - do / r, 0, 1)
        h = np.where(do < r, np.maximum(h, c[1] - 0.4 + 4.5 * np.minimum(1, u * 2.2)), h)
    for pts, hc, dy in carve:
        dc, jc = nearest(V, np.asarray(pts))
        cut = np.asarray(pts)[jc, 1] + dy
        off_road = d > half + 3
        h = np.where(off_road & (dc < hc), np.minimum(h, cut), np.where(off_road & (dc < hc + 15), np.minimum(h, cut + (dc - hc) * 2.5), h))
    in_swamp = (part == 1) & (d < half) & (h < yq + 0.5)
    mat = np.where(in_swamp, 3, np.where(t > 0.25, 2, np.where(part == 2, 4, 1)))
    H, M_ = h.reshape(X.shape), mat.reshape(X.shape)
    Dmin = nearest(V, Dm_all)[0].reshape(X.shape)                 # floor also below the canopy
    SWAMP = in_swamp.reshape(X.shape)
    tmat = {1: "grass", 2: "soil", 3: "swamp", 4: "brickmoss"}
    nz, nx = X.shape
    for i in range(nz - 1):
        for k in range(nx - 1):
            cs = ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))
            if min(Dmin[c] for c in cs) > MARGIN - 20:
                continue
            cell_m = [int(M_[c]) for c in cs]
            name = T_(tmat[max(set(cell_m), key=cell_m.count)])
            v = lambda c: (X[c], H[c], Z[c])                     # noqa: E731
            for tri in ((cs[0], cs[1], cs[2]), (cs[0], cs[2], cs[3])):
                Tt = np.array([v(c) for c in tri])
                nrm = np.cross(Tt[1] - Tt[0], Tt[2] - Tt[0])
                if nrm[1] < 0:
                    Tt = Tt[[0, 2, 1]]
                ny = abs(nrm[1]) / (np.linalg.norm(nrm) + 1e-9)
                if name == T_("swamp"):
                    cols = [[70, 105, 100, 255]] * 3
                else:
                    shade = [int(np.clip(118 * (0.55 + 0.45 * ny ** 2), 50, 255)) for _p in Tt]
                    cols = [[s_, s_, s_, 255] for s_ in shade]
                uvs = Tt[:, [0, 2]] / (30.0 if name == T_("swamp") else 40.0)
                solid.tri(*Tt, name, cols=cols, uvs=uvs)

    # helpers
    keep_p = np.concatenate([dense(P, 3.0)] + [dense(f_, 3.0, closed=False) for f_ in forks]
                            + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts])

    def free_spot(c, r, ylevel=None):
        dd_ = np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])
        if ylevel is not None:                                   # only roads near this height count
            dd_ = np.where(np.abs(keep_p[:, 1] - ylevel) < 30, dd_, 1e9)
        return np.min(dd_) > r

    def gnd(c):
        return ground_at(X, Z, H, c[0], c[2])

    def in_grid(c):
        gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
        return 0 <= gi < nz and 0 <= gk < nx

    def tube(mesh, pts, rad, mat, k=6, cols=None, uv_len=8.0, taper=None):
        pts = np.asarray(pts, float)
        tF, tS = frames(pts, closed=False)
        up = np.cross(tS, tF)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        rr = [rad * (taper(i / max(1, len(pts) - 1)) if taper else 1.0) for i in range(len(pts))]
        ring = lambda i, a: pts[i] + (tS[i] * math.cos(2 * math.pi * a / k) + up[i] * math.sin(2 * math.pi * a / k)) * rr[i]   # noqa: E731
        for i in range(len(pts) - 1):
            for a in range(k):
                mesh.quad(ring(i, a), ring(i + 1, a), ring(i + 1, a + 1), ring(i, a + 1), mat, cols=cols,
                          uvs=[(cum[i] / uv_len, a / k), (cum[i + 1] / uv_len, a / k), (cum[i + 1] / uv_len, (a + 1) / k), (cum[i] / uv_len, (a + 1) / k)])

    def blob(mesh, c, rx, ry, rz, mat, cols=None, seg=8, rings=4):
        """low-poly ellipsoid (leaf crown / leaf mass), slightly irregular"""
        jit = rng.uniform(0.85, 1.15, (rings + 1, seg))
        def v(r_, s_):
            th = math.pi * r_ / rings
            ph = 2 * math.pi * s_ / seg
            j_ = jit[r_, s_ % seg] if 0 < r_ < rings else 1.0
            return c + np.array([rx * math.sin(th) * math.cos(ph) * j_, -ry * math.cos(th), rz * math.sin(th) * math.sin(ph) * j_])
        for r_ in range(rings):
            for s_ in range(seg):
                a, b, cc, dd = v(r_, s_), v(r_, s_ + 1), v(r_ + 1, s_ + 1), v(r_ + 1, s_)
                uv = [(s_ / seg * 3, r_ / rings * 2), ((s_ + 1) / seg * 3, r_ / rings * 2), ((s_ + 1) / seg * 3, (r_ + 1) / rings * 2), (s_ / seg * 3, (r_ + 1) / rings * 2)]
                mesh.quad(a, dd, cc, b, mat, cols=cols, uvs=[uv[0], uv[3], uv[2], uv[1]])

    def own_tree(c, hgt, r, crown_y=None):
        """jungle giant: bark trunk, leaf crown, hanging (sometimes glowing) lianas"""
        prism(solid, c, r, hgt, T_("bark"), T_("bark"), k=9, y0=c[1] - 4)
        cy = c[1] + (crown_y if crown_y is not None else hgt)
        R_ = r * float(rng.uniform(3.2, 4.4))
        blob(deco, np.array([c[0], cy, c[2]]), R_, R_ * 0.62, R_, T_("foliage"), cols=[DIM] * 4)
        for _k in range(3):
            off = np.array([rng.uniform(-1, 1) * R_ * 0.7, rng.uniform(-0.2, 0.45) * R_, rng.uniform(-1, 1) * R_ * 0.7])
            blob(deco, np.array([c[0], cy, c[2]]) + off, R_ * 0.6, R_ * 0.45, R_ * 0.6, T_("foliage"), cols=[DIM] * 4, seg=6, rings=3)
        for _k in range(3):
            a = float(rng.uniform(0, 2 * math.pi))
            top_ = np.array([c[0] + math.cos(a) * R_ * 0.7, cy - R_ * 0.3, c[2] + math.sin(a) * R_ * 0.7])
            ln = float(rng.uniform(15, 45))
            glow = rng.random() < 0.4
            tube(deco, [top_ + [0, -y, 0] + [math.sin(y * 0.2) * 0.8, 0, 0] for y in np.arange(0, ln, 5)], 0.45,
                 T_("liana") if glow else T_("ivy"), k=3, cols=[[140, 255, 210, 255]] * 4 if glow else [DIM] * 4, uv_len=5)

    # library models (centred on their bbox, standing on c)
    def lib_place(archive, idx, c, size, yaw, texmap, game, axis=1, sink=0.0):
        meta = json.load(open(os.path.join(bk.LIB, archive + ".json")))["models"][idx]
        b = meta["bbox"]
        ext = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
        sc_ = size * SC / max(ext[axis] if axis is not None else max(ext), 1e-6)
        mx, mz = (b[0] + b[3]) / 2 * sc_, (b[2] + b[5]) / 2 * sc_
        cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        off = np.array([cy * mx + sy * mz, 0, -sy * mx + cy * mz])
        pid = "lib_%s_%d" % (archive.split("/")[-1], idx)
        pieces[pid] = {"kind": "model", "name": "%s %d" % (archive, idx), "archive": archive, "index": idx,
                       "texmap": texmap, "game": game}
        placed.append({"piece": pid, "pos": [float(c[0] * SC - off[0]), float((c[1] - sink) * SC - b[1] * sc_), float(c[2] * SC - off[2])],
                       "yaw": float(yaw), "pitch": 0, "roll": 0, "scale": round(float(sc_), 5), "nocoll": True})
    GF, SA, HE = "_sa2b/models/stg03D", "_sa2b/texmap.json", "_heroes/texmap.json"
    kiki_map = os.path.join(TRACK, "texmap_kiki.json")
    json.dump({"objtex_stg28#0": "_sa2b/textures/e_sarutex/saru_all.png", "objtex_stg28#1": "_sa2b/textures/e_sarutex/saru_body.png",
               "objtex_stg28#2": "_sa2b/textures/e_sarutex/saru_eye.png"}, open(os.path.join(bk.LIB, kiki_map), "w"), indent=1)

    # 4. canopy: branches under the high roads, the giant trunk in the spiral, supports, leaf masses
    n_branch = 0
    for run in runs_of(high):
        ext_ = [max(0, run[0] - 1)] + run + [min(n - 1, run[-1] + 1)]
        pts = dense(P[ext_], 3.0, closed=False)
        bF, bS = frames(pts, closed=False)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        prof = [(math.cos(a), math.sin(a)) for a in np.linspace(0, math.pi, 7)]
        for i in range(len(pts) - 1):
            if pts[i][1] < HIGH - 25 and pts[i + 1][1] < HIGH - 25:
                continue
            for a in range(len(prof) - 1):
                def pv(ii, aa):
                    cxs, sny = prof[aa]
                    return pts[ii] + bS[ii] * cxs * (ROAD_HALF + 1.5) + np.array([0, -0.6 - sny * 13.0, 0])
                solid.quad(pv(i, a), pv(i + 1, a), pv(i + 1, a + 1), pv(i, a + 1), T_("bark"),
                           cols=[DIM] * 4, uvs=[(cum[i] / 20, a / 3), (cum[i + 1] / 20, a / 3), (cum[i + 1] / 20, (a + 1) / 3), (cum[i] / 20, (a + 1) / 3)])
            n_branch += 1
        # leaf masses and twigs beside the branch (deco), supports down to the floor
        for i in range(2, len(pts) - 2, 6):
            for sgn in (1, -1):
                if rng.random() < 0.35:
                    continue
                rr_ = float(rng.uniform(6, 12))
                c = pts[i] + bS[i] * sgn * (ROAD_HALF + rr_ * 0.8) + [0, rng.uniform(-8, 2), 0]
                if not free_spot(c, ROAD_HALF + 2, c[1]):
                    continue
                blob(deco, c, rr_, rr_ * 0.7, rr_, T_("foliage"), cols=[DIM] * 4, seg=6, rings=3)
                if rng.random() < 0.5:                             # big leaves sticking out of it
                    kind = rng.choice(["leaf", "leaf2", "leaf3"])
                    q_ = c + bS[i] * sgn * rr_ * 0.6
                    sz = float(rng.uniform(6, 10))
                    deco.quad(q_ - bF[i] * sz / 2, q_ + bF[i] * sz / 2, q_ + bF[i] * sz / 2 + bS[i] * sgn * sz + [0, sz * 0.4, 0],
                              q_ - bF[i] * sz / 2 + bS[i] * sgn * sz + [0, sz * 0.4, 0], T_(kind), cols=[DIM] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        for i in range(8, len(pts) - 8, 45):
            c = pts[i] + bS[i] * rng.choice([-1, 1]) * rng.uniform(0, ROAD_HALF * 0.4)
            g = gnd(c)
            if c[1] - g < 20 or not free_spot(c, 14, g + 10):
                continue
            prism(solid, np.array([c[0], g, c[2]]), float(rng.uniform(7, 10)), c[1] - g - 6, T_("bark"), T_("bark"), k=9, y0=g - 4)
    # giant trunk inside the spiral + crown above
    if spiral:
        top = max(P[i][1] for i in spiral)
        g = gnd(sp_c)
        tr = sp_r - ROAD_HALF - 4
        c = np.array([sp_c[0], g, sp_c[2]])
        kk = 18
        ang = np.linspace(0, 2 * math.pi, kk + 1)
        for y0, y1 in ((g - 4, (g + top) / 2), ((g + top) / 2, top + 45)):
            for a in range(kk):
                p0 = c + [tr * math.cos(ang[a]), 0, tr * math.sin(ang[a])]
                p1 = c + [tr * math.cos(ang[a + 1]), 0, tr * math.sin(ang[a + 1])]
                solid.quad((p0[0], y0, p0[2]), (p1[0], y0, p1[2]), (p1[0], y1, p1[2]), (p0[0], y1, p0[2]), T_("bark"),
                           cols=[DIM] * 4, uvs=[(a / kk * 6, (y1 - y0) / 25), ((a + 1) / kk * 6, (y1 - y0) / 25), ((a + 1) / kk * 6, 0), (a / kk * 6, 0)])
        cc_ = np.array([c[0], top + 70, c[2]])
        blob(deco, cc_, sp_r * 1.5, 30, sp_r * 1.5, T_("foliage"), cols=[DIM] * 4, seg=10, rings=5)
        for a in np.linspace(0, 2 * math.pi, 5, endpoint=False):
            blob(deco, cc_ + [math.cos(a) * sp_r * 1.1, -18, math.sin(a) * sp_r * 1.1], sp_r * 0.6, 18, sp_r * 0.6, T_("foliage"), cols=[DIM] * 4, seg=6, rings=3)
        # glowing liana down the trunk
        for a0 in (0.5, 2.6, 4.4):
            pts = [c + [(tr + 0.6) * math.cos(a0 + 0.02 * y), y - g, (tr + 0.6) * math.sin(a0 + 0.02 * y)] for y in np.arange(g, top + 40, 6)]
            pts = [np.array([q[0], g + q[1], q[2]]) for q in pts]
            tube(deco, pts, 0.7, T_("liana"), k=4, cols=[[140, 255, 210, 255]] * 4)

    # 5. temple ruin: stone halls over two stretches, broken pillars, gates
    others = np.concatenate([dense(f_, 3.0, closed=False) for f_ in forks] + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts] + [np.zeros((0, 3))])
    halls = []
    if len(ruin) > 30:
        L_ = max(8, len(ruin) // 6)
        for start in (ruin[3], ruin[len(ruin) // 2 + 2]):
            halls.append(list(range(start, min(start + L_, ruin[-1]))))
    n_pillar = 0
    for run in halls:
        pts = dense(P[run], 4.0, closed=False)
        near_run = set(range(run[0] - 3, run[-1] + 4))
        other_main = dense(P, 3.0)[np.array([j not in near_run for j in nearest(dense(P, 3.0), P)[1]])]
        hF, hS = frames(pts, closed=False)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        idx_ = np.arange(len(pts))

        def folds(q, i):
            dd2 = np.hypot(pts[:, 0] - q[0], pts[:, 2] - q[2])
            if ((dd2 < HALL_HALF - 1) & (np.abs(idx_ - i) > HALL_HALF / 4 + 3)).any():
                return True
            if len(other_main) and np.min(np.hypot(other_main[:, 0] - q[0], other_main[:, 2] - q[2])) < ROAD_HALF + 6:
                return True                                       # another leg of the zigzag runs here
            return bool(len(others)) and np.min(np.hypot(others[:, 0] - q[0], others[:, 2] - q[2])) < 20
        for i in range(len(pts) - 1):
            for sgn in (1, -1):
                a, b = pts[i] + hS[i] * sgn * HALL_HALF, pts[i + 1] + hS[i + 1] * sgn * HALL_HALF
                if folds((a + b) / 2 + (hS[i] + hS[i + 1]) / 2 * sgn * 3, i) or folds((a + b) / 2, i):
                    continue
                for y0, y1, m in ((-1, 10, T_("brickmoss")), (10, HALL_H, T_("brick"))):
                    q = [(a[0], a[1] + y0, a[2]), (b[0], b[1] + y0, b[2]), (b[0], b[1] + y1, b[2]), (a[0], a[1] + y1, a[2])]
                    solid.quad(*(q if sgn > 0 else q[::-1]), m, cols=[DIM] * 4,
                               uvs=[(cum[i] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, 0), (cum[i] / 20, 0)])
            if i % 3 != 1:                                        # broken roof: beams with gaps (moon light)
                L1, R1 = pts[i] + hS[i] * HALL_HALF, pts[i] - hS[i] * HALL_HALF
                L2, R2 = pts[i + 1] + hS[i + 1] * HALL_HALF, pts[i + 1] - hS[i + 1] * HALL_HALF
                solid.quad(*[(p_[0], p_[1] + HALL_H, p_[2]) for p_ in (L1, L2, R2, R1)], T_("stone"), cols=[DIM] * 4)
        for i in range(2, len(pts) - 2, 5):                     # columns inside, ivy down the walls
            for sgn in (1, -1):
                w = pts[i] + hS[i] * sgn * (HALL_HALF - 4)
                if folds(w + hS[i] * sgn * 4, i) or not free_spot(w, ROAD_HALF + 3):
                    continue
                prism(solid, w, 3.2, HALL_H, T_("stone"), T_("stone"), k=8)
                n_pillar += 1
                a, b = w - hF[i] * 4 - hS[i] * sgn * 3.3, w + hF[i] * 4 - hS[i] * sgn * 3.3
                hh = float(rng.uniform(12, 30))
                deco.quad(a + [0, HALL_H - hh, 0], b + [0, HALL_H - hh, 0], b + [0, HALL_H, 0], a + [0, HALL_H, 0], T_("ivy"),
                          cols=[DIM] * 4, uvs=[(0, hh / 10), (1, hh / 10), (1, 0), (0, 0)])
        for e, f_dir in ((0, -1), (len(pts) - 1, 1)):            # gate frames at both ends
            q0, fe, se_ = pts[e], hF[e] * f_dir, hS[e]
            for sgn in (1, -1):
                box(solid, q0 + se_ * sgn * (HALL_HALF + 3), 4, 4, HALL_H + 10, heading(fe), T_("brick"), T_("stone"), y0=q0[1] - 1)
            l0, l1 = q0 + se_ * (HALL_HALF + 7) + [0, HALL_H, 0], q0 - se_ * (HALL_HALF + 7) + [0, HALL_H, 0]
            solid.quad(l0, l1, l1 + [0, 10, 0], l0 + [0, 10, 0], T_("brick"), cols=[DIM] * 4, uvs=[(0, 1), (6, 1), (6, 0), (0, 0)])
    hall_pts = np.concatenate([dense(P[r_], 4.0, closed=False) for r_ in halls]) if halls else np.zeros((0, 3))
    for i in ruin[::2]:                                            # broken pillars along the ruin road
        if len(hall_pts) and np.min(np.hypot(hall_pts[:, 0] - P[i][0], hall_pts[:, 2] - P[i][2])) < HALL_HALF + 8:
            continue
        for sgn in (1, -1):
            if rng.random() < 0.4:
                continue
            c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(4, 16))
            if not free_spot(c, ROAD_HALF + 2):
                continue
            c[1] = gnd(c)
            prism(solid, c, float(rng.uniform(2.5, 4.5)), float(rng.uniform(8, 30)), T_("stone"), T_("brickmoss"), k=8, rng=rng, broken=True)
            n_pillar += 1

    # 6. fallen trunks under the power roads, glowing lianas along the speed rails
    for seg in roads:
        Dmain = dense(P, 3.0)
        dist = nearest(seg, Dmain)[0]
        off = np.nonzero(dist > ROAD_HALF + 2)[0]
        if len(off) < 4:
            continue
        lg = seg[off[0]:off[-1] + 1].copy()
        RR = 110 / SC + 1.5
        lg[:, 1] -= RR + 0.4
        tube(solid, lg, RR, T_("bark"), k=10, cols=[DIM] * 4, uv_len=30.0)
        for e, sgn in ((0, -1), (len(lg) - 1, 1)):              # sawn ends
            fF_, fS_ = frames(lg, closed=False)
            up = np.cross(fS_[e], fF_[e])
            ring = [lg[e] + (fS_[e] * math.cos(a) + up * math.sin(a)) * RR for a in np.linspace(0, 2 * math.pi, 11)]
            for a in range(10):
                solid.tri(lg[e], ring[a], ring[a + 1], T_("bark2"), cols=[DIM] * 3)
    # the rail bar itself is the glowing liana (se.rail_style below); the old liana tube (r 0.8)
    # with 3-unit leaves beside / above the rail hid the rider (user 2026-12-03) - now only
    # small leaves hanging below the bar
    for rl in rails:
        pts = np.array(rl["pts"])[::3]
        rF, rS = frames(pts, closed=False)
        for i in range(3, len(pts) - 3, 5):
            c = pts[i] + rS[i] * rng.choice([-1, 1]) * 0.25 - [0, 0.25, 0]
            sz = 1.1
            deco.quad(c, c + rS[i] * sz * 0.5, c + rS[i] * sz * 0.5 - [0, sz, 0], c - [0, sz, 0], T_("glowleaf"),
                      cols=[[160, 255, 200, 255]] * 4, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])

    # 7. plants (dark), glowing mushrooms / flowers, lily pads, eyes, Green Forest trees
    n_plant, n_glow = [0], [0]

    def plant(c, size, kind=None, glow=False):
        kind = kind or rng.choice(["leaf", "leaf2", "leaf3", "bush", "leaf3"])
        col = [[150, 255, 210, 255]] * 4 if glow else [DIM] * 4
        name = T_("glowleaf") if glow else T_(kind)
        a0 = float(rng.uniform(0, math.pi))
        if kind == "bush" and not glow:
            for a in (a0, a0 + math.pi / 2):
                dv = np.array([math.cos(a), 0, math.sin(a)]) * size * 0.5
                deco.quad(c - dv, c + dv, c + dv + [0, size, 0], c - dv + [0, size, 0], name, cols=col, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        else:
            nl = 5
            for k in range(nl):
                a = a0 + 2 * math.pi * k / nl
                dv = np.array([math.cos(a), 0, math.sin(a)])
                sd = np.array([-dv[2], 0, dv[0]]) * size * 0.28
                base, tip = c + [0, size * 0.1, 0], c + dv * size * 0.8 + [0, size * 0.75, 0]
                deco.quad(base - sd, base + sd, tip + sd, tip - sd, name, cols=col, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        (n_glow if glow else n_plant)[0] += 1

    def mushroom(c, size):
        kind = rng.choice(["mush", "mush2"])
        col = [[190, 255, 255, 255]] * 4 if kind == "mush" else [[255, 200, 255, 255]] * 4
        k = 7
        stem = size * 0.18
        for a in range(k):
            a0, a1 = 2 * math.pi * a / k, 2 * math.pi * (a + 1) / k
            p0, p1 = c + [stem * math.cos(a0), 0, stem * math.sin(a0)], c + [stem * math.cos(a1), 0, stem * math.sin(a1)]
            deco.quad(p0, p1, p1 + [0, size * 0.7, 0], p0 + [0, size * 0.7, 0], T_(kind), cols=col, uvs=[(0.45, 1), (0.55, 1), (0.55, 0.6), (0.45, 0.6)])
            top = c + [0, size * 0.95, 0]
            r0 = c + [size * 0.55 * math.cos(a0), size * 0.62, size * 0.55 * math.sin(a0)]
            r1 = c + [size * 0.55 * math.cos(a1), size * 0.62, size * 0.55 * math.sin(a1)]
            deco.tri(top, r1, r0, T_(kind), cols=col[:3], uvs=[(0.5, 0), (1, 0.5), (0, 0.5)])
            deco.tri(top, r0, r1, T_(kind), cols=col[:3], uvs=[(0.5, 0), (0, 0.5), (1, 0.5)])
        n_glow[0] += 1

    def flower(c, size):
        kind = rng.choice(["flower", "petal"])
        a0 = float(rng.uniform(0, math.pi))
        for a in (a0, a0 + math.pi / 2):
            dv = np.array([math.cos(a), 0, math.sin(a)]) * size * 0.5
            deco.quad(c - dv, c + dv, c + dv + [0, size, 0], c - dv + [0, size, 0], T_(kind), cols=[[255, 255, 255, 255]] * 4,
                      uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        n_glow[0] += 1

    for i in low:                                                  # along the low roads
        for sgn in (1, -1):
            for _ in range(2):
                c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(2, 26)) + F[i] * rng.uniform(-10, 10)
                if not in_grid(c) or not free_spot(c, ROAD_HALF + 1):
                    continue
                gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
                if SWAMP[gi, gk]:
                    continue
                c[1] = gnd(c) - 0.3
                r_ = rng.random()
                if r_ < 0.16:
                    mushroom(c, float(rng.uniform(4, 10)))
                elif r_ < 0.26:
                    flower(c, float(rng.uniform(3, 6)))
                elif r_ < 0.36:
                    plant(c, float(rng.uniform(4, 9)), glow=True)
                else:
                    plant(c, float(rng.uniform(5, 14)))
    for _ in range(700):                                           # forest floor
        c = np.array([rng.uniform(lo[0], hi[0]), 0.0, rng.uniform(lo[1], hi[1])])
        dd_ = np.min(np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2]))
        if dd_ < ROAD_HALF + 3 or dd_ > 160 or not in_grid(c):
            continue
        gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
        if SWAMP[gi, gk]:
            continue
        c[1] = gnd(c) - 0.3
        r_ = rng.random()
        if r_ < 0.12:
            mushroom(c, float(rng.uniform(7, 18)))                  # big glowing mushrooms in the dark
        elif r_ < 0.2:
            flower(c, float(rng.uniform(4, 8)))
        else:
            plant(c, float(rng.uniform(6, 18)), glow=r_ < 0.3)
    n_lily = 0
    for o in opens:                                                # lily pads on the swamp
        for _ in range(400):
            if n_lily >= 60:
                break
            jj = int(rng.integers(o["ia"], o["ib"] + 1))
            hwj = o["half"][jj - o["ia"]] / SC
            c = P[jj] + S[jj] * rng.uniform(-hwj, hwj) + F[jj] * rng.uniform(-10, 10)
            if not in_grid(c):
                continue
            gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
            if not SWAMP[gi, gk]:
                continue
            c[1] = gnd(c) + 0.12
            sz = float(rng.uniform(2.5, 5.5))
            a = float(rng.uniform(0, 2 * math.pi))
            u, w = np.array([math.cos(a), 0, math.sin(a)]) * sz, np.array([-math.sin(a), 0, math.cos(a)]) * sz
            deco.quad(c - u - w, c + u - w, c + u + w, c - u + w, T_("lily"), cols=[DIM] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            n_lily += 1
    # glowing eyes in the dark: pairs facing the course, between 50 and 170 off the road
    n_eyes = 0
    for _ in range(3000):
        if n_eyes >= 70:
            break
        i = int(rng.integers(0, n))
        c = P[i] + S[i] * rng.choice([-1, 1]) * rng.uniform(ROAD_HALF + 30, ROAD_HALF + 150) + F[i] * rng.uniform(-30, 30)
        if not in_grid(c) or not free_spot(c, ROAD_HALF + 25):
            continue
        if i in high and rng.random() < 0.5:                       # in the canopy foliage
            c[1] = P[i][1] + rng.uniform(-10, 15)
        else:
            c[1] = gnd(c) + rng.uniform(3, 18)
        to = P[i] - c
        to[1] = 0
        to /= np.linalg.norm(to) + 1e-9
        sd = np.array([to[2], 0, -to[0]])
        sz = float(rng.uniform(7.0, 13.0))
        cc = c + to * 0.2
        deco.quad(cc - sd * sz, cc + sd * sz, cc + sd * sz + [0, sz, 0], cc - sd * sz + [0, sz, 0],
                  T_("eyes2") if rng.random() < 0.3 else T_("eyes"), cols=[[255, 255, 255, 255]] * 4, uvs=[(1, 1), (0, 1), (0, 0), (1, 0)])
        n_eyes += 1
    # Green Forest giant trees round the low roads, crowns at canopy height near the canopy
    n_gtree, trunks = 0, []
    for _ in range(3000):
        if n_gtree >= 34:
            break
        i = int(rng.integers(0, n))
        c = P[i] + S[i] * rng.choice([-1, 1]) * rng.uniform(ROAD_HALF + 30, ROAD_HALF + 150)
        if not in_grid(c) or not free_spot(c, ROAD_HALF + 24):
            continue
        if any(math.hypot(c[0] - t_[0], c[2] - t_[2]) < 60 for t_ in trunks):
            continue
        gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
        if SWAMP[gi, gk]:
            continue
        c[1] = gnd(c)
        hgt = float(np.clip((P[i][1] + 45 - c[1]) if i in high else rng.uniform(90, 200), 70, 230))
        own_tree(c, hgt, float(rng.uniform(6, 11)))
        trunks.append(c)
        n_gtree += 1
    # snakes (own): coiled round trunks / branch supports, slithering in the swamp and the ruin
    n_snake = 0

    def snake(path, rad, skin):
        nonlocal n_snake
        tube(deco_snake, path, rad, T_(skin), k=6, cols=[DIM] * 4, uv_len=rad * 5,
             taper=lambda u: 0.35 + 0.65 * math.sin(math.pi * min(1.0, u * 1.15)) ** 0.5)
        hd, dirv = np.array(path[-1]), np.array(path[-1]) - np.array(path[-2])
        dirv /= np.linalg.norm(dirv) + 1e-9
        sd = np.cross([0, 1, 0], dirv)
        sd /= np.linalg.norm(sd) + 1e-9
        head = hd + dirv * rad * 1.6
        for a in range(6):                                          # head: small wedge
            a0, a1 = 2 * math.pi * a / 6, 2 * math.pi * (a + 1) / 6
            r0 = hd + (sd * math.cos(a0) + np.array([0, 1, 0]) * math.sin(a0) * 0.7) * rad * 1.3
            r1 = hd + (sd * math.cos(a1) + np.array([0, 1, 0]) * math.sin(a1) * 0.7) * rad * 1.3
            deco_snake.tri(r0, r1, head, T_(skin), cols=[DIM] * 3)
        ec = hd + dirv * rad * 0.6 + [0, rad * 0.95, 0]              # glowing eyes on top of the head
        deco.quad(ec - sd * rad * 1.2, ec + sd * rad * 1.2, ec + sd * rad * 1.2 + dirv * rad * 0.9, ec - sd * rad * 1.2 + dirv * rad * 0.9,
                  T_("eyes"), cols=[[255, 255, 255, 255]] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        n_snake += 1
    deco_snake = deco
    for t_ in trunks[:4]:                                         # coiled round giant trunks
        rr = 5.5
        base = t_ + [0, 10 + rng.uniform(0, 20), 0]
        path = [base + [rr * math.cos(a), a * 1.6, rr * math.sin(a)] for a in np.linspace(0, 3.5 * math.pi, 40)]
        snake(path, 1.1, "python")
    for c, r in islands[:4]:                                       # slithering over the mud islands
        a = float(rng.uniform(0, 2 * math.pi))
        dv, sd = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
        path = [c + dv * (u - 0.5) * r * 1.6 + sd * math.sin(u * 3 * math.pi) * 2.2 + [0, 4.4 + 1.0, 0] for u in np.linspace(0, 1, 28)]
        snake(path, 0.9, "greensnake")
    for i in ruin[5::max(1, len(ruin) // 3)][:3]:                  # on the ruin walls / pillars
        c = P[i] + S[i] * rng.choice([-1, 1]) * (ROAD_HALF + 12)
        if not in_grid(c):
            continue
        c[1] = gnd(c)
        a = float(rng.uniform(0, 2 * math.pi))
        dv, sd = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
        path = [c + dv * (u - 0.5) * 22 + sd * math.sin(u * 3 * math.pi) * 2.5 + [0, 1.0, 0] for u in np.linspace(0, 1, 26)]
        snake(path, 1.0, "python")
    # animals from the library: Kiki in the canopy, alligators in the swamp, frogs on the islands
    n_kiki = 0
    for run in runs_of(high):
        for i in run[3:-2:max(3, len(run) // 6)]:
            sgn = rng.choice([-1, 1])
            c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(6, 12))
            if not free_spot(c, ROAD_HALF + 4, c[1]):
                continue
            c[1] = P[i][1] - 1.0
            # a leaf cushion under Kiki
            for a in (0.0, math.pi / 2):
                dv = np.array([math.cos(a), 0, math.sin(a)]) * 7
                deco.quad(c - dv + [0, -3, 0], c + dv + [0, -3, 0], c + dv + [0, 5, 0], c - dv + [0, 5, 0], T_("leaf2"), cols=[DIM] * 4,
                          uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            lib_place("_sa2b/models/stg28D", 254, c, 7.0, heading(-S[i] * sgn), kiki_map, "kiki")
            n_kiki += 1
    for run in runs_of(high)[:2]:
        for i in run[len(run) // 3::max(4, len(run) // 2)][:2]:
            c = P[i] + S[i] * rng.uniform(-10, 10) + [0, 26, 0]
            lib_place("_sa2b/models/stg28D", 276, c, 8.0, heading(-F[i]), kiki_map, "kiki")
            n_kiki += 1
    n_gator = 0
    for o in opens:
        for _ in range(300):
            if n_gator >= 3:
                break
            jj = int(rng.integers(o["ia"] + 1, o["ib"]))
            hwj = o["half"][jj - o["ia"]] / SC
            c = P[jj] + S[jj] * rng.uniform(-hwj + 20, hwj - 20)
            if not in_grid(c) or not free_spot(c, 22) or any(math.hypot(c[0] - q[0][0], c[2] - q[0][2]) < q[1] + 20 for q in islands):
                continue
            c[1] = P[jj][1]
            lib_place("_heroes/models/stg10obj", 163, c, 30.0, float(rng.uniform(0, 360)), HE, "heroes", axis=2, sink=1.8)
            n_gator += 1
    n_frog = 0
    for c, r in islands:
        if n_frog >= 5:
            break
        q = c + [rng.uniform(-r, r) * 0.3, 4.4, rng.uniform(-r, r) * 0.3]
        lib_place("_heroes/models/stg09obj", 17, q, 4.0, float(rng.uniform(0, 360)), HE, "heroes")
        n_frog += 1
    # stumps on the islands: obstacles (flag 8)
    for c, r in islands:
        prism(solid, c + [0, 4.0, 0], r * 0.42, float(rng.uniform(6, 16)), T_("bark"), T_("bark2"), k=9, rng=rng, broken=True)
    print(f"Äste {n_branch}, Pfeiler {n_pillar}, Pflanzen {n_plant[0]}, leuchtend {n_glow[0]}, Seerosen {n_lily}, Augenpaare {n_eyes}, "
          f"Riesenbäume {n_gtree}, Schlangen {n_snake}, Kiki {n_kiki}, Krokodile {n_gator}, Frösche {n_frog}, Inseln {len(islands)}")

    # 8. road band (none through the swamp field), fork roads, power roads (bark)
    Pd = dense(P, 6.0)
    _dd, near_i = nearest(Pd, P)
    skip_d = np.zeros(len(Pd), bool)
    for o in opens:
        skip_d |= (near_i > o["ia"]) & (near_i < o["ib"] - 1)
    zone_mat = [int(parts[j]) for j in near_i]
    band = dt.road_band(Pd * SC, zone_mat, skip=skip_d, rail=0)
    band["col"] = (band["col"].astype(np.float32) * np.array([0.42, 0.46, 0.52, 1.0])).astype(np.uint8)   # night road
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for fk in forks:
        fb = dt.road_band(fk * SC - [0, 0.05 * SC, 0], [0] * len(fk), closed=False, rail=0)
        hi_fork = fk[:, 1].mean() > HIGH
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("bark2") if hi_fork else T_("stone"), uvs=U, cols=[DIM] * 3)
        if hi_fork:                                                # the fork is a branch too
            pts = dense(fk, 3.0, closed=False)
            bF, bS = frames(pts, closed=False)
            for i in range(len(pts) - 1):
                for sgn in (1, -1):
                    a0, b0 = pts[i] + bS[i] * sgn * (ROAD_HALF + 1.5), pts[i + 1] + bS[i + 1] * sgn * (ROAD_HALF + 1.5)
                    q = [a0 + [0, -0.6, 0], b0 + [0, -0.6, 0], (pts[i + 1] + [0, -13, 0]), (pts[i] + [0, -13, 0])]
                    solid.quad(*(q if sgn > 0 else q[::-1]), T_("bark"), cols=[DIM] * 4)
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("bark2"), uvs=U, cols=[DIM] * 3)

    # 9. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["planks"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for k_, (p, f, chain) in enumerate(fly_chains):
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0, "id": "fly%d" % k_})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    # power: rows of breakable boards on each fallen trunk (air per broken object), grapes on top
    n_pow = 0
    for seg in roads:
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        dist = nearest(seg, dense(P, 3.0))[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for r_i, dd_ in enumerate(np.arange(sL[i0], sL[-1] - 30, 26.0)[:5]):
            i = int(np.searchsorted(sL, dd_))
            offs = (-8.0, 8.0) if r_i % 2 == 0 else (-14.0, 0.0, 14.0)
            for o in offs:
                objects.append({"type": BOARD, "pos": (seg[i] + sS[i] * o + [0, 0.1, 0]).tolist(), "yaw": heading(sF[i]), "variant": 1, "par": [0.0, 5.0, 0.0]})
                n_pow += 1
    # glowing grape clusters along the main road (Babylon Guardian style), off the spiral
    busy = [(course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) - 30, course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) + 40) for r_ in ramps]
    busy.append(sp_d)
    for sh in shortcuts:
        d1, d2 = course_d(np.array(sh["pts"][0]), sh["pts"][0][1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)       # noqa: E731
    for dd in np.arange(200, total_r - 120, 115.0):
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        sgn = 1 if int(dd / 115) % 2 else -1
        for k in range(5):
            q = at(dd + k * 6) + s * sgn * (ROAD_HALF - 5 - (k % 2) * 4) + [0, 1.0, 0]
            objects.append({"type": GRAPE, "pos": q.tolist(), "yaw": heading(f), "variant": 0, "par": [0.0, 4.0, 0.0]})
            n_pow += 1
    # air stations
    n_pit = 0
    for frac in (0.30, 0.55, 0.85):
        x = next((x for x in sorted(np.arange(frac * total_r - 160, frac * total_r + 160, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25) and not any(a_ - 10 < x < b_ + 10 for a_, b_ in busy_sc[-len(opens) - 2:-2])), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, side, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * side + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    # rings, item boxes (middle = Air 50), dash panels; longer fork ways get extra panels
    for dd in np.arange(140, total_r - 80, 160.0):
        if not free(dd, dd + 30):
            continue
        for k in range(4):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(300, total_r - 80, 220.0):
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f), **({"variant": 4} if o == 0 else {})})
    for dd in np.arange(700, total_r - 80, 700.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is not None:
            p, f, s = frame(x)
            objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})
    for fk in forks:
        fF, fS = frames(fk, closed=False)
        fl = float(np.sum(np.linalg.norm(np.diff(fk, axis=0), axis=1)))
        ml = abs(course_d(fk[-1], fk[-1][1]) - course_d(fk[0], fk[0][1]))
        npan = 3 if fl > ml * 1.15 else 1
        for jj in [int(len(fk) * (q + 1) / (npan + 1)) for q in range(npan)]:
            objects.append({"type": se.PANEL, "pos": (fk[jj] + [0, 0.2, 0]).tolist(), "yaw": heading(fF[jj]), "par": [200.0, 0.0, 0.0]})
        print(f"Gabelung: Weg {fl:.0f}, Hauptweg {ml:.0f} -> {npan} Dash-Panels")

    # 10. path ride up the spiral
    if ride_sp:
        rp = [P[max(0, ride_sp[0] - 1)]] + [P[i] for i in ride_sp] + [P[min(n - 1, ride_sp[-1] + 1)]]
        route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 18, "orient": "upright"}]

    # 11. save meshes, pieces; everything solid that kept full white vertex colour (prisms, boxes:
    # trunks, pillars, stumps, gates) gets the night colour too (user: darker map)
    for k_, c_ in enumerate(solid.col):
        if (c_[:, :3] >= 250).all():
            solid.col[k_] = np.array([DIM] * 3, np.uint8)
    solid.save(os.path.join(DIR, "gelaende.npz"))
    deco.save(os.path.join(DIR, "deko.npz"))
    pieces["gelaende"] = {"kind": "raw", "name": "Dschungel, Äste, Ruine, Sumpf", "file": TRACK + "/gelaende.npz", "textures": [ALL[k] for k in SOLID]}
    pieces["deko"] = {"kind": "raw", "name": "Pflanzen, Leuchtpilze, Augen, Schlangen", "file": TRACK + "/deko.npz", "textures": [ALL[k] for k in DECO]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "deko", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#2c4a8c", "amount": 0.52, "skip": [GLOWTEX[k]["name"] for k in GLOWTEX]}
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if route.get("objects_auto") is False:
        print("Objekte: von Hand bearbeitet, bleiben")
    else:
        route["objects"] = objects
    n_obj = len(route.get("objects", objects))
    assert n_obj <= 520, f"{n_obj} Objekte - Kollisionsvorrat des Spiels (599) wird knapp"
    route["shortcuts"] = shortcuts
    route["rail_paths"] = rails
    route["rails"] = [{"points": [[round(v * SC, 2) for v in q] for q in r["pts"][::8]], "speed": r["speed"]} for r in rails]
    route["sky"] = "nacht"
    route["sky_stage"] = 2                                        # Green Cave's cave sky -> Splash Canyon's, made night
    route["sky_replace"] = True
    route["uv_scroll"] = {TEX["swamp"]["name"]: [0.04, 0.025]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(ALL[k]["name"] for k in DECO))
    nw = bm.mark_flags((TEX["swamp"]["name"],), 1)                # drivable swamp water
    nsolid = bm.mark_flags((TEX["bark"]["name"], TEX["stone"]["name"], TEX["brick"]["name"]), 8)
    nb = se.add_rail_bars(rails, SC, se.rail_style("liane", GLOWTEX["liana"]["url"], tile=2.5, col=(150, 255, 220, 255)))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(2, DIR, "nacht")
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Mystic Jungle: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {len(meta.get('materials', []))} Materialien, {nb} Schienen, "
          f"Sumpf-Wasser {nw}, Hindernis-Kollision {nsolid}, Rampen {[r_['type'] for r_ in ramps]}, {n_pow} Power-Objekte, "
          f"{n_pit // 2} Tankstellen, Objekte {n_obj}: {', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
