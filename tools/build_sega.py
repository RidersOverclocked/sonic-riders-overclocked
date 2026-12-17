"""SEGA Legends (SEGA region, third track, slot 8-3): an extra long section track through famous
Sonic stages (user 2026-12-02 / 2026-12-03: "Abschnitte aus den bekanntesten Sonic-Leveln, mit
Pfadfahrten verbunden" - "eine extralange Abschnittsstrecke").

    python tools/build_sega.py

Open route (start and goal apart), three sections like Seaside Hill:
  1. City Escape (SA2: steep San Francisco streets, the board start) -> jump down to Seaside Hill
     (Heroes: white stone walkways over the sea, checkered arches, cliff islands);
  2. spring up to Green Hill (Generations: checkered earth, palms, sunflowers, totems, a loop) ->
     up to Speed Highway (Generations: highway between skyscrapers, neon signs);
  3. up into Sky Sanctuary (Generations: white ruins, arches and pillars on floating islands) - goal.
Path rides join the stages (no road there); a cloud sea far below kills.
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

NAME = "sega_mix"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
_GENS = json.load(open(os.path.join(bk.LIB, "_gens", "texmap.json"), encoding="utf-8"))


def ce(n):
    return {"name": n, "url": "_sa2b/stg13/tex/%s.png" % n}


def sh(n):
    return {"name": n, "url": "seaside_hill/tex/%s.png" % n}


def gn(n):
    return {"name": n, "url": _GENS[n.lower()]}


def own(n):
    return {"name": n, "url": TRACK + "/" + n + ".png"}


TEX = {   # solid
    "ce_side": ce("scity128_44"), "walk": ce("scity256_1"), "sh_side": sh("m1_1010"), "sea": sh("k1_umi02"),
    "gh_check": gn("ghz_rock_yy1_wall01_dif"), "gh_grass": gn("ghz_ground_sk1_grass01_dif"),
    "sp_side": gn("sph_metal_tn1_roadpartsA_dif"), "ss_side": gn("ssz_rock_km1_wall01_dif"), "ss_top": gn("ssz_ground_km1_greenglass01_dif"),
    "runup": gn("sph_ground_tn1_asphaltA_dif") | {"name": "sph_asphalt_anlauf"},
}
SCENE = {  # scenery without collision
    "f1": ce("scity128_26"), "f2": ce("scity128_10"), "f3": ce("scity128_13"), "f4": ce("scity128_35"), "f5": ce("scity128_37"),
    "f6": ce("scity128_3"), "roof": ce("scity64_11"), "tree": ce("miu256_ce001"),
    "pillar_sh": sh("m1_1007"), "arch": sh("m1_2004"), "cliff": sh("k1_sya01"), "cliff_top": sh("k1_kuj12"),
    "palm": gn("ghz_obj_km1_palm01_dif"), "sunfl": gn("ghz_obj_km1_sunflower01_dif"), "totem": gn("ghz_km1_totemA01_dif"),
    "flowers": gn("ghz_plant_km1_flowerbed01_dif"),
    "w1": gn("sph_wall_tn1_window01_dif"), "w2": gn("sph_wall_tn1_window03_dif"), "w3": gn("sph_wall_tn1_window08_dif"),
    "w4": gn("sph_wall_tn1_window12_dif"), "btop": gn("sph_st1_bldg_top_small_dif"), "neon": gn("sph_etc_tk1_neonsignA_dif"),
    "sp_pillar": gn("sph_wall_tn1_concrete_dif"),
    "ss_pillar": gn("ssz_rock_km1_normalpillar01_dif"), "ss_arch": gn("ssz_rock_yk1_arch01_dif"), "ss_moss": gn("ssz_rock_km1_moss01_dif"),
    "ss_relief": gn("ssz_rock_km1_relief01_dif"),
}
DEADTEX = {"clouds": own("sg_wolken")}
ALL = {**TEX, **SCENE, **DEADTEX}
ROAD_TEX = [ce("scity128_1"), sh("m1_1004"), gn("ghz_ground_sk1_earth01_dif"), gn("sph_ground_tn1_asphaltA_dif"), gn("ssz_rock_km1_FVroad01_dif")]
SOLID, NOCOLL, DEADLY = list(TEX), list(SCENE), list(DEADTEX)

ROAD_HALF = dt.ROAD_W / 2 / SC
ITEM_H = 0.0
PIT = 0x82A
CLOUD_Y = 40.0
GLOW = [255, 255, 255, 255]


def cloud_texture():
    from PIL import Image
    rng = np.random.default_rng(3)
    n = 128
    base = np.zeros((n, n), np.float32)
    for k in (4, 8, 16, 32):                          # tileable value noise
        g = rng.random((k, k)).astype(np.float32)
        up = np.kron(g, np.ones((n // k, n // k), np.float32))
        base += up / k * 4
    base = (base - base.min()) / (base.max() - base.min())
    rgb = np.dstack([200 + 55 * base, 210 + 45 * base, 235 + 20 * base])
    Image.fromarray(np.dstack([rgb, np.full((n, n), 255)]).astype(np.uint8), "RGBA").save(os.path.join(DIR, "sg_wolken.png"))


def course():
    route = json.load(open(os.path.join(DIR, "route.json")))
    P = np.array([q["p"] for q in route["points"]], float)
    P[:, 1] -= dt.LIFT
    P /= SC
    C = dt.expand(dt.TRACKS[NAME]["pts"])
    _Q, parts = dt.closed_spline(C, dt.STEP, closed=False)
    return route, P, np.array(parts[:len(P)])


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
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts = course()
    cloud_texture()
    n = len(P)
    for o in route.get("open", []):
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(8)
    F, S = frames(P, closed=False)
    plan = json.load(open(os.path.join(DIR, "bauplan.json"), encoding="utf-8"))
    pieces, placed = plan["pieces"], plan["placed"]
    Dd = np.arange(0, total_r, 5.0)
    R = np.array([es._route_at(corr, x) for x in Dd])

    def at(dd):
        return np.array(es._route_at(corr, min(max(dd, 0.0), total_r - 0.01)))

    def frame(dd):
        p, q = at(dd), at(dd + 6)
        if dd + 6 >= total_r:
            p, q = at(dd - 6), at(dd)
        f = q - p
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        return at(dd), f, np.array([f[2], 0, -f[0]])

    def course_d(q, near_y=None):
        d = np.linalg.norm(R[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1)
        if near_y is not None:
            d = d + np.abs(R[:, 1] - near_y) * 3
        return float(Dd[np.argmin(d)])

    def heading(f):
        return math.degrees(math.atan2(f[0], f[2]))

    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)

    def near_i(xz):
        return int(np.argmin(np.hypot(P[:, 0] - xz[0], P[:, 2] - xz[1])))

    # path rides between the stages (no road there), section ends at two of them
    ride_idx = [(near_i(a), near_i(b)) for a, b in spec["ride_ends"]]
    in_ride = np.zeros(n, bool)
    for a, b in ride_idx:
        in_ride[a + 1:b] = True
    rides = []
    for a, b in ride_idx:
        rp = [P[i] for i in range(max(0, a - 1), min(n, b + 2))]
        rides.append({"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 18, "orient": "upright"})
    sec_d = [float(corr.cum[near_i(xz)]) - 8.0 for xz in spec["section_at"]]
    route["sections"] = [round(d * SC, 1) for d in sec_d]
    ride_d = [(float(corr.cum[a]) - 30, float(corr.cum[b]) + 30) for a, b in ride_idx]
    print(f"Länge {total_r:.0f}, Abschnitte bei {[round(d) for d in sec_d]}, Pfadfahrten {[(round(a), round(b)) for a, b in ride_d]}")

    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn"]
    solid = Mesh([ALL[k]["name"] for k in SOLID])
    scene = Mesh([ALL[k]["name"] for k in NOCOLL])
    deadly = Mesh([ALL[k]["name"] for k in DEADLY])
    T_ = lambda k: ALL[k]["name"]                       # noqa: E731

    # 1. shortcuts
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, roads, fly_chains = [], [], [], [], [], []
    for sh_ in drafts:
        Sp = np.array(sh_["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh_["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            k = np.arange(len(pts))
            w = np.minimum(np.clip(k / 15, 0, 1), np.clip((len(pts) - 1 - k) / 15, 0, 1))
            pts[:, 1] = pts[:, 1] + 1.0 + 6.0 * w
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
        elif sh_["type"] == "fly":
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

    # 2. trick ramps (flat straight stretches, not near rides / shortcuts / ends)
    busy_sc = [(course_d(np.array(s_["pts"][0]), s_["pts"][0][1]) - 25, course_d(np.array(s_["pts"][-1]), s_["pts"][-1][1]) + 25) for s_ in shortcuts]
    busy_sc += [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in route.get("open", [])]
    busy_sc += ride_d + [(0, 100), (total_r - 150, total_r)] + [(d - 40, d + 40) for d in sec_d]
    trick_at = []
    for dd in np.arange(120.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 600 for x in trick_at):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 10:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 22:
            continue
        trick_at.append(dd)
        if len(trick_at) >= 7:
            break
    for k, dd in enumerate(trick_at):
        pr, fr, _ = frame(dd)
        ramps.append({"p": (pr * SC).tolist(), "heading": round(heading(fr), 1), "type": "FF" if k % 2 == 0 else "BF",
                      "auto": True, "id": "trick%d" % k})
    print(f"Trickrampen: {len(trick_at)}")

    keep_p = np.concatenate([dense(P, 3.0, closed=False)] + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts])

    def free_spot(c, r):
        return np.min(np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])) > r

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

    def building(mesh, c, hx_, hz_, y0, y1, yaw, wall, top, tile=40.0):
        cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        pts = [(c[0] + x * cs + z * sn, c[2] - x * sn + z * cs) for x, z in ((-hx_, -hz_), (hx_, -hz_), (hx_, hz_), (-hx_, hz_))]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            mesh.quad((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]), wall,
                      uvs=[(0, (y1 - y0) / tile), (L / tile, (y1 - y0) / tile), (L / tile, 0), (0, 0)])
        mesh.quad(*[(p[0], y1, p[1]) for p in pts[::-1]], top, uvs=[(0, 0), (hx_ / 10, 0), (hx_ / 10, hz_ / 10), (0, hz_ / 10)])

    def billboard(mesh, c, w, h, mat, cols=None):
        for a in (0.3, 0.3 + math.pi / 2):
            dv = np.array([math.cos(a), 0, math.sin(a)]) * w
            mesh.quad(c - dv, c + dv, c + dv + [0, h, 0], c - dv + [0, h, 0], mat, cols=cols, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])

    def deck(pts, hw, depth, side, top=None, closed=False):
        """road deck: vertical sides `depth` deep (to the ground / cloud sea), optional top beside the road"""
        dF, dS = frames(pts, closed=closed)
        hw = np.broadcast_to(np.asarray(hw, float), (len(pts),))
        dep = np.broadcast_to(np.asarray(depth, float), (len(pts),))
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        for i in range(len(pts) - 1):
            j = i + 1
            for sgn in (1, -1):
                o0, o1 = dS[i] * sgn * hw[i], dS[j] * sgn * hw[j]
                if top and hw[i] > ROAD_HALF + 0.5:
                    r0, r1 = dS[i] * sgn * ROAD_HALF, dS[j] * sgn * ROAD_HALF
                    q = [pts[i] + r0 + [0, -0.1, 0], pts[j] + r1 + [0, -0.1, 0], pts[j] + o1 + [0, -0.1, 0], pts[i] + o0 + [0, -0.1, 0]]
                    solid.quad(*(q if sgn < 0 else q[::-1]), top, uvs=[(p_[0] / 20, p_[2] / 20) for p_ in (q if sgn < 0 else q[::-1])])
                q = [pts[i] + o0, pts[j] + o1, pts[j] + o1 + [0, -dep[j], 0], pts[i] + o0 + [0, -dep[i], 0]]
                solid.quad(*(q if sgn > 0 else q[::-1]), side, uvs=[(cum[i] / 16, 0), (cum[j] / 16, 0), (cum[j] / 16, dep[j] / 16), (cum[i] / 16, dep[i] / 16)])

    # 3. per stage: road decks and scenery
    lo, hi = P[:, [0, 2]].min(0) - 600, P[:, [0, 2]].max(0) + 600
    for x in np.arange(lo[0], hi[0], 300.0):                        # cloud sea far below (deadly)
        for z in np.arange(lo[1], hi[1], 300.0):
            q = [(x, CLOUD_Y, z), (x, CLOUD_Y, z + 300), (x + 300, CLOUD_Y, z + 300), (x + 300, CLOUD_Y, z)]
            deadly.quad(*q, T_("clouds"), uvs=[(0, 0), (0, 2), (2, 2), (2, 0)])
    counts = {}
    for z_ in range(5):
        for run in runs_of([i for i in range(n) if parts[i] == z_ and not in_ride[i]]):
            if len(run) < 2:
                continue
            pts = dense(P[run], 3.0, closed=False)
            hF, hS = frames(pts, closed=False)
            if z_ == 0:     # City Escape: sidewalks, Victorian houses down to the clouds
                deck(pts, ROAD_HALF + 7, pts[:, 1] - CLOUD_Y, T_("ce_side"), top=T_("walk"))
                for i in range(0, len(pts), 9):
                    for sgn in (1, -1):
                        hz_ = float(rng.uniform(12, 18))
                        c = pts[i] + hS[i] * sgn * (ROAD_HALF + 8 + hz_)
                        if not free_spot(c, hz_ + ROAD_HALF + 4):
                            continue
                        building(scene, c, 13.0, hz_, CLOUD_Y, pts[i][1] + float(rng.uniform(25, 70)), heading(hF[i]),
                                 T_(["f1", "f2", "f3", "f4", "f5", "f6"][int(rng.integers(6))]), T_("roof"), tile=26)
                        counts["Häuser"] = counts.get("Häuser", 0) + 1
                    if i % 27 == 0:
                        billboard(scene, pts[i] + hS[i] * (ROAD_HALF + 3), 6, 16, T_("tree"))
            elif z_ == 1:   # Seaside Hill: stone walkway on pillars over the sea, arches, cliff islands
                deck(pts, ROAD_HALF + 2, 6.0, T_("sh_side"))
                for i in range(0, len(pts), 14):
                    for sgn in (1, -1):
                        c = pts[i] + hS[i] * sgn * (ROAD_HALF - 2)
                        revolve(scene, c * [1, 0, 1] + [0, CLOUD_Y, 0], [(3.5, 0), (3.5, c[1] - CLOUD_Y - 6)], T_("pillar_sh"), k=6, utile=1, vtile=3)
                for i in range(20, len(pts) - 20, 80):
                    for sgn in (1, -1):
                        c = pts[i] + hS[i] * sgn * (ROAD_HALF + 4)
                        building(scene, c, 3.0, 3.0, c[1] - 1, c[1] + 26, heading(hF[i]), T_("arch"), T_("arch"), tile=26)
                    a_, b_ = pts[i] + hS[i] * (ROAD_HALF + 7) + [0, 26, 0], pts[i] - hS[i] * (ROAD_HALF + 7) + [0, 26, 0]
                    scene.quad(a_, b_, b_ + [0, 6, 0], a_ + [0, 6, 0], T_("arch"), uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
                    scene.quad(b_, a_, a_ + [0, 6, 0], b_ + [0, 6, 0], T_("arch"), uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
                    counts["Bögen"] = counts.get("Bögen", 0) + 1
            elif z_ == 2:   # Green Hill: checkered earth blocks with grass tops, palms, sunflowers, totems
                deck(pts, ROAD_HALF + 22, pts[:, 1] - CLOUD_Y, T_("gh_check"), top=T_("gh_grass"))
                for i in range(6, len(pts), 11):
                    sgn = 1 if (i // 11) % 2 else -1
                    c = pts[i] + hS[i] * sgn * (ROAD_HALF + 12)
                    kind = (i // 11) % 4
                    if kind == 0:
                        billboard(scene, c, 9, 30, T_("palm"))
                    elif kind == 1:
                        billboard(scene, c, 4, 12, T_("sunfl"))
                    elif kind == 2:
                        building(scene, c, 3.5, 3.5, c[1] - 0.5, c[1] + 16, heading(hF[i]), T_("totem"), T_("totem"), tile=16)
                    else:
                        billboard(scene, c, 6, 4, T_("flowers"))
                k = len(pts) // 2                                   # a big loop beside the road
                c = pts[k] + hS[k] * (ROAD_HALF + 45)
                f_, up = hF[k], np.array([0, 1.0, 0])
                rr = 32.0
                for a in range(20):
                    a0, a1 = 2 * math.pi * a / 20, 2 * math.pi * (a + 1) / 20
                    p0 = c + f_ * rr * math.sin(a0) + up * (rr - rr * math.cos(a0))
                    p1 = c + f_ * rr * math.sin(a1) + up * (rr - rr * math.cos(a1))
                    w_ = hS[k] * 7
                    scene.quad(p0 - w_, p1 - w_, p1 + w_, p0 + w_, T_("gh_check") if False else T_("totem"), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
                    scene.quad(p0 + w_, p1 + w_, p1 - w_, p0 - w_, T_("totem"), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
            elif z_ == 3:   # Speed Highway: highway with red-arrow sides on pillars, skyscrapers, neon
                deck(pts, ROAD_HALF + 1, 7.0, T_("sp_side"))
                for i in range(0, len(pts), 18):
                    revolve(scene, pts[i] * [1, 0, 1] + [0, CLOUD_Y, 0], [(6, 0), (6, pts[i][1] - CLOUD_Y - 7)], T_("sp_pillar"), k=6, utile=1, vtile=6)
                for _ in range(60):
                    if counts.get("Hochhäuser", 0) >= 26:
                        break
                    base = pts[int(rng.integers(len(pts)))]
                    c = base + np.array([rng.uniform(-260, 260), 0, rng.uniform(-260, 260)])
                    hx_, hz_ = float(rng.uniform(20, 38)), float(rng.uniform(20, 38))
                    if not free_spot(c, max(hx_, hz_) * 1.45 + ROAD_HALF + 6):
                        continue
                    building(scene, c, hx_, hz_, CLOUD_Y, base[1] + float(rng.uniform(80, 300)), float(rng.uniform(0, 90)),
                             T_(["w1", "w2", "w3", "w4"][int(rng.integers(4))]), T_("btop"), tile=50)
                    if rng.random() < 0.5:
                        billboard(scene, c + [0, base[1] + 10, 0] + np.array([hx_ + 1, 0, 0]), 12, 18, T_("neon"), cols=[GLOW] * 4)
                    counts["Hochhäuser"] = counts.get("Hochhäuser", 0) + 1
            else:           # Sky Sanctuary: ruin deck, floating islands under it, pillars and arches
                deck(pts, ROAD_HALF + 10, 10.0, T_("ss_side"), top=T_("ss_top"))
                for i in range(0, len(pts), 22):
                    revolve(scene, pts[i] + [0, -10, 0], [(0, -70), (14, -40), (24, -12), (ROAD_HALF + 10, 0)], T_("ss_moss"), k=10, utile=3)
                for i in range(10, len(pts), 16):
                    for sgn in (1, -1):
                        c = pts[i] + hS[i] * sgn * (ROAD_HALF + 6)
                        if (i // 16) % 3 == 0:
                            revolve(scene, c, [(3.2, 0), (3.2, 30), (4.5, 31), (4.5, 33)], T_("ss_pillar"), k=8, utile=1, vtile=2)
                for i in range(30, len(pts) - 30, 90):
                    for sgn in (1, -1):
                        c = pts[i] + hS[i] * sgn * (ROAD_HALF + 4)
                        building(scene, c, 3.5, 3.5, c[1] - 1, c[1] + 34, heading(hF[i]), T_("ss_relief"), T_("ss_relief"), tile=20)
                    a_, b_ = pts[i] + hS[i] * (ROAD_HALF + 8) + [0, 34, 0], pts[i] - hS[i] * (ROAD_HALF + 8) + [0, 34, 0]
                    for q in ((a_, b_), (b_, a_)):
                        scene.quad(q[0], q[1], q[1] + [0, 10, 0], q[0] + [0, 10, 0], T_("ss_arch"), uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
                    counts["Ruinenbögen"] = counts.get("Ruinenbögen", 0) + 1
    # Seaside Hill sea (drivable water floor, flag 1) and cliff islands
    shp = P[parts == 1]
    if len(shp):
        y_sea = float(shp[:, 1].min()) - 5
        slo, shi = shp[:, [0, 2]].min(0) - 350, shp[:, [0, 2]].max(0) + 350
        for x in np.arange(slo[0], shi[0], 200.0):
            for z in np.arange(slo[1], shi[1], 200.0):
                q = [(x, y_sea, z), (x, y_sea, z + 200), (x + 200, y_sea, z + 200), (x + 200, y_sea, z)]
                solid.quad(*q, T_("sea"), uvs=[(0, 0), (0, 3), (3, 3), (3, 0)])
        for _ in range(200):
            if counts.get("Inseln", 0) >= 9:
                break
            c = np.array([rng.uniform(slo[0], shi[0]), y_sea, rng.uniform(slo[1], shi[1])])
            r_ = float(rng.uniform(25, 60))
            if not free_spot(c, r_ + ROAD_HALF + 15):
                continue
            h_ = float(rng.uniform(30, 90))
            revolve(scene, c, [(r_, 0), (r_ * 0.85, h_)], T_("cliff"), k=10, utile=3, vtile=h_ / 40)
            revolve(scene, c + [0, h_, 0], [(r_ * 0.85, 0), (0, 2)], T_("cliff_top"), k=10, utile=2)
            counts["Inseln"] = counts.get("Inseln", 0) + 1
    print("Kulisse:", counts)

    # 4. road band (none on the rides) + run-up behind the start (the grid stands 48 behind the line)
    Pd6 = dense(P, 6.0, closed=False)
    _dd, ni = nearest(Pd6, P)
    skip = np.array([bool(in_ride[j]) for j in ni])
    band = dt.road_band(Pd6 * SC, [int(parts[j]) for j in ni], skip=skip, rail=0, closed=False)
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    f0 = P[1] - P[0]
    f0[1] = 0
    f0 /= np.linalg.norm(f0)
    run = np.array([P[0] - f0 * x for x in np.arange(80.0, -0.1, -3.0)])
    rb = dt.road_band(run * SC, [0] * len(run), closed=False, rail=0)
    for T, U in zip(rb["pos"], rb["uv"]):
        solid.tri(*(T / SC), T_("runup"), uvs=U)
    deck(run, ROAD_HALF + 7, run[:, 1] - CLOUD_Y, T_("ce_side"), top=T_("walk"))
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0, closed=False), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("walk"), uvs=U)
        dist = nearest(seg, dense(P, 3.0, closed=False))[0]
        off = np.nonzero(dist > ROAD_HALF + 2)[0]
        if len(off) > 3:
            sub = seg[off[0]:off[-1] + 1]
            deck(sub, 110 / SC + 1, 6.0, T_("sp_side"))

    # 5. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["walk"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for k_, (p, f, chain) in enumerate(fly_chains):
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0, "id": "fly%d" % k_})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    n_pow = 0
    for seg in roads:
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        dist = nearest(seg, dense(P, 3.0, closed=False))[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for dd_ in np.arange(sL[i0], sL[-1] - 30, 28.0)[:4]:
            i = int(np.searchsorted(sL, dd_))
            for o in np.linspace(-110 / SC + 4, 110 / SC - 4, 4):
                objects.append({"type": se.POWER, "pos": (seg[i] + sS[i] * o + [0, 0.1, 0]).tolist(), "yaw": heading(sF[i]), "src": 9, **se.POWER_KIND})
                n_pow += 1
    busy = [(course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) - 30, course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) + 40) for r_ in ramps]
    busy += ride_d + [(d - 30, d + 30) for d in sec_d] + [(total_r - 60, total_r)]
    for s_ in shortcuts:
        d1, d2 = course_d(np.array(s_["pts"][0]), s_["pts"][0][1]), course_d(np.array(s_["pts"][-1]), s_["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(s_["pts"][min(len(s_["pts"]) - 1, 5)]) - p
        sd_ = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * sd_ * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[s_["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)       # noqa: E731
    n_pit = 0
    for frac in (0.17, 0.50, 0.83):
        x = next((x for x in sorted(np.arange(frac * total_r - 250, frac * total_r + 250, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, sd_, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * sd_ + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    for dd in np.arange(150, total_r - 100, 250.0):                 # rings (fewer per length: long track, object limit)
        if not free(dd, dd + 30):
            continue
        for k in range(3):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(300, total_r - 100, 320.0):
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f), **({"variant": 4} if o == 0 else {})})
    for dd in np.arange(500, total_r - 100, 600.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is not None:
            p, f, s = frame(x)
            objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})
    for dd in np.arange(700, total_r - 200, 900.0):                  # parked cars on the road edge
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        for k in range(3):
            q = at(dd + k * 9) + s * (ROAD_HALF - 5) * (1 if k % 2 else -1) + [0, 0.1, 0]
            objects.append({"type": se.POWER, "pos": q.tolist(), "yaw": heading(f), "src": 9, **se.POWER_KIND})
            n_pow += 1
    route["rides"] = rides

    # 6. save
    solid.save(os.path.join(DIR, "gelaende.npz"))
    scene.save(os.path.join(DIR, "kulisse.npz"))
    deadly.save(os.path.join(DIR, "wolken.npz"))
    pieces["gelaende"] = {"kind": "raw", "name": "Fahrbahndecks, Meer", "file": TRACK + "/gelaende.npz", "textures": [ALL[k] for k in SOLID]}
    pieces["kulisse"] = {"kind": "raw", "name": "Häuser, Inseln, Hochhäuser, Ruinen", "file": TRACK + "/kulisse.npz", "textures": [ALL[k] for k in NOCOLL]}
    pieces["wolken"] = {"kind": "raw", "name": "Wolkenmeer (tödlich)", "file": TRACK + "/wolken.npz", "textures": [ALL[k] for k in DEADLY]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "kulisse", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    placed.append({"piece": "wolken", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    # Master Emerald shrine (Sonic Adventure) straight behind the goal, stairs towards the road
    # (user 2026-12-03); no collision - the riders only see it when they finish
    import schrein
    pieces["schrein"], shrine_tex = schrein.piece(DIR, TRACK)
    s_scale = 1.6
    pe, fe, _se = frame(total_r - 0.02)
    gap = schrein.RADIUS * s_scale / SC + 45.0                     # Riders units from the goal to the centre
    sc_pos = (pe + fe * gap) * SC + np.array([0.0, -6.0, 0.0])     # ring floor a little under the road
    placed.append({"piece": "schrein", "pos": [round(float(v), 1) for v in sc_pos], "yaw": round(heading(fe) + 180.0, 1),
                   "pitch": 0, "roll": 0, "scale": s_scale, "nocoll": True})
    print(f"Schrein des Master Emeralds: {gap:.0f} hinter dem Ziel, Maßstab {s_scale}")
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#ffffff", "amount": 0.0}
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
    route["sky"] = None
    route["sky_stage"] = 2
    route["sky_replace"] = True
    route["abschnitte"] = True
    route["uv_scroll"] = {DEADTEX["clouds"]["name"]: [0.02, 0.01], TEX["sea"]["name"]: [0.01, 0.0]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(ALL[k]["name"] for k in NOCOLL) + tuple(shrine_tex))
    ndead = bm.mark_flags((DEADTEX["clouds"]["name"],), 4)
    nsea = bm.mark_flags((TEX["sea"]["name"],), 1)
    part_rail = {1: se.rail_style("seaside", TEX["sh_side"]["url"], tile=2.0),
                 2: se.rail_style("greenhill", TEX["gh_check"]["url"], tile=1.5),
                 3: se.rail_style("highway", TEX["sp_side"]["url"], tile=3.0, along="v"),
                 4: se.rail_style("sanctuary", TEX["ss_side"]["url"], tile=2.0)}
    for rl in rails:
        mid = np.array(rl["pts"])[len(rl["pts"]) // 2]
        pz = int(parts[int(np.argmin(((P - mid) ** 2).sum(1)))])
        if pz in part_rail:
            rl["style"] = part_rail[pz]
    nb = se.add_rail_bars(rails, SC)
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(2, DIR)
    # 15.12. (user "Ja, bau die Kürzung fest ein"): City Escape houses cut under the street + street surface.
    # A recorded step (rezept): it lands in nachschritte.json once, after sky_png, the recipe replays it from there
    import sega_ce_kuerzen
    sega_ce_kuerzen.main(DIR)
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"SEGA Legends: Länge {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schienen, Wolken {ndead}, Meer {nsea}, "
          f"Rampen {[r_['type'] for r_ in ramps]}, {n_pow} Autos, {n_pit // 2} Tankstellen, {len(rides)} Pfadfahrten, Objekte {n_obj}: "
          f"{', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03: cars in the ground)
    strecke_check.snap_objects(TRACK)
    strecke_check.main(TRACK)
