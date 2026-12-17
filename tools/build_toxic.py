"""Toxic Factory (Factory region, third track): an old abandoned Eggman factory on an abandoned
island, overgrown; poison seeps out of the factory (user concept 2026-12-02).

    python tools/build_toxic.py

  * Fabrikhalle: Egg Factory hall (walls, pipes, tanks, warning signs; tinted green, vines and
    moss), start/goal inside; Egg Factory robots (native 0x1B6C) patrol;
  * Inselanlage: Prison Island (Shadow) yard - a wide open field (no road, containers / ruins / a
    rubble hill as obstacles), then along a deadly poison canal to a bridge;
  * Inselwald: Green Forest (SA2B) - up a cliff, drift bend, giant trees (fork round one), down to
    a deadly poison river;
  * Abflussrohr: back through the factory's big drain pipe (path ride up) into the hall;
  * poison pools are DEADLY (user): liquid surface = collision type 2 (flag 4), riders are reset;
  * shortcuts 2 per type (one really shortens, the other is for air; user 2026-12-02), Power with
    several rows of breakable tanks + tanks along the main road (Babylon Guardian style), air
    stations (0x82A), air boxes, trick ramps; <= 520 objects (game pool 599).
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402
import build_moonlit as bm  # noqa: E402
import design_tracks as dt  # noqa: E402
import export_seaside as es  # noqa: E402
import sunset_extras as se  # noqa: E402
from build_moonlit import Mesh, dense, frames, nearest, ground_at  # noqa: E402
from build_oasis import prism, box, emblem, statue, statue_tris  # noqa: E402

NAME = "toxic_factory"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
EF = "original_03_egg_factory/tex/"
PI = "_shadow/stg0301/tex/"
GF = "_sa2b/stg03/tex/"
TEX = {
    "concrete": {"name": "s0301_nn001", "url": PI + "s0301_nn001.png"},
    "concrete2": {"name": "s0301_nn008", "url": PI + "s0301_nn008.png"},
    "metal": {"name": "s0301_dn005", "url": PI + "s0301_dn005.png"},
    "stripes": {"name": "s0301_nn004", "url": PI + "s0301_nn004.png"},
    "container": {"name": "s0301_nn009", "url": PI + "s0301_nn009.png"},
    "moss": {"name": "s0301_nn031", "url": PI + "s0301_nn031.png"},
    "ground": {"name": "jungle256_6", "url": GF + "jungle256_6.png"},
    "leaves": {"name": "jungle128_10", "url": GF + "jungle128_10.png"},
    "rock": {"name": "jungle128_3", "url": GF + "jungle128_3.png"},
    "bark": {"name": "jungle256_2", "url": GF + "jungle256_2.png"},
    "wall": {"name": "st03_s_wall03", "url": EF + "st03_s_wall03.png"},
    "wall2": {"name": "st03_s_wall05", "url": EF + "st03_s_wall05.png"},
    "roof": {"name": "st03_s_ironbar02", "url": EF + "st03_s_ironbar02.png"},
    "floor": {"name": "st03_m_road05", "url": EF + "st03_m_road05.png"},
    "pipe": {"name": "st03_u_pipe_01", "url": EF + "st03_u_pipe_01.png"},
    "tank": {"name": "st03_m_tank01", "url": EF + "st03_m_tank01.png"},
    "danger": {"name": "st03_i_kanban005_m", "url": EF + "st03_i_kanban005_m.png"},
    "warn": {"name": "st03_m_danger", "url": EF + "st03_m_danger.png"},
    # deadly liquid (collision type 2) - user's choice 2026-12-02 (Shadow stg0601), tinted purple
    "poison": {"name": "s0601_sa002", "url": "_shadow/stg0601/tex/s0601_sa002.png"},
    "fan": {"name": "miu128_green001", "url": "_sa2b/textures/objtex_stg03/miu128_green001.png"},
    "leafy": {"name": "miu128_green006", "url": "_sa2b/textures/objtex_stg03/miu128_green006.png"},
    "fern": {"name": "miu128_green007", "url": "_sa2b/textures/objtex_stg03/miu128_green007.png"},
    "banana": {"name": "miu128_green008", "url": "_sa2b/textures/objtex_stg03/miu128_green008.png"},
    "ivy": {"name": "miu128_green011", "url": "_sa2b/textures/objtex_stg04/miu128_green011.png"},
    "mosspatch": {"name": "s0301_np001", "url": PI + "s0301_np001.png"},
    "eggsign": {"name": "st03_i_kanban009_m", "url": EF + "st03_i_kanban009_m.png"},
    "eggsign2": {"name": "st03_i_kanban005_m", "url": EF + "st03_i_kanban005_m.png"},
    "eggman": {"name": "kd_pc_hasira2", "url": "_sa2b/stg28/tex/kd_pc_hasira2.png"},
    "egglogo": {"name": "kd_pc_ami2", "url": "_sa2b/stg28/tex/kd_pc_ami2.png"},
    "poisonfall": {"name": "tx_giftfall", "url": "_shadow/stg0601/tex/s0601_sa002.png"},   # scrolling poison falls (deco)
    "vine": {"name": "s0301_np002", "url": PI + "s0301_np002.png"},         # hanging plants (alpha)
}
ROAD_TEX = [TEX["floor"], TEX["concrete"], {"name": "jungle128_6", "url": GF + "jungle128_6.png"}]
SOLID = ["concrete", "concrete2", "metal", "stripes", "container", "moss", "ground", "leaves", "rock", "bark",
         "wall", "wall2", "roof", "floor", "pipe", "tank", "danger", "warn"]
DECO = ["poisonfall", "vine", "fan", "leafy", "fern", "banana", "ivy", "mosspatch", "eggsign", "eggsign2", "eggman", "egglogo"]
DEADLY = ["poison"]

ROAD_HALF = dt.ROAD_W / 2 / SC
HALL_HALF, HALL_H = 44.0, 52.0
PIPE_R = 24.0
GRID = 20.0
MARGIN = 220.0
ITEM_H = 0.0
POWER_OBJ = 0x824                 # Egg Factory: small rusty tank (variant 0, 3 x 3 x 3, centred)
ROBOT = 0x1B6C                    # Egg Factory robot (native in stage 3)
PIT = 0x82A


_EFCUT = {}


def ef_piece(box_):
    """triangles of the original Egg Factory inside box (x0, y0, z0, x1, y1, z1), bottom centre -> 0"""
    if box_ not in _EFCUT:
        L = bk.load_level("original_03_egg_factory")
        C = L["pos"].mean(1)
        b = box_
        sel = (C[:, 0] > b[0]) & (C[:, 0] < b[3]) & (C[:, 1] > b[1]) & (C[:, 1] < b[4]) & (C[:, 2] > b[2]) & (C[:, 2] < b[5])
        mats = L["meta"]["materials"]
        pos = L["pos"][sel].astype(float)
        lo, hi = pos.reshape(-1, 3).min(0), pos.reshape(-1, 3).max(0)
        pos = pos - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]
        names = [mats[k]["texture"] for k in L["mat"][sel]]
        tex = {mats[k]["texture"]: {"name": mats[k]["texture"], "url": "original_03_egg_factory/" + mats[k]["file"]}
               for k in set(L["mat"][sel]) if mats[k].get("file")}
        _EFCUT[box_] = (pos, L["uv"][sel].astype(float), L["col"][sel], names, tex, hi - lo, np.nonzero(sel)[0])
    return _EFCUT[box_]


EF_REACTOR = (-62, 28, -62, 62, 215, 62)          # the reactor tower in the middle of Egg Factory
EF_TANKS = (-185, 108, 0, -120, 135, 35)           # a row of lying tanks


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


def zones(P, parts):
    """hall (part 0 before the island) and pipe (part 0 after the forest) -> index lists"""
    n = len(P)
    first_forest_end = max(i for i in range(n) if parts[i] == 2)
    pipe = [i for i in range(first_forest_end + 1, n) if parts[i] == 0 and P[i][1] < 97]
    hall = [i for i in range(n) if parts[i] == 0 and i not in pipe]
    return hall, pipe


def road_skip(Plevel, parts):
    P = np.asarray(Plevel, float) / SC
    _h, pipe = zones(P, np.asarray(parts))
    m = np.zeros(len(P), bool)
    m[pipe[:-1]] = True                           # path ride inside the pipe
    return m


def noise(x, z):
    return 0.5 + 0.25 * np.sin(x * 0.019 + 0.7) * np.cos(z * 0.023) + 0.25 * np.sin(x * 0.047 - z * 0.031)


def main():
    spec = dt.TRACKS[NAME]
    spec["road_tex"] = ROAD_TEX
    spec["road_skip"] = road_skip
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts, f_used = course()
    hall, pipe = zones(P, parts)
    for o in route.get("open", []):               # open field: collision corridor as wide as the field
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
    for i in hall:                                 # hall: as wide as the hall
        route["points"][i]["wl"] = route["points"][i]["wr"] = HALL_HALF - 2
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(3)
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

    ef_tex = {}
    for b_ in (EF_REACTOR, EF_TANKS):
        ef_tex.update(ef_piece(b_)[4])
    placed[:] = [p_ for p_ in placed if not p_["piece"].startswith("gf_")]
    solid, deco, deadly = Mesh(SOLID + sorted(statue_tris()[4]) + sorted(set(ef_tex) - set(TEX[k]["name"] for k in SOLID))), Mesh(DECO), Mesh(DEADLY)
    forks = [np.array(fk["pts"], float) / SC for fk in route.get("forks", [])]
    opens = route.get("open", [])

    # 1. shortcuts: speed = long rails (lifted over the ground), fly = smooth ring chains (terrain cut
    #    away below), power = roads with rows of breakable tanks
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, carve, roads, fly_chains = [], [], [], [], [], [], []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            k = np.arange(len(pts))
            w = np.minimum(np.clip(k / 15, 0, 1), np.clip((len(pts) - 1 - k) / 15, 0, 1))
            pts[:, 1] = pts[:, 1] + 1.0 + 8.0 * w           # a little above the ground in between
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
            carve.append((pts, 10.0, -5.0))
        elif sh["type"] == "fly":
            p, f, _s = frame(course_d(A))
            chain = [p + f * x + [0, hh, 0] for x, hh in se.fly_start_rings()]   # measured flight path (flugbahn.json)
            P3 = chain[-1]
            curve = np.array([P3 + (B + [0, 8, 0] - P3) * t + [0, 8 * math.sin(math.pi * t), 0] for t in np.linspace(0, 1, 200)])
            # follow the drawn shortcut line (bow) instead of a straight line where it bends
            line = dense(np.vstack([[P3], Sp[len(Sp) // 6:]]), 2.0, closed=False)
            line[:, 1] = np.interp(np.arange(len(line)), [0, len(line) - 1], [P3[1], B[1] + 8]) + 8 * np.sin(np.linspace(0, math.pi, len(line)))
            curve = line
            cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
            n = max(3, int(round(cl[-1] / 45.0)))
            for kk in range(1, n + 1):
                chain.append(np.array([np.interp(cl[-1] * kk / n, cl, curve[:, c]) for c in range(3)]))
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

    # 2. trick ramps on flat straights (not in the hall / pipe / shortcuts / forks / open field)
    busy_sc = [(course_d(np.array(sh["pts"][0])) - 25, course_d(np.array(sh["pts"][-1])) + 25) for sh in shortcuts]
    busy_sc += [(course_d(fk[0]) - 30, course_d(fk[-1]) + 30) for fk in forks]
    busy_sc += [(course_d(P[o["ia"]]) - 20, course_d(P[o["ib"]]) + 20) for o in opens]
    busy_sc.append((course_d(P[pipe[0]], P[pipe[0]][1]) - 40, total_r) if pipe else (total_r, total_r))
    busy_sc.append((0, course_d(P[max(i for i in hall if i < len(P) // 2)]) + 30))
    trick_at = []
    for dd in np.arange(100.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 400 for x in trick_at):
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
    for old in json.load(open(os.path.join(DIR, "route.json"))).get("ramps", []):
        for r_ in ramps:
            if old.get("id") and old.get("id") == r_.get("id") and math.dist(old["p"], r_["p"]) < 40 * SC:
                r_["heading"], r_["p"] = old["heading"], old["p"]
    print(f"Trickrampen: {len(trick_at)} bei {[round(x) for x in trick_at]}")

    # 3. terrain: island height field (hall apron flat, yard concrete, forest hills), poison
    outside = [i for i in range(len(P)) if i not in pipe]
    Dm = dense(P[outside], 4.0, closed=False)
    _d, jd = nearest(Dm, P)
    hw = np.full(len(Dm), ROAD_HALF + 4)
    hw[np.isin(jd, hall)] = HALL_HALF + 4
    for o in opens:
        half = np.array(o["half"]) / SC
        for q, j in enumerate(jd):
            if o["ia"] <= j <= o["ib"]:
                hw[q] = max(hw[q], half[j - o["ia"]] + 4)
    cons, chalf = [Dm], [hw]
    for fk in forks:
        Fd = dense(fk, 4.0, closed=False)
        cons.append(Fd)
        chalf.append(np.full(len(Fd), ROAD_HALF + 4))
    for seg in roads:
        cons.append(seg)
        chalf.append(np.full(len(seg), 110 / SC + 2))
    Q, Qh = np.concatenate(cons), np.concatenate(chalf)
    Qpart = np.concatenate([parts[jd]] + [np.full(len(c), 2) for c in cons[1:]])
    allc = np.concatenate([Q[:, [0, 2]], P[pipe][:, [0, 2]] if pipe else np.zeros((0, 2))])
    lo, hi = allc.min(0) - MARGIN, allc.max(0) + MARGIN
    X, Z = np.meshgrid(np.arange(lo[0], hi[0] + GRID, GRID), np.arange(lo[1], hi[1] + GRID, GRID))
    V = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], 1)
    d, j = nearest(V, Q)
    yq, half, part = Q[j, 1], Qh[j], Qpart[j]
    slope = np.where(part == 2, 45.0, 30.0)
    t = np.clip((d - half) / slope, 0, 1)
    t = t * t * (3 - 2 * t)
    rise = np.where(part == 2, 45 + 40 * noise(V[:, 0], V[:, 2]), 28 + 14 * noise(V[:, 0], V[:, 2]))
    h = yq - 0.4 + rise * t
    # obstacles in the open field: rubble hill / ruins (sketch units)
    obst = []
    for ox, oz, orad, kind in spec.get("obstacles", []):
        c = np.array([ox * f_used, 0.0, oz * f_used])
        r = orad * f_used
        for _try in range(30):
            dd_ = np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2])
            k_ = int(np.argmin(dd_))
            if dd_[k_] >= r + 14:
                break
            away = (c - Dm[k_])[[0, 2]]
            away = away / (np.linalg.norm(away) + 1e-9) if np.linalg.norm(away) > 0.5 else np.array([1.0, 0.0])
            c[0] += away[0] * 4
            c[2] += away[1] * 4
        c[1] = float(Dm[np.argmin(np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2]))][1])
        obst.append((c, r, kind))
        if kind == "dune":
            do = np.hypot(V[:, 0] - c[0], V[:, 2] - c[2])
            u = np.clip(1 - do / r, 0, 1)
            h = np.where(do < r, np.maximum(h, c[1] - 0.4 + 30 * np.minimum(1, u * 1.8) ** 0.8), h)
    for pts, hc, dy in carve:
        dc, jc = nearest(V, np.asarray(pts))
        cut = np.asarray(pts)[jc, 1] + dy
        # only outside the driving corridors (user test 2026-12-02: the cut made a pit right where the
        # fly ramp / the rail start on the road - "der Boden stürzt dort ab")
        off_road = d > half + 3
        h = np.where(off_road & (dc < hc), np.minimum(h, cut), np.where(off_road & (dc < hc + 15), np.minimum(h, cut + (dc - hc) * 2.5), h))
    # poison: the canal below the long Fly chain (the course goes round it) and the river beside the forest
    # road on its low stretch -> pools whose liquid surface kills (user: "Giftbecken sollten tödlich sein")
    pools = []                                                   # (line points, half width, surface below the line)
    if fly_chains:
        ch = np.array(fly_chains[0][2])
        pools.append((dense(ch[2:-1], 4.0, closed=False), 30.0, 14.0))
    low = [i for i in range(len(P)) if parts[i] == 2 and P[i][1] < 82]
    if len(low) > 3:
        Lw = P[low]
        lF, lS = frames(Lw, closed=False)
        side = np.array([s_ * 1.0 for s_ in lS])
        pools.append((Lw + side * (ROAD_HALF + 34), 22.0, 14.0))
    # purple poison puddles on the island yard (user 2026-12-02), off the ideal line, deadly too
    n_puddle = 0
    for o in opens:
        for _ in range(80):
            if n_puddle >= 7:
                break
            jj = int(rng.integers(o["ia"] + 2, o["ib"] - 1))
            hwj = o["half"][jj - o["ia"]] / SC
            rr = float(rng.uniform(9, 16))
            c = P[jj] + S[jj] * rng.uniform(-hwj + rr + 8, hwj - rr - 8)
            if np.min(np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2])) < ROAD_HALF + rr + 6:
                continue
            if any(math.hypot(c[0] - oc[0], c[2] - oc[2]) < orr + rr + 6 for oc, orr, _k in obst):
                continue
            pools.append((np.array([c]), rr, 1.2))
            n_puddle += 1
    pool_y = np.full(len(V), 1e9)
    for pts, pw, depth in pools:
        dp, jp = nearest(V, pts)
        inside = dp < pw
        pool_y = np.where(inside, np.minimum(pool_y, pts[jp, 1] - depth), pool_y)
    in_pool = pool_y < 1e8
    # keep the course corridors out of the pools (the open field's corridor is wide: only the ideal line)
    in_pool &= (d > half + 2) | (pool_y > yq - 4)
    in_pool &= nearest(V, Dm)[0] > ROAD_HALF + 4
    h = np.where(in_pool, pool_y - 8, h)
    mat = np.where(in_pool, 3, np.where(part == 2, np.where(t > 0.15, 2, 1), np.where(t > 0.15, 4, 0)))
    # drain pipe: an earth mound over it (no way round it on the right, user 2026-12-02), rock in front of
    # its mouth as a funnel; the pipe volume itself is cut out of the terrain below (no ground in the tube)
    Pp = dense(P[[max(0, pipe[0] - 1)] + pipe + [min(len(P) - 1, pipe[-1] + 1)]], 3.0, closed=False) if len(pipe) > 1 else np.zeros((0, 3))
    if len(Pp):
        dpp, jpp = nearest(V, Pp)
        m_dir = (Pp[0] - Pp[3])[[0, 2]]
        m_dir = m_dir / (np.linalg.norm(m_dir) + 1e-9)          # out of the mouth (forest side)
        ahead = (V[:, 0] - Pp[0][0]) * m_dir[0] + (V[:, 2] - Pp[0][2]) * m_dir[1]
        top = Pp[jpp, 1] + 2 * PIPE_R + 6
        mound = np.where(dpp < PIPE_R + 8, top, top - (dpp - PIPE_R - 8) * 0.9)
        Hh = dense(P[hall], 4.0, closed=False) if hall else np.zeros((0, 3))
        near_hall = nearest(V, Hh)[0] < HALL_HALF + 14 if len(Hh) else np.zeros(len(V), bool)
        # the mound only over the pipe in the open - not at the hall entrance, not inside the hall (user 2026-12-02)
        h = np.where((ahead < -2) & (dpp < PIPE_R + 60) & ~near_hall, np.maximum(h, mound), h)
        funnel = (ahead > -2) & (ahead < 45) & (dpp > PIPE_R + 6 + ahead * 0.6) & (dpp < PIPE_R + 40 + ahead * 0.6)
        h = np.where(funnel, np.maximum(h, Pp[0][1] + 2 * PIPE_R + 4 - ahead * 0.5), h)
    H, M_ = h.reshape(X.shape), mat.reshape(X.shape)
    PY = pool_y.reshape(X.shape)
    IP = in_pool.reshape(X.shape)
    Dmin = d.reshape(X.shape)
    tmat = {0: "concrete", 1: "ground", 2: "rock", 3: "rock", 4: "moss"}
    nz, nx = X.shape
    for i in range(nz - 1):
        for k in range(nx - 1):
            cs = ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))
            if min(Dmin[c] for c in cs) > MARGIN - 20:
                continue
            if any(IP[c] for c in cs):                       # poison surface: deadly
                yy = min(PY[c] for c in cs if IP[c])
                c4 = [(X[c], yy, Z[c]) for c in cs]
                uv = [(p_[0] / 30, p_[2] / 30) for p_ in c4]
                deadly.quad(c4[0], c4[3], c4[2], c4[1], "poison", cols=[[200, 130, 255, 255]] * 4, uvs=[uv[0], uv[3], uv[2], uv[1]])
            cell_m = [int(M_[c]) for c in cs]
            name = tmat[max(set(cell_m), key=cell_m.count)]
            v = lambda c: (X[c], H[c], Z[c])
            for tri in ((cs[0], cs[1], cs[2]), (cs[0], cs[2], cs[3])):
                T = np.array([v(c) for c in tri])
                if len(Pp):                                      # nothing inside the pipe volume
                    cen_ = T.mean(0)
                    dv_ = np.hypot(Pp[:, 0] - cen_[0], Pp[:, 2] - cen_[2])
                    kv_ = int(np.argmin(dv_))
                    if dv_[kv_] < PIPE_R + 12 and T[:, 1].min() < Pp[kv_, 1] + 2 * PIPE_R + 2 and T[:, 1].max() > Pp[kv_, 1] - 4:
                        continue
                n = np.cross(T[1] - T[0], T[2] - T[0])
                if n[1] < 0:
                    T = T[[0, 2, 1]]
                ny = abs(n[1]) / (np.linalg.norm(n) + 1e-9)
                shade = [int(np.clip(205 * (0.6 + 0.4 * ny ** 2), 90, 255)) for _p in T]
                solid.tri(*T, name, cols=[[s_, s_, s_, 255] for s_ in shade])

    n_egg_box = [0]
    # 4. factory hall: walls, roof, pipes, tanks, warning signs, vines; gate portals
    hp = dense(P[hall], 4.0, closed=False) if hall else np.zeros((0, 3))
    if len(hall):
        # the hall points are in two runs (start..gate and pipe end..start): build each as one line
        runs, cur = [], [hall[0]]
        for a, b in zip(hall, hall[1:]):
            if b == a + 1:
                cur.append(b)
            else:
                runs.append(cur)
                cur = [b]
        runs.append(cur)
        if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == len(P) - 1:
            runs = [runs[-1] + runs[0]] + runs[1:-1]
        for run in runs:
            pts = dense(P[run], 4.0, closed=False)
            hF, hS = frames(pts, closed=False)
            cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
            idx_ = np.arange(len(pts))

            def folds(q, i):                                     # inside the own hall further along (tight bend)
                dd2 = np.hypot(pts[:, 0] - q[0], pts[:, 2] - q[2])
                return bool(((dd2 < HALL_HALF - 1) & (np.abs(idx_ - i) > HALL_HALF / 4 + 3)).any())
            for i in range(len(pts) - 1):
                for sgn in (1, -1):
                    a, b = pts[i] + hS[i] * sgn * HALL_HALF, pts[i + 1] + hS[i + 1] * sgn * HALL_HALF
                    if folds((a + b) / 2 + (hS[i] + hS[i + 1]) / 2 * sgn * 3, i) or folds((a + b) / 2, i):
                        continue
                    for y0, y1, m in ((-1, 12, "metal"), (12, HALL_H, "wall")):
                        q = [(a[0], a[1] + y0, a[2]), (b[0], b[1] + y0, b[2]), (b[0], b[1] + y1, b[2]), (a[0], a[1] + y1, a[2])]
                        solid.quad(*(q if sgn > 0 else q[::-1]), m, uvs=[(cum[i] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, 0), (cum[i] / 20, 0)])
                L_, R_ = pts[i] + hS[i] * HALL_HALF, pts[i] - hS[i] * HALL_HALF
                L2, R2 = pts[i + 1] + hS[i + 1] * HALL_HALF, pts[i + 1] - hS[i + 1] * HALL_HALF
                solid.quad(*[(p_[0], p_[1] + HALL_H, p_[2]) for p_ in (L_, L2, R2, R_)], "roof")
            # Eggman everywhere (user 2026-12-02: "der klatscht sein Gesicht auf alles drauf")
            for i in range(2, len(pts) - 2, 5):
                for sgn in (1, -1):
                    w = pts[i] + hS[i] * sgn * (HALL_HALF - 0.4)
                    if folds(w + hS[i] * sgn * 3, i):
                        continue
                    kind = ("eggman", "eggsign", "egglogo", "eggsign2")[(i // 5) % 4]
                    emblem(deco, w + [0, 30 if kind in ("eggman", "egglogo") else 22, 0], -hS[i] * sgn, 16 if kind in ("eggman", "egglogo") else 10, kind)
                    n_egg_box[0] += 1
            for i in range(6, len(pts) - 6, 15):                 # Eggman on the floor (decal)
                c = pts[i] + [0, 0.15, 0]
                hh = 9.0
                corners = [c + hF[i] * a_ * hh + hS[i] * b_ * hh for a_, b_ in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
                deco.quad(*corners, "egglogo" if (i // 15) % 2 else "eggman", uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
                n_egg_box[0] += 1
            for i in range(3, len(pts) - 3, 7):                 # pipes along the walls, tanks, signs, vines
                for sgn in (1, -1):
                    w = pts[i] + hS[i] * sgn * (HALL_HALF - 3)
                    inward = -hS[i] * sgn
                    if folds(w + hS[i] * sgn * 6, i):
                        continue
                    if (i // 7) % 3 == 0:
                        prism(solid, w + [0, 0.5, 0], 2.5, HALL_H - 1, "pipe", "metal", k=8)
                    elif (i // 7) % 3 == 1:
                        prism(solid, w - hS[i] * sgn * 2 + [0, 0.5, 0], 5.0, 14, "tank", "metal", k=10)
                    else:
                        emblem(solid, w + hS[i] * sgn * 2.6 + [0, 16, 0], inward, 9, "danger" if (i // 7) % 2 else "warn")
                    a, b = w - hF[i] * 4 + inward * 0.4, w + hF[i] * 4 + inward * 0.4
                    deco.quad((a[0], w[1] + HALL_H - 18, a[2]), (b[0], w[1] + HALL_H - 18, b[2]), (b[0], w[1] + HALL_H, b[2]),
                              (a[0], w[1] + HALL_H, a[2]), "vine", uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            # gates at the ends: portal frames
            for e, f_dir in ((0, -1), (len(pts) - 1, 1)):
                q0, fe, se_ = pts[e], hF[e] * f_dir, hS[e]
                for sgn in (1, -1):
                    box(solid, q0 + se_ * sgn * (HALL_HALF + 3), 4, 4, HALL_H + 8, heading(fe), "stripes", "metal", y0=q0[1] - 1)
                l0, l1 = q0 + se_ * (HALL_HALF + 7) + [0, HALL_H, 0], q0 - se_ * (HALL_HALF + 7) + [0, HALL_H, 0]
                solid.quad(l0, l1, l1 + [0, 10, 0], l0 + [0, 10, 0], "stripes", uvs=[(0, 1), (6, 1), (6, 0), (0, 0)])
                emblem(deco, q0 + [0, HALL_H + 24, 0] + fe * 0.6, fe, 34, "eggman")      # huge Eggman over every gate
                emblem(deco, q0 + [0, HALL_H + 24, 0] - fe * 0.6, -fe, 34, "eggman")
                n_egg_box[0] += 2
                for sgn in (1, -1):                                  # Death Chamber Eggman statues at the gates
                    c = q0 + fe * 14 + se_ * sgn * (HALL_HALF + 14)
                    c[1] = q0[1] - 0.4
                    statue(solid, c, 30.0, heading(fe))
                    n_egg_box[0] += 1

    # 5. drain pipe: round tube along the pipe stretch (path ride up), poison stream at its mouth
    if len(pipe) > 1:
        tp = dense(P[[max(0, pipe[0] - 1)] + pipe + [min(len(P) - 1, pipe[-1] + 1)]], 4.0, closed=False)
        tF, tS = frames(tp, closed=False)
        K = 12
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(tp, axis=0), axis=1))])
        ring = lambda i, k: tp[i] + tS[i] * PIPE_R * math.cos(2 * math.pi * k / K) + np.array([0, PIPE_R * (1 + math.sin(2 * math.pi * k / K)) - 2, 0])
        for i in range(len(tp) - 1):
            for k in range(K):
                solid.quad(ring(i, k), ring(i, k + 1), ring(i + 1, k + 1), ring(i + 1, k), "pipe",
                           uvs=[(cum[i] / 24, k / K * 4), (cum[i] / 24, (k + 1) / K * 4), (cum[i + 1] / 24, (k + 1) / K * 4), (cum[i + 1] / 24, k / K * 4)])
        m0, mf = tp[0], -tF[0]                                  # mouth: poison pours out
        for sgn in (1, -1):                                     # portal round the mouth (Eggman's pipe)
            box(solid, m0 + tS[0] * sgn * (PIPE_R + 4), 4, 4, 2 * PIPE_R + 10, heading(mf), "stripes", "metal", y0=m0[1] - 4)
        l0, l1 = m0 + tS[0] * (PIPE_R + 8) + [0, 2 * PIPE_R, 0], m0 - tS[0] * (PIPE_R + 8) + [0, 2 * PIPE_R, 0]
        solid.quad(l0, l1, l1 + [0, 10, 0], l0 + [0, 10, 0], "stripes", uvs=[(0, 1), (6, 1), (6, 0), (0, 0)])
        emblem(deco, m0 + [0, 2 * PIPE_R + 22, 0] + mf * 1.5, mf, 20, "eggman")
        a, b = m0 - tS[0] * PIPE_R * 0.7 + mf * 2, m0 + tS[0] * PIPE_R * 0.7 + mf * 2
        deco.quad((a[0], a[1] - 12, a[2]), (b[0], b[1] - 12, b[2]), (b[0], b[1] + 2, b[2]), (a[0], a[1] + 2, a[2]), "poisonfall",
                  cols=[[210, 140, 255, 255]] * 4, uvs=[(0, 2), (1, 2), (1, 0), (0, 0)])
        route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in P[pipe]], "radius": 22, "orient": "upright"}]

    # 6. forest: giant trees (bark trunk, leaf crown) off the road, one in the fork island; poison falls
    keep = np.concatenate([dense(P, 4.0)] + [dense(f_, 4.0, closed=False) for f_ in forks] + [dense(np.array(s_["pts"]), 4.0, closed=False) for s_ in shortcuts])
    n_tree = 0

    def tree(c, r, hgt):
        prism(solid, c - [0, 2, 0], r, hgt, "bark", "leaves", k=10)
        crown = c + [0, hgt, 0]
        for kk in range(9):
            a0, a1 = 2 * math.pi * kk / 9, 2 * math.pi * (kk + 1) / 9
            R2 = r * 3.2
            p0 = crown + [R2 * math.cos(a0), -r * 0.8, R2 * math.sin(a0)]
            p1 = crown + [R2 * math.cos(a1), -r * 0.8, R2 * math.sin(a1)]
            solid.tri(p0, p1, crown + [0, r * 1.6, 0], "leaves")
            solid.tri(p1, p0, crown + [0, -r * 0.4, 0], "leaves")
    for fk in forks:
        mid_main = P[int(np.argmin(np.linalg.norm(P - fk[len(fk) // 2], axis=1)))]
        c = (fk[len(fk) // 2] + mid_main) / 2
        c[1] = ground_at(X, Z, H, c[0], c[2])
        r = max(6.0, min(16.0, np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) - ROAD_HALF - 4))
        tree(c, r, 90)
        n_tree += 1
    for i in range(0, len(P), 3):
        if parts[i] != 2 or rng.random() < 0.35:
            continue
        sgn = rng.choice([-1, 1])
        c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(22, 60))
        r = rng.uniform(6, 12)
        if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < ROAD_HALF + r + 6:
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2])
        tree(c, r, rng.uniform(55, 100))
        n_tree += 1
    # yard: containers and ruins (Prison Island), also as obstacles in the open field
    # removed by the user 2026-12-13 (CPU riders got stuck on it, Storm/Amy near P41): centre in level units
    BOX_WEG = ((632.7, 368.7),)
    n_box = 0
    for c, r, kind in obst:
        if kind == "ruin":
            c[1] = ground_at(X, Z, H, c[0], c[2])
            for dx in (-1, 1):
                box(solid, c + [dx * r * 0.45, 0, 0], r * 0.4, 6, 13, float(rng.uniform(0, 90)), "container", "metal")
                n_box += 1
    for o in opens:
        for _ in range(60):
            if n_box >= 22:
                break
            jj = int(rng.integers(o["ia"] + 2, o["ib"] - 1))
            hwj = o["half"][jj - o["ia"]] / SC
            off = rng.uniform(-hwj + 10, hwj - 10)
            c = P[jj] + S[jj] * off
            if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < 14:
                continue
            c[1] = ground_at(X, Z, H, c[0], c[2])
            bx = (rng.uniform(5, 9), rng.uniform(3, 5), rng.uniform(6, 12), float(rng.uniform(0, 180)))  # rng order unchanged
            if not any(math.hypot(c[0] - wx, c[2] - wz) < 6 for wx, wz in BOX_WEG):
                box(solid, c, *bx, "container", "metal")
            n_box += 1

    # plants everywhere (user 2026-12-02: "viel mehr Pflanzen, die überall sein sollen", no collision)
    n_plant = [0]

    def plant(c, size, kind=None):
        kind = kind or rng.choice(["fan", "leafy", "fern", "banana", "fern", "leafy"])
        a0 = float(rng.uniform(0, math.pi))
        if kind in ("fern",):                                    # crossed billboards (half of the sheet)
            u0 = 0.5 if rng.random() < 0.6 else 0.0
            for a in (a0, a0 + math.pi / 2):
                dv = np.array([math.cos(a), 0, math.sin(a)]) * size * 0.5
                deco.quad(c - dv, c + dv, c + dv + [0, size, 0], c - dv + [0, size, 0], kind, uvs=[(u0, 1), (u0 + 0.5, 1), (u0 + 0.5, 0), (u0, 0)])
        else:                                                    # leaves round a stem, tilted outwards
            nl = 5 if kind != "banana" else 4
            for k in range(nl):
                a = a0 + 2 * math.pi * k / nl
                dv = np.array([math.cos(a), 0, math.sin(a)])
                sd = np.array([-dv[2], 0, dv[0]]) * size * 0.28
                base, tip = c + [0, size * 0.1, 0], c + dv * size * 0.8 + [0, size * 0.75, 0]
                deco.quad(base - sd, base + sd, tip + sd, tip - sd, kind, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        n_plant[0] += 1
    keep_p = np.concatenate([dense(P, 3.0)] + [dense(f_, 3.0, closed=False) for f_ in forks])
    def free_spot(c, r):
        return np.min(np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])) > r
    for i in range(len(P)):                                      # dense along every road edge outside
        if i in pipe or i in hall:
            continue
        for sgn in (1, -1):
            for _ in range(2 if parts[i] == 2 else 1):
                c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(2, 22)) + F[i] * rng.uniform(-10, 10)
                if not free_spot(c, ROAD_HALF + 1):
                    continue
                c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.3
                plant(c, float(rng.uniform(5, 13)))
    for _ in range(900):                                         # slopes, forest floor, yard cracks
        c = np.array([rng.uniform(lo[0], hi[0]), 0.0, rng.uniform(lo[1], hi[1])])
        dd_ = np.min(np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2]))
        if dd_ < ROAD_HALF + 3 or dd_ > 150:
            continue
        gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
        if 0 <= gi < IP.shape[0] and 0 <= gk < IP.shape[1] and IP[gi, gk]:
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.3
        plant(c, float(rng.uniform(6, 18)))
    for i in range(0, len(hp), 3):                               # hall: bushes at the wall foot, ivy up the walls
        pass
    if len(hall):
        hpts = dense(P[hall], 4.0, closed=False)
        hFF, hSS = frames(hpts, closed=False)
        for i in range(0, len(hpts), 2):
            for sgn in (1, -1):
                w = hpts[i] + hSS[i] * sgn * (HALL_HALF - 2.5)
                if not free_spot(w, ROAD_HALF + 2):                  # tight bend: the wall line lies on the road
                    continue
                if rng.random() < 0.6:
                    plant(w + [0, 0, 0], float(rng.uniform(4, 9)))
                if rng.random() < 0.45:
                    a, b = w - hFF[i] * 5 + hSS[i] * sgn * 2.1, w + hFF[i] * 5 + hSS[i] * sgn * 2.1
                    hh = float(rng.uniform(10, 30))
                    deco.quad(a, b, b + [0, hh, 0], a + [0, hh, 0], "ivy", uvs=[(0, hh / 10), (1, hh / 10), (1, 0), (0, 0)])
                    n_plant[0] += 1
    if len(Pp):                                                  # the pipe mound overgrown
        for _ in range(120):
            k = int(rng.integers(0, len(Pp)))
            a = float(rng.uniform(0.15, 0.85)) * math.pi
            pF_, pS_ = frames(Pp, closed=False)
            c = Pp[k] + pS_[k] * math.cos(a) * (PIPE_R + rng.uniform(8, 30))
            c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.3
            plant(c, float(rng.uniform(6, 14)))
    # jungle outside (user 2026-12-02: "für einen Dschungel ist mir draußen zu wenig los"): Green Forest's
    # giant trunks (stg03D 99 / 103) with its leaf dome (31) as crown, hanging leaf clumps (12), vine arcs
    # (133 / 38) over the road, tall flowering plants (278 / 280 / 283) - baked, no collision
    gf = "_sa2b/models/stg03D"
    gfm = json.load(open(os.path.join(bk.LIB, gf + ".json")))["models"]

    def gf_place(idx, c, height, yaw, axis_h=None):
        b = gfm[idx]["bbox"]
        hgt = b[4] - b[1]
        sc_ = height * SC / max(hgt, 1e-6)
        pid = "gf_%d" % idx
        pieces[pid] = {"kind": "model", "name": "Green-Forest-Teil %d" % idx, "archive": gf, "index": idx,
                       "texmap": "_sa2b/texmap.json", "game": "sa2b"}
        placed.append({"piece": pid, "pos": [float(c[0] * SC), float(c[1] * SC - b[1] * sc_), float(c[2] * SC)], "yaw": float(yaw),
                       "pitch": 0, "roll": 0, "scale": round(float(sc_), 4), "nocoll": True})
        return sc_
    n_gtree = 0
    forest_pts = [i for i in range(len(P)) if parts[i] == 2]
    trunks = []
    for _ in range(3000):
        if n_gtree >= 30:
            break
        i = int(rng.choice(forest_pts)) if forest_pts else 0
        c = P[i] + S[i] * rng.choice([-1, 1]) * rng.uniform(ROAD_HALF + 30, ROAD_HALF + 140)
        if not free_spot(c, ROAD_HALF + 26):
            continue
        if any(math.hypot(c[0] - t[0], c[2] - t[2]) < 55 for t in trunks):
            continue
        gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
        if not (0 <= gi < IP.shape[0] and 0 <= gk < IP.shape[1]) or IP[gi, gk]:
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 4.0
        hgt = float(rng.uniform(150, 250))
        gf_place(int(rng.choice([99, 103])), c, hgt, float(rng.uniform(0, 360)))
        gf_place(31, c + [0, hgt - 40, 0], 70.0 * float(rng.uniform(0.8, 1.2)), float(rng.uniform(0, 360)))   # crown
        if rng.random() < 0.35:
            gf_place(12, c + [rng.uniform(-30, 30), hgt - 120, rng.uniform(-30, 30)], 60.0, float(rng.uniform(0, 360)))
        trunks.append(c)
        n_gtree += 1
    n_arc = 0
    for i in forest_pts[5::9]:                                   # vine arcs high over the road
        c = P[i].copy()
        gf_place(int(rng.choice([133, 38])), c + [0, 34, 0], 70.0, heading(S[i]))
        n_arc += 1
    n_flower = 0
    for _ in range(600):
        if n_flower >= 0:                                       # budget: flowering plants left out (79k triangles, 134 textures)
            break
        i = int(rng.choice(forest_pts)) if forest_pts else 0
        c = P[i] + S[i] * rng.choice([-1, 1]) * rng.uniform(ROAD_HALF + 6, ROAD_HALF + 60)
        if not free_spot(c, ROAD_HALF + 5):
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.5
        gf_place(int(rng.choice([278, 280, 283])), c, float(rng.uniform(20, 45)), float(rng.uniform(0, 360)))
        n_flower += 1
    for _ in range(300):                                         # and many more small plants in the forest
        i = int(rng.choice(forest_pts)) if forest_pts else 0
        c = P[i] + S[i] * rng.choice([-1, 1]) * rng.uniform(ROAD_HALF + 1, ROAD_HALF + 90) + F[i] * rng.uniform(-12, 12)
        if not free_spot(c, ROAD_HALF + 1):
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.3
        plant(c, float(rng.uniform(5, 16)))
    print(f"Pflanzen: {n_plant[0]}, Riesenbäume: {n_gtree}, Rankenbögen: {n_arc}, Blütenpflanzen: {n_flower}, "
          f"Eggman-Motive: {n_egg_box[0]}, Giftpfützen: {n_puddle}")
    # real Egg Factory pieces (user 2026-12-02: "ähnelt Egg Factory nicht"): the reactor tower next to the
    # factory, rows of lying tanks round the yard - cut from the original level, on the ground, clear of roads
    def place_ef(box_, c, yaw):
        pos, uv, col, names, _tex, _sz, src_i = ef_piece(box_)
        cs_, sn_ = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        pl = solid.platzierung()
        for ti, T, U, Cc, nm in zip(src_i, pos, uv, col, names):
            if nm in solid.names:
                solid.tri(*[(c[0] + q[0] * cs_ + q[2] * sn_, c[1] + q[1], c[2] - q[0] * sn_ + q[2] * cs_) for q in T], nm, cols=Cc.tolist(), uvs=U,
                          src=("original_03_egg_factory", int(ti), pl))
    keep_all = np.concatenate([dense(P, 4.0)] + [dense(np.array(s_["pts"]), 4.0, closed=False) for s_ in shortcuts] + [dense(f_, 4.0, closed=False) for f_ in forks])
    n_ef = 0
    # the reactor tower right behind the pipe mouth, on the mound - seen when driving at the mouth (user)
    if len(Pp):
        k_ = int(len(Pp) * 0.62)
        c = Pp[k_].copy()
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 2.0
        place_ef(EF_REACTOR, c, heading(Pp[k_ + 1] - Pp[k_]) if k_ + 1 < len(Pp) else 0.0)
        n_ef += 1
    targets = [(EF_TANKS, 30.0, 2)]
    gate = hp[len(hp) // 2] if len(hp) else P[0]
    for box_, need, count in targets:
        placed_ = 0
        for _ in range(4000):
            if placed_ >= count:
                break
            c = gate + np.array([rng.uniform(-320, 320), 0, rng.uniform(-320, 320)]) if box_ is EF_REACTOR else                 P[int(rng.integers(0, len(P)))] + np.array([rng.uniform(-150, 150), 0, rng.uniform(-150, 150)])
            if box_ is EF_TANKS and parts[int(np.argmin(np.linalg.norm(P - c, axis=1)))] != 1:
                continue
            if np.min(np.hypot(keep_all[:, 0] - c[0], keep_all[:, 2] - c[2])) < need + ROAD_HALF:
                continue
            gi, gk = int((c[2] - Z[0, 0]) / GRID), int((c[0] - X[0, 0]) / GRID)
            if not (0 <= gi < IP.shape[0] and 0 <= gk < IP.shape[1]) or IP[gi, gk]:
                continue
            c[1] = ground_at(X, Z, H, c[0], c[2]) - 1.0
            place_ef(box_, c, float(rng.uniform(0, 360)))
            placed_ += 1
            n_ef += 1
    print(f"Egg-Factory-Bauteile: {n_ef}")

    # 7. road band (none in the pipe, none through the open field), fork roads, power roads
    Pd = dense(P, 6.0)
    _dd, near_i = nearest(Pd, P)
    skip_d = road_skip(P * SC, parts)[near_i]
    for o in opens:
        skip_d |= (near_i > o["ia"]) & (near_i < o["ib"] - 1)
    zone_mat = [int(parts[j]) for j in near_i]
    band = dt.road_band(Pd * SC, zone_mat, skip=skip_d, rail=0)
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for fk in forks:
        fb = dt.road_band(fk * SC - [0, 0.05 * SC, 0], [0] * len(fk), closed=False, rail=0)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), "moss", uvs=U)
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), "metal", uvs=U)

    # 8. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["stripes"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for p, f, chain in fly_chains:
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    # power: several rows of breakable tanks along each power road (air per broken object, user)
    n_pow = 0
    for seg in roads:
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        Dmain = dense(P, 3.0)
        dist = nearest(seg, Dmain)[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for dd_ in np.arange(sL[i0], sL[-1] - 30, 28.0)[:4]:
            i = int(np.searchsorted(sL, dd_))
            for o in np.linspace(-110 / SC + 3, 110 / SC - 3, 6):
                objects.append({"type": POWER_OBJ, "pos": (seg[i] + sS[i] * o + [0, 1.5, 0]).tolist(), "yaw": heading(sF[i]), "variant": 0, "par": [1.0, 1.0, 0.0]})
                n_pow += 1
    # tanks along the main road (Babylon Guardian style): small groups at the edges
    busy = [(course_d(np.array(r_["p"]) / SC) - 30, course_d(np.array(r_["p"]) / SC) + 40) for r_ in ramps]
    if pipe:
        busy.append((course_d(P[pipe[0]], P[pipe[0]][1]) - 10, course_d(P[pipe[-1]], P[pipe[-1]][1]) + 20))
    for sh in shortcuts:
        d1, d2 = course_d(np.array(sh["pts"][0]), sh["pts"][0][1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)
    for dd in np.arange(200, total_r - 120, 170.0):
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        sgn = 1 if int(dd / 170) % 2 else -1
        for k in range(4):
            q = at(dd + k * 6) + s * sgn * (ROAD_HALF - 5 - (k % 2) * 4) + [0, 1.5, 0]
            objects.append({"type": POWER_OBJ, "pos": q.tolist(), "yaw": heading(f), "variant": 0, "par": [1.0, 1.0, 0.0]})
            n_pow += 1
    # robots in the hall and the yard (native Egg Factory robots)
    n_rob = 0
    for i in hall[4:-4:9]:
        q = P[i] + S[i] * rng.uniform(-18, 18) + [0, 2.1, 0]
        objects.append({"type": ROBOT, "pos": q.tolist(), "yaw": heading(-F[i]), "variant": 10, "par": [15.0, 10.0, 3.0]})
        n_rob += 1
    for o in opens:                                           # robots on the island yard too
        for jj in range(o["ia"] + 3, o["ib"] - 2, 4):
            hwj = o["half"][jj - o["ia"]] / SC
            q = P[jj] + S[jj] * rng.uniform(-hwj * 0.6, hwj * 0.6) + [0, 2.1, 0]
            objects.append({"type": ROBOT, "pos": q.tolist(), "yaw": float(rng.uniform(-180, 180)), "variant": 10, "par": [15.0, 10.0, 3.0]})
            n_rob += 1
    # air stations
    n_pit = 0
    for frac in (0.12, 0.45, 0.70):
        x = next((x for x in sorted(np.arange(frac * total_r - 150, frac * total_r + 150, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, side, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * side + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    # rings (3 x 4 every 190), item boxes (middle = Air 50) every 210, dash panels
    for dd in np.arange(140, total_r - 80, 150.0):
        if not free(dd, dd + 30):
            continue
        for k in range(4):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(300, total_r - 80, 210.0):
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
    for k, fk in enumerate(forks):
        fF, fS = frames(fk, closed=False)
        for jj in (len(fk) // 3, 2 * len(fk) // 3):
            objects.append({"type": se.PANEL, "pos": (fk[jj] + [0, 0.2, 0]).tolist(), "yaw": heading(fF[jj]), "par": [200.0, 0.0, 0.0]})

    # 9. save meshes, pieces
    for mesh, fn in ((solid, "gelaende.npz"), (deco, "deko.npz"), (deadly, "gift.npz")):
        mesh.save(os.path.join(DIR, fn))
    lookup = {k: TEX[k] for k in SOLID}
    lookup.update(statue_tris()[4])
    lookup.update(ef_tex)
    pieces["gelaende"] = {"kind": "raw", "name": "Insel, Fabrikhalle, Rohr, Wald", "file": TRACK + "/gelaende.npz", "textures": [lookup[n_] for n_ in solid.names]}
    pieces["deko"] = {"kind": "raw", "name": "Ranken, Giftfälle", "file": TRACK + "/deko.npz", "textures": [TEX[k] for k in DECO]}
    pieces["gift"] = {"kind": "raw", "name": "Giftbecken (tödlich)", "file": TRACK + "/gift.npz", "textures": [TEX[k] for k in DEADLY]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn" or p_["piece"].startswith("gf_")]
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "deko", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    placed.append({"piece": "gift", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#70e070", "amount": 0.18}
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
    route["sky"] = "tag"
    route["sky_stage"] = 2                                      # Egg Factory has no sky group: Splash Canyon's day sky
    route["uv_scroll"] = {"tx_giftfall": [0.0, -6.0], "s0601_sa002": [0.5, 0.35]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(TEX[k]["name"] for k in DECO))
    ndead = bm.mark_flags(("s0601_sa002",), 4)
    # obstacles collide (user test 2026-12-02: "die Hindernisse auf dem Hof haben keine Kollision"): their
    # steep faces become walls in the export (flag 8) - only these, the rest of the scenery stays as it was
    nsolid = bm.mark_flags((TEX["container"]["name"], TEX["metal"]["name"], TEX["tank"]["name"], TEX["pipe"]["name"], TEX["stripes"]["name"]), 8)
    print(f"Hindernis-Kollision: {nsolid} Dreiecke markiert")
    nb = se.add_rail_bars(rails, SC, se.rail_style("warnung", TEX["stripes"]["url"], tile=1.2))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(2, DIR)
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Toxic Factory: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schiene, {ndead} tödliche Giftflächen, "
          f"Pfadfahrt {len(pipe)} Punkte, Rampen {[r_['type'] for r_ in ramps]}, {n_tree} Bäume, {n_box} Container, "
          f"{n_pow} Power-Tanks, {n_rob} Roboter, {n_pit // 2} Tankstellen, Objekte {n_obj}: "
          f"{', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
