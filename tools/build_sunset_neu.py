"""Sunset Heights, rebuilt (Metal City region, third track; user 2026-12-02: "komplett neu bauen - du
bist inzwischen so viel besser darin"; 2026-12-03: a mix of the real Sunset Heights and Rooftop Run).

    python tools/build_sunset_neu.py

  * Dächer: the road runs over the roofs of an old town (Rooftop Run: brick facades, red tiled gable
    roofs, a big clock tower) - the road spirals up round the clock tower (path ride);
  * Hochhäuser: a red-white highway bridge (Sunset Heights / Radical Highway material) into the
    skyscrapers, the road passes under a leaning, half collapsed tower;
  * Straßenschlucht: down into the street canyon (asphalt with lane lines), an open plaza with
    kiosks as obstacles, a car-park ramp back up onto the roofs;
  * evening sky ("abend"), warm tint; power objects = Night Chase cars (0x824 v3, src 9);
  * balance over a Grand Prix: speed slightly favoured (street canyon rail 96 + roofs 23), power
    60 + 45, fly 49.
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
from build_moonlit import Mesh, dense, frames, nearest  # noqa: E402
from build_oasis import box  # noqa: E402

NAME = "sunset_neu"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE


def sg(name):          # Shadow Generations (Sunset Heights w04 / Radical Highway w06 material)
    p = "_shadowgens/textures/%s.png" % name
    if not os.path.exists(os.path.join(bk.LIB, p)):
        p = "_shadowgens/w04a10/tex/%s.png" % name
    return {"name": name, "url": p}


def gn(name):          # Generations (Rooftop Run)
    return {"name": name, "url": "_gens/textures/%s.png" % name}


TEX = {   # solid (collision)
    "ground": sg("w04_asphalt001_km1_abd"), "curb": sg("w04_concrete001_km1_abd"), "stone": gn("euc_wall_ma_clocktower02_dif"),
    "bridge": sg("w06_ds_metal_bridge_04_fh1_abd"), "kiosk": gn("euc_builparts_yy_parasol01_dif"), "plaza": gn("euc_wall_ma_road03_dif"),
}
CITY = {  # scenery without collision (the course corridor's invisible walls keep the riders on the road)
    "house": gn("euc_wall_hh_middlehouse01_dif"), "house2": gn("euc_wall_ym_brownbricks01_dif"), "house3": sg("w04_brick001_km1_abd"),
    "roof": gn("euc_wall_ma_roof02_dif"), "slate": gn("euc_wall_ma_roof01_dif"), "clock": gn("euc_wall_ma_clocktower01_dif"),
    "tower": gn("euc_wall_ma_clocktower02_dif") | {"name": "euc_wall_ma_clocktower02_kulisse"},
    "win1": sg("w06_ds_wall_window02_fh1_abd"), "win2": sg("w06_ds_wall_window12_fh1_abd"), "win3": sg("w06_ds_wall_window05_fh1_abd"),
    "win4": sg("w06_ds_window03_fh1_abd"), "top": sg("w06_ds_bldg_top_small_fh1_abd"), "board": sg("w06_ds_billboard01_fh1_abd"),
    "rail": sg("w06_ds_guardrail_base_sy1_abd"), "pillar": sg("w04_concrete001_km1_abd") | {"name": "w04_concrete001_kulisse"},
    "wall": gn("euc_wall_yy_wall03_dif"), "wall2": gn("euc_wall_hh_middlehouse02_dif"), "glass": sg("w04_glass201_km1_abd"),
}
ALL = {**TEX, **CITY}
ROAD_TEX = [gn("euc_ground_yy_bricks02_dif"), sg("w06_ds_asphalt01_sy1_abd"), sg("w04_asphalt501_km1_abd")]
SOLID, NOCOLL = list(TEX), list(CITY)

ROAD_HALF = dt.ROAD_W / 2 / SC
ITEM_H = 0.0
PIT = 0x82A
WARM = [255, 214, 170, 255]          # evening light on the scenery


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


def runs_of(idx):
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
    spec["road_skip"] = lambda Pl, parts: np.zeros(len(Pl), bool)
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts, f_used = course()
    n = len(P)
    for o in route.get("open", []):
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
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

    def course_d(q, near_y=None):
        d = np.linalg.norm(R[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1)
        if near_y is not None:
            d = d + np.abs(R[:, 1] - near_y) * 3
        return float(Dd[np.argmin(d)])

    def heading(f):
        return math.degrees(math.atan2(f[0], f[2]))

    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)

    hx = next(w for w in spec["pts"] if "helix" in w)
    cx_, cz_, rad_, _turns, _rise = hx["helix"]
    sp_c = np.array([cx_ * f_used, 0.0, cz_ * f_used])
    sp_r = rad_ * f_used
    dc_ = np.hypot(P[:, 0] - sp_c[0], P[:, 2] - sp_c[2])
    spiral = [i for i in range(n) if dc_[i] < sp_r * 1.5 and parts[i] == 0]
    spiral = max(runs_of(spiral), key=lambda r_: P[r_[-1]][1] - P[r_[0]][1]) if spiral else []
    if spiral:
        sp_r = float(np.median(dc_[spiral]))                       # the spline's real spiral radius
    opens = route.get("open", [])
    Y_ST = float(P[parts == 2][:, 1].min()) - 1.0                  # street level
    roofs = [i for i in range(n) if parts[i] == 0 and i not in spiral]
    sky_i = [i for i in range(n) if parts[i] == 1]
    street = [i for i in range(n) if parts[i] == 2]
    lean_target = np.array([900.0, 0, 1150.0]) * f_used
    lean_i = min(sky_i, key=lambda i: math.hypot(P[i][0] - lean_target[0], P[i][2] - lean_target[2]))
    print(f"Spirale {len(spiral)} Punkte (Radius {sp_r:.0f}), Straße y {Y_ST:.0f}, Dächer {len(roofs)}, Hochhäuser {len(sky_i)}, Schlucht {len(street)}")

    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn"]
    solid = Mesh([ALL[k]["name"] for k in SOLID])
    city = Mesh([ALL[k]["name"] for k in NOCOLL])
    T_ = lambda k: ALL[k]["name"]                       # noqa: E731

    # 1. shortcuts: speed = rails (tram cables), fly = ring chains, power = side streets with cars
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, roads, fly_chains = [], [], [], [], [], []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            k = np.arange(len(pts))
            w = np.minimum(np.clip(k / 15, 0, 1), np.clip((len(pts) - 1 - k) / 15, 0, 1))
            pts[:, 1] = pts[:, 1] + 1.0 + 6.0 * w
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
        elif sh["type"] == "fly":
            p, f, _s = frame(course_d(A, A[1]))
            chain = [p + f * x + [0, hh, 0] for x, hh in se.fly_start_rings()]   # measured flight path (flugbahn.json)
            P3 = chain[-1]
            k_end = int(np.argmin(np.linalg.norm(Sp[:, [0, 2]] - P3[[0, 2]], axis=1)))
            line = dense(np.vstack([[P3], Sp[max(k_end + 1, len(Sp) // 6):]]), 2.0, closed=False)
            line[:, 1] = np.interp(np.arange(len(line)), [0, len(line) - 1], [P3[1], B[1] + 8]) + 6 * np.sin(np.linspace(0, math.pi, len(line)))
            cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
            nn = max(3, int(round(cl[-1] / 42.0)))
            for kk in range(1, nn + 1):
                chain.append(np.array([np.interp(cl[-1] * kk / nn, cl, line[:, c]) for c in range(3)]))
            fly_chains.append((p, f, chain))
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

    # 2. trick ramps
    def dspan(idx):
        return (course_d(P[idx[0]], P[idx[0]][1]) - 30, course_d(P[idx[-1]], P[idx[-1]][1]) + 40)
    sp_d = dspan(spiral) if spiral else (0, 0)
    busy_sc = [(course_d(np.array(sh["pts"][0]), sh["pts"][0][1]) - 25, course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1]) + 25) for sh in shortcuts]
    busy_sc += [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    lean_d = course_d(P[lean_i], P[lean_i][1])
    busy_sc += [sp_d, (0, 80), (total_r - 60, total_r), (lean_d - 60, lean_d + 60)]
    trick_at = []
    for dd in np.arange(100.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 380 for x in trick_at):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 10:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 22:
            continue
        trick_at.append(dd)
        if len(trick_at) >= 4:
            break
    for k, dd in enumerate(trick_at):
        pr, fr, _ = frame(dd)
        ramps.append({"p": (pr * SC).tolist(), "heading": round(heading(fr), 1), "type": "FF" if k % 2 == 0 else "BF",
                      "auto": True, "id": "trick%d" % k})
    print(f"Trickrampen: {len(trick_at)} bei {[round(x) for x in trick_at]}")

    # helpers ---------------------------------------------------------------------------------
    keep_p = np.concatenate([dense(P, 3.0)] + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts])

    def free_spot(c, r, top=None):
        """no road / shortcut within r in plan - roads clearly above `top` do not count"""
        dd_ = np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])
        if top is not None:
            dd_ = np.where(keep_p[:, 1] > top + 25, 1e9, dd_)
        return np.min(dd_) > r

    def revolve(mesh, c, prof, mat, k=12, cols=None, utile=4.0, vtile=1.0):
        for j in range(len(prof) - 1):
            (r0, y0), (r1, y1) = prof[j], prof[j + 1]
            for a in range(k):
                a0, a1 = 2 * math.pi * a / k + math.pi / k, 2 * math.pi * (a + 1) / k + math.pi / k
                p00 = c + [r0 * math.cos(a0), y0, r0 * math.sin(a0)]
                p01 = c + [r0 * math.cos(a1), y0, r0 * math.sin(a1)]
                p10 = c + [r1 * math.cos(a0), y1, r1 * math.sin(a0)]
                p11 = c + [r1 * math.cos(a1), y1, r1 * math.sin(a1)]
                v0, v1 = vtile * (1 - j / (len(prof) - 1)), vtile * (1 - (j + 1) / (len(prof) - 1))
                mesh.quad(p00, p10, p11, p01, mat, cols=cols,
                          uvs=[(a / k * utile, v0), (a / k * utile, v1), ((a + 1) / k * utile, v1), ((a + 1) / k * utile, v0)])

    def building(mesh, c, hx_, hz_, y0, y1, yaw, wall, top, tile=40.0, cols=None):
        """box with facade uvs in world units (windows keep their size)"""
        cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        pts = [(c[0] + x * cs + z * sn, c[2] - x * sn + z * cs) for x, z in ((-hx_, -hz_), (hx_, -hz_), (hx_, hz_), (-hx_, hz_))]
        cols = cols or [WARM] * 4
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            mesh.quad((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]), wall, cols=cols,
                      uvs=[(0, (y1 - y0) / tile), (L / tile, (y1 - y0) / tile), (L / tile, 0), (0, 0)])
        mesh.quad(*[(p[0], y1, p[1]) for p in pts[::-1]], top, cols=cols, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
        return pts

    def gable(mesh, c, hx_, hz_, y, h, yaw, mat):
        """red tiled gable roof (ridge along local x) on a house top"""
        cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        W_ = lambda x, z, yy: (c[0] + x * cs + z * sn, yy, c[2] - x * sn + z * cs)   # noqa: E731
        e = 1.5
        for sgn in (1, -1):
            q = [W_(-hx_ - e, sgn * (hz_ + e), y - 1), W_(hx_ + e, sgn * (hz_ + e), y - 1), W_(hx_ + e, 0, y + h), W_(-hx_ - e, 0, y + h)]
            mesh.quad(*(q if sgn < 0 else q[::-1]), mat, cols=[WARM] * 4, uvs=[(0, 0), (hx_ / 8, 0), (hx_ / 8, hz_ / 8), (0, hz_ / 8)])
        for sx in (1, -1):
            mesh.tri(W_(sx * hx_, -hz_, y), W_(sx * hx_, hz_, y), W_(sx * hx_, 0, y + h), T_("house2"), cols=[WARM] * 3)

    def slab(pts, hw, thick, side_mat, closed=False):
        dF, dS = frames(pts, closed=closed)
        hw = np.broadcast_to(np.asarray(hw, float), (len(pts),))
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        m = len(pts) if closed else len(pts) - 1
        for i in range(m):
            j = (i + 1) % len(pts)
            for sgn in (1, -1):
                o0, o1 = dS[i] * sgn * hw[i], dS[j] * sgn * hw[j]
                q = [pts[i] + o0, pts[j] + o1, pts[j] + o1 + [0, -thick, 0], pts[i] + o0 + [0, -thick, 0]]
                solid.quad(*(q if sgn > 0 else q[::-1]), side_mat, uvs=[(cum[i] / 14, 0), (cum[j] / 14 if j else cum[i] / 14 + 1, 0),
                                                                         (cum[j] / 14 if j else cum[i] / 14 + 1, 1), (cum[i] / 14, 1)])
            a, b = pts[i] + dS[i] * hw[i] + [0, -thick, 0], pts[j] + dS[j] * hw[j] + [0, -thick, 0]
            c_, d_ = pts[j] - dS[j] * hw[j] + [0, -thick, 0], pts[i] - dS[i] * hw[i] + [0, -thick, 0]
            solid.quad(a, b, c_, d_, side_mat)

    # 3. street ground (whole map), road slabs with the material of each zone
    allc = P[:, [0, 2]]
    lo, hi = allc.min(0) - 450, allc.max(0) + 450
    for x in np.arange(lo[0], hi[0], 150.0):
        for z in np.arange(lo[1], hi[1], 150.0):
            q = [(x, Y_ST - 0.6, z), (x, Y_ST - 0.6, z + 150), (x + 150, Y_ST - 0.6, z + 150), (x + 150, Y_ST - 0.6, z)]
            solid.quad(*q, T_("ground"), cols=[WARM] * 4, uvs=[(0, 0), (0, 6), (6, 6), (6, 0)])
    for run in runs_of(range(n)):
        pass
    Pd = dense(P, 3.0)
    jd = nearest(Pd, P)[1]
    zone_side = {0: "stone", 1: "bridge", 2: "curb"}
    for z in (0, 1, 2):
        for run in runs_of([k for k in range(len(Pd)) if parts[jd[k]] == z]):
            if len(run) > 1:
                slab(Pd[run[0]:run[-1] + 1], ROAD_HALF + 1.0, 5.0, T_(zone_side[z]))

    # 4. rooftops: houses carry the road, more houses with red gable roofs around
    n_house = 0
    facades = ["house", "house2", "house3"]
    for run in runs_of(roofs + [i for i in street if P[i][1] > Y_ST + 30]):
        pts = dense(P[run], 24.0, closed=False)
        hF, hS = frames(pts, closed=False)
        for i in range(len(pts)):
            # roof under the LOWEST road point above the house (user 2026-12-05: "Gebäudeteile stehen durch
            # die Strecke" - the roof sat 5.2 under the road only at the house centre, on the sloped road its
            # ends stuck out up to 14). Local z is the driving direction: 12.5 along, ROAD_HALF + 6 across
            # (the two were swapped: 66 long houses under a 54 wide road).
            near = Pd[(np.hypot(Pd[:, 0] - pts[i][0], Pd[:, 2] - pts[i][2]) < 12.5 + ROAD_HALF + 6) & (np.abs(Pd[:, 1] - pts[i][1]) < 30)]
            top = (min(pts[i][1], float(near[:, 1].min())) if len(near) else pts[i][1]) - 5.2
            if top < Y_ST + 12:
                continue
            building(city, pts[i], ROAD_HALF + 6, 12.5, Y_ST, top, heading(hF[i]), T_(facades[i % 3]), T_("slate"), tile=36)
            n_house += 1
    roof_zone = P[roofs] if roofs else P[:1]
    for _ in range(2500):
        if n_house >= 190:
            break
        base = roof_zone[int(rng.integers(len(roof_zone)))]
        c = base + np.array([rng.uniform(-260, 260), 0, rng.uniform(-260, 260)])
        hx_, hz_ = float(rng.uniform(12, 22)), float(rng.uniform(10, 16))
        top = float(base[1] - rng.uniform(8, 45))
        if top < Y_ST + 25 or not free_spot(c, max(hx_, hz_) * 1.2 + ROAD_HALF + 4, top + 30):
            continue
        if math.hypot(c[0] - sp_c[0], c[2] - sp_c[2]) < sp_r + 40:
            continue
        yaw = float(rng.choice([0, 15, 30, 45, 60, 75, 90]) + rng.uniform(-4, 4))
        building(city, c, hx_, hz_, Y_ST, top, yaw, T_(facades[int(rng.integers(3))]), T_("roof"), tile=36)
        gable(city, c, hx_, hz_, top, float(rng.uniform(8, 14)), yaw, T_("roof"))
        n_house += 1
    print(f"Altstadt: {n_house} Häuser")

    # 5. the clock tower in the spiral (Rooftop Run): stone shaft, four clock faces, slate spire
    if spiral:
        ylow = min(P[i][1] for i in spiral)
        yhigh = max(P[i][1] for i in spiral)
        th = sp_r - ROAD_HALF - 7
        c = sp_c * [1, 0, 1]
        top_y = yhigh + 55
        building(city, c + [0, Y_ST, 0], th, th, Y_ST, top_y, 0.0, T_("tower"), T_("slate"), tile=30)
        for k in range(4):
            a = k * math.pi / 2
            nrm = np.array([math.sin(a), 0, math.cos(a)])
            t_ = np.array([nrm[2], 0, -nrm[0]])
            m_ = c + nrm * (th + 0.4) + [0, top_y - th * 0.9, 0]
            hs = th * 0.8
            city.quad(m_ - t_ * hs - [0, hs, 0], m_ + t_ * hs - [0, hs, 0], m_ + t_ * hs + [0, hs, 0], m_ - t_ * hs + [0, hs, 0], T_("clock"),
                      cols=[[255, 240, 215, 255]] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        revolve(city, c + [0, top_y, 0], [(th * 1.42, 0), (th * 0.15, th * 2.2), (0, th * 2.4)], T_("slate"), k=4, cols=[WARM] * 4, utile=2, vtile=3)
        # stone brackets under the spiral road
        for i in spiral[::3]:
            q = P[i]
            to_c = c - q
            to_c[1] = 0
            L_ = np.linalg.norm(to_c)
            d_ = to_c / (L_ + 1e-9)
            a_ = q + d_ * (L_ - th) + [0, -5, 0]
            b_ = q - d_ * (ROAD_HALF - 2) + [0, -5, 0]
            sd = np.array([d_[2], 0, -d_[0]]) * 2.5
            city.quad(a_ - sd, b_ - sd, b_ - sd + [0, -9, 0], a_ - sd + [0, -16, 0], T_("tower"), cols=[WARM] * 4)
            city.quad(a_ + sd + [0, -16, 0], b_ + sd + [0, -9, 0], b_ + sd, a_ + sd, T_("tower"), cols=[WARM] * 4)

    # 6. skyscrapers round the bridge, pillars under it, the leaning tower over the road
    n_sky = 0
    sky_zone = P[sky_i]
    wins = ["win1", "win2", "win3", "win4"]
    for _ in range(3000):
        if n_sky >= 46:
            break
        base = sky_zone[int(rng.integers(len(sky_zone)))]
        c = base + np.array([rng.uniform(-330, 330), 0, rng.uniform(-330, 330)])
        hx_, hz_ = float(rng.uniform(20, 42)), float(rng.uniform(20, 42))
        if not free_spot(c, max(hx_, hz_) * 1.45 + ROAD_HALF + 6):
            continue
        if any(math.hypot(c[0] - q[0], c[2] - q[2]) < 200 for q in roof_zone[::6]):
            continue
        h_ = float(rng.uniform(320, 640))
        yaw = float(rng.uniform(0, 90))
        building(city, c, hx_, hz_, Y_ST, Y_ST + h_, yaw, T_(wins[int(rng.integers(4))]), T_("top"), tile=60, cols=[[235, 205, 175, 255]] * 4)
        if rng.random() < 0.3:                                  # billboard on the roof
            f_ = np.array([math.cos(math.radians(yaw)), 0, -math.sin(math.radians(yaw))])
            b0 = c + [0, Y_ST + h_, 0] - f_ * hx_ * 0.8
            b1 = c + [0, Y_ST + h_, 0] + f_ * hx_ * 0.8
            city.quad(b0 + [0, 4, 0], b1 + [0, 4, 0], b1 + [0, 4 + hx_ * 0.8, 0], b0 + [0, 4 + hx_ * 0.8, 0], T_("board"), uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            city.quad(b1 + [0, 4, 0], b0 + [0, 4, 0], b0 + [0, 4 + hx_ * 0.8, 0], b1 + [0, 4 + hx_ * 0.8, 0], T_("board"), uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        n_sky += 1
    for run in runs_of(sky_i + [i for i in street if P[i][1] > Y_ST + 8]):
        pts = dense(P[run], 55.0, closed=False)
        for q in pts[1:-1]:
            if q[1] - Y_ST < 12:
                continue
            revolve(city, q * [1, 0, 1] + [0, Y_ST, 0], [(5, 0), (5, q[1] - Y_ST - 5)], T_("pillar"), k=6, utile=1, vtile=(q[1] - Y_ST) / 30)
    for run in runs_of(sky_i):                                  # guard rails along the bridge
        pts = dense(P[run], 6.0, closed=False)
        hF, hS = frames(pts, closed=False)
        for i in range(len(pts) - 1):
            for sgn in (1, -1):
                a, b = pts[i] + hS[i] * sgn * (ROAD_HALF + 0.8), pts[i + 1] + hS[i + 1] * sgn * (ROAD_HALF + 0.8)
                q = [a, b, b + [0, 3.2, 0], a + [0, 3.2, 0]]
                city.quad(*(q if sgn > 0 else q[::-1]), T_("rail"), uvs=[(0, 1), (1, 1), (1, 0.5), (0, 0.5)])
    # the leaning tower: stands beside the road and leans over it (the riders pass ~40 below it)
    q0, f0, s0 = P[lean_i], F[lean_i], S[lean_i]
    side = 1.0 if rng.random() < 0.5 else -1.0
    th_, tilt = 26.0, math.radians(24)
    h_road = q0[1] - Y_ST + 42
    dist = ROAD_HALF + th_ + 4 + h_road * math.tan(tilt)
    base_c = q0 * [1, 0, 1] + [0, Y_ST, 0] + s0 * side * dist

    def lean_clear(bc, sd):
        """the leaning shaft must not cut through a shortcut below it (2026-12-03: facade over the
        power side street, 7 units above it)"""
        inw = -s0 * sd
        for sh_ in shortcuts:
            for q_ in dense(np.array(sh_["pts"]), 4.0, closed=False):
                cpos = bc + inw * math.tan(tilt) * max(0.0, q_[1] + 8 - Y_ST)
                if math.hypot(q_[0] - cpos[0], q_[2] - cpos[2]) < th_ * 1.45 + sh_["half_width"]:
                    return False
        return True
    if not lean_clear(base_c, side):
        side = -side
        base_c = q0 * [1, 0, 1] + [0, Y_ST, 0] + s0 * side * dist
    if free_spot(base_c, th_ + 6) and lean_clear(base_c, side):
        inward = -s0 * side
        up_t = np.array([0, math.cos(tilt), 0]) + inward * math.sin(tilt)
        corners = [base_c + f0 * x + inward * z for x, z in ((-th_, -th_), (th_, -th_), (th_, th_), (-th_, th_))]
        H = 430.0
        tops = [c_ + up_t * H for c_ in corners]
        for i in range(4):
            a, b = corners[i], corners[(i + 1) % 4]
            city.quad(a, b, tops[(i + 1) % 4], tops[i], T_("win2"), cols=[[220, 185, 160, 255]] * 4, uvs=[(0, H / 60), (1.2, H / 60), (1.2, 0), (0, 0)])
        city.quad(*tops[::-1], T_("top"))
        print(f"Schiefer Turm bei Kurspunkt {lean_i}, Fuß {dist:.0f} neben der Straße")
    print(f"Hochhäuser: {n_sky}")

    # 7. street canyon: facades close beside the road, plaza with kiosks (obstacles, flag 8)
    n_fac = 0
    open_set = set(i for o in opens for i in range(o["ia"] - 2, o["ib"] + 3))
    for run in runs_of([i for i in street if i not in open_set and P[i][1] < Y_ST + 30]):
        pts = dense(P[run], 30.0, closed=False)
        hF, hS = frames(pts, closed=False)
        for i in range(len(pts)):
            for sgn in (1, -1):
                hz_ = float(rng.uniform(14, 22))
                c = pts[i] + hS[i] * sgn * (ROAD_HALF + 6 + hz_)
                if not free_spot(c, hz_ + ROAD_HALF + 2):
                    continue
                h_ = float(rng.uniform(60, 170))
                building(city, c, 15.5, hz_, Y_ST, Y_ST + h_, heading(hF[i]), T_(["wall", "wall2", "win3", "house3"][(i + (sgn > 0)) % 4]),
                         T_("top"), tile=40)
                n_fac += 1
    n_kiosk = 0
    for o in opens:
        for _ in range(300):
            if n_kiosk >= 7:
                break
            jj = int(rng.integers(o["ia"] + 2, o["ib"] - 1))
            hwj = o["half"][jj - o["ia"]] / SC
            c = P[jj] + S[jj] * rng.uniform(-hwj + 12, hwj - 12)
            if np.min(np.hypot(P[:, 0] - c[0], P[:, 2] - c[2])) < 17:
                continue
            if any(np.hypot(*(np.array(q_)[[0, 2]] - c[[0, 2]])) < 28 for q_ in [x for sh in shortcuts for x in sh["pts"]]):
                continue
            c[1] = P[jj][1]
            box(solid, c, 5.0, 5.0, 7.0, float(rng.uniform(0, 90)), T_("kiosk"), T_("kiosk"), y0=c[1] - 0.5)
            revolve(city, c + [0, 7, 0], [(9, 0), (0.3, 4)], T_("house2"), k=8, cols=[[255, 120, 90, 255]] * 4)
            n_kiosk += 1
        # plaza floor: cobblestones (only where no road band lies)
        run = list(range(o["ia"], o["ib"] + 1))
        pts = dense(P[run], 3.0, closed=False)
        dF, dS = frames(pts, closed=False)
        hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(run)), o["half"]) / SC
        for i in range(len(pts) - 1):
            for sgn in (1, -1):
                q = [pts[i] + dS[i] * sgn * ROAD_HALF, pts[i + 1] + dS[i + 1] * sgn * ROAD_HALF,
                     pts[i + 1] + dS[i + 1] * sgn * hw[i + 1], pts[i] + dS[i] * sgn * hw[i]]
                q = [p_ + [0, -0.15, 0] for p_ in q]
                solid.quad(*(q if sgn < 0 else q[::-1]), T_("plaza"), cols=[WARM] * 4, uvs=[(p_[0] / 15, p_[2] / 15) for p_ in (q if sgn < 0 else q[::-1])])
    print(f"Straßenschlucht: {n_fac} Fassaden, Platz: {n_kiosk} Kioske")

    # 8. road band, power side streets
    Pd6 = dense(P, 6.0)
    _dd, near_i = nearest(Pd6, P)
    zone_mat = [int(parts[j]) for j in near_i]
    band = dt.road_band(Pd6 * SC, zone_mat, skip=np.zeros(len(Pd6), bool), rail=0)
    band["col"] = (band["col"].astype(np.float32) * np.array([1.0, 0.86, 0.72, 1.0])).astype(np.uint8)   # evening light
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("plaza"), uvs=U, cols=[WARM] * 3)
        dist = nearest(seg, dense(P, 3.0))[0]
        off = np.nonzero(dist > ROAD_HALF + 2)[0]
        if len(off) > 3:
            sub = seg[off[0]:off[-1] + 1]
            slab(sub, 110 / SC + 1, 5.0, T_("curb"))
            for q in dense(sub, 50.0, closed=False)[1:-1]:
                if q[1] - Y_ST > 12:
                    revolve(city, q * [1, 0, 1] + [0, Y_ST, 0], [(4, 0), (4, q[1] - Y_ST - 5)], T_("pillar"), k=6, utile=1)
    # tram cables: poles at the speed rails' ends
    for r_ in rails:
        pts = np.array(r_["pts"])
        for q in (pts[0], pts[len(pts) // 2], pts[-1]):
            revolve(city, q * [1, 0, 1] + [0, Y_ST, 0], [(1.2, 0), (1.2, q[1] - Y_ST + 4)], T_("pillar"), k=6, utile=1)

    # 9. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["curb"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for k_, (p, f, chain) in enumerate(fly_chains):
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0, "id": "fly%d" % k_})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    n_pow = 0
    for seg in roads:                                             # parked cars block the side streets
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        dist = nearest(seg, dense(P, 3.0))[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for dd_ in np.arange(sL[i0], sL[-1] - 30, 28.0)[:4]:
            i = int(np.searchsorted(sL, dd_))
            for o in np.linspace(-110 / SC + 4, 110 / SC - 4, 4):
                objects.append({"type": se.POWER, "pos": (seg[i] + sS[i] * o + [0, 0.1, 0]).tolist(), "yaw": heading(sF[i]), "src": 9, **se.POWER_KIND})
                n_pow += 1
    busy = [(course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) - 30, course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) + 40) for r_ in ramps]
    busy.append(sp_d)
    for sh in shortcuts:
        d1, d2 = course_d(np.array(sh["pts"][0]), sh["pts"][0][1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        sd_ = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * sd_ * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)       # noqa: E731
    for dd in np.arange(260, total_r - 120, 180.0):                 # parked cars along the street edge
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        sgn = 1 if int(dd / 180) % 2 else -1
        for k in range(3):
            q = at(dd + k * 9) + s * sgn * (ROAD_HALF - 5) + [0, 0.1, 0]
            objects.append({"type": se.POWER, "pos": q.tolist(), "yaw": heading(f), "src": 9, **se.POWER_KIND})
            n_pow += 1
    n_pit = 0
    open_d = [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    for frac in (0.15, 0.50, 0.82):
        x = next((x for x in sorted(np.arange(frac * total_r - 180, frac * total_r + 180, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25) and not any(a_ - 10 < x < b_ + 10 for a_, b_ in open_d)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, sd_, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * sd_ + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    for dd in np.arange(140, total_r - 80, 130.0):
        if not free(dd, dd + 30):
            continue
        for k in range(4):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(300, total_r - 80, 200.0):
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f), **({"variant": 4} if o == 0 else {})})
    for dd in np.arange(550, total_r - 80, 550.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is not None:
            p, f, s = frame(x)
            objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})

    # 10. path ride up the clock tower
    if spiral:
        rp = [P[max(0, spiral[0] - 1)]] + [P[i] for i in spiral] + [P[min(n - 1, spiral[-1] + 1)]]
        route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 18, "orient": "upright"}]

    # 11. save
    solid.save(os.path.join(DIR, "gelaende.npz"))
    city.save(os.path.join(DIR, "stadt.npz"))
    pieces["gelaende"] = {"kind": "raw", "name": "Straße, Fahrbahnränder, Platz", "file": TRACK + "/gelaende.npz", "textures": [ALL[k] for k in SOLID]}
    pieces["stadt"] = {"kind": "raw", "name": "Altstadt, Uhrturm, Hochhäuser", "file": TRACK + "/stadt.npz", "textures": [ALL[k] for k in NOCOLL]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "stadt", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#ff9a60", "amount": 0.22, "skip": [CITY["clock"]["name"], CITY["board"]["name"]]}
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
    route["sky"] = "abend"
    route.pop("sky_stage", None)
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(ALL[k]["name"] for k in NOCOLL))
    nsolid = bm.mark_flags((TEX["kiosk"]["name"],), 8)
    nb = se.add_rail_bars(rails, SC, se.rail_style("bruecke", TEX["bridge"]["url"], tile=2.5))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(1, DIR, "abend")
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Sunset Heights neu: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schienen, Hindernis-Kollision {nsolid}, "
          f"Rampen {[r_['type'] for r_ in ramps]}, {n_pow} Autos, {n_pit // 2} Tankstellen, Objekte {n_obj}: "
          f"{', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03: cars in the ground)
    strecke_check.snap_objects(TRACK)
    strecke_check.main(TRACK)
