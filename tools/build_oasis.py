"""Oasis Ruins (Desert region, third track): built from the course draft of tools/design_tracks.py
(user concept 2026-12-02): start in a Sand Ruins colosseum, out through the north gate onto an
open sand plaza, through the desert (dune forks: left or right round the dune), Sand Ocean ruins
as obstacles, down to the Dry Lagoon oasis, on the water into the whirlpool (path ride down a
Death Chamber hall with Eggman statues), back through Pyramid Cave tunnels and with a high jump
out of an open trench up into the colosseum. Many Eggman insignia (user).

    python tools/build_oasis.py

Built (all generated; editor objects are kept while route.json has "objects_auto": false):
  * road = continuous band without guard rails (the desert is open terrain), forks as own bands;
  * desert = height field: flat sand corridor along road / forks / plaza, steep dunes in between
    (the dune between two fork roads is the island you drive round);
  * colosseum: arena floor + ring wall with two gates, insignia, statues at the gates;
  * oasis lake with drivable water, a water tongue over the whirlpool to the path ride trigger,
    whirlpool funnel (scrolling water), shaft hall below with four Eggman statues;
  * Pyramid Cave tunnels (walls + ceiling) for the underground part and the Power shortcut, wall
    openings where they meet, insignia and pilasters on the walls;
  * shortcuts: Speed = grind rail over the drift bend, Fly = fly ramp + ring chain over the dunes,
    Power = side tunnel closed by a row of breakable statues / blocks (0x824 v1, Sand Ruins);
  * "weit" trick ramp + raised special path (when the desert has a fitting straight), "hoch"
    ramp at the end of the trench: the jump up into the colosseum;
  * rings (3 rows), item boxes, dash panels, type signs.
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
from build_moonlit import Mesh, dense, frames, nearest, wall_band, ground_at  # noqa: E402

NAME = "oasis_ruins"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
SR = "original_05_sand_ruins/tex/"
DL, SO, PC = "_sa2b/stg18/tex/", "_sa2b/stg21/tex/", "_sa2b/stg28/tex/"
TEX = {
    "sand": {"name": "st05b_y_town_sand_01", "url": SR + "st05b_y_town_sand_01.png"},
    "road": {"name": "st05_k_01", "url": SR + "st05_k_01.png"},
    "palmbark": {"name": "dz_dl_palmettotree128", "url": "_sa2b/textures/objtex_stg18/dz_dl_palmettotree128.png"},
    "fire": {"name": "oasis_flamme", "url": "oasis_ruins_bau/flamme.png"},   # st05b_t_25 with alpha from brightness
    "palmleaf": {"name": "dz_dl_palmetto_leaf128", "url": "_sa2b/textures/objtex_stg18/dz_dl_palmetto_leaf128.png"},
    "arena": {"name": "st05b_y_town_ground_01", "url": SR + "st05b_y_town_ground_01.png"},
    "colwall": {"name": "st05b_t_37", "url": SR + "st05b_t_37.png"},
    "colstone": {"name": "st05b_t_29", "url": SR + "st05b_t_29.png"},
    "grass": {"name": "kd_dl_kusa1", "url": DL + "kd_dl_kusa1.png"},
    "shore": {"name": "kd_dl_yuka1_vq", "url": DL + "kd_dl_yuka1_vq.png"},
    "pillar": {"name": "kd_so_hasira1", "url": SO + "kd_so_hasira1.png"},
    "ruin": {"name": "kd_so_kabe1", "url": SO + "kd_so_kabe1.png"},
    "ruintop": {"name": "kd_so_kabe2", "url": SO + "kd_so_kabe2.png"},
    "cave": {"name": "kd_pc_kabe1", "url": PC + "kd_pc_kabe1.png"},
    "frieze": {"name": "kd_pc_kabe5", "url": PC + "kd_pc_kabe5.png"},       # hieroglyph frieze
    "snakewall": {"name": "kd_pc_hebikabe1", "url": PC + "kd_pc_hebikabe1.png"},
    "relief": {"name": "kd_pc_fkabe2", "url": PC + "kd_pc_fkabe2.png"},      # Egyptian figures
    "gate": {"name": "kd_pc_mon1", "url": PC + "kd_pc_mon1.png"},
    "redpillar": {"name": "kd_pc_hasira3", "url": PC + "kd_pc_hasira3.png"},
    "beam": {"name": "kd_pc_hasira4", "url": PC + "kd_pc_hasira4.png"},
    "cavetop": {"name": "kd_pc_kabe3", "url": PC + "kd_pc_kabe3.png"},
    "cavefloor": {"name": "kd_pc_yuka3", "url": PC + "kd_pc_yuka3.png"},
    "pilaster": {"name": "kd_pc_hasira1", "url": PC + "kd_pc_hasira1.png"},
    "eggman": {"name": "kd_pc_hasira2", "url": PC + "kd_pc_hasira2.png"},     # red Eggman emblem
    "egglogo": {"name": "kd_pc_ami2", "url": PC + "kd_pc_ami2.png"},         # Eggman logo
    "water": {"name": "st02_water_00", "url": "_riders/textures/st02_Water_00.png"},
    "swirl": {"name": "st05_strudel", "url": "_riders/textures/st02_Water_00.png"},   # scrolling: whirlpool
    "drive": {"name": "st02_water_00f", "url": "_riders/textures/st02_Water_00.png"},
}
ROAD_TEX = [{"name": "st05_k_01", "url": SR + "st05_k_01.png"}, TEX["shore"], {"name": "kd_pc_yuka1", "url": PC + "kd_pc_yuka1.png"}]
SOLID = ["sand", "road", "palmbark", "frieze", "snakewall", "gate", "redpillar", "beam", "arena", "colwall", "colstone", "grass", "shore", "pillar", "ruin", "ruintop", "cave", "cavetop", "cavefloor", "pilaster"]
DECO = ["water", "swirl", "eggman", "egglogo", "pilaster", "palmleaf", "fire", "relief"]
DRIVE = ["drive"]

YW = 90.0                         # oasis water level (course on the water at 90.5)
ROAD_HALF = dt.ROAD_W / 2 / SC    # 30
ARENA_Y = 100.0
TRENCH_Y = 55.0                   # part 3 above this = open trench (below: tunnel)
TUN_H = 38.0                      # tunnel height
GRID = 20.0
MARGIN = 240.0
SLOPE = 30.0                      # dune flank width
UVS = 22.0
ITEM_H = 0.0
POWER_OBJ = 0x824                 # Sand Ruins breakable (variant 1: stone block 9 x 11 x 8, centred)
DECK_FROM, DECK_UP = 125.0, 20.0  # measured weit ramp (Splash Canyon 2026-12-02)


def flame_png():
    """the Sand Ruins fire is drawn additively (black background) - our torches get a copy whose alpha is
    the brightness. Derived from game pixels: recorded in abgeleitet.json (a recipe carries the step)"""
    import abgeleitet
    st = {"pfad": "flamme.png", "art": "flamme", "quelle": SR + "st05b_t_25.png"}
    abgeleitet.erzeugen(st, DIR)
    abgeleitet.merken(DIR, [st])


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
    """water (on the oasis to the whirlpool), ride (helix down), tunnel, trench -> index lists"""
    n = len(P)
    i_h = next(i for i in range(n) if parts[i] == 1 and P[i][1] < YW - 3)          # helix descent begins
    water = [i for i in range(n) if parts[i] == 1 and i < i_h and P[i][1] < YW + 2.5]
    i_end = next(i for i in range(i_h, n) if P[i][1] < P[:, 1].min() + 2.5)          # bottom of the helix
    ride = list(range(i_h - 1, i_end + 1))
    tunnel = [i for i in range(i_end, n) if P[i][1] <= TRENCH_Y]
    trench = [i for i in range(i_end, n) if P[i][1] > TRENCH_Y]
    return water, ride, tunnel, trench


def road_skip(Plevel, parts):
    P = np.asarray(Plevel, float) / SC
    water, ride, _t, _tr = zones(P, np.asarray(parts))
    m = np.zeros(len(P), bool)
    m[water + ride[:-1]] = True
    return m


def noise(x, z):
    return (0.5 + 0.5 * np.sin(x * 0.021 + 1.3) * np.cos(z * 0.017 + 0.4)) * 0.75 + 0.25 * (0.5 + 0.5 * np.sin(x * 0.05 + z * 0.043))


# ------------------------------------------------------------------ props
def prism(m, c, r, h, mat, cap, k=8, y0=None, rng=None, broken=False):
    """k-sided column on the ground c (Riders), height h; broken: slanted top"""
    y0 = c[1] - 3 if y0 is None else y0
    ang = np.linspace(0, 2 * np.pi, k, endpoint=False)
    tilt = rng.uniform(-0.35, 0.35, 2) * r if (broken and rng is not None) else (0, 0)
    bot = [(c[0] + r * math.cos(a), y0, c[2] + r * math.sin(a)) for a in ang]
    top = [(c[0] + r * math.cos(a), c[1] + h + tilt[0] * math.cos(a) + tilt[1] * math.sin(a), c[2] + r * math.sin(a)) for a in ang]
    for i in range(k):
        j = (i + 1) % k
        m.quad(bot[i], bot[j], top[j], top[i], mat, uvs=[(i / k * 2, 0), ((i + 1) / k * 2, 0), ((i + 1) / k * 2, h / 12), (i / k * 2, h / 12)])
    ctop = (c[0], max(p[1] for p in top), c[2])
    for i in range(k):
        m.tri(top[i], top[(i + 1) % k], ctop, cap)


def box(m, c, hx, hz, h, yaw, mat, top, y0=None):
    y0 = c[1] - 3 if y0 is None else y0
    cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    pts = [(c[0] + x * cs + z * sn, c[2] - x * sn + z * cs) for x, z in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz))]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        m.quad((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], c[1] + h, b[1]), (a[0], c[1] + h, a[1]), mat)
    m.quad(*[(p[0], c[1] + h, p[1]) for p in pts[::-1]], top)


_STATUE = None
_ARENA = None
ARENA_AX, ARENA_AZ = 100.0, 104.0          # Sand Ruins colosseum: oval half axes round the origin (Riders units)
# the original course crosses the colosseum diagonally, gate to gate (user 2026-12-02: "Die Mittellinie
# geht nicht auf das Tor"): entrance (33.1, 126.8) -> exit (-33.5, -129.1); our course runs +z
ARENA_IN, ARENA_OUT = np.array([33.1, 0.0, 126.8]), np.array([-33.5, 0.0, -129.1])
ARENA_MID = (ARENA_IN + ARENA_OUT) / 2
ARENA_ROT = -math.degrees(math.atan2(*(ARENA_OUT - ARENA_IN)[[0, 2]]))   # turn that maps the gate axis onto +z
ARENA_HALFLEN = float(np.linalg.norm((ARENA_OUT - ARENA_IN)[[0, 2]])) / 2
# lights / fires of the colosseum are drawn additively in the original (black background, no alpha):
# left out (user 2026-12-02: "Lassen wir es weg")
ARENA_SKIP = ("st05b_t_24", "st05b_t_25", "st05b_t_26", "st05b_t_32", "st05b_t_43")
LAUNCH = 0x2423                             # Sand Ruins arrow launcher (v0 launch, v1 gate, v2 target on the wall)
LAUNCH_PARTS = [(0, (51.1, 0.2, 194.7)), (1, (33.1, 0.0, 126.8)), (2, (24.2, 55.2, 89.5))]
LAUNCH_YAW = 194.5


def arena_to_world(q, C_A):
    """original colosseum coordinates -> ours (turned about the gate midpoint, centred on C_A)"""
    a = math.radians(ARENA_ROT)
    x, z = q[0] - ARENA_MID[0], q[2] - ARENA_MID[2]
    return (C_A[0] + x * math.cos(a) + z * math.sin(a), C_A[1] + q[1], C_A[2] - x * math.sin(a) + z * math.cos(a))


def arena_tris():
    """the original Sand Ruins colosseum (start of stage 5, oval round the origin, gates at z +-95..110,
    the original course runs from +z to -z) -> (pos, uv, col, texture names, textures)"""
    global _ARENA
    if _ARENA is None:
        L = bk.load_level("original_05_sand_ruins")
        C = L["pos"].mean(1)
        e = (C[:, 0] / ARENA_AX) ** 2 + (C[:, 2] / ARENA_AZ) ** 2
        ax = (ARENA_OUT - ARENA_IN) / np.linalg.norm(ARENA_OUT - ARENA_IN)
        rel = C - ARENA_MID
        along = rel[:, 0] * ax[0] + rel[:, 2] * ax[2]
        lat = rel[:, 0] * ax[2] - rel[:, 2] * ax[0]
        gate = (np.abs(lat) < 34) & (np.abs(along) < ARENA_HALFLEN + 18)       # both gate houses on the axis
        sel = ((e < 1.0) | gate) & (C[:, 1] > -12) & (C[:, 1] < 72)
        mats = L["meta"]["materials"]
        sel &= ~np.isin(L["mat"], [k for k, m in enumerate(mats) if m["texture"] in ARENA_SKIP])
        names = [mats[k]["texture"] for k in L["mat"][sel]]
        tex = {mats[k]["texture"]: {"name": mats[k]["texture"], "url": "original_05_sand_ruins/" + mats[k]["file"]}
               for k in set(L["mat"][sel]) if mats[k].get("file")}
        _ARENA = (L["pos"][sel].astype(float), L["uv"][sel].astype(float), L["col"][sel], names, tex, np.nonzero(sel)[0])
        print(f"Kolosseum (Original): {sel.sum()} Dreiecke, {len(tex)} Texturen")
    return _ARENA


def statue_tris():
    """Eggman statue of the Death Chamber hall (SA2B stg25, the one at z -316, facing +z):
    triangles normalised to bottom centre 0, height 1 -> (pos, uv, col, texture names)"""
    global _STATUE
    if _STATUE is None:
        L = bk.load_level("_sa2b/stg25")
        C = L["pos"].mean(1)
        sel = (np.abs(C[:, 0]) < 52) & (C[:, 1] > 104) & (C[:, 1] < 248) & (C[:, 2] > -354) & (C[:, 2] < -278)
        mats = L["meta"]["materials"]
        sel &= np.isin(L["mat"], [k for k, m in enumerate(mats) if m["texture"] in ("kd_dc_sekizo2", "kd_dc_gc162")])   # body + head
        pos = L["pos"][sel].astype(float)
        lo, hi = pos.reshape(-1, 3).min(0), pos.reshape(-1, 3).max(0)
        pos = (pos - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) / (hi[1] - lo[1])
        mats = L["meta"]["materials"]
        names = [mats[k]["texture"] for k in L["mat"][sel]]
        tex = {mats[k]["texture"]: {"name": mats[k]["texture"], "url": "_sa2b/stg25/" + mats[k]["file"]} for k in set(L["mat"][sel]) if mats[k].get("file")}
        _STATUE = (pos, L["uv"][sel].astype(float), L["col"][sel], names, tex, np.nonzero(sel)[0])
        print(f"Statue: {sel.sum()} Dreiecke, Höhe {hi[1] - lo[1]:.0f}, Breite {hi[0] - lo[0]:.0f}, Texturen {sorted(tex)}")
    return _STATUE


def statue(m, base, height, yaw):
    """Eggman statue standing on base, front towards heading yaw (degrees)"""
    pos, uv, col, names, _tex, src_i = statue_tris()
    cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    pl = m.platzierung()
    for ti, T, U, Cc, nm in zip(src_i, pos, uv, col, names):
        if nm not in m.names:
            continue
        q = []
        for p in T * height:
            q.append((base[0] + p[0] * cs + p[2] * sn, base[1] + p[1], base[2] - p[0] * sn + p[2] * cs))
        m.tri(*q, nm, cols=Cc.tolist(), uvs=U, src=("_sa2b/stg25", int(ti), pl))


def emblem(m, c, nrm, size, mat="eggman"):
    """square insignia quad centred on c facing along nrm (plan vector)"""
    n = np.array([nrm[0], 0, nrm[2]], float)
    n /= np.linalg.norm(n) + 1e-9
    t = np.array([n[2], 0, -n[0]])
    c = np.asarray(c, float) + n * 0.35
    h = size / 2
    a, b = c - t * h - [0, h, 0], c + t * h - [0, h, 0]
    m.quad(a, b, b + [0, size, 0], a + [0, size, 0], mat, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])


# ------------------------------------------------------------------ main
def main():
    flame_png()
    spec = dt.TRACKS[NAME]
    spec["road_tex"] = ROAD_TEX
    spec["road_skip"] = road_skip
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts, f_used = course()
    water, ride, tunnel, trench = zones(P, parts)
    for i in water:
        P[i][1] = YW + 0.5
        route["points"][i]["p"][1] = round(float((YW + 0.5) * SC + dt.LIFT), 2)
    # open field: the collision corridor is as wide as the field (else only ~30 round the ideal line had a
    # floor and invisible walls closed the field off - found 2026-12-02)
    for o in route.get("open", []):
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            hw_ = round(max(30.0, o["half"][k] / SC + 4), 1)
            route["points"][i]["wl"] = route["points"][i]["wr"] = hw_
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(5)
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

    solid, deco, drive = Mesh(SOLID + sorted(statue_tris()[4]) + sorted(set(arena_tris()[4]) - set(TEX[k]["name"] for k in SOLID))), Mesh(DECO), Mesh(DRIVE)
    desert = [i for i in range(len(P)) if parts[i] == 0 or (parts[i] == 1 and i < (water[0] if water else len(P)))]
    forks = [np.array(fk["pts"], float) / SC for fk in route.get("forks", [])]
    opens = route.get("open", [])
    # colosseum: between the north gate and the trench end
    gate_n = P[min(desert, key=lambda i: abs(P[i][2] - 140 * f_used) + (0 if parts[i] == 0 else 1e9))]
    # the original colosseum turned by 180 degrees (its course runs -z, ours +z): its exit gate is our
    # north gate, its entrance faces the trench
    C_A = np.array([0.0, ARENA_Y, float(gate_n[2]) - ARENA_HALFLEN])   # exit gate on our north gate
    R_A = ARENA_AX

    def arena_local(x, z):
        a = math.radians(ARENA_ROT)
        dx, dz = np.asarray(x) - C_A[0], np.asarray(z) - C_A[2]
        return ARENA_MID[0] + dx * math.cos(a) - dz * math.sin(a), ARENA_MID[2] + dx * math.sin(a) + dz * math.cos(a)

    def arena_e(x, z):
        lx, lz = arena_local(x, z)
        return (lx / ARENA_AX) ** 2 + (lz / ARENA_AZ) ** 2
    # whirlpool: centre + radius of the helix
    Hp = P[ride[1:-1]]
    # circle fit (the helix is only half a turn since 2026-12-02: the mean is not the centre)
    Am = np.c_[2 * Hp[:, 0], 2 * Hp[:, 2], np.ones(len(Hp))]
    cx, cz, c0 = np.linalg.lstsq(Am, Hp[:, 0] ** 2 + Hp[:, 2] ** 2, rcond=None)[0]
    HC = np.array([cx, Hp[:, 1].mean(), cz])
    HR = float(math.sqrt(c0 + cx * cx + cz * cz))
    SH_R = HR + ROAD_HALF + 4
    y_bot = float(P[ride[-1]][1])
    print(f"Kolosseum Mitte {C_A.round()}, Radius {R_A:.0f}; Strudel Radius {HR:.0f}, Schacht {SH_R:.0f}, Boden {y_bot:.0f}")

    # 1. shortcuts from the draft
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, carve, roads = [], [], [], [], [], []
    fly_lines = []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            # user 2026-12-02: "Schiene 1 liegt im Boden" - a straight chord between two dune
            # waves dips under the road in between: lift it 5 over every road / fork it crosses
            # (and over the dune cut beside it), then smooth
            ground_pts = np.concatenate([dense(P[[i for i in range(len(P)) if parts[i] == 0]], 3.0, closed=False)] +
                                        [dense(np.array(fk["pts"], float) / SC, 3.0, closed=False) for fk in route.get("forks", [])])
            dg, jg = nearest(pts, ground_pts)
            need = np.where(dg < ROAD_HALF + 12, ground_pts[jg, 1] + 5.0, -1e9)
            lift = np.maximum(pts[:, 1] + 1.0, need)
            for _ in range(3):                                          # envelope: no dips between
                lift = np.maximum(lift, np.convolve(np.pad(lift, 15, mode="edge"), np.ones(31) / 31, mode="valid"))
            lift[0], lift[-1] = pts[0, 1] + 1.0, pts[-1, 1] + 1.0
            k = np.arange(len(pts))
            ramp_in = np.clip(k / 15, 0, 1)                             # ends sit on the road
            ramp_out = np.clip((len(pts) - 1 - k) / 15, 0, 1)
            w = np.minimum(ramp_in, ramp_out)
            pts[:, 1] = (pts[:, 1] + 1.0) * (1 - w) + lift * w
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
            carve.append((pts, 12.0, -6.0))                    # dunes cut open under the rail
        elif sh["type"] == "fly":
            fly_lines.append((A, B))
            shortcuts.append({"type": "fly", "pts": [A.tolist(), B.tolist()], "half_width": 14})
        else:
            seg = dense(Sp, 2.0, closed=False)
            d0, d1 = course_d(seg[0], seg[0][1]), course_d(seg[-1], seg[-1][1])
            pre = [at(d0 - x) for x in np.arange(24.0, 0.0, -2.0)]
            post = [at(d1 + x) for x in np.arange(2.0, 24.1, 2.0)]
            seg = np.vstack([pre, seg, post])
            seg[:, 1] -= 0.05
            roads.append(seg)
            shortcuts.append({"type": "power", "pts": [seg[0].tolist(), seg[-1].tolist()], "half_width": 16})

    # 2. "weit" trick ramp + raised special path on a desert straight (like Moonlit Canyon)
    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)
    busy_sc = [(course_d(np.array(sh["pts"][0])) - 25, course_d(np.array(sh["pts"][-1])) + 25) for sh in shortcuts if sh["type"] != "power"]
    busy_sc += [(course_d(fk[0]) - 30, course_d(fk[-1]) + 30) for fk in forks]
    busy_sc += [(course_d(P[o["ia"]]) - 20, course_d(P[o["ib"]]) + 20) for o in opens]
    oasis_from = course_d(P[water[0]]) - 60 if water else total_r
    best = None
    for dd in np.arange(40, oasis_from - 300, 10.0):
        k = int(np.argmin(np.linalg.norm(P - at(dd), axis=1)))
        if parts[k] != 0 or any(x - 200 < dd < y + 20 for x, y in busy_sc):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 141, 20)) > 9:
            continue
        if max(turn(dd, dd + x) for x in range(20, 161, 20)) > 14:
            continue
        f0 = frame(dd)[1]
        A = at(dd) + f0 * DECK_FROM
        away = 0.0
        for d2 in np.arange(dd + 200, dd + 800, 5.0):
            if d2 + 40 > oasis_from or any(not (d2 + 40 < x or dd - 40 > y) for x, y in busy_sc):
                break
            v = at(d2) - A
            v[1] = 0
            along = float(v @ f0)
            lat = float(np.linalg.norm(v - f0 * along))
            away = max(away, lat)
            if along > 60 and away > 45 and lat < 45 and turn(dd, d2) < 30:
                saved = (d2 - dd - DECK_FROM) - math.hypot(along, lat) * 1.03
                if saved < 260 and (best is None or lat < best[3]):
                    best = (dd, d2, saved, lat)
    deck = []
    if best is not None:
        dd, d2, saved = best[:3]
        p0, f0, s0 = frame(dd)
        ramps.append({"p": (p0 * SC).tolist(), "heading": round(heading(f0), 1), "type": "FF", "auto": True, "id": "weit"})
        A = at(dd + DECK_FROM) + [0, DECK_UP, 0]
        A[0], A[2] = (p0 + f0 * DECK_FROM)[0], (p0 + f0 * DECK_FROM)[2]
        Bq, fB, _ = frame(d2)
        L = float(np.linalg.norm((Bq - A)[[0, 2]]))
        C1, C2 = A + f0 * L * 0.35, Bq - fB * L * 0.35
        for t in np.linspace(0, 1, max(12, int(L / 6))):
            q = (1 - t) ** 3 * A + 3 * (1 - t) ** 2 * t * C1 + 3 * (1 - t) * t ** 2 * C2 + t ** 3 * Bq
            q[1] = (A[1] - DECK_UP) * (1 - t) + Bq[1] * t + DECK_UP
            deck.append(q)
        deck = np.array(deck)
        n = len(deck)
        dF, dS = frames(deck, closed=False)
        for frac, kind in ((0.12, "ring100"), (0.25, "panel"), (0.4, "panel"), (0.55, "air"), (0.64, "panel")):
            i = int(frac * (n - 1))
            for o in ((0.0,) if kind == "ring100" else (-9.0, 0.0, 9.0)):
                q = deck[i] + dS[i] * o
                if kind == "panel":
                    objects.append({"type": se.PANEL, "pos": (q + [0, 0.2, 0]).tolist(), "yaw": heading(dF[i]), "par": [200.0, 0.0, 0.0]})
                else:
                    objects.append({"type": se.ITEM, "pos": (q + [0, ITEM_H, 0]).tolist(), "yaw": heading(dF[i]), "variant": 12 if kind == "ring100" else 4})
        lowc = dense(np.array([at(x) for x in np.arange(dd + DECK_FROM + 80, d2 + 60, 4.0)]), 3.0, closed=False)
        cut = next((i + 1 for i in range(int(0.64 * (n - 1)) + 1, n)
                    if np.min(np.hypot(lowc[:, 0] - deck[i][0], lowc[:, 2] - deck[i][2])) <= ROAD_HALF - 4), n)
        deck = deck[:cut]
        shortcuts.append({"type": "trick", "pts": deck.tolist(), "half_width": 16})
        carve.append((deck, 18.0, -7.0))                     # dunes stay below the deck
        print(f"Sonderweg: Rampe bei {dd:.0f}, {len(deck)} Punkte, spart ~{saved:.0f}")
    else:
        print("Sonderweg: keine passende Gerade in der Wüste")
    for old in json.load(open(os.path.join(DIR, "route.json"))).get("ramps", []):
        for r_ in ramps:
            if old.get("id") and old.get("id") == r_.get("id") and math.dist(old["p"], r_["p"]) < 40 * SC:
                r_["heading"], r_["p"] = old["heading"], old["p"]
    # fly ring chains (user test 2026-12-02: "Die Fly Abkürzung funktioniert nicht" - after the first three
    # rings the chain jumped 28 up over a dune and the rings were up to 70 apart): a smooth, flat line with
    # ~45 between the rings (Splash Canyon: 50-60), the dunes below are cut away instead
    fly_chains = []
    for A, B in fly_lines:
        p, f, s_ = frame(course_d(A))
        chain = [p + f * x + [0, hh, 0] for x, hh in se.fly_start_rings()]   # measured flight path (flugbahn.json)
        P3 = chain[-1]
        L = float(np.linalg.norm((B - P3)[[0, 2]]))
        n = max(3, int(round(L / 45.0)))
        C1 = P3 + f * L * 0.35
        curve = []
        for t in np.linspace(0, 1, 200):                       # evenly spaced by arc length (~45)
            q = (1 - t) ** 2 * P3 + 2 * (1 - t) * t * C1 + t * t * B
            q[1] = P3[1] + (B[1] + 14 - P3[1]) * t + 6 * math.sin(math.pi * t)   # end higher: dune feet at the landing
            curve.append(q)
        curve = np.array(curve)
        cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
        n = max(3, int(round(cl[-1] / 45.0)))
        for k in range(1, n + 1):
            chain.append(np.array([np.interp(cl[-1] * k / n, cl, curve[:, c]) for c in range(3)]))
        fly_chains.append((p, f, chain))
        carve.append((dense(np.array(chain), 4.0, closed=False), 26.0, -16.0))
    # trick ramps for air (user test 2026-12-02: "kaum Möglichkeiten die Luft aufzufüllen"): on flat
    # straights of the desert / trench, not on shortcuts, forks, the open field, the water or in a tunnel
    # (jumps would hit the vault), at least 450 apart; weit (type 5) and hoch (type 6) alternately
    no_ramp = list(busy_sc)
    no_ramp += [(course_d(A) - 60, course_d(A) + 200) for A, _B in fly_lines]
    if water:
        no_ramp.append((course_d(P[water[0]]) - 80, course_d(P[ride[-1]], P[ride[-1]][1]) + 40))
    if tunnel:                                                  # in the tunnel: not at the shaft, the Power junction, the mouth
        t0_, t1_ = course_d(P[tunnel[0]], P[tunnel[0]][1]), course_d(P[tunnel[-1]], P[tunnel[-1]][1])
        no_ramp.append((t0_ - 20, t0_ + 120))
        no_ramp.append((t1_ - 220, t1_ + 60))
        for sh in shortcuts:
            if sh["type"] == "power":
                for q_ in (sh["pts"][0], sh["pts"][-1]):
                    dq = course_d(np.array(q_), q_[1])
                    no_ramp.append((dq - 120, dq + 120))
    no_ramp.append((total_r - 260, total_r))                  # launcher run-up / colosseum
    no_ramp.append((0, 90))
    trick_at = []
    for dd in np.arange(100.0, total_r - 300, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in no_ramp) or any(abs(dd - x) < 450 for x in trick_at):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 9:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 16:
            continue
        trick_at.append(dd)
        if len(trick_at) >= 5:
            break
    for k, dd in enumerate(trick_at):
        pr, fr, _sr = frame(dd)
        ramps.append({"p": (pr * SC).tolist(), "heading": round(heading(fr), 1), "type": "FF" if k % 2 == 0 else "BF",
                      "auto": True, "id": "trick%d" % k})
    print(f"Trickrampen: {len(trick_at)} bei {[round(x) for x in trick_at]}")
    tun_pts = P[tunnel] if tunnel else np.zeros((0, 3))
    ramp_halls = [at(dd) for dd in trick_at if len(tun_pts) and np.min(np.linalg.norm(tun_pts - at(dd), axis=1)) < 30]
    if os.environ.get("RAMP_DEBUG"):
        for dd in np.arange(100.0, total_r - 300, 50.0):
            blk = [round(a_) for a_, b_ in no_ramp if a_ - 20 < dd < b_ + 20]
            hgt = max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20))
            trn = max(turn(dd, dd + x) for x in range(20, 121, 20))
            print(f"  {dd:5.0f} belegt {blk} Höhe {hgt:4.1f} Kurve {trn:4.1f}")
    for old in json.load(open(os.path.join(DIR, "route.json"))).get("ramps", []):
        for r_ in ramps:
            if old.get("id", "").startswith("trick") and old.get("id") == r_.get("id") and math.dist(old["p"], r_["p"]) < 40 * SC:
                r_["heading"], r_["p"] = old["heading"], old["p"]
    # the jump into the colosseum: Sand Ruins' own arrow launcher (object 0x2423, three parts placed like
    # in the original relative to the colosseum; user 2026-12-02: "mit einem Pfeil aus der Ruine in das
    # Kolosseum geschossen"); a 100-ring box on the wall where the full charge lands
    launch = []
    for var, q in LAUNCH_PARTS:
        launch.append({"type": LAUNCH, "variant": var, "pos": [round(v, 2) for v in arena_to_world(q, C_A)],
                       "yaw": round((LAUNCH_YAW + ARENA_ROT) % 360, 1), "par": [0.0, 0.0, 0.0]})
    wall_box = arena_to_world((21.7, 57.3, 80.0), C_A)

    # 3. terrain: desert height field (corridors flat, dunes between), arena, lake
    Dm = dense(P[desert], 4.0, closed=False) if desert else np.zeros((0, 3))
    cons, chalf = [Dm], [np.full(len(Dm), ROAD_HALF + 4)]
    if opens:                                    # plaza: wider corridor (half per course point)
        _d, jd = nearest(Dm, P)
        hw = np.full(len(Dm), ROAD_HALF + 4)
        soft0 = np.zeros(len(Dm), bool)
        for o in opens:
            half = np.array(o["half"]) / SC
            for q, j in enumerate(jd):
                if o["ia"] <= j <= o["ib"]:
                    hw[q] = max(hw[q], half[j - o["ia"]] + 4)
                    soft0[q] = half[j - o["ia"]] > ROAD_HALF + 20
        chalf[0] = hw
    for fk in forks:
        Fd = dense(fk, 4.0, closed=False)
        cons.append(Fd)
        chalf.append(np.full(len(Fd), ROAD_HALF + 4))
    Tr = dense(P[trench], 3.0, closed=False) if len(trench) > 1 else np.zeros((0, 3))
    cons.append(Tr)
    chalf.append(np.full(len(Tr), ROAD_HALF + 1))
    Q = np.concatenate(cons)
    Qh = np.concatenate(chalf)
    Qs = np.concatenate([soft0 if opens else np.zeros(len(Dm), bool)] + [np.zeros(len(c), bool) for c in cons[1:]])
    Tu = dense(P[tunnel], 3.0, closed=False) if len(tunnel) > 1 else np.zeros((0, 3))
    Wd = dense(P[[max(0, water[0] - 1)] + water + [ride[0]]], 3.0, closed=False) if water else np.zeros((0, 3))
    allc = np.concatenate([Q[:, [0, 2]], P[ride][:, [0, 2]], C_A[None, [0, 2]]])
    lo, hi = allc.min(0) - MARGIN, allc.max(0) + MARGIN
    # fine grid (half the step): along the driving area the terrain is meshed at this resolution, away
    # from it every second point (user 2026-12-05: "Der Boden ist in Stücke zerhackt")
    X, Z = np.meshgrid(np.arange(lo[0], hi[0] + 2 * GRID, GRID / 2), np.arange(lo[1], hi[1] + 2 * GRID, GRID / 2))
    if X.shape[0] % 2 == 0:
        X, Z = X[:-1], Z[:-1]
    if X.shape[1] % 2 == 0:
        X, Z = X[:, :-1], Z[:, :-1]
    V = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], 1)
    d, j = nearest(V, Q)
    d_line = nearest(V, dense(P, 4.0))[0]                         # distance to the ideal line itself
    yq, half = Q[j, 1], Qh[j]
    soft = Qs[j]
    t = np.clip((d - half) / np.where(soft, 75.0, SLOPE), 0, 1)       # open field: gentle sand slopes at its rim
    t = t * t * (3 - 2 * t)
    dune = (38 + 34 * noise(V[:, 0], V[:, 2])) * np.where(soft, 0.7, 1.0)
    h = yq - 0.4 + dune * t
    # obstacles in the open field (sketch units in the draft): steep dune hills on the straight
    # lines - nobody can just follow the ideal line (user 2026-12-02)
    obst = []
    # keep obstacles off the ideal line AND out from under the fly ring chains (user test 2026-12-02: a
    # Sand Ocean ruin 169 high stood under rings at 140 - flying riders hit its pillars)
    Kp = np.concatenate([Dm] + [dense(np.array(ch_), 4.0, closed=False) for _p, _f, ch_ in fly_chains])
    for ox, oz, orad, kind in dt.TRACKS[NAME].get("obstacles", []):
        c = np.array([ox * f_used, 0.0, oz * f_used])
        r = orad * f_used
        for _try in range(60):                                   # too close to the ideal line / a chain: push it aside
            dd_ = np.hypot(Kp[:, 0] - c[0], Kp[:, 2] - c[2])
            k_ = int(np.argmin(dd_))
            if dd_[k_] >= r + 14:
                break
            away = (c - Kp[k_])[[0, 2]]
            away = away / (np.linalg.norm(away) + 1e-9) if np.linalg.norm(away) > 0.5 else np.array([1.0, 0.0])
            c[0] += away[0] * 4
            c[2] += away[1] * 4
        dmin = float(np.min(np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2])))
        if dmin < r + 14:
            print(f"Hindernis {kind} bei {c[[0, 2]].round()} zu nah an der Ideallinie ({dmin:.0f}) - übersprungen")
            continue
        c[1] = float(Dm[np.argmin(np.hypot(Dm[:, 0] - c[0], Dm[:, 2] - c[2]))][1])
        obst.append((c, r, kind))
        if kind == "dune":
            do = np.hypot(V[:, 0] - c[0], V[:, 2] - c[2])
            u = np.clip(1 - do / r, 0, 1)
            hill = c[1] - 0.4 + (34 + 10 * noise(V[:, 0] + 50, V[:, 2])) * np.minimum(1, u * 1.8) ** 0.8
            h = np.where(do < r, np.maximum(h, hill), h)
    mat = np.where(t < 0.02, 0, 1)                              # 0 corridor, 1 dune
    for pts, hc, dy in carve:                                    # under rails / the special deck
        dc, jc = nearest(V, np.asarray(pts))
        cut = np.asarray(pts)[jc, 1] + dy
        # only outside the driving corridors (user test 2026-12-02: the cut made a pit right where the
        # fly ramp / the rail start on the road - "der Boden stürzt dort ab")
        # ... but inside the wide open sand field the whole field counts as corridor: dunes there stood
        # in the flight path (user test 2026-12-02: "das Fliegen über die Dünen funktioniert noch immer
        # nicht" - a dune 169 high under rings at 140) -> there only the ideal line itself is kept
        off_road = (d > half + 3) | ((half > ROAD_HALF + 10) & (d_line > ROAD_HALF + 4))
        h = np.where(off_road & (dc < hc), np.minimum(h, cut), np.where(off_road & (dc < hc + 15), np.minimum(h, cut + (dc - hc) * 2.5), h))
    if len(Tu):                                                  # rock stays above the tunnels
        dt_, jt = nearest(V, Tu)
        dtr = nearest(V, Tr)[0] if len(Tr) else np.full(len(V), 1e9)
        # mouth plane (user 2026-12-02: sand in front of the exit): rock only BEHIND the opening
        m_dir = Tu[-1] - Tu[-4]
        m_dir = m_dir[[0, 2]] / (np.linalg.norm(m_dir[[0, 2]]) + 1e-9)
        behind = (V[:, 0] - Tu[-1][0]) * m_dir[0] + (V[:, 2] - Tu[-1][2]) * m_dir[1] < -3.0
        over = (dt_ < ROAD_HALF + 12) & (dt_ < dtr) & behind
        h = np.where(over, np.maximum(h, Tu[jt, 1] + TUN_H + 4), h)
    if len(Tr):                                                  # trench: no sand above its floor
        dtr2, jtr = nearest(V, Tr)
        h = np.where(dtr2 < ROAD_HALF + 1, np.minimum(h, Tr[jtr, 1] - 0.4), h)
    # tunnel volume (user 2026-12-02: "Kannst du den Abschnitt nicht irgendwie ausschneiden?"): terrain
    # triangles inside a tunnel (plan within its widest half, height between floor and vault) are cut out
    Tvol = np.concatenate([Tu] + [dense(sg, 3.0, closed=False) for sg in roads]) if len(Tu) else np.zeros((0, 3))
    da = np.hypot(V[:, 0] - C_A[0], V[:, 2] - C_A[2])           # flat apron round the colosseum
    ea = arena_e(V[:, 0], V[:, 2])
    in_arena = ea < 1.25
    if len(Tr):
        in_arena &= nearest(V, Tr)[0] > ROAD_HALF + 1
    h = np.where(in_arena, ARENA_Y - 0.4, h)
    mat = np.where(in_arena, 2, mat)
    dh_ = np.hypot(V[:, 0] - HC[0], V[:, 2] - HC[2])             # oasis lake round the whirlpool
    dw = nearest(V, Wd)[0] if len(Wd) else np.full(len(V), 1e9)
    LAKE = np.minimum(dh_ - (SH_R + 30), dw - 45)
    bed = YW - 8
    h = np.where(LAKE < 0, bed, np.where(LAKE < 26, np.minimum(h, bed + (np.maximum(h, YW + 4) - bed) * (LAKE / 26)), h))
    mat = np.where(LAKE < 0, 3, np.where(LAKE < 26, 4, mat))     # 3 under water, 4 grass shore
    H, Mt = h.reshape(X.shape), mat.reshape(X.shape)
    Dmin = np.minimum(d, np.minimum(da, dh_)).reshape(X.shape)
    LK, DH = LAKE.reshape(X.shape), dh_.reshape(X.shape)
    EA = ea.reshape(X.shape)
    nz, nx = X.shape
    tmat = {0: "sand", 1: "sand", 2: "arena", 3: "shore", 4: "grass"}
    DR = d.reshape(X.shape) - half.reshape(X.shape)              # distance beyond the corridor edge
    # coarse cells (2x2 fine cells); near the driving area (corridor + dune flank) every fine cell is
    # meshed, elsewhere the coarse cell - with the midpoints of edges it shares with fine cells (fan
    # from its centre), so there are no cracks between fine and coarse terrain
    ncz, ncx = (nz - 1) // 2, (nx - 1) // 2
    fine = np.zeros((ncz, ncx), bool)
    for i in range(ncz):
        for k in range(ncx):
            fine[i, k] = DR[2 * i:2 * i + 3, 2 * k:2 * k + 3].min() < SLOPE + 8

    def emit(poly, centre=None):
        """poly: fine grid indices round the cell (order as the old corner list); centre: fan centre"""
        if min(Dmin[c] for c in poly) > MARGIN - 20:
            return
        if any(LK[c] < 0 for c in poly):                         # water surface, closed over the whirlpool too
            c4 = [(X[c], YW, Z[c]) for c in poly]
            uv = [(p_[0] / 40, p_[2] / 40) for p_ in c4]
            if len(poly) == 4:
                drive.quad(c4[0], c4[3], c4[2], c4[1], "drive", cols=[[230, 240, 255, 255]] * 4, uvs=[uv[0], uv[3], uv[2], uv[1]])
            else:
                cc = (X[centre], YW, Z[centre])
                for j in range(len(poly)):
                    q0, q1 = c4[j], c4[(j + 1) % len(poly)]
                    drive.tri(cc, q1, q0, "drive", cols=[[230, 240, 255, 255]] * 3, uvs=[(cc[0] / 40, cc[2] / 40), uv[(j + 1) % len(poly)], uv[j]])
        if max(DH[c] for c in poly) < SH_R + 2:                  # the shaft: open below the water
            return
        if max(EA[c] for c in poly) < 0.9:                       # inside the original colosseum: its own floor
            return
        cell_m = [int(Mt[c]) for c in poly]                      # one material per cell (shore without zigzag)
        cell_name = tmat[max(set(cell_m), key=cell_m.count)]
        v = lambda c: (X[c], H[c], Z[c])
        if len(poly) == 4:
            tris_ = ((poly[0], poly[1], poly[2]), (poly[0], poly[2], poly[3]))
        else:
            tris_ = [(centre, poly[j], poly[(j + 1) % len(poly)]) for j in range(len(poly))]
        for tri in tris_:
            T = np.array([v(c) for c in tri])
            if min(DH[c] for c in tri) < SH_R - 2:
                continue
            if len(Tvol):
                cen_ = T.mean(0)
                dv_ = np.hypot(Tvol[:, 0] - cen_[0], Tvol[:, 2] - cen_[2])
                kv_ = int(np.argmin(dv_))
                if dv_[kv_] < ROAD_HALF + 22 and T[:, 1].min() < Tvol[kv_, 1] + TUN_H + 18 and T[:, 1].max() > Tvol[kv_, 1] - 3:
                    continue
            n = np.cross(T[1] - T[0], T[2] - T[0])
            if n[1] < 0:
                T = T[[0, 2, 1]]
            ny = abs(n[1]) / (np.linalg.norm(n) + 1e-9)
            shade = [int(np.clip((150 + 90 * (p[1] - ARENA_Y) / 70) * (0.62 + 0.38 * ny ** 2), 95, 255)) for p in T]
            solid.tri(*T, cell_name, cols=[[s, s, s, 255] for s in shade])

    for i in range(ncz):
        for k in range(ncx):
            I, K = 2 * i, 2 * k
            if fine[i, k]:
                for a_ in (0, 1):
                    for b_ in (0, 1):
                        y0, x0 = I + a_, K + b_
                        emit(((y0, x0), (y0 + 1, x0), (y0 + 1, x0 + 1), (y0, x0 + 1)))
                continue
            # corners in the old order (i,k) (i+1,k) (i+1,k+1) (i,k+1); midpoints where a fine neighbour is
            nb = lambda di, dk: 0 <= i + di < ncz and 0 <= k + dk < ncx and fine[i + di, k + dk]
            poly = [(I, K)]
            if nb(0, -1):
                poly.append((I + 1, K))
            poly.append((I + 2, K))
            if nb(1, 0):
                poly.append((I + 2, K + 1))
            poly.append((I + 2, K + 2))
            if nb(0, 1):
                poly.append((I + 1, K + 2))
            poly.append((I, K + 2))
            if nb(-1, 0):
                poly.append((I, K + 1))
            emit(tuple(poly), centre=(I + 1, K + 1) if len(poly) > 4 else None)

    def statue_on_ground(c, height, yaw):
        """user 2026-12-02: "Einige Eggman Statuen stecken unter dem Sand" - stand on a plinth
        whose top is the highest ground under the statue's footprint"""
        r = 0.32 * height
        gs = [ground_at(X, Z, H, c[0] + r * math.cos(a), c[2] + r * math.sin(a)) for a in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
        gs.append(ground_at(X, Z, H, c[0], c[2]))
        top = max(gs) + 1.0
        box(solid, np.array([c[0], top - 2.5, c[2]]), r * 0.9, r * 0.9, 2.5, yaw, "ruin", "ruintop", y0=min(gs) - 3)
        statue(solid, np.array([c[0], top, c[2]]), height, yaw)

    # 4. whirlpool funnel (scrolling, no collision) + shaft hall with Eggman statues
    K = 40
    rings = [(SH_R + 10, YW - 0.6), (SH_R - 6, YW - 6), (SH_R - 22, YW - 18), (SH_R - 40, YW - 36)]   # just under the closed surface
    for a in range(len(rings) - 1):
        (r0, y0), (r1, y1) = rings[a], rings[a + 1]
        for k in range(K):
            a0, a1 = 2 * math.pi * k / K, 2 * math.pi * (k + 1) / K
            p = [(HC[0] + r * math.cos(an), y, HC[2] + r * math.sin(an)) for r, y, an in ((r0, y0, a0), (r0, y0, a1), (r1, y1, a1), (r1, y1, a0))]
            deco.quad(*p, "swirl", cols=[[200, 225, 255, 255]] * 4, uvs=[(k / K * 6, a * 0.5), ((k + 1) / K * 6, a * 0.5), ((k + 1) / K * 6, a * 0.5 + 0.5), (k / K * 6, a * 0.5 + 0.5)])
    exit_pts = dense(P[ride[-1:] + tunnel[:6]], 3.0, closed=False) if tunnel else np.zeros((0, 3))
    for k in range(K):
        a0, a1 = 2 * math.pi * k / K, 2 * math.pi * (k + 1) / K
        pa = (HC[0] + SH_R * math.cos(a0), HC[2] + SH_R * math.sin(a0))
        pb = (HC[0] + SH_R * math.cos(a1), HC[2] + SH_R * math.sin(a1))
        mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
        y_top = YW - 8
        open_low = len(exit_pts) and np.min(np.hypot(exit_pts[:, 0] - mid[0], exit_pts[:, 2] - mid[1])) < ROAD_HALF + 3
        y_from = (y_bot + TUN_H + 10) if open_low else y_bot - 2       # opening only as high as the portal
        solid.quad((pa[0], y_from, pa[1]), (pb[0], y_from, pb[1]), (pb[0], y_top, pb[1]), (pa[0], y_top, pa[1]), "cave",
                   uvs=[(k / K * 14, (y_top - y_from) / 24), ((k + 1) / K * 14, (y_top - y_from) / 24), ((k + 1) / K * 14, 0), (k / K * 14, 0)])
        solid.tri((HC[0], y_bot - 0.4, HC[2]), (pb[0], y_bot - 0.4, pb[1]), (pa[0], y_bot - 0.4, pa[1]), "cavefloor",
                  uvs=[(0, 0), (SH_R / 20 * math.cos(a1), SH_R / 20 * math.sin(a1)), (SH_R / 20 * math.cos(a0), SH_R / 20 * math.sin(a0))])
        if k % 5 == 2 and not open_low:                           # insignia round the hall
            nrm = np.array([HC[0] - mid[0], 0, HC[2] - mid[1]])
            emblem(deco, (mid[0], y_bot + 26, mid[1]), nrm, 16)
    n_stat = 0
    for k in range(4):                                            # four statues like the Death Chamber hall
        an = 2 * math.pi * (k + 0.5) / 4
        c = np.array([HC[0] + (SH_R - 9) * math.cos(an), y_bot - 0.4, HC[2] + (SH_R - 9) * math.sin(an)])
        if len(exit_pts) and np.min(np.hypot(exit_pts[:, 0] - c[0], exit_pts[:, 2] - c[2])) < ROAD_HALF + 12:
            continue
        statue(solid, c, 52.0, heading(HC - c))
        n_stat += 1

    # 5. tunnels (main underground + Power side tunnel) - Pyramid Cave style (user 2026-12-02): rounded
    #    vaults (vertical wall with hieroglyph frieze, then an arch), halls where the tunnel widens and
    #    rises (red pillars, statues, more torches), ceiling beams, reliefs and many Eggman insignia;
    #    wall pieces that would stand inside the own corridor (tight bends) are left out
    lines = []
    if len(tunnel) > 1:
        lines.append((dense(P[tunnel], 4.0, closed=False), ROAD_HALF + 1, True))
    for seg in roads:
        lines.append((dense(seg, 4.0, closed=False), 110 / SC + 1, False))
    n_emb = 0
    torches = []
    WALL_H = 14.0

    # actual half widths of every tunnel first (halls, junction widening) - the wall test of one tunnel
    # against the other needs them (user 2026-12-02: free-standing wall pieces at the Power junction)
    widths = []
    for li, (pts, hw0, main_line) in enumerate(lines):
        cum0 = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        b_ = np.zeros(len(pts))
        if main_line:
            for c0 in np.arange(220.0, cum0[-1] - 120, 300.0):
                x = (cum0 - c0) / 55.0
                b_ = np.maximum(b_, np.clip(1 - x * x, 0, 1) ** 0.6)
        j_ = np.zeros(len(pts))
        for lj, (pts2, h2, _m) in enumerate(lines):
            if lj != li:
                j_ = np.maximum(j_, np.clip(1 - (nearest(pts, pts2)[0] - h2 - 4) / 24.0, 0, 1))
        tall = np.zeros(len(pts))                               # jump halls round the trick ramps in the tunnel
        if main_line:
            for rq in ramp_halls:
                k_ = int(np.argmin(np.linalg.norm(pts - rq, axis=1)))
                x = (cum0 - cum0[k_] - 60.0) / 120.0
                tall = np.maximum(tall, np.clip(1 - x * x, 0, 1) ** 0.5)
        b_ = np.maximum(b_, tall)
        widths.append((hw0 + 18.0 * b_ + 10.0 * j_, b_, j_, tall))

    def inside_other(q, li, margin=0.0):
        for lj, (pts2, h2, _m) in enumerate(lines):
            if lj == li:
                continue
            dd2 = np.hypot(pts2[:, 0] - q[0], pts2[:, 2] - q[2])
            k2 = int(np.argmin(dd2))
            if dd2[k2] < widths[lj][0][k2] + margin and abs(pts2[k2][1] - q[1]) < 12:
                return True
        return False

    def inside_self(q, pts, i, hws):
        """q lies inside the own corridor at a point far along the line (tight bend folding over)"""
        dd2 = np.hypot(pts[:, 0] - q[0], pts[:, 2] - q[2])
        far = np.abs(np.arange(len(pts)) - i) > (hws[i] / 4.0 + 3)
        return bool(((dd2 < hws - 1.5) & far & (np.abs(pts[:, 1] - q[1]) < 12)).any())
    for li, (pts, hw0, main_line) in enumerate(lines):
        n = len(pts)
        tF, tS = frames(pts, closed=False)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        # halls every ~300 units; junction with another tunnel: flat ceiling at hall height over both,
        # 10 wider (widths computed above)
        hw_, bump, jw, tall = widths[li]
        th_ = TUN_H + 16.0 * np.maximum(bump, jw) + 50.0 * tall
        prof = [(-1.0, -1.0, "frieze"), (-1.0, 9.0, "frieze"), (-1.0, WALL_H, "cave")]
        K = 8
        for k in range(1, K):
            a_ = math.pi - math.pi * k / K
            prof.append((math.cos(a_), None, "snakewall" if k in (1, K - 1) else "cave"))
        prof += [(1.0, WALL_H, "cave"), (1.0, 9.0, "frieze"), (1.0, -1.0, "frieze")]

        def ring(i):
            out = []
            for k, (u, yv, _m) in enumerate(prof):
                if yv is None:
                    a_ = math.pi - math.pi * (k - 2) / K
                    yy = WALL_H + (th_[i] - WALL_H) * (math.sin(a_) * (1 - jw[i]) + jw[i])
                else:
                    yy = yv
                out.append(pts[i] + tS[i] * (-u) * hw_[i] + [0, yy, 0])
            return out
        rings = [ring(i) for i in range(n)]
        for i in range(n - 1):                                  # stone floor over the full width (halls!)
            if math.hypot(pts[i][0] - HC[0], pts[i][2] - HC[2]) < SH_R - 2:
                continue
            if not main_line and inside_other(pts[i], li, 2.0):
                continue
            fl = [pts[i] + tS[i] * hw_[i], pts[i] - tS[i] * hw_[i], pts[i + 1] - tS[i + 1] * hw_[i + 1], pts[i + 1] + tS[i + 1] * hw_[i + 1]]
            solid.quad(*[q - [0, 0.3, 0] for q in fl], "cavefloor")
        for i in range(n - 1):
            if math.hypot(pts[i][0] - HC[0], pts[i][2] - HC[2]) < SH_R - 2:
                continue
            for k in range(len(prof) - 1):
                a0, a1, b1, b0 = rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]
                mid = (a0 + a1 + b0 + b1) / 4
                side = np.sign(prof[k][0] + prof[k + 1][0]) or 1.0
                probe = mid + tS[i] * (-side) * 3 * (1 if abs(prof[k][0]) > 0.7 else 0)
                if abs(prof[k][0]) > 0.7 and (inside_other(probe, li) or inside_self(probe, pts, i, hw_)):
                    continue
                if not main_line and inside_other(mid - [0, mid[1] - pts[i][1], 0], li, 2.0):
                    continue                                    # the side tunnel ends at the main tunnel
                mname = prof[k][2] if prof[k][2] == prof[k + 1][2] else prof[k + 1][2]
                v0, v1 = k * 0.25, (k + 1) * 0.25
                solid.quad(a0, a1, b1, b0, mname, uvs=[(cum[i] / 24, v0), (cum[i] / 24, v1), (cum[i + 1] / 24, v1), (cum[i + 1] / 24, v0)])
        # ceiling beams, reliefs, pilasters with torches, insignia
        for i in range(4, n - 4, 6):
            if math.hypot(pts[i][0] - HC[0], pts[i][2] - HC[2]) < SH_R + 4:
                continue
            r_ = rings[i]
            top = [q for q in r_[3:-3]]
            for k in range(len(top) - 1):
                a_, b_ = top[k] - [0, 1.2, 0], top[k + 1] - [0, 1.2, 0]
                solid.quad(a_ - tF[i] * 1.6, b_ - tF[i] * 1.6, b_ + tF[i] * 1.6, a_ + tF[i] * 1.6, "beam")
        for i in range(6, n - 6, 9):
            if math.hypot(pts[i][0] - HC[0], pts[i][2] - HC[2]) < SH_R + 4:
                continue
            for sgn in (1, -1):
                w = pts[i] + tS[i] * sgn * (hw_[i] - 0.4)
                if inside_other(w + tS[i] * sgn * 3.4, li) or inside_self(w + tS[i] * sgn * 3.4, pts, i, hw_) or jw[i] > 0.2:
                    continue
                inward = -tS[i] * sgn
                kind = (i // 9) % 3
                if kind == 0:
                    emblem(deco, w + [0, 9, 0], inward, 9, "eggman" if (i // 27) % 2 else "egglogo")
                    n_emb += 1
                elif kind == 1:
                    a, b = w - tF[i] * 9 + inward * 0.3, w + tF[i] * 9 + inward * 0.3
                    deco.quad((a[0], w[1] + 1, a[2]), (b[0], w[1] + 1, b[2]), (b[0], w[1] + WALL_H - 1, b[2]), (a[0], w[1] + WALL_H - 1, a[2]), "relief",
                              uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
                else:
                    a, b = w - tF[i] * 3.5 + inward * 0.3, w + tF[i] * 3.5 + inward * 0.3
                    deco.quad((a[0], w[1] - 1, a[2]), (b[0], w[1] - 1, b[2]), (b[0], w[1] + WALL_H, b[2]), (a[0], w[1] + WALL_H, a[2]), "pilaster",
                              uvs=[(0, 2), (1, 2), (1, 0), (0, 0)])
                    fc = w + inward * 1.6 + [0, 11, 0]
                    for ang in (0.0, 90.0):
                        dv = np.array([math.cos(math.radians(ang + heading(tF[i]))), 0, math.sin(math.radians(ang + heading(tF[i])))])
                        p0, p1 = fc - dv * 2.2, fc + dv * 2.2
                        deco.quad(p0, p1, p1 + [0, 6, 0], p0 + [0, 6, 0], "fire", cols=[[255, 230, 180, 255]] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
                    torches.append(fc + [0, 3, 0])
        # halls: red pillars along the walls, an Eggman statue and torches on both sides
        if main_line:
            for i in range(2, n - 2):
                if bump[i] > 0.95 and bump[i - 1] <= 0.95:
                    for off in (-14, 14):
                        j = min(n - 1, max(0, i + int(off / 4)))
                        for sgn in (1, -1):
                            c = pts[j] + tS[j] * sgn * (hw_[j] - 6)
                            if inside_other(c, li):
                                continue
                            prism(solid, c + [0, 3, 0], 3.2, th_[j] - 4, "redpillar", "beam", k=10)
                            torches.append(c - tS[j] * sgn * 3 + [0, 16, 0])
                    jm = min(n - 1, i + 6)
                    for sgn in (1, -1):
                        c = pts[jm] + tS[jm] * sgn * (hw_[jm] - 7)
                        if not inside_other(c, li):
                            statue(solid, c - [0, 0.4, 0], 30.0, heading(-tS[jm] * sgn))
                            n_stat += 1
    def portal(q0, f_, s_, hwm, height):
        for sgn in (1, -1):                                     # pylons
            box(solid, q0 + s_ * sgn * (hwm + 5), 5, 4, height + 14, heading(f_), "gate", "beam", y0=q0[1] - 2)
        l0, l1 = q0 + s_ * (hwm + 10) + [0, height, 0], q0 - s_ * (hwm + 10) + [0, height, 0]
        solid.quad(l0, l1, l1 + [0, 16, 0], l0 + [0, 16, 0], "frieze", uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
        solid.quad(l1 - f_ * 6, l0 - f_ * 6, l0 - f_ * 6 + [0, 16, 0], l1 - f_ * 6 + [0, 16, 0], "frieze", uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
        solid.quad(l0 + [0, 16, 0], l1 + [0, 16, 0], l1 - f_ * 6 + [0, 16, 0], l0 - f_ * 6 + [0, 16, 0], "beam")
        emblem(deco, q0 + [0, height + 8, 0] + f_ * 0.2, f_, 13, "eggman")
    power_gate = []
    if len(lines) > 1 and len(tunnel) > 1:                      # Power entrance: own portal at the main tunnel wall
        mainp = lines[0][0]
        for seg_, hw_p, _m in lines[1:]:
            dmain = nearest(seg_, mainp)[0]
            i0 = next((i for i in range(len(seg_)) if dmain[i] > ROAD_HALF + 4), None)
            if i0 is not None:
                gF, gS = frames(seg_, closed=False)
                portal(seg_[i0], -gF[i0], gS[i0], hw_p, TUN_H)
                power_gate.append((seg_[i0] + gF[i0] * 3, gF[i0], gS[i0]))
    if len(tunnel) > 1:                                         # shaft exit (user 2026-12-02): portal in the shaft wall
        tp = lines[0][0]
        k0 = next((k for k in range(len(tp)) if math.hypot(tp[k][0] - HC[0], tp[k][2] - HC[2]) > SH_R - 1), None)
        if k0 is not None and k0 + 1 < len(tp):
            sF, sS = frames(tp, closed=False)
            portal(tp[k0], -sF[k0], sS[k0], ROAD_HALF + 1, TUN_H)
            n_emb += 1
    # tunnel mouth (user 2026-12-02: "Der Ausgang passt auch nicht"): stone portal round the opening
    if len(tunnel) > 1:
        q0 = P[tunnel[-1]]
        mF, mS = frames(P[tunnel[-3:]], closed=False)
        f_, s_ = mF[-1], mS[-1]
        hwm = ROAD_HALF + 1
        for sgn in (1, -1):                                     # pylons
            c = q0 + s_ * sgn * (hwm + 5)
            box(solid, c, 5, 4, TUN_H + 14, heading(f_), "gate", "beam", y0=q0[1] - 2)
        lintel = [q0 + s_ * (hwm + 10) + [0, TUN_H, 0], q0 - s_ * (hwm + 10) + [0, TUN_H, 0]]
        for dz in (-0.5, 0.5):
            pass
        solid.quad(lintel[0], lintel[1], lintel[1] + [0, 16, 0], lintel[0] + [0, 16, 0], "frieze", uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
        solid.quad(lintel[1] - f_ * 6, lintel[0] - f_ * 6, lintel[0] - f_ * 6 + [0, 16, 0], lintel[1] - f_ * 6 + [0, 16, 0], "frieze", uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
        solid.quad(lintel[0] + [0, 16, 0], lintel[1] + [0, 16, 0], lintel[1] - f_ * 6 + [0, 16, 0], lintel[0] - f_ * 6 + [0, 16, 0], "beam")
        emblem(deco, q0 + [0, TUN_H + 8, 0] + f_ * 0.2, f_, 13, "eggman")
        n_emb += 1
    # power tunnels: own floor band
    for li_, seg in enumerate(roads, start=1 if len(tunnel) > 1 else 0):
        keep_ = np.array([not inside_other(q, li_, 2.0) for q in seg]) if lines else np.ones(len(seg), bool)
        if keep_.sum() < 2:
            continue
        band = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0, skip=~keep_)   # no step at the joins
        for T, U in zip(band["pos"], band["uv"]):
            solid.tri(*(T / SC), "cavefloor", uvs=U)
        print(f"Power-Tunnel: Abzweig {min(math.hypot(q[0] - HC[0], q[2] - HC[2]) for q in seg) - SH_R:.0f} vom Strudel-Schacht")
    objects += launch
    objects.append({"type": se.ITEM, "pos": [wall_box[0], wall_box[1] + ITEM_H, wall_box[2]], "yaw": 0.0, "variant": 12})
    # 6. colosseum: the original Sand Ruins one (user 2026-12-02: "das Vanilla Kolosseum aus Sand Ruins")
    apos, auv, acol, anames, _atex, a_src = arena_tris()
    pl = solid.platzierung()
    for ti, T, U, Cc, nm in zip(a_src, apos, auv, acol, anames):
        if nm in solid.names:
            solid.tri(*[arena_to_world(q, C_A) for q in T], nm, cols=Cc.tolist(), uvs=U, src=("original_05_sand_ruins", int(ti), pl))
    # two statues outside the north gate, on the flat sand field
    for sx in (-1, 1):
        c = np.array([C_A[0] + sx * 34.0, ARENA_Y - 0.4, C_A[2] + ARENA_HALFLEN + 22.0])
        statue_on_ground(c, 34.0, 0.0)
        n_stat += 1

    # 7. Sand Ocean ruins: obstacles on the plaza / fork, columns on the dune feet, temple at the bend
    keep = np.concatenate([dense(P, 4.0)] + [dense(f_, 4.0, closed=False) for f_ in forks])
    chain_pts = np.concatenate([dense(np.array(ch_), 3.0, closed=False) for _p, _f, ch_ in fly_chains]) if fly_chains else np.zeros((0, 3))

    def under_chain(c, r):                                       # nothing tall under the fly ring chains
        return bool(len(chain_pts)) and np.min(np.hypot(chain_pts[:, 0] - c[0], chain_pts[:, 2] - c[2])) < r + 12
    n_ruin = 0
    for o in opens:
        ia, ib = o["ia"], o["ib"]
        half = np.array(o["half"]) / SC
        for _ in range(40):
            if n_ruin >= 14:
                break
            jj = int(rng.integers(ia + 2, ib - 1))
            off = rng.uniform(-half[jj - ia] + 8, half[jj - ia] - 8)
            if abs(off) < 10:
                continue
            c = P[jj] + S[jj] * off
            if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < 9 or under_chain(c, 6):
                continue
            prism(solid, c, rng.uniform(3.5, 5.5), rng.uniform(14, 34), "pillar", "ruintop", rng=rng, broken=rng.random() < 0.6)
            n_ruin += 1
    for c, r, kind in obst:                                      # Sand Ocean temple ruins as obstacles
        if kind != "ruin" or under_chain(c, r):
            continue
        yaw = float(rng.uniform(0, 90))
        box(solid, c, r * 0.55, r * 0.4, 14, yaw, "ruin", "ruintop")
        for dx, dz in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            cs_, sn_ = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            q = c + [r * 0.8 * dx * cs_ + r * 0.6 * dz * sn_, 0, -r * 0.8 * dx * sn_ + r * 0.6 * dz * cs_]
            prism(solid, q, 3.0, rng.uniform(18, 30), "pillar", "ruintop", rng=rng, broken=rng.random() < 0.5)
        emblem(deco, c + [0, 8, 0] + np.array([math.sin(math.radians(yaw)), 0, math.cos(math.radians(yaw))]) * (r * 0.4 + 0.1),
               np.array([math.sin(math.radians(yaw)), 0, math.cos(math.radians(yaw))]), 9, "eggman")
        n_ruin += 1
    for fk in forks:                                            # ruin field fork: columns at the road edges
        fF, fS = frames(fk, closed=False)
        for i in range(4, len(fk) - 4, 5):
            sgn = 1 if (i // 5) % 2 else -1
            c = fk[i] + fS[i] * sgn * (ROAD_HALF - 7)
            prism(solid, c, 4.0, rng.uniform(12, 30), "pillar", "ruintop", rng=rng, broken=True)
            n_ruin += 1
    for i in range(0, len(P), 4):                               # columns half buried in the dune feet
        if parts[i] != 0 or rng.random() < 0.5:
            continue
        sgn = rng.choice([-1, 1])
        c = P[i] + S[i] * sgn * (ROAD_HALF + rng.uniform(10, 18))
        if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < ROAD_HALF + 6 or under_chain(c, 8):
            continue
        if math.hypot(c[0] - C_A[0], c[2] - C_A[2]) < R_A + 12:
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2])
        if rng.random() < 0.7:
            prism(solid, c, rng.uniform(4, 6), rng.uniform(16, 40), "pillar", "ruintop", rng=rng, broken=rng.random() < 0.5)
        else:
            box(solid, c, rng.uniform(5, 9), rng.uniform(3, 5), rng.uniform(8, 18), rng.uniform(0, 90), "ruin", "ruintop")
        n_ruin += 1
    # temple ruin inside the tightest desert bend (the drift bend; not the oasis approach, not a fork end)
    fork_spans = [(int(np.argmin(np.linalg.norm(P - fk[0], axis=1))), int(np.argmin(np.linalg.norm(P - fk[-1], axis=1)))) for fk in forks]
    tb = max((i for i in desert[3:-3] if parts[i] == 0 and not any(fk_ia - 3 <= i <= fk_ib + 3 for fk_ia, fk_ib in fork_spans)), key=lambda i: abs((heading(F[(i + 3) % len(P)]) - heading(F[i - 3]) + 180) % 360 - 180))
    trn = (heading(F[(tb + 3) % len(P)]) - heading(F[tb - 3]) + 180) % 360 - 180
    inner = 1.0 if trn < 0 else -1.0                              # left normal S: heading decreasing = left turn
    for r_try in (40, 34, 28, 22):
        c = P[tb] + S[tb] * inner * (ROAD_HALF + r_try)
        if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) >= ROAD_HALF + r_try * 0.55:
            break
    c[1] = P[tb][1] - 0.4
    box(solid, c, 12, 9, 16, heading(F[tb]), "ruin", "ruintop")
    for dx, dz in ((-11, -8), (11, -8), (-11, 8), (11, 8)):
        prism(solid, c + [dx, 0, dz], 2.6, 30, "pillar", "ruintop")
    emblem(deco, c + [0, 10, 0] - F[tb] * 9.1, -F[tb], 10, "eggman")
    statue(solid, c + [0, 16, 0], 26.0, heading(-S[tb] * inner))
    n_stat += 1
    # Eggman statues at the oasis shore
    for k in range(3):
        an = 2 * math.pi * (k / 3 + 0.1)
        c = np.array([HC[0] + (SH_R + 62) * math.cos(an), 0, HC[2] + (SH_R + 62) * math.sin(an)])
        if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < ROAD_HALF + 12:
            continue
        statue_on_ground(c, 44.0, heading(HC - c))
        n_stat += 1

    # Dry Lagoon plants at the oasis (user 2026-12-02): palms (Dry Lagoon palm bark / leaf textures)
    # and the red croton bushes of Dry Lagoon (stg18 object models 141-149, no collision)
    def palm(c, hgt):
        lean = rng.uniform(-0.25, 0.25, 2) * hgt
        segs = 5
        pts = [c + [lean[0] * (k / segs) ** 2, hgt * k / segs, lean[1] * (k / segs) ** 2] for k in range(segs + 1)]
        for k in range(segs):
            r0, r1 = 1.5 - 0.15 * k, 1.5 - 0.15 * (k + 1)
            for a in range(6):
                a0, a1 = a * math.pi / 3, (a + 1) * math.pi / 3
                q = [pts[k] + [r0 * math.cos(a0), 0, r0 * math.sin(a0)], pts[k] + [r0 * math.cos(a1), 0, r0 * math.sin(a1)],
                     pts[k + 1] + [r1 * math.cos(a1), 0, r1 * math.sin(a1)], pts[k + 1] + [r1 * math.cos(a0), 0, r1 * math.sin(a0)]]
                solid.quad(*q, "palmbark", uvs=[(a / 6, (k + 1) / 2), ((a + 1) / 6, (k + 1) / 2), ((a + 1) / 6, k / 2), (a / 6, k / 2)])
        top = pts[-1]
        L = hgt * 0.5
        for f_ in range(8):
            a = 2 * math.pi * f_ / 8 + rng.uniform(-0.2, 0.2)
            dv = np.array([math.cos(a), 0, math.sin(a)])
            side = np.array([-dv[2], 0, dv[0]]) * L * 0.18
            mid = top + dv * L * 0.5 + [0, L * 0.12, 0]
            end = top + dv * L + [0, -L * 0.35, 0]
            for (u0, a_), (u1, b_) in (((0.0, top), (0.5, mid)), ((0.5, mid), (1.0, end))):
                deco.quad(a_ - side, a_ + side, b_ + side, b_ - side, "palmleaf", uvs=[(0, u0), (1, u0), (1, u1), (0, u1)])
    n_palm = n_bush = 0
    plants = []
    for k in range(40):
        an = rng.uniform(0, 2 * np.pi)
        rr = SH_R + rng.uniform(34, 95)
        c = np.array([HC[0] + rr * math.cos(an), 0, HC[2] + rr * math.sin(an)])
        if np.min(np.hypot(keep[:, 0] - c[0], keep[:, 2] - c[2])) < ROAD_HALF + 8:
            continue
        if any(math.hypot(c[0] - q[0], c[2] - q[2]) < 10 for q in plants):
            continue
        c[1] = ground_at(X, Z, H, c[0], c[2]) - 0.3
        plants.append(c)
        if k % 3 == 0:
            palm(c, rng.uniform(26, 40))
            n_palm += 1
        else:
            idx = int(rng.choice([141, 142, 143, 144, 146, 148]))
            sc_ = rng.uniform(2.6, 3.6)                     # SA2B units -> level units (Riders x7)
            pid = "pflanze_%d" % idx
            pieces[pid] = {"kind": "model", "name": "Dry-Lagoon-Pflanze %d" % idx, "archive": "_sa2b/models/stg18D", "index": idx,
                           "texmap": "_sa2b/texmap.json", "game": "sa2b"}
            placed.append({"piece": pid, "pos": [float(c[0] * SC), float(c[1] * SC), float(c[2] * SC)], "yaw": float(rng.uniform(0, 360)),
                           "pitch": 0, "roll": 0, "scale": round(float(sc_), 2), "nocoll": True})
            n_bush += 1
    print(f"Oase: {n_palm} Palmen, {n_bush} Büsche")

    # 8. road (no guard rails, nothing on the water / the ride), forks
    Pd = dense(P, 6.0)
    _dd, near_i = nearest(Pd, P)
    skip_d = road_skip(P * SC, parts)[near_i]
    for o in opens:                                              # open field: sand only, no road strip
        skip_d |= (near_i > o["ia"]) & (near_i < o["ib"] - 1)
    in_tun = np.zeros(len(P), bool)
    in_tun[tunnel] = True
    zone_mat = [2 if in_tun[j] else (1 if parts[j] == 1 else 0) for j in near_i]   # Pyramid Cave floor only in the tunnel
    skip_d |= arena_e(Pd[:, 0], Pd[:, 2]) < 0.95                # the colosseum has its own floor
    band = dt.road_band(Pd * SC, zone_mat, skip=skip_d, rail=0)
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for fk in forks:
        fb = dt.road_band(fk * SC - [0, 0.05 * SC, 0], [0] * len(fk), closed=False, rail=0)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), "road", uvs=U)
    if len(deck):
        db = dt.road_band(deck * SC, [0] * len(deck), closed=False, half=16 * SC, rail=0)
        for T, U in zip(db["pos"], db["uv"]):
            solid.tri(*(T / SC), "ruintop", uvs=U)
        dF, dS = frames(deck, closed=False)
        for i in range(0, len(deck), 6):                      # Sand Ocean columns carry the deck
            for o in (-12, 12):
                c = deck[i] + dS[i] * o
                gy = ground_at(X, Z, H, c[0], c[2])
                if c[1] - gy > 3:
                    prism(solid, np.array([c[0], gy, c[2]]), 2.5, c[1] - gy - 0.5, "pillar", "ruintop")

    # underground light (user 2026-12-02: "eher ein orangenes Licht, dass man einen klaren Unterschied
    # zur Oberfläche hat"): everything below the desert surface gets a dim orange base tint, torches
    # brighten their surroundings
    Tch = np.array(torches) if torches else np.zeros((0, 3))

    def under_light(pos):                                         # pos (n,3) Riders -> below mask, rgb factor
        gy = np.array([ground_at(X, Z, H, q[0], q[2]) for q in pos])
        below = pos[:, 1] < gy - 4
        if not below.any():
            return below, None
        base = np.array([0.55, 0.34, 0.18])
        lit = np.zeros(len(pos))
        if len(Tch):
            dd_ = np.min(np.linalg.norm(pos[:, None, :] - Tch[None, :, :], axis=2), axis=1)
            lit = np.clip(1 - dd_ / 38.0, 0, 1) ** 1.5
        fac = base[None, :] + lit[:, None] * np.array([0.55, 0.42, 0.22])[None, :]
        return below, np.clip(fac, 0, 1.25)

    def light_mesh(mesh):
        n_lit = 0
        for t in range(len(mesh.pos)):
            if mesh.names[mesh.mat[t]] == "fire":
                continue
            below, fac = under_light(mesh.pos[t] / SC)
            if fac is None:
                continue
            col = mesh.col[t].astype(float)
            col[below, :3] = np.clip(col[below, :3] * fac[below], 0, 255)
            mesh.col[t] = col.astype(np.uint8)
            n_lit += 1
        return n_lit
    n_lit = light_mesh(solid) + light_mesh(deco)
    fb_ = dict(np.load(os.path.join(DIR, "fahrbahn.npz")))           # the road through the tunnels as well
    fb_["col"] = fb_["col"].copy()
    for t in range(len(fb_["pos"])):
        below, fac = under_light(fb_["pos"][t] / SC)
        if fac is not None:
            col = fb_["col"][t].astype(float)
            col[below, :3] = np.clip(col[below, :3] * fac[below], 0, 255)
            fb_["col"][t] = col.astype(np.uint8)
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **fb_)
    print(f"Untergrund-Licht: {n_lit} Dreiecke getönt, {len(Tch)} Fackeln")
    for mesh, fn in ((solid, "gelaende.npz"), (deco, "deko.npz"), (drive, "wasser_befahrbar.npz")):
        mesh.save(os.path.join(DIR, fn))
    stex = statue_tris()[4]
    lookup = {k: TEX[k] for k in SOLID}                         # material name in the mesh -> texture
    lookup.update(stex)
    lookup.update(arena_tris()[4])
    pieces["gelaende"] = {"kind": "raw", "name": "Wüste, Kolosseum, Ruinen, Tunnel", "file": TRACK + "/gelaende.npz",
                          "textures": [lookup[nm] for nm in solid.names]}
    pieces["deko"] = {"kind": "raw", "name": "Strudel, Insignien, Pilaster", "file": TRACK + "/deko.npz", "textures": [TEX[k] for k in DECO]}
    pieces["wasser_befahrbar"] = {"kind": "raw", "name": "Oase (befahrbar)", "file": TRACK + "/wasser_befahrbar.npz", "textures": [TEX[k] for k in DRIVE]}
    placed[:] = [p for p in placed if p["piece"] == "fahrbahn" or p["piece"].startswith("pflanze_")]
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "deko", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    placed.append({"piece": "wasser_befahrbar", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    pieces["fahrbahn"]["textures"] = ROAD_TEX

    # 9. fly ramp + ring chain
    for p, f, chain in fly_chains:
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    # whirlpool path ride (bigger trigger: the water tongue is a road wide)
    rp = [P[i] for i in ride]
    route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 26, "orient": "upright"}]
    plan["tint"] = {"color": "#ffc060", "amount": 0.12}
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    # 10. power objects: a closed row across each Power tunnel just inside its entrance
    n_pow = 0
    for seg in roads:
        sF, sS = frames(seg, closed=False)
        Dmain = dense(P, 3.0)
        dist = nearest(seg, Dmain)[0]
        i = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 7), len(seg) // 3)        # right inside the portal
        hw = 110 / SC
        for o in np.linspace(-hw + 4.4, hw - 4.4, int(math.ceil(2 * hw / 8.8))):    # closed row, wall to wall
            objects.append({"type": POWER_OBJ, "pos": (seg[i] + sS[i] * o + [0, 5.5, 0]).tolist(), "yaw": heading(sF[i]), "variant": 1, "par": [0.0, 0.0, 0.0]})
            n_pow += 1
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        for frac in (0.45, 0.65):
            k = int(np.searchsorted(sL, sL[-1] * frac))
            for o in (-9.0, 0.0, 9.0):
                objects.append({"type": se.ITEM, "pos": (seg[k] + sS[k] * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(sF[k]), "variant": 0})

    # 10b. Pyramid Cave enemies in the tunnels (user 2026-12-02: they hit you like the robots of Egg Factory /
    #      Ice Factory, "der Roboter, der aussieht wie Gamma" = E-1000): the factory robot objects with their
    #      behaviour, their look swapped (tools/object_swap.py, route "model_swaps")
    n_enemy = 0
    if len(tunnel) > 1:
        tp = dense(P[tunnel], 3.0, closed=False)
        tF2, tS2 = frames(tp, closed=False)
        cumt = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(tp, axis=0), axis=1))])
        avoid = [course_d(np.array(sh["pts"][0]), sh["pts"][0][1]) for sh in shortcuts if sh["type"] == "power"]
        for k_, dd_ in enumerate(np.arange(90.0, cumt[-1] - 90.0, 120.0)):
            i = int(np.searchsorted(cumt, dd_))
            if math.hypot(tp[i][0] - HC[0], tp[i][2] - HC[2]) < SH_R + 30:
                continue
            if any(abs(course_d(tp[i], tp[i][1]) - a_) < 70 for a_ in avoid):
                continue
            ghost = k_ % 2 == 0
            for o_ in ((-12.0, 10.0) if ghost else (14.0,)) if k_ % 4 < 2 else ((12.0,) if ghost else (-14.0, 6.0)):
                q = tp[i] + tS2[i] * o_ + [0, 2.1, 0]
                if ghost:
                    objects.append({"type": 0x1B6C, "src": 3, "pos": q.tolist(), "yaw": heading(-tF2[i]), "variant": 10,
                                    "par": [15.0, 10.0, 3.0]})
                else:
                    objects.append({"type": 0x1CFC, "src": 11, "pos": q.tolist(), "yaw": heading(-tF2[i]), "variant": 20,
                                    "par": [25.0, 55.0, 3.0]})
                n_enemy += 1
    print(f"Gegner im Tunnel: {n_enemy}")
    route["model_swaps"] = [
        {"type": 0x1B6C, "height": 4.0, "source": {"kind": "sa2b_model", "archive": "_sa2b/models/stg28D", "index": 290,
         "textures": ["_sa2b/textures/e_ghostex/obake01.png", "_sa2b/textures/e_ghostex/obake02.png", "_sa2b/textures/e_ghostex/obake_eye01.png"]}},
        {"type": 0x1CFC, "height": 5.0, "source": {"kind": "sa2b_model", "archive": "_sa2b/models/stg28D", "index": 295, "up": "z",
         "textures": ["_sa2b/textures/e_1000tex/" + t for t in ("e1000.png", "e1000bb.png", "e1000eye.png", "e1000gun.png", "gora1.png", "saru_all.png", "saru_body.png")]}},
        # power block (0x824 variant 1 = the 2nd 0x824 group of stage 5) -> small Death Chamber Eggman statue
        {"type": POWER_OBJ, "group": 1, "height": 11.0, "source": {"kind": "level", "source": "_sa2b/stg25",
         "box": [-52, 104, -354, 52, 248, -278], "materials": ["kd_dc_sekizo2", "kd_dc_gc162"]}},
    ]

    # 11. rings, item boxes, dash panels, signs
    busy = [(course_d(np.array(r_["p"]) / SC) - 30, course_d(np.array(r_["p"]) / SC) + 40) for r_ in ramps]
    busy.append((course_d(P[water[0]]) - 10 if water else 0, course_d(P[ride[-1]], P[ride[-1]][1]) + 20))
    for sh in shortcuts:
        if sh["type"] == "trick":
            continue
        p0_ = np.array(sh["pts"][0])
        d1, d2 = course_d(p0_, p0_[1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)
    # object collision pool of the game: 599 entries (InitObjColli, 0x257) for ALL objects at once (one
    # visibility area) - 643 objects overflowed it (test 2026-12-02: invalid write in CreateColli) -> stay
    # well below: rings 3 x 4 every 125, item boxes every 180
    for dd in np.arange(120, total_r - 80, 125.0):
        if not free(dd, dd + 30):
            continue
        for k in range(4):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(260, total_r - 80, 180.0):
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):                                   # middle box: Air 50 (variant 4) for air
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f),
                            **({"variant": 4} if o == 0 else {})})
    # air stations (user 2026-12-02: "ein paar Tankstellen"): Pit object 0x82A (ObjectPit_Task, model in
    # stage 5), in pairs like Sand Ruins: variant 1 on the left (+16, turned ~165 deg to the course),
    # variant 0 on the right (-16, ~15 deg); at the end of the desert, the oasis approach, twice in the tunnel
    n_pit = 0
    for frac in (0.30, 0.36, 0.60, 0.78):
        x = next((x for x in sorted(np.arange(frac * total_r - 150, frac * total_r + 150, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, side, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": 0x82A, "pos": (p + s * side + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    print(f"Tankstellen: {n_pit // 2} Paare")
    for dd in np.arange(700, total_r - 80, 800.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})
    for k, fk in enumerate(forks):                                  # forks: a ring row each, dash panels on the longer ruin way
        fF, fS = frames(fk, closed=False)
        m_ = len(fk) // 2
        for j in range(m_ - 1, m_ + 2):
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (fk[j] + fS[j] * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
        if k == 1:
            for j in (len(fk) // 4, 3 * len(fk) // 4):
                objects.append({"type": se.PANEL, "pos": (fk[j] + [0, 0.2, 0]).tolist(), "yaw": heading(fF[j]), "par": [200.0, 0.0, 0.0]})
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
    route["uv_scroll"] = {"st05_strudel": [-2.0, -3.0]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + ("st02_water_00", "st05_strudel", "kd_pc_hasira2", "kd_pc_ami2"))
    nw = bm.mark_flags(("st02_water_00f",), 1)
    # obstacles collide (user test 2026-12-02: "die Hindernisse auf dem Hof haben keine Kollision"): their
    # steep faces become walls in the export (flag 8) - only these, the rest of the scenery stays as it was
    nsolid = bm.mark_flags((TEX["pillar"]["name"], TEX["ruin"]["name"], TEX["ruintop"]["name"], TEX["redpillar"]["name"]), 8)
    print(f"Hindernis-Kollision: {nsolid} Dreiecke markiert")
    nb = se.add_rail_bars(rails, SC, se.rail_style("saeule", TEX["redpillar"]["url"], tile=3.0, along="v"))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(5, DIR)
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Oasis Ruins: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schiene, {nw} befahrbares Wasser, "
          f"Pfadfahrt {len(ride)} Punkte, Tunnel {len(tunnel)}, Rinne {len(trench)}, Rampen {[r_['type'] for r_ in ramps]}, "
          f"{n_stat} Statuen, {n_emb} Insignien, {n_ruin} Ruinen, {n_pow} Power-Objekte, "
          f"Objekte {', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
