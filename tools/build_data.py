"""Data Highway (Digital Dimension region, third track): a race across a giant circuit board in
cyberspace (user 2026-12-03: concept "Platine").

    python tools/build_data.py

  * Leiterbahnen: the road is a raised copper trace with 45° corners and a meander (PCB length
    tuning) - a data cable (speed rail) cuts straight through the meander;
  * Prozessorkern: a huge processor chip with pins; the road spirals up round its glowing core
    (path ride);
  * Datenstrom: a wireframe data tube carries the riders back down (path ride), an open memory
    field with RAM blocks as obstacles, a firewall hairpin;
  * far below lies the board itself (dark circuit, deadly): chips, capacitors, vias, light columns
    of falling data; own cyberspace sky ("daten");
  * material: Shadow the Hedgehog's Digital Circuit (stg0200) and Mad Matrix (stg0403);
  * balance over a Grand Prix: speed slightly favoured (meander rail 140), power 110 / 86, fly short.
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
from build_oasis import box, emblem  # noqa: E402

NAME = "data_highway"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE


def dc(name):
    return {"name": name, "url": "_shadow/stg0200/tex/" + name + ".png"}


def mm(name):
    return {"name": name, "url": "_shadow/stg0403/tex/" + name + ".png"}


def own(name):
    return {"name": name, "url": TRACK + "/" + name + ".png"}


TEX = {   # solid
    "side": dc("s0200_knhs3"), "top": dc("s0200_kno05"), "chip": dc("s0200_kno12"), "chipside": mm("s0403_knkb2"),
    "pin": dc("s0200_knhk1"), "ram_r": mm("s0403_knkb1"), "ram_y": mm("s0403_knkb5"), "ram_b": mm("s0403_knkb4"),
    "ram_g": mm("s0403_knkb3"), "fwroad": mm("s0403_knkb6"), "panel": dc("s0200_knkb4"), "panel2": dc("s0200_knkb6"), "field": dc("s0200_kno08"),
}
GLOWTEX = {   # deco, not tinted (they glow)
    "edge": mm("s0403_knyk1"), "core": mm("s0403_knp1.1"), "fire": mm("s0403_knhs1"), "green": mm("s0403_knhs3"),
    "tube": own("dh_gitter"), "stream": own("dh_daten"), "node": dc("s0200_kno19"), "cable": mm("s0403_knhs4"),
}
DEADTEX = {"board": dc("s0200_knkb9")}
ALL = {**TEX, **GLOWTEX, **DEADTEX}
ROAD_TEX = [dc("s0200_kno07"), mm("s0403_knkb3"), dc("s0200_kno08")]
SOLID, DECO, DEADLY = list(TEX), list(GLOWTEX), list(DEADTEX)

ROAD_HALF = dt.ROAD_W / 2 / SC
ITEM_H = 0.0
POWER = 0x824                     # Digital Dimension breakable, variant 0 (the common one in the original)
PIT = 0x82A
GLOW = [255, 255, 255, 255]
DIM = [150, 160, 190, 255]
BOARD_DROP = 75.0                 # board below the lowest road


def own_textures():
    """wireframe grid (data tube) and falling data (light columns) with alpha"""
    from PIL import Image
    n = 64
    a = np.zeros((n, n), np.float32)
    a[:, :3] = a[:3, :] = 1.0
    a[:, 31:33] = 0.6
    rgb = np.zeros((n, n, 3), np.float32) + [60, 230, 255]
    Image.fromarray(np.dstack([rgb, a * 235]).astype(np.uint8), "RGBA").save(os.path.join(DIR, "dh_gitter.png"))
    rng = np.random.default_rng(5)
    w, h = 32, 128
    img = np.zeros((h, w, 4), np.float32)
    for col in range(2, w - 2, 6):                        # columns of 0/1 blocks
        y = 0
        while y < h:
            ln = int(rng.integers(3, 9))
            if rng.random() < 0.65:
                one = rng.random() < 0.5
                x0, x1 = col, col + (2 if one else 4)
                c = [80, 255, 140] if rng.random() < 0.5 else [90, 220, 255]
                img[y:y + ln, x0:x1, :3] = c
                img[y:y + ln, x0:x1, 3] = 230 * (0.5 + 0.5 * rng.random())
            y += ln + int(rng.integers(1, 4))
    Image.fromarray(img.astype(np.uint8), "RGBA").save(os.path.join(DIR, "dh_daten.png"))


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
    own_textures()
    n = len(P)
    for o in route.get("open", []):               # memory field: collision corridor as wide as the field
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(7)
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

    # zones: spiral round the processor core, data tube down, memory field
    hx = next(w for w in spec["pts"] if "helix" in w)
    cx_, cz_, rad_, _turns, _rise = hx["helix"]
    sp_c = np.array([cx_ * f_used, 0.0, cz_ * f_used])
    sp_r = rad_ * f_used
    spiral = [i for i in range(n) if math.hypot(P[i][0] - sp_c[0], P[i][2] - sp_c[2]) < sp_r * 1.2 and parts[i] == 1]
    spiral = list(range(spiral[0], spiral[-1] + 1)) if spiral else []
    opens = route.get("open", [])
    field_a = opens[0]["ia"] if opens else n - 1
    top_i = int(np.argmax(P[:, 1]))
    tube_i = [i for i in range(top_i + 2, field_a - 2) if parts[i] == 2 and P[i][1] > P[field_a][1] + 12]
    forks = [np.array(fk["pts"], float) / SC for fk in route.get("forks", [])]
    lowest = float(P[:, 1].min())
    BOARD_Y = lowest - BOARD_DROP
    print(f"Spirale {len(spiral)} Punkte (Radius {sp_r:.0f}), Röhre {len(tube_i)} Punkte, Feld ab {field_a}, Platine y {BOARD_Y:.0f}")

    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn"]
    solid = Mesh([ALL[k]["name"] for k in SOLID])
    deco = Mesh([ALL[k]["name"] for k in DECO])
    deadly = Mesh([ALL[k]["name"] for k in DEADLY])
    T_ = lambda k: ALL[k]["name"]                       # noqa: E731

    # 1. shortcuts: speed = data cables (rails), fly = ring chains, power = side traces through a firewall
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

    # 2. trick ramps (flat, straight stretches away from shortcuts / spiral / tube / field)
    def dspan(idx):
        return (course_d(P[idx[0]], P[idx[0]][1]) - 30, course_d(P[idx[-1]], P[idx[-1]][1]) + 40)
    sp_d = dspan(spiral) if spiral else (0, 0)
    tube_d = dspan(tube_i) if tube_i else (0, 0)
    busy_sc = [(course_d(np.array(sh["pts"][0]), sh["pts"][0][1]) - 25, course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1]) + 25) for sh in shortcuts]
    busy_sc += [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    busy_sc += [sp_d, tube_d, (0, 80), (total_r - 60, total_r)]
    trick_at = []
    for dd in np.arange(100.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 380 for x in trick_at):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 8:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 20:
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
    keep_p = np.concatenate([dense(P, 3.0)] + [dense(f_, 3.0, closed=False) for f_ in forks]
                            + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts])

    def free_spot(c, r, ylevel=None, yband=40.0):
        dd_ = np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])
        if ylevel is not None:
            dd_ = np.where(np.abs(keep_p[:, 1] - ylevel) < yband, dd_, 1e9)
        return np.min(dd_) > r

    def tube(mesh, pts, rad, mat, k=6, cols=None, uv_len=8.0, inside=False):
        pts = np.asarray(pts, float)
        tF, tS = frames(pts, closed=False)
        up = np.cross(tS, tF)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        ring_ = lambda i, a: pts[i] + (tS[i] * math.cos(2 * math.pi * a / k) + up[i] * math.sin(2 * math.pi * a / k)) * rad   # noqa: E731
        for i in range(len(pts) - 1):
            for a in range(k):
                q = [ring_(i, a), ring_(i + 1, a), ring_(i + 1, a + 1), ring_(i, a + 1)]
                uv = [(cum[i] / uv_len, a / k * 4), (cum[i + 1] / uv_len, a / k * 4), (cum[i + 1] / uv_len, (a + 1) / k * 4), (cum[i] / uv_len, (a + 1) / k * 4)]
                mesh.quad(*q, mat, cols=cols, uvs=uv)
                if inside:
                    mesh.quad(*q[::-1], mat, cols=cols, uvs=uv[::-1])

    def revolve(mesh, c, prof, mat, k=12, cols=None, utile=4.0, vtile=1.0):
        for j in range(len(prof) - 1):
            (r0, y0), (r1, y1) = prof[j], prof[j + 1]
            for a in range(k):
                a0, a1 = 2 * math.pi * a / k, 2 * math.pi * (a + 1) / k
                p00 = c + [r0 * math.cos(a0), y0, r0 * math.sin(a0)]
                p01 = c + [r0 * math.cos(a1), y0, r0 * math.sin(a1)]
                p10 = c + [r1 * math.cos(a0), y1, r1 * math.sin(a0)]
                p11 = c + [r1 * math.cos(a1), y1, r1 * math.sin(a1)]
                v0, v1 = vtile * (1 - j / (len(prof) - 1)), vtile * (1 - (j + 1) / (len(prof) - 1))
                mesh.quad(p00, p10, p11, p01, mat, cols=cols,
                          uvs=[(a / k * utile, v0), (a / k * utile, v1), ((a + 1) / k * utile, v1), ((a + 1) / k * utile, v0)])

    def slab(pts, hw, thick, top_mat, side_mat, closed=False, glow=True):
        """raised copper trace under the road: deck top beside the road, vertical sides, cyan glow edge"""
        dF, dS = frames(pts, closed=closed)
        hw = np.broadcast_to(np.asarray(hw, float), (len(pts),))
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        m = len(pts) if closed else len(pts) - 1
        for i in range(m):
            j = (i + 1) % len(pts)
            for sgn in (1, -1):
                o0, o1 = dS[i] * sgn * hw[i], dS[j] * sgn * hw[j]
                r0, r1 = dS[i] * sgn * ROAD_HALF, dS[j] * sgn * ROAD_HALF
                if hw[i] > ROAD_HALF + 0.5 and top_mat:
                    q = [pts[i] + r0 + [0, -0.1, 0], pts[j] + r1 + [0, -0.1, 0], pts[j] + o1 + [0, -0.1, 0], pts[i] + o0 + [0, -0.1, 0]]
                    solid.quad(*(q if sgn < 0 else q[::-1]), top_mat, uvs=[(cum[i] / 24, 0), (cum[i] / 24 + (cum[j] - cum[i]) / 24, 0),
                                                                         (cum[i] / 24 + (cum[j] - cum[i]) / 24, 1), (cum[i] / 24, 1)])
                if glow:
                    lq = [pts[i] + o0 * (1 - 1.2 / hw[i]) + [0, 0.06, 0], pts[j] + o1 * (1 - 1.2 / hw[j]) + [0, 0.06, 0],
                          pts[j] + o1 + [0, 0.06, 0], pts[i] + o0 + [0, 0.06, 0]]
                    deco.quad(*(lq if sgn < 0 else lq[::-1]), T_("edge"), cols=[GLOW] * 4, uvs=[(0.5, 0.2), (0.5, 0.8), (0.55, 0.8), (0.55, 0.2)])
                q = [pts[i] + o0, pts[j] + o1, pts[j] + o1 + [0, -thick, 0], pts[i] + o0 + [0, -thick, 0]]
                solid.quad(*(q if sgn > 0 else q[::-1]), side_mat, uvs=[(cum[i] / 14, 0), (cum[i] / 14 + (cum[j] - cum[i]) / 14, 0),
                                                                         (cum[i] / 14 + (cum[j] - cum[i]) / 14, 1), (cum[i] / 14, 1)])
            a, b = pts[i] + dS[i] * hw[i] + [0, -thick, 0], pts[j] + dS[j] * hw[j] + [0, -thick, 0]
            c_, d_ = pts[j] - dS[j] * hw[j] + [0, -thick, 0], pts[i] - dS[i] * hw[i] + [0, -thick, 0]
            solid.quad(a, b, c_, d_, side_mat)
        return dF, dS

    # 3. the copper trace under the whole course (the memory field is one wide slab)
    open_half = {}
    for o in opens:
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            open_half[i] = o["half"][k] / SC
    half = np.array([open_half.get(i, ROAD_HALF + (4 if i in spiral else 10)) for i in range(n)])
    Pd = dense(P, 3.0)
    jd = nearest(Pd, P)[1]
    slab(Pd, half[jd], 6.0, None, T_("side"), closed=True)
    for run in runs_of(sorted(set(range(n)) - set(open_half))):
        if len(run) < 2:
            continue
        pts = dense(P[run], 3.0, closed=False)
        hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(run)), half[run])
        slab(pts, hw, 0.2, T_("top"), T_("side"), glow=False)
    for o in opens:                                   # memory field floor: one big panel surface
        run = list(range(o["ia"], o["ib"] + 1))
        pts = dense(P[run], 3.0, closed=False)
        dF, dS = frames(pts, closed=False)
        hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(run)), o["half"]) / SC
        for i in range(len(pts) - 1):
            q = [pts[i] + dS[i] * hw[i], pts[i + 1] + dS[i + 1] * hw[i + 1], pts[i + 1] - dS[i + 1] * hw[i + 1], pts[i] - dS[i] * hw[i]]
            q = [p_ + [0, -0.1, 0] for p_ in q]
            solid.quad(*q[::-1], T_("field"), uvs=[(p_[0] / 20, p_[2] / 20) for p_ in q[::-1]])
    # vias: pillars from the trace down to the board, every ~110
    n_via = 0
    for dd in np.arange(40, total_r, 110.0):
        p, f, s = frame(dd)
        if sp_d[0] < dd < sp_d[1]:
            continue
        for sgn in (1, -1):
            c = p + s * sgn * (ROAD_HALF + 4) + [0, -6, 0]
            revolve(solid, c * [1, 0, 1] + [0, BOARD_Y, 0], [(2.4, 0), (2.4, c[1] - BOARD_Y)], T_("pin"), k=6, utile=1, vtile=4)
            revolve(deco, c * [1, 0, 1] + [0, BOARD_Y + 0.3, 0], [(5.5, 0), (5.5, 0.4)], T_("edge"), k=8, cols=[GLOW] * 4)
            n_via += 1

    # 4. the board far below (deadly): dark circuit, chips, capacitors, light columns of falling data
    allc = P[:, [0, 2]]
    lo, hi = allc.min(0) - 700, allc.max(0) + 700
    step_ = 200.0
    for x in np.arange(lo[0], hi[0], step_):
        for z in np.arange(lo[1], hi[1], step_):
            q = [(x, BOARD_Y, z), (x, BOARD_Y, z + step_), (x + step_, BOARD_Y, z + step_), (x + step_, BOARD_Y, z)]
            deadly.quad(*q, T_("board"), cols=[[120, 135, 170, 255]] * 4, uvs=[(0, 0), (0, 2.5), (2.5, 2.5), (2.5, 0)])
    n_chip = n_cap = n_col = 0
    for _ in range(900):
        if n_chip >= 34:
            break
        c = np.array([rng.uniform(lo[0] + 200, hi[0] - 200), BOARD_Y, rng.uniform(lo[1] + 200, hi[1] - 200)])
        hx_, hz_ = float(rng.uniform(14, 40)), float(rng.uniform(14, 40))
        if not free_spot(c, max(hx_, hz_) * 1.5 + 24):
            continue
        hgt = float(rng.uniform(5, 14))
        yaw = float(rng.choice([0.0, 45.0, 90.0]))
        box(solid, c, hx_, hz_, hgt, yaw, T_("chipside"), T_("chip"), y0=BOARD_Y)
        cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        for side in (-1, 1):                                       # pins along two sides
            for t in np.linspace(-hx_ + 3, hx_ - 3, max(2, int(hx_ / 4))):
                lx, lz = t, side * (hz_ + 2.0)
                pc = np.array([c[0] + lx * cs + lz * sn, BOARD_Y, c[2] - lx * sn + lz * cs])
                box(solid, pc, 0.8, 2.0, 2.0, yaw, T_("pin"), T_("pin"), y0=BOARD_Y)
        n_chip += 1
    for _ in range(900):
        if n_cap >= 40:
            break
        c = np.array([rng.uniform(lo[0] + 150, hi[0] - 150), BOARD_Y, rng.uniform(lo[1] + 150, hi[1] - 150)])
        r_ = float(rng.uniform(5, 12))
        if not free_spot(c, r_ + 30):
            continue
        h_ = float(rng.uniform(14, 40))
        revolve(solid, c, [(r_, 0), (r_, h_), (r_ * 0.8, h_ + 1.5), (0, h_ + 1.5)], T_(rng.choice(["panel", "panel2"])), k=10, utile=2)
        revolve(deco, c + [0, h_ * 0.7, 0], [(r_ + 0.15, 0), (r_ + 0.15, 2.0)], T_("green"), k=10, cols=[GLOW] * 4)
        n_cap += 1
    for _ in range(600):                                          # light columns of falling data
        if n_col >= 28:
            break
        c = np.array([rng.uniform(lo[0] + 100, hi[0] - 100), BOARD_Y, rng.uniform(lo[1] + 100, hi[1] - 100)])
        if not free_spot(c, 60):
            continue
        hh = float(rng.uniform(260, 520))
        wv = float(rng.uniform(5, 10))
        for a in (0.0, math.pi / 2):
            dv = np.array([math.cos(a), 0, math.sin(a)]) * wv
            deco.quad(c - dv, c + dv, c + dv + [0, hh, 0], c - dv + [0, hh, 0], T_("stream"), cols=[GLOW] * 4,
                      uvs=[(0, hh / 40), (1, hh / 40), (1, 0), (0, 0)])
        n_col += 1
    print(f"Platine: {n_chip} Chips, {n_cap} Kondensatoren, {n_col} Datensäulen, {n_via} Vias")

    # 5. the processor: a huge chip under the spiral, the glowing core in its middle
    if spiral:
        c = sp_c * [1, 0, 1] + [0, BOARD_Y, 0]
        ylow = min(P[i][1] for i in spiral)
        yhigh = max(P[i][1] for i in spiral)
        chip_top = ylow - 22
        HC = sp_r + 40
        box(solid, c, HC, HC, chip_top - BOARD_Y, 0.0, T_("chipside"), T_("chip"), y0=BOARD_Y)
        for side in range(4):                                    # pins on all four sides
            for t in np.linspace(-HC + 8, HC - 8, 14):
                lx, lz = ((t, -HC - 4), (HC + 4, t), (t, HC + 4), (-HC - 4, t))[side]
                pc = c + [lx, 0, lz]
                box(solid, pc, 2.5 if side % 2 == 0 else 4.0, 4.0 if side % 2 == 0 else 2.5, 6.0, 0.0, T_("pin"), T_("pin"), y0=BOARD_Y)
        core_r = sp_r - ROAD_HALF - 9
        revolve(deco, c * [1, 0, 1] + [0, chip_top, 0], [(core_r, 0), (core_r, yhigh - chip_top + 70)], T_("core"),
                k=16, cols=[GLOW] * 4, utile=6, vtile=6)
        for yy in np.arange(chip_top + 20, yhigh + 60, 26.0):
            revolve(solid, c * [1, 0, 1] + [0, yy, 0], [(core_r + 1.5, 0), (core_r + 1.5, 3.0)], T_("panel"), k=16)
        revolve(solid, c * [1, 0, 1] + [0, yhigh + 70, 0], [(core_r + 3, 0), (core_r * 0.6, 8), (0, 10)], T_("chip"), k=16)
        for k in range(4):                                       # golden heat-sink fins on the chip
            a = k * math.pi / 2 + math.pi / 4
            q = c * [1, 0, 1] + [math.cos(a) * (HC - 22), chip_top, math.sin(a) * (HC - 22)]
            box(solid, q, 10, 10, 10, 45.0, T_("panel2"), T_("chip"), y0=chip_top)

    # 6. data tube down (wireframe, both sides visible) + path ride
    if tube_i:
        tp = dense(P[tube_i[0]:tube_i[-1] + 1], 3.0, closed=False)
        tube(deco, tp + [0, 9, 0], 30.0, T_("tube"), k=10, cols=[GLOW] * 4, uv_len=10, inside=True)
        for i in range(0, len(tp), 12):
            revolve(deco, tp[i] + [0, 9, 0], [(31, -0.6), (31, 0.6)], T_("edge"), k=12, cols=[GLOW] * 4)

    # 7. memory field: RAM blocks as obstacles (flag 8), keep the ideal line free
    n_ram = 0
    for o in opens:
        for _ in range(400):
            if n_ram >= 12:
                break
            jj = int(rng.integers(o["ia"] + 2, o["ib"] - 1))
            hwj = o["half"][jj - o["ia"]] / SC
            c = P[jj] + S[jj] * rng.uniform(-hwj + 14, hwj - 14)
            if np.min(np.hypot(P[:, 0] - c[0], P[:, 2] - c[2])) < 18:
                continue
            if any(np.hypot(*(np.array(q_)[[0, 2]] - c[[0, 2]])) < 30 for q_ in [x for sh in shortcuts for x in sh["pts"]]):
                continue
            c[1] = P[jj][1]
            box(solid, c, 6.0, 16.0, 9.0, heading(F[jj]) + float(rng.uniform(-20, 20)), T_(rng.choice(["ram_r", "ram_y", "ram_b", "ram_g"])),
                T_("chip"), y0=c[1] - 0.5)
            n_ram += 1
    print(f"Speicherfeld: {n_ram} RAM-Blöcke")

    # 8. road band, power side traces (red firewall frames at their entry)
    Pd6 = dense(P, 6.0)
    _dd, near_i = nearest(Pd6, P)
    skip_d = np.zeros(len(Pd6), bool)
    zone_mat = [int(parts[j]) for j in near_i]
    band = dt.road_band(Pd6 * SC, zone_mat, skip=skip_d, rail=0)
    band["col"] = (band["col"].astype(np.float32) * np.array([0.80, 0.85, 0.95, 1.0])).astype(np.uint8)
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("fwroad"), uvs=U, cols=[[235, 150, 150, 255]] * 3)
        Dmain = dense(P, 3.0)
        dist = nearest(seg, Dmain)[0]
        off = np.nonzero(dist > ROAD_HALF + 2)[0]
        if len(off) > 3:
            sub = seg[off[0]:off[-1] + 1]
            slab(sub, 110 / SC + 2, 6.0, None, T_("side"))
            sF, sS = frames(sub, closed=False)
            for e in (2, len(sub) // 2, len(sub) - 3):              # firewall gates
                q0 = sub[e]
                for sgn in (1, -1):
                    box(solid, q0 + sS[e] * sgn * (110 / SC + 4), 2.0, 2.0, 22, heading(sF[e]), T_("side"), T_("chip"), y0=q0[1] - 1)
                l0, l1 = q0 + sS[e] * (110 / SC + 6) + [0, 18, 0], q0 - sS[e] * (110 / SC + 6) + [0, 18, 0]
                deco.quad(l0, l1, l1 + [0, 5, 0], l0 + [0, 5, 0], T_("fire"), cols=[GLOW] * 4, uvs=[(0, 1), (4, 1), (4, 0), (0, 0)])
    # data cables under the speed rails (glowing tubes)
    for r_ in rails:
        tube(deco, np.array(r_["pts"])[::3] + [0, -1.6, 0], 1.0, T_("cable"), k=5, cols=[GLOW] * 4, uv_len=6)

    # 9. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["panel"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for k_, (p, f, chain) in enumerate(fly_chains):
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0, "id": "fly%d" % k_})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    n_pow = 0
    for seg in roads:                                             # firewall blocks on the power traces
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        dist = nearest(seg, dense(P, 3.0))[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for dd_ in np.arange(sL[i0], sL[-1] - 30, 26.0)[:5]:
            i = int(np.searchsorted(sL, dd_))
            for o in np.linspace(-110 / SC + 3, 110 / SC - 3, 6):
                objects.append({"type": POWER, "pos": (seg[i] + sS[i] * o + [0, 0.1, 0]).tolist(), "yaw": heading(sF[i]), "variant": 0, "par": [0.0, 0.0, 0.0]})
                n_pow += 1
    busy = [(course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) - 30, course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) + 40) for r_ in ramps]
    busy += [sp_d, tube_d]
    for sh in shortcuts:
        d1, d2 = course_d(np.array(sh["pts"][0]), sh["pts"][0][1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)       # noqa: E731
    for dd in np.arange(200, total_r - 120, 130.0):                 # breakables along the road edge
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        sgn = 1 if int(dd / 130) % 2 else -1
        for k in range(4):
            q = at(dd + k * 6) + s * sgn * (ROAD_HALF - 5 - (k % 2) * 4) + [0, 0.1, 0]
            objects.append({"type": POWER, "pos": q.tolist(), "yaw": heading(f), "variant": 0, "par": [0.0, 0.0, 0.0]})
            n_pow += 1
    n_pit = 0
    open_d = [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    for frac in (0.18, 0.50, 0.85):
        x = next((x for x in sorted(np.arange(frac * total_r - 180, frac * total_r + 180, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25) and not any(a_ - 10 < x < b_ + 10 for a_, b_ in open_d)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, side, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * side + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    for dd in np.arange(140, total_r - 80, 140.0):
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
    for dd in np.arange(600, total_r - 80, 600.0):                   # dash panels (speed track: a few more)
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is not None:
            p, f, s = frame(x)
            objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})

    # 10. path rides: up round the processor core, down through the data tube
    rides = []
    if spiral:
        rp = [P[max(0, spiral[0] - 1)]] + [P[i] for i in spiral] + [P[min(n - 1, spiral[-1] + 1)]]
        rides.append({"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 18, "orient": "upright"})
    # (no ride through the data tube: it triggered before the fly shortcut could be taken - user 2026-12-03)
    route["rides"] = rides

    # 11. save
    glow_names = set(GLOWTEX[k]["name"] for k in GLOWTEX)
    for mesh in (solid,):
        for k_, c_ in enumerate(mesh.col):
            if (c_[:, :3] >= 250).all():
                mesh.col[k_] = np.array([DIM] * 3, np.uint8)
    solid.save(os.path.join(DIR, "gelaende.npz"))
    deco.save(os.path.join(DIR, "deko.npz"))
    deadly.save(os.path.join(DIR, "platine.npz"))
    pieces["gelaende"] = {"kind": "raw", "name": "Leiterbahnen, Chips, Prozessor", "file": TRACK + "/gelaende.npz", "textures": [ALL[k] for k in SOLID]}
    pieces["deko"] = {"kind": "raw", "name": "Leuchtkanten, Datenröhre, Datensäulen", "file": TRACK + "/deko.npz", "textures": [ALL[k] for k in DECO]}
    pieces["platine"] = {"kind": "raw", "name": "Platine (tödlich)", "file": TRACK + "/platine.npz", "textures": [ALL[k] for k in DEADLY]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "deko", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    placed.append({"piece": "platine", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#40a0ff", "amount": 0.16, "skip": sorted(glow_names) + [d_["name"] for d_ in ROAD_TEX]}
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
    route["sky"] = "daten"
    route.pop("sky_stage", None)
    route["uv_scroll"] = {GLOWTEX["core"]["name"]: [0.0, 0.6], GLOWTEX["stream"]["name"]: [0.0, -1.2], GLOWTEX["tube"]["name"]: [-1.5, 0.0],
                          GLOWTEX["cable"]["name"]: [2.0, 0.0], DEADTEX["board"]["name"]: [0.01, 0.0]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(ALL[k]["name"] for k in DECO))
    ndead = bm.mark_flags((DEADTEX["board"]["name"],), 4)
    nsolid = bm.mark_flags(tuple(TEX[k]["name"] for k in ("ram_r", "ram_y", "ram_b", "ram_g")), 8)
    nb = se.add_rail_bars(rails, SC, se.rail_style("leiterbahn", GLOWTEX["edge"]["url"], tile=3.0, along="v"))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(7, DIR, "daten")
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Data Highway: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schienen, Platine {ndead}, Hindernis-Kollision {nsolid}, "
          f"Rampen {[r_['type'] for r_ in ramps]}, {n_pow} Power-Objekte, {n_pit // 2} Tankstellen, Objekte {n_obj}: "
          f"{', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
